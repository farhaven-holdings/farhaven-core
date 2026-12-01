"""Repeatable Section 8 research estimates from observed market comps, not approvals.
Comparable sales are unverified-condition proxies, not appraisals. No inferred multifamily
unit mix. All unknown-condition budgets and financing assumptions remain provisional.
"""
from datetime import datetime, timezone
from math import cos, radians, hypot, floor, ceil, isfinite
from filter_deals import property_key, number
from expense_model import estimate_expenses
from execution_risk import assess
from zillow_adapter import normalize_search

TAX_SOURCE='https://transnationtitle.com/wp-content/uploads/pdfs/millage_rates/2025/WAYNE-2025.PDF'
LENDER_SOURCE='https://getbrickcapital.com/cash-out-refinance'
EXTRA_MILLS={'redford':{'Clarenceville':69.484,'Redford Union':76.6459,'South Redford':78.6438},'highland park':{'Highland Park':79.2184},'grosse pointe':{'Grosse Pointe':66.7739}}

def point(raw):
    g=raw.get('geoRegion',{}); a=g.get('latLong',{}); x=a.get('latitude'); y=a.get('longitude')
    return [x,y] if not g.get('isBadGeocode') and all(type(z) in (int,float) and isfinite(z) for z in (x,y)) and 40<x<44 and -86<y<-80 else None

def comparable(entry,kind,checked_at,day):
    ps=normalize_search({'results':[entry]},day)['properties']
    if not ps:return None
    p=ps[0]; r=entry['result']; p['geo']=point(r); p['kind']=kind; p['observed_at']=checked_at
    if kind=='rent':p['asking_price']=(r.get('rental') or {}).get('baseRent') or p.get('asking_price')
    return p if property_key(p) and p.get('listing_url') and p.get('geo') and number(p.get('asking_price')) and p['asking_price']>0 else None

def recent(s,now):
    try:
        d=datetime.fromisoformat(s.replace('Z','+00:00')); return d.tzinfo is not None and 0 <= (now-d).total_seconds() <= 86400
    except (TypeError,ValueError,AttributeError):return False

def fresh_search(p,as_of,now):
    o=p.get('search_observation') or {}
    return (not p.get('conflict') and p.get('status')=='active' and o.get('status')=='active' and o.get('source')=='Zillow connector search' and o.get('url')==p.get('listing_url') and str(o.get('url','')).startswith('https://www.zillow.com/homedetails/') and o.get('ask')==p.get('asking_price') and o.get('property_key')==property_key(p) and o.get('observed_on')==as_of.isoformat() and recent(o.get('observed_at'),now))

def quantile(xs,q):
    xs=sorted(xs);i=(len(xs)-1)*q;lo=floor(i);hi=ceil(i);return xs[lo]+(xs[hi]-xs[lo])*(i-lo)

def comp_set(p,comps,kind,now):
    area=p.get('square_feet'); beds=p.get('bedrooms'); geo=p.get('geo')
    if not number(area) or area<300 or not geo or not isinstance(beds,int) or beds<1:return []
    selected={}
    for c in comps:
        if c.get('kind')!=kind or c.get('zip')!=p.get('zip') or c.get('city','').casefold()!=p.get('city','').casefold() or c.get('property_type')!=p.get('property_type') or c.get('bedrooms')!=beds or not recent(c.get('observed_at'),now):continue
        key=property_key(c); a=c.get('square_feet'); xy=c.get('geo'); price=c.get('asking_price')
        if not key or key==property_key(p) or not number(a) or not .65*area<=a<=1.5*area or not xy or not number(price):continue
        if kind=='rent' and not 350<=price<=5000:continue
        if kind=='sold' and price<5000:continue
        distance=69*hypot(geo[0]-xy[0],(geo[1]-xy[1])*cos(radians(geo[0])))
        if distance>2:continue
        if number(p.get('bathrooms')) and number(c.get('bathrooms')) and abs(p['bathrooms']-c['bathrooms'])>1:continue
        # Bound area adjustment, more conservative than straight price/sqft extrapolation.
        adjusted=price*max(.85,min(1.15,(area/a)**(.35 if kind=='rent' else .65)))
        score=distance+abs(area/a-1)*1.5
        selected[key]=(score,{'address':c['address'],'url':c['listing_url'],'price':price,'sqft':a,'beds':beds,'miles':round(distance,3),'adjusted':round(adjusted,2),'observed_at':c['observed_at']})
    return [v for _,v in sorted(selected.values(),key=lambda x:x[0])[:7]]

