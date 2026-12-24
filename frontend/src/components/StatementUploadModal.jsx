import React, { useState, useRef, useEffect } from 'react';
import {
  UploadCloud,
  FileText,
  FileSpreadsheet,
  CheckCircle2,
  AlertCircle,
  X,
  Lock,
  Eye,
  EyeOff,
  User,
  HelpCircle,
  ChevronDown,
  ChevronUp,
  RefreshCw,
  Sparkles,
  ArrowRight,
  ShieldCheck,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useTenant } from '../context/TenantContext';

export const STATEMENT_CATEGORIES = [
  {
    id: 'AUTO',
    name: 'Auto-Detect',
    shortName: 'Auto-Detect',
    icon: '⚡',
    badge: 'Smart Engine',
    desc: 'Automatically inspects headers, magic bytes & contents to route file',
    accept: '.pdf,.csv,.tsv,.xlsx,.xls,.json',
  },
  {
    id: 'ZERODHA',
    name: 'Zerodha Tradebook CSV',
    shortName: 'Zerodha CSV',
    icon: '📊',
    badge: 'Console Export',
    desc: 'Multi-year tradebook exported from console.zerodha.com (2021-2026+)',
    accept: '.csv,.tsv',
  },
  {
    id: 'CAS_MF',
    name: 'Mutual Funds eCAS',
    shortName: 'MF eCAS',
    icon: '📑',
    badge: 'CAMS / KFintech',
    desc: 'Consolidated Account Statement PDF with complete historical cashflows',
    accept: '.pdf',
  },
  {
    id: 'NPS',
    name: 'NPS Statement',
    shortName: 'NPS CRA',
    icon: '🏛️',
    badge: 'Protean / KFintech',
    desc: 'Tier I & Tier II transaction statement PDF from Protean CRA or KFintech',
    accept: '.pdf',
  },
  {
    id: 'EPF',
    name: 'EPF Passbook',
    shortName: 'EPFO Passbook',
    icon: '💼',
    badge: 'EPFO Trust',
    desc: 'Employee Provident Fund member passbook PDF or monthly credit slip',
    accept: '.pdf',
  },
  {
    id: 'PPF',
    name: 'PPF Statement',
    shortName: 'SBI PPF',
    icon: '🏦',
    badge: 'Bank Statement',
    desc: 'Public Provident Fund annual/periodic account statement PDF',
    accept: '.pdf',
  },
  {
    id: 'SAF',
    name: 'Superannuation (SAF)',
    shortName: 'Superannuation',
    icon: '🏢',
    badge: 'LIC / SAF Trust',
    desc: 'Superannuation annual fund statement PDF or monthly employer slip',
    accept: '.pdf',
  },
  {
    id: 'INDMONEY',
    name: 'INDmoney US Stocks',
    shortName: 'INDmoney',
    icon: '🇺🇸',
    badge: 'DriveWealth / Excel',
    desc: 'Order Book Excel (.xlsx/.xls) or Portfolio Summary JSON from INDmoney',
    accept: '.xlsx,.xls,.json',
  },
  {
    id: 'CONTRACT_NOTE',
    name: 'Contract Notes',
    shortName: 'Contract Notes',
    icon: '📜',
    badge: 'Broker PDF',
    desc: 'Daily or settlement contract note PDFs for family member accounts',
    accept: '.pdf',
  },
];

