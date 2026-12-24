import React, { useState, useMemo, useEffect } from 'react';
import { useAuth } from '../context/AuthContext';
import { useTenant } from '../context/TenantContext';
import { Search, ArrowUpDown, ArrowUp, ArrowDown, ChevronLeft, ChevronRight, Calendar, TrendingUp, TrendingDown, Layers, Percent, X, Edit3, RotateCcw, Check, Coins, Plus, Trash2, Landmark, Upload, Globe, RefreshCw, UploadCloud } from 'lucide-react';

const CATEGORY_TABS = [
  { id: 'ALL', label: 'All' },
  { id: 'EQUITY', label: 'Indian Equity' },
  { id: 'ETF', label: 'Domestic ETF' },
  { id: 'DOMESTIC_MF', label: 'Domestic MF' },
  { id: 'GLOBAL_OVERSEAS', label: 'Global & Overseas' },
  { id: 'REIT_INVIT', label: 'REIT / InvIT' },
  { id: 'COMMODITIES', label: 'Commodities' },
  { id: 'DEBT', label: 'Debt (EPF / Cash)' },
  { id: 'NPS', label: 'NPS (Pension)' },
];

export const GLOBAL_SUB_TABS = [
  { id: 'ALL', label: 'All Global' },
  { id: 'INT_MF', label: 'International MF' },
  { id: 'INT_ETF', label: 'International ETF' },
  { id: 'INT_REIT', label: 'International REIT' },
  { id: 'INDMONEY_US', label: 'INDmoney US Stocks' },
  { id: 'INDMONEY_UCITS', label: 'INDmoney UCITS' },
  { id: 'PAISA_UCITS', label: 'Paasa UCITS' },
];

export const isInternationalReit = (h) => {
  if (!h) return false;
  const sym = (h.symbol || '').toLowerCase();
  const symClean = sym.split('~').pop().trim();
  const name = (h.name || '').toLowerCase();
  const sc = (h.sub_category || '').toLowerCase();
  const ac = (h.asset_class || '').toString().toUpperCase();
  const full = `${sym} ${name} ${sc}`.toLowerCase();
  const source = (h.source || '').toString().toLowerCase();

  const isIntl =
    ac === 'INTERNATIONAL_MF' ||
    full.includes('international') ||
    full.includes('overseas') ||
    full.includes('global') ||
    full.includes('feeder') ||
    sym.startsWith('lse~') ||
    ['indmoney', 'paasa', 'paisa'].includes(source);
  const isReit =
    full.includes('reit') ||
    full.includes('real estate') ||
    full.includes('property') ||
    full.includes('prpty') ||
    symClean === 'dpya';
  return isIntl && isReit;
};

export const getGlobalCategory = (h) => {
  if (!h) return null;
  const sym = (h.symbol || '').toLowerCase();
  const name = (h.name || '').toLowerCase();
  const sc = (h.sub_category || '').toLowerCase();
  const ac = (h.asset_class || '').toString().toUpperCase();
  const full = `${sym} ${name} ${sc}`.toLowerCase();
  const source = (h.source || '').toString().toLowerCase();
  const curr = (h.currency || '').toString().toUpperCase();

  // 1. Direct UCITS / London LSE / IFSC
  if (
    sym.startsWith('lse~') ||
    full.includes('ucits') ||
    full.includes('africa') ||
    ['xmaf', 'lgqm', 'xmka', 'spyl', 'wsml', 'eimi', 'dpya', 'wtai', 'iart', 'xuse'].some((t) => sym.includes(t))
  ) {
    if (source.includes('paasa') || source.includes('paisa') || curr === 'EUR') return 'PAISA_UCITS';
    return 'INDMONEY_UCITS';
  }

  // 2. Direct US Equities & Paasa accounts
  if (source.includes('indmoney') && sym !== 'indmoney_usd_wallet') return 'INDMONEY_US';
  if (source.includes('paasa') || source.includes('paisa') || (h.source_account && (h.source_account.toLowerCase().includes('paasa') || h.source_account.toLowerCase().includes('paisa')))) return 'PAISA_UCITS';
  if (curr === 'USD' || curr === 'EUR' || curr === 'GBP') {
    return (source.includes('paasa') || source.includes('paisa')) ? 'PAISA_UCITS' : 'INDMONEY_US';
  }

  // 3. International Real Estate & InvITs
  if (isInternationalReit(h)) return 'INT_REIT';

  // 4. Specific International ETFs traded on Indian exchanges (Dhan / Zerodha demat): MON100, MAFANG, MASPTOP50, etc.
  const symUpper = (h.symbol || '').toUpperCase().trim();
  const isIntlEtf = ['MON100', 'MAFANG', 'MASPTOP50', 'HNGSNGBEES', 'MOM100', 'N100'].some((tk) => symUpper.includes(tk)) ||
                    ((source.includes('dhan') || source.includes('zerodha')) && (full.includes('nasdaq') || full.includes('fang') || full.includes('s&p 500') || full.includes('hang seng')));
  if (isIntlEtf) return 'INT_ETF';

  // 5. International Mutual Funds & Overseas Feeder FoFs
  const isIntl = ac === 'INTERNATIONAL_MF' || full.includes('international') || full.includes('overseas') || full.includes('global') || full.includes('feeder');
  if (isIntl || sc.includes('international') || sc.includes('overseas') || sc.includes('global') || sc.includes('feeder')) return 'INT_MF';

  return null;
};

export const matchesGlobalSubTab = (h, subTabId) => {
  const gCat = getGlobalCategory(h);
  if (!gCat) return false;
  if (!subTabId || subTabId === 'ALL') return true;
  // Keep DPYA / LSE~DPYA visible under both their broker route (INDmoney/Paasa UCITS) and International REIT
  if (subTabId === 'INT_REIT') return gCat === 'INT_REIT' || isInternationalReit(h);
  return gCat === subTabId;
};

const UPSTOX_MATCHED_SYMBOLS = new Set([
  'IRBINVIT', 'INDIGRID', 'NEXT50IETF', 'ICICIB22', 'SILVERBEES',
  'SILVERIETF', 'MIDCAPETF', 'GOLDBEES', 'INDUSINVIT', 'BHINVIT', 'ALPHA', 'MON100', 'MAFANG', 'KOTAKALPHA'
]);

export const isExpandableHolding = (h) => true;

