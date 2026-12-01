"""Deterministic discovery -> underwriting -> candidate-sheet sync.

No LLM is called. The live provider must be an authorized endpoint accepting
`discovery_queries.request` JSON and returning the Zillow-shaped structured
response. Replay uses the same path and never claims fresh external retrieval.
Standalone Sheets transport uses Google OAuth/ADC. Only a test workbook may be
written; Best and outbound messages are intentionally outside this runner.
"""
import argparse, hashlib, json, os, subprocess, sys
from rentcast_discovery import collect as collect_rentcast
from collections import Counter, defaultdict
from datetime import datetime, timezone, date
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import quote, urlencode
from discovery_queries import queries, request, accept_response
from filter_deals import property_key
from run import run
from strategy_comparison import WIDTH, STRATEGY_HEADER
from candidate_sync import plan_candidate_writes, verify_candidate_readback, plan_candidate_finance, verify_finance_readback,verify_strategy_readback
from watchlist_plan import owner_snapshot
from watchlist_sync import batch_requests, cell, at, populated, FINANCE_HEADER

# Frozen historical fixture identifier; never use it as a live write authorization.
TEST_ID='1TWkwM9AneI_1ueeb6y4EbbbkWyQb9m6itDNV60c5Sjw'
MASTER_ID=TEST_ID
SHEETS={'Deals':101,'Financing Options':104,'Scan Log':105}

def now():return datetime.now(timezone.utc).isoformat()
def key(q):return json.dumps(q,sort_keys=True,separators=(',',':'))
def save(path,obj):
    path=Path(path);tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=True));tmp.replace(path)
def http_json(url,token,body=None):
    if not url.startswith('https://'):raise ValueError('HTTPS endpoint required')
    headers={'Accept':'application/json','Content-Type':'application/json','Authorization':'Bearer '+token}
    with urlopen(Request(url,headers=headers,data=None if body is None else json.dumps(body).encode()),timeout=45) as r:return json.load(r)

def collect(config,checkpoint_path,provider=None,max_calls=60,as_of=None):
    """Persist responses after each call; recursively cover each root without widening."""
    path=Path(checkpoint_path); cached=json.loads(path.read_text()) if path.exists() else []
    by_key={key(x['query']):x for x in cached}; props=[]; coverage=[]; pending=list(queries(config));calls=0;regions=defaultdict(list)
    as_of=as_of or datetime.now(timezone.utc).date()
    while pending:
        q=pending.pop(0);k=key(q);x=by_key.get(k)
        if x is not None and date.fromisoformat(x["checked_at"][:10])!=as_of and provider is not None:
            x=None
        if x is None:
            if provider is None or calls>=max_calls:
                coverage.append({'query':q,'status':'missing_checkpoint'});regions[q['region']].append('missing_checkpoint');continue
            calls+=1
            try:
                response=provider(request(q,config));body=response.get('structuredContent',response)
                x={'query':q,'results':body['results'],'total':body.get('resultCounts',{}).get('totalMatchingCount'),'checked_at':now()}
                by_key[k]=x;save(path,list(by_key.values()))
            except Exception as exc:
                coverage.append({'query':q,'status':'provider_error','error':type(exc).__name__});regions[q['region']].append('provider_error');continue
        checked=date.fromisoformat(x['checked_at'][:10]);v=accept_response(q,{'results':x['results'],'resultCounts':{'totalMatchingCount':x['total']}},config,checked)
        coverage.append({k:v[k] for k in ('query','status','returned','accepted','rejected','reported_total')})
        if v['children']:
            pending[:0]=v['children'];continue
        status=v['status'] if checked==as_of else 'stale_checkpoint'
        regions[q['region']].append(status);props.extend(v['properties'])
    source=[]
    for m in config['market_groups'].values():
        for city in m['cities']:
            reg=m.get('discovery_zips',[city]);states=[s for r in reg for s in regions[r]]
            source.append({'city':city,'status':'provider_complete' if states and all(s=='provider_complete' for s in states) else 'incomplete'})
    return props,coverage,source,calls

def make_snapshot(deals,best,finance,read_at=None):
    return {'deals_identity':[r[:5] for r in deals],'deals_status':[r[68:70] for r in deals],
            'best':[best[0]]+[r for r in best[1:] if at(r,16)],'deals_grid':deals,'finance_grid':finance,
            'read_at':read_at or now(),'complete_ranges':True}

