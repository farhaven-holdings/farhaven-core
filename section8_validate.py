"""Independent audit of Section 8 numeric cases and publication status."""
from math import floor,isclose
from filter_deals import property_key

def audit_case(case,e,p):
    errors=[]; price=case['price']; strategy=case['strategy']; l=e.get('lender') if strategy!='all_cash' else None; b=e.get('bridge') if strategy=='bridge_brrrr' else None
    def close(k,actual,expected):
        if expected is None:
            if actual is not None:errors.append(k)
        elif not isinstance(actual,(int,float)) or not isclose(actual,expected,abs_tol=.03,rel_tol=1e-8):errors.append(k)
    for label,stress in [('expected',False),('stress',True)]:
        a=case[label]; rent=e['rent']*(1-p['rent_haircut'] if stress else 1); rehab=e['rehab']+(max(p['rehab_overrun_min'],e['rehab']*p['rehab_overrun_fraction']) if stress else 0)
        taxes=e['annual_taxes']/12*(1+p['tax_stress'] if stress else 1); ins=e['annual_insurance']/12*(1+p['insurance_stress'] if stress else 1); fees=1+p['fee_stress'] if stress else 1
        closing=e['closing_cost']*fees; months=p['stress_rent_months' if stress else 'base_rent_months']; reserve=p['stress_reserve' if stress else 'base_reserve']; other=e['monthly_other']; floor_cf=p['stress_cf' if stress else 'base_cf']; floor_coc=p['stress_coc' if stress else 'base_coc']; retained_cap=p['stress_retained' if stress else 'base_retained']; noi=rent*(1-reserve)-taxes-ins-other
        loan=debt=refi_fee=draw=purchase_draw=bridge_cost=0; blockers=[]
        if l:
            months=max(months,l['seasoning_months'])+p['stress_refi_months' if stress else 'base_refi_months'];rate=(l['rate']+(p['rate_stress'] if stress else 0))/12;n=l['term_years']*12;f=rate/(1-(1+rate)**(-n)) if rate else 1/n
            value=e['arv']*(1-p['arv_haircut'] if stress else 1);lim=max(0,min(value*min(l['ltv'],p['stress_ltv' if stress else 'base_ltv']),l['maximum_loan'],(rent/l['dscr']-taxes-ins-other)/f,(noi-floor_cf)/f)) if value>=l['minimum_value'] else 0
            loan=min(case['target_loan'],floor(lim));loan=min(loan,floor(price+rehab)) if l.get('cost_basis_cap') else loan;debt=loan*f;refi_fee=e['refi_fee']*fees
            if loan<l['minimum_loan']:blockers.append('below_lender_minimum')
            if months>p['stress_cycle_months' if stress else 'base_cycle_months']:blockers.append('capital_recovery_too_slow')
        hold=max(e['monthly_hold'],taxes+ins+other)*months*fees
        if b:
            purchase_draw=min(price*b['purchase_ltv'],b['maximum_loan']);draw=min(purchase_draw+rehab*b['rehab_ltv'],b['maximum_loan']);bridge_cost=draw*((b['rate']+(p['bridge_rate_stress'] if stress else 0))*months/12+b['points']*fees)+b['fee']*fees
            if draw<b['minimum_loan']:blockers.append('bridge_below_minimum')
            if months>=b['term_months']:blockers.append('bridge_maturity_risk')
        total=price+rehab+closing+hold+bridge_cost+refi_fee; before=total-refi_fee-draw;proceeds=loan-draw-refi_fee;peak=max(total-refi_fee-purchase_draw,before+max(0,-proceeds));retained=total-loan;cf=noi-debt;coc=cf*12/retained if retained>0 else None
        passes=not blockers and peak<=p['max_peak_cash'] and cf>=floor_cf-1e-7 and (retained<=0 or cf*12>=floor_coc*retained-1e-7) and (not l or retained<=retained_cap+1e-7)
        for k,v in dict(rent=rent,rehab=rehab,taxes=taxes,insurance=ins,closing=closing,hold=hold,months=months,noi=noi,loan=loan,debt=debt,all_in=total,peak_cash=peak,cash_before_refi=before,net_refi_proceeds=proceeds,retained=retained,net_cf=cf,coc=coc,bridge_draw=draw,bridge_cost=bridge_cost,refi_fees=refi_fee).items():close(label+'.'+k,a.get(k),v)
        if a['pass']!=passes:errors.append(label+'.pass')
    if case['pass']!=(case['expected']['pass'] and case['stress']['pass']):errors.append('paired_pass')
    return errors

def validate(report,evidence,policy):
    errors=[];seen=set();n=0
    for r in report['records']:
        k=r['property_key']; e=evidence.get(k,{})
        if k in seen:errors.append((k,'duplicate'))
        seen.add(k)
        for a in r['alternatives']+r.get('offer_cases',[]):
            n+=1;err=audit_case(a,e,policy)
            if err:errors.append((k,a['strategy'],err))
        w=r.get('winner');o=r.get('negotiation_case')
        if w and (w not in r['alternatives'] or not w['pass']):errors.append((k,'invalid winner'))
        if o and (not o['pass'] or o['price']>=r['ask_basis'] or o['price']!=r['max_safe_offer'] or o not in r['offer_cases']):errors.append((k,'invalid negotiation'))
        if r['status']=='verified_model_pass' and (not w or r['blockers'] or e.get('estimate_grade')=='preliminary_market_model' or not w['funding_verified']):errors.append((k,'invalid verification'))
        if r['status'] in ('modeled_pass_needs_proof','verified_model_pass') and not w:errors.append((k,'missing pass case'))
    return {'approved':not errors,'records':len(seen),'cases':n,'errors':errors}
