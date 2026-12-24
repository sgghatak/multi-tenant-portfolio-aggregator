import React, { useState, useEffect, useMemo, useCallback } from 'react';
import {
  ResponsiveContainer,
  ComposedChart,
  AreaChart,
  Area,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Brush,
  ReferenceLine,
} from 'recharts';
import {
  TrendingUp,
  TrendingDown,
  Award,
  Activity,
  BarChart3,
  Layers,
  RefreshCw,
  Database,
  SlidersHorizontal,
  ShieldCheck,
  AlertCircle,
  Loader2,
  Camera,
  Calendar,
  ChevronDown,
  ChevronUp,
  Info,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { ASSET_ALLOCATION_CATEGORIES } from './ChartsSection';

const RANGE_OPTIONS = [
  { id: '1M', label: '1M' },
  { id: '3M', label: '3M' },
  { id: '6M', label: '6M' },
  { id: 'YTD', label: 'YTD' },
  { id: 'FYTD', label: 'FYTD' },
  { id: '1Y', label: '1Y' },
  { id: '3Y', label: '3Y' },
  { id: '5Y', label: '5Y' },
  { id: 'MAX', label: 'MAX' },
  { id: 'CUSTOM', label: 'Custom' },
];

const GRANULARITY_OPTIONS = [
  { id: 'auto', label: 'Auto' },
  { id: 'daily', label: 'Daily' },
  { id: 'weekly', label: 'Weekly' },
  { id: 'monthly', label: 'Monthly' },
];

const SCOPE_PRIMARY_OPTIONS = [
  {
    id: 'MARKET_ONLY',
    label: 'Market-Linked Only',
    hint: 'Excludes Cash/Bank, Insurance & Gratuity for clean equity/market benchmark alpha',
  },
  {
    id: 'ALL',
    label: 'Total Net Worth',
    hint: 'All 8 asset classes including Cash/Bank, Insurance & Gratuity',
  },
];

const CHART_MODES = [
  { id: 'net_worth', label: 'Net Worth & Cost Basis (₹)' },
  { id: 'twr', label: 'Benchmark Alpha (Base 100)' },
  { id: 'pme', label: 'What-If SIP Benchmark (PME ₹)' },
  { id: 'drawdown', label: 'Underwater Drawdown (%)' },
];

const FY_MONTH_KEYS = ['Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec', 'Jan', 'Feb', 'Mar'];

const DEFAULT_BLEND_WEIGHTS = {
  NIFTY50_TRI: 40,
  DEBT_75: 25,
  SP500_INR: 15,
  REIT_INVIT: 10,
  GOLD: 10,
};

const CLASSIC_BLEND_WEIGHTS = {
  NIFTY50_TRI: 50,
  DEBT_75: 30,
  SP500_INR: 15,
  GOLD: 5,
};

function formatInrCompact(value, isMasked = false, signed = false) {
  if (isMasked) return '₹ ••••••';
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—';
  const num = Number(value);
  const abs = Math.abs(num);
  const sign = num < 0 ? '-' : signed && num > 0 ? '+' : '';
  if (abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`;
  if (abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)} L`;
  if (abs >= 1e3) return `${sign}₹${(abs / 1e3).toFixed(1)} K`;
  return `${sign}₹${Math.round(abs).toLocaleString('en-IN')}`;
}

function formatInrFull(value, isMasked = false, signed = false) {
  if (isMasked) return '₹ ••••••';
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—';
  const num = Number(value);
  const sign = num < 0 ? '-' : signed && num > 0 ? '+' : '';
  return `${sign}₹${Math.round(Math.abs(num)).toLocaleString('en-IN')}`;
}

function formatPct(value, decimals = 2, signed = true) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—';
  const num = Number(value);
  const sign = signed && num > 0 ? '+' : '';
  return `${sign}${num.toFixed(decimals)}%`;
}

function formatShortDate(dateStr) {
  if (!dateStr) return '';
  const dt = new Date(`${dateStr}T00:00:00`);
  if (Number.isNaN(dt.getTime())) return dateStr;
  return dt.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: '2-digit' });
}

function buildBlendParam(weights) {
  return Object.entries(weights || {})
    .filter(([, w]) => Number(w) > 0)
    .map(([id, w]) => `${id}:${Number(w)}`)
    .join(',');
}

function getHeatmapCellStyle(val, isAlpha = false) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) {
    return 'bg-slate-900/40 text-slate-600 border-slate-800/50';
  }
  const n = Number(val);
  if (n >= 5) return 'bg-emerald-500/30 text-emerald-200 border-emerald-500/40 font-semibold';
  if (n >= 2) return 'bg-emerald-500/20 text-emerald-300 border-emerald-500/30';
  if (n > 0) return 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20';
  if (n === 0) return 'bg-slate-800/40 text-slate-300 border-slate-700/50';
  if (n <= -5) return 'bg-rose-500/30 text-rose-200 border-rose-500/40 font-semibold';
  if (n <= -2) return 'bg-rose-500/20 text-rose-300 border-rose-500/30';
  return isAlpha
    ? 'bg-amber-500/15 text-amber-300 border-amber-500/25'
    : 'bg-rose-500/10 text-rose-300 border-rose-500/20';
}

