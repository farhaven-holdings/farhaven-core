"""Owner-controlled underwriting inputs from the existing canonical Deals grid.

These are working assumptions, never proof of a signed lease, legal capacity,
accepted seller terms or lender approval. BU is independent of scout research BT.
"""
import json
from datetime import datetime
from filter_deals import number, property_key

HEADER = "Owner underwriting inputs (JSON)"
MODES = {"auto", "operator_quote", "owner_estimate", "signed_lease"}
MAX_RENT = 1000000

def parse(raw):
    if raw in (None, ""):
        return None
    try:
        x = json.loads(raw)
        if not isinstance(x, dict) or x.get("v") != 1 or x.get("mode") not in MODES:
            raise ValueError()
        mode, amount, paying, source = x["mode"], x.get("amount"), x.get("paying"), x.get("source")
        if not isinstance(source, str) or len(source) > 1000:
            raise ValueError()
        if mode == "auto":
            if amount is not None:
                raise ValueError()
        elif not number(amount) or amount > MAX_RENT or (mode in {"operator_quote", "signed_lease"} and not source.strip()):
            raise ValueError()
        if paying is not None and (type(paying) is not int or not 1 <= paying <= 100):
            raise ValueError()
        stamp = datetime.fromisoformat(x["updated_at"].replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            raise ValueError()
        return x
    except (TypeError, KeyError, AttributeError, ValueError) as exc:
        raise ValueError("Invalid owner underwriting record; reconcile BU before screening") from exc

def from_snapshot(snapshot):
    grid = (snapshot or {}).get("deals_grid") or []
    if not grid or len(grid[0]) <= 72:
        return {}
    if grid[0][72] != HEADER:
        if any(len(row) > 72 and row[72] not in (None, "") for row in grid):
            raise ValueError("Unexpected owner underwriting schema")
        return {}
    out = {}
    for row in grid[1:]:
        if len(row) <= 72 or row[72] in (None, ""):
            continue
        if len(row) < 5 or not row[0]:
            raise ValueError("Owner underwriting record lacks property identity")
        key = property_key({"address":row[1], "city":row[2], "state":"MI", "zip":str(row[4])})
        if not key or key in out:
            raise ValueError("Duplicate or invalid owner underwriting identity")
        out[key] = parse(row[72])
    return out

def apply_snapshot(properties, snapshot):
    overrides = from_snapshot(snapshot)
    return [{**p, "owner_underwriting_inputs":overrides[property_key(p)]}
            if property_key(p) in overrides else p for p in properties]

def has_override(row):
    return len(row) > 72 and row[72] not in (None, "")
