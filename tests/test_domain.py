from unittest import TestCase

from app.domain.contracts import POLICY, RECORDS
from app.domain.engine import evaluate
from app.domain.workflow import apply

CONTEXT = {"actor": "demo-viewer", "role": "viewer", "generation": 1, "revision": 1}


class DomainTests(TestCase):
    def result(self, query, records=RECORDS, policy=POLICY):
        return evaluate(query, records, policy, CONTEXT)

    def test_published_change_affects_lookup(self):
        query = {'bounds': [10, 10, 70, 80]}
        outcome = apply('correct_seam', {'sheet': 'CS-12', 'edition': 3, 'notice': 'MAP-1203', 'side': 'E', 'peer': 'CS-13', 'peer_edition': 4}, RECORDS, POLICY, CONTEXT)
        updated = {row["id"]: row for row in RECORDS}
        for row in outcome.get("changes", []):
            if row.get("withdrawn"):
                updated.pop(row["id"], None)
            else:
                updated[row["id"]] = row
        before = self.result(query)["items"]
        after = self.result(query, list(updated.values()), outcome.get("policy", POLICY))["items"]
        first = lambda rows: rows[0]["id"] if rows else None
        self.assertEqual(first(after), 'CS-12')
        self.assertNotEqual(first(before), first(after))

    def test_strict_search_withholds_mismatch(self):
        query = {'bounds': [10, 10, 70, 80]}
        result = self.result(query)
        self.assertEqual(result["status"], 'check_seams')

    def test_preview_includes_conflicting_neighbor(self):
        query = {'bounds': [10, 10, 70, 80], 'require_seam_match': False}
        result = self.result(query)
        self.assertEqual(result["items"][0]["seam_issues"][0]["peer"], 'CS-13')

    def test_coverage_uses_intersection(self):
        query = {'bounds': [410, 10, 440, 20]}
        result = self.result(query)
        self.assertEqual(result["items"][0]["covered_square_metres"], 300)

    def test_boundary_touch_is_not_coverage(self):
        query = {'bounds': [500, 0, 550, 20]}
        result = self.result(query)
        self.assertEqual(result["items"], [])

    def test_nonpublic_sheet_hidden(self):
        query = {'bounds': [510, 110, 540, 130]}
        result = self.result(query)
        self.assertEqual(result["items"], [])

    def test_zero_area_query_rejected(self):
        query = {'bounds': [1, 1, 1, 2]}
        with self.assertRaises(ValueError):
            self.result(query)

    def test_boolean_coordinate_rejected(self):
        query = {'bounds': [True, 0, 10, 30]}
        with self.assertRaises(ValueError):
            self.result(query)

    def test_limit_not_boolean(self):
        query = {'bounds': [10, 10, 70, 80], 'limit': True}
        with self.assertRaises(ValueError):
            self.result(query)

    def test_noncontiguous_edition(self):
        with self.assertRaisesRegex(ValueError, '连续'):
            apply('correct_seam', {'sheet': 'CS-12', 'edition': 4, 'notice': 'MAP-1203', 'side': 'E', 'peer': 'CS-13', 'peer_edition': 4}, RECORDS, POLICY, CONTEXT)

    def test_peer_edition_fence(self):
        with self.assertRaisesRegex(ValueError, '换版'):
            apply('correct_seam', {'sheet': 'CS-12', 'edition': 3, 'notice': 'MAP-1203', 'side': 'E', 'peer': 'CS-13', 'peer_edition': 3}, RECORDS, POLICY, CONTEXT)

    def test_withdrawal_tombstone_yields_no_coverage(self):
        query = {'bounds': [420, 1, 499, 80]}
        outcome = apply('withdraw_sheet', {'sheet': 'CS-28', 'edition': 2, 'notice': 'W-3201'}, RECORDS, POLICY, CONTEXT)
        changed = outcome['changes'][0]
        self.assertTrue(changed['withdrawn'])
        records = [row for row in RECORDS if row['id'] != changed['id']]
        self.assertEqual(self.result(query, records)['status'], 'no_coverage')

    def test_malformed_geometry_is_counted_and_ignored(self):
        query = {'bounds': [420, 1, 499, 80]}
        malformed = {**RECORDS[2], 'id': 'UNVERIFIED', 'bounds': [500, 0, 400, 100]}
        result = self.result(query, [*RECORDS, malformed])
        self.assertEqual(result['malformed_sheets'], 1)
        self.assertEqual(result['items'][0]['id'], 'CS-28')

    def test_east_leader_handoff_reports_covered_and_remaining_area(self):
        # 6000 m2 request; the detailed base sheet covers all of it and carries
        # the northern exit, while the smaller sheet covers only 2400 m2.
        full = {'id': 'EAST-BASE', 'edition': 2, 'bounds': [0, 0, 100, 100],
                'seams': {}, 'public': True}
        part = {'id': 'EAST-NEWSTAKE', 'edition': 3, 'bounds': [0, 0, 40, 60],
                'seams': {}, 'public': True}
        query = {'bounds': [0, 0, 100, 60]}
        result = self.result(query, [full, part])
        by_id = {item['id']: item for item in result['items']}
        self.assertEqual(by_id['EAST-BASE']['covered_square_metres'], 6000)
        self.assertEqual(by_id['EAST-BASE']['uncovered_square_metres'], 0)
        self.assertEqual(by_id['EAST-NEWSTAKE']['covered_square_metres'], 2400)
        self.assertEqual(by_id['EAST-NEWSTAKE']['uncovered_square_metres'], 3600)
        self.assertEqual(result['requested_square_metres'], 6000)
        # Full coverage ranks first, so the delivery receipt leads with it.
        self.assertEqual(result['items'][0]['id'], 'EAST-BASE')
