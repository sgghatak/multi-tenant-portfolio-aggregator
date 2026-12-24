import React, { useState, useEffect, useCallback, Suspense, lazy } from 'react';
import Navbar from './components/Navbar';
import MetricCards from './components/MetricCards';
import MarketIndicesCard from './components/MarketIndicesCard';
import ChartsSection from './components/ChartsSection';
import HoldingsTable from './components/HoldingsTable';
import CopilotChat from './components/CopilotChat';
import ErrorBoundary from './components/ErrorBoundary';
import AuthModal from './components/AuthModal';
import { useAuth } from './context/AuthContext';
import { useTenant } from './context/TenantContext';
import {
  Loader2,
  AlertCircle,
  BarChart3,
  Calendar,
  Layers,
  ShieldAlert,
  Bot,
  FileSpreadsheet,
  PanelRightClose,
  PanelRightOpen,
  Receipt,
  TrendingUp,
  SlidersHorizontal,
} from 'lucide-react';

// Lazy-loaded heavy tab views for instant initial load and small bundle size
const PerformanceView = lazy(() => import('./components/PerformanceView'));
const PlannerFireView = lazy(() => import('./components/PlannerFireView'));
const QuarterlyResultsView = lazy(() => import('./components/QuarterlyResultsView'));
const CalendarView = lazy(() => import('./components/CalendarView'));
const LookthroughView = lazy(() => import('./components/LookthroughView'));
const OverlapView = lazy(() => import('./components/OverlapView'));
const FundAdvisoryView = lazy(() => import('./components/FundAdvisoryView'));
const TaxHarvestingView = lazy(() => import('./components/TaxHarvestingView'));
const OverviewTrajectoryStrip = lazy(() => import('./components/OverviewTrajectoryStrip'));

function TabLoadingFallback({ label }) {
  return (
    <div className="flex flex-col items-center justify-center min-h-[380px] space-y-3 bg-slate-900/40 rounded-2xl border border-slate-800/80 p-8">
      <Loader2 className="w-8 h-8 text-cyan-400 animate-spin" />
      <p className="text-xs font-semibold text-slate-400">Loading {label}...</p>
    </div>
  );
}

