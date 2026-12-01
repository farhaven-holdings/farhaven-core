"""Research-only canonical intake. No Best, operator terms, or owner-field writes on existing rows.
Full-grid native preflight is mandatory, as is independent numeric validation.
"""
import json,hashlib
from filter_deals import property_key
from watchlist_sync import DEALS_FORMULA_COLUMNS,at
from section8_validate import validate
from watchlist_plan import VALID_OWNER_STATUS

STAGE='SECTION 8 RESEARCH'
HEADER='Section 8 downside research (JSON)'

def plan_intake(report,evidence,policy,grid,best_status,grid_rows):
    checked=validate(report,evidence,policy)
    if not checked['approved']:raise ValueError('Independent arithmetic audit failed')
    if at(grid[0],76)!=HEADER or at(grid[0],1)!='Property ID' or at(grid[0],14)!='Ask Price' or at(grid[0],75)!='Live-in caretaker':raise ValueError('Canonical schema changed')
    keys={};ids=set();last=1
    for i,row in enumerate(grid[1:],2):
        if not at(row,1):
            # Blank formula placeholders and FALSE from old checkbox templates are safe only after the last property.
            continue
        pid=str(at(row,1));k=property_key({'address':at(row,2),'city':at(row,3),'state':'MI','zip':str(at(row,5))})
        if not k or k in keys or pid in ids:raise ValueError('Duplicate or malformed identity')
        keys[k]=(i,row);ids.add(pid);last=max(last,i)
    expected=[];skipped=[];new=[]
    for r in report['records']:
        k=r['property_key'];f=r.get('property_facts') or {};old=keys.get(k)
        if r['status'] in ('excluded','out_of_scope'):
            skipped.append({'key':k,'why':r['status']});continue
        if old:
            i,row=old;pid=str(at(row,1));owner=best_status.get(pid) or at(row,70) or 'New'
            if owner not in VALID_OWNER_STATUS:raise ValueError('Unexpected owner status')
            if owner in {'Pass','Closed','Owned','Under Contract'} or str(at(row,12)).casefold() in {'sold','off market','owned','withdrawn','expired','pending','under contract'}:
                skipped.append({'key':k,'why':'protected status'});continue
            if at(row,14)!=r['ask_basis']:
                skipped.append({'key':k,'why':'canonical ask mismatch'});continue
            value=json.dumps({**r,'property_id':pid,'address':at(row,2),'zip':str(at(row,5))},allow_nan=False,separators=(',',':'),ensure_ascii=False)
            expected.append({'row':i,'id':pid,'key':k,'ask':r['ask_basis'],'value':value,'existing':True})
            continue
        if not f.get('city') or not r.get('listing_url') or not isinstance(r['ask_basis'],(int,float)) or r['ask_basis']<=0:
            skipped.append({'key':k,'why':'missing listing identity or positive ask'});continue
        pid='CORE-'+hashlib.sha256(k.encode()).hexdigest()[:16].upper()
        if pid in ids:raise ValueError('Property ID collision')
        ids.add(pid);last+=1;row=grid[last-1] if last<=len(grid) else []
        allowed=DEALS_FORMULA_COLUMNS|{9,50,75}
        if any(v not in ('',None) and not (j in allowed and (isinstance(v,str) and v.startswith('=') or j==75 and v is False)) for j,v in enumerate(row,1)):raise ValueError('Nonempty unused row: '+str(last))
        value=json.dumps({**r,'property_id':pid},allow_nan=False,separators=(',',':'),ensure_ascii=False)
        cells={1:pid,2:r['address'],3:f['city'],4:f['city'],5:r['zip'],7:f.get('bedrooms'),8:f.get('bathrooms'),12:'Unverified',13:STAGE,14:r['ask_basis'],39:'PRELIMINARY - Section 8 research only; no purchase approval',40:r['as_of'],42:'See Section 8 research; direct availability, condition and financing unverified',43:r['listing_url'],45:r['listing_url'],70:'New',75:True,76:value}
        x={'row':last,'id':pid,'key':k,'ask':r['ask_basis'],'value':value,'existing':False,'cells':{str(c):v for c,v in cells.items() if v is not None}}
        expected.append(x);new.append(x)
    if any(len(x['value'])>49000 for x in expected):raise ValueError('JSON cell limit')
    return {'ready':True,'audit':checked,'expected':expected,'skipped':skipped,'required_rows':max(grid_rows,last),'new_start':new[0]['row'] if new else None,'new_end':last if new else None}
