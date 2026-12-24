import json
import os
import re
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Optional, Tuple, Any
try:
    from loguru import logger
except ImportError:
    import logging
    logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))

CACHE_FILE = Path(__file__).resolve().parent.parent / "data" / "amfi_navs_cache.json"
HISTORY_CACHE_FILE = Path(__file__).resolve().parent.parent / "data" / "amfi_nav_history_cache.json"

_memory_cache: Optional[Dict[str, Any]] = None
_history_memory_cache: Optional[Dict[str, Any]] = None

def _clean_str(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]", "", s).lower()

_MILESTONES_IST = ((2, 0), (14, 0), (22, 30))


def get_latest_milestone_ist(now_ist: Optional[datetime] = None) -> datetime:
    """
    Returns the most recent boundary checkpoint (02:00 AM, 14:00 PM, or 22:30 PM IST).
    - 02:00 AM IST: Domestic Indian MFs consolidated (overnight catch-up).
    - 14:00 PM IST: International / Feeder MFs updated.
    - 22:30 PM IST: Same-evening Domestic Indian MF EOD NAVs.
    """
    if now_ist is None:
        now_ist = datetime.now(timezone.utc).astimezone(IST)
    today_checkpoints = [
        now_ist.replace(hour=h, minute=m, second=0, microsecond=0)
        for h, m in _MILESTONES_IST
    ]
    reached = [t for t in today_checkpoints if t <= now_ist]
    if reached:
        return reached[-1]
    last_h, last_m = _MILESTONES_IST[-1]
    return (now_ist - timedelta(days=1)).replace(hour=last_h, minute=last_m, second=0, microsecond=0)


def get_next_milestone_delta_seconds(now_ist: Optional[datetime] = None) -> float:
    """
    Computes seconds remaining until the next scheduled sync milestone (02:01, 14:01, or 22:31 IST).
    Adds a 1-minute buffer past the checkpoint for AMFI publication.
    """
    if now_ist is None:
        now_ist = datetime.now(timezone.utc).astimezone(IST)
    targets = [
        (now_ist + timedelta(days=day_offset)).replace(hour=h, minute=m + 1, second=0, microsecond=0)
        for day_offset in (0, 1)
        for h, m in _MILESTONES_IST
    ]
    future_targets = [t for t in targets if t > now_ist]
    next_target = min(future_targets)
    return (next_target - now_ist).total_seconds()


def is_amfi_cache_fresh(cache_file: Path) -> bool:
    """
    Checks if cache file exists and was created AFTER the most recent milestone (02:00, 14:00, or 22:30 IST).
    """
    if not cache_file.exists():
        return False
    try:
        mtime = os.path.getmtime(cache_file)
        cache_time_ist = datetime.fromtimestamp(mtime, tz=timezone.utc).astimezone(IST)
        latest_milestone = get_latest_milestone_ist()
        return cache_time_ist >= latest_milestone
    except Exception:
        return False

def load_amfi_navs(force_refresh: bool = False) -> Dict[str, Any]:
    global _memory_cache
    now_ist = datetime.now(timezone.utc).astimezone(IST)
    latest_milestone = get_latest_milestone_ist(now_ist)

    # Check memory cache against latest milestone
    if not force_refresh and _memory_cache is not None:
        cached_at = _memory_cache.get("updated_at", 0)
        cache_time_ist = datetime.fromtimestamp(cached_at, tz=timezone.utc).astimezone(IST)
        if cache_time_ist >= latest_milestone:
            return _memory_cache

    # Check disk cache against milestone boundary
    if not force_refresh and is_amfi_cache_fresh(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                _memory_cache = json.load(f)
                return _memory_cache
        except Exception as e:
            logger.debug(f"[AMFI] Could not read disk cache: {e}")

    # Fetch fresh bulk data from AMFI portal
    url = "https://portal.amfiindia.com/spages/NAVAll.txt"
    by_isin = {}
    by_code = {}
    by_clean_name = {}

    try:
        logger.info("[AMFI] Fetching latest daily NAVs from official AMFI portal...")
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; PortfolioAggregator/1.0)"})
        with urllib.request.urlopen(req, timeout=12) as response:
            raw_text = response.read().decode("utf-8", errors="ignore")

        for line in raw_text.splitlines():
            parts = line.strip().split(";")
            if len(parts) >= 6:
                code = parts[0].strip()
                isin1 = parts[1].strip()
                isin2 = parts[2].strip()
                name = parts[3].strip()
                try:
                    nav = float(parts[-2].strip())
                    nav_date = parts[-1].strip()
                    val = {"nav": nav, "date": nav_date, "name": name, "code": code}

                    if code and code.isdigit():
                        by_code[code] = val
                    if isin1 and isin1 != "-" and isin1.startswith("INF"):
                        by_isin[isin1] = val
                    if isin2 and isin2 != "-" and isin2.startswith("INF"):
                        by_isin[isin2] = val
                    if name:
                        clean_n = _clean_str(name)
                        by_clean_name[clean_n] = val
                except ValueError:
                    continue

        data = {
            "by_isin": by_isin,
            "by_code": by_code,
            "by_clean_name": by_clean_name,
            "updated_at": time.time(),
        }

        # Save to disk cache
        try:
            CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except Exception as ce:
            logger.debug(f"[AMFI] Could not write disk cache: {ce}")

        _memory_cache = data
        logger.success(f"[AMFI] Successfully cached {len(by_isin)} ISINs and {len(by_code)} AMFI codes.")
        return _memory_cache

    except Exception as e:
        logger.warning(f"[AMFI] Failed to fetch live NAVs from AMFI portal: {e}")
        # Try loading stale disk cache if available
        if CACHE_FILE.exists():
            try:
                with open(CACHE_FILE, "r", encoding="utf-8") as f:
                    _memory_cache = json.load(f)
                    return _memory_cache
            except Exception:
                pass
        return {"by_isin": {}, "by_code": {}, "by_clean_name": {}}

