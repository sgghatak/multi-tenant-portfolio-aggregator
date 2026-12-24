import React, { useState, useEffect } from 'react';
import {
  Layers,
  Search,
  ChevronDown,
  ChevronUp,
  PieChart,
  Building2,
  DollarSign,
  TrendingUp,
  RefreshCw,
  AlertCircle,
  ShieldCheck,
  Briefcase,
  ExternalLink,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export default function LookthroughView({ isMasked = false }) {
  const { authFetch } = useAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedSector, setSelectedSector] = useState('ALL');
  const [expandedRows, setExpandedRows] = useState({});
  const [sortField, setSortField] = useState('total_value_inr');
  const [sortAsc, setSortAsc] = useState(false);

  const fetchLookthrough = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await authFetch('/api/lookthrough');
      if (!res.ok) throw new Error(`Lookthrough API returned HTTP ${res.status}`);
      const json = await res.json();
      setData(json);
    } catch (err) {
      console.error('Error fetching lookthrough data:', err);
      setError(err.message || 'Failed to fetch look-through data');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchLookthrough();
  }, []);

  const formatINR = (val) => {
    if (val === null || val === undefined) return '—';
    if (isMasked) return '₹ ••••••••';
    return new Intl.NumberFormat('en-IN', {
      style: 'currency',
      currency: 'INR',
      maximumFractionDigits: 0,
    }).format(val);
  };

  const toggleRow = (idx) => {
    setExpandedRows((prev) => ({
      ...prev,
      [idx]: !prev[idx],
    }));
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-24 space-y-4">
        <RefreshCw className="w-8 h-8 animate-spin text-cyan-400" />
        <p className="text-sm text-slate-400 font-medium">
          Synthesizing demat equity holdings and mutual fund portfolio disclosures...
        </p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-6 rounded-2xl bg-rose-500/10 border border-rose-500/20 text-rose-300 max-w-xl mx-auto my-12 text-center space-y-4">
        <AlertCircle className="w-10 h-10 text-rose-400 mx-auto" />
        <h3 className="text-base font-bold">Failed to load Look-Through Exposure</h3>
        <p className="text-xs text-rose-300/80">{error}</p>
        <button
          onClick={fetchLookthrough}
          className="px-4 py-2 rounded-lg bg-rose-500/20 hover:bg-rose-500/30 text-rose-100 font-semibold text-xs transition cursor-pointer"
        >
          Retry
        </button>
      </div>
    );
  }

  const exposures = data?.exposures || data?.top_exposures || [];
  const totalPortfolioValue = data?.total_portfolio_value_inr || 1;
  const companiesCount = data?.companies_tracked_count || exposures.length;
  const top25Concentration = data?.top_25_concentration_pct || 0;

  // Derive unique sectors
  const sectorCounts = {};
  exposures.forEach((e) => {
    const s = e.sector || 'Unclassified';
    sectorCounts[s] = (sectorCounts[s] || 0) + (e.total_value_inr || 0);
  });
  const sectorList = ['ALL', ...Object.keys(sectorCounts).sort()];

  // Filter exposures
  const filtered = exposures.filter((item) => {
    if (selectedSector !== 'ALL' && item.sector !== selectedSector) return false;
    if (searchTerm.trim()) {
      const q = searchTerm.toLowerCase();
      const matchName = item.company_name && item.company_name.toLowerCase().includes(q);
      if (!matchName) return false;
    }
    return true;
  });

  // Sort exposures
  const sorted = [...filtered].sort((a, b) => {
    const valA = a[sortField] || 0;
    const valB = b[sortField] || 0;
    return sortAsc ? valA - valB : valB - valA;
  });

  return (
    <div className="space-y-6">
      {/* 1. Metric KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Total Aggregate Corporate Exposure */}
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-lg relative overflow-hidden group hover:border-slate-700 transition">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-bold uppercase tracking-wider">Total Portfolio Value</span>
            <div className="p-2 bg-indigo-500/10 text-indigo-400 rounded-xl">
              <DollarSign className="w-4 h-4" />
            </div>
          </div>
          <div className="text-2xl font-black text-slate-100 tracking-tight">
            {formatINR(totalPortfolioValue)}
          </div>
          <p className="text-xs text-slate-500 mt-1">Demat Equities + Mutual Funds + UCITS</p>
          <div className="absolute inset-x-0 bottom-0 h-0.5 bg-gradient-to-r from-indigo-500 to-cyan-500" />
        </div>

        {/* Distinct Underlying Companies */}
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-lg relative overflow-hidden group hover:border-slate-700 transition">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-bold uppercase tracking-wider">Distinct Companies</span>
            <div className="p-2 bg-cyan-500/10 text-cyan-400 rounded-xl">
              <Building2 className="w-4 h-4" />
            </div>
          </div>
          <div className="text-2xl font-black text-cyan-400 tracking-tight">
            {companiesCount}
          </div>
          <p className="text-xs text-slate-500 mt-1">De-duplicated underlying companies</p>
          <div className="absolute inset-x-0 bottom-0 h-0.5 bg-gradient-to-r from-cyan-500 to-teal-400" />
        </div>

        {/* Top 25 Concentration % */}
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-lg relative overflow-hidden group hover:border-slate-700 transition">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-bold uppercase tracking-wider">Top 25 Concentration</span>
            <div className="p-2 bg-purple-500/10 text-purple-400 rounded-xl">
              <PieChart className="w-4 h-4" />
            </div>
          </div>
          <div className="text-2xl font-black text-purple-400 tracking-tight">
            {top25Concentration.toFixed(1)}%
          </div>
          <p className="text-xs text-slate-500 mt-1">Share of portfolio in top 25 names</p>
          <div className="absolute inset-x-0 bottom-0 h-0.5 bg-gradient-to-r from-purple-500 to-pink-500" />
        </div>

        {/* Look-Through Coverage */}
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-lg relative overflow-hidden group hover:border-slate-700 transition">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-bold uppercase tracking-wider">Look-Through Coverage</span>
            <div className="p-2 bg-emerald-500/10 text-emerald-400 rounded-xl">
              <ShieldCheck className="w-4 h-4" />
            </div>
          </div>
          <div className="text-2xl font-black text-emerald-400 tracking-tight">
            100%
          </div>
          <p className="text-xs text-slate-500 mt-1">Direct demat + AMFI statutory portfolios</p>
          <div className="absolute inset-x-0 bottom-0 h-0.5 bg-gradient-to-r from-emerald-500 to-teal-400" />
        </div>
      </div>

      {/* 2. Search & Sector Toolbar */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4 shadow-lg flex flex-col md:flex-row items-center justify-between gap-4">
        {/* Left: Sector Selector */}
        <div className="flex items-center gap-2 w-full md:w-auto">
          <span className="text-xs font-semibold text-slate-400 shrink-0">Sector:</span>
          <select
            value={selectedSector}
            onChange={(e) => setSelectedSector(e.target.value)}
            className="px-3 py-1.5 rounded-xl bg-slate-950/80 border border-slate-800 text-xs text-slate-200 focus:outline-none focus:border-cyan-500/50 cursor-pointer"
          >
            {sectorList.map((sec) => (
              <option key={sec} value={sec}>
                {sec} {sec !== 'ALL' && sectorCounts[sec] ? `(${formatINR(sectorCounts[sec])})` : ''}
              </option>
            ))}
          </select>
        </div>

        {/* Right: Search + Refresh */}
        <div className="flex items-center gap-3 w-full md:w-auto">
          <div className="relative flex-1 md:w-72">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search company (e.g. HDFC, Apple, L&T)..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="w-full pl-9 pr-3 py-1.5 rounded-xl bg-slate-950/60 border border-slate-800 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500/50"
            />
          </div>

          <button
            onClick={fetchLookthrough}
            title="Refresh Look-Through Data"
            className="p-2 rounded-xl bg-slate-800/60 border border-slate-700/60 text-slate-300 hover:text-cyan-400 hover:border-cyan-500/40 transition cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* 3. Consolidated Holdings Table */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl shadow-xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs text-slate-300">
            <thead className="bg-slate-950/80 text-slate-400 font-bold uppercase tracking-wider border-b border-slate-800">
              <tr>
                <th className="py-3 px-4 w-12 text-center">#</th>
                <th className="py-3 px-4">Company Name</th>
                <th className="py-3 px-4">Sector</th>
                <th
                  onClick={() => {
                    if (sortField === 'total_value_inr') setSortAsc(!sortAsc);
                    else {
                      setSortField('total_value_inr');
                      setSortAsc(false);
                    }
                  }}
                  className="py-3 px-4 text-right cursor-pointer hover:text-slate-100"
                >
                  <div className="flex items-center justify-end gap-1">
                    <span>Total Value</span>
                    {sortField === 'total_value_inr' && (sortAsc ? '▲' : '▼')}
                  </div>
                </th>
                <th className="py-3 px-4 text-right">Portfolio %</th>
                <th className="py-3 px-4 text-center">Exposure Split (Direct vs MF)</th>
                <th className="py-3 px-4 text-center w-16">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-medium">
              {sorted.length === 0 ? (
                <tr>
                  <td colSpan="7" className="py-12 text-center text-slate-500">
                    No holdings match your search criteria.
                  </td>
                </tr>
              ) : (
                sorted.map((item, idx) => {
                  const isExpanded = !!expandedRows[idx];
                  const total = item.total_value_inr || 0;
                  const direct = item.direct_value_inr || 0;
                  const indirect = item.indirect_value_inr || 0;
                  const directPct = total > 0 ? (direct / total) * 100 : 0;
                  const indirectPct = total > 0 ? (indirect / total) * 100 : 0;

                  return (
                    <React.Fragment key={item.company_name + idx}>
                      <tr
                        onClick={() => toggleRow(idx)}
                        className={`hover:bg-slate-800/40 transition cursor-pointer ${
                          isExpanded ? 'bg-slate-800/30' : ''
                        }`}
                      >
                        <td className="py-3 px-4 text-center text-slate-500 font-mono">
                          {idx + 1}
                        </td>
                        <td className="py-3 px-4">
                          <div className="font-bold text-slate-100 text-sm">
                            {item.company_name}
                          </div>
                          <div className="text-[11px] text-slate-500 font-mono">
                            {item.funds_count ? `Held via ${item.funds_count} fund(s)` : 'Direct equity'}
                          </div>
                        </td>
                        <td className="py-3 px-4">
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-slate-800 text-slate-300 border border-slate-700">
                            {item.sector || 'Unclassified'}
                          </span>
                        </td>
                        <td className="py-3 px-4 text-right font-black text-slate-100 text-sm">
                          {formatINR(total)}
                        </td>
                        <td className="py-3 px-4 text-right">
                          <span className="font-bold text-cyan-400">
                            {(item.total_weight_pct || 0).toFixed(2)}%
                          </span>
                        </td>
                        <td className="py-3 px-4">
                          <div className="w-48 mx-auto space-y-1">
                            <div className="h-2 rounded-full bg-slate-800 overflow-hidden flex">
                              {directPct > 0 && (
                                <div
                                  style={{ width: `${directPct}%` }}
                                  className="h-full bg-cyan-400"
                                  title={`Direct: ${formatINR(direct)} (${directPct.toFixed(0)}%)`}
                                />
                              )}
                              {indirectPct > 0 && (
                                <div
                                  style={{ width: `${indirectPct}%` }}
                                  className="h-full bg-purple-400"
                                  title={`Indirect MF: ${formatINR(indirect)} (${indirectPct.toFixed(0)}%)`}
                                />
                              )}
                            </div>
                            <div className="flex justify-between text-[10px] text-slate-400 px-0.5">
                              <span className="text-cyan-400">
                                Direct: {formatINR(direct)}
                              </span>
                              <span className="text-purple-400">
                                MF: {formatINR(indirect)}
                              </span>
                            </div>
                          </div>
                        </td>
                        <td className="py-3 px-4 text-center">
                          <button className="p-1 rounded bg-slate-800/80 hover:bg-slate-700 text-slate-300">
                            {isExpanded ? (
                              <ChevronUp className="w-3.5 h-3.5" />
                            ) : (
                              <ChevronDown className="w-3.5 h-3.5" />
                            )}
                          </button>
                        </td>
                      </tr>

                      {/* Expandable Contributing Funds Drawer */}
                      {isExpanded && (
                        <tr className="bg-slate-950/80 border-y border-slate-800/80">
                          <td colSpan="7" className="p-4">
                            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                              <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-3 space-y-2">
                                <div className="text-xs font-bold text-cyan-400 flex items-center gap-1.5 uppercase tracking-wide">
                                  <Briefcase className="w-3.5 h-3.5" />
                                  Direct Demat Holdings
                                </div>
                                {direct > 0 ? (
                                  <div className="flex items-center justify-between text-xs bg-slate-950/60 p-2.5 rounded-lg border border-slate-800/50">
                                    <span className="font-semibold text-slate-200">
                                      Direct Demat Portfolio Position
                                    </span>
                                    <span className="font-bold text-slate-100">
                                      {formatINR(direct)} ({(item.direct_weight_pct || 0).toFixed(2)}% of portfolio)
                                    </span>
                                  </div>
                                ) : (
                                  <p className="text-xs text-slate-500 italic py-2">
                                    No direct demat stock holdings. Exposure is entirely indirect via mutual funds.
                                  </p>
                                )}
                              </div>

                              <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-3 space-y-2">
                                <div className="text-xs font-bold text-purple-400 flex items-center gap-1.5 uppercase tracking-wide">
                                  <Layers className="w-3.5 h-3.5" />
                                  Top Contributing Mutual Funds
                                </div>
                                {item.top_contributing_funds && item.top_contributing_funds.length > 0 ? (
                                  <div className="space-y-1.5">
                                    {item.top_contributing_funds.map((f, fIdx) => (
                                      <div
                                        key={fIdx}
                                        className="flex items-center justify-between text-xs bg-slate-950/60 p-2 rounded-lg border border-slate-800/50"
                                      >
                                        <div className="truncate pr-2">
                                          <div className="font-medium text-slate-200 truncate">
                                            {f.scheme_name}
                                          </div>
                                          <div className="text-[10px] text-purple-400">
                                            {f.weight_pct ? `${f.weight_pct.toFixed(2)}% of fund` : ''}
                                          </div>
                                        </div>
                                        <div className="text-right shrink-0">
                                          <span className="font-semibold text-slate-200">
                                            {formatINR(f.allocated_value_inr)}
                                          </span>
                                        </div>
                                      </div>
                                    ))}
                                  </div>
                                ) : (
                                  <p className="text-xs text-slate-500 italic py-2">
                                    No indirect mutual fund exposure.
                                  </p>
                                )}
                              </div>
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
    </div>
  );
}