def build(config,props,coverage,source,snapshot,scanned_at):
    as_of=date.fromisoformat(scanned_at[:10]);ids,owners=owner_snapshot(snapshot['deals_identity'],snapshot['deals_status'],snapshot['best'],snapshot['read_at'],scanned_at)
    props=[dict(p,owner_status=owners.get(property_key(p),'New')) for p in props]
    result=run({'properties':props,'source_coverage':source,'run_auxiliary':False,'owner_input_snapshot':snapshot},config,as_of)
    plan=plan_candidate_writes(result,config,snapshot,scanned_at)
    if not plan['ready']:raise ValueError(plan['reason'])
    plan_candidate_finance(plan,result,snapshot)
    plan['coverage']=coverage;plan['stage_counts']=dict(Counter(x['stage'] for x in result['candidate_ledger']))
    return result,plan

def validation_input(result, scanned_at, snapshot=None):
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

def run_validator(result,scanned_at,out,validator,snapshot=None):
    save(out/'validation-input.json',validation_input(result,scanned_at,snapshot))
    if not validator.is_file():raise ValueError('Publication validator missing; no Best publication allowed')
    proc=subprocess.run([sys.executable,str(validator),str(out/'validation-input.json'),'--out',str(out/'validated.json')],check=False)
    if proc.returncode:raise ValueError('Independent validator failed')
    return json.loads((out/'validated.json').read_text())

def verify(plan,deals,finance):
    verify_candidate_readback(plan,deals)
    verify_finance_readback(plan,finance)
    return verify_strategy_readback(plan,finance)