export default function App() {
  const { user, token, authConfig, loading: authLoading, isAuthenticated, authFetch } = useAuth();
  const { tenant, members, connectedSources, aiConfigured } = useTenant();
  const openSettingsTab = (tab) =>
    window.dispatchEvent(new CustomEvent('open-tenant-settings', { detail: { tab } }));
  const openUploadModal = () =>
    window.dispatchEvent(new CustomEvent('open-statement-upload', { detail: { category: 'AUTO' } }));
  const [portfolio, setPortfolio] = useState(null);
  const [loading, setLoading] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [error, setError] = useState(null);

  // Active Main Navigation Tab: 'holdings' | 'calendar' | 'lookthrough' | 'overlap'
  const [activeTab, setActiveTab] = useState('holdings');

  // Copilot Assistant Drawer / Sidebar visibility toggle
  const [showCopilot, setShowCopilot] = useState(true);

  // Theme state with localStorage persistence
  const [theme, setTheme] = useState(() => {
    return localStorage.getItem('portfolio_theme') || 'slate-dark';
  });

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('portfolio_theme', theme);
  }, [theme]);

  // Text scale state with localStorage persistence (default | comfortable | large)
  const [textScale, setTextScale] = useState(() => {
    return localStorage.getItem('portfolio_text_scale') || 'default';
  });

  useEffect(() => {
    document.documentElement.classList.remove('scale-default', 'scale-comfortable', 'scale-large');
    document.documentElement.classList.add(`scale-${textScale}`);
    document.documentElement.setAttribute('data-text-scale', textScale);
    localStorage.setItem('portfolio_text_scale', textScale);
  }, [textScale]);

  // Masked / Demo mode state - enabled by default on app start and login
  const [isMasked, setIsMasked] = useState(true);

  useEffect(() => {
    localStorage.setItem('portfolio_masked', isMasked ? 'true' : 'false');
  }, [isMasked]);

  // When user logs in or auth state becomes authenticated, ensure masked mode is enabled
  useEffect(() => {
    if (isAuthenticated) {
      setIsMasked(true);
    }
  }, [isAuthenticated]);

  const fetchPortfolio = useCallback(async (isManualRefresh = false) => {
    if (authConfig.auth_enabled && !token) {
      return;
    }
    if (isManualRefresh) {
      setIsRefreshing(true);
    } else {
      setLoading(true);
    }
    setError(null);

    try {
      const endpoint = isManualRefresh ? '/api/portfolio/refresh' : '/api/portfolio';
      const method = isManualRefresh ? 'POST' : 'GET';
      const res = await authFetch(endpoint, { method });

      if (!res.ok) {
        throw new Error(`Failed to load portfolio (${res.status})`);
      }

      const data = await res.json();
      setPortfolio(data);
    } catch (err) {
      console.error(err);
      setError(err.message);
    } finally {
      setLoading(false);
      setIsRefreshing(false);
    }
  }, [authConfig.auth_enabled, token, authFetch]);

  useEffect(() => {
    if (!authLoading) {
      if (!authConfig.auth_enabled || isAuthenticated) {
        fetchPortfolio();
      } else {
        setPortfolio(null);
      }
    }
  }, [authLoading, authConfig.auth_enabled, isAuthenticated, fetchPortfolio]);

  const requiresAuth = authConfig.auth_enabled && !isAuthenticated;

  // 1. Initial Authentication Check / Session Verification
  if (authLoading) {
    return (
      <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col items-center justify-center space-y-3">
        <Loader2 className="w-8 h-8 animate-spin text-cyan-400" />
        <p className="text-sm text-slate-400">Verifying session...</p>
      </div>
    );
  }

  // 2. Completely Secure Gate: Render ONLY AuthModal for unauthenticated visitors
  if (requiresAuth) {
    return (
      <div className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-4 selection:bg-cyan-500/30 selection:text-cyan-200">
        <AuthModal />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col selection:bg-cyan-500/30 selection:text-cyan-200">
      <Navbar
        onRefresh={() => fetchPortfolio(true)}
        onUploaded={(newP) => setPortfolio(newP)}
        isRefreshing={isRefreshing}
        lastSynced={portfolio?.timestamp}
        activeSources={portfolio?.active_sources}
        sourceStatuses={portfolio?.source_statuses}
        currentTheme={theme}
        onSelectTheme={setTheme}
        textScale={textScale}
        onSelectTextScale={setTextScale}
        isMasked={isMasked}
        onToggleMasked={() => setIsMasked((prev) => !prev)}
      />

      {/* Tab Navigation & Copilot Toggle Subheader */}
      <div className="border-b border-slate-900 bg-slate-950 shadow-sm sticky top-0 z-30 px-4 sm:px-6 lg:px-8 xl:px-10 py-2.5">
        <div className="flex flex-col sm:flex-row items-center justify-between gap-3">
          {/* Navigation Tabs */}
          <div className="flex items-center gap-1.5 overflow-x-auto w-full sm:w-auto pb-1 sm:pb-0 scrollbar-none">
            {[
              {
                id: 'holdings',
                label: 'Holdings Overview',
                icon: <BarChart3 className="w-4 h-4" />,
                badge: portfolio ? `${portfolio.holdings?.length || 0}` : null,
              },
              {
                id: 'performance',
                label: 'Performance',
                icon: <TrendingUp className="w-4 h-4 text-cyan-400" />,
                badge: 'TWR • Alpha',
              },
              {
                id: 'results',
                label: 'Quarterly Results',
                icon: <FileSpreadsheet className="w-4 h-4 text-amber-400" />,
                badge: 'Q2 Live',
              },
              {
                id: 'calendar',
                label: 'Cash Flow & Catalysts',
                icon: <Calendar className="w-4 h-4 text-emerald-400" />,
                badge: 'Live',
              },
              {
                id: 'lookthrough',
                label: 'Global Look-Through',
                icon: <Layers className="w-4 h-4 text-purple-400" />,
                badge: '360°',
              },
              {
                id: 'overlap',
                label: 'Fund Overlap Matrix',
                icon: <ShieldAlert className="w-4 h-4 text-amber-400" />,
                badge: 'Overlap',
              },
              {
                id: 'tax-planner',
                label: 'Tax Harvesting',
                icon: <Receipt className="w-4 h-4 text-emerald-400" />,
                badge: 'FY 26–27',
              },
              {
                id: 'planner-fire',
                label: 'Rebalance & FIRE',
                icon: <SlidersHorizontal className="w-4 h-4 text-cyan-400" />,
                badge: 'Target • FIRE',
              },
              {
                id: 'fund-advisory',
                label: 'AI Fund Advisory',
                icon: <Bot className="w-4 h-4 text-cyan-400" />,
                badge: 'Gemini AI',
              },
            ].map((tab) => {
              const isActive = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`px-3.5 py-1.5 rounded-xl text-xs font-bold transition flex items-center gap-2 cursor-pointer shrink-0 ${
                    isActive
                      ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/40 shadow-sm'
                      : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900/60 border border-transparent'
                  }`}
                >
                  {tab.icon}
                  <span>{tab.label}</span>
                  {tab.badge && (
                    <span
                      className={`text-[10px] px-1.5 py-0.2 rounded-full font-bold ${
                        isActive
                          ? 'bg-cyan-400/20 text-cyan-300'
                          : 'bg-slate-800 text-slate-500'
                      }`}
                    >
                      {tab.badge}
                    </span>
                  )}
                </button>
              );
            })}
          </div>

          {/* Right: Copilot Toggle Button */}
          <div className="flex items-center gap-2 w-full sm:w-auto justify-end">
            <button
              onClick={() => setShowCopilot((prev) => !prev)}
              className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition flex items-center gap-1.5 cursor-pointer border ${
                showCopilot
                  ? 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30 hover:bg-indigo-500/25'
                  : 'bg-slate-900 text-slate-400 border-slate-800 hover:text-slate-200'
              }`}
              title={showCopilot ? 'Hide AI Copilot Sidebar' : 'Show AI Copilot Sidebar'}
            >
              <Bot className="w-3.5 h-3.5 text-indigo-400" />
              <span>Copilot AI</span>
              {showCopilot ? (
                <PanelRightClose className="w-3.5 h-3.5 ml-1 text-slate-400" />
              ) : (
                <PanelRightOpen className="w-3.5 h-3.5 ml-1 text-slate-400" />
              )}
            </button>
          </div>
        </div>
      </div>

      <main className="flex-1 w-full px-4 sm:px-6 lg:px-8 xl:px-10 py-6 space-y-6">
        {/* Initial Auth / App Loading */}
        {(loading || authLoading) && (
          <div className="flex flex-col items-center justify-center py-24 space-y-3">
            <Loader2 className="w-8 h-8 animate-spin text-cyan-400" />
            <p className="text-sm text-slate-400">
              {authLoading ? 'Verifying session...' : 'Syncing connected household broker engines...'}
            </p>
          </div>
        )}

        {/* Error Alert */}
        {error && !loading && (
          <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-300 flex items-center justify-between text-xs">
            <div className="flex items-center gap-2">
              <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
              <span>{error}</span>
            </div>
            <button
              onClick={() => fetchPortfolio(true)}
              className="px-2.5 py-1 rounded bg-rose-500/20 hover:bg-rose-500/30 text-rose-200 font-semibold cursor-pointer"
            >
              Retry
            </button>
          </div>
        )}

        {/* Portfolio Content (Only rendered when authenticated or auth is disabled) */}
        {!loading && !requiresAuth && portfolio && (
          <>
            {activeTab === 'holdings' ? (
              <div className="space-y-6">
                {/* Empty-State Guided Onboarding Checklist for Newly Invited Households */}
                {(!portfolio.holdings || portfolio.holdings.length === 0) && (
                  <div className="p-6 rounded-2xl bg-slate-900/90 border border-cyan-500/30 shadow-xl space-y-4">
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                      <div>
                        <span className="text-[10px] font-mono uppercase tracking-wider px-2 py-0.5 rounded-full bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">
                          Workspace Setup Checklist
                        </span>
                        <h2 className="text-lg font-bold text-white mt-2">
                          Welcome to {tenant?.name || 'your Portfolio Workspace'}
                        </h2>
                        <p className="text-xs text-slate-400 mt-0.5">
                          No holdings ingested yet. Complete any of the steps below to populate your isolated household portfolio.
                        </p>
                      </div>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
                      <button
                        type="button"
                        onClick={() => openSettingsTab('members')}
                        className="p-4 rounded-xl bg-slate-950/80 hover:bg-slate-800/80 border border-slate-800 hover:border-cyan-500/40 text-left transition cursor-pointer space-y-1"
                      >
                        <div className="font-bold text-slate-100 flex items-center justify-between">
                          <span>1. Household Members</span>
                          <span className="text-[10px] font-mono text-cyan-400">{members.length || 0}</span>
                        </div>
                        <p className="text-[11px] text-slate-400">
                          Add family members &amp; statement aliases for attribution.
                        </p>
                      </button>

                      <button
                        type="button"
                        onClick={() => openSettingsTab('connections')}
                        className="p-4 rounded-xl bg-slate-950/80 hover:bg-slate-800/80 border border-slate-800 hover:border-cyan-500/40 text-left transition cursor-pointer space-y-1"
                      >
                        <div className="font-bold text-slate-100 flex items-center justify-between">
                          <span>2. Brokers &amp; Reserves</span>
                          <span className="text-[10px] font-mono text-cyan-400">{connectedSources.length}</span>
                        </div>
                        <p className="text-[11px] text-slate-400">
                          Connect Dhan, Zerodha, IBKR, or set Cash / Insurance balances.
                        </p>
                      </button>

                      <button
                        type="button"
                        onClick={openUploadModal}
                        className="p-4 rounded-xl bg-slate-950/80 hover:bg-slate-800/80 border border-slate-800 hover:border-cyan-500/40 text-left transition cursor-pointer space-y-1"
                      >
                        <div className="font-bold text-slate-100 flex items-center justify-between">
                          <span>3. Upload Statements</span>
                          <span className="text-[10px] font-mono text-emerald-400">CAS / CSV / PDF</span>
                        </div>
                        <p className="text-[11px] text-slate-400">
                          Ingest CAMS eCAS PDFs, Zerodha tradebooks, NPS, PPF, or EPF.
                        </p>
                      </button>

                      <button
                        type="button"
                        onClick={() => openSettingsTab('ai')}
                        className="p-4 rounded-xl bg-slate-950/80 hover:bg-slate-800/80 border border-slate-800 hover:border-cyan-500/40 text-left transition cursor-pointer space-y-1"
                      >
                        <div className="font-bold text-slate-100 flex items-center justify-between">
                          <span>4. AI Copilot (BYOK)</span>
                          <span className={`text-[10px] font-mono ${aiConfigured ? 'text-emerald-400' : 'text-amber-400'}`}>
                            {aiConfigured ? 'Ready' : 'Optional'}
                          </span>
                        </div>
                        <p className="text-[11px] text-slate-400">
                          Add your personal Gemini or Groq API key for AI analysis.
                        </p>
                      </button>
                    </div>
                  </div>
                )}

                {/* Row 1: Summary KPI Metrics (8 cols) + Market Pulse (4 cols) */}
                <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-stretch">
                  <div className={showCopilot ? 'xl:col-span-8' : 'xl:col-span-12'}>
                    <MetricCards portfolio={portfolio} isMasked={isMasked} />
                  </div>
                  {showCopilot && (
                    <div className="xl:col-span-4">
                      <MarketIndicesCard />
                    </div>
                  )}
                </div>

                {/* Row 1.5: Compact 1Y Market-Linked Trajectory Sparkline */}
                <Suspense fallback={null}>
                  <OverviewTrajectoryStrip
                    isMasked={isMasked}
                    onOpenPerformance={() => setActiveTab('performance')}
                  />
                </Suspense>

                {/* Row 2: Charts & Analytics Row (Asset Allocation, Top 25, Copilot AI) */}
                <ChartsSection
                  holdings={portfolio.holdings}
                  isMasked={isMasked}
                  copilotSlot={
                    showCopilot ? (
                      <CopilotChat
                        holdingsCount={portfolio.holdings.length}
                        onOpenAiSettings={() => openSettingsTab('ai')}
                      />
                    ) : null
                  }
                />

                {/* Row 3: Full Width Holdings Table */}
                <HoldingsTable
                  holdings={portfolio.holdings}
                  familySummary={portfolio.family_summary}
                  onPortfolioUpdate={(newP) => (newP ? setPortfolio(newP) : fetchPortfolio(true))}
                  isMasked={isMasked}
                />
              </div>
            ) : (
              <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
                {/* Main Content Area */}
                <div className={`${showCopilot ? 'xl:col-span-8' : 'xl:col-span-12'} space-y-6 transition-all`}>
                  {activeTab === 'performance' && (
                    <Suspense fallback={<TabLoadingFallback label="Historical Performance & Benchmarks" />}>
                      <PerformanceView isMasked={isMasked} />
                    </Suspense>
                  )}

                  {activeTab === 'results' && (
                    <Suspense fallback={<TabLoadingFallback label="Quarterly Results & Earnings" />}>
                      <QuarterlyResultsView isMasked={isMasked} />
                    </Suspense>
                  )}

                  {activeTab === 'calendar' && (
                    <Suspense fallback={<TabLoadingFallback label="Cash Flow & Catalysts Calendar" />}>
                      <CalendarView isMasked={isMasked} />
                    </Suspense>
                  )}

                  {activeTab === 'lookthrough' && (
                    <Suspense fallback={<TabLoadingFallback label="Global Look-Through" />}>
                      <LookthroughView isMasked={isMasked} />
                    </Suspense>
                  )}

                  {activeTab === 'overlap' && (
                    <ErrorBoundary>
                      <Suspense fallback={<TabLoadingFallback label="Fund Overlap Matrix" />}>
                        <OverlapView isMasked={isMasked} />
                      </Suspense>
                    </ErrorBoundary>
                  )}

                  {activeTab === 'tax-planner' && (
                    <Suspense fallback={<TabLoadingFallback label="Tax-Loss & Capital Gains Harvesting Planner" />}>
                      <TaxHarvestingView isMasked={isMasked} />
                    </Suspense>
                  )}

                  {activeTab === 'planner-fire' && (
                    <ErrorBoundary>
                      <Suspense fallback={<TabLoadingFallback label="Target Allocation, Rebalance & FIRE Planner" />}>
                        <PlannerFireView isMasked={isMasked} />
                      </Suspense>
                    </ErrorBoundary>
                  )}

                  {activeTab === 'fund-advisory' && (
                    <Suspense fallback={<TabLoadingFallback label="AI Fund Advisory & Due Diligence" />}>
                      <FundAdvisoryView isMasked={isMasked} />
                    </Suspense>
                  )}
                </div>

                {/* Docked AI Copilot Sidebar with Global Market Pulse */}
                {showCopilot && (
                  <div className="xl:col-span-4 space-y-6 sticky top-16">
                    <MarketIndicesCard />
                    <CopilotChat
                      holdingsCount={portfolio.holdings.length}
                      onOpenAiSettings={() => openSettingsTab('ai')}
                    />
                  </div>
                )}
              </div>
            )}
          </>
        )}
      </main>

      {/* Footer */}
      <footer className="border-t border-slate-900 bg-slate-950/60 py-4 text-center text-xs text-slate-500">
        Autonomous Multi-Broker Portfolio Aggregator &bull; Powered by FastAPI & React
      </footer>
    </div>
  );
}
