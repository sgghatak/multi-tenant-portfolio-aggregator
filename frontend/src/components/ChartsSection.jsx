import React, { useState, useMemo } from 'react';
import {
  PieChart as RechartsPie,
  Pie,
  Cell,
  ResponsiveContainer,
} from 'recharts';
import { TrendingUp, TrendingDown, Award } from 'lucide-react';
import { useTenant } from '../context/TenantContext';

export const ASSET_ALLOCATION_CATEGORIES = {
  INDIA_EQUITY: { label: 'India Equity', color: '#6366f1' },         // Indigo
  DEBT: { label: 'Debt', color: '#3b82f6' },                         // Blue
  FOREIGN_EQUITY: { label: 'Foreign Equity', color: '#ec4899' },     // Pink
  COMMODITIES: { label: 'Commodities', color: '#f59e0b' },           // Amber / Gold
  INDIA_REIT: { label: 'India REIT', color: '#10b981' },             // Emerald
  CASH_BANK: { label: 'Cash & Bank Balance', color: '#14b8a6' },     // Teal
  INDIA_INVIT: { label: 'India InvIT', color: '#8b5cf6' },           // Violet / Purple
  FOREIGN_REIT: {
    label: 'Foreign REIT',
    color: '#f97316',
    desc: 'Global Real Estate FoFs (PGIM, Kotak) & UCITS Property ETFs (DPYA in Paasa / INDmoney IFSC)',
  },         // Orange
};

const ASSET_COLORS = {
  INDIA_EQUITY: '#6366f1',
  DEBT: '#3b82f6',
  FOREIGN_EQUITY: '#ec4899',
  COMMODITIES: '#f59e0b',
  INDIA_REIT: '#10b981',
  CASH_BANK: '#14b8a6',
  INDIA_INVIT: '#8b5cf6',
  FOREIGN_REIT: '#f97316',
};

export function getCustomAssetCategory(h) {
  if (!h) return 'INDIA_EQUITY';
  const source = (h.source || '').toUpperCase();
  const ac = (h.asset_class || '').toUpperCase();
  const sym = (h.symbol || '').toUpperCase();
  const name = (h.name || '').toUpperCase();
  const sc = (h.sub_category || '').toUpperCase();
  const holding_id = (h.holding_id || '').toUpperCase();
  const full = `${sym} ${name} ${sc} ${holding_id}`;

  // 1. Cash & Bank Balance
  if (
    source === 'CASH' ||
    ['CASH_SAVINGS', 'INDMONEY_USD_WALLET', 'PAASA_USD_WALLET'].includes(sym) ||
    holding_id === 'CASH:BANK:SAVINGS' ||
    sc.includes('CASH & LIQUID RESERVES')
  ) {
    return 'CASH_BANK';
  }

  // 2. Debt
  if (['EPF', 'SUPERANNUATION', 'PPF', 'GRATUITY', 'INSURANCE'].includes(source) || ac === 'DEBT') {
    return 'DEBT';
  }
  if (ac === 'NPS') {
    if (full.includes('SCHEME E') || full.includes('SM008001')) {
      return 'INDIA_EQUITY';
    }
    return 'DEBT';
  }

  // 3. Commodities
  if (
    ac === 'COMMODITIES' ||
    ['GOLDBEES', 'SILVERBEES', 'SILVERIETF'].some((k) => sym.includes(k)) ||
    sym.startsWith('SGB') ||
    full.includes('GOLD') ||
    full.includes('SILVER')
  ) {
    return 'COMMODITIES';
  }

  // Check International / Foreign flag
  const isIntl =
    ac === 'INTERNATIONAL_MF' ||
    full.includes('INTERNATIONAL') ||
    full.includes('OVERSEAS') ||
    full.includes('GLOBAL') ||
    sym.startsWith('LSE~') ||
    ['INDMONEY', 'PAASA', 'PAISA'].includes(source);

  const symClean = sym.split('~').pop().trim();
  const isReitKeyword =
    full.includes('REIT') ||
    full.includes('REAL ESTATE') ||
    full.includes('PROPERTY') ||
    full.includes('PRPTY') ||
    symClean === 'DPYA';

  // 4. Foreign REIT
  if (
    (isIntl && isReitKeyword) ||
    name.includes('PGIM INDIA GLOBAL') ||
    name.includes('KOTAK INTERNATIONAL REIT')
  ) {
    return 'FOREIGN_REIT';
  }

  // 5. India InvIT
  const invitKeywords = [
    'INDIGRID', 'IRBINVIT', 'IRB INVIT', 'INDUSINVIT', 'INDUS INVIT',
    'BHINVIT', 'BHARAT HIGHWAYS', 'PGINVIT', 'POWERGRID INVIT',
    'POWERGRID', 'RIIT', 'RAAJMARG', 'ANANTAM', 'CITIUS'
  ];
  if (invitKeywords.some((k) => full.includes(k))) {
    return 'INDIA_INVIT';
  }

  // 6. India REIT
  const reitKeywords = ['EMBASSY', 'MINDSPACE', 'BROOKFIELD', 'BIRET', 'NEXUS', 'NXST', 'BAGMANE'];
  if (
    reitKeywords.some((k) => full.includes(k)) ||
    (ac === 'REIT_INVIT' && !invitKeywords.some((k) => full.includes(k)))
  ) {
    return 'INDIA_REIT';
  }

  // 7. Foreign Equity
  if (
    isIntl ||
    sym.startsWith('LSE~') ||
    ['INDMONEY', 'PAASA', 'PAISA'].includes(source) ||
    ['MON100', 'MAFANG'].includes(sym) ||
    ac === 'INTERNATIONAL_MF'
  ) {
    return 'FOREIGN_EQUITY';
  }

  // 8. India Equity
  return 'INDIA_EQUITY';
}


