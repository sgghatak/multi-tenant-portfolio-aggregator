import csv
from datetime import datetime, date
from collections import defaultdict
from modules.connectors.dhan import DhanConnector
from modules.xirr import calculate_xirr, get_dhan_trades

# Test Upstox + Dhan detailed ledger logic
dhan = DhanConnector()
holdings = {h.isin: h for h in dhan.fetch_holdings()}
dhan_trades = get_dhan_trades()

# Load Upstox trades detailed
upstox_trades_by_isin = defaultdict(list)
with open("data/tradebooks/upstox_trades_master.tsv", "r", encoding="utf-8") as f:
    reader = csv.DictReader(f, delimiter="\t")
    for r in reader:
        dt = datetime.strptime(r["date"], "%Y-%m-%d").date()
        isin = r["isin"]
        qty = float(r["quantity"])
        price = float(r["price"])
        gross_amt = float(r["gross_amount"])
        ttype = r["type"].upper()
        upstox_trades_by_isin[isin].append({
            "date": dt,
            "type": ttype,
            "units": qty,
            "price": price,
            "amount": gross_amt,
            "source": "UPSTOX",
            "file": r["source_file"]
        })

print(f"Loaded Upstox trade lists for {len(upstox_trades_by_isin)} ISINs.")

# Let's inspect IRBINVIT (INE183W23014)
h = holdings.get("INE183W23014")
if h:
    raw_trades = upstox_trades_by_isin.get("INE183W23014", [])
    raw_trades.sort(key=lambda x: x["date"])
    print(f"\n{h.symbol} has {len(raw_trades)} trades in Upstox.")
    print("First 3 trades:", raw_trades[:3])
    print("Last 3 trades:", raw_trades[-3:])
    total_bought = sum(t["units"] for t in raw_trades if t["type"] == "BUY")
    total_sold = sum(t["units"] for t in raw_trades if t["type"] == "SELL")
    print(f"Total bought: {total_bought}, Total sold: {total_sold}, Net: {total_bought - total_sold}")
