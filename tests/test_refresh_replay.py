import unittest
from copy import deepcopy
from test_pipeline import CONFIG,TODAY,prop
from test_publication import STAMP,STATUS,URL
from test_candidate_sync import CandidateSyncTests
from watchlist_sync import FINANCE_HEADER
from candidate_sync import plan_candidate_writes,plan_candidate_finance,verify_candidate_readback,verify_finance_readback
from run import run
from replay_smoke import replay

class RefreshReplayTests(unittest.TestCase):
    def apply(self,sn,plan):
        for u in plan["updates"]:
            grid=sn["deals_grid"] if u["sheet"]=="Deals" else sn["financing_values"]
            grid[u["row"]-1][u["column"]-1]=u["value"]
        sn["deals_identity"]=[r[:5] for r in sn["deals_grid"]]
        sn["deals_status"]=[r[68:70] for r in sn["deals_grid"]]

    def test_refresh_existing_same_id_status_and_finance_then_idempotent(self):
        sn=CandidateSyncTests().snapshot()
        sn["deals_grid"][0][68:70]=sn["deals_status"][0]
        sn["deals_grid"][1][68:70]=sn["deals_status"][1]
        sn["financing_values"]=[list(FINANCE_HEADER)]+[[""]*23 for _ in range(12)]
        p=prop(address="505 Forest St",city="Wyandotte",zip="48192",asking_price=189900,listing_url=URL,square_feet=2378)
        r=run({"properties":[p],"run_auxiliary":False},CONFIG,TODAY)
        a=plan_candidate_finance(plan_candidate_writes(r,CONFIG,sn,STAMP),r,sn)
        self.apply(sn,a)
        e=a["expected_candidates"][0];row=sn["deals_grid"][e["row"]-1];row[69]="Interested"
        sn["deals_status"]=[r[68:70] for r in sn["deals_grid"]]
        enriched={**p,"condition_notes":"Gutted to the studs","condition_source":URL,"evidence_observed_on":TODAY.isoformat()}
        r=run({"properties":[enriched],"run_auxiliary":False},CONFIG,TODAY)
        b=plan_candidate_finance(plan_candidate_writes(r,CONFIG,sn,STAMP),r,sn)
        self.assertEqual(len(b["refreshed_existing"]),1)
        self.assertEqual(b["expected_candidates"][0]["id"],e["id"])
        self.assertEqual(b["expected_candidates"][0]["owner_status"],"Interested")
        self.assertEqual(b["expected_finance"][0]["row"],a["expected_finance"][0]["row"])
        self.assertEqual(b["expected_finance"][0]["selection"],"REVIEW ONLY")
        self.assertFalse(any(u["sheet"]=="Deals" and u["column"] in {1,70} for u in b["updates"]))
        self.apply(sn,b)
        c=plan_candidate_finance(plan_candidate_writes(r,CONFIG,sn,STAMP),r,sn)
        self.assertFalse(c["updates"])
        # Independently simulate rendered values for readback integrity.
        for v in b["expected_candidates"]:
            row=sn["deals_grid"][v["row"]-1];row[28],row[30],row[31]=v["cash"],v["cf"],v["coc"]
        for v in b["expected_finance"]:
            row=sn["financing_values"][v["row"]-1];row[14],row[16],row[17]=v["cash"],v["cf"],v["coc"]
        self.assertTrue(verify_candidate_readback(b,sn["deals_grid"]))
        self.assertTrue(verify_finance_readback(b,sn["financing_values"]))

    def test_replay_keeps_all_58_and_does_not_publish_historical_input(self):
        r=replay()
        self.assertEqual(r["count"],58)
        self.assertEqual(r["validated_counts"]["shortlisted"],0)
        rows={x["address"]:x for x in r["rows"]}
        self.assertGreater(rows["505 Forest St"]["new_rehab"],10000)
        self.assertEqual(rows["17410 Toepfer Dr"]["new_rent"],1800)
        self.assertEqual(rows["7335 Wiegand Blvd"]["new_rent"],3000)
        for address in ["505 Forest St","16643 Cruse St","16583 Stoepel St","17410 Toepfer Dr","14760 Cornell St","9339 Oak St","14658 Ziegler St","16409 Owen Ave"]:
            self.assertEqual(rows[address]["stage"],"execution_risk_review",address)
        for address in ["14760 Cornell St","9339 Oak St","14658 Ziegler St"]:
            self.assertIn("auction_or_restricted_funding_review",rows[address]["blocks"])
