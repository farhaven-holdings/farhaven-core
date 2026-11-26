"""Source-ranked local expense estimates. No seller-tax extrapolation or purchase-price insurance ratio."""
from statistics import median
from math import ceil
from filter_deals import number

def estimate_expenses(p,config):
    e=config["expense_model"]
    city=p.get("city","").strip().casefold()
    if city=="brownstown township": city="brownstown"
    rates=e["city_nonhomestead_mills"].get(city)
    evidence=p.get("expense_evidence") or {}
    if not isinstance(evidence,dict): raise ValueError("expense_evidence must be an object")
    def sourced(key,source):
        value=evidence.get(key)
        if value is None: return None
        if not number(value) or not evidence.get(source): raise ValueError("Invalid or unsourced "+key)
        return value
    tax=sourced("annual_post_transfer_tax","tax_source")
    sev=sourced("sev","sev_source")
    market=sourced("market_value","market_value_source")
    assessments=sourced("annual_flat_assessments","assessments_source")
    if tax is not None:
        tax_basis="property-specific prospective annual tax; includes assessments as supplied"
        tax_source=evidence["tax_source"]
    elif rates:
        district=evidence.get("school_district")
        if district is not None and district not in rates: raise ValueError("Unknown school district for city")
        mills=rates[district] if district else max(rates.values())
        value=sev if sev is not None else (market if market is not None else p["asking_price"])*e["assessment_fraction"]
        tax=value*mills/1000*(1+e["administration_fraction"])+(assessments or 0)
        tax_basis=("sourced SEV" if sev is not None else "sourced market-value proxy" if market is not None else "asking-price market-value proxy")+("; exact district" if district else "; highest city district rate")+("; flat assessments unknown" if assessments is None else "; supplied flat assessments included")
        tax_source=e["millage_source"]
    else:
        return None
    annual=sourced("annual_insurance","insurance_source")
    sample_count=0
    if annual is not None:
        insurance_basis="property-specific annual quote or policy; confirm intended use"
        insurance_source=evidence["insurance_source"]
    else:
        samples=[x["annual"] for x in e["insurance_samples"] if x["city"].casefold()==city]
        if len(samples)<e["minimum_city_insurance_samples"]:
            samples=[x["annual"] for x in e["insurance_samples"] if x["city"]==e["insurance_reference_city"]]
            insurance_basis="Detroit fallback median; insufficient local annual samples"
        else:
            insurance_basis="local historical annual insurance median"
        sample_count=len(samples)
        annual=ceil(median(samples)/e["insurance_round_up"])*e["insurance_round_up"]
        insurance_source="config.json expense_model.insurance_samples"
    return {"monthly_taxes":round(tax/12,2),"monthly_insurance":round(annual/12,2),
            "annual_tax_estimate":round(tax,2),"annual_insurance_estimate":annual,
            "tax_basis":tax_basis,"tax_source":tax_source,"insurance_basis":insurance_basis,
            "insurance_source":insurance_source,"insurance_sample_count":sample_count,
            "downside_monthly_insurance":round(annual*e["downside_insurance_multiplier"]/12,2),
            "expense_model_version":e["version"]}
