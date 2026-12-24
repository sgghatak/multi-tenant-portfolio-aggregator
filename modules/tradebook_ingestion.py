import csv
import io
import re
from datetime import datetime, date
from pathlib import Path
from typing import Dict, Any, List, Optional
try:
    from loguru import logger
except ImportError:
    import logging
    logger = logging.getLogger(__name__)
    logger.success = logger.info

from modules.config import BASE_DIR


def is_zerodha_tradebook(content: bytes) -> bool:
    """Detect if the uploaded CSV matches Zerodha tradebook format."""
    try:
        sample = content[:4096].decode("utf-8-sig", errors="ignore")
        first_line = sample.splitlines()[0].lower() if sample.splitlines() else ""
        keywords = ["trade_date", "trade_type", "quantity", "price"]
        return any(k in first_line for k in keywords) and ("symbol" in first_line or "tradingsymbol" in first_line)
    except Exception:
        return False


def ingest_zerodha_tradebook(
    content: bytes,
    filename: str,
    tradebooks_dir: Optional[Path] = None,
    tenant_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Ingest a Zerodha Console tradebook CSV:
    - Parses trades and groups them by calendar year
    - Merges with existing data/tradebooks/{year}.csv without duplicating trades
    - Reconciles into data/tradebooks/consolidated_trades_master.tsv
    - Invalidates all tradebook caches in modules.xirr
    """
    text = content.decode("utf-8-sig", errors="replace")
    f_in = io.StringIO(text)
    reader = csv.DictReader(f_in)

    if not reader.fieldnames:
        raise ValueError("Invalid CSV: empty or missing header row.")

    # Map column headers case-insensitively
    field_map = {}
    for col in reader.fieldnames:
        clean_col = col.strip().lower().replace(" ", "_")
        field_map[clean_col] = col

    def get_val(r, *keys, default=""):
        for k in keys:
            if k in field_map:
                v = r.get(field_map[k])
                if v is not None and str(v).strip():
                    return str(v).strip()
        return default

    trades_by_year: Dict[str, List[Dict[str, Any]]] = {}
    total_parsed = 0
    symbols_seen = set()

    standard_headers = [
        "symbol", "isin", "trade_date", "exchange", "segment", "series",
        "trade_type", "auction", "quantity", "price", "trade_id", "order_id", "order_execution_time"
    ]

    for r in reader:
        sym = get_val(r, "symbol", "tradingsymbol").upper()
        if not sym:
            continue
        symbols_seen.add(sym)

        trade_dt_str = get_val(r, "trade_date", "date", "tradedate")
        # Parse date to YYYY-MM-DD
        dt_obj = None
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d", "%d-%b-%Y"):
            try:
                dt_obj = datetime.strptime(trade_dt_str[:10], fmt).date()
                break
            except Exception:
                pass
        if not dt_obj:
            continue

        yr_str = str(dt_obj.year)
        norm_dt = dt_obj.strftime("%Y-%m-%d")

        ttype = get_val(r, "trade_type", "type").lower()
        if "buy" in ttype:
            ttype_norm = "buy"
        elif "sell" in ttype:
            ttype_norm = "sell"
        else:
            ttype_norm = ttype

        try:
            qty = float(get_val(r, "quantity", "qty", default="0").replace(",", ""))
        except Exception:
            qty = 0.0
        if qty <= 0:
            continue

        try:
            price = float(get_val(r, "price", "trade_price", default="0").replace(",", ""))
        except Exception:
            price = 0.0

        trade_id = get_val(r, "trade_id", "tradeid")
        order_id = get_val(r, "order_id", "orderid")
        isin = get_val(r, "isin").upper()
        exchange = get_val(r, "exchange", default="NSE").upper()
        segment = get_val(r, "segment", default="EQ").upper()
        series = get_val(r, "series", default="EQ").upper()
        auction = get_val(r, "auction", default="false").lower()
        exec_time = get_val(r, "order_execution_time", "execution_time", default=f"{norm_dt}T00:00:00")

        row_dict = {
            "symbol": sym,
            "isin": isin,
            "trade_date": norm_dt,
            "exchange": exchange,
            "segment": segment,
            "series": series,
            "trade_type": ttype_norm,
            "auction": auction,
            "quantity": f"{qty:.6f}",
            "price": f"{price:.6f}",
            "trade_id": trade_id,
            "order_id": order_id,
            "order_execution_time": exec_time,
            "_date_obj": dt_obj,
            "_qty_num": qty,
            "_price_num": price,
        }

        if yr_str not in trades_by_year:
            trades_by_year[yr_str] = []
        trades_by_year[yr_str].append(row_dict)
        total_parsed += 1

    if not total_parsed:
        raise ValueError("No valid trades found in the uploaded file.")

    if tradebooks_dir is None:
        if tenant_id:
            from modules.config import settings
            tradebooks_dir = settings.get_tenant_dir(tenant_id, "tradebooks")
        else:
            tradebooks_dir = BASE_DIR / "data" / "tradebooks"
    tradebooks_dir.mkdir(parents=True, exist_ok=True)

    new_trades_count = 0
    years_updated = []
    all_new_trades_for_consolidated = []

    # Update each year's CSV
    for yr_str, new_rows in trades_by_year.items():
        year_csv_path = tradebooks_dir / f"{yr_str}.csv"
        existing_rows: List[Dict[str, str]] = []
        seen_keys = set()

        if year_csv_path.exists():
            try:
                with open(year_csv_path, "r", encoding="utf-8") as f_ex:
                    ex_reader = csv.DictReader(f_ex)
                    for er in ex_reader:
                        existing_rows.append(er)
                        tid = (er.get("trade_id") or "").strip()
                        if tid:
                            seen_keys.add(f"id:{tid}")
                        # Fallback signature
                        sig = f"{er.get('trade_date')}|{er.get('symbol')}|{er.get('trade_type')}|{float(er.get('quantity') or 0):.4f}|{float(er.get('price') or 0):.4f}"
                        seen_keys.add(sig)
            except Exception as e:
                logger.warning(f"[Tradebook Ingest] Could not read existing {year_csv_path}: {e}")

        added_for_year = 0
        merged_rows = list(existing_rows)

        for nr in new_rows:
            tid = nr.get("trade_id", "").strip()
            sig = f"{nr['trade_date']}|{nr['symbol']}|{nr['trade_type']}|{nr['_qty_num']:.4f}|{nr['_price_num']:.4f}"
            if (tid and f"id:{tid}" in seen_keys) or sig in seen_keys:
                continue

            clean_row = {k: nr[k] for k in standard_headers}
            merged_rows.append(clean_row)
            all_new_trades_for_consolidated.append(nr)
            if tid:
                seen_keys.add(f"id:{tid}")
            seen_keys.add(sig)
            added_for_year += 1

        if added_for_year > 0:
            # Sort chronologically by trade_date
            merged_rows.sort(key=lambda x: (x.get("trade_date", ""), x.get("symbol", "")))
            with open(year_csv_path, "w", encoding="utf-8", newline="") as f_out:
                writer = csv.DictWriter(f_out, fieldnames=standard_headers)
                writer.writeheader()
                writer.writerows(merged_rows)

            years_updated.append(yr_str)
            new_trades_count += added_for_year
            logger.success(f"[Tradebook Ingest] {year_csv_path.name}: added {added_for_year} new trades (total now {len(merged_rows)}).")

    # Update consolidated_trades_master.tsv
    cons_tsv_path = tradebooks_dir / "consolidated_trades_master.tsv"
    if all_new_trades_for_consolidated and cons_tsv_path.exists():
        try:
            cons_headers = ["date", "source_broker", "symbol", "type", "quantity", "price", "amount", "notes"]
            existing_cons_keys = set()
            existing_cons_rows = []

            with open(cons_tsv_path, "r", encoding="utf-8") as f_cons:
                r_c = csv.DictReader(f_cons, delimiter="\t")
                for cr in r_c:
                    existing_cons_rows.append(cr)
                    sig = f"{cr.get('date')}|Zerodha|{cr.get('symbol')}|{float(cr.get('quantity') or 0):.4f}|{float(cr.get('price') or 0):.4f}"
                    existing_cons_keys.add(sig)

            new_cons_added = 0
            for nr in all_new_trades_for_consolidated:
                sym_clean = nr["symbol"]
                ttype_upper = "BUY" if nr["trade_type"] == "buy" else "SELL"
                sig = f"{nr['trade_date']}|Zerodha|{sym_clean}|{nr['_qty_num']:.4f}|{nr['_price_num']:.4f}"
                if sig in existing_cons_keys:
                    continue

                amt = round(nr["_qty_num"] * nr["_price_num"], 2)
                cons_item = {
                    "date": nr["trade_date"],
                    "source_broker": "Zerodha",
                    "symbol": sym_clean,
                    "type": ttype_upper,
                    "quantity": f"{nr['_qty_num']:.4f}",
                    "price": f"{nr['_price_num']:.4f}",
                    "amount": f"{amt:.2f}",
                    "notes": f"Ingested {filename} #{nr.get('trade_id', '')}".strip()
                }
                existing_cons_rows.append(cons_item)
                existing_cons_keys.add(sig)
                new_cons_added += 1

            if new_cons_added > 0:
                existing_cons_rows.sort(key=lambda x: (x.get("date", ""), x.get("symbol", "")))
                with open(cons_tsv_path, "w", encoding="utf-8", newline="") as f_out:
                    writer = csv.DictWriter(f_out, fieldnames=cons_headers, delimiter="\t")
                    writer.writeheader()
                    writer.writerows(existing_cons_rows)
                logger.success(f"[Tradebook Ingest] consolidated_trades_master.tsv updated with {new_cons_added} trades.")
        except Exception as e:
            logger.warning(f"[Tradebook Ingest] Could not update consolidated_trades_master.tsv: {e}")

    # Invalidate modules.xirr tradebook caches
    try:
        from modules.xirr import invalidate_tradebook_caches
        invalidate_tradebook_caches(tenant_id)
        logger.info("[Tradebook Ingest] Invalidated in-memory Zerodha tradebook caches.")
    except Exception as e:
        logger.debug(f"[Tradebook Ingest] Cache invalidation note: {e}")

    return {
        "status": "success",
        "total_parsed": total_parsed,
        "new_trades_added": new_trades_count,
        "years_updated": years_updated,
        "symbols_count": len(symbols_seen),
        "symbols": sorted(list(symbols_seen)),
        "message": f"Successfully parsed {total_parsed} trades from {filename}. Added {new_trades_count} new trades across {len(years_updated) or 1} year(s)."
    }
