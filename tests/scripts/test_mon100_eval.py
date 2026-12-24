import csv
from datetime import datetime, date
from pathlib import Path

today = date.today()
tsv_path = Path("data/tradebooks/consolidated_trades_master.tsv")

mon100_trades = []
with open(tsv_path, "r", encoding="utf-8") as f:
    for r in csv.DictReader(f, delimiter="\t"):
        if r["symbol"] == "MON100":
            dt = datetime.strptime(r["date"], "%Y-%m-%d").date()
            mon100_trades.append({
                "date": dt,
                "broker": r["source_broker"],
                "type": r["type"],
                "units": float(r["quantity"]),
                "price": float(r["price"]),
                "amount": float(r["amount"]),
                "notes": r["notes"]
            })

mon100_trades.sort(key=lambda x: x["date"])
cur_price = 311.42
running_bal = 0.0
evaluated = []

for t in mon100_trades:
    running_bal += t["units"]
    cur_val = t["units"] * cur_price
    pnl = cur_val - t["amount"]
    pnl_pct = (pnl / t["amount"] * 100.0) if t["amount"] > 0 else 0.0
    days = (today - t["date"]).days
    years = days / 365.25
    xirr = ((cur_val / t["amount"]) ** (1.0 / years) - 1.0) * 100.0 if years > 0.08 else pnl_pct
    tax_type = "LTCG" if days > 365 else "STCG"
    tax_rate = 12.5 if days > 365 else 20.0
    tax_pay = round(pnl * (tax_rate / 100.0), 2) if pnl > 0 else 0.0
    evaluated.append({
        "date": str(t["date"]),
        "type": f"PURCHASE ({t['broker']})",
        "amount": t["amount"],
        "units": t["units"],
        "nav": t["price"],
        "status": "BUY",
        "current_value": round(cur_val, 2),
        "pnl": round(pnl, 2),
        "pnl_percentage": round(pnl_pct, 2),
        "xirr_percentage": round(xirr, 2),
        "balance_units": round(running_bal, 2),
        "gain_type": tax_type,
        "tax_payable": tax_pay,
        "notes": t["notes"]
    })

print(f"Total MON100 evaluated: {len(evaluated)} trades")
print(f"Final Balance: {running_bal} units")
total_cost = sum(t["amount"] for t in evaluated)
total_val = sum(t["current_value"] for t in evaluated)
tot_pnl = total_val - total_cost
print(f"Total Cost: INR {total_cost:,.2f}")
print(f"Total Value: INR {total_val:,.2f}")
print(f"Total P&L: INR {tot_pnl:,.2f} ({tot_pnl / total_cost * 100:.2f}%)")
print("First 3 lots:", evaluated[:3])
print("Last 3 lots:", evaluated[-3:])
