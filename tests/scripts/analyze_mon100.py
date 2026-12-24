import csv
from pathlib import Path
from collections import defaultdict

print("=== 1. Zerodha Trades for N100 and MON100 ===")
tb_dir = Path("data/tradebooks")
z_trades = []
for f in sorted(tb_dir.glob("20*.csv")):
    with open(f, "r", encoding="utf-8-sig") as fp:
        for r in csv.DictReader(fp):
            sym = r.get("symbol", "").strip()
            if sym in ("N100", "MON100", "MON200"):
                z_trades.append({
                    "file": f.name,
                    "date": r.get("trade_date"),
                    "symbol": sym,
                    "type": r.get("trade_type"),
                    "qty": float(r.get("quantity") or 0),
                    "price": float(r.get("price") or 0),
                    "trade_id": r.get("trade_id")
                })

print(f"Total Zerodha trades for N100/MON100: {len(z_trades)}")
buy_qty = sum(t["qty"] for t in z_trades if t["type"].lower() == "buy")
sell_qty = sum(t["qty"] for t in z_trades if t["type"].lower() == "sell")
buy_amt = sum(t["qty"] * t["price"] for t in z_trades if t["type"].lower() == "buy")
sell_amt = sum(t["qty"] * t["price"] for t in z_trades if t["type"].lower() == "sell")
print(f"Zerodha Buy Qty: {buy_qty}, Sell Qty: {sell_qty}, Net Qty: {buy_qty - sell_qty}")
print(f"Zerodha Buy Amt: ₹{buy_amt:,.2f}, Sell Amt: ₹{sell_amt:,.2f}")
print("First 3 trades:", z_trades[:3])
print("Last 3 trades:", z_trades[-3:])

print("\n=== 2. Upstox Trades for M100 / MON100 ===")
up_trades = []
with open("data/tradebooks/upstox_trades_master.tsv", "r", encoding="utf-8") as fp:
    for r in csv.DictReader(fp, delimiter="\t"):
        if any(x in (r["name"] + r["isin"]).upper() for x in ["M100", "MON100", "INF247L01023", "INF247L01AP3"]):
            up_trades.append(r)

print(f"Total Upstox trades: {len(up_trades)}")
up_buy_qty = sum(float(r["quantity"]) for r in up_trades if r["type"].upper() == "BUY")
up_sell_qty = sum(float(r["quantity"]) for r in up_trades if r["type"].upper() == "SELL")
up_buy_amt = sum(float(r["gross_amount"]) for r in up_trades if r["type"].upper() == "BUY")
up_sell_amt = sum(float(r["gross_amount"]) for r in up_trades if r["type"].upper() == "SELL")
print(f"Upstox Buy Qty: {up_buy_qty}, Sell Qty: {up_sell_qty}, Net Qty: {up_buy_qty - up_sell_qty}")
print(f"Upstox Buy Amt: ₹{up_buy_amt:,.2f}, Sell Amt: ₹{up_sell_amt:,.2f}")
print("Unique files:", set(r["source_file"] for r in up_trades))
