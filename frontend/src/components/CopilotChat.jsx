import React, { useState, useEffect } from 'react';
import { Bot, Send, Sparkles, MessageSquare, AlertCircle, Loader2, Maximize2, Minimize2, X, ChevronDown, Cpu, KeyRound } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { useAuth } from '../context/AuthContext';
import { useTenant } from '../context/TenantContext';

const SUGGESTIONS = [
  'What is my net projected cash flow for the next 30 days?',
  'Analyze look-through exposure: What is my total exposure to HDFC Bank?',
  'Which mutual fund schemes have high portfolio overlap?',
  'What are my upcoming dividend payouts, SGB coupons, and SIP debits?',
  'Analyze my portfolio risk & asset concentration',
  'Which 3 holdings generated the highest returns?',
  'Suggest rebalancing or tax loss harvesting opportunities',
  'What is my exposure to equities vs ETFs vs REITs?',
  'Break down allocation across family members',
  'Which are my top 5 laggards or drawdown positions?',
  'What is my US equities vs Indian domestic exposure?',
  'Suggest a 90-day rebalancing plan to improve XIRR',
];

const DEFAULT_MODELS = [
  { id: 'auto', name: '⚡ Auto (Gemini ↔ Groq)', badge: 'Smart' },
  { id: 'gemini-3.5-flash', name: 'Google Gemini 3.5 Flash', badge: '1M TPM' },
  { id: 'gemini-3-flash-preview', name: 'Google Gemini 3 Flash Preview', badge: 'Preview' },
  { id: 'groq-120b', name: 'Groq: GPT-OSS 120B', badge: 'LPU Speed' },
  { id: 'groq-qwen', name: 'Groq: Qwen 27B', badge: 'Balanced' },
  { id: 'groq-20b', name: 'Groq: GPT-OSS 20B', badge: 'Fastest' },
];

const markdownComponents = {
  table: ({ children }) => (
    <div className="overflow-x-auto custom-horizontal-scrollbar my-3 border border-slate-800 rounded-lg shadow-sm bg-slate-900/80 pb-2">
      <table className="min-w-full text-left text-xs divide-y divide-slate-800 border-collapse">
        {children}
      </table>
    </div>
  ),
  thead: ({ children }) => (
    <thead className="bg-slate-800/90 text-slate-200 font-semibold uppercase tracking-wider text-[10px]">
      {children}
    </thead>
  ),
  tbody: ({ children }) => (
    <tbody className="divide-y divide-slate-800/60 font-mono text-[11px]">
      {children}
    </tbody>
  ),
  tr: ({ children }) => (
    <tr className="hover:bg-slate-800/50 transition-colors">
      {children}
    </tr>
  ),
  th: ({ children }) => (
    <th className="px-3 py-2 text-slate-200 font-semibold border-b border-slate-700/60">
      {children}
    </th>
  ),
  td: ({ children }) => (
    <td className="px-3 py-2 text-slate-300 whitespace-nowrap">
      {children}
    </td>
  ),
  h1: ({ children }) => (
    <h1 className="text-base font-bold text-slate-100 mt-4 mb-2 flex items-center gap-2 border-b border-slate-800 pb-1">
      {children}
    </h1>
  ),
  h2: ({ children }) => (
    <h2 className="text-sm font-bold text-cyan-400 mt-4 mb-2 flex items-center gap-1.5 border-b border-slate-800/80 pb-1">
      {children}
    </h2>
  ),
  h3: ({ children }) => (
    <h3 className="text-xs font-semibold text-indigo-300 mt-3 mb-1.5">
      {children}
    </h3>
  ),
  ul: ({ children }) => (
    <ul className="space-y-1.5 my-2 pl-4 list-disc marker:text-cyan-400 text-slate-300">
      {children}
    </ul>
  ),
  ol: ({ children }) => (
    <ol className="space-y-1.5 my-2 pl-4 list-decimal marker:text-indigo-400 text-slate-300">
      {children}
    </ol>
  ),
  li: ({ children }) => (
    <li className="leading-relaxed pl-0.5">
      {children}
    </li>
  ),
  p: ({ children }) => (
    <p className="my-2 leading-relaxed text-slate-300">
      {children}
    </p>
  ),
  strong: ({ children }) => (
    <strong className="font-semibold text-slate-100">
      {children}
    </strong>
  ),
  hr: () => (
    <hr className="my-3 border-slate-800" />
  ),
  code: ({ inline, children }) => (
    <code className="bg-slate-800/90 text-cyan-300 px-1.5 py-0.5 rounded text-[11px] font-mono border border-slate-700/50">
      {children}
    </code>
  ),
  blockquote: ({ children }) => (
    <blockquote className="border-l-2 border-indigo-500 pl-3 my-2 italic text-slate-400 bg-slate-900/40 py-1 rounded-r">
      {children}
    </blockquote>
  ),
};

