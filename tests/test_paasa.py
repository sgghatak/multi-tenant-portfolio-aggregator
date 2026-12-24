import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.connectors import paasa as paasa_mod


def test_merge_historical_trades_preserves_and_dedupes():
    with tempfile.TemporaryDirectory() as td:
        tmp_path = Path(td)
        legacy = tmp_path / "legacy_trades_u00000001.xml"
        legacy.write_text(
            """<?xml version='1.0' encoding='utf-8'?>
<LegacyTrades accountId="U00000001">
  <Trades>
    <Trade symbol="IART" dateTime="20260428;041156" buySell="BUY" quantity="20" tradePrice="5.65" transactionID="1001" />
    <Trade symbol="SPYL" dateTime="20260601;101500" buySell="BUY" quantity="10" tradePrice="17.5" transactionID="1002" />
  </Trades>
</LegacyTrades>""",
            encoding="utf-8",
        )

        prev_stmt = tmp_path / "statement.xml"
        prev_stmt.write_text(
            """<FlexQueryResponse><FlexStatements count="1"><FlexStatement accountId="U00000002">
<OpenPositions><OpenPosition symbol="IART" position="20" markPrice="5.0" costBasisPrice="5.65" /></OpenPositions>
<Trades>
  <Trade symbol="IART" dateTime="20260428;041156" buySell="BUY" quantity="20" tradePrice="5.65" transactionID="1001" />
  <Trade symbol="XUSE" dateTime="20261208;090000" buySell="BUY" quantity="5" tradePrice="5.30" transactionID="2001" />
</Trades>
</FlexStatement></FlexStatements></FlexQueryResponse>""",
            encoding="utf-8",
        )

        incoming_xml = """<FlexQueryResponse><FlexStatements count="1"><FlexStatement accountId="U00000002">
<OpenPositions><OpenPosition symbol="IART" position="20" markPrice="5.1" costBasisPrice="5.65" /></OpenPositions>
<Trades>
  <Trade symbol="XUSE" dateTime="20261208;090000" buySell="BUY" quantity="5" tradePrice="5.30" transactionID="2001" />
  <Trade symbol="WSML" dateTime="20261209;110000" buySell="BUY" quantity="4" tradePrice="10.1" transactionID="2002" />
</Trades>
</FlexStatement></FlexStatements></FlexQueryResponse>"""

        merged = paasa_mod._merge_historical_trades(incoming_xml, tmp_path, prev_stmt)
        root = ET.fromstring(merged)
        trades = root.findall(".//Trade")
        assert [t.get("transactionID") for t in trades] == ["1001", "1002", "2001", "2002"]


def test_unexpected_empty_positions_guard():
    with tempfile.TemporaryDirectory() as td:
        tmp_path = Path(td)
        prev_stmt = tmp_path / "statement.xml"
        prev_stmt.write_text(
            "<FlexQueryResponse><FlexStatements><FlexStatement>"
            "<OpenPositions><OpenPosition symbol='IART' position='20' /></OpenPositions>"
            "</FlexStatement></FlexStatements></FlexQueryResponse>",
            encoding="utf-8",
        )
        empty_xml = (
            "<FlexQueryResponse><FlexStatements><FlexStatement>"
            "<OpenPositions></OpenPositions>"
            "</FlexStatement></FlexStatements></FlexQueryResponse>"
        )
        valid_xml = (
            "<FlexQueryResponse><FlexStatements><FlexStatement>"
            "<OpenPositions><OpenPosition symbol='IART' position='20' /></OpenPositions>"
            "</FlexStatement></FlexStatements></FlexQueryResponse>"
        )

        assert paasa_mod._has_unexpected_empty_positions(empty_xml, prev_stmt) is True
        assert paasa_mod._has_unexpected_empty_positions(valid_xml, prev_stmt) is False
        assert paasa_mod._has_unexpected_empty_positions(empty_xml, tmp_path / "missing.xml") is False