def estimate(p,comps,config,day,now):
    e={'observed_on':day.isoformat(),'estimate_grade':'preliminary_market_model','limitations':[]}
    if p.get('property_type') not in ('Single Family','Townhouse'):
        e['limitations'].append('Unit mix and per-unit rents required; cannot infer from total bedrooms.');return e
    if not number(p.get('asking_price')) or p['asking_price']<=0:return e
    risk=assess(p,config)
    if risk['full_gut']:e['full_gut']=True
    if risk['auction_or_restricted']:e['fatal_risk']=True
    if 'basement_bedroom_legal_capacity_review' in risk['promotion_blockers']:e['fatal_risk']=True
    rents=comp_set(p,comps,'rent',now); sales=comp_set(p,comps,'sold',now)
    if len(rents)>=3:
        e.update(rent=floor(quantile([c['adjusted'] for c in rents],.25)/25)*25,rent_source='Lower quartile of 3-7 nearby same-bed/type rental asking comps; tenant-paid utilities assumed; voucher rent reasonableness and allowances not verified.',rent_comps=rents)
    if len(sales)>=3:
        e.update(arv=floor(quantile([c['adjusted'] for c in sales],.35)/1000)*1000,arv_source='35th percentile of nearby size-adjusted recently-sold search results; actual sale date and renovated condition not verified. Not an appraisal.',sold_comps=sales)
    e['limitations']+=['Comp sample is not complete market coverage. Rent is not an approved voucher contract. Sold results do not establish condition or exact sale date.']
    # Unknown condition is not a light rehab. Use high unknown scope until direct evidence.
    rehab=risk['rehab_high'] if risk['condition']=='unknown' else risk['rehab_base']
    e.update(rehab=rehab,rehab_source='Configured size/condition planning allowance (not quote); unknown condition uses high scenario. '+str(risk['source']),rehab_range=[risk['rehab_low'],risk['rehab_base'],risk['rehab_high']],condition=risk['condition'])
    city=str(p.get('city','')).casefold(); local={**config,'expense_model':{**config['expense_model'],'city_nonhomestead_mills':{**config['expense_model']['city_nonhomestead_mills'],**EXTRA_MILLS}}}
    # Higher of asking and modeled stabilized value avoids cheap purchase-price tax optimism.
    proxy=max(p['asking_price'],e.get('arv',0)); prior=p.get('expense_evidence') or {}
    ep={**p,'expense_evidence':{'market_value':proxy,'market_value_source':'max(asking price, preliminary sale-comparable value)',**prior}}
    exp=estimate_expenses(ep,local)
    if exp:
        e.update(annual_taxes=exp['annual_tax_estimate'],annual_insurance=exp['annual_insurance_estimate'],tax_source=(TAX_SOURCE if city in EXTRA_MILLS else exp['tax_source'])+'; '+exp['tax_basis'],insurance_source=exp['insurance_source']+'; '+exp['insurance_basis'],tax_value_proxy=proxy,insurance_details=exp['insurance_details'])
        # Explicit planning budgets, not actual bills; carry includes incremental vacant utilities.
        e.update(monthly_other=75,closing_cost=max(2500,round(p['asking_price']*.03,2)),monthly_hold=exp['monthly_taxes']+exp['monthly_insurance']+75+150,refi_fee=3500,cost_source='Planning assumptions: acquisition closing 3% or $2,500 minimum; other $75/mo; vacant utilities $150/mo; refi fee $3,500. No quote. Closing floor held fixed at asking basis for negotiation.')
    if e.get('arv',0)>0:
        e['lender']={'minimum_loan':50000,'maximum_loan':125000,'minimum_value':75000,'ltv':.75,'rate':.085,'term_years':30,'dscr':1.2,'seasoning_months':91/30.4375,'eligible':False,'cost_basis_cap':True,'source':LENDER_SOURCE+'; Program 1 published $50k minimum/$75k value/91+ days, lease and documented purchase+rehab support. Model conservatively caps at cost basis. 8.5%, 30 years, 1.2 DSCR, $125k planning ceiling and fees are assumptions, not terms or approval.'}
    e['limitations'].append('Bridge not modeled without supported complete terms. Tax value proxy/flat assessments, insurance, utility responsibility, legal capacity, condition, lease and lender quote remain unverified.')
    return e

def enrich(properties,comps,config,day,now,explicit=None):
    return {property_key(p):{**estimate(p,comps,config,day,now),**(explicit or {}).get(property_key(p),{})} for p in properties if property_key(p)}
