"""Reconcile independently retrieved listing events before generating financial scenarios."""
from datetime import timedelta
from collections import defaultdict
from filter_deals import property_key, number
from publication import current_status, instant, https

def reconcile(properties, observations, scanned_at):
    scanned=instant(scanned_at)
    groups=defaultdict(list)
    errors=[]
    for observation in observations:
        key=property_key(observation)
        if not key or not isinstance(observation.get("status_evidence"),list):
            errors.append({"key":key,"reason":"invalid_listing_observation"})
            continue
        groups[key].extend(observation["status_evidence"])
    output=[]
    seen=set()
    for original in properties:
        p=original.copy()
        key=property_key(p)
        if key not in groups:
            output.append(p)
            continue
        seen.add(key)
        p["status_evidence"]=[*p.get("status_evidence",[]),*groups[key]]
        chosen,error=current_status(p,scanned)
        if error:
            output.append({**p,"conflict":True,"reconciliation_error":error})
            errors.append({"key":key,"reason":error})
            continue
        status=chosen["status"]
        # The independently retrieved event, not search-result order, controls status.
        p.update(status=status,checked_on=instant(chosen["checked_at"]).astimezone(scanned.tzinfo).date().isoformat(),
                 availability_requires_verification=False,status_reconciled=True)
        if https(chosen.get("url")):
            p["source_url"]=chosen["url"]
            if status=="active":
                p["listing_url"]=chosen["url"]
        if status in {"active","private_available"}:
            ask=chosen.get("price")
            if not number(ask) or ask<=0:
                p["conflict"]=True
                errors.append({"key":key,"reason":"current_asking_price_missing"})
            elif ask!=p.get("asking_price"):
                p["prior_asking_price"]=p.get("asking_price")
                p["asking_price"]=ask
                # An old manually priced scenario is not an accepted new offer.
                if p.get("scenarios"):
                    p["superseded_scenarios"]=p.pop("scenarios")
                p["price_changed_reunderwrite"]=True
        recent=[]
        for e in p["status_evidence"]:
            try:
                event,checked=instant(e["event_at"]),instant(e["checked_at"])
                if instant(chosen["event_at"])-timedelta(hours=24)<=event<=instant(chosen["event_at"]) and scanned-timedelta(hours=30)<=checked<=scanned:
                    if type(e.get("bedrooms")) is int and e["bedrooms"]>0:
                        recent.append(e["bedrooms"])
            except (KeyError,ValueError,TypeError,AttributeError):
                continue
        if len(set(recent))>1 or (recent and p.get("bedrooms") not in (None,recent[0])):
            p["conflict"]=True
            errors.append({"key":key,"reason":"bedroom_count_requires_reconciliation"})
        output.append(p)
    for key in groups.keys()-seen:
        errors.append({"key":key,"reason":"observation_has_no_listing"})
    return output,errors
