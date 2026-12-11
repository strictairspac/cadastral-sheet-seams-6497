from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import perf_counter

from app.domain.contracts import POLICY
from app.errors import Conflict
from tests.support import CatalogCase, PUBLISHER, VIEWER


class ReissueReceiptTests(CatalogCase):
    """Field reissue receipts for observed searches ("调查单")."""

    WEST = {"bounds": [900, 900, 950, 950]}   # held back at first, released later
    HIT = {"bounds": [420, 1, 499, 80]}       # CS-28, always covered

    def observed(self, query, key, actor=VIEWER):
        return self.catalog.search(actor, query, observe=True, key=key)

    def measurements(self, generation):
        return self.catalog.measurements(PUBLISHER, generation)

    def publish_west(self, generation, identifier="EAST-1"):
        record = {"id": identifier, "edition": 1, "bounds": [880, 880, 980, 980],
                  "seams": {}, "public": True}
        self.edit("ingest", {"events": [{"id": identifier, "sequence": 1, "record": record}]}, "issue-" + identifier)
        return self.edit("publish", {"revision": 1, "expected_generation": generation},
                         "issue-publish-" + identifier)["generation"]

    def test_same_team_same_number_same_scope_reuses_slip(self):
        generation = self.seed()
        first = self.observed(self.WEST, "SLIP-1")
        again = self.observed(self.WEST, "SLIP-1")
        self.assertEqual(first["impression_id"], again["impression_id"])
        measured = self.measurements(generation)
        self.assertEqual(measured["impressions"], 1)
        self.assertEqual(measured["empty_result_rate"], 1.0)

    def test_another_team_same_number_is_a_separate_survey(self):
        generation = self.seed()
        other = type(VIEWER)("other-team", "viewer")
        self.observed(self.WEST, "SLIP-1")
        self.observed(self.WEST, "SLIP-1", actor=other)
        self.assertEqual(self.measurements(generation)["impressions"], 2)

    def test_new_number_same_scope_is_a_separate_survey(self):
        generation = self.seed()
        self.observed(self.WEST, "SLIP-1")
        self.observed(self.WEST, "SLIP-2")
        self.assertEqual(self.measurements(generation)["impressions"], 2)

    def test_reused_number_for_different_scope_is_refused(self):
        self.seed()
        self.observed(self.WEST, "SLIP-1")
        with self.assertRaises(Conflict):
            self.observed(self.HIT, "SLIP-1")

    def test_unkeyed_observed_search_is_always_a_new_survey(self):
        generation = self.seed()
        self.catalog.search(VIEWER, self.WEST, observe=True)
        self.catalog.search(VIEWER, self.WEST, observe=True)
        self.assertEqual(self.measurements(generation)["impressions"], 2)

    def test_reissue_follows_live_release_but_keeps_first_slip(self):
        first = self.seed()
        slip = self.observed(self.WEST, "SLIP-1")
        self.assertEqual(slip["generation"], first)
        self.assertEqual(slip["items"], [])
        # Drafting room issues a new release while the radio is cut off.
        released = self.publish_west(first)
        self.assertGreater(released, first)
        # Resend the original number: delivered maps follow the release live now.
        reissue = self.observed(self.WEST, "SLIP-1")
        self.assertEqual(reissue["impression_id"], slip["impression_id"])
        self.assertEqual(reissue["generation"], released)
        self.assertEqual(reissue["items"][0]["id"], "EAST-1")
        # The first batch still reconciles to 1 slip and a 100% empty rate.
        measured = self.measurements(first)
        self.assertEqual(measured["impressions"], 1)
        self.assertEqual(measured["empty_result_rate"], 1.0)

    def test_four_radios_reissue_concurrently_within_budget(self):
        self.seed()
        self.observed(self.WEST, "SLIP-1")
        gate = Barrier(4)

        def resend(_):
            gate.wait(timeout=5)
            return self.observed(self.WEST, "SLIP-1")

        started = perf_counter()
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(resend, range(4)))
        elapsed_ms = (perf_counter() - started) * 1000
        self.assertEqual({row["impression_id"] for row in results}, {results[0]["impression_id"]})
        self.assertLess(elapsed_ms, 80)

    def test_reissue_after_withdrawal_returns_no_map_echo(self):
        first = self.seed()
        slip = self.observed(self.HIT, "WEST-1")
        self.assertEqual(slip["items"][0]["id"], "CS-28")
        # The west sheet is withdrawn during the outage.
        self.edit("operate", {"command": "withdraw_sheet", "expected_generation": first,
                              "payload": {"sheet": "CS-28", "edition": 2, "notice": "WD-77"}}, "withdraw-west")
        reissue = self.observed(self.HIT, "WEST-1")
        self.assertEqual(reissue["impression_id"], slip["impression_id"])
        self.assertEqual(reissue["items"], [])
        self.assertEqual(reissue["status"], "no_coverage")
        # The first batch still reconciles to its own paper slips.
        self.assertEqual(self.measurements(first)["impressions"], 1)

    def test_leader_one_map_receipt_states_name_and_covered_area(self):
        first = self.seed()
        # 6000 m2 request; the base sheet covers all of it, the newer one 2400 m2.
        base = {"id": "E-BASE", "edition": 2, "bounds": [190, 190, 270, 310], "seams": {}, "public": True}
        stakes = {"id": "E-STAKES", "edition": 3, "bounds": [200, 200, 240, 260], "seams": {}, "public": True}
        self.edit("ingest", {"events": [
            {"id": "E-BASE", "sequence": 1, "record": base},
            {"id": "E-STAKES", "sequence": 1, "record": stakes}]}, "issue-east")
        generation = self.edit("publish", {"revision": 1, "expected_generation": first},
                               "issue-east-publish")["generation"]
        receipt = self.observed({"bounds": [200, 200, 260, 300], "limit": 1}, "LEADER-1")
        self.assertEqual(receipt["generation"], generation)
        self.assertEqual(len(receipt["items"]), 1)
        chosen = receipt["items"][0]
        self.assertEqual(chosen["id"], "E-BASE")
        self.assertEqual(chosen["covered_square_metres"], 6000)
        self.assertEqual(chosen["uncovered_square_metres"], 0)
        self.assertEqual(receipt["requested_square_metres"], 6000)
        full = self.observed({"bounds": [200, 200, 260, 300]}, "LEADER-2")
        by_id = {item["id"]: item for item in full["items"]}
        self.assertEqual(by_id["E-STAKES"]["covered_square_metres"], 2400)
        self.assertEqual(by_id["E-STAKES"]["uncovered_square_metres"], 3600)

    def test_four_new_slips_are_four_surveys(self):
        generation = self.seed()
        gate = Barrier(4)

        def submit(number):
            gate.wait(timeout=5)
            return self.observed(self.WEST, f"SLIP-{number}")

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(submit, range(4)))
        self.assertEqual(len({row["impression_id"] for row in results}), 4)
        self.assertEqual(self.measurements(generation)["impressions"], 4)

    def test_concurrent_first_submission_of_one_number_yields_one_slip(self):
        generation = self.seed()
        gate = Barrier(4)

        def submit(_):
            gate.wait(timeout=5)
            return self.observed(self.WEST, "SLIP-1")

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(submit, range(4)))
        self.assertEqual(len({row["impression_id"] for row in results}), 1)
        self.assertEqual(self.measurements(generation)["impressions"], 1)
