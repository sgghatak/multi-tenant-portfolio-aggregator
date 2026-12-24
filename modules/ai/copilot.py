import hashlib
import json
import threading
import re
from pathlib import Path
from typing import Optional, List, Dict, Any
from collections import defaultdict
try:
    from loguru import logger
except ImportError:
    import logging
    logger = logging.getLogger(__name__)
    logger.success = logger.info  # type: ignore[attr-defined]
from modules.config import settings
from modules.models import AggregatedPortfolio, BrokerSource
from modules.us_etf_profiles import US_ETF_PROFILES


class GenAIPortfolioCopilot:
    """GenAI intelligence co-pilot supporting Groq LPUs and Google Gemini."""

    def __init__(
        self,
        *,
        gemini_key: Optional[str] = None,
        groq_key: Optional[str] = None,
        gemini_model: Optional[str] = None,
        groq_model: Optional[str] = None,
        tenant_id: Optional[str] = None,
        sip_mandates: Optional[List[Dict[str, Any]]] = None,
    ):
        self.tenant_id = tenant_id
        self._sip_mandates = sip_mandates
        if tenant_id is not None:
            self.groq_key = (groq_key or "").strip() or None
            self.gemini_key = (gemini_key or "").strip() or None
        else:
            self.groq_key = groq_key if groq_key is not None else settings.GROQ_API_KEY
            self.gemini_key = gemini_key if gemini_key is not None else settings.GEMINI_API_KEY
        self.groq_model = groq_model or settings.GROQ_MODEL
        self.gemini_model = gemini_model or settings.GEMINI_MODEL
        # (initialized above)
        # (model initialized above)
        # (gemini key initialized above)
        # (gemini model initialized above)

        self.groq_client = None
        self.gemini_client = None

        # 1. Initialize Groq Client
        if self.groq_key:
            try:
                from groq import Groq
                self.groq_client = Groq(api_key=self.groq_key)
                logger.info(f"Initialized Groq client ({self.groq_model})")
            except Exception as e:
                logger.warning(f"Could not initialize Groq client: {e}")

        # 2. Initialize Gemini Client
        if self.gemini_key:
            try:
                from google import genai
                self.gemini_client = genai.Client(api_key=self.gemini_key)
                logger.info(f"Initialized Google Gemini client ({self.gemini_model})")
            except Exception as e:
                logger.warning(f"Could not initialize Gemini client: {e}")

    @property
    def is_configured(self) -> bool:
        return self.groq_client is not None or self.gemini_client is not None

    @property
    def active_provider(self) -> str:
        providers = []
        if self.gemini_client:
            providers.append("Gemini")
        if self.groq_client:
            providers.append("Groq")
        return " + ".join(providers) if providers else "None"

    def get_available_models(self) -> List[Dict[str, str]]:
        """Return all available models across configured providers."""
        models = []
        if self.gemini_client and self.groq_client:
            models.append({
                "id": "auto",
                "name": "⚡ Auto (Gemini ↔ Groq)",
                "provider": "Auto",
                "badge": "Smart",
                "desc": "Smart routing with automatic fallback across providers",
            })
        if self.gemini_client:
            models.append({
                "id": "gemini-3.5-flash",
                "name": "Google Gemini 3.5 Flash",
                "provider": "Google",
                "badge": "1M TPM",
                "desc": "1M token context, high accuracy, zero rate limits",
            })
            models.append({
                "id": "gemini-3-flash-preview",
                "name": "Google Gemini 3 Flash Preview",
                "provider": "Google",
                "badge": "Preview",
                "desc": "Latest Gemini 3 Flash preview model",
            })
        if self.groq_client:
            models.append({
                "id": "groq-120b",
                "name": "Groq: GPT-OSS 120B",
                "provider": "Groq",
                "badge": "LPU Speed",
                "desc": "120B parameter model on fast Groq LPUs",
            })
            models.append({
                "id": "groq-qwen",
                "name": "Groq: Qwen 27B",
                "provider": "Groq",
                "badge": "Balanced",
                "desc": "High-throughput 27B model for rapid analysis",
            })
            models.append({
                "id": "groq-20b",
                "name": "Groq: GPT-OSS 20B",
                "provider": "Groq",
                "badge": "Fastest",
                "desc": "Instant execution for short summaries",
            })
        return models

    @staticmethod
    def _fmt_inr(val: Optional[float]) -> str:
        """Format an INR value into a crystal-clear string with Lakhs/Crores so LLMs never confuse units."""
        if val is None:
            return "₹0"
        if abs(val) >= 1e7:
            return f"₹{val/1e7:.2f} Cr"
        elif abs(val) >= 1e5:
            return f"₹{val/1e5:.2f} L"
        else:
            return f"₹{val:,.0f}"

    def _build_compact_context(self, portfolio: AggregatedPortfolio) -> str:
        """Build an information-dense, pre-formatted summary of the portfolio with exact Lakhs/Crores."""
        tot_val = portfolio.total_current_value_inr or 0.0
        tot_inv = portfolio.total_invested_inr or 0.0
        tot_pnl = portfolio.total_unrealized_pnl_inr or 0.0
        tot_pnl_pct = portfolio.total_pnl_percentage or 0.0
        xirr_str = f" | Overall Portfolio XIRR: {portfolio.portfolio_xirr_percentage:.2f}%" if portfolio.portfolio_xirr_percentage else ""

        lines = [
            "=== PORTFOLIO EXECUTIVE SUMMARY ===",
            f"Total Current Value: {self._fmt_inr(tot_val)} (₹{tot_val:,.0f})",
            f"Total Invested Capital: {self._fmt_inr(tot_inv)} (₹{tot_inv:,.0f})",
            f"Total Unrealized P&L: {self._fmt_inr(tot_pnl)} ({tot_pnl_pct:+.2f}%){xirr_str}",
            f"Total Active Holdings: {len(portfolio.holdings)} across {len(portfolio.active_sources)} sources",
            "",
            "=== ASSET ALLOCATION BREAKDOWN ===",
            "Asset Class | Current Value | Weight (%) | Invested | P&L (%) | Count",
            "-" * 75,
        ]

        # 1. Rollup by Asset Class & Owner
        cat_map = defaultdict(lambda: {"count": 0, "val": 0.0, "inv": 0.0})
        owner_map = defaultdict(lambda: {"count": 0, "val": 0.0, "inv": 0.0})

        for h in portfolio.holdings:
            ac_raw = getattr(h.asset_class, "value", str(h.asset_class))
            cat_map[ac_raw]["count"] += 1
            cat_map[ac_raw]["val"] += (h.current_value_inr or 0.0)
            cat_map[ac_raw]["inv"] += (h.invested_value or 0.0)

            owner_raw = h.owner or "Primary"
            owner_map[owner_raw]["count"] += 1
            owner_map[owner_raw]["val"] += (h.current_value_inr or 0.0)
            owner_map[owner_raw]["inv"] += (h.invested_value or 0.0)

        for ac, data in sorted(cat_map.items(), key=lambda x: x[1]["val"], reverse=True):
            pnl = data["val"] - data["inv"]
            pnl_pct = (pnl / data["inv"] * 100) if data["inv"] > 0 else 0.0
            weight = (data["val"] / tot_val * 100) if tot_val > 0 else 0.0
            lines.append(
                f"{ac:<16} | {self._fmt_inr(data['val']):>10} | {weight:>6.1f}% | {self._fmt_inr(data['inv']):>10} | {pnl_pct:>+6.1f}% | {data['count']:>3}"
            )

        # 2. Family Members Allocation
        if len(owner_map) > 1:
            lines.append("")
            lines.append("=== FAMILY MEMBER ALLOCATION ===")
            lines.append("Owner | Current Value | Share (%) | Invested | P&L (%) | Holdings")
            lines.append("-" * 75)
            for owner, data in sorted(owner_map.items(), key=lambda x: x[1]["val"], reverse=True):
                pnl = data["val"] - data["inv"]
                pnl_pct = (pnl / data["inv"] * 100) if data["inv"] > 0 else 0.0
                weight = (data["val"] / tot_val * 100) if tot_val > 0 else 0.0
                lines.append(
                    f"{owner:<10} | {self._fmt_inr(data['val']):>10} | {weight:>6.1f}% | {self._fmt_inr(data['inv']):>10} | {pnl_pct:>+6.1f}% | {data['count']:>3}"
                )

        # 3. Complete Itemized Inventory of ALL Holdings (Every single position itemized)
        sorted_holdings = sorted(portfolio.holdings, key=lambda x: x.current_value_inr or 0.0, reverse=True)
        lines.append("")
        lines.append(f"=== COMPLETE ITEMIZED INVENTORY OF ALL {len(sorted_holdings)} HOLDINGS (Ranked by Current Market Value) ===")
        lines.append("Rank | Asset (Symbol) | Owner | Source | Class | Category / AMC | Current Value | Share (%) | Invested | Return (%)")
        lines.append("-" * 125)

        for idx, h in enumerate(sorted_holdings, 1):
            ac_str = getattr(h.asset_class, "value", str(h.asset_class))
            src_str = getattr(h.source, "value", str(h.source)) if hasattr(h, "source") else ""
            subcat = h.sub_category or h.amc or "-"
            name = (h.name or h.symbol or "Unknown")[:30]
            val = h.current_value_inr or 0.0
            inv = h.invested_value or 0.0
            weight = (val / tot_val * 100) if tot_val > 0 else 0.0
            pnl_pct = h.pnl_percentage or (((val - inv) / inv * 100) if inv > 0 else 0.0)
            lines.append(
                f"{idx:>3}. | {name} ({h.symbol}) | {h.owner} | {src_str} | {ac_str} | {subcat} | {self._fmt_inr(val):>10} | {weight:>5.1f}% | {self._fmt_inr(inv):>10} | {pnl_pct:>+6.1f}%"
            )

        # 4. Top Winners & Losers (among positions with invested >= ₹10,000)
        meaningful_holdings = [h for h in portfolio.holdings if (h.invested_value or 0.0) >= 10000]
        if meaningful_holdings:
            sorted_by_ret = sorted(meaningful_holdings, key=lambda x: x.pnl_percentage or 0.0, reverse=True)
            lines.append("")
            lines.append("=== HIGHEST RETURN ASSET HOLDINGS (Ranked by Return %, min ₹10k invested) ===")
            lines.append("Rank | Holding (Ticker) | Owner | Asset Class | Invested Capital | Current Value | Absolute Profit | Return %")
            lines.append("-" * 115)
            for idx, h in enumerate(sorted_by_ret[:10], 1):
                val = h.current_value_inr or 0.0
                inv = h.invested_value or 0.0
                gain = val - inv
                lines.append(
                    f"{idx:>2}. | {h.name or h.symbol} ({h.symbol}) | {h.owner} | {getattr(h.asset_class, 'value', str(h.asset_class))} | {self._fmt_inr(inv)} | {self._fmt_inr(val)} | +{self._fmt_inr(gain)} | {h.pnl_percentage:>+6.1f}%"
                )

            top_losers = sorted_by_ret[-10:] if len(sorted_by_ret) >= 15 else []
            if top_losers and any(h.pnl_percentage < 0 for h in top_losers):
                lines.append("")
                lines.append("=== NOTABLE LAGGARDS / DRAWDOWN POSITIONS ===")
                lines.append("Rank | Holding (Ticker) | Owner | Asset Class | Invested Capital | Current Value | Absolute Loss | Return %")
                lines.append("-" * 115)
                l_idx = 1
                for h in reversed(top_losers):
                    if h.pnl_percentage < 0:
                        val = h.current_value_inr or 0.0
                        inv = h.invested_value or 0.0
                        loss = val - inv
                        lines.append(
                            f"{l_idx:>2}. | {h.name or h.symbol} ({h.symbol}) | {h.owner} | {getattr(h.asset_class, 'value', str(h.asset_class))} | {self._fmt_inr(inv)} | {self._fmt_inr(val)} | {self._fmt_inr(loss)} | {h.pnl_percentage:>+6.1f}%"
                        )
                        l_idx += 1

        # 5. 30-Day Cash Flow & Liquidity Calendar Summary
        try:
            from modules.calendar_engine import build_consolidated_calendar
            cal = build_consolidated_calendar(portfolio, days_ahead=30)
            kpis = cal.get("kpis", {})
            lines.append("")
            lines.append("=== 30-DAY CASH FLOW & LIQUIDITY CALENDAR ===")
            lines.append(f"Projected Cash Inflows (30d): {self._fmt_inr(kpis.get('projected_inflows_30d_inr'))} (Dividends, REIT DPU, SGB Coupons)")
            lines.append(f"Projected Scheduled SIP Outflows (30d): {self._fmt_inr(kpis.get('projected_outflows_30d_inr'))} across {kpis.get('active_sip_mandates_count')} active mandates")
            lines.append(f"Net 30-Day Projected Cash Flow: {self._fmt_inr(kpis.get('net_cashflow_30d_inr'))}")
            lines.append(f"Upcoming Q Results Announcements (30d): {kpis.get('upcoming_earnings_count_30d')} held companies")
            # List next 5 upcoming cash events
            events = cal.get("events", [])
            if events:
                lines.append("\nNext Upcoming Calendar Events:")
                for ev in events[:6]:
                    lines.append(f"  [{ev['date']}] {ev['direction']} | {ev['title']} | {self._fmt_inr(abs(ev['amount_inr']))} | Tax: {ev['tax_treatment']}")
        except Exception as e:
            logger.debug(f"[Copilot Context] Calendar rollup failed: {e}")

        # 6. Top Consolidated Corporate Look-Through Exposures
        try:
            from modules.lookthrough_engine import build_consolidated_look_through
            lt = build_consolidated_look_through(portfolio)
            top_exp = lt.get("top_exposures", [])[:10]
            if top_exp:
                lines.append("")
                lines.append("=== TOP 10 CONSOLIDATED CORPORATE LOOK-THROUGH EXPOSURES (Direct Shares + Underlying MFs + ETFs) ===")
                lines.append("Company Name | Sector | Total Economic Value | Share (%) | Direct Demat | Indirect MFs | Fund Count")
                lines.append("-" * 110)
                for exp in top_exp:
                    lines.append(
                        f"{exp['company_name'][:28]:<28} | {exp['sector'][:15]:<15} | {self._fmt_inr(exp['total_value_inr']):>12} | {exp['total_weight_pct']:>5.2f}% | {self._fmt_inr(exp['direct_value_inr']):>10} | {self._fmt_inr(exp['indirect_value_inr']):>10} | {exp['funds_count']:>3}"
                    )
        except Exception as e:
            logger.debug(f"[Copilot Context] Lookthrough rollup failed: {e}")

        # 7. Historical Net Worth Curve & Benchmark Alpha (scoped strictly to portfolio owners)
        try:
            hist_block = self._build_historical_context_block(list(owner_map.keys()) if owner_map else None)
            if hist_block:
                lines.append("")
                lines.extend(hist_block)
        except Exception as e:
            logger.debug(f"[Copilot Context] History rollup failed: {e}")

        return "\n".join(lines)

    def _build_historical_context_block(
        self,
        owners_scope: Optional[List[str]] = None,
        detailed: bool = False,
        engine: Optional[Any] = None,
    ) -> List[str]:
        """Summarize Time-Weighted Return, Benchmark Alpha, Drawdown & FY returns from HistoryStore."""
        from modules.benchmark_engine import BenchmarkEngine
        from modules.history_store import get_history_store
        bm_engine = engine or BenchmarkEngine(store=get_history_store(tenant_id=self.tenant_id))
        cov = bm_engine.store.get_coverage_stats()
        if int(cov.get("total_rows") or 0) == 0:
            return []

        rep_1y = bm_engine.compute_performance_analytics(
            range_key="1Y",
            owners=owners_scope,
            scope="ALL",
            benchmarks=("NIFTY50", "BLENDED"),
            granularity="weekly",
            include_breakdown=False,
            force_refresh_benchmarks=False,
        )
        if not rep_1y.get("has_data") or len(rep_1y.get("series", [])) < 2:
            return []

        k1 = rep_1y["kpis"]
        lines = ["=== HISTORICAL PERFORMANCE & BENCHMARK ALPHA (1Y Total Net Worth) ==="]
        bm_twr = k1.get("benchmark_twr_pct")
        alpha = k1.get("alpha_pct")
        bm_str = f" | Nifty 50: {bm_twr:+.2f}% (Alpha: {alpha:+.2f}%)" if bm_twr is not None and alpha is not None else ""
        lines.append(
            f"1Y Window ({k1['start_date']} to {k1['end_date']}): TWR {k1['period_twr_pct']:+.2f}%{bm_str}"
        )
        pme_alpha = k1.get("pme_rupee_alpha_inr")
        pme_str = f" | What-If Nifty SIP Alpha: {self._fmt_inr(pme_alpha)} (PME XIRR: {k1.get('pme_benchmark_xirr_pct')}%)" if pme_alpha is not None else ""
        lines.append(
            f"Max Drawdown: {k1['max_drawdown_pct']:.2f}% (Nifty DD: {k1.get('benchmark_max_drawdown_pct')}%)"
            f" | Volatility: {k1['volatility_ann_pct']:.2f}% | Sharpe: {k1.get('sharpe_ratio')} | Beta: {k1.get('beta_vs_benchmark')}"
        )
        lines.append(
            f"All-Time High Net Worth: {self._fmt_inr(k1['ath_net_worth_inr'])} on {k1['ath_date']}"
            f" ({k1['pct_below_ath']:+.2f}% from peak){pme_str}"
        )

        if detailed:
            rep_max = bm_engine.compute_performance_analytics(
                range_key="MAX",
                owners=owners_scope,
                scope="MARKET_ONLY",
                benchmarks=("NIFTY50", "SP500_INR", "GOLD", "BLENDED"),
                granularity="monthly",
                include_breakdown=False,
                force_refresh_benchmarks=False,
            )
            if rep_max.get("has_data"):
                km = rep_max["kpis"]
                lines.append(
                    f"\nMarket-Linked History ({km['start_date']} to {km['end_date']}): "
                    f"TWR {km['period_twr_pct']:+.2f}% (CAGR {km['cagr_pct']:+.2f}%) | "
                    f"Nifty 50: {km.get('benchmark_twr_pct')}% | Excess Alpha: {km.get('alpha_pct')}%"
                )
                for bm in rep_max.get("benchmarks_meta", []):
                    lines.append(
                        f"  - {bm['name']}: Return {bm['total_return_pct']:+.2f}% | MaxDD {bm['max_drawdown_pct']:.2f}%"
                        + (f" | PME What-If End: {self._fmt_inr(bm['pme_end_value_inr'])} (XIRR {bm['pme_xirr_pct']}%)" if bm.get("pme_end_value_inr") else "")
                    )
                fy_rows = rep_max.get("monthly_returns", [])[-6:]
                if fy_rows:
                    lines.append("\nFinancial Year Returns (Market-Linked TWR vs Nifty 50):")
                    for fy in fy_rows:
                        lines.append(
                            f"  - {fy['fy_label']}: Portfolio {fy['fy_portfolio_pct']}% vs Nifty {fy.get('fy_benchmark_pct')}% (Alpha {fy.get('fy_alpha_pct')}%)"
                        )

        return lines

    def _build_planner_fire_context_block(self, portfolio: AggregatedPortfolio) -> List[str]:
        """Summarize target allocation drift, SIP redirects, and FIRE survival readiness."""
        from modules.fire_engine import simulate_fire_plan
        from modules.history_store import get_history_store
        from modules.rebalance_engine import (
            SCOPE_LIQUID,
            compute_allocation_drift,
            plan_sip_redirects,
        )

        owners_present = sorted({(h.owner or "Primary") for h in portfolio.holdings}) if portfolio.holdings else ["Primary"]
        owner_scope = "ALL" if len(owners_present) > 1 else owners_present[0]
        store = get_history_store(tenant_id=self.tenant_id)
        saved_target = store.get_target_profile(owner_scope=owner_scope, scope_mode=SCOPE_LIQUID)
        targets = saved_target["targets"] if saved_target else None
        band = saved_target["tolerance_band_pct"] if saved_target else 3.0

        drift = compute_allocation_drift(
            portfolio.holdings,
            targets=targets,
            scope_mode=SCOPE_LIQUID,
            tolerance_band_pct=band,
            owner_filter=owner_scope,
        )
        sip = plan_sip_redirects(drift)

        lines = [
            f"=== TARGET ALLOCATION & REBALANCE READINESS ({drift['scope_mode']} | Scope: {owner_scope}) ===",
            (
                f"Liquid Deployable Base: {self._fmt_inr(drift['summary']['liquid_deployable_inr'])}"
                f" | NPS Switchable (Tier I): {self._fmt_inr(drift['summary']['nps_switchable_inr'])}"
                f" | Locked Retiral/Ins: {self._fmt_inr(drift['summary']['locked_illiquid_inr'])}"
            ),
            f"Aggregate Drift Score: {drift['drift_score_pp']:.2f} pp (Out-of-band buckets: {drift['out_of_band_count']}, Band: ±{drift['tolerance_band_pct']}%)",
        ]
        for r in drift["rows"]:
            if not r["in_band"] or abs(r["delta_inr"]) >= 100000:
                lines.append(
                    f"  - {r['category']}: Actual {r['actual_pct']:.1f}% ({self._fmt_inr(r['actual_inr'])}) vs Target {r['target_pct']:.1f}% -> Delta {self._fmt_inr(r['delta_inr'])} [{r['action']}]"
                )
        if sip["total_monthly_sip_inr"] > 0:
            lines.append(
                f"Active Monthly SIPs: {self._fmt_inr(sip['total_monthly_sip_inr'])}/mo"
                f" | Zero-Tax Redirectable Overweight SIPs: {self._fmt_inr(sip['redirectable_monthly_inr'])}/mo"
                + (f" (Est. {sip['estimated_months_to_cure_via_sips']} mos to cure)" if sip.get("estimated_months_to_cure_via_sips") else "")
            )

        saved_fire = store.list_fire_scenarios(owner_scope=owner_scope)
        fire_cfg = dict(saved_fire[0]["config"]) if saved_fire else {}
        fire_cfg["monte_carlo_runs"] = 100
        fire_ms = saved_fire[0].get("milestones") if saved_fire else None
        fire = simulate_fire_plan(
            portfolio=portfolio,
            config=fire_cfg,
            milestones=fire_ms,
            owner_filter=owner_scope,
            include_stress_tests=False,
        )
        fs = fire["fire_summary"]
        lines.extend([
            "",
            "=== FIRE & RETIREMENT READINESS ===",
            (
                f"Regular FIRE Target (SWR {fs['swr_pct']}%): {self._fmt_inr(fs['regular_fire_today_inr'])}"
                f" | Readiness: {fs['readiness_pct']:.1f}% | Coast FIRE Achieved: {'Yes' if fs['coast_fire_achieved'] else 'No'}"
            ),
            (
                f"FIRE Age: {fs.get('fire_age_reached') or 'Beyond Horizon'} | Monte Carlo Survival (to Age {fire['config']['life_expectancy']}): {fs['survival_probability_pct']}%"
                f" | Median Ending Corpus: {self._fmt_inr(fs['median_ending_corpus_inr'])}"
            ),
        ])
        return lines

    def _execute_gemini(self, prompt: str, system_instruction: str, context: str, target_model: Optional[str] = None) -> str:
        """Execute portfolio query against Google Gemini."""
        if not self.gemini_client:
            raise RuntimeError("Gemini is not configured. Set GEMINI_API_KEY in .env")

        candidate_models = []
        if target_model:
            candidate_models.append(target_model)
        candidate_models.extend(["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3-flash-preview", "gemini-3.8-flash", self.gemini_model])
        seen = set()
        deduped = []
        for m in candidate_models:
            if m and m not in seen:
                seen.add(m)
                deduped.append(m)

        last_err = None
        for model_name in deduped:
            try:
                full_contents = f"{system_instruction}\n\nPortfolio Overview:\n{context}\n\nUser Question:\n{prompt}"
                response = self.gemini_client.models.generate_content(
                    model=model_name,
                    contents=full_contents,
                )
                if response and response.text:
                    return response.text
            except Exception as e:
                logger.warning(f"Gemini {model_name} failed: {e}. Trying fallback...")
                last_err = e

        raise RuntimeError(f"All Gemini candidates failed: {last_err}")

    def _execute_groq(self, prompt: str, system_instruction: str, context: str, target_model: Optional[str] = None) -> str:
        """Execute portfolio query against Groq."""
        if not self.groq_client:
            raise RuntimeError("Groq is not configured. Set GROQ_API_KEY in .env")

        model_map = {
            "groq-120b": "openai/gpt-oss-120b",
            "groq-qwen": "qwen/qwen3.8-27b",
            "groq-20b": "openai/gpt-oss-20b",
        }
        primary = model_map.get(target_model, target_model) or self.groq_model

        candidates = [primary]
        for fallback in ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"]:
            if fallback not in candidates:
                candidates.append(fallback)

        last_err = None
        for model_name in candidates:
            try:
                chat_completion = self.groq_client.chat.completions.create(
                    messages=[
                        {"role": "system", "content": system_instruction},
                        {"role": "user", "content": f"Portfolio Overview:\n{context}\n\nUser Question:\n{prompt}"},
                    ],
                    model=model_name,
                    temperature=0.1,
                    max_tokens=2500,
                )
                if chat_completion.choices and chat_completion.choices[0].message.content:
                    return chat_completion.choices[0].message.content
            except Exception as e:
                logger.warning(f"Groq {model_name} failed: {e}. Trying fallback...")
                last_err = e

        raise RuntimeError(f"All Groq candidates failed: {last_err}")

    def analyze_portfolio(
        self,
        portfolio: AggregatedPortfolio,
        prompt: Optional[str] = None,
        model_id: Optional[str] = "auto",
    ) -> Dict[str, Any]:
        """Run GenAI analysis over aggregated portfolio using the user-selected model/provider."""
        if not self.is_configured:
            return {
                "reply": "AI Copilot is not configured. Add GEMINI_API_KEY or GROQ_API_KEY to your .env file.",
                "model": "None",
                "provider": "None"
            }

        user_prompt = prompt or (
            "Analyze this multi-broker portfolio for risk, asset concentration, "
            "and diversification. Highlight top winners and potential rebalancing opportunities."
        )

        compact_context = self._build_compact_context(portfolio)

        # Check for specialized query intent to append targeted dynamic evidence
        prompt_lower = user_prompt.lower()
        extra_evidence = []

        if any(k in prompt_lower for k in ["calendar", "cash flow", "cashflow", "dividend", "payout", "sip", "inflow", "outflow", "upcoming"]):
            try:
                from modules.calendar_engine import build_consolidated_calendar
                cal = build_consolidated_calendar(portfolio, days_ahead=45)
                extra_evidence.append("\n=== DETAILED CASH FLOW & CATALYSTS SCHEDULE (Next 45 Days) ===")
                extra_evidence.append(f"Net 30d Cash Flow: {self._fmt_inr(cal['kpis']['net_cashflow_30d_inr'])} (Inflows: {self._fmt_inr(cal['kpis']['projected_inflows_30d_inr'])}, SIP Outflows: {self._fmt_inr(cal['kpis']['projected_outflows_30d_inr'])})")
                for ev in cal.get("events", [])[:15]:
                    extra_evidence.append(f"- [{ev['date']}] {ev['direction']}: {ev['title']} | {self._fmt_inr(abs(ev['amount_inr']))} | Tax Treatment: {ev.get('tax_treatment')}")
            except Exception as e:
                logger.debug(f"[Copilot Intent] Calendar evidence failed: {e}")

        if any(k in prompt_lower for k in ["overlap", "duplication", "redundant", "redundancy"]):
            try:
                from modules.mf_analytics import build_portfolio_overlap_matrix
                ov = build_portfolio_overlap_matrix(portfolio)
                extra_evidence.append("\n=== MUTUAL FUND PAIRWISE OVERLAP ANALYSIS ===")
                for p in ov.get("high_overlap_pairs", [])[:5]:
                    extra_evidence.append(f"- {p['fund_a_name']} vs {p['fund_b_name']}: {p['overlap_pct']}% Overlap ({p['common_stocks_count']} shared stocks)")
            except Exception as e:
                logger.debug(f"[Copilot Intent] Overlap evidence failed: {e}")

        if any(k in prompt_lower for k in ["look through", "lookthrough", "underlying", "exposure", "hdfc", "reliance", "apple", "nvidia", "infosys", "tcs", "itc", "microsoft"]):
            try:
                from modules.lookthrough_engine import build_consolidated_look_through
                lt = build_consolidated_look_through(portfolio)
                extra_evidence.append("\n=== CONSOLIDATED ECONOMIC LOOK-THROUGH EXPOSURES (Direct + Underlying MFs) ===")
                for exp in lt.get("top_exposures", [])[:15]:
                    extra_evidence.append(f"- {exp['company_name']}: Total {self._fmt_inr(exp['total_value_inr'])} ({exp['total_weight_pct']}%) [Direct: {self._fmt_inr(exp['direct_value_inr'])}, Indirect MFs: {self._fmt_inr(exp['indirect_value_inr'])} across {exp['funds_count']} funds]")
            except Exception as e:
                logger.debug(f"[Copilot Intent] Lookthrough evidence failed: {e}")

        if any(k in prompt_lower for k in ["history", "historical", "net worth", "benchmark", "nifty", "alpha", "drawdown", "sharpe", "beta", "twr", "pme", "what if", "performance", "cagr", "year"]):
            try:
                owners_scope = sorted({(h.owner or "Primary") for h in portfolio.holdings}) if portfolio.holdings else None
                hist_lines = self._build_historical_context_block(owners_scope=owners_scope, detailed=True)
                if hist_lines:
                    extra_evidence.extend(hist_lines)
            except Exception as e:
                logger.debug(f"[Copilot Intent] Historical evidence failed: {e}")

        if any(k in prompt_lower for k in ["rebalance", "drift", "target", "allocation", "sip redirect", "fire", "retire", "retirement", "withdrawal", "corpus", "swr", "monte carlo", "coast"]):
            try:
                planner_lines = self._build_planner_fire_context_block(portfolio)
                if planner_lines:
                    extra_evidence.extend([""] + planner_lines)
            except Exception as e:
                logger.debug(f"[Copilot Intent] Planner/FIRE evidence failed: {e}")

        if extra_evidence:
            compact_context += "\n" + "\n".join(extra_evidence)

        system_instruction = (
            "You are an elite quantitative portfolio risk analyst and wealth management copilot.\n\n"
            "CRITICAL GROUNDING RULES:\n"
            "1. STRICT NUMERICAL ACCURACY: Quote the EXACT figures, currency strings, and units (e.g. ₹16.26 L, ₹2.35 L, ₹13.88 L) provided in the context tables. DO NOT alter or convert the units (never turn Lakhs into Crores; 1 Crore = 100 Lakhs, so ₹16.26 Lakhs is 0.16 Cr, NEVER 1.63 Cr).\n"
            "2. NO HALLUCINATIONS: Do not fabricate CAGR, holding durations, or assumed metrics that are not explicitly present in the context.\n"
            "3. Answer the user prompt directly, concisely, and factually using clean Markdown tables and sharp bullet points.\n"
            "4. Structure response into 3 clean sections: Executive Summary table, Key Takeaways, and Action Plan.\n"
            "5. Keep response under 600-800 words so it concludes cleanly without truncation."
        )

        chosen = (model_id or "auto").lower()

        # 1. User selected Gemini explicitly
        if chosen in ("gemini-3.5-flash", "gemini-flash", "gemini-3-flash-preview", "gemini-3.8-flash", "gemini"):
            target_gemini = "gemini-3.5-flash" if chosen in ("gemini-3.5-flash", "gemini-flash", "gemini") else chosen
            model_display_name = "Google Gemini 3.5 Flash" if "3.5" in target_gemini or target_gemini in ("gemini-3.5-flash", "gemini-flash", "gemini") else "Google Gemini 3 Flash Preview"
            try:
                reply = self._execute_gemini(user_prompt, system_instruction, compact_context, target_model=target_gemini)
                return {"reply": reply, "model": model_display_name, "provider": "Google"}
            except Exception as e:
                logger.error(f"Gemini execution failed: {e}")
                return {"reply": f"Gemini Error: {e}", "model": model_display_name, "provider": "Google"}

        # 2. User selected specific Groq model explicitly
        if chosen.startswith("groq") or chosen in ("openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"):
            try:
                reply = self._execute_groq(user_prompt, system_instruction, compact_context, target_model=chosen)
                model_name = "Groq: GPT-OSS 120B" if "120b" in chosen else ("Groq: Qwen 27B" if "qwen" in chosen else "Groq LPU")
                return {"reply": reply, "model": model_name, "provider": "Groq"}
            except Exception as e:
                logger.error(f"Groq execution failed: {e}")
                return {"reply": f"Groq Error: {e}", "model": chosen, "provider": "Groq"}

        # 3. Auto mode: prefer Gemini (huge 1M token ceiling), fallback to Groq
        if self.gemini_client:
            try:
                reply = self._execute_gemini(user_prompt, system_instruction, compact_context, target_model="gemini-3.5-flash")
                return {"reply": reply, "model": "Google Gemini 3.5 Flash (Auto)", "provider": "Google"}
            except Exception as e:
                logger.warning(f"Auto mode: Gemini failed ({e}). Falling back to Groq...")

        if self.groq_client:
            try:
                reply = self._execute_groq(user_prompt, system_instruction, compact_context)
                return {"reply": reply, "model": "Groq: GPT-OSS 120B (Auto Fallback)", "provider": "Groq"}
            except Exception as e:
                logger.error(f"Auto mode: Groq failed ({e})")
                return {"reply": f"AI Execution Error: {e}", "model": "Auto", "provider": "None"}

        return {"reply": "No available AI provider succeeded.", "model": "None", "provider": "None"}

    def analyze_fund(
        self,
        portfolio: AggregatedPortfolio,
        fund_name: str,
        isin: Optional[str] = None,
        model_id: Optional[str] = "gemini-3.5-flash",
    ) -> Dict[str, Any]:
        """Provides institutional-grade deep AI due diligence, vehicle classification, and buy/hold/sell advisory for a specific fund."""
        if not self.is_configured:
            return {
                "fund_name": fund_name,
                "clean_name": fund_name,
                "isin": isin or "",
                "category": "Mutual Fund",
                "verdict": "UNAVAILABLE",
                "analysis": "AI Copilot is not configured. Add GEMINI_API_KEY in .env.",
                "model": "None",
                "provider": "None",
                "current_value_inr": 0.0,
                "invested_value_inr": 0.0,
                "pnl_percentage": 0.0,
                "portfolio_weight_pct": 0.0,
                "owners": [],
                "monthly_sip": None,
                "holdings_count": 0,
                "top_holdings": []
            }

        target_sym = (isin or "").upper().replace("LSE~", "").strip()
        def _clean_str(text: str) -> str:
            t = re.sub(r'\(Non\s*Demat\)|\(Demat\)|\[.*?\]', '', text or "", flags=re.I)
            t = re.sub(r'[-\s]+(Direct|Regular)\b', ' ', t, flags=re.I)
            t = re.sub(r'[-\s]+(Plan|Growth|Option|IDCW)\b', ' ', t, flags=re.I)
            t = re.sub(r'[-\s]+', ' ', t)
            return t.strip().lower()

        clean_q = _clean_str(fund_name)
        matched_holdings = []
        is_us_asset = False

        for h in portfolio.holdings:
            h_isin = getattr(h, "isin", "") or ""
            h_sym = (getattr(h, "symbol", "") or "").upper().replace("LSE~", "").strip()
            h_name = (getattr(h, "name", "") or getattr(h, "symbol", "") or "").lower()
            h_src = getattr(h, "source", None)
            h_curr = getattr(h, "currency", "INR")

            is_holding_us = (
                h_src in [BrokerSource.INDMONEY, BrokerSource.PAASA]
                or "indmoney" in str(h_src).lower()
                or "paasa" in str(h_src).lower()
                or h_curr == "USD"
            )

            # Match by ISIN or US Symbol
            if target_sym and (h_isin == isin or h_sym == target_sym):
                matched_holdings.append(h)
                if is_holding_us:
                    is_us_asset = True
            elif not target_sym and clean_q:
                clean_h = _clean_str(h_name)
                if clean_q in clean_h or clean_h in clean_q or (h_sym and clean_q == h_sym.lower()):
                    matched_holdings.append(h)
                    if is_holding_us:
                        is_us_asset = True

        us_profile = US_ETF_PROFILES.get(target_sym) or US_ETF_PROFILES.get(clean_q.upper())
        if us_profile:
            is_us_asset = True

        tot_val = sum(float(getattr(h, "current_value_inr", 0.0) or 0.0) for h in matched_holdings)
        tot_inv = sum(float(getattr(h, "invested_value", 0.0) or 0.0) for h in matched_holdings)
        tot_val_usd = sum(float(getattr(h, "current_value_usd", 0.0) or (getattr(h, "current_value", 0.0) if is_us_asset else 0.0) or 0.0) for h in matched_holdings) if is_us_asset else 0.0
        tot_inv_usd = sum(float(getattr(h, "invested_value_usd", 0.0) or (getattr(h, "invested_value", 0.0) if is_us_asset else 0.0) or 0.0) for h in matched_holdings) if is_us_asset else 0.0
        pnl = tot_val - tot_inv
        pnl_pct = round((pnl / tot_inv * 100), 2) if tot_inv > 0 else 0.0

        # Weighted XIRR calculation across matched holdings
        xirr_weighted_sum = sum(float(getattr(h, "xirr_percentage", 0.0)) * float(getattr(h, "current_value_inr", 0.0) or 0.0) for h in matched_holdings if getattr(h, "xirr_percentage", None) is not None)
        xirr_weight_total = sum(float(getattr(h, "current_value_inr", 0.0) or 0.0) for h in matched_holdings if getattr(h, "xirr_percentage", None) is not None)
        fund_xirr_pct = round(xirr_weighted_sum / xirr_weight_total, 2) if xirr_weight_total > 0 else None
        portfolio_tot = float(getattr(portfolio, "total_current_value_inr", 0.0) or 0.0)
        if portfolio_tot <= 0:
            portfolio_tot = sum(float(getattr(h, "current_value_inr", 0.0) or 0.0) for h in portfolio.holdings) or 1.0
        weight_pct = round((tot_val / portfolio_tot * 100), 2)

        raw_resolved_name = (us_profile.get("name") if us_profile else None) or (matched_holdings[0].name if matched_holdings else fund_name)
        resolved_scheme_name = re.sub(r'\[.*?\]|\(Non\s*Demat\)|\(Demat\)', '', raw_resolved_name).strip()
        resolved_isin = isin or (matched_holdings[0].isin if matched_holdings else "")
        owners = list(set(getattr(h, "owner", "") for h in matched_holdings if getattr(h, "owner", None)))
        sources = list(set(
            "INDmoney (Alpaca / IFSC)" if "indmoney" in str(getattr(h, "source", "")).lower() else
            ("Paasa (Interactive Brokers)" if "paasa" in str(getattr(h, "source", "")).lower() else str(getattr(h, "source", "")))
            for h in matched_holdings
        ))

        # 2. Check Active Running Monthly SIP Mandates
        sip_info = None
        base_dir = Path(__file__).resolve().parent.parent
        if self._sip_mandates is not None or self.tenant_id:
            from modules.tenant_context import get_tenant_sip_mandates
            mandates_db = self._sip_mandates if self._sip_mandates is not None else get_tenant_sip_mandates(self.tenant_id)
            if mandates_db:
                matched_mandates = [
                    m for m in mandates_db
                    if (m.get("name") or "").lower() in clean_q
                    or (m.get("scheme_name") or "").lower() in clean_q
                    or clean_q in (m.get("scheme_name") or "").lower()
                ]
                if matched_mandates:
                    sip_info = {
                        "installment_amount": float(matched_mandates[0].get("amount", 0.0)),
                        "debit_days": sorted([int(m.get("day", 1)) for m in matched_mandates]),
                        "installments_count": len(matched_mandates),
                        "monthly_total": sum(float(m.get("amount", 0.0)) for m in matched_mandates),
                    }
        sip_path = Path(settings.DATA_DIR) / "active_sip_mandates.json" if not self.tenant_id else Path("__nonexistent__")
        if sip_path.exists():
            try:
                with open(sip_path, "r", encoding="utf-8") as f:
                    mandates = json.load(f)
                    matched_mandates = []
                    for m in mandates:
                        m_name = (m.get("name") or "").lower()
                        s_name = (m.get("scheme_name") or "").lower()
                        m_tokens = [w for w in m_name.split() if len(w) > 3 and w not in ["fund", "direct", "growth", "plan", "equity"]]
                        if m_name in clean_q or s_name in clean_q or clean_q in s_name or (m_tokens and all(tok in clean_q for tok in m_tokens)):
                            matched_mandates.append(m)
                    if matched_mandates:
                        debit_days = sorted([int(m.get("day", 1)) for m in matched_mandates])
                        installment = float(matched_mandates[0].get("amount", 0.0))
                        monthly_total = sum(float(m.get("amount", 0.0)) for m in matched_mandates)
                        sip_info = {
                            "installment_amount": installment,
                            "debit_days": debit_days,
                            "installments_count": len(matched_mandates),
                            "monthly_total": monthly_total
                        }
            except Exception as e:
                logger.debug(f"[Copilot] Error reading SIP mandates: {e}")

        # 3. Check unified lookthrough intelligence (Indian ETFs, US/UCITS ETFs, and Indian Mutual Funds)
        from modules.etf_profiles import get_unified_lookthrough
        underlying_info = (
            get_unified_lookthrough(target_sym or resolved_isin or isin, resolved_scheme_name)
            or (get_unified_lookthrough(target_sym or resolved_isin or isin, fund_name) if fund_name != resolved_scheme_name else None)
            or (get_unified_lookthrough("", fund_name) if fund_name else None)
        )
        if not underlying_info and us_profile:
            underlying_info = {
                "category": us_profile.get("category", "US ETF"),
                "holdings": us_profile.get("top_holdings", []),
                "expense_ratio": us_profile.get("ter", "—"),
                "benchmark": us_profile.get("benchmark", "")
            }

        # Determine category type
        cat_type = "INDIAN_MF"
        foreign_etf_tickers = ["MON100", "FANG", "MAFANG", "MASPTOP50", "HNGSNGBEES", "MOM100", "N100", "MAHKTECH", "MONQ50"]
        intl_mf_keywords = [
            "FOF", "FUND OF FUND", "OFF-SHORE", "OVERSEAS", "FEEDER",
            "US BLUECHIP", "TAIWAN", "EUROPE DYNAMIC", "ASIAN EQUITY",
            "GREATER CHINA", "GLOBAL INNOVATION", "ARTIFICIAL INTELLIGENCE"
        ]
        test_str = f"{target_sym} {resolved_scheme_name}".upper()

        if "SGB" in test_str or "SOVEREIGN GOLD BOND" in test_str:
            cat_type = "SGB"
        elif "NPS" in test_str or "PENSION FUND" in test_str or "PRAN" in test_str:
            cat_type = "NPS"
        elif any(k in test_str for k in ["EPF", "PPF", "SUPERANNUATION", "SAF", "GRATUITY", "PROVIDENT", "INSURANCE", "BANK SAVINGS", "SWEEP FD", "TCS STATUTORY"]):
            cat_type = "RETIREMENT_DEBT"
        elif is_us_asset:
            cat_type = "US_ETF"
        elif any(w in test_str for w in ["INVIT", "INDIGRID", "PGIT", "POWERGRID INFRA", "BHARAT HIGHWAYS", "CITIUS REAL ESTATE INVIT", "IRB INVIT"]):
            cat_type = "INVIT"
        elif any(w in test_str for w in ["REIT", "EMBASSY", "BROOKFIELD", "NEXUS", "MINDSPACE", "BAGMANE", "RAAJMARG"]):
            cat_type = "REIT"
        elif (
            (
                any(tk in test_str for tk in foreign_etf_tickers)
                or (
                    "ETF" in test_str
                    and any(w in test_str for w in ["NASDAQ", "FANG", "S&P 500", "HANG SENG", "US TECH", "GLOBAL"])
                )
            )
            and not any(w in test_str for w in ["FUND OF FUND", "FOF", "OVERSEAS", "FEEDER", "MUTUAL FUND", "NON DEMAT", "PASSIVE FOF", "DEVELOPED MARKET"])
        ):
            cat_type = "FOREIGN_ETF"
        elif any(w in test_str for w in ["GOLDBEES", "SILVERBEES", "GOLD ETF", "SILVER ETF", "TATAGOLD", "TATSILV", "SILVERIETF", "GOLD BEES", "SILVER BEES"]):
            cat_type = "COMMODITY_ETF"
        elif ("ETF" in test_str or "BEES" in test_str) and not any(w in test_str for w in ["FUND OF FUND", "FOF", "OVERSEAS", "FEEDER", "PASSIVE FOF"]):
            cat_type = "INDIAN_ETF"
        elif any(w in test_str for w in intl_mf_keywords) or "DEVELOPED MARKET" in test_str:
            cat_type = "INTERNATIONAL_MF"
        elif any(h_src in [BrokerSource.ZERODHA, BrokerSource.DHAN] or "zerodha" in str(h_src).lower() or "dhan" in str(h_src).lower() for h_src in [getattr(h, "source", None) for h in matched_holdings]):
            # If from Zerodha/Dhan and not REIT/InvIT/ETF, it's a Stock
            cat_type = "STOCKS"
        else:
            cat_type = "INDIAN_MF"

        # 4. Check overlap with other funds in portfolio (only for domestic Indian Mutual Funds)
        overlap_summary = []
        if cat_type == "INDIAN_MF":
            try:
                from modules.mf_analytics import build_portfolio_overlap_matrix
                ov_matrix = build_portfolio_overlap_matrix(portfolio)
                for p in ov_matrix.get("all_pairs", []):
                    name_a = (p.get("fund_a_name") or "").lower()
                    name_b = (p.get("fund_b_name") or "").lower()
                    if clean_q in name_a:
                        overlap_summary.append(f"{p.get('fund_b_name')}: {p.get('overlap_pct')}% overlap")
                    elif clean_q in name_b:
                        overlap_summary.append(f"{p.get('fund_a_name')}: {p.get('overlap_pct')}% overlap")
            except Exception as e:
                logger.debug(f"[Copilot] Error reading overlap: {e}")

        category_labels = {
            "STOCKS": "Direct Indian Stock",
            "REIT": "Real Estate Investment Trust (REIT)",
            "INVIT": "Infrastructure Investment Trust (InvIT)",
            "FOREIGN_ETF": "Foreign ETF (NSE/BSE)",
            "COMMODITY_ETF": "Commodity ETF (Gold & Silver Bullion)",
            "INDIAN_ETF": "Indian Equity ETF",
            "INDIAN_MF": "Active Indian Mutual Fund",
            "INTERNATIONAL_MF": "Overseas Feeder FoF / International MF",
            "US_ETF": "US ETF & UCITS",
            "NPS": "National Pension System (NPS)",
            "SGB": "Sovereign Gold Bond (SGB)",
            "RETIREMENT_DEBT": "Retirement & Guaranteed Debt (EPF/PPF/SAF)",
        }

        prompt_lines = [
            f"Please conduct an institutional-grade deep due diligence analysis and investment advisory for this {category_labels.get(cat_type, 'Asset')}:",
            f"- Asset / Scheme Name: {resolved_scheme_name}",
            f"- Ticker / ISIN: {target_sym or resolved_isin or 'N/A'}",
            f"- Category Type: {category_labels.get(cat_type, cat_type)}",
            f"- Current Valuation: {self._fmt_inr(tot_val)}" + (f" (${tot_val_usd:,.2f} USD)" if (is_us_asset and tot_val_usd > 0) else ""),
            f"- Cost Basis: {self._fmt_inr(tot_inv)}" + (f" (${tot_inv_usd:,.2f} USD)" if (is_us_asset and tot_inv_usd > 0) else ""),
            f"- Unrealized Return: {pnl_pct:+.1f}%",
        ]
        if fund_xirr_pct is not None:
            prompt_lines.append(f"- Holding Annualized XIRR: {fund_xirr_pct:+.2f}% p.a. (True Compounded Return across all historic cash flows, SIPs, and dividends)")
        prompt_lines.extend([
            f"- Portfolio Weight: {weight_pct}% of total family liquid wealth",
            f"- Custody Platforms: {', '.join(sources) if sources else 'Primary Broker'}",
            f"- Account Owners: {', '.join(owners) if owners else 'Primary Account'}",
        ])

        if cat_type == "US_ETF" and us_profile:
            prompt_lines.append(f"- Vehicle Category: {us_profile.get('category')} (Domicile: {us_profile.get('domicile')}, TER: {us_profile.get('ter')})")
            prompt_lines.append(f"- Benchmark Tracked: {us_profile.get('benchmark')}")
            prompt_lines.append(f"- Structural Profile: {us_profile.get('description')}")
            if us_profile.get("is_leveraged_3x"):
                prompt_lines.append(
                    "⚠️ LEVERAGE RISK & COMPELLING CATALYST: This is a 3X Daily Leveraged ETF. It rebalances daily and suffers severe compounding decay / volatility drag during chop or down-trending regimes. "
                    "Given the extraordinary unrealized gains (e.g. +500%+ on SOXL), give the investor actionable advice on profit-taking tranches, trailing stop strategies, and reallocating gains into 1X un-leveraged core index ETFs."
                )
            if us_profile.get("is_ucits"):
                prompt_lines.append(
                    "ℹ️ UCITS TAX EFFICIENCY: This is an Irish-domiciled UCITS ETF traded on the LSE / GIFT City IFSC. It incurs 15% US dividend withholding tax (vs 25% for direct US-domiciled ETFs) and avoids US federal estate tax for Indian non-US investors."
                )
        if sip_info:
            days_str = ", ".join(f"{d}th" for d in sip_info["debit_days"])
            prompt_lines.append(f"- Active Running Monthly SIP: {self._fmt_inr(sip_info['monthly_total'])}/month across {sip_info['installments_count']} debits (Days: {days_str}, ₹{sip_info['installment_amount']:,.0f} per debit)")
        elif cat_type in ["INDIAN_MF", "INTERNATIONAL_MF"]:
            prompt_lines.append("- Active Running SIP: No running active SIP scheduled")

        ter_str = underlying_info.get("expense_ratio", "—") if underlying_info else "—"
        if ter_str and ter_str != "—":
            prompt_lines.append(f"- Total Expense Ratio (TER): {ter_str} per annum (Fee drag impacting compounded returns)")

        if underlying_info:
            prompt_lines.append(f"- Underlying Category: {underlying_info.get('category', 'Fund')}")
            if underlying_info.get("benchmark"):
                prompt_lines.append(f"- Underlying Benchmark: {underlying_info.get('benchmark')}")
            holdings = underlying_info.get("holdings", [])
            prompt_lines.append(f"- Total Underlying Holdings: {len(holdings)} securities")
            if holdings:
                prompt_lines.append("Top 20 Underlying Securities (Portfolio Look-Through):")
                for idx, hld in enumerate(holdings[:20], 1):
                    c_name = hld.get('company_name') or hld.get('name') or "Unknown"
                    w_pct = hld.get('weight_pct', 0.0)
                    sec = hld.get('sector', '')
                    sec_info = f" [{sec}]" if sec and sec != 'Unspecified' else ""
                    prompt_lines.append(f"  {idx}. {c_name}: {w_pct}%{sec_info}")
                prompt_lines.append(
                    f"⚠️ FEE & CONCENTRATION DUE DILIGENCE: Comment on whether this instrument's TER ({ter_str}) represents optimal fee efficiency. "
                    "Analyze risk and sector concentration across the top 20 underlying holdings above."
                )

        if overlap_summary and cat_type == "INDIAN_MF":
            prompt_lines.append(f"- Portfolio Overlap Context: {', '.join(overlap_summary[:3])}")

        # Structure sections tailored to asset class
        if cat_type == "STOCKS":
            prompt_lines.extend([
                "",
                "Deliver your advisory adhering strictly to the following 5 structured sections:",
                "1. 🎯 EXECUTIVE RECOMMENDATION: Plainly state one of: [BUY MORE / ACCUMULATE], [HOLD], [TRIM / TAKE PROFITS], or [SELL / EXIT] with a clear 2-sentence rationale.",
                "2. 🏢 BUSINESS MODEL & COMPETITIVE MOAT: Core revenue drivers, pricing power, competitive advantages, industry position.",
                "3. 📊 VALUATION & FINANCIAL QUALITY: Operating margins, P/E vs sector, ROCE/ROE, balance sheet leverage, recent earnings trajectory.",
                "4. ⚖️ KEY CATALYSTS & DOWNSIDE RISKS: Sector tailwinds, growth drivers, cyclical or execution risks.",
                "5. 💡 CAPITAL ALLOCATION & POSITION SIZING: Advice on portfolio weight, target accumulation or trim price zone, risk-adjusted sizing."
            ])
        elif cat_type == "REIT":
            prompt_lines.extend([
                "",
                "Deliver your advisory adhering strictly to the following 5 structured sections:",
                "1. 🎯 EXECUTIVE RECOMMENDATION: Plainly state one of: [BUY MORE / ACCUMULATE], [HOLD FOR YIELD], [TRIM], or [SELL / REALLOCATE] with a clear 2-sentence rationale.",
                "2. 🏢 PROPERTY PORTFOLIO & TENANCY: Grade-A office/retail assets, occupancy %, WALE (Weighted Average Lease Expiry), tenant profile.",
                "3. 💰 DISTRIBUTION YIELD & NDCF: Cash flow yield, quarterly DPU trajectory, tax treatment of distributions (dividends vs interest vs repayment of SPV debt).",
                "4. ⚖️ LEVERAGE & INTEREST RATE SENSITIVITY: Net debt to GAV (LTV), debt refinancing risk, interest rate cycle sensitivity.",
                "5. 💡 INCOME & COMPOUNDING ADVISORY: Role in generating predictable passive cash flow and long-term capital preservation."
            ])
        elif cat_type == "INVIT":
            prompt_lines.extend([
                "",
                "Deliver your advisory adhering strictly to the following 5 structured sections:",
                "1. 🎯 EXECUTIVE RECOMMENDATION: Plainly state one of: [BUY MORE / ACCUMULATE], [HOLD FOR YIELD], [TRIM], or [SELL / REALLOCATE] with a clear 2-sentence rationale.",
                "2. ⚡ INFRASTRUCTURE ASSETS & CONCESSIONS: Transmission lines, highway toll networks, pipeline assets, remaining concession life.",
                "3. 💰 CASH FLOW YIELD & REVENUE CERTAINTY: Availability-based tariffs vs traffic-risk collections, distribution sustainability, DPU yield.",
                "4. ⚖️ DEBT AMORTIZATION & REGULATORY RISK: Debt repayment schedule, NHAI/CERC regulatory environment.",
                "5. 💡 CASH FLOW ALLOCATION PLAN: Yield enhancement strategy and portfolio risk management."
            ])
        elif cat_type == "FOREIGN_ETF":
            prompt_lines.extend([
                "",
                "Deliver your advisory adhering strictly to the following 5 structured sections:",
                "1. 🎯 EXECUTIVE RECOMMENDATION: Plainly state one of: [BUY MORE / ACCUMULATE], [HOLD & SIP], [TRIM], or [SELL / EXIT] with a clear 2-sentence rationale.",
                "2. 🌐 UNDERLYING INDEX CONSTITUENTS: Index tracked (Nasdaq 100, NYSE FANG+, etc.), top weights, mega-cap tech concentration.",
                "3. 💵 TRACKING ERROR & NSE LIQUIDITY: NSE/BSE market maker liquidity, tracking error, currency benefit (USD/INR depreciation hedge).",
                "4. 🏛️ REGULATORY & TAX CONSIDERATIONS: Impact of RBI overseas limits on AMC unit creation, Indian capital gains taxation.",
                "5. 💡 CAPITAL ALLOCATION & REBALANCING: Sizing vs direct US equities and domestic funds."
            ])
        elif cat_type == "COMMODITY_ETF":
            prompt_lines.extend([
                "",
                "Deliver your advisory adhering strictly to the following 5 structured sections:",
                "1. 🎯 EXECUTIVE RECOMMENDATION: Plainly state one of: [BUY MORE / ACCUMULATE], [HOLD / MAINTAIN ALLOCATION], [TRIM / TAKE PROFITS], or [SELL / SWITCH TO SGB] with a clear 2-sentence rationale.",
                "2. 🪙 PHYSICAL BULLION VAULTING & PURITY: SEBI-regulated physical backing (99.5% pure LBMA gold or 99.9% pure LBMA silver), accredited third-party vault custodians, physical audit compliance.",
                "3. 📊 EXPENSE RATIO & TRACKING DIFFERENCE: TER comparison vs SGBs and physical bars, tracking error vs spot bullion prices, impact of exchange trading spreads.",
                "4. ⚖️ PORTFOLIO HEDGE & ASSET ALLOCATION: Strategic ballast role against INR currency depreciation, inflation spikes, and equity market drawdowns. Target 5-10% portfolio commodity weight.",
                "5. 🏛️ TAX & CAPITAL ACTION PLAN: Post-April 2023 taxation (taxed at slab rates or LTCG based on holding period), comparison with tax-free SGB maturity benefits, accumulation strategy on market dips."
            ])
        elif cat_type == "INDIAN_ETF":
            prompt_lines.extend([
                "",
                "Deliver your advisory adhering strictly to the following 5 structured sections:",
                "1. 🎯 EXECUTIVE RECOMMENDATION: Plainly state one of: [BUY MORE / ACCUMULATE], [HOLD], [TRIM], or [SELL / REALLOCATE] with a clear 2-sentence rationale.",
                "2. 🇮🇳 INDEX BASKET & THEME: Underlying index (Nifty 50, Next 50, Midcap 150, Sensex, Bharat 22, Momentum 30, Alpha 50, Smallcap 250), passive smart-beta rules and factor concentration.",
                "3. 📊 EXPENSE RATIO & IMPACT COST: TER comparison to active funds, trading liquidity on exchange, tracking error.",
                "4. ⚖️ PORTFOLIO FIT & OVERLAP: Role as tactical satellite or core passive allocation.",
                "5. 💡 CAPITAL ACTION PLAN: Target allocation and rebalancing strategy."
            ])
        elif cat_type == "NPS":
            prompt_lines.extend([
                "",
                "Deliver your advisory adhering strictly to the following 5 structured sections:",
                "1. 🎯 EXECUTIVE RECOMMENDATION: Plainly state one of: [BUY MORE / ACCUMULATE via Monthly PRAN Contribution], [HOLD / MAINTAIN ALLOCATION], or [SWITCH PENSION FUND MANAGER / ASSET RATIO] with a clear 2-sentence rationale.",
                "2. 🏛️ PENSION SCHEME & PFRDA GUIDELINES: Scheme Asset Class (E - Equity / C - Corporate Bonds / G - Govt Gilts / A - Alternatives), ultra-low ~0.09% p.a. TER advantage, lock-in rules until age 60, 60% tax-free lump sum exit / 40% mandatory annuity requirement.",
                "3. 🔍 UNDERLYING PORTFOLIO QUALITY: Large-cap index equity composition for Scheme E, AAA/AA corporate bond duration & credit profile for Scheme C, sovereign gilt yield curve risk for Scheme G.",
                "4. ⚖️ ASSET ALLOCATION GLIDEPATH: Role in balancing family retirement wealth between growth equity and sovereign debt.",
                "5. 💡 TAX & CONTRIBUTION STRATEGY: Action plan on optimizing Section 80CCD(1B) additional ₹50,000 tax deduction and corporate employer NPS under Section 80CCD(2)."
            ])
        elif cat_type == "SGB":
            prompt_lines.extend([
                "",
                "Deliver your advisory adhering strictly to the following 5 structured sections:",
                "1. 🎯 EXECUTIVE RECOMMENDATION: Plainly state one of: [HOLD UNTIL MATURITY / REDEMPTION], [ACCUMULATE ON DIP VIA EXCHANGE], or [PREMATURE REDEMPTION WITH RBI] with a clear 2-sentence rationale.",
                "2. 👑 SOVEREIGN BACKING & TAX ADVANTAGE: 100% tax-free capital gains under Section 47(viic) upon RBI redemption at maturity, sovereign credit safety (zero default risk).",
                "3. 💰 FIXED CASH FLOW YIELD: 2.50% annual coupon credited semi-annually directly to bank account on initial issue price, in addition to physical gold price appreciation.",
                "4. 📅 MATURITY TIMELINE & SECONDARY LIQUIDITY: Residual maturity, upcoming RBI premature redemption windows (5th year onwards on coupon dates), and discount/premium vs spot gold on NSE/BSE.",
                "5. 💡 GOLD ALLOCATION & HEDGE ADVISORY: Target weight in family portfolio as currency debasement and geopolitical risk ballast."
            ])
        elif cat_type == "RETIREMENT_DEBT":
            prompt_lines.extend([
                "",
                "Deliver your advisory adhering strictly to the following 5 structured sections:",
                "1. 🎯 EXECUTIVE RECOMMENDATION: Plainly state one of: [MAXIMIZE ANNUAL CONTRIBUTIONS], [HOLD & LET COMPOUND], or [STRATEGIC REBALANCING] with a clear 2-sentence rationale.",
                "2. 🛡️ CAPITAL PRESERVATION & RISK-FREE COMPOUNDING: Guaranteed statutory interest rate (e.g. EPF 8.25%, PPF 7.10%), zero market volatility, absolute principal safety.",
                "3. 🏛️ TAX EXEMPTION STATUS: EEE status (Exempt-Exempt-Exempt) for PPF & EPF (up to ₹2.5L statutory employee threshold), tax-exempt statutory gratuity under Sec 10(10).",
                "4. ⚖️ PORTFOLIO BALLAST & STABILITY: Fixed income role in dampening overall portfolio volatility and counter-balancing high-beta equities and leveraged ETFs.",
                "5. 💡 DEPLOYMENT & LIQUIDITY ADVISORY: Emergency reserve adequacy, retirement corpus milestone tracking, and VPF/PPF deposit schedule."
            ])
        else:
            # Mutual funds (Domestic & International) and US ETFs
            prompt_lines.extend([
                "",
                "Deliver your advisory adhering strictly to the following 5 structured sections:",
                "1. 🎯 EXECUTIVE RECOMMENDATION: Plainly state one of: [BUY MORE / ACCUMULATE], [HOLD & CONTINUE SIP], [TRIM / REDUCE], or [SELL & REALLOCATE] with a clear 2-sentence rationale.",
                "2. 🧬 VEHICLE CLASSIFICATION: State whether this instrument is an ETF, an Overseas Feeder Fund / FoF, an Index Fund, or an Active Equity Mutual Fund. If it is an ETF or FoF, identify the underlying master ETF/Index it invests into (e.g. iShares, Invesco, UCITS, Nifty REITs). Format as clean bullet points or a concise 2-column table (Structure, Legal Form, Underlying Benchmark/Index, Management Style).",
                "3. 🔍 WHAT IT ACTUALLY HOLDS: (Note: The interactive Look-Through holdings table is already rendered directly above in the UI. Do NOT output a repetitive 20-row table of single stocks.) Instead, provide high-value executive intelligence:\n"
                "   - 🏛️ Anchor Heavyweights: Top 3-5 cornerstone securities and their investment thesis\n"
                "   - 📊 Sector Themes & Concentration: Major sector bets, cyclical vs defensive balance\n"
                "   - ⚖️ Asset Allocation & Cash Ballast: Equity % vs Debt / Cash / Hedging derivatives\n"
                "   - 🌍 Geographic Footprint: Domestic India vs Global / US currency exposure",
                "4. 📊 OVERLAP & PORTFOLIO FIT: Evaluate whether this fund provides unique diversification or causes redundant duplication with other Indian or direct US holdings.",
                "5. 💡 CAPITAL & SIP ACTION PLAN: Give clear instructions on what to do with the lump sum and whether to maintain, scale, pause, or switch the active monthly SIP."
            ])
        user_prompt = "\n".join(prompt_lines)

        system_instruction = (
            "You are an elite Chief Investment Officer (CIO), quantitative portfolio manager, and CFA/CFP Wealth Advisor.\n\n"
            "Your objective is to provide a rigorous, institutional-grade, highly actionable due-diligence report on the specified asset held within an Indian investor's multi-asset family portfolio.\n\n"
            "CRITICAL GROUNDING RULES:\n"
            "1. STRICT FACTUALITY & NUMERICAL ACCURACY: Quote the EXACT figures, currency strings, and units provided in the context.\n"
            "2. UNAMBIGUOUS VERDICT: You MUST explicitly provide one of these 4 clear recommendation badges right at the start:\n"
            "   - 🟢 [RECOMMENDATION: BUY MORE / ACCUMULATE]\n"
            "   - 🔵 [RECOMMENDATION: HOLD & CONTINUE SIP] (or [RECOMMENDATION: HOLD FOR YIELD] / [RECOMMENDATION: HOLD])\n"
            "   - 🟡 [RECOMMENDATION: TRIM / PARTIAL PROFIT TAKING]\n"
            "   - 🔴 [RECOMMENDATION: SELL / EXIT & REALLOCATE]\n"
            "3. ASSET CLASS EXPERTISE: Deeply analyze the specific mechanics of the asset—Stocks (moat, P/E, growth), REITs (occupancy, WALE, DPU yield, tax structure), InvITs (concessions, cash flow predictability), Foreign/Domestic ETFs (tracking error, liquidity, tax), or Mutual Funds (lookthrough, overlap, alpha, SIP).\n"
            "4. CLEAN MARKDOWN & TABLE FORMATTING:\n"
            "   - Use clean, polished GitHub Flavored Markdown (GFM).\n"
            "   - When writing Markdown tables, ALWAYS place each row on a new line with a preceding divider row (|---|---|) and a blank line before and after the table. Never compress a table onto a single line.\n"
            "   - Use bold callouts, clear bullet lists, and concise paragraphs. Avoid filler intro/outro text."
        )

        chosen = (model_id or "gemini-3.5-flash").lower()
        model_display_name = "Google Gemini 3.5 Flash"
        provider_name = "Google"
        reply = ""

        if chosen.startswith("groq") or chosen in ("openai/gpt-oss-120b", "qwen/qwen3.8-27b"):
            try:
                reply = self._execute_groq(user_prompt, system_instruction, "", target_model=chosen)
                model_display_name = "Groq: GPT-OSS 120B" if "120b" in chosen else "Groq LPU"
                provider_name = "Groq"
            except Exception as e:
                logger.error(f"Groq fund analysis failed: {e}")
                reply = f"Groq Error: {e}"
        else:
            target_gemini = "gemini-3.5-flash" if "3.5" in chosen or chosen in ("auto", "gemini") else chosen
            model_display_name = "Google Gemini 3.5 Flash" if "3.5" in target_gemini else "Google Gemini"
            try:
                reply = self._execute_gemini(user_prompt, system_instruction, "", target_model=target_gemini)
                provider_name = "Google"
            except Exception as e:
                logger.error(f"Gemini fund analysis failed: {e}")
                if self.groq_client:
                    try:
                        reply = self._execute_groq(user_prompt, system_instruction, "")
                        model_display_name = "Groq: GPT-OSS 120B (Fallback)"
                        provider_name = "Groq"
                    except Exception as e2:
                        reply = f"AI Error: {e} / Fallback Error: {e2}"
                else:
                    reply = f"Gemini Error: {e}"

        # Post-process reply to guarantee valid GFM table structure and clean section boundaries
        if reply:
            # Expand collapsed table rows: "| a | b | |---|---| | c | d |" -> separate lines
            reply = re.sub(r'\|\s*\|', '|\n|', reply)
            # Ensure tables have blank lines before and after
            reply = re.sub(r'([^\n|])\n(\|)', r'\1\n\n\2', reply)
            reply = re.sub(r'(\|\n)([^\n|])', r'\1\n\n\2', reply)

        verdict = "HOLD / CONTINUE SIP"
        head_upper = reply[:500].upper()
        if "TRIM" in head_upper or "PARTIAL" in head_upper or "REDUCE" in head_upper:
            verdict = "TRIM"
        elif "BUY MORE" in head_upper or "ACCUMULATE" in head_upper:
            verdict = "BUY MORE"
        elif "SELL" in head_upper or "EXIT" in head_upper:
            verdict = "SELL / EXIT"
        elif "HOLD" in head_upper or "CONTINUE SIP" in head_upper:
            verdict = "HOLD / CONTINUE SIP"

        raw_holdings = underlying_info.get("holdings", []) if underlying_info else []
        top_20 = []
        for h in raw_holdings[:20]:
            top_20.append({
                "company_name": h.get("company_name") or h.get("name") or "Unknown",
                "weight_pct": round(float(h.get("weight_pct", 0.0) or 0.0), 3),
                "sector": h.get("sector") or "General",
                "nature": h.get("nature") or "EQUITY"
            })

        return {
            "fund_name": resolved_scheme_name,
            "clean_name": clean_q.title(),
            "isin": resolved_isin or target_sym,
            "category_type": cat_type,
            "category": category_labels.get(cat_type, underlying_info.get("category", "Asset") if underlying_info else "Asset"),
            "verdict": verdict,
            "analysis": reply,
            "model": model_display_name,
            "provider": provider_name,
            "current_value_inr": tot_val,
            "invested_value_inr": tot_inv,
            "current_value_usd": tot_val_usd if is_us_asset else None,
            "invested_value_usd": tot_inv_usd if is_us_asset else None,
            "is_us_asset": is_us_asset,
            "sources": sources,
            "pnl_percentage": pnl_pct,
            "xirr_percentage": fund_xirr_pct,
            "portfolio_weight_pct": weight_pct,
            "owners": owners,
            "monthly_sip": sip_info,
            "expense_ratio": underlying_info.get("expense_ratio", "—") if underlying_info else "—",
            "benchmark": underlying_info.get("benchmark", "") if underlying_info else "",
            "holdings_count": len(raw_holdings),
            "top_holdings": top_20
        }


    def analyze_document(
        self,
        pdf_path: Path,
        symbol: str,
        company_name: str,
        quarter: Optional[str] = None,
        doc_type: Optional[str] = "OUTCOME",
        model_id: Optional[str] = "gemini-3.5-flash",
        custom_question: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Analyzes a quarterly earnings / REIT distribution document PDF using Gemini (multimodal) or Groq LPUs."""
        from datetime import datetime
        if not self.is_configured:
            return {
                "symbol": symbol,
                "company_name": company_name,
                "quarter": quarter,
                "doc_type": doc_type,
                "analysis": "AI Copilot is not configured. Please supply GEMINI_API_KEY or GROQ_API_KEY in .env.",
                "model": "None",
                "provider": "None",
                "generated_at": datetime.now().isoformat(),
            }

        pdf_file = Path(pdf_path)
        if not pdf_file.exists() or pdf_file.stat().st_size == 0:
            raise FileNotFoundError(f"Document PDF not found at {pdf_file}")

        chosen = (model_id or "gemini-3.5-flash").lower()
        provider_name = "Google"
        model_display_name = "Google Gemini"
        reply = None

        system_instruction = (
            "You are an expert Institutional Research Analyst and Portfolio Strategist specializing in Indian Equities, REITs, and InvITs.\n"
            f"Analyze the attached official document for {company_name} ({symbol}) for {quarter or 'Latest Quarter'}.\n"
            "Produce an institutional-grade, well-structured financial assessment in GitHub-Flavored Markdown with the following exact sections:\n\n"
            "### 1. Executive Summary\n"
            "- Exactly 3 crisp bullet points with the most material financial, operational, or strategic developments.\n\n"
            "### 2. Distribution / DPU Breakdown\n"
            "- If this is a REIT or InvIT: Provide a Markdown table detailing each DPU component (Dividend, Interest, Return of Capital, Other), ₹ per unit, percentage share, and statutory tax treatment under Indian Income Tax Act Sec 10(23FD) and SPV taxation under Sec 115BAA.\n"
            "- If this is regular Equity: Detail Dividend per Share (DPS), payout ratio, and record/payout dates.\n\n"
            "### 3. Financial Performance Highlights\n"
            "- Markdown table comparing Revenue from Operations, Operating Profit / OPM (%), Net Profit / PAT, and EPS across reported periods (QoQ and YoY where reported).\n\n"
            "### 4. Operational & Asset Metrics\n"
            "- For Commercial/Retail REITs: Occupancy (committed vs physical), WALE, gross leasing, re-leasing spreads, tenant concentration.\n"
            "- For Infrastructure InvITs: Toll collections, traffic growth, grid/transmission availability, collection efficiency.\n"
            "- For Corporates/Equities: Volume growth, segment revenue, order book, capacity utilization.\n\n"
            "### 5. Balance Sheet, Leverage & Debt Profile\n"
            "- Net Debt, Net Debt to Equity / LTV ratio, weighted average cost of debt, credit ratings, and upcoming debt maturities.\n\n"
            "### 6. Guidance & Management Tone\n"
            "- Capex guidance, strategic acquisition pipeline, interest rate sensitivity, regulatory headwinds, or key risks."
        )

        if custom_question:
            system_instruction += f"\n\n### 7. User Inquiry\nAddress this specific question based on the document: \"{custom_question}\""

        def _extract_compact_pdf_text() -> str:
            import pypdf
            reader = pypdf.PdfReader(str(pdf_file))
            key_words = ["distribution", "dpu", "standalone", "consolidated", "statement of", "balance sheet", "profit and loss", "ndcf", "revenue", "income", "outcome", "earnings"]
            selected_pages = set()
            for idx, p in enumerate(reader.pages):
                if idx < 3:
                    selected_pages.add(idx)
                    continue
                t_low = (p.extract_text() or "").lower()
                if any(kw in t_low for kw in key_words):
                    selected_pages.add(idx)
                if len(selected_pages) >= 8:
                    break

            pages_text = []
            for idx in sorted(selected_pages):
                t = reader.pages[idx].extract_text() or ""
                if t.strip():
                    pages_text.append(f"--- Page {idx+1} ---\n{t.strip()}")

            return "\n\n".join(pages_text)

        # Route to Groq if explicitly requested
        if "groq" in chosen:
            if not self.groq_client:
                raise RuntimeError("Groq client not initialized")
            groq_target = "openai/gpt-oss-120b"
            model_display_name = "Groq: GPT-OSS 120B"
            provider_name = "Groq"
            if "qwen" in chosen:
                groq_target = "qwen-2.5-32b"
                model_display_name = "Groq: Qwen 27B"
            elif "llama" in chosen:
                groq_target = "llama-3.3-70b-versatile"
                model_display_name = "Groq: Llama 3.3 70B"

            doc_text = _extract_compact_pdf_text()
            chat = self.groq_client.chat.completions.create(
                messages=[
                    {"role": "system", "content": system_instruction},
                    {"role": "user", "content": f"Document Text for {company_name} ({symbol}):\n\n{doc_text}\n\nPlease generate the comprehensive analysis according to instructions."}
                ],
                model=groq_target,
                temperature=0.1,
                max_tokens=3000,
            )
            reply = chat.choices[0].message.content

        else:
            # Route to Gemini (Native Multimodal) with robust candidate fallback
            target_gemini = "gemini-3.5-flash"
            if "preview" in chosen:
                target_gemini = "gemini-3-flash-preview"
            elif "3.8" in chosen:
                target_gemini = "gemini-3.8-flash"

            gemini_candidates = [target_gemini]
            for fb in ["gemini-3.5-flash", "gemini-3-flash-preview", "gemini-3.8-flash"]:
                if fb not in gemini_candidates:
                    gemini_candidates.append(fb)

            from google.genai import types
            pdf_bytes = pdf_file.read_bytes()
            part = types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf")
            user_msg = f"Document: {company_name} ({symbol}) - {doc_type} ({quarter or 'Latest'})\n\nGenerate the complete structured financial report."
            if custom_question:
                user_msg += f"\n\nAlso answer this specific question: {custom_question}"

            last_gemini_err = None
            for m_name in gemini_candidates:
                try:
                    response = self.gemini_client.models.generate_content(
                        model=m_name,
                        contents=[part, f"{system_instruction}\n\n{user_msg}"]
                    )
                    if response and response.text:
                        reply = response.text
                        model_display_name = f"Google Gemini ({m_name})"
                        provider_name = "Google"
                        break
                except Exception as ge:
                    logger.warning(f"Gemini {m_name} failed: {ge}. Trying fallback candidate...")
                    last_gemini_err = ge

            # If all Gemini models fail or are rate-limited, fallback to Groq LPU
            if not reply and self.groq_client:
                logger.warning(f"All Gemini candidates failed ({last_gemini_err}). Attempting Groq LPU fallback...")
                try:
                    doc_text = _extract_compact_pdf_text()
                    chat = self.groq_client.chat.completions.create(
                        messages=[
                            {"role": "system", "content": system_instruction},
                            {"role": "user", "content": f"Document Text:\n\n{doc_text}\n\nGenerate structured report."}
                        ],
                        model="openai/gpt-oss-120b",
                        temperature=0.1,
                        max_tokens=3000,
                    )
                    reply = chat.choices[0].message.content
                    model_display_name = "Groq: GPT-OSS 120B (Fallback)"
                    provider_name = "Groq"
                except Exception as e2:
                    reply = f"Gemini Error: {last_gemini_err}\nGroq Fallback Error: {e2}"

        # Markdown formatting repair
        if reply:
            reply = re.sub(r'\|\s*\|', '|\n|', reply)
            reply = re.sub(r'([^\n|])\n(\|)', r'\1\n\n\2', reply)
            reply = re.sub(r'(\|\n)([^\n|])', r'\1\n\n\2', reply)

        return {
            "symbol": symbol,
            "company_name": company_name,
            "quarter": quarter,
            "doc_type": doc_type,
            "analysis": reply,
            "model": model_display_name,
            "provider": provider_name,
            "generated_at": datetime.now().isoformat(),
        }


class CopilotFactory:
    """Thread-safe per-tenant BYOK GenAIPortfolioCopilot factory & cache."""

    _lock = threading.Lock()
    _cache: Dict[str, tuple[str, GenAIPortfolioCopilot]] = {}

    @classmethod
    def for_tenant(cls, tenant_id: str) -> GenAIPortfolioCopilot:
        from modules.tenant_context import get_tenant_ai_config, get_tenant_sip_mandates

        cfg = get_tenant_ai_config(tenant_id, include_secrets=True)
        gem_key = cfg.get("gemini_api_key") or ""
        groq_key = cfg.get("groq_api_key") or ""
        gem_model = cfg.get("gemini_model") or settings.GEMINI_MODEL
        groq_model = cfg.get("groq_model") or settings.GROQ_MODEL
        fingerprint = hashlib.sha256(f"{gem_key}|{groq_key}|{gem_model}|{groq_model}".encode("utf-8")).hexdigest()

        with cls._lock:
            cached = cls._cache.get(tenant_id)
            if cached and cached[0] == fingerprint:
                return cached[1]
            mandates = get_tenant_sip_mandates(tenant_id)
            instance = GenAIPortfolioCopilot(
                gemini_key=gem_key,
                groq_key=groq_key,
                gemini_model=gem_model,
                groq_model=groq_model,
                tenant_id=tenant_id,
                sip_mandates=mandates,
            )
            cls._cache[tenant_id] = (fingerprint, instance)
            return instance

    @classmethod
    def invalidate(cls, tenant_id: Optional[str] = None) -> None:
        with cls._lock:
            if tenant_id:
                cls._cache.pop(tenant_id, None)
            else:
                cls._cache.clear()
