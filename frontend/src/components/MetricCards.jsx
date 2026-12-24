import React from 'react';
import { Wallet, TrendingUp, TrendingDown, Layers, PieChart, Percent } from 'lucide-react';

export default function MetricCards({ portfolio, isMasked = false }) {
  if (!portfolio) return null;

  const {
    total_current_value_inr = 0,
    total_invested_inr = 0,
    total_unrealized_pnl_inr = 0,
    total_pnl_percentage = 0,
    portfolio_xirr_percentage = null,
    holdings = [],
  } = portfolio;

  const isProfit = total_unrealized_pnl_inr >= 0;
  const isXirrProfit = (portfolio_xirr_percentage || 0) >= 0;

  // Calculate 1D portfolio change across all holdings
  const totalDayChangeInr = holdings.reduce((sum, h) => {
    const forex = (h.currency === 'USD') ? (h.forex_rate || (h.current_value_usd ? (h.current_value_inr / h.current_value_usd) : 95.2)) : 1.0;
    if (h.day_change !== null && h.day_change !== undefined && h.quantity) {
      return sum + (h.day_change * h.quantity * forex);
    } else if (h.day_change_percentage !== null && h.day_change_percentage !== undefined && h.current_value_inr) {
      const prev = h.current_value_inr / (1 + (h.day_change_percentage / 100));
      return sum + (h.current_value_inr - prev);
    }
    return sum;
  }, 0);
  const prevPortfolioVal = total_current_value_inr - totalDayChangeInr;
  const totalDayChangePct = prevPortfolioVal > 0 ? (totalDayChangeInr / prevPortfolioVal) * 100 : 0;

  const formatINR = (val) => {
    if (isMasked) return '₹ ••••••••';
    return new Intl.NumberFormat('en-IN', {
      style: 'currency',
      currency: 'INR',
      maximumFractionDigits: 2,
    }).format(val || 0);
  };

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
      {/* Current Portfolio Value */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 sm:p-4.5 shadow-lg relative overflow-hidden group hover:border-slate-700 transition flex flex-col justify-between h-[148px] max-h-[148px]">
        <div>
          <div className="flex items-center justify-between text-slate-400 mb-1.5">
            <span className="text-xs font-semibold uppercase tracking-wider">Net Portfolio Value</span>
            <div className="p-1.5 bg-indigo-500/10 text-indigo-400 rounded-lg">
              <Wallet className="w-4 h-4" />
            </div>
          </div>
          <div className="text-2xl font-bold text-slate-100 tracking-tight leading-tight">
            {formatINR(total_current_value_inr)}
          </div>
        </div>
        <div className="flex items-center gap-1.5 mt-auto pt-1">
          <span className={`text-xs font-semibold px-2 py-0.5 rounded-full leading-normal ${totalDayChangeInr >= 0 ? 'bg-emerald-500/10 text-emerald-400' : 'bg-rose-500/10 text-rose-400'}`}>
            {isMasked ? '••••' : `${totalDayChangeInr >= 0 ? '▲ +' : '▼ -'}${formatINR(Math.abs(totalDayChangeInr))} (${totalDayChangePct >= 0 ? '+' : ''}${totalDayChangePct.toFixed(2)}%)`}
          </span>
          <span className="text-xs text-slate-400 shrink-0">1D</span>
        </div>
        <div className="absolute inset-x-0 bottom-0 h-0.5 bg-gradient-to-r from-cyan-500 to-indigo-500"></div>
      </div>

      {/* Total Invested */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 sm:p-4.5 shadow-lg hover:border-slate-700 transition flex flex-col justify-between h-[148px] max-h-[148px]">
        <div>
          <div className="flex items-center justify-between text-slate-400 mb-1.5">
            <span className="text-xs font-semibold uppercase tracking-wider">Total Invested</span>
            <div className="p-1.5 bg-slate-800 text-slate-300 rounded-lg">
              <Layers className="w-4 h-4" />
            </div>
          </div>
          <div className="text-2xl font-bold text-slate-100 tracking-tight leading-tight">
            {formatINR(total_invested_inr)}
          </div>
        </div>
        <p className="text-xs text-slate-400 mt-auto pt-1 leading-normal">Cost basis across all assets</p>
      </div>

      {/* Unrealized P&L */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 sm:p-4.5 shadow-lg hover:border-slate-700 transition flex flex-col justify-between h-[148px] max-h-[148px]">
        <div>
          <div className="flex items-center justify-between text-slate-400 mb-1.5">
            <span className="text-xs font-semibold uppercase tracking-wider">Unrealized P&L</span>
            <div className={`p-1.5 rounded-lg ${isProfit ? 'bg-emerald-500/10 text-emerald-400' : 'bg-rose-500/10 text-rose-400'}`}>
              {isProfit ? <TrendingUp className="w-4 h-4" /> : <TrendingDown className="w-4 h-4" />}
            </div>
          </div>
          <div className={`text-2xl font-bold tracking-tight leading-tight ${isProfit ? 'text-emerald-400' : 'text-rose-400'}`}>
            {isMasked ? '₹ ••••••••' : `${isProfit ? '+' : ''}${formatINR(total_unrealized_pnl_inr)}`}
          </div>
        </div>
        <div className="flex items-center gap-1.5 mt-auto pt-1">
          <span className={`text-xs font-semibold px-2 py-0.5 rounded-full leading-normal ${isProfit ? 'bg-emerald-500/10 text-emerald-400' : 'bg-rose-500/10 text-rose-400'}`}>
            {isMasked ? '••••••' : `${isProfit ? '+' : ''}${total_pnl_percentage.toFixed(2)}%`}
          </span>
          <span className="text-xs text-slate-400 shrink-0">total returns</span>
        </div>
      </div>

      {/* Portfolio XIRR */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 sm:p-4.5 shadow-lg hover:border-slate-700 transition relative overflow-hidden group flex flex-col justify-between h-[148px] max-h-[148px]">
        <div>
          <div className="flex items-center justify-between text-slate-400 mb-1.5">
            <span className="text-xs font-semibold uppercase tracking-wider">Portfolio XIRR</span>
            <div className={`p-1.5 rounded-lg ${isXirrProfit ? 'bg-emerald-500/10 text-emerald-400' : 'bg-rose-500/10 text-rose-400'}`}>
              <Percent className="w-4 h-4" />
            </div>
          </div>
          <div className={`text-2xl font-bold tracking-tight leading-tight ${isXirrProfit ? 'text-emerald-400' : 'text-rose-400'}`}>
            {isMasked ? '••••••' : (portfolio_xirr_percentage != null ? `${portfolio_xirr_percentage > 0 ? '+' : ''}${portfolio_xirr_percentage.toFixed(2)}%` : '—')}
          </div>
        </div>
        <div className="flex items-center gap-1.5 mt-auto pt-1">
          <span className="text-xs text-slate-400 leading-normal">Annualized cashflow return</span>
        </div>
        <div className={`absolute inset-x-0 bottom-0 h-0.5 bg-gradient-to-r ${isXirrProfit ? 'from-emerald-500 to-teal-500' : 'from-rose-500 to-amber-500'}`}></div>
      </div>

      {/* Positions Count */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 sm:p-4.5 shadow-lg hover:border-slate-700 transition flex flex-col justify-between h-[148px] max-h-[148px]">
        <div>
          <div className="flex items-center justify-between text-slate-400 mb-1.5">
            <span className="text-xs font-semibold uppercase tracking-wider">Total Positions</span>
            <div className="p-1.5 bg-cyan-500/10 text-cyan-400 rounded-lg">
              <PieChart className="w-4 h-4" />
            </div>
          </div>
          <div className="text-2xl font-bold text-slate-100 tracking-tight leading-tight">
            {isMasked ? '••••' : holdings.length}
          </div>
        </div>
        <p className="text-xs text-slate-400 mt-auto pt-1 leading-normal">Equities, ETFs, REITs & Funds</p>
      </div>
    </div>
  );
}
