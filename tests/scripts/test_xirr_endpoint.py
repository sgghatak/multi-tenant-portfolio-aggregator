from modules.xirr import get_holding_transactions_detail

for query in ["MON100", "DHAN:MON100:INF247L01AP3", "INF247L01AP3", "MAFANG", "IRBINVIT"]:
    r = get_holding_transactions_detail(query)
    if r:
        print(f"[{query}] -> Scheme: {r.get('scheme_name')} | AMC: {r.get('amc')} | Units: {r.get('total_units')} | Cost: {r.get('total_cost')} | CurVal: {r.get('total_current_value')} | PnL: {r.get('overall_pnl')} ({r.get('overall_pnl_percentage')}%) | Txns: {r.get('total_transactions')}")
    else:
        print(f"[{query}] -> NOT FOUND")
