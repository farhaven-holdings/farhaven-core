import copy,json,unittest
from datetime import date,datetime,timezone
from pathlib import Path
from section8_enrichment import fresh_search,comp_set,estimate
from section8_validate import validate
from section8_underwriting import scan
from filter_deals import property_key
from test_section8 import property,evidence,POLICY,DAY,NOW
CONFIG=json.loads((Path(__file__).resolve().parents[1]/'config.json').read_text())
class EnrichmentTests(unittest.TestCase):
    def test_search_not_direct_verification(self):
        p=property();p['status_evidence']=[];p['listing_url']='https://www.zillow.com/homedetails/test/1_zpid/'
        p['search_observation']=dict(status='active',source='Zillow connector search',url=p['listing_url'],ask=p['asking_price'],property_key=property_key(p),observed_on=DAY.isoformat(),observed_at=NOW.isoformat())
        self.assertTrue(fresh_search(p,DAY,NOW));r=scan([p],{property_key(p):evidence()},POLICY,DAY,NOW)
        self.assertEqual(r['records'][0]['status'],'modeled_pass_needs_proof');self.assertIn('direct_availability_not_verified',r['records'][0]['blockers'])
        p['search_observation']['ask']=1;self.assertFalse(fresh_search(p,DAY,NOW))
    def test_real_comp_filters_and_unknown_scope(self):
        p=property();p.update(bedrooms=3,square_feet=1000,geo=[42.4,-83.2]);comps=[]
        for i in range(4):
            comps.append({**p,'address':str(200+i)+' Test St','listing_url':'https://www.zillow.com/homedetails/test/'+str(i),'asking_price':1500+i*100,'observed_at':NOW.isoformat(),'kind':'rent'})
        comps.append({**comps[0],'address':'999 Wrong St','bedrooms':7,'asking_price':5000})
        e=estimate(p,comps,CONFIG,DAY,NOW);self.assertEqual(len(e['rent_comps']),4);self.assertLess(e['rent'],1700);self.assertEqual(e['rehab'],25000);self.assertNotIn('lender',e)
    def test_independent_audit_catches_tampered_financials(self):
        p=property();e=evidence();r=scan([p],{property_key(p):e},POLICY,DAY,NOW);self.assertTrue(validate(r,{property_key(p):e},POLICY)['approved']);r['records'][0]['alternatives'][0]['stress']['net_cf']+=10;self.assertFalse(validate(r,{property_key(p):e},POLICY)['approved'])
    def test_cost_basis_cap(self):
        p=property();e=evidence();e['lender']['cost_basis_cap']=True;r=scan([p],{property_key(p):e},POLICY,DAY,NOW);a=next(x for x in r['records'][0]['alternatives'] if x['strategy']=='cash_brrrr');self.assertLessEqual(a['expected']['loan'],p['asking_price']+e['rehab']);self.assertFalse(a['pass'])