export default function CopilotChat({ holdingsCount = 0, onOpenAiSettings = null }) {
  const { user, authFetch } = useAuth();
  const { aiConfigured, aiConfig } = useTenant();
  const greetingName = user?.name ? ` ${user.name.split(' ')[0]}` : '';
  const [prompt, setPrompt] = useState('');
  const [models, setModels] = useState(DEFAULT_MODELS);
  const [backendConfigured, setBackendConfigured] = useState(true);
  const [selectedModel, setSelectedModel] = useState(() => {
    return localStorage.getItem('copilot_selected_model') || 'auto';
  });
  const [isExpanded, setIsExpanded] = useState(false);
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      content: `Hello${greetingName}! I am your **GenAI Portfolio Copilot**. I have real-time visibility into your ${holdingsCount} active holdings across Dhan, Zerodha, CAMS/KFintech Mutual Funds, NPS, EPF, and other asset classes. How can I help you analyze your investments today?`,
    },
  ]);
  const [isLoading, setIsLoading] = useState(false);

  // Fetch available AI models for current tenant
  useEffect(() => {
    authFetch('/api/copilot/models')
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!data) return;
        setBackendConfigured(Boolean(data.is_configured));
        if (Array.isArray(data.models) && data.models.length > 0) {
          setModels(data.models);
          if (!data.models.some((m) => m.id === selectedModel)) {
            setSelectedModel('auto');
            localStorage.setItem('copilot_selected_model', 'auto');
          }
        } else if (data.is_configured === false) {
          setModels([]);
        }
      })
      .catch(() => {});
  }, [authFetch, aiConfig?.has_gemini_key, aiConfig?.has_groq_key, aiConfig?.preferred_provider]);

  const isCopilotReady = Boolean(aiConfigured || backendConfigured);

  const handleModelChange = (e) => {
    const val = e.target.value;
    setSelectedModel(val);
    localStorage.setItem('copilot_selected_model', val);
  };

  // Handle ESC key to collapse
  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === 'Escape' && isExpanded) {
        setIsExpanded(false);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isExpanded]);

  // Lock background scroll when expanded
  useEffect(() => {
    if (isExpanded) {
      document.body.style.overflow = 'hidden';
    } else {
      document.body.style.overflow = 'unset';
    }
    return () => {
      document.body.style.overflow = 'unset';
    };
  }, [isExpanded]);

  const handleSend = async (textToSend) => {
    const query = textToSend || prompt;
    if (!query.trim() || isLoading) return;

    const userMsg = { role: 'user', content: query };
    setMessages((prev) => [...prev, userMsg]);
    setPrompt('');
    setIsLoading(true);

    try {
      const token = localStorage.getItem('portfolio_auth_token');
      const headers = { 'Content-Type': 'application/json' };
      if (token) {
        headers['Authorization'] = `Bearer ${token}`;
      }
      const res = await fetch('/api/copilot/chat', {
        method: 'POST',
        headers,
        body: JSON.stringify({
          prompt: query,
          model: selectedModel,
        }),
      });

      if (!res.ok) {
        throw new Error(`API responded with status ${res.status}`);
      }

      const data = await res.json();
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: data.reply || 'No analysis returned.',
          model: data.model,
          provider: data.provider,
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: `⚠️ Could not complete AI analysis: ${err.message}. Make sure the backend server and AI API keys are configured.`,
        },
      ]);
    } finally {
      setIsLoading(false);
    }
  };

  const currentModelObj = models.find((m) => m.id === selectedModel) || models[0];

  return (
    <>
      {/* Backdrop overlay when expanded */}
      {isExpanded && (
        <div
          onClick={() => setIsExpanded(false)}
          className="fixed inset-0 bg-black/85 z-40 transition-opacity animate-in fade-in duration-200"
          aria-hidden="true"
        />
      )}

      {/* Main Chat Container */}
      <div
        className={
          isExpanded
            ? 'fixed top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 z-50 w-[95vw] max-w-7xl xl:max-w-[1650px] 2xl:max-w-[1850px] h-[92vh] bg-slate-900 border border-slate-700/90 rounded-2xl shadow-2xl flex flex-col overflow-hidden ring-1 ring-white/10 animate-in zoom-in-95 duration-200'
            : 'bg-slate-900/80 border border-slate-800 rounded-xl shadow-lg flex flex-col h-[520px] max-h-[520px] justify-between'
        }
      >
        {/* Copilot Header */}
        <div className="p-3.5 border-b border-slate-800 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-tr from-cyan-500 to-indigo-600 flex items-center justify-center text-white shadow-md shadow-cyan-500/20 shrink-0">
              <Bot className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <h2 className="text-sm font-bold text-slate-100 flex items-center gap-2 truncate">
                Portfolio AI Copilot
              </h2>
              <p className="text-[11px] text-slate-400 truncate">Context-grounded portfolio intelligence</p>
            </div>
          </div>

          {/* Interactive Model Selector & Action Buttons */}
          <div className="flex items-center gap-2 shrink-0">
            {/* Model Dropdown Selector */}
            <div className="relative inline-flex items-center">
              <select
                value={selectedModel}
                onChange={handleModelChange}
                disabled={isLoading}
                title="Select AI model for Copilot analysis"
                className="appearance-none bg-slate-950/90 hover:bg-slate-950 text-cyan-300 font-medium text-[11px] border border-cyan-500/30 hover:border-cyan-500/60 rounded-lg pl-2.5 pr-7 py-1.5 focus:outline-none focus:ring-1 focus:ring-cyan-400 transition cursor-pointer shadow-sm"
              >
                {models.map((m) => (
                  <option key={m.id} value={m.id} className="bg-slate-900 text-slate-200 py-1">
                    {m.name}
                  </option>
                ))}
              </select>
              <ChevronDown className="w-3.5 h-3.5 text-cyan-400/80 absolute right-2 pointer-events-none" />
            </div>

            {/* Expand / Minimize Action Buttons */}
            <button
              type="button"
              onClick={() => setIsExpanded(!isExpanded)}
              className="p-1.5 px-3 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 hover:text-white border border-slate-700/80 transition cursor-pointer flex items-center gap-1.5 text-xs shadow-sm"
              title={isExpanded ? 'Collapse to sidebar (Esc)' : 'Expand over main page'}
            >
              {isExpanded ? (
                <>
                  <Minimize2 className="w-3.5 h-3.5 text-cyan-400" />
                  <span className="text-[11px] font-medium">Collapse</span>
                </>
              ) : (
                <>
                  <Maximize2 className="w-3.5 h-3.5 text-cyan-400" />
                  <span className="text-[11px] font-medium">Expand</span>
                </>
              )}
            </button>
            {isExpanded && (
              <button
                type="button"
                onClick={() => setIsExpanded(false)}
                className="p-1.5 px-2 rounded-lg bg-slate-800/80 hover:bg-rose-950/60 text-slate-400 hover:text-rose-300 border border-slate-700/80 hover:border-rose-500/50 transition cursor-pointer flex items-center justify-center"
                title="Close overlay (Esc)"
              >
                <X className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>

        {/* Messages Scroll Area */}
        <div className="flex-1 min-h-0 overflow-y-auto p-3 sm:p-4 space-y-3 text-xs">
          {!isCopilotReady && (
            <div className="p-3.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-200 space-y-2">
              <div className="flex items-center gap-2 font-semibold text-xs">
                <KeyRound className="w-4 h-4 text-amber-400 shrink-0" />
                <span>Bring Your Own AI Key (BYOK) Required</span>
              </div>
              <p className="text-[11px] text-amber-200/80 leading-relaxed">
                This household workspace does not have a Gemini or Groq API key configured yet. Add your personal API key in Tenant Settings to activate AI insights and document analysis.
              </p>
              {onOpenAiSettings && (
                <button
                  type="button"
                  onClick={onOpenAiSettings}
                  className="px-3 py-1.5 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 text-amber-100 border border-amber-400/40 text-[11px] font-semibold cursor-pointer transition"
                >
                  Configure AI Keys →
                </button>
              )}
            </div>
          )}
          {messages.map((m, idx) => (
            <div
              key={idx}
              className={`flex gap-3 ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              {m.role === 'assistant' && (
                <div className="w-6 h-6 rounded bg-indigo-600/30 border border-indigo-500/40 text-indigo-400 flex items-center justify-center shrink-0 mt-0.5">
                  <Sparkles className="w-3.5 h-3.5" />
                </div>
              )}
              <div
                className={`rounded-xl p-3.5 leading-relaxed ${
                  m.role === 'user'
                    ? 'max-w-[85%] bg-indigo-600 text-white font-medium ml-auto whitespace-pre-wrap'
                    : isExpanded
                    ? 'max-w-[98%] w-full bg-slate-950/80 border border-slate-800 text-slate-200'
                    : 'max-w-[95%] lg:max-w-[92%] bg-slate-950/80 border border-slate-800 text-slate-200'
                }`}
              >
                {m.role === 'user' ? (
                  m.content
                ) : (
                  <div>
                    <div className="markdown-content">
                      <ReactMarkdown
                        remarkPlugins={[remarkGfm]}
                        components={markdownComponents}
                      >
                        {m.content}
                      </ReactMarkdown>
                    </div>
                    {m.model && (
                      <div className="mt-3 pt-2 border-t border-slate-800/80 flex items-center gap-1.5 text-[10px] text-slate-400 font-mono">
                        <Sparkles className="w-3 h-3 text-cyan-400 shrink-0" />
                        <span>Analyzed by <span className="text-cyan-300 font-semibold">{m.model}</span></span>
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>
          ))}
          {isLoading && (
            <div className="flex items-center gap-2 text-slate-400 italic text-xs py-2">
              <Loader2 className="w-4 h-4 animate-spin text-cyan-400" />
              {currentModelObj?.name || 'AI'} is analyzing your multi-broker portfolio...
            </div>
          )}
        </div>

        {/* Suggestion Pills */}
        <div className="px-3 py-1.5 border-t border-slate-800/60 flex items-center gap-1.5 overflow-x-auto no-scrollbar shrink-0">
          {SUGGESTIONS.map((s, idx) => (
            <button
              key={idx}
              onClick={() => handleSend(s)}
              disabled={isLoading}
              className="px-2.5 py-1 rounded-md bg-slate-800/80 hover:bg-slate-700/80 text-[11px] text-slate-300 border border-slate-700/60 transition cursor-pointer disabled:opacity-50 whitespace-nowrap shrink-0"
            >
              {s}
            </button>
          ))}
        </div>

        {/* Chat Input Bar */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleSend();
          }}
          className="p-2.5 border-t border-slate-800 flex items-center gap-2 shrink-0"
        >
          <input
            type="text"
            placeholder={`Ask ${currentModelObj?.name ? currentModelObj.name.split(':')[0] : 'Copilot'} about positions, risk, or tax harvesting...`}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            disabled={isLoading}
            className="flex-1 bg-slate-950 border border-slate-800 rounded-lg px-3.5 py-2 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500 transition disabled:opacity-50"
          />
          <button
            type="submit"
            disabled={isLoading || !prompt.trim()}
            className="px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold shadow-md shadow-indigo-600/30 transition disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer flex items-center gap-1.5"
          >
            <Send className="w-3.5 h-3.5" />
            <span>Ask</span>
          </button>
        </form>
      </div>
    </>
  );
}
