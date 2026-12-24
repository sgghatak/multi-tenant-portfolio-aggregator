import React, { createContext, useContext, useState, useEffect, useCallback, useMemo } from 'react';
import { useAuth } from './AuthContext';

const TenantContext = createContext(null);

function escapeRegex(str) {
  return String(str).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

export function TenantProvider({ children }) {
  const { user, token, authConfig, isAuthenticated, authFetch } = useAuth();
  const [tenant, setTenant] = useState(null);
  const [members, setMembers] = useState([]);
  const [connections, setConnections] = useState([]);
  const [aiConfig, setAiConfig] = useState({
    preferred_provider: 'auto',
    gemini_model: 'gemini-3.5-flash',
    groq_model: 'openai/gpt-oss-120b',
    has_gemini_key: false,
    has_groq_key: false,
  });
  const [tenantLoading, setTenantLoading] = useState(false);

  const refreshTenantContext = useCallback(async () => {
    if (authConfig.auth_enabled && !token) {
      setTenant(null);
      setMembers([]);
      setConnections([]);
      return;
    }
    if (!token && !authConfig.auth_enabled) {
      // Unauthenticated local dev fallback (AUTH disabled): try /api/tenant/context only if token present
      return;
    }
    setTenantLoading(true);
    try {
      const res = await authFetch('/api/tenant/context');
      if (res.ok) {
        const data = await res.json();
        setTenant(data.tenant || null);
        setMembers(Array.isArray(data.members) ? data.members : []);
        setConnections(Array.isArray(data.connections) ? data.connections : []);
        if (data.ai_config) {
          setAiConfig(data.ai_config);
        }
      }
    } catch (err) {
      console.warn('Could not load tenant context:', err);
    } finally {
      setTenantLoading(false);
    }
  }, [authConfig.auth_enabled, token, authFetch]);

  useEffect(() => {
    if (isAuthenticated) {
      refreshTenantContext();
    } else if (!token) {
      setTenant(null);
      setMembers([]);
      setConnections([]);
      setAiConfig({
        preferred_provider: 'auto',
        gemini_model: 'gemini-3.5-flash',
        groq_model: 'openai/gpt-oss-120b',
        has_gemini_key: false,
        has_groq_key: false,
      });
    }
  }, [isAuthenticated, token, refreshTenantContext]);

  const memberNames = useMemo(
    () => members.map((m) => m.display_name).filter(Boolean),
    [members]
  );

  const defaultOwner = useMemo(() => {
    const def = members.find((m) => m.is_default);
    return def?.display_name || memberNames[0] || user?.name || 'Primary';
  }, [members, memberNames, user?.name]);

  const connectedSources = useMemo(() => {
    const set = new Set();
    connections.forEach((c) => {
      if (c.is_enabled && c.source) {
        set.add(String(c.source).toUpperCase());
      }
    });
    return Array.from(set);
  }, [connections]);

  const aiConfigured = Boolean(aiConfig?.has_gemini_key || aiConfig?.has_groq_key);

  const memberRegexPattern = useMemo(() => {
    if (!memberNames.length) return null;
    const escaped = memberNames.map(escapeRegex).filter(Boolean);
    return escaped.length ? escaped.join('|') : null;
  }, [memberNames]);

  const maskMemberName = useCallback((name, isMasked) => {
    if (!isMasked || !name || name === 'ALL' || name === 'All Family') return name;
    if (name.length <= 2) return name;
    return name.slice(0, 2) + '•'.repeat(Math.min(6, Math.max(3, name.length - 2)));
  }, []);

  const maskHoldingName = useCallback(
    (name, isMasked) => {
      if (!isMasked || !name) return name;
      let res = String(name);
      if (memberRegexPattern) {
        const re = new RegExp(`\\((?:${memberRegexPattern})\\s*-\\s*([^)]+)\\)`, 'gi');
        res = res.replace(re, '($1)');
      }
      return res.trim();
    },
    [memberRegexPattern]
  );

  const maskSourceAccount = useCallback(
    (src, isMasked) => {
      if (!isMasked || !src) return src;
      let res = String(src);
      res = res.replace(/UAN:\s*[\d]+(\s*\([^)]+\))?/gi, 'UAN: •••••••••••• (••••••••)');
      res = res.replace(/PRAN:\s*[\d]+/gi, 'PRAN: ••••••••••••');
      res = res.replace(/Policy:\s*[\d]+/gi, 'Policy: ••••••');
      res = res.replace(/Mem:\s*[\d]+/gi, 'Mem: ••••••');
      if (memberRegexPattern) {
        const re = new RegExp(`\\((?:${memberRegexPattern})\\s*#\\d+\\)`, 'gi');
        res = res.replace(re, '(•••••••• #••••••••)');
      }
      res = res.replace(/Broker\s*(\d+)?\s*-\s*\d+/gi, 'Broker $1 - ••••••••');
      res = res.replace(/Folio:\s*[\d\w]+/gi, 'Folio: ••••••••••');
      res = res.replace(/Emp\s*#\d+/gi, 'Emp #••••••');
      res = res.replace(/A\/C:\s*[\d\w]+/gi, 'A/C: ••••••••');
      return res.trim();
    },
    [memberRegexPattern]
  );

  const maskSymbol = useCallback(
    (sym, isMasked) => {
      if (!isMasked || !sym) return sym;
      let res = String(sym);
      if (memberRegexPattern) {
        const re = new RegExp(`_(?:${memberRegexPattern})\\b`, 'gi');
        res = res.replace(re, '_••••••••');
      }
      return res;
    },
    [memberRegexPattern]
  );

  const value = {
    tenant,
    members,
    memberNames,
    defaultOwner,
    connections,
    connectedSources,
    aiConfig,
    aiConfigured,
    tenantLoading,
    refreshTenantContext,
    maskMemberName,
    maskHoldingName,
    maskSourceAccount,
    maskSymbol,
  };

  return <TenantContext.Provider value={value}>{children}</TenantContext.Provider>;
}

export function useTenant() {
  const ctx = useContext(TenantContext);
  if (!ctx) {
    throw new Error('useTenant must be used within a TenantProvider');
  }
  return ctx;
}