function PerformanceTooltip({
  active,
  payload,
  label,
  chartMode,
  netWorthStacked,
  isMasked,
  benchmarkMeta,
}) {
  if (!active || !payload || payload.length === 0) return null;
  const row = payload[0]?.payload || {};

  return (
    <div className="bg-slate-900 border border-slate-700/80 rounded-xl shadow-2xl p-3.5 text-xs min-w-[230px] max-w-[320px]">
      <div className="flex items-center justify-between gap-3 pb-2 mb-2 border-b border-slate-800">
        <span className="font-semibold text-slate-100">{formatShortDate(label)}</span>
        <span
          className={`px-1.5 py-0.5 rounded text-[10px] font-medium ${
            row.data_quality === 'LIVE_SNAPSHOT'
              ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
              : 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
          }`}
        >
          {row.data_quality === 'LIVE_SNAPSHOT' ? 'Live EOD' : 'Reconstructed'}
        </span>
      </div>

      {chartMode === 'net_worth' && (
        <div className="space-y-1.5">
          <div className="flex justify-between gap-4">
            <span className="text-slate-400">Net Worth</span>
            <span className="font-semibold text-cyan-300">
              {formatInrFull(row.portfolio_value_inr, isMasked)}
            </span>
          </div>
          <div className="flex justify-between gap-4">
            <span className="text-slate-400">Invested Cost</span>
            <span className="font-medium text-slate-200">
              {formatInrFull(row.invested_inr, isMasked)}
            </span>
          </div>
          <div className="flex justify-between gap-4">
            <span className="text-slate-400">Cumulative Gain</span>
            <span
              className={`font-semibold ${
                (row.wealth_gain_inr || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
              }`}
            >
              {formatInrFull(row.wealth_gain_inr, isMasked, true)}
            </span>
          </div>
          {row.net_cashflow_inr ? (
            <div className="flex justify-between gap-4 pt-1 border-t border-slate-800/70">
              <span className="text-slate-400">Net Cashflow</span>
              <span className="text-indigo-300">
                {formatInrFull(row.net_cashflow_inr, isMasked, true)}
              </span>
            </div>
          ) : null}
          {netWorthStacked && payload.some((p) => p.dataKey?.startsWith('cat_') && p.value > 0) && (
            <div className="pt-1.5 mt-1.5 border-t border-slate-800/70 space-y-1">
              {payload
                .filter((p) => p.dataKey?.startsWith('cat_') && Number(p.value) > 0)
                .sort((a, b) => Number(b.value) - Number(a.value))
                .map((entry) => (
                  <div key={entry.dataKey} className="flex items-center justify-between gap-3">
                    <span className="flex items-center gap-1.5 text-slate-300">
                      <span
                        className="w-2 h-2 rounded-full shrink-0"
                        style={{ backgroundColor: entry.color }}
                      />
                      {entry.name}
                    </span>
                    <span className="font-mono text-slate-200">
                      {formatInrCompact(entry.value, isMasked)}
                    </span>
                  </div>
                ))}
            </div>
          )}
        </div>
      )}

      {chartMode === 'twr' && (
        <div className="space-y-1.5">
          {payload.map((entry) => {
            const bmId = entry.dataKey.replace('bm_twr_', '');
            const name =
              entry.dataKey === 'twr_index'
                ? 'My Portfolio'
                : benchmarkMeta[bmId]?.short_name || bmId;
            const retPct = entry.value !== null && entry.value !== undefined ? entry.value - 100 : null;
            return (
              <div key={entry.dataKey} className="flex items-center justify-between gap-4">
                <span className="flex items-center gap-1.5 text-slate-300 truncate">
                  <span
                    className="w-2 h-2 rounded-full shrink-0"
                    style={{ backgroundColor: entry.color }}
                  />
                  {name}
                </span>
                <span className="font-mono font-semibold text-slate-100">
                  {entry.value !== null && entry.value !== undefined
                    ? `${Number(entry.value).toFixed(1)} (${formatPct(retPct, 1)})`
                    : '—'}
                </span>
              </div>
            );
          })}
        </div>
      )}

      {chartMode === 'pme' && (
        <div className="space-y-1.5">
          {payload.map((entry) => {
            const bmId = entry.dataKey.replace('bm_pme_', '');
            const labelText =
              entry.dataKey === 'portfolio_value_inr'
                ? 'Actual Portfolio'
                : entry.dataKey === 'invested_inr'
                  ? 'Total Invested'
                  : `If SIP in ${benchmarkMeta[bmId]?.short_name || bmId}`;
            return (
              <div key={entry.dataKey} className="flex items-center justify-between gap-4">
                <span className="flex items-center gap-1.5 text-slate-300 truncate">
                  <span
                    className="w-2 h-2 rounded-full shrink-0"
                    style={{ backgroundColor: entry.color }}
                  />
                  {labelText}
                </span>
                <span className="font-semibold text-slate-100">
                  {formatInrFull(entry.value, isMasked)}
                </span>
              </div>
            );
          })}
        </div>
      )}

      {chartMode === 'drawdown' && (
        <div className="space-y-1.5">
          {payload.map((entry) => {
            const bmId = entry.dataKey.replace('bm_dd_', '');
            const name =
              entry.dataKey === 'drawdown_pct'
                ? 'Portfolio Drawdown'
                : `${benchmarkMeta[bmId]?.short_name || bmId} DD`;
            return (
              <div key={entry.dataKey} className="flex items-center justify-between gap-4">
                <span className="flex items-center gap-1.5 text-slate-300 truncate">
                  <span
                    className="w-2 h-2 rounded-full shrink-0"
                    style={{ backgroundColor: entry.color }}
                  />
                  {name}
                </span>
                <span className="font-mono font-semibold text-rose-300">
                  {formatPct(entry.value, 2, false)}
                </span>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default function PerformanceView({ isMasked = false }) {
  const { authFetch, user, authConfig } = useAuth();

  // Query state
  const [rangeKey, setRangeKey] = useState('1Y');
  const [customStart, setCustomStart] = useState('');
  const [customEnd, setCustomEnd] = useState('');
  const [owner, setOwner] = useState('ALL');
  const [scope, setScope] = useState('MARKET_ONLY');
  const [granularity, setGranularity] = useState('auto');
  const [primaryBenchmark, setPrimaryBenchmark] = useState('NIFTY50');
  const [selectedBenchmarks, setSelectedBenchmarks] = useState([
    'NIFTY50',
    'NIFTYNEXT50',
    'SP500_INR',
    'GOLD',
    'BLENDED',
  ]);
  const [blendWeights, setBlendWeights] = useState(DEFAULT_BLEND_WEIGHTS);
  const [appliedBlendParam, setAppliedBlendParam] = useState(() =>
    buildBlendParam(DEFAULT_BLEND_WEIGHTS)
  );
  const [showBlendEditor, setShowBlendEditor] = useState(false);

  // Visual state
  const [chartMode, setChartMode] = useState('twr');
  const [netWorthStacked, setNetWorthStacked] = useState(false);
  const [heatmapMetric, setHeatmapMetric] = useState('portfolio_pct');

  // Data state
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [adminStatusMsg, setAdminStatusMsg] = useState(null);
  const [actionBusy, setActionBusy] = useState(false);

  const isSuperAdmin =
    !authConfig?.auth_enabled ||
    !user?.allowed_owners ||
    user.allowed_owners.includes('*');

  const fetchPerformance = useCallback(
    async ({ forceRefreshBenchmarks = false } = {}) => {
      try {
        setLoading(true);
        setError(null);

        const orderedBenchmarks = [
          primaryBenchmark,
          ...selectedBenchmarks.filter((id) => id !== primaryBenchmark),
        ];
        const params = new URLSearchParams({
          range: rangeKey,
          owner,
          scope,
          granularity,
          benchmarks: orderedBenchmarks.join(','),
        });
        if (appliedBlendParam) {
          params.set('blend', appliedBlendParam);
        }
        if (rangeKey === 'CUSTOM') {
          if (customStart) params.set('start_date', customStart);
          if (customEnd) params.set('end_date', customEnd);
        }
        if (forceRefreshBenchmarks) {
          params.set('force_refresh_benchmarks', 'true');
        }

        const res = await authFetch(`/api/history/performance?${params.toString()}`);
        if (!res.ok) {
          const text = await res.text();
          throw new Error(`HTTP ${res.status}: ${text || 'Failed to load performance analytics'}`);
        }
        const json = await res.json();
        setData(json);

        // Ensure current owner stays within allowed list returned by backend
        if (
          Array.isArray(json.available_owners) &&
          json.available_owners.length > 0 &&
          !json.available_owners.includes(owner)
        ) {
          setOwner(json.available_owners[0]);
        }
      } catch (err) {
        setError(err.message || 'Unable to load historical performance data.');
      } finally {
        setLoading(false);
      }
    },
    [
      authFetch,
      rangeKey,
      customStart,
      customEnd,
      owner,
      scope,
      granularity,
      primaryBenchmark,
      selectedBenchmarks,
      appliedBlendParam,
    ]
  );

  useEffect(() => {
    if (rangeKey === 'CUSTOM' && !customStart && !customEnd) {
      return;
    }
    fetchPerformance();
  }, [fetchPerformance, rangeKey, customStart, customEnd]);

  const handleToggleBenchmark = (bmId) => {
    setSelectedBenchmarks((prev) => {
      if (prev.includes(bmId)) {
        if (prev.length === 1) return prev; // keep at least one benchmark for alpha comparison
        const next = prev.filter((id) => id !== bmId);
        if (bmId === primaryBenchmark) {
          setPrimaryBenchmark(next[0]);
        }
        return next;
      }
      return [...prev, bmId];
    });
  };

  const handleSelectPrimaryBenchmark = (bmId) => {
    setPrimaryBenchmark(bmId);
    setSelectedBenchmarks((prev) => (prev.includes(bmId) ? prev : [bmId, ...prev]));
  };

  const handleApplyBlend = () => {
    const param = buildBlendParam(blendWeights);
    if (!param) return;
    setAppliedBlendParam(param);
    if (!selectedBenchmarks.includes('BLENDED')) {
      setSelectedBenchmarks((prev) => [...prev, 'BLENDED']);
    }
    setShowBlendEditor(false);
  };

  const handleSnapshotNow = async () => {
    try {
      setActionBusy(true);
      setAdminStatusMsg(null);
      const res = await authFetch('/api/history/snapshot', { method: 'POST' });
      const json = await res.json();
      if (!res.ok) throw new Error(json.detail || 'Snapshot failed');
      setAdminStatusMsg(
        `Saved live EOD snapshot (${json.holdings_count ?? 0} holdings) — reloading chart...`
      );
      await fetchPerformance();
    } catch (err) {
      setAdminStatusMsg(`Snapshot error: ${err.message}`);
    } finally {
      setActionBusy(false);
    }
  };

  const handleRebuildBackfill = async () => {
    try {
      setActionBusy(true);
      setAdminStatusMsg('Reconstructing daily history from broker tradebooks & CAS...');
      const res = await authFetch('/api/history/backfill', { method: 'POST' });
      const json = await res.json();
      if (!res.ok) throw new Error(json.detail || 'Backfill failed');
      const rowsWritten = json.rows_written ?? json.total_rows ?? 'updated';
      setAdminStatusMsg(`Historical backfill complete (${rowsWritten} rows). Reloaded.`);
      await fetchPerformance({ forceRefreshBenchmarks: true });
    } catch (err) {
      setAdminStatusMsg(`Backfill error: ${err.message}`);
    } finally {
      setActionBusy(false);
    }
  };

  const benchmarkMeta = useMemo(() => {
    const map = {};
    for (const bm of data?.benchmark_catalog || []) {
      map[bm.id] = bm;
    }
    return map;
  }, [data]);

  const activeBenchmarks = useMemo(
    () =>
      selectedBenchmarks.map((id) => ({
        id,
        ...(benchmarkMeta[id] || {
          id,
          name: id,
          short_name: id,
          color: '#a855f7',
        }),
      })),
    [selectedBenchmarks, benchmarkMeta]
  );

  // Flatten nested series objects for Recharts
  const { chartData, presentCategories, firstLiveDate } = useMemo(() => {
    const raw = data?.series || [];
    const catSet = new Set();
    const liveBoundary =
      raw.find((pt) => pt.data_quality === 'LIVE_SNAPSHOT')?.date || null;

    const flattened = raw.map((pt) => {
      const flat = {
        date: pt.date,
        portfolio_value_inr: pt.portfolio_value_inr,
        invested_inr: pt.invested_inr,
        wealth_gain_inr: pt.wealth_gain_inr,
        net_cashflow_inr: pt.net_cashflow_inr,
        day_pnl_inr: pt.day_pnl_inr,
        twr_index: pt.twr_index,
        drawdown_pct: pt.drawdown_pct,
        data_quality: pt.data_quality,
      };
      if (pt.categories) {
        for (const [cat, val] of Object.entries(pt.categories)) {
          catSet.add(cat);
          flat[`cat_${cat}`] = val;
        }
      }
      if (pt.benchmarks) {
        for (const [bmId, bmVals] of Object.entries(pt.benchmarks)) {
          flat[`bm_twr_${bmId}`] = bmVals?.twr_index ?? null;
          flat[`bm_pme_${bmId}`] = bmVals?.pme_value_inr ?? null;
          flat[`bm_dd_${bmId}`] = bmVals?.drawdown_pct ?? null;
        }
      }
      return flat;
    });

    return {
      chartData: flattened,
      presentCategories: Object.keys(ASSET_ALLOCATION_CATEGORIES).filter((c) => catSet.has(c)),
      firstLiveDate: liveBoundary,
    };
  }, [data]);

  const blendTotalWeight = useMemo(
    () => Object.values(blendWeights).reduce((acc, w) => acc + (Number(w) || 0), 0),
    [blendWeights]
  );

  const kpis = data?.kpis || {};
  const coverage = data?.coverage || {};
  const availableOwners = data?.available_owners || ['ALL'];
  const primaryBmId = kpis.primary_benchmark || selectedBenchmarks[0];
  const primaryBmName = benchmarkMeta[primaryBmId]?.short_name || primaryBmId || 'Benchmark';

  const axisTickStyle = { fill: '#94a3b8', fontSize: 11 };
  const gridStroke = 'rgba(148, 163, 184, 0.14)';
  const axisLineStyle = { stroke: 'rgba(148, 163, 184, 0.25)' };

  return (
    <div className="space-y-6">
      {/* Top Filter & Control Toolbar */}
      <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-4 sm:p-5 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          {/* Range Selector */}
          <div className="flex flex-wrap items-center gap-1.5">
            {RANGE_OPTIONS.map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setRangeKey(opt.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
                  rangeKey === opt.id
                    ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 shadow-sm'
                    : 'bg-slate-800/60 text-slate-400 border border-slate-700/50 hover:text-slate-200 hover:bg-slate-800'
                }`}
              >
                {opt.label}
              </button>
            ))}
            {rangeKey === 'CUSTOM' && (
              <div className="flex items-center gap-2 ml-1">
                <input
                  type="date"
                  value={customStart}
                  onChange={(e) => setCustomStart(e.target.value)}
                  className="bg-slate-950/70 border border-slate-700 rounded-lg px-2.5 py-1 text-xs text-slate-200"
                />
                <span className="text-slate-500 text-xs">to</span>
                <input
                  type="date"
                  value={customEnd}
                  onChange={(e) => setCustomEnd(e.target.value)}
                  className="bg-slate-950/70 border border-slate-700 rounded-lg px-2.5 py-1 text-xs text-slate-200"
                />
              </div>
            )}
          </div>

          {/* Right Action Controls: Granularity + Refresh + Admin Actions */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center bg-slate-950/60 border border-slate-800 rounded-lg p-0.5">
              {GRANULARITY_OPTIONS.map((g) => (
                <button
                  key={g.id}
                  type="button"
                  onClick={() => setGranularity(g.id)}
                  className={`px-2.5 py-1 rounded-md text-xs font-medium transition-colors cursor-pointer ${
                    granularity === g.id
                      ? 'bg-slate-800 text-cyan-300'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {g.label}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={() => fetchPerformance({ forceRefreshBenchmarks: true })}
              disabled={loading || actionBusy}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-800/70 hover:bg-slate-800 text-slate-200 border border-slate-700/60 transition-colors cursor-pointer disabled:opacity-50"
              title="Refresh Yahoo Finance benchmark prices & recompute"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
              <span>Refresh</span>
            </button>

            {isSuperAdmin && (
              <>
                <button
                  type="button"
                  onClick={handleSnapshotNow}
                  disabled={actionBusy}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 border border-emerald-500/30 transition-colors cursor-pointer disabled:opacity-50"
                  title="Persist current live portfolio valuation as today's EOD snapshot"
                >
                  <Camera className="w-3.5 h-3.5" />
                  <span>Snapshot Now</span>
                </button>
                <button
                  type="button"
                  onClick={handleRebuildBackfill}
                  disabled={actionBusy}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-indigo-500/15 hover:bg-indigo-500/25 text-indigo-300 border border-indigo-500/30 transition-colors cursor-pointer disabled:opacity-50"
                  title="Reconstruct daily history from Dhan/Kite/INDmoney/Paasa/CAMS/NPS/EPF/PPF"
                >
                  <Database className="w-3.5 h-3.5" />
                  <span>Rebuild History</span>
                </button>
              </>
            )}
          </div>
        </div>

        {/* Row 2 of Filters: Owner Pills + Valuation Scope */}
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pt-3 border-t border-slate-800/80">
          {/* Owner Filter Pills */}
          {availableOwners.length > 1 ? (
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] uppercase tracking-wider text-slate-500 font-semibold mr-1">
              Owner:
            </span>
            {availableOwners.map((own) => (
              <button
                key={own}
                type="button"
                onClick={() => setOwner(own)}
                className={`px-2.5 py-1 rounded-full text-xs font-medium transition-all cursor-pointer ${
                  owner === own
                    ? 'bg-indigo-500/25 text-indigo-200 border border-indigo-400/50'
                    : 'bg-slate-800/50 text-slate-400 border border-slate-700/40 hover:text-slate-200'
                }`}
              >
                {own === 'ALL' ? 'All Family' : own}
              </button>
            ))}
          </div>
          ) : (
            <div className="text-xs font-semibold text-indigo-300">
              Portfolio: {availableOwners[0] === 'ALL' ? 'All Family' : (availableOwners[0] || 'My Portfolio')}
            </div>
          )}

          {/* Valuation Scope Selector */}
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[11px] uppercase tracking-wider text-slate-500 font-semibold">
              Scope:
            </span>
            {SCOPE_PRIMARY_OPTIONS.map((sc) => (
              <button
                key={sc.id}
                type="button"
                onClick={() => setScope(sc.id)}
                title={sc.hint}
                className={`px-3 py-1 rounded-lg text-xs font-medium transition-all cursor-pointer ${
                  scope === sc.id
                    ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                    : 'bg-slate-800/50 text-slate-400 border border-slate-700/40 hover:text-slate-200'
                }`}
              >
                {sc.label}
              </button>
            ))}
            <select
              value={
                SCOPE_PRIMARY_OPTIONS.some((s) => s.id === scope) ? '' : scope
              }
              onChange={(e) => {
                if (e.target.value) setScope(e.target.value);
              }}
              className="bg-slate-950/70 border border-slate-700/70 rounded-lg px-2.5 py-1 text-xs text-slate-200 cursor-pointer"
              aria-label="Filter by Asset Category"
            >
              <option value="">Drill into Category...</option>
              {Object.entries(ASSET_ALLOCATION_CATEGORIES).map(([catKey, meta]) => (
                <option key={catKey} value={catKey}>
                  {meta.label} Only
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Row 3: Benchmark Multi-Select Pills + Blended Weights Toggle */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-slate-800/80">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] uppercase tracking-wider text-slate-500 font-semibold mr-1">
              Benchmarks:
            </span>
            {(data?.benchmark_catalog || []).map((bm) => {
              const isSelected = selectedBenchmarks.includes(bm.id);
              const isPrimary = primaryBenchmark === bm.id;
              return (
                <button
                  key={bm.id}
                  type="button"
                  onClick={() => handleToggleBenchmark(bm.id)}
                  title={`${bm.description || bm.name}${isPrimary ? ' (Primary Comparison)' : ''}`}
                  className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium border transition-all cursor-pointer ${
                    isPrimary
                      ? 'bg-cyan-500/15 text-cyan-200 border-cyan-400/60 shadow-sm'
                      : isSelected
                        ? 'bg-slate-800 text-slate-100 border-slate-600 shadow-sm'
                        : 'bg-slate-950/40 text-slate-500 border-slate-800 hover:text-slate-300'
                  }`}
                >
                  <span
                    className="w-2 h-2 rounded-full"
                    style={{
                      backgroundColor: bm.color || '#a855f7',
                      opacity: isSelected ? 1 : 0.35,
                    }}
                  />
                  <span>{bm.short_name || bm.name}</span>
                </button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <label className="flex items-center gap-1.5 text-xs text-slate-400">
              <span>Compare vs:</span>
              <select
                value={primaryBenchmark}
                onChange={(e) => handleSelectPrimaryBenchmark(e.target.value)}
                aria-label="Primary Comparison Benchmark"
                className="bg-slate-950/70 border border-slate-700/70 rounded-lg px-2.5 py-1 text-xs text-slate-100 cursor-pointer"
              >
                {(data?.benchmark_catalog || []).map((bm) => (
                  <option key={bm.id} value={bm.id}>
                    {bm.name}
                  </option>
                ))}
              </select>
            </label>

            <button
              type="button"
              onClick={() => setShowBlendEditor((v) => !v)}
              className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium bg-slate-800/60 hover:bg-slate-800 text-slate-300 border border-slate-700/60 cursor-pointer"
            >
              <SlidersHorizontal className="w-3.5 h-3.5 text-purple-400" />
              <span>Custom Blend Weights</span>
              {showBlendEditor ? (
                <ChevronUp className="w-3.5 h-3.5" />
              ) : (
                <ChevronDown className="w-3.5 h-3.5" />
              )}
            </button>
          </div>
        </div>

        {/* Collapsible Blended Benchmark Editor */}
        {showBlendEditor && (
          <div className="bg-slate-950/60 border border-slate-800 rounded-xl p-3.5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-semibold text-slate-200">
                Custom Policy Benchmark Weights (auto-normalized by engine)
              </span>
              <span
                className={`font-mono ${
                  Math.round(blendTotalWeight) === 100
                    ? 'text-emerald-400'
                    : 'text-amber-300'
                }`}
              >
                Sum: {blendTotalWeight}%
              </span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
              {Object.entries(blendWeights).map(([bmId, weight]) => (
                <div key={bmId} className="flex flex-col gap-1 text-xs">
                  <div className="flex items-center justify-between gap-1">
                    <span className="text-slate-400 truncate">
                      {benchmarkMeta[bmId]?.short_name || bmId}
                    </span>
                    {Object.keys(blendWeights).length > 1 && (
                      <button
                        type="button"
                        onClick={() =>
                          setBlendWeights((prev) => {
                            const next = { ...prev };
                            delete next[bmId];
                            return next;
                          })
                        }
                        title={`Remove ${benchmarkMeta[bmId]?.short_name || bmId} from blend`}
                        className="text-slate-500 hover:text-rose-400 px-1 cursor-pointer"
                      >
                        ×
                      </button>
                    )}
                  </div>
                  <div className="flex items-center gap-1.5">
                    <input
                      type="number"
                      min="0"
                      max="100"
                      step="1"
                      value={weight}
                      onChange={(e) =>
                        setBlendWeights((prev) => ({
                          ...prev,
                          [bmId]: Math.max(0, Number(e.target.value) || 0),
                        }))
                      }
                      className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1 text-slate-100 font-mono"
                    />
                    <span className="text-slate-500">%</span>
                  </div>
                </div>
              ))}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
              <select
                value=""
                onChange={(e) => {
                  const id = e.target.value;
                  if (!id) return;
                  setBlendWeights((prev) => ({ ...prev, [id]: prev[id] ?? 10 }));
                }}
                aria-label="Add benchmark component to policy blend"
                className="bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1 text-xs text-slate-200 cursor-pointer"
              >
                <option value="">+ Add Benchmark Component...</option>
                {(data?.benchmark_catalog || [])
                  .filter((bm) => bm.id !== 'BLENDED' && !(bm.id in blendWeights))
                  .map((bm) => (
                    <option key={bm.id} value={bm.id}>
                      {bm.name}
                    </option>
                  ))}
              </select>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setBlendWeights(CLASSIC_BLEND_WEIGHTS);
                    setAppliedBlendParam(buildBlendParam(CLASSIC_BLEND_WEIGHTS));
                  }}
                  className="px-3 py-1 rounded-lg text-xs text-slate-400 hover:text-slate-200 bg-slate-800/60 cursor-pointer"
                >
                  50/30/15/5 (No REIT)
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setBlendWeights(DEFAULT_BLEND_WEIGHTS);
                    setAppliedBlendParam(buildBlendParam(DEFAULT_BLEND_WEIGHTS));
                  }}
                  className="px-3 py-1 rounded-lg text-xs text-slate-300 hover:text-slate-100 bg-slate-800/80 border border-slate-700 cursor-pointer"
                >
                  Reset 40/25/15/10/10 (w/ REIT)
                </button>
                <button
                  type="button"
                  onClick={handleApplyBlend}
                  className="px-3 py-1 rounded-lg text-xs font-semibold bg-purple-500/20 text-purple-200 border border-purple-500/40 hover:bg-purple-500/30 cursor-pointer"
                >
                  Apply Blend
                </button>
              </div>
            </div>
          </div>
        )}

        {adminStatusMsg && (
          <div className="flex items-center gap-2 text-xs px-3 py-2 rounded-lg bg-cyan-500/10 border border-cyan-500/30 text-cyan-200">
            <Info className="w-4 h-4 shrink-0" />
            <span>{adminStatusMsg}</span>
          </div>
        )}
      </div>

      {/* Loading / Error / Empty States */}
      {loading && !data && (
        <div className="flex flex-col items-center justify-center py-24 bg-slate-900/40 border border-slate-800 rounded-2xl gap-3">
          <Loader2 className="w-8 h-8 text-cyan-400 animate-spin" />
          <p className="text-sm text-slate-300 font-medium">
            Computing Historical Curve, TWR &amp; Benchmark Analytics...
          </p>
        </div>
      )}

      {error && (
        <div className="bg-rose-500/10 border border-rose-500/30 rounded-2xl p-5 flex items-start gap-3">
          <AlertCircle className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
          <div>
            <h3 className="text-sm font-semibold text-rose-300">
              Could not load Historical Performance
            </h3>
            <p className="text-xs text-rose-200/80 mt-1">{error}</p>
          </div>
        </div>
      )}

      {data && !data.has_data && !loading && (
        <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-8 text-center space-y-3">
          <Database className="w-10 h-10 text-cyan-400 mx-auto" />
          <h3 className="text-base font-semibold text-slate-100">
            No Historical Snapshots Found for Selected Filter
          </h3>
          <p className="text-xs text-slate-400 max-w-lg mx-auto">
            Click <strong>Snapshot Now</strong> to record today&apos;s live snapshot or{' '}
            <strong>Rebuild History</strong> to reconstruct daily history from your tradebooks,
            CAMS CAS, NPS, EPF, and PPF statements.
          </p>
        </div>
      )}

      {data && data.has_data && (
        <>
          {/* 5 KPI Summary Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            {/* Card 1: Net Worth & Period Gain */}
            <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-4 flex flex-col justify-between gap-2">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>Selected Scope Value</span>
                <TrendingUp className="w-4 h-4 text-cyan-400" />
              </div>
              <div className="text-2xl font-bold text-slate-100 tracking-tight">
                {formatInrCompact(kpis.end_value_inr, isMasked)}
              </div>
              <div className="text-xs space-y-0.5">
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Period Mkt Gain</span>
                  <span
                    className={`font-semibold ${
                      (kpis.period_market_gain_inr || 0) >= 0
                        ? 'text-emerald-400'
                        : 'text-rose-400'
                    }`}
                  >
                    {formatInrCompact(kpis.period_market_gain_inr, isMasked, true)}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">Net Inflows</span>
                  <span className="text-slate-300">
                    {formatInrCompact(kpis.period_net_inflows_inr, isMasked, true)}
                  </span>
                </div>
              </div>
            </div>

            {/* Card 2: Time-Weighted Return vs Benchmark */}
            <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-4 flex flex-col justify-between gap-2">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>TWR Return &amp; Alpha</span>
                <Award className="w-4 h-4 text-emerald-400" />
              </div>
              <div className="flex items-baseline gap-2">
                <span
                  className={`text-2xl font-bold tracking-tight ${
                    (kpis.period_twr_pct || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
                  }`}
                >
                  {formatPct(kpis.period_twr_pct, 2)}
                </span>
                {kpis.cagr_pct !== null && kpis.cagr_pct !== undefined && (
                  <span className="text-[11px] text-slate-400 font-mono">
                    ({formatPct(kpis.cagr_pct, 1)} CAGR)
                  </span>
                )}
              </div>
              <div className="text-xs space-y-0.5">
                <div className="flex items-center justify-between">
                  <span className="text-slate-400 truncate">{primaryBmName} TWR</span>
                  <span className="text-slate-200 font-mono">
                    {formatPct(kpis.benchmark_twr_pct, 2)}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Alpha</span>
                  <span
                    className={`font-semibold font-mono ${
                      (kpis.alpha_pct || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
                    }`}
                  >
                    {formatPct(kpis.alpha_pct, 2)}
                  </span>
                </div>
              </div>
            </div>

            {/* Card 3: PME What-If SIP Alpha & XIRR */}
            <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-4 flex flex-col justify-between gap-2">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>PME Rupee Alpha</span>
                <Layers className="w-4 h-4 text-purple-400" />
              </div>
              <div
                className={`text-2xl font-bold tracking-tight ${
                  (kpis.pme_rupee_alpha_inr || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
                }`}
              >
                {formatInrCompact(kpis.pme_rupee_alpha_inr, isMasked, true)}
              </div>
              <div className="text-xs space-y-0.5">
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Period XIRR</span>
                  <span className="text-cyan-300 font-mono">
                    {formatPct(kpis.period_xirr_pct, 2)}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">{primaryBmName} XIRR</span>
                  <span className="text-slate-300 font-mono">
                    {formatPct(kpis.pme_benchmark_xirr_pct, 2)}
                  </span>
                </div>
              </div>
            </div>

            {/* Card 4: Risk Profile (Max DD, Sharpe, Beta) */}
            <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-4 flex flex-col justify-between gap-2">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>Risk &amp; Drawdown</span>
                <Activity className="w-4 h-4 text-amber-400" />
              </div>
              <div className="flex items-baseline gap-2">
                <span className="text-2xl font-bold text-rose-400 tracking-tight">
                  {formatPct(kpis.max_drawdown_pct, 2, false)}
                </span>
                <span className="text-[11px] text-slate-500">Max DD</span>
              </div>
              <div className="text-xs space-y-0.5">
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">{primaryBmName} DD</span>
                  <span className="text-slate-300 font-mono">
                    {formatPct(kpis.benchmark_max_drawdown_pct, 2, false)}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Sharpe / Beta</span>
                  <span className="text-slate-200 font-mono">
                    {kpis.sharpe_ratio !== null && kpis.sharpe_ratio !== undefined
                      ? Number(kpis.sharpe_ratio).toFixed(2)
                      : '—'}{' '}
                    /{' '}
                    {kpis.beta_vs_benchmark !== null && kpis.beta_vs_benchmark !== undefined
                      ? Number(kpis.beta_vs_benchmark).toFixed(2)
                      : '—'}
                  </span>
                </div>
              </div>
            </div>

            {/* Card 5: All-Time High & Volatility */}
            <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-4 flex flex-col justify-between gap-2">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>Peak High &amp; Vol</span>
                <TrendingDown className="w-4 h-4 text-indigo-400" />
              </div>
              <div className="text-2xl font-bold text-slate-100 tracking-tight">
                {formatInrCompact(kpis.ath_net_worth_inr, isMasked)}
              </div>
              <div className="text-xs space-y-0.5">
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Peak Date</span>
                  <span className="text-slate-300">{formatShortDate(kpis.ath_date)}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">From Peak / Vol</span>
                  <span className="text-slate-200 font-mono">
                    {formatPct(kpis.pct_below_ath, 1, false)} /{' '}
                    {formatPct(kpis.volatility_ann_pct, 1, false)}
                  </span>
                </div>
              </div>
            </div>
          </div>

          {/* Main Interactive Chart Card */}
          <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-5 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              {/* 4 Chart Mode Tabs */}
              <div className="flex flex-wrap items-center gap-1.5">
                {CHART_MODES.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => setChartMode(m.id)}
                    className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
                      chartMode === m.id
                        ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
                        : 'bg-slate-800/60 text-slate-400 border border-slate-700/50 hover:text-slate-200'
                    }`}
                  >
                    {m.label}
                  </button>
                ))}
              </div>

              {/* Sub-toggle when in Net Worth mode */}
              {chartMode === 'net_worth' && (
                <button
                  type="button"
                  onClick={() => setNetWorthStacked((v) => !v)}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors cursor-pointer ${
                    netWorthStacked
                      ? 'bg-indigo-500/20 text-indigo-200 border-indigo-400/50'
                      : 'bg-slate-800/60 text-slate-300 border-slate-700/60'
                  }`}
                >
                  <BarChart3 className="w-3.5 h-3.5" />
                  <span>{netWorthStacked ? '8-Category Stacked' : 'Net Worth vs Invested'}</span>
                </button>
              )}
            </div>

            {/* Chart Viewport */}
            <div className="h-[400px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                {chartMode === 'net_worth' ? (
                  <AreaChart data={chartData} margin={{ top: 10, right: 16, left: 6, bottom: 8 }}>
                    <defs>
                      <linearGradient id="perfPortfolioGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#06b6d4" stopOpacity={0.35} />
                        <stop offset="95%" stopColor="#06b6d4" stopOpacity={0.02} />
                      </linearGradient>
                      <linearGradient id="perfInvestedGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#64748b" stopOpacity={0.22} />
                        <stop offset="95%" stopColor="#64748b" stopOpacity={0.02} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                    <XAxis
                      dataKey="date"
                      tickFormatter={formatShortDate}
                      tick={axisTickStyle}
                      axisLine={axisLineStyle}
                      tickLine={false}
                      minTickGap={36}
                    />
                    <YAxis
                      tickFormatter={(v) => (isMasked ? '••••' : formatInrCompact(v, false))}
                      tick={axisTickStyle}
                      axisLine={axisLineStyle}
                      tickLine={false}
                      width={78}
                    />
                    <Tooltip
                      content={
                        <PerformanceTooltip
                          chartMode="net_worth"
                          netWorthStacked={netWorthStacked}
                          isMasked={isMasked}
                          benchmarkMeta={benchmarkMeta}
                        />
                      }
                    />
                    {firstLiveDate && (
                      <ReferenceLine
                        x={firstLiveDate}
                        stroke="#10b981"
                        strokeDasharray="4 4"
                        label={{
                          value: 'Live EOD',
                          fill: '#10b981',
                          fontSize: 10,
                          position: 'insideTopRight',
                        }}
                      />
                    )}

                    {netWorthStacked && presentCategories.length > 0 ? (
                      presentCategories.map((cat) => {
                        const meta = ASSET_ALLOCATION_CATEGORIES[cat];
                        return (
                          <Area
                            key={cat}
                            type="monotone"
                            dataKey={`cat_${cat}`}
                            name={meta?.label || cat}
                            stackId="cats"
                            stroke={meta?.color || '#6366f1'}
                            fill={meta?.color || '#6366f1'}
                            fillOpacity={0.55}
                            strokeWidth={1.5}
                            dot={false}
                            isAnimationActive={false}
                          />
                        );
                      })
                    ) : (
                      <>
                        <Area
                          type="monotone"
                          dataKey="invested_inr"
                          name="Invested Cost"
                          stroke="#94a3b8"
                          strokeDasharray="4 3"
                          fill="url(#perfInvestedGrad)"
                          strokeWidth={1.75}
                          dot={false}
                          isAnimationActive={false}
                        />
                        <Area
                          type="monotone"
                          dataKey="portfolio_value_inr"
                          name="Net Worth"
                          stroke="#06b6d4"
                          fill="url(#perfPortfolioGrad)"
                          strokeWidth={2.5}
                          dot={false}
                          isAnimationActive={false}
                        />
                      </>
                    )}
                    {chartData.length > 24 && (
                      <Brush
                        dataKey="date"
                        height={24}
                        stroke="#06b6d4"
                        fill="rgba(15, 23, 42, 0.6)"
                        tickFormatter={formatShortDate}
                      />
                    )}
                  </AreaChart>
                ) : chartMode === 'twr' ? (
                  <LineChart data={chartData} margin={{ top: 10, right: 16, left: 6, bottom: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                    <XAxis
                      dataKey="date"
                      tickFormatter={formatShortDate}
                      tick={axisTickStyle}
                      axisLine={axisLineStyle}
                      tickLine={false}
                      minTickGap={36}
                    />
                    <YAxis
                      domain={['auto', 'auto']}
                      tickFormatter={(v) => `${Number(v).toFixed(0)}`}
                      tick={axisTickStyle}
                      axisLine={axisLineStyle}
                      tickLine={false}
                      width={52}
                    />
                    <ReferenceLine y={100} stroke="rgba(148,163,184,0.35)" strokeDasharray="3 3" />
                    {firstLiveDate && (
                      <ReferenceLine
                        x={firstLiveDate}
                        stroke="#10b981"
                        strokeDasharray="4 4"
                      />
                    )}
                    <Tooltip
                      content={
                        <PerformanceTooltip
                          chartMode="twr"
                          isMasked={isMasked}
                          benchmarkMeta={benchmarkMeta}
                        />
                      }
                    />
                    <Line
                      type="monotone"
                      dataKey="twr_index"
                      name="My Portfolio"
                      stroke="#06b6d4"
                      strokeWidth={3}
                      dot={false}
                      isAnimationActive={false}
                    />
                    {activeBenchmarks.map((bm) => (
                      <Line
                        key={bm.id}
                        type="monotone"
                        dataKey={`bm_twr_${bm.id}`}
                        name={bm.short_name || bm.id}
                        stroke={bm.color || '#a855f7'}
                        strokeWidth={2}
                        strokeDasharray={bm.id === 'BLENDED' ? '5 3' : undefined}
                        dot={false}
                        connectNulls
                        isAnimationActive={false}
                      />
                    ))}
                    {chartData.length > 24 && (
                      <Brush
                        dataKey="date"
                        height={24}
                        stroke="#06b6d4"
                        fill="rgba(15, 23, 42, 0.6)"
                        tickFormatter={formatShortDate}
                      />
                    )}
                  </LineChart>
                ) : chartMode === 'pme' ? (
                  <ComposedChart data={chartData} margin={{ top: 10, right: 16, left: 6, bottom: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                    <XAxis
                      dataKey="date"
                      tickFormatter={formatShortDate}
                      tick={axisTickStyle}
                      axisLine={axisLineStyle}
                      tickLine={false}
                      minTickGap={36}
                    />
                    <YAxis
                      tickFormatter={(v) => (isMasked ? '••••' : formatInrCompact(v, false))}
                      tick={axisTickStyle}
                      axisLine={axisLineStyle}
                      tickLine={false}
                      width={78}
                    />
                    <Tooltip
                      content={
                        <PerformanceTooltip
                          chartMode="pme"
                          isMasked={isMasked}
                          benchmarkMeta={benchmarkMeta}
                        />
                      }
                    />
                    <Area
                      type="monotone"
                      dataKey="invested_inr"
                      name="Invested Cost"
                      stroke="#94a3b8"
                      fill="rgba(148, 163, 184, 0.1)"
                      strokeDasharray="4 3"
                      strokeWidth={1.5}
                      dot={false}
                      isAnimationActive={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="portfolio_value_inr"
                      name="Actual Portfolio"
                      stroke="#06b6d4"
                      strokeWidth={3}
                      dot={false}
                      isAnimationActive={false}
                    />
                    {activeBenchmarks.map((bm) => (
                      <Line
                        key={bm.id}
                        type="monotone"
                        dataKey={`bm_pme_${bm.id}`}
                        name={`If SIP in ${bm.short_name || bm.id}`}
                        stroke={bm.color || '#a855f7'}
                        strokeWidth={2}
                        dot={false}
                        connectNulls
                        isAnimationActive={false}
                      />
                    ))}
                  </ComposedChart>
                ) : (
                  <AreaChart data={chartData} margin={{ top: 10, right: 16, left: 6, bottom: 8 }}>
                    <defs>
                      <linearGradient id="perfDdGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#f43f5e" stopOpacity={0.05} />
                        <stop offset="95%" stopColor="#f43f5e" stopOpacity={0.35} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                    <XAxis
                      dataKey="date"
                      tickFormatter={formatShortDate}
                      tick={axisTickStyle}
                      axisLine={axisLineStyle}
                      tickLine={false}
                      minTickGap={36}
                    />
                    <YAxis
                      domain={['auto', 0]}
                      tickFormatter={(v) => `${Number(v).toFixed(0)}%`}
                      tick={axisTickStyle}
                      axisLine={axisLineStyle}
                      tickLine={false}
                      width={52}
                    />
                    <ReferenceLine y={0} stroke="rgba(148,163,184,0.35)" />
                    <Tooltip
                      content={
                        <PerformanceTooltip
                          chartMode="drawdown"
                          isMasked={isMasked}
                          benchmarkMeta={benchmarkMeta}
                        />
                      }
                    />
                    <Area
                      type="monotone"
                      dataKey="drawdown_pct"
                      name="Portfolio Drawdown"
                      stroke="#f43f5e"
                      fill="url(#perfDdGrad)"
                      strokeWidth={2.2}
                      dot={false}
                      isAnimationActive={false}
                    />
                    {activeBenchmarks.slice(0, 2).map((bm) => (
                      <Line
                        key={bm.id}
                        type="monotone"
                        dataKey={`bm_dd_${bm.id}`}
                        name={`${bm.short_name || bm.id} Drawdown`}
                        stroke={bm.color || '#a855f7'}
                        strokeWidth={1.7}
                        strokeDasharray="4 3"
                        dot={false}
                        connectNulls
                        isAnimationActive={false}
                      />
                    ))}
                  </AreaChart>
                )}
              </ResponsiveContainer>
            </div>

            {/* Interactive Chart Legend Strip */}
            <div className="flex flex-wrap items-center gap-4 pt-2 border-t border-slate-800/70 text-xs text-slate-300">
              {chartMode === 'net_worth' && netWorthStacked ? (
                presentCategories.map((cat) => (
                  <span key={cat} className="flex items-center gap-1.5">
                    <span
                      className="w-2.5 h-2.5 rounded-sm"
                      style={{
                        backgroundColor: ASSET_ALLOCATION_CATEGORIES[cat]?.color || '#6366f1',
                      }}
                    />
                    {ASSET_ALLOCATION_CATEGORIES[cat]?.label || cat}
                  </span>
                ))
              ) : (
                <>
                  <span className="flex items-center gap-1.5 font-medium text-cyan-300">
                    <span className="w-3 h-0.5 bg-cyan-400 rounded" />
                    My Portfolio
                  </span>
                  {chartMode !== 'net_worth' &&
                    activeBenchmarks.map((bm) => (
                      <span key={bm.id} className="flex items-center gap-1.5 text-slate-300">
                        <span
                          className="w-3 h-0.5 rounded"
                          style={{ backgroundColor: bm.color || '#a855f7' }}
                        />
                        {bm.short_name || bm.id}
                      </span>
                    ))}
                  {firstLiveDate && (
                    <span className="flex items-center gap-1.5 text-emerald-400 ml-auto">
                      <span className="w-3 h-0.5 border-t border-dashed border-emerald-400" />
                      Live EOD starts {formatShortDate(firstLiveDate)}
                    </span>
                  )}
                </>
              )}
            </div>
          </div>

          {/* Side-by-Side Multi-Benchmark Comparison Scorecard */}
          {Array.isArray(data.benchmarks_meta) && data.benchmarks_meta.length > 0 && (
            <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-5 space-y-3">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Award className="w-4 h-4 text-emerald-400" />
                  <h3 className="text-sm font-semibold text-slate-100">
                    Side-by-Side Benchmark Scorecard ({kpis.start_date} → {kpis.end_date})
                  </h3>
                </div>
                <span className="text-[11px] text-slate-400">
                  Click <strong>Set Primary</strong> on any benchmark to update KPI Alpha &amp; the Apr–Mar Heatmap
                </span>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-slate-800 text-slate-400">
                      <th className="text-left py-2 px-2.5 font-semibold">Portfolio / Benchmark</th>
                      <th className="text-right py-2 px-2.5 font-semibold">Period TWR</th>
                      <th className="text-right py-2 px-2.5 font-semibold">Portfolio Alpha</th>
                      <th className="text-right py-2 px-2.5 font-semibold">Max Drawdown</th>
                      <th className="text-right py-2 px-2.5 font-semibold">What-If SIP (PME)</th>
                      <th className="text-right py-2 px-2.5 font-semibold">PME XIRR</th>
                      <th className="text-right py-2 px-2.5 font-semibold">Rupee Alpha</th>
                      <th className="text-right py-2 px-2.5 font-semibold">Primary</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    <tr className="bg-cyan-500/5">
                      <td className="py-2.5 px-2.5 font-semibold text-cyan-300 flex items-center gap-2">
                        <span className="w-2.5 h-2.5 rounded-full bg-cyan-400" />
                        My Portfolio ({owner === 'ALL' ? 'All Family' : owner})
                      </td>
                      <td
                        className={`text-right py-2.5 px-2.5 font-mono font-bold ${
                          (kpis.period_twr_pct || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
                        }`}
                      >
                        {formatPct(kpis.period_twr_pct, 2)}
                      </td>
                      <td className="text-right py-2.5 px-2.5 text-slate-500 font-mono">Baseline</td>
                      <td className="text-right py-2.5 px-2.5 font-mono text-rose-300">
                        {formatPct(kpis.max_drawdown_pct, 2, false)}
                      </td>
                      <td className="text-right py-2.5 px-2.5 font-semibold text-slate-100">
                        {formatInrCompact(kpis.end_value_inr, isMasked)}
                      </td>
                      <td className="text-right py-2.5 px-2.5 font-mono text-cyan-300">
                        {formatPct(kpis.period_xirr_pct, 2)}
                      </td>
                      <td className="text-right py-2.5 px-2.5 text-slate-500 font-mono">—</td>
                      <td className="text-right py-2.5 px-2.5 text-slate-500">—</td>
                    </tr>

                    {data.benchmarks_meta.map((bm) => {
                      const bmRet = Number(bm.total_return_pct ?? 0);
                      const portAlpha =
                        kpis.period_twr_pct !== null && kpis.period_twr_pct !== undefined
                          ? Number(kpis.period_twr_pct) - bmRet
                          : null;
                      const rupeeAlpha =
                        bm.pme_end_value_inr !== null &&
                        bm.pme_end_value_inr !== undefined &&
                        kpis.end_value_inr !== null &&
                        kpis.end_value_inr !== undefined
                          ? Number(kpis.end_value_inr) - Number(bm.pme_end_value_inr)
                          : null;
                      const isPrimary = primaryBenchmark === bm.id;

                      return (
                        <tr
                          key={bm.id}
                          className={isPrimary ? 'bg-slate-800/40' : 'hover:bg-slate-800/20'}
                        >
                          <td className="py-2 px-2.5 font-medium text-slate-200 flex items-center gap-2">
                            <span
                              className="w-2.5 h-2.5 rounded-full shrink-0"
                              style={{ backgroundColor: bm.color || '#a855f7' }}
                            />
                            <span>{bm.name}</span>
                          </td>
                          <td
                            className={`text-right py-2 px-2.5 font-mono ${
                              bmRet >= 0 ? 'text-emerald-300' : 'text-rose-300'
                            }`}
                          >
                            {formatPct(bmRet, 2)}
                          </td>
                          <td
                            className={`text-right py-2 px-2.5 font-mono font-semibold ${
                              (portAlpha || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
                            }`}
                          >
                            {formatPct(portAlpha, 2)}
                          </td>
                          <td className="text-right py-2 px-2.5 font-mono text-rose-300/90">
                            {formatPct(bm.max_drawdown_pct, 2, false)}
                          </td>
                          <td className="text-right py-2 px-2.5 text-slate-200">
                            {formatInrCompact(bm.pme_end_value_inr, isMasked)}
                          </td>
                          <td className="text-right py-2 px-2.5 font-mono text-slate-300">
                            {formatPct(bm.pme_xirr_pct, 2)}
                          </td>
                          <td
                            className={`text-right py-2 px-2.5 font-semibold ${
                              (rupeeAlpha || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
                            }`}
                          >
                            {formatInrCompact(rupeeAlpha, isMasked, true)}
                          </td>
                          <td className="text-right py-2 px-2.5">
                            {isPrimary ? (
                              <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-cyan-500/20 text-cyan-300 border border-cyan-500/40">
                                Active
                              </span>
                            ) : (
                              <button
                                type="button"
                                onClick={() => handleSelectPrimaryBenchmark(bm.id)}
                                className="px-2 py-0.5 rounded-full text-[10px] font-medium bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 cursor-pointer"
                              >
                                Set Primary
                              </button>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Monthly & Financial Year (Apr–Mar) Returns Heatmap */}
          {Array.isArray(data.monthly_returns) && data.monthly_returns.length > 0 && (
            <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-5 space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <Calendar className="w-4 h-4 text-cyan-400" />
                  <h3 className="text-sm font-semibold text-slate-100">
                    Monthly &amp; Financial Year Returns (Apr–Mar)
                  </h3>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    value={primaryBenchmark}
                    onChange={(e) => handleSelectPrimaryBenchmark(e.target.value)}
                    aria-label="Heatmap Benchmark Comparison"
                    className="bg-slate-950/70 border border-slate-700/70 rounded-lg px-2.5 py-1 text-xs text-slate-200 cursor-pointer"
                  >
                    {(data?.benchmark_catalog || []).map((bm) => (
                      <option key={bm.id} value={bm.id}>
                        vs {bm.short_name || bm.name}
                      </option>
                    ))}
                  </select>
                  <div className="flex items-center bg-slate-950/60 border border-slate-800 rounded-lg p-0.5 text-xs">
                    {[
                      { id: 'portfolio_pct', label: 'Portfolio %' },
                      { id: 'alpha_pct', label: `Alpha vs ${primaryBmName}` },
                      { id: 'benchmark_pct', label: `${primaryBmName} %` },
                    ].map((opt) => (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => setHeatmapMetric(opt.id)}
                        className={`px-2.5 py-1 rounded-md font-medium transition-colors cursor-pointer ${
                          heatmapMetric === opt.id
                            ? 'bg-slate-800 text-cyan-300'
                            : 'text-slate-400 hover:text-slate-200'
                        }`}
                      >
                        {opt.label}
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-xs border-separate border-spacing-1">
                  <thead>
                    <tr className="text-slate-400">
                      <th className="text-left py-1.5 px-2 font-semibold">FY</th>
                      {FY_MONTH_KEYS.map((m) => (
                        <th key={m} className="text-center py-1.5 px-1.5 font-medium">
                          {m}
                        </th>
                      ))}
                      <th className="text-right py-1.5 px-2 font-semibold text-slate-200">
                        FY Total
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.monthly_returns.map((fyRow) => {
                      const fyTotalVal =
                        heatmapMetric === 'alpha_pct'
                          ? fyRow.fy_alpha_pct
                          : heatmapMetric === 'benchmark_pct'
                            ? fyRow.fy_benchmark_pct
                            : fyRow.fy_portfolio_pct;
                      return (
                        <tr key={fyRow.fy_label}>
                          <td className="py-1.5 px-2 font-semibold text-slate-200 whitespace-nowrap">
                            {fyRow.fy_label}
                          </td>
                          {FY_MONTH_KEYS.map((m) => {
                            const cell = fyRow.months?.[m];
                            const val = cell ? cell[heatmapMetric] : null;
                            return (
                              <td
                                key={m}
                                title={
                                  cell
                                    ? `${m} ${fyRow.fy_label}: Portfolio ${formatPct(
                                        cell.portfolio_pct,
                                        2
                                      )} | ${primaryBmName} ${formatPct(
                                        cell.benchmark_pct,
                                        2
                                      )} | Alpha ${formatPct(cell.alpha_pct, 2)}`
                                    : undefined
                                }
                                className={`text-center py-1.5 px-1.5 rounded border font-mono text-[11px] ${getHeatmapCellStyle(
                                  val,
                                  heatmapMetric === 'alpha_pct'
                                )}`}
                              >
                                {val !== null && val !== undefined ? formatPct(val, 1) : '—'}
                              </td>
                            );
                          })}
                          <td
                            className={`text-right py-1.5 px-2 rounded border font-mono font-semibold ${getHeatmapCellStyle(
                              fyTotalVal,
                              heatmapMetric === 'alpha_pct'
                            )}`}
                          >
                            {fyTotalVal !== null && fyTotalVal !== undefined
                              ? formatPct(fyTotalVal, 1)
                              : '—'}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Coverage & Data Quality Provenance Footer */}
          <div className="bg-slate-900/40 border border-slate-800/80 rounded-xl px-4 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs text-slate-400">
            <div className="flex flex-wrap items-center gap-3">
              <span className="flex items-center gap-1.5 text-slate-300 font-medium">
                <ShieldCheck className="w-4 h-4 text-emerald-400" />
                History Store ({coverage.dialect || 'sqlite'})
              </span>
              <span>
                Reconstructed:{' '}
                <strong className="text-amber-300">{coverage.reconstructed_days || 0}d</strong>
                {coverage.earliest_reconstructed
                  ? ` (${coverage.earliest_reconstructed} → ${coverage.latest_reconstructed})`
                  : ''}
              </span>
              <span>
                Live EOD:{' '}
                <strong className="text-emerald-300">{coverage.live_days || 0}d</strong>
                {coverage.earliest_live_snapshot
                  ? ` (${coverage.earliest_live_snapshot} → ${coverage.latest_live_snapshot})`
                  : ''}
              </span>
            </div>
            <span className="text-[11px] text-slate-500">
              PME accounts for external cashflows via Modified Dietz &amp; TWR chaining; live EOD
              snapshots supersede reconstructed points automatically.
            </span>
          </div>
        </>
      )}
    </div>
  );
}
