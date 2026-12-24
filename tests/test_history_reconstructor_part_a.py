import csv
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path

# Ensure root directory is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.history_reconstructor import (
    DiskPriceCache,
    _build_split_adjusted_qty_series,
    _load_indian_trades_by_owner,
    _load_paasa_trades_and_cash,
    canonicalize_symbol,
    reconstruct_part_a_series,
)
from modules.models import AssetClass, BrokerSource, CanonicalHolding


def test_split_adjusted_replay_continuity():
    """
    Simulate buying 10 shares @ ₹3,000 before a 10:1 split on 2024-06-03,
    then buying 5 more post-split shares on 2024-06-04.
    Yahoo split-adjusted close is ₹300 before split and ₹320 after split.
    Pre-split qty scales to 100 post-split shares so continuous value is ₹30,000 before
    split and ₹32,000 + ₹1,600 on 2024-06-04 (total 105 shares).
    """
    dates = ["2024-06-01", "2024-06-02", "2024-06-03", "2024-06-04"]
    raw_trades = [
        {"date": "2024-06-01", "side": "BUY", "qty": 10.0, "price": 3000.0, "amount_inr": 30000.0},
        {"date": "2024-06-04", "side": "BUY", "qty": 5.0, "price": 320.0, "amount_inr": 1600.0},
    ]
    splits = {"2024-06-03": 10.0}
    adj_qtys, costs, cfs = _build_split_adjusted_qty_series(dates, raw_trades, splits)

    assert adj_qtys == [100.0, 100.0, 100.0, 105.0]
    assert costs == [30000.0, 30000.0, 30000.0, 31600.0]
    assert cfs == [30000.0, 0.0, 0.0, 1600.0]