const DEFAULT_COLORS = ['#8b5cf6', '#ec4899', '#6366f1', '#06b6d4', '#10b981', '#f59e0b'];

export default function ChartsSection({ holdings = [], isMasked = false, copilotSlot = null }) {
  const { maskHoldingName } = useTenant();
  const [hoveredEntry, setHoveredEntry] = useState(null);
  const [selectedEntry, setSelectedEntry] = useState(null);
  const activeEntry = hoveredEntry || selectedEntry;

  if (!holdings.length) return null;

  // Total portfolio value
  const totalValue = useMemo(
    () => holdings.reduce((sum, h) => sum + (h.current_value_inr || 0), 0),
    [holdings]
  );

  // 1. Group strictly into the 8 requested Asset Categories (omit 0% categories dynamically)
  const assetAllocationData = useMemo(() => {
    const categoryMap = {};

    holdings.forEach((h) => {
      const catKey = getCustomAssetCategory(h);
      const val = h.current_value_inr || 0;
      if (!categoryMap[catKey]) {
        categoryMap[catKey] = {
          rawKey: catKey,
          name: ASSET_ALLOCATION_CATEGORIES[catKey]?.label || catKey,
          desc: ASSET_ALLOCATION_CATEGORIES[catKey]?.desc,
          color: ASSET_ALLOCATION_CATEGORIES[catKey]?.color || '#64748b',
          value: 0,
          count: 0,
        };
      }
      categoryMap[catKey].value += val;
      categoryMap[catKey].count += 1;
    });

    return Object.values(categoryMap)
      .filter((entry) => entry.value > 0)
      .map((entry) => ({
        ...entry,
        value: Math.round(entry.value),
        percentage: totalValue > 0 ? ((entry.value / totalValue) * 100).toFixed(1) : '0',
      }))
      .sort((a, b) => b.value - a.value);
  }, [holdings, totalValue]);

  // Macro Asset Allocation: Equity, Debt, Alternatives (Gold/REIT/InvIT), Cash
  const macroAllocation = useMemo(() => {
    let equityVal = 0;
    let debtVal = 0;
    let altsVal = 0;
    let cashVal = 0;

    holdings.forEach((h) => {
      const catKey = getCustomAssetCategory(h);
      const val = h.current_value_inr || 0;
      if (['INDIA_EQUITY', 'FOREIGN_EQUITY'].includes(catKey)) {
        equityVal += val;
      } else if (catKey === 'DEBT') {
        debtVal += val;
      } else if (['COMMODITIES', 'INDIA_REIT', 'INDIA_INVIT', 'FOREIGN_REIT'].includes(catKey)) {
        altsVal += val;
      } else if (catKey === 'CASH_BANK') {
        cashVal += val;
      } else {
        equityVal += val;
      }
    });

    const calcPct = (v) => (totalValue > 0 ? ((v / totalValue) * 100).toFixed(1) : '0');

    return {
      equity: calcPct(equityVal),
      debt: calcPct(debtVal),
      alts: calcPct(altsVal),
      cash: calcPct(cashVal),
    };
  }, [holdings, totalValue]);



  // 2. Top 25 Holdings by Current Value
  const topHoldings = useMemo(() => {
    return [...holdings]
      .sort((a, b) => (b.current_value_inr || 0) - (a.current_value_inr || 0))
      .slice(0, 25)
      .map((h, idx) => ({
        rank: idx + 1,
        id: h.holding_id,
        name: maskHoldingName(h.name || h.symbol, isMasked),
        symbol: h.symbol,
        assetClass: ASSET_ALLOCATION_CATEGORIES[getCustomAssetCategory(h)]?.label || h.asset_class,
        source: h.source,
        value: h.current_value_inr || 0,
        invested: h.invested_value || 0,
        pnl: h.unrealized_pnl || 0,
        pnlPct: h.pnl_percentage || 0,
        weightPct: totalValue > 0 ? ((h.current_value_inr / totalValue) * 100).toFixed(1) : '0',
      }));
  }, [holdings, totalValue, isMasked]);

  const maxValue = topHoldings[0]?.value || 1;

  const formatINR = (val) => {
    if (isMasked) return '₹••••••';
    return new Intl.NumberFormat('en-IN', {
      style: 'currency',
      currency: 'INR',
      maximumFractionDigits: 0,
    }).format(val || 0);
  };

  const formatCompactINR = (val) => {
    if (isMasked) return '••••';
    if (!val) return '₹0';
    if (val >= 1e7) return `₹${(val / 1e7).toFixed(2)} Cr`;
    if (val >= 1e5) return `₹${(val / 1e5).toFixed(1)} L`;
    return `₹${Math.round(val / 1e3)} K`;
  };


  const renderSlicePercentage = (props) => {
    const { cx, cy, midAngle, innerRadius, outerRadius, value, index } = props;
    const entry = assetAllocationData[index];
    if (!entry) return null;
    const pct = parseFloat(entry.percentage);
    if (pct < 3.0) return null;

    const RADIAN = Math.PI / 180;
    const radius = innerRadius + (outerRadius - innerRadius) * 0.52;
    const x = cx + radius * Math.cos(-midAngle * RADIAN);
    const y = cy + radius * Math.sin(-midAngle * RADIAN);

    if (isMasked || pct < 5.5) {
      return (
        <text
          key={`slice-pct-${index}`}
          x={x}
          y={y}
          fill="#ffffff"
          textAnchor="middle"
          dominantBaseline="central"
          paintOrder="stroke" stroke="#000000" strokeWidth="2.5" strokeLinejoin="round"
          className="font-mono text-xs font-bold select-none pointer-events-none"
        >
          {entry.percentage}%
        </text>
      );
    }

    const compactVal = formatCompactINR(value);
    return (
      <text
        key={`slice-pct-${index}`}
        x={x}
        y={y}
        fill="#ffffff"
        textAnchor="middle"
        dominantBaseline="central"
        paintOrder="stroke" stroke="#000000" strokeWidth="2.5" strokeLinejoin="round"
        className="font-mono font-bold select-none pointer-events-none"
      >
        <tspan x={x} dy="-0.42em" fontSize="12" fontWeight="700">{entry.percentage}%</tspan>
        <tspan x={x} dy="1.25em" fontSize="10" fill="#f8fafc" fontWeight="600" opacity={0.98}>{compactVal}</tspan>
      </text>
    );
  };

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 w-full">
      {/* Asset Allocation Side-by-Side: Donut + Comprehensive Ranked Breakdown */}
      <div className={`${copilotSlot ? 'xl:col-span-4' : 'lg:col-span-6'} bg-slate-900/80 border border-slate-800 rounded-xl p-5 shadow-lg flex flex-col justify-between h-[520px] max-h-[520px]`}>
        <div className="flex items-center justify-between mb-2">
          <div>
            <h2 className="text-sm font-bold text-slate-100 uppercase tracking-wider">Asset Allocation</h2>
            <p className="text-xs text-slate-400">Distribution across asset categories</p>
          </div>
          <span className="text-xs font-mono font-semibold px-2 py-0.5 rounded bg-slate-800 text-slate-300">
            {assetAllocationData.length} Categories
          </span>
        </div>

        {/* Cohesive Side-by-Side View: Donut on Left, Clean Breakdown on Right */}
        <div className="flex flex-col sm:flex-row items-center gap-4 my-auto py-2">
          {/* Donut Chart + Dedicated Static Readout Bar (No floating dynamic overlay) */}
          <div className="w-full sm:w-[48%] h-[380px] flex flex-col items-center justify-between shrink-0">
            {/* Chart Area with Permanent Static Center Anchor */}
            <div className="w-full h-[320px] relative flex items-center justify-center">
              <ResponsiveContainer width="100%" height="100%">
                <RechartsPie>
                  <Pie
                    data={assetAllocationData}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    innerRadius={76}
                    outerRadius={128}
                    paddingAngle={2.5}
                    isAnimationActive={false}
                    labelLine={false}
                    label={renderSlicePercentage}
                    onMouseEnter={(_, index) => setHoveredEntry(assetAllocationData[index])}
                    onMouseLeave={() => setHoveredEntry(null)}
                  >
                    {assetAllocationData.map((entry, index) => (
                      <Cell
                        key={`cell-${index}`}
                        fill={entry.color || ASSET_COLORS[entry.rawKey] || DEFAULT_COLORS[index % DEFAULT_COLORS.length]}
                        stroke="var(--chart-bg, #0f172a)"
                        strokeWidth={2}
                        onClick={() => setSelectedEntry(selectedEntry?.rawKey === entry.rawKey ? null : entry)}
                        className="cursor-pointer transition-opacity duration-200"
                        style={{
                          opacity: activeEntry && activeEntry.rawKey !== entry.rawKey ? 0.35 : 1,
                        }}
                      />
                    ))}
                  </Pie>
                </RechartsPie>
              </ResponsiveContainer>

              {/* Centered Donut Description & Amounts - Permanent Static Portfolio Anchor */}
              <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none text-center px-2">
                <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider">
                  Total Portfolio
                </span>
                <span className="text-base sm:text-lg font-bold text-slate-100 font-mono mt-0.5">
                  {formatINR(totalValue)}
                </span>
                <span className="text-[11px] text-cyan-400 font-mono font-medium mt-0.5">
                  {isMasked ? '•••' : holdings.length} Assets &bull; {assetAllocationData.length} Cat
                </span>
              </div>
            </div>

            {/* Static Detail Callout Bar in the space around the pie chart */}
            <div className="w-full px-3.5 py-2 rounded-xl bg-slate-950/70 border border-slate-800 text-xs font-mono min-h-[46px] flex items-center justify-between shadow-sm">
              {activeEntry ? (
                <div className="flex items-center justify-between w-full">
                  <div className="flex items-center gap-2 min-w-0 pr-2">
                    <span
                      className="w-2.5 h-2.5 rounded-full shrink-0 shadow-[0_0_8px_rgba(255,255,255,0.3)]"
                      style={{ backgroundColor: activeEntry.color || ASSET_COLORS[activeEntry.rawKey] }}
                    />
                    <span className="font-bold text-slate-100 truncate text-xs">{activeEntry.name}</span>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="font-bold text-slate-200">{formatINR(activeEntry.value)}</span>
                    <span className="text-cyan-400 font-bold text-[11px]">({activeEntry.percentage}%)</span>
                  </div>
                </div>
              ) : (
                <div className="grid grid-cols-4 w-full text-center font-mono">
                  <div className="flex items-center justify-center gap-1" title="Equity: India + Foreign">
                    <span className="text-slate-400 text-[10px]">Eq</span>
                    <span className="font-bold text-slate-100 text-[11px]">{macroAllocation.equity}%</span>
                  </div>
                  <div className="flex items-center justify-center gap-1" title="Debt: EPF, PPF, Superannuation, Bonds">
                    <span className="text-slate-400 text-[10px]">Debt</span>
                    <span className="font-bold text-slate-100 text-[11px]">{macroAllocation.debt}%</span>
                  </div>
                  <div className="flex items-center justify-center gap-1" title="Alternatives: Gold, Silver, REITs & InvITs">
                    <span className="text-slate-400 text-[10px]">Alts</span>
                    <span className="font-bold text-slate-100 text-[11px]">{macroAllocation.alts}%</span>
                  </div>
                  <div className="flex items-center justify-center gap-1" title="Cash & Bank Balances">
                    <span className="text-slate-400 text-[10px]">Cash</span>
                    <span className="font-bold text-slate-100 text-[11px]">{macroAllocation.cash}%</span>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Integrated 8 Categories Breakdown Cards (Description + Value + Percentage) */}
          <div className="w-full sm:w-[52%] flex flex-col gap-1.5 min-w-0 justify-center">
            {assetAllocationData.map((entry) => {
              const isHighlighted = activeEntry?.rawKey === entry.rawKey;
              const isHovered = isHighlighted;
              return (
                <div
                  key={entry.rawKey}
                  onClick={() => setSelectedEntry(selectedEntry?.rawKey === entry.rawKey ? null : entry)}
                  onMouseEnter={() => setHoveredEntry(entry)}
                  onMouseLeave={() => setHoveredEntry(null)}
                  className={`group relative flex items-center justify-between px-3.5 py-2 rounded-xl border transition-all duration-200 cursor-pointer ${
                    isHighlighted
                      ? 'shadow-md scale-[1.01]'
                      : 'hover:scale-[1.005]'
                  }`}
                  style={{
                    backgroundColor: isHighlighted ? `${entry.color}25` : `${entry.color}14`,
                    borderColor: isHighlighted ? `${entry.color}80` : `${entry.color}35`,
                  }}
                >
                  <div className="flex items-center space-x-2.5 min-w-0 pr-2">
                    <span
                      className="w-2.5 h-2.5 rounded-full shrink-0 shadow-sm transition-transform duration-200 group-hover:scale-125"
                      style={{ backgroundColor: entry.color }}
                    />
                    <span
                      className={`font-semibold text-xs truncate transition-colors ${
                        isHovered ? 'text-cyan-400' : 'text-slate-200'
                      }`}
                      title={entry.desc || entry.name}
                    >
                      {entry.name}
                    </span>
                  </div>

                  <div className="text-right shrink-0 flex items-center gap-2.5 font-mono">
                    <span className="text-xs font-bold text-slate-100">
                      {formatCompactINR(entry.value)}
                    </span>
                    <span className="text-[11px] font-semibold text-slate-400 min-w-[42px] text-right">
                      {entry.percentage}%
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Top 25 Positions by Value */}
      <div className={`${copilotSlot ? 'xl:col-span-4' : 'lg:col-span-6'} bg-slate-900/80 border border-slate-800 rounded-xl p-5 shadow-lg flex flex-col justify-between h-[520px] max-h-[520px]`}>
        <div className="flex items-center justify-between mb-3.5 shrink-0">
          <div>
            <h2 className="text-sm font-bold text-slate-100 uppercase tracking-wider flex items-center gap-2">
              <Award className="w-4 h-4 text-amber-400" />
              Top 25 Positions by Value
            </h2>
            <p className="text-xs text-slate-400">Largest portfolio allocations with returns (Scroll for Top 25)</p>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700/50">
              Top 25
            </span>
            <span className="text-xs text-slate-500 font-mono">Weight of Total</span>
          </div>
        </div>

        {/* Scrollable container filling available card height without top gap */}
        <div className="space-y-3 flex-1 min-h-0 max-h-[430px] overflow-y-auto always-visible-scrollbar pr-2">
          {topHoldings.map((h) => {
            const barWidth = Math.max(8, (h.value / maxValue) * 100);
            const isProfit = h.pnl >= 0;

            return (
              <div
                key={h.id}
                className="p-3 rounded-xl bg-slate-950/60 border border-slate-800/70 hover:border-slate-700/80 transition group"
              >
                {/* Header: Rank + Name + Class + Amounts */}
                <div className="flex items-center justify-between gap-3 mb-2">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <span
                      className={`min-w-[28px] h-6 px-1 rounded-md flex items-center justify-center text-[11px] font-bold shrink-0 ${
                        h.rank === 1
                          ? 'bg-amber-500/20 text-amber-400 border border-amber-500/30'
                          : h.rank === 2
                          ? 'bg-slate-300/20 text-slate-200 border border-slate-300/30'
                          : h.rank === 3
                          ? 'bg-amber-700/20 text-amber-500 border border-amber-700/30'
                          : 'bg-slate-800 text-slate-400 border border-slate-700/40'
                      }`}
                    >
                      #{h.rank}
                    </span>

                    <div className="min-w-0 truncate">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-xs text-slate-100 truncate group-hover:text-cyan-400 transition" title={h.name}>
                          {h.name}
                        </span>
                        <span className="text-[10px] font-semibold px-1.5 py-0.2 rounded bg-slate-800 text-slate-400 shrink-0">
                          {h.assetClass?.replace('_', ' ')}
                        </span>
                        <span className="text-[10px] font-semibold px-1.5 py-0.2 rounded bg-indigo-950/70 text-indigo-400 border border-indigo-800/40 shrink-0">
                          {h.source}
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Valuation & Returns */}
                  <div className="text-right shrink-0 flex items-center gap-3">
                    <div className="text-right">
                      <div className="font-bold font-mono text-xs text-slate-100">
                        {formatINR(h.value)}
                      </div>
                      <div className="text-[10px] text-slate-400 font-mono">
                        {h.weightPct}% of portfolio
                      </div>
                    </div>

                    <div
                      className={`flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-mono font-semibold ${
                        isProfit ? 'bg-emerald-500/10 text-emerald-400' : 'bg-rose-500/10 text-rose-400'
                      }`}
                    >
                      {isProfit ? <TrendingUp className="w-3 h-3" /> : <TrendingDown className="w-3 h-3" />}
                      <span>{isProfit ? '+' : ''}{h.pnlPct.toFixed(1)}%</span>
                    </div>
                  </div>
                </div>

                {/* Relative Allocation Bar */}
                <div className="w-full h-1.5 bg-slate-800/80 rounded-full overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-500 ${
                      h.rank === 1
                        ? 'bg-gradient-to-r from-cyan-500 to-indigo-500'
                        : 'bg-gradient-to-r from-indigo-500 to-purple-600'
                    }`}
                    style={{ width: `${barWidth}%` }}
                  ></div>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* 3. Portfolio AI Copilot (Unified Grid Column 3) */}
      {copilotSlot && (
        <div className="xl:col-span-4 h-[520px] max-h-[520px] flex flex-col">
          {copilotSlot}
        </div>
      )}
    </div>
  );
}
