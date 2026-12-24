import time
import logging
import urllib.request
import json
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Any, List, Optional

logger = logging.getLogger("market_indices")

MARKET_ASSETS = [
    # Slide 1: India Equities
    {
        "id": "sensex",
        "symbol": "^BSESN",
        "name": "BSE Sensex",
        "short_name": "Sensex",
        "region": "IN",
        "flag": "🇮🇳",
        "category": "INDEX",
        "currency": "INR",
    },
    {
        "id": "nifty50",
        "symbol": "^NSEI",
        "name": "Nifty 50",
        "short_name": "Nifty 50",
        "region": "IN",
        "flag": "🇮🇳",
        "category": "INDEX",
        "currency": "INR",
    },
    {
        "id": "nifty_next50",
        "symbol": "^NSMIDCP",
        "name": "Nifty Next 50",
        "short_name": "Next 50",
        "region": "IN",
        "flag": "🇮🇳",
        "category": "INDEX",
        "currency": "INR",
    },
    {
        "id": "midcap150",
        "symbol": "NIFTYMIDCAP150.NS",
        "name": "Nifty Midcap 150",
        "short_name": "Midcap 150",
        "region": "IN",
        "flag": "🇮🇳",
        "category": "INDEX",
        "currency": "INR",
    },
    {
        "id": "smallcap250",
        "symbol": "NIFTYSMLCAP250.NS",
        "name": "Nifty Smallcap 250",
        "short_name": "Smallcap 250",
        "region": "IN",
        "flag": "🇮🇳",
        "category": "INDEX",
        "currency": "INR",
    },

    # Slide 2: India Macro & Commodities
    {
        "id": "in10y",
        "symbol": "TVC:IN10Y",
        "name": "India 10Y Sovereign Yield",
        "short_name": "India 10Y",
        "region": "IN",
        "flag": "🇮🇳",
        "category": "RATE",
        "currency": "%",
    },
    {
        "id": "in30y",
        "symbol": "TVC:IN30Y",
        "name": "India 30Y Sovereign Yield",
        "short_name": "India 30Y",
        "region": "IN",
        "flag": "🇮🇳",
        "category": "RATE",
        "currency": "%",
    },
    {
        "id": "gold_mcx",
        "symbol": "GOLDBEES.NS",
        "name": "Gold MCX (10g)",
        "short_name": "Gold MCX",
        "region": "IN",
        "flag": "🟡",
        "category": "COMMODITY",
        "currency": "INR",
        "scale": 1000.0,
    },
    {
        "id": "silver_mcx",
        "symbol": "SILVERBEES.NS",
        "name": "Silver MCX (1kg)",
        "short_name": "Silver MCX",
        "region": "IN",
        "flag": "⚪",
        "category": "COMMODITY",
        "currency": "INR",
        "scale": 1000.0,
    },
    {
        "id": "usdinr",
        "symbol": "INR=X",
        "name": "USD / INR Spot",
        "short_name": "USD / INR",
        "region": "IN",
        "flag": "💵",
        "category": "FX",
        "currency": "INR",
    },

    # Slide 3: US Markets & Global Macro
    {
        "id": "sp500",
        "symbol": "^GSPC",
        "name": "S&P 500",
        "short_name": "S&P 500",
        "region": "US",
        "flag": "🇺🇸",
        "category": "INDEX",
        "currency": "USD",
    },
    {
        "id": "nasdaq",
        "symbol": "^IXIC",
        "name": "Nasdaq Composite",
        "short_name": "Nasdaq",
        "region": "US",
        "flag": "🇺🇸",
        "category": "INDEX",
        "currency": "USD",
    },
    {
        "id": "dow",
        "symbol": "^DJI",
        "name": "Dow Jones Industrial Average",
        "short_name": "Dow Jones",
        "region": "US",
        "flag": "🇺🇸",
        "category": "INDEX",
        "currency": "USD",
    },
    {
        "id": "us10y",
        "symbol": "^TNX",
        "name": "US 10Y Treasury Yield",
        "short_name": "US 10Y",
        "region": "US",
        "flag": "🇺🇸",
        "category": "RATE",
        "currency": "%",
    },
    {
        "id": "brent",
        "symbol": "BZ=F",
        "name": "Brent Crude Oil",
        "short_name": "Brent Crude",
        "region": "GLOBAL",
        "flag": "🛢️",
        "category": "COMMODITY",
        "currency": "USD",
    },

    # Slide 4: European Benchmarks
    {
        "id": "dax",
        "symbol": "^GDAXI",
        "name": "Germany DAX 40",
        "short_name": "DAX",
        "region": "DE",
        "flag": "🇩🇪",
        "category": "INDEX",
        "currency": "EUR",
    },
    {
        "id": "ftse",
        "symbol": "^FTSE",
        "name": "UK FTSE 100",
        "short_name": "FTSE 100",
        "region": "UK",
        "flag": "🇬🇧",
        "category": "INDEX",
        "currency": "GBP",
    },
    {
        "id": "cac",
        "symbol": "^FCHI",
        "name": "France CAC 40",
        "short_name": "CAC 40",
        "region": "FR",
        "flag": "🇫🇷",
        "category": "INDEX",
        "currency": "EUR",
    },
    {
        "id": "mib",
        "symbol": "FTSEMIB.MI",
        "name": "Italy FTSE MIB",
        "short_name": "FTSE MIB",
        "region": "IT",
        "flag": "🇮🇹",
        "category": "INDEX",
        "currency": "EUR",
    },
    {
        "id": "smi",
        "symbol": "^SSMI",
        "name": "Switzerland SMI",
        "short_name": "SMI",
        "region": "CH",
        "flag": "🇨🇭",
        "category": "INDEX",
        "currency": "CHF",
    },

    # Slide 5: Asia-Pacific & Middle East
    {
        "id": "nikkei",
        "symbol": "^N225",
        "name": "Nikkei 225",
        "short_name": "Nikkei 225",
        "region": "JP",
        "flag": "🇯🇵",
        "category": "INDEX",
        "currency": "JPY",
    },
    {
        "id": "taiwan",
        "symbol": "^TWII",
        "name": "Taiwan TAIEX",
        "short_name": "TAIEX",
        "region": "TW",
        "flag": "🇹🇼",
        "category": "INDEX",
        "currency": "TWD",
    },
    {
        "id": "kospi",
        "symbol": "^KS11",
        "name": "Korea KOSPI",
        "short_name": "KOSPI",
        "region": "KR",
        "flag": "🇰🇷",
        "category": "INDEX",
        "currency": "KRW",
    },
    {
        "id": "shanghai",
        "symbol": "000001.SS",
        "name": "Shanghai Composite",
        "short_name": "Shanghai",
        "region": "CN",
        "flag": "🇨🇳",
        "category": "INDEX",
        "currency": "CNY",
    },
    {
        "id": "tasi",
        "symbol": "^TASI.SR",
        "name": "Saudi Tadawul All Share",
        "short_name": "Tadawul",
        "region": "SA",
        "flag": "🇸🇦",
        "category": "INDEX",
        "currency": "SAR",
    },
]


