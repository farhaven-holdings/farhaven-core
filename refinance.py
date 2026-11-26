"""Explicit bridge-to-permanent refinance economics. No guessed ARV or lending terms."""
from filter_deals import number
from math import expm1, log1p

def refinance(acquisition, exit_terms, config):
    def fail(reason):
        return {"status":"incomplete","reason":reason,"buy_ready":False}
    required=("price","rehab","closing_costs","holding_costs","other_upfront",
              "bridge_purchase_draw","bridge_rehab_draw","bridge_payoff","bridge_interest_paid")
    if any(not number(acquisition.get(k)) for k in required):
        return fail("missing_or_invalid_acquisition_inputs")
    keys=("arv","ltv","annual_interest_rate","loan_term_years","minimum_loan",
          "refinance_closing_costs","monthly_owner_rent","monthly_taxes",
          "monthly_insurance","monthly_other_costs","required_dscr","monthly_qualifying_rent")
    if any(not number(exit_terms.get(k)) for k in keys):
        return fail("missing_or_invalid_refinance_inputs")
    if not all(exit_terms.get(k) for k in ("arv_source","lender","terms_source","rent_source")):
        return fail("missing_refinance_evidence")
    price, rehab=acquisition["price"],acquisition["rehab"]
    purchase_draw, rehab_draw=acquisition["bridge_purchase_draw"],acquisition["bridge_rehab_draw"]
    if price<=0 or purchase_draw>price or rehab_draw>rehab or acquisition["bridge_payoff"]<purchase_draw+rehab_draw:
        return fail("invalid_bridge_draw_or_payoff")
    arv,ltv=exit_terms["arv"],exit_terms["ltv"]
    rate,years=exit_terms["annual_interest_rate"],exit_terms["loan_term_years"]
    if not arv or not 0<ltv<=1 or rate>=1 or years<=0 or exit_terms["required_dscr"]<=0:
        return fail("invalid_exit_terms")
    # Interest paid before closing is separate from outstanding payoff.
    # Holding costs exclude bridge interest already recorded here.
    gross_cost=sum(acquisition[k] for k in ("price","rehab","closing_costs","holding_costs","other_upfront","bridge_interest_paid"))
    cash_before=gross_cost-purchase_draw-rehab_draw
    loan=round(arv*ltv,2)
    if loan<exit_terms["minimum_loan"]:
        return {"status":"failed","reason":"loan_below_lender_minimum","buy_ready":False,"refinance_loan":loan}
    n,r=years*12,rate/12
    debt=loan*r/(-expm1(-n*log1p(r))) if r else loan/n
    operating=sum(exit_terms[k] for k in ("monthly_taxes","monthly_insurance","monthly_other_costs"))
    lender_pitia=debt+operating
    dscr=exit_terms["monthly_qualifying_rent"]/lender_pitia
    proceeds=loan-acquisition["bridge_payoff"]-exit_terms["refinance_closing_costs"]
    cash_left=cash_before-proceeds
    reserve=exit_terms["monthly_owner_rent"]*config["reserve_rate"]
    cf=exit_terms["monthly_owner_rent"]-operating-reserve-debt
    coc=cf*12/cash_left if cash_left>0 else None
    # A zero/negative capital balance is cash recovered, not infinite CoC.
    return {"status":"conditional" if dscr>=exit_terms["required_dscr"] else "failed",
            "reason":"refinance_requires_verified_terms_and_value" if dscr>=exit_terms["required_dscr"] else "dscr_below_lender_requirement",
            "buy_ready":False,"arv":arv,"arv_source":exit_terms["arv_source"],
            "refinance_loan":loan,"bridge_payoff":acquisition["bridge_payoff"],
            "total_acquisition_cost":round(gross_cost,2),"cash_before_refinance":round(cash_before,2),
            "net_refinance_proceeds":round(proceeds,2),"cash_left_in_deal":round(cash_left,2),
            "additional_cash_to_close_refinance":round(max(0,-proceeds),2),
            "monthly_debt":round(debt,2),"lender_dscr_proxy":round(dscr,4),
            "net_monthly_cash_flow":round(cf,2),"cash_on_cash":round(coc,6) if coc is not None else None,
            "cash_recovered":cash_left<=0,"cash_flow_target_met":cf>=config["min_monthly_cash_flow"],
            "financial_thresholds_met":dscr>=exit_terms["required_dscr"] and cf>=config["min_monthly_cash_flow"] and (cash_left<=0 or coc>=config["min_cash_on_cash"]),
            "note":"Conditional projection. Lender qualifying rent and actual DSCR definition must be confirmed; bridge rehab draw timing and cash peak not modeled."}
