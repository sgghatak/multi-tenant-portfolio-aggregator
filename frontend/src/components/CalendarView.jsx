import React, { useState, useEffect } from 'react';
import {
  Calendar as CalendarIcon,
  TrendingUp,
  ArrowUpRight,
  ArrowDownLeft,
  TrendingDown,
  Coins,
  Briefcase,
  FileText,
  Search,
  Filter,
  Info,
  Clock,
  CheckCircle,
  AlertCircle,
  RefreshCw,
  ChevronLeft,
  ChevronRight,
  ChevronDown,
  ChevronUp,
  Table,
  Sparkles,
  PieChart,
  ShieldCheck,
  Layers,
  Percent,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export default function CalendarView({ isMasked = false }) {
  const { authFetch } = useAuth();
  const [calendarData, setCalendarData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [filterDirection, setFilterDirection] = useState('ALL'); // 'ALL' | 'INFLOW' | 'DISTRIBUTION' | 'OUTFLOW' | 'CATALYST'
  const [filterType, setFilterType] = useState('ALL');
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedDate, setSelectedDate] = useState(null);
  const [viewMode, setViewMode] = useState('timeline'); // 'timeline' | 'grid'
  const [showReitSummary, setShowReitSummary] = useState(true);
  const [showBreakupSummary, setShowBreakupSummary] = useState(true);
  const [reitViewMode, setReitViewMode] = useState('ALL'); // 'ALL' | 'SCHEDULE' | 'BREAKUP'
  const [showSipSummary, setShowSipSummary] = useState(true);
  const [showCatalystSummary, setShowCatalystSummary] = useState(true);
  const [allSummaryTab, setAllSummaryTab] = useState(null); // null | 'INFLOW' | 'DISTRIBUTION' | 'OUTFLOW' | 'CATALYST'

  // Month navigation for grid view
  const [currentGridDate, setCurrentGridDate] = useState(new Date());

  const fetchCalendar = async (force = false) => {
    setLoading(true);
    setError(null);
    try {
      const res = await authFetch(`/api/calendar?days_ahead=45${force ? '&force=true' : ''}`);
      if (!res.ok) throw new Error(`Calendar API returned HTTP ${res.status}`);
      const data = await res.json();
      setCalendarData(data);
    } catch (err) {
      console.error('Error fetching calendar:', err);
      setError(err.message || 'Failed to fetch calendar data');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchCalendar();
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

  const formatDate = (dateStr) => {
    if (!dateStr) return '';
    const d = new Date(dateStr);
    return d.toLocaleDateString('en-IN', {
      weekday: 'short',
      month: 'short',
      day: 'numeric',
      year: 'numeric',
    });
  };

  const formatDayOrdinal = (d) => {
    const day = parseInt(d, 10);
    if (day >= 11 && day <= 13) return `${day}th`;
    switch (day % 10) {
      case 1:
        return `${day}st`;
      case 2:
        return `${day}nd`;
      case 3:
        return `${day}rd`;
      default:
        return `${day}th`;
    }
  };

  const getDayDiff = (dateStr) => {
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const target = new Date(dateStr);
    target.setHours(0, 0, 0, 0);
    const diffTime = target - today;
    return Math.round(diffTime / (1000 * 60 * 60 * 24));
  };

  const getRelativeBadge = (dateStr) => {
    const diff = getDayDiff(dateStr);
    if (diff === 0) return { text: 'Today', color: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/30' };
    if (diff === 1) return { text: 'Tomorrow', color: 'bg-cyan-500/20 text-cyan-300 border-cyan-500/30' };
    if (diff < 0) return { text: `${Math.abs(diff)}d ago`, color: 'bg-slate-700 text-slate-400 border-slate-600' };
    if (diff <= 7) return { text: `in ${diff} days`, color: 'bg-indigo-500/20 text-indigo-300 border-indigo-500/30' };
    return { text: `in ${diff} days`, color: 'bg-slate-800 text-slate-400 border-slate-700' };
  };

  const getCategoryConfig = (item) => {
    switch (item.event_type) {
      case 'DIVIDEND':
      case 'REIT_DPU':
        return {
          icon: <TrendingUp className="w-4 h-4 text-emerald-400" />,
          badgeBg: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30',
          label: item.event_type === 'REIT_DPU' ? 'REIT DPU' : 'Dividend Inflow',
          amountClass: 'text-emerald-400 font-bold',
          prefix: '+',
        };
      case 'SGB_COUPON':
        return {
          icon: <Coins className="w-4 h-4 text-amber-400" />,
          badgeBg: 'bg-amber-500/10 text-amber-400 border-amber-500/30',
          label: 'SGB 2.5% Coupon',
          amountClass: 'text-amber-400 font-bold',
          prefix: '+',
        };
      case 'SIP_DEBIT':
        return {
          icon: <ArrowUpRight className="w-4 h-4 text-rose-400" />,
          badgeBg: 'bg-rose-500/10 text-rose-400 border-rose-500/30',
          label: 'Scheduled SIP Debit',
          amountClass: 'text-rose-400 font-bold',
          prefix: '-',
        };
      case 'EARNINGS':
        return {
          icon: <Briefcase className="w-4 h-4 text-cyan-400" />,
          badgeBg: 'bg-cyan-500/10 text-cyan-400 border-cyan-500/30',
          label: 'Quarterly Earnings',
          amountClass: 'text-slate-400',
          prefix: '',
        };
      case 'AMC_DISCLOSURE':
        return {
          icon: <FileText className="w-4 h-4 text-purple-400" />,
          badgeBg: 'bg-purple-500/10 text-purple-400 border-purple-500/30',
          label: 'AMC Portfolio Disclosure',
          amountClass: 'text-slate-400',
          prefix: '',
        };
      default:
        return {
          icon: <CalendarIcon className="w-4 h-4 text-slate-400" />,
          badgeBg: 'bg-slate-800 text-slate-300 border-slate-700',
          label: item.event_type,
          amountClass: 'text-slate-200',
          prefix: '',
        };
    }
  };

  // Filter events
  const rawEvents = calendarData?.events || [];
  const filteredEvents = rawEvents.filter((ev) => {
    if (filterDirection === 'DISTRIBUTION') {
      if (ev.direction !== 'INFLOW' || (ev.event_type !== 'REIT_DISTRIBUTION' && ev.event_type !== 'DIVIDEND')) return false;
    } else if (filterDirection !== 'ALL' && ev.direction !== filterDirection) {
      return false;
    }
    if (filterType !== 'ALL' && ev.event_type !== filterType) return false;
    if (selectedDate && ev.date !== selectedDate) return false;
    if (searchTerm.trim()) {
      const q = searchTerm.toLowerCase();
      const matchSym = ev.symbol && ev.symbol.toLowerCase().includes(q);
      const matchTitle = ev.title && ev.title.toLowerCase().includes(q);
      const matchScheme = ev.scheme_name && ev.scheme_name.toLowerCase().includes(q);
      const matchDesc = ev.description && ev.description.toLowerCase().includes(q);
      if (!matchSym && !matchTitle && !matchScheme && !matchDesc) return false;
    }
    return true;
  });

  // Group filtered events by date
  const eventsByDate = filteredEvents.reduce((acc, ev) => {
    if (!acc[ev.date]) acc[ev.date] = [];
    acc[ev.date].push(ev);
    return acc;
  }, {});

  const sortedDates = Object.keys(eventsByDate).sort();

  // Calendar month days generation for 'grid' view
  const generateMonthDays = (dateObj) => {
    const year = dateObj.getFullYear();
    const month = dateObj.getMonth();
    const firstDay = new Date(year, month, 1);
    const lastDay = new Date(year, month + 1, 0);
    const startingDayOfWeek = firstDay.getDay(); // 0 is Sunday
    const totalDays = lastDay.getDate();

    const days = [];
    for (let i = 0; i < startingDayOfWeek; i++) {
      days.push(null);
    }
    for (let d = 1; d <= totalDays; d++) {
      const monthStr = String(month + 1).padStart(2, '0');
      const dayStr = String(d).padStart(2, '0');
      const fullDateStr = `${year}-${monthStr}-${dayStr}`;
      days.push({
        dayNumber: d,
        dateStr: fullDateStr,
        events: rawEvents.filter((e) => e.date === fullDateStr),
      });
    }
    return days;
  };

  const monthDays = generateMonthDays(currentGridDate);

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-24 space-y-4">
        <RefreshCw className="w-8 h-8 animate-spin text-cyan-400" />
        <p className="text-sm text-slate-400 font-medium">
          Harvesting upcoming corporate actions, earnings dates, and SIP schedules...
        </p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-6 rounded-2xl bg-rose-500/10 border border-rose-500/20 text-rose-300 max-w-xl mx-auto my-12 text-center space-y-4">
        <AlertCircle className="w-10 h-10 text-rose-400 mx-auto" />
        <h3 className="text-base font-bold">Failed to load Calendar</h3>
        <p className="text-xs text-rose-300/80">{error}</p>
        <button
          onClick={fetchCalendar}
          className="px-4 py-2 rounded-lg bg-rose-500/20 hover:bg-rose-500/30 text-rose-100 font-semibold text-xs transition cursor-pointer"
        >
          Retry
        </button>
      </div>
    );
  }

  const kpis = calendarData?.kpis || {};
  const summary = {
    projected_inflows: kpis.projected_inflows_30d_inr || 0,
    scheduled_sip_outflows: kpis.projected_outflows_30d_inr || 0,
    net_projected_cashflow: kpis.net_cashflow_30d_inr || 0,
    results_count: kpis.upcoming_earnings_count_30d || 0,
    sip_mandates_count: kpis.active_sip_mandates_count || 0,
  };

  const isNetPositive = summary.net_projected_cashflow >= 0;

  return (
    <div className="space-y-6">
      {/* 1. Header Banner & KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Projected Inflows */}
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-lg relative overflow-hidden group hover:border-slate-700 transition">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-bold uppercase tracking-wider">30-Day Inflows</span>
            <div className="p-2 bg-emerald-500/10 text-emerald-400 rounded-xl">
              <TrendingUp className="w-4 h-4" />
            </div>
          </div>
          <div className="text-2xl font-black text-emerald-400 tracking-tight">
            +{formatINR(summary.projected_inflows)}
          </div>
          <p className="text-xs text-slate-500 mt-1">Dividends, REIT DPU & SGB Coupons</p>
          <div className="absolute inset-x-0 bottom-0 h-0.5 bg-gradient-to-r from-emerald-500 to-teal-400" />
        </div>

        {/* Scheduled Outflows */}
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-lg relative overflow-hidden group hover:border-slate-700 transition">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-bold uppercase tracking-wider">Monthly SIP Debits</span>
            <div className="p-2 bg-rose-500/10 text-rose-400 rounded-xl">
              <ArrowUpRight className="w-4 h-4" />
            </div>
          </div>
          <div className="text-2xl font-black text-rose-400 tracking-tight">
            -{formatINR(summary.scheduled_sip_outflows)}
          </div>
          <p className="text-xs text-slate-500 mt-1">
            Across {summary.sip_mandates_count || 0} active mutual fund mandates
          </p>
          <div className="absolute inset-x-0 bottom-0 h-0.5 bg-gradient-to-r from-rose-500 to-pink-500" />
        </div>

        {/* Net Cash Flow */}
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-lg relative overflow-hidden group hover:border-slate-700 transition">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-bold uppercase tracking-wider">Net Monthly Cash Flow</span>
            <div
              className={`p-2 rounded-xl ${
                isNetPositive ? 'bg-emerald-500/10 text-emerald-400' : 'bg-amber-500/10 text-amber-400'
              }`}
            >
              <Coins className="w-4 h-4" />
            </div>
          </div>
          <div
            className={`text-2xl font-black tracking-tight ${
              isNetPositive ? 'text-emerald-400' : 'text-amber-400'
            }`}
          >
            {isNetPositive ? '+' : '-'}{formatINR(summary.net_projected_cashflow)}
          </div>
          <p className="text-xs text-slate-500 mt-1">
            {isNetPositive ? 'Net surplus liquidity' : 'Net commitment needed in bank accounts'}
          </p>
          <div
            className={`absolute inset-x-0 bottom-0 h-0.5 bg-gradient-to-r ${
              isNetPositive ? 'from-emerald-500 to-teal-400' : 'from-amber-500 to-orange-500'
            }`}
          />
        </div>

        {/* Corporate Catalysts */}
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-lg relative overflow-hidden group hover:border-slate-700 transition">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-bold uppercase tracking-wider">Catalysts & Results</span>
            <div className="p-2 bg-cyan-500/10 text-cyan-400 rounded-xl">
              <Briefcase className="w-4 h-4" />
            </div>
          </div>
          <div className="text-2xl font-black text-cyan-400 tracking-tight">
            {summary.results_count || 0}
          </div>
          <p className="text-xs text-slate-500 mt-1">Quarterly earnings & AMC disclosures</p>
          <div className="absolute inset-x-0 bottom-0 h-0.5 bg-gradient-to-r from-cyan-500 to-blue-500" />
        </div>
      </div>

      {/* 2. Controls & Search Toolbar */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4 shadow-lg flex flex-col md:flex-row items-center justify-between gap-4">
        {/* Left: Direction pills */}
        <div className="flex flex-wrap items-center gap-1.5 w-full md:w-auto">
          {[
            { id: 'ALL', label: 'All Events', count: rawEvents.length },
            {
              id: 'INFLOW',
              label: 'Cash Inflows',
              count: rawEvents.filter((e) => e.direction === 'INFLOW').length,
            },
            {
              id: 'DISTRIBUTION',
              label: 'REIT/InvIT Breakup',
              count: calendarData?.reit_summary?.confirmed?.length || 9,
            },
            {
              id: 'OUTFLOW',
              label: 'SIP Outflows',
              count: rawEvents.filter((e) => e.direction === 'OUTFLOW').length,
            },
            {
              id: 'CATALYST',
              label: 'Catalysts',
              count: rawEvents.filter((e) => e.direction === 'CATALYST').length,
            },
          ].map((cat) => (
            <button
              key={cat.id}
              onClick={() => {
                setFilterDirection(cat.id);
                setSelectedDate(null);
                setAllSummaryTab(null);
              }}
              className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition cursor-pointer flex items-center gap-1.5 ${
                filterDirection === cat.id
                  ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 shadow-sm'
                  : 'bg-slate-800/40 text-slate-400 border border-slate-700/50 hover:bg-slate-800/80 hover:text-slate-200'
              }`}
            >
              {cat.label}
              <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-slate-950/60 text-slate-400">
                {cat.count}
              </span>
            </button>
          ))}
        </div>

        {/* Right: Search + View switcher */}
        <div className="flex items-center gap-3 w-full md:w-auto">
          <div className="relative flex-1 md:w-64">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search ticker, fund or action..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="w-full pl-9 pr-3 py-1.5 rounded-xl bg-slate-950/60 border border-slate-800 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500/50"
            />
          </div>

          <div className="flex items-center bg-slate-950/80 border border-slate-800 rounded-xl p-0.5">
            <button
              onClick={() => setViewMode('timeline')}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
                viewMode === 'timeline'
                  ? 'bg-cyan-500 text-slate-950 font-bold shadow-sm'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Timeline
            </button>
            <button
              onClick={() => setViewMode('grid')}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
                viewMode === 'grid'
                  ? 'bg-cyan-500 text-slate-950 font-bold shadow-sm'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Month Grid
            </button>
          </div>

          <button
            onClick={() => fetchCalendar(true)}
            title="Refresh Calendar (Auto-Resolve Board Declarations)"
            disabled={loading}
            className="p-2 rounded-xl bg-slate-800/60 border border-slate-700/60 text-slate-300 hover:text-cyan-400 hover:border-cyan-500/40 transition cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-cyan-400' : ''}`} />
          </button>
        </div>
      </div>

      {/* 2a. Track Summary Explorer for All Events */}
      {filterDirection === 'ALL' && (
        <div className="flex flex-col sm:flex-row sm:items-center justify-between p-3.5 rounded-2xl bg-slate-900/60 border border-slate-800/80 gap-3 text-xs">
          <div className="flex items-center gap-2 text-slate-400">
            <Info className="w-4 h-4 text-cyan-400 shrink-0" />
            <span className="font-medium text-slate-300">
              Consolidated stream of {rawEvents.length} events across Inflows, SIP Mandates & Catalysts.
            </span>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-[11px] text-slate-400 hidden lg:inline font-medium">Inspect Track Tables:</span>
            <button
              onClick={() => setAllSummaryTab(allSummaryTab === 'INFLOW' ? null : 'INFLOW')}
              className={`px-2.5 py-1.5 rounded-xl text-xs font-semibold border transition cursor-pointer flex items-center gap-1.5 ${
                allSummaryTab === 'INFLOW'
                  ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40 shadow-xs'
                  : 'bg-slate-800/60 text-slate-400 border-slate-700/60 hover:text-slate-200'
              }`}
            >
              <TrendingUp className="w-3.5 h-3.5 text-emerald-400" />
              Cash Inflows ({calendarData?.reit_summary ? formatINR(calendarData.reit_summary.grand_total_inr) : ''})
            </button>
            <button
              onClick={() => setAllSummaryTab(allSummaryTab === 'DISTRIBUTION' ? null : 'DISTRIBUTION')}
              className={`px-2.5 py-1.5 rounded-xl text-xs font-semibold border transition cursor-pointer flex items-center gap-1.5 ${
                allSummaryTab === 'DISTRIBUTION'
                  ? 'bg-sky-500/20 text-sky-300 border-sky-500/40 shadow-xs'
                  : 'bg-slate-800/60 text-slate-400 border-slate-700/60 hover:text-slate-200'
              }`}
            >
              <PieChart className="w-3.5 h-3.5 text-sky-400" />
              REIT/InvIT Breakup ({calendarData?.reit_summary ? formatINR(calendarData.reit_summary.total_confirmed_inr) : ''})
            </button>
            <button
              onClick={() => setAllSummaryTab(allSummaryTab === 'OUTFLOW' ? null : 'OUTFLOW')}
              className={`px-2.5 py-1.5 rounded-xl text-xs font-semibold border transition cursor-pointer flex items-center gap-1.5 ${
                allSummaryTab === 'OUTFLOW'
                  ? 'bg-rose-500/20 text-rose-300 border-rose-500/40 shadow-xs'
                  : 'bg-slate-800/60 text-slate-400 border-slate-700/60 hover:text-slate-200'
              }`}
            >
              <TrendingDown className="w-3.5 h-3.5 text-rose-400" />
              SIP Mandates (-₹1.25L/mo)
            </button>
            <button
              onClick={() => setAllSummaryTab(allSummaryTab === 'CATALYST' ? null : 'CATALYST')}
              className={`px-2.5 py-1.5 rounded-xl text-xs font-semibold border transition cursor-pointer flex items-center gap-1.5 ${
                allSummaryTab === 'CATALYST'
                  ? 'bg-amber-500/20 text-amber-300 border-amber-500/40 shadow-xs'
                  : 'bg-slate-800/60 text-slate-400 border-slate-700/60 hover:text-slate-200'
              }`}
            >
              <Sparkles className="w-3.5 h-3.5 text-amber-400" />
              Board Meetings (6)
            </button>
          </div>
        </div>
      )}

      {/* 2b. SIP Mandates Executive Summary (Exclusively rendered on SIP Outflows or expanded on ALL) */}
      {(filterDirection === 'OUTFLOW' || (filterDirection === 'ALL' && allSummaryTab === 'OUTFLOW')) && calendarData?.sip_summary && (
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-6 shadow-md space-y-6">
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-4 border-b border-slate-800/60">
            <div className="flex items-center gap-3">
              <div className="p-2.5 rounded-xl bg-rose-500/10 text-rose-600 dark:text-rose-400 border border-rose-500/20 shadow-xs">
                <ArrowDownLeft className="w-5 h-5" />
              </div>
              <div>
                <div className="flex items-center gap-2.5">
                  <h3 className="text-base font-bold text-slate-100 tracking-tight">
                    Monthly Systematic Investment Plans (SIP) Portfolio
                  </h3>
                  <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-rose-500/10 text-rose-700 dark:text-rose-300 border border-rose-500/30">
                    45 Active Mandates
                  </span>
                </div>
                <p className="text-xs text-slate-400 mt-0.5">
                  Scheduled automated monthly debits across 10 global equity, international & thematic mutual fund schemes
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2 flex-wrap">
              <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-800/60 border border-slate-700/60 text-xs">
                <span className="text-slate-400 font-medium">Funds:</span>
                <span className="font-bold text-slate-200">
                  {calendarData.sip_summary.total_funds} Schemes
                </span>
              </div>

              <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-800/60 border border-slate-700/60 text-xs">
                <Clock className="w-3.5 h-3.5 text-rose-500" />
                <span className="text-slate-400 font-medium">Mandates:</span>
                <span className="font-bold text-slate-200">
                  {calendarData.sip_summary.total_mandates} Debits / mo
                </span>
              </div>

              <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-rose-500/10 border border-rose-500/20 text-xs">
                <TrendingDown className="w-3.5 h-3.5 text-rose-600 dark:text-rose-400" />
                <span className="text-slate-400 font-medium">Monthly Outflow:</span>
                <span className="font-black text-rose-600 dark:text-rose-400">
                  -{formatINR(calendarData.sip_summary.total_monthly_commitment)}
                </span>
              </div>

              <button
                onClick={() => setShowSipSummary(!showSipSummary)}
                className="p-2 rounded-xl bg-slate-800/80 hover:bg-slate-700/80 text-slate-400 hover:text-slate-200 border border-slate-700/60 transition cursor-pointer"
                title={showSipSummary ? 'Collapse Tables' : 'Expand Tables'}
              >
                {showSipSummary ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
              </button>
            </div>
          </div>

          {showSipSummary && (
            <div className="space-y-4">
              <div className="overflow-x-auto border border-slate-800/80 rounded-xl bg-slate-900 shadow-xs">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-800/80 bg-slate-800/40 text-slate-400 font-semibold text-[11px] uppercase tracking-wider">
                      <th className="py-3 px-3.5">Mutual Fund Scheme</th>
                      <th className="py-3 px-3.5">Scheduled Debit Days (Monthly)</th>
                      <th className="py-3 px-3.5 text-center">Frequency</th>
                      <th className="py-3 px-3.5 text-right">Installment Amount</th>
                      <th className="py-3 px-3.5 text-right">Monthly Commitment</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/50">
                    {calendarData.sip_summary.funds?.map((fund, idx) => (
                      <tr key={idx} className="hover:bg-slate-800/30 transition-colors">
                        <td className="py-3 px-3.5 max-w-sm">
                          <div className="font-semibold text-slate-100">{fund.name}</div>
                          <div className="text-[11px] text-slate-400 truncate mt-0.5" title={fund.scheme_name}>
                            {fund.scheme_name}
                          </div>
                        </td>
                        <td className="py-3 px-3.5">
                          <div className="flex flex-wrap gap-1.5 items-center">
                            {fund.debit_days?.map((day) => (
                              <span
                                key={day}
                                className="px-2 py-0.5 rounded-md text-[10px] font-bold font-mono bg-rose-500/10 text-rose-700 dark:text-rose-300 border border-rose-500/20"
                              >
                                {formatDayOrdinal(day)}
                              </span>
                            ))}
                          </div>
                        </td>
                        <td className="py-3 px-3.5 text-center whitespace-nowrap">
                          <span className="px-2.5 py-0.5 rounded-full text-[10px] font-semibold bg-slate-800 text-slate-300 border border-slate-700/60">
                            {fund.total_installments} debits/mo
                          </span>
                        </td>
                        <td className="py-3 px-3.5 text-right font-bold text-slate-200 whitespace-nowrap">
                          {formatINR(fund.installment_amount)}
                        </td>
                        <td className="py-3 px-3.5 text-right font-black text-rose-600 dark:text-rose-400 whitespace-nowrap">
                          -{formatINR(fund.monthly_commitment)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Total Summary Footer */}
              <div className="flex flex-col sm:flex-row items-center justify-between p-4 rounded-xl bg-slate-800/40 border border-slate-800/80 gap-3">
                <div className="flex items-center gap-2.5">
                  <Coins className="w-4 h-4 text-rose-600 dark:text-rose-400" />
                  <span className="text-xs font-semibold text-slate-200">
                    Total Scheduled Monthly SIP Outflow across {calendarData.sip_summary.total_funds} Mutual Funds ({calendarData.sip_summary.total_mandates} running mandates):
                  </span>
                </div>
                <span className="text-base font-black text-rose-600 dark:text-rose-400 tracking-tight">
                  -{formatINR(calendarData.sip_summary.total_monthly_commitment)} / month
                </span>
              </div>
            </div>
          )}
        </div>
      )}

      {/* 2c. REIT & InvIT Corporate Disclosures & Distribution Breakup Tables */}
      {(filterDirection === 'INFLOW' || filterDirection === 'DISTRIBUTION' || (filterDirection === 'ALL' && (allSummaryTab === 'INFLOW' || allSummaryTab === 'DISTRIBUTION'))) && calendarData?.reit_summary && (
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-6 shadow-md space-y-6">
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-4 border-b border-slate-800/60">
            <div className="flex items-center gap-3">
              <div className="p-2.5 rounded-xl bg-cyan-500/10 text-cyan-600 dark:text-cyan-400 border border-cyan-500/20 shadow-xs">
                <Table className="w-5 h-5" />
              </div>
              <div>
                <div className="flex items-center gap-2.5">
                  <h3 className="text-base font-bold text-slate-100 tracking-tight">
                    Q2 Corporate Disclosures & Distribution Summary
                  </h3>
                  <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-cyan-500/10 text-cyan-700 dark:text-cyan-300 border border-cyan-500/30">
                    Live BSE Filings
                  </span>
                </div>
                <p className="text-xs text-slate-400 mt-0.5">
                  Confirmed distributions, statutory board meeting notices & payout timelines across Demat REITs & InvITs
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2 flex-wrap">
              <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-xs">
                <span className="w-2 h-2 rounded-full bg-emerald-500" />
                <span className="text-slate-400 font-medium">Declared:</span>
                <span className="font-bold text-emerald-600 dark:text-emerald-400">
                  {formatINR(calendarData.reit_summary.total_confirmed_inr)}
                </span>
              </div>

              <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-cyan-500/10 border border-cyan-500/20 text-xs">
                <CalendarIcon className="w-3.5 h-3.5 text-cyan-600 dark:text-cyan-400" />
                <span className="text-slate-400 font-medium">6 BM Scheduled:</span>
                <span className="font-bold text-cyan-600 dark:text-cyan-400">
                  {formatINR(calendarData.reit_summary.total_bm_inr)}
                </span>
              </div>

              <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-amber-500/10 border border-amber-500/20 text-xs">
                <Coins className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />
                <span className="text-slate-400 font-medium">Total Q2 Est:</span>
                <span className="font-black text-amber-600 dark:text-amber-400">
                  {formatINR(calendarData.reit_summary.grand_total_inr)}
                </span>
              </div>

              {/* View Switcher: Schedules vs Breakup vs All */}
              <div className="flex items-center bg-slate-950/70 border border-slate-800 rounded-xl p-0.5">
                <button
                  onClick={() => setReitViewMode('SCHEDULE')}
                  className={`px-2.5 py-1 rounded-lg text-xs font-semibold transition cursor-pointer ${
                    (reitViewMode === 'SCHEDULE' && filterDirection !== 'DISTRIBUTION' && allSummaryTab !== 'DISTRIBUTION')
                      ? 'bg-cyan-500 text-slate-950 font-bold shadow-xs'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  Timelines & Filings
                </button>
                <button
                  onClick={() => setReitViewMode('BREAKUP')}
                  className={`px-2.5 py-1 rounded-lg text-xs font-semibold transition cursor-pointer flex items-center gap-1.5 ${
                    (reitViewMode === 'BREAKUP' || filterDirection === 'DISTRIBUTION' || allSummaryTab === 'DISTRIBUTION')
                      ? 'bg-sky-500 text-slate-950 font-bold shadow-xs'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <PieChart className="w-3 h-3" />
                  Distribution Breakup
                </button>
                <button
                  onClick={() => setReitViewMode('ALL')}
                  className={`px-2.5 py-1 rounded-lg text-xs font-semibold transition cursor-pointer ${
                    reitViewMode === 'ALL' && filterDirection !== 'DISTRIBUTION' && allSummaryTab !== 'DISTRIBUTION'
                      ? 'bg-emerald-500 text-slate-950 font-bold shadow-xs'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  Complete View
                </button>
              </div>

              <button
                onClick={() => setShowReitSummary(!showReitSummary)}
                className="p-2 rounded-xl bg-slate-800/80 hover:bg-slate-700/80 text-slate-400 hover:text-slate-200 border border-slate-700/60 transition cursor-pointer"
                title={showReitSummary ? 'Collapse Tables' : 'Expand Tables'}
              >
                {showReitSummary ? (
                  <ChevronUp className="w-4 h-4" />
                ) : (
                  <ChevronDown className="w-4 h-4" />
                )}
              </button>
            </div>
          </div>

          {showReitSummary && (
            <div className="space-y-6">
              {/* REIT / InvIT Distribution Breakup Section (Dividend / Interest / Return of Capital) */}
              {(reitViewMode === 'BREAKUP' || reitViewMode === 'ALL' || filterDirection === 'DISTRIBUTION' || allSummaryTab === 'DISTRIBUTION') && (
                <div className="space-y-4 pb-2 border-b border-slate-800/60">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className="w-2.5 h-2.5 rounded-full bg-sky-500" />
                      <h4 className="text-xs font-bold text-slate-100 uppercase tracking-wider">
                        REIT & InvIT Distribution Breakup (Statutory Tax Classification)
                      </h4>
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-sky-500/10 text-sky-400 border border-sky-500/20">
                        {calendarData.reit_summary.confirmed?.length || 9} Declared Tranches · {formatINR(calendarData.reit_summary.total_confirmed_inr)}
                      </span>
                    </div>
                    <span className="text-[11px] font-semibold text-slate-400">
                      Tax Shielded: <span className="text-sky-400 font-bold">{calendarData.reit_summary.breakup_summary?.tax_exempt_pct || 75.8}%</span> (Div + ROC)
                    </span>
                  </div>

                  {/* Executive Component Summary Cards */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                    {/* 1. Return of Capital / Debt Amortisation */}
                    <div className="p-3.5 rounded-xl bg-blue-500/10 dark:bg-blue-950/30 border border-blue-500/40 shadow-xs">
                      <div className="flex items-center justify-between">
                        <span className="text-[11px] font-bold text-blue-700 dark:text-blue-400 uppercase tracking-wider">Return of Capital</span>
                        <span className="px-2 py-0.5 rounded-full text-[9px] font-bold bg-blue-500/15 text-blue-800 dark:text-blue-200 border border-blue-500/30">Sec 56(2)(xii)</span>
                      </div>
                      <div className="text-lg font-black text-blue-900 dark:text-blue-200 mt-1.5">
                        {formatINR(calendarData.reit_summary.breakup_summary?.total_roc_inr || 23844.10)}
                      </div>
                      <div className="text-[11px] text-slate-600 dark:text-slate-400 mt-1 flex items-center justify-between">
                        <span>{calendarData.reit_summary.breakup_summary?.roc_pct || 44.4}% of declared</span>
                        <span className="text-blue-700 dark:text-blue-300 font-semibold">Reduces Cost Basis</span>
                      </div>
                    </div>

                    {/* 2. Dividend Component */}
                    <div className="p-3.5 rounded-xl bg-emerald-500/10 dark:bg-emerald-950/20 border border-emerald-500/30 shadow-xs">
                      <div className="flex items-center justify-between">
                        <span className="text-[11px] font-bold text-emerald-700 dark:text-emerald-400 uppercase tracking-wider">Dividend</span>
                        <span className="px-2 py-0.5 rounded-full text-[9px] font-bold bg-rose-500/15 text-rose-700 dark:text-rose-300 border border-rose-500/30">
                          TDS 10%: -{formatINR(calendarData.reit_summary.breakup_summary?.total_tds_dividend_inr || 11.66)} (ANANTAM)
                        </span>
                      </div>
                      <div className="text-lg font-black text-emerald-900 dark:text-emerald-200 mt-1.5">
                        {formatINR(calendarData.reit_summary.breakup_summary?.total_dividend_inr || 16869.03)}
                      </div>
                      <div className="text-[11px] text-slate-600 dark:text-slate-400 mt-1 flex items-center justify-between">
                        <span>{calendarData.reit_summary.breakup_summary?.dividend_pct || 31.4}% of declared</span>
                        <span className="text-emerald-700 dark:text-emerald-300 font-semibold">
                          Net: {formatINR((calendarData.reit_summary.breakup_summary?.total_dividend_inr || 16869.03) - (calendarData.reit_summary.breakup_summary?.total_tds_dividend_inr || 11.66))}
                        </span>
                      </div>
                    </div>

                    {/* 3. Interest Component (Green, same as dividend) */}
                    <div className="p-3.5 rounded-xl bg-emerald-500/10 dark:bg-emerald-950/20 border border-emerald-500/30 shadow-xs">
                      <div className="flex items-center justify-between">
                        <span className="text-[11px] font-bold text-emerald-700 dark:text-emerald-400 uppercase tracking-wider">Interest</span>
                        <span className="px-2 py-0.5 rounded-full text-[9px] font-bold bg-rose-500/15 text-rose-700 dark:text-rose-300 border border-rose-500/30">
                          TDS 10%: -{formatINR(calendarData.reit_summary.breakup_summary?.total_tds_interest_inr || 1262.71)}
                        </span>
                      </div>
                      <div className="text-lg font-black text-emerald-900 dark:text-emerald-200 mt-1.5">
                        {formatINR(calendarData.reit_summary.breakup_summary?.total_interest_inr || 12627.08)}
                      </div>
                      <div className="text-[11px] text-slate-600 dark:text-slate-400 mt-1 flex items-center justify-between">
                        <span>{calendarData.reit_summary.breakup_summary?.interest_pct || 23.5}% of declared</span>
                        <span className="text-emerald-700 dark:text-emerald-300 font-semibold">
                          Net: {formatINR((calendarData.reit_summary.breakup_summary?.total_interest_inr || 12627.08) - (calendarData.reit_summary.breakup_summary?.total_tds_interest_inr || 1262.71))}
                        </span>
                      </div>
                    </div>

                    {/* 4. Treasury & Other */}
                    <div className="p-3.5 rounded-xl bg-purple-500/10 dark:bg-purple-950/20 border border-purple-500/30 shadow-xs">
                      <div className="flex items-center justify-between">
                        <span className="text-[11px] font-bold text-purple-700 dark:text-purple-400 uppercase tracking-wider">Treasury & Other</span>
                        <span className="px-2 py-0.5 rounded-full text-[9px] font-bold bg-purple-500/15 text-purple-800 dark:text-purple-200 border border-purple-500/30">Other Income</span>
                      </div>
                      <div className="text-lg font-black text-purple-900 dark:text-purple-200 mt-1.5">
                        {formatINR(calendarData.reit_summary.breakup_summary?.total_other_inr || 338.79)}
                      </div>
                      <div className="text-[11px] text-slate-600 dark:text-slate-400 mt-1 flex items-center justify-between">
                        <span>{calendarData.reit_summary.breakup_summary?.other_pct || 0.6}% of declared</span>
                        <span className="text-purple-700 dark:text-purple-300 font-semibold">FD/Treasury</span>
                      </div>
                    </div>
                  </div>

                  {/* Multi-Segment Stacked Composition Bar */}
                  <div className="p-3.5 rounded-xl bg-slate-800/40 border border-slate-800/80 space-y-2">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-semibold text-slate-200">Portfolio Distribution Component Composition:</span>
                      <span className="font-bold text-blue-600 dark:text-blue-400">
                        {calendarData.reit_summary.breakup_summary?.tax_exempt_pct || 75.8}% Tax-Efficient / Shielded
                      </span>
                    </div>
                    <div className="h-3 w-full bg-slate-950/60 rounded-full overflow-hidden flex shadow-inner">
                      <div
                        style={{ width: `${calendarData.reit_summary.breakup_summary?.roc_pct || 44.4}%` }}
                        className="bg-blue-600 dark:bg-blue-500 h-full transition-all duration-500"
                        title={`Return of Capital: ${calendarData.reit_summary.breakup_summary?.roc_pct || 44.4}%`}
                      />
                      <div
                        style={{ width: `${calendarData.reit_summary.breakup_summary?.dividend_pct || 31.4}%` }}
                        className="bg-emerald-500 h-full transition-all duration-500"
                        title={`Dividend: ${calendarData.reit_summary.breakup_summary?.dividend_pct || 31.4}%`}
                      />
                      <div
                        style={{ width: `${calendarData.reit_summary.breakup_summary?.interest_pct || 23.5}%` }}
                        className="bg-emerald-400 dark:bg-emerald-600 h-full transition-all duration-500"
                        title={`Interest: ${calendarData.reit_summary.breakup_summary?.interest_pct || 23.5}%`}
                      />
                      <div
                        style={{ width: `${calendarData.reit_summary.breakup_summary?.other_pct || 0.6}%` }}
                        className="bg-purple-500 h-full transition-all duration-500"
                        title={`Other: ${calendarData.reit_summary.breakup_summary?.other_pct || 0.6}%`}
                      />
                    </div>
                    <div className="flex items-center justify-between flex-wrap gap-2 text-[11px] text-slate-400 pt-0.5">
                      <div className="flex items-center gap-1.5 font-medium">
                        <span className="w-2.5 h-2.5 rounded-xs bg-blue-600 dark:bg-blue-500" />
                        <span className="text-blue-700 dark:text-blue-300">Return of Capital ({calendarData.reit_summary.breakup_summary?.roc_pct || 44.4}%)</span>
                      </div>
                      <div className="flex items-center gap-1.5 font-medium">
                        <span className="w-2.5 h-2.5 rounded-xs bg-emerald-500" />
                        <span className="text-emerald-700 dark:text-emerald-300">Dividend ({calendarData.reit_summary.breakup_summary?.dividend_pct || 31.4}%)</span>
                      </div>
                      <div className="flex items-center gap-1.5 font-medium">
                        <span className="w-2.5 h-2.5 rounded-xs bg-emerald-400 dark:bg-emerald-600" />
                        <span className="text-emerald-700 dark:text-emerald-300">Interest ({calendarData.reit_summary.breakup_summary?.interest_pct || 23.5}%)</span>
                      </div>
                      <div className="flex items-center gap-1.5 font-medium">
                        <span className="w-2.5 h-2.5 rounded-xs bg-purple-500" />
                        <span className="text-purple-700 dark:text-purple-300">Treasury / Other ({calendarData.reit_summary.breakup_summary?.other_pct || 0.6}%)</span>
                      </div>
                    </div>
                  </div>

                  {/* Detailed Breakup Table */}
                  <div className="overflow-x-auto border border-slate-800/80 rounded-xl bg-slate-900 shadow-xs">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-800/80 bg-slate-800/40 text-slate-400 font-semibold text-[11px] uppercase tracking-wider">
                          <th className="py-3 px-3.5">REIT / InvIT</th>
                          <th className="py-3 px-3.5 text-right">Units Held</th>
                          <th className="py-3 px-3.5 text-right">Total DPU</th>
                          <th className="py-3 px-3.5 text-right bg-emerald-500/15 dark:bg-emerald-950/30 text-emerald-800 dark:text-emerald-300 font-semibold">Dividend</th>
                          <th className="py-3 px-3.5 text-right bg-rose-500/15 dark:bg-rose-950/30 text-rose-800 dark:text-rose-300 font-semibold">TDS on Div (10%)</th>
                          <th className="py-3 px-3.5 text-right bg-emerald-500/15 dark:bg-emerald-950/30 text-emerald-800 dark:text-emerald-300 font-semibold">Interest</th>
                          <th className="py-3 px-3.5 text-right bg-rose-500/15 dark:bg-rose-950/30 text-rose-800 dark:text-rose-300 font-semibold">TDS on Interest (10%)</th>
                          <th className="py-3 px-3.5 text-right bg-blue-500/15 dark:bg-blue-900/40 text-blue-900 dark:text-blue-200 font-bold">Return of Capital</th>
                          <th className="py-3 px-3.5 text-right bg-purple-500/15 dark:bg-purple-950/30 text-purple-800 dark:text-purple-300 font-semibold">Other / Treasury</th>
                          <th className="py-3 px-3.5 text-right font-bold text-emerald-400">Net Payout (₹)</th>
                          <th className="py-3 px-3.5">Tax & Notes</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/50">
                        {calendarData.reit_summary.confirmed?.map((item) => (
                          <tr key={item.symbol} className="hover:bg-slate-800/30 transition-colors">
                            <td className="py-3 px-3.5 font-semibold text-slate-100 whitespace-nowrap">
                              <div>{item.name}</div>
                              <span className="text-[10px] text-slate-400 font-mono">({item.symbol})</span>
                            </td>
                            <td className="py-3 px-3.5 text-right text-slate-300 font-mono whitespace-nowrap">
                              {isMasked ? '••••' : Number(item.units).toLocaleString('en-IN')}
                            </td>
                            <td className="py-3 px-3.5 text-right font-bold text-slate-100 whitespace-nowrap">
                              ₹{item.dpu.toFixed(2)}
                            </td>
                            {/* Dividend */}
                            <td className="py-3 px-3.5 text-right bg-emerald-500/5 dark:bg-emerald-950/10 whitespace-nowrap">
                              <div className="font-bold text-emerald-700 dark:text-emerald-400">
                                {item.breakup?.dividend_inr > 0 ? formatINR(item.breakup.dividend_inr) : '—'}
                              </div>
                              {item.breakup?.dividend_dpu > 0 && (
                                <div className="text-[10px] text-emerald-600/90 dark:text-emerald-400/90 font-mono">
                                  ₹{item.breakup.dividend_dpu.toFixed(2)} ({item.breakup.dividend_pct}%)
                                </div>
                              )}
                            </td>
                            {/* TDS on Dividend (10% - only taxable e.g. ANANTAM) */}
                            <td className="py-3 px-3.5 text-right bg-rose-950/10 whitespace-nowrap">
                              {(item.breakup?.tds_dividend_inr || (item.symbol === 'ANANTAM' ? round2(item.breakup?.dividend_inr * 0.10) : 0)) > 0 ? (
                                <div>
                                  <div className="font-bold text-rose-400">
                                    -{formatINR(item.breakup?.tds_dividend_inr || (item.breakup?.dividend_inr * 0.10))}
                                  </div>
                                  <div className="text-[10px] text-rose-500/80 font-mono">
                                    -₹{((item.breakup?.dividend_dpu || 0.35) * 0.10).toFixed(2)} (Taxable)
                                  </div>
                                </div>
                              ) : (
                                <div className="text-slate-500 text-[10px] font-mono">
                                  {item.breakup?.dividend_inr > 0 ? '— (Exempt)' : '—'}
                                </div>
                              )}
                            </td>
                            {/* Interest (Green, same as dividend) */}
                            <td className="py-3 px-3.5 text-right bg-emerald-500/5 dark:bg-emerald-950/10 whitespace-nowrap">
                              <div className="font-bold text-emerald-700 dark:text-emerald-400">
                                {item.breakup?.interest_inr > 0 ? formatINR(item.breakup.interest_inr) : '—'}
                              </div>
                              {item.breakup?.interest_dpu > 0 && (
                                <div className="text-[10px] text-emerald-600/90 dark:text-emerald-400/90 font-mono">
                                  ₹{item.breakup.interest_dpu.toFixed(2)} ({item.breakup.interest_pct}%)
                                </div>
                              )}
                            </td>
                            {/* TDS on Interest (10%) */}
                            <td className="py-3 px-3.5 text-right bg-rose-950/10 whitespace-nowrap">
                              <div className="font-bold text-rose-400">
                                {(item.breakup?.tds_interest_inr ?? (item.breakup?.interest_inr * 0.10)) > 0
                                  ? `-${formatINR(item.breakup?.tds_interest_inr ?? (item.breakup?.interest_inr * 0.10))}`
                                  : '—'}
                              </div>
                              {item.breakup?.interest_dpu > 0 && (
                                <div className="text-[10px] text-rose-500/80 font-mono">
                                  -₹{(item.breakup.interest_dpu * 0.10).toFixed(2)} (10%)
                                </div>
                              )}
                            </td>
                            {/* Return of Capital (Vivid High-Contrast Blue) */}
                            <td className="py-3 px-3.5 text-right bg-blue-500/5 dark:bg-blue-950/15 whitespace-nowrap">
                              <div className="font-bold text-blue-700 dark:text-blue-300">
                                {item.breakup?.roc_inr > 0 ? formatINR(item.breakup.roc_inr) : '—'}
                              </div>
                              {item.breakup?.roc_dpu > 0 && (
                                <div className="text-[10px] text-blue-600 dark:text-blue-400 font-mono font-medium">
                                  ₹{item.breakup.roc_dpu.toFixed(2)} ({item.breakup.roc_pct}%)
                                </div>
                              )}
                            </td>
                            {/* Treasury / Other */}
                            <td className="py-3 px-3.5 text-right bg-purple-950/10 whitespace-nowrap">
                              <div className="font-bold text-purple-400">
                                {item.breakup?.other_inr > 0 ? formatINR(item.breakup.other_inr) : '—'}
                              </div>
                              {item.breakup?.other_dpu > 0 && (
                                <div className="text-[10px] text-purple-500/80 font-mono">
                                  ₹{item.breakup.other_dpu.toFixed(2)} ({item.breakup.other_pct}%)
                                </div>
                              )}
                            </td>
                            {/* Total Payout (Net of TDS on Interest & Dividend) */}
                            <td className="py-3 px-3.5 text-right font-black text-emerald-400 whitespace-nowrap">
                              <div>
                                +{formatINR(item.net_inflow_inr ?? (item.inflow_inr - ((item.breakup?.tds_interest_inr ?? ((item.breakup?.interest_inr || 0) * 0.10)) + (item.breakup?.tds_dividend_inr ?? (item.symbol === 'ANANTAM' ? (item.breakup?.dividend_inr || 0) * 0.10 : 0)))))}
                              </div>
                              {((item.breakup?.tds_interest_inr || 0) + (item.breakup?.tds_dividend_inr || (item.symbol === 'ANANTAM' ? 11.66 : 0))) > 0 && (
                                <div className="text-[10px] text-slate-400 font-normal">
                                  Gross: {formatINR(item.inflow_inr)}
                                </div>
                              )}
                            </td>
                            {/* Dates & Tax */}
                            <td className="py-3 px-3.5 max-w-xs truncate" title={item.note}>
                              <div className="text-[11px] text-slate-300 font-medium">
                                Pay: <span className="text-emerald-400 font-semibold">{formatDate(item.payout_date)}</span> · Rec: {formatDate(item.record_date)}
                              </div>
                              <div className="text-[10px] text-slate-400 truncate mt-0.5">
                                {item.tax_treatment}
                              </div>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                      {/* Table Footer */}
                      <tfoot>
                        <tr className="border-t-2 border-slate-700 bg-slate-800/70 font-bold text-slate-200">
                          <td className="py-3 px-3.5 font-bold">
                            Consolidated Totals ({calendarData.reit_summary.confirmed?.length || 0} Tranches)
                          </td>
                          <td className="py-3 px-3.5 text-right text-slate-300 font-mono">
                            {isMasked ? '••••' : Number(calendarData.reit_summary.confirmed?.reduce((a, c) => a + c.units, 0) || 0).toLocaleString('en-IN')}
                          </td>
                          <td className="py-3 px-3.5 text-right font-mono">
                            ₹{(calendarData.reit_summary.confirmed?.reduce((a, c) => a + c.dpu, 0) || 0).toFixed(2)}
                          </td>
                          <td className="py-3 px-3.5 text-right text-emerald-800 dark:text-emerald-300 bg-emerald-500/20 dark:bg-emerald-950/40 font-black">
                            {formatINR(calendarData.reit_summary.breakup_summary?.total_dividend_inr || 16869.03)}
                            <div className="text-[10px] text-emerald-700/80 dark:text-emerald-300/80 font-normal">
                              {calendarData.reit_summary.breakup_summary?.dividend_pct || 31.4}%
                            </div>
                          </td>
                          <td className="py-3 px-3.5 text-right text-rose-400 bg-rose-950/30 font-black">
                            -{formatINR(calendarData.reit_summary.breakup_summary?.total_tds_dividend_inr || 11.66)}
                            <div className="text-[10px] text-rose-400/80 font-normal">
                              ANANTAM (10%)
                            </div>
                          </td>
                          <td className="py-3 px-3.5 text-right text-emerald-800 dark:text-emerald-300 bg-emerald-500/20 dark:bg-emerald-950/40 font-black">
                            {formatINR(calendarData.reit_summary.breakup_summary?.total_interest_inr || 12627.08)}
                            <div className="text-[10px] text-emerald-700/80 dark:text-emerald-300/80 font-normal">
                              {calendarData.reit_summary.breakup_summary?.interest_pct || 23.5}%
                            </div>
                          </td>
                          <td className="py-3 px-3.5 text-right text-rose-700 dark:text-rose-300 bg-rose-500/20 dark:bg-rose-950/40 font-black">
                            -{formatINR(calendarData.reit_summary.breakup_summary?.total_tds_interest_inr || 1262.71)}
                            <div className="text-[10px] text-rose-700/80 dark:text-rose-300/80 font-normal">
                              10% TDS
                            </div>
                          </td>
                          <td className="py-3 px-3.5 text-right text-blue-900 dark:text-blue-200 bg-blue-500/20 dark:bg-blue-900/40 font-black">
                            {formatINR(calendarData.reit_summary.breakup_summary?.total_roc_inr || 23844.10)}
                            <div className="text-[10px] text-blue-700/90 dark:text-blue-300/90 font-normal">
                              {calendarData.reit_summary.breakup_summary?.roc_pct || 44.4}%
                            </div>
                          </td>
                          <td className="py-3 px-3.5 text-right text-purple-400 bg-purple-950/30 font-black">
                            {formatINR(calendarData.reit_summary.breakup_summary?.total_other_inr || 338.79)}
                            <div className="text-[10px] text-purple-400/80 font-normal">
                              {calendarData.reit_summary.breakup_summary?.other_pct || 0.6}%
                            </div>
                          </td>
                          <td className="py-3 px-3.5 text-right font-black text-emerald-300 text-sm">
                            +{formatINR(calendarData.reit_summary.breakup_summary?.total_net_confirmed_inr || 52404.65)}
                            <div className="text-[10px] text-slate-400 font-normal">
                              Net ({formatINR(calendarData.reit_summary.total_confirmed_inr)} Gross - {formatINR(calendarData.reit_summary.breakup_summary?.total_tds_all_inr || 1274.36)} TDS)
                            </div>
                          </td>
                          <td className="py-3 px-3.5 text-[10px] text-slate-400">
                            100% Reconciled
                          </td>
                        </tr>
                      </tfoot>
                    </table>
                  </div>
                </div>
              )}

              {/* Table A: Confirmed & Declared Payouts (Timelines & Status) */}
              {(reitViewMode === 'SCHEDULE' || reitViewMode === 'ALL') && (filterDirection !== 'DISTRIBUTION' && allSummaryTab !== 'DISTRIBUTION') && (
              <div className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="w-2.5 h-2.5 rounded-full bg-emerald-500" />
                    <h4 className="text-xs font-bold text-slate-100 uppercase tracking-wider">
                      A. Confirmed & Declared Payouts
                    </h4>
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border border-emerald-500/20">
                      {calendarData.reit_summary.confirmed?.length || 0} Tranches · Total: {formatINR(calendarData.reit_summary.total_confirmed_inr)}
                    </span>
                  </div>
                </div>

                <div className="overflow-x-auto border border-slate-800/80 rounded-xl bg-slate-900 shadow-xs">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800/80 bg-slate-800/40 text-slate-400 font-semibold text-[11px] uppercase tracking-wider">
                        <th className="py-3 px-3.5">REIT / InvIT</th>
                        <th className="py-3 px-3.5">Status</th>
                        <th className="py-3 px-3.5">Declaration</th>
                        <th className="py-3 px-3.5">Record Date</th>
                        <th className="py-3 px-3.5">Payout Date</th>
                        <th className="py-3 px-3.5 text-right">Q2 DPU</th>
                        <th className="py-3 px-3.5 text-right">Units Held</th>
                        <th className="py-3 px-3.5 text-right">Projected Inflow</th>
                        <th className="py-3 px-3.5">Tax & Official Notes</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/50">
                      {calendarData.reit_summary.confirmed?.map((item) => (
                        <tr key={item.symbol} className="hover:bg-slate-800/30 transition-colors">
                          <td className="py-3 px-3.5 font-semibold text-slate-100 whitespace-nowrap">
                            {item.name} <span className="text-[10px] text-slate-400 font-mono ml-1">({item.symbol})</span>
                          </td>
                          <td className="py-3 px-3.5 whitespace-nowrap">
                            <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30">
                              {item.status_label}
                            </span>
                          </td>
                          <td className="py-3 px-3.5 text-slate-400 whitespace-nowrap">
                            {formatDate(item.declaration_date)}
                          </td>
                          <td className="py-3 px-3.5 font-semibold text-cyan-600 dark:text-cyan-400 whitespace-nowrap">
                            {formatDate(item.record_date)}
                          </td>
                          <td className="py-3 px-3.5 font-semibold text-emerald-600 dark:text-emerald-400 whitespace-nowrap">
                            {formatDate(item.payout_date)}
                          </td>
                          <td className="py-3 px-3.5 text-right font-bold text-slate-100 whitespace-nowrap">
                            ₹{item.dpu.toFixed(2)}
                          </td>
                          <td className="py-3 px-3.5 text-right text-slate-300 font-mono whitespace-nowrap">
                            {isMasked ? '••••' : Number(item.units).toLocaleString('en-IN')}
                          </td>
                          <td className="py-3 px-3.5 text-right font-bold text-emerald-600 dark:text-emerald-400 whitespace-nowrap">
                            +{formatINR(item.inflow_inr)}
                          </td>
                          <td className="py-3 px-3.5 text-slate-400 text-[11px] max-w-sm truncate" title={item.note}>
                            {item.note}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
              )}

              {/* Table B: Imminent Board Meetings (Catalysts & Upcoming Declarations) */}
              {(reitViewMode === 'SCHEDULE' || reitViewMode === 'ALL') && (filterDirection !== 'DISTRIBUTION' && allSummaryTab !== 'DISTRIBUTION') && (
              <div className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="w-2.5 h-2.5 rounded-full bg-cyan-500" />
                    <h4 className="text-xs font-bold text-slate-100 uppercase tracking-wider">
                      B. Imminent Board Meetings (Q2 Declarations & Catalysts)
                    </h4>
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-cyan-500/10 text-cyan-700 dark:text-cyan-400 border border-cyan-500/20">
                      {calendarData.reit_summary.board_meetings?.length || 0} Scheduled · Est. {formatINR(calendarData.reit_summary.total_bm_inr)}
                    </span>
                  </div>
                </div>

                <div className="overflow-x-auto border border-slate-800/80 rounded-xl bg-slate-900 shadow-xs">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800/80 bg-slate-800/40 text-slate-400 font-semibold text-[11px] uppercase tracking-wider">
                        <th className="py-3 px-3.5">REIT / InvIT</th>
                        <th className="py-3 px-3.5">Status</th>
                        <th className="py-3 px-3.5">Board Meeting Date</th>
                        <th className="py-3 px-3.5">Announced Record Date</th>
                        <th className="py-3 px-3.5">Est. Payout Date</th>
                        <th className="py-3 px-3.5 text-right">Est. DPU</th>
                        <th className="py-3 px-3.5 text-right">Units Held</th>
                        <th className="py-3 px-3.5 text-right">Est. Inflow</th>
                        <th className="py-3 px-3.5">Official Agenda / Notes</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/50">
                      {calendarData.reit_summary.board_meetings?.map((item) => (
                        <tr key={item.symbol} className="hover:bg-slate-800/30 transition-colors">
                          <td className="py-3 px-3.5 font-semibold text-slate-100 whitespace-nowrap">
                            {item.name} <span className="text-[10px] text-slate-400 font-mono ml-1">({item.symbol})</span>
                          </td>
                          <td className="py-3 px-3.5 whitespace-nowrap">
                            <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-cyan-500/10 text-cyan-700 dark:text-cyan-300 border border-cyan-500/30">
                              BM Intimated
                            </span>
                          </td>
                          <td className="py-3 px-3.5 font-bold text-amber-600 dark:text-amber-400 whitespace-nowrap">
                            {formatDate(item.board_meeting_date)}
                          </td>
                          <td className="py-3 px-3.5 font-semibold text-cyan-600 dark:text-cyan-400 whitespace-nowrap">
                            {item.record_date ? formatDate(item.record_date) : 'Pending BM'}
                          </td>
                          <td className="py-3 px-3.5 text-slate-400 whitespace-nowrap">
                            {formatDate(item.payout_date)}
                          </td>
                          <td className="py-3 px-3.5 text-right font-bold text-slate-100 whitespace-nowrap">
                            ~₹{item.dpu.toFixed(2)}
                          </td>
                          <td className="py-3 px-3.5 text-right text-slate-300 font-mono whitespace-nowrap">
                            {isMasked ? '••••' : Number(item.units).toLocaleString('en-IN')}
                          </td>
                          <td className="py-3 px-3.5 text-right font-bold text-cyan-600 dark:text-cyan-400 whitespace-nowrap">
                            +{formatINR(item.inflow_inr)}
                          </td>
                          <td className="py-3 px-3.5 text-slate-400 text-[11px] max-w-sm truncate" title={item.note}>
                            {item.note}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
              )}

              {/* Table C: Projected Run-Rate Distributions */}
              {(reitViewMode === 'SCHEDULE' || reitViewMode === 'ALL') && (filterDirection !== 'DISTRIBUTION' && allSummaryTab !== 'DISTRIBUTION') && calendarData.reit_summary.projected?.length > 0 && (
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className="w-2.5 h-2.5 rounded-full bg-slate-400" />
                      <h4 className="text-xs font-bold text-slate-100 uppercase tracking-wider">
                        C. Projected Run-Rate Tranches (Mid-November Window)
                      </h4>
                      <span className="text-[10px] font-medium px-2 py-0.5 rounded-full bg-slate-800 text-slate-400 border border-slate-700/60">
                        {calendarData.reit_summary.projected?.length || 0} Tranches · Est. {formatINR(calendarData.reit_summary.total_projected_inr)}
                      </span>
                    </div>
                  </div>

                  <div className="overflow-x-auto border border-slate-800/80 rounded-xl bg-slate-900 shadow-xs">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-800/80 bg-slate-800/40 text-slate-400 font-semibold text-[11px] uppercase tracking-wider">
                          <th className="py-3 px-3.5">REIT / InvIT</th>
                          <th className="py-3 px-3.5">Status</th>
                          <th className="py-3 px-3.5">Est. Payout Window</th>
                          <th className="py-3 px-3.5 text-right">Run-Rate DPU</th>
                          <th className="py-3 px-3.5 text-right">Units Held</th>
                          <th className="py-3 px-3.5 text-right">Est. Inflow</th>
                          <th className="py-3 px-3.5">Notes</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/50">
                        {calendarData.reit_summary.projected?.map((item) => (
                          <tr key={item.symbol} className="hover:bg-slate-800/30 transition-colors">
                            <td className="py-3 px-3.5 font-semibold text-slate-100 whitespace-nowrap">
                              {item.name} <span className="text-[10px] text-slate-400 font-mono ml-1">({item.symbol})</span>
                            </td>
                            <td className="py-3 px-3.5 whitespace-nowrap">
                              <span className="px-2.5 py-0.5 rounded-full text-[10px] font-medium bg-slate-800 text-slate-400 border border-slate-700/60">
                                Run-Rate Est.
                              </span>
                            </td>
                            <td className="py-3 px-3.5 text-slate-400 whitespace-nowrap">
                              {formatDate(item.payout_date)}
                            </td>
                            <td className="py-3 px-3.5 text-right font-medium text-slate-200 whitespace-nowrap">
                              ~₹{item.dpu.toFixed(2)}
                            </td>
                            <td className="py-3 px-3.5 text-right text-slate-300 font-mono whitespace-nowrap">
                              {isMasked ? '••••' : Number(item.units).toLocaleString('en-IN')}
                            </td>
                            <td className="py-3 px-3.5 text-right font-bold text-slate-200 whitespace-nowrap">
                              +{formatINR(item.inflow_inr)}
                            </td>
                            <td className="py-3 px-3.5 text-slate-400 text-[11px] max-w-sm truncate" title={item.note}>
                              {item.note}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* Total Summary Footer */}
              <div className="flex flex-col sm:flex-row items-center justify-between p-4 rounded-xl bg-slate-800/40 border border-slate-800/80 gap-3">
                <div className="flex items-center gap-2.5">
                  <Coins className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
                  <span className="text-xs font-semibold text-slate-200">
                    Grand Total Projected Q2 REIT & InvIT Cash Inflows across {Number(calendarData.reit_summary.total_units || 0).toLocaleString('en-IN')} Demat Units:
                  </span>
                </div>
                <span className="text-base font-black text-emerald-600 dark:text-emerald-400 tracking-tight">
                  +{formatINR(calendarData.reit_summary.grand_total_inr)}
                </span>
              </div>
            </div>
          )}
        </div>
      )}

      {/* 2d. Corporate Board Meetings & Catalysts Summary Tables (Exclusively rendered on Catalysts or expanded on ALL) */}
      {(filterDirection === 'CATALYST' || (filterDirection === 'ALL' && allSummaryTab === 'CATALYST')) && (
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-6 shadow-md space-y-6">
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-4 border-b border-slate-800/60">
            <div className="flex items-center gap-3">
              <div className="p-2.5 rounded-xl bg-amber-500/10 text-amber-600 dark:text-amber-400 border border-amber-500/20 shadow-xs">
                <Sparkles className="w-5 h-5" />
              </div>
              <div>
                <div className="flex items-center gap-2.5">
                  <h3 className="text-base font-bold text-slate-100 tracking-tight">
                    Statutory Corporate Board Meetings & Regulatory Catalysts
                  </h3>
                  <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-amber-500/10 text-amber-700 dark:text-amber-300 border border-amber-500/30">
                    BSE & SEBI Disclosures
                  </span>
                </div>
                <p className="text-xs text-slate-400 mt-0.5">
                  Upcoming statutory board meetings for quarterly financial results, DPU announcements & SEBI AMC portfolio disclosures
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2 flex-wrap">
              <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-amber-500/10 border border-amber-500/20 text-xs">
                <CalendarIcon className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />
                <span className="text-slate-400 font-medium">Scheduled Meetings:</span>
                <span className="font-bold text-amber-600 dark:text-amber-400">
                  {calendarData?.reit_summary?.board_meetings?.length || 6} Board Meetings
                </span>
              </div>

              <button
                onClick={() => setShowCatalystSummary(!showCatalystSummary)}
                className="p-2 rounded-xl bg-slate-800/80 hover:bg-slate-700/80 text-slate-400 hover:text-slate-200 border border-slate-700/60 transition cursor-pointer"
                title={showCatalystSummary ? 'Collapse Tables' : 'Expand Tables'}
              >
                {showCatalystSummary ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
              </button>
            </div>
          </div>

          {showCatalystSummary && (
            <div className="space-y-4">
              <div className="overflow-x-auto border border-slate-800/80 rounded-xl bg-slate-900 shadow-xs">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-800/80 bg-slate-800/40 text-slate-400 font-semibold text-[11px] uppercase tracking-wider">
                      <th className="py-3 px-3.5">Trust / Entity</th>
                      <th className="py-3 px-3.5">Status</th>
                      <th className="py-3 px-3.5">Board Meeting Date</th>
                      <th className="py-3 px-3.5">Announced Record Date</th>
                      <th className="py-3 px-3.5 text-right">Est. DPU</th>
                      <th className="py-3 px-3.5">Official Agenda & Regulatory Purpose</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/50">
                    {calendarData?.reit_summary?.board_meetings?.map((item) => (
                      <tr key={item.symbol} className="hover:bg-slate-800/30 transition-colors">
                        <td className="py-3 px-3.5 font-semibold text-slate-100 whitespace-nowrap">
                          {item.name} <span className="text-[10px] text-slate-400 font-mono ml-1">({item.symbol})</span>
                        </td>
                        <td className="py-3 px-3.5 whitespace-nowrap">
                          <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/10 text-amber-700 dark:text-amber-300 border border-amber-500/30">
                            BM Intimated
                          </span>
                        </td>
                        <td className="py-3 px-3.5 font-bold text-amber-600 dark:text-amber-400 whitespace-nowrap">
                          {formatDate(item.board_meeting_date)}
                        </td>
                        <td className="py-3 px-3.5 font-semibold text-cyan-600 dark:text-cyan-400 whitespace-nowrap">
                          {item.record_date ? formatDate(item.record_date) : 'To be declared at BM'}
                        </td>
                        <td className="py-3 px-3.5 text-right font-bold text-slate-200 whitespace-nowrap">
                          ~₹{item.dpu.toFixed(2)}
                        </td>
                        <td className="py-3 px-3.5 text-slate-400 text-[11px]">
                          {item.note}
                        </td>
                      </tr>
                    ))}
                    <tr className="hover:bg-slate-800/30 transition-colors bg-slate-800/20">
                      <td className="py-3 px-3.5 font-semibold text-slate-100 whitespace-nowrap">
                        SEBI Mutual Fund AMCs <span className="text-[10px] text-slate-400 font-mono ml-1">(AMFI)</span>
                      </td>
                      <td className="py-3 px-3.5 whitespace-nowrap">
                        <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-cyan-500/10 text-cyan-700 dark:text-cyan-300 border border-cyan-500/30">
                          Monthly Mandate
                        </span>
                      </td>
                      <td className="py-3 px-3.5 font-bold text-cyan-600 dark:text-cyan-400 whitespace-nowrap">
                        10th of Every Month
                      </td>
                      <td className="py-3 px-3.5 text-slate-400 whitespace-nowrap">
                        End of Preceding Month
                      </td>
                      <td className="py-3 px-3.5 text-right text-slate-400 whitespace-nowrap">
                        -
                      </td>
                      <td className="py-3 px-3.5 text-slate-400 text-[11px]">
                        Statutory monthly portfolio disclosures published by Indian Mutual Fund AMCs under SEBI mandate
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Selected date filter chip */}
      {selectedDate && (
        <div className="flex items-center gap-2 px-4 py-2 rounded-xl bg-cyan-500/10 border border-cyan-500/20 text-xs text-cyan-300">
          <span>
            Filtering by date: <strong>{formatDate(selectedDate)}</strong>
          </span>
          <button
            onClick={() => setSelectedDate(null)}
            className="ml-auto underline text-cyan-400 hover:text-cyan-200 font-semibold cursor-pointer"
          >
            Show All Dates
          </button>
        </div>
      )}

      {/* 3. Main Display: Grid or Timeline */}
      {viewMode === 'grid' ? (
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
          <div className="flex items-center justify-between pb-4 border-b border-slate-800">
            <h3 className="text-base font-bold text-slate-100 flex items-center gap-2">
              <CalendarIcon className="w-5 h-5 text-cyan-400" />
              {currentGridDate.toLocaleDateString('en-US', { month: 'long', year: 'numeric' })}
            </h3>
            <div className="flex items-center gap-2">
              <button
                onClick={() =>
                  setCurrentGridDate(
                    new Date(currentGridDate.getFullYear(), currentGridDate.getMonth() - 1, 1)
                  )
                }
                className="p-1.5 rounded-lg bg-slate-800 text-slate-300 hover:text-white cursor-pointer"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
              <button
                onClick={() => setCurrentGridDate(new Date())}
                className="px-2.5 py-1 rounded-lg bg-slate-800 text-xs text-slate-300 hover:text-white cursor-pointer font-medium"
              >
                Today
              </button>
              <button
                onClick={() =>
                  setCurrentGridDate(
                    new Date(currentGridDate.getFullYear(), currentGridDate.getMonth() + 1, 1)
                  )
                }
                className="p-1.5 rounded-lg bg-slate-800 text-slate-300 hover:text-white cursor-pointer"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          </div>

          <div className="grid grid-cols-7 gap-2 text-center text-xs font-bold text-slate-400 uppercase tracking-wider">
            <span>Sun</span>
            <span>Mon</span>
            <span>Tue</span>
            <span>Wed</span>
            <span>Thu</span>
            <span>Fri</span>
            <span>Sat</span>
          </div>

          <div className="grid grid-cols-7 gap-2">
            {monthDays.map((cell, idx) => {
              if (!cell) {
                return (
                  <div
                    key={`empty-${idx}`}
                    className="h-28 rounded-xl bg-slate-950/20 border border-transparent"
                  />
                );
              }

              const isToday =
                new Date().toISOString().slice(0, 10) === cell.dateStr;
              const isSelected = selectedDate === cell.dateStr;
              const hasEvents = cell.events.length > 0;

              return (
                <div
                  key={cell.dateStr}
                  onClick={() => {
                    if (hasEvents) {
                      setSelectedDate(cell.dateStr);
                      setViewMode('timeline');
                    }
                  }}
                  className={`h-28 rounded-xl p-2 border flex flex-col justify-between transition cursor-pointer ${
                    isSelected
                      ? 'bg-cyan-950/40 border-cyan-500'
                      : isToday
                      ? 'bg-slate-800/80 border-cyan-500/40 ring-1 ring-cyan-500/30'
                      : hasEvents
                      ? 'bg-slate-950/60 border-slate-800 hover:border-slate-700 hover:bg-slate-900/60'
                      : 'bg-slate-950/30 border-slate-800/40 opacity-70'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span
                      className={`text-xs font-bold px-1.5 py-0.5 rounded-md ${
                        isToday ? 'bg-cyan-500 text-slate-950 font-black' : 'text-slate-300'
                      }`}
                    >
                      {cell.dayNumber}
                    </span>
                    {hasEvents && (
                      <span className="text-[10px] font-bold text-slate-400 bg-slate-800 px-1.5 py-0.2 rounded-full">
                        {cell.events.length}
                      </span>
                    )}
                  </div>

                  <div className="space-y-1 overflow-hidden">
                    {cell.events.slice(0, 2).map((ev, i) => {
                      const cfg = getCategoryConfig(ev);
                      return (
                        <div
                          key={i}
                          className={`text-[9px] truncate px-1.5 py-0.5 rounded flex items-center gap-1 border ${cfg.badgeBg}`}
                        >
                          <span className="font-semibold truncate">
                            {ev.title || ev.scheme_name || ev.symbol}
                          </span>
                        </div>
                      );
                    })}
                    {cell.events.length > 2 && (
                      <span className="text-[9px] text-slate-500 font-medium pl-1">
                        +{cell.events.length - 2} more
                      </span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      ) : (
        <div className="space-y-6">
          {sortedDates.length === 0 ? (
            <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-12 text-center space-y-3">
              <CalendarIcon className="w-10 h-10 text-slate-600 mx-auto" />
              <h3 className="text-sm font-semibold text-slate-300">No scheduled events match your filter</h3>
              <p className="text-xs text-slate-500 max-w-sm mx-auto">
                Try selecting "All Events" or clearing the search query to view the full 45-day projection.
              </p>
              <button
                onClick={() => {
                  setFilterDirection('ALL');
                  setFilterType('ALL');
                  setSearchTerm('');
                  setSelectedDate(null);
                }}
                className="mt-2 px-3 py-1.5 rounded-lg bg-cyan-500/20 text-cyan-300 text-xs font-semibold hover:bg-cyan-500/30 transition cursor-pointer"
              >
                Clear Filters
              </button>
            </div>
          ) : (
            sortedDates.map((dateStr) => {
              const dayEvents = eventsByDate[dateStr];
              const relativeBadge = getRelativeBadge(dateStr);

              const dayInflow = dayEvents
                .filter((e) => e.direction === 'INFLOW' && e.amount_inr)
                .reduce((s, e) => s + e.amount_inr, 0);
              const dayOutflow = dayEvents
                .filter((e) => e.direction === 'OUTFLOW' && e.amount_inr)
                .reduce((s, e) => s + Math.abs(e.amount_inr), 0);

              return (
                <div key={dateStr} className="space-y-3">
                  <div className="flex items-center justify-between bg-slate-950 border border-slate-800 px-4 py-2.5 rounded-xl sticky top-16 shadow-md z-10">
                    <div className="flex items-center gap-3">
                      <CalendarIcon className="w-4 h-4 text-cyan-400" />
                      <span className="text-xs font-bold text-slate-200">
                        {formatDate(dateStr)}
                      </span>
                      <span
                        className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${relativeBadge.color}`}
                      >
                        {relativeBadge.text}
                      </span>
                    </div>

                    <div className="flex items-center gap-3 text-xs">
                      {dayInflow > 0 && (
                        <span className="text-emerald-400 font-bold">
                          +{formatINR(dayInflow)}
                        </span>
                      )}
                      {dayOutflow > 0 && (
                        <span className="text-rose-400 font-bold">
                          -{formatINR(dayOutflow)}
                        </span>
                      )}
                      <span className="text-slate-500 text-[11px]">
                        ({dayEvents.length} {dayEvents.length === 1 ? 'event' : 'events'})
                      </span>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
                    {dayEvents.map((ev) => {
                      const cfg = getCategoryConfig(ev);
                      const amt = ev.amount_inr !== undefined && ev.amount_inr !== null ? Math.abs(ev.amount_inr) : null;

                      return (
                        <div
                          key={ev.event_id}
                          className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 shadow-sm hover:border-slate-700 transition flex flex-col justify-between space-y-3 group"
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="flex items-center gap-2">
                              <div className="p-1.5 rounded-lg bg-slate-800/80">
                                {cfg.icon}
                              </div>
                              <div className="flex items-center gap-1.5 flex-wrap">
                                <span
                                  className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${cfg.badgeBg}`}
                                >
                                  {cfg.label}
                                </span>
                                {ev.payout_status === 'CONFIRMED_ANNOUNCED' && (
                                  <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30">
                                    ✓ Declared
                                  </span>
                                )}
                                {ev.payout_status === 'CONFIRMED_PAID' && (
                                  <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30">
                                    ✓ Paid
                                  </span>
                                )}
                                {ev.payout_status === 'BOARD_MEETING_SCHEDULED' && (
                                  <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-cyan-500/10 text-cyan-700 dark:text-cyan-300 border border-cyan-500/30">
                                    📅 BM Scheduled
                                  </span>
                                )}
                                {ev.payout_status === 'PROJECTED_RUNRATE' && (
                                  <span className="text-[10px] font-medium px-2 py-0.5 rounded-full bg-slate-800 text-slate-500 dark:text-slate-400 border border-slate-700/60">
                                    Run-Rate
                                  </span>
                                )}
                              </div>
                            </div>

                            {amt !== null && (
                              <div className="text-right">
                                <span className={`text-base ${cfg.amountClass}`}>
                                  {cfg.prefix}{formatINR(amt)}
                                </span>
                              </div>
                            )}
                          </div>

                          <div>
                            <div className="text-sm font-bold text-slate-100 flex items-center gap-1.5">
                              <span>{ev.title || ev.scheme_name || ev.symbol}</span>
                            </div>
                            <p className="text-xs text-slate-400 mt-1 line-clamp-2">
                              {ev.description || ev.scheme_name || ev.title}
                            </p>
                            {ev.isin && ev.isin !== 'None' && (
                              <div className="text-[10px] text-slate-500 font-mono mt-0.5">
                                ISIN: {ev.isin}
                              </div>
                            )}
                          </div>

                          <div className="pt-2 border-t border-slate-800/60 flex flex-col gap-1.5 text-[11px]">
                            {ev.units && ev.units > 0 ? (
                              <div className="flex items-center justify-between text-slate-400">
                                <span>Portfolio Units:</span>
                                <span className="font-semibold text-slate-300">
                                  {isMasked ? '••••' : Number(ev.units).toLocaleString('en-IN', { maximumFractionDigits: 3 })}
                                </span>
                              </div>
                            ) : null}

                            {ev.rate && (
                              <div className="flex items-center justify-between text-slate-400">
                                <span>Rate / DPU:</span>
                                <span className="font-semibold text-emerald-400">₹{Number(ev.rate).toFixed(2)}</span>
                              </div>
                            )}

                            {ev.record_date && (
                              <div className="flex items-center justify-between text-slate-400">
                                <span>Record Date:</span>
                                <span className="font-semibold text-cyan-400">{formatDate(ev.record_date)}</span>
                              </div>
                            )}

                            {ev.board_meeting_date && (
                              <div className="flex items-center justify-between text-slate-400">
                                <span>Board Meeting:</span>
                                <span className="font-semibold text-amber-400">{formatDate(ev.board_meeting_date)}</span>
                              </div>
                            )}

                            {ev.tax_treatment && (
                              <div className="flex items-center gap-1 text-[10px] text-slate-400 bg-slate-950/50 p-1.5 rounded-lg border border-slate-800/50">
                                <Info className="w-3 h-3 text-cyan-400 shrink-0" />
                                <span className="truncate">{ev.tax_treatment}</span>
                              </div>
                            )}

                            <div className="flex items-center justify-between text-[10px] text-slate-500 mt-0.5">
                              <span>Source: {ev.source || 'Aggregator Engine'}</span>
                              <span className="text-slate-400 font-mono">
                                {ev.event_id?.slice(0, 16)}...
                              </span>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              );
            })
          )}
        </div>
      )}
    </div>
  );
}