class MarketIndicesService:
    def __init__(self, cache_ttl: int = 60):
        self.cache_ttl = cache_ttl
        self._cache: Optional[Dict[str, Any]] = None
        self._cache_time: float = 0.0

    def _fetch_tv_bonds(self) -> Dict[str, Dict[str, Any]]:
        """Fetch Indian sovereign debt yields from TradingView bond scanner."""
        url = "https://scanner.tradingview.com/bonds/scan"
        payload = {
            "symbols": {"tickers": ["TVC:IN10Y", "TVC:IN30Y"]},
            "columns": ["close", "change", "change_abs"],
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"User-Agent": "Mozilla/5.0", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=4.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                results = {}
                for item in data.get("data", []):
                    ticker = item.get("s")
                    vals = item.get("d", [])
                    if len(vals) >= 2:
                        results[ticker] = {
                            "price": round(float(vals[0]), 3),
                            "change_pct": round(float(vals[1]), 2),
                            "change": round(float(vals[2]), 3),
                        }
                return results
        except Exception as e:
            logger.debug(f"TradingView bond scanner error: {e}")
            return {}

    def _fetch_single_ticker(self, asset: Dict[str, Any], tv_data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        sym = asset["symbol"]
        item = {
            "id": asset["id"],
            "symbol": sym,
            "name": asset["name"],
            "short_name": asset["short_name"],
            "region": asset["region"],
            "flag": asset["flag"],
            "category": asset["category"],
            "currency": asset["currency"],
            "price": None,
            "prev_close": None,
            "change": 0.0,
            "change_pct": 0.0,
            "day_high": None,
            "day_low": None,
            "status": "error",
        }

        # Check TradingView bond feed first
        if sym.startswith("TVC:"):
            bond_info = (tv_data or {}).get(sym)
            if bond_info:
                item["price"] = bond_info["price"]
                item["change_pct"] = bond_info["change_pct"]
                item["change"] = bond_info["change"]
                item["status"] = "live"
                return item

        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=1d&range=5d"
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=4.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                result = data.get("chart", {}).get("result")
                if result and len(result) > 0:
                    meta = result[0].get("meta", {})
                    price = meta.get("regularMarketPrice")
                    day_high = meta.get("regularMarketDayHigh")
                    day_low = meta.get("regularMarketDayLow")

                    # In Yahoo Finance chart API, chartPreviousClose is the price before the 5d window.
                    # Extract the immediately preceding trading session close from the quote series for true 1-Day change:
                    quotes = result[0].get("indicators", {}).get("quote", [{}])[0]
                    closes = [c for c in quotes.get("close", []) if c is not None]
                    if len(closes) >= 2:
                        prev_close = closes[-2]
                    elif len(closes) == 1 and price is not None and abs(closes[0] - price) > 0.001:
                        prev_close = closes[0]
                    else:
                        prev_close = meta.get("previousClose") or meta.get("chartPreviousClose")

                    scale = asset.get("scale", 1.0)
                    if price is not None and prev_close is not None:
                        change = round((float(price) - float(prev_close)) * scale, 2)
                        change_pct = (
                            round(((float(price) - float(prev_close)) / float(prev_close)) * 100, 2)
                            if float(prev_close) != 0
                            else 0.0
                        )
                        price = round(float(price) * scale, 2)
                        prev_close = round(float(prev_close) * scale, 2)
                    else:
                        change = 0.0
                        change_pct = 0.0

                    item["price"] = price
                    item["prev_close"] = prev_close
                    item["day_high"] = round(float(day_high) * scale, 2) if day_high is not None else None
                    item["day_low"] = round(float(day_low) * scale, 2) if day_low is not None else None
                    item["change"] = change
                    item["change_pct"] = change_pct
                    item["status"] = "live"
        except Exception as e:
            logger.debug(f"Failed to fetch market data for {sym}: {e}")
            item["status"] = "offline"

        return item

    def get_indices(self, force_refresh: bool = False) -> Dict[str, Any]:
        now = time.time()
        if not force_refresh and self._cache and (now - self._cache_time < self.cache_ttl):
            return self._cache

        # Pre-fetch TV bonds
        tv_data = self._fetch_tv_bonds()

        with ThreadPoolExecutor(max_workers=10) as executor:
            fetched_results = list(
                executor.map(lambda a: self._fetch_single_ticker(a, tv_data), MARKET_ASSETS)
            )

        indices = []
        for res, asset in zip(fetched_results, MARKET_ASSETS):
            # If fetch failed and we have existing cache, retain last known price
            if res["status"] != "live" and self._cache:
                for cached_item in self._cache.get("indices", []):
                    if cached_item["id"] == asset["id"] and cached_item.get("price") is not None:
                        res["price"] = cached_item["price"]
                        res["prev_close"] = cached_item.get("prev_close")
                        res["change"] = cached_item.get("change", 0.0)
                        res["change_pct"] = cached_item.get("change_pct", 0.0)
                        res["day_high"] = cached_item.get("day_high")
                        res["day_low"] = cached_item.get("day_low")
                        res["status"] = "cached"
                        break
            indices.append(res)

        result_payload = {
            "status": "ok",
            "last_updated": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)),
            "indices": indices,
        }

        self._cache = result_payload
        self._cache_time = now
        return result_payload


# Singleton service
market_indices_service = MarketIndicesService(cache_ttl=60)
