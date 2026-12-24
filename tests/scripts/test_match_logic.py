import re
from modules.connectors.dhan import DhanConnector
from modules.xirr import get_upstox_trades_detailed

dhan = DhanConnector()
holdings = dhan.fetch_holdings()
upstox_details = get_upstox_trades_detailed()

print(f"Total Dhan holdings: {len(holdings)}")
print(f"Total Upstox ISINs in detailed: {len(upstox_details)}")

for query in ["IRBINVIT", "INDIGRID", "NEXT50IETF", "ICICIB22", "GOLDBEES", "SILVERBEES"]:
    clean_q = re.sub(r"[^A-Za-z0-9]", "", query.upper())
    h_match = None
    for h in holdings:
        sym_clean = re.sub(r"[^A-Za-z0-9]", "", h.symbol.upper())
        name_clean = re.sub(r"[^A-Za-z0-9]", "", h.name.upper())
        isin_clean = h.isin.upper()
        if clean_q == sym_clean or clean_q in sym_clean or clean_q == isin_clean or clean_q in name_clean:
            h_match = h
            break
            
    if h_match:
        u_list = upstox_details.get(h_match.isin, [])
        print(f"Query '{query}' => Matched Dhan: {h_match.symbol} ({h_match.isin}) => Upstox txns: {len(u_list)}")
    else:
        print(f"Query '{query}' => No Dhan match")
