import requests

resp = requests.get('http://127.0.0.1:8000/api/portfolio')
data = resp.json()

for h in data.get('holdings', []):
    if h.get('symbol') in ['MON100', 'MAFANG', 'IRBINVIT']:
        print(f"[{h.get('symbol')}] Qty: {h.get('quantity')} | AvgPrice: {h.get('average_price')} | Invested: {h.get('invested_value')} | CurrentVal: {h.get('current_value')} | PnL: {h.get('unrealized_pnl')} ({h.get('pnl_percentage')}%) | XIRR: {h.get('xirr_percentage')}%")