def load_amfi_nav_history(force_refresh: bool = False) -> Dict[str, Any]:
    """
    Downloads the 7-day NAV history report from the official AMFI portal:
    https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx
    Parses historical daily NAVs to calculate 1-day previous NAV and percentage change for all mutual funds.
    Governed by 02:00 AM IST (Domestic) and 14:00 PM IST (International) milestones.
    """
    global _history_memory_cache
    now_ist = datetime.now(timezone.utc).astimezone(IST)
    latest_milestone = get_latest_milestone_ist(now_ist)

    # Check memory cache against latest milestone
    if not force_refresh and _history_memory_cache is not None:
        cached_at = _history_memory_cache.get("updated_at", 0)
        cache_time_ist = datetime.fromtimestamp(cached_at, tz=timezone.utc).astimezone(IST)
        if cache_time_ist >= latest_milestone:
            return _history_memory_cache

    # Check disk cache against milestone boundary
    if not force_refresh and is_amfi_cache_fresh(HISTORY_CACHE_FILE):
        try:
            with open(HISTORY_CACHE_FILE, "r", encoding="utf-8") as f:
                _history_memory_cache = json.load(f)
                return _history_memory_cache
        except Exception as e:
            logger.debug(f"[AMFI] Could not read history disk cache: {e}")

    by_isin = {}
    by_code = {}
    by_clean_name = {}

    try:
        today = now_ist.date()
        start = today - timedelta(days=7)
        frmdt = start.strftime("%d-%b-%Y")
        todt = today.strftime("%d-%b-%Y")
        url = f"https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx?frmdt={frmdt}&todt={todt}"

        logger.info(f"[AMFI] Fetching 7-day historical NAV report from official AMFI portal ({frmdt} to {todt})...")
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; PortfolioAggregator/1.0)"})
        with urllib.request.urlopen(req, timeout=18) as response:
            raw_text = response.read().decode("utf-8", errors="ignore")

        isin_hist: Dict[str, Dict[date, float]] = {}
        code_hist: Dict[str, Dict[date, float]] = {}
        name_hist: Dict[str, Dict[date, float]] = {}

        for line in raw_text.splitlines():
            parts = line.strip().split(";")
            if len(parts) >= 8:
                code = parts[0].strip()
                name = parts[1].strip()
                isin1 = parts[4].strip()
                isin2 = parts[5].strip()
                try:
                    nav = float(parts[-2].strip())
                    date_str = parts[-1].strip()
                    d_obj = datetime.strptime(date_str, "%d-%b-%Y").date()

                    if code and code.isdigit():
                        if code not in code_hist:
                            code_hist[code] = {}
                        code_hist[code][d_obj] = nav

                    for isin in (isin1, isin2):
                        if isin and isin.startswith("INF"):
                            if isin not in isin_hist:
                                isin_hist[isin] = {}
                            isin_hist[isin][d_obj] = nav

                    if name:
                        clean_n = _clean_str(name)
                        if clean_n not in name_hist:
                            name_hist[clean_n] = {}
                        name_hist[clean_n][d_obj] = nav
                except Exception:
                    continue

        def _calc_change(date_dict: Dict[date, float]) -> Optional[Dict[str, Any]]:
            sorted_dates = sorted(date_dict.keys())
            if len(sorted_dates) >= 2:
                prev_d, latest_d = sorted_dates[-2], sorted_dates[-1]
                prev_nav, latest_nav = date_dict[prev_d], date_dict[latest_d]
                if prev_nav > 0:
                    day_change = round(latest_nav - prev_nav, 4)
                    day_change_pct = round((day_change / prev_nav) * 100.0, 2)
                    return {
                        "latest_nav": latest_nav,
                        "prev_nav": prev_nav,
                        "day_change": day_change,
                        "day_change_percentage": day_change_pct,
                        "nav_date": latest_d.strftime("%d-%b-%Y"),
                        "prev_date": prev_d.strftime("%d-%b-%Y"),
                    }
            elif len(sorted_dates) == 1:
                latest_d = sorted_dates[0]
                return {
                    "latest_nav": date_dict[latest_d],
                    "prev_nav": None,
                    "day_change": None,
                    "day_change_percentage": None,
                    "nav_date": latest_d.strftime("%d-%b-%Y"),
                }
            return None

        for k, v in isin_hist.items():
            chg = _calc_change(v)
            if chg:
                by_isin[k] = chg

        for k, v in code_hist.items():
            chg = _calc_change(v)
            if chg:
                by_code[k] = chg

        for k, v in name_hist.items():
            chg = _calc_change(v)
            if chg:
                by_clean_name[k] = chg

        data = {
            "by_isin": by_isin,
            "by_code": by_code,
            "by_clean_name": by_clean_name,
            "updated_at": time.time(),
        }

        try:
            HISTORY_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(HISTORY_CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except Exception as ce:
            logger.debug(f"[AMFI] Could not write history disk cache: {ce}")

        _history_memory_cache = data
        logger.success(f"[AMFI] Successfully calculated 1-day historical NAV changes for {len(by_isin)} mutual fund ISINs.")
        return _history_memory_cache

    except Exception as e:
        logger.warning(f"[AMFI] Failed to fetch historical NAV report: {e}")
        if HISTORY_CACHE_FILE.exists():
            try:
                with open(HISTORY_CACHE_FILE, "r", encoding="utf-8") as f:
                    _history_memory_cache = json.load(f)
                    return _history_memory_cache
            except Exception:
                pass
        return {"by_isin": {}, "by_code": {}, "by_clean_name": {}}

def get_latest_nav(
    isin: Optional[str] = None,
    amfi_code: Optional[str] = None,
    scheme_name: Optional[str] = None
) -> Optional[Tuple[float, str]]:
    """
    Returns (nav, date_str) for a mutual fund scheme, or None if not found.
    """
    data = load_amfi_navs()
    by_isin = data.get("by_isin", {})
    by_code = data.get("by_code", {})
    by_clean_name = data.get("by_clean_name", {})

    if isin and isin in by_isin:
        return (by_isin[isin]["nav"], by_isin[isin]["date"])

    if amfi_code and str(amfi_code) in by_code:
        return (by_code[str(amfi_code)]["nav"], by_code[str(amfi_code)]["date"])

    if scheme_name:
        clean = _clean_str(scheme_name)
        if clean in by_clean_name:
            return (by_clean_name[clean]["nav"], by_clean_name[clean]["date"])
        # Prefix match for common scheme names
        for k, v in by_clean_name.items():
            if len(clean) >= 20 and (clean in k or k in clean):
                return (v["nav"], v["date"])

    return None

def get_scheme_day_change(
    isin: Optional[str] = None,
    amfi_code: Optional[str] = None,
    scheme_name: Optional[str] = None
) -> Optional[Tuple[float, float, float, str]]:
    """
    Returns (prev_nav, day_change, day_change_percentage, nav_date) for a mutual fund scheme,
    or None if 1-day movement is unavailable.
    """
    data = load_amfi_nav_history()
    by_isin = data.get("by_isin", {})
    by_code = data.get("by_code", {})
    by_clean_name = data.get("by_clean_name", {})

    entry = None
    if isin and isin in by_isin:
        entry = by_isin[isin]
    elif amfi_code and str(amfi_code) in by_code:
        entry = by_code[str(amfi_code)]
    elif scheme_name:
        clean = _clean_str(scheme_name)
        if clean in by_clean_name:
            entry = by_clean_name[clean]
        else:
            for k, v in by_clean_name.items():
                if len(clean) >= 20 and (clean in k or k in clean):
                    entry = v
                    break

    if entry and entry.get("prev_nav") is not None and entry.get("day_change_percentage") is not None:
        return (
            float(entry["prev_nav"]),
            float(entry["day_change"]),
            float(entry["day_change_percentage"]),
            entry.get("nav_date", ""),
        )

    return None

if __name__ == "__main__":
    test_res = get_latest_nav(isin="INF109K01Z71")
    print("Test ICICI US Bluechip NAV:", test_res)
    test_chg = get_scheme_day_change(isin="INF760K01EI4")
    print("Test Canara Robeco 1D Change:", test_chg)
