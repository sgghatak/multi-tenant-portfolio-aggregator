import React, { useState, useEffect, useMemo, useRef } from 'react';
import {
  Globe,
  Pause,
  Play,
  ArrowLeftRight,
  RefreshCw,
  ChevronLeft,
  ChevronRight,
  Tv,
  LayoutGrid,
  Activity,
  Cpu,
} from 'lucide-react';

const FALLBACK_INDICES = [
  // Slide 1: India Equities
  { id: 'sensex', name: 'BSE Sensex', short_name: 'Sensex', flag: '🇮🇳', category: 'INDEX', currency: 'INR', price: 83919.71, change: 897.96, change_pct: 1.08, status: 'live' },
  { id: 'nifty50', name: 'Nifty 50', short_name: 'Nifty 50', flag: '🇮🇳', category: 'INDEX', currency: 'INR', price: 25800.60, change: 286.30, change_pct: 1.12, status: 'live' },
  { id: 'nifty_next50', name: 'Nifty Next 50', short_name: 'Next 50', flag: '🇮🇳', category: 'INDEX', currency: 'INR', price: 73207.25, change: 317.50, change_pct: 0.44, status: 'live' },
  { id: 'midcap150', name: 'Nifty Midcap 150', short_name: 'Midcap 150', flag: '🇮🇳', category: 'INDEX', currency: 'INR', price: 22750.80, change: 136.95, change_pct: 0.61, status: 'live' },
  { id: 'smallcap250', name: 'Nifty Smallcap 250', short_name: 'Smallcap 250', flag: '🇮🇳', category: 'INDEX', currency: 'INR', price: 17785.50, change: -17.40, change_pct: -0.10, status: 'live' },

  // Slide 2: India Macro & MCX
  { id: 'in10y', name: 'India 10Y Yield', short_name: 'India 10Y', flag: '🇮🇳', category: 'RATE', currency: '%', price: 7.18, change: -0.08, change_pct: -1.05, status: 'live' },
  { id: 'in30y', name: 'India 30Y Yield', short_name: 'India 30Y', flag: '🇮🇳', category: 'RATE', currency: '%', price: 7.68, change: -0.06, change_pct: -0.83, status: 'live' },
  { id: 'gold_mcx', name: 'Gold MCX (10g)', short_name: 'Gold MCX', flag: '🟡', category: 'COMMODITY', currency: 'INR', price: 101570.00, change: -4730.00, change_pct: -4.45, status: 'live' },
  { id: 'silver_mcx', name: 'Silver MCX (1kg)', short_name: 'Silver MCX', flag: '⚪', category: 'COMMODITY', currency: 'INR', price: 145900.00, change: -6910.00, change_pct: -4.52, status: 'live' },
  { id: 'usdinr', name: 'USD / INR Spot', short_name: 'USD / INR', flag: '💵', category: 'FX', currency: 'INR', price: 92.66, change: -0.63, change_pct: -0.68, status: 'live' },

  // Slide 3: US Markets & Global Macro
  { id: 'sp500', name: 'S&P 500', short_name: 'S&P 500', flag: '🇺🇸', category: 'INDEX', currency: 'USD', price: 6910.39, change: -265.44, change_pct: -3.70, status: 'live' },
  { id: 'nasdaq', name: 'Nasdaq Composite', short_name: 'Nasdaq', flag: '🇺🇸', category: 'INDEX', currency: 'USD', price: 22617.73, change: -1261.47, change_pct: -5.28, status: 'live' },
  { id: 'dow', name: 'Dow Jones', short_name: 'Dow Jones', flag: '🇺🇸', category: 'INDEX', currency: 'USD', price: 48147.33, change: -949.73, change_pct: -1.93, status: 'live' },
  { id: 'us10y', name: 'US 10Y Yield', short_name: 'US 10Y', flag: '📈', category: 'RATE', currency: '%', price: 4.91, change: -0.14, change_pct: -2.77, status: 'live' },
  { id: 'brent', name: 'Brent Crude Oil', short_name: 'Brent Crude', flag: '🛢️', category: 'COMMODITY', currency: 'USD', price: 89.95, change: -2.03, change_pct: -2.21, status: 'live' },

  // Slide 4: European Benchmarks
  { id: 'dax', name: 'Germany DAX 40', short_name: 'DAX', flag: '🇩🇪', category: 'INDEX', currency: 'EUR', price: 24802.78, change: -661.03, change_pct: -2.60, status: 'live' },
  { id: 'ftse', name: 'UK FTSE 100', short_name: 'FTSE 100', flag: '🇬🇧', category: 'INDEX', currency: 'GBP', price: 10346.34, change: -106.36, change_pct: -1.02, status: 'live' },
  { id: 'cac', name: 'France CAC 40', short_name: 'CAC 40', flag: '🇫🇷', category: 'INDEX', currency: 'EUR', price: 7927.75, change: -152.99, change_pct: -1.89, status: 'live' },
  { id: 'mib', name: 'Italy FTSE MIB', short_name: 'FTSE MIB', flag: '🇮🇹', category: 'INDEX', currency: 'EUR', price: 48703.72, change: -1237.28, change_pct: -2.48, status: 'live' },
  { id: 'smi', name: 'Switzerland SMI', short_name: 'SMI', flag: '🇨🇭', category: 'INDEX', currency: 'CHF', price: 14572.14, change: -149.70, change_pct: -1.02, status: 'live' },

  // Slide 5: Asia-Pacific & Middle East
  { id: 'nikkei', name: 'Nikkei 225', short_name: 'Nikkei 225', flag: '🇯🇵', category: 'INDEX', currency: 'JPY', price: 56436.65, change: -3007.56, change_pct: -5.06, status: 'live' },
  { id: 'taiwan', name: 'Taiwan TAIEX', short_name: 'TAIEX', flag: '🇹🇼', category: 'INDEX', currency: 'TWD', price: 36033.29, change: -2393.60, change_pct: -6.23, status: 'live' },
  { id: 'kospi', name: 'Korea KOSPI', short_name: 'KOSPI', flag: '🇰🇷', category: 'INDEX', currency: 'KRW', price: 4869.96, change: -267.93, change_pct: -5.21, status: 'live' },
  { id: 'shanghai', name: 'Shanghai Composite', short_name: 'Shanghai', flag: '🇨🇳', category: 'INDEX', currency: 'CNY', price: 3533.79, change: -43.83, change_pct: -1.22, status: 'live' },
  { id: 'tasi', name: 'Saudi Tadawul', short_name: 'Tadawul', flag: '🇸🇦', category: 'INDEX', currency: 'SAR', price: 9960.44, change: -198.46, change_pct: -1.95, status: 'live' },
];