export default function StatementUploadModal({
  isOpen,
  onClose,
  onUploaded,
  initialCategory = 'AUTO',
}) {
  const { authFetch } = useAuth();
  const { members, defaultOwner } = useTenant();
  const memberOptions = members.length
    ? members.map((m) => ({
        id: m.display_name,
        label: `${m.display_name}${m.is_default ? ' (Primary)' : m.relationship_tag ? ` (${m.relationship_tag})` : ''}`,
      }))
    : [{ id: defaultOwner || 'Primary', label: `${defaultOwner || 'Primary'} (Primary)` }];
  const fileInputRef = useRef(null);
  const [selectedCategory, setSelectedCategory] = useState(initialCategory || 'AUTO');
  const [file, setFile] = useState(null);
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [owner, setOwner] = useState(defaultOwner || 'Primary');
  const [isDragging, setIsDragging] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadStatusMsg, setUploadStatusMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');
  const [successData, setSuccessData] = useState(null);
  const [showGuide, setShowGuide] = useState(false);

  useEffect(() => {
    if (defaultOwner && !memberOptions.some((m) => m.id === owner)) {
      setOwner(defaultOwner);
    }
  }, [defaultOwner, memberOptions, owner]);

  useEffect(() => {
    if (isOpen) {
      setSelectedCategory(initialCategory || 'AUTO');
      setFile(null);
      setPassword('');
      setErrorMsg('');
      setSuccessData(null);
      setUploadStatusMsg('');
    }
  }, [isOpen, initialCategory]);

  if (!isOpen) return null;

  const currentCatObj =
    STATEMENT_CATEGORIES.find((c) => c.id === selectedCategory) || STATEMENT_CATEGORIES[0];

  const handleDragOver = (e) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const autoInspectFileCategory = (selectedFile) => {
    const name = selectedFile.name.toLowerCase();
    if (selectedCategory !== 'AUTO') return selectedCategory;

    if (name.endsWith('.csv') || name.endsWith('.tsv') || name.includes('tradebook')) {
      return 'ZERODHA';
    }
    if (name.endsWith('.xlsx') || name.endsWith('.xls') || (name.endsWith('.json') && name.includes('indmoney'))) {
      return 'INDMONEY';
    }
    if (name.includes('nps') || name.includes('pran')) {
      return 'NPS';
    }
    if (name.includes('passbook') || name.includes('epf') || name.includes('provident')) {
      return 'EPF';
    }
    if (name.includes('ppf')) {
      return 'PPF';
    }
    if (name.includes('saf') || name.includes('superannuation')) {
      return 'SAF';
    }
    if (name.includes('contract') || name.includes('cn_')) {
      return 'CONTRACT_NOTE';
    }
    if (name.includes('cas') || name.includes('cams') || name.includes('kfin')) {
      return 'CAS_MF';
    }
    return 'AUTO';
  };

  const handleFileDrop = (e) => {
    e.preventDefault();
    setIsDragging(false);
    setErrorMsg('');
    setSuccessData(null);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      const droppedFile = e.dataTransfer.files[0];
      setFile(droppedFile);
      const detected = autoInspectFileCategory(droppedFile);
      if (detected !== selectedCategory && selectedCategory === 'AUTO') {
        setSelectedCategory(detected);
      }
    }
  };

  const handleFileInputChange = (e) => {
    setErrorMsg('');
    setSuccessData(null);
    if (e.target.files && e.target.files.length > 0) {
      const selected = e.target.files[0];
      setFile(selected);
      const detected = autoInspectFileCategory(selected);
      if (detected !== selectedCategory && selectedCategory === 'AUTO') {
        setSelectedCategory(detected);
      }
    }
  };

  const formatFileSize = (bytes) => {
    if (!bytes && bytes !== 0) return '';
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  };

  const handleUploadSubmit = async (e) => {
    e.preventDefault();
    if (!file) {
      setErrorMsg('Please select or drop a statement or tradebook file first.');
      return;
    }

    setIsUploading(true);
    setErrorMsg('');
    setSuccessData(null);
    setUploadStatusMsg('Uploading file...');

    const formData = new FormData();
    formData.append('file', file);
    formData.append('category', selectedCategory);
    if (password.trim()) {
      formData.append('password', password.trim());
    }
    if (selectedCategory === 'CONTRACT_NOTE') {
      formData.append('owner', owner);
    }

    try {
      setUploadStatusMsg('Parsing statement & reconciling transactions...');
      const res = await authFetch('/api/upload-statement', {
        method: 'POST',
        body: formData,
      });

      const data = await res.json().catch(() => ({}));

      if (!res.ok) {
        const errorDetail = data.detail || data.message || `Upload failed (Status ${res.status})`;
        // Check if password prompt might be needed
        if (errorDetail.toLowerCase().includes('password') || errorDetail.toLowerCase().includes('decrypt')) {
          throw new Error('This PDF is password-protected. Please enter the PDF password below and retry.');
        }
        throw new Error(errorDetail);
      }

      setUploadStatusMsg('Portfolio synchronized successfully!');
      setSuccessData(data);

      if (onUploaded && data.portfolio) {
        onUploaded(data.portfolio);
      }
    } catch (err) {
      setErrorMsg(err.message || 'Error occurred while processing statement');
    } finally {
      setIsUploading(false);
      setUploadStatusMsg('');
    }
  };

  const isPdfFile =
    file?.name.toLowerCase().endsWith('.pdf') ||
    ['CAS_MF', 'NPS', 'EPF', 'PPF', 'SAF', 'CONTRACT_NOTE'].includes(selectedCategory);

  return (
    <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-3 sm:p-5 overflow-y-auto">
      <div className="bg-slate-900 border border-slate-700/80 rounded-2xl w-full max-w-2xl max-h-[92vh] flex flex-col shadow-2xl relative my-auto animate-in fade-in zoom-in-95 duration-150">
        {/* Header */}
        <div className="p-5 border-b border-slate-800 flex items-center justify-between shrink-0">
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-xl bg-gradient-to-tr from-cyan-600/20 to-indigo-600/30 border border-cyan-500/40 flex items-center justify-center text-cyan-400 shadow-sm">
              <UploadCloud className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-base font-bold text-white">Universal Statement & Tradebook Hub</h3>
                <span className="text-[10px] font-semibold bg-cyan-500/15 text-cyan-300 border border-cyan-500/30 px-2 py-0.5 rounded-full">
                  Multi-Broker
                </span>
              </div>
              <p className="text-xs text-slate-400">
                Directly ingest Zerodha tradebooks, eCAS, NPS, EPF, PPF & Contract Notes without chat dependency
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="text-slate-400 hover:text-white p-1.5 rounded-lg hover:bg-slate-800 transition cursor-pointer"
            title="Close"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Scrollable Body */}
        <div className="p-5 overflow-y-auto space-y-4 text-xs">
          {/* Category Selector Pills */}
          <div>
            <label className="block text-slate-300 font-semibold mb-1.5">
              Select Statement Category or Asset Source
            </label>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
              {STATEMENT_CATEGORIES.map((cat) => {
                const isSelected = selectedCategory === cat.id;
                return (
                  <button
                    key={cat.id}
                    type="button"
                    onClick={() => {
                      setSelectedCategory(cat.id);
                      setErrorMsg('');
                    }}
                    className={`flex items-start gap-2 p-2.5 rounded-xl border text-left transition cursor-pointer ${
                      isSelected
                        ? 'bg-indigo-600/20 border-cyan-500/70 text-white shadow-sm ring-1 ring-cyan-500/40'
                        : 'bg-slate-950/60 hover:bg-slate-800/80 border-slate-800 text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    <span className="text-lg leading-tight shrink-0">{cat.icon}</span>
                    <div className="min-w-0">
                      <div className="font-semibold text-[11px] truncate">{cat.shortName}</div>
                      <div className="text-[10px] text-slate-500 font-mono truncate">{cat.badge}</div>
                    </div>
                  </button>
                );
              })}
            </div>
            <p className="text-[11px] text-slate-400 mt-1.5 flex items-center gap-1.5">
              <span className="text-cyan-400 font-semibold">{currentCatObj.name}:</span>
              <span>{currentCatObj.desc}</span>
            </p>
          </div>

          {/* Drag & Drop File Zone */}
          <div>
            <input
              type="file"
              ref={fileInputRef}
              onChange={handleFileInputChange}
              accept={currentCatObj.accept}
              className="hidden"
            />
            <div
              onDragOver={handleDragOver}
              onDragLeave={handleDragLeave}
              onDrop={handleFileDrop}
              onClick={() => fileInputRef.current?.click()}
              className={`border-2 border-dashed rounded-2xl p-6 text-center cursor-pointer transition flex flex-col items-center justify-center gap-2.5 ${
                isDragging
                  ? 'border-cyan-400 bg-cyan-500/10 scale-[1.01]'
                  : file
                  ? 'border-emerald-500/60 bg-emerald-500/5'
                  : 'border-slate-700/80 hover:border-slate-500 bg-slate-950/40 hover:bg-slate-800/30'
              }`}
            >
              {file ? (
                <>
                  <div className="h-12 w-12 rounded-xl bg-emerald-500/15 border border-emerald-500/40 flex items-center justify-center text-emerald-400">
                    {file.name.endsWith('.csv') || file.name.endsWith('.tsv') ? (
                      <FileSpreadsheet className="w-6 h-6" />
                    ) : (
                      <FileText className="w-6 h-6" />
                    )}
                  </div>
                  <div>
                    <p className="font-bold text-slate-200 text-sm">{file.name}</p>
                    <p className="text-[11px] text-slate-400 font-mono mt-0.5">
                      {formatFileSize(file.size)} • Ready to ingest
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      setFile(null);
                      if (fileInputRef.current) fileInputRef.current.value = '';
                    }}
                    className="mt-1 text-[11px] text-rose-400 hover:text-rose-300 underline cursor-pointer"
                  >
                    Choose different file
                  </button>
                </>
              ) : (
                <>
                  <div className="h-12 w-12 rounded-xl bg-slate-800 border border-slate-700 flex items-center justify-center text-slate-400">
                    <UploadCloud className="w-6 h-6" />
                  </div>
                  <div>
                    <p className="font-semibold text-slate-200 text-sm">
                      Drag & drop your statement file here, or{' '}
                      <span className="text-cyan-400 underline">browse files</span>
                    </p>
                    <p className="text-[11px] text-slate-400 mt-1">
                      Supports {currentCatObj.accept.replace(/\./g, ' ').toUpperCase()} files
                    </p>
                  </div>
                </>
              )}
            </div>
          </div>

          {/* Conditional Options */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {/* Password Field (for PDFs) */}
            {isPdfFile && (
              <div className="space-y-1">
                <label className="text-slate-300 font-semibold flex items-center justify-between">
                  <span className="flex items-center gap-1.5">
                    <Lock className="w-3.5 h-3.5 text-cyan-400" /> PDF Password (Optional)
                  </span>
                  <span className="text-[10px] text-slate-400">e.g. PAN or DOB</span>
                </label>
                <div className="relative">
                  <input
                    type={showPassword ? 'text' : 'password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Auto-tries saved passwords first"
                    className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 pr-9 text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-400 font-mono text-xs"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="absolute right-2.5 top-2.5 text-slate-400 hover:text-slate-200"
                  >
                    {showPassword ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>
            )}

            {/* Account Owner Field (for Contract Notes or family) */}
            {selectedCategory === 'CONTRACT_NOTE' && (
              <div className="space-y-1">
                <label className="text-slate-300 font-semibold flex items-center gap-1.5">
                  <User className="w-3.5 h-3.5 text-cyan-400" /> Account Owner
                </label>
                <select
                  value={owner}
                  onChange={(e) => setOwner(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-slate-200 focus:outline-none focus:border-cyan-400 font-sans text-xs cursor-pointer"
                >
                  {memberOptions.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.label}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>

          {/* Success Banner */}
          {successData && (
            <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/30 space-y-2 text-emerald-300 animate-in fade-in">
              <div className="flex items-center gap-2 font-bold text-sm text-emerald-200">
                <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
                <span>Upload & Reconciliation Successful!</span>
              </div>
              <p className="text-xs text-emerald-300">{successData.message}</p>
              {successData.stats && (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-1 font-mono text-[11px]">
                  <div className="bg-slate-950/80 px-2.5 py-1.5 rounded-lg border border-emerald-500/20">
                    <span className="text-[10px] text-slate-400 block">Total Trades</span>
                    <span className="font-bold text-slate-200">{successData.stats.total_trades || 0}</span>
                  </div>
                  <div className="bg-slate-950/80 px-2.5 py-1.5 rounded-lg border border-emerald-500/20">
                    <span className="text-[10px] text-slate-400 block">Symbols</span>
                    <span className="font-bold text-slate-200">{successData.stats.symbols_count || 0}</span>
                  </div>
                  <div className="bg-slate-950/80 px-2.5 py-1.5 rounded-lg border border-emerald-500/20">
                    <span className="text-[10px] text-slate-400 block">Years Covered</span>
                    <span className="font-bold text-slate-200">{successData.stats.years?.join(', ') || 'N/A'}</span>
                  </div>
                  <div className="bg-slate-950/80 px-2.5 py-1.5 rounded-lg border border-emerald-500/20">
                    <span className="text-[10px] text-slate-400 block">Status</span>
                    <span className="font-bold text-emerald-400">Reconciled</span>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Error Banner */}
          {errorMsg && (
            <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 flex items-start gap-2.5 text-rose-300">
              <AlertCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
              <div className="space-y-1">
                <p className="font-semibold text-rose-200 text-xs">Processing Error</p>
                <p className="text-[11px] leading-relaxed">{errorMsg}</p>
              </div>
            </div>
          )}

          {/* Quick Guide Accordion */}
          <div className="border border-slate-800 rounded-xl overflow-hidden bg-slate-950/40">
            <button
              type="button"
              onClick={() => setShowGuide(!showGuide)}
              className="w-full px-3.5 py-2.5 flex items-center justify-between text-slate-400 hover:text-slate-200 transition text-left cursor-pointer"
            >
              <span className="flex items-center gap-1.5 font-semibold text-[11px]">
                <HelpCircle className="w-3.5 h-3.5 text-indigo-400" />
                Where do I export these files? (Zerodha, CAS, NPS, EPF)
              </span>
              {showGuide ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            </button>

            {showGuide && (
              <div className="p-3.5 border-t border-slate-800 text-[11px] text-slate-400 space-y-2 bg-slate-950/70">
                <div>
                  <span className="font-bold text-slate-300">📊 Zerodha Tradebook CSV:</span>
                  <p className="mt-0.5">
                    Log in to <span className="text-cyan-400 font-mono">console.zerodha.com</span> → Reports → Tradebook →
                    Select Date Range (or specific FY) → Click <span className="font-semibold text-slate-200">'Download CSV'</span>.
                    You can upload multiple years or all-time CSV directly here!
                  </p>
                </div>
                <div>
                  <span className="font-bold text-slate-300">📑 Mutual Funds eCAS:</span>
                  <p className="mt-0.5">
                    Visit <span className="text-cyan-400 font-mono">camsonline.com</span> or{' '}
                    <span className="text-cyan-400 font-mono">kfintech.com</span> → Consolidated Account Statement (CAS - Detailed) →
                    Request email with detailed transactions. Upload the received PDF here.
                  </p>
                </div>
                <div>
                  <span className="font-bold text-slate-300">🏛️ NPS Statement:</span>
                  <p className="mt-0.5">
                    Log in to Protean CRA (<span className="text-cyan-400 font-mono">npscra.nsdl.co.in</span>) or KFintech NPS →
                    Transaction Statement → Select Tier I & II → Download PDF.
                  </p>
                </div>
                <div>
                  <span className="font-bold text-slate-300">💼 EPF / PPF / SAF:</span>
                  <p className="mt-0.5">
                    EPFO Passbook (<span className="text-cyan-400 font-mono">passbook.epfindia.gov.in</span>) or your SBI NetBanking
                    statement PDF.
                  </p>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Modal Footer */}
        <div className="p-4 border-t border-slate-800 flex items-center justify-between shrink-0 bg-slate-950/60 rounded-b-2xl">
          <div className="flex items-center gap-2 text-slate-400 text-[11px]">
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
            <span>Files processed securely on local environment</span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              disabled={isUploading}
              className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-semibold transition cursor-pointer"
            >
              Close
            </button>
            <button
              type="button"
              onClick={handleUploadSubmit}
              disabled={isUploading || !file}
              className="flex items-center gap-2 px-5 py-2 rounded-xl bg-gradient-to-r from-cyan-600 to-indigo-600 hover:from-cyan-500 hover:to-indigo-500 text-white text-xs font-bold shadow-md shadow-cyan-600/20 transition disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
            >
              {isUploading ? (
                <>
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                  <span>{uploadStatusMsg || 'Processing...'}</span>
                </>
              ) : (
                <>
                  <UploadCloud className="w-4 h-4" />
                  <span>Upload & Ingest</span>
                </>
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
