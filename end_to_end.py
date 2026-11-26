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
from candidate_sync import plan_candidate_writes, verify_candidate_readback
from watchlist_plan import owner_snapshot
from watchlist_sync import batch_requests, cell, at, populated, FINANCE_HEADER

TEST_ID='1TWkwM9AneI_1ueeb6y4EbbbkWyQb9m6itDNV60c5Sjw'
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
    result=run({'properties':props,'source_coverage':source,'run_auxiliary':False},config,as_of)
    plan=plan_candidate_writes(result,config,snapshot,scanned_at)
    if not plan['ready']:raise ValueError(plan['reason'])
    finance=snapshot['finance_grid']
    if tuple(finance[0])!=FINANCE_HEADER:raise ValueError('Financing header changed')
    available=[i for i,r in enumerate(finance[1:],2) if i<=200 and not any(populated(v) for c,v in enumerate(r,1) if c not in {14,15,16,17,18})]
    ledger={x['key']:x for x in result['candidate_ledger']};by_id={x['id']:x for x in plan['expected_candidates']}
    fresh={u['row']:u['value'] for u in plan['updates'] if u['column']==1 and u['sheet']=='Deals'}
    addresses={u['row']:u['value'] for u in plan['updates'] if u['column']==2 and u['sheet']=='Deals'}
    expected_fin=[]
    for row,pid in fresh.items():
        x=next(x for x in ledger.values() if x['address']==addresses[row] and 'CORE-'+hashlib.sha256(x['key'].encode()).hexdigest()[:16].upper()==pid)
        s=x['best_scenario']
        if not by_id[pid]['modeled'] or not s:continue
        if not available:raise ValueError('Insufficient Financing Options capacity')
        i=available.pop(0)
        f=[pid,x['address'],'Core '+result['as_of']+' conditional',s['price'],s['rehab'],s['closing_costs']+s['holding_costs']+s['other_upfront'],s['owner_rent'],s['monthly_taxes']*12,s['monthly_insurance']*12,s['monthly_other_costs'],s['reserve_rate'],s['loan_amount']/s['price'],s['annual_interest_rate'],f'=D{i}*L{i}',f'=D{i}+E{i}+F{i}-N{i}',f'=IF(N{i}=0,0,IF(M{i}=0,N{i}/360,-PMT(M{i}/12,360,N{i})))',f'=G{i}-H{i}/12-I{i}/12-J{i}-G{i}*K{i}-P{i}',f'=IF(O{i}>0,Q{i}*12/O{i},"")','Illustrative - confirm lender' if s['loan_amount'] else 'Cash - verify funds','PRELIMINARY','RECOMMENDED','Conditional screening scenario; verify price, rehab, rent and funding',x['listing_url'] or 'Source URL unavailable']
        plan['updates'].extend(cell('Financing Options',i,c,v,formula=c in {14,15,16,17,18}) for c,v in enumerate(f,1))
        expected_fin.append({'row':i,'id':pid,'cash':s['cash_invested'],'cf':s['net_monthly_cash_flow'],'coc':s['cash_on_cash'],'price':s['price']})
    plan['expected_finance']=expected_fin
    plan['coverage']=coverage;plan['stage_counts']=dict(Counter(x['stage'] for x in result['candidate_ledger']))
    return result,plan

def validation_input(result, scanned_at):
    records=[]
    for x in result['candidate_ledger']:
        if not x['key']:continue
        s=x['best_scenario'];f={}
        if s:
            f={'purchase_price':s['price'],'rehab':s['rehab'],'closing_holding':s['closing_costs']+s['holding_costs']+s['other_upfront'],'monthly_owner_rent':s['owner_rent'],'annual_taxes':s['monthly_taxes']*12,'annual_insurance':s['monthly_insurance']*12,'monthly_other_owner_costs':s['monthly_other_costs'],'reserves_fraction':s['reserve_rate'],'loan_amount':s['loan_amount'],'annual_loan_interest_fraction':s['annual_interest_rate'],'loan_term_months':s['loan_term_years']*12,'lender_name':'Illustrative DSCR','lender_minimum_loan':75000,'lender_terms_verified':False,'seller_terms_accepted':False,'rent_evidence':'illustrative_40pct_share','photo_review':'not_reviewed','strategy':s['funding'],'claimed_cash_needed':s['cash_invested'],'claimed_net_monthly':s['net_monthly_cash_flow'],'claimed_coc':s['cash_on_cash']}
        records.append({'id':'CORE-'+hashlib.sha256(x['key'].encode()).hexdigest()[:16].upper(),'address':x['address'],'owner_status':x['owner_status'],'listing_url':x['listing_url'],'ask_price':x['asking_price'],'status_evidence':[],'financials':f})
    return {'scanned_at':scanned_at,'properties':records}

