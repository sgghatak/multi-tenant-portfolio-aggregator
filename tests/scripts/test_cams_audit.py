from pathlib import Path
import csv
from collections import defaultdict

tb_dir = Path("data/tradebooks")
seen_exact = defaultdict(int)
total_trades = 0

for f in sorted(tb_dir.glob("20*.csv")):
    with open(f, "r", encoding="utf-8-sig") as fp:
        for r in csv.DictReader(fp):
            total_trades += 1
            # Unique trade key: date, symbol, order_id, trade_id
            key = (r.get("trade_date"), r.get("symbol"), r.get("order_id"), r.get("trade_id"))
            seen_exact[key] += 1

dups = {k: v for k, v in seen_exact.items() if v > 1}
print(f"Total Zerodha trades: {total_trades}")
print(f"Exact Duplicate Trades (same date, symbol, order_id, trade_id): {len(dups)}")
