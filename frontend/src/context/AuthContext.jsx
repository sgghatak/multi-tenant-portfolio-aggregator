import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => {
    try {
      const urlParams = new URLSearchParams(window.location.search);
      const urlToken = urlParams.get('token');
      if (urlToken) {
        localStorage.setItem('portfolio_auth_token', urlToken);
        return urlToken;
      }
    } catch (e) {}
    return localStorage.getItem('portfolio_auth_token') || null;
  });
  const [inviteToken, setInviteToken] = useState(() => {
    try {
      const urlParams = new URLSearchParams(window.location.search);
      return urlParams.get('invite') || '';
    } catch (e) {
      return '';
    }
  });
  const [user, setUser] = useState(null);
  const [authConfig, setAuthConfig] = useState({ google_client_id: null, auth_enabled: false });
  const [configLoading, setConfigLoading] = useState(true);
  const [sessionLoading, setSessionLoading] = useState(true);
  const [authStep, setAuthStep] = useState('idle'); // 'idle' | 'setup_totp' | 'verify_totp' | 'verify_backup'
  const [preAuthData, setPreAuthData] = useState(null);
  const [authError, setAuthError] = useState(null);
  const [isVerifying, setIsVerifying] = useState(false);

  // Load backend auth configuration
  useEffect(() => {
    async function fetchConfig() {
      try {
        const res = await fetch('/api/auth/config');
        if (res.ok) {
          const cfg = await res.json();
          setAuthConfig(cfg);
        }
      } catch (err) {
        console.warn('Could not load auth config:', err);
      } finally {
        setConfigLoading(false);
      }
    }
    fetchConfig();
  }, []);

  // Validate existing token
  useEffect(() => {
    async function validateSession() {
      if (!token) {
        setSessionLoading(false);
        return;
      }
      try {
        const res = await fetch('/api/auth/me', {
          headers: { Authorization: `Bearer ${token}` }
        });
        if (res.ok) {
          const userData = await res.json();
          setUser(userData);
        } else {
          // Token expired or invalid
          setToken(null);
          setUser(null);
          localStorage.removeItem('portfolio_auth_token');
        }
      } catch (err) {
        console.error('Session validation error:', err);
      } finally {
        setSessionLoading(false);
      }
    }
    validateSession();
  }, [token]);

  const loading = configLoading || sessionLoading;

  const authFetch = useCallback(async (url, options = {}) => {
    const headers = new Headers(options.headers || {});
    if (token) {
      headers.set('Authorization', `Bearer ${token}`);
    }
    const res = await fetch(url, { ...options, headers });
    if (res.status === 401 && authConfig.auth_enabled) {
      // Session expired
      setToken(null);
      setUser(null);
      localStorage.removeItem('portfolio_auth_token');
    }
    return res;
  }, [token, authConfig.auth_enabled]);

  const loginWithGoogle = async (idToken, inviteOverride = null) => {
    setAuthError(null);
    setIsVerifying(true);
    try {
      const effectiveInvite = (inviteOverride !== null ? inviteOverride : inviteToken || '').trim();
      const bodyPayload = { id_token: idToken };
      if (effectiveInvite) {
        bodyPayload.invite_token = effectiveInvite;
      }
      const res = await fetch('/api/auth/google', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(bodyPayload)
      });
      const data = await res.json();
      if (!res.ok || !data.success) {
        throw new Error(data.detail || data.error || 'Google login failed');
      }

      setPreAuthData(data);
      if (data.status === 'SETUP_REQUIRED') {
        setAuthStep('setup_totp');
      } else if (data.status === 'TOTP_REQUIRED') {
        setAuthStep('verify_totp');
      }
    } catch (err) {
      setAuthError(err.message);
    } finally {
      setIsVerifying(false);
    }
  };

  const verifyTotp = async (code) => {
    if (!preAuthData?.pre_auth_token) return;
    setAuthError(null);
    setIsVerifying(true);
    try {
      const res = await fetch('/api/auth/totp/verify', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          pre_auth_token: preAuthData.pre_auth_token,
          code: code
        })
      });
      const data = await res.json();
      if (!res.ok || !data.success) {
        throw new Error(data.detail || data.error || 'Verification failed');
      }

      localStorage.setItem('portfolio_auth_token', data.session_token);
      setToken(data.session_token);
      setUser(data.user);
      setAuthStep('idle');
      setPreAuthData(null);
      if (inviteToken) {
        setInviteToken('');
        try {
          const cleanUrl = new URL(window.location.href);
          cleanUrl.searchParams.delete('invite');
          window.history.replaceState({}, '', cleanUrl.toString());
        } catch (e) {}
      }
    } catch (err) {
      setAuthError(err.message);
    } finally {
      setIsVerifying(false);
    }
  };

  const verifyBackup = async (backupCode) => {
    if (!preAuthData?.pre_auth_token) return;
    setAuthError(null);
    setIsVerifying(true);
    try {
      const res = await fetch('/api/auth/backup/verify', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          pre_auth_token: preAuthData.pre_auth_token,
          backup_code: backupCode
        })
      });
      const data = await res.json();
      if (!res.ok || !data.success) {
        throw new Error(data.detail || data.error || 'Invalid backup code');
      }

      localStorage.setItem('portfolio_auth_token', data.session_token);
      setToken(data.session_token);
      setUser(data.user);
      setAuthStep('idle');
      setPreAuthData(null);
      if (inviteToken) {
        setInviteToken('');
        try {
          const cleanUrl = new URL(window.location.href);
          cleanUrl.searchParams.delete('invite');
          window.history.replaceState({}, '', cleanUrl.toString());
        } catch (e) {}
      }
    } catch (err) {
      setAuthError(err.message);
    } finally {
      setIsVerifying(false);
    }
  };

  const logout = () => {
    localStorage.removeItem('portfolio_auth_token');
    localStorage.removeItem('portfolio_masked');
    setToken(null);
    setUser(null);
    setAuthStep('idle');
    setPreAuthData(null);
    setAuthError(null);
  };

  const resetAuthFlow = () => {
    setAuthStep('idle');
    setPreAuthData(null);
    setAuthError(null);
  };

  const value = {
    user,
    token,
    authConfig,
    loading,
    isAuthenticated: Boolean(user && token),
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
    logout,
    resetAuthFlow,
    authFetch,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return ctx;
}
