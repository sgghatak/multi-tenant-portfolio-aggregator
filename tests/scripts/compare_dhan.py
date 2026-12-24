import csv
from collections import defaultdict
import requests
from modules.config import settings

tsv_path = 'data/tradebooks/consolidated_trades_master.tsv'
acc = defaultdict(lambda: {'qty': 0.0, 'cost': 0.0})
with open(tsv_path, 'r', encoding='utf-8') as f:
    for r in csv.DictReader(f, delimiter='\t'):
        sym = r.get('symbol', '').strip().upper()
        tt = r.get('type', 'BUY').upper()
        q = float(r.get('quantity') or 0.0)
        amt = float(r.get('amount') or 0.0)
        if tt == 'BUY':
            acc[sym]['qty'] += q
            acc[sym]['cost'] += amt
        elif tt == 'SELL':
            acc[sym]['qty'] -= q
            acc[sym]['cost'] -= amt

url = 'https://api.dhan.co/v2/holdings'
headers = {'access-token': settings.DHAN_ACCESS_TOKEN, 'client-id': settings.DHAN_CLIENT_ID}
data = requests.get(url, headers=headers).json()
raw = data if isinstance(data, list) else data.get('data', [])

print(f"{'SYMBOL':15} | {'DHAN QTY':10} | {'DHAN AVG':10} | {'MASTER QTY':10} | {'MASTER AVG':10}")
print('-' * 65)
for item in raw:
    sym = (item.get('tradingSymbol') or item.get('symbolName', '')).upper()
    qty = float(item.get('totalQty', 0) or item.get('availableQty', 0))
    dhan_avg = float(item.get('avgCostPrice', 0))
    if sym in acc:
        m_qty = acc[sym]['qty']
        m_avg = acc[sym]['cost'] / m_qty if m_qty else 0
        print(f"{sym:15} | {qty:10.1f} | {dhan_avg:10.2f} | {m_qty:10.1f} | {m_avg:10.2f}")
