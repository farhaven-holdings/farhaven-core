"""Optional read-only MCP transport. No public listener, secrets, or side effects."""
import json
from pathlib import Path
from datetime import date
from typing import Any
from mcp.server import MCPServer
from analyze_deal import analyze
from analyze_layout import review_layout
from estimate_rehab import estimate_rehab
from refinance import refinance
from run import run
from validate_config import validate_config,validate_catalog

ROOT=Path(__file__).resolve().parent
mcp=MCPServer("Farhaven Core",instructions="Use the deterministic results. Do not invent evidence, claim purchase readiness, publish, or send offers.")

def rules():
    return validate_config(json.loads((ROOT/"config.json").read_text()))

def catalog():
    return validate_catalog(json.loads((ROOT/"rehab_rates.json").read_text()))

@mcp.tool()
def business_rules() -> dict[str,Any]:
    """Retrieve versioned acquisition assumptions and contractor catalog."""
    return {"config":rules(),"rehab_catalog":catalog()}

@mcp.tool()
def underwrite(property_data:dict[str,Any],scenario:dict[str,Any]) -> dict[str,Any]:
    """Calculate one supplied purchase scenario; missing inputs stay missing."""
    return analyze(property_data,scenario,rules())

@mcp.tool()
def price_rehab(items:list[dict[str,Any]],contingency_rate:float) -> dict[str,Any]:
    """Price measured tasks using linked contractor quotes; flag unpriced work."""
    return estimate_rehab(items,catalog(),contingency_rate)

@mcp.tool()
def inspect_layout(property_data:dict[str,Any]) -> dict[str,Any]:
    """Identify layout research cues; does not inspect images or certify capacity."""
    return review_layout(property_data,rules())

@mcp.tool()
def compare_refinance(acquisition:dict[str,Any],exit_terms:dict[str,Any]) -> dict[str,Any]:
    """Calculate bridge and refinance economics using explicitly sourced inputs."""
    return refinance(acquisition,exit_terms,rules())

@mcp.tool()
def evaluate_scan(payload:dict[str,Any],as_of:str,include_rows:bool=False) -> dict[str,Any]:
    """Evaluate normalized records or a Zillow connector response, optionally preview watchlist. No external writes."""
    result=run(payload,rules(),date.fromisoformat(as_of),catalog())
    if not include_rows:
        result.pop("rows",None)
    return result

if __name__=="__main__":
    mcp.run(transport="stdio")
