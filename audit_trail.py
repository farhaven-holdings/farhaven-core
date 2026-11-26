"""Reproducible per-scenario audit records. The spreadsheet is a view, not the engine."""
import hashlib
import json
from copy import deepcopy
from filter_deals import property_key

def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()

def calculation_record(p,scenario,result,config,catalog,as_of,expense_estimate=None):
    # Only inputs used by the calculation; retain explicit evidence rather than invent a quote.
    property_inputs={k:deepcopy(p[k]) for k in ("address","city","state","zip","unit","asking_price","bedrooms","legal_paying_beds","estimated_paying_beds","legal_paying_residents","legal_capacity_source","square_feet","expense_evidence") if k in p}
    inputs={"property":property_inputs,"scenario":deepcopy(scenario)}
    basis=deepcopy(expense_estimate) if expense_estimate is not None else {
        "tax_basis":"explicit scenario amount; source not established by calculator",
        "insurance_basis":"explicit scenario amount; source not established by calculator"}
    record={"schema_version":1,"as_of":as_of.isoformat(),"property_key":property_key(p),
            "config_version":config["version"],"config_hash":fingerprint(config),
            "catalog_version":catalog["version"],"catalog_hash":fingerprint(catalog),
            "inputs":inputs,"expense_basis":basis,"results":deepcopy(result)}
    record["calculation_id"]=fingerprint(record)
    return record

def sheet_evidence(record,url):
    basis=record["expense_basis"]
    return ("Core "+record["config_version"]+" | "+record["calculation_id"][:16]+
            " | Taxes: "+basis.get("tax_basis","explicit input")+
            " | Insurance: "+basis.get("insurance_basis","explicit input")+
            " | "+url)
