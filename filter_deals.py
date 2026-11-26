"""Cheap deterministic discovery. Never equate a search tier with qualification."""
from datetime import date
import math
import re

def number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0

def market_for(city, config):
    if not isinstance(city, str):
        return None
    return next((m for m in config["market_groups"].values()
                 if city.strip().casefold() in {c.casefold() for c in m["cities"]}), None)

def property_key(p):
    parts = [p.get(k) for k in ("address", "city", "state", "zip")]
    if not all(isinstance(x, str) and x.strip() for x in parts):
        return None
    words = re.sub(r"[^a-z0-9 ]", " ", parts[0].casefold()).split()
    aliases = {"street":"st", "avenue":"ave", "road":"rd", "drive":"dr",
               "boulevard":"blvd", "court":"ct", "lane":"ln", "place":"pl",
               "north":"n","south":"s","east":"e","west":"w"}
    return "|".join([" ".join(aliases.get(w, w) for w in words)] +
                    [parts[1].strip().casefold(),
                     "mi" if parts[2].strip().casefold() in {"mi","michigan"} else parts[2].strip().casefold(),
                     parts[3].strip().split("-")[0]])

def screen(p, config, as_of):
    def result(status, reason, tier=None):
        return {"status":status, "reason":reason, "price_tier":tier}
    if not property_key(p):
        return result("review", "missing_identity")
    if str(p.get("owner_status", "")).casefold() in {"pass", "closed", "owned"}:
        return result("excluded", "owner_status")
    try:
        age = (as_of - date.fromisoformat(p["checked_on"])).days
    except (KeyError, TypeError, ValueError):
        return result("review", "missing_status_check")
    if not p.get("source_url") or not 0 <= age <= config["listing_max_age_days"]:
        return result("review", "stale_or_unverified_status")
    if p.get("conflict"):
        return result("review", "conflicting_listing")
    status = str(p.get("status", "")).casefold()
    if status in {"sold", "off_market", "withdrawn", "expired"}:
        return result("archived", status)
    if status in {"pending", "contingent", "under_contract"}:
        return result("pending", status)
    if status not in {"active","private_available"}:
        return result("review", "availability_unverified")
    if p["state"].strip().casefold() not in {"mi", "michigan"}:
        return result("excluded", "outside_target_area")
    market = market_for(p["city"], config)
    if market is None:
        if p["city"].casefold() in {c.casefold() for c in config["review_cities"]}:
            return result("review", "market_rate_unverified")
        return result("excluded", "outside_target_area")
    kind = p.get("property_type")
    if kind and re.sub(r"[^a-z]", "", str(kind).casefold()) not in {"singlefamily", "multifamily", "townhouse"}:
        return result("review", "property_type_outside_primary_buy_box")
    beds, price = p.get("bedrooms"), p.get("asking_price")
    if type(beds) is not int or beds < 1 or not number(price) or price == 0:
        return result("review", "missing_beds_or_price")
    if beds < 3:
        return result("review", "below_preferred_bed_count")
    def ceiling(name):
        eligible = [int(n) for n in market[name] if int(n) <= beds]
        return market[name][str(max(eligible))] if eligible else None
    strong, stretch = ceiling("strong"), ceiling("stretch")
    tier = ("strong" if strong is not None and price <= strong else
            "stretch" if stretch is not None and price <= stretch else "outside_hint")
    return result("candidate", "provider_active_requires_verification" if p.get("availability_requires_verification") else "screened", tier)

def filter_listings(properties, config, as_of):
    """Deduplicate conservatively. Contradictory records require reconciliation."""
    groups, output = {}, []
    for p in properties:
        key = property_key(p)
        if key is None:
            output.append({"property":p, **screen(p, config, as_of)})
        else:
            groups.setdefault(key, []).append(p)
    for group in groups.values():
        # A fresh, sourced record supersedes stale historical snapshots. Only
        # conflicting contemporaneous records require quarantine.
        fresh = [p for p in group if p.get("checked_on") == as_of.isoformat() and p.get("source_url")]
        comparable = fresh or group
        newest = max(comparable, key=lambda p: str(p.get("checked_on") or ""))
        fields = ("status", "bedrooms", "asking_price", "legal_paying_beds")
        conflict = any(len({str(p[k]).casefold() for p in comparable
                            if p.get(k) is not None}) > 1 for k in fields)
        if conflict or any(p.get("conflict") for p in comparable):
            newest = {**newest, "conflict":True}
        # Preserve explicit owner decisions when a fresh data feed has none.
        prior_decisions = [p for p in group if str(p.get("owner_status") or "").casefold() not in {"", "new"}]
        exclusions = [p for p in prior_decisions if str(p["owner_status"]).casefold() in {"pass", "closed", "owned"}]
        if exclusions:
            decision = max(exclusions, key=lambda p: str(p.get("owner_status_on") or p.get("checked_on") or ""))
            newest = {**newest, "owner_status":decision["owner_status"]}
        elif prior_decisions and str(newest.get("owner_status") or "").casefold() in {"", "new"}:
            decision = max(prior_decisions, key=lambda p: str(p.get("owner_status_on") or p.get("checked_on") or ""))
            newest = {**newest, "owner_status":decision["owner_status"]}
        output.append({"property":newest, "duplicate_count":len(group)-1,
                       **screen(newest, config, as_of)})
    return output
