from datetime import date, datetime
from pathlib import Path
import csv, glob, re
from collections import defaultdict
from modules.xirr import clean_amount_str, parse_sgb_date

today = date.today()

target_dir = Path("data") / "tradebooks"
trades = defaultdict(list)
files = sorted(glob.glob(str(target_dir / "20*.csv")))
for f in files:
    with open(f, 'r', encoding='utf-8') as fp:
        for r in csv.DictReader(fp):
            sym = r.get('symbol', '').strip()
            isin = r.get('isin', '').strip()
            p = [int(x) for x in r['trade_date'].strip().split('-')]
            dt = date(p[0], p[1], p[2])
            qty = float(r.get('quantity') or 0.0)
            price = float(r.get('price') or 0.0)
            ttype = r.get('trade_type', 'buy').strip().upper()
            amt = qty * price
            trade_obj = {
                'date': dt,
                'type': ttype,
                'units': qty,
                'price': price,
                'amount': amt,
                'source': 'ZERODHA',
                'file': Path(f).name,
                'isin': isin,
                'symbol': sym
            }
            if sym:
                trades[sym].append(trade_obj)
            if isin:
                trades[isin].append(trade_obj)

print("Loaded symbols:", len(trades))

for test_sym in ['JUNIORBEES', 'ICICINIFTY', 'MINDSPACE']:
    t_list = trades.get(test_sym, [])
    print(f"\n{test_sym}: {len(t_list)} trades")
    t_list.sort(key=lambda x: x['date'])
    buy_units = sum(t['units'] for t in t_list if t['type'] == 'BUY')
    sell_units = sum(t['units'] for t in t_list if t['type'] == 'SELL')
    net_units = buy_units - sell_units
    total_cost = sum(t['amount'] for t in t_list if t['type'] == 'BUY')
    print(f"  Buy Units: {buy_units}, Sell Units: {sell_units}, Net Units: {net_units}, Total Cost: ₹{total_cost:,.2f}")
