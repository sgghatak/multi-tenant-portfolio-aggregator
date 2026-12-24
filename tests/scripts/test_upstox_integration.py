import csv
from datetime import datetime, date
from collections import defaultdict
from modules.connectors.dhan import DhanConnector
from modules.xirr import calculate_xirr, get_dhan_trades

# 1. Load Upstox trades
upstox_by_isin = defaultdict(list)
with open("data/tradebooks/upstox_trades_master.tsv", "r", encoding="utf-8") as f:
    reader = csv.DictReader(f, delimiter="\t")
    for r in reader:
        dt = datetime.strptime(r["date"], "%Y-%m-%d").date()
        isin = r["isin"]
        qty = float(r["quantity"])
        gross_amt = float(r["gross_amount"])
        # Cash flow: Buy is negative (outflow), Sell is positive (inflow)
        cf_amt = -gross_amt if r["type"] == "BUY" else gross_amt
        # (date, amount, net_qty)
        upstox_by_isin[isin].append((dt, cf_amt, qty if r["type"] == "BUY" else -qty))

print(f"Loaded Upstox trade history for {len(upstox_by_isin)} ISINs.")

# 2. Fetch Dhan holdings
dhan = DhanConnector()
holdings = dhan.fetch_holdings()
dhan_trades = get_dhan_trades()

today = date.today()

print("\n=== Impact of Upstox Historical Trades on Dhan Holdings XIRR ===")
for h in holdings:
    up_list = upstox_by_isin.get(h.isin, [])
    d_list = dhan_trades.get(h.isin) or dhan_trades.get(h.symbol) or []
    
    if up_list or d_list:
        combined_cfs = [(d, amt) for d, amt, q in up_list] + [(d, amt) for d, amt, q in d_list]
        combined_cfs.sort(key=lambda x: x[0])
        
        # Total units accounted for
        total_accounted_qty = sum(q for _, _, q in up_list) + sum(q for _, _, q in d_list)
        missing_qty = h.quantity - total_accounted_qty
        
        if missing_qty > 0.01:
            earliest_d = min((d for d, _, _ in (up_list + d_list)), default=date(2021, 1, 1))
            combined_cfs.append((earliest_d, -(missing_qty * h.average_price)))
            
        # Terminal value
        term_cf = (today, h.current_value_inr)
        
        # Old XIRR (without Upstox)
        old_cfs = [(d, amt) for d, amt, q in d_list]
        old_missing = h.quantity - sum(q for _, _, q in d_list)
        if old_missing > 0.01:
            old_cfs.append((date(2024, 1, 1), -(old_missing * h.average_price)))
        old_xirr = calculate_xirr(old_cfs + [term_cf])
        
        # New True XIRR (with Upstox multi-year SIPs)
        new_xirr = calculate_xirr(combined_cfs + [term_cf])
        
        print(f"\n{h.symbol} ({h.name}) | ISIN: {h.isin}")
        print(f"  Holdings: {h.quantity} units | Cur Value: ₹{h.current_value_inr:,.2f}")
        print(f"  Upstox Trades: {len(up_list)} | Dhan Trades: {len(d_list)} | Accounted Qty: {total_accounted_qty:.1f}/{h.quantity}")
        print(f"  Old Estimated XIRR: {old_xirr}%  ===>  NEW TRUE XIRR: {new_xirr}%")