def run_validator(result,scanned_at,out,validator):
    save(out/'validation-input.json',validation_input(result,scanned_at))
    if not validator.is_file():raise ValueError('Publication validator missing; no Best publication allowed')
    proc=subprocess.run([sys.executable,str(validator),str(out/'validation-input.json'),'--out',str(out/'validated.json')],check=False)
    if proc.returncode:raise ValueError('Independent validator failed')
    return json.loads((out/'validated.json').read_text())

def verify(plan,deals,finance):
    verify_candidate_readback(plan,deals)
    for e in plan['expected_finance']:
        r=finance[e['row']-1]
        if at(r,1)!=e['id'] or at(r,21)!='RECOMMENDED':raise ValueError('Financing row identity mismatch')
        for col,k,t in ((4,'price',.01),(15,'cash',.05),(17,'cf',.05),(18,'coc',.00002)):
            v=at(r,col)
            if type(v) not in (int,float) or abs(v-e[k])>t:raise ValueError('Financing math mismatch: '+k)
    return True

class GoogleSheets:
    """Direct authorized API transport; never uses a ChatGPT tool or model."""
    def __init__(self,spreadsheet_id,token):
        if spreadsheet_id!=TEST_ID:raise ValueError('Only explicitly approved test workbook allowed')
        self.base='https://sheets.googleapis.com/v4/spreadsheets/'+spreadsheet_id;self.token=token
    def values(self,r,render='UNFORMATTED_VALUE'):
        return http_json(self.base+'/values/'+quote(r,safe='')+'?'+urlencode({'valueRenderOption':render}),self.token).get('values',[])
    @staticmethod
    def pad(rows,n,width):return [(list(r)+[None]*width)[:width] for r in rows]+[[None]*width for _ in range(max(0,n-len(rows)))]
    def snapshot(self):
        return make_snapshot(self.pad(self.values('Deals!A1:BR400','FORMULA'),400,70),self.pad(self.values("'BEST OPPORTUNITIES'!A4:P150"),147,16),self.pad(self.values("'Financing Options'!A1:W200",'FORMULA'),200,23))
    def apply(self,requests):return http_json(self.base+':batchUpdate',self.token,{'requests':requests})
    def readback(self):return self.values('Deals!A1:BR400'),self.values("'Financing Options'!A1:W200")
    def log(self,values):
        return self.apply([{'appendCells':{'sheetId':SHEETS['Scan Log'],'rows':[{'values':[{'userEnteredValue':{'numberValue':v} if type(v) in (int,float) else {'stringValue':str(v)}} for v in values]}],'fields':'userEnteredValue'}}])

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--checkpoint',type=Path,required=True);p.add_argument('--snapshot',type=Path);p.add_argument('--out',type=Path,required=True);p.add_argument('--config',type=Path,default=Path(__file__).with_name('config.json'));p.add_argument('--provider-url');p.add_argument('--rentcast-ledger',type=Path);p.add_argument('--rentcast-cycle');p.add_argument('--max-calls',type=int);p.add_argument('--spreadsheet-id',default=TEST_ID);p.add_argument('--write',action='store_true');p.add_argument('--as-of');p.add_argument('--validator',type=Path,default=Path(__file__).with_name('scripts')/'validate_watchlist.py');a=p.parse_args()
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
    validated=run_validator(result,scanned,a.out,a.validator)
    if a.write:
        current=client.snapshot();req=batch_requests(plan,SHEETS,current)
        if req:client.apply(req)
        verify(plan,*client.readback())
        client.log([d.isoformat(),'Core candidate scan','Candidate sync verified','Configured listing provider','Not checked',len(plan['expected_candidates']),0,0,0,0,'',f'Queries: {len(coverage)}; provider complete: {result["coverage_report"]["provider_coverage_complete"]}; retained: {len(plan["retained_existing"])}; validator quarantined: {len(validated["quarantine"])}; Best unchanged.'])
        # Independent publication validator remains required before any Best mutation.
        print('Candidate write and readback verified')
    print(json.dumps({'calls':calls,'received':len(props),'unique':len(result['candidate_ledger']),'new':len(plan['expected_candidates']),'retained':len(plan['retained_existing']),'stages':plan['stage_counts'],'coverage':result['coverage_report'],'writes':len(requests),'best_written':False}))
if __name__=='__main__':main()
