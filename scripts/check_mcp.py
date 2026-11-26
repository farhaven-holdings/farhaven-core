"""Real SDK client/server protocol smoke test (no network)."""
import asyncio
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from mcp import Client
from mcp_server import mcp

async def main():
    async with Client(mcp) as client:
        tools=await client.list_tools()
        names={t.name for t in tools.tools}
        assert names=={"business_rules","underwrite","price_rehab","inspect_layout","compare_refinance","evaluate_scan"},names
        result=await client.call_tool("price_rehab",{"items":[{"name":"Flooring","task_id":"lvp_install","unit":"sqft","quantity":200,"evidence_refs":["synthetic-test"]}],"contingency_rate":0})
        assert not result.is_error,result
        assert result.structured_content["total_high"]==700,result
        result=await client.call_tool("evaluate_scan",{"payload":{"properties":[]},"as_of":"2026-11-26"})
        assert not result.is_error,result
        assert result.structured_content["fetched_count"]==0,result
        assert "rows" not in result.structured_content,result
    print("MCP protocol verified: six read-only tools, contractor pricing $700, empty scan")

if __name__=="__main__":
    asyncio.run(main())
