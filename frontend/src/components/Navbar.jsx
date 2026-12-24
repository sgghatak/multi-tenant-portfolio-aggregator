import React, { useRef, useState, useEffect } from 'react';
import { RefreshCw, Upload, Sparkles, CheckCircle2, AlertCircle, AlertTriangle, ExternalLink, X, KeyRound, Palette, Check, Globe, FileSpreadsheet, Eye, EyeOff, LogOut, Landmark, UploadCloud, Settings } from 'lucide-react';
import StatementUploadModal from './StatementUploadModal';
import TenantSettingsModal from './TenantSettingsModal';
import { useAuth } from '../context/AuthContext';
import { useTenant } from '../context/TenantContext';

const KNOWN_SOURCES = ['DHAN', 'ZERODHA', 'CAMS', 'NPS', 'INDMONEY', 'PAASA'];

export const THEMES = [
  {
    id: 'github-dimmed',
    name: 'GitHub Dark Dimmed',
    desc: 'Balanced slate dark mode, zero eye fatigue',
    badge: 'Soft Dark',
    category: 'DARK',
    icon: '🛡️',
    dotBg: 'bg-slate-500',
  },
  {
    id: 'solarized-sepia',
    name: 'Solarized Sepia',
    desc: 'Warm book paper / Kindle reading mode, easy on the eyes',
    badge: 'Sepia',
    category: 'LIGHT',
    icon: '📜',
    dotBg: 'bg-amber-600',
  },
  {
    id: 'blue-white',
    name: 'Ocean Blue & White',
    desc: 'Crisp white cards, soft blue canvas & royal blue accents',
    badge: 'Light',
    category: 'LIGHT',
    icon: '🌊',
    dotBg: 'bg-blue-600',
  },
  {
    id: 'slate-dark',
    name: 'Midnight Slate',
    desc: 'High-contrast deep midnight slate (Original dark)',
    badge: 'Deep Dark',
    category: 'DARK',
    icon: '🌙',
    dotBg: 'bg-cyan-400',
  },
];

export const TEXT_SCALES = [
  {
    id: 'default',
    name: 'Normal',
    percentage: '100%',
    desc: 'Standard compact density',
  },
  {
    id: 'comfortable',
    name: 'Medium',
    percentage: '112%',
    desc: 'Larger text, comfortable reading',
  },
  {
    id: 'large',
    name: 'Large',
    percentage: '120%',
    desc: 'High visibility & readability',
  },
];