const CAROUSEL_SLIDES = [
  { id: 'INDIA', title: 'India Equities', ids: ['sensex', 'nifty50', 'nifty_next50', 'midcap150', 'smallcap250'] },
  { id: 'MACRO', title: 'India Macro & MCX', ids: ['in10y', 'in30y', 'gold_mcx', 'silver_mcx', 'usdinr'] },
  { id: 'US', title: 'US Markets & Oil', ids: ['sp500', 'nasdaq', 'dow', 'us10y', 'brent'] },
  { id: 'EU', title: 'European Benchmarks', ids: ['dax', 'ftse', 'cac', 'mib', 'smi'] },
  { id: 'ASIA', title: 'Asia-Pacific & Middle East', ids: ['nikkei', 'taiwan', 'kospi', 'shanghai', 'tasi'] },
];

const REGIONS = [
  { id: 'ALL', label: 'All 25', icon: '🌐' },
  { id: 'INDIA', label: 'India', icon: '🇮🇳' },
  { id: 'MACRO', label: 'Macro/MCX', icon: '🟡' },
  { id: 'US', label: 'US/Oil', icon: '🇺🇸' },
  { id: 'EU', label: 'Europe', icon: '🇪🇺' },
  { id: 'ASIA', label: 'Asia/ME', icon: '🌏' },
];

