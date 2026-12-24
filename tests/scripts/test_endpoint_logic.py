from modules.xirr import get_holding_transactions_detail

for sym in ["IRBINVIT", "INDIGRID", "NEXT50IETF", "ICICIB22", "Canara Robeco"]:
    res = get_holding_transactions_detail(sym)
    print(f"\nSymbol: {sym} -> Found: {bool(res)}")
    if res:
        print(f"  Scheme: {res.get('scheme_name')}")
        print(f"  Total txns: {res.get('total_transactions')}")
        print(f"  Total Cost: ₹{res.get('total_cost'):,.2f} | Current Value: ₹{res.get('total_current_value'):,.2f}")
        print(f"  P&L: ₹{res.get('overall_pnl'):,.2f} ({res.get('overall_pnl_percentage')}%)")
        print(f"  First 2 txns: {res.get('transactions')[:2]}")
