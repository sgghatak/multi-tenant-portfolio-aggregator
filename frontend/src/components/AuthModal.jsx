import React, { useState, useEffect, useRef } from 'react';
import { useAuth } from '../context/AuthContext';
import { ShieldCheck, KeyRound, Copy, Check, Loader2, AlertCircle, ArrowLeft, Lock, ShieldAlert } from 'lucide-react';

export default function AuthModal() {
  const {
    authConfig,
    authStep,
    setAuthStep,
    preAuthData,
    authError,
    isVerifying,
    inviteToken,
    setInviteToken,
    loginWithGoogle,
    verifyTotp,
    verifyBackup,
    resetAuthFlow,
  } = useAuth();

  const [totpCode, setTotpCode] = useState('');
  const [backupCode, setBackupCode] = useState('');
  const [showInviteInput, setShowInviteInput] = useState(Boolean(inviteToken));
  const [copiedKey, setCopiedKey] = useState(false);
  const [copiedBackup, setCopiedBackup] = useState(false);
  const googleBtnRef = useRef(null);
  const inviteTokenRef = useRef(inviteToken);

  useEffect(() => {
    inviteTokenRef.current = inviteToken;
    if (inviteToken) setShowInviteInput(true);
  }, [inviteToken]);

  // Initialize Google Identity Services when on 'idle' step
  useEffect(() => {
    if (authStep !== 'idle' || !authConfig?.google_client_id) return;

    function initGoogle() {
      if (window.google?.accounts?.id && googleBtnRef.current) {
        window.google.accounts.id.initialize({
          client_id: authConfig.google_client_id,
          callback: (response) => {
            if (response.credential) {
              loginWithGoogle(response.credential, inviteTokenRef.current);
            }
          },
          auto_select: false,
        });

        googleBtnRef.current.innerHTML = '';
        window.google.accounts.id.renderButton(googleBtnRef.current, {
          theme: 'outline',
          size: 'large',
          text: 'signin_with',
          shape: 'pill',
          width: 280,
          logo_alignment: 'left',
        });
      } else {
        setTimeout(initGoogle, 200);
      }
    }

    initGoogle();
  }, [authStep, authConfig?.google_client_id]);

  const handleCopySecret = () => {
    if (!preAuthData?.secret) return;
    navigator.clipboard.writeText(preAuthData.secret);
    setCopiedKey(true);
    setTimeout(() => setCopiedKey(false), 2000);
  };

  const handleCopyBackup = () => {
    if (!preAuthData?.backup_codes) return;
    const text = preAuthData.backup_codes.join('\n');
    navigator.clipboard.writeText(text);
    setCopiedBackup(true);
    setTimeout(() => setCopiedBackup(false), 2000);
  };

  // Reset fields when auth step changes
  useEffect(() => {
    setTotpCode('');
    setBackupCode('');
  }, [authStep]);

  const handleTotpCodeChange = (e) => {
    const val = e.target.value.replace(/\D/g, '').slice(0, 6);
    setTotpCode(val);
    if (val.length === 6 && !isVerifying) {
      verifyTotp(val);
    }
  };

  const handleTotpSubmit = (e) => {
    e?.preventDefault?.();
    if (totpCode.trim().length === 6 && !isVerifying) {
      verifyTotp(totpCode.trim());
    }
  };

  const handleBackupSubmit = (e) => {
    e.preventDefault();
    if (backupCode.trim()) {
      verifyBackup(backupCode.trim());
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950">
      <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-6 sm:p-8 space-y-6 text-slate-100 animate-in fade-in zoom-in-95 duration-200">
        
        {/* Step: IDLE (Google Sign In) */}
        {authStep === 'idle' && (
          <div className="space-y-6 text-center">
            <div className="w-14 h-14 mx-auto rounded-2xl bg-cyan-500/10 border border-cyan-500/20 flex items-center justify-center text-cyan-400">
              <Lock className="w-7 h-7" />
            </div>

            <div>
              <h2 className="text-xl font-bold tracking-tight text-white">Dynamic Portfolio Aggregator</h2>
              <p className="text-xs text-slate-400 mt-1">Multi-Broker Wealth Intelligence & Gemini Copilot</p>
            </div>

            <div className="p-3.5 rounded-xl bg-slate-800/60 border border-slate-700/60 text-xs text-slate-300 flex items-center gap-2.5 text-left">
              <ShieldCheck className="w-5 h-5 text-emerald-400 shrink-0" />
              <span>
                {inviteToken
                  ? 'Invitation code detected! Sign in with the invited Google email below to activate your workspace.'
                  : 'Invite-only workspace: Sign in with your authorized Google account or paste an invite code.'}
              </span>
            </div>

            {showInviteInput ? (
              <div className="text-left space-y-1.5">
                <label className="text-[11px] font-semibold text-slate-400 flex items-center justify-between">
                  <span>Invitation Token</span>
                  {inviteToken && (
                    <span className="text-emerald-400 text-[10px] font-mono">Attached</span>
                  )}
                </label>
                <input
                  type="text"
                  value={inviteToken}
                  onChange={(e) => setInviteToken(e.target.value)}
                  placeholder="Paste invite token from your invitation link"
                  className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-xs font-mono text-cyan-300 placeholder-slate-500 focus:outline-none focus:border-cyan-500"
                />
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setShowInviteInput(true)}
                className="text-[11px] text-cyan-400 hover:text-cyan-300 font-semibold cursor-pointer"
              >
                Joining via an invitation token? Click here
              </button>
            )}

            {authError && (
              <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs flex items-center gap-2 text-left">
                <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
                <span>{authError}</span>
              </div>
            )}

            <div className="pt-2 flex flex-col items-center justify-center min-h-[50px]">
              {isVerifying ? (
                <div className="flex items-center gap-2 text-sm text-cyan-400 py-2">
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Verifying Google account...</span>
                </div>
              ) : (
                <div ref={googleBtnRef} className="flex justify-center" />
              )}
            </div>

            <p className="text-[11px] text-slate-500">
              Protected by Google OAuth 2.0 & RFC 6238 Authenticator MFA
            </p>
          </div>
        )}

        {/* Step: SETUP TOTP (First-time Authenticator enrollment) */}
        {authStep === 'setup_totp' && preAuthData && (
          <div className="space-y-5">
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={resetAuthFlow}
                className="p-1.5 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-slate-200 cursor-pointer"
              >
                <ArrowLeft className="w-4 h-4" />
              </button>
              <div>
                <h3 className="text-base font-semibold text-white">Set up Google Authenticator</h3>
                <p className="text-xs text-slate-400">Step 2: Enroll your two-factor authentication</p>
              </div>
            </div>

            {authError && (
              <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
                <span>{authError}</span>
              </div>
            )}

            {/* QR Code */}
            <div className="flex flex-col items-center justify-center p-4 bg-white rounded-xl shadow-inner">
              <img
                src={`https://api.qrserver.com/v1/create-qr-code/?size=160x160&data=${encodeURIComponent(preAuthData.totp_uri)}`}
                alt="Authenticator QR Code"
                className="w-40 h-40"
              />
              <span className="text-[10px] text-slate-600 mt-2 font-mono">Scan in Google Authenticator</span>
            </div>

            {/* Manual Secret Key */}
            <div className="p-3 rounded-xl bg-slate-800/80 border border-slate-700/80 space-y-1.5">
              <div className="flex items-center justify-between text-xs">
                <span className="text-slate-400">Can't scan? Copy key manually:</span>
                <button
                  type="button"
                  onClick={handleCopySecret}
                  className="flex items-center gap-1 text-cyan-400 hover:text-cyan-300 text-[11px] font-semibold cursor-pointer"
                >
                  {copiedKey ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                  <span>{copiedKey ? 'Copied' : 'Copy Key'}</span>
                </button>
              </div>
              <div className="font-mono text-xs text-slate-200 tracking-wider break-all bg-slate-950/60 p-2 rounded-lg border border-slate-800">
                {preAuthData.secret}
              </div>
            </div>

            {/* Backup Codes */}
            {preAuthData.backup_codes && (
              <details className="group rounded-xl bg-slate-800/40 border border-slate-700/40 p-3 text-xs">
                <summary className="flex items-center justify-between cursor-pointer font-medium text-amber-400">
                  <div className="flex items-center gap-1.5">
                    <ShieldAlert className="w-4 h-4" />
                    <span>Emergency Recovery Backup Codes (Save these!)</span>
                  </div>
                  <span className="text-[10px] text-slate-400 group-open:hidden">Show</span>
                </summary>
                <div className="mt-3 space-y-2">
                  <p className="text-[11px] text-slate-400">
                    If you ever lose your phone, each code below can be used once to log in:
                  </p>
                  <div className="grid grid-cols-2 gap-1.5 font-mono text-[11px] bg-slate-950/60 p-2.5 rounded-lg border border-slate-800">
                    {preAuthData.backup_codes.map((c, i) => (
                      <span key={i} className="text-slate-300">{c}</span>
                    ))}
                  </div>
                  <button
                    type="button"
                    onClick={handleCopyBackup}
                    className="w-full flex items-center justify-center gap-1.5 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold cursor-pointer"
                  >
                    {copiedBackup ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                    <span>{copiedBackup ? 'Backup Codes Copied!' : 'Copy All Backup Codes'}</span>
                  </button>
                </div>
              </details>
            )}

            {/* 6-Digit Verification Input */}
            <form onSubmit={handleTotpSubmit} className="space-y-3 pt-1">
              <label className="block text-xs font-medium text-slate-300">
                Enter 6-digit code from Google Authenticator to confirm:
              </label>
              <input
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                autoFocus
                disabled={isVerifying}
                value={totpCode}
                onChange={handleTotpCodeChange}
                placeholder="123456"
                className="w-full tracking-widest text-center font-mono text-xl py-2.5 rounded-xl bg-slate-950 border border-slate-700 focus:border-cyan-500 focus:ring-1 focus:ring-cyan-500 outline-none text-white placeholder-slate-600 disabled:opacity-50"
              />
              <button
                type="submit"
                disabled={totpCode.length !== 6 || isVerifying}
                className="w-full py-2.5 rounded-xl bg-cyan-600 hover:bg-cyan-500 disabled:bg-slate-800 disabled:text-slate-500 text-white font-semibold text-sm flex items-center justify-center gap-2 cursor-pointer transition-colors"
              >
                {isVerifying ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>Activating 2FA...</span>
                  </>
                ) : (
                  <span>Activate 2FA & Access Dashboard</span>
                )}
              </button>
            </form>
          </div>
        )}

        {/* Step: VERIFY TOTP (Normal Login) */}
        {authStep === 'verify_totp' && (
          <div className="space-y-5">
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={resetAuthFlow}
                className="p-1.5 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-slate-200 cursor-pointer"
              >
                <ArrowLeft className="w-4 h-4" />
              </button>
              <div>
                <h3 className="text-base font-semibold text-white">Authenticator Verification</h3>
                <p className="text-xs text-slate-400">Signed in as {preAuthData?.name || preAuthData?.email}</p>
              </div>
            </div>

            <div className="p-4 rounded-xl bg-cyan-500/5 border border-cyan-500/20 text-xs text-cyan-200 flex items-center gap-3">
              <KeyRound className="w-5 h-5 text-cyan-400 shrink-0" />
              <span>Open Google Authenticator on your mobile device and enter the 6-digit code.</span>
            </div>

            {authError && (
              <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
                <span>{authError}</span>
              </div>
            )}

            <form onSubmit={handleTotpSubmit} className="space-y-4">
              <input
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                autoFocus
                disabled={isVerifying}
                value={totpCode}
                onChange={handleTotpCodeChange}
                placeholder="000 000"
                className="w-full tracking-widest text-center font-mono text-2xl py-3 rounded-xl bg-slate-950 border border-slate-700 focus:border-cyan-500 focus:ring-1 focus:ring-cyan-500 outline-none text-white placeholder-slate-600 disabled:opacity-50"
              />

              <button
                type="submit"
                disabled={totpCode.length !== 6 || isVerifying}
                className="w-full py-2.5 rounded-xl bg-cyan-600 hover:bg-cyan-500 disabled:bg-slate-800 disabled:text-slate-500 text-white font-semibold text-sm flex items-center justify-center gap-2 cursor-pointer transition-colors"
              >
                {isVerifying ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>Verifying code...</span>
                  </>
                ) : (
                  <span>Verify & Unlock</span>
                )}
              </button>

              <div className="text-center pt-1">
                <button
                  type="button"
                  onClick={() => setAuthStep('verify_backup')}
                  className="text-xs text-slate-400 hover:text-cyan-400 underline cursor-pointer"
                >
                  Lost device? Use emergency recovery code
                </button>
              </div>
            </form>
          </div>
        )}

        {/* Step: VERIFY BACKUP CODE */}
        {authStep === 'verify_backup' && (
          <div className="space-y-5">
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => setAuthStep('verify_totp')}
                className="p-1.5 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-slate-200 cursor-pointer"
              >
                <ArrowLeft className="w-4 h-4" />
              </button>
              <div>
                <h3 className="text-base font-semibold text-white">Emergency Recovery Code</h3>
                <p className="text-xs text-slate-400">One-time single-use backup code</p>
              </div>
            </div>

            {authError && (
              <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
                <span>{authError}</span>
              </div>
            )}

            <form onSubmit={handleBackupSubmit} className="space-y-4">
              <input
                type="text"
                autoFocus
                value={backupCode}
                onChange={(e) => setBackupCode(e.target.value.toUpperCase())}
                placeholder="XXXX-XXXX"
                className="w-full uppercase tracking-widest text-center font-mono text-xl py-3 rounded-xl bg-slate-950 border border-slate-700 focus:border-cyan-500 focus:ring-1 focus:ring-cyan-500 outline-none text-white placeholder-slate-600"
              />

              <button
                type="submit"
                disabled={!backupCode.trim() || isVerifying}
                className="w-full py-2.5 rounded-xl bg-cyan-600 hover:bg-cyan-500 disabled:bg-slate-800 disabled:text-slate-500 text-white font-semibold text-sm flex items-center justify-center gap-2 cursor-pointer transition-colors"
              >
                {isVerifying ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>Verifying backup code...</span>
                  </>
                ) : (
                  <span>Verify Recovery Code</span>
                )}
              </button>

              <div className="text-center pt-1">
                <button
                  type="button"
                  onClick={() => setAuthStep('verify_totp')}
                  className="text-xs text-slate-400 hover:text-cyan-400 underline cursor-pointer"
                >
                  Return to Authenticator 6-digit PIN
                </button>
              </div>
            </form>
          </div>
        )}

      </div>
    </div>
  );
}
