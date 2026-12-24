import React, { useState, useEffect, useMemo } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  ShieldAlert,
  Percent,
  Layers,
  ArrowRightLeft,
  Search,
  RefreshCw,
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  SlidersHorizontal,
  Flame,
  Sparkles,
  Bot,
  Copy,
  Check,
  ExternalLink,
  TrendingUp,
  TrendingDown,
  Coins,
  Clock,
  ArrowUpRight,
  X,
  PieChart,
  Maximize2,
  Minimize2,
  Info,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

/**
 * Normalizes raw LLM markdown into standard GFM:
 * - Expands single-line / collapsed table rows into separate lines (| a | b | |---|---| -> real rows)
 * - Ensures blank lines before and after tables and section headings
 * - Enhances numbered section titles (1. 🎯, 2. 🧬, 3. 🔍, etc.) into clean H3 headers
 */
const normalizeMarkdown = (text) => {
  if (!text) return '';
  let cleaned = text;

  // 1. Expand single-line / collapsed table rows: "| a | b | |---|---| | c | d |"
  cleaned = cleaned.replace(/\|\s*\|/g, '|\n|');

  // 2. Ensure table starts have a preceding blank line
  cleaned = cleaned.replace(/([^\n|])\n(\|)/g, '$1\n\n$2');

  // 3. Ensure table ends have a trailing blank line
  cleaned = cleaned.replace(/(\|\n)([^\n|])/g, '$1\n\n$2');

  // 4. Ensure numbered major sections become distinct H3 headings
  cleaned = cleaned.replace(
    /(?:^|\n)(#{1,4}\s*)?([1-5]\.?|[1-5]️⃣)\s*([🎯🧬🔍📊💡🏢🪙🇮🇳🏛️👑🛡️⚖️][^\n:]+):?/g,
    '\n\n### $2 $3\n\n'
  );

  return cleaned;
};

const markdownComponents = {
  table: ({ children }) => (
    <div className="overflow-x-auto custom-horizontal-scrollbar my-4 border border-slate-800/80 rounded-xl shadow-xs bg-slate-900/80">
      <table className="min-w-full text-left text-xs sm:text-sm border-collapse">
        {children}
      </table>
    </div>
  ),
  thead: ({ children }) => (
    <thead className="bg-slate-800/90 text-slate-300 font-bold uppercase tracking-wider text-xs border-b border-slate-700/80">
      {children}
    </thead>
  ),
  tbody: ({ children }) => (
    <tbody className="divide-y divide-slate-800/40 text-xs sm:text-sm font-sans">
      {children}
    </tbody>
  ),
  tr: ({ children }) => (
    <tr className="hover:bg-slate-800/40 transition-colors">
      {children}
    </tr>
  ),
  th: ({ children }) => (
    <th className="px-4 py-3 text-slate-200 font-bold border-b border-slate-700/60 text-left text-xs sm:text-sm">
      {children}
    </th>
  ),
  td: ({ children }) => (
    <td className="px-4 py-2.5 text-slate-300 border-b border-slate-800/40 font-medium leading-relaxed text-xs sm:text-sm">
      {children}
    </td>
  ),
  h1: ({ children }) => (
    <h1 className="text-lg sm:text-xl font-bold text-slate-100 mt-6 mb-3 flex items-center gap-2 border-b border-slate-800 pb-2">
      {children}
    </h1>
  ),
  h2: ({ children }) => (
    <h2 className="text-base sm:text-lg font-bold text-cyan-400 mt-6 mb-3 flex items-center gap-2 border-b border-slate-800/80 pb-2">
      <span className="w-1.5 h-4 rounded-full bg-cyan-500 inline-block" />
      {children}
    </h2>
  ),
  h3: ({ children }) => (
    <h3 className="text-sm sm:text-base font-bold text-slate-100 tracking-wide mt-5 mb-2.5 flex items-center gap-1.5">
      {children}
    </h3>
  ),
  ul: ({ children }) => (
    <ul className="list-disc pl-6 my-3 space-y-2 text-slate-300 text-sm sm:text-[15px]">
      {children}
    </ul>
  ),
  ol: ({ children }) => (
    <ol className="list-decimal pl-6 my-3 space-y-2 text-slate-300 text-sm sm:text-[15px]">
      {children}
    </ol>
  ),
  li: ({ children }) => (
    <li className="leading-relaxed">
      {children}
    </li>
  ),
  p: ({ children }) => (
    <p className="my-3 text-slate-300 text-sm sm:text-[15px] leading-relaxed">
      {children}
    </p>
  ),
  blockquote: ({ children }) => (
    <blockquote className="border-l-4 border-cyan-500/60 pl-4 my-3 text-slate-200 italic bg-cyan-950/20 py-2.5 rounded-r-lg text-sm sm:text-[15px]">
      {children}
    </blockquote>
  ),
  strong: ({ children }) => (
    <strong className="font-bold text-slate-100">
      {children}
    </strong>
  ),
  code: ({ children }) => (
    <code className="px-1.5 py-0.5 rounded bg-slate-800 text-cyan-300 font-mono text-xs border border-slate-700/60">
      {children}
    </code>
  ),
  hr: () => (
    <hr className="my-3.5 border-slate-800" />
  ),
};

export default function OverlapView({ isMasked = false }) {
  const { authFetch } = useAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [thresholdFilter, setThresholdFilter] = useState('ALL'); // 'ALL' | 'HIGH' (>35%) | 'MODERATE' (20-35%) | 'LOW' (<20%)
  const [searchTerm, setSearchTerm] = useState('');
  const [expandedRows, setExpandedRows] = useState({});

  // Interactive Direct Pair Comparison
  const [selectedFundA, setSelectedFundA] = useState('');
  const [selectedFundB, setSelectedFundB] = useState('');

  // AI Fund Due Diligence & Advisory State
  const [selectedModel, setSelectedModel] = useState('gemini-3.5-flash');
  const [analyzingFund, setAnalyzingFund] = useState(null);
  const [fundAnalysisResults, setFundAnalysisResults] = useState({});
  const [activeModalFund, setActiveModalFund] = useState(null);
  const [fundSearchTerm, setFundSearchTerm] = useState('');
  const [fundCategoryFilter, setFundCategoryFilter] = useState('ALL'); // 'ALL' | 'FOF' | 'INDEX_ETF' | 'EQUITY'
  const [copiedFund, setCopiedFund] = useState(false);
  const [isModalWide, setIsModalWide] = useState(true);

  // Derived data & memoized hooks MUST remain unconditionally at the top level (Rules of Hooks)
  const funds = data?.funds || [];
  const pairwise = data?.all_pairs || [];
  const avgOverlap = data?.average_overlap_pct || 0;
  const highOverlapCount = data?.high_overlap_pairs_count || 0;

  // Filter funds eligible for head-to-head comparison (directional equity funds only; exclude arbitrage & 0-stock holdings), sorted alphabetically
  const comparatorFunds = useMemo(() => {
    return (funds || [])
      .filter(
        (f) =>
          (f?.category_type === 'INDIAN_MF' || f?.is_indian_mf) &&
          !f?.is_arbitrage &&
          !(f?.category || '').toLowerCase().includes('arbitrage') &&
          !(f?.scheme_name || '').toLowerCase().includes('arbitrage') &&
          (f?.holdings_count || 0) > 0
      )
      .slice()
      .sort((a, b) =>
        (a.scheme_name || '').trim().localeCompare((b.scheme_name || '').trim(), undefined, {
          sensitivity: 'base',
        })
      );
  }, [funds]);

  // Handle ESC key to close modal
  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === 'Escape' && activeModalFund) {
        setActiveModalFund(null);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [activeModalFund]);

  // Lock background scroll when modal is open
  useEffect(() => {
    if (activeModalFund) {
      document.body.style.overflow = 'hidden';
    } else {
      document.body.style.overflow = 'unset';
    }
    return () => {
      document.body.style.overflow = 'unset';
    };
  }, [activeModalFund]);

  const availableAiModels = [
    { id: 'gemini-3.5-flash', name: 'Google Gemini 3.5 Flash', badge: 'Recommended · 1M Context' },
    { id: 'gemini-3-flash-preview', name: 'Google Gemini 3 Flash Preview', badge: 'Fastest' },
    { id: 'groq-120b', name: 'Groq: GPT-OSS 120B', badge: 'LPU Speed' },
  ];

  const fetchOverlap = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await authFetch('/api/mf-overlap');
      if (!res.ok) throw new Error(`MF Overlap API returned HTTP ${res.status}`);
      const json = await res.json();
      setData(json);

      // Default head-to-head comparator to the top two genuine equity mutual funds
      const eligible = (json.funds || []).filter(
        (f) =>
          (f.category_type === 'INDIAN_MF' || f.is_indian_mf) &&
          !f.is_arbitrage &&
          !(f.category || '').toLowerCase().includes('arbitrage') &&
          !(f.scheme_name || '').toLowerCase().includes('arbitrage') &&
          (f.holdings_count || 0) > 0
      );
      if (eligible.length >= 2) {
        setSelectedFundA(eligible[0].scheme_name);
        setSelectedFundB(eligible[1].scheme_name);
      } else if (json.funds && json.funds.length >= 2) {
        setSelectedFundA(json.funds[0].scheme_name);
        setSelectedFundB(json.funds[1].scheme_name);
      }
    } catch (err) {
      console.error('Error fetching overlap data:', err);
      setError(err.message || 'Failed to fetch mutual fund overlap data');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchOverlap();
  }, []);

  const toggleRow = (idx) => {
    setExpandedRows((prev) => ({
      ...prev,
      [idx]: !prev[idx],
    }));
  };

  const formatINR = (val) => {
    if (val === null || val === undefined) return '—';
    if (isMasked) return '₹ ••••••••';
    return new Intl.NumberFormat('en-IN', {
      style: 'currency',
      currency: 'INR',
      maximumFractionDigits: 0,
    }).format(Math.abs(val));
  };

  const getVerdictBadge = (verdict) => {
    const v = (verdict || '').toUpperCase();
    if (v.includes('BUY') || v.includes('ACCUMULATE')) {
      return {
        label: 'BUY MORE / ACCUMULATE',
        color: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
        dot: 'bg-emerald-500',
      };
    }
    if (v.includes('SELL') || v.includes('EXIT')) {
      return {
        label: 'SELL / REALLOCATE',
        color: 'bg-rose-500/15 text-rose-400 border-rose-500/30',
        dot: 'bg-rose-500',
      };
    }
    if (v.includes('TRIM') || v.includes('REDUCE')) {
      return {
        label: 'TRIM / PARTIAL EXIT',
        color: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
        dot: 'bg-amber-500',
      };
    }
    return {
      label: 'HOLD & CONTINUE SIP',
      color: 'bg-cyan-500/15 text-cyan-400 border-cyan-500/30',
      dot: 'bg-cyan-500',
    };
  };

  const analyzeFund = async (fund, targetModel = null) => {
    const fundKey = fund.isin || fund.scheme_name;
    const modelToUse = targetModel || selectedModel;
    setActiveModalFund(fund);

    if (fundAnalysisResults[fundKey] && fundAnalysisResults[fundKey].model === modelToUse) {
      return;
    }

    setAnalyzingFund(fundKey);
    try {
      const res = await authFetch('/api/copilot/analyze-fund', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          fund_name: fund.scheme_name,
          isin: fund.isin,
          model: modelToUse,
        }),
      });
      if (!res.ok) throw new Error(`Analysis failed with HTTP ${res.status}`);
      const result = await res.json();
      setFundAnalysisResults((prev) => ({
        ...prev,
        [fundKey]: result,
      }));
    } catch (err) {
      console.error('Error analyzing fund:', err);
      setFundAnalysisResults((prev) => ({
        ...prev,
        [fundKey]: {
          fund_name: fund.scheme_name,
          clean_name: fund.clean_name || fund.scheme_name,
          verdict: 'ERROR',
          analysis: `### Analysis Error\n\n${err.message || 'Failed to complete AI analysis. Please verify your GEMINI_API_KEY in .env and try again.'}`,
          model: modelToUse,
          provider: 'Error',
        },
      }));
    } finally {
      setAnalyzingFund(null);
    }
  };

  const reAnalyzeFund = (fund, targetModel = null) => {
    const fundKey = fund.isin || fund.scheme_name;
    setFundAnalysisResults((prev) => {
      const copy = { ...prev };
      delete copy[fundKey];
      return copy;
    });
    analyzeFund(fund, targetModel);
  };

  const handleCopyAnalysis = (text) => {
    if (!text) return;
    navigator.clipboard.writeText(text);
    setCopiedFund(true);
    setTimeout(() => setCopiedFund(false), 2000);
  };

  const getVerdict = (pct) => {
    if (pct >= 50) {
      return {
        label: 'Severe Duplication',
        color: 'bg-rose-500/10 text-rose-400 border-rose-500/30',
        barColor: 'bg-rose-500',
      };
    }
    if (pct >= 35) {
      return {
        label: 'High Overlap',
        color: 'bg-amber-500/10 text-amber-400 border-amber-500/30',
        barColor: 'bg-amber-500',
      };
    }
    if (pct >= 20) {
      return {
        label: 'Moderate Overlap',
        color: 'bg-cyan-500/10 text-cyan-400 border-cyan-500/30',
        barColor: 'bg-cyan-500',
      };
    }
    return {
      label: 'Low / Complementary',
      color: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30',
      barColor: 'bg-emerald-500',
    };
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-24 space-y-4">
        <RefreshCw className="w-8 h-8 animate-spin text-cyan-400" />
        <p className="text-sm text-slate-400 font-medium">
          Computing pairwise min-weight overlap across statutory mutual fund holdings...
        </p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-6 rounded-2xl bg-rose-500/10 border border-rose-500/20 text-rose-300 max-w-xl mx-auto my-12 text-center space-y-4">
        <AlertCircle className="w-10 h-10 text-rose-400 mx-auto" />
        <h3 className="text-base font-bold">Failed to load Mutual Fund Overlap</h3>
        <p className="text-xs text-rose-300/80">{error}</p>
        <button
          onClick={fetchOverlap}
          className="px-4 py-2 rounded-lg bg-rose-500/20 hover:bg-rose-500/30 text-rose-100 font-semibold text-xs transition cursor-pointer"
        >
          Retry
        </button>
      </div>
    );
  }

  // Filter pairwise list
  const filteredPairs = pairwise.filter((pair) => {
    const pct = pair.overlap_pct || 0;
    if (thresholdFilter === 'HIGH' && pct < 35) return false;
    if (thresholdFilter === 'MODERATE' && (pct < 20 || pct >= 35)) return false;
    if (thresholdFilter === 'LOW' && pct >= 20) return false;

    if (searchTerm.trim()) {
      const q = searchTerm.toLowerCase();
      const matchA = pair.fund_a && pair.fund_a.toLowerCase().includes(q);
      const matchB = pair.fund_b && pair.fund_b.toLowerCase().includes(q);
      if (!matchA && !matchB) return false;
    }
    return true;
  });

  // Find direct comparison pair
  const currentComparisonPair = pairwise.find(
    (p) =>
      ((p.fund_a || p.fund_a_name) === selectedFundA && (p.fund_b || p.fund_b_name) === selectedFundB) ||
      ((p.fund_a || p.fund_a_name) === selectedFundB && (p.fund_b || p.fund_b_name) === selectedFundA)
  );

  return (
    <div className="space-y-6">
      {/* 1. Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Analyzed Funds */}
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-lg relative overflow-hidden group hover:border-slate-700 transition">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-bold uppercase tracking-wider">Equity Funds Evaluated</span>
            <div className="p-2 bg-indigo-500/10 text-indigo-400 rounded-xl">
              <Layers className="w-4 h-4" />
            </div>
          </div>
          <div className="text-2xl font-black text-slate-100 tracking-tight">
            {data?.funds_evaluated_count || comparatorFunds.length || 0}
          </div>
          <p className="text-xs text-slate-500 mt-1">Deduplicated equity schemes (ex-arbitrage)</p>
          <div className="absolute inset-x-0 bottom-0 h-0.5 bg-gradient-to-r from-indigo-500 to-cyan-500" />
        </div>

        {/* High Overlap Warning Count */}
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-lg relative overflow-hidden group hover:border-slate-700 transition">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-bold uppercase tracking-wider">High Duplication Pairs</span>
            <div className="p-2 bg-rose-500/10 text-rose-400 rounded-xl">
              <ShieldAlert className="w-4 h-4" />
            </div>
          </div>
          <div className="text-2xl font-black text-rose-400 tracking-tight">
            {highOverlapCount}
          </div>
          <p className="text-xs text-slate-500 mt-1">Scheme pairs sharing &gt; 35% common weight</p>
          <div className="absolute inset-x-0 bottom-0 h-0.5 bg-gradient-to-r from-rose-500 to-amber-500" />
        </div>

        {/* Portfolio Average Overlap */}
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-lg relative overflow-hidden group hover:border-slate-700 transition">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-bold uppercase tracking-wider">Average Overlap</span>
            <div className="p-2 bg-amber-500/10 text-amber-400 rounded-xl">
              <Percent className="w-4 h-4" />
            </div>
          </div>
          <div className="text-2xl font-black text-amber-400 tracking-tight">
            {avgOverlap.toFixed(1)}%
          </div>
          <p className="text-xs text-slate-500 mt-1">Overall mutual fund portfolio redundancy</p>
          <div className="absolute inset-x-0 bottom-0 h-0.5 bg-gradient-to-r from-amber-500 to-yellow-500" />
        </div>

        {/* Evaluated Scheme Combinations */}
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-lg relative overflow-hidden group hover:border-slate-700 transition">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-bold uppercase tracking-wider">Combinations Analyzed</span>
            <div className="p-2 bg-cyan-500/10 text-cyan-400 rounded-xl">
              <ArrowRightLeft className="w-4 h-4" />
            </div>
          </div>
          <div className="text-2xl font-black text-cyan-400 tracking-tight">
            {pairwise.length}
          </div>
          <p className="text-xs text-slate-500 mt-1">Pairwise statutory stock intersections</p>
          <div className="absolute inset-x-0 bottom-0 h-0.5 bg-gradient-to-r from-cyan-500 to-teal-400" />
        </div>
      </div>

      {/* 2. Interactive Head-to-Head Pair Comparator */}
      <div className="bg-slate-900/90 border border-slate-800 rounded-2xl p-5 shadow-xl space-y-4">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <div className="flex items-center gap-2">
            <ArrowRightLeft className="w-5 h-5 text-cyan-400" />
            <h3 className="text-sm font-bold text-slate-100">
              Interactive Head-to-Head Fund Comparator
            </h3>
          </div>
          <span className="text-xs text-slate-500">
            Compare any two mutual funds in your portfolio
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-400 mb-1">Fund 1</label>
            <select
              value={selectedFundA}
              onChange={(e) => setSelectedFundA(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-slate-950/80 border border-slate-800 text-xs text-slate-200 focus:outline-none focus:border-cyan-500/50 cursor-pointer"
            >
              {comparatorFunds.map((f) => (
                <option key={f.isin || f.scheme_name} value={f.scheme_name}>
                  {f.scheme_name} ({f.holdings_count} stocks)
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-400 mb-1">Fund 2</label>
            <select
              value={selectedFundB}
              onChange={(e) => setSelectedFundB(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-slate-950/80 border border-slate-800 text-xs text-slate-200 focus:outline-none focus:border-cyan-500/50 cursor-pointer"
            >
              {comparatorFunds.map((f) => (
                <option key={f.isin || f.scheme_name} value={f.scheme_name}>
                  {f.scheme_name} ({f.holdings_count} stocks)
                </option>
              ))}
            </select>
          </div>
        </div>

        {selectedFundA === selectedFundB ? (
          <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 text-center text-xs text-slate-400">
            Please choose two different schemes to compute their portfolio overlap.
          </div>
        ) : currentComparisonPair ? (
          <div className="bg-slate-950/80 border border-slate-800/80 rounded-xl p-4 space-y-4">
            <div className="flex flex-col sm:flex-row items-center justify-between gap-4">
              <div>
                <div className="text-xs text-slate-400">Calculated Portfolio Overlap</div>
                <div className="text-3xl font-black text-cyan-400 tracking-tight">
                  {(currentComparisonPair.overlap_pct || 0).toFixed(1)}%
                </div>
              </div>

              <div>
                {(() => {
                  const verdict = getVerdict(currentComparisonPair.overlap_pct || 0);
                  return (
                    <span
                      className={`px-3 py-1 rounded-full text-xs font-bold border ${verdict.color}`}
                    >
                      {verdict.label}
                    </span>
                  );
                })()}
              </div>

              <div className="text-right text-xs text-slate-400">
                <div>
                  Common Holdings:{' '}
                  <strong className="text-slate-200">
                    {currentComparisonPair.common_stocks_count || currentComparisonPair.common_holdings_count || (currentComparisonPair.top_overlapping_stocks || currentComparisonPair.common_holdings || []).length} stocks
                  </strong>
                </div>
              </div>
            </div>

            {(() => {
              const commonList = currentComparisonPair.top_overlapping_stocks || currentComparisonPair.common_holdings || [];
              if (commonList.length === 0) return null;
              return (
                <div className="space-y-2 pt-2 border-t border-slate-800/60">
                  <div className="text-xs font-bold text-slate-300">
                    Top Common Holdings Between These Schemes:
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2">
                    {commonList.slice(0, 9).map((s, idx) => (
                      <div
                        key={idx}
                        className="p-2.5 rounded-lg bg-slate-900/90 border border-slate-800 text-xs flex justify-between items-center"
                      >
                        <div className="truncate pr-2">
                          <div className="font-semibold text-slate-200 truncate">
                            {s.stock_name || s.stock}
                          </div>
                          <div className="text-xs text-slate-500 mt-0.5">
                            A: {s.weight_a ? `${s.weight_a.toFixed(1)}%` : '—'} | B: {s.weight_b ? `${s.weight_b.toFixed(1)}%` : '—'}
                          </div>
                        </div>
                        <div className="text-right shrink-0">
                          <span className="text-xs font-mono font-bold text-cyan-400 bg-cyan-950/40 px-1.5 py-0.5 rounded border border-cyan-500/20">
                            +{(s.overlap_weight ?? s.overlap_pct ?? 0).toFixed(1)}%
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              );
            })()}
          </div>
        ) : (
          <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 text-center text-xs text-slate-400">
            No direct overlap found between these schemes (0% common holdings).
          </div>
        )}
      </div>

      {/* 3. Toolbar & Filters for Ranked Pairwise Table */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4 shadow-lg flex flex-col md:flex-row items-center justify-between gap-4">
        {/* Left: Filter Buttons */}
        <div className="flex flex-wrap items-center gap-1.5 w-full md:w-auto">
          {[
            { id: 'ALL', label: 'All Combinations', count: pairwise.length },
            {
              id: 'HIGH',
              label: 'High Overlap (>35%)',
              count: pairwise.filter((p) => (p.overlap_pct || 0) >= 35).length,
            },
            {
              id: 'MODERATE',
              label: 'Moderate (20-35%)',
              count: pairwise.filter((p) => (p.overlap_pct || 0) >= 20 && (p.overlap_pct || 0) < 35).length,
            },
            {
              id: 'LOW',
              label: 'Low (<20%)',
              count: pairwise.filter((p) => (p.overlap_pct || 0) < 20).length,
            },
          ].map((btn) => (
            <button
              key={btn.id}
              onClick={() => setThresholdFilter(btn.id)}
              className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition cursor-pointer flex items-center gap-1.5 ${
                thresholdFilter === btn.id
                  ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 shadow-sm'
                  : 'bg-slate-800/40 text-slate-400 border border-slate-700/50 hover:bg-slate-800/80 hover:text-slate-200'
              }`}
            >
              {btn.label}
              <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-slate-950/60 text-slate-400">
                {btn.count}
              </span>
            </button>
          ))}
        </div>

        {/* Right: Search & Refresh */}
        <div className="flex items-center gap-3 w-full md:w-auto">
          <div className="relative flex-1 md:w-64">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search mutual fund scheme..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="w-full pl-9 pr-3 py-1.5 rounded-xl bg-slate-950/60 border border-slate-800 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500/50"
            />
          </div>

          <button
            onClick={fetchOverlap}
            title="Refresh Overlap Calculations"
            className="p-2 rounded-xl bg-slate-800/60 border border-slate-700/60 text-slate-300 hover:text-cyan-400 hover:border-cyan-500/40 transition cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Arbitrage Fund Exclusion Callout */}
      <div className="bg-slate-900/60 border border-slate-800 rounded-xl px-4 py-3 flex items-center justify-between text-xs text-slate-400">
        <div className="flex items-center gap-2.5">
          <Info className="w-4 h-4 text-cyan-400 shrink-0" />
          <span>
            <strong className="text-slate-200">Arbitrage Funds Excluded:</strong> Arbitrage funds (e.g. WhiteOak Capital Arbitrage Fund) hold fully-hedged cash-futures equity positions to harvest low-risk spread yields. They are intentionally excluded from equity duplication and overlap metrics to prevent false-positive alarms.
          </span>
        </div>
      </div>

      {/* 4. Ranked Pairwise Overlap Table */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl shadow-xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs text-slate-300">
            <thead className="bg-slate-950/80 text-slate-400 font-bold uppercase tracking-wider border-b border-slate-800">
              <tr>
                <th className="py-3 px-4 w-12 text-center">#</th>
                <th className="py-3 px-4">Fund A</th>
                <th className="py-3 px-4">Fund B</th>
                <th className="py-3 px-4 text-center">Overlap %</th>
                <th className="py-3 px-4 text-center">Common Stocks</th>
                <th className="py-3 px-4 text-center">Verdict</th>
                <th className="py-3 px-4 text-center w-16">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-medium">
              {filteredPairs.length === 0 ? (
                <tr>
                  <td colSpan="7" className="py-12 text-center text-slate-500">
                    No mutual fund pairs match your filter criteria.
                  </td>
                </tr>
              ) : (
                filteredPairs.map((pair, idx) => {
                  const isExpanded = !!expandedRows[idx];
                  const pct = pair.overlap_pct || 0;
                  const verdict = getVerdict(pct);

                  return (
                    <React.Fragment key={`${pair.fund_a}_${pair.fund_b}_${idx}`}>
                      <tr
                        onClick={() => toggleRow(idx)}
                        className={`hover:bg-slate-800/40 transition cursor-pointer ${
                          isExpanded ? 'bg-slate-800/30' : ''
                        }`}
                      >
                        <td className="py-3 px-4 text-center text-slate-500 font-mono">
                          {idx + 1}
                        </td>
                        <td className="py-3 px-4 max-w-xs">
                          <div className="font-bold text-slate-200 truncate" title={pair.fund_a}>
                            {pair.fund_a}
                          </div>
                        </td>
                        <td className="py-3 px-4 max-w-xs">
                          <div className="font-bold text-slate-200 truncate" title={pair.fund_b}>
                            {pair.fund_b}
                          </div>
                        </td>
                        <td className="py-3 px-4 text-center">
                          <div className="flex flex-col items-center gap-1">
                            <span className="font-black text-sm text-slate-100">
                              {pct.toFixed(1)}%
                            </span>
                            <div className="w-20 h-1.5 bg-slate-800 rounded-full overflow-hidden">
                              <div
                                style={{ width: `${Math.min(100, pct)}%` }}
                                className={`h-full ${verdict.barColor}`}
                              />
                            </div>
                          </div>
                        </td>
                        <td className="py-3 px-4 text-center font-bold text-slate-300">
                          {pair.common_holdings_count || (pair.common_holdings?.length || 0)}
                        </td>
                        <td className="py-3 px-4 text-center">
                          <span
                            className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold border ${verdict.color}`}
                          >
                            {verdict.label}
                          </span>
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

                      {/* Expandable Common Stocks Drawer */}
                      {isExpanded && (
                        <tr className="bg-slate-950/80 border-y border-slate-800/80">
                          <td colSpan="7" className="p-4">
                            <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-4 space-y-3">
                              <div className="flex items-center justify-between">
                                <span className="text-xs font-bold text-cyan-400 uppercase tracking-wide">
                                  Top Common Holdings & Weights:
                                </span>
                                <span className="text-[11px] text-slate-500">
                                  Weights: Fund A vs Fund B (Min Weight Overlap)
                                </span>
                              </div>

                              {(() => {
                                const commonList = pair.top_overlapping_stocks || pair.common_holdings || [];
                                if (commonList.length === 0) {
                                  return (
                                    <p className="text-xs text-slate-500 italic">
                                      No common holdings found for this pair.
                                    </p>
                                  );
                                }
                                return (
                                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
                                    {commonList.slice(0, 12).map((stock, sIdx) => (
                                      <div
                                        key={sIdx}
                                        className="p-2.5 rounded-lg bg-slate-950/70 border border-slate-800 flex items-center justify-between text-xs"
                                      >
                                        <div className="truncate pr-2">
                                          <div className="font-bold text-slate-200 truncate">
                                            {stock.stock_name || stock.stock}
                                          </div>
                                          <div className="text-xs text-slate-500 mt-0.5">
                                            A: {stock.weight_a ? `${stock.weight_a.toFixed(1)}%` : '—'} | B: {stock.weight_b ? `${stock.weight_b.toFixed(1)}%` : '—'}
                                          </div>
                                        </div>
                                        <div className="text-right shrink-0">
                                          <span className="text-xs font-mono font-bold text-cyan-400 bg-cyan-950/40 px-1.5 py-0.5 rounded border border-cyan-500/20">
                                            +{(stock.overlap_weight ?? stock.overlap_pct ?? 0).toFixed(1)}%
                                          </span>
                                        </div>
                                      </div>
                                    ))}
                                  </div>
                                );
                              })()}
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

      {/* 4. Portfolio Funds: Deep AI Due Diligence & Investment Advisory */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-6">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-4 border-b border-slate-800">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-cyan-500/10 text-cyan-400 border border-cyan-500/20 shadow-xs">
              <Bot className="w-5 h-5 text-cyan-400" />
            </div>
            <div>
              <div className="flex items-center gap-2.5">
                <h3 className="text-base font-bold text-slate-100 tracking-tight">
                  Portfolio Funds: Deep AI Due Diligence & Investment Advisory
                </h3>
                <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-cyan-500/10 text-cyan-300 border border-cyan-500/30 flex items-center gap-1">
                  <Sparkles className="w-3 h-3 text-cyan-400" />
                  Gemini / Groq LLM
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-0.5">
                Click any fund below to invoke Google Gemini (or your selected AI model) for deep analysis of underlying ETF/master fund holdings, fee drag, overlap risk, and actionable Buy / Hold / Sell advisory.
              </p>
            </div>
          </div>

          {/* Model Selector & Filter */}
          <div className="flex items-center gap-3 flex-wrap">
            <div className="flex items-center gap-2 bg-slate-950/80 border border-slate-800 rounded-xl px-3 py-1.5">
              <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
              <span className="text-xs text-slate-400 font-medium">Model:</span>
              <select
                value={selectedModel}
                onChange={(e) => setSelectedModel(e.target.value)}
                className="bg-transparent text-xs font-semibold text-slate-200 focus:outline-none cursor-pointer"
              >
                {availableAiModels.map((m) => (
                  <option key={m.id} value={m.id} className="bg-slate-900 text-slate-200">
                    {m.name} ({m.badge})
                  </option>
                ))}
              </select>
            </div>

            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                placeholder="Filter funds..."
                value={fundSearchTerm}
                onChange={(e) => setFundSearchTerm(e.target.value)}
                className="pl-8 pr-3 py-1.5 rounded-xl bg-slate-950/80 border border-slate-800 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500/50 w-48"
              />
            </div>
          </div>
        </div>

        {/* Funds List Grid (Domestic Mutual Funds Participating in Portfolio Overlap) */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {(data?.funds || [])
            .filter((f) => (f.category_type === 'INDIAN_MF' || f.is_indian_mf) && !f.is_us_etf && !f.is_ucits && !f.current_value_usd)
            .filter((f) => {
              if (!fundSearchTerm.trim()) return true;
              const q = fundSearchTerm.toLowerCase();
              return (
                (f.scheme_name && f.scheme_name.toLowerCase().includes(q)) ||
                (f.clean_name && f.clean_name.toLowerCase().includes(q)) ||
                (f.isin && f.isin.toLowerCase().includes(q)) ||
                (f.category && f.category.toLowerCase().includes(q))
              );
            })
            .map((fund, idx) => {
              const fundKey = fund.isin || fund.scheme_name;
              const isAnalyzing = analyzingFund === fundKey;
              const analysisResult = fundAnalysisResults[fundKey];
              const verdictBadge = analysisResult ? getVerdictBadge(analysisResult.verdict) : null;

              return (
                <div
                  key={fundKey || idx}
                  className="p-4 rounded-xl bg-slate-950/60 border border-slate-800/80 hover:border-slate-700 transition flex flex-col justify-between gap-3 shadow-xs"
                >
                  <div className="space-y-2">
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex-1">
                        <div className="flex items-center gap-2 flex-wrap">
                          <h4 className="text-sm font-bold text-slate-100 leading-snug">
                            {fund.clean_name || fund.scheme_name}
                          </h4>
                          {fund.is_fof && (
                            <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
                              Overseas FoF
                            </span>
                          )}
                          {fund.is_etf_or_index && (
                            <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                              Index / ETF
                            </span>
                          )}
                          {fund.is_arbitrage && (
                            <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-500/10 text-amber-400 border border-amber-500/20">
                              Arbitrage (Hedged)
                            </span>
                          )}
                          {!fund.is_fof && !fund.is_etf_or_index && !fund.is_arbitrage && (
                            <span className="px-2 py-0.5 rounded text-[10px] font-medium bg-slate-800 text-slate-400 border border-slate-700/60">
                              Direct Equity MF
                            </span>
                          )}
                          {fund.xirr_percentage != null && (
                            <span className={`px-2 py-0.5 rounded text-[10px] font-bold font-mono flex items-center gap-1 border ${
                              fund.xirr_percentage >= 0
                                ? 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30'
                                : 'bg-rose-500/15 text-rose-400 border-rose-500/30'
                            }`}>
                              ⚡ {fund.xirr_percentage > 0 ? '+' : ''}{fund.xirr_percentage.toFixed(2)}% XIRR
                            </span>
                          )}
                        </div>
                        <p className="text-[11px] text-slate-400 line-clamp-1 mt-0.5" title={fund.scheme_name}>
                          {fund.scheme_name}
                        </p>
                      </div>

                      {/* Verdict badge if already analyzed */}
                      {verdictBadge && (
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border shrink-0 flex items-center gap-1 ${verdictBadge.color}`}>
                          <span className={`w-1.5 h-1.5 rounded-full ${verdictBadge.dot}`} />
                          {verdictBadge.label}
                        </span>
                      )}
                    </div>

                    {/* Financial Metrics Strip */}
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 py-2 px-3 rounded-lg bg-slate-900/80 border border-slate-800/60 text-xs">
                      <div>
                        <div className="text-xs text-slate-400 font-medium">Current Value</div>
                        <div className="font-bold text-slate-100">
                          {formatINR(fund.current_value_inr)}
                        </div>
                        <div className="text-xs text-slate-500 mt-0.5">
                          Cost: {formatINR(fund.invested_value_inr)}
                        </div>
                      </div>
                      <div>
                        <div className="text-[10px] text-slate-400">P&L Return</div>
                        <div className={`font-bold ${fund.pnl_percentage >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                          {fund.pnl_percentage >= 0 ? '+' : ''}{fund.pnl_percentage}%
                        </div>
                        <div className="text-xs text-slate-500 mt-0.5">
                          Absolute
                        </div>
                      </div>
                      <div>
                        <div className="text-[10px] text-slate-400">Holding XIRR</div>
                        <div className={`font-bold font-mono ${
                          fund.xirr_percentage == null
                            ? 'text-slate-400'
                            : fund.xirr_percentage >= 0
                            ? 'text-emerald-400'
                            : 'text-rose-400'
                        }`}>
                          {fund.xirr_percentage != null
                            ? `${fund.xirr_percentage > 0 ? '+' : ''}${fund.xirr_percentage.toFixed(2)}%`
                            : '—'}
                        </div>
                        <div className="text-xs text-slate-500 mt-0.5">
                          Compounded p.a.
                        </div>
                      </div>
                      <div>
                        <div className="text-[10px] text-slate-400">Portfolio Weight</div>
                        <div className="font-bold text-slate-200">
                          {fund.portfolio_weight_pct || 0}%
                        </div>
                        <div className="text-[10px] text-slate-400 truncate">
                          {fund.quantity ? `Qty: ${fund.quantity.toLocaleString('en-IN')}` : (fund.expense_ratio ? `TER: ${fund.expense_ratio}` : 'Active Portfolio')}
                        </div>
                      </div>
                    </div>

                    {/* Active Running SIP Pill */}
                    {fund.sip && (
                      <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-rose-500/10 border border-rose-500/20 text-[11px]">
                        <Clock className="w-3.5 h-3.5 text-rose-400 shrink-0" />
                        <span className="text-slate-300 font-medium">Running SIP:</span>
                        <span className="font-bold text-rose-400">
                          -{formatINR(fund.sip.monthly_amount)}/mo
                        </span>
                        <span className="text-slate-400">
                          ({fund.sip.installments_count} debits)
                        </span>
                      </div>
                    )}

                    {/* Underlying peek & overlap warning */}
                    <div className="space-y-1">
                      {fund.top_holdings && fund.top_holdings.length > 0 && (
                        <div className="text-[11px] text-slate-400 line-clamp-1">
                          <span className="text-slate-400 font-medium">Underlying: </span>
                          {fund.top_holdings.map((h) => h.company_name).join(', ')}
                        </div>
                      )}
                      {fund.is_arbitrage ? (
                        <div className="text-[11px] text-cyan-400/90 flex items-center gap-1">
                          <Info className="w-3 h-3 shrink-0" />
                          <span>Exempt from equity overlap (cash-futures hedged strategy)</span>
                        </div>
                      ) : (
                        fund.highest_overlap && fund.highest_overlap.overlap_pct >= 25 && (
                          <div className="text-[11px] text-amber-400 flex items-center gap-1">
                            <AlertCircle className="w-3 h-3 shrink-0" />
                            <span>{fund.highest_overlap.overlap_pct}% overlap with {fund.highest_overlap.with_fund?.slice(0, 28)}...</span>
                          </div>
                        )
                      )}
                    </div>
                  </div>

                  {/* Trigger AI Button */}
                  <div className="pt-2 border-t border-slate-800/60 flex items-center justify-between">
                    <span className="text-[10px] text-slate-400 font-mono">
                      {fund.isin || 'CAMS / KFintech'}
                    </span>
                    <button
                      onClick={() => analyzeFund(fund)}
                      disabled={isAnalyzing}
                      className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer flex items-center gap-1.5 ${
                        analysisResult
                          ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 hover:bg-cyan-500/30'
                          : 'bg-gradient-to-r from-cyan-600 to-indigo-600 text-white hover:opacity-90 shadow-xs'
                      }`}
                    >
                      {isAnalyzing ? (
                        <>
                          <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                          <span>Analyzing with Gemini...</span>
                        </>
                      ) : analysisResult ? (
                        <>
                          <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
                          <span>View Gemini Advisory</span>
                          <ArrowUpRight className="w-3 h-3" />
                        </>
                      ) : (
                        <>
                          <Bot className="w-3.5 h-3.5" />
                          <span>Deep AI Advisory</span>
                          <ArrowUpRight className="w-3 h-3" />
                        </>
                      )}
                    </button>
                  </div>
                </div>
              );
            })}
        </div>
      </div>

      {/* 5. Deep AI Advisory Pop-out Modal (Styled identically to PDF Viewer / AI Copilot) */}
      {activeModalFund && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-2 sm:p-4 bg-slate-950/85 animate-in fade-in duration-150">
          {/* Backdrop overlay */}
          <div
            onClick={() => setActiveModalFund(null)}
            className="fixed inset-0"
            aria-hidden="true"
          />

          {/* Main Pop-out Window */}
          <div
            className={`pdf-modal-container relative z-10 ${
              isModalWide
                ? 'w-[98vw] h-[96vh]'
                : 'w-[95vw] max-w-7xl xl:max-w-[1650px] 2xl:max-w-[1850px] h-[92vh]'
            } bg-slate-900 border border-slate-700/90 rounded-2xl shadow-2xl flex flex-col overflow-hidden ring-1 ring-white/10 transition-all duration-200`}
          >
            {/* Pop-out Header */}
            <div className="px-5 py-3.5 border-b border-slate-800 flex items-center justify-between gap-3 bg-slate-900/90 shrink-0">
              <div className="flex items-center gap-3 min-w-0">
                <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-cyan-500 to-indigo-600 flex items-center justify-center text-white shadow-md shadow-cyan-500/20 shrink-0">
                  <Bot className="w-5 h-5" />
                </div>
                <div className="min-w-0">
                  <h2 className="text-base font-bold text-slate-100 flex items-center gap-2 truncate">
                    <span>{activeModalFund.clean_name || activeModalFund.scheme_name}</span>
                    <span className="text-xs font-bold px-2.5 py-0.5 rounded-full bg-cyan-500/10 text-cyan-300 border border-cyan-500/30 shrink-0 hidden sm:inline-flex items-center gap-1.5">
                      <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
                      Deep AI Advisory
                    </span>
                  </h2>
                  <p className="text-xs text-slate-400 truncate mt-0.5">
                    {activeModalFund.scheme_name}
                  </p>
                </div>
              </div>

              {/* Action Buttons on Right (Matching Copilot) */}
              <div className="flex items-center gap-2 shrink-0">
                {/* Model Selector Dropdown */}
                <div className="relative inline-flex items-center">
                  <select
                    value={selectedModel}
                    onChange={(e) => {
                      const newM = e.target.value;
                      setSelectedModel(newM);
                      reAnalyzeFund(activeModalFund, newM);
                    }}
                    disabled={analyzingFund === (activeModalFund.isin || activeModalFund.scheme_name)}
                    title="Select AI model for Fund Advisory"
                    className="appearance-none bg-slate-950/90 hover:bg-slate-950 text-cyan-300 font-medium text-[11px] border border-cyan-500/30 hover:border-cyan-500/60 rounded-lg pl-2.5 pr-7 py-1.5 focus:outline-none focus:ring-1 focus:ring-cyan-400 transition cursor-pointer shadow-sm"
                  >
                    {availableAiModels.map((m) => (
                      <option key={m.id} value={m.id} className="bg-slate-900 text-slate-200 py-1">
                        {m.name}
                      </option>
                    ))}
                  </select>
                  <ChevronDown className="w-3.5 h-3.5 text-cyan-400/80 absolute right-2 pointer-events-none" />
                </div>

                {/* Re-analyze Button */}
                <button
                  type="button"
                  onClick={() => reAnalyzeFund(activeModalFund, selectedModel)}
                  title="Re-run AI Analysis"
                  disabled={analyzingFund === (activeModalFund.isin || activeModalFund.scheme_name)}
                  className="p-1.5 px-3 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 hover:text-white border border-slate-700/80 transition cursor-pointer flex items-center gap-1.5 text-xs shadow-sm"
                >
                  <RefreshCw
                    className={`w-3.5 h-3.5 text-cyan-400 ${
                      analyzingFund === (activeModalFund.isin || activeModalFund.scheme_name) ? 'animate-spin' : ''
                    }`}
                  />
                  <span className="text-[11px] font-medium hidden sm:inline">Re-analyze</span>
                </button>

                {/* Expand / Collapse Button */}
                <button
                  type="button"
                  onClick={() => setIsModalWide((prev) => !prev)}
                  className="p-1.5 px-3 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 hover:text-white border border-slate-700/80 transition cursor-pointer flex items-center gap-1.5 text-xs shadow-sm"
                  title={isModalWide ? 'Collapse to standard width' : 'Expand full screen'}
                >
                  {isModalWide ? (
                    <>
                      <Minimize2 className="w-3.5 h-3.5 text-cyan-400" />
                      <span className="text-xs font-medium hidden sm:inline">Standard</span>
                    </>
                  ) : (
                    <>
                      <Maximize2 className="w-3.5 h-3.5 text-cyan-400" />
                      <span className="text-xs font-medium hidden sm:inline">Full Screen</span>
                    </>
                  )}
                </button>

                {/* Close Button */}
                <button
                  type="button"
                  onClick={() => setActiveModalFund(null)}
                  className="p-1.5 px-2 rounded-lg bg-slate-800/80 hover:bg-rose-950/60 text-slate-400 hover:text-rose-300 border border-slate-700/80 hover:border-rose-500/50 transition cursor-pointer flex items-center justify-center"
                  title="Close overlay (Esc)"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>

            {/* Modal Body */}
            <div className="pdf-ai-pane p-6 sm:p-8 overflow-y-auto space-y-6 custom-scrollbar flex-1">
              {analyzingFund === (activeModalFund.isin || activeModalFund.scheme_name) ? (
                <div className="py-16 flex flex-col items-center justify-center space-y-4 text-center">
                  <div className="relative">
                    <div className="w-16 h-16 rounded-2xl bg-cyan-500/10 border border-cyan-500/30 flex items-center justify-center animate-pulse">
                      <Sparkles className="w-8 h-8 text-cyan-400 animate-spin" />
                    </div>
                  </div>
                  <div>
                    <h4 className="text-sm font-bold text-slate-200">
                      Dissecting Fund DNA & Underlying Holdings...
                    </h4>
                    <p className="text-xs text-slate-400 max-w-md mt-1">
                      Google Gemini is analyzing the underlying ETF/master fund, evaluating portfolio overlap risk, and generating an institutional Buy / Hold / Sell advisory.
                    </p>
                  </div>
                  <div className="w-48 h-1.5 bg-slate-800 rounded-full overflow-hidden">
                    <div className="w-full h-full bg-cyan-500 animate-[shimmer_1.5s_infinite]" />
                  </div>
                </div>
              ) : fundAnalysisResults[activeModalFund.isin || activeModalFund.scheme_name] ? (
                (() => {
                  const result = fundAnalysisResults[activeModalFund.isin || activeModalFund.scheme_name];
                  const verdictBadge = getVerdictBadge(result.verdict);

                  return (
                    <div className="space-y-5">
                      {/* Verdict Banner */}
                      <div className={`p-4 rounded-xl border flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${verdictBadge.color}`}>
                        <div className="flex items-center gap-2.5">
                          <span className={`w-3 h-3 rounded-full shrink-0 ${verdictBadge.dot}`} />
                          <div>
                            <div className="text-xs font-bold uppercase tracking-wider">
                              Executive Recommendation
                            </div>
                            <div className="text-lg sm:text-xl font-black tracking-tight mt-0.5">
                              {verdictBadge.label}
                            </div>
                          </div>
                        </div>

                        <div className="text-[11px] text-slate-400 sm:text-right">
                          <div>Model: <span className="font-semibold text-slate-200">{result.model}</span></div>
                          <div>Provider: <span className="font-semibold text-slate-200">{result.provider}</span></div>
                        </div>
                      </div>

                      {/* Quick Snapshot Strip */}
                      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 p-4 rounded-2xl bg-slate-950/70 border border-slate-800">
                        <div>
                          <div className="text-xs text-slate-400 font-medium">Current Value</div>
                          <div className="text-base sm:text-lg font-bold text-slate-100 mt-0.5">{formatINR(result.current_value_inr)}</div>
                          {result.current_value_usd ? (
                            <div className="text-xs text-cyan-400 font-mono mt-0.5">
                              ${result.current_value_usd.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} USD
                            </div>
                          ) : null}
                        </div>
                        <div>
                          <div className="text-xs text-slate-400 font-medium">Invested Capital</div>
                          <div className="text-base sm:text-lg font-bold text-slate-300 mt-0.5">{formatINR(result.invested_value_inr)}</div>
                          {result.invested_value_usd ? (
                            <div className="text-xs text-slate-400 font-mono mt-0.5">
                              ${result.invested_value_usd.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} USD
                            </div>
                          ) : null}
                        </div>
                        <div>
                          <div className="text-xs text-slate-400 font-medium">Return & XIRR</div>
                          <div className={`text-base sm:text-lg font-bold mt-0.5 ${result.pnl_percentage >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                            {result.pnl_percentage >= 0 ? '+' : ''}{result.pnl_percentage}%
                            {result.xirr_percentage != null && (
                              <span className={`ml-1 text-[11px] font-bold font-mono ${
                                result.xirr_percentage >= 0 ? 'text-emerald-400' : 'text-rose-400'
                              }`}>
                                ({result.xirr_percentage > 0 ? '+' : ''}{result.xirr_percentage.toFixed(2)}% XIRR)
                              </span>
                            )}
                          </div>
                          <div className="text-xs text-slate-400 mt-0.5">
                            {result.portfolio_weight_pct || 0}% of portfolio
                          </div>
                        </div>
                        <div>
                          <div className="text-xs text-slate-400 font-medium">Expense Ratio (TER)</div>
                          <div className="text-base sm:text-lg font-bold font-mono text-cyan-300 mt-0.5">
                            {result.expense_ratio || activeModalFund.expense_ratio || '—'}
                          </div>
                          <div className="text-xs text-slate-500 mt-0.5">
                            {result.expense_ratio && result.expense_ratio !== '—' ? 'Annual fund drag' : 'Direct / Non-MF'}
                          </div>
                        </div>
                        <div>
                          <div className="text-xs text-slate-400 font-medium">Monthly SIP / Custody</div>
                          <div className="text-base sm:text-lg font-bold text-rose-400 mt-0.5">
                            {result.monthly_sip ? `-${formatINR(result.monthly_sip.monthly_total)}/mo` : (result.sources && result.sources.length > 0 ? result.sources.join(', ') : 'Direct Portfolio')}
                          </div>
                        </div>
                      </div>

                      {/* Top 20 Underlying Holdings (Look-Through) */}
                      {(() => {
                        const holdings = result.top_holdings || activeModalFund.top_holdings || [];
                        if (!holdings || holdings.length === 0) return null;
                        const maxWeight = Math.max(...holdings.map((h) => Number(h.weight_pct) || 0), 1);
                        const totalWeight = holdings.reduce((sum, h) => sum + (Number(h.weight_pct) || 0), 0);

                        return (
                          <div className="rounded-xl border border-slate-800 bg-slate-950/60 overflow-hidden shadow-xs">
                            <div className="px-3.5 py-2.5 bg-slate-900/90 border-b border-slate-800 flex items-center justify-between gap-2 flex-wrap">
                              <div className="flex items-center gap-2">
                                <Layers className="w-4 h-4 text-cyan-400 shrink-0" />
                                <span className="text-xs font-bold text-slate-100">
                                  Top {holdings.length} Underlying Securities (Fund Look-Through)
                                </span>
                              </div>
                              <span className="text-[11px] font-mono text-cyan-300 bg-cyan-950/70 border border-cyan-800/50 px-2 py-0.5 rounded-full">
                                Tracked Weight: {totalWeight.toFixed(1)}% of AUM
                              </span>
                            </div>

                            <div className="overflow-x-auto max-h-72 overflow-y-auto custom-scrollbar">
                              <table className="w-full text-left text-xs border-collapse">
                                <thead>
                                  <tr className="text-slate-400 text-[10px] uppercase tracking-wider border-b border-slate-800/80 sticky top-0 bg-slate-900 z-10">
                                    <th className="py-2 px-3 w-10 text-center font-semibold">#</th>
                                    <th className="py-2 px-3 font-semibold">Company / Asset</th>
                                    <th className="py-2 px-3 font-semibold hidden sm:table-cell">Sector</th>
                                    <th className="py-2 px-3 w-24 text-right font-semibold">Weight</th>
                                    <th className="py-2 px-3 w-32 hidden md:table-cell font-semibold">Allocation</th>
                                  </tr>
                                </thead>
                                <tbody className="divide-y divide-slate-800/50 font-mono text-[11px]">
                                  {holdings.map((h, idx) => {
                                    const w = Number(h.weight_pct) || 0;
                                    const barWidth = Math.min(100, Math.max(4, (w / maxWeight) * 100));
                                    return (
                                      <tr key={idx} className="hover:bg-slate-800/30 transition-colors">
                                        <td className="py-1.5 px-3 text-center text-slate-500 font-sans text-[10px]">
                                          {idx + 1}
                                        </td>
                                        <td className="py-1.5 px-3 text-slate-100 font-sans font-semibold">
                                          {h.company_name || h.name}
                                        </td>
                                        <td className="py-1.5 px-3 text-slate-400 font-sans hidden sm:table-cell">
                                          <span className="px-1.5 py-0.5 rounded bg-slate-800/90 text-[10px] text-slate-300 border border-slate-700/60">
                                            {h.sector && h.sector !== 'Unspecified' ? h.sector : 'General'}
                                          </span>
                                        </td>
                                        <td className="py-1.5 px-3 text-right font-bold text-cyan-300">
                                          {w.toFixed(2)}%
                                        </td>
                                        <td className="py-1.5 px-3 hidden md:table-cell">
                                          <div className="w-full h-1.5 bg-slate-800 rounded-full overflow-hidden">
                                            <div
                                              className="h-full bg-gradient-to-r from-cyan-500 to-emerald-400 rounded-full"
                                              style={{ width: `${barWidth}%` }}
                                            />
                                          </div>
                                        </td>
                                      </tr>
                                    );
                                  })}
                                </tbody>
                              </table>
                            </div>
                          </div>
                        );
                      })()}

                      {/* Markdown Analysis Content */}
                      <div className="markdown-content text-slate-200 text-sm sm:text-[15px] leading-relaxed border-t border-slate-800/80 pt-5">
                        <ReactMarkdown
                          remarkPlugins={[remarkGfm]}
                          components={markdownComponents}
                        >
                          {normalizeMarkdown(result.analysis)}
                        </ReactMarkdown>
                      </div>
                    </div>
                  );
                })()
              ) : null}
            </div>

            {/* Modal Footer */}
            {fundAnalysisResults[activeModalFund.isin || activeModalFund.scheme_name] && (
              <div className="px-6 py-4 border-t border-slate-800 bg-slate-950/80 flex items-center justify-between gap-3 shrink-0">
                <button
                  onClick={() =>
                    handleCopyAnalysis(
                      fundAnalysisResults[activeModalFund.isin || activeModalFund.scheme_name]?.analysis
                    )
                  }
                  className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white text-xs sm:text-sm font-semibold flex items-center gap-2 transition cursor-pointer"
                >
                  {copiedFund ? <Check className="w-4 h-4 text-emerald-400" /> : <Copy className="w-4 h-4" />}
                  <span>{copiedFund ? 'Copied to Clipboard!' : 'Copy Full Advisory'}</span>
                </button>

                <button
                  onClick={() => setActiveModalFund(null)}
                  className="px-5 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold text-xs sm:text-sm transition cursor-pointer"
                >
                  Done
                </button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
