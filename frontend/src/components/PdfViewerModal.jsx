import React, { useState, useEffect, useRef } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { useAuth } from '../context/AuthContext';
import { 
  X, 
  ExternalLink, 
  Download, 
  Maximize2, 
  Minimize2, 
  FileText, 
  Presentation, 
  Mic, 
  AlertCircle, 
  Loader2,
  ChevronRight,
  Sparkles,
  Bot,
  RefreshCw,
  Copy,
  Check,
  Send,
  Columns2,
  ChevronDown,
  GripVertical
} from 'lucide-react';

const DEFAULT_MODELS = [
  { id: 'auto', name: '⚡ Auto (Gemini ↔ Groq)', badge: 'Smart' },
  { id: 'gemini-3.5-flash', name: 'Google Gemini 3.5 Flash', badge: '1M Context' },
  { id: 'gemini-3-flash-preview', name: 'Google Gemini 3 Flash Preview', badge: 'Preview' },
  { id: 'groq-120b', name: 'Groq: GPT-OSS 120B', badge: 'LPU Speed' },
  { id: 'groq-qwen', name: 'Groq: Qwen 27B', badge: 'Balanced' },
];

const markdownComponents = {
  table: ({ children }) => (
    <div className="overflow-x-auto custom-horizontal-scrollbar my-3.5 border border-slate-800/80 rounded-xl shadow-xs bg-slate-900/80">
      <table className="min-w-full text-left text-xs border-collapse">
        {children}
      </table>
    </div>
  ),
  thead: ({ children }) => (
    <thead className="bg-slate-800/90 text-slate-200 font-bold uppercase tracking-wider text-[11px] border-b border-slate-700/80">
      {children}
    </thead>
  ),
  tbody: ({ children }) => (
    <tbody className="divide-y divide-slate-800/40 text-xs font-sans">
      {children}
    </tbody>
  ),
  tr: ({ children }) => (
    <tr className="hover:bg-slate-800/40 transition-colors">
      {children}
    </tr>
  ),
  th: ({ children }) => (
    <th className="px-3.5 py-2.5 font-bold border-b border-slate-700/60 text-left">
      {children}
    </th>
  ),
  td: ({ children }) => (
    <td className="px-3.5 py-2 border-b border-slate-800/40 font-medium leading-relaxed">
      {children}
    </td>
  ),
  h1: ({ children }) => (
    <h1 className="text-base font-bold text-slate-100 mt-4 mb-2 flex items-center gap-2 border-b border-slate-800 pb-1.5">
      {children}
    </h1>
  ),
  h2: ({ children }) => (
    <h2 className="text-sm font-bold text-cyan-400 mt-5 mb-2.5 flex items-center gap-2 border-b border-slate-800/80 pb-1.5">
      <span className="w-1.5 h-3.5 rounded-full bg-cyan-500 inline-block" />
      {children}
    </h2>
  ),
  h3: ({ children }) => (
    <h3 className="text-xs font-bold text-slate-100 tracking-wide mt-4 mb-2 flex items-center gap-1.5">
      {children}
    </h3>
  ),
  ul: ({ children }) => (
    <ul className="list-disc pl-5 my-2.5 space-y-1.5 text-xs leading-relaxed">
      {children}
    </ul>
  ),
  ol: ({ children }) => (
    <ol className="list-decimal pl-5 my-2.5 space-y-1.5 text-xs leading-relaxed">
      {children}
    </ol>
  ),
  li: ({ children }) => (
    <li className="leading-relaxed">
      {children}
    </li>
  ),
  p: ({ children }) => (
    <p className="my-2.5 text-xs leading-relaxed">
      {children}
    </p>
  ),
  blockquote: ({ children }) => (
    <blockquote className="border-l-4 border-cyan-500/60 pl-3.5 my-2.5 italic bg-cyan-950/20 py-2 rounded-r-lg text-xs">
      {children}
    </blockquote>
  ),
  strong: ({ children }) => (
    <strong className="font-bold">
      {children}
    </strong>
  ),
  code: ({ children }) => (
    <code className="px-1.5 py-0.5 rounded bg-slate-800 text-cyan-300 font-mono text-[11px] border border-slate-700/60">
      {children}
    </code>
  ),
  hr: () => <hr className="my-3.5 border-slate-800" />,
};