class GoogleSheets:
    """Direct authorized API transport; never uses a ChatGPT tool or model."""
    def __init__(self,spreadsheet_id,token):
        if spreadsheet_id!=MASTER_ID:raise ValueError('Only canonical master readback allowed; retired workbooks are not targets')
        self.base='https://sheets.googleapis.com/v4/spreadsheets/'+spreadsheet_id;self.token=token
    def values(self,r,render='UNFORMATTED_VALUE'):
        return http_json(self.base+'/values/'+quote(r,safe='')+'?'+urlencode({'valueRenderOption':render}),self.token).get('values',[])
    @staticmethod
    def pad(rows,n,width):return [(list(r)+[None]*width)[:width] for r in rows]+[[None]*width for _ in range(max(0,n-len(rows)))]
    def snapshot(self):
        # Read the installed owner-input extension without assuming it exists on legacy sheets.
        meta=http_json(self.base+'?'+urlencode({'fields':'sheets(properties(title,gridProperties(rowCount,columnCount))'}),self.token)
        deal_grid=next((s["properties"]["gridProperties"] for s in meta.get("sheets",[]) if s["properties"]["title"]=="Deals"),{})
        rows=deal_grid.get("rowCount")
        width=deal_grid.get("columnCount")
        if type(rows) is not int or not 2<=rows<=20000 or type(width) is not int or not 70<=width<=76:
            raise ValueError("Deals grid capacity/schema unsupported; never truncate a snapshot")
        end={70:"BR",71:"BS",72:"BT",73:"BU",74:"BV",75:"BW",76:"BX"}[width]
        deals=self.pad(self.values('Deals!A1:'+end+str(rows),'FORMULA'),rows,width)
        best=self.pad(self.values("'BEST OPPORTUNITIES'!A4:P150"),147,16)
        finance=self.pad(self.values("'Financing Options'!A1:W200",'FORMULA'),200,23)
        sn=make_snapshot(deals,best,finance)
        options=next((s["properties"]["gridProperties"] for s in meta.get("sheets",[]) if s["properties"]["title"]=="Financing Options"),None)
        if options and options["columnCount"]>=WIDTH:
            rows=options["rowCount"]
            if rows>5000:raise ValueError("Strategy grid exceeds supported snapshot limit")
            grid=self.pad(self.values("'Financing Options'!A1:AN"+str(rows),'FORMULA'),rows,WIDTH)
            if tuple(grid[0][23:])==STRATEGY_HEADER:sn["strategy_grid"]=grid
            elif any(v not in (None,"") for v in grid[0][23:]):raise ValueError("Unknown finance extension schema")
        return sn
    def apply(self,requests):
        raise PermissionError('Master is in shadow acceptance mode; native live writes disabled')
    def readback(self):
        sn=self.snapshot()
        rows=len(sn["strategy_grid"]) if "strategy_grid" in sn else 200
        cols="AN" if "strategy_grid" in sn else "W"
        deals=sn["deals_grid"]
        end={70:"BR",71:"BS",72:"BT",73:"BU",74:"BV",75:"BW",76:"BX"}[len(deals[0])]
        return self.values('Deals!A1:'+end+str(len(deals))),self.values("'Financing Options'!A1:"+cols+str(rows))
    def log(self,values):
        return self.apply([{'appendCells':{'sheetId':SHEETS['Scan Log'],'rows':[{'values':[{'userEnteredValue':{'numberValue':v} if type(v) in (int,float) else {'stringValue':str(v)}} for v in values]}],'fields':'userEnteredValue'}}])

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--checkpoint',type=Path,required=True);p.add_argument('--snapshot',type=Path);p.add_argument('--out',type=Path,required=True);p.add_argument('--config',type=Path,default=Path(__file__).with_name('config.json'));p.add_argument('--provider-url');p.add_argument('--rentcast-ledger',type=Path);p.add_argument('--rentcast-cycle');p.add_argument('--max-calls',type=int);p.add_argument('--spreadsheet-id',default=TEST_ID);p.add_argument('--write',action='store_true');p.add_argument('--as-of');p.add_argument('--validator',type=Path,default=Path(__file__).with_name('scripts')/'validate_watchlist.py');a=p.parse_args()
    if a.write:raise SystemExit('Former test workbook is now master; live writes disabled during shadow acceptance')
    c=json.loads(a.config.read_text());d=date.fromisoformat(a.as_of) if a.as_of else datetime.now(timezone.utc).date()
    provider=None
    if a.provider_url and a.rentcast_ledger:raise SystemExit('Select exactly one live provider')
    if a.rentcast_ledger and (not a.rentcast_cycle or a.max_calls is None or not os.environ.get('RENTCAST_API_KEY')):raise SystemExit('RentCast requires cycle, explicit max calls and API key; no requests made')
    if a.provider_url:
        token=os.environ.get('FARHAVEN_LISTING_API_TOKEN');
        if not token:raise SystemExit('FARHAVEN_LISTING_API_TOKEN required for authorized provider')
        provider=lambda args:http_json(a.provider_url,token,args)
    if a.write and a.snapshot:raise SystemExit('Live write requires freshly read native snapshot')
    client=None
    if not a.snapshot:
        token=os.environ.get('GOOGLE_SHEETS_ACCESS_TOKEN')
        if not token:
            try:
                import google.auth
                from google.auth.transport.requests import Request as AuthRequest
                credentials,_=google.auth.default(scopes=['https://www.googleapis.com/auth/spreadsheets']);credentials.refresh(AuthRequest());token=credentials.token
            except Exception:raise SystemExit('Configure Google Sheets OAuth/ADC, or use --snapshot for offline plan')
        client=GoogleSheets(a.spreadsheet_id,token)
    if a.rentcast_ledger:
        props,coverage,source,calls=collect_rentcast(c,a.checkpoint,a.rentcast_ledger,a.rentcast_cycle,a.max_calls,d)
    else:
        props,coverage,source,calls=collect(c,a.checkpoint,provider,a.max_calls if a.max_calls is not None else 60,d)
    snapshot=client.snapshot() if client else json.loads(a.snapshot.read_text());scanned=now()
    if d.isoformat()!=scanned[:10]:raise SystemExit('Replay date differs from current UTC date; do not relabel as current')
    result,plan=build(c,props,coverage,source,snapshot,scanned);requests=batch_requests(plan,SHEETS,snapshot)
    a.out.mkdir(parents=True,exist_ok=True)
    save(a.out/'result.json',result);save(a.out/'plan.json',plan);save(a.out/'requests.json',requests)
    validated=run_validator(result,scanned,a.out,a.validator,snapshot)
    if a.write:
        current=client.snapshot();req=batch_requests(plan,SHEETS,current)
        if req:client.apply(req)
        verify(plan,*client.readback())
        client.log([d.isoformat(),'Core candidate scan','Candidate sync verified','Configured listing provider','Not checked',len(plan['expected_candidates']),0,0,0,0,'',f'Queries: {len(coverage)}; provider complete: {result["coverage_report"]["provider_coverage_complete"]}; retained: {len(plan["retained_existing"])}; validator quarantined: {len(validated["quarantine"])}; Best unchanged.'])
        # Independent publication validator remains required before any Best mutation.
        print('Candidate write and readback verified')
    print(json.dumps({'calls':calls,'received':len(props),'unique':len(result['candidate_ledger']),'new':len(plan['expected_candidates']),'retained':len(plan['retained_existing']),'stages':plan['stage_counts'],'coverage':result['coverage_report'],'writes':len(requests),'best_written':False}))
if __name__=='__main__':main()
