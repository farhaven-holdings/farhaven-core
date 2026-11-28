"""Seller motivation is a discovery and ranking signal, never accepted terms."""
import argparse
import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

from filter_deals import market_for, number, property_key

def query_plan(config, group=None):
    """One phrase per request: Zillow combines multiple phrases with AND."""
    settings = config.get("seller_motivation", {})
    groups = config["market_groups"]
    selected = {group: groups[group]} if group else groups
    regions = list(dict.fromkeys(r for m in selected.values()
                                 for r in m.get("discovery_zips", m["cities"])))
    caps = settings.get("discovery_caps", {})
    if not caps:
        return []
    ceiling = max(v for g in selected for v in caps[g].values())
    common = {"bedrooms": {"min": 3}, "salePrice": {"min": 10000, "max": ceiling},
              "forSaleListingStatuses": ["active"], "homeTypes": config["discovery"]["property_types"]}
    region_filter = {"propertySearchRegions": [{"name": r + ", MI", "regionDisplayName": r} for r in regions]}
    filters = [(term, {"keywords": term}) for term in settings["keywords"]]
    filters += [("priceReduction", {"saleShowOnly": ["priceReduction"]}),
                ("90+ days", {"daysOnZillow": {"min": 90}})]
    return [{"group": group, "signal": label, "arguments": {"request": {
        "propertySearchRegionFiltersRequest": region_filter,
        "propertyFiltersRequest": {**common, **extra}}}} for label, extra in filters]

def in_discovery_box(p, config):
    """Apply actual market/bedroom ceilings after a broad provider search."""
    if not property_key(p) or str(p.get("state")).casefold() not in {"mi", "michigan"}:
        return False
    market = market_for(p.get("city"), config)
    if not market or (market.get("discovery_zips") and p.get("zip") not in market["discovery_zips"]):
        return False
    group = next(g for g, m in config["market_groups"].items() if m is market)
    caps = config.get("seller_motivation", {}).get("discovery_caps", {}).get(group, {})
    beds, price = p.get("bedrooms"), p.get("asking_price")
    if type(beds) is not int or beds < 3 or not number(price) or price < 10000:
        return False
    tiers = [int(k) for k in caps if int(k) <= beds]
    return bool(tiers and price <= caps[str(max(tiers))] and p.get("property_type") in
                {"Single Family", "Multi-Family", "Townhouse"})

def accept_response(response, config, checked_on, signal, group=None):
    """Provider keyword match is provenance, not proof that a seller is motivated."""
    from zillow_adapter import normalize_search
    body = response.get("structuredContent", response)
    raw = body.get("results")
    if not isinstance(raw, list):
        raise ValueError("Missing keyword provider results")
    props = normalize_search(body, checked_on, True)["properties"]
    accepted = [p for p in props if in_discovery_box(p, config) and
                (group is None or market_for(p.get("city"), config) is config["market_groups"][group])]
    total = body.get("resultCounts", {}).get("totalMatchingCount")
    capped = type(total) is not int or total > len(raw) or len(raw) >= config["discovery"]["provider_cap"]
    return {"properties": accepted, "signal": signal, "returned": len(raw), "accepted": len(accepted),
            "reported_total": total, "status": "capped_unresolved" if capped else "provider_returned",
            "note": "Verify actual listing text and status. Zero/auction placeholder prices are excluded; no exhaustive coverage implied."}

def _sourced(p):
    try:
        url = urlparse(p.get("evidence_source") or p.get("source_url") or "")
        date.fromisoformat(p.get("evidence_observed_on") or p.get("checked_on"))
        return url.scheme == "https" and bool(url.hostname)
    except (TypeError, ValueError, AttributeError):
        return False

def assess_motivation(p, config):
    """Conservative phrase evidence; no inference of willingness to accept a price."""
    settings = config.get("seller_motivation", {})
    if not settings or not _sourced(p):
        return {"signals": [], "rank_bonus": 0.0}
    description = p.get("description")
    text = description.casefold() if isinstance(description, str) else ""
    signals = []
    for category, terms in settings["categories"].items():
        for term in terms:
            # Ignore clauses containing a negation or exclusion; marketing copy can be noisy.
            clauses = re.split(r"[.;!?\n]", text)
            if any(re.search(r"\b"+re.escape(term)+r"\b", clause) and not
                   re.search(r"\b(?:no|not|never|without|unavailable|will not|won't)\b", clause)
                   for clause in clauses):
                signals.append({"category": category, "signal": term, "basis": "listing_text"})
    dom = p.get("days_on_market")
    if number(dom) and dom >= settings["long_dom_days"]:
        signals.append({"category": "history", "signal": "long DOM", "basis": str(dom)+" reported days"})
    # Price history, when available, must be sourced by the caller; do not invent a price cut.
    history = p.get("price_history")
    if isinstance(history, list):
        events = []
        for e in history:
            try:
                if not isinstance(e, dict) or not number(e.get("price")) or e["price"] <= 0:
                    continue
                if not str(e.get("source_url", "")).startswith("https://"):
                    continue
                day = date.fromisoformat(e["date"])
                if day <= date.fromisoformat(p["checked_on"]):
                    events.append((day, e["price"]))
            except (TypeError, ValueError, KeyError):
                continue
        events = sorted(set(events))
        cuts = sum(b[1] < a[1] for a, b in zip(events, events[1:]) if b[0] > a[0])
        if cuts >= 2:
            signals.append({"category": "history", "signal": "multiple price cuts", "basis": str(cuts)+" sourced cuts"})
        if len(events) > 1 and events[-1][1] <= 0.85 * max(x[1] for x in events):
            signals.append({"category": "history", "signal": "15%+ price reduction", "basis": "sourced price history"})
    # One bonus per category, not per keyword. Short sale is a research constraint, not approval.
    categories = {s["category"] for s in signals}
    bonus = min(settings["max_rank_bonus"], sum(settings["category_bonus"].get(c, 0) for c in categories))
    return {"signals": signals, "rank_bonus": round(bonus, 6),
            "source_url": p.get("evidence_source") or p.get("source_url"),
            "observed_on": p.get("evidence_observed_on") or p.get("checked_on"),
            "note": "Ranking heuristic only; no changed CoC, discount assumption, financing or approval."}

def rank_key(base, motivation):
    """Same financial/risk gates; bounded priority boost only among qualifying deals."""
    if not base or not (base[0] and base[1]):
        return base
    return (*base[:2], base[2] + motivation.get("rank_bonus", 0), *base[3:])

def summary(motivation):
    return ", ".join(dict.fromkeys(s["signal"] for s in motivation.get("signals", [])))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", type=Path, default=Path(__file__).with_name("config.json"))
    ap.add_argument("--group")
    ap.add_argument("--response", type=Path)
    ap.add_argument("--signal")
    ap.add_argument("--as-of", type=date.fromisoformat)
    args = ap.parse_args()
    config = json.loads(args.config.read_text())
    if args.response:
        if not args.signal or not args.as_of:
            ap.error("--response requires --signal and --as-of")
        output = accept_response(json.loads(args.response.read_text()), config, args.as_of, args.signal, args.group)
    else:
        output = query_plan(config, args.group)
    print(json.dumps(output, indent=2))
