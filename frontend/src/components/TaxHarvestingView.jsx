import React, { useState, useEffect, useMemo } from 'react';
import { useAuth } from '../context/AuthContext';
import { useTenant } from '../context/TenantContext';
import {
  Receipt,
  Calendar,
  ShieldCheck,
  AlertTriangle,
  TrendingUp,
  TrendingDown,
  Info,
  Sparkles,
  CheckCircle2,
  Clock,
  ArrowRight,
  RefreshCw,
  Percent,
  Coins,
  HelpCircle,
  Filter,
  Layers,
  ChevronDown,
  ChevronUp,
  User,
  Users,
} from 'lucide-react';

const formatCurrency = (val, isMasked = false) => {
  if (isMasked) return '₹••••••';
  if (val === null || val === undefined || isNaN(val)) return '₹0.00';
  const num = Number(val);
  const sign = num < 0 ? '-' : '';
  const abs = Math.abs(num);
  return `${sign}₹${abs.toLocaleString('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
};

const maskHoldingName = (name, isMasked = false) => {
  if (!isMasked || !name) return name;
  if (name.length <= 4) return '••••';
  return name.slice(0, 3) + '•'.repeat(Math.min(8, Math.max(3, name.length - 3)));
};

export default function TaxHarvestingView({ isMasked = false }) {
  const { authFetch, user } = useAuth();
  const { memberNames, defaultOwner } = useTenant();
  const allowedOwners = user?.allowed_owners || ['*'];
  const isScopedUser = Boolean(user && !allowedOwners.includes('*'));
  const scopedIndividualOwners = isScopedUser
    ? (memberNames.filter((n) => allowedOwners.some((a) => a.toLowerCase() === n.toLowerCase())).length
        ? memberNames.filter((n) => allowedOwners.some((a) => a.toLowerCase() === n.toLowerCase()))
        : allowedOwners)
    : (memberNames.length ? memberNames : [defaultOwner || 'Primary']);

  const [taxData, setTaxData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [selectedOwner, setSelectedOwner] = useState(
    isScopedUser ? (scopedIndividualOwners[0] || defaultOwner || 'ALL') : (defaultOwner || 'ALL')
  );
  const [activeTab, setActiveTab] = useState('LTCG_HARVEST'); // 'LTCG_HARVEST' | 'LOSS_HARVEST' | 'AGING_WATCHLIST' | 'REALIZED_LEDGER'
  const [lossFilter, setLossFilter] = useState('ALL'); // 'ALL' | 'STCL' | 'LTCL'
  const [showTaxRules, setShowTaxRules] = useState(false);
  const [ledgerViewMode, setLedgerViewMode] = useState('CONSOLIDATED'); // 'CONSOLIDATED' | 'CHRONOLOGICAL'
  const [expandedSecurities, setExpandedSecurities] = useState(new Set());

  const fetchTaxPlan = async (owner = selectedOwner, force = false) => {
    setLoading(true);
    setError(null);
    try {
      const url = `/api/tax/harvesting-summary?owner=${encodeURIComponent(owner)}&fy=2026-2027${force ? '&force=true' : ''}`;
      const res = await authFetch(url);
      if (!res.ok) {
        const errJson = await res.json().catch(() => ({}));
        throw new Error(errJson.detail || `HTTP Error ${res.status}`);
      }
      const data = await res.json();
      setTaxData(data);
    } catch (e) {
      console.error('Failed to fetch tax plan:', e);
      setError(e.message || 'Error loading tax harvesting plan');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchTaxPlan(selectedOwner);
  }, [selectedOwner]);

  const summary = taxData?.realized_summary || {};
  const ltcgExemptionUsed = summary.ltcg_exemption_used || 0;
  const ltcgExemptionCap = summary.ltcg_exemption_cap || 125000;
  const ltcgExemptionRem = summary.ltcg_exemption_remaining || 0;
  const exemptionPct = Math.min(100, (ltcgExemptionUsed / ltcgExemptionCap) * 100);

  const filteredLossLots = useMemo(() => {
    const list = taxData?.loss_harvest_opportunities || [];
    if (lossFilter === 'STCL') return list.filter((l) => !l.is_long_term);
    if (lossFilter === 'LTCL') return list.filter((l) => l.is_long_term);
    return list;
  }, [taxData, lossFilter]);

  const consolidatedRealized = useMemo(() => {
    const trades = taxData?.realized_trades || [];
    const groups = new Map();

    for (const t of trades) {
      const key = t.symbol || t.name;
      if (!groups.has(key)) {
        groups.set(key, {
          key,
          symbol: t.symbol,
          name: t.name || t.symbol,
          owners: new Set(),
          sources: new Set(),
          tax_section: t.tax_section || (t.is_sec_112a ? '112A (Domestic Listed)' : '112 (International / Foreign)'),
          is_sec_112a: t.is_sec_112a !== false,
          total_units: 0,
          total_sale_amount: 0,
          net_pnl: 0,
          ltcg: 0,
          ltcl: 0,
          stcg: 0,
          stcl: 0,
          tax_payable: 0,
          trades: [],
        });
      }
      const g = groups.get(key);
      if (t.owner) g.owners.add(t.owner);
      if (t.source) g.sources.add(t.source);
      g.total_units += (Number(t.units) || 0);
      g.total_sale_amount += (Number(t.sale_amount) || 0);
      const pnl = Number(t.pnl) || 0;
      g.net_pnl += pnl;
      if (t.gain_type === 'LTCG') g.ltcg += pnl;
      else if (t.gain_type === 'LTCL') g.ltcl += Math.abs(pnl);
      else if (t.gain_type === 'STCG') g.stcg += pnl;
      else if (t.gain_type === 'STCL') g.stcl += Math.abs(pnl);
      g.tax_payable += (Number(t.tax_payable) || 0);
      g.trades.push(t);
    }

    return Array.from(groups.values()).sort((a, b) => Math.abs(b.net_pnl) - Math.abs(a.net_pnl));
  }, [taxData]);

  const toggleSecurityExpanded = (key) => {
    setExpandedSecurities((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const realizedTotals = useMemo(() => {
    let totalUnits = 0;
    let totalSaleAmount = 0;
    let totalStcg = 0;
    let totalStcl = 0;
    let totalLtcg = 0;
    let totalLtcl = 0;
    let totalNetPnl = 0;
    let totalTaxPayable = 0;
    let totalTrades = 0;

    for (const sec of consolidatedRealized) {
      totalUnits += sec.total_units;
      totalSaleAmount += sec.total_sale_amount;
      totalStcg += sec.stcg;
      totalStcl += sec.stcl;
      totalLtcg += sec.ltcg;
      totalLtcl += sec.ltcl;
      totalNetPnl += sec.net_pnl;
      totalTaxPayable += sec.tax_payable;
      totalTrades += sec.trades.length;
    }

    return {
      totalSecurities: consolidatedRealized.length,
      totalTrades,
      totalUnits,
      totalSaleAmount,
      totalStcg,
      totalStcl,
      totalLtcg,
      totalLtcl,
      totalNetPnl,
      totalTaxPayable,
    };
  }, [consolidatedRealized]);

  const individualOwners = scopedIndividualOwners;

  return (
    <div className="space-y-6">
      {/* Top Header Card */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2.5">
              <div className="h-10 w-10 rounded-xl bg-gradient-to-tr from-emerald-600/20 to-teal-600/30 border border-emerald-500/40 flex items-center justify-center text-emerald-400 shadow-sm">
                <Receipt className="w-5 h-5" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h2 className="text-lg font-bold text-slate-100">
                    Tax-Loss & Capital Gains Harvesting Planner
                  </h2>
                  <span className="text-[10px] font-semibold bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 px-2 py-0.5 rounded-full">
                    FY 2026–27
                  </span>
                </div>
                <p className="text-xs text-slate-400 mt-0.5">
                  Budget 2024 Indian Tax Architecture • 12.5% LTCG with ₹1.25L Exemption • 20% STCG
                </p>
              </div>
            </div>
          </div>

          {/* Right: Owner Pills & Refresh */}
          <div className="flex items-center gap-2 flex-wrap">
            {(!isScopedUser || individualOwners.length > 1) && (
            <div className="bg-slate-950 p-1 rounded-xl border border-slate-800 flex items-center gap-1">
              {/* Individual PAN Selectors */}
              {individualOwners.map((o) => {
                const isSelected = selectedOwner.toLowerCase() === o.toLowerCase();
                return (
                  <button
                    key={o}
                    onClick={() => setSelectedOwner(o)}
                    className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer flex items-center gap-1.5 ${
                      isSelected
                        ? 'bg-indigo-600 text-white shadow-sm'
                        : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900'
                    }`}
                  >
                    <User className="w-3 h-3" />
                    <span>{o}</span>
                  </button>
                );
              })}
              {!isScopedUser && (
                <>
                  <div className="h-4 w-px bg-slate-800 mx-0.5" />
                  {/* Secondary Family Overview */}
                  <button
                    onClick={() => setSelectedOwner('ALL')}
                    className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer flex items-center gap-1.5 ${
                      selectedOwner === 'ALL'
                        ? 'bg-indigo-600 text-white shadow-sm'
                        : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900'
                    }`}
                  >
                    <Users className="w-3 h-3" />
                    <span>All Family</span>
                  </button>
                </>
              )}
            </div>
            )}

            <button
              onClick={() => fetchTaxPlan(selectedOwner, true)}
              disabled={loading}
              className="p-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 transition cursor-pointer"
              title="Refresh Tax Ledger"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin text-cyan-400' : ''}`} />
            </button>
          </div>
        </div>

        {/* Tax Guide Accordion Toggle */}
        <div className="mt-4 pt-3 border-t border-slate-800/80">
          <button
            type="button"
            onClick={() => setShowTaxRules(!showTaxRules)}
            className="flex items-center gap-1.5 text-xs text-indigo-400 hover:text-indigo-300 transition font-medium cursor-pointer"
          >
            <HelpCircle className="w-3.5 h-3.5" />
            <span>How does Indian capital gains tax & loss harvesting work?</span>
            {showTaxRules ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
          </button>

          {showTaxRules && (
            <div className="mt-3 p-4 rounded-xl bg-slate-950/70 border border-slate-800 text-xs text-slate-300 space-y-2.5 animate-in fade-in">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <div className="bg-slate-900/80 p-3 rounded-lg border border-slate-800/80">
                  <span className="font-bold text-emerald-400 block mb-1">
                    📊 Domestic Long-Term Capital Gains (Section 112A)
                  </span>
                  <p className="text-[11px] text-slate-400 leading-relaxed">
                    Applies strictly to <span className="text-white font-semibold">domestic listed shares, equity MFs & REITs</span> where STT is paid (held &gt; 12 months).
                    The first <span className="text-emerald-300 font-semibold">₹1,25,000</span> each financial year is <span className="text-emerald-300 font-semibold">100% tax-free</span>. Gains above ₹1.25L are taxed at <span className="text-white font-semibold">12.5%</span>.
                  </p>
                </div>
                <div className="bg-slate-900/80 p-3 rounded-lg border border-slate-800/80">
                  <span className="font-bold text-indigo-400 block mb-1">
                    🌐 International & Overseas Assets (Section 112)
                  </span>
                  <p className="text-[11px] text-slate-400 leading-relaxed">
                    US stocks (INDmoney/Alpaca), IFSC UCITS ETFs, and overseas securities are governed by <span className="text-white font-semibold">Section 112</span> (holding &gt; 24 months for LTCG).
                    Taxed at <span className="text-white font-semibold">12.5% flat from ₹0</span> — the ₹1.25L exemption does <span className="text-rose-400 font-semibold">NOT</span> apply.
                  </p>
                </div>
                <div className="bg-slate-900/80 p-3 rounded-lg border border-slate-800/80">
                  <span className="font-bold text-cyan-400 block mb-1">
                    ⚡ Short-Term Capital Gains (Section 111A / 112)
                  </span>
                  <p className="text-[11px] text-slate-400 leading-relaxed">
                    Domestic listed equity held &le; 12 months is taxed at <span className="text-white font-semibold">20.0%</span> under Sec 111A.
                    Losses (STCL) offset both STCG and LTCG (saving up to 20% tax), minimizing taxable non-exempt gains first.
                  </p>
                </div>
                <div className="bg-slate-900/80 p-3 rounded-lg border border-slate-800/80">
                  <span className="font-bold text-amber-400 block mb-1">
                    📉 Loss Set-Off & Harvesting
                  </span>
                  <p className="text-[11px] text-slate-400 leading-relaxed">
                    <span className="text-amber-300 font-semibold">Short-Term Losses (STCL)</span> can offset <span className="text-white">both STCG and LTCG</span> (saving up to 20% tax).
                    <span className="text-amber-300 font-semibold">Long-Term Losses (LTCL)</span> can only offset LTCG (saving 12.5% tax). Unabsorbed losses can be carried forward for 8 consecutive years.
                  </p>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Loading & Error States */}
      {loading && !taxData && (
        <div className="flex flex-col items-center justify-center p-16 space-y-3 bg-slate-900/40 rounded-2xl border border-slate-800">
          <RefreshCw className="w-8 h-8 text-cyan-400 animate-spin" />
          <p className="text-xs font-semibold text-slate-400">
            Analyzing multi-broker tradebooks, FIFO lots & tax harvesting opportunities...
          </p>
        </div>
      )}

      {error && (
        <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 flex items-center justify-between text-xs">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" />
            <span>{error}</span>
          </div>
          <button
            onClick={() => fetchTaxPlan(selectedOwner, true)}
            className="px-2.5 py-1 rounded bg-rose-500/20 hover:bg-rose-500/30 text-rose-200 font-semibold"
          >
            Retry
          </button>
        </div>
      )}

      {taxData && (
        <>
          {/* 4-Member Family Individual PAN Tax Profiles Matrix */}
          <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-4 sm:p-5 shadow-lg space-y-3">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1.5 pb-1 border-b border-slate-800/80">
              <div className="flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-emerald-400 shrink-0" />
                <h3 className="text-xs font-bold text-slate-200 uppercase tracking-wider">
                  Family Individual PAN Tax Profiles (Section 112A ₹1.25L Exemption)
                </h3>
              </div>
              <div className="text-[11px] text-slate-400">
                Click any member below to isolate their holdings, exemption headroom & harvesting opportunities
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5 pt-1">
              {individualOwners.map((memberName) => {
                const memberData = taxData?.owner_summaries?.[memberName] || {};
                const mSummary = memberData.realized_summary || {};
                const harvestOpps = memberData.total_harvest_opps || 0;
                const lossOpps = memberData.total_loss_opps || 0;
                const usedExemption = mSummary.ltcg_exemption_used || 0;
                const capExemption = mSummary.ltcg_exemption_cap || 125000;
                const remExemption = mSummary.ltcg_exemption_remaining ?? Math.max(0, capExemption - usedExemption);
                const isExhausted = remExemption <= 0;
                const pctUsed = Math.min(100, (usedExemption / capExemption) * 100);
                const isSelected = selectedOwner.toLowerCase() === memberName.toLowerCase();

                return (
                  <button
                    key={memberName}
                    type="button"
                    onClick={() => setSelectedOwner(memberName)}
                    className={`text-left p-4 rounded-xl border transition-all cursor-pointer relative flex flex-col justify-between ${
                      isSelected
                        ? 'bg-slate-900 border-indigo-500 shadow-md shadow-indigo-500/10 ring-2 ring-indigo-500/60'
                        : 'bg-slate-950/60 border-slate-800/90 hover:border-slate-700 hover:bg-slate-900/80'
                    }`}
                  >
                    {/* Header: Name + Badge */}
                    <div>
                      <div className="flex items-center justify-between gap-1 mb-2.5">
                        <div className="flex items-center gap-1.5">
                          <User className={`w-3.5 h-3.5 ${isSelected ? 'text-indigo-400' : 'text-slate-400'}`} />
                          <span className="font-bold text-sm text-slate-100">{memberName}</span>
                          {isSelected && (
                            <span className="text-[9px] bg-indigo-500/20 text-indigo-300 font-semibold px-1.5 py-0.5 rounded border border-indigo-500/30">
                              Active
                            </span>
                          )}
                        </div>
                        {isExhausted ? (
                          <span className="text-[10px] font-semibold bg-slate-800 text-slate-400 px-2 py-0.5 rounded-full border border-slate-700">
                            100% Used
                          </span>
                        ) : (
                          <span className="text-[10px] font-semibold bg-emerald-500/15 text-emerald-300 px-2 py-0.5 rounded-full border border-emerald-500/30 font-mono">
                            {formatCurrency(remExemption, isMasked)} Free
                          </span>
                        )}
                      </div>

                      {/* Exemption Progress Bar */}
                      <div className="space-y-1 mb-3">
                        <div className="flex justify-between text-[10px] text-slate-400">
                          <span>Sec 112A Cap (₹1.25L)</span>
                          <span className="font-mono">{pctUsed.toFixed(0)}% used</span>
                        </div>
                        <div className="h-1.5 w-full bg-slate-950 rounded-full overflow-hidden border border-slate-800">
                          <div
                            className={`h-full rounded-full transition-all duration-300 ${
                              isExhausted ? 'bg-slate-500' : 'bg-gradient-to-r from-emerald-500 to-teal-400'
                            }`}
                            style={{ width: `${pctUsed}%` }}
                          />
                        </div>
                      </div>

                      {/* Key Financial Metrics */}
                      <div className="grid grid-cols-2 gap-2 pt-2 border-t border-slate-800/80 text-[11px]">
                        <div>
                          <span className="text-[10px] text-slate-400 block">Realized LTCG</span>
                          <span className="font-mono font-semibold text-slate-200">
                            {formatCurrency(mSummary.realized_ltcg || 0, isMasked)}
                          </span>
                        </div>
                        <div>
                          <span className="text-[10px] text-slate-400 block">Tax Liability</span>
                          <span className={`font-mono font-semibold ${(mSummary.total_tax_payable || 0) > 0 ? 'text-rose-400' : 'text-emerald-400'}`}>
                            {formatCurrency(mSummary.total_tax_payable || 0, isMasked)}
                          </span>
                        </div>
                      </div>
                    </div>

                    {/* Opportunities Footnote */}
                    <div className="mt-3 pt-2 border-t border-slate-800/60 flex items-center justify-between text-[10px]">
                      <span className="text-emerald-400 font-medium flex items-center gap-1">
                        <Sparkles className="w-3 h-3" />
                        <span>{harvestOpps} harvest lots</span>
                      </span>
                      <span className="text-slate-400">
                        {lossOpps > 0 ? `${lossOpps} loss lots` : 'No losses'}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Top 4 KPI Metrics Grid */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {/* Realized LTCG Card */}
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 shadow-lg space-y-2">
              <div className="flex items-center justify-between text-slate-400 text-xs">
                <span className="font-semibold uppercase tracking-wider flex items-center gap-1.5">
                  <TrendingUp className="w-3.5 h-3.5 text-emerald-400" /> Realized LTCG
                </span>
                <span className="text-[10px] bg-emerald-500/15 text-emerald-300 px-1.5 py-0.2 rounded font-mono">
                  12.5%
                </span>
              </div>
              <div className="text-xl font-bold font-mono text-slate-100">
                {formatCurrency(summary.realized_ltcg, isMasked)}
              </div>
              <div className="text-[11px] text-slate-400 space-y-0.5 pt-1 border-t border-slate-800/80">
                <div className="flex justify-between">
                  <span>Sec 112A Domestic:</span>
                  <span className="font-mono text-slate-200">{formatCurrency(summary.domestic_sec_112a_ltcg, isMasked)}</span>
                </div>
                <div className="flex justify-between">
                  <span>Sec 112 International:</span>
                  <span className="font-mono text-slate-200">{formatCurrency(summary.other_sec_112_ltcg, isMasked)}</span>
                </div>
                <div className="flex justify-between">
                  <span>Taxable LTCG (after ₹1.25L):</span>
                  <span className="font-mono text-slate-200">{formatCurrency(summary.taxable_ltcg, isMasked)}</span>
                </div>
                <div className="flex justify-between font-semibold text-emerald-400">
                  <span>LTCG Tax Payable:</span>
                  <span className="font-mono">{formatCurrency(summary.ltcg_tax_payable, isMasked)}</span>
                </div>
              </div>
            </div>

            {/* Realized STCG Card */}
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 shadow-lg space-y-2">
              <div className="flex items-center justify-between text-slate-400 text-xs">
                <span className="font-semibold uppercase tracking-wider flex items-center gap-1.5">
                  <TrendingUp className="w-3.5 h-3.5 text-cyan-400" /> Realized STCG
                </span>
                <span className="text-[10px] bg-cyan-500/15 text-cyan-300 px-1.5 py-0.2 rounded font-mono">
                  20.0%
                </span>
              </div>
              <div className="text-xl font-bold font-mono text-slate-100">
                {formatCurrency(summary.realized_stcg, isMasked)}
              </div>
              <div className="text-[11px] text-slate-400 space-y-0.5 pt-1 border-t border-slate-800/80">
                <div className="flex justify-between">
                  <span>STCL Offset:</span>
                  <span className="font-mono text-rose-400">-{formatCurrency(summary.realized_stcl, isMasked)}</span>
                </div>
                <div className="flex justify-between">
                  <span>Net Taxable STCG:</span>
                  <span className="font-mono text-slate-200">{formatCurrency(summary.net_realized_stcg, isMasked)}</span>
                </div>
                <div className="flex justify-between font-semibold text-cyan-400">
                  <span>STCG Tax Payable:</span>
                  <span className="font-mono">{formatCurrency(summary.stcg_tax_payable, isMasked)}</span>
                </div>
              </div>
            </div>

            {/* Total Tax Liability Card */}
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 shadow-lg space-y-2">
              <div className="flex items-center justify-between text-slate-400 text-xs">
                <span className="font-semibold uppercase tracking-wider flex items-center gap-1.5">
                  <Coins className="w-3.5 h-3.5 text-indigo-400" /> Total Tax Liability
                </span>
                <span className="text-[10px] bg-indigo-500/15 text-indigo-300 px-1.5 py-0.2 rounded font-mono">
                  FY 26–27
                </span>
              </div>
              <div className="text-xl font-bold font-mono text-indigo-300">
                {formatCurrency(summary.total_tax_payable, isMasked)}
              </div>
              <div className="text-[11px] text-slate-400 space-y-0.5 pt-1 border-t border-slate-800/80">
                <div className="flex justify-between">
                  <span>STCG Tax (@20%):</span>
                  <span className="font-mono text-slate-200">{formatCurrency(summary.stcg_tax_payable, isMasked)}</span>
                </div>
                <div className="flex justify-between">
                  <span>LTCG Tax (@12.5%):</span>
                  <span className="font-mono text-slate-200">{formatCurrency(summary.ltcg_tax_payable, isMasked)}</span>
                </div>
                <div className="flex justify-between text-amber-400 font-semibold">
                  <span>Unabsorbed Losses:</span>
                  <span className="font-mono">{formatCurrency(summary.carry_forward_loss, isMasked)}</span>
                </div>
              </div>
            </div>

            {/* FY Countdown Card */}
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 shadow-lg space-y-2">
              <div className="flex items-center justify-between text-slate-400 text-xs">
                <span className="font-semibold uppercase tracking-wider flex items-center gap-1.5">
                  <Clock className="w-3.5 h-3.5 text-amber-400" /> FY Year-End Target
                </span>
                <span className="text-[10px] bg-amber-500/15 text-amber-300 px-1.5 py-0.2 rounded font-mono">
                  31 Mar 2027
                </span>
              </div>
              <div className="text-xl font-bold font-mono text-amber-300 flex items-baseline gap-1.5">
                <span>{taxData.days_until_fy_end}</span>
                <span className="text-xs text-slate-400 font-sans font-normal">days left</span>
              </div>
              <div className="text-[11px] text-slate-400 space-y-0.5 pt-1 border-t border-slate-800/80">
                <div className="flex justify-between">
                  <span>Harvesting Window:</span>
                  <span className="font-semibold text-emerald-400">Open & Active</span>
                </div>
                <div className="flex justify-between">
                  <span>Total Open Lots:</span>
                  <span className="font-mono text-slate-200">{taxData.total_open_lots || 0} lots</span>
                </div>
                <div className="flex justify-between">
                  <span>Realized Trades:</span>
                  <span className="font-mono text-slate-200">{taxData.total_realized_trades || 0} txns</span>
                </div>
              </div>
            </div>
          </div>

          {/* Section 1: ₹1.25 Lakh Tax-Free LTCG Exemption Progress Bar */}
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-sm font-bold text-slate-100 flex items-center gap-1.5">
                    <Sparkles className="w-4 h-4 text-amber-400" />
                    <span>
                      {selectedOwner === 'ALL'
                        ? 'Family Consolidated Section 112A Overview'
                        : `${selectedOwner}'s Annual ₹1.25 Lakh Tax-Free LTCG Exemption (Section 112A)`}
                    </span>
                  </h3>
                  <span className="text-[10px] bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 px-2 py-0.5 rounded-full font-semibold">
                    {exemptionPct.toFixed(1)}% Used
                  </span>
                </div>
                <p className="text-xs text-slate-400 mt-0.5">
                  {selectedOwner === 'ALL' ? (
                    <>
                      Notice: Under Indian tax law, Section 112A ₹1.25L exemption applies <strong className="text-white">strictly per individual PAN</strong> (up to ₹5,00,000 potential across 4 members). Select an individual profile above to harvest their specific allowance.
                    </>
                  ) : (
                    <>
                      Harvest up to <span className="text-emerald-400 font-semibold font-mono">{formatCurrency(ltcgExemptionRem, isMasked)}</span> in {selectedOwner}'s long-term gains before March 31 with zero tax liability.
                    </>
                  )}
                </p>
              </div>

              <div className="text-right">
                <span className="text-[10px] text-slate-400 uppercase block">Remaining Tax-Free Headroom</span>
                <span className="text-base font-bold font-mono text-emerald-400">
                  {formatCurrency(ltcgExemptionRem, isMasked)}
                </span>
              </div>
            </div>

            {/* Visual Progress Bar */}
            <div className="space-y-1.5">
              <div className="h-3 w-full bg-slate-950 rounded-full overflow-hidden border border-slate-800 p-0.5">
                <div
                  className="h-full bg-gradient-to-r from-emerald-500 to-teal-400 rounded-full transition-all duration-500"
                  style={{ width: `${Math.min(100, exemptionPct)}%` }}
                />
              </div>
              <div className="flex justify-between text-[11px] text-slate-400 font-mono">
                <span>Used: {formatCurrency(ltcgExemptionUsed, isMasked)}</span>
                <span>
                  {selectedOwner === 'ALL' ? 'Single-PAN Benchmark Cap: ' : 'Individual PAN Cap: '}
                  {formatCurrency(ltcgExemptionCap, isMasked)}
                </span>
              </div>
            </div>
          </div>

          {/* Sub-Tabs Selector */}
          <div className="flex items-center gap-2 border-b border-slate-800 pb-2 overflow-x-auto scrollbar-none">
            <button
              onClick={() => setActiveTab('LTCG_HARVEST')}
              className={`px-3.5 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 cursor-pointer ${
                activeTab === 'LTCG_HARVEST'
                  ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/40 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900 border border-transparent'
              }`}
            >
              <Sparkles className="w-3.5 h-3.5 text-emerald-400" />
              <span>Tax-Free LTCG Harvesting</span>
              <span className="text-[10px] px-1.5 py-0.2 rounded-full font-mono bg-emerald-500/20 text-emerald-300">
                {taxData.ltcg_harvest_opportunities?.length || 0}
              </span>
            </button>

            <button
              onClick={() => setActiveTab('LOSS_HARVEST')}
              className={`px-3.5 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 cursor-pointer ${
                activeTab === 'LOSS_HARVEST'
                  ? 'bg-rose-500/15 text-rose-300 border border-rose-500/40 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900 border border-transparent'
              }`}
            >
              <TrendingDown className="w-3.5 h-3.5 text-rose-400" />
              <span>Tax-Loss Harvesting Opportunities</span>
              <span className="text-[10px] px-1.5 py-0.2 rounded-full font-mono bg-rose-500/20 text-rose-300">
                {taxData.loss_harvest_opportunities?.length || 0}
              </span>
            </button>

            <button
              onClick={() => setActiveTab('AGING_WATCHLIST')}
              className={`px-3.5 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 cursor-pointer ${
                activeTab === 'AGING_WATCHLIST'
                  ? 'bg-amber-500/15 text-amber-300 border border-amber-500/40 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900 border border-transparent'
              }`}
            >
              <Clock className="w-3.5 h-3.5 text-amber-400" />
              <span>365-Day Aging Watchlist</span>
              <span className="text-[10px] px-1.5 py-0.2 rounded-full font-mono bg-amber-500/20 text-amber-300">
                {taxData.aging_watchlist?.length || 0}
              </span>
            </button>

            <button
              onClick={() => setActiveTab('REALIZED_LEDGER')}
              className={`px-3.5 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 cursor-pointer ${
                activeTab === 'REALIZED_LEDGER'
                  ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/40 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900 border border-transparent'
              }`}
            >
              <Receipt className="w-3.5 h-3.5 text-cyan-400" />
              <span>FY 26–27 Realized Ledger</span>
              <span className="text-[10px] px-1.5 py-0.2 rounded-full font-mono bg-cyan-500/20 text-cyan-300">
                {taxData.realized_trades?.length || 0}
              </span>
            </button>
          </div>

          {/* Sub-Tab 1: LTCG Gain Harvesting Opportunities Table */}
          {activeTab === 'LTCG_HARVEST' && (
            <div className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden shadow-xl">
              <div className="p-4 border-b border-slate-800 flex items-center justify-between">
                <div>
                  <h4 className="text-sm font-bold text-slate-100 flex items-center gap-2 flex-wrap">
                    <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                    <span>Eligible Domestic Section 112A Lots for ₹0 Tax Step-Up Harvesting</span>
                    {selectedOwner !== 'ALL' && (
                      <span className="text-[11px] font-semibold bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 px-2 py-0.5 rounded-full font-mono">
                        {selectedOwner}'s PAN
                      </span>
                    )}
                  </h4>
                  <p className="text-xs text-slate-400 mt-0.5">
                    Selling and re-entering these domestic holdings locks in higher cost basis using your tax-free ₹1.25L Section 112A exemption. (International assets excluded).
                  </p>
                </div>
              </div>

              {taxData.ltcg_harvest_opportunities?.length === 0 ? (
                <div className="p-12 text-center text-slate-400 text-xs">
                  No eligible long-term winning lots found or exemption already fully utilized for this selection.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-950 text-slate-400 uppercase font-mono text-[10px] border-b border-slate-800">
                      <tr>
                        <th className="p-3.5">Asset / Symbol</th>
                        <th className="p-3.5">Owner</th>
                        <th className="p-3.5">Buy Date</th>
                        <th className="p-3.5 text-right">Holding Days</th>
                        <th className="p-3.5 text-right">Quantity</th>
                        <th className="p-3.5 text-right">Buy Price</th>
                        <th className="p-3.5 text-right">CMP</th>
                        <th className="p-3.5 text-right">Unrealized Gain</th>
                        <th className="p-3.5 text-right text-emerald-400">Harvestable Free</th>
                        <th className="p-3.5 text-right text-emerald-400">Tax Saved</th>
                        <th className="p-3.5 text-center">Suggested Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800 font-sans">
                      {taxData.ltcg_harvest_opportunities.map((lot, idx) => (
                        <tr key={idx} className="hover:bg-slate-800/40 transition">
                          <td className="p-3.5 font-semibold text-slate-200">
                            <div>{maskHoldingName(lot.name || lot.symbol, isMasked)}</div>
                            <div className="text-[10px] text-slate-500 font-mono">{lot.source} • {lot.symbol}</div>
                          </td>
                          <td className="p-3.5 text-slate-300 font-medium">{lot.owner}</td>
                          <td className="p-3.5 text-slate-400 font-mono text-[11px]">{lot.buy_date}</td>
                          <td className="p-3.5 text-right font-mono text-slate-300">
                            <span className="bg-emerald-500/15 text-emerald-300 px-1.5 py-0.5 rounded text-[10px] font-bold">
                              {lot.days_held}d
                            </span>
                          </td>
                          <td className="p-3.5 text-right font-mono text-slate-200">{lot.units}</td>
                          <td className="p-3.5 text-right font-mono text-slate-400">{formatCurrency(lot.buy_nav, isMasked)}</td>
                          <td className="p-3.5 text-right font-mono text-slate-200">{formatCurrency(lot.current_price, isMasked)}</td>
                          <td className="p-3.5 text-right font-mono font-bold text-emerald-400">
                            +{formatCurrency(lot.unrealized_pnl, isMasked)}
                          </td>
                          <td className="p-3.5 text-right font-mono font-bold text-emerald-300 bg-emerald-500/5">
                            {formatCurrency(lot.harvestable_gain, isMasked)}
                          </td>
                          <td className="p-3.5 text-right font-mono font-bold text-emerald-400 bg-emerald-500/5">
                            +{formatCurrency(lot.tax_saved_this_year, isMasked)}
                          </td>
                          <td className="p-3.5 text-center">
                            <span className="text-[10px] font-medium px-2 py-1 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                              Sell {lot.suggested_units_to_sell} & Re-buy
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {/* Sub-Tab 2: Tax-Loss Harvesting Opportunities Table */}
          {activeTab === 'LOSS_HARVEST' && (
            <div className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden shadow-xl space-y-4">
              <div className="p-4 border-b border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <h4 className="text-sm font-bold text-slate-100 flex items-center gap-2 flex-wrap">
                    <TrendingDown className="w-4 h-4 text-rose-400" />
                    <span>Tax-Loss Harvesting Opportunities (Offset Realized Gains)</span>
                    {selectedOwner !== 'ALL' && (
                      <span className="text-[11px] font-semibold bg-rose-500/15 text-rose-300 border border-rose-500/30 px-2 py-0.5 rounded-full font-mono">
                        {selectedOwner}'s PAN
                      </span>
                    )}
                  </h4>
                  <p className="text-xs text-slate-400 mt-0.5">
                    Book losses before March 31 to directly offset your taxable capital gains and reduce your tax cheque.
                  </p>
                </div>

                {/* Filter Pills */}
                <div className="bg-slate-950 p-1 rounded-xl border border-slate-800 flex items-center gap-1 self-start sm:self-auto">
                  <button
                    onClick={() => setLossFilter('ALL')}
                    className={`px-2.5 py-1 rounded-lg text-xs font-semibold cursor-pointer transition ${
                      lossFilter === 'ALL' ? 'bg-indigo-600 text-white' : 'text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    All ({taxData.loss_harvest_opportunities?.length || 0})
                  </button>
                  <button
                    onClick={() => setLossFilter('STCL')}
                    className={`px-2.5 py-1 rounded-lg text-xs font-semibold cursor-pointer transition ${
                      lossFilter === 'STCL' ? 'bg-cyan-600 text-white' : 'text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    Short-Term (Offsets 20%)
                  </button>
                  <button
                    onClick={() => setLossFilter('LTCL')}
                    className={`px-2.5 py-1 rounded-lg text-xs font-semibold cursor-pointer transition ${
                      lossFilter === 'LTCL' ? 'bg-emerald-600 text-white' : 'text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    Long-Term (Offsets 12.5%)
                  </button>
                </div>
              </div>

              {filteredLossLots.length === 0 ? (
                <div className="p-12 text-center text-slate-400 text-xs">
                  No open loss positions found matching the selected filter.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-950 text-slate-400 uppercase font-mono text-[10px] border-b border-slate-800">
                      <tr>
                        <th className="p-3.5">Asset / Symbol</th>
                        <th className="p-3.5">Owner</th>
                        <th className="p-3.5">Buy Date</th>
                        <th className="p-3.5 text-right">Holding Days</th>
                        <th className="p-3.5 text-right">Quantity</th>
                        <th className="p-3.5 text-right">Invested Value</th>
                        <th className="p-3.5 text-right">Current Value</th>
                        <th className="p-3.5 text-right text-rose-400">Loss to Book</th>
                        <th className="p-3.5 text-right text-cyan-400">Tax Rate Saved</th>
                        <th className="p-3.5 text-right text-emerald-400">Estimated Tax Saved</th>
                        <th className="p-3.5">Re-entry Guidance</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800 font-sans">
                      {filteredLossLots.map((lot, idx) => (
                        <tr key={idx} className="hover:bg-slate-800/40 transition">
                          <td className="p-3.5 font-semibold text-slate-200">
                            <div>{maskHoldingName(lot.name || lot.symbol, isMasked)}</div>
                            <div className="text-[10px] text-slate-500 font-mono">{lot.source} • {lot.symbol}</div>
                          </td>
                          <td className="p-3.5 text-slate-300 font-medium">{lot.owner}</td>
                          <td className="p-3.5 text-slate-400 font-mono text-[11px]">{lot.buy_date}</td>
                          <td className="p-3.5 text-right font-mono text-slate-300">
                            <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                              lot.is_long_term ? 'bg-emerald-500/15 text-emerald-300' : 'bg-cyan-500/15 text-cyan-300'
                            }`}>
                              {lot.days_held}d ({lot.is_long_term ? 'LT' : 'ST'})
                            </span>
                          </td>
                          <td className="p-3.5 text-right font-mono text-slate-200">{lot.units}</td>
                          <td className="p-3.5 text-right font-mono text-slate-400">{formatCurrency(lot.invested_value, isMasked)}</td>
                          <td className="p-3.5 text-right font-mono text-slate-200">{formatCurrency(lot.current_value, isMasked)}</td>
                          <td className="p-3.5 text-right font-mono font-bold text-rose-400 bg-rose-500/5">
                            -{formatCurrency(lot.loss_to_book, isMasked)}
                          </td>
                          <td className="p-3.5 text-right font-mono font-bold text-cyan-300">
                            {lot.tax_rate_saved}%
                          </td>
                          <td className="p-3.5 text-right font-mono font-bold text-emerald-400 bg-emerald-500/5">
                            +{formatCurrency(lot.potential_tax_saved, isMasked)}
                          </td>
                          <td className="p-3.5 text-[11px] text-slate-400 max-w-xs">
                            {lot.reentry_recommendation}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {/* Sub-Tab 3: 365-Day Aging Watchlist Table */}
          {activeTab === 'AGING_WATCHLIST' && (
            <div className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden shadow-xl space-y-4">
              <div className="p-4 border-b border-slate-800 flex items-center justify-between">
                <div>
                  <h4 className="text-sm font-bold text-slate-100 flex items-center gap-2 flex-wrap">
                    <Clock className="w-4 h-4 text-amber-400" />
                    <span>365-Day Aging Watchlist (STCG &rarr; LTCG Threshold Transition)</span>
                    {selectedOwner !== 'ALL' && (
                      <span className="text-[11px] font-semibold bg-amber-500/15 text-amber-300 border border-amber-500/30 px-2 py-0.5 rounded-full font-mono">
                        {selectedOwner}'s PAN
                      </span>
                    )}
                  </h4>
                  <p className="text-xs text-slate-400 mt-0.5">
                    Positions approaching their 1-year mark. <span className="text-amber-300 font-semibold">Do not sell prematurely</span> — holding until Day 366 cuts the tax rate from 20% down to 12.5% (or 0% under exemption)!
                  </p>
                </div>
              </div>

              {taxData.aging_watchlist?.length === 0 ? (
                <div className="p-12 text-center text-slate-400 text-xs">
                  No winning lots currently between 300 and 365 days. All lots are either well under 300 days or already long-term!
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-950 text-slate-400 uppercase font-mono text-[10px] border-b border-slate-800">
                      <tr>
                        <th className="p-3.5">Asset / Symbol</th>
                        <th className="p-3.5">Owner</th>
                        <th className="p-3.5">Buy Date</th>
                        <th className="p-3.5 text-right">Days Held</th>
                        <th className="p-3.5 text-center text-amber-400">Countdown</th>
                        <th className="p-3.5 text-right">Unrealized Gain</th>
                        <th className="p-3.5 text-right text-rose-400">Tax if Sold Today (20%)</th>
                        <th className="p-3.5 text-right text-emerald-400">Tax if Held (12.5%)</th>
                        <th className="p-3.5 text-right text-emerald-400">Tax Saved by Waiting</th>
                        <th className="p-3.5">Strategy Recommendation</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800 font-sans">
                      {taxData.aging_watchlist.map((lot, idx) => (
                        <tr key={idx} className="hover:bg-slate-800/40 transition">
                          <td className="p-3.5 font-semibold text-slate-200">
                            <div>{maskHoldingName(lot.name || lot.symbol, isMasked)}</div>
                            <div className="text-[10px] text-slate-500 font-mono">{lot.source} • {lot.symbol}</div>
                          </td>
                          <td className="p-3.5 text-slate-300 font-medium">{lot.owner}</td>
                          <td className="p-3.5 text-slate-400 font-mono text-[11px]">{lot.buy_date}</td>
                          <td className="p-3.5 text-right font-mono text-slate-300">{lot.days_held}d</td>
                          <td className="p-3.5 text-center">
                            <span className="bg-amber-500/20 text-amber-300 border border-amber-500/40 px-2 py-0.5 rounded-full font-bold font-mono text-[10px]">
                              {lot.days_to_ltcg} days left
                            </span>
                          </td>
                          <td className="p-3.5 text-right font-mono font-bold text-slate-200">
                            +{formatCurrency(lot.unrealized_pnl, isMasked)}
                          </td>
                          <td className="p-3.5 text-right font-mono text-rose-400 bg-rose-500/5">
                            {formatCurrency(lot.stcg_tax_today, isMasked)}
                          </td>
                          <td className="p-3.5 text-right font-mono text-emerald-400 bg-emerald-500/5">
                            {formatCurrency(lot.projected_ltcg_tax, isMasked)}
                          </td>
                          <td className="p-3.5 text-right font-mono font-bold text-emerald-300 bg-emerald-500/10">
                            +{formatCurrency(lot.tax_saved_by_waiting, isMasked)}
                          </td>
                          <td className="p-3.5 text-[11px] text-slate-300 max-w-xs font-sans">
                            {lot.alert_message}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {/* Sub-Tab 4: FY 2026-27 Realized Closed Trades Ledger */}
          {activeTab === 'REALIZED_LEDGER' && (
            <div className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden shadow-xl space-y-4">
              <div className="p-4 border-b border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <h4 className="text-sm font-bold text-slate-100 flex items-center gap-2 flex-wrap">
                    <Receipt className="w-4 h-4 text-cyan-400" />
                    <span>Trades Closed in FY 2026–27 (April 1, 2026 to Present)</span>
                    {selectedOwner !== 'ALL' && (
                      <span className="text-[11px] font-semibold bg-cyan-500/15 text-cyan-300 border border-cyan-500/30 px-2 py-0.5 rounded-full font-mono">
                        {selectedOwner}'s PAN
                      </span>
                    )}
                  </h4>
                  <p className="text-xs text-slate-400 mt-0.5">
                    Official ledger of all sales and redemptions reconciled across Zerodha, Dhan, and Mutual Funds.
                  </p>
                </div>

                {/* View Mode Toggle: Consolidated vs Chronological */}
                <div className="bg-slate-950 p-1 rounded-xl border border-slate-800 flex items-center gap-1 self-start sm:self-auto">
                  <button
                    onClick={() => setLedgerViewMode('CONSOLIDATED')}
                    className={`px-3 py-1 rounded-lg text-xs font-semibold cursor-pointer transition flex items-center gap-1.5 ${
                      ledgerViewMode === 'CONSOLIDATED'
                        ? 'bg-cyan-600 text-white shadow-sm'
                        : 'text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    <Layers className="w-3.5 h-3.5" />
                    <span>Consolidated by Security ({consolidatedRealized.length})</span>
                  </button>
                  <button
                    onClick={() => setLedgerViewMode('CHRONOLOGICAL')}
                    className={`px-3 py-1 rounded-lg text-xs font-semibold cursor-pointer transition flex items-center gap-1.5 ${
                      ledgerViewMode === 'CHRONOLOGICAL'
                        ? 'bg-cyan-600 text-white shadow-sm'
                        : 'text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    <Clock className="w-3.5 h-3.5" />
                    <span>Individual Trades ({taxData.realized_trades?.length || 0})</span>
                  </button>
                </div>
              </div>

              {taxData.realized_trades?.length === 0 ? (
                <div className="p-12 text-center text-slate-400 text-xs">
                  No sell or redemption transactions recorded in FY 2026–27 for the selected owner.
                </div>
              ) : ledgerViewMode === 'CONSOLIDATED' ? (
                /* CONSOLIDATED BY SECURITY VIEW */
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-950 text-slate-400 uppercase font-mono text-[10px] border-b border-slate-800">
                      <tr>
                        <th className="p-3.5">Asset / Security</th>
                        <th className="p-3.5">Owner & Source</th>
                        <th className="p-3.5 text-right">Total Units</th>
                        <th className="p-3.5 text-right">Total Sale Value</th>
                        <th className="p-3.5 text-right">Short-Term (STCG / STCL)</th>
                        <th className="p-3.5 text-right">Long-Term (LTCG / LTCL)</th>
                        <th className="p-3.5 text-right">Net Realized P&L</th>
                        <th className="p-3.5 text-center">Breakdown</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800 font-sans">
                      {consolidatedRealized.map((sec) => {
                        const isExpanded = expandedSecurities.has(sec.key);
                        const isGain = sec.net_pnl >= 0;
                        const ownerStr = Array.from(sec.owners).join(', ') || 'Portfolio';
                        const sourceStr = Array.from(sec.sources).join(', ') || 'Direct';

                        return (
                          <React.Fragment key={sec.key}>
                            <tr
                              onClick={() => toggleSecurityExpanded(sec.key)}
                              className={`hover:bg-slate-800/40 transition cursor-pointer ${
                                isExpanded ? 'bg-cyan-500/5' : ''
                              }`}
                            >
                              <td className="p-3.5 font-semibold text-slate-200">
                                <div className="flex items-center gap-2">
                                  <span>{maskHoldingName(sec.name, isMasked)}</span>
                                  <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-800 text-cyan-400 border border-slate-700">
                                    {sec.trades.length} {sec.trades.length === 1 ? 'trade' : 'trades'}
                                  </span>
                                </div>
                                <div className="text-[10px] text-slate-400 font-mono mt-0.5">
                                  {sec.symbol} • <span className="text-slate-500">{sec.tax_section}</span>
                                </div>
                              </td>

                              <td className="p-3.5 text-slate-300 font-medium">
                                <div>{ownerStr}</div>
                                <div className="text-[10px] text-slate-500 font-mono">{sourceStr}</div>
                              </td>

                              <td className="p-3.5 text-right font-mono text-slate-200">
                                {Number(sec.total_units.toFixed(4)).toLocaleString('en-IN')}
                              </td>

                              <td className="p-3.5 text-right font-mono text-slate-300 font-semibold">
                                {formatCurrency(sec.total_sale_amount, isMasked)}
                              </td>

                              {/* Short-Term Gains & Losses */}
                              <td className="p-3.5 text-right font-mono text-[11px]">
                                {sec.stcg === 0 && sec.stcl === 0 ? (
                                  <span className="text-slate-500">—</span>
                                ) : (
                                  <div className="flex flex-col items-end gap-0.5">
                                    {sec.stcg > 0 && (
                                      <span className="text-cyan-400 font-semibold">
                                        +{formatCurrency(sec.stcg, isMasked)} <span className="text-[9px] text-cyan-500 font-bold">STCG</span>
                                      </span>
                                    )}
                                    {sec.stcl > 0 && (
                                      <span className="text-rose-400 font-semibold">
                                        -{formatCurrency(sec.stcl, isMasked)} <span className="text-[9px] text-rose-500 font-bold">STCL</span>
                                      </span>
                                    )}
                                  </div>
                                )}
                              </td>

                              {/* Long-Term Gains & Losses */}
                              <td className="p-3.5 text-right font-mono text-[11px]">
                                {sec.ltcg === 0 && sec.ltcl === 0 ? (
                                  <span className="text-slate-500">—</span>
                                ) : (
                                  <div className="flex flex-col items-end gap-0.5">
                                    {sec.ltcg > 0 && (
                                      <span className="text-emerald-400 font-semibold">
                                        +{formatCurrency(sec.ltcg, isMasked)} <span className="text-[9px] text-emerald-500 font-bold">LTCG</span>
                                      </span>
                                    )}
                                    {sec.ltcl > 0 && (
                                      <span className="text-rose-400 font-semibold">
                                        -{formatCurrency(sec.ltcl, isMasked)} <span className="text-[9px] text-rose-500 font-bold">LTCL</span>
                                      </span>
                                    )}
                                  </div>
                                )}
                              </td>

                              {/* Net Realized P&L */}
                              <td className={`p-3.5 text-right font-mono font-bold text-sm ${isGain ? 'text-emerald-400' : 'text-rose-400'}`}>
                                {isGain ? '+' : ''}{formatCurrency(sec.net_pnl, isMasked)}
                              </td>

                              {/* Details Action Button */}
                              <td className="p-3.5 text-center">
                                <button
                                  type="button"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    toggleSecurityExpanded(sec.key);
                                  }}
                                  className={`px-2.5 py-1 rounded text-[11px] font-semibold inline-flex items-center gap-1 cursor-pointer transition ${
                                    isExpanded
                                      ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
                                      : 'bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700'
                                  }`}
                                >
                                  <span>{isExpanded ? 'Hide' : 'Details'}</span>
                                  {isExpanded ? (
                                    <ChevronUp className="w-3.5 h-3.5 text-cyan-300" />
                                  ) : (
                                    <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
                                  )}
                                </button>
                              </td>
                            </tr>

                            {/* EXPANDED DETAILS ACCORDION: Individual Constituent Trades */}
                            {isExpanded && (
                              <tr className="bg-slate-950/70 border-t border-b border-cyan-500/20">
                                <td colSpan={8} className="p-4 pl-8">
                                  <div className="bg-slate-900/90 rounded-xl border border-slate-800 overflow-hidden shadow-inner">
                                    <div className="px-4 py-2.5 bg-slate-800/60 border-b border-slate-800 flex items-center justify-between text-xs">
                                      <span className="font-bold text-slate-300 flex items-center gap-2">
                                        <Receipt className="w-3.5 h-3.5 text-cyan-400" />
                                        <span>Individual Execution Entries for {sec.name}</span>
                                      </span>
                                      <span className="text-[11px] text-slate-400 font-mono">
                                        {sec.trades.length} {sec.trades.length === 1 ? 'transaction' : 'transactions'}
                                      </span>
                                    </div>
                                    <table className="w-full text-left text-xs">
                                      <thead className="bg-slate-950/80 text-slate-400 uppercase font-mono text-[10px] border-b border-slate-800">
                                        <tr>
                                          <th className="p-2.5 pl-4">Date</th>
                                          <th className="p-2.5">Owner</th>
                                          <th className="p-2.5">Source / Broker</th>
                                          <th className="p-2.5 text-right">Units</th>
                                          <th className="p-2.5 text-right">Sale Amount</th>
                                          <th className="p-2.5 text-right">Holding Days</th>
                                          <th className="p-2.5 text-center">Gain Type</th>
                                          <th className="p-2.5 text-right">Realized P&L</th>
                                          <th className="p-2.5 text-right">Tax Rate</th>
                                          <th className="p-2.5 text-right pr-4">Tax Payable</th>
                                        </tr>
                                      </thead>
                                      <tbody className="divide-y divide-slate-800/80 font-sans">
                                        {sec.trades.map((t, tIdx) => {
                                          const tGain = t.pnl >= 0;
                                          return (
                                            <tr key={tIdx} className="hover:bg-slate-800/30 transition">
                                              <td className="p-2.5 pl-4 text-slate-300 font-mono text-[11px]">{t.date}</td>
                                              <td className="p-2.5 text-slate-300">{t.owner}</td>
                                              <td className="p-2.5 text-slate-400 font-mono text-[11px]">{t.source}</td>
                                              <td className="p-2.5 text-right font-mono text-slate-200">{t.units}</td>
                                              <td className="p-2.5 text-right font-mono text-slate-300">{formatCurrency(t.sale_amount, isMasked)}</td>
                                              <td className="p-2.5 text-right font-mono text-slate-400">{t.holding_days}d</td>
                                              <td className="p-2.5 text-center">
                                                <span className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold ${
                                                  t.gain_type === 'LTCG'
                                                    ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                                                    : t.gain_type === 'STCG'
                                                    ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'
                                                    : 'bg-rose-500/15 text-rose-300 border border-rose-500/30'
                                                }`}>
                                                  {t.gain_type}
                                                </span>
                                              </td>
                                              <td className={`p-2.5 text-right font-mono font-bold ${tGain ? 'text-emerald-400' : 'text-rose-400'}`}>
                                                {tGain ? '+' : ''}{formatCurrency(t.pnl, isMasked)}
                                              </td>
                                              <td className="p-2.5 text-right font-mono text-slate-400">{t.tax_rate}%</td>
                                              <td className="p-2.5 text-right pr-4 font-mono text-slate-200 font-semibold">
                                                {formatCurrency(t.tax_payable, isMasked)}
                                              </td>
                                            </tr>
                                          );
                                        })}
                                      </tbody>
                                    </table>
                                  </div>
                                </td>
                              </tr>
                            )}
                          </React.Fragment>
                        );
                      })}
                    </tbody>
                    <tfoot className="bg-slate-800/40 font-bold border-t-2 border-slate-700/80 text-slate-200 text-xs">
                      <tr>
                        <td className="p-3.5">
                          <div className="flex items-center gap-2">
                            <span className="text-cyan-400 font-bold uppercase tracking-wider text-[11px]">Total Consolidated</span>
                            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-cyan-500/15 text-cyan-400 border border-cyan-500/30">
                              {realizedTotals.totalSecurities} Securities • {realizedTotals.totalTrades} Trades
                            </span>
                          </div>
                        </td>
                        <td className="p-3.5 text-slate-300 text-[11px] font-mono">
                          {selectedOwner === 'ALL' ? 'All Family' : `${selectedOwner} (Selected)`}
                        </td>
                        <td className="p-3.5 text-right font-mono text-slate-200">
                          {Number(realizedTotals.totalUnits.toFixed(2)).toLocaleString('en-IN')}
                        </td>
                        <td className="p-3.5 text-right font-mono text-slate-200 font-semibold text-sm">
                          {formatCurrency(realizedTotals.totalSaleAmount, isMasked)}
                        </td>
                        <td className="p-3.5 text-right font-mono text-[11px]">
                          {realizedTotals.totalStcg === 0 && realizedTotals.totalStcl === 0 ? (
                            <span className="text-slate-400">—</span>
                          ) : (
                            <div className="flex flex-col items-end gap-0.5">
                              {realizedTotals.totalStcg > 0 && (
                                <span className="text-cyan-400 font-semibold">
                                  +{formatCurrency(realizedTotals.totalStcg, isMasked)} <span className="text-[9px] text-cyan-500 font-bold">STCG</span>
                                </span>
                              )}
                              {realizedTotals.totalStcl > 0 && (
                                <span className="text-rose-400 font-semibold">
                                  -{formatCurrency(realizedTotals.totalStcl, isMasked)} <span className="text-[9px] text-rose-500 font-bold">STCL</span>
                                </span>
                              )}
                            </div>
                          )}
                        </td>
                        <td className="p-3.5 text-right font-mono text-[11px]">
                          {realizedTotals.totalLtcg === 0 && realizedTotals.totalLtcl === 0 ? (
                            <span className="text-slate-400">—</span>
                          ) : (
                            <div className="flex flex-col items-end gap-0.5">
                              {realizedTotals.totalLtcg > 0 && (
                                <span className="text-emerald-400 font-semibold">
                                  +{formatCurrency(realizedTotals.totalLtcg, isMasked)} <span className="text-[9px] text-emerald-500 font-bold">LTCG</span>
                                </span>
                              )}
                              {realizedTotals.totalLtcl > 0 && (
                                <span className="text-rose-400 font-semibold">
                                  -{formatCurrency(realizedTotals.totalLtcl, isMasked)} <span className="text-[9px] text-rose-500 font-bold">LTCL</span>
                                </span>
                              )}
                            </div>
                          )}
                        </td>
                        <td className={`p-3.5 text-right font-mono font-bold text-sm ${realizedTotals.totalNetPnl >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                          {realizedTotals.totalNetPnl >= 0 ? '+' : ''}{formatCurrency(realizedTotals.totalNetPnl, isMasked)}
                        </td>
                        <td className="p-3.5 text-center text-slate-400 text-xs">—</td>
                      </tr>
                    </tfoot>
                  </table>
                </div>
              ) : (
                /* CHRONOLOGICAL FLAT LEDGER VIEW (ALL INDIVIDUAL TRADES) */
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-950 text-slate-400 uppercase font-mono text-[10px] border-b border-slate-800">
                      <tr>
                        <th className="p-3.5">Execution Date</th>
                        <th className="p-3.5">Asset / Symbol</th>
                        <th className="p-3.5">Owner</th>
                        <th className="p-3.5">Source</th>
                        <th className="p-3.5 text-right">Units Sold</th>
                        <th className="p-3.5 text-right">Sale Amount</th>
                        <th className="p-3.5 text-right">Holding Period</th>
                        <th className="p-3.5 text-center">Gain Type</th>
                        <th className="p-3.5 text-right">Realized P&L</th>
                        <th className="p-3.5 text-right">Tax Rate</th>
                        <th className="p-3.5 text-right">Tax Payable</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800 font-sans">
                      {taxData.realized_trades.map((t, idx) => {
                        const isGain = t.pnl >= 0;
                        return (
                          <tr key={idx} className="hover:bg-slate-800/40 transition">
                            <td className="p-3.5 text-slate-300 font-mono text-[11px]">{t.date}</td>
                            <td className="p-3.5 font-semibold text-slate-200">
                              <div>{maskHoldingName(t.name || t.symbol, isMasked)}</div>
                              <div className="text-[10px] text-slate-500 font-mono">{t.symbol}</div>
                            </td>
                            <td className="p-3.5 text-slate-300 font-medium">{t.owner}</td>
                            <td className="p-3.5 text-slate-400 font-mono text-[11px]">{t.source}</td>
                            <td className="p-3.5 text-right font-mono text-slate-200">{t.units}</td>
                            <td className="p-3.5 text-right font-mono text-slate-300">{formatCurrency(t.sale_amount, isMasked)}</td>
                            <td className="p-3.5 text-right font-mono text-slate-400">{t.holding_days}d</td>
                            <td className="p-3.5 text-center">
                              <span className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold ${
                                t.gain_type === 'LTCG'
                                  ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                                  : t.gain_type === 'STCG'
                                  ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'
                                  : 'bg-rose-500/15 text-rose-300 border border-rose-500/30'
                              }`}>
                                {t.gain_type}
                              </span>
                            </td>
                            <td className={`p-3.5 text-right font-mono font-bold ${isGain ? 'text-emerald-400' : 'text-rose-400'}`}>
                              {isGain ? '+' : ''}{formatCurrency(t.pnl, isMasked)}
                            </td>
                            <td className="p-3.5 text-right font-mono text-slate-400">{t.tax_rate}%</td>
                            <td className="p-3.5 text-right font-mono text-slate-200 font-semibold">
                              {formatCurrency(t.tax_payable, isMasked)}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                    <tfoot className="bg-slate-800/40 font-bold border-t-2 border-slate-700/80 text-slate-200 text-xs">
                      <tr>
                        <td className="p-3.5 font-mono text-[11px] text-cyan-400 uppercase tracking-wider font-bold">Total</td>
                        <td className="p-3.5 font-semibold text-slate-200">
                          <span>{taxData.realized_trades.length} Closed Trades</span>
                        </td>
                        <td className="p-3.5 text-slate-400">—</td>
                        <td className="p-3.5 text-slate-400">—</td>
                        <td className="p-3.5 text-right font-mono text-slate-200">
                          {Number(realizedTotals.totalUnits.toFixed(2)).toLocaleString('en-IN')}
                        </td>
                        <td className="p-3.5 text-right font-mono text-slate-200 font-semibold text-sm">
                          {formatCurrency(realizedTotals.totalSaleAmount, isMasked)}
                        </td>
                        <td className="p-3.5 text-right font-mono text-slate-400">—</td>
                        <td className="p-3.5 text-center text-slate-400">—</td>
                        <td className={`p-3.5 text-right font-mono font-bold text-sm ${realizedTotals.totalNetPnl >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                          {realizedTotals.totalNetPnl >= 0 ? '+' : ''}{formatCurrency(realizedTotals.totalNetPnl, isMasked)}
                        </td>
                        <td className="p-3.5 text-right font-mono text-slate-400">—</td>
                        <td className="p-3.5 text-right font-mono text-slate-200 font-semibold">
                          {formatCurrency(realizedTotals.totalTaxPayable, isMasked)}
                        </td>
                      </tr>
                    </tfoot>
                  </table>
                </div>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
