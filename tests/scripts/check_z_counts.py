from modules.xirr import get_zerodha_trades_detailed

zd = get_zerodha_trades_detailed()
print([k for k in zd.keys() if 'EMBASSY' in k or 'MINDSPACE' in k])
