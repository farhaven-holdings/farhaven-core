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
    insurance_details={}
    insurance_warnings=[]
    if annual is not None:
        insurance_basis="property-specific annual quote or policy; confirm intended use"
        insurance_source=evidence["insurance_source"]
    else:
        model=e["insurance_size_model"]
        coverage=sourced("dwelling_coverage","dwelling_coverage_source")
        above_grade=sourced("above_grade_sqft","above_grade_sqft_source")
        key="dwelling_coverage" if coverage is not None and coverage>0 else "above_grade_sqft"
        samples=[x for x in e["insurance_samples"] if x["city"].casefold()==city and x.get(key,0)>0]
        fallback=len(samples)<model["minimum_paired_samples"]
        if fallback:
            samples=[x for x in e["insurance_samples"] if x["city"]==e["insurance_reference_city"] and x.get(key,0)>0]
            insurance_warnings.append("Insufficient local paired samples; Detroit reference used")
        if key=="dwelling_coverage":
            exposure=coverage
            exposure_basis="sourced dwelling coverage; coverage adequacy must be confirmed"
        elif above_grade is not None and above_grade>0:
            exposure=above_grade
            exposure_basis="sourced above-grade area"
        elif number(p.get("square_feet")) and p["square_feet"]>0:
            exposure=p["square_feet"]
            exposure_basis="provider living area; may include basement"
            insurance_warnings.append("Area definition unverified")
        elif type(p.get("bedrooms")) is int and p["bedrooms"]>0:
            exposure=max(model["fallback_min_sqft"],p["bedrooms"]*model["fallback_sqft_per_bedroom"])
            exposure_basis="estimated area from listed bedrooms; not measured"
            insurance_warnings.append("Actual area unavailable; bedroom-based research proxy")
        else:
            return None
        sample_count=len(samples)
        rate=median(x["annual"]/x[key] for x in samples)
        limits=[min(x[key] for x in samples),max(x[key] for x in samples)]
        if not limits[0]<=exposure<=limits[1]:
            insurance_warnings.append("Outside historical calibration range; obtain quote")
        annual=ceil(max(model["minimum_annual_premium"],rate*exposure)/e["insurance_round_up"])*e["insurance_round_up"]
        insurance_basis=("Detroit fallback" if fallback else "Local")+" historical median premium per "+("dwelling coverage dollar" if key=="dwelling_coverage" else "above-grade square foot")
        insurance_source="config.json expense_model.insurance_samples"
        insurance_details={"exposure":exposure,"exposure_basis":exposure_basis,"rate":round(rate,8),"rate_unit":key,
                           "calibration_range":limits,"sample_ids":[x["id"] for x in samples]}
        insurance_warnings.append("Historical landlord samples; intended use, construction, deductible and coverage require verification")
    return {"monthly_taxes":round(tax/12,2),"monthly_insurance":round(annual/12,2),
            "annual_tax_estimate":round(tax,2),"annual_insurance_estimate":annual,
            "tax_basis":tax_basis,"tax_source":tax_source,"insurance_basis":insurance_basis,
            "insurance_source":insurance_source,"insurance_sample_count":sample_count,
            "insurance_details":insurance_details,"insurance_warnings":insurance_warnings,
            "downside_monthly_insurance":round(annual*e["downside_insurance_multiplier"]/12,2),
            "expense_model_version":e["version"]}