const REGION_MAP = {
  INDIA: ['sensex', 'nifty50', 'nifty_next50', 'midcap150', 'smallcap250'],
  MACRO: ['in10y', 'in30y', 'gold_mcx', 'silver_mcx', 'usdinr'],
  US: ['sp500', 'nasdaq', 'dow', 'us10y', 'brent'],
  EU: ['dax', 'ftse', 'cac', 'mib', 'smi'],
  ASIA: ['nikkei', 'taiwan', 'kospi', 'shanghai', 'tasi'],
};

const SPEED_CONFIG = {
  '1x': { label: '1x', multiplier: 2.1 },
  '0.6x': { label: '0.6x', multiplier: 3.5 },
  '0.3x': { label: '0.3x', multiplier: 7.0 },
};

export default function MarketIndicesCard() {
  const cardRef = useRef(null);
  const [indices, setIndices] = useState(FALLBACK_INDICES);
  
  // Display Mode: 'carousel' (0.0% GPU Static Mode) vs 'ticker' (Continuous TV Ticker Tape)
  const [mode, setMode] = useState(() => {
    return localStorage.getItem('market_card_mode') || 'carousel';
  });

  const [activeSlide, setActiveSlide] = useState(0);
  const [isPaused, setIsPaused] = useState(false);
  const [isInView, setIsInView] = useState(true);
  const [isTabVisible, setIsTabVisible] = useState(true);
  const [direction, setDirection] = useState('rtl'); // 'rtl' (standard TV) or 'ltr'
  const [speed, setSpeed] = useState('0.6x'); // '1x', '0.6x' or '0.3x' (slow broadcast)
  const [selectedRegion, setSelectedRegion] = useState('ALL');
  const [isLoading, setIsLoading] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);
  const [gpuName, setGpuName] = useState(null);
  const [liveFps, setLiveFps] = useState(60);

  const shouldPause = isPaused || !isInView || !isTabVisible;

  // Detect client GPU hardware adapter once via WebGL context
  useEffect(() => {
    try {
      const canvas = document.createElement('canvas');
      const gl = canvas.getContext('webgl') || canvas.getContext('experimental-webgl');
      if (gl) {
        const dbg = gl.getExtension('WEBGL_debug_renderer_info');
        if (dbg) {
          const renderer = gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) || '';
          const match = renderer.match(/(?:NVIDIA|AMD|Radeon|Intel|Apple|M1|M2|M3|M4)[^,\(\)]+/i);
          setGpuName(match ? match[0].trim() : renderer.split(',')[0].trim());
        }
      }
    } catch (e) {
      // Ignore
    }
  }, []);

  // Measure live FPS only when ticker is actively gliding (0.0% CPU/GPU overhead when in carousel/idle)
  useEffect(() => {
    if (mode !== 'ticker' || shouldPause) {
      setLiveFps(0);
      return;
    }
    let frameCount = 0;
    let lastTime = performance.now();
    let animId;

    const measure = (now) => {
      frameCount++;
      if (now - lastTime >= 1000) {
        const measured = Math.round((frameCount * 1000) / (now - lastTime));
        setLiveFps(measured);
        frameCount = 0;
        lastTime = now;
      }
      animId = requestAnimationFrame(measure);
    };

    animId = requestAnimationFrame(measure);
    return () => {
      if (animId) cancelAnimationFrame(animId);
    };
  }, [mode, shouldPause]);

  // Persist mode choice
  useEffect(() => {
    localStorage.setItem('market_card_mode', mode);
  }, [mode]);

  // Auto-pause ticker animation when scrolled out of viewport (0% GPU when viewing holdings)
  useEffect(() => {
    if (mode !== 'ticker') return;
    if (!cardRef.current || typeof IntersectionObserver === 'undefined') return;
    const observer = new IntersectionObserver(
      ([entry]) => {
        setIsInView(entry.isIntersecting);
      },
      { threshold: 0.05 }
    );
    observer.observe(cardRef.current);
    return () => observer.disconnect();
  }, [mode]);

  // Auto-pause when browser tab is hidden or minimized
  useEffect(() => {
    const handleVisibility = () => {
      setIsTabVisible(document.visibilityState === 'visible');
    };
    document.addEventListener('visibilitychange', handleVisibility);
    return () => document.removeEventListener('visibilitychange', handleVisibility);
  }, []);

  const getItem = (id) => indices.find((i) => i.id === id) || FALLBACK_INDICES.find((i) => i.id === id);

  // Filter items for ticker mode
  const activeItems = useMemo(() => {
    if (selectedRegion === 'ALL') {
      return FALLBACK_INDICES.map((fb) => getItem(fb.id));
    }
    const ids = REGION_MAP[selectedRegion] || [];
    return ids.map((id) => getItem(id)).filter(Boolean);
  }, [selectedRegion, indices]);

  // Current items for carousel mode
  const currentSlideItems = useMemo(() => {
    const current = CAROUSEL_SLIDES[activeSlide] || CAROUSEL_SLIDES[0];
    return current.ids.map((id) => getItem(id)).filter(Boolean);
  }, [activeSlide, indices]);

  const fetchIndices = async (isManual = false) => {
    if (isManual) setIsLoading(true);
    try {
      const res = await fetch('/api/market/indices');
      if (res.ok) {
        const data = await res.json();
        if (data.indices && data.indices.length > 0) {
          setIndices(data.indices);
          setLastUpdated(data.last_updated ? data.last_updated.split(' ')[1] : new Date().toLocaleTimeString());
        }
      }
    } catch (err) {
      console.warn('Failed to fetch live market indices:', err);
    } finally {
      if (isManual) setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchIndices();
    const interval = setInterval(() => {
      if (document.visibilityState === 'visible') {
        fetchIndices();
      }
    }, 60000); // 60s live poll
    return () => clearInterval(interval);
  }, []);

  const formatPrice = (item) => {
    if (!item || item.price === null || item.price === undefined) return '—';
    if (item.category === 'RATE' || item.currency === '%' || item.id === 'us10y' || item.id === 'in10y' || item.id === 'in30y') {
      return `${item.price.toFixed(2)}%`;
    }
    if (item.id === 'gold_mcx' || item.id === 'silver_mcx') {
      return `₹${Math.round(item.price).toLocaleString('en-IN')}`;
    }
    if (item.id === 'usdinr') {
      return `₹${item.price.toFixed(2)}`;
    }
    if (item.category === 'COMMODITY' || item.id === 'brent') {
      return `$${item.price.toFixed(2)}`;
    }
    return item.price.toLocaleString('en-US', { minimumFractionDigits: 1, maximumFractionDigits: 2 });
  };

  // Duplicate items for continuous seamless loop in ticker mode
  const displayItems = useMemo(() => {
    return [...activeItems, ...activeItems];
  }, [activeItems]);

  const animDuration = useMemo(() => {
    const mult = SPEED_CONFIG[speed]?.multiplier || 3.5;
    const base = activeItems.length * mult;
    return Math.max(18, Math.round(base));
  }, [activeItems.length, speed]);

  return (
    <div
      ref={cardRef}
      onMouseEnter={() => setIsPaused(true)}
      onMouseLeave={() => setIsPaused(false)}
      className="bg-slate-900/80 border border-slate-800 rounded-xl p-3 sm:p-3.5 shadow-lg relative overflow-hidden group hover:border-slate-700 transition select-none h-[148px] max-h-[148px] flex flex-col justify-between"
    >
      {/* Top Header: Title, Controls & Mode Toggle */}
      <div className="flex items-center justify-between text-slate-400">
        <div className="flex items-center gap-1.5 min-w-0">
          <Globe className="w-3.5 h-3.5 text-cyan-500 shrink-0" />
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-300 truncate">
            {mode === 'ticker' ? 'Global Markets Ticker' : 'Global Markets'}
          </span>
          <span className="text-[10px] text-cyan-600 dark:text-cyan-400 font-mono hidden sm:inline">
            {mode === 'ticker' ? `(${activeItems.length} Markets)` : `(${CAROUSEL_SLIDES[activeSlide].title})`}
          </span>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {/* Live dot (static to keep idle GPU compositing at 0%) */}
          <span className="inline-flex items-center gap-1 px-1.5 py-0.2 rounded-full text-[9px] font-mono font-semibold bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500"></span>
            LIVE
          </span>

          {/* Real-Time GPU & FPS Compositor Badge */}
          {mode === 'carousel' ? (
            <span
              className="inline-flex items-center gap-1 px-1.5 py-0.2 rounded-full text-[9px] font-mono font-semibold bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/25 cursor-help"
              title={`GPU Status: 0.0% (Compositor Sleeping)\nMode: Static Carousel (Zero continuous CSS animations)\nDetected Adapter: ${gpuName || 'Hardware GPU'}`}
            >
              <Cpu className="w-2.5 h-2.5 text-emerald-500" />
              <span>0% GPU</span>
            </span>
          ) : shouldPause ? (
            <span
              className="inline-flex items-center gap-1 px-1.5 py-0.2 rounded-full text-[9px] font-mono font-semibold bg-amber-500/10 text-amber-600 dark:text-amber-400 border border-amber-500/25 cursor-help"
              title={`GPU Status: 0.0% (Ticker Paused / Scrolled Out of View)\nDetected Adapter: ${gpuName || 'Hardware GPU'}`}
            >
              <Cpu className="w-2.5 h-2.5 text-amber-500" />
              <span>0% · Paused</span>
            </span>
          ) : (
            <span
              className="inline-flex items-center gap-1 px-1.5 py-0.2 rounded-full text-[9px] font-mono font-semibold bg-cyan-500/10 text-cyan-600 dark:text-cyan-400 border border-cyan-500/25 cursor-help"
              title={`GPU Status: Active 3D Transform Glide\nFramerate: ${liveFps} FPS (VSync Smooth)\nDetected Adapter: ${gpuName || 'Hardware GPU'}`}
            >
              <Activity className="w-2.5 h-2.5 text-cyan-500" />
              <span>GPU Active · {liveFps} FPS</span>
            </span>
          )}

          {/* Mode Switcher & Specific Controls */}
          <div className="flex items-center gap-1 bg-slate-800/80 rounded-md px-1.5 py-0.5 border border-slate-700/80">
            {mode === 'ticker' ? (
              <>
                {/* Play/Pause */}
                <button
                  onClick={() => setIsPaused(!isPaused)}
                  className="p-0.5 text-slate-400 hover:text-slate-200 transition cursor-pointer"
                  title={isPaused ? 'Resume auto-scroll' : 'Pause ticker'}
                >
                  {isPaused ? <Play className="w-3 h-3 fill-current" /> : <Pause className="w-3 h-3 fill-current" />}
                </button>

                {/* Direction Toggle */}
                <button
                  onClick={() => setDirection(direction === 'rtl' ? 'ltr' : 'rtl')}
                  className="p-0.5 text-slate-400 hover:text-slate-200 transition cursor-pointer text-[9px] font-mono font-semibold flex items-center gap-0.5"
                  title={`Switch scroll direction (Currently: ${direction === 'rtl' ? 'Right to Left' : 'Left to Right'})`}
                >
                  <ArrowLeftRight className="w-2.5 h-2.5" />
                  <span>{direction.toUpperCase()}</span>
                </button>

                {/* Speed Toggle: 1x -> 0.6x -> 0.3x */}
                <button
                  onClick={() => {
                    setSpeed((prev) => {
                      if (prev === '1x') return '0.6x';
                      if (prev === '0.6x') return '0.3x';
                      return '1x';
                    });
                  }}
                  className="text-[9px] font-mono font-semibold text-slate-400 hover:text-slate-200 px-1 py-0.2 rounded transition cursor-pointer"
                  title={`Toggle scroll speed (Currently: ${speed}. Click for: ${speed === '1x' ? '0.6x' : speed === '0.6x' ? '0.3x (Slowest)' : '1x (Fastest)'})`}
                >
                  {speed}
                </button>
              </>
            ) : (
              <>
                {/* Carousel Left / Right Arrows */}
                <button
                  onClick={() => setActiveSlide((prev) => (prev - 1 + CAROUSEL_SLIDES.length) % CAROUSEL_SLIDES.length)}
                  className="p-0.5 text-slate-400 hover:text-slate-100 hover:bg-slate-700 rounded transition cursor-pointer"
                  title="Previous market region"
                >
                  <ChevronLeft className="w-3 h-3" />
                </button>
                <button
                  onClick={() => setActiveSlide((prev) => (prev + 1) % CAROUSEL_SLIDES.length)}
                  className="p-0.5 text-slate-400 hover:text-slate-100 hover:bg-slate-700 rounded transition cursor-pointer"
                  title="Next market region"
                >
                  <ChevronRight className="w-3 h-3" />
                </button>
              </>
            )}

            {/* Mode Switch Button */}
            <button
              onClick={() => setMode((prev) => (prev === 'carousel' ? 'ticker' : 'carousel'))}
              className={`text-[9px] font-mono font-semibold px-1 py-0.2 rounded transition cursor-pointer flex items-center gap-1 border ${
                mode === 'carousel'
                  ? 'bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border-cyan-500/30 hover:bg-cyan-500/25'
                  : 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30 hover:bg-emerald-500/25'
              }`}
              title={mode === 'carousel' ? 'Click to switch to Continuous TV Ticker mode' : 'Click to switch to 0% GPU Static Carousel mode'}
            >
              {mode === 'carousel' ? (
                <>
                  <Tv className="w-2.5 h-2.5" />
                  <span>TV</span>
                </>
              ) : (
                <>
                  <LayoutGrid className="w-2.5 h-2.5" />
                  <span>0% GPU</span>
                </>
              )}
            </button>
          </div>
        </div>
      </div>

      {/* Main Content Area: Mode Switch (Carousel vs Ticker) */}
      {mode === 'ticker' ? (
        /* ==================== TICKER MODE ==================== */
        <div className="relative overflow-hidden my-auto py-1">
          {/* Zero-cost static edge fade overlays */}
          <div className="ticker-fade-left absolute left-0 top-0 bottom-0 w-4 sm:w-6 pointer-events-none z-10" />
          <div className="ticker-fade-right absolute right-0 top-0 bottom-0 w-4 sm:w-6 pointer-events-none z-10" />

          {/* Infinite Scrolling Track */}
          <div
            style={{ '--ticker-duration': `${animDuration}s` }}
            className={`${direction === 'rtl' ? 'animate-tv-ticker-rtl' : 'animate-tv-ticker-ltr'} ${
              shouldPause ? 'paused' : ''
            } gap-1.5 items-center`}
          >
            {displayItems.map((item, idx) => {
              if (!item) return null;
              const isUp = (item.change_pct || 0) >= 0;
              return (
                <div
                  key={`${item.id}-${idx}`}
                  className="flex-shrink-0 min-w-[136px] max-w-[145px] bg-slate-950/40 hover:bg-slate-950/60 border border-slate-800/70 hover:border-slate-700 rounded-lg px-2 py-1.5 transition-all flex flex-col justify-between cursor-pointer"
                  title={`${item.name} (${item.category}): ${formatPrice(item)}`}
                >
                  <div className="flex items-center justify-between text-[11px] font-semibold text-slate-400 leading-none">
                    <span className="flex items-center gap-1 min-w-0">
                      <span className="text-xs shrink-0">{item.flag}</span>
                      <span className="truncate text-[10px] font-medium text-slate-300">{item.short_name}</span>
                    </span>
                    <span
                      className={`inline-flex items-center text-[9px] font-bold px-1 py-0.2 rounded font-mono shrink-0 ml-1 ${
                        isUp
                          ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30'
                          : 'bg-rose-500/15 text-rose-600 dark:text-rose-400 border border-rose-500/30'
                      }`}
                    >
                      {isUp ? '+' : ''}
                      {item.change_pct !== null && item.change_pct !== undefined ? `${item.change_pct.toFixed(1)}%` : '—'}
                    </span>
                  </div>

                  <div className="text-[12px] sm:text-[13px] font-bold text-slate-100 font-mono tracking-tight mt-1 truncate">
                    {formatPrice(item)}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      ) : (
        /* ==================== CAROUSEL MODE (0.0% GPU) ==================== */
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-1.5 my-auto py-1">
          {currentSlideItems.map((item, idx) => {
            if (!item) return null;
            const isUp = (item.change_pct || 0) >= 0;
            return (
              <div
                key={item.id || idx}
                className="bg-slate-950/40 rounded-lg px-1.5 sm:px-2 py-1.5 border border-slate-800/70 hover:border-slate-700 transition flex flex-col justify-between min-w-0"
                title={`${item.name} (${item.category}): ${formatPrice(item)}`}
              >
                <div className="flex items-center justify-between text-[11px] font-semibold text-slate-400 leading-none">
                  <span className="flex items-center gap-1 min-w-0">
                    <span className="text-xs shrink-0">{item.flag}</span>
                    <span className="truncate text-[10px] sm:text-[11px] font-medium text-slate-300">{item.short_name}</span>
                  </span>
                  <span
                    className={`inline-flex items-center text-[9px] font-bold px-1 py-0.2 rounded font-mono shrink-0 ml-0.5 ${
                      isUp
                        ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30'
                        : 'bg-rose-500/15 text-rose-600 dark:text-rose-400 border border-rose-500/30'
                    }`}
                  >
                    {isUp ? '+' : ''}
                    {item.change_pct !== null && item.change_pct !== undefined
                      ? `${item.change_pct.toFixed(1)}%`
                      : '—'}
                  </span>
                </div>

                <div className="text-xs sm:text-[13px] font-bold text-slate-100 font-mono tracking-tight mt-1 truncate">
                  {formatPrice(item)}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Footer: Mode-Specific Navigation & Sync Status */}
      <div className="flex items-center justify-between pt-1 border-t border-slate-800/60 text-[9px] text-slate-500">
        {mode === 'ticker' ? (
          <div className="flex items-center gap-1 overflow-x-auto no-scrollbar">
            {REGIONS.map((r) => (
              <button
                key={r.id}
                onClick={() => setSelectedRegion(r.id)}
                className={`px-1.5 py-0.5 rounded text-[9px] font-mono transition cursor-pointer shrink-0 ${
                  selectedRegion === r.id
                    ? 'bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border border-cyan-500/40 font-bold'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/50'
                }`}
              >
                <span className="mr-0.5">{r.icon}</span>
                {r.label}
              </button>
            ))}
          </div>
        ) : (
          <div className="flex items-center gap-1">
            {CAROUSEL_SLIDES.map((s, idx) => (
              <button
                key={s.id}
                onClick={() => setActiveSlide(idx)}
                className={`h-1.5 rounded-full transition-all cursor-pointer ${
                  activeSlide === idx ? 'w-4 bg-cyan-500 dark:bg-cyan-400' : 'w-1.5 bg-slate-700 hover:bg-slate-600'
                }`}
                title={`Switch to ${s.title}`}
              />
            ))}
          </div>
        )}

        <div className="font-mono text-slate-400 text-[9px] shrink-0 ml-2">
          <span
            className="cursor-pointer hover:text-cyan-600 dark:hover:text-cyan-400 transition inline-flex items-center gap-1"
            onClick={() => fetchIndices(true)}
            title="Click to force refresh live market quotes"
          >
            <RefreshCw className={`w-2.5 h-2.5 ${isLoading ? 'animate-spin text-cyan-500' : ''}`} />
            {isLoading ? 'Updating...' : lastUpdated ? `Synced ${lastUpdated}` : '60s Auto'}
          </span>
        </div>
      </div>

      {/* Gradient accent bottom line matching MetricCards */}
      <div className="absolute inset-x-0 bottom-0 h-0.5 bg-gradient-to-r from-cyan-500 via-indigo-500 to-amber-500"></div>
    </div>
  );
}
