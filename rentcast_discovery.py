"""Optional direct, exact-tier RentCast transport. Explicit billing ledger required.

No paid request without an existing verified remaining-call budget. Each query
uses the same config-generated bedroom and price ranges as Zillow. A provider
page checkpoint is committed before the next request. Not a Zillow substitute
for listing links/status verification.
"""
import json, os
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from discovery_queries import queries, request
from filter_deals import property_key, number
from rentcast import BASE, normalize
from scan_market import write_atomic

TYPES={'singleFamily':'Single Family','multiFamily':'Multi-Family','townhome':'Townhouse'}

def parameters(q,config,offset):
    request(q,config)
    params={'status':'Active','bedrooms':f"{q['bed_min']}:{q['bed_max'] if q['bed_max'] is not None else '*'}",'price':f"{q['min_price']}:{q['max_price']}",'propertyType':'|'.join(TYPES[t] for t in config['discovery']['property_types']),'limit':500,'offset':offset,'includeTotalCount':'true'}
    if q['region'].isdigit():params['zipCode']=q['region']
    else:params.update(city=q['region'],state='MI')
    return params

def fetch(q,config,offset,checked):
    token=os.environ.get('RENTCAST_API_KEY')
    if not token:raise ValueError('RENTCAST_API_KEY is not configured')
    url=BASE+'?'+urlencode(parameters(q,config,offset))
    with urlopen(Request(url,headers={'Accept':'application/json','X-Api-Key':token}),timeout=30) as response:
        rows=json.load(response);total=response.headers.get('X-Total-Count')
    if not isinstance(rows,list) or any(not isinstance(x,dict) for x in rows):raise ValueError('Unexpected RentCast response')
    return {'properties':[normalize(r,checked) for r in rows],'total':int(total) if total is not None else None,'returned':len(rows)}

def matches(p,q,config):
    region=q['region'];city=str(p.get('city','')).casefold()
    region_ok=p.get('zip')==region if region.isdigit() else city in ({'brownstown','brownstown township'} if region in {'Brownstown','Brownstown Township'} else {region.casefold()})
    b=p.get('bedrooms');price=p.get('asking_price')
    return bool(region_ok and property_key(p) and p.get('state')=='MI' and p.get('status')=='active' and type(b) is int and b>=q['bed_min'] and (q['bed_max'] is None or b<=q['bed_max']) and number(price) and q['min_price']<=price<=q['max_price'] and p.get('property_type') in {TYPES[t] for t in config['discovery']['property_types']})

def collect(config,checkpoint,ledger_path,cycle,max_calls,as_of,fetch_page=fetch):
    if type(max_calls) is not int or not 1<=max_calls<=50:raise ValueError('Explicit RentCast run budget must be 1-50')
    checkpoint,ledger_path=Path(checkpoint),Path(ledger_path)
    lock=ledger_path.with_suffix(ledger_path.suffix+'.lock');fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    try:
        ledger=json.loads(ledger_path.read_text());remaining=ledger.get('remaining_calls')
        if ledger.get('billing_cycle')!=cycle or type(remaining) is not int or not 0<=remaining<=50:raise ValueError('Verify monthly ledger cycle and remaining calls')
        cached=json.loads(checkpoint.read_text()) if checkpoint.exists() else {'provider':'RentCast','pages':[]}
        if not isinstance(cached,dict) or cached.get('provider')!='RentCast':raise ValueError('Use a separate RentCast checkpoint file')
        pages={(json.dumps(x['query'],sort_keys=True),x['offset']):x for x in cached['pages'] if x['checked_on']==as_of.isoformat()}
        props=[];coverage=[];calls=0;regions=defaultdict(list)
        for q in queries(config):
            k=json.dumps(q,sort_keys=True);offset=0;accepted=0;returned=0;rejected=[];status='incomplete';total=None
            while True:
                page=pages.get((k,offset))
                if page is None:
                    if remaining<=0 or calls>=max_calls:status='budget_exhausted';break
                    remaining-=1;calls+=1;ledger['remaining_calls']=remaining;ledger['attempted_calls']=ledger.get('attempted_calls',0)+1
                    write_atomic(ledger_path,ledger)
                    try:
                        page={**fetch_page(q,config,offset,as_of),'query':q,'offset':offset,'checked_on':as_of.isoformat()}
                        if len(page['properties'])!=page['returned']:raise ValueError('Unexpected page count')
                        pages[k,offset]=page;write_atomic(checkpoint,{'provider':'RentCast','pages':list(pages.values())})
                    except Exception as exc:status='provider_error:'+type(exc).__name__;break
                for prop in page['properties']:
                    if matches(prop,q,config):props.append(prop);accepted+=1
                    else:rejected.append({'address':prop.get('address'),'reason':'provider_result_outside_query_or_invalid_identity'})
                n=page['returned'];returned+=n;total=page['total'];offset+=n
                if total is not None and offset>=total or total is None and n<500:
                    status='provider_filter_mismatch' if rejected else 'provider_complete';break
                if n==0:status='inconsistent_pagination';break
            coverage.append({'query':q,'status':status,'returned':returned,'accepted':accepted,'reported_total':total,'rejected':rejected});regions[q['region']].append(status)
        source=[]
        for m in config['market_groups'].values():
            for city in m['cities']:
                states=[s for reg in m.get('discovery_zips',[city]) for s in regions[reg]]
                source.append({'city':city,'status':'provider_complete' if states and all(s=='provider_complete' for s in states) else 'incomplete'})
        return props,coverage,source,calls
    finally:
        os.close(fd);lock.unlink()
