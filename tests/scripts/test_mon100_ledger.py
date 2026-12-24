import csv
import re
from datetime import date, datetime
from collections import defaultdict
from modules.connectors.dhan import DhanConnector

tsv_path = 'data/tradebooks/consolidated_trades_master.tsv'
trades = defaultdict(list)
with open(tsv_path, 'r', encoding='utf-8') as f:
    reader = csv.DictReader(f, delimiter='\t')
    for r in reader:
        dt = datetime.strptime(r['date'], '%Y-%m-%d').date()
        broker = str(r.get('source_broker') or '').strip()
        sym = str(r.get('symbol') or '').strip().upper()
        ttype = str(r.get('type') or 'BUY').upper()
        qty = float(r.get('quantity') or 0.0)
        price = float(r.get('price') or 0.0)
        amt = float(r.get('amount') or 0.0)
        notes = str(r.get('notes') or '').strip()
        item = {
            'date': dt,
            'broker': broker,
            'symbol': sym,
            'type': ttype,
            'units': qty,
            'price': price,
            'amount': amt,
            'notes': notes,
        }
        trades[sym].append(item)

mon_trades = trades.get('MON100', [])
print(f"Total MON100 trades: {len(mon_trades)}")

dhan_holdings = DhanConnector().fetch_holdings()
mon_h = next((h for h in dhan_holdings if 'MON100' in h.symbol), None)
print(f"Dhan Holding: {mon_h.symbol}, Qty: {mon_h.quantity}, AvgPrice: {mon_h.average_price}, Invested: {mon_h.invested_value}, CurPrice: {mon_h.current_price}")

today = date.today()
cur_price = mon_h.current_price
running_bal = 0.0
evaluated_ledger = []
for t in mon_trades:
    dt = t['date']
    ttype = t['type']
    units = t['units']
    price = t['price']
    amt = t['amount']
    broker = t['broker']
    notes = t['notes']

    if ttype == 'BUY':
        running_bal += units
        cur_val = units * cur_price
        pnl = cur_val - amt
        pnl_pct = (pnl / amt * 100.0) if amt > 0 else 0.0
        days = (today - dt).days
        years = days / 365.25
        if years >= (30.0 / 365.25) and cur_val > 0:
            xirr = ((cur_val / amt) ** (1.0 / years) - 1.0) * 100.0
        else:
            xirr = pnl_pct

        is_long_term = days > 365
        tax_type = 'LTCG' if is_long_term else 'STCG'
        tax_rate = 12.5 if is_long_term else 20.0
        tax_payable = round(pnl * (tax_rate / 100.0), 2) if pnl > 0 else 0.0
        capital_loss = round(abs(pnl), 2) if pnl < 0 else 0.0

        desc = f"{broker} trade"
        if notes:
            desc += f" ({notes})"

        evaluated_ledger.append({
            'date': str(dt),
            'type': f"PURCHASE ({broker.upper()})",
            'amount': round(amt, 2),
            'units': round(units, 4),
            'nav': round(price, 4),
            'status': 'BUY',
            'current_value': round(cur_val, 2),
            'pnl': round(pnl, 2),
            'pnl_percentage': round(pnl_pct, 2),
            'xirr_percentage': round(xirr, 2),
            'balance_units': round(running_bal, 4),
            'description': desc,
            'holding_days': days,
            'gain_type': tax_type,
            'tax_rate': tax_rate,
            'tax_payable': tax_payable,
            'capital_loss': capital_loss,
        })

print(f"Evaluated ledger entries: {len(evaluated_ledger)}")
tot_cost = sum(x['amount'] for x in evaluated_ledger)
tot_units = sum(x['units'] for x in evaluated_ledger)
tot_cur_val = sum(x['current_value'] for x in evaluated_ledger)
print(f"Total Units: {tot_units}, Total Cost: {tot_cost:.2f}, Total Current Value: {tot_cur_val:.2f}, Overall PnL: {tot_cur_val - tot_cost:.2f}")
print("First 3 lots (oldest):")
for x in evaluated_ledger[:3]:
    print(" ", x['date'], x['type'], f"Units: {x['units']}", f"Price: {x['nav']}", f"Amt: {x['amount']}", x['description'])
print("Last 3 lots (newest):")
for x in evaluated_ledger[-3:]:
    print(" ", x['date'], x['type'], f"Units: {x['units']}", f"Price: {x['nav']}", f"Amt: {x['amount']}", x['description'])
