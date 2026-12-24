import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.connectors import indmoney as indmoney_mod
from modules.connectors import paasa as paasa_mod


def _write_sample_indmoney_summary(summary_path: Path) -> None:
    payload = {
        "demat_summary": {
            "asset_summary": {
                "scrip_details": [
                    {
                        "metadata": {
                            "symbol": "SOXL",
                            "name": "Direxion Daily Semiconductor Bull 3X",
                            "entity_type": "ETF",
                            "sector": "US ETF",
                            "live_price": 40.0,
                        },
                        "holdings": {
                            "quantity": 10.0,
                            "avg_price": 20.0,
                            "invested_amount": 200.0,
                        },
                    }
                ]
            }
        },
        "user_wallet_balance": {"available_balance": 50.0},
    }
    summary_path.write_text(json.dumps(payload), encoding="utf-8")


def test_indmoney_fetch_holdings_ttl_and_force_reload():
    with tempfile.TemporaryDirectory() as td:
        tmp_path = Path(td)
        summary_file = tmp_path / "holdings_summary.json"
        _write_sample_indmoney_summary(summary_file)

        with patch.object(indmoney_mod, "DATA_DIR", tmp_path), \
             patch.object(indmoney_mod, "SUMMARY_FILE", summary_file):
            conn = indmoney_mod.IndmoneyConnector()

            quotes_seq = [
                {"SOXL": {"price": 42.5, "prev_close": 41.0}},
                {"SOXL": {"price": 45.0, "prev_close": 41.0}},
                {"SOXL": {"price": 47.25, "prev_close": 41.0}},
            ]
            forex_calls = []

            def fake_forex(force_reload=False):
                forex_calls.append(force_reload)
                return 90.0

            with patch.object(conn, "get_forex_rate", side_effect=fake_forex), \
                 patch.object(conn, "fetch_live_quotes", side_effect=quotes_seq):
                # 1. Initial load populates cache
                h1 = conn.fetch_holdings()
                assert h1[0].current_price == 42.5
                assert forex_calls == [False]

                # 2. Within 60s TTL -> uses cached holdings
                h2 = conn.fetch_holdings()
                assert h2[0].current_price == 42.5
                assert len(forex_calls) == 1

                # 3. After TTL expiry -> automatically refreshes quotes
                conn._holdings_cache_time -= 120
                h3 = conn.fetch_holdings()
                assert h3[0].current_price == 45.0
                assert forex_calls == [False, False]

                # 4. Explicit force_reload=True -> bypasses TTL and forces forex reload too
                h4 = conn.fetch_holdings(force_reload=True)
                assert h4[0].current_price == 47.25
                assert forex_calls == [False, False, True]


def test_paasa_fetch_holdings_ttl_and_force_reload():
    with tempfile.TemporaryDirectory() as td:
        tmp_path = Path(td)
        stmt_file = tmp_path / "statement.xml"
        stmt_file.write_text(
            "<FlexQueryResponse><FlexStatements><FlexStatement accountId='U30531010' toDate='20261217'>"
            "<OpenPositions><OpenPosition symbol='IART' description='iShares' isin='IE000' position='10' markPrice='5.0' costBasisPrice='4.5' /></OpenPositions>"
            "<Trades><Trade symbol='IART' currency='USD' /></Trades>"
            "</FlexStatement></FlexStatements></FlexQueryResponse>",
            encoding="utf-8",
        )

        with patch.object(paasa_mod, "PAASA_DIR", tmp_path), \
             patch.object(paasa_mod, "STATEMENT_FILE", stmt_file):
            conn = paasa_mod.PaasaConnector()
            conn._cached_forex_rates = {
                "USD_INR": 90.0,
                "GBP_INR": 115.0,
                "EUR_INR": 100.0,
                "GBP_USD": 1.28,
                "EUR_USD": 1.11,
                "USD_USD": 1.0,
            }
            conn._forex_cache_time = 10**12

            quotes_seq = [
                {"IART": {"price": 5.1, "prev_close": 5.0}},
                {"IART": {"price": 5.3, "prev_close": 5.0}},
                {"IART": {"price": 5.4, "prev_close": 5.0}},
            ]
            with patch.object(conn, "fetch_live_quotes", side_effect=quotes_seq) as mock_fq:
                h1 = conn.fetch_holdings()
                assert h1[0].current_price == 5.1

                # Within 120s TTL -> uses cached holdings
                h2 = conn.fetch_holdings()
                assert h2[0].current_price == 5.1
                assert mock_fq.call_count == 1

                # After 120s TTL -> automatically refreshes
                conn._holdings_cache_time -= 240
                h3 = conn.fetch_holdings()
                assert h3[0].current_price == 5.3
                assert mock_fq.call_count == 2

                # force_reload=True -> bypasses cache and forwards force_reload=True
                h4 = conn.fetch_holdings(force_reload=True)
                assert h4[0].current_price == 5.4
                assert mock_fq.call_args.kwargs.get("force_reload") is True


