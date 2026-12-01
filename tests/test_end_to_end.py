import json, tempfile, unittest
from copy import deepcopy
from datetime import date, datetime, timezone
from pathlib import Path
from end_to_end import collect,build,make_snapshot,verify,validation_input
from discovery_queries import queries,request
from rentcast_discovery import parameters,collect as rentcast_collect
from watchlist_sync import DEALS_FORMULA_COLUMNS, FINANCE_HEADER
from test_audit_sync import full_snapshot
from test_pipeline import CONFIG

class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.config=deepcopy(CONFIG)
        self.config['market_groups']={'macomb':self.config['market_groups']['macomb']}
        self.config['market_groups']['macomb']['cities']=['Warren']
        self.config['market_groups']['macomb']['stretch']={'4':135000}
        self.config['discovery']={'price_tier':'stretch','minimum_price':0,'provider_cap':100,'max_split_depth':12,'property_types':['singleFamily','multiFamily','townhome']}
        self.today=datetime.now(timezone.utc).date()
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'checkpoint.json'
    def result(self):
        return {'type':'property','result':{'formattedAddress':{'line1':'123 Sample St','city':'Warren','stateOrProvince':'MI','postalCode':'48089'},'bedroomCount':4,'bathroomCount':2,'livingAreaSquareFeet':1200,'homeType':'singleFamily','price':{'filteredPrice':120000},'homeDetailsPageUrl':'https://www.zillow.com/homedetails/123-Sample-St-Warren-MI-48089/123_zpid/'}}
    def snapshot(self):
        sn=full_snapshot();sn['read_at']=datetime.now(timezone.utc).isoformat();sn['finance_grid']=[list(FINANCE_HEADER)]+[['']*23 for _ in range(10)]
        for _ in range(10):
            r=['']*70
            for c in DEALS_FORMULA_COLUMNS:r[c-1]='=IF(TRUE,0,"")'
            sn['deals_grid'].append(r)
        sn['deals_grid'][0][68:70]=sn['deals_status'][0];sn['deals_grid'][1][68:70]=sn['deals_status'][1]
        sn['deals_identity']=[r[:5] for r in sn['deals_grid']];sn['deals_status']=[r[68:70] for r in sn['deals_grid']];return sn
    def test_exact_discovery_and_resume(self):
        calls=[]
        def provider(args):
            calls.append(args);return {'results':[self.result()],'resultCounts':{'totalMatchingCount':1}}
        props,cov,source,n=collect(self.config,self.path,provider,4,self.today)
        self.assertEqual((len(props),n),(1,1));self.assertEqual(source[0]['status'],'provider_complete')
        f=calls[0]['request']['propertyFiltersRequest'];self.assertEqual(f['bedrooms'],{'min':4});self.assertEqual(f['salePrice'],{'min':0,'max':135000})
        self.assertEqual(collect(self.config,self.path,provider,4,self.today)[3],0)
    def test_capped_response_subdivision(self):
        calls=[];self.config['discovery']['provider_cap']=2
        def provider(args):
            p=args['request']['propertyFiltersRequest']['salePrice'];calls.append(p)
            if len(calls)==1:return {'results':[self.result(),self.result()],'resultCounts':{'totalMatchingCount':3}}
            rows=[self.result()] if p['min']<=120000<=p['max'] else []
            return {'results':rows,'resultCounts':{'totalMatchingCount':len(rows)}}
        props,cov,source,n=collect(self.config,self.path,provider,4,self.today)
        self.assertEqual(n,3);self.assertEqual(len(props),1);self.assertEqual(calls[1]['max']+1,calls[2]['min']);self.assertEqual(source[0]['status'],'provider_complete')
    def test_build_base_and_finance_and_repeat(self):
        props,cov,source,n=collect(self.config,self.path,lambda _: {'results':[self.result()],'resultCounts':{'totalMatchingCount':1}},4,self.today)
        sn=self.snapshot();stamp=datetime.now(timezone.utc).isoformat();r,p=build(self.config,props,cov,source,sn,stamp)
        self.assertEqual(len(p['expected_candidates']),1);self.assertEqual(len(p['expected_finance']),1)
        self.assertFalse(any(u['sheet']=='Deals' and u['column']==15 for u in p['updates']))
        for u in p['updates']:
            grid=sn['deals_grid'] if u['sheet']=='Deals' else sn['finance_grid'];grid[u['row']-1][u['column']-1]=u['value']
        for x in p['expected_candidates']:
            row=sn['deals_grid'][x['row']-1];row[28],row[30],row[31]=x['cash'],x['cf'],x['coc']
        for x in p['expected_finance']:
            row=sn['finance_grid'][x['row']-1];row[14],row[16],row[17]=x['cash'],x['cf'],x['coc']
        self.assertTrue(verify(p,sn['deals_grid'],sn['finance_grid']))
        sn['deals_identity']=[r[:5] for r in sn['deals_grid']];sn['deals_status']=[r[68:70] for r in sn['deals_grid']]
        _,p2=build(self.config,props,cov,source,sn,stamp);self.assertEqual(p2['updates'],[])
        self.assertEqual(validation_input(r,stamp)['properties'][0]['status_evidence'],[])
    def test_rentcast_budget_and_exact_query(self):
        q=queries(self.config)[0];p=parameters(q,self.config,0);self.assertEqual(p['bedrooms'],'4:*');self.assertEqual(p['price'],'0:135000')
        ledger=self.path.with_name('budget.json');ledger.write_text(json.dumps({'billing_cycle':'test','remaining_calls':1}));calls=[]
        def fake(q,c,o,d):
            calls.append(o);return {'properties':[],'returned':0,'total':0}
        _,_,source,n=rentcast_collect(self.config,self.path,ledger,'test',1,self.today,fake)
        self.assertEqual(n,1);self.assertEqual(source[0]['status'],'provider_complete');self.assertEqual(json.loads(ledger.read_text())['remaining_calls'],0)
        self.assertEqual(rentcast_collect(self.config,self.path,ledger,'test',1,self.today,fake)[3],0)

    def test_native_snapshot_reads_entire_deals_grid_and_bx(self):
        from unittest.mock import patch
        from end_to_end import GoogleSheets, MASTER_ID
        metadata={"sheets":[{"properties":{"title":"Deals","gridProperties":{"rowCount":1355,"columnCount":76}}}]}
        calls=[]
        def values(r,render="UNFORMATTED_VALUE"):
            calls.append((r,render))
            return []
        client=GoogleSheets(MASTER_ID,"test")
        with patch("end_to_end.http_json",return_value=metadata), patch.object(client,"values",side_effect=values):
            snap=client.snapshot()
            self.assertEqual(len(snap["deals_grid"]),1355)
            self.assertEqual(len(snap["deals_grid"][0]),76)
            self.assertIn(("Deals!A1:BX1355","FORMULA"),calls)
            client.readback()
            self.assertIn(("Deals!A1:BX1355","UNFORMATTED_VALUE"),calls)
