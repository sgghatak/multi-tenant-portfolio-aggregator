import json
import os
import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.amfi import IST, get_latest_milestone_ist, get_next_milestone_delta_seconds
from modules.connectors.cams_kfintech import CamsKfintechConnector
from modules.models import AssetClass, BrokerSource, CanonicalHolding


def _make_cached_mf(nav: float = 183.53, units: float = 100.0, cost: float = 10000.0) -> CanonicalHolding:
    val = round(units * nav, 2)
    pnl = round(val - cost, 2)
    return CanonicalHolding(
        holding_id="MF:Primary:INF769K01BI1:7994457493",
        source=BrokerSource.KFINTECH,
        source_account="Mirae Asset Mutual Fund (Folio: 7994457493)",
        owner="Primary",
        asset_class=AssetClass.DOMESTIC_MF,
        symbol="Mirae Asset Large and Mid...",
        isin="INF769K01BI1",
        name="Mirae Asset Large and Midcap Fund - Direct Plan [Mirae Asset Mutual Fund]",
        quantity=units,
        average_price=round(cost / units, 2),
        currency="INR",
        current_price=nav,
        previous_close=182.54,
        day_change=0.99,
        day_change_percentage=0.54,
        nav_date="27-Nov-2026",
        invested_value=cost,
        current_value=val,
        unrealized_pnl=pnl,
        pnl_percentage=round((pnl / cost) * 100.0, 2),
        forex_rate=1.0,
        current_value_inr=val,
    )


def _setup_connector_with_cache(tmp_path: Path, holding: CanonicalHolding) -> tuple[CamsKfintechConnector, Path]:
    stmt_dir = tmp_path / "statements"
    stmt_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = stmt_dir / "dummy_cas.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 dummy")
    os.utime(pdf_path, (1000, 1000))

    cache_file = tmp_path / "cams_holdings_cache.json"
    cache_file.write_text(
        json.dumps(
            {
                "holdings": [holding.model_dump()],
                "last_status": "connected",
                "last_error": None,
                "statement_date": "29 Nov 2026",
                "age_days": 0,
                "last_synced_at": "2026-11-29T14:30:00",
            },
            default=str,
        ),
        encoding="utf-8",
    )
    os.utime(cache_file, (2000, 2000))

    conn = CamsKfintechConnector(statement_dir=stmt_dir, cache_dir=tmp_path)
    return conn, cache_file


def test_cached_cams_holdings_refresh_with_live_amfi_navs(tmp_path: Path):
    conn, cache_file = _setup_connector_with_cache(tmp_path, _make_cached_mf(nav=183.53, units=100.0, cost=10000.0))

    with (
        patch("modules.connectors.cams_kfintech.get_latest_nav", return_value=(185.768, "01-Dec-2026")),
        patch(
            "modules.connectors.cams_kfintech.get_scheme_day_change",
            return_value=(184.50, 1.268, 0.69, "01-Dec-2026"),
        ),
    ):
        holdings = conn.fetch_holdings(force_reload=False)

    assert len(holdings) == 1
    h = holdings[0]
    assert h.current_price == 185.768
    assert h.nav_date == "01-Dec-2026"
    assert h.current_value == 18576.8
    assert h.current_value_inr == 18576.8
    assert h.unrealized_pnl == 8576.8
    assert h.previous_close == 184.5
    assert h.day_change == 1.268
    assert h.day_change_percentage == 0.69

    # Cache file on disk must also be updated so subsequent reads see latest NAVs
    saved = json.loads(cache_file.read_text(encoding="utf-8"))
    assert saved["holdings"][0]["current_price"] == 185.768
    assert saved["holdings"][0]["nav_date"] == "01-Dec-2026"


def test_cached_cams_holdings_keep_newer_nav_date_over_lagging_history(tmp_path: Path):
    conn, _ = _setup_connector_with_cache(tmp_path, _make_cached_mf(nav=185.768))

    with (
        patch("modules.connectors.cams_kfintech.get_latest_nav", return_value=(186.90, "02-Dec-2026")),
        patch(
            "modules.connectors.cams_kfintech.get_scheme_day_change",
            return_value=(184.50, 1.268, 0.69, "01-Dec-2026"),
        ),
    ):
        holdings = conn.fetch_holdings(force_reload=False)

    assert holdings[0].current_price == 186.9
    assert holdings[0].nav_date == "02-Dec-2026"


def test_cached_cams_holdings_preserve_values_when_amfi_unavailable(tmp_path: Path):
    conn, _ = _setup_connector_with_cache(tmp_path, _make_cached_mf(nav=183.53))

    with (
        patch("modules.connectors.cams_kfintech.get_latest_nav", return_value=None),
        patch("modules.connectors.cams_kfintech.get_scheme_day_change", return_value=None),
    ):
        holdings = conn.fetch_holdings(force_reload=False)

    assert holdings[0].current_price == 183.53
    assert holdings[0].nav_date == "27-Nov-2026"
    assert holdings[0].day_change_percentage == 0.54


def test_amfi_milestones_cover_overnight_afternoon_and_evening_ist():
    t_0100 = datetime(2026, 12, 2, 1, 0, tzinfo=IST)
    assert get_latest_milestone_ist(t_0100) == datetime(2026, 12, 1, 22, 30, tzinfo=IST)
    assert get_next_milestone_delta_seconds(t_0100) == 3660.0  # 02:01 IST

    t_2100 = datetime(2026, 12, 2, 21, 0, tzinfo=IST)
    assert get_latest_milestone_ist(t_2100) == datetime(2026, 12, 2, 14, 0, tzinfo=IST)
    assert get_next_milestone_delta_seconds(t_2100) == 5460.0  # 22:31 IST

    t_2300 = datetime(2026, 12, 2, 23, 0, tzinfo=IST)
    assert get_latest_milestone_ist(t_2300) == datetime(2026, 12, 2, 22, 30, tzinfo=IST)
    assert get_next_milestone_delta_seconds(t_2300) == 10860.0  # next day 02:01 IST
