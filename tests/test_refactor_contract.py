"""Behavior-preservation contract for the shared validation boundary.

The pinned hashes are Git blob IDs from pre-refactor main. Do not refresh
these to make a failing test pass: changes require explicit rule review.
"""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from filter_deals import property_key
from watchlist_plan import owner_snapshot
from run import run
from end_to_end import make_snapshot, save
import end_to_end
import prepare_run
import validation_boundary as boundary

ROOT = Path(__file__).resolve().parents[1]
BASELINE = {
    "scripts/validate_watchlist.py": "dd870f57de5a18936fbb114f9995bbc63f1d4d99",
    "rehab_rates.json": "0b4b5d5e24f2917e58d945fb981faa339711faf4",
    "config.json": "01cc233bf6a1d80bbe521262bb065bfe0c6eb0cd",
    "scenarios.py": "65588231400e2c6a1da4a7256b3e39901610632e",
    "analyze_deal.py": "55a8889bd58d6bf32e170447e01dc914826d83aa",
    "preliminary_screen.py": "0dec49e4477255c95b3bb81343ca243f86962370",
    "expense_model.py": "90efb2a40e4af5f5e4c474176c8b5c5bdb699d41",
    "core_rankings.py": "3e997152e640fdcf697101fd951887ceb56998ea",
    "filter_deals.py": "7d1025487e54ba3aa6c6a874af90bcec2b8fa97b",
    "publication.py": "960a5fc74fedd6555a6a3b6858a45aa76a213ae0",
    "strategy_comparison.py": "f6589e376eba975f082b0027b3f3195de998588a",
    "refinance.py": "4d5ab17539a432c0b44da997ced231ec18f6a457",
    "execution_risk.py": "5904f603ff86898c732e97622410185d35b4504d",
    "watchlist_plan.py": "74dcf11e8075ecccfc0677c7712a2f582d1327d7",
    "candidate_sync.py": "1604cf25143728331e8f5a8136d6df57b05c73d5",
    "watchlist_sync.py": "c65176a37da8972c8f7ec827e410cb516fe7e577",
    "dashboard/Code.gs": "4d3b86f35cdf1460addb741bcc08d1a96d08b662",
    "run.py": "799a02926c85d4e01337b1e14b3dbb5d27c0e662"
}

# Frozen pre-refactor implementation; test oracle only, never production.
def baseline_validation_input(result, scanned_at, snapshot=None):
    records=[]
    ids,owners=owner_snapshot(snapshot['deals_identity'],snapshot['deals_status'],snapshot['best'],snapshot['read_at'],scanned_at) if snapshot else ({},{})
    # Use the same selected scenario as the publication planner when available.
    selected={x['key']:x['scenario'] for x in result.get('watchlist_preview',{}).get('publish_best',[])}
    for x in result['candidate_ledger']:
        if not x['key']:continue
        s=selected.get(x['key'],x['best_scenario']);f={}
        if s:
            f={'purchase_price':s['price'],'rehab':s['rehab'],'closing_holding':s['closing_costs']+s['holding_costs']+s['other_upfront'],'holding_costs':s['holding_costs'],'monthly_owner_rent':s['owner_rent'],'annual_taxes':s['monthly_taxes']*12,'annual_insurance':s['monthly_insurance']*12,'monthly_other_owner_costs':s['monthly_other_costs'],'reserves_fraction':s['reserve_rate'],'loan_amount':s['loan_amount'],'annual_loan_interest_fraction':s['annual_interest_rate'],'loan_term_months':s['loan_term_years']*12 if s['loan_amount'] else 360,'lender_name':'Illustrative DSCR','lender_minimum_loan':75000,'lender_terms_verified':False,'seller_terms_accepted':False,'rent_evidence':'illustrative_40pct_share','photo_review':'not_reviewed','strategy':s['funding'],'claimed_cash_needed':s['cash_invested'],'claimed_net_monthly':s['net_monthly_cash_flow'],'claimed_coc':s['cash_on_cash']}
        records.append({'id':ids.get(x['key'],'CORE-'+hashlib.sha256(x['key'].encode()).hexdigest()[:16].upper()),'address':x['address'],'owner_status':owners.get(x['key'],x['owner_status']),'listing_url':x['listing_url'],'ask_price':x['asking_price'],'status_evidence':x.get('status_evidence',[]),'execution_risk':x['execution_risk'],'financials':f})
    return {'scanned_at':scanned_at,'properties':records}

def baseline_run_validator(result,scanned_at,out,validator,snapshot=None):
    save(out/'validation-input.json',baseline_validation_input(result,scanned_at,snapshot))
    if not validator.is_file():raise ValueError('Publication validator missing; no Best publication allowed')
    proc=subprocess.run([sys.executable,str(validator),str(out/'validation-input.json'),'--out',str(out/'validated.json')],check=False)
    if proc.returncode:raise ValueError('Independent validator failed')
    return json.loads((out/'validated.json').read_text())


class RefactorContract(unittest.TestCase):
    def test_rule_files_unchanged(self):
        for name, expected in BASELINE.items():
            with self.subTest(file=name):
                raw = (ROOT / name).read_bytes()
                actual = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
                self.assertEqual(actual, expected)

    def test_legacy_imports_delegate(self):
        self.assertIs(end_to_end.validation_input, boundary.validation_input)
        self.assertIs(end_to_end.run_validator, boundary.run_validator)
        self.assertIs(prepare_run.validation_input, boundary.validation_input)

    def test_replay_validation_matches_pre_refactor(self):
        fixture = json.loads((ROOT / "tests/fixtures/smoke_2026-11-26.json").read_text())
        config = json.loads((ROOT / "config.json").read_text())
        stamp = fixture["as_of"] + "T16:30:00-05:00"
        result = run({"properties": fixture["properties"], "run_auxiliary": False},
                     config, date.fromisoformat(fixture["as_of"]))
        self.assertEqual(len(result["candidate_ledger"]), 58)
        raw = json.loads((ROOT / "tests/fixtures/test_workbook_snapshot_2026-11-26.json").read_text())
        snapshot = make_snapshot(raw["deals"], raw["best"], raw["finance"], stamp)
        for snap in (None, snapshot):
            with self.subTest(snapshot=snap is not None):
                self.assertEqual(boundary.validation_input(result, stamp, snap),
                                 baseline_validation_input(result, stamp, snap))
                with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
                    validator = ROOT / "scripts/validate_watchlist.py"
                    expected = baseline_run_validator(result, stamp, Path(a), validator, snap)
                    actual = boundary.run_validator(result, stamp, Path(b), validator, snap)
                    self.assertEqual(actual, expected)
                    self.assertEqual((Path(a)/"validation-input.json").read_bytes(),
                                     (Path(b)/"validation-input.json").read_bytes())
                    self.assertFalse(actual["publish_best"])
                    self.assertFalse(actual["publish_email"])

    def test_missing_validator_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                boundary.run_validator({"candidate_ledger": []}, "2026-11-26T16:30:00-05:00",
                                       Path(d), Path(d)/"missing.py")
