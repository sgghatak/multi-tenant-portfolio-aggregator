import React, { useState, useEffect, useCallback } from 'react';
import {
  X,
  Users,
  Link2,
  Bot,
  MailPlus,
  Plus,
  Trash2,
  CheckCircle2,
  AlertCircle,
  Loader2,
  Copy,
  Check,
  KeyRound,
  ShieldCheck,
  Wallet,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useTenant } from '../context/TenantContext';

const SOURCE_FIELD_DEFS = {
  DHAN: [
    { key: 'client_id', label: 'Dhan Client ID', type: 'text', placeholder: 'e.g. 110xxxxxxx' },
    { key: 'access_token', label: 'Dhan Access Token (JWT)', type: 'password', placeholder: 'Paste access token' },
    { key: 'pin', label: 'Dhan PIN (optional, for auto-renewal)', type: 'password', placeholder: '6-digit PIN' },
    { key: 'totp_secret', label: 'TOTP Secret (optional, for auto-renewal)', type: 'password', placeholder: 'Base32 secret' },
  ],
  ZERODHA: [
    { key: 'api_key', label: 'Kite API Key', type: 'text', placeholder: 'API key' },
    { key: 'api_secret', label: 'Kite API Secret', type: 'password', placeholder: 'API secret' },
    { key: 'user_id', label: 'Zerodha User ID', type: 'text', placeholder: 'e.g. AB1234' },
    { key: 'password', label: 'Zerodha Password (optional)', type: 'password', placeholder: 'Password' },
    { key: 'totp_seed', label: 'TOTP Seed (optional)', type: 'password', placeholder: 'Base32 TOTP seed' },
  ],
  CAMS_IMAP: [
    { key: 'cas_pdf_password', label: 'CAS / PDF Password (PAN or Password)', type: 'password', placeholder: 'Used to decrypt CAMS/KFintech PDFs' },
  ],
  PAASA: [
    { key: 'flex_token', label: 'IBKR Flex Token', type: 'password', placeholder: 'Flex Web Service token' },
    { key: 'query_id', label: 'IBKR Flex Query ID', type: 'text', placeholder: 'Numeric Query ID' },
  ],
};

