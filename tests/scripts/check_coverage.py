import json, urllib.request
from modules.xirr import get_zerodha_tradebooks, get_upstox_trades, get_cams_raw_data, get_sgb_transactions

data = json.loads(urllib.request.urlopen("http://127.0.0.1:8000/api/portfolio").read())
holdings = data.get("holdings", [])
print(f"Total holdings in portfolio: {len(holdings)}")

z_trades = get_zerodha_tradebooks()
u_trades = get_upstox_trades()
sgb_trades = get_sgb_transactions()
cas = get_cams_raw_data()

cas_schemes = set()
for f in cas.get("folios", []):
    for s in f.get("schemes", []):
        cas_schemes.add(s.get("scheme", "").strip().lower())
        if s.get("isin"):
            cas_schemes.add(s.get("isin", "").strip().lower())

counts_by_source = {"ZERODHA": 0, "DHAN": 0, "CAMS": 0, "KFINTECH": 0}
has_txns = 0
missing_txns = []

for h in holdings:
    src = h.get("source")
    sym = h.get("symbol", "").strip()
    name = h.get("name", "").strip().lower()
    clean_sym = sym.replace("-GB", "").replace(".NS", "").replace("-RR", "").replace("-IV", "")
    isin = (h.get("isin") or "").strip().lower()
    
    found = False
    if src == "ZERODHA":
        if sym in z_trades or clean_sym in z_trades or sym in sgb_trades or clean_sym in sgb_trades:
            found = True
    elif src == "DHAN":
        if sym in u_trades or clean_sym in u_trades or isin in u_trades:
            found = True
    elif src in ("CAMS", "KFINTECH"):
        if name in cas_schemes or isin in cas_schemes or any(name in cs for cs in cas_schemes):
            found = True
            
    if found:
        has_txns += 1
    else:
        missing_txns.append(f"{src}: {sym} | {h.get('name')}")

print(f"Holdings with transaction data available: {has_txns} / {len(holdings)}")
if missing_txns:
    print(f"Holdings without transaction data ({len(missing_txns)}):")
    for m in missing_txns[:10]:
        print("  -", m)
