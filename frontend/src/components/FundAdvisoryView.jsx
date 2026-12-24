import React, { useState, useEffect } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  Bot,
  Sparkles,
  Search,
  RefreshCw,
  AlertCircle,
  Copy,
  Check,
  TrendingUp,
  TrendingDown,
  Coins,
  Clock,
  ArrowUpRight,
  X,
  Layers,
  ShieldAlert,
  PieChart,
  Maximize2,
  Minimize2,
  ChevronDown,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

/**
 * Normalizes raw LLM markdown into standard GFM:
 * - Expands single-line / collapsed table rows into separate lines (| a | b | |---|---| -> real rows)
 * - Ensures blank lines before and after tables and section headings
 * - Enhances numbered section titles (1. 🎯, 2. 🧬, 3. 🔍, etc.) into clean H3 headers
 */
export const normalizeMarkdown = (text) => {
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

export default function FundAdvisoryView({ isMasked = false }) {
  const { authFetch } = useAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Model & Filter state
  const [selectedModel, setSelectedModel] = useState('gemini-3.5-flash');
  const [analyzingFund, setAnalyzingFund] = useState(null);
  const [fundAnalysisResults, setFundAnalysisResults] = useState({});
  const [activeModalFund, setActiveModalFund] = useState(null);
  const [fundSearchTerm, setFundSearchTerm] = useState('');
  const [fundCategoryFilter, setFundCategoryFilter] = useState('ALL'); // 'ALL' | 'INDIAN_MF' | 'INDIAN_ETF' | 'STOCKS' | 'REIT' | 'INVIT' | 'FOREIGN_ETF' | 'INTERNATIONAL_MF' | 'US_ETF' | 'NPS' | 'SGB' | 'RETIREMENT_DEBT'
  const [copiedFund, setCopiedFund] = useState(false);
  const [isModalWide, setIsModalWide] = useState(true);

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

  const fetchFunds = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await authFetch('/api/mf-overlap');
      if (!res.ok) throw new Error(`API returned HTTP ${res.status}`);
      const json = await res.json();
      setData(json);
    } catch (err) {
      console.error('Error fetching funds for advisory:', err);
      setError(err.message || 'Failed to fetch portfolio funds');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchFunds();
  }, []);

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
    if (v.includes('TRIM') || v.includes('REDUCE') || v.includes('PARTIAL')) {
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

  const analyzeFund = async (fund, targetModel) => {
    const fundKey = fund.isin || fund.scheme_name;
    const modelToUse = targetModel || selectedModel;
    setActiveModalFund(fund);

    if (fundAnalysisResults[fundKey] && (!targetModel || fundAnalysisResults[fundKey].model_id === modelToUse)) {
      return;
    }

    setAnalyzingFund(fundKey);
    try {
      const res = await authFetch('/api/copilot/analyze-fund', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          fund_name: fund.scheme_name,
          isin: fund.isin || fund.symbol,
          model: modelToUse,
        }),
      });
      if (!res.ok) throw new Error(`Analysis failed with HTTP ${res.status}`);
      const result = await res.json();
      setFundAnalysisResults((prev) => ({
        ...prev,
        [fundKey]: {
          ...result,
          model_id: modelToUse,
        },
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

  const reAnalyzeFund = (fund, targetModel) => {
    const fundKey = fund.isin || fund.scheme_name;
    setFundAnalysisResults((prev) => {
      const copy = { ...prev };
      delete copy[fundKey];
      return copy;
    });
    analyzeFund(fund, targetModel || selectedModel);
  };

  const handleCopyAnalysis = (text) => {
    if (!text) return;
    navigator.clipboard.writeText(text);
    setCopiedFund(true);
    setTimeout(() => setCopiedFund(false), 2000);
  };

  const rawFunds = data?.funds || [];

  // Granular counts across all 11 canonical categories
  const counts = {
    ALL: rawFunds.length,
    INDIAN_MF: rawFunds.filter((f) => (f.category_type === 'INDIAN_MF' || f.is_indian_mf) && !f.is_us_etf && !f.is_ucits).length,
    INDIAN_ETF: rawFunds.filter((f) => (f.category_type === 'INDIAN_ETF' || f.is_indian_etf) && !f.is_us_etf && !f.is_ucits && !f.is_commodity_etf).length,
    COMMODITY_ETF: rawFunds.filter((f) => f.category_type === 'COMMODITY_ETF' || f.is_commodity_etf).length,
    STOCKS: rawFunds.filter((f) => (f.category_type === 'STOCKS' || f.is_stock) && !f.is_us_etf && !f.is_ucits).length,
    REIT: rawFunds.filter((f) => f.category_type === 'REIT' || f.is_reit).length,
    INVIT: rawFunds.filter((f) => f.category_type === 'INVIT' || f.is_invit).length,
    FOREIGN_ETF: rawFunds.filter((f) => (f.category_type === 'FOREIGN_ETF' || f.is_foreign_etf) && !f.is_international_mf).length,
    INTERNATIONAL_MF: rawFunds.filter((f) => f.category_type === 'INTERNATIONAL_MF' || f.is_international_mf).length,
    US_ETF: rawFunds.filter((f) => f.category_type === 'US_ETF' || f.is_us_etf || f.is_ucits).length,
    NPS: rawFunds.filter((f) => f.category_type === 'NPS' || f.is_nps).length,
    SGB: rawFunds.filter((f) => f.category_type === 'SGB' || f.is_sgb).length,
    RETIREMENT_DEBT: rawFunds.filter((f) => f.category_type === 'RETIREMENT_DEBT' || f.is_retirement_debt).length,
  };

  const categoryTabs = [
    { id: 'ALL', label: 'All Holdings', count: counts.ALL, icon: '💼' },
    { id: 'INDIAN_MF', label: 'Indian Mutual Funds', count: counts.INDIAN_MF, icon: '🇮🇳' },
    { id: 'INDIAN_ETF', label: 'Indian ETFs', count: counts.INDIAN_ETF, icon: '📊' },
    { id: 'COMMODITY_ETF', label: 'Commodity ETFs', count: counts.COMMODITY_ETF, icon: '🪙' },
    { id: 'STOCKS', label: 'Stocks', count: counts.STOCKS, icon: '📈' },
    { id: 'REIT', label: 'REITs', count: counts.REIT, icon: '🏢' },
    { id: 'INVIT', label: 'InvITs', count: counts.INVIT, icon: '⚡' },
    { id: 'FOREIGN_ETF', label: 'Foreign ETFs', count: counts.FOREIGN_ETF, icon: '🌐' },
    { id: 'INTERNATIONAL_MF', label: 'International MFs', count: counts.INTERNATIONAL_MF, icon: '🌍' },
    { id: 'US_ETF', label: 'US ETFs & UCITS', count: counts.US_ETF, icon: '🇺🇸' },
    { id: 'NPS', label: 'NPS Pension', count: counts.NPS, icon: '🏛️' },
    { id: 'SGB', label: 'SGB Gold Bonds', count: counts.SGB, icon: '👑' },
    { id: 'RETIREMENT_DEBT', label: 'Retirement Debt & EPF', count: counts.RETIREMENT_DEBT, icon: '🛡️' },
  ];

  const filteredFunds = rawFunds.filter((fund) => {
    // 1. Strict Isolation Guards
    const isOverseasOrUcits = (
      fund.category_type === 'US_ETF' ||
      Boolean(fund.is_us_etf) ||
      Boolean(fund.is_ucits) ||
      (fund.symbol && ['XMAF', 'LGQM', 'XMKA', 'SPYL', 'WSML', 'EIMI', 'DPYA', 'WTAI', 'IART', 'XUSE'].some((t) => (fund.symbol || '').toUpperCase().includes(t))) ||
      (fund.scheme_name && ['AFRICA', 'UCITS', 'MSCI'].some((t) => (fund.scheme_name || '').toUpperCase().includes(t))) ||
      Boolean(fund.current_value_usd && fund.current_value_usd > 0)
    );

    // If filtering domestic tabs, overseas/UCITS assets must NEVER appear
    if (fundCategoryFilter !== 'ALL' && fundCategoryFilter !== 'US_ETF' && fundCategoryFilter !== 'FOREIGN_ETF' && fundCategoryFilter !== 'INTERNATIONAL_MF') {
      if (isOverseasOrUcits) return false;
    }

    // Commodity ETFs (Gold/Silver) must NEVER leak into Indian ETFs or Stocks
    const isCommodity = (
      fund.category_type === 'COMMODITY_ETF' ||
      Boolean(fund.is_commodity_etf) ||
      (fund.symbol && ['GOLDBEES', 'SILVERBEES', 'TATAGOLD', 'TATSILV', 'SILVERIETF'].some((t) => (fund.symbol || '').toUpperCase().includes(t)))
    );

    if (fundCategoryFilter === 'INDIAN_ETF' || fundCategoryFilter === 'STOCKS') {
      if (isCommodity) return false;
    }

    if (fundCategoryFilter !== 'ALL') {
      const matchType = fund.category_type === fundCategoryFilter;
      const matchFlag = (
        (fundCategoryFilter === 'INDIAN_MF' && fund.is_indian_mf) ||
        (fundCategoryFilter === 'INDIAN_ETF' && fund.is_indian_etf) ||
        (fundCategoryFilter === 'COMMODITY_ETF' && fund.is_commodity_etf) ||
        (fundCategoryFilter === 'STOCKS' && fund.is_stock) ||
        (fundCategoryFilter === 'REIT' && fund.is_reit) ||
        (fundCategoryFilter === 'INVIT' && fund.is_invit) ||
        (fundCategoryFilter === 'FOREIGN_ETF' && (fund.category_type === 'FOREIGN_ETF' || fund.is_foreign_etf) && !fund.is_international_mf) ||
        (fundCategoryFilter === 'INTERNATIONAL_MF' && (fund.category_type === 'INTERNATIONAL_MF' || fund.is_international_mf)) ||
        (fundCategoryFilter === 'US_ETF' && fund.is_us_etf) ||
        (fundCategoryFilter === 'NPS' && fund.is_nps) ||
        (fundCategoryFilter === 'SGB' && fund.is_sgb) ||
        (fundCategoryFilter === 'RETIREMENT_DEBT' && fund.is_retirement_debt)
      );
      if (!matchType && !matchFlag) return false;
    }
    if (fundSearchTerm.trim()) {
      const q = fundSearchTerm.toLowerCase();
      const matchName = fund.scheme_name && fund.scheme_name.toLowerCase().includes(q);
      const matchClean = fund.clean_name && fund.clean_name.toLowerCase().includes(q);
      const matchIsin = fund.isin && fund.isin.toLowerCase().includes(q);
      const matchSym = fund.symbol && fund.symbol.toLowerCase().includes(q);
      const matchCat = fund.category && fund.category.toLowerCase().includes(q);
      if (!matchName && !matchClean && !matchIsin && !matchSym && !matchCat) return false;
    }
    return true;
  });

  const totalMfVal = rawFunds.reduce((acc, f) => acc + (f.current_value_inr || 0), 0);
  const totalUsdVal = rawFunds.reduce((acc, f) => acc + (f.current_value_usd || 0), 0);
  const totalSipCommitment = rawFunds.reduce((acc, f) => acc + (f.sip?.monthly_amount || 0), 0);

  if (loading) {
    return (
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-12 text-center shadow-xl space-y-4">
        <div className="flex items-center justify-center">
          <RefreshCw className="w-8 h-8 text-cyan-400 animate-spin" />
        </div>
        <p className="text-sm font-semibold text-slate-300">
          Loading portfolio funds inventory and underlying ETF look-through...
        </p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-rose-950/20 border border-rose-500/30 rounded-2xl p-8 text-center space-y-3">
        <AlertCircle className="w-8 h-8 text-rose-400 mx-auto" />
        <h3 className="text-base font-bold text-rose-300">Failed to Load Fund Advisory</h3>
        <p className="text-xs text-slate-400">{error}</p>
        <button
          onClick={fetchFunds}
          className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-bold text-slate-200 transition cursor-pointer"
        >
          Retry
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6 animate-in fade-in duration-300">
      {/* 1. Header Banner */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-6">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-4 border-b border-slate-800">
          <div className="flex items-center gap-3">
            <div className="p-3 rounded-2xl bg-gradient-to-br from-cyan-500/20 to-indigo-500/20 text-cyan-400 border border-cyan-500/30 shadow-xs">
              <Bot className="w-6 h-6 text-cyan-400" />
            </div>
            <div>
              <div className="flex items-center gap-2.5">
                <h2 className="text-lg font-bold text-slate-100 tracking-tight">
                  Portfolio Funds: Deep AI Due Diligence & Investment Advisory
                </h2>
                <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-cyan-500/10 text-cyan-300 border border-cyan-500/30 flex items-center gap-1">
                  <Sparkles className="w-3 h-3 text-cyan-400" />
                  Gemini / Groq LLM
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-1 max-w-3xl">
                Institutional-grade advisory across 11 canonical asset classes: <strong>Indian Mutual Funds</strong>, <strong>Indian ETFs</strong>, <strong>Direct Stocks</strong>, <strong>REITs</strong>, <strong>InvITs</strong>, <strong>Foreign ETFs</strong> (MON100, FANG), <strong>International FoFs</strong>, <strong>US ETFs & UCITS</strong>, <strong>NPS Schemes</strong>, <strong>Sovereign Gold Bonds (SGB)</strong>, and <strong>Retirement Debt (EPF/PPF/SAF)</strong>. Invokes Gemini for business moats, REIT WALE & yields, sovereign backing & tax exemptions, ETF lookthrough, and an unambiguous recommendation on whether to <strong>Buy More</strong>, <strong>Hold & Continue SIP</strong>, <strong>Trim</strong>, or <strong>Sell / Exit</strong>.
              </p>
            </div>
          </div>

          {/* Model Selector & Search */}
          <div className="flex items-center gap-3 flex-wrap">
            <div className="flex items-center gap-2 bg-slate-950/80 border border-slate-800 rounded-xl px-3 py-1.5 shadow-xs">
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

            <button
              onClick={fetchFunds}
              title="Refresh Funds Inventory"
              className="p-2 rounded-xl bg-slate-800/80 hover:bg-slate-700/80 text-slate-400 hover:text-slate-200 border border-slate-700/60 transition cursor-pointer"
            >
              <RefreshCw className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        {/* 2. Executive KPI Metrics Strip */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800/80 space-y-1">
            <span className="text-xs text-slate-400 font-medium">Evaluated Holdings</span>
            <div className="text-lg font-bold text-slate-100 flex items-center gap-2">
              <Layers className="w-4 h-4 text-cyan-400" />
              <span>{rawFunds.length} Unique Holdings</span>
            </div>
            <div className="text-[11px] text-slate-500">
              Across 11 Asset Categories
            </div>
          </div>

          <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800/80 space-y-1">
            <span className="text-xs text-slate-400 font-medium">Total Holdings Valuation</span>
            <div className="text-lg font-bold text-slate-100 flex items-center gap-2">
              <Coins className="w-4 h-4 text-emerald-400" />
              <span>{formatINR(totalMfVal)}</span>
            </div>
            <div className="text-[11px] text-emerald-400/90 font-medium">
              Incl. ${Math.round(totalUsdVal).toLocaleString('en-US')} USD overseas assets
            </div>
          </div>

          <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800/80 space-y-1">
            <span className="text-xs text-slate-400 font-medium">Active Monthly SIPs</span>
            <div className="text-lg font-bold text-rose-400 flex items-center gap-2">
              <Clock className="w-4 h-4 text-rose-400" />
              <span>-{formatINR(totalSipCommitment)}/mo</span>
            </div>
            <div className="text-[11px] text-slate-500">
              Automated systematic debits
            </div>
          </div>

          <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800/80 space-y-1">
            <span className="text-xs text-slate-400 font-medium">AI Due Diligence</span>
            <div className="text-lg font-bold text-cyan-300 flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-cyan-400" />
              <span>{Object.keys(fundAnalysisResults).length} Analyzed</span>
            </div>
            <div className="text-[11px] text-cyan-500/80 font-medium">
              Click any holding to evaluate
            </div>
          </div>
        </div>

        {/* 3. Filter Toolbar */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-2">
          {/* Category Filter Pills across 11 categories */}
          <div className="flex items-center gap-1.5 flex-wrap">
            {categoryTabs.map((cat) => {
              const isSelected = fundCategoryFilter === cat.id;
              return (
                <button
                  key={cat.id}
                  onClick={() => setFundCategoryFilter(cat.id)}
                  className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition cursor-pointer flex items-center gap-1.5 ${
                    isSelected
                      ? 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/50 shadow-xs font-bold'
                      : 'bg-slate-800/40 text-slate-400 border border-slate-700/50 hover:bg-slate-800/80 hover:text-slate-200'
                  }`}
                >
                  <span>{cat.icon}</span>
                  <span>{cat.label}</span>
                  <span
                    className={`px-1.5 py-0.2 rounded-full text-[10px] font-mono ${
                      isSelected
                        ? 'bg-cyan-500/25 text-cyan-400 font-bold'
                        : 'bg-slate-800/80 text-slate-400'
                    }`}
                  >
                    {cat.count}
                  </span>
                </button>
              );
            })}
          </div>

          {/* Search Box */}
          <div className="relative w-full sm:w-64">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Filter by name, symbol, ISIN..."
              value={fundSearchTerm}
              onChange={(e) => setFundSearchTerm(e.target.value)}
              className="w-full pl-9 pr-3 py-1.5 rounded-xl bg-slate-950/80 border border-slate-700/60 text-xs text-slate-200 placeholder-slate-400 focus:outline-none focus:border-cyan-500/50 shadow-xs"
            />
          </div>
        </div>
      </div>

      {/* 4. Funds Interactive Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {filteredFunds.map((fund, idx) => {
          const fundKey = fund.isin || fund.symbol || fund.scheme_name || `fund-${idx}`;
          const isAnalyzing = analyzingFund === fundKey;
          const analysisResult = fundAnalysisResults[fundKey];
          const verdictBadge = analysisResult ? getVerdictBadge(analysisResult.verdict) : null;

          return (
            <div
              key={`fund-card-${fund.category_type || 'CAT'}-${fundKey}-${idx}`}
              className="p-5 rounded-2xl bg-slate-900/80 border border-slate-800/80 hover:border-slate-700 transition flex flex-col justify-between gap-4 shadow-sm"
            >
              <div className="space-y-3">
                {/* Header Strip */}
                <div className="flex items-start justify-between gap-3">
                  <div className="flex-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      {fund.symbol && (
                        <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-cyan-500/15 text-cyan-400 border border-cyan-500/30 shadow-xs">
                          {fund.symbol}
                        </span>
                      )}
                      <h3 className="text-sm font-bold text-slate-100 leading-snug">
                        {fund.clean_name || fund.scheme_name}
                      </h3>
                      {fund.is_stock && (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-blue-500/15 text-blue-300 border border-blue-500/30">
                          📈 Direct Stock
                        </span>
                      )}
                      {fund.is_reit && (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-500/15 text-amber-300 border border-amber-500/30">
                          🏢 REIT
                        </span>
                      )}
                      {fund.is_invit && (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-yellow-500/15 text-yellow-300 border border-yellow-500/30">
                          ⚡ InvIT
                        </span>
                      )}
                      {fund.is_foreign_etf && (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-teal-500/15 text-teal-300 border border-teal-500/30">
                          🌐 Foreign ETF (NSE)
                        </span>
                      )}
                      {fund.is_indian_etf && (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                          📊 Indian ETF
                        </span>
                      )}
                      {fund.is_commodity_etf && (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-400/15 text-amber-300 border border-amber-400/30">
                          🪙 Commodity ETF (Gold/Silver)
                        </span>
                      )}
                      {fund.is_international_mf && (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-purple-500/15 text-purple-300 border border-purple-500/30">
                          🌍 International FoF
                        </span>
                      )}
                      {fund.is_indian_mf && (
                        <span className="px-2 py-0.5 rounded text-[10px] font-medium bg-slate-800 text-slate-300 border border-slate-700/60">
                          🇮🇳 Indian Mutual Fund
                        </span>
                      )}
                      {fund.is_leveraged_3x && (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-500/15 text-amber-400 border border-amber-500/30 flex items-center gap-1">
                          ⚡ 3X Leveraged ETF
                        </span>
                      )}
                      {fund.is_ucits && (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-cyan-500/15 text-cyan-300 border border-cyan-500/30 flex items-center gap-1">
                          🌍 UCITS (LSE/IFSC)
                        </span>
                      )}
                      {fund.is_us_etf && !fund.is_leveraged_3x && !fund.is_ucits && (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-indigo-500/15 text-indigo-300 border border-indigo-500/30 flex items-center gap-1">
                          🇺🇸 US Equity ETF
                        </span>
                      )}
                      {fund.is_nps && (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-600/15 text-amber-300 border border-amber-500/30 flex items-center gap-1">
                          🏛️ NPS Tier-I Pension
                        </span>
                      )}
                      {fund.is_sgb && (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-yellow-500/15 text-yellow-300 border border-yellow-500/30 flex items-center gap-1">
                          👑 Sovereign Gold Bond
                        </span>
                      )}
                      {fund.is_retirement_debt && (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-blue-600/15 text-blue-300 border border-blue-500/30 flex items-center gap-1">
                          🛡️ Guaranteed Retirement Debt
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
                    <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold border shrink-0 flex items-center gap-1 ${verdictBadge.color}`}>
                      <span className={`w-1.5 h-1.5 rounded-full ${verdictBadge.dot}`} />
                      {verdictBadge.label}
                    </span>
                  )}
                </div>

                {/* Financial Metrics Strip */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 py-2.5 px-3 rounded-xl bg-slate-950/70 border border-slate-800/60 text-xs">
                  <div>
                    <div className="text-[10px] text-slate-400">Current Valuation</div>
                    <div className="font-bold text-slate-100 mt-0.5">
                      {formatINR(fund.current_value_inr)}
                    </div>
                    {fund.current_value_usd ? (
                      <div className="text-[10px] text-cyan-400/90 font-mono">
                        ${fund.current_value_usd.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} USD
                      </div>
                    ) : (
                      <div className="text-xs text-slate-500 mt-0.5">
                        Cost: {formatINR(fund.invested_value_inr)}
                      </div>
                    )}
                  </div>
                  <div>
                    <div className="text-[10px] text-slate-400">P&L Return</div>
                    <div className={`font-bold mt-0.5 ${fund.pnl_percentage >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {fund.pnl_percentage >= 0 ? '+' : ''}{fund.pnl_percentage}%
                    </div>
                    {fund.invested_value_usd ? (
                      <div className="text-xs text-slate-400 font-mono mt-0.5">
                        Cost: ${fund.invested_value_usd.toLocaleString('en-US', { minimumFractionDigits: 0, maximumFractionDigits: 0 })}
                      </div>
                    ) : (
                      <div className="text-xs text-slate-500 mt-0.5">
                        Absolute return
                      </div>
                    )}
                  </div>
                  <div>
                    <div className="text-[10px] text-slate-400">Holding XIRR</div>
                    <div className={`font-bold font-mono mt-0.5 ${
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
                      {fund.xirr_percentage != null ? 'Compounded p.a.' : 'Standard return'}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] text-slate-400">Portfolio Weight</div>
                    <div className="font-bold text-slate-200 mt-0.5">
                      {fund.portfolio_weight_pct || 0}%
                    </div>
                    <div className="text-[10px] text-slate-400 truncate flex items-center gap-1.5 flex-wrap">
                      {fund.expense_ratio && fund.expense_ratio !== '—' && (
                        <span className="px-1.5 py-0.2 rounded bg-cyan-950/70 text-cyan-300 font-mono font-bold border border-cyan-800/50">
                          TER: {fund.expense_ratio}
                        </span>
                      )}
                      {fund.quantity ? <span>Qty: {fund.quantity.toLocaleString('en-IN')}</span> : null}
                    </div>
                  </div>
                </div>

                {/* Active Running SIP Pill */}
                {fund.sip && (
                  <div className="flex items-center justify-between px-3 py-1.5 rounded-xl bg-rose-500/10 border border-rose-500/20 text-xs">
                    <div className="flex items-center gap-1.5">
                      <Clock className="w-3.5 h-3.5 text-rose-400 shrink-0" />
                      <span className="text-slate-300 font-medium">Running Active SIP:</span>
                      <span className="font-bold text-rose-400">
                        -{formatINR(fund.sip.monthly_amount)}/mo
                      </span>
                    </div>
                    <span className="text-[11px] text-slate-400">
                      {fund.sip.installments_count} monthly debits
                    </span>
                  </div>
                )}

                {/* Underlying peek & overlap radar */}
                <div className="space-y-1.5 text-xs">
                  {fund.top_holdings && fund.top_holdings.length > 0 && (
                    <div className="text-[11px] text-slate-400 line-clamp-1">
                      <span className="text-slate-400 font-medium">Underlying Peek: </span>
                      <span className="text-slate-300">{fund.top_holdings.map((h) => h.company_name).join(', ')}</span>
                    </div>
                  )}
                  {fund.highest_overlap && fund.highest_overlap.overlap_pct >= 25 && (
                    <div className="text-[11px] text-amber-400 flex items-center gap-1">
                      <ShieldAlert className="w-3.5 h-3.5 shrink-0" />
                      <span>{fund.highest_overlap.overlap_pct}% overlap with {fund.highest_overlap.with_fund?.slice(0, 30)}...</span>
                    </div>
                  )}
                </div>
              </div>

              {/* Action Button */}
              <div className="pt-3 border-t border-slate-800/60 flex items-center justify-between">
                <div className="flex items-center gap-1.5">
                  <span className="text-[10px] text-slate-400 font-mono">
                    {fund.sources && fund.sources.length > 0 ? fund.sources.join(' · ') : (fund.isin || 'CAMS / KFintech')}
                  </span>
                </div>
                <button
                  onClick={() => analyzeFund(fund)}
                  disabled={isAnalyzing}
                  className={`px-3.5 py-1.5 rounded-xl text-xs font-bold transition cursor-pointer flex items-center gap-1.5 ${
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
                      Google Gemini is analyzing underlying ETF/master fund holdings, evaluating portfolio overlap risk, and generating an institutional Buy / Hold / Sell advisory.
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
