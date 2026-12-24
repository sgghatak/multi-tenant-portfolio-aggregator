import csv
from modules.connectors.dhan import DhanConnector

dhan = DhanConnector()
holdings = dhan.fetch_holdings()
print(f"Total Dhan holdings: {len(holdings)}")

# Load Upstox trades
with open("data/tradebooks/upstox_trades_master.tsv", "r", encoding="utf-8") as f:
    upstox_rows = list(csv.DictReader(f, delimiter="\t"))
print(f"Total Upstox trades loaded: {len(upstox_rows)}")

# Group Upstox by ISIN
upstox_by_isin = {}
for r in upstox_rows:
    isin = r["isin"]
    if isin not in upstox_by_isin:
        upstox_by_isin[isin] = {"qty": 0, "trades": 0, "name": r["name"]}
    q = float(r["quantity"])
    if r["type"] == "BUY":
        upstox_by_isin[isin]["qty"] += q
    else:
        upstox_by_isin[isin]["qty"] -= q
    upstox_by_isin[isin]["trades"] += 1

print("\n=== Matching Dhan Holdings with Upstox Transferred Holdings ===")
matched = 0
for h in holdings:
    up = upstox_by_isin.get(h.isin)
    if up:
        matched += 1
        print(f"MATCH: {h.symbol:<15} | ISIN: {h.isin} | Dhan Qty: {h.quantity:<6} | Upstox Net Qty: {up['qty']:<6.0f} | Upstox Trades: {up['trades']}")

print(f"\nTotal matched Dhan holdings: {matched}")