export default function TenantSettingsModal({
  isOpen,
  onClose,
  initialTab = 'members',
  onPortfolioUpdated = null,
}) {
  const { user, authFetch } = useAuth();
  const { tenant, members, connections, aiConfig, refreshTenantContext } = useTenant();

  const isTenantAdmin = Boolean(
    user?.is_platform_admin || user?.role === 'tenant_admin' || user?.role === 'super_admin'
  );
  const isPlatformAdmin = Boolean(user?.is_platform_admin);

  const [activeTab, setActiveTab] = useState(initialTab || 'members');
  const [statusMsg, setStatusMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');
  const [busy, setBusy] = useState(false);

  // Member form state
  const [memName, setMemName] = useState('');
  const [memRel, setMemRel] = useState('family');
  const [memIcon, setMemIcon] = useState('👤');
  const [memAliases, setMemAliases] = useState('');
  const [memDefault, setMemDefault] = useState(false);

  // Connection form state
  const [connSource, setConnSource] = useState('DHAN');
  const [connMemberId, setConnMemberId] = useState('');
  const [connLabel, setConnLabel] = useState('');
  const [connCreds, setConnCreds] = useState({});

  // Manual reserve quick state
  const [manualType, setManualType] = useState('CASH');
  const [manualAmt, setManualAmt] = useState('');
  const [manualRate, setManualRate] = useState('4.0');

  // AI BYOK form state
  const [aiProvider, setAiProvider] = useState('auto');
  const [geminiModel, setGeminiModel] = useState('gemini-3.5-flash');
  const [groqModel, setGroqModel] = useState('openai/gpt-oss-120b');
  const [geminiKey, setGeminiKey] = useState('');
  const [groqKey, setGroqKey] = useState('');

  // Invites state
  const [tenantInvites, setTenantInvites] = useState([]);
  const [adminInvites, setAdminInvites] = useState([]);
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteRole, setInviteRole] = useState('member');
  const [inviteAllOwners, setInviteAllOwners] = useState(true);
  const [inviteMemberIds, setInviteMemberIds] = useState([]);
  const [newTenantEmail, setNewTenantEmail] = useState('');
  const [newTenantName, setNewTenantName] = useState('');
  const [latestInviteUrl, setLatestInviteUrl] = useState('');
  const [copiedInvite, setCopiedInvite] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setActiveTab(initialTab || 'members');
      setStatusMsg('');
      setErrorMsg('');
      setLatestInviteUrl('');
    }
  }, [isOpen, initialTab]);

  useEffect(() => {
    if (aiConfig) {
      setAiProvider(aiConfig.preferred_provider || 'auto');
      setGeminiModel(aiConfig.gemini_model || 'gemini-3.5-flash');
      setGroqModel(aiConfig.groq_model || 'openai/gpt-oss-120b');
    }
  }, [aiConfig]);

  useEffect(() => {
    if (!connMemberId && members.length > 0) {
      const def = members.find((m) => m.is_default) || members[0];
      setConnMemberId(def.id);
    }
  }, [members, connMemberId]);

  const loadInvitations = useCallback(async () => {
    if (!isTenantAdmin) return;
    try {
      const res = await authFetch('/api/tenant/invitations');
      if (res.ok) {
        const d = await res.json();
        setTenantInvites(d.invitations || []);
      }
      if (isPlatformAdmin) {
        const ares = await authFetch('/api/admin/invitations');
        if (ares.ok) {
          const ad = await ares.json();
          setAdminInvites(ad.invitations || []);
        }
      }
    } catch (e) {
      // ignore
    }
  }, [authFetch, isTenantAdmin, isPlatformAdmin]);

  useEffect(() => {
    if (isOpen && activeTab === 'invites') {
      loadInvitations();
    }
  }, [isOpen, activeTab, loadInvitations]);

  if (!isOpen) return null;

  const flashSuccess = (msg) => {
    setErrorMsg('');
    setStatusMsg(msg);
  };

  const handleSaveMember = async (e) => {
    e.preventDefault();
    if (!memName.trim()) return;
    setBusy(true);
    setErrorMsg('');
    setStatusMsg('');
    try {
      const aliases = memAliases
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      const res = await authFetch('/api/tenant/members', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          display_name: memName.trim(),
          relationship_tag: memRel,
          avatar_icon: memIcon,
          match_aliases: aliases,
          is_default: memDefault,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Failed to save member');
      setMemName('');
      setMemAliases('');
      setMemDefault(false);
      await refreshTenantContext();
      if (onPortfolioUpdated) onPortfolioUpdated(null);
      flashSuccess(`Saved member "${data.member.display_name}".`);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteMember = async (memberId, name) => {
    if (!window.confirm(`Remove member "${name}" from this household?`)) return;
    setBusy(true);
    setErrorMsg('');
    try {
      const res = await authFetch(`/api/tenant/members/${memberId}`, { method: 'DELETE' });
      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        throw new Error(d.detail || 'Failed to delete member');
      }
      await refreshTenantContext();
      if (onPortfolioUpdated) onPortfolioUpdated(null);
      flashSuccess(`Removed member "${name}".`);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleSaveConnection = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErrorMsg('');
    setStatusMsg('');
    try {
      const filteredCreds = {};
      Object.entries(connCreds).forEach(([k, v]) => {
        if (v !== undefined && String(v).trim() !== '') {
          filteredCreds[k] = String(v).trim();
        }
      });
      const res = await authFetch('/api/tenant/connections', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          source: connSource,
          member_id: connMemberId || null,
          label: connLabel.trim() || `${connSource} Connection`,
          credentials: filteredCreds,
          is_enabled: true,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Failed to save broker connection');
      setConnLabel('');
      setConnCreds({});
      await refreshTenantContext();
      if (onPortfolioUpdated) onPortfolioUpdated(null);
      flashSuccess(`Encrypted and saved ${connSource} connection.`);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteConnection = async (connId, label) => {
    if (!window.confirm(`Disconnect "${label}"?`)) return;
    setBusy(true);
    setErrorMsg('');
    try {
      const res = await authFetch(`/api/tenant/connections/${connId}`, { method: 'DELETE' });
      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        throw new Error(d.detail || 'Failed to delete connection');
      }
      await refreshTenantContext();
      if (onPortfolioUpdated) onPortfolioUpdated(null);
      flashSuccess(`Disconnected "${label}".`);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleSaveManualAsset = async (e) => {
    e.preventDefault();
    const val = parseFloat(manualAmt);
    const rate = parseFloat(manualRate);
    if (isNaN(val) || val < 0) {
      setErrorMsg('Enter a valid non-negative INR balance.');
      return;
    }
    setBusy(true);
    setErrorMsg('');
    setStatusMsg('');
    try {
      const endpoint =
        manualType === 'CASH'
          ? '/api/cash/update'
          : manualType === 'GRATUITY'
          ? '/api/gratuity/update'
          : '/api/insurance/update';
      const body =
        manualType === 'GRATUITY'
          ? { amount: val }
          : { amount: val, annual_rate: isNaN(rate) ? 4.0 : rate, invested_amount: val };
      const res = await authFetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || `Failed to update ${manualType}`);
      setManualAmt('');
      if (onPortfolioUpdated && data.portfolio) {
        onPortfolioUpdated(data.portfolio);
      }
      flashSuccess(`Updated ${manualType} baseline to ₹${val.toLocaleString('en-IN')}.`);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleSaveAiConfig = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErrorMsg('');
    setStatusMsg('');
    try {
      const payload = {
        preferred_provider: aiProvider,
        gemini_model: geminiModel.trim() || 'gemini-3.5-flash',
        groq_model: groqModel.trim() || 'openai/gpt-oss-120b',
      };
      if (geminiKey.trim()) payload.gemini_api_key = geminiKey.trim();
      if (groqKey.trim()) payload.groq_api_key = groqKey.trim();

      const res = await authFetch('/api/tenant/ai-config', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Failed to update AI settings');
      setGeminiKey('');
      setGroqKey('');
      await refreshTenantContext();
      flashSuccess('Saved encrypted BYOK AI configuration for this household.');
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleCreateTenantInvite = async (e) => {
    e.preventDefault();
    if (!inviteEmail.trim()) return;
    setBusy(true);
    setErrorMsg('');
    setLatestInviteUrl('');
    try {
      const res = await authFetch('/api/tenant/invitations', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: inviteEmail.trim(),
          role: inviteRole,
          allowed_member_ids: inviteAllOwners ? ['*'] : inviteMemberIds,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Failed to create invitation');
      const tok = data.invitation?.invite_token;
      if (tok) {
        setLatestInviteUrl(`${window.location.origin}/?invite=${encodeURIComponent(tok)}`);
      }
      setInviteEmail('');
      await loadInvitations();
      flashSuccess(`Invitation created for ${data.invitation?.email}.`);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleCreatePlatformInvite = async (e) => {
    e.preventDefault();
    if (!newTenantEmail.trim()) return;
    setBusy(true);
    setErrorMsg('');
    setLatestInviteUrl('');
    try {
      const res = await authFetch('/api/admin/invitations', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: newTenantEmail.trim(),
          proposed_tenant_name: newTenantName.trim() || undefined,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Failed to create household invitation');
      const tok = data.invitation?.invite_token;
      if (tok) {
        setLatestInviteUrl(`${window.location.origin}/?invite=${encodeURIComponent(tok)}`);
      }
      setNewTenantEmail('');
      setNewTenantName('');
      await loadInvitations();
      flashSuccess(`New-household invitation created for ${data.invitation?.email}.`);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleRevokeInvite = async (inviteId) => {
    setBusy(true);
    setErrorMsg('');
    try {
      const res = await authFetch(`/api/invitations/${inviteId}`, { method: 'DELETE' });
      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        throw new Error(d.detail || 'Failed to revoke invitation');
      }
      await loadInvitations();
      flashSuccess('Invitation revoked.');
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const copyUrl = () => {
    if (!latestInviteUrl) return;
    navigator.clipboard.writeText(latestInviteUrl);
    setCopiedInvite(true);
    setTimeout(() => setCopiedInvite(false), 2000);
  };

  const tabs = [
    { id: 'members', label: 'Members', icon: <Users className="w-3.5 h-3.5" /> },
    { id: 'connections', label: 'Brokers & Reserves', icon: <Link2 className="w-3.5 h-3.5" /> },
    { id: 'ai', label: 'AI Keys (BYOK)', icon: <Bot className="w-3.5 h-3.5" /> },
    ...(isTenantAdmin ? [{ id: 'invites', label: 'Invitations', icon: <MailPlus className="w-3.5 h-3.5" /> }] : []),
  ];

  return (
    <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4 overflow-y-auto">
      <div className="bg-slate-900 border border-slate-700 rounded-2xl w-full max-w-3xl max-h-[90vh] flex flex-col shadow-2xl overflow-hidden">
        {/* Header */}
        <div className="px-6 py-4 border-b border-slate-800 flex items-center justify-between bg-slate-950/60">
          <div>
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              <span>{tenant?.name || 'Household Workspace'} Settings</span>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">
                {user?.is_platform_admin ? 'Platform Admin' : isTenantAdmin ? 'Tenant Admin' : 'Member'}
              </span>
            </h3>
            <p className="text-xs text-slate-400 mt-0.5">
              Isolated tenant configuration • Per-household encrypted storage &amp; BYOK AI
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Navigation Tabs */}
        <div className="px-6 pt-3 pb-2 border-b border-slate-800 flex items-center gap-2 overflow-x-auto bg-slate-950/30">
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => {
                setActiveTab(t.id);
                setStatusMsg('');
                setErrorMsg('');
              }}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition cursor-pointer shrink-0 border ${
                activeTab === t.id
                  ? 'bg-cyan-500/15 text-cyan-300 border-cyan-500/40'
                  : 'text-slate-400 hover:text-slate-200 border-transparent hover:bg-slate-800/60'
              }`}
            >
              {t.icon}
              <span>{t.label}</span>
            </button>
          ))}
        </div>

        {/* Feedback Banners */}
        {(errorMsg || statusMsg) && (
          <div className="px-6 pt-3">
            {errorMsg && (
              <div className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{errorMsg}</span>
              </div>
            )}
            {statusMsg && (
              <div className="p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 shrink-0" />
                <span>{statusMsg}</span>
              </div>
            )}
          </div>
        )}

        {/* Scrollable Body */}
        <div className="p-6 overflow-y-auto space-y-5 text-xs flex-1">
          {/* TAB 1: MEMBERS */}
          {activeTab === 'members' && (
            <div className="space-y-5">
              <div className="space-y-2">
                <h4 className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                  Configured Portfolio Members ({members.length})
                </h4>
                {members.length === 0 ? (
                  <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 text-slate-400">
                    No members added yet. Add your first household member below to attribute broker accounts and statements.
                  </div>
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    {members.map((m) => (
                      <div
                        key={m.id}
                        className="p-3 rounded-xl bg-slate-950/70 border border-slate-800 flex items-center justify-between gap-2"
                      >
                        <div className="min-w-0">
                          <div className="flex items-center gap-2 font-semibold text-slate-100">
                            <span>{m.avatar_icon || '👤'}</span>
                            <span className="truncate">{m.display_name}</span>
                            {m.is_default && (
                              <span className="text-[9px] px-1.5 py-0.2 rounded bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">
                                Default
                              </span>
                            )}
                          </div>
                          <p className="text-[11px] text-slate-400 mt-0.5 truncate">
                            {m.relationship_tag}
                            {m.match_aliases?.length ? ` • Aliases: ${m.match_aliases.join(', ')}` : ''}
                          </p>
                        </div>
                        {isTenantAdmin && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => handleDeleteMember(m.id, m.display_name)}
                            className="p-1.5 rounded-lg text-slate-500 hover:text-rose-400 hover:bg-rose-500/10 cursor-pointer"
                            title="Remove member"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {isTenantAdmin && (
                <form onSubmit={handleSaveMember} className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 space-y-3">
                  <h4 className="font-bold text-slate-200 flex items-center gap-1.5">
                    <Plus className="w-4 h-4 text-cyan-400" />
                    <span>Add Household Member</span>
                  </h4>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <input
                      type="text"
                      required
                      placeholder="Display name (e.g. Alex)"
                      value={memName}
                      onChange={(e) => setMemName(e.target.value)}
                      className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100"
                    />
                    <select
                      value={memRel}
                      onChange={(e) => setMemRel(e.target.value)}
                      className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100"
                    >
                      <option value="self">Primary (Self)</option>
                      <option value="spouse">Spouse / Partner</option>
                      <option value="parent">Parent</option>
                      <option value="child">Child</option>
                      <option value="family">Other Family</option>
                    </select>
                    <select
                      value={memIcon}
                      onChange={(e) => setMemIcon(e.target.value)}
                      className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100"
                    >
                      <option value="👤">👤 Person</option>
                      <option value="🐣">🐣 Child</option>
                      <option value="🧑">🧑 Member</option>
                    </select>
                  </div>
                  <div className="flex flex-col sm:flex-row gap-3 items-start sm:items-center justify-between">
                    <input
                      type="text"
                      placeholder="Statement match aliases / PAN (comma-separated)"
                      value={memAliases}
                      onChange={(e) => setMemAliases(e.target.value)}
                      className="w-full sm:flex-1 px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100"
                    />
                    <label className="flex items-center gap-1.5 text-slate-300 cursor-pointer shrink-0">
                      <input
                        type="checkbox"
                        checked={memDefault}
                        onChange={(e) => setMemDefault(e.target.checked)}
                      />
                      <span>Set Default</span>
                    </label>
                    <button
                      type="submit"
                      disabled={busy || !memName.trim()}
                      className="px-4 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white font-semibold cursor-pointer disabled:opacity-50"
                    >
                      {busy ? 'Saving...' : 'Add Member'}
                    </button>
                  </div>
                </form>
              )}
            </div>
          )}

          {/* TAB 2: CONNECTIONS & MANUAL ASSETS */}
          {activeTab === 'connections' && (
            <div className="space-y-5">
              <div className="space-y-2">
                <h4 className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                  Encrypted Broker &amp; Statement Connections ({connections.length})
                </h4>
                {connections.length === 0 ? (
                  <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 text-slate-400">
                    No broker API credentials stored yet. Add Dhan, Zerodha Kite, IBKR/Paasa, or CAS PDF password below, or use Upload Statements for PDFs/CSVs.
                  </div>
                ) : (
                  <div className="space-y-2">
                    {connections.map((c) => (
                      <div
                        key={c.id}
                        className="p-3 rounded-xl bg-slate-950/70 border border-slate-800 flex items-center justify-between"
                      >
                        <div>
                          <div className="flex items-center gap-2 font-semibold text-slate-100">
                            <span className="px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300 text-[10px] font-mono border border-indigo-500/30">
                              {c.source}
                            </span>
                            <span>{c.label || c.source}</span>
                            {c.owner && (
                              <span className="text-[10px] text-slate-400 font-mono">({c.owner})</span>
                            )}
                          </div>
                          {c.credentials_masked && Object.keys(c.credentials_masked).length > 0 && (
                            <p className="text-[11px] text-slate-500 font-mono mt-1">
                              {Object.entries(c.credentials_masked)
                                .map(([k, v]) => `${k}: ${v}`)
                                .join(' • ')}
                            </p>
                          )}
                        </div>
                        {isTenantAdmin && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => handleDeleteConnection(c.id, c.label || c.source)}
                            className="p-1.5 rounded-lg text-slate-500 hover:text-rose-400 hover:bg-rose-500/10 cursor-pointer"
                            title="Disconnect"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {isTenantAdmin && (
                <>
                  <form onSubmit={handleSaveConnection} className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 space-y-3">
                    <h4 className="font-bold text-slate-200 flex items-center gap-1.5">
                      <KeyRound className="w-4 h-4 text-cyan-400" />
                      <span>Add / Update Broker API Credentials</span>
                    </h4>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                      <select
                        value={connSource}
                        onChange={(e) => {
                          setConnSource(e.target.value);
                          setConnCreds({});
                        }}
                        className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100"
                      >
                        <option value="DHAN">DhanHQ API v2</option>
                        <option value="ZERODHA">Zerodha Kite Connect</option>
                        <option value="CAMS_IMAP">CAMS / KFintech CAS PDF Password</option>
                        <option value="PAASA">Paasa / IBKR Flex</option>
                      </select>
                      <select
                        value={connMemberId}
                        onChange={(e) => setConnMemberId(e.target.value)}
                        className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100"
                      >
                        {members.map((m) => (
                          <option key={m.id} value={m.id}>
                            Owner: {m.display_name}
                          </option>
                        ))}
                      </select>
                      <input
                        type="text"
                        placeholder="Label (e.g. Primary Dhan)"
                        value={connLabel}
                        onChange={(e) => setConnLabel(e.target.value)}
                        className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100"
                      />
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      {(SOURCE_FIELD_DEFS[connSource] || []).map((f) => (
                        <input
                          key={f.key}
                          type={f.type}
                          placeholder={`${f.label} — ${f.placeholder}`}
                          value={connCreds[f.key] || ''}
                          onChange={(e) => setConnCreds((p) => ({ ...p, [f.key]: e.target.value }))}
                          className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100 font-mono text-[11px]"
                        />
                      ))}
                    </div>
                    <div className="flex justify-end">
                      <button
                        type="submit"
                        disabled={busy}
                        className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-semibold cursor-pointer disabled:opacity-50"
                      >
                        {busy ? 'Encrypting...' : 'Save Encrypted Connection'}
                      </button>
                    </div>
                  </form>

                  {/* Manual Cash / Gratuity / Insurance Baselines */}
                  <form onSubmit={handleSaveManualAsset} className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 space-y-3">
                    <h4 className="font-bold text-slate-200 flex items-center gap-1.5">
                      <Wallet className="w-4 h-4 text-emerald-400" />
                      <span>Manual Reserve &amp; Retiral Balances (INR)</span>
                    </h4>
                    <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                      <select
                        value={manualType}
                        onChange={(e) => setManualType(e.target.value)}
                        className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100"
                      >
                        <option value="CASH">Cash &amp; Savings</option>
                        <option value="GRATUITY">Statutory Gratuity</option>
                        <option value="INSURANCE">Insurance Policies</option>
                      </select>
                      <input
                        type="number"
                        step="0.01"
                        required
                        placeholder="Balance (₹)"
                        value={manualAmt}
                        onChange={(e) => setManualAmt(e.target.value)}
                        className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100 font-mono"
                      />
                      {manualType !== 'GRATUITY' ? (
                        <input
                          type="number"
                          step="0.1"
                          placeholder="Annual Rate %"
                          value={manualRate}
                          onChange={(e) => setManualRate(e.target.value)}
                          className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100 font-mono"
                        />
                      ) : (
                        <div className="text-[11px] text-slate-500 flex items-center px-2">Fixed entitlement</div>
                      )}
                      <button
                        type="submit"
                        disabled={busy || !manualAmt}
                        className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-semibold cursor-pointer disabled:opacity-50"
                      >
                        Save Balance
                      </button>
                    </div>
                  </form>
                </>
              )}
            </div>
          )}

          {/* TAB 3: AI BYOK */}
          {activeTab === 'ai' && (
            <form onSubmit={handleSaveAiConfig} className="space-y-4">
              <div className="p-3.5 rounded-xl bg-indigo-500/10 border border-indigo-500/30 text-indigo-200 flex items-start gap-2.5">
                <ShieldCheck className="w-5 h-5 text-indigo-400 shrink-0 mt-0.5" />
                <div>
                  <p className="font-semibold">Bring Your Own AI Keys (Tenant-Encrypted)</p>
                  <p className="text-[11px] text-indigo-200/80 mt-0.5">
                    Keys are encrypted with per-tenant HKDF keys before storage and are never shared across households.
                    Status: Gemini {aiConfig?.has_gemini_key ? '✓ Configured' : '○ Not set'} • Groq {aiConfig?.has_groq_key ? '✓ Configured' : '○ Not set'}
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">Preferred Routing</label>
                  <select
                    value={aiProvider}
                    onChange={(e) => setAiProvider(e.target.value)}
                    disabled={!isTenantAdmin}
                    className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100"
                  >
                    <option value="auto">Auto (Gemini ↔ Groq)</option>
                    <option value="gemini">Google Gemini Primary</option>
                    <option value="groq">Groq LPU Primary</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">Gemini Model</label>
                  <input
                    type="text"
                    value={geminiModel}
                    onChange={(e) => setGeminiModel(e.target.value)}
                    disabled={!isTenantAdmin}
                    className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 font-mono text-[11px]"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">Groq Model</label>
                  <input
                    type="text"
                    value={groqModel}
                    onChange={(e) => setGroqModel(e.target.value)}
                    disabled={!isTenantAdmin}
                    className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 font-mono text-[11px]"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">
                    Google Gemini API Key {aiConfig?.has_gemini_key ? '(leave blank to keep existing)' : ''}
                  </label>
                  <input
                    type="password"
                    placeholder="AIza..."
                    value={geminiKey}
                    onChange={(e) => setGeminiKey(e.target.value)}
                    disabled={!isTenantAdmin}
                    className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 font-mono text-[11px]"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">
                    Groq API Key {aiConfig?.has_groq_key ? '(leave blank to keep existing)' : ''}
                  </label>
                  <input
                    type="password"
                    placeholder="gsk_..."
                    value={groqKey}
                    onChange={(e) => setGroqKey(e.target.value)}
                    disabled={!isTenantAdmin}
                    className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 font-mono text-[11px]"
                  />
                </div>
              </div>

              {isTenantAdmin && (
                <div className="flex justify-end">
                  <button
                    type="submit"
                    disabled={busy}
                    className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-semibold cursor-pointer disabled:opacity-50 flex items-center gap-2"
                  >
                    {busy && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                    <span>Save AI Keys &amp; Preferences</span>
                  </button>
                </div>
              )}
            </form>
          )}

          {/* TAB 4: INVITATIONS */}
          {activeTab === 'invites' && isTenantAdmin && (
            <div className="space-y-5">
              {latestInviteUrl && (
                <div className="p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 space-y-2">
                  <div className="flex items-center justify-between text-emerald-300 font-semibold">
                    <span>Shareable Invitation Link (copy &amp; send once — raw token shown once)</span>
                    <button
                      type="button"
                      onClick={copyUrl}
                      className="flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-200 cursor-pointer text-[11px]"
                    >
                      {copiedInvite ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                      <span>{copiedInvite ? 'Copied' : 'Copy Link'}</span>
                    </button>
                  </div>
                  <div className="p-2 rounded bg-slate-950 border border-slate-800 font-mono text-[11px] text-cyan-300 break-all">
                    {latestInviteUrl}
                  </div>
                </div>
              )}

              {/* Household Member Invite */}
              <form onSubmit={handleCreateTenantInvite} className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 space-y-3">
                <h4 className="font-bold text-slate-200">Invite User to {tenant?.name || 'This Household'}</h4>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <input
                    type="email"
                    required
                    placeholder="user@example.com"
                    value={inviteEmail}
                    onChange={(e) => setInviteEmail(e.target.value)}
                    className="sm:col-span-2 px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100"
                  />
                  <select
                    value={inviteRole}
                    onChange={(e) => setInviteRole(e.target.value)}
                    className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100"
                  >
                    <option value="member">Member</option>
                    <option value="tenant_admin">Tenant Admin</option>
                  </select>
                </div>

                {members.length > 0 && (
                  <div className="space-y-1.5">
                    <label className="flex items-center gap-2 text-slate-300 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={inviteAllOwners}
                        onChange={(e) => setInviteAllOwners(e.target.checked)}
                      />
                      <span>Allow viewing all household members (&quot;*&quot;)</span>
                    </label>
                    {!inviteAllOwners && (
                      <div className="flex flex-wrap gap-2 pt-1">
                        {members.map((m) => {
                          const checked = inviteMemberIds.includes(m.display_name);
                          return (
                            <label
                              key={m.id}
                              className="px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-700 flex items-center gap-1.5 cursor-pointer text-slate-200"
                            >
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={(e) => {
                                  if (e.target.checked) {
                                    setInviteMemberIds((p) => [...p, m.display_name]);
                                  } else {
                                    setInviteMemberIds((p) => p.filter((x) => x !== m.display_name));
                                  }
                                }}
                              />
                              <span>{m.display_name}</span>
                            </label>
                          );
                        })}
                      </div>
                    )}
                  </div>
                )}

                <div className="flex justify-end">
                  <button
                    type="submit"
                    disabled={busy || !inviteEmail.trim()}
                    className="px-4 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white font-semibold cursor-pointer disabled:opacity-50"
                  >
                    Create Household Invite
                  </button>
                </div>
              </form>

              {tenantInvites.length > 0 && (
                <div className="space-y-2">
                  <h4 className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                    Household Invitations
                  </h4>
                  {tenantInvites.map((inv) => (
                    <div
                      key={inv.id}
                      className="p-2.5 rounded-lg bg-slate-950/70 border border-slate-800 flex items-center justify-between"
                    >
                      <div>
                        <span className="font-semibold text-slate-200">{inv.email}</span>
                        <span className="ml-2 text-[10px] font-mono px-1.5 py-0.2 rounded bg-slate-800 text-slate-300">
                          {inv.role} • {inv.status}
                        </span>
                      </div>
                      {inv.status === 'pending' && (
                        <button
                          type="button"
                          onClick={() => handleRevokeInvite(inv.id)}
                          className="text-rose-400 hover:text-rose-300 text-[11px] font-semibold cursor-pointer"
                        >
                          Revoke
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}

              {/* Platform Admin New Tenant Invite */}
              {isPlatformAdmin && (
                <div className="pt-3 border-t border-slate-800 space-y-4">
                  <form onSubmit={handleCreatePlatformInvite} className="p-4 rounded-xl bg-indigo-950/30 border border-indigo-500/30 space-y-3">
                    <h4 className="font-bold text-indigo-200">Platform Admin: Invite New Tenant Household</h4>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <input
                        type="email"
                        required
                        placeholder="new-admin@example.com"
                        value={newTenantEmail}
                        onChange={(e) => setNewTenantEmail(e.target.value)}
                        className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100"
                      />
                      <input
                        type="text"
                        placeholder="Proposed Household Name (optional)"
                        value={newTenantName}
                        onChange={(e) => setNewTenantName(e.target.value)}
                        className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100"
                      />
                    </div>
                    <div className="flex justify-end">
                      <button
                        type="submit"
                        disabled={busy || !newTenantEmail.trim()}
                        className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-semibold cursor-pointer disabled:opacity-50"
                      >
                        Create New-Tenant Invite
                      </button>
                    </div>
                  </form>

                  {adminInvites.length > 0 && (
                    <div className="space-y-2">
                      <h4 className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                        Platform Invitations
                      </h4>
                      {adminInvites.map((inv) => (
                        <div
                          key={inv.id}
                          className="p-2.5 rounded-lg bg-slate-950/70 border border-slate-800 flex items-center justify-between"
                        >
                          <div>
                            <span className="font-semibold text-slate-200">{inv.email}</span>
                            <span className="ml-2 text-[10px] font-mono px-1.5 py-0.2 rounded bg-slate-800 text-slate-300">
                              {inv.invite_type} • {inv.proposed_tenant_name || 'Household'} • {inv.status}
                            </span>
                          </div>
                          {inv.status === 'pending' && (
                            <button
                              type="button"
                              onClick={() => handleRevokeInvite(inv.id)}
                              className="text-rose-400 hover:text-rose-300 text-[11px] font-semibold cursor-pointer"
                            >
                              Revoke
                            </button>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