def test_refresh_portfolio_forces_indmoney_and_paasa_reload():
    import api

    fake_portfolio = MagicMock()
    fake_portfolio.model_dump.return_value = {"status": "ok"}
    fake_entry = MagicMock()

    with patch.object(api, "_force_refresh_amfi_best_effort") as mock_amfi, \
         patch.object(api, "_get_tenant_entry", return_value=fake_entry), \
         patch.object(api, "get_or_sync_portfolio", return_value=fake_portfolio) as mock_sync, \
         patch.object(api, "_get_request_user", return_value=None):
        res = api.refresh_portfolio(authorization=None)
        assert res == {"status": "ok"}
        mock_amfi.assert_called_once()
        fake_entry.runtime.indmoney.fetch_holdings.assert_called_once_with(force_reload=True)
        fake_entry.runtime.paasa.fetch_holdings.assert_called_once_with(force_reload=True)
        mock_sync.assert_called_once_with(tenant_id=api.settings.DEFAULT_TENANT_ID, force=True)


def test_refresh_quotes_endpoint_applies_rbac_and_forces_reload():
    import api

    fake_portfolio = MagicMock()
    filtered_portfolio = MagicMock()
    filtered_portfolio.model_dump.return_value = {"status": "filtered"}
    fake_entry = MagicMock()

    with patch.object(api, "_force_refresh_amfi_best_effort") as mock_amfi, \
         patch.object(api, "_get_tenant_entry", return_value=fake_entry), \
         patch.object(api, "get_or_sync_portfolio", return_value=fake_portfolio) as mock_sync, \
         patch.object(api, "_get_request_user", return_value={"allowed_owners": ["Member2"], "tenant_id": "t-demo"}), \
         patch.object(api, "filter_portfolio_for_user", return_value=filtered_portfolio) as mock_filter:
        res = api.refresh_quotes_endpoint(authorization="Bearer tok")
        assert res == {"status": "filtered"}
        mock_amfi.assert_called_once()
        fake_entry.runtime.indmoney.fetch_holdings.assert_called_once_with(force_reload=True)
        fake_entry.runtime.paasa.fetch_holdings.assert_called_once_with(force_reload=True)
        mock_sync.assert_called_once_with(tenant_id="t-demo", force=True)
        mock_filter.assert_called_once_with(fake_portfolio, ["Member2"])


if __name__ == "__main__":
    test_indmoney_fetch_holdings_ttl_and_force_reload()
    test_paasa_fetch_holdings_ttl_and_force_reload()
    test_refresh_portfolio_forces_indmoney_and_paasa_reload()
    test_refresh_quotes_endpoint_applies_rbac_and_forces_reload()
    print("ALL INDMoney & SYNC REFRESH TESTS PASSED SUCCESSFULLY!")