export default function PdfViewerModal({
  isOpen,
  onClose,
  asset,
  initialDocType = 'PRESENTATION'
}) {
  const { authFetch } = useAuth();
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);
  const [selectedDoc, setSelectedDoc] = useState(null);

  // AI Analysis State
  const [availableModels, setAvailableModels] = useState(DEFAULT_MODELS);
  const [selectedModel, setSelectedModel] = useState('auto');
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [analysisError, setAnalysisError] = useState(null);
  const [analysisMap, setAnalysisMap] = useState({}); // { [docUrl]: analysisResult }
  const [viewMode, setViewMode] = useState('SPLIT'); // 'SPLIT' | 'PDF' | 'AI'
  const [copied, setCopied] = useState(false);

  // Resizable Split Panes State
  const containerRef = useRef(null);
  const [splitPercent, setSplitPercent] = useState(() => {
    try {
      const saved = localStorage.getItem('pdf_viewer_split_percent');
      if (saved) {
        const val = parseFloat(saved);
        if (!isNaN(val) && val >= 20 && val <= 80) return val;
      }
    } catch (e) {}
    return 55;
  });
  const [isDragging, setIsDragging] = useState(false);

  // Q&A State
  const [questionText, setQuestionText] = useState('');
  const [isAsking, setIsAsking] = useState(false);
  const chatScrollRef = useRef(null);

  // Close on Escape key press (unless actively dragging)
  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === 'Escape' && isOpen && !isDragging) {
        onClose();
      }
    };
    if (isOpen) {
      window.addEventListener('keydown', handleKeyDown);
      document.body.style.overflow = 'hidden';
    }
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      document.body.style.overflow = 'unset';
    };
  }, [isOpen, onClose, isDragging]);

  // Resizer drag handler
  useEffect(() => {
    if (!isDragging) return;

    const handleMouseMove = (e) => {
      if (!containerRef.current) return;
      const rect = containerRef.current.getBoundingClientRect();
      if (rect.width <= 0) return;
      const rawPercent = ((e.clientX - rect.left) / rect.width) * 100;
      // Clamp between 20% and 80%
      const clamped = Math.min(Math.max(rawPercent, 20), 80);
      setSplitPercent(Math.round(clamped * 10) / 10);
    };

    const handleMouseUp = () => {
      setIsDragging(false);
      try {
        localStorage.setItem('pdf_viewer_split_percent', splitPercent.toString());
      } catch (e) {}
    };

    window.addEventListener('mousemove', handleMouseMove);
    window.addEventListener('mouseup', handleMouseUp);
    return () => {
      window.removeEventListener('mousemove', handleMouseMove);
      window.removeEventListener('mouseup', handleMouseUp);
    };
  }, [isDragging, splitPercent]);

  // Fetch available AI models from backend on mount
  useEffect(() => {
    if (!isOpen) return;
    const fetchModels = async () => {
      try {
        const res = await authFetch('/api/copilot/models');
        if (res.ok) {
          const data = await res.json();
          if (data.models && Array.isArray(data.models) && data.models.length > 0) {
            setAvailableModels(data.models);
          }
        }
      } catch (err) {
        console.warn('Could not fetch AI models:', err);
      }
    };
    fetchModels();
  }, [isOpen]);

  // Determine available documents and initial selected document
  useEffect(() => {
    if (!asset) return;

    let docs = [];
    if (Array.isArray(asset.documents) && asset.documents.length > 0) {
      docs = [...asset.documents];
    } else {
      if (asset.presentation_url) {
        docs.push({
          title: `Investor Presentation — ${asset.latest_quarter || ''}`.trim(),
          url: asset.presentation_url,
          type: 'PRESENTATION',
        });
      }
      if (asset.filing_url && asset.filing_url !== asset.presentation_url) {
        docs.push({
          title: `Official Financial Results & Outcome — ${asset.latest_quarter || ''}`.trim(),
          url: asset.filing_url,
          type: 'OUTCOME',
        });
      }
    }

    if (docs.length > 0) {
      let match = null;
      if (initialDocType === 'PRESENTATION') {
        match = docs.find((d) => d.type === 'PRESENTATION');
      } else if (initialDocType === 'OUTCOME') {
        match = docs.find((d) => {
          const t = (d.title || '').toLowerCase();
          return (d.type === 'OUTCOME') && 
            (t.includes('result') || t.includes('financial') || t.includes('dpu') || t.includes('distribution') || t.includes('unaudited')) &&
            !t.includes('director') && !t.includes('appointment');
        }) || docs.find((d) => d.type === 'OUTCOME');
      }
      if (!match) match = docs[0];
      setSelectedDoc(match);
      setIsLoading(true);
      setLoadError(false);
    } else {
      setSelectedDoc(null);
    }
  }, [asset, initialDocType, isOpen]);

  if (!isOpen || !asset) return null;

  const docs = Array.isArray(asset.documents) && asset.documents.length > 0 
    ? asset.documents 
    : [
        asset.presentation_url && { title: 'Investor Presentation', url: asset.presentation_url, type: 'PRESENTATION' },
        asset.filing_url && { title: 'Official Filing', url: asset.filing_url, type: 'OUTCOME' }
      ].filter(Boolean);

  const proxyUrl = selectedDoc ? `/api/proxy/pdf?url=${encodeURIComponent(selectedDoc.url)}` : null;
  const currentAnalysis = selectedDoc ? analysisMap[selectedDoc.url] : null;

  const getDocTypeIcon = (type) => {
    switch (type) {
      case 'PRESENTATION':
        return <Presentation className="w-3.5 h-3.5 text-amber-400" />;
      case 'TRANSCRIPT':
        return <Mic className="w-3.5 h-3.5 text-indigo-400" />;
      default:
        return <FileText className="w-3.5 h-3.5 text-emerald-400" />;
    }
  };

  const getDocTypeBadge = (doc) => {
    if (!doc) return 'Document';
    const type = doc.type;
    const title = (doc.title || '').toLowerCase();
    
    if (type === 'PRESENTATION') return 'Presentation';
    if (type === 'TRANSCRIPT') return 'Transcript';
    if (type === 'ANNUAL_REPORT') return 'Annual Report';
    
    if (title.includes('financial') || title.includes('result') || title.includes('dpu') || title.includes('distribution') || title.includes('unaudited')) {
      return 'Financial Results & DPU';
    }
    if (title.includes('valuation')) return 'Valuation Report';
    if (title.includes('director') || title.includes('appointment')) return 'Director Appointment';
    if (title.includes('deviation') || title.includes('variation')) return 'Deviation Statement';
    if (title.includes('asset cover')) return 'Asset Cover';
    
    return 'Board Outcome';
  };

  // Run AI Document Analysis
  const handleAnalyzeDocument = async (customQ = null) => {
    if (!selectedDoc || !selectedDoc.url) return;

    if (customQ) {
      setIsAsking(true);
    } else {
      setIsAnalyzing(true);
      setAnalysisError(null);
    }

    try {
      const res = await authFetch('/api/copilot/analyze-document', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          url: selectedDoc.url,
          symbol: asset.symbol,
          company_name: asset.name,
          quarter: asset.latest_quarter,
          doc_type: selectedDoc.type || 'OUTCOME',
          model: selectedModel,
          custom_question: customQ || undefined,
        }),
      });

      if (!res.ok) {
        const errJson = await res.json().catch(() => ({}));
        throw new Error(errJson.detail || `Server returned HTTP ${res.status}`);
      }

      const data = await res.json();
      
      setAnalysisMap((prev) => {
        const existing = prev[selectedDoc.url];
        if (customQ && existing) {
          return {
            ...prev,
            [selectedDoc.url]: {
              ...existing,
              analysis: `${existing.analysis}\n\n---\n\n### 💬 Q: ${customQ}\n\n${data.analysis}`,
            }
          };
        }
        return {
          ...prev,
          [selectedDoc.url]: data
        };
      });

      if (viewMode === 'PDF') {
        setViewMode('SPLIT');
      }
      setQuestionText('');
    } catch (err) {
      console.error('Error analyzing document:', err);
      setAnalysisError(err.message || 'Analysis request failed');
    } finally {
      setIsAnalyzing(false);
      setIsAsking(false);
    }
  };

  const handleCopyAnalysis = () => {
    if (!currentAnalysis?.analysis) return;
    navigator.clipboard.writeText(currentAnalysis.analysis);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-2 sm:p-4 bg-slate-950/85 animate-in fade-in duration-150">
      <div 
        className={`pdf-modal-container bg-slate-900 border border-slate-700/80 shadow-2xl rounded-2xl flex flex-col overflow-hidden transition-all duration-200 ${
          isFullscreen 
            ? 'w-[98vw] h-[96vh]' 
            : 'w-full max-w-7xl h-[90vh]'
        }`}
      >
        {/* Header Bar */}
        <div className="px-4 py-2.5 bg-slate-900 border-b border-slate-800 flex flex-wrap items-center justify-between gap-2.5 shrink-0">
          {/* Company & Document Title */}
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-lg bg-slate-800 border border-slate-700 flex items-center justify-center shrink-0">
              {selectedDoc ? getDocTypeIcon(selectedDoc.type) : <FileText className="w-4 h-4 text-cyan-400" />}
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="font-bold text-sm text-slate-100 truncate">
                  {asset.name}
                </span>
                <span className="text-[10px] px-1.5 py-0.5 rounded bg-cyan-500/20 text-cyan-300 font-mono font-semibold">
                  {asset.symbol}
                </span>
                {asset.latest_quarter && (
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 font-mono">
                    {asset.latest_quarter}
                  </span>
                )}
              </div>
              <p className="text-[11px] text-slate-400 truncate max-w-xs sm:max-w-md">
                {selectedDoc?.title || 'Quarterly Document Viewer'}
              </p>
            </div>
          </div>

          {/* Document Switcher Tabs */}
          {docs.length > 1 && (
            <div className="flex items-center gap-1 p-1 bg-slate-950/70 rounded-xl border border-slate-800 shrink-0 max-w-full overflow-x-auto">
              {docs.slice(0, 4).map((doc, idx) => {
                const isSelected = selectedDoc?.url === doc.url;
                return (
                  <button
                    key={idx}
                    onClick={() => {
                      setSelectedDoc(doc);
                      setIsLoading(true);
                      setLoadError(false);
                    }}
                    className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium transition cursor-pointer shrink-0 ${
                      isSelected
                        ? 'bg-slate-800 text-white font-bold shadow-sm border border-slate-700'
                        : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/50'
                    }`}
                  >
                    {getDocTypeIcon(doc.type)}
                    <span>{getDocTypeBadge(doc)}</span>
                  </button>
                );
              })}
            </div>
          )}

          {/* AI Copilot Model Controls & Analysis Button */}
          <div className="flex items-center gap-2 shrink-0 ml-auto">
            {/* Model Selector Dropdown */}
            <div className="relative flex items-center">
              <select
                value={selectedModel}
                onChange={(e) => setSelectedModel(e.target.value)}
                disabled={isAnalyzing}
                className="appearance-none bg-slate-950/90 hover:bg-slate-950 text-cyan-300 font-medium text-xs border border-cyan-500/30 hover:border-cyan-500/60 rounded-xl pl-3 pr-8 py-1.5 focus:outline-none focus:ring-1 focus:ring-cyan-400 transition cursor-pointer shadow-xs disabled:opacity-50"
                title="Select AI Copilot model for document analysis"
              >
                {availableModels.map((m) => (
                  <option key={m.id} value={m.id} className="bg-slate-900 text-slate-200">
                    {m.name} {m.badge ? `(${m.badge})` : ''}
                  </option>
                ))}
              </select>
              <ChevronDown className="w-3.5 h-3.5 text-cyan-400/80 absolute right-2.5 pointer-events-none" />
            </div>

            {/* Analyze Action Button */}
            <button
              onClick={() => handleAnalyzeDocument()}
              disabled={isAnalyzing || !selectedDoc}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-cyan-600/20 hover:bg-cyan-600/30 text-cyan-300 border border-cyan-500/40 hover:border-cyan-400 text-xs font-semibold transition cursor-pointer shadow-xs disabled:opacity-50"
              title="Analyze this document with selected AI model"
            >
              {isAnalyzing ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin text-cyan-400" />
              ) : (
                <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
              )}
              <span className="hidden sm:inline">
                {currentAnalysis ? 'Re-analyze' : 'Analyze Doc'}
              </span>
            </button>

            {/* View Mode Toggle */}
            <div className="flex items-center p-0.5 bg-slate-950/70 rounded-xl border border-slate-800">
              <button
                onClick={() => setViewMode('PDF')}
                className={`p-1.5 rounded-lg text-xs transition cursor-pointer ${
                  viewMode === 'PDF' 
                    ? 'bg-slate-800 text-white font-bold' 
                    : 'text-slate-400 hover:text-slate-200'
                }`}
                title="View PDF only"
              >
                <FileText className="w-3.5 h-3.5" />
              </button>
              <button
                onClick={() => setViewMode('SPLIT')}
                className={`p-1.5 rounded-lg text-xs transition cursor-pointer flex items-center gap-1 ${
                  viewMode === 'SPLIT' 
                    ? 'bg-slate-800 text-cyan-300 font-bold' 
                    : 'text-slate-400 hover:text-slate-200'
                }`}
                title={`Side-by-side Split View (${Math.round(splitPercent)}% PDF / ${Math.round(100 - splitPercent)}% AI)`}
              >
                <Columns2 className="w-3.5 h-3.5" />
              </button>
              <button
                onClick={() => setViewMode('AI')}
                className={`p-1.5 rounded-lg text-xs transition cursor-pointer ${
                  viewMode === 'AI' 
                    ? 'bg-slate-800 text-cyan-300 font-bold' 
                    : 'text-slate-400 hover:text-slate-200'
                }`}
                title="View AI Insights report only"
              >
                <Bot className="w-3.5 h-3.5" />
              </button>
            </div>

            {/* Standard Utilities (Source, Download, Fullscreen, Close) */}
            {selectedDoc?.url && (
              <>
                <a
                  href={selectedDoc.url}
                  target="_blank"
                  rel="noreferrer"
                  className="hidden md:flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white text-xs font-semibold border border-slate-700 transition"
                  title="Open source PDF in new browser tab"
                >
                  <ExternalLink className="w-3.5 h-3.5" />
                  <span>Source</span>
                </a>
                <a
                  href={proxyUrl}
                  download={`${asset.symbol}_${selectedDoc.type || 'Filing'}.pdf`}
                  className="p-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white border border-slate-700 transition"
                  title="Download PDF"
                >
                  <Download className="w-3.5 h-3.5" />
                </a>
              </>
            )}

            <button
              onClick={() => setIsFullscreen((prev) => !prev)}
              className="p-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white border border-slate-700 transition cursor-pointer"
              title={isFullscreen ? 'Exit Fullscreen' : 'Fullscreen'}
            >
              {isFullscreen ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
            </button>

            <button
              onClick={onClose}
              className="p-1.5 rounded-xl bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 hover:text-rose-300 border border-rose-500/20 transition cursor-pointer ml-1"
              title="Close viewer (Esc)"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Modal Workspace Body with Draggable Split Pane */}
        <div 
          ref={containerRef}
          className={`flex-1 flex overflow-hidden bg-slate-950 relative ${
            isDragging ? 'select-none cursor-col-resize' : ''
          }`}
        >
          {/* Transparent Overlay during dragging to prevent iframe from trapping mouse events */}
          {isDragging && (
            <div className="absolute inset-0 z-50 bg-transparent cursor-col-resize select-none" />
          )}

          {/* LEFT PANE: PDF Iframe Viewer */}
          <div 
            style={{
              width: viewMode === 'SPLIT' 
                ? `${splitPercent}%` 
                : viewMode === 'PDF' 
                  ? '100%' 
                  : '0%'
            }}
            className={`relative flex flex-col ${isDragging ? '' : 'transition-[width] duration-75'} ${
              viewMode === 'PDF' 
                ? 'w-full h-full' 
                : viewMode === 'AI' 
                  ? 'hidden' 
                  : 'h-full border-r border-slate-800/80 overflow-hidden'
            }`}
          >
            {isLoading && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-slate-950/90 z-10 text-slate-400">
                <Loader2 className="w-8 h-8 animate-spin text-cyan-400" />
                <p className="text-xs font-mono">Loading presentation stream via secure proxy...</p>
              </div>
            )}

            {loadError || !proxyUrl ? (
              <div className="flex-1 flex flex-col items-center justify-center p-6 text-center max-w-md mx-auto">
                <AlertCircle className="w-10 h-10 text-amber-400 mb-2" />
                <h4 className="text-sm font-bold text-slate-200">Document Stream Unavailable</h4>
                <p className="text-xs text-slate-400 mt-1 mb-4">
                  The exchange or corporate portal could not be framed directly. You can view the document directly on the source website.
                </p>
                {selectedDoc?.url && (
                  <a
                    href={selectedDoc.url}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-2 px-4 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-bold transition shadow-lg shadow-cyan-900/30"
                  >
                    <span>Open Primary Document</span>
                    <ExternalLink className="w-3.5 h-3.5" />
                  </a>
                )}
              </div>
            ) : (
              <iframe
                src={proxyUrl}
                className={`w-full h-full border-none bg-slate-950 ${isDragging ? 'pointer-events-none' : ''}`}
                title={selectedDoc?.title || 'Document Viewer'}
                onLoad={() => setIsLoading(false)}
                onError={() => {
                  setIsLoading(false);
                  setLoadError(true);
                }}
              />
            )}
          </div>

          {/* DRAGGABLE RESIZER DIVIDER (Active in SPLIT mode) */}
          {viewMode === 'SPLIT' && (
            <div
              onMouseDown={(e) => {
                e.preventDefault();
                setIsDragging(true);
              }}
              onDoubleClick={() => {
                setSplitPercent(55);
                try {
                  localStorage.setItem('pdf_viewer_split_percent', '55');
                } catch (e) {}
              }}
              className={`group relative z-30 flex items-center justify-center w-2.5 -ml-1.5 -mr-1.5 cursor-col-resize transition-all select-none shrink-0 ${
                isDragging 
                  ? 'bg-cyan-500/80 shadow-[0_0_12px_rgba(6,182,212,0.8)]' 
                  : 'bg-transparent hover:bg-cyan-500/40'
              }`}
              title={`Drag to resize: ${Math.round(splitPercent)}% PDF / ${Math.round(100 - splitPercent)}% AI (Double-click to reset)`}
            >
              <div 
                className={`w-1 h-9 rounded-full transition-all flex items-center justify-center ${
                  isDragging 
                    ? 'bg-white h-12 shadow-md' 
                    : 'bg-slate-700/80 group-hover:bg-cyan-300 group-hover:h-12'
                }`}
              >
                <GripVertical className="w-2.5 h-2.5 text-slate-900 opacity-70" />
              </div>
            </div>
          )}

          {/* RIGHT PANE: AI Intelligence & Copilot Analysis */}
          <div 
            style={{
              width: viewMode === 'SPLIT' 
                ? `${100 - splitPercent}%` 
                : viewMode === 'AI' 
                  ? '100%' 
                  : '0%'
            }}
            className={`pdf-ai-pane flex flex-col bg-slate-900 border-l border-slate-800 ${isDragging ? '' : 'transition-[width] duration-75'} ${
              viewMode === 'AI' 
                ? 'w-full h-full' 
                : viewMode === 'PDF' 
                  ? 'hidden' 
                  : 'h-full overflow-hidden'
            }`}
          >
            {/* AI Panel Header */}
            <div className="px-4 py-2 bg-slate-900 border-b border-slate-800 flex items-center justify-between shrink-0">
              <div className="flex items-center gap-2">
                <div className="w-6 h-6 rounded-lg bg-cyan-500/10 border border-cyan-500/30 flex items-center justify-center">
                  <Bot className="w-3.5 h-3.5 text-cyan-400" />
                </div>
                <div>
                  <h3 className="text-xs font-bold text-slate-200 flex items-center gap-1.5">
                    <span>AI Document Copilot</span>
                    {currentAnalysis?.model && (
                      <span className="text-[10px] px-1.5 py-0.2 rounded bg-cyan-500/15 text-cyan-300 font-mono font-medium border border-cyan-500/30">
                        {currentAnalysis.model}
                      </span>
                    )}
                  </h3>
                </div>
              </div>

              <div className="flex items-center gap-1.5">
                {viewMode === 'SPLIT' && (
                  <span className="text-[10px] text-slate-400 font-mono hidden sm:inline px-1.5 py-0.5 rounded bg-slate-800/80 border border-slate-700/60">
                    {Math.round(splitPercent)}% / {Math.round(100 - splitPercent)}%
                  </span>
                )}
                {currentAnalysis && (
                  <button
                    onClick={handleCopyAnalysis}
                    className="flex items-center gap-1 px-2 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white text-[11px] font-medium border border-slate-700/80 transition cursor-pointer"
                    title="Copy AI analysis to clipboard"
                  >
                    {copied ? (
                      <>
                        <Check className="w-3 h-3 text-emerald-400" />
                        <span className="text-emerald-300 font-bold">Copied</span>
                      </>
                    ) : (
                      <>
                        <Copy className="w-3 h-3 text-slate-400" />
                        <span>Copy</span>
                      </>
                    )}
                  </button>
                )}
              </div>
            </div>

            {/* AI Content Scroll Area */}
            <div 
              ref={chatScrollRef}
              className="flex-1 overflow-y-auto custom-vertical-scrollbar p-4 space-y-4 text-slate-300 font-sans"
            >
              {isAnalyzing ? (
                <div className="flex flex-col items-center justify-center h-64 gap-4 text-center">
                  <div className="relative">
                    <div className="w-12 h-12 rounded-2xl bg-cyan-500/10 border border-cyan-500/30 flex items-center justify-center animate-pulse">
                      <Sparkles className="w-6 h-6 text-cyan-400 animate-spin" />
                    </div>
                  </div>
                  <div>
                    <h4 className="text-sm font-bold text-slate-200">Institutional Analysis in Progress...</h4>
                    <p className="text-xs text-slate-400 max-w-sm mt-1">
                      Extracting financial statements, DPU declaration, tax classification under Sec 10(23FD), and management guidance via {selectedModel}...
                    </p>
                  </div>
                </div>
              ) : analysisError ? (
                <div className="p-4 rounded-xl bg-rose-950/20 border border-rose-800/40 text-xs">
                  <div className="flex items-center gap-2 text-rose-300 font-bold mb-1">
                    <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
                    <span>Analysis Error</span>
                  </div>
                  <p className="text-rose-200/80 leading-relaxed">{analysisError}</p>
                  <button
                    onClick={() => handleAnalyzeDocument()}
                    className="mt-3 px-3 py-1.5 rounded-lg bg-rose-500/20 hover:bg-rose-500/30 text-rose-300 text-xs font-semibold border border-rose-500/30 transition cursor-pointer"
                  >
                    Retry Analysis
                  </button>
                </div>
              ) : currentAnalysis ? (
                <div className="markdown-content text-xs leading-relaxed space-y-3">
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm]}
                    components={markdownComponents}
                  >
                    {currentAnalysis.analysis}
                  </ReactMarkdown>
                </div>
              ) : (
                <div className="flex flex-col items-center justify-center h-72 text-center p-6 border border-dashed border-slate-800 rounded-2xl bg-slate-900/40">
                  <div className="w-12 h-12 rounded-2xl bg-slate-800/80 border border-slate-700 flex items-center justify-center mb-3">
                    <Bot className="w-6 h-6 text-cyan-400" />
                  </div>
                  <h4 className="text-sm font-bold text-slate-200">
                    Analyze This Document with AI Copilot
                  </h4>
                  <p className="text-xs text-slate-400 max-w-xs mt-1 mb-4 leading-relaxed">
                    Generate instant institutional takeaways, DPU breakdown & tax analysis, financial performance tables, and debt health from this filing.
                  </p>
                  <button
                    onClick={() => handleAnalyzeDocument()}
                    className="flex items-center gap-2 px-4 py-2 rounded-xl bg-gradient-to-r from-cyan-600 to-blue-600 hover:from-cyan-500 hover:to-blue-500 text-white text-xs font-bold transition shadow-lg shadow-cyan-900/30 cursor-pointer"
                  >
                    <Sparkles className="w-4 h-4 text-cyan-200" />
                    <span>Run Institutional Analysis</span>
                  </button>
                </div>
              )}
            </div>

            {/* Interactive Document Q&A Bar */}
            <div className="p-3 bg-slate-900 border-t border-slate-800 shrink-0">
              <form 
                onSubmit={(e) => {
                  e.preventDefault();
                  if (questionText.trim()) {
                    handleAnalyzeDocument(questionText.trim());
                  }
                }}
                className="flex items-center gap-2"
              >
                <input
                  type="text"
                  value={questionText}
                  onChange={(e) => setQuestionText(e.target.value)}
                  placeholder="Ask a question about this document (e.g. taxability, debt cost, guidance)..."
                  disabled={isAsking || isAnalyzing}
                  className="flex-1 bg-slate-950 text-slate-100 placeholder-slate-400 text-xs rounded-xl px-3.5 py-2 border border-slate-700/80 focus:outline-none focus:ring-1 focus:ring-cyan-400 disabled:opacity-50"
                />
                <button
                  type="submit"
                  disabled={!questionText.trim() || isAsking || isAnalyzing}
                  className="p-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold disabled:opacity-40 transition cursor-pointer shrink-0"
                  title="Ask question about document"
                >
                  {isAsking ? (
                    <Loader2 className="w-4 h-4 animate-spin text-white" />
                  ) : (
                    <Send className="w-4 h-4" />
                  )}
                </button>
              </form>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
