from modules.connectors.dhan import DhanConnector
holdings = DhanConnector().fetch_holdings()
targets = ["MON100", "MAFANG", "IRBINVIT", "NEXT50IETF", "MIDCAPETF", "ICICIB22"]
for h in holdings:
    if h.symbol in targets:
        print(f"{h.symbol:12} | Qty: {h.quantity:7.1f} | Avg: {h.average_price:7.2f} | Inv: {h.invested_value:10.2f} | PnL: {h.unrealized_pnl:10.2f} ({h.pnl_percentage:6.1f}%)")