export const hasUpstoxHistory = (h) => {
  const symClean = (h.symbol || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
  return UPSTOX_MATCHED_SYMBOLS.has(symClean);
};

export const getCurrencySymbol = (curr) => {
  if (curr === 'GBP') return '£';
  if (curr === 'EUR') return '€';
  if (curr === 'USD') return '$';
  return '₹';
};

// Universal authenticated fetch helper that automatically attaches JWT session token
const authFetch = async (url, options = {}) => {
  const token = localStorage.getItem('portfolio_auth_token');
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  return fetch(url, { ...options, headers });
};

const isAmountBasedQty = (h) => {
  if (!h) return false;
  const src = (h.source || '').toUpperCase();
  const ac = (h.asset_class || '').toUpperCase();
  const sym = (h.symbol || '').toUpperCase();
  const name = (h.name || '').toUpperCase();

  return (
    ['EPF', 'PPF', 'SUPERANNUATION', 'SAF', 'GRATUITY', 'CASH', 'NPS', 'INSURANCE', 'SAVINGS'].includes(src) ||
    ['EPF', 'PPF', 'SUPERANNUATION', 'SAF', 'GRATUITY', 'CASH', 'NPS', 'INSURANCE', 'SAVINGS'].includes(ac) ||
    sym.includes('PPF') ||
    sym.includes('EPF') ||
    sym.includes('SAF') ||
    sym.includes('GRATUITY') ||
    name.includes('PROVIDENT FUND') ||
    name.includes('SUPERANNUATION') ||
    name.includes('GRATUITY') ||
    name.includes('PENSION') ||
    name.includes('NPS')
  );
};

export const maskMemberName = (name, isMasked) => {
  if (!isMasked || !name || name === 'ALL' || name === 'All Family') return name;
  if (name.length <= 2) return name;
  return name.slice(0, 2) + '•'.repeat(Math.min(6, Math.max(3, name.length - 2)));
};

export const maskHoldingName = (name, isMasked) => {
  if (!isMasked || !name) return name;
  return String(name).trim();
};

export const maskAmc = (amc, isMasked) => {
  if (!isMasked || !amc) return amc;
  if (amc.includes('State Bank of India')) {
    return 'State Bank of India';
  }
  let res = amc;
  res = res.replace(/Policy\s*#?\s*\d+/gi, 'Policy #••••••');
  res = res.replace(/^\s*\(\s*\)/, '').trim();
  return res || '••••••••';
};

export const maskSourceAccount = (src, isMasked) => {
  if (!isMasked || !src) return src;
  let res = src;
  res = res.replace(/UAN:\s*[\d]+(\s*\([^)]+\))?/gi, 'UAN: •••••••••••• (••••••••)');
  res = res.replace(/PRAN:\s*[\d]+/gi, 'PRAN: ••••••••••••');
  res = res.replace(/Policy:\s*[\d]+/gi, 'Policy: ••••••');
  res = res.replace(/Mem:\s*[\d]+/gi, 'Mem: ••••••');
  res = res.replace(/Broker\s*(\d+)?\s*-\s*\d+/gi, 'Broker $1 - ••••••••');
  res = res.replace(/Folio:\s*[\d\w]+/gi, 'Folio: ••••••••••');
  res = res.replace(/Emp\s*#\d+/gi, 'Emp #••••••');
  res = res.replace(/A\/C:\s*[\d\w]+/gi, 'A/C: ••••••••');
  return res.trim();
};

export const maskSymbol = (sym, isMasked) => {
  if (!isMasked || !sym) return sym;
  return sym;
};



function IndmoneyAccordionView({ holding, currentTxnData, formatCurrency, onPortfolioUpdate, isMasked = false }) {
  const { authFetch } = useAuth();
  const { defaultOwner, maskMemberName: maskMember } = useTenant();
  const ind = currentTxnData?.indmoney_details || {};
  const [showUpdateModal, setShowUpdateModal] = useState(false);
  const [activeTab, setActiveTab] = useState('UPLOAD');
  const [jsonInput, setJsonInput] = useState('');
  const [isUpdating, setIsUpdating] = useState(false);
  const [updateError, setUpdateError] = useState(null);
  const [updateSuccess, setUpdateSuccess] = useState(false);

  const handleFileUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setIsUpdating(true);
    setUpdateError(null);
    try {
      const formData = new FormData();
      formData.append('file', file);
      const res = await authFetch('/api/indmoney/upload', {
        method: 'POST',
        body: formData,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Upload failed');
      setUpdateSuccess(true);
      setTimeout(() => {
        setShowUpdateModal(false);
        setUpdateSuccess(false);
        if (onPortfolioUpdate) onPortfolioUpdate();
      }, 1000);
    } catch (err) {
      setUpdateError(err.message || 'Error uploading file');
    } finally {
      setIsUpdating(false);
      e.target.value = '';
    }
  };

  const txns = currentTxnData?.transactions || [];
  const forex = ind.forex_rate || holding.forex_rate || currentTxnData?.forex_rate || 94.71;

  // Specific holding metrics
  const holdingValuationUsd = holding.current_value_usd ?? (currentTxnData?.total_current_value_usd) ?? 0;
  const holdingValuationInr = holding.current_value_inr ?? currentTxnData?.total_current_value ?? (holdingValuationUsd * forex);
  const holdingInvestedUsd = holding.invested_value_usd ?? (currentTxnData?.total_cost_usd) ?? 0;
  const holdingInvestedInr = holding.invested_value ?? currentTxnData?.total_cost ?? (holdingInvestedUsd * forex);
  const holdingPnlUsd = holding.unrealized_pnl_usd != null ? holding.unrealized_pnl_usd : (currentTxnData?.overall_pnl_usd != null ? currentTxnData.overall_pnl_usd : (holdingValuationUsd - holdingInvestedUsd));
  const holdingPnlInr = holding.unrealized_pnl != null ? holding.unrealized_pnl : (currentTxnData?.overall_pnl != null ? currentTxnData.overall_pnl : (holdingPnlUsd * forex));
  const holdingPnlPct = holding.pnl_percentage != null ? holding.pnl_percentage : (currentTxnData?.overall_pnl_percentage != null ? currentTxnData.overall_pnl_percentage : (holdingInvestedUsd > 0 ? (holdingPnlUsd / holdingInvestedUsd * 100) : 0));
  const holdingXirr = holding.xirr_percentage != null ? holding.xirr_percentage : (currentTxnData?.xirr_percentage != null ? currentTxnData.xirr_percentage : null);

  const handleUpdateSubmit = async (e) => {
    e.preventDefault();
    setUpdateError(null);
    setIsUpdating(true);
    try {
      const parsed = JSON.parse(jsonInput);
      const res = await authFetch('/api/indmoney/update-summary', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(parsed),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Failed to update INDmoney summary');
      setUpdateSuccess(true);
      setTimeout(() => {
        setShowUpdateModal(false);
        setUpdateSuccess(false);
        setJsonInput('');
        if (onPortfolioUpdate) onPortfolioUpdate();
      }, 1000);
    } catch (err) {
      setUpdateError(err.message || 'Invalid JSON format');
    } finally {
      setIsUpdating(false);
    }
  };

  return (
    <div className="py-2 space-y-4 font-sans">
      {/* Stat Cards - SPECIFIC HOLDING METRICS */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {/* Card 1: Specific Holding Valuation */}
        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">
            Holding Valuation ({holding.symbol})
          </p>
          <div className="flex items-center justify-between mt-1">
            <span className="text-base font-bold text-indigo-400 font-mono">
              ${holdingValuationUsd.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
            </span>
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 font-mono">
              {holding.quantity != null ? holding.quantity.toFixed(3) : (currentTxnData?.total_units?.toFixed(3) || '—')} units
            </span>
          </div>
          <p className="text-[10px] text-slate-400 mt-0.5">
            {formatCurrency(holdingValuationInr)} (at ₹{forex.toFixed(2)} / USD)
          </p>
        </div>

        {/* Card 2: Specific Holding Invested Basis */}
        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">
            Invested Cost Basis
          </p>
          <div className="flex items-center justify-between mt-1">
            <span className="text-base font-bold text-slate-100 font-mono">
              ${holdingInvestedUsd.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
            </span>
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-300 font-mono">
              Avg ${(holding.average_price || (holding.quantity > 0 ? (holdingInvestedUsd / holding.quantity) : 0)).toFixed(2)}
            </span>
          </div>
          <p className="text-[10px] text-slate-400 mt-0.5">
            {formatCurrency(holdingInvestedInr)} Cost
          </p>
        </div>

        {/* Card 3: Specific Holding Unrealized P&L */}
        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">
            Unrealized Holding P&L
          </p>
          <div className="flex items-center gap-1.5 mt-1">
            <span className={`text-base font-bold font-mono ${holdingPnlUsd >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
              {holdingPnlUsd >= 0 ? '+' : ''}${holdingPnlUsd.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
            </span>
            <span className={`text-[10px] font-semibold px-1.5 py-0.2 rounded font-mono ${holdingPnlPct >= 0 ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20' : 'bg-rose-500/10 text-rose-400 border border-rose-500/20'}`}>
              {holdingPnlPct >= 0 ? '+' : ''}{holdingPnlPct.toFixed(2)}%
            </span>
          </div>
          <p className={`text-[10px] mt-0.5 ${holdingPnlInr >= 0 ? 'text-emerald-400/80' : 'text-rose-400/80'}`}>
            {holdingPnlInr >= 0 ? '+' : ''}{formatCurrency(holdingPnlInr)} Net Gains
          </p>
        </div>

        {/* Card 4: Specific Holding Performance & Actions */}
        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <div className="flex items-center justify-between">
            <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">
              Holding XIRR
            </p>
            <button
              type="button"
              onClick={() => setShowUpdateModal(true)}
              className="text-[10px] px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300 border border-indigo-500/40 hover:bg-indigo-500/30 transition cursor-pointer"
            >
              Update Trades / JSON
            </button>
          </div>
          <div className="flex items-center gap-2 mt-1">
            <span className={`text-base font-bold font-mono ${(holdingXirr ?? holdingPnlPct) >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
              {(holdingXirr ?? holdingPnlPct) > 0 ? '+' : ''}{(holdingXirr ?? holdingPnlPct).toFixed(2)}% {holdingXirr != null ? 'XIRR' : 'Returns'}
            </span>
          </div>
          <p className="text-[10px] text-slate-400 mt-0.5">
            {txns.length} Executed Trades Loaded
          </p>
        </div>
      </div>

      {/* Account Info Pill Banner */}
      <div className="flex flex-wrap items-center justify-between gap-3 p-3 rounded-lg bg-slate-950/70 border border-slate-800 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <span className="px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300 font-mono font-medium border border-indigo-500/30">
            Account: #{isMasked ? '••••••••' : (ind.account_no || 'Primary')} ({maskMember(ind.first_name || holding.owner || defaultOwner, isMasked)})
          </span>
          <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300 font-mono">
            {holding.symbol?.startsWith('LSE~') ? 'Broker: INDmoney IFSC (Broker 6)' : 'Broker: Alpaca Securities (ID: 2)'}
          </span>
          <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300 font-mono">
            Wallet Balance: ${ind.wallet_cash_usd || 48.33}
          </span>
        </div>
        <div className="text-[11px] text-slate-400 font-mono">
          Live Forex: ₹{forex.toFixed(2)} / USD • Last Synced: {ind.last_synced || 'Today'}
        </div>
      </div>

      {/* Tax & Gain Summary Badges (Identical to International MF) */}
      <div className="flex items-center gap-2 flex-wrap">
        <div className="bg-slate-950 px-2.5 py-1.5 rounded-lg border border-slate-800">
          <span className="text-[10px] text-slate-400 block uppercase">Current Price</span>
          <span className="text-xs font-bold text-slate-200 font-mono">
            ${(holding.current_price || currentTxnData?.current_nav || 0).toFixed(2)} (₹{((holding.current_price || currentTxnData?.current_nav || 0) * forex).toFixed(2)})
          </span>
        </div>

        <div className="bg-slate-950 px-2.5 py-1.5 rounded-lg border border-slate-800">
          <span className="text-[10px] text-slate-400 block uppercase">Holding XIRR</span>
          <span className={`text-xs font-bold font-mono ${(holdingXirr ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
            {(holdingXirr ?? 0) > 0 ? '+' : ''}{(holdingXirr ?? 0).toFixed(2)}%
          </span>
        </div>

        {currentTxnData?.unrealized_ltcg > 0 && (
          <div className="bg-slate-950 px-2.5 py-1.5 rounded-lg border border-emerald-500/30">
            <span className="text-[10px] text-emerald-400 block uppercase font-medium">Unrealized LTCG (&gt;24m)</span>
            <div className="flex items-baseline gap-1.5">
              <span className="text-xs font-bold text-emerald-600 dark:text-emerald-400 font-mono">
                +${(currentTxnData.unrealized_ltcg_usd || (currentTxnData.unrealized_ltcg / forex)).toFixed(2)} (+{formatCurrency(currentTxnData.unrealized_ltcg)})
              </span>
              <span className="text-[10px] text-emerald-600 dark:text-emerald-400 font-mono font-bold">
                (Est. Tax @12.5%: ${((currentTxnData.unrealized_ltcg_usd || (currentTxnData.unrealized_ltcg / forex)) * 0.125).toFixed(2)} / {formatCurrency(currentTxnData.unrealized_ltcg * 0.125)})
              </span>
            </div>
          </div>
        )}

        {currentTxnData?.unrealized_stcg > 0 && (
          <div className="bg-slate-950 px-2.5 py-1.5 rounded-lg border border-emerald-500/30">
            <span className="text-[10px] text-emerald-400 block uppercase font-medium">Unrealized STCG (&le;24m)</span>
            <div className="flex items-baseline gap-1.5">
              <span className="text-xs font-bold text-emerald-600 dark:text-emerald-400 font-mono">
                +${(currentTxnData.unrealized_stcg_usd || (currentTxnData.unrealized_stcg / forex)).toFixed(2)} (+{formatCurrency(currentTxnData.unrealized_stcg)})
              </span>
              <span className="text-[10px] text-emerald-600 dark:text-emerald-400 font-mono font-bold">
                (Est. Tax @30%: ${((currentTxnData.unrealized_stcg_usd || (currentTxnData.unrealized_stcg / forex)) * 0.30).toFixed(2)} / {formatCurrency(currentTxnData.unrealized_stcg * 0.30)})
              </span>
            </div>
          </div>
        )}

        {currentTxnData?.unrealized_tax > 0 && (
          <div className="bg-slate-950 px-2.5 py-1.5 rounded-lg border border-amber-500/30">
            <span className="text-[10px] text-amber-400 block uppercase font-medium">Est. Capital Gains Tax</span>
            <span className="text-xs font-bold text-amber-300 font-mono">
              ${(currentTxnData.unrealized_tax_usd || (currentTxnData.unrealized_tax / forex)).toFixed(2)} ({formatCurrency(currentTxnData.unrealized_tax)})
            </span>
          </div>
        )}
      </div>

      {/* Update Trades / JSON Modal */}
      {showUpdateModal && (
        <div className="p-4 sm:p-5 rounded-xl bg-slate-950 border border-indigo-500/50 shadow-2xl space-y-4">
          <div className="flex items-center justify-between border-b border-slate-800 pb-3">
            <div>
              <h4 className="text-xs font-bold text-slate-100 uppercase tracking-wider flex items-center gap-2">
                <span>Update INDmoney Trades & Holdings</span>
                <span className="text-[10px] bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 px-2 py-0.2 rounded font-mono">
                  Alpaca & IFSC
                </span>
              </h4>
              <p className="text-[11px] text-slate-400 mt-0.5">
                Upload new order reports (.xls / .xlsx) or paste fresh dashboard summary JSON
              </p>
            </div>
            <button
              onClick={() => {
                setShowUpdateModal(false);
                setUpdateError(null);
                setUpdateSuccess(false);
              }}
              className="text-slate-400 hover:text-slate-200 text-xs font-mono px-2 py-1 rounded bg-slate-900 border border-slate-800 cursor-pointer"
            >
              ✕ Close
            </button>
          </div>

          <div className="flex items-center gap-2 border-b border-slate-800 pb-2">
            <button
              type="button"
              onClick={() => setActiveTab('UPLOAD')}
              className={`text-xs px-3 py-1.5 rounded-lg font-medium transition cursor-pointer ${
                activeTab === 'UPLOAD'
                  ? 'bg-indigo-600 text-white shadow-sm font-semibold'
                  : 'bg-slate-900 text-slate-400 hover:text-slate-200'
              }`}
            >
              Option 1: Upload File (.xls, .xlsx, or .json)
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('PASTE')}
              className={`text-xs px-3 py-1.5 rounded-lg font-medium transition cursor-pointer ${
                activeTab === 'PASTE'
                  ? 'bg-indigo-600 text-white shadow-sm font-semibold'
                  : 'bg-slate-900 text-slate-400 hover:text-slate-200'
              }`}
            >
              Option 2: Paste Summary JSON
            </button>
          </div>

          {activeTab === 'UPLOAD' ? (
            <div className="space-y-3">
              <p className="text-[11px] text-slate-400">
                Download your latest <span className="text-slate-200 font-semibold">Alpaca Order Report (.xls)</span> or <span className="text-slate-200 font-semibold">UCITS Trades Report (.xlsx)</span> from INDmoney, and upload it here:
              </p>
              <div className="border-2 border-dashed border-slate-800 hover:border-indigo-500/50 rounded-xl p-6 text-center transition bg-slate-900/40">
                <input
                  type="file"
                  accept=".xls,.xlsx,.json"
                  onChange={handleFileUpload}
                  disabled={isUpdating}
                  className="hidden"
                  id="indmoney-file-upload"
                />
                <label
                  htmlFor="indmoney-file-upload"
                  className="flex flex-col items-center justify-center cursor-pointer space-y-2"
                >
                  <div className="h-10 w-10 rounded-full bg-indigo-500/10 text-indigo-400 flex items-center justify-center border border-indigo-500/30">
                    <Upload className="w-5 h-5 text-indigo-400" />
                  </div>
                  <span className="text-xs font-semibold text-slate-200">
                    Click to select .xls / .xlsx / .json report
                  </span>
                  <span className="text-[10px] text-slate-500 font-mono">
                    Supports IND-ORDER_REPORT*.xls, *_ALL_*.xlsx, or holdings_summary.json
                  </span>
                </label>
              </div>
            </div>
          ) : (
            <form onSubmit={handleUpdateSubmit} className="space-y-3">
              <p className="text-[11px] text-slate-400">
                Copy full JSON response from{' '}
                <code className="text-indigo-300 bg-slate-900 px-1 py-0.5 rounded font-mono text-[10px]">
                  https://apixt-us.indmoney.com/us-stocks/dashboard/summary?format=json
                </code>{' '}
                and paste below:
              </p>
              <textarea
                rows={5}
                value={jsonInput}
                onChange={(e) => setJsonInput(e.target.value)}
                placeholder='Paste raw JSON here: { "success": true, "demat_summary": { ... } }'
                className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2.5 text-xs text-slate-200 font-mono focus:outline-none focus:border-indigo-500"
              />
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowUpdateModal(false)}
                  className="px-3 py-1 rounded bg-slate-800 text-slate-300 text-xs hover:bg-slate-700 cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isUpdating || !jsonInput.trim()}
                  className="px-4 py-1 rounded bg-indigo-600 hover:bg-indigo-500 text-white font-semibold text-xs transition disabled:opacity-50 cursor-pointer"
                >
                  {isUpdating ? 'Saving...' : 'Save & Sync'}
                </button>
              </div>
            </form>
          )}

          {updateError && (
            <div className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs font-mono">
              ✕ {updateError}
            </div>
          )}
          {updateSuccess && (
            <div className="p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs font-mono">
              ✓ Successfully processed and synced INDmoney portfolio!
            </div>
          )}
        </div>
      )}

      {/* Transaction Ledger Table */}
      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <h4 className="text-xs font-bold text-slate-300 uppercase tracking-wider flex items-center gap-1.5">
            <span>Transaction Ledger for {holding.symbol}</span>
            <span className="text-[10px] bg-slate-800 text-slate-400 px-1.5 py-0.2 rounded font-mono">
              {txns.length} records
            </span>
          </h4>
          <span className="text-[10px] text-slate-400 font-mono">
            {holding.symbol?.startsWith('LSE~') ? 'LSE UCITS Order History (IFSC)' : holding.symbol === 'INDMONEY_USD_WALLET' ? 'Wallet Cash' : 'Alpaca Order History'}
          </span>
        </div>

        <div className="overflow-x-auto rounded-lg border border-slate-800">
          <table className="w-full text-left text-xs font-sans">
            <thead className="bg-slate-950 text-slate-400 border-b border-slate-800 text-[11px]">
              <tr>
                <th className="py-2.5 px-3">Date</th>
                <th className="py-2.5 px-3">Type</th>
                <th className="py-2.5 px-3 text-right">Amount ($ / ₹)</th>
                <th className="py-2.5 px-3 text-right">Units</th>
                <th className="py-2.5 px-3 text-right">Price ($)</th>
                <th className="py-2.5 px-3 text-right">Current Value</th>
                <th className="py-2.5 px-3 text-right">Gain / P&L</th>
                <th className="py-2.5 px-3 text-right">Brokerage ($)</th>
                <th className="py-2.5 px-3 text-right">Tax Treatment (&gt;24m)</th>
                <th className="py-2.5 px-3 text-right">Txn XIRR</th>
                <th className="py-2.5 px-3">Reference / Broker</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono text-[11px]">
              {txns.length === 0 ? (
                <tr>
                  <td colSpan={11} className="py-4 text-center text-slate-500">
                    No individual trade orders recorded for this symbol.
                  </td>
                </tr>
              ) : (
                txns.map((t, idx) => {
                  const fee = t.brokerage_usd ?? t.brokerage ?? t.fee ?? t.fee_usd ?? 0;
                  const match = !fee && t.description ? t.description.match(/Fee:\s*\$([0-9.]+)/i) : null;
                  const displayFee = fee || (match ? parseFloat(match[1]) : 0);
                  const isSold = t.status === 'SOLD' || t.status === 'BOUGHT (SOLD)';
                  const pnlVal = t.pnl_usd != null ? t.pnl_usd : (t.pnl / forex);
                  const isProfit = pnlVal >= 0;

                  return (
                    <tr key={idx} className="hover:bg-slate-800/40">
                      <td className="py-2.5 px-3 text-slate-300 whitespace-nowrap">{t.date}</td>
                      <td className="py-2.5 px-3">
                        <span className={`px-1.5 py-0.5 rounded text-[10px] font-semibold ${
                          t.status === 'BUY' ? 'bg-emerald-500/15 text-emerald-400' : 'bg-rose-500/15 text-rose-400'
                        }`}>
                          {t.status}
                        </span>
                        <span className="text-[10px] text-slate-400 ml-1.5 font-sans">
                          {t.type}
                        </span>
                      </td>
                      <td className="py-2.5 px-3 text-right text-slate-200 font-semibold whitespace-nowrap">
                        ${(t.amount_usd || (t.amount / forex)).toFixed(2)}
                        <span className="text-[10px] text-slate-400 block font-normal">
                          {formatCurrency(t.amount)}
                        </span>
                      </td>
                      <td className="py-2.5 px-3 text-right whitespace-nowrap">
                        <span className={isSold ? 'text-rose-400 font-semibold' : 'text-slate-200'}>
                          {isSold ? '-' : '+'}{t.units?.toFixed(3)}
                        </span>
                        {t.units_remaining != null && t.units_remaining < t.units && (
                          <span className="text-[9px] text-slate-500 block">
                            rem: {t.units_remaining.toFixed(3)}
                          </span>
                        )}
                      </td>
                      <td className="py-2.5 px-3 text-right text-slate-300 font-mono whitespace-nowrap">
                        ${(t.price_usd || t.nav || 0).toFixed(2)}
                      </td>
                      <td className="py-2.5 px-3 text-right text-slate-100 font-semibold whitespace-nowrap">
                        ${(t.current_value_usd || (t.current_value / forex) || 0).toFixed(2)}
                        <span className="text-[10px] text-slate-400 block font-normal">
                          {formatCurrency(t.current_value)}
                        </span>
                      </td>
                      <td className="py-2.5 px-3 text-right whitespace-nowrap">
                        <div>
                          <span className={`font-bold font-mono ${isProfit ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'}`}>
                            {isProfit ? '+' : ''}${pnlVal.toFixed(2)}
                          </span>
                          <span className={`text-[10px] block font-semibold ${isProfit ? 'text-emerald-700 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'}`}>
                            ({isProfit ? '+' : ''}{t.pnl_percentage?.toFixed(2)}%)
                          </span>
                        </div>
                      </td>
                      <td className="py-2.5 px-3 text-right text-slate-300 font-mono font-medium whitespace-nowrap">
                        ${displayFee.toFixed(2)}
                      </td>
                      <td className="py-2.5 px-3 text-right whitespace-nowrap">
                        {t.gain_type ? (
                          <div className="flex flex-col items-end">
                            {t.capital_loss > 0 || !isProfit ? (
                              <>
                                <span className="text-[10px] font-semibold px-1.5 py-0.2 rounded font-sans bg-rose-500/20 text-rose-300 border border-rose-500/30">
                                  {t.gain_type === 'LTCL' ? 'LTCL (Loss)' : 'STCL (Loss)'}
                                </span>
                                <span className="text-[10px] font-mono text-rose-400 font-semibold mt-0.5">
                                  -${Math.abs(pnlVal).toFixed(2)} Loss
                                </span>
                                <span className="text-[9px] text-slate-500 font-sans">
                                  {t.holding_days}d held {t.gain_type === 'LTCL' ? '(>24m LTCL)' : '(<24m STCL)'}
                                </span>
                              </>
                            ) : (
                              <>
                                <span
                                  className={`text-[10px] font-semibold px-1.5 py-0.2 rounded font-sans ${
                                    t.gain_type === 'LTCG'
                                      ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                                      : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/40'
                                  }`}
                                >
                                  {t.gain_type} ({t.tax_rate}%)
                                </span>
                                <span className="text-[10px] font-mono text-slate-200 mt-0.5">
                                  Tax: ${(t.tax_payable_usd || (t.tax_payable / forex) || 0).toFixed(2)}
                                </span>
                                <span className="text-[9px] text-slate-500 font-sans">
                                  {t.holding_days}d held {t.gain_type === 'LTCG' ? '(>24m LTCG)' : '(<24m STCG)'}
                                </span>
                              </>
                            )}
                          </div>
                        ) : (
                          <span className="text-slate-500">—</span>
                        )}
                      </td>
                      <td className="py-2.5 px-3 text-right whitespace-nowrap">
                        {t.xirr_percentage != null ? (
                          <span
                            className={`font-bold px-2 py-0.5 rounded-full text-[10px] font-mono ${
                              t.xirr_percentage >= 0
                                ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30'
                                : 'bg-rose-500/15 text-rose-400 border border-rose-500/30'
                            }`}
                          >
                            {t.xirr_percentage > 0 ? '+' : ''}
                            {t.xirr_percentage.toFixed(2)}%
                          </span>
                        ) : (
                          <span className="text-slate-500">—</span>
                        )}
                      </td>
                      <td className="py-2.5 px-3 text-slate-400 font-sans text-[11px] truncate max-w-xs" title={t.description}>
                        {t.description}
                      </td>
                    </tr>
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

function PaasaAccordionView({ holding, currentTxnData, formatCurrency, onPortfolioUpdate, isMasked = false }) {
  const { authFetch } = useAuth();
  const { defaultOwner, maskMemberName: maskMember } = useTenant();
  const paasa = currentTxnData?.paasa_details || {};
  const [isRefreshing, setIsRefreshing] = useState(false);

  const txns = currentTxnData?.transactions || [];
  const holdingCurr = currentTxnData?.currency || holding.currency || 'USD';
  const currSym = currentTxnData?.currency_symbol || getCurrencySymbol(holdingCurr);
  const forex = holding.forex_rate || currentTxnData?.forex_rate || 95.0;

  // Specific holding metrics
  const holdingValuationNative = currentTxnData?.total_current_value_native ?? holding.current_value ?? 0;
  const holdingValuationInr = currentTxnData?.total_current_value ?? holding.current_value_inr ?? (holdingValuationNative * forex);
  
  const holdingInvestedNative = currentTxnData?.total_cost_native ?? (holding.quantity ? holding.quantity * holding.average_price : 0);
  const holdingInvestedInr = currentTxnData?.total_cost ?? holding.invested_value ?? (holdingInvestedNative * forex);
  
  const holdingPnlNative = currentTxnData?.overall_pnl_native != null ? currentTxnData.overall_pnl_native : (holdingValuationNative - holdingInvestedNative);
  const holdingPnlInr = currentTxnData?.overall_pnl ?? holding.unrealized_pnl ?? (holdingPnlNative * forex);
  const holdingPnlPct = holding.pnl_percentage != null ? holding.pnl_percentage : (currentTxnData?.overall_pnl_percentage != null ? currentTxnData.overall_pnl_percentage : (holdingInvestedNative > 0 ? (holdingPnlNative / holdingInvestedNative * 100) : 0));
  const holdingXirr = holding.xirr_percentage != null ? holding.xirr_percentage : (currentTxnData?.xirr_percentage != null ? currentTxnData.xirr_percentage : null);

  const handleRefresh = async () => {
    setIsRefreshing(true);
    try {
      await authFetch('/api/portfolio/refresh-quotes', { method: 'POST' });
      if (onPortfolioUpdate) onPortfolioUpdate();
    } catch (e) {
      console.error(e);
    } finally {
      setIsRefreshing(false);
    }
  };

  return (
    <div className="py-2 space-y-4 font-sans">
      {/* Stat Cards - SPECIFIC HOLDING METRICS */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {/* Card 1: Specific Holding Valuation */}
        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">
            Holding Valuation ({holding.symbol})
          </p>
          <div className="flex items-center justify-between mt-1">
            <span className="text-base font-bold text-indigo-400 font-mono">
              {currSym}{holdingValuationNative.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
            </span>
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 font-mono">
              {holding.quantity != null ? holding.quantity.toFixed(3) : (currentTxnData?.total_units?.toFixed(3) || '—')} units
            </span>
          </div>
          <p className="text-[10px] text-slate-400 mt-0.5">
            {formatCurrency(holdingValuationInr)} (at ₹{forex.toFixed(2)} / {holdingCurr})
          </p>
        </div>

        {/* Card 2: Specific Holding Invested Basis */}
        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">
            Invested Cost Basis
          </p>
          <div className="flex items-center justify-between mt-1">
            <span className="text-base font-bold text-slate-100 font-mono">
              {currSym}{holdingInvestedNative.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
            </span>
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-300 font-mono">
              Avg {currSym}{(holding.average_price || (holding.quantity > 0 ? (holdingInvestedNative / holding.quantity) : 0)).toFixed(2)}
            </span>
          </div>
          <p className="text-[10px] text-slate-400 mt-0.5">
            {formatCurrency(holdingInvestedInr)} Cost
          </p>
        </div>

        {/* Card 3: Specific Holding Unrealized P&L */}
        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">
            Unrealized Holding P&L
          </p>
          <div className="flex items-center gap-1.5 mt-1">
            <span className={`text-base font-bold font-mono ${holdingPnlNative >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
              {holdingPnlNative >= 0 ? '+' : ''}{currSym}{holdingPnlNative.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
            </span>
            <span className={`text-[10px] font-semibold px-1.5 py-0.2 rounded font-mono ${holdingPnlPct >= 0 ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20' : 'bg-rose-500/10 text-rose-400 border border-rose-500/20'}`}>
              {holdingPnlPct >= 0 ? '+' : ''}{holdingPnlPct.toFixed(2)}%
            </span>
          </div>
          <p className={`text-[10px] mt-0.5 ${holdingPnlInr >= 0 ? 'text-emerald-400/80' : 'text-rose-400/80'}`}>
            {holdingPnlInr >= 0 ? '+' : ''}{formatCurrency(holdingPnlInr)} Net Gains
          </p>
        </div>

        {/* Card 4: Specific Holding Performance */}
        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <div className="flex items-center justify-between">
            <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">
              Holding XIRR
            </p>
            <button
              type="button"
              onClick={handleRefresh}
              disabled={isRefreshing}
              className="text-[10px] px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300 border border-indigo-500/40 hover:bg-indigo-500/30 transition cursor-pointer flex items-center gap-1"
            >
              {isRefreshing ? 'Refreshing...' : 'Sync IBKR Flex'}
            </button>
          </div>
          <div className="flex items-center gap-2 mt-1">
            <span className={`text-base font-bold font-mono ${(holdingXirr ?? holdingPnlPct) >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
              {(holdingXirr ?? holdingPnlPct) > 0 ? '+' : ''}{(holdingXirr ?? holdingPnlPct).toFixed(2)}% {holdingXirr != null ? 'XIRR' : 'Returns'}
            </span>
          </div>
          <p className="text-[10px] text-slate-400 mt-0.5">
            {txns.length} Executed Trades Loaded
          </p>
        </div>
      </div>

      {/* Account Info Pill Banner */}
      <div className="flex flex-wrap items-center justify-between gap-3 p-3 rounded-lg bg-slate-950/70 border border-slate-800 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <span className="px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300 font-mono font-medium border border-indigo-500/30">
            Account: #{isMasked ? '••••••••' : (paasa.account_no || 'Primary')} ({maskMember(paasa.first_name || holding.owner || defaultOwner, isMasked)})
          </span>
          <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300 font-mono">
            Broker: Interactive Brokers (Paasa)
          </span>
          <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300 font-mono">
            IBKR USD Cash: ${(paasa.wallet_cash_usd || 539.64).toFixed(2)}
          </span>
        </div>
        <div className="text-[11px] text-slate-400 font-mono">
          Live Forex: ₹{forex.toFixed(2)} / {holdingCurr} • Last Synced: {paasa.last_synced ? paasa.last_synced.substring(0, 10) : 'Today'}
        </div>
      </div>

      {/* Tax & Gain Summary Badges */}
      <div className="flex items-center gap-2 flex-wrap">
        <div className="bg-slate-950 px-2.5 py-1.5 rounded-lg border border-slate-800">
          <span className="text-[10px] text-slate-400 block uppercase">Current Price</span>
          <span className="text-xs font-bold text-slate-200 font-mono">
            {currSym}{(holding.current_price || currentTxnData?.current_nav || 0).toFixed(2)} (₹{((holding.current_price || currentTxnData?.current_nav || 0) * forex).toFixed(2)})
          </span>
        </div>

        <div className="bg-slate-950 px-2.5 py-1.5 rounded-lg border border-slate-800">
          <span className="text-[10px] text-slate-400 block uppercase">Holding XIRR</span>
          <span className={`text-xs font-bold font-mono ${(holdingXirr ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
            {(holdingXirr ?? 0) > 0 ? '+' : ''}{(holdingXirr ?? 0).toFixed(2)}%
          </span>
        </div>

        {currentTxnData?.unrealized_ltcg > 0 && (
          <div className="bg-slate-950 px-2.5 py-1.5 rounded-lg border border-emerald-500/30">
            <span className="text-[10px] text-emerald-400 block uppercase font-medium">Unrealized LTCG (&gt;24m)</span>
            <div className="flex items-baseline gap-1.5">
              <span className="text-xs font-bold text-emerald-600 dark:text-emerald-400 font-mono">
                +{currSym}{(currentTxnData.unrealized_ltcg_native || (currentTxnData.unrealized_ltcg / forex)).toFixed(2)} (+{formatCurrency(currentTxnData.unrealized_ltcg)})
              </span>
              <span className="text-[10px] text-emerald-600 dark:text-emerald-400 font-mono font-bold">
                (Est. Tax @12.5%: {currSym}{((currentTxnData.unrealized_ltcg_native || (currentTxnData.unrealized_ltcg / forex)) * 0.125).toFixed(2)} / {formatCurrency(currentTxnData.unrealized_ltcg * 0.125)})
              </span>
            </div>
          </div>
        )}

        {currentTxnData?.unrealized_stcg > 0 && (
          <div className="bg-slate-950 px-2.5 py-1.5 rounded-lg border border-emerald-500/30">
            <span className="text-[10px] text-emerald-400 block uppercase font-medium">Unrealized STCG (&le;24m)</span>
            <div className="flex items-baseline gap-1.5">
              <span className="text-xs font-bold text-emerald-600 dark:text-emerald-400 font-mono">
                +{currSym}{(currentTxnData.unrealized_stcg_native || (currentTxnData.unrealized_stcg / forex)).toFixed(2)} (+{formatCurrency(currentTxnData.unrealized_stcg)})
              </span>
              <span className="text-[10px] text-emerald-600 dark:text-emerald-400 font-mono font-bold">
                (Est. Tax @30%: {currSym}{((currentTxnData.unrealized_stcg_native || (currentTxnData.unrealized_stcg / forex)) * 0.30).toFixed(2)} / {formatCurrency(currentTxnData.unrealized_stcg * 0.30)})
              </span>
            </div>
          </div>
        )}

        {currentTxnData?.unrealized_stcl > 0 && (
          <div className="bg-slate-950 px-2.5 py-1.5 rounded-lg border border-rose-500/30">
            <span className="text-[10px] text-rose-400 block uppercase font-medium">Unrealized STCL (Loss)</span>
            <div className="flex items-baseline gap-1.5">
              <span className="text-xs font-bold text-rose-400 font-mono">
                -{currSym}{(currentTxnData.unrealized_stcl_native || (currentTxnData.unrealized_stcl / forex)).toFixed(2)} (-{formatCurrency(currentTxnData.unrealized_stcl)})
              </span>
              <span className="text-[10px] text-rose-400/90 font-sans">
                (Set-off against STCG/LTCG)
              </span>
            </div>
          </div>
        )}

        {currentTxnData?.unrealized_tax > 0 && (
          <div className="bg-slate-950 px-2.5 py-1.5 rounded-lg border border-amber-500/30">
            <span className="text-[10px] text-amber-400 block uppercase font-medium">Est. Capital Gains Tax</span>
            <span className="text-xs font-bold text-amber-300 font-mono">
              {currSym}{(currentTxnData.unrealized_tax_native || (currentTxnData.unrealized_tax / forex)).toFixed(2)} ({formatCurrency(currentTxnData.unrealized_tax)})
            </span>
          </div>
        )}
      </div>

      {/* Transaction Ledger Table */}
      <div className="pt-2">
        <div className="flex items-center justify-between mb-2">
          <span className="text-xs font-semibold text-slate-300 uppercase tracking-wider">
            Transaction Ledger for {holding.symbol}
            <span className="text-slate-500 ml-2 font-mono text-[10px]">
              {txns.length} records
            </span>
          </span>
          <span className="text-[10px] text-slate-400 font-mono">
            Interactive Brokers Executed Orders
          </span>
        </div>

        <div className="overflow-x-auto rounded-lg border border-slate-800">
          <table className="w-full text-left text-xs font-sans">
            <thead className="bg-slate-950 text-slate-400 border-b border-slate-800 text-[11px]">
              <tr>
                <th className="py-2.5 px-3">Date</th>
                <th className="py-2.5 px-3">Type</th>
                <th className="py-2.5 px-3 text-right">Amount ({currSym} / ₹)</th>
                <th className="py-2.5 px-3 text-right">Units</th>
                <th className="py-2.5 px-3 text-right">Price ({currSym})</th>
                <th className="py-2.5 px-3 text-right">Current Value</th>
                <th className="py-2.5 px-3 text-right">Gain / P&L</th>
                <th className="py-2.5 px-3 text-right">Brokerage</th>
                <th className="py-2.5 px-3 text-right">Tax Treatment (&gt;24m)</th>
                <th className="py-2.5 px-3 text-right">Txn XIRR</th>
                <th className="py-2.5 px-3">Reference / Broker</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono text-[11px]">
              {txns.length === 0 ? (
                <tr>
                  <td colSpan={11} className="py-4 text-center text-slate-500">
                    No individual trade orders recorded for this symbol.
                  </td>
                </tr>
              ) : (
                txns.map((t, idx) => {
                  const tCurrSym = t.currency_symbol || getCurrencySymbol(t.currency || holdingCurr);
                  const commSym = getCurrencySymbol(t.brokerage_currency || t.currency || holdingCurr);
                  const fee = t.brokerage_native ?? t.brokerage ?? t.fee ?? 0;
                  const isSold = t.status === 'SOLD' || t.status === 'BOUGHT (SOLD)';
                  const pnlVal = t.pnl_native != null ? t.pnl_native : (t.pnl / forex);
                  const isProfit = pnlVal >= 0;

                  return (
                    <tr key={idx} className="hover:bg-slate-800/40">
                      <td className="py-2.5 px-3 text-slate-300 whitespace-nowrap">{t.date}</td>
                      <td className="py-2.5 px-3">
                        <span className={`px-1.5 py-0.5 rounded text-[10px] font-semibold ${
                          t.status === 'BUY' ? 'bg-emerald-500/15 text-emerald-400' : 'bg-rose-500/15 text-rose-400'
                        }`}>
                          {t.status}
                        </span>
                        <span className="text-[10px] text-slate-400 ml-1.5 font-sans">
                          {t.type}
                        </span>
                      </td>
                      <td className="py-2.5 px-3 text-right text-slate-200 font-semibold whitespace-nowrap">
                        {tCurrSym}{(t.amount_native != null ? t.amount_native : (t.amount / forex)).toFixed(2)}
                        <span className="text-[10px] text-slate-400 block font-normal">
                          {formatCurrency(t.amount)}
                        </span>
                      </td>
                      <td className="py-2.5 px-3 text-right whitespace-nowrap">
                        <span className={isSold ? 'text-rose-400 font-semibold' : 'text-slate-200'}>
                          {isSold ? '-' : '+'}{t.units?.toFixed(3)}
                        </span>
                        {t.units_remaining != null && t.units_remaining < t.units && (
                          <span className="text-[9px] text-slate-500 block">
                            rem: {t.units_remaining.toFixed(3)}
                          </span>
                        )}
                      </td>
                      <td className="py-2.5 px-3 text-right text-slate-300 font-mono whitespace-nowrap">
                        {tCurrSym}{(t.price_native || t.nav || 0).toFixed(2)}
                      </td>
                      <td className="py-2.5 px-3 text-right text-slate-100 font-semibold whitespace-nowrap">
                        {tCurrSym}{(t.current_value_native != null ? t.current_value_native : (t.current_value / forex)).toFixed(2)}
                        <span className="text-[10px] text-slate-400 block font-normal">
                          {formatCurrency(t.current_value)}
                        </span>
                      </td>
                      <td className="py-2.5 px-3 text-right whitespace-nowrap">
                        <div>
                          <span className={`font-bold font-mono ${isProfit ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'}`}>
                            {isProfit ? '+' : ''}{tCurrSym}{pnlVal.toFixed(2)}
                          </span>
                          <span className={`text-[10px] block font-semibold ${isProfit ? 'text-emerald-700 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'}`}>
                            ({isProfit ? '+' : ''}{t.pnl_percentage?.toFixed(2)}%)
                          </span>
                        </div>
                      </td>
                      <td className="py-2.5 px-3 text-right text-slate-300 font-mono font-medium whitespace-nowrap">
                        {commSym}{fee.toFixed(2)}
                      </td>
                      <td className="py-2.5 px-3 text-right whitespace-nowrap">
                        {t.gain_type ? (
                          <div className="flex flex-col items-end">
                            {t.capital_loss > 0 || !isProfit ? (
                              <>
                                <span className="text-[10px] font-semibold px-1.5 py-0.2 rounded font-sans bg-rose-500/20 text-rose-300 border border-rose-500/30">
                                  {t.gain_type === 'LTCL' ? 'LTCL (Loss)' : 'STCL (Loss)'}
                                </span>
                                <span className="text-[10px] font-mono text-rose-400 font-semibold mt-0.5">
                                  -{tCurrSym}{Math.abs(pnlVal).toFixed(2)} Loss
                                </span>
                                <span className="text-[9px] text-slate-500 font-sans">
                                  {t.holding_days}d held {t.gain_type === 'LTCL' ? '(>24m LTCL)' : '(<24m STCL)'}
                                </span>
                              </>
                            ) : (
                              <>
                                <span
                                  className={`text-[10px] font-semibold px-1.5 py-0.2 rounded font-sans ${
                                    t.gain_type === 'LTCG'
                                      ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                                      : 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
                                  }`}
                                >
                                  {t.gain_type} ({t.tax_rate}%)
                                </span>
                                <span className="text-[10px] font-mono text-slate-200 mt-0.5">
                                  Tax: {tCurrSym}{(t.tax_payable_native || (t.tax_payable / forex) || 0).toFixed(2)}
                                </span>
                                <span className="text-[9px] text-slate-500 font-sans">
                                  {t.holding_days}d held {t.gain_type === 'LTCG' ? '(>24m LTCG)' : '(<24m STCG)'}
                                </span>
                              </>
                            )}
                          </div>
                        ) : (
                          <span className="text-slate-500">—</span>
                        )}
                      </td>
                      <td className="py-2.5 px-3 text-right whitespace-nowrap">
                        {t.xirr_percentage != null ? (
                          <span
                            className={`font-bold px-2 py-0.5 rounded-full text-[10px] font-mono ${
                              t.xirr_percentage >= 0
                                ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30'
                                : 'bg-rose-500/15 text-rose-400 border border-rose-500/30'
                            }`}
                          >
                            {t.xirr_percentage > 0 ? '+' : ''}
                            {t.xirr_percentage.toFixed(2)}%
                          </span>
                        ) : (
                          <span className="text-slate-500">—</span>
                        )}
                      </td>
                      <td className="py-2.5 px-3 text-slate-400 font-sans text-[11px] truncate max-w-xs" title={t.description}>
                        {t.description}
                      </td>
                    </tr>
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

function InsuranceAccordionView({ holding, currentTxnData, formatCurrency, onPortfolioUpdate, isMasked = false }) {
  const ins = currentTxnData?.insurance_details || {};
  const [isEditing, setIsEditing] = useState(false);
  const [amountInput, setAmountInput] = useState(String(ins.computed_current_value || ins.baseline_amount || 1088564));
  const [rateInput, setRateInput] = useState(String(ins.annual_rate || 6.0));
  const [investedInput, setInvestedInput] = useState(String(ins.computed_invested_value || ins.invested_amount || 1088564));
  const [providerInput, setProviderInput] = useState(ins.provider || 'LIC, Tata and Max Life');
  const [notesInput, setNotesInput] = useState(ins.notes || '');
  const [isSaving, setIsSaving] = useState(false);

  const handleSave = async (e) => {
    if (e) e.preventDefault();
    const val = parseFloat(amountInput);
    const rate = parseFloat(rateInput);
    const inv = parseFloat(investedInput);
    if (isNaN(val) || val < 0) return;
    setIsSaving(true);
    try {
      const res = await authFetch('/api/insurance/update', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          amount: val,
          annual_rate: isNaN(rate) ? 6.0 : rate,
          invested_amount: isNaN(inv) ? val : inv,
          provider: providerInput,
          notes: notesInput,
        }),
      });
      if (res.ok) {
        setIsEditing(false);
        if (onPortfolioUpdate) onPortfolioUpdate();
      }
    } catch (err) {
      console.error(err);
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="py-2 space-y-4 font-sans">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">
            Current Valuation
          </p>
          <div className="flex items-center justify-between mt-1">
            <span className="text-base font-bold text-teal-400 font-mono">
              {formatCurrency(ins.computed_current_value || holding.current_value_inr)}
            </span>
            <button
              type="button"
              onClick={() => {
                setAmountInput(String(ins.computed_current_value || ins.baseline_amount || 1088564));
                setRateInput(String(ins.annual_rate || 6.0));
                setInvestedInput(String(ins.computed_invested_value || ins.invested_amount || 1088564));
                setIsEditing(!isEditing);
              }}
              className="text-[10px] px-2 py-0.5 rounded bg-teal-500/20 text-teal-300 border border-teal-500/40 hover:bg-teal-500/30 transition cursor-pointer"
            >
              {isEditing ? 'Cancel' : 'Edit Values'}
            </button>
          </div>
          <p className="text-[10px] text-slate-400 mt-0.5">Baseline: {formatCurrency(ins.baseline_amount || 1088564)}</p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">Annual Bonus / Growth</p>
          <p className="text-base font-bold text-slate-100 font-mono mt-1">
            {ins.annual_rate || 6.0}% p.a.
          </p>
          <p className="text-[10px] text-emerald-400 mt-0.5">Daily Accrual Active</p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">Accrued Bonus / Gain</p>
          <p className="text-base font-bold text-emerald-400 font-mono mt-1">
            +{formatCurrency(ins.accrued_growth || 0.0)}
          </p>
          <p className="text-[10px] text-slate-400 mt-0.5">Elapsed: {ins.days_elapsed || 0} days</p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-teal-500/30">
          <p className="text-[10px] text-teal-400 font-semibold uppercase tracking-wider">Invested Outlay</p>
          <p className="text-base font-bold text-slate-200 font-mono mt-1">
            {formatCurrency(ins.computed_invested_value || ins.invested_amount || holding.invested_value)}
          </p>
          <p className="text-[10px] text-teal-400/80 mt-0.5">
            Option B Capital Baseline
          </p>
        </div>
      </div>

      {isEditing && (
        <form onSubmit={handleSave} className="p-3.5 rounded-xl bg-teal-950/20 border border-teal-800/40 space-y-3 text-xs">
          <div className="flex items-center justify-between">
            <div>
              <p className="font-semibold text-teal-200">Update Insurance Policy Configuration</p>
              <p className="text-[11px] text-slate-400">
                Adjust baseline valuation, annual bonus rate, or policy details. Today will become the new baseline date.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setIsEditing(false)}
                className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs transition cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={isSaving}
                className="px-3 py-1 rounded bg-teal-600 hover:bg-teal-500 text-white font-semibold text-xs transition cursor-pointer"
              >
                {isSaving ? 'Saving...' : 'Save & Refresh'}
              </button>
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-[11px] text-slate-400 mb-1">Current Value / Balance (?)</label>
              <input
                type="number"
                step="1"
                value={amountInput}
                onChange={(e) => setAmountInput(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded px-2.5 py-1 text-slate-100 font-mono text-xs focus:outline-none focus:border-teal-500"
                placeholder="1088564"
                required
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-400 mb-1">Annual Bonus / Growth Rate (%)</label>
              <input
                type="number"
                step="0.1"
                value={rateInput}
                onChange={(e) => setRateInput(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded px-2.5 py-1 text-slate-100 font-mono text-xs focus:outline-none focus:border-teal-500"
                placeholder="6.0"
                required
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-400 mb-1">Invested Capital (?)</label>
              <input
                type="number"
                step="1"
                value={investedInput}
                onChange={(e) => setInvestedInput(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded px-2.5 py-1 text-slate-100 font-mono text-xs focus:outline-none focus:border-teal-500"
                placeholder="1088564"
              />
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-[11px] text-slate-400 mb-1">Providers / Policies</label>
              <input
                type="text"
                value={providerInput}
                onChange={(e) => setProviderInput(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded px-2.5 py-1 text-slate-100 text-xs focus:outline-none focus:border-teal-500"
                placeholder="LIC, Tata and Max Life"
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-400 mb-1">Notes / Policy Details</label>
              <input
                type="text"
                value={notesInput}
                onChange={(e) => setNotesInput(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded px-2.5 py-1 text-slate-100 text-xs focus:outline-none focus:border-teal-500"
                placeholder="Consolidated traditional policies"
              />
            </div>
          </div>
        </form>
      )}

      <div className="p-3.5 rounded-xl bg-slate-950/80 border border-slate-800 space-y-2 text-xs">
        <div className="flex items-center justify-between">
          <span className="font-semibold text-slate-200">Traditional Life Insurance Policy Portfolio</span>
          <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-teal-500/15 text-teal-300 border border-teal-500/30">
            {ins.provider || 'LIC, Tata and Max Life'}
          </span>
        </div>
        <p className="text-[11px] text-slate-400 leading-relaxed">
          {ins.notes || 'Consolidated life insurance policies across LIC, Tata and Max Life. Accrues dynamic bonus growth at 6.0% p.a. based on elapsed calendar days.'}
        </p>
      </div>
    </div>
  );
}

function CashAccordionView({ holding, currentTxnData, formatCurrency, onPortfolioUpdate, isMasked = false }) {
  const cash = currentTxnData?.cash_details || {};
  const [isEditing, setIsEditing] = useState(false);
  const [amountInput, setAmountInput] = useState(String(cash.computed_current_value || cash.baseline_amount || 1200000));
  const [rateInput, setRateInput] = useState(String(cash.annual_rate || 2.5));
  const [investedInput, setInvestedInput] = useState(String(cash.computed_invested_value || cash.invested_amount || 1200000));
  const [accountInput, setAccountInput] = useState(cash.account_type || 'Savings');
  const [notesInput, setNotesInput] = useState(cash.notes || '');
  const [isSaving, setIsSaving] = useState(false);

  const handleSave = async (e) => {
    if (e) e.preventDefault();
    const val = parseFloat(amountInput);
    const rate = parseFloat(rateInput);
    const inv = parseFloat(investedInput);
    if (isNaN(val) || val < 0) return;
    setIsSaving(true);
    try {
      const res = await authFetch('/api/cash/update', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(localStorage.getItem('portfolio_auth_token') ? { 'Authorization': `Bearer ${localStorage.getItem('portfolio_auth_token')}` } : {})
        },
        body: JSON.stringify({
          amount: val,
          annual_rate: isNaN(rate) ? 2.5 : rate,
          invested_amount: isNaN(inv) ? val : inv,
          account_type: accountInput,
          notes: notesInput,
        }),
      });
      if (res.ok) {
        setIsEditing(false);
        if (onPortfolioUpdate) onPortfolioUpdate();
      }
    } catch (err) {
      console.error(err);
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="py-2 space-y-4 font-sans">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">
            Current Bank Balance
          </p>
          <div className="flex items-center justify-between mt-1">
            <span className="text-base font-bold text-blue-400 font-mono">
              {formatCurrency(cash.computed_current_value || holding.current_value_inr)}
            </span>
            <button
              type="button"
              onClick={() => {
                setAmountInput(String(cash.computed_current_value || cash.baseline_amount || 1200000));
                setRateInput(String(cash.annual_rate || 2.5));
                setInvestedInput(String(cash.computed_invested_value || cash.invested_amount || 1200000));
                setIsEditing(!isEditing);
              }}
              className="text-[10px] px-2 py-0.5 rounded bg-blue-500/20 text-blue-300 border border-blue-500/40 hover:bg-blue-500/30 transition cursor-pointer"
            >
              {isEditing ? 'Cancel' : 'Edit Balance / Rate'}
            </button>
          </div>
          <p className="text-[10px] text-slate-400 mt-0.5">Baseline: {formatCurrency(cash.baseline_amount || 1200000)}</p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">Savings Interest Rate</p>
          <p className="text-base font-bold text-slate-100 font-mono mt-1">
            {cash.annual_rate || 2.5}% p.a.
          </p>
          <p className="text-[10px] text-emerald-400 mt-0.5">Daily Accrual Active</p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">Accrued Interest</p>
          <p className="text-base font-bold text-emerald-400 font-mono mt-1">
            +{formatCurrency(cash.accrued_interest || 0.0)}
          </p>
          <p className="text-[10px] text-slate-400 mt-0.5">Elapsed: {cash.days_elapsed || 0} days</p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-blue-500/30">
          <p className="text-[10px] text-blue-400 font-semibold uppercase tracking-wider">Liquidity Profile</p>
          <p className="text-base font-bold text-slate-200 font-mono mt-1">
            100% Liquid
          </p>
          <p className="text-[10px] text-blue-400/80 mt-0.5">
            Instant Access / Emergency Reserves
          </p>
        </div>
      </div>

      {isEditing && (
        <form onSubmit={handleSave} className="p-3.5 rounded-xl bg-blue-950/20 border border-blue-800/40 space-y-3 text-xs">
          <div className="flex items-center justify-between">
            <div>
              <p className="font-semibold text-blue-200">Update Liquid Cash Reserves</p>
              <p className="text-[11px] text-slate-400">
                Adjust bank savings balance or interest rate. Today will become the new baseline date for interest accrual.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setIsEditing(false)}
                className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs transition cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={isSaving}
                className="px-3 py-1 rounded bg-blue-600 hover:bg-blue-500 text-white font-semibold text-xs transition cursor-pointer"
              >
                {isSaving ? 'Saving...' : 'Save & Refresh'}
              </button>
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-[11px] text-slate-400 mb-1">Current Balance (?)</label>
              <input
                type="number"
                step="1"
                value={amountInput}
                onChange={(e) => setAmountInput(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded px-2.5 py-1 text-slate-100 font-mono text-xs focus:outline-none focus:border-blue-500"
                placeholder="1200000"
                required
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-400 mb-1">Annual Interest Rate (%)</label>
              <input
                type="number"
                step="0.1"
                value={rateInput}
                onChange={(e) => setRateInput(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded px-2.5 py-1 text-slate-100 font-mono text-xs focus:outline-none focus:border-blue-500"
                placeholder="2.5"
                required
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-400 mb-1">Account Description</label>
              <input
                type="text"
                value={accountInput}
                onChange={(e) => setAccountInput(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded px-2.5 py-1 text-slate-100 text-xs focus:outline-none focus:border-blue-500"
                placeholder="Savings"
              />
            </div>
          </div>
        </form>
      )}

      <div className="p-3.5 rounded-xl bg-slate-950/80 border border-slate-800 space-y-2 text-xs">
        <div className="flex items-center justify-between">
          <span className="font-semibold text-slate-200">Liquid Cash & Bank Reserves</span>
          <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-blue-500/15 text-blue-300 border border-blue-500/30">
            {cash.account_type || 'Savings'} (2.5% p.a.)
          </span>
        </div>
        <p className="text-[11px] text-slate-400 leading-relaxed">
          {cash.notes || 'Liquid bank savings accounts with ~2.5% p.a. interest accrual. Instantly available for emergency reserves or opportunistic deployments.'}
        </p>
      </div>
    </div>
  );
}

function GratuityAccordionView({ holding, currentTxnData, formatCurrency, onPortfolioUpdate, isMasked = false }) {
  const grat = currentTxnData?.gratuity_details || {};
  const [isEditing, setIsEditing] = useState(false);
  const [amountInput, setAmountInput] = useState(String(grat.current_value || 2000000));
  const [isSaving, setIsSaving] = useState(false);

  const handleSave = async (e) => {
    if (e) e.preventDefault();
    const val = parseFloat(amountInput);
    if (isNaN(val) || val < 0) return;
    setIsSaving(true);
    try {
      const res = await authFetch('/api/gratuity/update', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ amount: val }),
      });
      if (res.ok) {
        setIsEditing(false);
        if (onPortfolioUpdate) onPortfolioUpdate();
      }
    } catch (err) {
      console.error(err);
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="py-2 space-y-4 font-sans">
      {/* 4 Stat Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">
            Accrued Gratuity Valuation
          </p>
          <div className="flex items-center justify-between mt-1">
            <span className="text-base font-bold text-violet-400 font-mono">
              {formatCurrency(grat.current_value || holding.current_value_inr)}
            </span>
            <button
              type="button"
              onClick={() => {
                setAmountInput(String(grat.current_value || 2000000));
                setIsEditing(!isEditing);
              }}
              className="text-[10px] px-2 py-0.5 rounded bg-violet-500/20 text-violet-300 border border-violet-500/40 hover:bg-violet-500/30 transition cursor-pointer"
            >
              {isEditing ? 'Cancel' : 'Edit Value'}
            </button>
          </div>
          <p className="text-[10px] text-slate-400 mt-0.5">Statutory Ceiling: ₹20 Lakhs</p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">Service & Vesting Status</p>
          <p className="text-base font-bold text-slate-100 font-mono mt-1">
            {grat.tenure_years || 24.3} Years
          </p>
          <p className="text-[10px] text-emerald-400 mt-0.5">Fully Vested (DOJ: {grat.doj || '10-Jun-2002'})</p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">Tax Exemption (Sec 10(10))</p>
          <p className="text-base font-bold text-emerald-400 font-mono mt-1">
            100% Tax-Free
          </p>
          <p className="text-[10px] text-slate-400 mt-0.5">Exempt up to ₹20,00,000 ceiling</p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-violet-500/30">
          <p className="text-[10px] text-violet-400 font-semibold uppercase tracking-wider">Out-of-Pocket Outlay</p>
          <p className="text-base font-bold text-slate-200 font-mono mt-1">
            ₹0.00
          </p>
          <p className="text-[10px] text-violet-400/80 mt-0.5">
            100% Employer Funded Benefit (Option B)
          </p>
        </div>
      </div>

      {/* Edit Form */}
      {isEditing && (
        <form onSubmit={handleSave} className="p-3.5 rounded-xl bg-violet-950/20 border border-violet-800/40 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
          <div>
            <p className="font-semibold text-violet-200">Update Gratuity Entitlement</p>
            <p className="text-[11px] text-slate-400">
              Adjust your accrued amount if your basic salary formula changes or if government statutory limits revise.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <input
              type="number"
              step="1000"
              value={amountInput}
              onChange={(e) => setAmountInput(e.target.value)}
              className="bg-slate-900 border border-slate-700 rounded px-2.5 py-1 text-slate-100 font-mono text-xs w-36 focus:outline-none focus:border-violet-500"
              placeholder="e.g. 2000000"
            />
            <button
              type="submit"
              disabled={isSaving}
              className="px-3 py-1 rounded bg-violet-600 hover:bg-violet-500 text-white font-semibold text-xs transition cursor-pointer"
            >
              {isSaving ? 'Saving...' : 'Save'}
            </button>
          </div>
        </form>
      )}

      {/* Statutory Formula & Notes Banner */}
      <div className="p-3.5 rounded-xl bg-slate-950/80 border border-slate-800 space-y-2 text-xs">
        <div className="flex items-center justify-between">
          <span className="font-semibold text-slate-200">Payment of Gratuity Act, 1972 Statutory Guidelines</span>
          <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
            Fully Vested
          </span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-slate-400 text-[11px]">
          <div>
            <span className="text-slate-300 font-semibold block">Statutory Calculation Formula:</span>
            <code className="text-violet-300 bg-slate-900 px-1 py-0.5 rounded font-mono text-[10px] mt-0.5 block w-fit">
              (15 × Last Drawn Basic Pay × Completed Years of Service) ÷ 26
            </code>
          </div>
          <div>
            <span className="text-slate-300 font-semibold block">Tax Treatment:</span>
            <p className="mt-0.5">
              100% tax exempt under Section 10(10) of the Indian Income Tax Act up to the lifetime statutory limit of ₹20,00,000.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}

function PpfAccordionView({ holding, currentTxnData, formatCurrency, isMasked = false }) {
  const [activeTab, setActiveTab] = useState('ANNUAL'); // 'ANNUAL' | 'PASSBOOK'
  const ppf = currentTxnData?.ppf_details || {};
  const yearlyRecords = ppf.yearly_records || [];
  const transactions = currentTxnData?.transactions || [];

  return (
    <div className="py-2 space-y-4 font-sans">
      {/* 4 Stat Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">
            Current Valuation (as of {ppf.as_of_date || holding.nav_date})
          </p>
          <p className="text-base font-bold text-sky-400 font-mono mt-1">
            {formatCurrency(ppf.closing_balance || holding.current_value_inr)}
          </p>
          <p className="text-[10px] text-slate-400 mt-0.5">
            Ledger: {formatCurrency(ppf.statement_balance || holding.invested_value)} • Accrued @ 7.1%: +{formatCurrency(ppf.accrued_interest || 0)}
          </p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">Total Out-of-Pocket Invested</p>
          <p className="text-base font-bold text-slate-100 font-mono mt-1">
            {formatCurrency(ppf.total_invested || holding.invested_value)}
          </p>
          <p className="text-[10px] text-slate-400 mt-0.5">
            Opened: {ppf.account_open_date || 'N/A'} • Sovereign Backed
          </p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">Total Partial Withdrawals</p>
          <p className="text-base font-bold text-rose-300 font-mono mt-1">
            {formatCurrency(ppf.total_withdrawals ?? 0)}
          </p>
          <p className="text-[10px] text-slate-400 mt-0.5">
            {ppf.last_withdrawal_date ? `Withdrawn: ${ppf.last_withdrawal_date}` : (ppf.total_withdrawals > 0 ? 'Partial Withdrawals' : 'Zero Withdrawals')}
          </p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-sky-500/30">
          <p className="text-[10px] text-sky-400 font-semibold uppercase tracking-wider">Cumulative Tax-Free Interest</p>
          <div className="flex items-baseline gap-2 mt-1">
            <span className="text-base font-bold text-sky-300 font-mono">
              +{formatCurrency(ppf.total_interest_earned || holding.unrealized_pnl)}
            </span>
            <span className="text-[10px] text-sky-400 font-mono font-semibold">
              (+{holding.pnl_percentage?.toFixed(1)}%)
            </span>
          </div>
          <p className="text-[10px] text-sky-400/80 mt-0.5">
            True Compounded XIRR: <span className="font-bold text-sky-300">{holding.xirr_percentage?.toFixed(2)}%</span> p.a.
          </p>
        </div>
      </div>

      {/* Sub-tab navigation */}
      <div className="flex items-center gap-2 pt-2 border-b border-slate-800 pb-2">
        <button
          type="button"
          onClick={() => setActiveTab('ANNUAL')}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
            activeTab === 'ANNUAL'
              ? 'bg-sky-600 text-white shadow-md shadow-sky-600/30'
              : 'bg-slate-800 text-slate-400 hover:text-slate-200'
          }`}
        >
          <Layers className="w-3.5 h-3.5 text-sky-300" />
          <span>Year-on-Year Growth & Interest Accrual (2007 – 2026)</span>
          <span className="text-[10px] bg-slate-900 px-1.5 py-0.2 rounded font-mono ml-1">
            {yearlyRecords.length} Years
          </span>
        </button>

        <button
          type="button"
          onClick={() => setActiveTab('PASSBOOK')}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
            activeTab === 'PASSBOOK'
              ? 'bg-indigo-600 text-white shadow-md shadow-indigo-600/30'
              : 'bg-slate-800 text-slate-400 hover:text-slate-200'
          }`}
        >
          <Calendar className="w-3.5 h-3.5 text-indigo-300" />
          <span>Full Passbook Ledger</span>
          <span className="text-[10px] bg-slate-900 px-1.5 py-0.2 rounded font-mono ml-1">
            {transactions.length} Entries
          </span>
        </button>
      </div>

      {/* Tab 1: Annual History */}
      {activeTab === 'ANNUAL' && (
        <div className="overflow-x-auto max-h-96 overflow-y-auto rounded-lg border border-slate-800">
          <table className="w-full text-left text-xs border-collapse">
            <thead className="bg-slate-950 text-slate-400 sticky top-0 border-b border-slate-800 uppercase text-[10px] font-semibold tracking-wider">
              <tr>
                <th className="py-2.5 px-3">Financial Year</th>
                <th className="py-2.5 px-3">Period Ended</th>
                <th className="py-2.5 px-3 text-center text-amber-400">Rate</th>
                <th className="py-2.5 px-3 text-right">Opening Balance (₹)</th>
                <th className="py-2.5 px-3 text-right">Deposits (₹)</th>
                <th className="py-2.5 px-3 text-right text-rose-400">Withdrawals (₹)</th>
                <th className="py-2.5 px-3 text-right text-emerald-400">Interest Credited (₹)</th>
                <th className="py-2.5 px-3 text-right text-slate-100">Closing Balance (₹)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono text-[11px]">
              {yearlyRecords.slice().reverse().map((yr, idx) => (
                <tr key={idx} className={`hover:bg-slate-800/40 transition ${yr.is_provisional ? 'bg-sky-950/25' : ''}`}>
                  <td className="py-2 px-3 font-sans font-bold text-slate-200">
                    <div className="flex items-center gap-1.5">
                      <span>{yr.fy}</span>
                      {yr.is_provisional && (
                        <span className="text-[9px] px-1.5 py-0.2 rounded bg-sky-500/20 text-sky-300 border border-sky-500/30 font-sans font-normal">
                          Accrued @ 7.1%
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="py-2 px-3 text-slate-400 font-sans">{yr.closing_date}</td>
                  <td className="py-2 px-3 text-center text-amber-300 font-semibold">{yr.est_rate ? `${yr.est_rate}%` : '—'}</td>
                  <td className="py-2 px-3 text-right text-slate-400">{formatCurrency(yr.opening_balance)}</td>
                  <td className="py-2 px-3 text-right text-sky-300 font-semibold">+{formatCurrency(yr.deposits)}</td>
                  <td className="py-2 px-3 text-right text-rose-400">{yr.withdrawals > 0 ? `-${formatCurrency(yr.withdrawals)}` : '—'}</td>
                  <td className="py-2 px-3 text-right text-emerald-400 font-semibold">+{formatCurrency(yr.interest_credited)}</td>
                  <td className="py-2 px-3 text-right font-bold text-slate-100">{formatCurrency(yr.closing_balance)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab 2: Passbook Ledger */}
      {activeTab === 'PASSBOOK' && (
        <div className="space-y-3">
          <div className="overflow-x-auto max-h-96 overflow-y-auto rounded-lg border border-slate-800">
            <table className="w-full text-left text-xs border-collapse">
              <thead className="bg-slate-950 text-slate-400 sticky top-0 border-b border-slate-800 uppercase text-[10px] font-semibold tracking-wider">
                <tr>
                  <th className="py-2.5 px-3">Date</th>
                  <th className="py-2.5 px-3">Transaction Type</th>
                  <th className="py-2.5 px-3">Description</th>
                  <th className="py-2.5 px-3 text-right">Debit / Credit (₹)</th>
                  <th className="py-2.5 px-3 text-right text-slate-100">Rolling Balance (₹)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-mono text-[11px]">
                {transactions.map((t, idx) => {
                  const isWdl = t.type === 'WITHDRAWAL';
                  const isInt = t.type === 'INTEREST';
                  return (
                    <tr key={idx} className={`hover:bg-slate-800/40 transition ${isWdl ? 'bg-rose-950/20' : ''}`}>
                      <td className="py-2 px-3 font-sans text-slate-300">{t.date}</td>
                      <td className="py-2 px-3 font-sans">
                        <span className={`text-[9px] font-semibold px-2 py-0.5 rounded ${
                          isWdl
                            ? 'bg-rose-500/15 text-rose-400 border border-rose-500/30'
                            : isInt
                            ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30'
                            : 'bg-sky-500/15 text-sky-400 border border-sky-500/30'
                        }`}>
                          {t.type}
                        </span>
                      </td>
                      <td className="py-2 px-3 text-slate-400 font-sans text-[11px] truncate max-w-xs">{t.description}</td>
                      <td className={`py-2 px-3 text-right font-semibold ${
                        isWdl ? 'text-rose-400' : isInt ? 'text-emerald-400' : 'text-sky-300'
                      }`}>
                        {isWdl ? `-${formatCurrency(t.amount)}` : `+${formatCurrency(t.amount)}`}
                      </td>
                      <td className="py-2 px-3 text-right font-bold text-slate-100">{formatCurrency(t.units_remaining || t.amount)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="p-3.5 rounded-xl bg-slate-950/80 border border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
            <div>
              <p className="font-semibold text-slate-200">Cumulative Statement Re-upload Supported</p>
              <p className="text-[11px] text-slate-400">
                Whenever you download an updated statement from SBI, drag and drop the PDF via "Upload Statement". It will automatically incorporate new entries and update your balance and IRR.
              </p>
            </div>
            <span className="text-[11px] font-mono font-semibold px-2.5 py-1 rounded-md bg-sky-500/15 text-sky-300 border border-sky-500/30 shrink-0">
              Current Interest Rate: 7.10% p.a.
            </span>
          </div>
        </div>
      )}
    </div>
  );
}

function SuperannuationAccordionView({ holding, currentTxnData, formatCurrency, isMasked = false }) {
  const [activeTab, setActiveTab] = useState('ANNUAL'); // 'ANNUAL' | 'MONTHLY'
  const saf = currentTxnData?.saf_details || {};
  const yearlyRecords = saf.yearly_records || [];
  const monthlyRecords = saf.current_fy_monthly || [];

  return (
    <div className="py-2 space-y-4 font-sans">
      {/* 4 Stat Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">
            Closing Corpus (as of {saf.as_of_date || holding.nav_date})
          </p>
          <p className="text-base font-bold text-amber-400 font-mono mt-1">
            {formatCurrency(saf.closing_balance || holding.current_value_inr)}
          </p>
          <p className="text-[10px] text-slate-400 mt-0.5">Policy: {isMasked ? '••••••' : saf.policy_no} • Mem: {isMasked ? '••••••' : saf.membership_id}</p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">Total Employer Contributions</p>
          <p className="text-base font-bold text-slate-100 font-mono mt-1">
            {formatCurrency(saf.total_invested || holding.invested_value)}
          </p>
          <p className="text-[10px] text-slate-400 mt-0.5">
            Emp #{saf.employee_no} • {saf.fund_manager || 'LIC'}
          </p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">Provisional FY27 Interest</p>
          <p className="text-base font-bold text-cyan-300 font-mono mt-1">
            +{formatCurrency(saf.provisional_interest || 86422)}
          </p>
          <p className="text-[10px] text-slate-400 mt-0.5">Apr–Sep 2026 Accrual</p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-amber-500/30">
          <p className="text-[10px] text-amber-400 font-semibold uppercase tracking-wider">Cumulative Interest Accrued</p>
          <div className="flex items-baseline gap-2 mt-1">
            <span className="text-base font-bold text-amber-300 font-mono">
              +{formatCurrency(saf.total_interest_earned || holding.unrealized_pnl)}
            </span>
            <span className="text-[10px] text-amber-400 font-mono font-semibold">
              (+{holding.pnl_percentage?.toFixed(1)}%)
            </span>
          </div>
          <p className="text-[10px] text-amber-400/80 mt-0.5">
            True Compounded XIRR: <span className="font-bold text-amber-300">{holding.xirr_percentage?.toFixed(2)}%</span> p.a.
          </p>
        </div>
      </div>

      {/* Sub-tab navigation */}
      <div className="flex items-center gap-2 pt-2 border-b border-slate-800 pb-2">
        <button
          type="button"
          onClick={() => setActiveTab('ANNUAL')}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
            activeTab === 'ANNUAL'
              ? 'bg-amber-600 text-white shadow-md shadow-amber-600/30'
              : 'bg-slate-800 text-slate-400 hover:text-slate-200'
          }`}
        >
          <Layers className="w-3.5 h-3.5 text-amber-300" />
          <span>Year-on-Year Growth & Interest Accrual (2003 – 2026)</span>
          <span className="text-[10px] bg-slate-900 px-1.5 py-0.2 rounded font-mono ml-1">
            {yearlyRecords.length} Years
          </span>
        </button>

        <button
          type="button"
          onClick={() => setActiveTab('MONTHLY')}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
            activeTab === 'MONTHLY'
              ? 'bg-indigo-600 text-white shadow-md shadow-indigo-600/30'
              : 'bg-slate-800 text-slate-400 hover:text-slate-200'
          }`}
        >
          <Calendar className="w-3.5 h-3.5 text-indigo-300" />
          <span>Current FY 2026-27 Monthly Ledger</span>
          <span className="text-[10px] bg-slate-900 px-1.5 py-0.2 rounded font-mono ml-1">
            {monthlyRecords.length} Months
          </span>
        </button>
      </div>

      {/* Tab 1: Annual History */}
      {activeTab === 'ANNUAL' && (
        <div className="overflow-x-auto max-h-96 overflow-y-auto rounded-lg border border-slate-800">
          <table className="w-full text-left text-xs border-collapse">
            <thead className="bg-slate-950 text-slate-400 sticky top-0 border-b border-slate-800 uppercase text-[10px] font-semibold tracking-wider">
              <tr>
                <th className="py-2.5 px-3">Financial Year</th>
                <th className="py-2.5 px-3">Period Ended</th>
                <th className="py-2.5 px-3 text-center text-amber-400">Est. Rate</th>
                <th className="py-2.5 px-3 text-right">Opening Balance (₹)</th>
                <th className="py-2.5 px-3 text-right">Annual Contribution (₹)</th>
                <th className="py-2.5 px-3 text-right text-emerald-400">Interest Credited (₹)</th>
                <th className="py-2.5 px-3 text-right text-slate-100">Closing Balance (₹)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono text-[11px]">
              {yearlyRecords.slice().reverse().map((yr, idx) => (
                <tr key={idx} className={`hover:bg-slate-800/40 transition ${yr.is_backcalculated ? 'bg-amber-950/20' : ''}`}>
                  <td className="py-2 px-3 font-sans font-bold text-slate-200">
                    <div className="flex items-center gap-1.5">
                      <span>{yr.fy}</span>
                      {yr.is_backcalculated && (
                        <span className="text-[9px] px-1.5 py-0.2 rounded bg-amber-500/20 text-amber-300 border border-amber-500/30 font-sans font-normal">
                          Back-calculated
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="py-2 px-3 text-slate-400 font-sans">{yr.closing_date}</td>
                  <td className="py-2 px-3 text-center text-amber-300 font-semibold">{yr.interest_rate ? `${yr.interest_rate}%` : '—'}</td>
                  <td className="py-2 px-3 text-right text-slate-400">{formatCurrency(yr.opening_balance)}</td>
                  <td className="py-2 px-3 text-right text-cyan-300">{formatCurrency(yr.contribution)}</td>
                  <td className="py-2 px-3 text-right text-emerald-400 font-semibold">+{formatCurrency(yr.interest_credited)}</td>
                  <td className="py-2 px-3 text-right font-bold text-slate-100">{formatCurrency(yr.closing_balance)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab 2: Monthly Ledger */}
      {activeTab === 'MONTHLY' && (
        <div className="space-y-3">
          <div className="overflow-x-auto rounded-lg border border-slate-800">
            <table className="w-full text-left text-xs border-collapse">
              <thead className="bg-slate-950 text-slate-400 border-b border-slate-800 uppercase text-[10px] font-semibold tracking-wider">
                <tr>
                  <th className="py-2.5 px-3">Month / Period</th>
                  <th className="py-2.5 px-3">Deposit Date</th>
                  <th className="py-2.5 px-3 text-right text-emerald-400">Employer Contribution (₹)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-mono text-[11px]">
                {monthlyRecords.map((m, idx) => (
                  <tr key={idx} className="hover:bg-slate-800/40 transition">
                    <td className="py-2.5 px-3 font-sans font-bold text-slate-200">{m.month}</td>
                    <td className="py-2.5 px-3 text-slate-400 font-sans">{m.date}</td>
                    <td className="py-2.5 px-3 text-right font-bold text-emerald-400">+{formatCurrency(m.contribution)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="p-3.5 rounded-xl bg-slate-950/80 border border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
            <div>
              <p className="font-semibold text-slate-200">Continuous Superannuation Statements Upload</p>
              <p className="text-[11px] text-slate-400">
                When your next monthly statement (e.g. Oct-2026.pdf) arrives, upload it via the top "Upload Statement" button. It will automatically update your closing balance, contributions, and IRR.
              </p>
            </div>
            <span className="text-[11px] font-mono font-semibold px-2.5 py-1 rounded-md bg-amber-500/15 text-amber-300 border border-amber-500/30 shrink-0">
              Provisional Interest: ₹86,422
            </span>
          </div>
        </div>
      )}
    </div>
  );
}

function EpfAccordionView({ holding, currentTxnData, formatCurrency, isMasked = false }) {
  const [activeTab, setActiveTab] = useState('ANNUAL'); // 'ANNUAL' | 'MONTHLY'
  const epf = currentTxnData?.epf_details || {};
  const yearlyRecords = epf.yearly_records || [];
  const monthlyRecords = epf.current_fy_monthly || [];

  return (
    <div className="py-2 space-y-4 font-sans">
      {/* 4 Stat Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">
            Closing Corpus (as of {epf.as_of_date || holding.nav_date})
          </p>
          <p className="text-base font-bold text-emerald-400 font-mono mt-1">
            {formatCurrency(epf.closing_balance || holding.current_value_inr)}
          </p>
          <p className="text-[10px] text-slate-400 mt-0.5">UAN: {isMasked ? '••••••••••••' : epf.uan} • PF: {isMasked ? '••••••••' : epf.pf_no}</p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">Total Employee Out-of-Pocket</p>
          <p className="text-base font-bold text-slate-100 font-mono mt-1">
            {formatCurrency((epf.total_member_contribution || 0) + (epf.total_vpf_contribution || 0))}
          </p>
          <p className="text-[10px] text-slate-400 mt-0.5">
            Member: {formatCurrency(epf.total_member_contribution)} • VPF: {formatCurrency(epf.total_vpf_contribution)}
          </p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">Total Employer Contribution</p>
          <p className="text-base font-bold text-cyan-300 font-mono mt-1">
            {formatCurrency(epf.total_company_contribution)}
          </p>
          <p className="text-[10px] text-slate-400 mt-0.5">Total Corpus Invested: {formatCurrency(epf.total_invested)}</p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-emerald-500/30">
          <p className="text-[10px] text-emerald-400 font-semibold uppercase tracking-wider">Total Cumulative Interest</p>
          <div className="flex items-baseline gap-2 mt-1">
            <span className="text-base font-bold text-emerald-300 font-mono">
              +{formatCurrency(epf.total_interest_earned)}
            </span>
            <span className="text-[10px] text-emerald-400 font-mono font-semibold">
              (+{holding.pnl_percentage?.toFixed(1)}%)
            </span>
          </div>
          <p className="text-[10px] text-emerald-600 dark:text-emerald-400 font-semibold mt-0.5">
            True Compounded XIRR: <span className="font-bold text-emerald-300">{holding.xirr_percentage?.toFixed(2)}%</span> p.a.
          </p>
        </div>
      </div>

      {/* Sub-tab navigation */}
      <div className="flex items-center gap-2 pt-2 border-b border-slate-800 pb-2">
        <button
          type="button"
          onClick={() => setActiveTab('ANNUAL')}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
            activeTab === 'ANNUAL'
              ? 'bg-emerald-600 text-white shadow-md shadow-emerald-600/30'
              : 'bg-slate-800 text-slate-400 hover:text-slate-200'
          }`}
        >
          <Layers className="w-3.5 h-3.5 text-emerald-300" />
          <span>Year-on-Year Growth & Interest Accrual (2003 – 2026)</span>
          <span className="text-[10px] bg-slate-900 px-1.5 py-0.2 rounded font-mono ml-1">
            {yearlyRecords.length} Years
          </span>
        </button>

        <button
          type="button"
          onClick={() => setActiveTab('MONTHLY')}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
            activeTab === 'MONTHLY'
              ? 'bg-indigo-600 text-white shadow-md shadow-indigo-600/30'
              : 'bg-slate-800 text-slate-400 hover:text-slate-200'
          }`}
        >
          <Calendar className="w-3.5 h-3.5 text-indigo-300" />
          <span>Current FY 2026-27 Monthly Ledger</span>
          <span className="text-[10px] bg-slate-900 px-1.5 py-0.2 rounded font-mono ml-1">
            {monthlyRecords.length} Months
          </span>
        </button>
      </div>

      {/* Tab 1: Annual 24-Year Growth Table */}
      {activeTab === 'ANNUAL' && (
        <div className="overflow-x-auto max-h-96 overflow-y-auto rounded-lg border border-slate-800">
          <table className="w-full text-left text-xs border-collapse">
            <thead className="bg-slate-950 text-slate-400 sticky top-0 border-b border-slate-800 uppercase text-[10px] font-semibold tracking-wider">
              <tr>
                <th className="py-2.5 px-3">Financial Year</th>
                <th className="py-2.5 px-3">Closing Date</th>
                <th className="py-2.5 px-3 text-center text-amber-400">Interest Rate</th>
                <th className="py-2.5 px-3 text-right">Member Share (₹)</th>
                <th className="py-2.5 px-3 text-right">VPF Share (₹)</th>
                <th className="py-2.5 px-3 text-right">Employer Share (₹)</th>
                <th className="py-2.5 px-3 text-right">Total Contributed (₹)</th>
                <th className="py-2.5 px-3 text-right text-emerald-400">Interest Credited (₹)</th>
                <th className="py-2.5 px-3 text-right text-slate-100">Closing Balance (₹)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono text-[11px]">
              {yearlyRecords.slice().reverse().map((yr, idx) => (
                <tr key={idx} className={`hover:bg-slate-800/40 transition ${yr.is_provisional ? 'bg-sky-950/25' : ''}`}>
                  <td className="py-2 px-3 font-sans font-bold text-slate-200">
                    <div className="flex items-center gap-1.5">
                      <span>{yr.fy}</span>
                      {yr.is_provisional && (
                        <span className="text-[9px] px-1.5 py-0.2 rounded bg-sky-500/20 text-sky-300 border border-sky-500/30 font-sans font-normal">
                          Accrued @ 7.1%
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="py-2 px-3 text-slate-400 font-sans">{yr.closing_date}</td>
                  <td className="py-2 px-3 text-center text-amber-300 font-semibold">{yr.interest_rate ? `${yr.interest_rate}%` : '—'}</td>
                  <td className="py-2 px-3 text-right text-slate-300">{formatCurrency(yr.member_contribution)}</td>
                  <td className="py-2 px-3 text-right text-slate-400">{formatCurrency(yr.vpf_contribution)}</td>
                  <td className="py-2 px-3 text-right text-cyan-300">{formatCurrency(yr.company_contribution)}</td>
                  <td className="py-2 px-3 text-right font-semibold text-slate-200">{formatCurrency(yr.total_year_contribution)}</td>
                  <td className="py-2 px-3 text-right text-emerald-400 font-semibold">+{formatCurrency(yr.interest_credited)}</td>
                  <td className="py-2 px-3 text-right font-bold text-slate-100">{formatCurrency(yr.closing_balance)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab 2: Current FY 2026-27 Monthly Ledger Table */}
      {activeTab === 'MONTHLY' && (
        <div className="space-y-3">
          <div className="overflow-x-auto rounded-lg border border-slate-800">
            <table className="w-full text-left text-xs border-collapse">
              <thead className="bg-slate-950 text-slate-400 border-b border-slate-800 uppercase text-[10px] font-semibold tracking-wider">
                <tr>
                  <th className="py-2.5 px-3">Month / Period</th>
                  <th className="py-2.5 px-3">Deposit Date</th>
                  <th className="py-2.5 px-3 text-right">Member Deduction (₹)</th>
                  <th className="py-2.5 px-3 text-right">Employer Share (₹)</th>
                  <th className="py-2.5 px-3 text-right">EPS Pension (₹)</th>
                  <th className="py-2.5 px-3 text-right text-emerald-400">Total Monthly Deposit (₹)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-mono text-[11px]">
                {monthlyRecords.map((m, idx) => (
                  <tr key={idx} className="hover:bg-slate-800/40 transition">
                    <td className="py-2.5 px-3 font-sans font-bold text-slate-200">{m.month}</td>
                    <td className="py-2.5 px-3 text-slate-400 font-sans">{m.date}</td>
                    <td className="py-2.5 px-3 text-right text-slate-300">{formatCurrency(m.member_contribution)}</td>
                    <td className="py-2.5 px-3 text-right text-cyan-300">{formatCurrency(m.company_contribution)}</td>
                    <td className="py-2.5 px-3 text-right text-slate-400">{formatCurrency(m.pension_contribution)}</td>
                    <td className="py-2.5 px-3 text-right font-bold text-emerald-400">+{formatCurrency(m.total_contribution)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="p-3.5 rounded-xl bg-slate-950/80 border border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
            <div>
              <p className="font-semibold text-slate-200">Continuous Monthly Statements Upload</p>
              <p className="text-[11px] text-slate-400">
                When your next monthly statement (e.g. Oct -26.pdf) arrives, simply upload it via the top "Upload Statement" button. It will automatically update your closing balance, contributions, and IRR.
              </p>
            </div>
            <span className="text-[11px] font-mono font-semibold px-2.5 py-1 rounded-md bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 shrink-0">
              Provisional Interest: 8.25% p.a.
            </span>
          </div>
        </div>
      )}
    </div>
  );
}

function NpsAccordionView({ holding, currentTxnData, formatCurrency, onOpenEditUnits, isMasked = false }) {
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedYear, setSelectedYear] = useState('ALL');
  const [selectedType, setSelectedType] = useState('ALL'); // 'ALL' | 'CONTRIBUTION' | 'FEE'
  const [currentPage, setCurrentPage] = useState(1);
  const pageSize = 25;

  const transactions = currentTxnData?.transactions || [];

  // Extract available years
  const availableYears = useMemo(() => {
    const yrs = new Set();
    transactions.forEach((t) => {
      const match = (t.date || '').match(/\b(20\d\d)\b/);
      if (match) yrs.add(match[1]);
    });
    return Array.from(yrs).sort().reverse();
  }, [transactions]);

  // Filter transactions
  const filteredTxns = useMemo(() => {
    return transactions.filter((t) => {
      const desc = (t.description || t.type || '').toLowerCase();
      const dt = (t.date || '').toLowerCase();
      const matchesSearch = !searchTerm || desc.includes(searchTerm.toLowerCase()) || dt.includes(searchTerm.toLowerCase());
      
      const yearMatch = (t.date || '').match(/\b(20\d\d)\b/);
      const yr = yearMatch ? yearMatch[1] : '';
      const matchesYear = selectedYear === 'ALL' || yr === selectedYear;

      const isFee = t.status === 'FEE' || (t.amount || 0) < 0 || desc.includes('billing') || desc.includes('charge');
      const matchesType =
        selectedType === 'ALL'
          ? true
          : selectedType === 'CONTRIBUTION'
          ? !isFee
          : isFee;

      return matchesSearch && matchesYear && matchesType;
    });
  }, [transactions, searchTerm, selectedYear, selectedType]);

  const totalPages = Math.ceil(filteredTxns.length / pageSize) || 1;
  const paginatedTxns = useMemo(() => {
    const start = (currentPage - 1) * pageSize;
    return filteredTxns.slice(start, start + pageSize);
  }, [filteredTxns, currentPage, pageSize]);

  return (
    <div className="py-2 space-y-4 font-sans">
      {/* 4 Stat Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">
            Current Valuation ({holding.nav_date ? `as of ${holding.nav_date}` : 'Live NAV'})
          </p>
          <p className="text-base font-bold text-teal-400 font-mono mt-1">
            {formatCurrency(currentTxnData?.total_current_value || holding.current_value_inr)}
          </p>
          <p className="text-[10px] text-slate-400 mt-0.5">
            NAV: ₹{Number(holding.current_price || 0).toFixed(4)} • {holding.amc || 'Protean CRA'}
          </p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">Total Contributed Cost</p>
          <p className="text-base font-bold text-slate-100 font-mono mt-1">
            {formatCurrency(currentTxnData?.total_cost || holding.invested_value)}
          </p>
          <p className="text-[10px] text-slate-400 mt-0.5">
            {isMasked ? 'PRAN: ••••••••' : holding.source_account}
          </p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800">
          <div className="flex items-center justify-between">
            <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">Accumulated Units</p>
            {onOpenEditUnits && !isMasked && (
              <button
                type="button"
                onClick={onOpenEditUnits}
                className="p-1 rounded bg-slate-800 hover:bg-slate-700 text-teal-300 transition cursor-pointer"
                title="Edit / Adjust Units"
              >
                <Edit3 className="w-3 h-3" />
              </button>
            )}
          </div>
          <div className="flex items-baseline gap-2 mt-1">
            <p className="text-base font-bold text-slate-100 font-mono">
              {isMasked ? '••••••' : Number(holding.quantity || 0).toLocaleString('en-IN', { maximumFractionDigits: 4 })}
            </p>
            {holding.is_quantity_overridden && (
              <span className="text-[9px] px-1 py-0.2 rounded bg-amber-500/20 text-amber-300 border border-amber-500/30 font-sans">
                Edited
              </span>
            )}
          </div>
          <p className="text-[10px] text-slate-400 mt-0.5">
            Statement Base: {isMasked ? '•••••• units' : `${Number(holding.statement_quantity || holding.quantity).toLocaleString('en-IN', { maximumFractionDigits: 4 })} units`}
          </p>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-950 border border-teal-500/30">
          <p className="text-[10px] text-teal-400 font-semibold uppercase tracking-wider">Cumulative Gain & XIRR</p>
          <div className="flex items-baseline gap-2 mt-1">
            <span className="text-base font-bold text-emerald-400 font-mono">
              +{formatCurrency(holding.unrealized_pnl)}
            </span>
            <span className="text-[10px] text-emerald-400 font-mono font-semibold">
              (+{holding.pnl_percentage?.toFixed(1)}%)
            </span>
          </div>
          <p className="text-[10px] text-teal-300/90 mt-0.5">
            Lifetime Inception XIRR: <span className="font-bold text-teal-200">{holding.xirr_percentage?.toFixed(2)}%</span> p.a.
          </p>
        </div>
      </div>

      {/* Sub-header & Controls */}
      <div className="bg-slate-950/70 p-3 rounded-xl border border-slate-800/80 flex flex-col md:flex-row md:items-center justify-between gap-3">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-xs font-bold text-slate-200 flex items-center gap-1.5">
            <Layers className="w-3.5 h-3.5 text-teal-400" />
            Historical Transaction Ledger ({filteredTxns.length} of {transactions.length} Txns)
          </span>
          <span className="text-[10px] px-2 py-0.5 rounded bg-teal-500/15 text-teal-300 border border-teal-500/30">
            Protean CRA Verified
          </span>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          {/* Year selector */}
          <div className="flex items-center gap-1 bg-slate-900 border border-slate-800 rounded-lg p-1">
            <span className="text-[10px] text-slate-400 px-1 font-semibold uppercase">Year:</span>
            <select
              value={selectedYear}
              onChange={(e) => {
                setSelectedYear(e.target.value);
                setCurrentPage(1);
              }}
              className="bg-slate-950 text-slate-200 text-xs px-2 py-1 rounded border border-slate-800 focus:outline-none focus:border-teal-500 font-mono cursor-pointer"
            >
              <option value="ALL">All Years ({availableYears.length})</option>
              {availableYears.map((yr) => (
                <option key={yr} value={yr}>{yr}</option>
              ))}
            </select>
          </div>

          {/* Type filter */}
          <div className="flex items-center bg-slate-900 border border-slate-800 rounded-lg p-0.5 text-xs">
            {['ALL', 'CONTRIBUTION', 'FEE'].map((type) => (
              <button
                key={type}
                type="button"
                onClick={() => {
                  setSelectedType(type);
                  setCurrentPage(1);
                }}
                className={`px-2 py-1 rounded text-[11px] font-semibold transition cursor-pointer ${
                  selectedType === type
                    ? 'bg-teal-600 text-white shadow'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {type === 'ALL' ? 'All' : type === 'CONTRIBUTION' ? 'Contributions' : 'Fees & Charges'}
              </button>
            ))}
          </div>

          {/* Search box */}
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Filter transactions..."
              value={searchTerm}
              onChange={(e) => {
                setSearchTerm(e.target.value);
                setCurrentPage(1);
              }}
              className="bg-slate-950 text-slate-200 text-xs pl-8 pr-3 py-1.5 rounded-lg border border-slate-800 focus:outline-none focus:border-teal-500 w-36 sm:w-44 font-sans"
            />
          </div>
        </div>
      </div>

      {/* Transaction Table */}
      <div className="overflow-x-auto max-h-96 overflow-y-auto rounded-xl border border-slate-800 shadow-inner">
        <table className="w-full text-left text-xs border-collapse">
          <thead className="bg-slate-950 text-slate-400 sticky top-0 border-b border-slate-800 uppercase text-[10px] font-semibold tracking-wider z-10">
            <tr>
              <th className="py-2.5 px-3">Date</th>
              <th className="py-2.5 px-3">Transaction Description</th>
              <th className="py-2.5 px-3 text-right">Amount (₹)</th>
              <th className="py-2.5 px-3 text-right">NAV</th>
              <th className="py-2.5 px-3 text-right">Units</th>
              <th className="py-2.5 px-3 text-right">Cumulative Balance</th>
              <th className="py-2.5 px-3 text-right">Current Value</th>
              <th className="py-2.5 px-3 text-right">Notional Gain</th>
              <th className="py-2.5 px-3 text-center">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60 font-mono">
            {paginatedTxns.length === 0 ? (
              <tr>
                <td colSpan={9} className="py-8 text-center text-slate-500 font-sans">
                  No transactions match the selected filters.
                </td>
              </tr>
            ) : (
              paginatedTxns.map((t, idx) => {
                const isFee = t.status === 'FEE' || (t.amount || 0) < 0 || (t.type || '').toLowerCase().includes('billing');
                const unitsNum = Number(t.units || 0);
                const amtNum = Number(t.amount || 0);
                const navNum = Number(t.nav || 0);
                const balNum = Number(t.balance_units || 0);
                const curValNum = Number(t.current_value || 0);
                const pnlNum = Number(t.pnl || 0);

                return (
                  <tr key={`${t.date}-${idx}`} className="hover:bg-slate-800/40 transition">
                    <td className="py-2 px-3 text-slate-300 shrink-0 whitespace-nowrap">{t.date}</td>
                    <td className="py-2 px-3 font-sans max-w-xs truncate" title={t.type}>
                      <span className="text-slate-200">{t.type}</span>
                    </td>
                    <td className={`py-2 px-3 text-right font-bold ${isFee ? 'text-rose-400' : 'text-slate-100'}`}>
                      {isFee ? '-' : ''}{formatCurrency(Math.abs(amtNum))}
                    </td>
                    <td className="py-2 px-3 text-right text-cyan-300 font-mono">
                      {navNum > 0 ? `₹${navNum.toFixed(4)}` : '-'}
                    </td>
                    <td className={`py-2 px-3 text-right font-bold ${unitsNum < 0 ? 'text-rose-400' : 'text-emerald-400'}`}>
                      {unitsNum > 0 ? '+' : ''}{unitsNum.toFixed(4)}
                    </td>
                    <td className="py-2 px-3 text-right text-slate-300">
                      {balNum > 0 ? balNum.toLocaleString('en-IN', { minimumFractionDigits: 4, maximumFractionDigits: 4 }) : '-'}
                    </td>
                    <td className="py-2 px-3 text-right text-slate-200">
                      {curValNum > 0 ? formatCurrency(curValNum) : '-'}
                    </td>
                    <td className="py-2 px-3 text-right font-semibold">
                      {pnlNum > 0 ? (
                        <span className="text-emerald-400">+{formatCurrency(pnlNum)}</span>
                      ) : pnlNum < 0 ? (
                        <span className="text-rose-400">{formatCurrency(pnlNum)}</span>
                      ) : (
                        <span className="text-slate-500">-</span>
                      )}
                    </td>
                    <td className="py-2 px-3 text-center font-sans">
                      <span className={`text-[9px] font-semibold px-2 py-0.5 rounded border ${
                        isFee
                          ? 'bg-rose-950/60 text-rose-300 border-rose-800/40'
                          : 'bg-emerald-950/60 text-emerald-300 border-emerald-800/40'
                      }`}>
                        {isFee ? 'CHARGES' : 'CONTRIBUTION'}
                      </span>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination Footer */}
      {totalPages > 1 && (
        <div className="flex items-center justify-between text-xs text-slate-400 pt-1">
          <span>
            Showing {(currentPage - 1) * pageSize + 1} to {Math.min(currentPage * pageSize, filteredTxns.length)} of {filteredTxns.length} transactions
          </span>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={currentPage === 1}
              onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
              className="px-2.5 py-1 rounded bg-slate-900 hover:bg-slate-800 text-slate-300 disabled:opacity-40 disabled:cursor-not-allowed border border-slate-800 cursor-pointer"
            >
              Prev
            </button>
            <span className="px-2 font-mono text-slate-300">
              Page {currentPage} of {totalPages}
            </span>
            <button
              type="button"
              disabled={currentPage === totalPages}
              onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
              className="px-2.5 py-1 rounded bg-slate-900 hover:bg-slate-800 text-slate-300 disabled:opacity-40 disabled:cursor-not-allowed border border-slate-800 cursor-pointer"
            >
              Next
            </button>
          </div>
        </div>
      )}

      {/* Footer Info */}
      <div className="p-3.5 rounded-xl bg-slate-950/80 border border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
        <div>
          <p className="font-semibold text-slate-200">National Pension System • Protean CRA Lifecycle Ledger</p>
          <p className="text-[11px] text-slate-400">
            Ingested from 16 annual CRA transaction statements (2010 – 2026). Units reflect exact scheme ledger with daily NAV updates from npsnav.in.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {onOpenEditUnits && (
            <button
              type="button"
              onClick={onOpenEditUnits}
              className="px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-500 text-white font-semibold shadow transition cursor-pointer flex items-center gap-1.5 shrink-0"
            >
              <Edit3 className="w-3.5 h-3.5" />
              <span>Adjust Units</span>
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

export default function HoldingsTable({ holdings = [], familySummary = null, onPortfolioUpdate, isMasked = false }) {
  const { authFetch, user } = useAuth();
  const {
    members,
    defaultOwner,
    maskHoldingName: ctxMaskHoldingName,
    maskSourceAccount: ctxMaskSourceAccount,
    maskSymbol: ctxMaskSymbol,
  } = useTenant();

  const maskHoldingName = ctxMaskHoldingName;
  const maskSourceAccount = ctxMaskSourceAccount;
  const maskSymbol = ctxMaskSymbol;

  const MEMBER_BADGE_CLASSES = [
    'bg-slate-800 text-slate-300 border-slate-700',
    'bg-rose-500/15 text-rose-300 border-rose-500/30',
    'bg-teal-500/15 text-teal-300 border-teal-500/30',
    'bg-amber-500/15 text-amber-300 border-amber-500/30',
    'bg-indigo-500/15 text-indigo-300 border-indigo-500/30',
    'bg-purple-500/15 text-purple-300 border-purple-500/30',
  ];

  const dynamicMembers = useMemo(() => {
    const byId = new Map();
    const order = [];
    (members || []).forEach((m) => {
      if (m?.display_name && !byId.has(m.display_name)) {
        byId.set(m.display_name, {
          id: m.display_name,
          label: m.display_name,
          icon: m.avatar_icon || (m.relationship_tag === 'child' ? '🐣' : '👤'),
          tag: m.relationship_tag || 'member',
        });
        order.push(m.display_name);
      }
    });
    if (familySummary) {
      Object.keys(familySummary).forEach((name) => {
        if (name && !byId.has(name)) {
          byId.set(name, { id: name, label: name, icon: '👤', tag: 'member' });
          order.push(name);
        }
      });
    }
    holdings.forEach((h) => {
      const o = h.owner || defaultOwner || 'Primary';
      if (!byId.has(o)) {
        byId.set(o, { id: o, label: o, icon: '👤', tag: 'member' });
        order.push(o);
      }
    });
    const allowedOwners = user?.allowed_owners || ['*'];
    const isScopedUser = Boolean(user && !allowedOwners.includes('*'));
    const allowedSet = new Set(allowedOwners.map((o) => String(o).toLowerCase().trim()));
    const visibleKeys = isScopedUser
      ? order.filter((k) => allowedSet.has(String(k).toLowerCase().trim()))
      : order;

    return visibleKeys.map((k, idx) => ({
      ...byId.get(k),
      badgeClass: MEMBER_BADGE_CLASSES[idx % MEMBER_BADGE_CLASSES.length],
    }));
  }, [members, familySummary, holdings, defaultOwner, user]);

  const getMemberMeta = (ownerName) => {
    const resolved = ownerName || defaultOwner || 'Primary';
    return (
      dynamicMembers.find((m) => m.id === resolved) || {
        id: resolved,
        label: resolved,
        icon: '👤',
        badgeClass: MEMBER_BADGE_CLASSES[0],
      }
    );
  };

  // Cash / Liquid Savings Editing Modal State
  const [editingCashHolding, setEditingCashHolding] = useState(null);
  const [editCashAmountValue, setEditCashAmountValue] = useState('');
  const [editCashRateValue, setEditCashRateValue] = useState('2.5');
  const [isSavingCash, setIsSavingCash] = useState(false);
  const [cashSaveError, setCashSaveError] = useState('');

  const openEditCashModal = (holding) => {
    setEditingCashHolding(holding);
    setEditCashAmountValue(holding.quantity ? String(holding.quantity) : '');
    setEditCashRateValue('2.5');
    setCashSaveError('');
  };

  const handleSaveCashAmount = async (e) => {
    if (e) e.preventDefault();
    if (!editingCashHolding) return;
    const val = parseFloat(editCashAmountValue);
    const rate = parseFloat(editCashRateValue);
    if (isNaN(val) || val < 0) {
      setCashSaveError('Please enter a valid positive savings amount.');
      return;
    }
    setIsSavingCash(true);
    setCashSaveError('');
    try {
      const fetchFn = authFetch || fetch;
      const res = await fetchFn('/api/cash/update', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          amount: val,
          annual_rate: isNaN(rate) ? 2.5 : rate,
          invested_amount: val,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Failed to update cash amount');
      }
      const data = await res.json();
      if (onPortfolioUpdate && data.portfolio) {
        onPortfolioUpdate(data.portfolio);
      }
      setEditingCashHolding(null);
    } catch (err) {
      setCashSaveError(err.message || 'Error saving cash amount');
    } finally {
      setIsSavingCash(false);
    }
  };
  // LTP Refresh State
  const [isRefreshingLtp, setIsRefreshingLtp] = useState(false);
  const [refreshSuccess, setRefreshSuccess] = useState(false);

  const handleRefreshQuotes = async () => {
    setIsRefreshingLtp(true);
    try {
      const res = await authFetch('/api/portfolio/refresh-quotes', { method: 'POST' });
      if (res.ok) {
        const updated = await res.json();
        if (onPortfolioUpdate) {
          onPortfolioUpdate(updated);
        }
        setRefreshSuccess(true);
        setTimeout(() => setRefreshSuccess(false), 2500);
      }
    } catch (err) {
      console.error('Failed to refresh market quotes:', err);
    } finally {
      setIsRefreshingLtp(false);
    }
  };

  // NPS Unit Editing Modal State
  const [editingNpsHolding, setEditingNpsHolding] = useState(null);
  const [editNpsUnitsValue, setEditNpsUnitsValue] = useState('');
  const [isSavingNpsUnits, setIsSavingNpsUnits] = useState(false);
  const [npsSaveError, setNpsSaveError] = useState('');

  const openEditNpsModal = (holding) => {
    setEditingNpsHolding(holding);
    setEditNpsUnitsValue(holding.quantity ? String(holding.quantity) : '');
    setNpsSaveError('');
  };

  const handleSaveNpsUnits = async (e) => {
    if (e) e.preventDefault();
    if (!editingNpsHolding) return;
    const unitsNum = parseFloat(editNpsUnitsValue);
    if (isNaN(unitsNum) || unitsNum <= 0) {
      setNpsSaveError('Please enter a valid positive unit value.');
      return;
    }
    setIsSavingNpsUnits(true);
    setNpsSaveError('');
    try {
      const res = await authFetch('/api/nps/update-units', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          holding_id: editingNpsHolding.holding_id,
          units: unitsNum,
        }),
      });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to update units');
      }
      const data = await res.json();
      if (onPortfolioUpdate && data.portfolio) {
        onPortfolioUpdate(data.portfolio);
      }
      setEditingNpsHolding(null);
    } catch (err) {
      setNpsSaveError(err.message || 'Error saving units');
    } finally {
      setIsSavingNpsUnits(false);
    }
  };

  const handleResetNpsUnits = async () => {
    if (!editingNpsHolding) return;
    setIsSavingNpsUnits(true);
    setNpsSaveError('');
    try {
      const res = await authFetch('/api/nps/reset-units', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          holding_id: editingNpsHolding.holding_id,
        }),
      });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to reset units');
      }
      const data = await res.json();
      if (onPortfolioUpdate && data.portfolio) {
        onPortfolioUpdate(data.portfolio);
      }
      setEditingNpsHolding(null);
    } catch (err) {
      setNpsSaveError(err.message || 'Error resetting units');
    } finally {
      setIsSavingNpsUnits(false);
    }
  };

  // REIT / InvIT Payouts State
  const [reitActiveTabs, setReitActiveTabs] = useState({}); // holding_id -> 'PAYOUTS' | 'TRADES'
  const [reitPayoutsData, setReitPayoutsData] = useState({});
  const [editingPayout, setEditingPayout] = useState(null);
  const [addingPayoutSymbol, setAddingPayoutSymbol] = useState(null);
  const [payoutForm, setPayoutForm] = useState({ date: '', amount: '', units: '', description: '' });
  const [payoutFormError, setPayoutFormError] = useState('');
  const [isSavingPayout, setIsSavingPayout] = useState(false);

  const fetchReitPayouts = async (symClean) => {
    try {
      const res = await authFetch(`/api/reit/payouts?symbol=${encodeURIComponent(symClean)}`);
      if (res.ok) {
        const d = await res.json();
        setReitPayoutsData((prev) => ({ ...prev, [symClean]: d }));
      }
    } catch (e) {
      console.error('Error fetching REIT payouts:', e);
    }
  };

  const openEditPayoutModal = (payout) => {
    setEditingPayout(payout);
    setPayoutForm({
      date: payout.date || '',
      amount: String(payout.amount ?? ''),
      units: String(payout.units ?? ''),
      description: payout.description || '',
    });
    setPayoutFormError('');
  };

  const openAddPayoutModal = (symbol, defaultUnits) => {
    const symClean = symbol.replace(/-RR|-IV|\.NS/g, '').trim().toUpperCase();
    setAddingPayoutSymbol(symClean);
    setPayoutForm({
      date: new Date().toISOString().split('T')[0],
      amount: '',
      units: defaultUnits ? String(defaultUnits) : '',
      description: 'Quarterly Distribution',
    });
    setPayoutFormError('');
  };

  const handleSavePayout = async (e) => {
    if (e) e.preventDefault();
    if (!editingPayout) return;
    const amt = parseFloat(payoutForm.amount);
    const units = parseFloat(payoutForm.units);
    if (isNaN(amt) || amt < 0) {
      setPayoutFormError('Please enter a valid payout amount.');
      return;
    }
    setIsSavingPayout(true);
    setPayoutFormError('');
    try {
      const res = await authFetch('/api/reit/payouts/update', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          payout_id: editingPayout.id,
          amount: amt,
          units: !isNaN(units) ? units : undefined,
          is_included: true,
        }),
      });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to update payout');
      }
      const data = await res.json();
      if (onPortfolioUpdate && data.portfolio) {
        onPortfolioUpdate(data.portfolio);
      }
      await fetchReitPayouts(editingPayout.symbol);
      setEditingPayout(null);
    } catch (err) {
      setPayoutFormError(err.message || 'Error updating payout');
    } finally {
      setIsSavingPayout(false);
    }
  };

  const handleAddPayout = async (e) => {
    if (e) e.preventDefault();
    if (!addingPayoutSymbol) return;
    const amt = parseFloat(payoutForm.amount);
    const units = parseFloat(payoutForm.units);
    if (!payoutForm.date || isNaN(amt) || amt < 0 || isNaN(units) || units < 0) {
      setPayoutFormError('Please enter valid date, units, and amount.');
      return;
    }
    setIsSavingPayout(true);
    setPayoutFormError('');
    try {
      const res = await authFetch('/api/reit/payouts/add', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          symbol: addingPayoutSymbol,
          date: payoutForm.date,
          amount: amt,
          units: units,
          description: payoutForm.description || 'Quarterly Distribution',
        }),
      });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to add payout');
      }
      const data = await res.json();
      if (onPortfolioUpdate && data.portfolio) {
        onPortfolioUpdate(data.portfolio);
      }
      await fetchReitPayouts(addingPayoutSymbol);
      setAddingPayoutSymbol(null);
    } catch (err) {
      setPayoutFormError(err.message || 'Error adding payout');
    } finally {
      setIsSavingPayout(false);
    }
  };

  const handleDeletePayout = async (payout) => {
    if (!window.confirm(`Delete payout of ₹${payout.amount} on ${payout.date}?`)) return;
    try {
      const res = await authFetch('/api/reit/payouts/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ payout_id: payout.id }),
      });
      if (res.ok) {
        const data = await res.json();
        if (onPortfolioUpdate && data.portfolio) {
          onPortfolioUpdate(data.portfolio);
        }
        await fetchReitPayouts(payout.symbol);
      }
    } catch (err) {
      console.error('Failed to delete payout:', err);
    }
  };

  const handleResetPayouts = async (symbol) => {
    const symClean = symbol.replace(/-RR|-IV|\.NS/g, '').trim().toUpperCase();
    if (!window.confirm(`Reset payouts for ${symClean} back to the auto-calculated corporate action baseline?`)) return;
    try {
      const res = await authFetch('/api/reit/payouts/reset', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ symbol: symClean }),
      });
      if (res.ok) {
        const data = await res.json();
        if (onPortfolioUpdate && data.portfolio) {
          onPortfolioUpdate(data.portfolio);
        }
        await fetchReitPayouts(symClean);
      }
    } catch (err) {
      console.error('Failed to reset payouts:', err);
    }
  };

  const [selectedFamilyMember, setSelectedFamilyMember] = useState('ALL');

  const familyHoldings = useMemo(() => {
    if (selectedFamilyMember === 'ALL') return holdings;
    return holdings.filter((h) => (h.owner || defaultOwner || 'Primary') === selectedFamilyMember);
  }, [holdings, selectedFamilyMember, defaultOwner]);

  const [searchTerm, setSearchTerm] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('ALL');
  const [globalSubFilter, setGlobalSubFilter] = useState('ALL');
  const isGlobalTab = selectedCategory === 'GLOBAL_OVERSEAS';

  // Dynamic layout decision: If Global tab has > 3 active route buttons (e.g. Primary / All Family),
  // place route buttons across full top line and metrics on next line.
  // If 3 or fewer (e.g. Member with only All Global & International MF), keep side-by-side on single row.
  const visibleGlobalRoutesCount = useMemo(() => {
    if (!isGlobalTab) return 0;
    return GLOBAL_SUB_TABS.filter((sub) => {
      if (sub.id === 'ALL') return true;
      return familyHoldings.some((h) => getGlobalCategory(h) === sub.id);
    }).length;
  }, [isGlobalTab, familyHoldings]);

  const isMultiLineBanner = isGlobalTab && visibleGlobalRoutesCount > 3;

  // If the currently selected category or global sub-filter has 0 holdings for the active family member, auto-fallback to 'ALL'
  useEffect(() => {
    if (selectedCategory !== 'ALL') {
      const count = selectedCategory === 'GLOBAL_OVERSEAS'
        ? familyHoldings.filter((h) => getGlobalCategory(h) !== null).length
        : selectedCategory === 'ETF'
        ? familyHoldings.filter((h) => h.asset_class === 'ETF' && getGlobalCategory(h) === null).length
        : selectedCategory === 'EQUITY'
        ? familyHoldings.filter((h) => h.asset_class === 'EQUITY' && getGlobalCategory(h) === null).length
        : selectedCategory === 'REIT_INVIT'
        ? familyHoldings.filter((h) => h.asset_class === 'REIT_INVIT' && getGlobalCategory(h) === null).length
        : selectedCategory === 'DOMESTIC_MF'
        ? familyHoldings.filter((h) => h.asset_class === 'DOMESTIC_MF' && getGlobalCategory(h) === null).length
        : familyHoldings.filter((h) => h.asset_class === selectedCategory).length;
      if (count === 0) {
        setSelectedCategory('ALL');
      }
    }
  }, [familyHoldings, selectedCategory]);

  useEffect(() => {
    if (globalSubFilter !== 'ALL') {
      const subCount = familyHoldings.filter((h) => matchesGlobalSubTab(h, globalSubFilter)).length;
      if (subCount === 0) {
        setGlobalSubFilter('ALL');
      }
    }
  }, [familyHoldings, globalSubFilter]);

  const activeCategoryHoldings = useMemo(() => {
    return familyHoldings.filter((h) => {
      if (selectedCategory === 'ALL') {
        return true;
      }
      if (selectedCategory === 'GLOBAL_OVERSEAS') {
        return matchesGlobalSubTab(h, globalSubFilter);
      }
      if (selectedCategory === 'ETF') {
        return h.asset_class === 'ETF' && getGlobalCategory(h) === null;
      }
      if (selectedCategory === 'EQUITY') {
        return h.asset_class === 'EQUITY' && getGlobalCategory(h) === null;
      }
      if (selectedCategory === 'REIT_INVIT') {
        return h.asset_class === 'REIT_INVIT' && getGlobalCategory(h) === null;
      }
      if (selectedCategory === 'DOMESTIC_MF') {
        return h.asset_class === 'DOMESTIC_MF' && getGlobalCategory(h) === null;
      }
      return h.asset_class === selectedCategory && getGlobalCategory(h) === null;
    });
  }, [familyHoldings, selectedCategory, globalSubFilter]);

  const activeCategoryStats = useMemo(() => {
    const currentVal = activeCategoryHoldings.reduce((s, h) => s + (h.current_value_inr || 0), 0);
    const investedVal = activeCategoryHoldings.reduce((s, h) => s + (h.invested_value || 0), 0);
    const currentValUsd = activeCategoryHoldings.reduce((s, h) => s + (h.current_value_usd || 0), 0);
    const investedValUsd = activeCategoryHoldings.reduce((s, h) => s + (h.invested_value_usd || 0), 0);
    const pnl = currentVal - investedVal;
    const pnlPct = investedVal > 0 ? (pnl / investedVal) * 100 : 0;

    // 1-Day Aggregate Change
    let dayChangeVal = 0;
    let dayChangeValUsd = 0;
    activeCategoryHoldings.forEach((h) => {
      const forex = (h.currency === 'USD') ? (h.forex_rate || (h.current_value_usd ? (h.current_value_inr / h.current_value_usd) : 95.2)) : 1.0;
      if (h.day_change !== null && h.day_change !== undefined && h.quantity) {
        const nativeChg = h.day_change * h.quantity;
        dayChangeVal += (nativeChg * forex);
        if (h.currency === 'USD') dayChangeValUsd += nativeChg;
      } else if (h.day_change_percentage !== null && h.day_change_percentage !== undefined && h.current_value_inr) {
        const prevInr = h.current_value_inr / (1 + (h.day_change_percentage / 100));
        const diffInr = h.current_value_inr - prevInr;
        dayChangeVal += diffInr;
        if (h.currency === 'USD' && h.current_value_usd) {
          const prevUsd = h.current_value_usd / (1 + (h.day_change_percentage / 100));
          dayChangeValUsd += (h.current_value_usd - prevUsd);
        }
      }
    });

    const prevVal = currentVal - dayChangeVal;
    const dayChangePct = prevVal > 0 ? (dayChangeVal / prevVal) * 100 : 0;

    return {
      count: activeCategoryHoldings.length,
      currentVal,
      investedVal,
      currentValUsd,
      investedValUsd,
      pnl,
      pnlPct,
      dayChangeVal,
      dayChangePct,
      dayChangeValUsd,
    };
  }, [activeCategoryHoldings]);

  // Backward compatibility alias
  const globalStats = activeCategoryStats;
  const [sortField, setSortField] = useState('current_value_inr');
  const [sortDirection, setSortDirection] = useState('desc'); // 'asc' or 'desc'
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(15); // 10, 15, 25, or 'ALL'

  // Expandable row state (Ledgers for CAMS MFs & Upstox/Dhan holdings)
  const [expandedHoldingId, setExpandedHoldingId] = useState(null);
  const [transactionsData, setTransactionsData] = useState({});
  const [loadingTxns, setLoadingTxns] = useState(false);
  const [syncingDhanOwner, setSyncingDhanOwner] = useState(null);

  const handleSyncDhanTrades = async (holding) => {
    if (!holding?.owner) return;
    setSyncingDhanOwner(holding.owner);
    try {
      const res = await authFetch(`/api/dhan/sync-trades?owner=${encodeURIComponent(holding.owner)}`, {
        method: 'POST',
      });
      if (res.ok) {
        const queryCandidates = [
          holding.holding_id,
          holding.isin,
          holding.symbol,
          holding.name,
        ].filter(Boolean);
        for (const q of queryCandidates) {
          try {
            const txRes = await authFetch(`/api/holding/transactions?identifier=${encodeURIComponent(q)}&_t=${Date.now()}`);
            if (txRes.ok) {
              const d = await txRes.json();
              if (d && Array.isArray(d.transactions)) {
                setTransactionsData((prev) => ({ ...prev, [holding.holding_id]: d }));
                break;
              }
            }
          } catch (e) {
            // continue
          }
        }
      }
    } catch (err) {
      console.error('Failed to sync Dhan trades:', err);
    } finally {
      setSyncingDhanOwner(null);
    }
  };
  const [txnYearFilter, setTxnYearFilter] = useState('ALL');
  const [txnTypeFilter, setTxnTypeFilter] = useState('ALL'); // 'ALL' | 'BUY' | 'SOLD'
  const [txnPage, setTxnPage] = useState(1);
  const TXN_PAGE_SIZE = 15;

  const isReitTab = selectedCategory === 'REIT_INVIT';

  const reitStats = useMemo(() => {
    const reits = familyHoldings.filter((h) => h.asset_class === 'REIT_INVIT' && getGlobalCategory(h) === null);
    const totalPayout = reits.reduce((s, h) => s + (h.total_payout_inr || 0), 0);
    const totalInvested = reits.reduce((s, h) => s + (h.invested_value || 0), 0);
    const totalCurrentVal = reits.reduce((s, h) => s + (h.current_value_inr || 0), 0);
    const totalCapitalGain = totalCurrentVal - totalInvested;
    const totalReturnWithPayout = totalCapitalGain + totalPayout;
    const yieldOnCost = totalInvested > 0 ? (totalPayout / totalInvested) * 100 : 0;
    return {
      count: reits.length,
      totalPayout,
      totalInvested,
      totalCurrentVal,
      totalCapitalGain,
      totalReturnWithPayout,
      yieldOnCost,
    };
  }, [familyHoldings]);

  const handleSort = (field) => {
    if (sortField === field) {
      setSortDirection(sortDirection === 'asc' ? 'desc' : 'asc');
    } else {
      setSortField(field);
      setSortDirection('desc');
    }
    setCurrentPage(1);
  };

  const toggleExpandHolding = async (holding) => {
    if (expandedHoldingId === holding.holding_id) {
      setExpandedHoldingId(null);
      return;
    }
    setExpandedHoldingId(holding.holding_id);
    setTxnYearFilter('ALL');
    setTxnTypeFilter('ALL');
    setTxnPage(1);

    if (holding.asset_class === 'REIT_INVIT') {
      const symClean = (holding.symbol || '').replace(/-RR|-IV|\.NS/g, '').trim().toUpperCase();
      if (!reitPayoutsData[symClean]) {
        fetchReitPayouts(symClean);
      }
    }

    if (!transactionsData[holding.holding_id]) {
      setLoadingTxns(true);
      try {
        const sym = holding.symbol || '';
        const cleanName = (holding.name || holding.symbol || '').split(' [')[0].trim();
        const isin = holding.isin || '';

        // Extract folio if available
        let folioParam = '';
        if (holding.source_account && holding.source_account.includes('Folio:')) {
          const match = holding.source_account.match(/Folio:\s*([^)]+)/i);
          if (match) folioParam = match[1].trim();
        } else if (holding.holding_id && holding.holding_id.startsWith('MF:') && holding.holding_id.split(':').length >= 3) {
          folioParam = holding.holding_id.split(':').slice(2).join(':').trim();
        }

        // Query candidates in order of priority based on source
        const isNPS = holding.source === 'NPS' || holding.asset_class === 'NPS' || (holding.holding_id && holding.holding_id.includes('NPS'));
        const isMF = holding.source === 'CAMS' || holding.source === 'KFINTECH';
        const isInsurance = holding.source === 'INSURANCE' || holding.symbol === 'INSURANCE_PORTFOLIO' || (holding.holding_id && holding.holding_id.includes('INSURANCE'));
        const isCash = holding.source === 'CASH' || holding.symbol === 'CASH_SAVINGS' || (holding.holding_id && holding.holding_id.includes('CASH'));
        const isGratuity = holding.source === 'GRATUITY' || holding.symbol === 'GRATUITY_TCS' || (holding.holding_id && holding.holding_id.includes('GRATUITY'));
        const isPPF = holding.source === 'PPF' || holding.symbol?.startsWith('PPF') || (holding.holding_id && holding.holding_id.includes('PPF'));
        const isSAF = holding.source === 'SUPERANNUATION' || holding.symbol === 'SAF_TCS' || (holding.holding_id && holding.holding_id.includes('SAF'));
        const isEPF = holding.source === 'EPF' || holding.symbol === 'EPF_TCS' || (holding.holding_id && holding.holding_id.includes('EPF'));
        const queryCandidates = isNPS
          ? [holding.holding_id, isin, sym, 'NPS']
          : isInsurance
          ? ['INSURANCE_PORTFOLIO', holding.holding_id, 'INSURANCE']
          : isCash
          ? ['CASH_SAVINGS', holding.holding_id, 'CASH']
          : isGratuity
          ? ['GRATUITY_TCS', holding.holding_id, 'GRATUITY']
          : isPPF
          ? [holding.holding_id, holding.symbol, 'PPF']
          : isSAF
          ? ['SAF_TCS', holding.holding_id, 'SUPERANNUATION']
          : isEPF
          ? ['EPF_TCS', sym, holding.holding_id]
          : isMF
          ? [holding.holding_id, cleanName, sym, isin]
          : holding.source === 'DHAN'
          ? [holding.holding_id, isin, sym, cleanName]
          : [holding.holding_id, sym, cleanName, isin];

        let fetchedData = null;
        for (const q of queryCandidates) {
          if (!q) continue;
          try {
            const url = folioParam
              ? `/api/holding/transactions?identifier=${encodeURIComponent(q)}&folio=${encodeURIComponent(folioParam)}`
              : `/api/holding/transactions?identifier=${encodeURIComponent(q)}`;
            const res = await authFetch(url);
            if (res.ok) {
              const d = await res.json();
              if (d && Array.isArray(d.transactions)) {
                fetchedData = d;
                if (d.transactions.length > 0) {
                  break;
                }
              }
            }
          } catch (e) {
            // continue fallback
          }
        }
        if (fetchedData) {
          setTransactionsData((prev) => ({ ...prev, [holding.holding_id]: fetchedData }));
        }
      } catch (err) {
        console.error('Failed to load holding transactions:', err);
      } finally {
        setLoadingTxns(false);
      }
    }
  };

  const filteredHoldings = useMemo(() => {
    return familyHoldings
      .filter((h) => {
        const matchesSearch =
          h.symbol.toLowerCase().includes(searchTerm.toLowerCase()) ||
          (h.name && h.name.toLowerCase().includes(searchTerm.toLowerCase())) ||
          (h.amc && h.amc.toLowerCase().includes(searchTerm.toLowerCase()));
        let matchesCategory = false;
        if (selectedCategory === 'ALL') {
          matchesCategory = true;
        } else if (selectedCategory === 'GLOBAL_OVERSEAS') {
          matchesCategory = matchesGlobalSubTab(h, globalSubFilter);
        } else if (selectedCategory === 'ETF') {
          matchesCategory = (h.asset_class === 'ETF' && getGlobalCategory(h) === null);
        } else if (selectedCategory === 'EQUITY') {
          matchesCategory = (h.asset_class === 'EQUITY' && getGlobalCategory(h) === null);
        } else if (selectedCategory === 'REIT_INVIT') {
          matchesCategory = (h.asset_class === 'REIT_INVIT' && getGlobalCategory(h) === null);
        } else if (selectedCategory === 'DOMESTIC_MF') {
          matchesCategory = (h.asset_class === 'DOMESTIC_MF' && getGlobalCategory(h) === null);
        } else {
          matchesCategory = (h.asset_class === selectedCategory && getGlobalCategory(h) === null);
        }

        return matchesSearch && matchesCategory;
      })
      .sort((a, b) => {
        let aVal = a[sortField];
        let bVal = b[sortField];

        if (typeof aVal === 'string') {
          return sortDirection === 'asc'
            ? aVal.localeCompare(bVal)
            : bVal.localeCompare(aVal);
        }

        aVal = aVal || 0;
        bVal = bVal || 0;
        return sortDirection === 'asc' ? aVal - bVal : bVal - aVal;
      });
  }, [familyHoldings, searchTerm, selectedCategory, globalSubFilter, sortField, sortDirection]);

  // Paginated slice
  const totalPages = pageSize === 'ALL' ? 1 : Math.ceil(filteredHoldings.length / pageSize) || 1;
  const paginatedHoldings = useMemo(() => {
    if (pageSize === 'ALL') return filteredHoldings;
    const start = (currentPage - 1) * pageSize;
    return filteredHoldings.slice(start, start + pageSize);
  }, [filteredHoldings, currentPage, pageSize]);

  const formatCurrency = (val) => {
    if (isMasked) return '₹••••••';
    return new Intl.NumberFormat('en-IN', {
      style: 'currency',
      currency: 'INR',
      maximumFractionDigits: 2,
    }).format(val || 0);
  };

  const getSortIcon = (field) => {
    if (sortField !== field) return <ArrowUpDown className="w-3.5 h-3.5 text-slate-500" />;
    return sortDirection === 'asc' ? (
      <ArrowUp className="w-3.5 h-3.5 text-cyan-400" />
    ) : (
      <ArrowDown className="w-3.5 h-3.5 text-cyan-400" />
    );
  };

  const isSingleScopedMember = Boolean(
    user && !(user.allowed_owners || ['*']).includes('*') && dynamicMembers.length <= 1
  );

  return (
    <div className="bg-slate-900/80 border border-slate-800 rounded-xl shadow-lg overflow-hidden flex flex-col">
      {/* Top-Level Family Member Switcher Pill Bar */}
      {!isSingleScopedMember && (
      <div className="px-4 sm:px-5 py-3 border-b border-slate-800 bg-slate-950/70 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-1.5 flex-wrap">
          <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider mr-1 flex items-center gap-1">
            <span>Portfolio Member:</span>
          </span>
          {[
            { id: 'ALL', label: 'All Family', icon: '👨‍👩‍👦' },
            ...dynamicMembers,
          ].map((m) => {
            const count = m.id === 'ALL'
              ? holdings.length
              : holdings.filter((h) => (h.owner || defaultOwner || 'Primary') === m.id).length;
            const val = m.id === 'ALL'
              ? holdings.reduce((s, h) => s + (h.current_value_inr || 0), 0)
              : holdings.filter((h) => (h.owner || defaultOwner || 'Primary') === m.id).reduce((s, h) => s + (h.current_value_inr || 0), 0);
            const isSelected = selectedFamilyMember === m.id;

            return (
              <button
                key={m.id}
                onClick={() => {
                  setSelectedFamilyMember(m.id);
                  setCurrentPage(1);
                }}
                className={`px-3 py-1.5 rounded-lg text-xs transition cursor-pointer flex items-center gap-2 border ${
                  isSelected
                    ? 'bg-gradient-to-r from-indigo-600 to-cyan-600 text-white border-cyan-400/50 shadow-sm shadow-cyan-500/20 font-bold'
                    : 'bg-slate-900 text-slate-400 hover:text-slate-200 border-slate-800 hover:border-slate-700 font-medium'
                }`}
              >
                <span>{m.icon} {maskMemberName(m.label, isMasked)}</span>
                <span className={`text-[10px] px-1.5 py-0.2 rounded font-mono ${
                  isSelected ? 'bg-black/30 text-white' : 'bg-slate-800 text-slate-400'
                }`}>
                  {isMasked ? '•••' : count}
                </span>
                {val > 0 && (
                  <span className={`text-[10px] font-mono hidden sm:inline ${
                    isSelected ? 'text-cyan-100 font-semibold' : 'text-slate-500'
                  }`}>
                    {isMasked ? '₹••••' : `₹${(val / 100000).toFixed(1)}L`}
                  </span>
                )}
              </button>
            );
          })}
        </div>
        {selectedFamilyMember !== 'ALL' && (
          <div className="flex items-center gap-2 text-xs">
            <span className="text-slate-400">Filtered to:</span>
            <span className="font-bold text-cyan-400 font-mono">{maskMemberName(selectedFamilyMember, isMasked)}</span>
            <button
              onClick={() => setSelectedFamilyMember('ALL')}
              className="text-[11px] text-slate-500 hover:text-slate-300 underline cursor-pointer ml-1"
            >
              Reset to All
            </button>
          </div>
        )}
      </div>
      )}

      {/* Table Header Controls */}
      <div className="p-4 sm:p-5 border-b border-slate-800 flex flex-col xl:flex-row items-stretch xl:items-center justify-between gap-4">
        {/* Left Section: Title & Left-Aligned Category Filter Pills */}
        <div className="flex flex-wrap items-center gap-3 sm:gap-4 flex-1 min-w-0">
          <div className="shrink-0">
            <h2 className="text-sm font-bold text-slate-100 uppercase tracking-wider flex items-center gap-2">
              Holdings Portfolio
              <span className="text-xs bg-slate-800 text-slate-300 px-2 py-0.5 rounded-full font-mono">
                {isMasked ? '•••' : filteredHoldings.length}
              </span>
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">Aggregated multi-asset positions with holding XIRR</p>
          </div>

          {/* Category Filter Pills (Left-aligned) */}
          <div className="flex items-center bg-slate-950 p-1 rounded-lg border border-slate-800 text-xs flex-wrap gap-1">
            {CATEGORY_TABS.map((tab) => {
              const count = tab.id === 'ALL'
                ? familyHoldings.length
                : tab.id === 'GLOBAL_OVERSEAS'
                ? familyHoldings.filter((h) => getGlobalCategory(h) !== null).length
                : tab.id === 'ETF'
                ? familyHoldings.filter((h) => h.asset_class === 'ETF' && getGlobalCategory(h) === null).length
                : tab.id === 'EQUITY'
                ? familyHoldings.filter((h) => h.asset_class === 'EQUITY' && getGlobalCategory(h) === null).length
                : tab.id === 'REIT_INVIT'
                ? familyHoldings.filter((h) => h.asset_class === 'REIT_INVIT' && getGlobalCategory(h) === null).length
                : tab.id === 'DOMESTIC_MF'
                ? familyHoldings.filter((h) => h.asset_class === 'DOMESTIC_MF' && getGlobalCategory(h) === null).length
                : familyHoldings.filter((h) => h.asset_class === tab.id).length;

              // Hide empty categories dynamically (keep 'ALL')
              if (tab.id !== 'ALL' && count === 0) {
                return null;
              }

              return (
                <button
                  key={tab.id}
                  onClick={() => {
                    setSelectedCategory(tab.id);
                    setCurrentPage(1);
                    if (tab.id !== 'GLOBAL_OVERSEAS') {
                      setGlobalSubFilter('ALL');
                    }
                  }}
                  className={`px-2.5 py-1 rounded-md transition font-medium cursor-pointer flex items-center gap-1.5 ${
                    selectedCategory === tab.id
                      ? 'bg-indigo-600 text-white shadow-sm font-semibold'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <span>{tab.label}</span>
                  <span
                    className={`text-[10px] px-1 py-0.2 rounded font-mono ${
                      selectedCategory === tab.id
                        ? 'bg-indigo-700/80 text-white'
                        : 'bg-slate-900 text-slate-500'
                    }`}
                  >
                    {isMasked ? '•••' : count}
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Right Section: Search Bar (Right-aligned) */}
        <div className="relative shrink-0 sm:self-auto self-stretch">
          <Search className="w-4 h-4 text-slate-500 absolute left-3 top-2.5" />
          <input
            type="text"
            placeholder="Search symbol, fund, AMC..."
            value={searchTerm}
            onChange={(e) => {
              setSearchTerm(e.target.value);
              setCurrentPage(1);
            }}
            className="bg-slate-950 border border-slate-800 rounded-lg pl-9 pr-4 py-1.5 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 w-full sm:w-56 transition"
          />
        </div>
      </div>

      {/* Category Summary & Sub-Filters Banner for All Categories and Members */}
      <div className={`mx-4 sm:mx-6 mb-3 p-3.5 rounded-xl bg-indigo-950/40 border border-indigo-500/30 flex font-sans ${isMultiLineBanner ? "flex-col gap-3" : "flex-col md:flex-row items-stretch md:items-center justify-between gap-4"}`}>
        {isGlobalTab ? (
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] font-bold text-indigo-300 uppercase tracking-wider mr-1 flex items-center gap-1.5">
              <Globe className="w-3.5 h-3.5 text-indigo-400 shrink-0" />
              <span>Route:</span>
            </span>
            {GLOBAL_SUB_TABS.map((sub) => {
              const subCount = familyHoldings.filter((h) => matchesGlobalSubTab(h, sub.id)).length;

              // Hide empty global sub-routes dynamically (keep 'ALL')
              if (sub.id !== 'ALL' && subCount === 0) {
                return null;
              }

              const isActive = globalSubFilter === sub.id;
              return (
                <button
                  key={sub.id}
                  onClick={() => {
                    setGlobalSubFilter(sub.id);
                    setCurrentPage(1);
                  }}
                  className={`px-2.5 py-1 rounded-lg text-xs transition cursor-pointer flex items-center gap-1.5 ${
                    isActive
                      ? 'bg-indigo-600 text-white font-semibold shadow-md shadow-indigo-900/50'
                      : 'bg-slate-900/90 text-slate-300 hover:text-white hover:bg-slate-800 border border-slate-700/60'
                  }`}
                >
                  <span>{sub.label}</span>
                  <span
                    className={`text-[10px] px-1.5 py-0.2 rounded font-mono ${
                      isActive ? 'bg-indigo-700/80 text-white' : 'bg-slate-950 text-slate-400'
                    }`}
                  >
                    {isMasked ? '•••' : subCount}
                  </span>
                </button>
              );
            })}
          </div>
        ) : (
          <div className="flex items-center gap-2.5 text-xs flex-wrap">
            <div className="flex items-center gap-2 font-semibold text-indigo-200">
              <span className="w-2 h-2 rounded-full bg-indigo-400 shadow-[0_0_8px_rgba(129,140,248,0.8)]"></span>
              <span className="font-bold uppercase tracking-wider text-[11px] text-indigo-300">
                {CATEGORY_TABS.find((t) => t.id === selectedCategory)?.label || 'All Assets'}
              </span>
              <span className="text-slate-500">•</span>
              <span className="text-slate-300 font-medium">
                {selectedFamilyMember === 'ALL'
                  ? (isSingleScopedMember ? maskMemberName(dynamicMembers[0]?.label || user?.name || 'My Portfolio', isMasked) : 'All Family')
                  : maskMemberName(selectedFamilyMember, isMasked)}
              </span>
            </div>
            <span className="text-[10px] px-2 py-0.5 rounded-full bg-slate-900/90 text-indigo-300 border border-slate-700/80 font-mono">
              {isMasked ? '••• holdings' : `${activeCategoryStats.count} ${activeCategoryStats.count === 1 ? 'holding' : 'holdings'}`}
            </span>
          </div>
        )}

        {/* Quick Metrics Bar (Valuation, Cost & P&L) */}
        <div className={`flex flex-wrap items-center gap-4 text-xs font-mono bg-slate-950/70 px-3 py-1.5 rounded-lg border border-slate-800 ${isMultiLineBanner ? "self-start" : "self-start md:self-auto"}`}>
          <div>
            <span className="text-[10px] text-slate-500 uppercase tracking-wider mr-1.5">Valuation:</span>
            <span className="font-bold text-indigo-300">
              {formatCurrency(activeCategoryStats.currentVal)}
            </span>
            {activeCategoryStats.currentValUsd > 0 && isGlobalTab && (
              <span className="text-[11px] text-indigo-400/90 ml-1">
                (${activeCategoryStats.currentValUsd.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })})
              </span>
            )}
          </div>
          <div>
            <span className="text-[10px] text-slate-500 uppercase tracking-wider mr-1.5">Cost:</span>
            <span className="text-slate-300">
              {formatCurrency(activeCategoryStats.investedVal)}
            </span>
          </div>
          <div>
            <span className="text-[10px] text-slate-500 uppercase tracking-wider mr-1.5">P&L:</span>
            <span className={`font-bold ${activeCategoryStats.pnl >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
              {activeCategoryStats.pnl >= 0 ? '+' : ''}{formatCurrency(activeCategoryStats.pnl)} ({activeCategoryStats.pnlPct >= 0 ? '+' : ''}{activeCategoryStats.pnlPct.toFixed(1)}%)
            </span>
          </div>
          <div>
            <span className="text-[10px] text-slate-500 uppercase tracking-wider mr-1.5">1D:</span>
            <span className={`font-bold ${activeCategoryStats.dayChangeVal >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
              {activeCategoryStats.dayChangeVal >= 0 ? '▲ +' : '▼ -'}{formatCurrency(Math.abs(activeCategoryStats.dayChangeVal))} ({activeCategoryStats.dayChangePct >= 0 ? '+' : ''}{activeCategoryStats.dayChangePct.toFixed(2)}%)
            </span>
            {activeCategoryStats.dayChangeValUsd !== 0 && isGlobalTab && (
              <span className={`text-[11px] ml-1 font-semibold ${activeCategoryStats.dayChangeValUsd >= 0 ? 'text-emerald-400/90' : 'text-rose-400/90'}`}>
                (${activeCategoryStats.dayChangeValUsd >= 0 ? '+' : ''}{activeCategoryStats.dayChangeValUsd.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })})
              </span>
            )}
          </div>
        </div>
      </div>

      {/* REIT / InvIT Helper Notice for International REITs */}
      {isReitTab && (
        <div className="mx-4 sm:mx-6 mb-3 px-3.5 py-2.5 rounded-xl bg-indigo-950/40 border border-indigo-500/30 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs font-sans">
          <div className="flex items-center gap-2.5 text-indigo-200">
            <Globe className="w-4 h-4 text-indigo-400 shrink-0" />
            <span>
              Looking for International Real Estate? <strong>PGIM Global Select</strong>, <strong>Kotak International REIT</strong>, and <strong>DPYA</strong> (in <strong>INDmoney IFSC</strong> &amp; <strong>Paasa IBKR</strong>) are in the <strong>Global &amp; Overseas → International REIT</strong> section.
            </span>
          </div>
          <button
            onClick={() => {
              setSelectedCategory('GLOBAL_OVERSEAS');
              setGlobalSubFilter('INT_REIT');
              setCurrentPage(1);
            }}
            className="px-3 py-1 rounded-lg bg-indigo-600 text-white font-semibold hover:bg-indigo-500 transition shadow-sm text-xs shrink-0 self-start sm:self-auto cursor-pointer"
          >
            View International REITs →
          </button>
        </div>
      )}

      {/* REIT / InvIT Cumulative Cash Distribution Banner */}
      {isReitTab && (
        <div className="mx-4 sm:mx-6 mb-3 p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/25 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-lg bg-emerald-500/20 border border-emerald-500/30 flex items-center justify-center text-emerald-300 shrink-0">
              <Coins className="w-5 h-5 text-emerald-400" />
            </div>
            <div>
              <div className="text-xs font-bold text-emerald-200 uppercase tracking-wide">
                Cumulative REIT & InvIT Cash Distributions
              </div>
              <div className="text-[11px] text-emerald-400/80">
                Quarterly dividends & return of capital credited directly to your bank account
              </div>
            </div>
          </div>
          <div className="flex items-center gap-6">
            <div className="text-right">
              <div className="text-[10px] text-slate-400 uppercase tracking-wider font-semibold">Total Cash Received</div>
              <div className="text-sm font-bold font-mono text-emerald-400">
                +{formatCurrency(reitStats.totalPayout)}
              </div>
            </div>
            <div className="text-right">
              <div className="text-[10px] text-slate-400 uppercase tracking-wider font-semibold">Cash Yield on Cost</div>
              <div className="text-sm font-bold font-mono text-emerald-400">
                +{reitStats.yieldOnCost.toFixed(2)}%
              </div>
            </div>
            <div className="text-right">
              <div className="text-[10px] text-slate-400 uppercase tracking-wider font-semibold">Total Gain (Capital + Payouts)</div>
              <div className="text-sm font-bold font-mono text-cyan-300">
                +{formatCurrency(reitStats.totalReturnWithPayout)}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Table Content */}
      <div className="overflow-x-auto flex-1">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-950/70 border-b border-slate-800 text-slate-400 uppercase font-semibold">
            <tr>
              <th
                onClick={() => handleSort('symbol')}
                className="py-3 px-4 cursor-pointer hover:text-slate-200"
              >
                <div className="flex items-center gap-1.5">
                  Asset / Scheme {getSortIcon('symbol')}
                </div>
              </th>
              <th className="py-3 px-4">Source</th>
              <th
                onClick={() => handleSort('quantity')}
                className="py-3 px-4 text-right cursor-pointer hover:text-slate-200"
              >
                <div className="flex items-center justify-end gap-1.5">
                  Qty {getSortIcon('quantity')}
                </div>
              </th>
              <th className="py-3 px-4 text-right">Avg Price</th>
              <th className="py-3 px-4 text-right">
                <div className="flex items-center justify-end gap-1.5">
                  <div
                    onClick={() => handleSort('day_change_percentage')}
                    className="flex items-center gap-1 cursor-pointer hover:text-slate-200 transition"
                    title="Sort by 1-Day Price Change %"
                  >
                    <span>LTP</span>
                    <span className="text-[10px] text-slate-400 font-sans font-normal">(1D)</span>
                    {getSortIcon('day_change_percentage')}
                  </div>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      handleRefreshQuotes();
                    }}
                    disabled={isRefreshingLtp}
                    title="Refresh live market quotes (US Equities, ETFs, UCITS & NAVs)"
                    className={`p-1 rounded-md transition cursor-pointer flex items-center justify-center ${
                      isRefreshingLtp
                        ? 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 shadow-sm'
                        : refreshSuccess
                        ? 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/40'
                        : 'bg-slate-800 hover:bg-slate-700 text-slate-400 hover:text-cyan-300 border border-slate-700/80 shadow-sm'
                    }`}
                  >
                    <RefreshCw className={`w-3 h-3 ${isRefreshingLtp ? 'animate-spin text-cyan-400' : refreshSuccess ? 'text-emerald-400' : ''}`} />
                  </button>
                </div>
              </th>
              <th
                onClick={() => handleSort('invested_value')}
                className="py-3 px-4 text-right cursor-pointer hover:text-slate-200"
              >
                <div className="flex items-center justify-end gap-1.5">
                  Invested {getSortIcon('invested_value')}
                </div>
              </th>
              <th
                onClick={() => handleSort('current_value_inr')}
                className="py-3 px-4 text-right cursor-pointer hover:text-slate-200"
              >
                <div className="flex items-center justify-end gap-1.5">
                  Current Value {getSortIcon('current_value_inr')}
                </div>
              </th>
              {isReitTab && (
                <th
                  onClick={() => handleSort('total_payout_inr')}
                  className="py-3 px-4 text-right cursor-pointer hover:text-slate-200"
                >
                  <div className="flex items-center justify-end gap-1.5 text-emerald-400">
                    Total Payout {getSortIcon('total_payout_inr')}
                  </div>
                </th>
              )}
              <th
                onClick={() => handleSort('pnl_percentage')}
                className="py-3 px-4 text-right cursor-pointer hover:text-slate-200"
              >
                <div className="flex items-center justify-end gap-1.5">
                  P&L (%) {getSortIcon('pnl_percentage')}
                </div>
              </th>
              <th
                onClick={() => handleSort('xirr_percentage')}
                className="py-3 px-4 text-right cursor-pointer hover:text-slate-200"
              >
                <div className="flex items-center justify-end gap-1.5">
                  XIRR (%) {getSortIcon('xirr_percentage')}
                </div>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60 font-mono">
            {paginatedHoldings.map((h) => {
              const isProfit = (h.unrealized_pnl || 0) >= 0;
              const canExpand = isExpandableHolding(h);
              const hasUpstox = hasUpstoxHistory(h);
              const isExpanded = expandedHoldingId === h.holding_id;
              const currentTxnData = transactionsData[h.holding_id];

              return (
                <React.Fragment key={h.holding_id}>
                  <tr
                    className={`transition ${
                      canExpand ? 'cursor-pointer hover:bg-indigo-950/20' : 'hover:bg-slate-800/40'
                    } ${isExpanded ? 'bg-indigo-950/30 border-l-2 border-indigo-500' : ''}`}
                    onClick={() => {
                      if (canExpand) toggleExpandHolding(h);
                    }}
                  >
                    <td className="py-3 px-4 font-sans max-w-xs md:max-w-sm lg:max-w-md">
                      <div className="font-bold text-slate-100 flex items-center gap-1.5 flex-wrap">
                        <span className="truncate" title={maskHoldingName(h.name || h.symbol, isMasked)}>{maskHoldingName(h.name || h.symbol, isMasked)}</span>
                        <span className="text-[10px] font-medium px-1.5 py-0.2 rounded bg-slate-800 text-slate-400 shrink-0">
                          {getGlobalCategory(h) === 'INT_ETF'
                            ? 'INTERNATIONAL ETF'
                            : isInternationalReit(h)
                            ? 'INTERNATIONAL REIT'
                            : h.asset_class?.replace('_', ' ')}
                        </span>
                        {h.amc && (
                          <span className="text-[10px] font-medium px-1.5 py-0.2 rounded bg-amber-500/10 text-amber-400 border border-amber-500/20 shrink-0">
                            {maskAmc(h.amc, isMasked)}
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-2 mt-0.5">
                        {h.symbol && h.symbol !== h.name && (
                          <span className="text-[10px] text-slate-400 font-mono font-medium">
                            {maskSymbol(h.symbol, isMasked)}
                          </span>
                        )}
                        {h.source_account && h.source_account !== 'Primary' && (
                          <span className="text-[10px] text-slate-500 font-mono truncate" title={maskSourceAccount(h.source_account, isMasked)}>
                            • {maskSourceAccount(h.source_account, isMasked)}
                          </span>
                        )}
                        {(() => {
                          const ownerMeta = getMemberMeta(h.owner);
                          return (
                            <span className={`text-[9px] font-semibold px-1.5 py-0.2 rounded border font-mono shrink-0 ${ownerMeta.badgeClass}`}>
                              {ownerMeta.icon} {maskMemberName(ownerMeta.label, isMasked)}
                            </span>
                          );
                        })()}
                      </div>

                      {/* View Transactions Button */}
                      {canExpand && (
                        <div className="mt-2 flex items-center gap-2 flex-wrap">
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              toggleExpandHolding(h);
                            }}
                            className={`flex items-center gap-1.5 text-[11px] font-sans font-semibold px-2.5 py-1 rounded-md transition shadow-sm cursor-pointer ${
                              isExpanded
                                ? 'bg-indigo-600 text-white'
                                : 'bg-indigo-500/15 hover:bg-indigo-500/25 text-indigo-300 border border-indigo-500/30'
                            }`}
                          >
                            <span>{isExpanded ? '▲ Hide Transactions' : '▼ View Transactions & Tax P&L'}</span>
                            {currentTxnData?.total_transactions ? (
                              <span className="text-[9px] bg-indigo-700/80 text-white px-1.5 py-0.2 rounded font-mono">
                                {currentTxnData.total_transactions} txns
                              </span>
                            ) : null}
                          </button>
                          {h.source === 'ZERODHA' ? (
                            <span className="text-[9px] font-medium px-1.5 py-0.5 rounded bg-cyan-500/15 text-cyan-300 border border-cyan-500/30 font-mono">
                              Zerodha Tradebook
                            </span>
                          ) : hasUpstox ? (
                            <span className="text-[9px] font-medium px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/30 font-mono">
                              Upstox History
                            </span>
                          ) : (h.source === 'CAMS' || h.source === 'KFINTECH') ? (
                            <span className="text-[9px] font-medium px-1.5 py-0.5 rounded bg-purple-500/15 text-purple-300 border border-purple-500/30 font-mono">
                              eCAS Statement
                            </span>
                          ) : h.source === 'DHAN' ? (
                            <span className="text-[9px] font-medium px-1.5 py-0.5 rounded bg-blue-500/15 text-blue-300 border border-blue-500/30 font-mono">
                              Dhan Demat
                            </span>
                          ) : h.source === 'NPS' ? (
                            <span className="text-[9px] font-medium px-1.5 py-0.5 rounded bg-teal-500/15 text-teal-300 border border-teal-500/30 font-mono">
                              Protean CRA (NPS)
                            </span>
                          ) : h.source === 'EPF' ? (
                            <span className="text-[9px] font-medium px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 font-mono">
                              {isMasked ? 'PF Trust (Annual + Monthly)' : `${maskSourceAccount(h.amc || 'EPF Trust', false)} (Annual + Monthly)`}
                            </span>
                          ) : (h.source === 'SUPERANNUATION' || h.symbol === 'SAF_TCS') ? (
                            <span className="text-[9px] font-medium px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/30 font-mono">
                              {isMasked ? 'Superannuation (Policy #••••••)' : (h.source_account || 'Employer Superannuation Fund')}
                            </span>
                          ) : (h.source === 'PPF' || h.symbol?.startsWith('PPF')) ? (
                            <span className="text-[9px] font-medium px-1.5 py-0.5 rounded bg-sky-500/15 text-sky-300 border border-sky-500/30 font-mono">
                              {maskSourceAccount(h.source_account, isMasked) || (h.holding_id ? `PPF (A/C #${isMasked ? '••••••••' : h.holding_id.split(':').slice(-1)[0]})` : 'PPF')}
                            </span>
                          ) : (h.source === 'GRATUITY' || h.symbol === 'GRATUITY_TCS') ? (
                            <span className="text-[9px] font-medium px-1.5 py-0.5 rounded bg-violet-500/15 text-violet-300 border border-violet-500/30 font-mono">
                              {isMasked ? 'Gratuity Trust (Vested)' : `${h.amc || 'Employer Gratuity Trust'} (Vested)`}
                            </span>
                          ) : (h.source === 'INSURANCE' || h.symbol === 'INSURANCE_PORTFOLIO') ? (
                            <span className="text-[9px] font-medium px-1.5 py-0.5 rounded bg-teal-500/15 text-teal-300 border border-teal-500/30 font-mono">
                              LIC, Tata & Max Life (6.0% Bonus)
                            </span>
                          ) : (h.source === 'CASH' || h.symbol === 'CASH_SAVINGS') ? (
                            <span className="text-[9px] font-medium px-1.5 py-0.5 rounded bg-blue-500/15 text-blue-300 border border-blue-500/30 font-mono">
                              Bank Savings (2.5% p.a.)
                            </span>
                          ) : h.source === 'INDMONEY' ? (
                            <span className="text-[9px] font-medium px-1.5 py-0.5 rounded bg-indigo-500/15 text-indigo-300 border border-indigo-500/30 font-mono">
                              {h.symbol.startsWith('LSE~') ? 'INDmoney IFSC (LSE)' : h.symbol === 'INDMONEY_USD_WALLET' ? 'INDmoney USD Wallet' : 'INDmoney US (Alpaca)'}
                            </span>
                          ) : (h.source === 'PAASA' || h.source === 'PAISA') ? (
                            <span className="text-[9px] font-medium px-1.5 py-0.5 rounded bg-indigo-500/15 text-indigo-300 border border-indigo-500/30 font-mono">
                              {h.symbol === 'PAASA_USD_WALLET' ? 'Paasa IBKR USD Cash' : 'Paasa UCITS (IBKR)'}
                            </span>
                          ) : null}
                          {getGlobalCategory(h) === 'INT_ETF' && (
                            <span className="text-[9px] font-medium px-1.5 py-0.5 rounded bg-teal-500/15 text-teal-300 border border-teal-500/30 font-mono">
                              International ETF
                            </span>
                          )}
                          {isInternationalReit(h) && (
                            <span className="text-[9px] font-medium px-1.5 py-0.5 rounded bg-pink-500/15 text-pink-300 border border-pink-500/30 font-mono">
                              {(h.source === 'PAASA' || h.source === 'PAISA' || h.symbol?.startsWith('LSE~'))
                                ? 'International REIT (UCITS)'
                                : 'International REIT FoF'}
                            </span>
                          )}
                        </div>
                      )}
                    </td>

                    <td className="py-3 px-4 font-sans">
                      <span className={`text-[11px] font-semibold px-2 py-0.5 rounded ${
                        h.source === 'NPS'
                          ? 'bg-teal-950/70 text-teal-400 border border-teal-800/40'
                          : h.source === 'EPF'
                          ? 'bg-emerald-950/70 text-emerald-300 border border-emerald-800/40'
                          : h.source === 'SUPERANNUATION'
                          ? 'bg-amber-950/70 text-amber-300 border border-amber-800/40'
                          : h.source === 'PPF'
                          ? 'bg-sky-950/70 text-sky-300 border border-sky-800/40'
                          : h.source === 'GRATUITY'
                          ? 'bg-violet-950/70 text-violet-300 border border-violet-800/40'
                          : h.source === 'INSURANCE'
                          ? 'bg-teal-950/70 text-teal-300 border border-teal-800/40'
                          : h.source === 'CASH'
                          ? 'bg-blue-950/70 text-blue-300 border border-blue-800/40'
                          : (h.source === 'PAASA' || h.source === 'PAISA' || h.source === 'INDMONEY')
                          ? 'bg-indigo-950/70 text-indigo-300 border border-indigo-800/40'
                          : 'bg-cyan-950/60 text-cyan-400 border border-cyan-800/40'
                      }`}>
                        {h.source}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-right text-slate-300">
                      {h.source === 'NPS' || h.asset_class === 'NPS' ? (
                        <div className="flex items-center justify-end gap-1.5">
                          <div className="flex flex-col items-end">
                            <span className="font-mono text-slate-200">
                              {isMasked
                                ? '••••••'
                                : Number(h.quantity).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 4 })}
                            </span>
                            {h.is_quantity_overridden && !isMasked ? (
                              <span
                                className="text-[9px] px-1 py-0.2 rounded bg-amber-500/20 text-amber-300 border border-amber-500/30 font-sans cursor-help"
                                title={`Statement Baseline: ${isMasked ? '•••••• units' : `${Number(h.statement_quantity).toLocaleString('en-IN', { maximumFractionDigits: 4 })} units`}`}
                              >
                                Edited
                              </span>
                            ) : null}
                          </div>
                          {!isMasked && (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                openEditNpsModal(h);
                              }}
                              className="p-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-400 hover:text-cyan-300 border border-slate-700 transition cursor-pointer"
                              title="Edit NPS Units"
                            >
                              <Edit3 className="w-3.5 h-3.5" />
                            </button>
                          )}
                        </div>
                      ) : h.source === 'CASH' || h.symbol === 'CASH_SAVINGS' ? (
                        <div className="flex items-center justify-end gap-1.5">
                          <span className="font-mono text-slate-200">
                            {isMasked
                              ? '••••••'
                              : Number(h.quantity).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                          </span>
                          {!isMasked && (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                openEditCashModal(h);
                              }}
                              className="p-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-400 hover:text-cyan-300 border border-slate-700 transition cursor-pointer"
                              title="Edit Liquid Bank Savings Amount"
                            >
                              <Edit3 className="w-3.5 h-3.5" />
                            </button>
                          )}
                        </div>
                      ) : (
                        <span>
                          {isMasked && isAmountBasedQty(h)
                            ? '••••••'
                            : h.quantity?.toLocaleString('en-IN')}
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-4 text-right text-slate-400">
                      {h.currency && h.currency !== 'INR' ? (
                        <div className="flex flex-col items-end">
                          <span className="font-mono">{getCurrencySymbol(h.currency)}{isMasked ? '••••••' : h.average_price?.toFixed(2)}</span>
                          <span className="text-[9px] text-slate-500 font-mono">
                            {formatCurrency(h.average_price * (h.forex_rate || 94.7))}
                          </span>
                        </div>
                      ) : (
                        formatCurrency(h.average_price)
                      )}
                    </td>
                    <td className="py-3 px-4 text-right font-semibold text-slate-200">
                      <div className="flex items-center justify-end gap-1.5">
                        <div className="flex flex-col items-end">
                          {h.currency && h.currency !== 'INR' ? (
                            <>
                              <span className="font-mono">{getCurrencySymbol(h.currency)}{isMasked ? '••••••' : h.current_price?.toFixed(2)}</span>
                              <span className="text-[9px] text-slate-500 font-mono">
                                {formatCurrency(h.current_price * (h.forex_rate || 94.7))}
                              </span>
                            </>
                          ) : (
                            <span>{formatCurrency(h.current_price)}</span>
                          )}
                          {/* 1-Day Price Change Percentage Badge */}
                          {h.day_change_percentage !== null && h.day_change_percentage !== undefined ? (
                            <span
                              title={`1-Day Move: ${h.day_change !== null && h.day_change !== undefined ? (h.day_change > 0 ? '+' : '') + h.day_change.toFixed(2) : ''}${h.previous_close ? ` | Prev Close: ${h.currency && h.currency !== 'INR' ? getCurrencySymbol(h.currency) : '₹'}${h.previous_close.toFixed(2)}` : ''}`}
                              className={`text-[10px] font-mono font-semibold inline-flex items-center gap-0.5 mt-0.5 px-1 py-0.2 rounded ${
                                h.day_change_percentage > 0
                                  ? 'text-emerald-400 bg-emerald-500/10'
                                  : h.day_change_percentage < 0
                                  ? 'text-rose-400 bg-rose-500/10'
                                  : 'text-slate-400 bg-slate-800/40'
                              }`}
                            >
                              <span>{h.day_change_percentage > 0 ? '▲ +' : h.day_change_percentage < 0 ? '▼ ' : ''}{h.day_change_percentage.toFixed(2)}%</span>
                            </span>
                          ) : h.nav_date ? (
                            <span className="text-[9px] text-slate-500 font-normal font-sans">
                              as of {h.nav_date}
                            </span>
                          ) : null}
                        </div>
                        {h.currency && h.currency !== 'INR' && (
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              handleRefreshQuotes();
                            }}
                            disabled={isRefreshingLtp}
                            title={`Refresh live market quote for ${h.symbol}`}
                            className="p-1 rounded hover:bg-slate-800 text-slate-500 hover:text-cyan-400 transition cursor-pointer disabled:opacity-40"
                          >
                            <RefreshCw className={`w-2.5 h-2.5 ${isRefreshingLtp ? 'animate-spin text-cyan-400' : ''}`} />
                          </button>
                        )}
                      </div>
                    </td>
                    <td className="py-3 px-4 text-right text-slate-300">
                      {h.currency && h.currency !== 'INR' ? (
                        <div className="flex flex-col items-end">
                          <span>{formatCurrency(h.invested_value)}</span>
                          <span className="text-[9px] text-slate-400 font-mono">
                            {getCurrencySymbol(h.currency)}{isMasked ? '••••••' : (h.quantity ? (h.quantity * h.average_price) : (h.invested_value / (h.forex_rate || 94.7))).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                          </span>
                        </div>
                      ) : (
                        formatCurrency(h.invested_value)
                      )}
                    </td>
                    <td className="py-3 px-4 text-right font-semibold text-slate-100">
                      {h.currency && h.currency !== 'INR' ? (
                        <div className="flex flex-col items-end">
                          <span>{formatCurrency(h.current_value_inr)}</span>
                          <span className="text-[9px] text-emerald-400 font-mono">
                            {getCurrencySymbol(h.currency)}{isMasked ? '••••••' : (h.current_value ?? (h.current_value_inr / (h.forex_rate || 94.7))).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                          </span>
                        </div>
                      ) : (
                        formatCurrency(h.current_value_inr)
                      )}
                    </td>
                    {isReitTab && (
                      <td className="py-3 px-4 text-right font-sans">
                        {(h.total_payout_inr || 0) > 0 ? (
                          <div className="flex flex-col items-end">
                            <span className="font-semibold font-mono text-emerald-400">
                              +{formatCurrency(h.total_payout_inr)}
                            </span>
                            {(h.invested_value || 0) > 0 && (
                              <span className="text-[10px] font-semibold px-1.5 py-0.2 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 font-mono">
                                {((h.total_payout_inr / h.invested_value) * 100).toFixed(1)}% yield
                              </span>
                            )}
                          </div>
                        ) : (
                          <span className="text-slate-400 font-mono text-xs">N/A</span>
                        )}
                      </td>
                    )}
                    <td className="py-3 px-4 text-right font-sans">
                      <div className="flex flex-col items-end">
                        <span
                          className={`font-semibold font-mono ${
                            isProfit ? 'text-emerald-400' : 'text-rose-400'
                          }`}
                        >
                          {isProfit ? '+' : ''}
                          {formatCurrency(h.unrealized_pnl)}
                        </span>
                        {h.currency && h.currency !== 'INR' && (
                          <span className={`text-[9px] font-mono ${isProfit ? 'text-emerald-400/80' : 'text-rose-400/80'}`}>
                            {isProfit ? '+' : ''}{getCurrencySymbol(h.currency)}{isMasked ? '••••••' : Math.abs((h.current_value != null && h.quantity ? (h.current_value - (h.quantity * h.average_price)) : (h.unrealized_pnl / (h.forex_rate || 94.7)))).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                          </span>
                        )}
                        <span
                          className={`text-[10px] font-semibold px-1.5 py-0.2 rounded ${
                            isProfit
                              ? 'bg-emerald-500/10 text-emerald-400'
                              : 'bg-rose-500/10 text-rose-400'
                          }`}
                        >
                          {isProfit ? '+' : ''}
                          {h.pnl_percentage?.toFixed(2)}%
                        </span>
                      </div>
                    </td>
                    <td className="py-3 px-4 text-right font-sans">
                      {h.xirr_percentage != null ? (
                        <span
                          className={`text-xs font-semibold px-2 py-0.5 rounded-full font-mono ${
                            h.xirr_percentage >= 0
                              ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
                              : 'bg-rose-500/10 text-rose-400 border border-rose-500/20'
                          }`}
                        >
                          {isMasked ? '••••••' : `${h.xirr_percentage > 0 ? '+' : ''}${h.xirr_percentage.toFixed(2)}%`}
                        </span>
                      ) : (
                        <span className="text-slate-500 font-mono">—</span>
                      )}
                    </td>
                  </tr>

                  {/* Inline Expandable Transactions Accordion */}
                  {canExpand && isExpanded && (
                    <tr className="bg-slate-950/95 border-y-2 border-indigo-500/40 font-sans">
                      <td colSpan={isReitTab ? 10 : 9} className="p-4 sm:p-6">
                        <div className="bg-slate-900 border border-slate-800 rounded-xl p-4 sm:p-5 shadow-2xl">
                          {/* Sub-header */}
                          <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-4 border-b border-slate-800 gap-3">
                            <div>
                              <div className="flex items-center gap-2">
                                <h3 className="text-sm font-bold text-slate-100">
                                  {maskHoldingName(h.name || h.symbol, isMasked)}
                                </h3>
                                <span className="text-[10px] bg-indigo-500/20 text-indigo-300 font-mono px-2 py-0.5 rounded border border-indigo-500/30">
                                  {h.source === 'ZERODHA'
                                    ? 'Zerodha Historical Tradebook Ledger'
                                    : hasUpstox
                                    ? 'Dhan + Upstox Contract Notes Ledger'
                                    : h.source === 'DHAN'
                                    ? (currentTxnData?.is_sgb || currentTxnData?.ledger_type === 'SGB_MASTER' || h.symbol?.startsWith('SGB')
                                        ? (currentTxnData?.is_gifted ? 'SGB Master Tradebook Ledger (Gifted Asset)' : 'SGB Master Tradebook Ledger')
                                        : (currentTxnData?.is_dhan_api || currentTxnData?.ledger_type === 'DHAN_API'
                                            ? 'DhanHQ Live Tradebook API'
                                            : 'Dhan Demat Ledger'))
                                    : h.source === 'NPS'
                                    ? 'National Pension System (Protean CRA)'
                                    : 'Historical eCAS Cashflow Ledger'}
                                </span>
                              </div>
                              <p className="text-xs text-slate-400 mt-0.5">
                                {h.source === 'ZERODHA'
                                  ? `Zerodha Demat • Tradebook Ledger (${currentTxnData?.total_transactions || 0} Trades Loaded)`
                                  : hasUpstox
                                  ? `Dhan Demat • Ingested from Upstox Contract Notes (${currentTxnData?.total_transactions || 0} Trades Loaded)`
                                  : h.source === 'DHAN'
                                  ? (currentTxnData?.is_sgb || currentTxnData?.ledger_type === 'SGB_MASTER' || h.symbol?.startsWith('SGB')
                                      ? `RBI Sovereign Gold Bonds • Historical Acquisition Ledger (${currentTxnData?.is_gifted ? 'Gift Transfer • ' : ''}${currentTxnData?.total_transactions || 0} Lots Loaded)`
                                      : (currentTxnData?.is_dhan_api || currentTxnData?.ledger_type === 'DHAN_API'
                                          ? `Dhan Demat • Live API Executions (${currentTxnData?.total_transactions || 0} Trades Loaded from DhanHQ)`
                                          : `Dhan Demat • Holdings & Tradebook (${currentTxnData?.total_transactions || 0} Trades Loaded)`))
                                  : h.source === 'NPS'
                                  ? `National Pension System (Protean CRA) • Contribution & Ledger (${currentTxnData?.total_transactions || 0} Txns Loaded)`
                                  : `Folio: ${h.source_account || currentTxnData?.folio || 'Primary'} • Historical eCAS Cashflow Ledger (${currentTxnData?.total_transactions || 0} Txns Loaded)`}
                              </p>
                            </div>

                            {/* Fund Stats Badges */}
                            <div className="flex items-center gap-2 flex-wrap">
                              {h.source === 'ZERODHA' && (
                                <button
                                  type="button"
                                  onClick={() => {
                                    window.dispatchEvent(
                                      new CustomEvent('open-statement-upload', {
                                        detail: { category: 'ZERODHA' },
                                      })
                                    );
                                  }}
                                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-orange-500/15 hover:bg-orange-500/25 border border-orange-500/30 text-orange-300 font-sans text-xs font-semibold shadow-sm transition cursor-pointer"
                                  title="Upload multi-year or latest Zerodha Console Tradebook CSV"
                                >
                                  <UploadCloud className="w-3.5 h-3.5 text-orange-400" />
                                  <span>Upload Tradebook CSV</span>
                                </button>
                              )}
                              {h.source === 'DHAN' && !currentTxnData?.is_sgb && !h.symbol?.startsWith('SGB') && (
                                <button
                                  type="button"
                                  onClick={() => handleSyncDhanTrades(h)}
                                  disabled={syncingDhanOwner === h.owner}
                                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-500/15 hover:bg-blue-500/25 border border-blue-500/30 text-blue-300 font-sans text-xs font-semibold shadow-sm transition disabled:opacity-50 cursor-pointer"
                                  title="Sync live executed trades directly from DhanHQ API"
                                >
                                  <RefreshCw className={`w-3.5 h-3.5 text-blue-400 ${syncingDhanOwner === h.owner ? 'animate-spin' : ''}`} />
                                  <span>{syncingDhanOwner === h.owner ? 'Syncing Dhan...' : 'Sync Dhan Trades'}</span>
                                </button>
                              )}
                              <div className="bg-slate-950 px-2.5 py-1.5 rounded-lg border border-slate-800">
                                <span className="text-[10px] text-slate-400 block uppercase">Current NAV</span>
                                <span className="text-xs font-bold text-slate-200 font-mono">
                                  {formatCurrency(h.current_price)}
                                </span>
                              </div>
                              <div className="bg-slate-950 px-2.5 py-1.5 rounded-lg border border-slate-800">
                                <span className="text-[10px] text-slate-400 block uppercase">Holding XIRR</span>
                                <span className={`text-xs font-bold font-mono ${h.xirr_percentage >= 0 ? "text-emerald-400" : "text-rose-400"}`}>
                                  {isMasked ? '••••••' : `${h.xirr_percentage > 0 ? '+' : ''}${h.xirr_percentage?.toFixed(2)}%`}
                                </span>
                              </div>
                              {currentTxnData?.total_realized_pnl > 0 && (
                                <div className="bg-slate-950 px-2.5 py-1.5 rounded-lg border border-emerald-500/30">
                                  <span className="text-[10px] text-emerald-400 block uppercase font-medium">Realized LTCG</span>
                                  <div className="flex items-baseline gap-1.5">
                                    <span className="text-xs font-bold text-emerald-600 dark:text-emerald-400 font-mono">
                                      +{formatCurrency(currentTxnData.realized_ltcg || currentTxnData.total_realized_pnl)}
                                    </span>
                                    <span className="text-[10px] text-emerald-600 dark:text-emerald-400 font-mono font-bold">
                                      (Tax @12.5%: {formatCurrency(currentTxnData.realized_tax)})
                                    </span>
                                  </div>
                                </div>
                              )}
                              {currentTxnData?.unrealized_ltcg > 0 && (
                                <div className="bg-slate-950 px-2.5 py-1.5 rounded-lg border border-emerald-500/30">
                                  <span className="text-[10px] text-emerald-400 block uppercase font-medium">Unrealized LTCG</span>
                                  <div className="flex items-baseline gap-1.5">
                                    <span className="text-xs font-bold text-emerald-600 dark:text-emerald-400 font-mono">
                                      +{formatCurrency(currentTxnData.unrealized_ltcg)}
                                    </span>
                                    <span className="text-[10px] text-emerald-600 dark:text-emerald-400 font-mono font-bold">
                                      (Est. Tax @12.5%: {formatCurrency(currentTxnData.unrealized_ltcg * 0.125)})
                                    </span>
                                  </div>
                                </div>
                              )}
                              {currentTxnData?.unrealized_ltcl < 0 && (
                                <div className="bg-slate-950 px-2.5 py-1.5 rounded-lg border border-rose-500/40">
                                  <span className="text-[10px] text-rose-400 block uppercase font-medium">Unrealized LTCL (Loss)</span>
                                  <div className="flex items-baseline gap-1.5">
                                    <span className="text-xs font-bold text-rose-300 font-mono">
                                      {formatCurrency(currentTxnData.unrealized_ltcl)}
                                    </span>
                                    <span className="text-[10px] text-rose-400/90 font-sans">
                                      (Set-off against LTCG)
                                    </span>
                                  </div>
                                </div>
                              )}
                              {currentTxnData?.unrealized_stcg > 0 && (
                                <div className="bg-slate-950 px-2.5 py-1.5 rounded-lg border border-emerald-500/30">
                                  <span className="text-[10px] text-emerald-400 block uppercase font-medium">Unrealized STCG</span>
                                  <div className="flex items-baseline gap-1.5">
                                    <span className="text-xs font-bold text-emerald-600 dark:text-emerald-400 font-mono">
                                      +{formatCurrency(currentTxnData.unrealized_stcg)}
                                    </span>
                                    <span className="text-[10px] text-emerald-600 dark:text-emerald-400 font-mono font-bold">
                                      (Est. Tax @{currentTxnData.stcg_tax_rate || (currentTxnData.is_international ? 30 : 20)}%: {formatCurrency(currentTxnData.unrealized_stcg * ((currentTxnData.stcg_tax_rate || (currentTxnData.is_international ? 30 : 20)) / 100))})
                                    </span>
                                  </div>
                                </div>
                              )}
                              {currentTxnData?.unrealized_stcl < 0 && (
                                <div className="bg-slate-950 px-2.5 py-1.5 rounded-lg border border-rose-500/40">
                                  <span className="text-[10px] text-rose-400 block uppercase font-medium">Unrealized STCL (Loss)</span>
                                  <div className="flex items-baseline gap-1.5">
                                    <span className="text-xs font-bold text-rose-300 font-mono">
                                      {formatCurrency(currentTxnData.unrealized_stcl)}
                                    </span>
                                    <span className="text-[10px] text-rose-400/90 font-sans">
                                      (Set-off against STCG/LTCG)
                                    </span>
                                  </div>
                                </div>
                              )}
                              <button
                                onClick={() => setExpandedHoldingId(null)}
                                className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-400 hover:text-slate-200 transition cursor-pointer ml-auto"
                                title="Close transactions"
                              >
                                <X className="w-4 h-4" />
                              </button>
                            </div>
                          </div>

                          {/* REIT / InvIT Sub-tabs */}
                          {h.asset_class === 'REIT_INVIT' && (() => {
                            const symClean = (h.symbol || '').replace(/-RR|-IV|\.NS/g, '').trim().toUpperCase();
                            const pData = reitPayoutsData[symClean];
                            const currentTab = reitActiveTabs[h.holding_id] || 'PAYOUTS';
                            return (
                              <div className="flex items-center gap-2 mb-4 pt-3 border-b border-slate-800/80 pb-3">
                                <button
                                  type="button"
                                  onClick={() => setReitActiveTabs((prev) => ({ ...prev, [h.holding_id]: 'PAYOUTS' }))}
                                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
                                    currentTab === 'PAYOUTS'
                                      ? 'bg-emerald-600 text-white shadow-md shadow-emerald-600/30'
                                      : 'bg-slate-800 text-slate-400 hover:text-slate-200'
                                  }`}
                                >
                                  <Coins className="w-3.5 h-3.5 text-emerald-300" />
                                  <span>Quarterly Cash Distributions & Yield ({pData?.count ?? '...'})</span>
                                </button>
                                <button
                                  type="button"
                                  onClick={() => setReitActiveTabs((prev) => ({ ...prev, [h.holding_id]: 'TRADES' }))}
                                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
                                    currentTab === 'TRADES'
                                      ? 'bg-indigo-600 text-white shadow-md shadow-indigo-600/30'
                                      : 'bg-slate-800 text-slate-400 hover:text-slate-200'
                                  }`}
                                >
                                  <Layers className="w-3.5 h-3.5 text-indigo-300" />
                                  <span>Tradebook Ledger ({currentTxnData?.total_transactions || 0} Trades)</span>
                                </button>
                              </div>
                            );
                          })()}

                          {/* REIT Payouts Table Panel */}
                          {h.asset_class === 'REIT_INVIT' && (reitActiveTabs[h.holding_id] || 'PAYOUTS') === 'PAYOUTS' ? (() => {
                            const symClean = (h.symbol || '').replace(/-RR|-IV|\.NS/g, '').trim().toUpperCase();
                            const pData = reitPayoutsData[symClean];
                            const payoutsList = pData?.payouts || [];
                            const totalCash = pData?.total_cash || payoutsList.reduce((s, p) => s + (p.is_included ? p.amount : 0), 0);

                            return (
                              <div className="py-2 space-y-4 font-sans">
                                {/* Summary banner */}
                                <div className="p-4 rounded-xl bg-emerald-950/20 border border-emerald-500/30 flex flex-col md:flex-row md:items-center justify-between gap-4">
                                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-4">
                                    <div>
                                      <span className="text-[10px] uppercase font-semibold text-emerald-400 block">Total Cash Distributions</span>
                                      <span className="text-base font-bold text-emerald-300 font-mono">
                                        ₹ {totalCash.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                                      </span>
                                      <span className="text-[10px] text-slate-400 block mt-0.5">Credited to your bank account</span>
                                    </div>
                                    <div>
                                      <span className="text-[10px] uppercase font-semibold text-emerald-400 block">Distribution Events</span>
                                      <span className="text-base font-bold text-slate-200 font-mono">
                                        {payoutsList.length} Quarters
                                      </span>
                                      <span className="text-[10px] text-slate-400 block mt-0.5">Auto-matched to record dates</span>
                                    </div>
                                    <div>
                                      <span className="text-[10px] uppercase font-semibold text-emerald-400 block">True Total Return XIRR</span>
                                      <span className="text-base font-bold text-cyan-300 font-mono">
                                        {h.xirr_percentage != null ? `${h.xirr_percentage > 0 ? '+' : ''}${h.xirr_percentage.toFixed(2)}%` : '—'}
                                      </span>
                                      <span className="text-[10px] text-emerald-600 dark:text-emerald-400 font-semibold block mt-0.5">Includes cash inflows</span>
                                    </div>
                                  </div>

                                  <div className="flex items-center gap-2 self-start md:self-auto shrink-0">
                                    <button
                                      type="button"
                                      onClick={() => openAddPayoutModal(h.symbol, h.quantity)}
                                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold shadow transition cursor-pointer"
                                    >
                                      <Plus className="w-3.5 h-3.5" />
                                      <span>Add Payout</span>
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => handleResetPayouts(h.symbol)}
                                      className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white text-xs font-medium border border-slate-700 transition cursor-pointer"
                                      title="Reset to corporate action baseline"
                                    >
                                      <RotateCcw className="w-3 h-3 text-amber-400" />
                                      <span>Reset</span>
                                    </button>
                                  </div>
                                </div>

                                {/* Payouts list table */}
                                <div className="overflow-x-auto max-h-80 overflow-y-auto rounded-lg border border-slate-800">
                                  <table className="w-full text-left text-xs border-collapse">
                                    <thead className="bg-slate-950 text-slate-400 sticky top-0 border-b border-slate-800 uppercase text-[10px] font-semibold tracking-wider">
                                      <tr>
                                        <th className="py-2.5 px-3">Date</th>
                                        <th className="py-2.5 px-3">Quarter / Description</th>
                                        <th className="py-2.5 px-3 text-right">Units on Record Date</th>
                                        <th className="py-2.5 px-3 text-right">DPU (₹)</th>
                                        <th className="py-2.5 px-3 text-right">Cash Received (₹)</th>
                                        <th className="py-2.5 px-3 text-center">Status</th>
                                        <th className="py-2.5 px-3 text-center">Action</th>
                                      </tr>
                                    </thead>
                                    <tbody className="divide-y divide-slate-800/60 font-mono">
                                      {payoutsList.length === 0 ? (
                                        <tr>
                                          <td colSpan={7} className="py-8 text-center text-slate-500 font-sans">
                                            No quarterly payouts recorded yet for this holding.
                                          </td>
                                        </tr>
                                      ) : (
                                        payoutsList.map((p) => (
                                          <tr key={p.id} className="hover:bg-slate-800/30 transition">
                                            <td className="py-2 px-3 text-slate-200">{p.date}</td>
                                            <td className="py-2 px-3 text-slate-300 font-sans">{p.description}</td>
                                            <td className="py-2 px-3 text-right text-slate-300">
                                              {Number(p.units).toLocaleString('en-IN', { maximumFractionDigits: 2 })}
                                            </td>
                                            <td className="py-2 px-3 text-right text-cyan-300">
                                              ₹ {Number(p.dpu).toFixed(2)}
                                            </td>
                                            <td className="py-2 px-3 text-right text-emerald-400 font-bold">
                                              +₹ {Number(p.amount).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                                            </td>
                                            <td className="py-2 px-3 text-center font-sans">
                                              {p.is_edited ? (
                                                <span className="text-[9px] px-1.5 py-0.2 rounded bg-amber-500/20 text-amber-300 border border-amber-500/30">
                                                  Edited
                                                </span>
                                              ) : (
                                                <span className="text-[9px] px-1.5 py-0.2 rounded bg-slate-800 text-slate-400">
                                                  Auto
                                                </span>
                                              )}
                                            </td>
                                            <td className="py-2 px-3 text-center">
                                              <div className="flex items-center justify-center gap-1">
                                                <button
                                                  type="button"
                                                  onClick={() => openEditPayoutModal(p)}
                                                  className="p-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-400 hover:text-cyan-300 transition cursor-pointer"
                                                  title="Edit Payout Amount"
                                                >
                                                  <Edit3 className="w-3 h-3" />
                                                </button>
                                                <button
                                                  type="button"
                                                  onClick={() => handleDeletePayout(p)}
                                                  className="p-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-400 hover:text-rose-400 transition cursor-pointer"
                                                  title="Delete Payout"
                                                >
                                                  <Trash2 className="w-3 h-3" />
                                                </button>
                                              </div>
                                            </td>
                                          </tr>
                                        ))
                                      )}
                                    </tbody>
                                  </table>
                                </div>
                              </div>
                            );
                          })() : null}

                          {/* Fallthrough for normal tradebook or REIT tradebook tab */}
                          {h.asset_class !== 'REIT_INVIT' || (reitActiveTabs[h.holding_id] === 'TRADES') ? (
                            <>

                          {h.source === 'INSURANCE' || h.symbol === 'INSURANCE_PORTFOLIO' || currentTxnData?.is_insurance ? (
                            <InsuranceAccordionView holding={h} currentTxnData={currentTxnData} formatCurrency={formatCurrency} onPortfolioUpdate={onPortfolioUpdate} isMasked={isMasked} />
                          ) : h.source === 'CASH' || h.symbol === 'CASH_SAVINGS' || currentTxnData?.is_cash ? (
                            <CashAccordionView holding={h} currentTxnData={currentTxnData} formatCurrency={formatCurrency} onPortfolioUpdate={onPortfolioUpdate} isMasked={isMasked} />
                          ) : h.source === 'GRATUITY' || h.symbol === 'GRATUITY_TCS' || currentTxnData?.is_gratuity ? (
                            <GratuityAccordionView holding={h} currentTxnData={currentTxnData} formatCurrency={formatCurrency} onPortfolioUpdate={onPortfolioUpdate} isMasked={isMasked} />
                          ) : h.source === 'PPF' || h.symbol?.startsWith('PPF') || currentTxnData?.is_ppf ? (
                            <PpfAccordionView holding={h} currentTxnData={currentTxnData} formatCurrency={formatCurrency} isMasked={isMasked} />
                          ) : h.source === 'SUPERANNUATION' || h.symbol === 'SAF_TCS' || currentTxnData?.is_saf ? (
                            <SuperannuationAccordionView holding={h} currentTxnData={currentTxnData} formatCurrency={formatCurrency} isMasked={isMasked} />
                          ) : h.source === 'EPF' || h.symbol === 'EPF_TCS' || currentTxnData?.is_epf ? (
                            <EpfAccordionView holding={h} currentTxnData={currentTxnData} formatCurrency={formatCurrency} isMasked={isMasked} />
                          ) : h.source === 'PAASA' || currentTxnData?.is_paasa ? (
                            <PaasaAccordionView holding={h} currentTxnData={currentTxnData} formatCurrency={formatCurrency} onPortfolioUpdate={onPortfolioUpdate} isMasked={isMasked} />
                          ) : h.source === 'INDMONEY' || currentTxnData?.is_indmoney ? (
                            <IndmoneyAccordionView holding={h} currentTxnData={currentTxnData} formatCurrency={formatCurrency} onPortfolioUpdate={onPortfolioUpdate} isMasked={isMasked} />
                          ) : h.source === 'NPS' || currentTxnData?.is_nps ? (
                            <NpsAccordionView
                              holding={h}
                              currentTxnData={currentTxnData}
                              formatCurrency={formatCurrency}
                              onOpenEditUnits={() => openEditNpsModal(h)}
                              isMasked={isMasked}
                            />
                          ) : (
                            <>
                          {/* Loading State */}
                          {loadingTxns && (
                            <div className="py-12 flex flex-col items-center justify-center text-slate-400 gap-2">
                              <div className="w-6 h-6 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin"></div>
                              <span className="text-xs">Loading ledger transactions from statement...</span>
                            </div>
                          )}

                          {/* Error State */}
                          {!loadingTxns && !currentTxnData && (
                            <div className="py-8 text-center text-slate-400 text-xs flex flex-col items-center gap-2">
                              <span className="text-rose-400">Unable to load transactions from statement.</span>
                              <button
                                onClick={() => toggleExpandHolding(h)}
                                className="px-3 py-1 bg-slate-800 hover:bg-slate-700 text-slate-200 rounded text-xs transition cursor-pointer"
                              >
                                Retry
                              </button>
                            </div>
                          )}

                          {/* Loaded Content */}
                          {currentTxnData && (() => {
                            const allTxns = currentTxnData.transactions || [];
                            const totalBuys = currentTxnData.total_buys || allTxns.filter((t) => t.status === 'BUY').length;
                            const totalSells = currentTxnData.total_sells || allTxns.filter((t) => t.status === 'SOLD').length;

                            // Extract distinct years for filtering
                            const getTxnYear = (t) => {
                              if (!t) return '';
                              const d = String(t.date_iso || t.date || '');
                              const match = d.match(/\b(20\d\d)\b/);
                              return match ? match[1] : (d.length >= 4 ? d.substring(0, 4) : '');
                            };
                            const years = Array.from(new Set(allTxns.map(getTxnYear).filter(Boolean))).sort().reverse();
                            const filteredTxns = allTxns.filter((t) => {
                              if (!t) return false;
                              const yr = getTxnYear(t);
                              const matchesYear = txnYearFilter === 'ALL' || yr === txnYearFilter;
                              const matchesType =
                                txnTypeFilter === 'ALL'
                                  ? true
                                  : txnTypeFilter === 'BUY'
                                  ? t.status === 'BUY'
                                  : txnTypeFilter === 'SOLD'
                                  ? t.status === 'SOLD'
                                  : true;
                              return matchesYear && matchesType;
                            });
                            const totalTxnPages = Math.ceil(filteredTxns.length / TXN_PAGE_SIZE) || 1;
                            const pagedTxns = filteredTxns.slice((txnPage - 1) * TXN_PAGE_SIZE, txnPage * TXN_PAGE_SIZE);

                            return (
                              <div className="mt-4">
                                {/* Type filter tabs & Year filter pills */}
                                <div className="flex flex-wrap items-center justify-between gap-3 mb-3 text-xs">
                                  {/* Type filter tabs */}
                                  <div className="flex items-center gap-1.5 bg-slate-950 p-1 rounded-lg border border-slate-800">
                                    <button
                                      onClick={() => {
                                        setTxnTypeFilter('ALL');
                                        setTxnPage(1);
                                      }}
                                      className={`px-2.5 py-1 rounded text-[11px] font-semibold transition cursor-pointer ${
                                        txnTypeFilter === 'ALL'
                                          ? 'bg-indigo-600 text-white'
                                          : 'text-slate-400 hover:text-slate-200'
                                      }`}
                                    >
                                      All ({allTxns.length})
                                    </button>
                                    <button
                                      onClick={() => {
                                        setTxnTypeFilter('BUY');
                                        setTxnPage(1);
                                      }}
                                      className={`px-2.5 py-1 rounded text-[11px] font-semibold transition cursor-pointer flex items-center gap-1.5 ${
                                        txnTypeFilter === 'BUY'
                                          ? 'bg-emerald-600 text-white'
                                          : 'text-emerald-400/80 hover:text-emerald-300'
                                      }`}
                                    >
                                      <span>Purchases / SIPs</span>
                                      <span className="text-[10px] px-1.5 py-0.2 rounded-full bg-slate-800/80 text-slate-300 font-mono">
                                        {totalBuys}
                                      </span>
                                    </button>
                                    <button
                                      onClick={() => {
                                        setTxnTypeFilter('SOLD');
                                        setTxnPage(1);
                                      }}
                                      className={`px-2.5 py-1 rounded text-[11px] font-semibold transition cursor-pointer flex items-center gap-1.5 ${
                                        txnTypeFilter === 'SOLD'
                                          ? 'bg-rose-600 text-white'
                                          : 'text-rose-400 hover:text-rose-300'
                                      }`}
                                    >
                                      <span>Sold / Redemptions</span>
                                      <span className="text-[10px] px-1.5 py-0.2 rounded-full bg-rose-500/20 text-rose-300 border border-rose-500/30 font-mono font-bold">
                                        {totalSells}
                                      </span>
                                    </button>
                                  </div>

                                  {/* Year pills */}
                                  <div className="flex items-center gap-1.5 flex-wrap">
                                    <span className="text-slate-400 text-[11px] mr-1">Year:</span>
                                    {['ALL', ...years].map((yr) => (
                                      <button
                                        key={yr}
                                        onClick={() => {
                                          setTxnYearFilter(yr);
                                          setTxnPage(1);
                                        }}
                                        className={`px-2 py-0.5 rounded text-[11px] font-mono transition cursor-pointer ${
                                          txnYearFilter === yr
                                            ? 'bg-indigo-600 text-white font-semibold'
                                            : 'bg-slate-950 text-slate-400 hover:text-slate-200 border border-slate-800'
                                        }`}
                                      >
                                        {yr}
                                      </button>
                                    ))}
                                  </div>
                                </div>

                                {/* Transactions Sub-table */}
                                <div className="overflow-x-auto rounded-lg border border-slate-800 bg-slate-950/70">
                                  <table className="w-full text-left text-xs">
                                    <thead className="bg-slate-950 border-b border-slate-800 text-slate-400 uppercase text-[10px] font-semibold">
                                      <tr>
                                        <th className="py-2.5 px-3">Date</th>
                                        <th className="py-2.5 px-3">Type</th>
                                        <th className="py-2.5 px-3 text-right">Amount / Payout (₹)</th>
                                        <th className="py-2.5 px-3 text-right">Units</th>
                                        <th className="py-2.5 px-3 text-right">NAV (₹)</th>
                                        <th className="py-2.5 px-3 text-right">Current / Exit Val (₹)</th>
                                        <th className="py-2.5 px-3 text-right">Gain / P&L (₹)</th>
                                        <th className="py-2.5 px-3 text-right">Tax Treatment</th>
                                        <th className="py-2.5 px-3 text-right text-amber-400">Txn XIRR (%)</th>
                                        <th className="py-2.5 px-3 text-right">Cumulative Balance</th>
                                      </tr>
                                    </thead>
                                    <tbody className="divide-y divide-slate-800/40 font-mono text-[11px]">
                                      {pagedTxns.map((txn, idx) => {
                                        const isSold = txn.status === 'SOLD';
                                        const isTxnProfit = (txn.pnl || 0) >= 0;
                                        return (
                                          <tr
                                            key={idx}
                                            className={`hover:bg-slate-800/30 transition ${
                                              isSold ? 'bg-rose-950/20 hover:bg-rose-900/30' : ''
                                            }`}
                                          >
                                            <td className="py-2.5 px-3 text-slate-300 font-sans whitespace-nowrap">
                                              {txn.date}
                                            </td>
                                            <td className="py-2.5 px-3 font-sans">
                                              {isSold ? (
                                                <span className="text-[10px] px-2 py-0.5 rounded font-semibold bg-rose-500/20 text-rose-300 border border-rose-500/30">
                                                  REDEMPTION (SOLD)
                                                </span>
                                              ) : txn.type.includes('PURCHASE') || txn.type.includes('SIP') ? (
                                                <span className="text-[10px] px-2 py-0.5 rounded font-semibold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                                                  {txn.type}
                                                </span>
                                              ) : (
                                                <span className="text-[10px] px-2 py-0.5 rounded font-semibold bg-slate-800 text-slate-400">
                                                  {txn.type}
                                                </span>
                                              )}
                                            </td>
                                            <td className="py-2.5 px-3 text-right text-slate-200 font-semibold">
                                              {formatCurrency(txn.amount)}
                                              {isSold && (
                                                <span className="text-[9px] text-rose-400 block font-normal">
                                                  Payout Recd
                                                </span>
                                              )}
                                            </td>
                                            <td className="py-2.5 px-3 text-right">
                                              {isSold ? (
                                                <span className="text-rose-400 font-semibold">
                                                  -{txn.units.toFixed(3)}
                                                </span>
                                              ) : txn.units > 0 ? (
                                                <span className="text-slate-300">+{txn.units.toFixed(3)}</span>
                                              ) : (
                                                <span className="text-slate-500">—</span>
                                              )}
                                            </td>
                                            <td className="py-2.5 px-3 text-right text-slate-400">
                                              {txn.nav > 0 ? `₹${txn.nav.toFixed(2)}` : '—'}
                                              {isSold && (
                                                <span className="text-[9px] text-slate-500 block">Exit NAV</span>
                                              )}
                                            </td>
                                            <td className="py-2.5 px-3 text-right text-slate-100 font-semibold">
                                              {isSold ? (
                                                <span className="text-slate-300 font-normal">Realized</span>
                                              ) : txn.current_value > 0 ? (
                                                formatCurrency(txn.current_value)
                                              ) : (
                                                '—'
                                              )}
                                            </td>
                                            <td className="py-2.5 px-3 text-right">
                                              {txn.units > 0 || isSold ? (
                                                <div>
                                                  <span
                                                    className={`font-bold font-mono ${
                                                      isTxnProfit ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'
                                                    }`}
                                                  >
                                                    {isTxnProfit ? '+' : ''}
                                                    {formatCurrency(txn.pnl)}
                                                  </span>
                                                  <span
                                                    className={`text-[10px] block font-semibold ${
                                                      isTxnProfit ? 'text-emerald-700 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'
                                                    }`}
                                                  >
                                                    ({isTxnProfit ? '+' : ''}
                                                    {txn.pnl_percentage?.toFixed(2)}%)
                                                  </span>
                                                </div>
                                              ) : (
                                                <span className="text-slate-500">—</span>
                                              )}
                                            </td>
                                            <td className="py-2.5 px-3 text-right">
                                              {txn.gain_type ? (
                                                <div className="flex flex-col items-end">
                                                  {txn.capital_loss > 0 || txn.pnl < 0 ? (
                                                    <>
                                                      <span className="text-[10px] font-semibold px-1.5 py-0.2 rounded font-sans bg-rose-500/20 text-rose-300 border border-rose-500/30">
                                                        {txn.gain_type === 'LTCL' ? 'LTCL (Loss)' : 'STCL (Loss)'}
                                                      </span>
                                                      <span className="text-[10px] font-mono text-rose-400 font-semibold mt-0.5">
                                                        -{formatCurrency(txn.capital_loss || Math.abs(txn.pnl))} Loss
                                                      </span>
                                                      <span className="text-[9px] text-slate-500 font-sans">
                                                        {txn.holding_days}d held {currentTxnData?.is_international ? (txn.gain_type === 'LTCL' ? '(>24m LTCL)' : '(<24m STCL)') : (txn.gain_type === 'LTCL' ? '(>12m LTCL)' : '(<12m STCL)')}
                                                      </span>
                                                    </>
                                                  ) : (
                                                    <>
                                                      <span
                                                        className={`text-[10px] font-semibold px-1.5 py-0.2 rounded font-sans ${
                                                          txn.gain_type === 'LTCG'
                                                            ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                                                            : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/40'
                                                        }`}
                                                      >
                                                        {txn.gain_type} ({txn.tax_rate}%)
                                                      </span>
                                                      <span className="text-[10px] font-mono text-slate-200 mt-0.5">
                                                        Tax: {formatCurrency(txn.tax_payable)}
                                                      </span>
                                                      <span className="text-[9px] text-slate-500 font-sans">
                                                        {txn.holding_days}d held {currentTxnData?.is_international ? (txn.gain_type === 'LTCG' ? '(>24m LTCG)' : '(<24m STCG)') : (txn.gain_type === 'LTCG' ? '(>12m LTCG)' : '(<12m STCG)')}
                                                      </span>
                                                    </>
                                                  )}
                                                </div>
                                              ) : (
                                                <span className="text-slate-500">—</span>
                                              )}
                                            </td>
                                            <td className="py-2.5 px-3 text-right">
                                              {txn.xirr_percentage != null ? (
                                                <span
                                                  className={`font-bold px-2 py-0.5 rounded-full text-[10px] ${
                                                    txn.xirr_percentage >= 0
                                                      ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30'
                                                      : 'bg-rose-500/15 text-rose-400 border border-rose-500/30'
                                                  }`}
                                                >
                                                  {txn.xirr_percentage > 0 ? '+' : ''}
                                                  {txn.xirr_percentage.toFixed(2)}%
                                                </span>
                                              ) : (
                                                <span className="text-slate-500">—</span>
                                              )}
                                            </td>
                                            <td className="py-2.5 px-3 text-right text-slate-400">
                                              {txn.balance_units > 0 ? txn.balance_units.toLocaleString('en-IN') : '—'}
                                            </td>
                                          </tr>
                                        );
                                      })}
                                    </tbody>
                                  </table>
                                </div>

                                {/* Sub-table Pagination */}
                                {totalTxnPages > 1 && (
                                  <div className="flex items-center justify-between mt-3 text-xs text-slate-400">
                                    <span>
                                      Page {txnPage} of {totalTxnPages} ({filteredTxns.length} total txns)
                                    </span>
                                    <div className="flex items-center gap-1.5">
                                      <button
                                        onClick={() => setTxnPage((p) => Math.max(1, p - 1))}
                                        disabled={txnPage === 1}
                                        className="p-1 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-40 disabled:cursor-not-allowed text-slate-300 cursor-pointer"
                                      >
                                        <ChevronLeft className="w-3.5 h-3.5" />
                                      </button>
                                      <span className="font-mono px-2 text-slate-300">
                                        {txnPage} / {totalTxnPages}
                                      </span>
                                      <button
                                        onClick={() => setTxnPage((p) => Math.min(totalTxnPages, p + 1))}
                                        disabled={txnPage === totalTxnPages}
                                        className="p-1 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-40 disabled:cursor-not-allowed text-slate-300 cursor-pointer"
                                      >
                                        <ChevronRight className="w-3.5 h-3.5" />
                                      </button>
                                    </div>
                                  </div>
                                )}
                              </div>
                            );
                          })()}
                            </>
                          )}
                          </>
                        ) : null}
                        </div>
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Pagination Footer */}
      <div className="p-3.5 border-t border-slate-800 bg-slate-950/60 flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-slate-400">
        <div className="flex items-center gap-2">
          <span>Rows per page:</span>
          {[15, 25, 50, 'ALL'].map((size) => (
            <button
              key={size}
              onClick={() => {
                setPageSize(size);
                setCurrentPage(1);
              }}
              className={`px-2 py-0.5 rounded transition cursor-pointer font-medium ${
                pageSize === size
                  ? 'bg-indigo-600 text-white font-semibold'
                  : 'bg-slate-800 text-slate-400 hover:text-slate-200'
              }`}
            >
              {size}
            </button>
          ))}
          <span className="text-slate-500 ml-2">
            Showing {filteredHoldings.length === 0 ? 0 : (currentPage - 1) * (pageSize === 'ALL' ? filteredHoldings.length : pageSize) + 1} -{' '}
            {pageSize === 'ALL'
              ? (isMasked ? '•••' : filteredHoldings.length)
              : (isMasked ? '•••' : Math.min(currentPage * pageSize, filteredHoldings.length))}{' '}
            of {isMasked ? '•••' : filteredHoldings.length}
          </span>
        </div>

        {pageSize !== 'ALL' && totalPages > 1 && (
          <div className="flex items-center gap-1.5">
            <button
              onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
              disabled={currentPage === 1}
              className="p-1 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-40 disabled:cursor-not-allowed text-slate-300 cursor-pointer"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <span className="font-mono px-2 text-slate-300">
              Page {currentPage} of {totalPages}
            </span>
            <button
              onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
              disabled={currentPage === totalPages}
              className="p-1 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-40 disabled:cursor-not-allowed text-slate-300 cursor-pointer"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        )}
      </div>
      {/* Edit NPS Scheme Units Modal */}
      {/* Cash / Liquid Savings Edit Modal */}
      {editingCashHolding && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75  animate-fade-in font-sans">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full p-6 shadow-2xl relative text-left">
            <div className="flex items-start justify-between pb-4 border-b border-slate-800">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-lg bg-blue-500/10 border border-blue-500/30 flex items-center justify-center text-blue-400">
                  <Coins className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-slate-100">Edit Liquid Bank Savings</h3>
                  <p className="text-[11px] text-slate-400">Bank Accounts &amp; Liquid Cash Reserves</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setEditingCashHolding(null)}
                className="p-1 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-slate-200 transition cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleSaveCashAmount} className="mt-4 space-y-4">
              <div>
                <p className="text-xs font-semibold text-slate-200">{editingCashHolding.name}</p>
                <div className="flex items-center gap-2 mt-1">
                  <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-800 text-slate-400">
                    {editingCashHolding.source_account || 'Savings'}
                  </span>
                  <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-blue-950/70 text-blue-400 border border-blue-800/40">
                    {editingCashHolding.symbol}
                  </span>
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1.5">
                  Liquid Savings Amount (₹)
                </label>
                <div className="relative">
                  <span className="absolute left-3 top-2 text-xs font-bold text-slate-500">₹</span>
                  <input
                    type="number"
                    step="any"
                    min="0"
                    required
                    value={editCashAmountValue}
                    onChange={(e) => setEditCashAmountValue(e.target.value)}
                    placeholder="e.g. 1200000"
                    className="w-full pl-7 pr-3 py-1.5 text-sm bg-slate-950 border border-slate-700 rounded-lg text-slate-100 focus:outline-none focus:border-blue-500 font-mono"
                    autoFocus
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1.5">
                  Annual Interest Rate (% p.a.)
                </label>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  max="15"
                  value={editCashRateValue}
                  onChange={(e) => setEditCashRateValue(e.target.value)}
                  placeholder="2.5"
                  className="w-full px-3 py-1.5 text-sm bg-slate-950 border border-slate-700 rounded-lg text-slate-100 focus:outline-none focus:border-blue-500 font-mono"
                />
                <p className="text-[10px] text-slate-500 mt-1">Used for daily automated interest accrual calculation.</p>
              </div>

              {cashSaveError && (
                <p className="text-xs text-rose-400 bg-rose-500/10 border border-rose-500/20 px-3 py-2 rounded-lg">
                  {cashSaveError}
                </p>
              )}

              <div className="flex items-center justify-end gap-2.5 pt-2">
                <button
                  type="button"
                  onClick={() => setEditingCashHolding(null)}
                  className="px-3 py-1.5 text-xs text-slate-400 hover:text-slate-200 transition cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isSavingCash}
                  className="flex items-center gap-1.5 px-4 py-1.5 text-xs font-semibold rounded-lg bg-blue-600 hover:bg-blue-500 text-white shadow-lg shadow-blue-500/20 transition cursor-pointer disabled:opacity-50"
                >
                  {isSavingCash ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Check className="w-3.5 h-3.5" />}
                  <span>Save Balance</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {editingNpsHolding && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75  animate-fade-in font-sans">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full p-6 shadow-2xl relative text-left">
            <div className="flex items-start justify-between pb-4 border-b border-slate-800">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-lg bg-teal-500/10 border border-teal-500/30 flex items-center justify-center text-teal-400">
                  <Edit3 className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-slate-100">Edit NPS Scheme Units</h3>
                  <p className="text-[11px] text-slate-400">National Pension System • Protean CRA</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setEditingNpsHolding(null)}
                className="p-1 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-slate-200 transition cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleSaveNpsUnits} className="mt-4 space-y-4">
              <div>
                <p className="text-xs font-semibold text-slate-200">{editingNpsHolding.name}</p>
                <div className="flex items-center gap-2 mt-1">
                  <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-800 text-slate-400">
                    {editingNpsHolding.source_account}
                  </span>
                  <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-teal-950/70 text-teal-400 border border-teal-800/40">
                    {editingNpsHolding.isin}
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3 p-3 rounded-xl bg-slate-950 border border-slate-800/80">
                <div>
                  <span className="text-[10px] uppercase font-semibold text-slate-500 block">Statement Units</span>
                  <span className="text-xs font-mono font-bold text-slate-300">
                    {Number(editingNpsHolding.statement_quantity).toLocaleString('en-IN', { maximumFractionDigits: 4 })}
                  </span>
                  <span className="text-[9px] text-slate-500 block">as of 30-Sep-2026</span>
                </div>
                <div>
                  <span className="text-[10px] uppercase font-semibold text-slate-500 block">Live Dynamic NAV</span>
                  <span className="text-xs font-mono font-bold text-cyan-300">
                    ₹{editingNpsHolding.current_price?.toFixed(4)}
                  </span>
                  <span className="text-[9px] text-slate-500 block">as of {editingNpsHolding.nav_date || 'latest'}</span>
                </div>
              </div>

              <div>
                <label className="text-xs font-medium text-slate-300 block mb-1">
                  New Units Count
                </label>
                <input
                  type="number"
                  step="0.0001"
                  required
                  autoFocus
                  value={editNpsUnitsValue}
                  onChange={(e) => setEditNpsUnitsValue(e.target.value)}
                  placeholder="e.g. 62000.0000"
                  className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 font-mono text-sm focus:outline-none focus:border-teal-500 transition"
                />
                <p className="text-[10px] text-slate-500 mt-1">
                  Enter updated units from your latest monthly contribution or PRAN SMS.
                </p>
              </div>

              {/* Live Preview Card */}
              <div className="p-3 rounded-lg bg-teal-950/20 border border-teal-800/40 flex items-center justify-between">
                <div>
                  <span className="text-[10px] uppercase font-semibold text-teal-400 block">Recalculated Valuation</span>
                  <span className="text-sm font-bold text-teal-200 font-mono">
                    ₹{((parseFloat(editNpsUnitsValue || 0) || 0) * (editingNpsHolding.current_price || 0)).toLocaleString('en-IN', { maximumFractionDigits: 2 })}
                  </span>
                </div>
                {parseFloat(editNpsUnitsValue) ? (
                  <div className="text-right">
                    <span className="text-[10px] text-slate-400 block">Diff from Stmt</span>
                    <span className={`text-xs font-mono font-semibold ${
                      parseFloat(editNpsUnitsValue) >= editingNpsHolding.statement_quantity
                        ? 'text-emerald-400'
                        : 'text-rose-400'
                    }`}>
                      {parseFloat(editNpsUnitsValue) >= editingNpsHolding.statement_quantity ? '+' : ''}
                      {(parseFloat(editNpsUnitsValue) - editingNpsHolding.statement_quantity).toFixed(4)} units
                    </span>
                  </div>
                ) : null}
              </div>

              {npsSaveError && (
                <div className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs">
                  {npsSaveError}
                </div>
              )}

              <div className="flex items-center justify-between pt-2 gap-2">
                {editingNpsHolding.is_quantity_overridden ? (
                  <button
                    type="button"
                    onClick={handleResetNpsUnits}
                    disabled={isSavingNpsUnits}
                    className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-amber-300 text-xs font-medium border border-slate-700 transition cursor-pointer disabled:opacity-50"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                    <span>Reset Baseline</span>
                  </button>
                ) : <div />}

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setEditingNpsHolding(null)}
                    disabled={isSavingNpsUnits}
                    className="px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-medium transition cursor-pointer"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={isSavingNpsUnits}
                    className="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-500 text-white text-xs font-semibold shadow-md shadow-teal-600/30 transition cursor-pointer disabled:opacity-50"
                  >
                    {isSavingNpsUnits ? (
                      <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                    ) : (
                      <Check className="w-3.5 h-3.5" />
                    )}
                    <span>{isSavingNpsUnits ? 'Saving...' : 'Save & Recalculate'}</span>
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Edit Quarterly Payout Modal */}
      {editingPayout && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75  animate-fade-in font-sans">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full p-6 shadow-2xl relative text-left">
            <div className="flex items-start justify-between pb-4 border-b border-slate-800">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-lg bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-center text-emerald-400">
                  <Coins className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-slate-100">Edit Quarterly Payout</h3>
                  <p className="text-[11px] text-slate-400">{editingPayout.symbol} • {editingPayout.description}</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setEditingPayout(null)}
                className="p-1 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-slate-200 transition cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleSavePayout} className="mt-4 space-y-4">
              <div>
                <label className="text-xs font-medium text-slate-300 block mb-1">
                  Payout Date (Record / Credit Date)
                </label>
                <input
                  type="date"
                  required
                  value={payoutForm.date}
                  onChange={(e) => setPayoutForm({ ...payoutForm, date: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 font-mono text-sm focus:outline-none focus:border-emerald-500 transition"
                />
              </div>

              <div>
                <label className="text-xs font-medium text-slate-300 block mb-1">
                  Description / Quarter
                </label>
                <input
                  type="text"
                  value={payoutForm.description}
                  onChange={(e) => setPayoutForm({ ...payoutForm, description: e.target.value })}
                  placeholder="e.g. Q2 FY24 Payout"
                  className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 text-sm focus:outline-none focus:border-emerald-500 transition"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-medium text-slate-300 block mb-1">
                    Units Held
                  </label>
                  <input
                    type="number"
                    step="0.0001"
                    required
                    value={payoutForm.units}
                    onChange={(e) => setPayoutForm({ ...payoutForm, units: e.target.value })}
                    className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 font-mono text-sm focus:outline-none focus:border-emerald-500 transition"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-300 block mb-1">
                    Cash Credited (₹)
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    required
                    autoFocus
                    value={payoutForm.amount}
                    onChange={(e) => setPayoutForm({ ...payoutForm, amount: e.target.value })}
                    className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 font-mono text-sm focus:outline-none focus:border-emerald-500 transition"
                  />
                </div>
              </div>

              {payoutFormError && (
                <div className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs">
                  {payoutFormError}
                </div>
              )}

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setEditingPayout(null)}
                  disabled={isSavingPayout}
                  className="px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-medium transition cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isSavingPayout}
                  className="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold shadow-md shadow-emerald-600/30 transition cursor-pointer disabled:opacity-50"
                >
                  {isSavingPayout ? (
                    <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  ) : (
                    <Check className="w-3.5 h-3.5" />
                  )}
                  <span>{isSavingPayout ? 'Saving...' : 'Save & Recalculate'}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Add Custom Quarterly Payout Modal */}
      {addingPayoutSymbol && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75  animate-fade-in font-sans">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full p-6 shadow-2xl relative text-left">
            <div className="flex items-start justify-between pb-4 border-b border-slate-800">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-lg bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-center text-emerald-400">
                  <Plus className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-slate-100">Add Quarterly Payout</h3>
                  <p className="text-[11px] text-slate-400">{addingPayoutSymbol} • New Distribution Record</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setAddingPayoutSymbol(null)}
                className="p-1 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-slate-200 transition cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleAddPayout} className="mt-4 space-y-4">
              <div>
                <label className="text-xs font-medium text-slate-300 block mb-1">
                  Payout Date (Record / Credit Date)
                </label>
                <input
                  type="date"
                  required
                  value={payoutForm.date}
                  onChange={(e) => setPayoutForm({ ...payoutForm, date: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 font-mono text-sm focus:outline-none focus:border-emerald-500 transition"
                />
              </div>

              <div>
                <label className="text-xs font-medium text-slate-300 block mb-1">
                  Description / Quarter
                </label>
                <input
                  type="text"
                  value={payoutForm.description}
                  onChange={(e) => setPayoutForm({ ...payoutForm, description: e.target.value })}
                  placeholder="e.g. Q3 FY26 Payout"
                  className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 text-sm focus:outline-none focus:border-emerald-500 transition"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-medium text-slate-300 block mb-1">
                    Units Held
                  </label>
                  <input
                    type="number"
                    step="0.0001"
                    required
                    value={payoutForm.units}
                    onChange={(e) => setPayoutForm({ ...payoutForm, units: e.target.value })}
                    className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 font-mono text-sm focus:outline-none focus:border-emerald-500 transition"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-300 block mb-1">
                    Cash Credited (₹)
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    required
                    autoFocus
                    placeholder="e.g. 12500.00"
                    value={payoutForm.amount}
                    onChange={(e) => setPayoutForm({ ...payoutForm, amount: e.target.value })}
                    className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 font-mono text-sm focus:outline-none focus:border-emerald-500 transition"
                  />
                </div>
              </div>

              {payoutFormError && (
                <div className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs">
                  {payoutFormError}
                </div>
              )}

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setAddingPayoutSymbol(null)}
                  disabled={isSavingPayout}
                  className="px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-medium transition cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isSavingPayout}
                  className="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold shadow-md shadow-emerald-600/30 transition cursor-pointer disabled:opacity-50"
                >
                  {isSavingPayout ? (
                    <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  ) : (
                    <Plus className="w-3.5 h-3.5" />
                  )}
                  <span>{isSavingPayout ? 'Adding...' : 'Add Payout'}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

    </div>
  );
}
