import React, { useEffect, useState } from 'react';
import { ResponsiveContainer, LineChart, Line, Tooltip } from 'recharts';
import { TrendingUp, ArrowRight } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

function formatPct(val) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return '—';
  const n = Number(val);
  return `${n > 0 ? '+' : ''}${n.toFixed(2)}%`;
}

function formatInrCompact(val, isMasked) {
  if (isMasked) return '₹ ••••••';
  if (val === null || val === undefined || Number.isNaN(Number(val))) return '—';
  const n = Number(val);
  const abs = Math.abs(n);
  const sign = n < 0 ? '-' : '+';
  if (abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`;
  if (abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)} L`;
  return `${sign}₹${Math.round(abs).toLocaleString('en-IN')}`;
}

export default function OverviewTrajectoryStrip({ isMasked = false, onOpenPerformance }) {
  const { authFetch } = useAuth();
  const [payload, setPayload] = useState(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const res = await authFetch(
          '/api/history/performance?range=1Y&scope=MARKET_ONLY&benchmarks=NIFTY50&granularity=weekly&auto_backfill=false'
        );
        if (!res.ok) return;
        const json = await res.json();
        if (!cancelled && json?.has_data && Array.isArray(json.series) && json.series.length > 2) {
          setPayload(json);
        }
      } catch {
        // Silent no-op on Overview if history is not yet initialized
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [authFetch]);

  if (!payload) return null;

  const kpis = payload.kpis || {};
  const chartData = payload.series.map((pt) => ({
    date: pt.date,
    portfolio: pt.twr_index,
    nifty: pt.benchmarks?.NIFTY50?.twr_index ?? null,
  }));

  return (
    <div className="bg-slate-900/60 border border-slate-800 rounded-2xl px-4 py-3 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
      <div className="flex flex-wrap items-center gap-4">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-cyan-500/15 border border-cyan-500/30 flex items-center justify-center">
            <TrendingUp className="w-4 h-4 text-cyan-400" />
          </div>
          <div>
            <div className="text-xs font-semibold text-slate-100">
              1Y Market-Linked Trajectory vs Nifty 50
            </div>
            <div className="text-[11px] text-slate-400">
              {kpis.start_date} → {kpis.end_date}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-4 text-xs">
          <div>
            <div className="text-[10px] uppercase tracking-wider text-slate-500">Portfolio TWR</div>
            <div
              className={`font-mono font-bold ${
                (kpis.period_twr_pct || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
              }`}
            >
              {formatPct(kpis.period_twr_pct)}
            </div>
          </div>
          <div>
            <div className="text-[10px] uppercase tracking-wider text-slate-500">Nifty 50</div>
            <div className="font-mono font-semibold text-slate-200">
              {formatPct(kpis.benchmark_twr_pct)}
            </div>
          </div>
          <div>
            <div className="text-[10px] uppercase tracking-wider text-slate-500">Alpha</div>
            <div
              className={`font-mono font-bold ${
                (kpis.alpha_pct || 0) >= 0 ? 'text-cyan-300' : 'text-rose-400'
              }`}
            >
              {formatPct(kpis.alpha_pct)}
            </div>
          </div>
          <div className="hidden sm:block">
            <div className="text-[10px] uppercase tracking-wider text-slate-500">1Y Mkt Gain</div>
            <div className="font-semibold text-slate-200">
              {formatInrCompact(kpis.period_market_gain_inr, isMasked)}
            </div>
          </div>
        </div>
      </div>

      <div className="flex items-center justify-between lg:justify-end gap-4">
        <div className="w-44 h-11 shrink-0">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData}>
              <Tooltip
                contentStyle={{
                  backgroundColor: 'rgba(15, 23, 42, 0.95)',
                  border: '1px solid rgba(51, 65, 85, 0.8)',
                  borderRadius: '8px',
                  fontSize: '11px',
                  padding: '4px 8px',
                }}
                formatter={(val, name) => [
                  Number(val).toFixed(1),
                  name === 'portfolio' ? 'Portfolio' : 'Nifty 50',
                ]}
              />
              <Line
                type="monotone"
                dataKey="nifty"
                stroke="#f59e0b"
                strokeWidth={1.5}
                dot={false}
                connectNulls
                isAnimationActive={false}
              />
              <Line
                type="monotone"
                dataKey="portfolio"
                stroke="#06b6d4"
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>

        <button
          type="button"
          onClick={onOpenPerformance}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-cyan-500/15 hover:bg-cyan-500/25 text-cyan-300 border border-cyan-500/30 transition-colors cursor-pointer shrink-0"
        >
          <span>Deep Dive</span>
          <ArrowRight className="w-3.5 h-3.5" />
        </button>
      </div>
    </div>
  );
}
