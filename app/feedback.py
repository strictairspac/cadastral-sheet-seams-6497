from collections import Counter
from uuid import uuid4

from app.errors import BusinessError, Conflict, Forbidden, Missing
from app.jsoncodec import dump, load, text

EVENTS = {"opened", "selected", "completed", "rejected"}


def expose(db, actor, generation, result):
    impression = uuid4().hex
    ids = list(dict.fromkeys(item["id"] for item in result["items"]))
    db.execute("INSERT INTO impressions(id,actor,generation,ids) VALUES (?,?,?,?)",
               (impression, actor, generation, dump(ids)))
    return impression


def receipt(db, actor, key):
    row = db.execute("SELECT fingerprint,impression FROM receipts WHERE actor=? AND key=?",
                     (actor, key)).fetchone()
    return dict(row) if row else None


def observed_search(db, actor, key, scope, run):
    """Create the survey slip for a first submission, or replay an existing one.

    A slip is identified by its team and its own number: ``(actor, key)``.
    Replaying that number from the same team for the same scope reuses the
    original slip, so the first query's accounting is left untouched, while the
    result itself is recomputed by ``run`` so delivered maps follow the release
    live at reissue time. A new number—or the same number from another team—is a
    separate survey. Must run inside a write transaction.
    """
    if key is None:
        # Unkeyed observed searches cannot be reissued; each call is its own survey.
        result = run()
        result["impression_id"] = expose(db, actor.name, result["generation"], result)
        return result
    saved = receipt(db, actor.name, key)
    if saved is not None:
        if saved["fingerprint"] != scope:
            raise Conflict("Survey slip number belongs to a different scope")
        result = run()
        result["impression_id"] = saved["impression"]
        return result
    result = run()
    impression = expose(db, actor.name, result["generation"], result)
    db.execute("INSERT INTO receipts(actor,key,fingerprint,impression,generation) VALUES (?,?,?,?,?)",
               (actor.name, key, scope, impression, result["generation"]))
    result["impression_id"] = impression
    return result


def record(db, actor, payload):
    key = text(payload.get("impression_id"), "impression", 32)
    item = text(payload.get("item_id"), "item", 80)
    event = text(payload.get("event"), "event", 30)
    if event not in EVENTS:
        raise BusinessError("Unknown feedback event")
    row = db.execute("SELECT * FROM impressions WHERE id=?", (key,)).fetchone()
    if row is None:
        raise Missing("Impression does not exist")
    if row["actor"] != actor:
        raise Forbidden("Impression belongs to a different actor")
    if item not in load(row["ids"]):
        raise BusinessError("Item was absent from the recorded response")
    saved = db.execute("INSERT OR IGNORE INTO responses(impression,item,event) VALUES (?,?,?)",
                       (key, item, event)).rowcount == 1
    return {"impression_id": key, "item_id": item, "event": event,
            "generation": row["generation"], "recorded": saved}


def aggregate(db, generation):
    impressions = db.execute("SELECT COUNT(*) FROM impressions WHERE generation=?", (generation,)).fetchone()[0]
    events = Counter({row[0]: row[1] for row in db.execute(
        "SELECT event,COUNT(*) FROM responses JOIN impressions ON impressions.id=responses.impression "
        "WHERE generation=? GROUP BY event ORDER BY event", (generation,))})
    return {"generation": generation, "impressions": impressions, "events": dict(events)}