def test_trade_deduplication_and_paasa_cash_filter():
    with tempfile.TemporaryDirectory() as tmpdir:
        d = Path(tmpdir)
        tb = d / "tradebooks"
        tb.mkdir(parents=True)
        (d / "paasa").mkdir(parents=True)

        # Consolidated has TCS up to 2025-12-31
        with (tb / "consolidated_trades_master.tsv").open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t")
            w.writerow(["date", "source_broker", "symbol", "type", "quantity", "price", "amount", "notes"])
            w.writerow(["2025-01-10", "Zerodha", "TCS", "BUY", "5", "3500", "17500", ""])

        # 2025.csv duplicates TCS 2025-01-10 AND holds closed stock INFOSYS; 2026.csv adds new TCS buy
        with (tb / "2025.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["symbol", "isin", "trade_date", "trade_type", "quantity", "price", "trade_id"])
            w.writerow(["TCS", "INE467B01029", "2025-01-10", "buy", "5", "3500", "T1"])
            w.writerow(["INFY", "INE009A01021", "2025-02-01", "buy", "10", "1500", "T2"])
            w.writerow(["INFY", "INE009A01021", "2025-06-01", "sell", "10", "1700", "T3"])

        with (tb / "2026.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["symbol", "isin", "trade_date", "trade_type", "quantity", "price", "trade_id"])
            w.writerow(["TCS", "INE467B01029", "2026-02-01", "buy", "2", "3800", "T4"])

        # Paasa XML with 1 ETF trade + 1 CASH FX trade (which must be filtered out)
        (d / "paasa" / "statement.xml").write_text(
            """<FlexQueryResponse><FlexStatements><FlexStatement>
            <Trades>
              <Trade assetCategory="STK" symbol="LGQM" currency="EUR" tradeDate="20260302" quantity="7" tradePrice="16" ibCommission="-1" buySell="BUY" />
              <Trade assetCategory="CASH" symbol="EUR.USD" currency="USD" tradeDate="20260302" quantity="100" tradePrice="1.1" ibCommission="0" buySell="BUY" />
            </Trades>
            <CashReport><CashReportCurrency currency="USD" endingCash="500.0" /></CashReport>
            </FlexStatement></FlexStatements></FlexQueryResponse>""",
            encoding="utf-8",
        )

        indian = _load_indian_trades_by_owner(d, {})
        tcs_trades = indian[("Primary", "TCS")]
        # Must NOT double-count 2025-01-10 TCS, must include 2026-02-01 TCS
        assert len(tcs_trades) == 2
        assert sum(t["qty"] for t in tcs_trades) == 7.0
        # Closed stock INFY must still be present
        assert len(indian[("Primary", "INFY")]) == 2

        fx_maps = {"EUR": {"2026-03-02": 100.0}, "USD": {"2026-03-02": 90.0}, "INR": {}}
        paasa_tr, cash_usd = _load_paasa_trades_and_cash(d, fx_maps)
        assert list(paasa_tr.keys()) == [("Primary", "LGQM")]
        assert cash_usd == 500.0


def test_part_a_end_to_end_reconciliation_and_gifts():
    with tempfile.TemporaryDirectory() as tmpdir:
        d = Path(tmpdir)
        tb = d / "tradebooks"
        tb.mkdir(parents=True)

        # Primary bought MAFANG in 2025, then gifted to Dependent
        with (tb / "consolidated_trades_master.tsv").open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t")
            w.writerow(["date", "source_broker", "symbol", "type", "quantity", "price", "amount", "notes"])
            w.writerow(["2026-11-01", "Dhan", "MAFANG", "BUY", "100", "150", "15000", ""])
            w.writerow(["2026-11-01", "Zerodha", "TCS", "BUY", "10", "3800", "38000", ""])

        # SGB purchase
        with (d / "sgb_transactions_master.tsv").open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t")
            w.writerow(["Date", "Type", "SYMBOL", "Scheme Name", "Amount", "Unit", "Price"])
            w.writerow(["01-11-2026", "Purchase", "SGBMAY28.NS", "SGB May 28", "₹ 50,000.00", "10", "₹ 5,000.00"])

        live_holdings = [
            CanonicalHolding(
                holding_id="ZERODHA:TCS",
                source=BrokerSource.ZERODHA,
                owner="Primary",
                asset_class=AssetClass.EQUITY,
                symbol="TCS",
                name="TCS",
                quantity=10.0,
                average_price=3800.0,
                current_price=4000.0,
                invested_value=38000.0,
                current_value=40000.0,
                current_value_inr=40000.0,
            ),
            CanonicalHolding(
                holding_id="DHAN:Dependent:MAFANG",
                source=BrokerSource.DHAN,
                owner="Dependent",
                asset_class=AssetClass.INTERNATIONAL_MF,
                symbol="MAFANG",
                name="Mirae Asset NYSE FANG+ ETF",
                quantity=100.0,
                average_price=150.0,
                current_price=180.0,
                invested_value=15000.0,
                current_value=18000.0,
                current_value_inr=18000.0,
            ),
            CanonicalHolding(
                holding_id="DHAN:Dependent:SGBMAY28",
                source=BrokerSource.DHAN,
                owner="Dependent",
                asset_class=AssetClass.COMMODITIES,
                symbol="SGBMAY28",
                name="SGB May 2028",
                quantity=10.0,
                average_price=5000.0,
                current_price=12000.0,
                invested_value=50000.0,
                current_value=120000.0,
                current_value_inr=120000.0,
            ),
        ]

        def fake_fetcher(ticker: str, s_dt: date, e_dt: date, tz_off: float):
            prices = {}
            cur = s_dt
            while cur <= e_dt:
                if ticker.startswith("TCS"):
                    prices[cur.isoformat()] = 4000.0
                elif ticker.startswith("MAFANG"):
                    prices[cur.isoformat()] = 180.0
                elif ticker.startswith("GOLDBEES"):
                    prices[cur.isoformat()] = 100.0
                elif ticker in ("USDINR=X", "EURINR=X", "GBPINR=X"):
                    prices[cur.isoformat()] = 94.0
                cur += timedelta(days=1)
            return {"prices": prices, "splits": {}, "currency": "INR"}

        cache = DiskPriceCache(cache_dir=d / "yh_cache", fetcher=fake_fetcher)
        res = reconstruct_part_a_series(
            start_date=date(2026, 11, 1),
            end_date=date(2026, 11, 10),
            live_holdings=live_holdings,
            data_dir=d,
            price_cache=cache,
        )
        rec = res["reconciliation"]
        assert rec["live_today_inr"] == 178000.0  # 40k + 18k + 120k
        assert rec["reconstructed_today_inr"] == 178000.0
        assert rec["delta_inr"] == 0.0

        # Ensure Dependent owns MAFANG + SGBMAY28 on 2026-11-10 without double counting
        end_rows = [r for r in res["rows"] if r["snapshot_date"] == "2026-11-10"]
        dep_val = sum(r["current_value_inr"] for r in end_rows if r["owner"] == "Dependent")
        pri_val = sum(r["current_value_inr"] for r in end_rows if r["owner"] == "Primary")
        assert dep_val == 138000.0
        assert pri_val == 40000.0


def test_real_workspace_tradebooks_parse_cleanly():
    """Verify real workspace tradebook/SGB/Paasa files parse without errors."""
    d_dir = Path(__file__).resolve().parent.parent / "data"
    if not (d_dir / "tradebooks").exists():
        return
    indian = _load_indian_trades_by_owner(d_dir, {})
    assert len(indian) >= 50
    assert any(sym in ("TCS", "RELIANCE") for (_owner, sym) in indian)
    paasa_tr, cash_usd = _load_paasa_trades_and_cash(d_dir, {"USD": {}, "EUR": {}, "GBP": {}})
    assert len(paasa_tr) == 15
    assert cash_usd > 0
    assert canonicalize_symbol("ICICINIFTY") == "NIFTYIETF"
    assert canonicalize_symbol("BHINVIT-IV") == "INDUSINVIT"


if __name__ == "__main__":
    test_split_adjusted_replay_continuity()
    test_trade_deduplication_and_paasa_cash_filter()
    test_part_a_end_to_end_reconciliation_and_gifts()
    test_real_workspace_tradebooks_parse_cleanly()
    print("ALL STEP 4 PART-A RECONSTRUCTOR TESTS PASSED SUCCESSFULLY!")
