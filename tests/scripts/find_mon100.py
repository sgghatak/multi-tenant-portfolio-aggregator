from modules.xirr import get_zerodha_tradebooks, get_upstox_trades, get_dhan_trades
from modules.connectors.dhan import DhanConnector
from modules.connectors.kite import KiteConnector

zt = get_zerodha_tradebooks()
ut = get_upstox_trades()
dt = get_dhan_trades()

print("=== 1. Checking Dhan Holdings for MON100 ===")
dhan = DhanConnector()
d_holdings = dhan.fetch_holdings()
for h in d_holdings:
    if "MON" in h.symbol or "100" in h.symbol or "NAS" in (h.name or "").upper():
        print(f"Dhan Holding: Symbol='{h.symbol}' | Name='{h.name}' | ISIN='{h.isin}' | Qty={h.quantity} | AvgPrice={h.average_price} | Cost={h.invested_value} | LTP={h.current_price}")

print("\n=== 2. Checking Zerodha Holdings for MON100 ===")
kite = KiteConnector()
try:
    k_holdings = kite.fetch_holdings()
    for h in k_holdings:
        if "MON" in h.symbol or "100" in h.symbol or "NAS" in (h.name or "").upper():
            print(f"Kite Holding: Symbol='{h.symbol}' | Name='{h.name}' | ISIN='{h.isin}' | Qty={h.quantity} | AvgPrice={h.average_price}")
except Exception as e:
    print(f"Kite fetch error: {e}")

print("\n=== 3. Checking Zerodha Tradebooks for MON100 / M100 / ISIN ===")
for k in zt.keys():
    if any(x in k.upper() for x in ["MON", "100", "NAS", "MOT", "INF247L01023"]):
        trades = zt[k]
        qty = sum(t[2] for t in trades)
        amt = sum(t[1] for t in trades)
        print(f"Zerodha Tradebook [{k}]: {len(trades)} trades | Net Qty: {qty} | Total Amt: {amt}")

print("\n=== 4. Checking Upstox Trades for MON100 / M100 / ISIN ===")
for k in ut.keys():
    if any(x in k.upper() for x in ["MON", "100", "NAS", "MOT", "INF247L01023"]):
        trades = ut[k]
        qty = sum(t[2] for t in trades)
        amt = sum(t[1] for t in trades)
        print(f"Upstox [{k}]: {len(trades)} trades | Net Qty: {qty} | Total Amt: {amt}")

print("\n=== 5. Checking Dhan API Trades for MON100 / M100 / ISIN ===")
for k in dt.keys():
    if any(x in k.upper() for x in ["MON", "100", "NAS", "MOT", "INF247L01023"]):
        trades = dt[k]
        qty = sum(t[2] for t in trades)
        amt = sum(t[1] for t in trades)
        print(f"Dhan Trades [{k}]: {len(trades)} trades | Net Qty: {qty} | Total Amt: {amt}")