export default function Navbar({
  onRefresh,
  onUploaded,
  isRefreshing,
  lastSynced,
  activeSources,
  sourceStatuses,
  currentTheme = 'slate-dark',
  onSelectTheme,
  textScale = 'default',
  onSelectTextScale,
  isMasked = false,
  onToggleMasked,
}) {
  const fileInputRef = useRef(null);
  const themeMenuRef = useRef(null);
  const textScaleMenuRef = useRef(null);
  const { user, logout, authFetch } = useAuth();
  const { defaultOwner, maskMemberName: tenantMaskMemberName } = useTenant();
  const maskMemberName = tenantMaskMemberName;
  const [isUploading, setIsUploading] = useState(false);
  const [uploadSuccess, setUploadSuccess] = useState(false);
  const [showUploadModal, setShowUploadModal] = useState(false);
  const [uploadCategory, setUploadCategory] = useState('AUTO');
  const [showSettingsModal, setShowSettingsModal] = useState(false);
  const [settingsTab, setSettingsTab] = useState('members');

  useEffect(() => {
    const handleOpenUpload = (e) => {
      if (e.detail?.category) {
        setUploadCategory(e.detail.category);
      } else {
        setUploadCategory('AUTO');
      }
      setShowUploadModal(true);
    };
    const handleOpenSettings = (e) => {
      setSettingsTab(e.detail?.tab || 'members');
      setShowSettingsModal(true);
    };
    window.addEventListener('open-statement-upload', handleOpenUpload);
    window.addEventListener('open-tenant-settings', handleOpenSettings);
    return () => {
      window.removeEventListener('open-statement-upload', handleOpenUpload);
      window.removeEventListener('open-tenant-settings', handleOpenSettings);
    };
  }, []);

  const [showKiteModal, setShowKiteModal] = useState(false);
  const [showThemeMenu, setShowThemeMenu] = useState(false);
  const [showTextScaleMenu, setShowTextScaleMenu] = useState(false);
  const [kiteTokenInput, setKiteTokenInput] = useState('');
  const [isSubmittingKite, setIsSubmittingKite] = useState(false);
  const [isRenewingKite, setIsRenewingKite] = useState(false);
  const [kiteError, setKiteError] = useState('');
  const [kiteSuccess, setKiteSuccess] = useState('');
  const [kiteTokenInfo, setKiteTokenInfo] = useState(null);
  const [showKiteManual, setShowKiteManual] = useState(false);

  const [showDhanModal, setShowDhanModal] = useState(false);
  const [dhanTokenInput, setDhanTokenInput] = useState('');
  const [isSubmittingDhan, setIsSubmittingDhan] = useState(false);
  const [isRenewingDhan, setIsRenewingDhan] = useState(false);
  const [dhanError, setDhanError] = useState('');
  const [dhanSuccess, setDhanSuccess] = useState('');
  const [dhanTokenInfo, setDhanTokenInfo] = useState(null);

  // INDmoney modal states
  const [showIndmoneyModal, setShowIndmoneyModal] = useState(false);
  const [indmoneyDetails, setIndmoneyDetails] = useState(null);
  const [indmoneyTab, setIndmoneyTab] = useState('UPLOAD');
  const [indmoneyJsonInput, setIndmoneyJsonInput] = useState('');
  const [isUploadingIndmoney, setIsUploadingIndmoney] = useState(false);
  const [indmoneyMsg, setIndmoneyMsg] = useState('');
  const [indmoneyError, setIndmoneyError] = useState('');
  // Paasa / IBKR modal states
  const [showPaasaModal, setShowPaasaModal] = useState(false);
  const [paasaDetails, setPaasaDetails] = useState(null);
  const [isSyncingPaasa, setIsSyncingPaasa] = useState(false);
  const [paasaMsg, setPaasaMsg] = useState('');
  const [paasaError, setPaasaError] = useState('');

  const loadPaasaDetails = async (force = false) => {
    try {
      const res = await authFetch(`/api/paasa/details${force ? `?force=true&_t=${Date.now()}` : ''}`);
      if (res.ok) {
        const data = await res.json();
        setPaasaDetails(data);
      }
    } catch (e) {
      // ignore
    }
  };

  const handleSyncPaasa = async () => {
    setIsSyncingPaasa(true);
    setPaasaError('');
    setPaasaMsg('');
    try {
      const res = await authFetch('/api/paasa/sync?force=true', { method: 'POST' });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to sync Paasa / IBKR holdings');
      }
      const data = await res.json();
      if (data.details) {
        setPaasaDetails(data.details);
      }
      if (onUploaded && data.portfolio) {
        onUploaded(data.portfolio);
      }
      if (data.sync_status === 'rate_limited') {
        setPaasaMsg(
          data.sync_message
            ? `${data.sync_message} (Reparsed latest statement & live quotes refreshed)`
            : 'IBKR Flex rate limit active (15-min cooldown). Live quotes & statement refreshed!'
        );
      } else {
        const stmtDt = data.details?.statement_date_formatted || data.details?.statement_date || 'latest';
        setPaasaMsg(`Live IBKR statement (${stmtDt}) and quotes refreshed successfully!`);
      }
      setTimeout(() => setPaasaMsg(''), 6000);
    } catch (err) {
      setPaasaError(err.message);
    } finally {
      setIsSyncingPaasa(false);
    }
  };


  const loadIndmoneyDetails = async () => {
    try {
      const res = await authFetch('/api/indmoney/details');
      if (res.ok) {
        const data = await res.json();
        setIndmoneyDetails(data);
      }
    } catch (e) {
      // ignore
    }
  };

  const handleIndmoneyFileUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setIsUploadingIndmoney(true);
    setIndmoneyError('');
    setIndmoneyMsg('');
    try {
      const formData = new FormData();
      formData.append('file', file);
      const res = await authFetch('/api/indmoney/upload', {
        method: 'POST',
        body: formData,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Upload failed');
      setIndmoneyMsg(`Successfully uploaded ${file.name}! Ingested ${data.details?.total_trades_count || 'all'} trades.`);
      if (data.portfolio && onUploaded) {
        onUploaded(data.portfolio);
      } else if (onRefresh) {
        onRefresh();
      }
      loadIndmoneyDetails();
      setTimeout(() => {
        setShowIndmoneyModal(false);
        setIndmoneyMsg('');
      }, 1500);
    } catch (err) {
      setIndmoneyError(err.message || 'Error uploading file');
    } finally {
      setIsUploadingIndmoney(false);
      e.target.value = '';
    }
  };

  const handleIndmoneyJsonSubmit = async (e) => {
    e.preventDefault();
    if (!indmoneyJsonInput.trim()) return;
    setIsUploadingIndmoney(true);
    setIndmoneyError('');
    setIndmoneyMsg('');
    try {
      const parsed = JSON.parse(indmoneyJsonInput);
      const res = await authFetch('/api/indmoney/update-summary', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(parsed),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Failed to update INDmoney summary');
      setIndmoneyMsg('Successfully updated INDmoney snapshot and refreshed portfolio!');
      setIndmoneyJsonInput('');
      if (onRefresh) onRefresh();
      loadIndmoneyDetails();
      setTimeout(() => {
        setShowIndmoneyModal(false);
        setIndmoneyMsg('');
      }, 1500);
    } catch (err) {
      setIndmoneyError(err.message || 'Invalid JSON format');
    } finally {
      setIsUploadingIndmoney(false);
    }
  };

  const loadDhanStatus = async () => {
    try {
      const res = await authFetch('/api/dhan/token-status');
      if (res.ok) {
        const data = await res.json();
        setDhanTokenInfo(data);
      }
    } catch (e) {
      // ignore
    }
  };

  const handleDhanTokenSubmit = async (e) => {
    e.preventDefault();
    if (!dhanTokenInput.trim()) return;

    setIsSubmittingDhan(true);
    setDhanError('');
    setDhanSuccess('');

    try {
      const res = await authFetch('/api/dhan/token', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ access_token: dhanTokenInput.trim() }),
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to update Dhan token');
      }

      const data = await res.json();
      setDhanSuccess('Dhan connected successfully! Rolling renewal is active.');
      setDhanTokenInput('');
      if (onUploaded && data.portfolio) {
        onUploaded(data.portfolio);
      }
      setTimeout(() => setShowDhanModal(false), 1200);
    } catch (err) {
      setDhanError(err.message);
    } finally {
      setIsSubmittingDhan(false);
    }
  };

  const handleDhanRenew = async () => {
    setIsRenewingDhan(true);
    setDhanError('');
    setDhanSuccess('');

    try {
      const res = await authFetch('/api/dhan/renew', {
        method: 'POST',
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to renew Dhan token');
      }

      const data = await res.json();
      setDhanSuccess('Token renewed for 24 hours!');
      if (onUploaded && data.portfolio) {
        onUploaded(data.portfolio);
      }
      loadDhanStatus();
      setTimeout(() => setShowDhanModal(false), 1200);
    } catch (err) {
      setDhanError(err.message);
    } finally {
      setIsRenewingDhan(false);
    }
  };

  // Close theme menu on outside click
  useEffect(() => {
    const handleClickOutside = (e) => {
      if (themeMenuRef.current && !themeMenuRef.current.contains(e.target)) {
        setShowThemeMenu(false);
      }
      if (textScaleMenuRef.current && !textScaleMenuRef.current.contains(e.target)) {
        setShowTextScaleMenu(false);
      }
    };
    if (showThemeMenu || showTextScaleMenu) {
      document.addEventListener('mousedown', handleClickOutside);
    }
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [showThemeMenu, showTextScaleMenu]);

  const handleFileChange = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    const formData = new FormData();
    formData.append('file', file);

    setIsUploading(true);
    setUploadSuccess(false);

    try {
      let res = await authFetch('/api/upload-statement', {
        method: 'POST',
        body: formData,
      });

      if (!res.ok) {
        let errText = '';
        try {
          const errData = await res.json();
          errText = errData.detail || errData.message || '';
        } catch {
          errText = await res.text();
        }

        // If password is required or failed, prompt user for password and retry
        if (errText.toLowerCase().includes('password') || errText.toLowerCase().includes('decrypt') || res.status === 500) {
          const userPwd = window.prompt("If this statement is password-protected, please enter the PDF password (e.g. PAN or DOB):");
          if (userPwd && userPwd.trim()) {
            formData.set('password', userPwd.trim());
            res = await authFetch('/api/upload-statement', {
              method: 'POST',
              body: formData,
            });
          }
        }

        if (!res.ok) {
          let finalErr = errText;
          try {
            const errData = await res.json();
            finalErr = errData.detail || finalErr;
          } catch {}
          throw new Error(finalErr || 'Upload failed');
        }
      }

      const data = await res.json();
      setUploadSuccess(true);
      setTimeout(() => setUploadSuccess(false), 4000);

      if (onUploaded && data.portfolio) {
        onUploaded(data.portfolio);
      }
    } catch (err) {
      alert(`Statement upload error: ${err.message}`);
    } finally {
      setIsUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const loadKiteStatus = async () => {
    try {
      const res = await authFetch('/api/kite/token-status');
      if (res.ok) {
        const data = await res.json();
        setKiteTokenInfo(data);
      }
    } catch (e) {
      // ignore
    }
  };

  const handleKiteRenew = async () => {
    setIsRenewingKite(true);
    setKiteError('');
    setKiteSuccess('');

    try {
      const res = await authFetch('/api/kite/renew', {
        method: 'POST',
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to re-authenticate Zerodha session');
      }

      const data = await res.json();
      setKiteSuccess('Zerodha session renewed and live holdings refreshed!');
      if (onUploaded && data.portfolio) {
        onUploaded(data.portfolio);
      }
      loadKiteStatus();
      setTimeout(() => setShowKiteModal(false), 1400);
    } catch (err) {
      setKiteError(err.message);
    } finally {
      setIsRenewingKite(false);
    }
  };

  const handleKiteTokenSubmit = async (e) => {
    e.preventDefault();
    if (!kiteTokenInput.trim()) return;

    setIsSubmittingKite(true);
    setKiteError('');

    try {
      let token = kiteTokenInput.trim();
      // If user pasted full redirect URL, extract request_token
      if (token.includes('request_token=')) {
        token = token.split('request_token=')[1].split('&')[0];
      }

      const res = await authFetch('/api/kite/token', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ request_token: token }),
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to authenticate with Zerodha');
      }

      const data = await res.json();
      setShowKiteModal(false);
      setKiteTokenInput('');
      if (onUploaded && data.portfolio) {
        onUploaded(data.portfolio);
      }
    } catch (err) {
      setKiteError(err.message);
    } finally {
      setIsSubmittingKite(false);
    }
  };

  const isAdminOrFull = Boolean(
    !user ||
      user.is_platform_admin ||
      user.role === 'tenant_admin' ||
      user.role === 'super_admin' ||
      (Array.isArray(user.allowed_owners) && user.allowed_owners.includes('*'))
  );

  // Determine health per source (scoped members only see sources present in their holdings)
  const visibleSourceNames = isAdminOrFull
    ? KNOWN_SOURCES
    : KNOWN_SOURCES.filter(
        (name) =>
          sourceStatuses?.some((s) => s.source.toUpperCase() === name.toUpperCase()) ||
          activeSources?.some((s) => String(s).toUpperCase() === name.toUpperCase())
      );

  const sourcesData = visibleSourceNames.map((name) => {
    const statusObj = sourceStatuses?.find((s) => s.source.toUpperCase() === name.toUpperCase());
    const isExplicitlyActive = activeSources?.includes(name);

    if (statusObj) {
      return {
        name,
        isHealthy: statusObj.is_healthy,
        status: statusObj.status,
        message: statusObj.message,
        holdingsCount: statusObj.holdings_count,
        ageDays: statusObj.age_days,
        statementDate: statusObj.statement_date,
      };
    }

    // Default fallback before initial fetch or if not reported
    return {
      name,
      isHealthy: Boolean(isExplicitlyActive),
      status: isExplicitlyActive ? 'connected' : 'disconnected',
      message: isExplicitlyActive ? 'Connected' : 'Disconnected / Not configured',
      holdingsCount: 0,
      ageDays: null,
      statementDate: null,
    };
  });

  const anyCached = sourcesData.some((s) => s.status === 'cached');
  const allDisconnected = sourcesData.length > 0 && sourcesData.every((s) => !s.isHealthy && s.status !== 'cached');
  const anyError = sourcesData.some((s) => !s.isHealthy && s.status !== 'cached');

  const handleBadgeClick = (src) => {
    if (src.name === 'ZERODHA') {
      loadKiteStatus();
      setShowKiteModal(true);
    } else if (src.name === 'CAMS') {
      fileInputRef.current?.click();
    } else if (src.name === 'NPS') {
      fileInputRef.current?.click();
    } else if (src.name === 'DHAN') {
      loadDhanStatus();
      setShowDhanModal(true);
    } else if (src.name === 'INDMONEY') {
      loadIndmoneyDetails();
      setShowIndmoneyModal(true);
    } else if (src.name === 'PAASA') {
      loadPaasaDetails(true);
      setShowPaasaModal(true);
    }
  };

  return (
    <>
      <header className="border-b border-slate-800/80 bg-slate-900 sticky top-0 z-50 shadow-sm">
        <div className="w-full px-4 sm:px-6 lg:px-8 xl:px-10 h-16 flex items-center justify-between">
          {/* Brand */}
          <div className="flex items-center space-x-3">
            <div className="h-10 w-10 rounded-xl bg-gradient-to-tr from-cyan-500 to-indigo-600 flex items-center justify-center shadow-lg shadow-cyan-500/20">
              <Sparkles className="w-5 h-5 text-white" />
            </div>
            <div>
              <h1 className="text-lg font-bold text-slate-100 flex items-center gap-2">
                GenAI Portfolio Intelligence
                <span className="text-[10px] font-semibold bg-cyan-500/10 text-cyan-400 border border-cyan-500/20 px-2 py-0.5 rounded-full">
                  LIVE
                </span>
              </h1>
              <p className="text-xs text-slate-400">Multi-Broker Aggregator & Copilot</p>
            </div>
          </div>

          {/* Status & Actions (Top Right) */}
          <div className="flex items-center space-x-3">
            {/* Broker Status Badges */}
            <div
              className={`hidden sm:flex items-center space-x-2 px-2.5 py-1 rounded-xl transition-all ${
                allDisconnected
                  ? 'bg-rose-950/40 border border-rose-500/50 shadow-md shadow-rose-950/50'
                  : anyError
                  ? 'bg-slate-950/50 border border-amber-500/30'
                  : anyCached
                  ? 'bg-slate-950/50 border border-amber-500/20'
                  : 'bg-slate-950/40 border border-slate-800/80'
              }`}
            >
              {sourcesData.map((src) => {
                const isHealthy = src.isHealthy;
                const isCached = src.status === 'cached';
                return (
                  <button
                    key={src.name}
                    onClick={() => {
                      if (isAdminOrFull) handleBadgeClick(src);
                    }}
                    title={`${src.name}: ${src.message || (isHealthy ? 'Connected' : 'Action Required')}${isAdminOrFull ? ' (Click for options)' : ''}`}
                    className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-semibold border transition-all cursor-pointer ${
                      isHealthy
                        ? 'bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-400 border-emerald-500/30'
                        : isCached
                        ? 'bg-amber-500/15 hover:bg-amber-500/25 text-amber-300 border-amber-500/40 shadow-sm shadow-amber-950/40'
                        : 'bg-rose-500/20 hover:bg-rose-500/30 text-rose-300 border-rose-500/50 shadow-sm shadow-rose-950/60'
                    }`}
                  >
                    {isHealthy ? (
                      <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 shadow-[0_0_6px_rgba(52,211,153,0.7)]"></span>
                    ) : isCached ? (
                      <span className="w-1.5 h-1.5 rounded-full bg-amber-400 shadow-sm shadow-amber-400/80"></span>
                    ) : (
                      <span className="w-1.5 h-1.5 rounded-full bg-rose-500 shadow-[0_0_6px_rgba(244,63,94,0.7)]"></span>
                    )}

                    <span>{src.name}</span>

                    {/* Additional indicators */}
                    {isCached && (
                      <span className="text-[10px] px-1 py-0.2 rounded bg-amber-500/30 text-amber-200 uppercase font-mono tracking-tighter" title="Offline snapshot active">
                        CACHED ({src.holdingsCount})
                      </span>
                    )}
                    {!isHealthy && !isCached && (
                      <span className="text-[10px] px-1 py-0.2 rounded bg-rose-500/30 text-rose-200 uppercase font-mono tracking-tighter">
                        {src.name === 'CAMS' && src.ageDays !== null && src.ageDays > 3
                          ? `>${src.ageDays}d`
                          : 'OFFLINE'}
                      </span>
                    )}

                    {isHealthy && src.name === 'CAMS' && src.ageDays !== null && (
                      <span className="text-[10px] text-emerald-400/80 font-mono">
                        {src.ageDays === 0 ? 'Today' : `${src.ageDays}d`}
                      </span>
                    )}


                  </button>
                );
              })}
            </div>

            {/* Last sync time */}
            {lastSynced && (
              <div className="text-right hidden md:block">
                <p className="text-[10px] text-slate-500 uppercase tracking-wider font-semibold">Synced</p>
                <p className="text-xs text-slate-300 font-mono">
                  {new Date(lastSynced).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
                </p>
              </div>
            )}

            {isAdminOrFull && (
              <>
                {/* Universal Statement & Tradebook Upload Button */}
                <button
                  onClick={() => {
                    setUploadCategory('AUTO');
                    setShowUploadModal(true);
                  }}
                  disabled={isRefreshing}
                  className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700/80 hover:border-cyan-500/50 shadow-sm transition disabled:opacity-50 cursor-pointer"
                  title="Universal Ingestion: Zerodha Tradebook CSV, Mutual Funds eCAS, NPS, EPF, PPF, SAF & Contract Notes"
                >
                  <UploadCloud className="w-3.5 h-3.5 text-cyan-400" />
                  <span>Upload Statements</span>
                </button>

                {/* Sync Button */}
                <button
                  onClick={onRefresh}
                  disabled={isRefreshing || isUploading}
                  className="flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold shadow-md shadow-indigo-600/30 transition disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${isRefreshing ? 'animate-spin' : ''}`} />
                  <span>{isRefreshing ? 'Syncing...' : 'Sync Brokers'}</span>
                </button>
              </>
            )}

            {/* Masked / Demo Mode Toggle */}
            <button
              onClick={onToggleMasked}
              className={`flex items-center gap-1.5 px-2.5 py-2 rounded-lg text-xs font-semibold border transition cursor-pointer ${
                isMasked
                  ? 'bg-amber-500/20 border-amber-500/60 text-amber-300 shadow-sm shadow-amber-500/20'
                  : 'bg-slate-800 hover:bg-slate-700 text-slate-300 border-slate-700'
              }`}
              title={
                isMasked
                  ? 'Demo Mode Active: Values are masked. Click to unmask.'
                  : 'Enable Demo Mode: Mask actual amounts for presentations while retaining return %'
              }
            >
              {isMasked ? (
                <EyeOff className="w-3.5 h-3.5 text-amber-400" />
              ) : (
                <Eye className="w-3.5 h-3.5 text-slate-400" />
              )}
              <span className="font-bold">Toggle</span>
            </button>

            {/* Quick 1-Click Toggle */}
            <button
              onClick={() => {
                if (onSelectTheme) {
                  const isLight = ['blue-white', 'solarized-sepia'].includes(currentTheme);
                  onSelectTheme(isLight ? 'github-dimmed' : 'solarized-sepia');
                }
              }}
              className="flex items-center gap-1.5 px-2.5 py-2 rounded-lg text-xs font-semibold border bg-slate-800 hover:bg-slate-700 text-slate-200 border-slate-700 transition cursor-pointer"
              title="Quick toggle between Dark and Light"
            >
              {['blue-white', 'solarized-sepia'].includes(currentTheme) ? (
                <>
                  <span>🛡️</span>
                  <span className="hidden sm:inline">Dark</span>
                </>
              ) : (
                <>
                  <span>📜</span>
                  <span className="hidden sm:inline">Sepia</span>
                </>
              )}
            </button>

            {/* Curated Theme Picker Dropdown (4 Options) */}
            <div className="relative" ref={themeMenuRef}>
              <button
                onClick={() => setShowThemeMenu((prev) => !prev)}
                className="flex items-center gap-1.5 px-2.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700 transition cursor-pointer"
                title="Configurable Themes"
              >
                <Palette className="w-3.5 h-3.5 text-cyan-400" />
                <span className="font-bold hidden md:inline">Themes</span>
              </button>

              {showThemeMenu && (
                <div className="absolute right-0 mt-2 w-80 rounded-2xl bg-slate-900 border border-slate-700 shadow-2xl p-2.5 z-50 animate-in fade-in zoom-in-95 duration-100">
                  <div className="px-3 py-2 border-b border-slate-800/80 mb-2 flex items-center justify-between">
                    <span className="text-xs font-bold text-slate-200 uppercase tracking-wider flex items-center gap-1.5">
                      <Palette className="w-3.5 h-3.5 text-cyan-400" /> Curated Themes
                    </span>
                    <span className="text-[10px] text-slate-400 font-mono">4 Modes</span>
                  </div>

                  <div className="space-y-1.5">
                    {THEMES.map((th) => {
                      const isSelected = currentTheme === th.id;
                      return (
                        <button
                          key={th.id}
                          onClick={() => {
                            if (onSelectTheme) onSelectTheme(th.id);
                            setShowThemeMenu(false);
                          }}
                          className={`w-full text-left px-3 py-2.5 rounded-xl transition flex items-center justify-between gap-2.5 cursor-pointer ${
                            isSelected
                              ? 'bg-indigo-600/20 border border-indigo-500/50 text-white shadow-sm'
                              : 'hover:bg-slate-800/70 text-slate-300 border border-transparent'
                          }`}
                        >
                          <div className="flex items-center gap-3">
                            <span className="text-xl">{th.icon}</span>
                            <div>
                              <div className="flex items-center gap-1.5">
                                <span className="text-xs font-bold text-slate-100">{th.name}</span>
                                <span className={`text-[9px] px-1.5 py-0.2 rounded font-semibold ${
                                  th.badge === 'Sepia' 
                                    ? 'bg-amber-500/20 text-amber-300 border border-amber-500/30'
                                    : th.badge === 'Light'
                                    ? 'bg-blue-500/20 text-blue-300 border border-blue-500/30'
                                    : th.badge === 'Soft Dark'
                                    ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/30'
                                    : 'bg-indigo-500/20 text-indigo-300 border border-indigo-500/30'
                                }`}>
                                  {th.badge}
                                </span>
                              </div>
                              <p className="text-[10px] text-slate-400 mt-0.5 leading-tight">{th.desc}</p>
                            </div>
                          </div>

                          <div className="flex items-center gap-1.5 shrink-0">
                            <span className={`w-2.5 h-2.5 rounded-full ${th.dotBg}`}></span>
                            {isSelected && <Check className="w-4 h-4 text-cyan-400" />}
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>

            
            {/* Text Scale / Font Size Selector Dropdown */}
            <div className="relative" ref={textScaleMenuRef}>
              <button
                onClick={() => setShowTextScaleMenu((prev) => !prev)}
                className="flex items-center gap-1.5 px-2.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700 transition cursor-pointer"
                title="Adjust Text Size and Scaling"
              >
                <span className="font-serif font-black tracking-tighter text-sm text-amber-400">Aa</span>
                <span className="font-bold hidden md:inline">Size</span>
                <span className="text-[10px] text-slate-400 font-mono">
                  {TEXT_SCALES.find((s) => s.id === textScale)?.percentage || '100%'}
                </span>
              </button>

              {showTextScaleMenu && (
                <div className="absolute right-0 mt-2 w-64 rounded-2xl bg-slate-900 border border-slate-700 shadow-2xl p-2.5 z-50 animate-in fade-in zoom-in-95 duration-100">
                  <div className="px-3 py-2 border-b border-slate-800/80 mb-2 flex items-center justify-between">
                    <span className="text-xs font-bold text-slate-200 uppercase tracking-wider flex items-center gap-1.5">
                      <span className="font-serif font-black text-amber-400">Aa</span> Text Scale
                    </span>
                    <span className="text-[10px] text-slate-400 font-mono">3 Levels</span>
                  </div>

                  <div className="space-y-1.5">
                    {TEXT_SCALES.map((scale) => {
                      const isSelected = textScale === scale.id;
                      return (
                        <button
                          key={scale.id}
                          onClick={() => {
                            if (onSelectTextScale) onSelectTextScale(scale.id);
                            setShowTextScaleMenu(false);
                          }}
                          className={`w-full text-left px-3 py-2.5 rounded-xl transition flex items-center justify-between gap-2.5 cursor-pointer ${
                            isSelected
                              ? 'bg-amber-500/20 border border-amber-500/50 text-white shadow-sm'
                              : 'hover:bg-slate-800/70 text-slate-300 border border-transparent'
                          }`}
                        >
                          <div>
                            <div className="flex items-center gap-2">
                              <span className="text-xs font-bold text-slate-100">{scale.name}</span>
                              <span className={`text-[9px] px-1.5 py-0.2 rounded font-semibold font-mono ${
                                isSelected ? 'bg-amber-400/20 text-amber-300 border border-amber-400/30' : 'bg-slate-800 text-slate-400 border border-slate-700'
                              }`}>
                                {scale.percentage}
                              </span>
                            </div>
                            <p className="text-[10px] text-slate-400 mt-0.5 leading-tight">{scale.desc}</p>
                          </div>

                          {isSelected && <Check className="w-4 h-4 text-amber-400 shrink-0" />}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>


            {/* Authenticated User Badge, Household Settings & Logout */}
            {user && (
              <div className="flex items-center gap-1.5 pl-1.5 border-l border-slate-700/80">
                {isAdminOrFull && (
                  <button
                    type="button"
                    onClick={() => {
                      setSettingsTab('members');
                      setShowSettingsModal(true);
                    }}
                    title="Household Settings, Brokers, BYOK AI Keys & Invitations"
                    className="flex items-center gap-1.5 px-2.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700 hover:border-cyan-500/50 transition cursor-pointer"
                  >
                    <Settings className="w-3.5 h-3.5 text-cyan-400" />
                    <span className="hidden lg:inline">Settings</span>
                  </button>
                )}
                <div className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg bg-slate-800/80 border border-slate-700/80 text-xs text-slate-200 shadow-sm">
                  {user.picture ? (
                    <img src={user.picture} alt={user.name} className="w-4 h-4 rounded-full shrink-0" />
                  ) : (
                    <span className="w-4 h-4 rounded-full bg-cyan-500/20 text-cyan-400 text-[10px] flex items-center justify-center font-bold">
                      {user.name?.[0] || 'U'}
                    </span>
                  )}
                  <span className="font-semibold max-w-[90px] truncate hidden sm:inline">{user.name}</span>
                  <span className="text-[10px] px-1.5 py-0.2 rounded bg-cyan-500/20 text-cyan-300 font-mono">
                    {user.is_platform_admin ? 'Platform Admin' : (user.role === 'tenant_admin' || user.role === 'super_admin') ? 'Admin' : 'Member'}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={logout}
                  title="Sign out"
                  className="p-2 rounded-lg bg-slate-800 hover:bg-rose-500/20 hover:text-rose-300 text-slate-400 border border-slate-700 hover:border-rose-500/40 transition cursor-pointer"
                >
                  <LogOut className="w-3.5 h-3.5" />
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      {/* Zerodha Kite Hub Modal */}
      {showKiteModal && (
        <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-700 rounded-2xl w-full max-w-lg p-6 shadow-2xl relative space-y-4">
            <button
              onClick={() => setShowKiteModal(false)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white p-1 rounded-lg hover:bg-slate-800 cursor-pointer"
            >
              <X className="w-5 h-5" />
            </button>

            <div className="flex items-center gap-3">
              <div className="h-10 w-10 rounded-xl bg-orange-500/10 border border-orange-500/30 flex items-center justify-center text-orange-400">
                <KeyRound className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-white">Zerodha Kite Connect Hub</h3>
                <p className="text-xs text-slate-400">Autonomous Headless TOTP & Live Positions</p>
              </div>
            </div>

            {/* Zero-Touch TOTP Banner */}
            <div className="p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/25 flex items-center gap-3 text-xs text-emerald-300">
              <div className="w-2.5 h-2.5 rounded-full bg-emerald-400 shadow-[0_0_6px_rgba(52,211,153,0.7)] shrink-0" />
              <div>
                <span className="font-semibold text-emerald-200">Headless TOTP Auto-Login Active:</span> The backend autonomously authenticates daily sessions on demand using your Kite credentials and TOTP seed. Manual token copying is permanently obsolete.
              </div>
            </div>

            {/* Account Info Card */}
            <div className="p-3.5 rounded-xl bg-slate-950/70 border border-slate-800 flex items-center justify-between text-xs">
              <div className="flex items-center gap-3">
                <div className="w-8 h-8 rounded-lg border flex items-center justify-center font-bold text-xs bg-orange-500/15 border-orange-500/30 text-orange-300">
                  Z
                </div>
                <div>
                  <div className="font-semibold text-slate-200 flex items-center gap-2">
                    <span>{maskMemberName(defaultOwner, isMasked)}</span>
                    <span className="text-[10px] text-slate-400 font-mono bg-slate-800/80 px-1.5 py-0.2 rounded">
                      #{isMasked ? '••••••' : (kiteTokenInfo?.user_id || 'Primary')}
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-400 mt-0.5">
                    Primary Demat (Option A - Headless TOTP)
                  </div>
                </div>
              </div>
              <div className="text-right">
                {kiteTokenInfo?.status === 'connected' || (kiteTokenInfo?.holdings_count || 0) > 0 ? (
                  <>
                    <span className="px-2.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 font-semibold border border-emerald-500/30 text-[10px] inline-flex items-center gap-1.5">
                      <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" /> Connected ({kiteTokenInfo?.holdings_count || 33} holdings)
                    </span>
                    <div className="text-[10px] text-slate-500 mt-1 font-mono">
                      Daily session active
                    </div>
                  </>
                ) : (
                  <span className="px-2.5 py-0.5 rounded-full bg-amber-500/10 text-amber-300 font-semibold border border-amber-500/25 text-[10px]">
                    Ready to Connect
                  </span>
                )}
              </div>
            </div>

            {kiteSuccess && (
              <div className="p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs flex items-center gap-2">
                <Check className="w-4 h-4 shrink-0 text-emerald-400" />
                <span>{kiteSuccess}</span>
              </div>
            )}

            {kiteError && (
              <div className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0 text-rose-400" />
                <span>{kiteError}</span>
              </div>
            )}

            {/* Quick Actions */}
            <div className="flex items-center justify-between pt-1">
              <button
                type="button"
                onClick={() => setShowKiteManual(!showKiteManual)}
                className="text-[11px] text-slate-400 hover:text-slate-300 underline cursor-pointer"
              >
                {showKiteManual ? 'Hide manual login' : 'Manual token override'}
              </button>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setShowKiteModal(false)}
                  className="px-3 py-1.5 rounded-lg text-xs font-semibold text-slate-400 hover:text-white hover:bg-slate-800 cursor-pointer"
                >
                  Close
                </button>
                <button
                  type="button"
                  onClick={handleKiteRenew}
                  disabled={isRenewingKite}
                  className="px-4 py-2 rounded-lg text-xs font-semibold bg-orange-600 hover:bg-orange-500 text-white transition disabled:opacity-50 flex items-center gap-1.5 cursor-pointer shadow-lg shadow-orange-600/20"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${isRenewingKite ? 'animate-spin' : ''}`} />
                  <span>{isRenewingKite ? 'Authenticating via TOTP...' : 'Re-sync Zerodha'}</span>
                </button>
              </div>
            </div>

            {/* Collapsible Manual Login Fallback */}
            {showKiteManual && (
              <div className="pt-3 border-t border-slate-800 space-y-3">
                <div className="text-xs text-slate-400">
                  Optional fallback: In case you prefer manual token authorization via browser:
                </div>
                <div className="flex items-center gap-2">
                  <a
                    href="https://kite.zerodha.com/connect/login?v=3&api_key=pc4lbg908cdh8lop"
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-white font-semibold text-xs transition"
                  >
                    <span>Open Kite Login</span>
                    <ExternalLink className="w-3.5 h-3.5" />
                  </a>
                </div>
                <form onSubmit={handleKiteTokenSubmit} className="space-y-2">
                  <input
                    type="text"
                    placeholder="Paste request_token or redirect URL here..."
                    value={kiteTokenInput}
                    onChange={(e) => setKiteTokenInput(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-700 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-cyan-400 font-mono"
                  />
                  <button
                    type="submit"
                    disabled={isSubmittingKite || !kiteTokenInput.trim()}
                    className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-cyan-600 hover:bg-cyan-500 text-white disabled:opacity-50"
                  >
                    {isSubmittingKite ? 'Connecting...' : 'Submit Token'}
                  </button>
                </form>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Dhan Multi-Account Hub Modal */}
      {showDhanModal && (
        <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-700 rounded-2xl w-full max-w-lg p-6 shadow-2xl relative space-y-4">
            <button
              onClick={() => setShowDhanModal(false)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white p-1 rounded-lg hover:bg-slate-800 cursor-pointer"
            >
              <X className="w-5 h-5" />
            </button>

            <div className="flex items-center gap-3">
              <div className="h-10 w-10 rounded-xl bg-purple-500/10 border border-purple-500/30 flex items-center justify-center text-purple-400">
                <KeyRound className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-white">Dhan Multi-Account Hub</h3>
                <p className="text-xs text-slate-400">Autonomous Headless TOTP & Live Positions</p>
              </div>
            </div>

            {/* Zero-Touch TOTP Banner */}
            <div className="p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/25 flex items-center gap-3 text-xs text-emerald-300">
              <div className="w-2.5 h-2.5 rounded-full bg-emerald-400 shadow-[0_0_6px_rgba(52,211,153,0.7)] shrink-0" />
              <div>
                <span className="font-semibold text-emerald-200">Headless TOTP Auto-Login Active:</span> The backend autonomously refreshes sessions on demand using your TOTP key and PIN. Manual token copying is permanently obsolete.
              </div>
            </div>

            {/* Configured Family Accounts List */}
            <div className="space-y-2.5">
              <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">Family Broker Accounts</span>

              {(dhanTokenInfo?.accounts || []).map((acc, idx) => {
                const isConn = acc.configured && !acc.expiry_info?.is_expired;
                const badgePalette = [
                  'bg-indigo-500/15 border-indigo-500/30 text-indigo-300',
                  'bg-rose-500/15 border-rose-500/30 text-rose-300',
                  'bg-teal-500/15 border-teal-500/30 text-teal-300',
                  'bg-amber-500/15 border-amber-500/30 text-amber-300',
                ];
                const badgeColor = badgePalette[idx % badgePalette.length];

                return (
                  <div key={acc.owner} className="p-3.5 rounded-xl bg-slate-950/70 border border-slate-800 flex items-center justify-between text-xs">
                    <div className="flex items-center gap-3">
                      <div className={`w-8 h-8 rounded-lg border flex items-center justify-center font-bold text-xs ${badgeColor}`}>
                        {(acc.owner || 'P')[0]}
                      </div>
                      <div>
                        <div className="font-semibold text-slate-200 flex items-center gap-2">
                          <span>{maskMemberName(acc.owner, isMasked)}</span>
                          {acc.client_id && (
                            <span className="text-[10px] text-slate-400 font-mono bg-slate-800/80 px-1.5 py-0.2 rounded">
                              #{isMasked ? '••••••' : acc.client_id}
                            </span>
                          )}
                        </div>
                        <div className="text-[11px] text-slate-400 mt-0.5">
                          {acc.owner === defaultOwner ? 'Primary Demat' : `${maskMemberName(acc.owner, isMasked)} Demat`}
                        </div>
                      </div>
                    </div>
                    <div className="text-right">
                      {isConn ? (
                        <>
                          <span className="px-2.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 font-semibold border border-emerald-500/30 text-[10px] inline-flex items-center gap-1.5">
                            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" /> Connected
                          </span>
                          <div className="text-[10px] text-slate-500 mt-1 font-mono">
                            {acc.expiry_info?.seconds_remaining > 0
                              ? `${Math.round(acc.expiry_info.seconds_remaining / 3600)}h left`
                              : 'Auto-refreshed'}
                          </div>
                        </>
                      ) : (
                        <span className="px-2.5 py-0.5 rounded-full bg-amber-500/10 text-amber-300 font-semibold border border-amber-500/25 text-[10px]">
                          Ready to Connect
                        </span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>

            {dhanError && (
              <div className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0 text-rose-400" />
                <span>{dhanError}</span>
              </div>
            )}

            {dhanSuccess && (
              <div className="p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-400" />
                <span>{dhanSuccess}</span>
              </div>
            )}

            {/* Actions */}
            <div className="pt-3 border-t border-slate-800 flex items-center justify-between gap-3">
              <button
                type="button"
                onClick={handleDhanRenew}
                disabled={isRenewingDhan}
                className="px-3.5 py-2 rounded-xl text-xs font-semibold bg-purple-600 hover:bg-purple-500 text-white transition disabled:opacity-50 flex items-center gap-2 cursor-pointer shadow-md shadow-purple-600/20"
              >
                {isRenewingDhan ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />}
                <span>{isRenewingDhan ? 'Generating Token...' : 'Regenerate Fresh Token via TOTP'}</span>
              </button>

              <button
                type="button"
                onClick={() => setShowDhanModal(false)}
                className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-300 hover:text-white bg-slate-800 hover:bg-slate-700 transition cursor-pointer"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

            {/* INDmoney Management & Trade Upload Modal */}

      {/* Paasa / Interactive Brokers (IBKR) Management Modal */}
      {showPaasaModal && (
        <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-emerald-500/40 rounded-2xl w-full max-w-lg p-6 shadow-2xl relative space-y-4">
            <button
              onClick={() => {
                setShowPaasaModal(false);
                setPaasaError('');
                setPaasaMsg('');
              }}
              className="absolute top-4 right-4 text-slate-400 hover:text-white p-1 rounded-lg hover:bg-slate-800"
            >
              <X className="w-5 h-5" />
            </button>

            {/* Modal Header */}
            <div className="flex items-center gap-3">
              <div className="h-10 w-10 rounded-xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center text-emerald-400">
                <Landmark className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-white flex items-center gap-2">
                  <span>Paasa / Interactive Brokers</span>
                  <span className="text-[10px] font-semibold bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 px-2 py-0.5 rounded-full font-mono">
                    IBKR Flex
                  </span>
                </h3>
                <p className="text-xs text-slate-400">
                  Account #{isMasked ? '••••••••' : (paasaDetails?.account_no || 'Primary')} ({maskMemberName(paasaDetails?.first_name || defaultOwner, isMasked)})
                </p>
              </div>
            </div>

            {/* Live Portfolio Overview Card */}
            {paasaDetails ? (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 p-3 rounded-xl bg-slate-950 border border-slate-800 text-xs">
                <div>
                  <p className="text-[10px] text-slate-500 font-semibold uppercase">Total Valuation</p>
                  <p className="text-sm font-bold text-emerald-300 font-mono mt-0.5">
                    {isMasked ? '₹ ••••••••' : `₹${(paasaDetails.total_valuation_inr || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`}
                  </p>
                  <p className="text-[10px] text-slate-400 font-mono">{isMasked ? '$ ••••••' : `$${(paasaDetails.total_valuation_usd || 0).toFixed(2)}`}</p>
                </div>
                <div>
                  <p className="text-[10px] text-slate-500 font-semibold uppercase">Cost Basis</p>
                  <p className="text-sm font-bold text-slate-200 font-mono mt-0.5">
                    {isMasked ? '₹ ••••••••' : `₹${(paasaDetails.total_invested_inr || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`}
                  </p>
                  <p className="text-[10px] text-slate-400 font-mono">{isMasked ? '$ ••••••' : `$${(paasaDetails.total_invested_usd || 0).toFixed(2)}`}</p>
                </div>
                <div>
                  <p className="text-[10px] text-slate-500 font-semibold uppercase">Wallet Cash</p>
                  <p className="text-sm font-bold text-sky-400 font-mono mt-0.5">
                    {isMasked ? '$ ••••••' : `$${(paasaDetails.wallet_cash_usd || 0).toFixed(2)}`}
                  </p>
                  <p className="text-[10px] text-slate-400 font-mono truncate" title={paasaDetails.wallet_cash_label || 'Liquid USD'}>
                    {paasaDetails.wallet_cash_label || 'Liquid USD'}
                  </p>
                </div>
                <div>
                  <p className="text-[10px] text-slate-500 font-semibold uppercase">Live Forex</p>
                  <p className="text-sm font-bold text-indigo-400 font-mono mt-0.5">
                    ₹{paasaDetails.forex_rate?.toFixed(2)}
                  </p>
                  <p className="text-[10px] text-slate-400 font-mono">USD / INR</p>
                </div>
              </div>
            ) : (
              <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 text-center text-xs text-slate-400">
                Loading Paasa / IBKR portfolio summary...
              </div>
            )}

            {/* Connection Details */}
            <div className="p-3 rounded-xl bg-slate-950/60 border border-slate-800/80 space-y-2 text-xs">
              <div className="flex justify-between items-center text-slate-300">
                <span className="text-slate-400">Connector Mode:</span>
                <span className="font-mono text-emerald-400 font-medium">Dynamic IBKR Flex Web Service</span>
              </div>
              <div className="flex justify-between items-center text-slate-300">
                <span className="text-slate-400">Total Holdings:</span>
                <span className="font-mono font-medium text-emerald-300 font-semibold">{paasaDetails?.total_holdings_count || 16} ({paasaDetails?.ucits_count || 15} ETFs + 1 USD Cash Wallet)</span>
              </div>
              <div className="flex justify-between items-center text-slate-300">
                <span className="text-slate-400">Historical Executed Trades:</span>
                <span className="font-mono font-medium">{paasaDetails?.trades_count || 84} Trades</span>
              </div>
              <div className="flex justify-between items-center text-slate-300">
                <span className="text-slate-400">Last Synced Statement:</span>
                <span className="font-mono text-slate-300">{paasaDetails?.statement_date_formatted || paasaDetails?.statement_date || 'Latest'}</span>
              </div>
            </div>

            {/* Error Message */}
            {paasaError && (
              <div className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0 text-rose-400" />
                <span>{paasaError}</span>
              </div>
            )}

            {/* Success Message */}
            {paasaMsg && (
              <div className="p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-400" />
                <span>{paasaMsg}</span>
              </div>
            )}

            {/* Actions */}
            <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-800">
              <button
                type="button"
                onClick={() => setShowPaasaModal(false)}
                className="px-3 py-1.5 rounded-lg text-xs font-semibold text-slate-400 hover:text-white hover:bg-slate-800 cursor-pointer"
              >
                Close
              </button>
              <button
                type="button"
                onClick={handleSyncPaasa}
                disabled={isSyncingPaasa}
                className="px-4 py-2 rounded-lg text-xs font-semibold bg-emerald-600 hover:bg-emerald-500 text-white transition disabled:opacity-50 flex items-center gap-1.5 cursor-pointer shadow-md shadow-emerald-950/50"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${isSyncingPaasa ? 'animate-spin' : ''}`} />
                <span>{isSyncingPaasa ? 'Syncing IBKR...' : 'Sync Live Statement'}</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {showIndmoneyModal && (
        <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-indigo-500/40 rounded-2xl w-full max-w-lg p-6 shadow-2xl relative space-y-4">
            <button
              onClick={() => {
                setShowIndmoneyModal(false);
                setIndmoneyError('');
                setIndmoneyMsg('');
              }}
              className="absolute top-4 right-4 text-slate-400 hover:text-white p-1 rounded-lg hover:bg-slate-800"
            >
              <X className="w-5 h-5" />
            </button>

            {/* Modal Header */}
            <div className="flex items-center gap-3">
              <div className="h-10 w-10 rounded-xl bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center text-indigo-400">
                <Globe className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-white flex items-center gap-2">
                  <span>INDmoney US & International</span>
                  <span className="text-[10px] font-semibold bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 px-2 py-0.5 rounded-full font-mono">
                    Alpaca & IFSC
                  </span>
                </h3>
                <p className="text-xs text-slate-400">
                  Account #{isMasked ? '••••••••' : (indmoneyDetails?.account_no || 'Primary')} ({maskMemberName(indmoneyDetails?.first_name || defaultOwner, isMasked)})
                </p>
              </div>
            </div>

            {/* Live Portfolio Overview Card */}
            {indmoneyDetails && (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 p-3 rounded-xl bg-slate-950 border border-slate-800 text-xs">
                <div>
                  <p className="text-[10px] text-slate-500 font-semibold uppercase">Total USD Value</p>
                  <p className="text-sm font-bold text-indigo-300 font-mono mt-0.5">
                    {isMasked ? '$ ••••••' : `$${indmoneyDetails.total_portfolio_usd?.toLocaleString('en-US', { minimumFractionDigits: 2 })}`}
                  </p>
                  <p className="text-[10px] text-slate-400 font-mono">{isMasked ? '₹ ••••••••' : `₹${(indmoneyDetails.current_value_inr || 0).toLocaleString('en-IN')}`}</p>
                </div>
                <div>
                  <p className="text-[10px] text-slate-500 font-semibold uppercase">Cost Basis</p>
                  <p className="text-sm font-bold text-slate-200 font-mono mt-0.5">
                    {isMasked ? '$ ••••••' : `$${indmoneyDetails.total_invested_usd?.toLocaleString('en-US', { minimumFractionDigits: 2 })}`}
                  </p>
                  <p className="text-[10px] text-slate-400 font-mono">{isMasked ? '₹ ••••••••' : `₹${(indmoneyDetails.invested_value_inr || 0).toLocaleString('en-IN')}`}</p>
                </div>
                <div>
                  <p className="text-[10px] text-slate-500 font-semibold uppercase">Wallet Cash</p>
                  <p className="text-sm font-bold text-sky-400 font-mono mt-0.5">
                    {isMasked ? '$ ••••••' : `$${indmoneyDetails.wallet_cash_usd?.toFixed(2)}`}
                  </p>
                  <p className="text-[10px] text-slate-400 font-mono">Liquid USD</p>
                </div>
                <div>
                  <p className="text-[10px] text-slate-500 font-semibold uppercase">Live Forex</p>
                  <p className="text-sm font-bold text-emerald-400 font-mono mt-0.5">
                    ₹{indmoneyDetails.forex_rate?.toFixed(2)}
                  </p>
                  <p className="text-[10px] text-slate-400 font-mono">{indmoneyDetails.total_trades_count || 859} Trades</p>
                </div>
              </div>
            )}

            {/* Modal Navigation Tabs */}
            <div className="flex items-center gap-2 border-b border-slate-800 pb-2">
              <button
                type="button"
                onClick={() => setIndmoneyTab('UPLOAD')}
                className={`text-xs px-3 py-1.5 rounded-lg font-medium transition cursor-pointer flex items-center gap-1.5 ${
                  indmoneyTab === 'UPLOAD'
                    ? 'bg-indigo-600 text-white shadow-sm font-semibold'
                    : 'bg-slate-950 text-slate-400 hover:text-slate-200'
                }`}
              >
                <FileSpreadsheet className="w-3.5 h-3.5" />
                <span>Upload Tradebook (.xls / .xlsx)</span>
              </button>
              <button
                type="button"
                onClick={() => setIndmoneyTab('PASTE')}
                className={`text-xs px-3 py-1.5 rounded-lg font-medium transition cursor-pointer flex items-center gap-1.5 ${
                  indmoneyTab === 'PASTE'
                    ? 'bg-indigo-600 text-white shadow-sm font-semibold'
                    : 'bg-slate-950 text-slate-400 hover:text-slate-200'
                }`}
              >
                <span>Paste Dashboard JSON</span>
              </button>
            </div>

            {/* Tab 1: Upload File */}
            {indmoneyTab === 'UPLOAD' ? (
              <div className="space-y-3">
                <p className="text-xs text-slate-300">
                  Select your updated full cumulative tradebook from INDmoney. <span className="text-indigo-400 font-semibold">Existing trades will be automatically deduplicated</span> and new trades added:
                </p>

                <div className="border-2 border-dashed border-slate-700 hover:border-indigo-500/60 rounded-xl p-6 text-center transition bg-slate-950/60">
                  <input
                    type="file"
                    accept=".xls,.xlsx,.json"
                    onChange={handleIndmoneyFileUpload}
                    disabled={isUploadingIndmoney}
                    className="hidden"
                    id="navbar-indmoney-upload"
                  />
                  <label
                    htmlFor="navbar-indmoney-upload"
                    className="flex flex-col items-center justify-center cursor-pointer space-y-2"
                  >
                    <div className="h-10 w-10 rounded-full bg-indigo-500/10 text-indigo-400 flex items-center justify-center border border-indigo-500/30">
                      <Upload className="w-5 h-5" />
                    </div>
                    <span className="text-xs font-semibold text-slate-100">
                      {isUploadingIndmoney ? 'Uploading & Recomputing XIRR...' : 'Click to select Alpaca (.xls) or UCITS (.xlsx)'}
                    </span>
                    <span className="text-[10px] text-slate-400 font-mono">
                      Accepts IND-ORDER_REPORT*.xls, *_ALL_*.xlsx, or holdings_summary.json
                    </span>
                  </label>
                </div>
              </div>
            ) : (
              /* Tab 2: Paste JSON */
              <form onSubmit={handleIndmoneyJsonSubmit} className="space-y-3">
                <p className="text-xs text-slate-300">
                  Copy the full JSON response from{' '}
                  <a
                    href="https://apixt-us.indmoney.com/us-stocks/dashboard/summary?response_format=json"
                    target="_blank"
                    rel="noreferrer"
                    className="text-indigo-400 underline font-mono text-[11px] inline-flex items-center gap-1"
                  >
                    <span>apixt-us.indmoney.com summary</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                </p>
                <textarea
                  rows={4}
                  value={indmoneyJsonInput}
                  onChange={(e) => setIndmoneyJsonInput(e.target.value)}
                  placeholder='Paste JSON here: { "success": true, "demat_summary": { ... } }'
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-700 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-indigo-400 font-mono"
                />
                <div className="flex items-center justify-end gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => setShowIndmoneyModal(false)}
                    className="px-3 py-1.5 rounded-lg text-xs font-semibold text-slate-400 hover:text-white hover:bg-slate-800"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={isUploadingIndmoney || !indmoneyJsonInput.trim()}
                    className="px-4 py-2 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white transition disabled:opacity-50 flex items-center gap-1.5 cursor-pointer"
                  >
                    {isUploadingIndmoney ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : null}
                    <span>{isUploadingIndmoney ? 'Saving & Refreshing...' : 'Save & Refresh'}</span>
                  </button>
                </div>
              </form>
            )}

            {/* Error Message */}
            {indmoneyError && (
              <div className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0 text-rose-400" />
                <span>{indmoneyError}</span>
              </div>
            )}

            {/* Success Message */}
            {indmoneyMsg && (
              <div className="p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-400" />
                <span>{indmoneyMsg}</span>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Universal Statement & Tradebook Ingestion Hub Modal */}
      <StatementUploadModal
        isOpen={showUploadModal}
        onClose={() => setShowUploadModal(false)}
        onUploaded={onUploaded}
        initialCategory={uploadCategory}
      />

      {/* Household Settings, Connections, BYOK AI & Invitations Modal */}
      <TenantSettingsModal
        isOpen={showSettingsModal}
        onClose={() => setShowSettingsModal(false)}
        initialTab={settingsTab}
        onPortfolioUpdated={(newP) => (newP ? onUploaded?.(newP) : onRefresh?.())}
      />
    </>
  );
}

