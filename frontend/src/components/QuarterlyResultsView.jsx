import React, { useState, useEffect } from 'react';
import {
  FileSpreadsheet,
  TrendingUp,
  TrendingDown,
  Building2,
  PieChart,
  Search,
  Filter,
  CheckCircle2,
  Clock,
  AlertCircle,
  RefreshCw,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Sparkles,
  Info,
  Calendar,
  Presentation,
  FileText,
  Coins,
  Percent,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import PdfViewerModal from './PdfViewerModal';

const FY_COLUMNS = ['FY17', 'FY18', 'FY19', 'FY20', 'FY21', 'FY22', 'FY23', 'FY24', 'FY25', 'FY26'];

export default function QuarterlyResultsView({ isMasked = false }) {
  const { authFetch } = useAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [error, setError] = useState(null);
  const [viewMode, setViewMode] = useState('QUARTERLY'); // 'QUARTERLY' | 'DIVIDENDS'
  const [divDisplayMode, setDivDisplayMode] = useState('YIELD'); // 'YIELD' | 'AMOUNT'
  const [activeFilter, setActiveFilter] = useState('ALL'); // ALL | EQUITY | REIT | DECLARED | PENDING
  const [searchTerm, setSearchTerm] = useState('');
  const [sortBy, setSortBy] = useState('WEIGHT_DESC');
  const [expandedRows, setExpandedRows] = useState(new Set());
  const [activePdfModal, setActivePdfModal] = useState({
    isOpen: false,
    asset: null,
    initialDocType: 'PRESENTATION'
  });

  const fetchResults = async (force = false) => {
    if (force) setIsRefreshing(true);
    else setLoading(true);
    setError(null);

    try {
      const res = await authFetch(`/api/results/tracker${force ? '?force=true' : ''}`);
      if (!res.ok) throw new Error(`API returned HTTP ${res.status}`);
      const json = await res.json();
      setData(json);
    } catch (err) {
      console.error('Error fetching quarterly results:', err);
      setError(err.message || 'Failed to fetch quarterly results');
    } finally {
      setLoading(false);
      setIsRefreshing(false);
    }
  };

  useEffect(() => {
    fetchResults(false);
  }, []);

  const toggleRow = (symbol) => {
    setExpandedRows((prev) => {
      const next = new Set(prev);
      if (next.has(symbol)) next.delete(symbol);
      else next.add(symbol);
      return next;
    });
  };

  const results = data?.results || [];
  const summary = data?.summary || {};

  // Filtering
  const filteredResults = results.filter((item) => {
    // Search
    if (searchTerm) {
      const q = searchTerm.toLowerCase();
      const matchSym = item.symbol.toLowerCase().includes(q);
      const matchName = item.name.toLowerCase().includes(q);
      if (!matchSym && !matchName) return false;
    }

    // Filter pill
    if (activeFilter === 'EQUITY') return item.asset_type === 'Equity';
    if (activeFilter === 'REIT') return item.asset_type === 'REIT/InvIT';
    if (activeFilter === 'DECLARED') return item.status === 'DECLARED' || (item.status && item.status.includes('CONFIRMED'));
    if (activeFilter === 'PENDING') return item.status === 'PENDING' || (item.status && item.status.includes('BOARD'));

    return true;
  });

  // Sorting
  filteredResults.sort((a, b) => {
    if (sortBy === 'WEIGHT_DESC') return (b.current_value || 0) - (a.current_value || 0);
    if (sortBy === 'DIV_YIELD_DESC') return (b.dividend_yield_cmp || -999) - (a.dividend_yield_cmp || -999);
    if (sortBy === 'REV_YOY_DESC') return (b.revenue_yoy_pct || -999) - (a.revenue_yoy_pct || -999);
    if (sortBy === 'PAT_YOY_DESC') return (b.pat_yoy_pct || -999) - (a.pat_yoy_pct || -999);
    if (sortBy === 'NAME_ASC') return a.name.localeCompare(b.name);
    return 0;
  });

  const formatCurrency = (val) => {
    if (val === null || val === undefined) return '—';
    if (isMasked) return '₹••••••';
    return `₹${Math.round(val).toLocaleString('en-IN')}`;
  };

  const formatGrowth = (val, isPct = true) => {
    if (val === null || val === undefined) return <span className="text-slate-500">—</span>;
    const isPos = val > 0;
    const isZero = val === 0;
    const color = isZero ? 'text-slate-400' : isPos ? 'text-emerald-400' : 'text-rose-400';
    const bg = isZero ? 'bg-slate-800/40' : isPos ? 'bg-emerald-500/10' : 'bg-rose-500/10';
    return (
      <span className={`inline-flex items-center px-1.5 py-0.5 rounded text-[11px] font-semibold font-mono ${color} ${bg}`}>
        {isPos ? '+' : ''}{val.toFixed(1)}{isPct ? '%' : ''}
      </span>
    );
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[420px] space-y-4">
        <RefreshCw className="w-8 h-8 text-cyan-400 animate-spin" />
        <p className="text-sm text-slate-400">Loading quarterly earnings & historical performance...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-6 rounded-2xl bg-rose-500/10 border border-rose-500/20 text-rose-300 space-y-3">
        <div className="flex items-center gap-2 font-bold text-base">
          <AlertCircle className="w-5 h-5 text-rose-400" />
          <span>Error loading Quarterly Results</span>
        </div>
        <p className="text-xs text-rose-300/80">{error}</p>
        <button
          onClick={() => fetchResults(true)}
          className="px-4 py-2 rounded-xl text-xs font-semibold bg-rose-600 hover:bg-rose-500 text-white transition flex items-center gap-1.5 cursor-pointer"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          <span>Retry Sync</span>
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* KPI Cards Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Tracked Assets */}
        <div className="p-4 rounded-2xl bg-slate-900/90 border border-slate-800 relative overflow-hidden">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400">Tracked Companies</span>
            <Building2 className="w-4 h-4 text-cyan-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-2xl font-black text-slate-100">{summary.total_tracked_assets || 0}</span>
            <span className="text-xs text-slate-400 font-mono">({formatCurrency(summary.total_tracked_value_inr)})</span>
          </div>
          <div className="mt-1 flex items-center gap-2 text-[11px] text-slate-400">
            <span>Direct Stocks & REITs</span>
          </div>
        </div>

        {/* Results Declared */}
        <div className="p-4 rounded-2xl bg-slate-900/90 border border-slate-800 relative overflow-hidden">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400">Declared This Quarter</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-2xl font-black text-emerald-400">{summary.declared_count || 0}</span>
            <span className="text-xs text-slate-400 font-mono">/ {summary.total_tracked_assets || 0} ({summary.declared_pct || 0}%)</span>
          </div>
          <div className="mt-1 flex items-center gap-2 text-[11px] text-slate-400">
            <span className="text-amber-400 font-medium">{summary.scheduled_count || 0} scheduled</span>
            <span>•</span>
            <span>{summary.pending_count || 0} upcoming</span>
          </div>
        </div>

        {/* Weighted YoY Sales */}
        <div className="p-4 rounded-2xl bg-slate-900/90 border border-slate-800 relative overflow-hidden">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400">Portfolio Sales Growth</span>
            <TrendingUp className="w-4 h-4 text-blue-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-2xl font-black text-blue-400">
              {summary.weighted_revenue_growth_yoy !== null ? `+${summary.weighted_revenue_growth_yoy}%` : '—'}
            </span>
            <span className="text-[11px] text-slate-400">YoY Weighted</span>
          </div>
          <div className="mt-1 text-[11px] text-slate-400">Across declared holdings</div>
        </div>

        {/* Weighted YoY Profit */}
        <div className="p-4 rounded-2xl bg-slate-900/90 border border-slate-800 relative overflow-hidden">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400">Portfolio PAT Growth</span>
            <TrendingUp className="w-4 h-4 text-purple-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-2xl font-black text-purple-400">
              {summary.weighted_pat_growth_yoy !== null ? `+${summary.weighted_pat_growth_yoy}%` : '—'}
            </span>
            <span className="text-[11px] text-slate-400">YoY Weighted</span>
          </div>
          <div className="mt-1 text-[11px] text-slate-400">Across declared holdings</div>
        </div>
      </div>

      {/* Top View Mode Switcher */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 bg-slate-900/90 p-2.5 rounded-2xl border border-slate-800">
        <div className="flex items-center gap-1.5 p-1 rounded-xl bg-slate-950/80 border border-slate-800">
          <button
            onClick={() => setViewMode('QUARTERLY')}
            className={`px-3 py-1.5 rounded-lg text-xs font-bold transition flex items-center gap-1.5 cursor-pointer ${
              viewMode === 'QUARTERLY'
                ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 shadow-sm'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <Building2 className="w-3.5 h-3.5 text-cyan-400" />
            <span>Quarterly Results (Q2 Live)</span>
          </button>
          <button
            onClick={() => setViewMode('DIVIDENDS')}
            className={`px-3 py-1.5 rounded-lg text-xs font-bold transition flex items-center gap-1.5 cursor-pointer ${
              viewMode === 'DIVIDENDS'
                ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 shadow-sm'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <Coins className="w-3.5 h-3.5 text-emerald-400" />
            <span>10-Yr Dividend & Yield on CMP</span>
          </button>
        </div>

        {viewMode === 'DIVIDENDS' ? (
          <div className="flex items-center gap-2">
            <span className="text-[11px] font-medium text-slate-400">View Metric:</span>
            <div className="flex items-center gap-1 p-0.5 rounded-xl bg-slate-950/80 border border-slate-800 text-[11px]">
              <button
                onClick={() => setDivDisplayMode('YIELD')}
                className={`px-2.5 py-1 rounded-lg font-bold transition cursor-pointer ${
                  divDisplayMode === 'YIELD'
                    ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                % Yield on Stock Price
              </button>
              <button
                onClick={() => setDivDisplayMode('AMOUNT')}
                className={`px-2.5 py-1 rounded-lg font-bold transition cursor-pointer ${
                  divDisplayMode === 'AMOUNT'
                    ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/30'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                ₹ Dividend / DPU Payout
              </button>
            </div>
          </div>
        ) : (
          <div className="text-[11px] text-slate-400 flex items-center gap-1.5 font-mono">
            <span className="inline-block w-2 h-2 rounded-full bg-emerald-400" />
            <span>Q2 Live Earnings & DPU Declarations</span>
          </div>
        )}
      </div>

      {/* Control Bar: Filters, Search, Sort & Refresh */}
      <div className="p-4 rounded-2xl bg-slate-900/70 border border-slate-800/80 space-y-3">
        <div className="flex flex-col md:flex-row items-stretch md:items-center justify-between gap-3">
          {/* Filter Pills */}
          <div className="flex items-center gap-1.5 overflow-x-auto pb-1 md:pb-0 scrollbar-none">
            {[
              { id: 'ALL', label: `All (${results.length})` },
              { id: 'EQUITY', label: `Listed Stocks (${results.filter((x) => x.asset_type === 'Equity').length})` },
              { id: 'REIT', label: `REITs & InvITs (${results.filter((x) => x.asset_type === 'REIT/InvIT').length})` },
              { id: 'DECLARED', label: `Declared (${results.filter((x) => x.status === 'DECLARED' || (x.status && x.status.includes('CONFIRMED'))).length})` },
              { id: 'PENDING', label: `Scheduled / Pending (${results.filter((x) => x.status === 'PENDING' || (x.status && x.status.includes('BOARD'))).length})` },
            ].map((f) => (
              <button
                key={f.id}
                onClick={() => setActiveFilter(f.id)}
                className={`px-3 py-1 rounded-xl text-xs font-bold transition whitespace-nowrap cursor-pointer ${
                  activeFilter === f.id
                    ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 shadow-sm'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/50 border border-transparent'
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>

          {/* Action buttons: Search & Refresh */}
          <div className="flex items-center gap-2">
            <div className="relative flex-1 md:w-60">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                placeholder="Search symbol or name..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="w-full pl-8 pr-3 py-1.5 rounded-xl bg-slate-950/80 border border-slate-800 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-cyan-400"
              />
            </div>

            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
              className="px-3 py-1.5 rounded-xl bg-slate-950/80 border border-slate-800 text-xs text-slate-300 focus:outline-none focus:border-cyan-400 cursor-pointer"
            >
              <option value="WEIGHT_DESC">Portfolio Weight (Highest)</option>
              <option value="DIV_YIELD_DESC">Dividend Yield on CMP</option>
              <option value="REV_YOY_DESC">Sales YoY Growth</option>
              <option value="PAT_YOY_DESC">PAT YoY Growth</option>
              <option value="NAME_ASC">Company Name (A-Z)</option>
            </select>

            <button
              onClick={() => fetchResults(true)}
              disabled={isRefreshing}
              className="px-3 py-1.5 rounded-xl text-xs font-semibold bg-cyan-600/20 hover:bg-cyan-600/30 text-cyan-300 border border-cyan-500/30 transition flex items-center gap-1.5 cursor-pointer disabled:opacity-50 shrink-0"
              title="Refresh quarterly results from Screener and exchanges"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isRefreshing ? 'animate-spin' : ''}`} />
              <span className="hidden sm:inline">{isRefreshing ? 'Syncing...' : 'Refresh'}</span>
            </button>
          </div>
        </div>
      </div>

      {/* Main Results Table */}
      <div className="rounded-2xl bg-slate-900/90 border border-slate-800 overflow-hidden shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-800 bg-slate-950/40 text-[11px] font-bold text-slate-400 uppercase tracking-wider">
                <th className="py-3 px-4">Company / Asset</th>
                <th className="py-3 px-3">Type</th>
                {viewMode === 'QUARTERLY' ? (
                  <>
                    <th className="py-3 px-3">Latest Status</th>
                    <th className="py-3 px-3 text-right">Annual Div (₹)</th>
                    <th className="py-3 px-3 text-right">Yield % (CMP)</th>
                    <th className="py-3 px-3 text-right">Revenue (₹ Cr)</th>
                    <th className="py-3 px-3 text-right">OPM %</th>
                    <th className="py-3 px-3 text-right">PAT (₹ Cr)</th>
                    <th className="py-3 px-3 text-right">EPS / DPU</th>
                  </>
                ) : (
                  <>
                    <th className="py-3 px-3 text-right">Current Price</th>
                    {FY_COLUMNS.map((fy) => (
                      <th key={fy} className="py-3 px-2 text-right font-mono">{fy}</th>
                    ))}
                    <th className="py-3 px-3 text-right">5y Avg Yield</th>
                  </>
                )}
                <th className="py-3 px-3 text-center">History</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 text-xs">
              {filteredResults.length === 0 ? (
                <tr>
                  <td colSpan={viewMode === 'DIVIDENDS' ? 15 : 10} className="py-12 text-center text-slate-500">
                    No matching assets found for current filter.
                  </td>
                </tr>
              ) : (
                filteredResults.map((item) => {
                  const isExpanded = expandedRows.has(item.symbol);
                  const isReit = item.asset_type === 'REIT/InvIT';
                  const cmpVal = item.cmp || (item.shares ? item.current_value / item.shares : 0);

                  return (
                    <React.Fragment key={item.symbol}>
                      <tr
                        onClick={() => toggleRow(item.symbol)}
                        className={`hover:bg-slate-800/30 transition cursor-pointer ${
                          isExpanded ? 'bg-cyan-500/5' : ''
                        }`}
                      >
                        {/* Company & Weight */}
                        <td className="py-3 px-4">
                          <div className="flex items-center gap-2">
                            <span className="font-bold text-slate-100 text-sm">{item.symbol}</span>
                            {item.weight_pct > 0 && (
                              <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-800 text-cyan-400">
                                {item.weight_pct}%
                              </span>
                            )}
                          </div>
                          <div className="text-[11px] text-slate-400 truncate max-w-[220px]" title={item.name}>
                            {item.name}
                          </div>
                          <div className="text-[10px] text-slate-500 font-mono">
                            {formatCurrency(item.current_value)} ({Math.round(item.shares || 0)} shares)
                          </div>
                        </td>

                        {/* Type */}
                        <td className="py-3 px-3">
                          <div className="flex flex-col gap-1 items-start">
                            <span
                              className={`inline-block px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                isReit
                                  ? 'bg-purple-500/15 text-purple-300 border border-purple-500/30'
                                  : 'bg-blue-500/15 text-blue-300 border border-blue-500/30'
                              }`}
                            >
                              {isReit ? 'REIT / InvIT' : 'Equity'}
                            </span>
                          </div>
                        </td>

                        {/* QUARTERLY VIEW MODE COLUMNS */}
                        {viewMode === 'QUARTERLY' && (
                          <>
                            {/* Latest Status */}
                            <td className="py-3 px-3">
                              <div className="flex flex-col gap-0.5">
                                <span
                                  className={`inline-flex items-center gap-1 font-semibold text-[11px] ${
                                    item.status === 'DECLARED' || (item.status && item.status.includes('CONFIRMED'))
                                      ? 'text-emerald-400'
                                      : item.status && item.status.includes('BOARD')
                                      ? 'text-amber-400'
                                      : 'text-slate-300'
                                  }`}
                                >
                                  {item.status === 'DECLARED' || (item.status && item.status.includes('CONFIRMED')) ? (
                                    <CheckCircle2 className="w-3 h-3 text-emerald-400 shrink-0" />
                                  ) : item.status && item.status.includes('BOARD') ? (
                                    <Calendar className="w-3 h-3 text-amber-400 shrink-0" />
                                  ) : (
                                    <Clock className="w-3 h-3 text-slate-400 shrink-0" />
                                  )}
                                  <span>{item.status_label || item.status}</span>
                                </span>
                                {item.board_meeting_date && (
                                  <span className="text-[10px] text-amber-300/80 font-mono">
                                    BM: {item.board_meeting_date}
                                  </span>
                                )}
                                {item.declaration_date && (
                                  <span className="text-[10px] text-slate-500 font-mono">
                                    Decl: {item.declaration_date}
                                  </span>
                                )}

                                {/* In-table Quick Pop-up Triggers */}
                                {((item.documents && item.documents.length > 0) || item.presentation_url || item.filing_url) && (
                                  <div className="flex items-center gap-1 mt-1 flex-wrap">
                                    {(item.presentation_url || (item.documents && item.documents.some((d) => d.type === 'PRESENTATION'))) && (
                                      <button
                                        type="button"
                                        onClick={(e) => {
                                          e.stopPropagation();
                                          setActivePdfModal({
                                            isOpen: true,
                                            asset: item,
                                            initialDocType: 'PRESENTATION',
                                          });
                                        }}
                                        className="text-[9px] px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300 hover:bg-amber-500/25 border border-amber-500/30 flex items-center gap-1 font-mono transition cursor-pointer"
                                        title="View Investor Presentation in pop-up window"
                                      >
                                        <Presentation className="w-2.5 h-2.5 text-amber-400" />
                                        <span>PPT</span>
                                      </button>
                                    )}
                                    {(item.filing_url || (item.documents && item.documents.some((d) => d.type === 'OUTCOME'))) && (
                                      <button
                                        type="button"
                                        onClick={(e) => {
                                          e.stopPropagation();
                                          setActivePdfModal({
                                            isOpen: true,
                                            asset: item,
                                            initialDocType: 'OUTCOME',
                                          });
                                        }}
                                        className="text-[9px] px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 hover:bg-emerald-500/25 border border-emerald-500/30 flex items-center gap-1 font-mono transition cursor-pointer"
                                        title="View Financial Results Filing in pop-up window"
                                      >
                                        <FileText className="w-2.5 h-2.5 text-emerald-400" />
                                        <span>PDF</span>
                                      </button>
                                    )}
                                  </div>
                                )}
                              </div>
                            </td>

                            {/* Annual Div (₹) */}
                            <td className="py-3 px-3 text-right font-mono">
                              {item.annual_dividend !== null && item.annual_dividend !== undefined ? (
                                <div className="flex flex-col items-end">
                                  <span className="font-bold text-slate-100">
                                    ₹{item.annual_dividend.toFixed(2)}
                                  </span>
                                  <span className="text-[9px] text-slate-500 uppercase tracking-tight">
                                    {isReit ? 'DPU/Yr' : 'Per Share'}
                                  </span>
                                </div>
                              ) : (
                                <span className="text-slate-500 font-mono">—</span>
                              )}
                            </td>

                            {/* Dividend Yield on CMP */}
                            <td className="py-3 px-3 text-right font-mono">
                              {item.dividend_yield_cmp !== null && item.dividend_yield_cmp !== undefined ? (
                                <div className="flex flex-col items-end">
                                  <span className={`font-bold px-1.5 py-0.5 rounded text-[11px] ${
                                    item.dividend_yield_cmp >= 8.0
                                      ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                                      : item.dividend_yield_cmp >= 5.0
                                      ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'
                                      : 'bg-slate-800 text-slate-300'
                                  }`}>
                                    {item.dividend_yield_cmp.toFixed(1)}%
                                  </span>
                                  {item.five_yr_avg_yield && (
                                    <span className="text-[9px] text-slate-500 mt-0.5" title="5-Year Average Yield on Current Stock Price">
                                      5y: {item.five_yr_avg_yield.toFixed(1)}%
                                    </span>
                                  )}
                                </div>
                              ) : (
                                <span className="text-slate-500 font-mono">—</span>
                              )}
                            </td>

                            {/* Revenue (₹ Cr) with QoQ & YoY */}
                            <td className="py-3 px-3 text-right">
                              {item.revenue_cr !== null ? (
                                <div className="flex flex-col items-end">
                                  <span className="font-mono font-bold text-slate-100">
                                    ₹{item.revenue_cr.toLocaleString('en-IN')}
                                  </span>
                                  <div className="flex items-center gap-1 mt-0.5 text-[10px]">
                                    <span className="text-slate-500">YoY:</span>
                                    {formatGrowth(item.revenue_yoy_pct)}
                                  </div>
                                </div>
                              ) : (
                                <span className="text-slate-500 font-mono">—</span>
                              )}
                            </td>

                            {/* OPM % */}
                            <td className="py-3 px-3 text-right font-mono">
                              {item.opm_pct !== null ? (
                                <span className="font-semibold text-slate-200">{item.opm_pct}%</span>
                              ) : (
                                <span className="text-slate-500">—</span>
                              )}
                            </td>

                            {/* PAT (₹ Cr) with YoY */}
                            <td className="py-3 px-3 text-right">
                              {item.pat_cr !== null ? (
                                <div className="flex flex-col items-end">
                                  <span className="font-mono font-bold text-slate-100">
                                    ₹{item.pat_cr.toLocaleString('en-IN')}
                                  </span>
                                  <div className="flex items-center gap-1 mt-0.5 text-[10px]">
                                    <span className="text-slate-500">YoY:</span>
                                    {formatGrowth(item.pat_yoy_pct)}
                                  </div>
                                </div>
                              ) : (
                                <span className="text-slate-500 font-mono">—</span>
                              )}
                            </td>

                            {/* EPS / DPU */}
                            <td className="py-3 px-3 text-right font-mono">
                              {item.dpu !== null ? (
                                <div className="flex flex-col items-end">
                                  <span className="font-bold text-emerald-400">₹{item.dpu.toFixed(2)}</span>
                                  <span className="text-[9px] text-slate-400 uppercase tracking-tight">DPU / Unit</span>
                                </div>
                              ) : item.eps !== null ? (
                                <div className="flex flex-col items-end">
                                  <span className="font-semibold text-slate-200">₹{item.eps.toFixed(2)}</span>
                                  <span className="text-[9px] text-slate-500 uppercase tracking-tight">EPS</span>
                                </div>
                              ) : (
                                <span className="text-slate-500">—</span>
                              )}
                            </td>
                          </>
                        )}

                        {/* 10-YEAR DIVIDEND VIEW MODE COLUMNS */}
                        {viewMode === 'DIVIDENDS' && (
                          <>
                            {/* Current Stock Price (CMP) */}
                            <td className="py-3 px-3 text-right font-mono font-bold text-slate-100">
                              {cmpVal > 0 ? `₹${cmpVal.toFixed(2)}` : '—'}
                            </td>

                            {/* 10 Financial Years Columns */}
                            {FY_COLUMNS.map((fy) => {
                              const p = item.dividend_history ? item.dividend_history[fy] : null;
                              const yld = (p !== null && p !== undefined && cmpVal > 0) ? (p / cmpVal * 100) : null;

                              return (
                                <td key={fy} className="py-3 px-2 text-right font-mono">
                                  {p !== null && p !== undefined ? (
                                    <div className="flex flex-col items-end">
                                      {divDisplayMode === 'YIELD' ? (
                                        <>
                                          <span className={`font-bold px-1.5 py-0.5 rounded text-[11px] ${
                                            yld >= 8.0
                                              ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/25'
                                              : yld >= 5.0
                                              ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/25'
                                              : 'text-slate-300'
                                          }`}>
                                            {yld.toFixed(1)}%
                                          </span>
                                          <span className="text-[9px] text-slate-500">₹{p.toFixed(1)}</span>
                                        </>
                                      ) : (
                                        <>
                                          <span className="font-bold text-slate-100 text-[11px]">
                                            ₹{p.toFixed(2)}
                                          </span>
                                          {yld !== null && (
                                            <span className="text-[9px] text-emerald-400/80">
                                              {yld.toFixed(1)}%
                                            </span>
                                          )}
                                        </>
                                      )}
                                    </div>
                                  ) : (
                                    <span className="text-slate-600 font-mono">—</span>
                                  )}
                                </td>
                              );
                            })}

                            {/* 5-Year Average Yield on CMP */}
                            <td className="py-3 px-3 text-right font-mono">
                              {item.five_yr_avg_yield ? (
                                <span className="font-bold text-emerald-400 bg-emerald-500/10 px-1.5 py-0.5 rounded border border-emerald-500/20">
                                  {item.five_yr_avg_yield.toFixed(1)}%
                                </span>
                              ) : (
                                <span className="text-slate-600 font-mono">—</span>
                              )}
                            </td>
                          </>
                        )}

                        {/* History toggle */}
                        <td className="py-3 px-3 text-center">
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              toggleRow(item.symbol);
                            }}
                            className="p-1 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-cyan-400 transition cursor-pointer"
                            title="Toggle history drawer"
                          >
                            {isExpanded ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                          </button>
                        </td>
                      </tr>

                      {/* Expandable History Drawer */}
                      {isExpanded && (
                        <tr className="bg-slate-950/60 border-y border-slate-800">
                          <td colSpan={viewMode === 'DIVIDENDS' ? 15 : 10} className="p-4 sm:p-5">
                            <div className="space-y-4">
                              <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 border-b border-slate-800 pb-3">
                                <div>
                                    <div className="flex items-center gap-2 flex-wrap">
                                      <h4 className="font-bold text-sm text-slate-100">
                                        {item.name} ({item.symbol}) — Quarterly Trend
                                      </h4>
                                      <a
                                        href={`https://www.screener.in/company/${item.symbol}/`}
                                        target="_blank"
                                        rel="noreferrer"
                                        className="text-cyan-400 hover:text-cyan-300 text-xs inline-flex items-center gap-1 font-mono"
                                      >
                                        <span>Screener Page</span>
                                        <ExternalLink className="w-3 h-3" />
                                      </a>

                                      {(item.presentation_url || (item.documents && item.documents.some((d) => d.type === 'PRESENTATION'))) && (
                                        <button
                                          type="button"
                                          onClick={() =>
                                            setActivePdfModal({
                                              isOpen: true,
                                              asset: item,
                                              initialDocType: 'PRESENTATION',
                                            })
                                          }
                                          className="text-amber-300 hover:text-amber-200 text-xs inline-flex items-center gap-1.5 font-medium bg-amber-500/10 hover:bg-amber-500/20 px-2.5 py-1 rounded-lg border border-amber-500/30 transition cursor-pointer"
                                          title="View Investor Presentation PDF in pop-up window"
                                        >
                                          <Presentation className="w-3.5 h-3.5 text-amber-400" />
                                          <span>Investor Presentation</span>
                                        </button>
                                      )}

                                      {(item.filing_url || (item.documents && item.documents.some((d) => d.type === 'OUTCOME'))) && (
                                        <button
                                          type="button"
                                          onClick={() =>
                                            setActivePdfModal({
                                              isOpen: true,
                                              asset: item,
                                              initialDocType: 'OUTCOME',
                                            })
                                          }
                                          className="text-emerald-300 hover:text-emerald-200 text-xs inline-flex items-center gap-1.5 font-medium bg-emerald-500/10 hover:bg-emerald-500/20 px-2.5 py-1 rounded-lg border border-emerald-500/30 transition cursor-pointer"
                                          title="View Financial Results / Official Filing PDF in pop-up window"
                                        >
                                          <FileText className="w-3.5 h-3.5 text-emerald-400" />
                                          <span>Financial Results Filing</span>
                                        </button>
                                      )}
                                    </div>
                                  {item.note && (
                                    <p className="text-xs text-amber-300/90 mt-1 flex items-center gap-1.5">
                                      <Sparkles className="w-3.5 h-3.5 shrink-0 text-amber-400" />
                                      <span>{item.note}</span>
                                    </p>
                                  )}
                                </div>

                                <div className="text-xs text-slate-400 font-mono">
                                  Portfolio Holding: {formatCurrency(item.current_value)} ({item.weight_pct}% weight)
                                </div>
                              </div>

                              {/* Multi-quarter table */}
                              {item.history && item.history.length > 0 ? (
                                <div className="overflow-x-auto">
                                  <table className="w-full text-left border-collapse text-xs">
                                    <thead>
                                      <tr className="border-b border-slate-800 text-[11px] font-bold text-slate-400">
                                        <th className="py-2 px-3">Metric</th>
                                        {item.history.map((h, i) => (
                                          <th key={i} className="py-2 px-3 text-right font-mono">
                                            {h.quarter}
                                          </th>
                                        ))}
                                      </tr>
                                    </thead>
                                    <tbody className="divide-y divide-slate-800/40 font-mono">
                                      <tr>
                                        <td className="py-2 px-3 font-sans font-semibold text-slate-300">
                                          Sales / Revenue (₹ Cr)
                                        </td>
                                        {item.history.map((h, i) => (
                                          <td key={i} className="py-2 px-3 text-right text-slate-100">
                                            {h.sales_cr !== null ? `₹${h.sales_cr.toLocaleString('en-IN')}` : '—'}
                                          </td>
                                        ))}
                                      </tr>
                                      <tr>
                                        <td className="py-2 px-3 font-sans font-semibold text-slate-300">
                                          Operating Margin (OPM %)
                                        </td>
                                        {item.history.map((h, i) => (
                                          <td key={i} className="py-2 px-3 text-right text-slate-300">
                                            {h.opm_pct !== null ? `${h.opm_pct}%` : '—'}
                                          </td>
                                        ))}
                                      </tr>
                                      <tr>
                                        <td className="py-2 px-3 font-sans font-semibold text-slate-300">
                                          Net Profit / PAT (₹ Cr)
                                        </td>
                                        {item.history.map((h, i) => (
                                          <td key={i} className="py-2 px-3 text-right font-bold text-emerald-400">
                                            {h.pat_cr !== null ? `₹${h.pat_cr.toLocaleString('en-IN')}` : '—'}
                                          </td>
                                        ))}
                                      </tr>
                                      <tr>
                                        <td className="py-2 px-3 font-sans font-semibold text-slate-300">
                                          EPS (₹)
                                        </td>
                                        {item.history.map((h, i) => (
                                          <td key={i} className="py-2 px-3 text-right text-slate-200">
                                            {h.eps !== null ? `₹${h.eps.toFixed(2)}` : '—'}
                                          </td>
                                        ))}
                                      </tr>
                                    </tbody>
                                  </table>
                                </div>
                              ) : (
                                <div className="p-4 rounded-xl bg-slate-900/50 border border-slate-800 text-xs text-slate-400 flex items-center gap-2">
                                  <Info className="w-4 h-4 text-cyan-400 shrink-0" />
                                  <span>
                                    No multi-quarter historical series available on public exchange feeds for this security.
                                  </span>
                                </div>
                              )}

                              {/* 10-Year Dividend & Yield History Section */}
                              {item.dividend_history && Object.keys(item.dividend_history).length > 0 && (
                                <div className="space-y-2 p-3.5 rounded-xl bg-slate-900/80 border border-emerald-500/20">
                                  <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
                                    <div className="flex items-center gap-2">
                                      <Coins className="w-4 h-4 text-emerald-400" />
                                      <h5 className="font-bold text-xs text-emerald-300">
                                        10-Year Annual Dividend & Yield on Current Stock Price ({formatCurrency(cmpVal)})
                                      </h5>
                                    </div>
                                    {item.five_yr_avg_yield && (
                                      <span className="text-[11px] font-mono text-emerald-300 bg-emerald-500/15 px-2 py-0.5 rounded border border-emerald-500/30">
                                        5-Yr Avg Yield on CMP: <strong>{item.five_yr_avg_yield}%</strong>
                                      </span>
                                    )}
                                  </div>

                                  <div className="overflow-x-auto">
                                    <table className="w-full text-left border-collapse text-xs">
                                      <thead>
                                        <tr className="border-b border-slate-800 text-[10px] font-bold text-slate-400">
                                          <th className="py-2 px-2.5">Financial Year</th>
                                          {FY_COLUMNS.map((fy) => (
                                            <th key={fy} className="py-2 px-2.5 text-right font-mono">{fy}</th>
                                          ))}
                                        </tr>
                                      </thead>
                                      <tbody className="divide-y divide-slate-800/40 font-mono text-xs">
                                        <tr>
                                          <td className="py-2 px-2.5 font-sans font-semibold text-slate-300">
                                            {isReit ? 'DPU Paid (₹)' : 'Dividend Paid (₹)'}
                                          </td>
                                          {FY_COLUMNS.map((fy) => {
                                            const v = item.dividend_history[fy];
                                            return (
                                              <td key={fy} className="py-2 px-2.5 text-right text-slate-100 font-bold">
                                                {v !== null && v !== undefined ? `₹${v.toFixed(2)}` : <span className="text-slate-600 font-normal">—</span>}
                                              </td>
                                            );
                                          })}
                                        </tr>
                                        <tr>
                                          <td className="py-2 px-2.5 font-sans font-semibold text-slate-300">
                                            Yield on CMP (%)
                                          </td>
                                          {FY_COLUMNS.map((fy) => {
                                            const v = item.dividend_history[fy];
                                            const yld = (v !== null && v !== undefined && cmpVal > 0) ? (v / cmpVal * 100).toFixed(1) : null;
                                            return (
                                              <td key={fy} className="py-2 px-2.5 text-right">
                                                {yld !== null ? (
                                                  <span className={`font-bold px-1.5 py-0.5 rounded text-[11px] ${
                                                    parseFloat(yld) >= 8.0
                                                      ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/25'
                                                      : parseFloat(yld) >= 5.0
                                                      ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/25'
                                                      : 'text-slate-300'
                                                  }`}>
                                                    {yld}%
                                                  </span>
                                                ) : (
                                                  <span className="text-slate-600">—</span>
                                                )}
                                              </td>
                                            );
                                          })}
                                        </tr>
                                      </tbody>
                                    </table>
                                  </div>
                                </div>
                              )}
                            </div>
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Pop-up PDF Document Viewer Modal */}
      <PdfViewerModal
        isOpen={activePdfModal.isOpen}
        onClose={() => setActivePdfModal({ isOpen: false, asset: null, initialDocType: 'PRESENTATION' })}
        asset={activePdfModal.asset}
        initialDocType={activePdfModal.initialDocType}
      />
    </div>
  );
}
