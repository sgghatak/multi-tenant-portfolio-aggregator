import React, { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  ComposedChart,
  Area,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  Legend,
} from 'recharts';
import {
  SlidersHorizontal,
  TrendingUp,
  ShieldCheck,
  AlertTriangle,
  AlertCircle,
  Loader2,
  CheckCircle2,
  RefreshCw,
  Layers,
  Coins,
  Plus,
  Trash2,
  BarChart3,
  Clock,
  Sparkles,
  User,
  Info,
  Calendar,
  Download,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

function formatINR(val, isMasked = false, decimals = 0) {
  if (isMasked) return '₹••••••';
  if (val === null || val === undefined || Number.isNaN(Number(val))) return '₹0';
  const num = Number(val);
  const sign = num < 0 ? '-' : '';
  const abs = Math.abs(num);
  return `${sign}₹${abs.toLocaleString('en-IN', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })}`;
}

function formatCompactINR(val, isMasked = false) {
  if (isMasked) return '₹••••';
  if (val === null || val === undefined || Number.isNaN(Number(val))) return '₹0';
  const num = Number(val);
  const sign = num < 0 ? '-' : '';
  const abs = Math.abs(num);
  if (abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`;
  if (abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)} L`;
  if (abs >= 1e3) return `${sign}₹${(abs / 1e3).toFixed(1)} K`;
  return `${sign}₹${Math.round(abs)}`;
}

function maskOwnerName(owner, isMasked = false) {
  if (!isMasked || !owner || owner === 'ALL') return owner;
  return `${owner.slice(0, 2)}•••`;
}

const TAX_TIER_BADGE = {
  LOSS_STCL: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  LOSS_LTCL: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  SEC_112A_FREE: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30',
  LTCG_TAXABLE: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  STCG_TAXABLE: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
};

const ACTION_BADGE = {
  BUY: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30',
  TRIM: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  NPS_SWITCH: 'bg-purple-500/15 text-purple-300 border-purple-500/30',
  LOCKED_OVERWEIGHT: 'bg-slate-800 text-slate-300 border-slate-700',
  HOLD: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
};

function RebalancePanel({ ownerFilter, isMasked, onOwnersLoaded }) {
  const { authFetch } = useAuth();
  const [scopeMode, setScopeMode] = useState('LIQUID_DEPLOYABLE');
  const [toleranceBand, setToleranceBand] = useState(3.0);
  const [targets, setTargets] = useState({});
  const [presets, setPresets] = useState([]);
  const [freshCashInr, setFreshCashInr] = useState('100000');
  const [allowStcg, setAllowStcg] = useState(false);
  const [minOverseasInr, setMinOverseasInr] = useState(45000);
  const [rebalanceData, setRebalanceData] = useState(null);
  const [activeActionTab, setActiveActionTab] = useState('TAX_TRADES');
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState('');
  const [error, setError] = useState(null);
  const constraintsRef = useRef({ freshCashInr: '100000', allowStcg: false, minOverseasInr: 45000 });
  useEffect(() => {
    constraintsRef.current = { freshCashInr, allowStcg, minOverseasInr };
  }, [freshCashInr, allowStcg, minOverseasInr]);

  const runSimulation = useCallback(async (overrideTargets = null, overrideScope = scopeMode, overrideBand = toleranceBand) => {
    setRunning(true);
    setError(null);
    try {
      const res = await authFetch('/api/planner/rebalance', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          owner: ownerFilter,
          scope_mode: overrideScope,
          targets: overrideTargets || (Object.keys(targets).length ? targets : null),
          tolerance_band_pct: Number(overrideBand) || 3.0,
          fresh_cash_inr: Math.max(0, Number(freshCashInr) || 0),
          allow_stcg: Boolean(allowStcg),
          min_domestic_trade_inr: 10000,
          min_overseas_trade_inr: Math.max(0, Number(minOverseasInr) || 0),
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `HTTP ${res.status}`);
      }
      const data = await res.json();
      setRebalanceData(data);
      if (data.available_owners) onOwnersLoaded(data.available_owners);
    } catch (e) {
      setError(e.message || 'Failed to compute rebalance plan');
    } finally {
      setRunning(false);
    }
  }, [authFetch, ownerFilter, scopeMode, toleranceBand, targets, freshCashInr, allowStcg, minOverseasInr, onOwnersLoaded]);

  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await authFetch(
          `/api/planner/targets?owner=${encodeURIComponent(ownerFilter)}&scope_mode=${encodeURIComponent(scopeMode)}`
        );
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || `HTTP ${res.status}`);
        }
        const data = await res.json();
        if (!active) return;
        setTargets(data.targets || {});
        setToleranceBand(Number(data.tolerance_band_pct ?? 3.0));
        setPresets(data.presets || []);
        if (data.available_owners) onOwnersLoaded(data.available_owners);

        // Immediately compute full tax-aware plan with those targets
        const curC = constraintsRef.current;
        const simRes = await authFetch('/api/planner/rebalance', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            owner: ownerFilter,
            scope_mode: scopeMode,
            targets: data.targets || {},
            tolerance_band_pct: Number(data.tolerance_band_pct ?? 3.0),
            fresh_cash_inr: Math.max(0, Number(curC.freshCashInr) || 0),
            allow_stcg: Boolean(curC.allowStcg),
            min_domestic_trade_inr: 10000,
            min_overseas_trade_inr: Math.max(0, Number(curC.minOverseasInr) || 0),
          }),
        });
        if (simRes.ok && active) {
          setRebalanceData(await simRes.json());
        }
      } catch (e) {
        if (active) setError(e.message || 'Failed to load allocation targets');
      } finally {
        if (active) setLoading(false);
      }
    };
    load();
    return () => { active = false; };
  }, [authFetch, ownerFilter, scopeMode, onOwnersLoaded]);

  const targetSum = useMemo(
    () => Object.values(targets).reduce((acc, v) => acc + (Number(v) || 0), 0),
    [targets]
  );

  const normalizeTargets = () => {
    const sum = Object.values(targets).reduce((a, b) => a + Math.max(0, Number(b) || 0), 0);
    if (sum <= 0) return;
    const next = {};
    const keys = Object.keys(targets);
    keys.forEach((k) => {
      next[k] = Number(((Math.max(0, Number(targets[k]) || 0) / sum) * 100).toFixed(2));
    });
    const resid = Number((100 - Object.values(next).reduce((a, b) => a + b, 0)).toFixed(2));
    const maxK = keys.reduce((a, b) => (next[a] >= next[b] ? a : b));
    next[maxK] = Number((next[maxK] + resid).toFixed(2));
    setTargets(next);
    runSimulation(next);
  };

  const handleSaveTargets = async () => {
    setSaving(true);
    setStatusMsg('');
    try {
      const res = await authFetch('/api/planner/targets', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          owner: ownerFilter,
          scope_mode: scopeMode,
          targets,
          tolerance_band_pct: Number(toleranceBand) || 3.0,
          constraints: { allow_stcg: allowStcg, min_overseas_trade_inr: Number(minOverseasInr) || 0 },
        }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const d = await res.json();
      setTargets(d.targets || targets);
      setStatusMsg('Target policy saved');
      setTimeout(() => setStatusMsg(''), 3000);
      await runSimulation(d.targets || targets);
    } catch (e) {
      setError(e.message || 'Could not save policy');
    } finally {
      setSaving(false);
    }
  };

  if (loading && !rebalanceData) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[320px] bg-slate-900/60 border border-slate-800 rounded-2xl p-8">
        <Loader2 className="w-8 h-8 text-cyan-400 animate-spin mb-2" />
        <p className="text-xs text-slate-400">Analyzing holdings, liquidity lock-ins, and FIFO tax lots...</p>
      </div>
    );
  }

  const drift = rebalanceData?.drift_report || {};
  const summary = drift.summary || {};
  const rows = drift.rows || [];
  const zeroTax = rebalanceData?.zero_tax_options || {};
  const freshCash = zeroTax.fresh_cash_plan || {};
  const sipPlan = zeroTax.sip_redirect_plan || {};
  const npsSwitches = zeroTax.nps_switches || [];
  const sellTrades = rebalanceData?.sell_trades || [];
  const buyAllocs = rebalanceData?.buy_allocations || [];
  const taxSummary = rebalanceData?.tax_summary || {};
  const deferredAlerts = rebalanceData?.deferred_stcg_alerts || [];
  const commWarnings = rebalanceData?.commission_warnings || [];

  const chartData = rows.map((r) => ({
    name: r.category.replace(' & Bank Balance', ''),
    Actual: r.actual_pct,
    Target: r.target_pct,
    drift: r.drift_pp,
  }));

  return (
    <div className="space-y-5">
      {error && (
        <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Controls & Policy Weights Card */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4 sm:p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-xl bg-slate-950 p-1 border border-slate-800 text-xs">
              {[
                { id: 'LIQUID_DEPLOYABLE', label: 'Liquid Deployable' },
                { id: 'TOTAL_NET_WORTH', label: 'Total Net Worth (w/ Retirals)' },
              ].map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setScopeMode(m.id)}
                  className={`px-3 py-1.5 rounded-lg font-semibold transition cursor-pointer ${
                    scopeMode === m.id
                      ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-1.5 text-xs bg-slate-950 border border-slate-800 rounded-xl px-3 py-1.5">
              <span className="text-slate-400">Band:</span>
              {[2, 3, 5].map((b) => (
                <button
                  key={b}
                  type="button"
                  onClick={() => {
                    setToleranceBand(b);
                    runSimulation(null, scopeMode, b);
                  }}
                  className={`px-2 py-0.5 rounded font-mono cursor-pointer ${
                    toleranceBand === b ? 'bg-indigo-600 text-white' : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  ±{b}%
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {presets.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => {
                  setTargets(p.targets);
                  if (p.scope_mode !== scopeMode) {
                    setScopeMode(p.scope_mode);
                  } else {
                    runSimulation(p.targets, scopeMode, toleranceBand);
                  }
                }}
                className="px-2.5 py-1 rounded-lg bg-slate-800/80 hover:bg-slate-800 text-[11px] font-medium text-slate-300 border border-slate-700/60 cursor-pointer"
              >
                {p.name.split(' (')[0]}
              </button>
            ))}

            <button
              type="button"
              onClick={handleSaveTargets}
              disabled={saving}
              className="px-3 py-1.5 rounded-xl bg-emerald-600/20 hover:bg-emerald-600/30 text-emerald-300 border border-emerald-500/40 text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
            >
              {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <ShieldCheck className="w-3.5 h-3.5" />}
              <span>{statusMsg || 'Save Target Policy'}</span>
            </button>
          </div>
        </div>

        {/* 8-Category Editable Target Weights */}
        <div className="bg-slate-950/60 border border-slate-800/90 rounded-xl p-3.5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-semibold text-slate-200 flex items-center gap-1.5">
              <SlidersHorizontal className="w-3.5 h-3.5 text-cyan-400" />
              8-Category Policy Weights (%)
            </span>
            <div className="flex items-center gap-3">
              <span className={`font-mono font-bold ${Math.abs(targetSum - 100) <= 0.1 ? 'text-emerald-400' : 'text-amber-400'}`}>
                Sum: {targetSum.toFixed(1)}%
              </span>
              {Math.abs(targetSum - 100) > 0.1 && (
                <button
                  type="button"
                  onClick={normalizeTargets}
                  className="text-[11px] px-2 py-0.5 rounded bg-amber-500/20 text-amber-300 border border-amber-500/30 cursor-pointer"
                >
                  Normalize to 100%
                </button>
              )}
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2.5">
            {rows.map((r) => (
              <div key={r.category} className="bg-slate-900/90 border border-slate-800 rounded-lg p-2 space-y-1">
                <div className="flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full shrink-0" style={{ backgroundColor: r.color }} />
                  <span className="text-[11px] text-slate-300 truncate" title={r.category}>
                    {r.category.replace(' & Bank Balance', '')}
                  </span>
                </div>
                <div className="flex items-center gap-1">
                  <input
                    type="number"
                    min="0"
                    max="100"
                    step="0.5"
                    value={targets[r.category] ?? r.target_pct}
                    onChange={(e) =>
                      setTargets((prev) => ({
                        ...prev,
                        [r.category]: Math.max(0, Number(e.target.value) || 0),
                      }))
                    }
                    className="w-full bg-slate-950 border border-slate-700 rounded px-2 py-1 text-xs font-mono text-slate-100"
                  />
                  <span className="text-[10px] text-slate-500">%</span>
                </div>
              </div>
            ))}
          </div>

          {/* Execution & Tax Guardrails */}
          <div className="flex flex-wrap items-center justify-between gap-3 pt-1 text-xs">
            <div className="flex flex-wrap items-center gap-3">
              <label className="flex items-center gap-1.5 text-slate-300">
                <span>Fresh Cash to Deploy (₹):</span>
                <input
                  type="number"
                  min="0"
                  step="10000"
                  value={freshCashInr}
                  onChange={(e) => setFreshCashInr(e.target.value)}
                  className="w-28 bg-slate-950 border border-slate-700 rounded-lg px-2 py-1 font-mono text-slate-100"
                />
              </label>
              <label className="flex items-center gap-1.5 text-slate-300">
                <span>Min Overseas Trade (₹):</span>
                <input
                  type="number"
                  min="0"
                  step="5000"
                  value={minOverseasInr}
                  onChange={(e) => setMinOverseasInr(e.target.value)}
                  className="w-24 bg-slate-950 border border-slate-700 rounded-lg px-2 py-1 font-mono text-slate-100"
                />
              </label>
              <label className="flex items-center gap-1.5 text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={allowStcg}
                  onChange={(e) => setAllowStcg(e.target.checked)}
                  className="rounded border-slate-700 bg-slate-950"
                />
                <span>Allow 20% STCG Sells</span>
              </label>
            </div>

            <button
              type="button"
              onClick={() => runSimulation()}
              disabled={running}
              className="px-3.5 py-1.5 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white font-semibold flex items-center gap-1.5 cursor-pointer shadow-sm"
            >
              {running ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />}
              <span>Simulate Rebalance</span>
            </button>
          </div>
        </div>
      </div>

      {/* 4 Rebalance KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4">
          <p className="text-[11px] font-semibold text-slate-400 uppercase">Active Base ({scopeMode === 'TOTAL_NET_WORTH' ? 'Total' : 'Liquid'})</p>
          <p className="text-xl font-bold text-slate-100 font-mono mt-1">{formatCompactINR(drift.base_portfolio_inr, isMasked)}</p>
          <p className="text-[11px] text-slate-400 mt-1">
            Locked: {formatCompactINR(summary.locked_illiquid_inr, isMasked)} &bull; NPS Switch: {formatCompactINR(summary.nps_switchable_inr, isMasked)}
          </p>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4">
          <p className="text-[11px] font-semibold text-slate-400 uppercase">Portfolio Drift Score</p>
          <p className={`text-xl font-bold font-mono mt-1 ${(drift.drift_score_pp || 0) <= toleranceBand ? 'text-emerald-400' : 'text-amber-400'}`}>
            {(drift.drift_score_pp || 0).toFixed(2)} pp
          </p>
          <p className="text-[11px] text-slate-400 mt-1">
            {drift.out_of_band_count || 0} of 8 buckets outside ±{toleranceBand}% band
          </p>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4">
          <p className="text-[11px] font-semibold text-slate-400 uppercase">Zero-Tax SIP Cure</p>
          <p className="text-xl font-bold text-cyan-400 font-mono mt-1">{formatCompactINR(sipPlan.redirectable_monthly_inr, isMasked)}/mo</p>
          <p className="text-[11px] text-slate-400 mt-1">
            of {formatCompactINR(sipPlan.total_monthly_sip_inr, isMasked)}/mo SIPs
            {sipPlan.estimated_months_to_cure_via_sips ? ` (~${sipPlan.estimated_months_to_cure_via_sips}m cure)` : ''}
          </p>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4">
          <p className="text-[11px] font-semibold text-slate-400 uppercase">Est. Rebalance Tax</p>
          <p className="text-xl font-bold text-emerald-400 font-mono mt-1">{formatINR(taxSummary.net_estimated_tax_inr, isMasked)}</p>
          <p className="text-[11px] text-slate-400 mt-1">
            {taxSummary.effective_tax_rate_on_proceeds_pct ?? 0}% of {formatCompactINR(taxSummary.gross_sell_inr, isMasked)} sells (112A used: {formatCompactINR(taxSummary.sec_112a_exemption_used_inr, isMasked)})
          </p>
        </div>
      </div>

      {/* Actual vs Target Drift Chart + Table */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        <div className="xl:col-span-5 bg-slate-900/80 border border-slate-800 rounded-2xl p-4">
          <h3 className="text-xs font-bold text-slate-200 uppercase tracking-wider mb-3 flex items-center gap-2">
            <BarChart3 className="w-4 h-4 text-cyan-400" />
            Actual vs Target Weight (%)
          </h3>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} layout="vertical" margin={{ left: 10, right: 16, top: 4, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis type="number" tick={{ fill: '#94a3b8', fontSize: 10 }} unit="%" />
                <YAxis type="category" dataKey="name" width={105} tick={{ fill: '#cbd5e1', fontSize: 10 }} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: '12px' }}
                  formatter={(v) => `${Number(v).toFixed(2)}%`}
                />
                <Legend wrapperStyle={{ fontSize: '11px' }} />
                <Bar dataKey="Actual" fill="#06b6d4" radius={[0, 4, 4, 0]} />
                <Bar dataKey="Target" fill="#6366f1" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="xl:col-span-7 bg-slate-900/80 border border-slate-800 rounded-2xl p-4 overflow-x-auto">
          <h3 className="text-xs font-bold text-slate-200 uppercase tracking-wider mb-3 flex items-center gap-2">
            <Layers className="w-4 h-4 text-indigo-400" />
            8-Category Drift & Liquidity Constraints
          </h3>
          <table className="w-full text-xs">
            <thead>
              <tr className="text-slate-400 border-b border-slate-800 text-left">
                <th className="py-2 pr-2">Category</th>
                <th className="py-2 px-2 text-right">Actual</th>
                <th className="py-2 px-2 text-right">Target</th>
                <th className="py-2 px-2 text-right">Drift</th>
                <th className="py-2 px-2 text-right">Gap (₹)</th>
                <th className="py-2 px-2">Liquidity Tiers</th>
                <th className="py-2 pl-2 text-right">Signal</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {rows.map((r) => (
                <tr key={r.category} className="hover:bg-slate-800/30">
                  <td className="py-2 pr-2 font-medium text-slate-200 flex items-center gap-2">
                    <span className="w-2 h-2 rounded-full shrink-0" style={{ backgroundColor: r.color }} />
                    <span>{r.category}</span>
                  </td>
                  <td className="py-2 px-2 text-right font-mono text-slate-200">
                    <div>{r.actual_pct.toFixed(1)}%</div>
                    <div className="text-[10px] text-slate-500">{formatCompactINR(r.actual_inr, isMasked)}</div>
                  </td>
                  <td className="py-2 px-2 text-right font-mono text-slate-300">{r.target_pct.toFixed(1)}%</td>
                  <td className={`py-2 px-2 text-right font-mono font-bold ${Math.abs(r.drift_pp) <= toleranceBand ? 'text-emerald-400' : r.drift_pp > 0 ? 'text-amber-400' : 'text-cyan-400'}`}>
                    {r.drift_pp >= 0 ? '+' : ''}{r.drift_pp.toFixed(1)}pp
                  </td>
                  <td className={`py-2 px-2 text-right font-mono ${r.delta_inr >= 0 ? 'text-cyan-300' : 'text-amber-300'}`}>
                    {r.delta_inr >= 0 ? '+' : ''}{formatCompactINR(r.delta_inr, isMasked)}
                  </td>
                  <td className="py-2 px-2 text-[10px] font-mono text-slate-400">
                    <div>Liq: {formatCompactINR(r.liquid_inr, isMasked)}</div>
                    {r.locked_inr > 0 && <div className="text-amber-400/90">Locked: {formatCompactINR(r.locked_inr, isMasked)}</div>}
                    {r.nps_switch_inr > 0 && <div className="text-purple-300">NPS T1: {formatCompactINR(r.nps_switch_inr, isMasked)}</div>}
                  </td>
                  <td className="py-2 pl-2 text-right">
                    <span className={`text-[10px] font-mono font-bold px-2 py-0.5 rounded border ${ACTION_BADGE[r.action] || ACTION_BADGE.HOLD}`}>
                      {r.action}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Action Panels */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4 sm:p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
          <div className="flex flex-wrap items-center gap-1.5">
            {[
              { id: 'TAX_TRADES', label: `Tax-Aware Sells (${sellTrades.length}) & Buys (${buyAllocs.length})` },
              { id: 'FRESH_CASH', label: `Fresh Cash Deployer (₹0 Tax)` },
              { id: 'SIP_NPS', label: `SIP Redirects & NPS Switch (₹0 Tax)` },
            ].map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setActiveActionTab(t.id)}
                className={`px-3 py-1.5 rounded-xl text-xs font-semibold cursor-pointer transition ${
                  activeActionTab === t.id
                    ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/60'
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
          {taxSummary.loss_offset_tax_saved_inr > 0 && (
            <span className="text-[11px] px-2.5 py-1 rounded-lg bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 font-mono">
              Tax-Loss Offset Benefit: {formatINR(taxSummary.loss_offset_tax_saved_inr, isMasked)}
            </span>
          )}
        </div>

        {activeActionTab === 'TAX_TRADES' && (
          <div className="space-y-4">
            {(deferredAlerts.length > 0 || commWarnings.length > 0) && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {deferredAlerts.slice(0, 4).map((a, idx) => (
                  <div key={idx} className="p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-xs text-amber-200 flex items-start gap-2">
                    <Clock className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                    <span>{a.message}</span>
                  </div>
                ))}
                {commWarnings.map((w, idx) => (
                  <div key={idx} className="p-2.5 rounded-xl bg-indigo-500/10 border border-indigo-500/30 text-xs text-indigo-200 flex items-start gap-2">
                    <AlertTriangle className="w-4 h-4 text-indigo-400 shrink-0 mt-0.5" />
                    <span>{w.reason}</span>
                  </div>
                ))}
              </div>
            )}

            <div className="overflow-x-auto">
              <h4 className="text-xs font-bold text-slate-300 uppercase mb-2">Prioritized Tax-Lot Trims</h4>
              {sellTrades.length === 0 ? (
                <p className="text-xs text-slate-400 py-4">No actionable sells needed within ±{toleranceBand}% tolerance bands (or overweight lots require 20% STCG / locked retiral accounts).</p>
              ) : (
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-slate-400 border-b border-slate-800 text-left">
                      <th className="py-2 pr-2">Security</th>
                      <th className="py-2 px-2">Owner / Src</th>
                      <th className="py-2 px-2">Category</th>
                      <th className="py-2 px-2">Lot Age</th>
                      <th className="py-2 px-2">Tax Tier</th>
                      <th className="py-2 px-2 text-right">Sell Proceeds</th>
                      <th className="py-2 px-2 text-right">Realized Gain</th>
                      <th className="py-2 pl-2 text-right">Est. Tax</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {sellTrades.map((t, i) => (
                      <tr key={`${t.holding_id}-${t.buy_date}-${i}`} className="hover:bg-slate-800/30">
                        <td className="py-2 pr-2">
                          <div className="font-semibold text-slate-100">{t.symbol}</div>
                          <div className="text-[10px] text-slate-500 truncate max-w-[180px]">{t.name}</div>
                        </td>
                        <td className="py-2 px-2 text-slate-300 font-mono text-[11px]">
                          {maskOwnerName(t.owner, isMasked)} &bull; {t.source}
                        </td>
                        <td className="py-2 px-2 text-slate-300">{t.category_8}</td>
                        <td className="py-2 px-2 font-mono text-slate-400">{t.buy_date} ({t.days_held}d)</td>
                        <td className="py-2 px-2">
                          <span className={`text-[10px] font-mono px-2 py-0.5 rounded border ${TAX_TIER_BADGE[t.tax_tier] || ''}`}>
                            {t.tax_tier}
                          </span>
                        </td>
                        <td className="py-2 px-2 text-right font-mono text-slate-100 font-semibold">{formatINR(t.gross_proceeds_inr, isMasked)}</td>
                        <td className={`py-2 px-2 text-right font-mono ${t.realized_gain_inr >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                          {t.realized_gain_inr >= 0 ? '+' : ''}{formatINR(t.realized_gain_inr, isMasked)}
                        </td>
                        <td className="py-2 pl-2 text-right font-mono text-amber-300">{formatINR(t.estimated_tax_inr, isMasked)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>

            {buyAllocs.length > 0 && (
              <div className="pt-2 border-t border-slate-800">
                <h4 className="text-xs font-bold text-slate-300 uppercase mb-2">
                  Target Buy Deployment ({formatCompactINR(taxSummary.deployable_buy_pool_inr, isMasked)} from post-tax sells + fresh cash)
                </h4>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                  {buyAllocs.map((b) => (
                    <div key={b.category} className="p-3 rounded-xl bg-slate-950/70 border border-slate-800 flex items-center justify-between">
                      <div>
                        <div className="text-xs font-semibold text-slate-200 flex items-center gap-1.5">
                          <span className="w-2 h-2 rounded-full" style={{ backgroundColor: b.color }} />
                          <span>{b.category}</span>
                        </div>
                        <div className="text-[10px] text-slate-400 font-mono mt-0.5">{b.share_pct}% of buy pool</div>
                      </div>
                      <span className="text-sm font-bold font-mono text-cyan-400">{formatCompactINR(b.buy_inr, isMasked)}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {activeActionTab === 'FRESH_CASH' && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-300">
              <span>Deploying <strong>{formatINR(freshCash.fresh_cash_inr, isMasked)}</strong> shrinks drift from <strong className="font-mono text-amber-300">{freshCash.pre_drift_score_pp} pp</strong> to <strong className="font-mono text-emerald-400">{freshCash.post_drift_score_pp} pp</strong> with ₹0 tax.</span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {(freshCash.allocations || []).map((a) => (
                <div key={a.category} className="p-3 rounded-xl bg-slate-950/70 border border-slate-800 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-slate-200">{a.category}</span>
                    <span className="text-sm font-bold font-mono text-emerald-400">{formatINR(a.allocate_inr, isMasked)}</span>
                  </div>
                  <div className="text-[11px] text-slate-400 font-mono">
                    {a.pre_pct}% → {a.post_pct}% (Target {a.target_pct}%)
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {activeActionTab === 'SIP_NPS' && (
          <div className="space-y-4">
            {npsSwitches.length > 0 && (
              <div className="space-y-2">
                <h4 className="text-xs font-bold text-purple-300 uppercase">Zero-Tax NPS Tier I Internal Switches</h4>
                {npsSwitches.map((sw, idx) => (
                  <div key={idx} className="p-3 rounded-xl bg-purple-500/10 border border-purple-500/30 text-xs flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="font-bold text-slate-100">{maskOwnerName(sw.owner, isMasked)}:</span>{' '}
                      <span className="text-purple-200">{sw.from_schemes} → {sw.to_schemes}</span>
                      <div className="text-[11px] text-slate-400 mt-0.5">{sw.note}</div>
                    </div>
                    <span className="text-sm font-bold font-mono text-purple-300">{formatCompactINR(sw.amount_inr, isMasked)}</span>
                  </div>
                ))}
              </div>
            )}

            <div className="overflow-x-auto">
              <h4 className="text-xs font-bold text-slate-300 uppercase mb-2">Active SIP Flow Alignment ({formatINR(sipPlan.total_monthly_sip_inr, isMasked)}/mo)</h4>
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-slate-400 border-b border-slate-800 text-left">
                    <th className="py-2 pr-2">Category</th>
                    <th className="py-2 px-2 text-right">Current SIP/mo</th>
                    <th className="py-2 px-2 text-right">Drift</th>
                    <th className="py-2 px-2 text-right">Suggested SIP/mo</th>
                    <th className="py-2 pl-2 text-right">Freed Flow</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {(sipPlan.category_flows || []).map((f) => (
                    <tr key={f.category}>
                      <td className="py-2 pr-2 font-medium text-slate-200">{f.category} ({f.mandate_count} mandates)</td>
                      <td className="py-2 px-2 text-right font-mono text-slate-200">{formatINR(f.current_monthly_inr, isMasked)}</td>
                      <td className={`py-2 px-2 text-right font-mono ${f.drift_pp > 0 ? 'text-amber-300' : 'text-cyan-300'}`}>{f.drift_pp >= 0 ? '+' : ''}{f.drift_pp}%</td>
                      <td className="py-2 px-2 text-right font-mono text-emerald-300">{formatINR(f.suggested_monthly_inr, isMasked)}</td>
                      <td className="py-2 pl-2 text-right font-mono text-cyan-400">{formatINR(f.freed_monthly_inr, isMasked)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function FirePlannerPanel({ ownerFilter, isMasked, onOwnersLoaded }) {
  const { authFetch } = useAuth();
  const [config, setConfig] = useState(null);
  const [milestones, setMilestones] = useState([]);
  const [simData, setSimData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [simulating, setSimulating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState('');
  const [newGoal, setNewGoal] = useState({ name: '', year: 2033, amount_today_inr: 2500000 });
  const [scheduleTab, setScheduleTab] = useState('MONTHLY'); // 'MONTHLY' | 'YEARLY'
  const [sellWindowFilter, setSellWindowFilter] = useState('ALL'); // 'ALL' | 'YEAR_1' | 'YEAR_2'
  const [error, setError] = useState(null);

  const runFireSim = useCallback(async (cfgArg, msArg) => {
    setSimulating(true);
    setError(null);
    try {
      const res = await authFetch('/api/planner/fire-simulate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          owner: ownerFilter,
          config: cfgArg,
          milestones: msArg,
          include_stress_tests: true,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `HTTP ${res.status}`);
      }
      const d = await res.json();
      setSimData(d);
      if (d.available_owners) onOwnersLoaded(d.available_owners);
    } catch (e) {
      setError(e.message || 'Failed to run FIRE simulation');
    } finally {
      setSimulating(false);
    }
  }, [authFetch, ownerFilter, onOwnersLoaded]);

  useEffect(() => {
    let active = true;
    const init = async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await authFetch(`/api/planner/fire-config?owner=${encodeURIComponent(ownerFilter)}`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const d = await res.json();
        if (!active) return;
        if (d.available_owners) onOwnersLoaded(d.available_owners);
        const saved = (d.saved_scenarios || [])[0];
        const initCfg = { ...(d.defaults || {}), ...(saved?.config || {}) };
        const initMs = saved?.milestones || [];
        setConfig(initCfg);
        setMilestones(initMs);

        const simRes = await authFetch('/api/planner/fire-simulate', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ owner: ownerFilter, config: initCfg, milestones: initMs, include_stress_tests: true }),
        });
        if (simRes.ok && active) {
          setSimData(await simRes.json());
        }
      } catch (e) {
        if (active) setError(e.message || 'Failed to load FIRE planner');
      } finally {
        if (active) setLoading(false);
      }
    };
    init();
    return () => { active = false; };
  }, [authFetch, ownerFilter, onOwnersLoaded]);

  const handleSaveScenario = async () => {
    if (!config) return;
    setSaving(true);
    setSaveMsg('');
    try {
      const res = await authFetch('/api/planner/fire-config', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          owner: ownerFilter,
          name: 'Default FIRE Plan',
          config,
          milestones,
        }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setSaveMsg('FIRE scenario saved');
      setTimeout(() => setSaveMsg(''), 3000);
      await runFireSim(config, milestones);
    } catch (e) {
      setError(e.message || 'Failed to save FIRE scenario');
    } finally {
      setSaving(false);
    }
  };

  if (loading && !simData) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[320px] bg-slate-900/60 border border-slate-800 rounded-2xl p-8">
        <Loader2 className="w-8 h-8 text-cyan-400 animate-spin mb-2" />
        <p className="text-xs text-slate-400">Simulating 500 Monte Carlo market paths & retiral unlock bridges...</p>
      </div>
    );
  }

  const pools = simData?.starting_pools || {};
  const fs = simData?.fire_summary || {};
  const fanData = simData?.monte_carlo_fan || [];
  const timeline = simData?.timeline || [];
  const monthlySchedule = simData?.monthly_schedule || [];
  const yearlySchedule = simData?.yearly_schedule || [];
  const sellLadder = simData?.sell_ladder || {};
  const ladderSummary = sellLadder?.summary || {};
  const ladderTranches = (sellLadder?.tranches || []).filter(
    (t) => sellWindowFilter === 'ALL' || t.window === sellWindowFilter
  );
  const bearStandby = sellLadder?.bear_standby || [];
  const deferredWatchlist = sellLadder?.deferred_stcg_watchlist || [];
  const stressTests = simData?.stress_tests || [];
  const cfg = config || simData?.config || {};

  const exportScheduleCsv = () => {
    const isM = scheduleTab === 'MONTHLY';
    const rows = isM ? monthlySchedule : yearlySchedule;
    if (!rows.length) return;
    const headers = isM
      ? ['Month', 'FY', 'Age', 'OpeningCash', 'LivingExpense', 'Milestone', 'PassiveIncome', 'NetGap', 'CashDraw', 'RefillInflow', 'ClosingCash', 'RunwayMonths', 'Action']
      : ['Year', 'Age', 'Phase', 'LivingExpense', 'Milestone', 'PassiveIncome', 'NetNeed', 'CashDraw', 'PPFDraw', 'DebtGoldReitDraw', 'EquityDraw', 'CashRefill', 'Tax', 'LiquidEnd', 'LockedEnd', 'Action'];
    const csvLines = [headers.join(',')];
    rows.forEach((r) => {
      const vals = isM
        ? [r.month_label, r.fy, r.age, r.opening_cash_inr, r.living_expense_inr, r.milestone_outflow_inr, r.passive_income_inr, r.net_gap_inr, r.cash_draw_inr, r.refill_inflow_inr, r.closing_cash_inr, r.runway_months, `"${(r.action_note || '').replace(/"/g, '""')}"`]
        : [r.year, r.age, `"${r.phase || ''}"`, r.living_expense_inr, r.milestone_outflow_inr, r.passive_income_inr, r.net_need_inr, r.from_cash_bucket_inr, r.from_ppf_inr, r.from_bucket2_alts_inr, r.from_bucket3_equity_inr, r.bucket1_refill_inr, r.estimated_tax_inr, r.liquid_corpus_inr, r.locked_corpus_inr, `"${(r.primary_action || '').replace(/"/g, '""')}"`];
      csvLines.push(vals.join(','));
    });
    const blob = new Blob([csvLines.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `withdrawal_${isM ? 'monthly' : 'yearly'}_${ownerFilter}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const retirementCashflows = timeline.filter((r) => r.is_retired || r.milestone_outflow_inr > 0);

  return (
    <div className="space-y-5">
      {error && (
        <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Starting Liquidity Pools Banner */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-3.5">
          <p className="text-[10px] font-semibold text-teal-400 uppercase">Bucket 1 · Cash Cushion</p>
          <p className="text-base font-bold font-mono text-slate-100 mt-1">{formatCompactINR(pools.bucket1_cash_inr, isMasked)}</p>
        </div>
        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-3.5">
          <p className="text-[10px] font-semibold text-amber-400 uppercase">Bucket 2 · REITs / Gold / Debt</p>
          <p className="text-base font-bold font-mono text-slate-100 mt-1">{formatCompactINR(pools.bucket2_income_alts_inr, isMasked)}</p>
        </div>
        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-3.5">
          <p className="text-[10px] font-semibold text-cyan-400 uppercase">Bucket 3 · Growth Equity</p>
          <p className="text-base font-bold font-mono text-slate-100 mt-1">{formatCompactINR(pools.bucket3_growth_eq_inr, isMasked)}</p>
        </div>
        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-3.5">
          <p className="text-[10px] font-semibold text-purple-400 uppercase">Age-Locked Retirals (EPF/PPF/NPS)</p>
          <p className="text-base font-bold font-mono text-slate-100 mt-1">{formatCompactINR(pools.locked_total_inr, isMasked)}</p>
        </div>
      </div>

      {/* 4 Core FIRE KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4">
          <p className="text-[11px] font-semibold text-slate-400 uppercase">Regular FIRE Target (SWR {fs.swr_pct}%)</p>
          <p className="text-xl font-bold font-mono text-cyan-400 mt-1">{formatCompactINR(fs.regular_fire_today_inr, isMasked)}</p>
          <div className="w-full h-1.5 bg-slate-800 rounded-full mt-2 overflow-hidden">
            <div className="h-full bg-cyan-500" style={{ width: `${Math.min(100, fs.readiness_pct || 0)}%` }} />
          </div>
          <p className="text-[10px] text-slate-400 font-mono mt-1">
            Readiness: {fs.readiness_pct}% &bull; Lean {formatCompactINR(fs.lean_fire_today_inr, isMasked)} &bull; Fat {formatCompactINR(fs.fat_fire_today_inr, isMasked)}
          </p>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4">
          <p className="text-[11px] font-semibold text-slate-400 uppercase">FIRE Horizon & Coast Status</p>
          <p className="text-xl font-bold font-mono text-slate-100 mt-1">
            {fs.fire_age_reached ? `Age ${fs.fire_age_reached} (${fs.years_to_fire}y)` : 'Beyond 90'}
          </p>
          <p className={`text-[11px] mt-1 font-semibold ${fs.coast_fire_achieved ? 'text-emerald-400' : 'text-amber-400'}`}>
            Coast FIRE {fs.coast_fire_achieved ? 'Achieved' : `Needs ${formatCompactINR(fs.coast_fire_today_inr, isMasked)}`}
          </p>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4">
          <p className="text-[11px] font-semibold text-slate-400 uppercase">Monte Carlo Survival ({fs.monte_carlo_runs} runs)</p>
          <p className={`text-xl font-bold font-mono mt-1 ${(fs.survival_probability_pct || 0) >= 85 ? 'text-emerald-400' : (fs.survival_probability_pct || 0) >= 70 ? 'text-amber-400' : 'text-rose-400'}`}>
            {fs.survival_probability_pct}% to Age {cfg.life_expectancy}
          </p>
          <p className="text-[10px] text-slate-400 font-mono mt-1">
            P10: {formatCompactINR(fs.p10_ending_corpus_inr, isMasked)} &bull; P50: {formatCompactINR(fs.median_ending_corpus_inr, isMasked)}
          </p>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4">
          <p className="text-[11px] font-semibold text-slate-400 uppercase">Passive + SIP Cashflow</p>
          <p className="text-xl font-bold font-mono text-emerald-400 mt-1">{formatCompactINR(cfg.passive_income_annual_inr, isMasked)}/yr</p>
          <p className="text-[11px] text-slate-400 font-mono mt-1">
            Active SIP: {formatCompactINR(cfg.monthly_sip_inr, isMasked)}/mo &bull; Blended {fs.blended_nominal_return_pct}%
          </p>
        </div>
      </div>

      {/* Assumptions & Goal Milestones */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4 sm:p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-xs font-bold text-slate-200 uppercase tracking-wider flex items-center gap-2">
            <SlidersHorizontal className="w-4 h-4 text-cyan-400" />
            FIRE Assumptions, Retiral Unlocks & Lump-Sum Milestones
          </h3>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => {
                const updated = { ...config, stop_work_age: cfg.current_age ?? 50 };
                setConfig(updated);
                runFireSim(updated, milestones);
              }}
              disabled={simulating}
              className="px-3 py-1.5 rounded-xl bg-amber-500/15 hover:bg-amber-500/25 text-amber-300 border border-amber-500/40 text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
            >
              <AlertTriangle className="w-3.5 h-3.5" />
              <span>What If Fired Today? (Age {cfg.current_age})</span>
            </button>
            <button
              type="button"
              onClick={handleSaveScenario}
              disabled={saving}
              className="px-3 py-1.5 rounded-xl bg-emerald-600/20 hover:bg-emerald-600/30 text-emerald-300 border border-emerald-500/40 text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
            >
              {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
              <span>{saveMsg || 'Save Scenario'}</span>
            </button>
            <button
              type="button"
              onClick={() => runFireSim(config, milestones)}
              disabled={simulating}
              className="px-3.5 py-1.5 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
            >
              {simulating ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />}
              <span>Run 500 Simulations</span>
            </button>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3 text-xs">
          {[
            ['current_age', 'Current Age', 1],
            ['stop_work_age', 'Fired / Stop-Work Age', 1],
            ['retire_age', 'Target Retire Age', 1],
            ['life_expectancy', 'Plan Until Age', 1],
            ['monthly_expense_inr', 'Monthly Spend Today (₹)', 10000],
            ['inflation_pct', 'Inflation (% p.a.)', 0.25],
            ['swr_pct', 'India SWR (%)', 0.25],
            ['monthly_sip_inr', 'Monthly MF SIP (₹)', 5000],
            ['retiral_monthly_contribution_inr', 'Monthly EPF/NPS (₹)', 5000],
            ['retiral_unlock_age', 'EPF/NPS Unlock Age', 1],
            ['ppf_annual_withdrawal_pct', 'PPF 1x/FY Cap (%)', 5],
            ['ppf_unlock_age', 'PPF Full Unlock Age', 1],
            ['equity_return_pct', 'Equity CAGR (%)', 0.5],
            ['alts_return_pct', 'REIT/Gold CAGR (%)', 0.5],
          ].map(([field, label, step]) => (
            <label key={field} className="flex flex-col gap-1">
              <span className="text-[10px] text-slate-400 truncate">{label}</span>
              <input
                type="number"
                step={step}
                value={field === 'stop_work_age' ? (cfg.stop_work_age ?? cfg.retire_age ?? 50) : (cfg[field] ?? 0)}
                onChange={(e) => setConfig((prev) => ({ ...prev, [field]: Number(e.target.value) || 0 }))}
                className="bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono text-slate-100"
              />
            </label>
          ))}
        </div>

        {/* Milestones Row */}
        <div className="pt-2 border-t border-slate-800/80 space-y-2">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="font-semibold text-slate-300">One-Time Lump-Sum Milestones:</span>
            {milestones.map((m, i) => (
              <span key={i} className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-950 border border-slate-800 font-mono text-[11px] text-slate-200">
                <span>{m.name} ({m.year}): {formatCompactINR(m.amount_today_inr, isMasked)}</span>
                <button
                  type="button"
                  onClick={() => setMilestones((prev) => prev.filter((_, idx) => idx !== i))}
                  className="text-slate-500 hover:text-rose-400 cursor-pointer"
                  aria-label="Remove milestone"
                >
                  <Trash2 className="w-3 h-3" />
                </button>
              </span>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <input
              type="text"
              placeholder="Milestone name (e.g. Child College Education)"
              value={newGoal.name}
              onChange={(e) => setNewGoal((p) => ({ ...p, name: e.target.value }))}
              className="bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-1 text-slate-100 w-56"
            />
            <input
              type="number"
              placeholder="Year"
              value={newGoal.year}
              onChange={(e) => setNewGoal((p) => ({ ...p, year: Number(e.target.value) || 2033 }))}
              className="bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-1 font-mono text-slate-100 w-24"
            />
            <input
              type="number"
              step="100000"
              placeholder="Today's ₹"
              value={newGoal.amount_today_inr}
              onChange={(e) => setNewGoal((p) => ({ ...p, amount_today_inr: Number(e.target.value) || 0 }))}
              className="bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-1 font-mono text-slate-100 w-32"
            />
            <button
              type="button"
              onClick={() => {
                if (!newGoal.name.trim() || newGoal.amount_today_inr <= 0) return;
                setMilestones((prev) => [...prev, { ...newGoal, name: newGoal.name.trim() }]);
                setNewGoal({ name: '', year: 2033, amount_today_inr: 2500000 });
              }}
              className="px-2.5 py-1 rounded-lg bg-indigo-600/25 hover:bg-indigo-600/35 text-indigo-300 border border-indigo-500/30 font-semibold flex items-center gap-1 cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Add Milestone</span>
            </button>
          </div>
        </div>
      </div>

      {/* Charts: Fan Trajectory + Retirement Withdrawal Waterfall */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4">
          <h3 className="text-xs font-bold text-slate-200 uppercase tracking-wider mb-3">
            Corpus Trajectory (P10–P90 Monte Carlo Fan & Liquid Bridge)
          </h3>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={fanData} margin={{ top: 8, right: 12, left: 6, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="age" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                <YAxis
                  tick={{ fill: '#94a3b8', fontSize: 10 }}
                  tickFormatter={(v) => isMasked ? '••' : `₹${(v / 1e7).toFixed(1)}Cr`}
                />
                <Tooltip
                  contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: '11px' }}
                  formatter={(val, nm) => [formatCompactINR(val, isMasked), nm]}
                  labelFormatter={(age) => `Age ${age}`}
                />
                <Legend wrapperStyle={{ fontSize: '11px' }} />
                <ReferenceLine x={cfg.retire_age} stroke="#f59e0b" strokeDasharray="3 3" label={{ value: 'Retire', fill: '#f59e0b', fontSize: 10 }} />
                <ReferenceLine x={cfg.retiral_unlock_age} stroke="#a855f7" strokeDasharray="3 3" label={{ value: 'EPF Unlock', fill: '#a855f7', fontSize: 10 }} />
                <Area type="monotone" dataKey="p90_inr" name="P90 Optimistic" stroke="#22c55e" fill="#22c55e" fillOpacity={0.08} />
                <Area type="monotone" dataKey="p50_inr" name="P50 Median" stroke="#06b6d4" fill="#06b6d4" fillOpacity={0.14} strokeWidth={2} />
                <Line type="monotone" dataKey="p10_inr" name="P10 Stress" stroke="#f43f5e" dot={false} strokeWidth={1.5} />
                <Line type="monotone" dataKey="deterministic_liquid_inr" name="Liquid Bridge" stroke="#a855f7" dot={false} strokeDasharray="4 2" />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4">
          <h3 className="text-xs font-bold text-slate-200 uppercase tracking-wider mb-3">
            Annual Retirement Cashflow Sourcing (₹)
          </h3>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={retirementCashflows} margin={{ top: 8, right: 12, left: 6, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="age" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                <YAxis
                  tick={{ fill: '#94a3b8', fontSize: 10 }}
                  tickFormatter={(v) => isMasked ? '••' : `₹${(v / 1e5).toFixed(0)}L`}
                />
                <Tooltip
                  contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: '11px' }}
                  formatter={(val, nm) => [formatCompactINR(val, isMasked), nm]}
                  labelFormatter={(age) => `Age ${age}`}
                />
                <Legend wrapperStyle={{ fontSize: '11px' }} />
                <Bar dataKey="passive_income_inr" name="Passive Income" stackId="a" fill="#10b981" />
                <Bar dataKey="from_cash_bucket_inr" name="Cash Bucket" stackId="a" fill="#14b8a6" />
                <Bar dataKey="from_market_bucket_inr" name="Market Draw" stackId="a" fill="#6366f1" />
                <Bar dataKey="estimated_tax_inr" name="Est. LTCG Tax" stackId="a" fill="#f59e0b" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Stress Tests Table */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4 overflow-x-auto">
        <h3 className="text-xs font-bold text-slate-200 uppercase tracking-wider mb-3 flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-amber-400" />
          Sequence-of-Returns & Macro Stress Scenarios
        </h3>
        <table className="w-full text-xs">
          <thead>
            <tr className="text-slate-400 border-b border-slate-800 text-left">
              <th className="py-2 pr-2">Scenario</th>
              <th className="py-2 px-2 text-right">Retire Age</th>
              <th className="py-2 px-2 text-right">Inflation</th>
              <th className="py-2 px-2 text-right">Corpus at Retire</th>
              <th className="py-2 px-2 text-right">Ending Corpus (Age {cfg.life_expectancy})</th>
              <th className="py-2 pl-2 text-right">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {stressTests.map((st) => (
              <tr key={st.id} className="hover:bg-slate-800/30">
                <td className="py-2.5 pr-2 font-medium text-slate-200">{st.name}</td>
                <td className="py-2.5 px-2 text-right font-mono text-slate-300">{st.retire_age}</td>
                <td className="py-2.5 px-2 text-right font-mono text-slate-300">{st.inflation_pct}%</td>
                <td className="py-2.5 px-2 text-right font-mono text-slate-200">{formatCompactINR(st.corpus_at_retire_inr, isMasked)}</td>
                <td className="py-2.5 px-2 text-right font-mono font-bold text-slate-100">{formatCompactINR(st.ending_corpus_inr, isMasked)}</td>
                <td className="py-2.5 pl-2 text-right">
                  {st.survived ? (
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                      SURVIVED
                    </span>
                  ) : (
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-rose-500/15 text-rose-300 border border-rose-500/30">
                      DEPLETED @ AGE {st.ruin_age}
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Concrete "What to Sell & When" & Bucket 1 Refill Playbook */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-xs font-bold text-slate-200 uppercase tracking-wider flex items-center gap-2">
              <Layers className="w-4 h-4 text-emerald-400" />
              What to Sell &amp; When (Zero Earned Income from Age {cfg.stop_work_age ?? cfg.retire_age})
            </h3>
            <p className="text-[11px] text-slate-400 mt-0.5">
              Bucket 1 Cash ({formatCompactINR(ladderSummary.bucket1_cash_inr, isMasked)}) covers{' '}
              <strong className="text-teal-300">{ladderSummary.immediate_cash_runway_months ?? 0} months</strong> of{' '}
              {formatCompactINR(ladderSummary.monthly_expense_inr, isMasked)}/mo net of passive payouts &bull; Next Refill:{' '}
              <strong className="text-cyan-300">{ladderSummary.first_refill_month || '24M+'}</strong> ({ladderSummary.first_refill_action || 'Cash sufficient'})
            </p>
          </div>
          <div className="flex items-center gap-1.5 bg-slate-950 border border-slate-800 rounded-xl p-1 text-[11px]">
            {[
              ['ALL', 'All Windows'],
              ['YEAR_1', 'Year 1 (M1–12)'],
              ['YEAR_2', 'Year 2 (M13–24)'],
            ].map(([id, lbl]) => (
              <button
                key={id}
                type="button"
                onClick={() => setSellWindowFilter(id)}
                className={`px-2.5 py-1 rounded-lg font-semibold cursor-pointer ${
                  sellWindowFilter === id ? 'bg-emerald-500/20 text-emerald-300' : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {lbl}
              </button>
            ))}
          </div>
        </div>

        <div className="text-[11px] px-3 py-2 rounded-xl bg-teal-500/10 border border-teal-500/30 text-teal-200">
          <strong>Suggested Bucket 1 Refill Playbook:</strong> Live on Bucket 1 Cash + quarterly REIT/SGB payouts first →{' '}
          <strong>Feb–Mar Q4:</strong> Harvest ₹1.25L/PAN Sec 112A &amp; STCL at ₹0 tax →{' '}
          <strong>Apr 1–5:</strong> 1x/FY tax-free EEE PPF draw after Mar-31 interest →{' '}
          <strong>Bear Shield (&lt;15m floor):</strong> Draw Strictly <em>Arbitrage/Debt → Gold → Overweight REITs</em>.
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="text-slate-400 border-b border-slate-800 text-left">
                <th className="py-2 pr-2">When</th>
                <th className="py-2 px-2">Bucket / Tax Tier</th>
                <th className="py-2 px-2">Asset / Account</th>
                <th className="py-2 px-2">PAN</th>
                <th className="py-2 px-2 text-right">Proceeds (₹)</th>
                <th className="py-2 px-2 text-right">Est. Tax</th>
                <th className="py-2 pl-2">Action Note</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {ladderTranches.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-4 text-center text-slate-400">
                    Bucket 1 Cash &amp; passive cashflows fully fund this window without forced asset sales.
                  </td>
                </tr>
              ) : (
                ladderTranches.map((tr, idx) => (
                  <tr key={idx} className="hover:bg-slate-800/30">
                    <td className="py-2 pr-2 font-mono text-cyan-300 whitespace-nowrap">{tr.target_timing}</td>
                    <td className="py-2 px-2">
                      <span className={`text-[10px] font-mono px-2 py-0.5 rounded border ${
                        tr.action === 'PPF_1X_FY_DRAW'
                          ? 'bg-purple-500/15 text-purple-300 border-purple-500/30'
                          : 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                      }`}>
                        {tr.tax_tier}
                      </span>
                    </td>
                    <td className="py-2 px-2 font-medium text-slate-200">{tr.symbol}</td>
                    <td className="py-2 px-2 text-slate-300">{tr.owner}</td>
                    <td className="py-2 px-2 text-right font-mono font-semibold text-slate-100">{formatINR(tr.proceeds_inr, isMasked)}</td>
                    <td className="py-2 px-2 text-right font-mono text-emerald-300">{formatINR(tr.estimated_tax_inr, isMasked)}</td>
                    <td className="py-2 pl-2 text-[11px] text-slate-400">{tr.purpose}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {(bearStandby.length > 0 || deferredWatchlist.length > 0) && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 pt-2 border-t border-slate-800/80 text-xs">
            <div className="space-y-1.5">
              <p className="text-[11px] font-bold text-amber-300 uppercase">
                Bear-Year Standby Order (Arbitrage/Debt → Gold → REITs)
              </p>
              {bearStandby.slice(0, 6).map((b, i) => (
                <div key={i} className="flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-slate-950/80 border border-slate-800/80">
                  <span className="text-slate-300 truncate">
                    <strong className="text-amber-400 font-mono">#{b.priority}</strong> {b.sub_bucket}: <strong>{b.symbol}</strong> ({b.owner})
                  </span>
                  <span className="font-mono text-slate-200 ml-2">{formatCompactINR(b.value_inr, isMasked)}</span>
                </div>
              ))}
            </div>
            <div className="space-y-1.5">
              <p className="text-[11px] font-bold text-slate-300 uppercase">
                STCG Deferral Watchlist (Hold &lt;365d → Avoid 20% Tax)
              </p>
              {deferredWatchlist.length === 0 ? (
                <p className="text-[11px] text-slate-400 py-2">No near-LTCG lots currently flagged for deferral.</p>
              ) : (
                deferredWatchlist.slice(0, 5).map((d, i) => (
                  <div key={i} className="flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-slate-950/80 border border-slate-800/80">
                    <span className="text-slate-300 truncate">{d.symbol} ({d.owner || 'Primary'})</span>
                    <span className="font-mono text-amber-300 text-[11px]">{d.days_to_ltcg}d to LTCG</span>
                  </div>
                ))
              )}
            </div>
          </div>
        )}
      </div>

      {/* Interactive Monthly (24M) & Yearly (Age X -> 90) Withdrawal Ledger */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-xs font-bold text-slate-200 uppercase tracking-wider flex items-center gap-2">
            <Calendar className="w-4 h-4 text-cyan-400" />
            Monthly &amp; Yearly Withdrawal Schedule
          </h3>
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-xl bg-slate-950 p-1 border border-slate-800 text-xs">
              <button
                type="button"
                onClick={() => setScheduleTab('MONTHLY')}
                className={`px-3 py-1 rounded-lg font-semibold cursor-pointer ${
                  scheduleTab === 'MONTHLY' ? 'bg-cyan-500/20 text-cyan-300' : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                Monthly Runway (Next 24M)
              </button>
              <button
                type="button"
                onClick={() => setScheduleTab('YEARLY')}
                className={`px-3 py-1 rounded-lg font-semibold cursor-pointer ${
                  scheduleTab === 'YEARLY' ? 'bg-cyan-500/20 text-cyan-300' : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                Yearly Roadmap (Age {cfg.stop_work_age ?? cfg.retire_age} → {cfg.life_expectancy})
              </button>
            </div>
            <button
              type="button"
              onClick={exportScheduleCsv}
              className="px-2.5 py-1.5 rounded-xl bg-slate-950 hover:bg-slate-800 border border-slate-700 text-xs text-slate-200 flex items-center gap-1.5 cursor-pointer"
            >
              <Download className="w-3.5 h-3.5 text-cyan-400" />
              <span>Export CSV</span>
            </button>
          </div>
        </div>

        {scheduleTab === 'MONTHLY' ? (
          <div className="overflow-x-auto max-h-96 overflow-y-auto">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-slate-900">
                <tr className="text-slate-400 border-b border-slate-800 text-left">
                  <th className="py-2 pr-2">Month</th>
                  <th className="py-2 px-2">FY</th>
                  <th className="py-2 px-2 text-right">Living Spend</th>
                  <th className="py-2 px-2 text-right">Passive In</th>
                  <th className="py-2 px-2 text-right">Net Gap</th>
                  <th className="py-2 px-2 text-right">Refill / PPF</th>
                  <th className="py-2 px-2 text-right">Closing Cash</th>
                  <th className="py-2 px-2 text-right">Runway</th>
                  <th className="py-2 pl-2">Draw / Refill Rule</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {monthlySchedule.map((m) => (
                  <tr key={m.month_index} className={`hover:bg-slate-800/30 ${m.refill_inflow_inr > 0 ? 'bg-emerald-500/5' : ''}`}>
                    <td className="py-2 pr-2 font-mono text-slate-200 whitespace-nowrap">{m.month_label}</td>
                    <td className="py-2 px-2 font-mono text-slate-400">{m.fy}</td>
                    <td className="py-2 px-2 text-right font-mono text-slate-200">{formatINR(m.living_expense_inr, isMasked)}</td>
                    <td className="py-2 px-2 text-right font-mono text-emerald-400">{formatINR(m.passive_income_inr, isMasked)}</td>
                    <td className="py-2 px-2 text-right font-mono text-amber-300">{formatINR(m.net_gap_inr, isMasked)}</td>
                    <td className="py-2 px-2 text-right font-mono text-cyan-300 font-semibold">
                      {m.refill_inflow_inr > 0 ? `+${formatINR(m.refill_inflow_inr, isMasked)}` : '—'}
                    </td>
                    <td className="py-2 px-2 text-right font-mono text-slate-100">{formatCompactINR(m.closing_cash_inr, isMasked)}</td>
                    <td className="py-2 px-2 text-right font-mono text-teal-300">{m.runway_months}m</td>
                    <td className="py-2 pl-2 text-[11px] text-slate-300">{m.action_note}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="overflow-x-auto max-h-96 overflow-y-auto">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-slate-900">
                <tr className="text-slate-400 border-b border-slate-800 text-left">
                  <th className="py-2 pr-2">Age (Yr)</th>
                  <th className="py-2 px-2">Phase</th>
                  <th className="py-2 px-2 text-right">Spend + Goal</th>
                  <th className="py-2 px-2 text-right">Passive</th>
                  <th className="py-2 px-2 text-right">Cash Draw</th>
                  <th className="py-2 px-2 text-right">PPF 1x/FY</th>
                  <th className="py-2 px-2 text-right">B2 / B3 Draw</th>
                  <th className="py-2 px-2 text-right">Est. Tax</th>
                  <th className="py-2 px-2 text-right">Liquid End</th>
                  <th className="py-2 pl-2">Action Summary</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {yearlySchedule.map((y) => (
                  <tr key={y.age} className={`hover:bg-slate-800/30 ${y.unlocked_event ? 'bg-purple-500/10' : ''}`}>
                    <td className="py-2 pr-2 font-mono text-slate-200 whitespace-nowrap">{y.age} ({y.year})</td>
                    <td className="py-2 px-2 text-[11px] text-slate-300">{y.phase}</td>
                    <td className="py-2 px-2 text-right font-mono text-slate-200">{formatCompactINR((y.living_expense_inr || 0) + (y.milestone_outflow_inr || 0), isMasked)}</td>
                    <td className="py-2 px-2 text-right font-mono text-emerald-400">{formatCompactINR(y.passive_income_inr, isMasked)}</td>
                    <td className="py-2 px-2 text-right font-mono text-teal-300">{formatCompactINR(y.from_cash_bucket_inr, isMasked)}</td>
                    <td className="py-2 px-2 text-right font-mono text-purple-300">{y.from_ppf_inr > 0 ? formatCompactINR(y.from_ppf_inr, isMasked) : '—'}</td>
                    <td className="py-2 px-2 text-right font-mono text-indigo-300">{y.from_market_bucket_inr > 0 ? formatCompactINR(y.from_market_bucket_inr, isMasked) : '—'}</td>
                    <td className="py-2 px-2 text-right font-mono text-amber-300">{y.estimated_tax_inr > 0 ? formatCompactINR(y.estimated_tax_inr, isMasked) : '₹0'}</td>
                    <td className="py-2 px-2 text-right font-mono font-bold text-slate-100">{formatCompactINR(y.liquid_corpus_inr, isMasked)}</td>
                    <td className="py-2 pl-2 text-[11px] text-slate-300">{y.unlocked_event || y.primary_action}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export default function PlannerFireView({ isMasked = false }) {
  const [subView, setSubView] = useState('REBALANCE'); // 'REBALANCE' | 'FIRE'
  const [ownerFilter, setOwnerFilter] = useState('ALL');
  const [availableOwners, setAvailableOwners] = useState(['ALL']);

  return (
    <div className="space-y-5">
      {/* Unified Planner Header */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4 sm:p-5 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-base sm:text-lg font-bold text-slate-100 flex items-center gap-2">
            <TrendingUp className="w-5 h-5 text-cyan-400" />
            <span>Target Allocation, Tax-Aware Rebalance & FIRE Planner</span>
          </h2>
          <p className="text-xs text-slate-400 mt-0.5 flex items-center gap-1.5">
            <Info className="w-3.5 h-3.5 text-slate-500" />
            <span>Respects locked retirals (EPF/PPF/SAF), per-PAN ₹1.25L Sec 112A FIFO lots, ₹1.25L/mo SIP redirects & pre-60 FIRE bridge</span>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="inline-flex rounded-xl bg-slate-950 p-1 border border-slate-800 text-xs">
            <button
              type="button"
              onClick={() => setSubView('REBALANCE')}
              className={`px-3.5 py-1.5 rounded-lg font-semibold flex items-center gap-1.5 cursor-pointer transition ${
                subView === 'REBALANCE'
                  ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <SlidersHorizontal className="w-3.5 h-3.5" />
              <span>Target & Tax Rebalance</span>
            </button>
            <button
              type="button"
              onClick={() => setSubView('FIRE')}
              className={`px-3.5 py-1.5 rounded-lg font-semibold flex items-center gap-1.5 cursor-pointer transition ${
                subView === 'FIRE'
                  ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <Coins className="w-3.5 h-3.5" />
              <span>FIRE & Withdrawal</span>
            </button>
          </div>

          {availableOwners.length > 1 && (
          <div className="flex items-center gap-1.5 bg-slate-950 border border-slate-800 rounded-xl px-2.5 py-1 text-xs">
            <User className="w-3.5 h-3.5 text-slate-400" />
            <select
              value={ownerFilter}
              onChange={(e) => setOwnerFilter(e.target.value)}
              aria-label="Filter family member scope"
              className="bg-transparent text-slate-200 font-semibold focus:outline-none cursor-pointer"
            >
              {availableOwners.map((o) => (
                <option key={o} value={o} className="bg-slate-900">
                  {o === 'ALL' ? 'All Family PANs' : maskOwnerName(o, isMasked)}
                </option>
              ))}
            </select>
          </div>
          )}
        </div>
      </div>

      {subView === 'REBALANCE' ? (
        <RebalancePanel ownerFilter={ownerFilter} isMasked={isMasked} onOwnersLoaded={setAvailableOwners} />
      ) : (
        <FirePlannerPanel ownerFilter={ownerFilter} isMasked={isMasked} onOwnersLoaded={setAvailableOwners} />
      )}
    </div>
  );
}