def test_sync_flex_statement_guards_empty_and_merges_legacy():
    with tempfile.TemporaryDirectory() as td:
        tmp_path = Path(td)
        stmt_file = tmp_path / "statement.xml"
        state_file = tmp_path / "sync_state.json"
        legacy_file = tmp_path / "legacy_trades_u00000001.xml"

        stmt_file.write_text(
            "<FlexQueryResponse><FlexStatements><FlexStatement accountId='U00000001'>"
            "<OpenPositions><OpenPosition symbol='IART' position='210' markPrice='4.9' costBasisPrice='5.78' /></OpenPositions>"
            "<Trades />"
            "</FlexStatement></FlexStatements></FlexQueryResponse>",
            encoding="utf-8",
        )
        legacy_file.write_text(
            "<LegacyTrades><Trades>"
            "<Trade symbol='IART' dateTime='20260428;041156' buySell='BUY' quantity='210' tradePrice='5.78' transactionID='9001' />"
            "</Trades></LegacyTrades>",
            encoding="utf-8",
        )

        with patch.object(paasa_mod, "PAASA_DIR", tmp_path), \
             patch.object(paasa_mod, "STATEMENT_FILE", stmt_file), \
             patch.object(paasa_mod, "SYNC_STATE_FILE", state_file), \
             patch.object(paasa_mod.time, "sleep", lambda _secs: None):
            conn = paasa_mod.PaasaConnector()
            conn.token = "tok"
            conn.query_id = "9999999"

            send_resp = MagicMock(
                status_code=200,
                text="<FlexStatementResponse><ReferenceCode>REF1</ReferenceCode></FlexStatementResponse>",
            )
            empty_resp = MagicMock(
                status_code=200,
                text="<FlexQueryResponse><FlexStatements><FlexStatement accountId='U00000001'><OpenPositions></OpenPositions><Trades></Trades></FlexStatement></FlexStatements></FlexQueryResponse>",
            )

            with patch.object(paasa_mod.httpx, "get", side_effect=[send_resp, empty_resp]):
                ok = conn.sync_flex_statement(force=True)
            assert ok is True
            assert conn.last_sync_status == "empty_statement"
            assert ET.parse(stmt_file).getroot().find(".//FlexStatement").get("accountId") == "U00000001"

            state_file.unlink()
            migrated_resp = MagicMock(
                status_code=200,
                text="<FlexQueryResponse><FlexStatements><FlexStatement accountId='U00000002'><OpenPositions><OpenPosition symbol='IART' position='210' markPrice='4.98' costBasisPrice='5.78' /></OpenPositions><Trades></Trades></FlexStatement></FlexStatements></FlexQueryResponse>",
            )
            with patch.object(paasa_mod.httpx, "get", side_effect=[send_resp, migrated_resp]):
                ok = conn.sync_flex_statement(force=True)
            assert ok is True
            assert conn.last_sync_status == "success"

            saved_root = ET.parse(stmt_file).getroot()
            assert saved_root.find(".//FlexStatement").get("accountId") == "U00000002"
            assert len(saved_root.findall(".//OpenPosition")) == 1
            assert [t.get("transactionID") for t in saved_root.findall(".//Trade")] == ["9001"]


def test_paasa_nan_previous_close_is_sanitized():
    import json
    import types
    from modules.models import AggregatedPortfolio
    from modules.history_store import _holding_day_pnl_inr

    with tempfile.TemporaryDirectory() as td:
        tmp_path = Path(td)
        stmt_file = tmp_path / "statement.xml"
        stmt_file.write_text(
            "<FlexQueryResponse><FlexStatements><FlexStatement accountId='U00000002' toDate='20261218'>"
            "<OpenPositions><OpenPosition symbol='XSFD' isin='LU0328476410' description='X S&amp;P SLCT' position='12' markPrice='27.61' costBasisPrice='27.21' /></OpenPositions>"
            "<Trades><Trade symbol='XSFD' currency='USD' /></Trades>"
            "</FlexStatement></FlexStatements></FlexQueryResponse>",
            encoding="utf-8",
        )
        fake_fi = types.SimpleNamespace(
            last_price=27.61,
            previous_close=None,
            regular_market_previous_close=float("nan"),
            currency="USD",
        )
        fake_ticker = MagicMock(fast_info=fake_fi)
        with patch.object(paasa_mod, "PAASA_DIR", tmp_path),              patch.object(paasa_mod, "STATEMENT_FILE", stmt_file),              patch("yfinance.Ticker", return_value=fake_ticker):
            conn = paasa_mod.PaasaConnector()
            conn._cached_forex = {"GBP_INR": 115.0, "EUR_INR": 100.0, "USD_INR": 92.5, "GBP_USD": 1.25, "EUR_USD": 1.08, "USD_USD": 1.0}
            conn._forex_cache_time = 10**12
            holdings = conn.fetch_holdings(force_reload=True)

        assert len(holdings) == 1
        h = holdings[0]
        assert h.symbol == "XSFD"
        assert h.current_price == 27.61
        assert h.previous_close is None
        assert h.day_change is None
        assert h.day_change_percentage is None
        assert _holding_day_pnl_inr(h) == 0.0

        # Also ensure post-init NaN mutation is sanitized by AggregatedPortfolio.model_dump & history helper
        h.day_change = float("nan")
        h.previous_close = float("inf")
        assert _holding_day_pnl_inr(h) == 0.0
        dumped = AggregatedPortfolio(holdings=[h]).model_dump()
        encoded = json.dumps(dumped, allow_nan=False)
        assert "XSFD" in encoded


def test_indmoney_nan_previous_close_is_sanitized():
    import types
    from modules.connectors import indmoney as indmoney_mod

    fake_fi = types.SimpleNamespace(
        last_price=37.0,
        previous_close=None,
        regular_market_previous_close=float("nan"),
        currency="USD",
    )
    fake_ticker = MagicMock(fast_info=fake_fi)
    conn = indmoney_mod.IndmoneyConnector()
    with patch("yfinance.Ticker", return_value=fake_ticker):
        quotes = conn.fetch_live_quotes(["SOXL"], force_reload=True)
    assert quotes["SOXL"] == {"price": 37.0, "prev_close": None}


if __name__ == "__main__":
    test_merge_historical_trades_preserves_and_dedupes()
    test_unexpected_empty_positions_guard()
    test_sync_flex_statement_guards_empty_and_merges_legacy()
    test_paasa_nan_previous_close_is_sanitized()
    test_indmoney_nan_previous_close_is_sanitized()
    print("ALL PAASA TESTS PASSED SUCCESSFULLY!")
