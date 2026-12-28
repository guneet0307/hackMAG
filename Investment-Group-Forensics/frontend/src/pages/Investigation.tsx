import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { FileText, ImageIcon, Link2, Type, Radar, AlertTriangle, CheckCircle2, ArrowRight } from 'lucide-react';
import PageHeader from '@/components/navigation/PageHeader';
import FileDropzone from '@/components/upload/FileDropzone';
import ErrorState from '@/components/common/ErrorState';
import { useInvestigation } from '@/context/InvestigationContext';
import { analyzeChat, analyzeScreenshot, analyzeText, analyzeUrl } from '@/services/investigationService';
import type { InvestigationResult } from '@/types/investigation';
import { isBackendConfigured } from '@/services/api';
import { getProvenanceBadgeClass, getProvenanceLabel } from '@/utils/provenance';

type TabId = 'chat' | 'screenshot' | 'url' | 'text';

const TABS: { id: TabId; label: string; icon: typeof FileText }[] = [
  { id: 'chat', label: 'Chat Export', icon: FileText },
  { id: 'screenshot', label: 'Screenshot', icon: ImageIcon },
  { id: 'url', label: 'URL', icon: Link2 },
  { id: 'text', label: 'Text', icon: Type },
];

const CHAT_ACCEPT = '.txt,.json,.html,.htm';
const IMAGE_ACCEPT = '.jpg,.jpeg,.png';
const MAX_FILE_SIZE = 10 * 1024 * 1024;

function validateChat(file: File): string | null {
  if (!/\.(txt|json|html|htm)$/i.test(file.name)) return 'Upload WhatsApp .txt or Telegram .json, .html, or .htm.';
  if (file.size > MAX_FILE_SIZE) return 'File is too large. Maximum size is 10 MB.';
  return null;
}

function validateImage(file: File): string | null {
  if (!/\.(jpg|jpeg|png)$/i.test(file.name)) return 'Upload a JPG, JPEG, or PNG screenshot.';
  if (file.size > MAX_FILE_SIZE) return 'File is too large. Maximum size is 10 MB.';
  return null;
}

export default function Investigation() {
  const navigate = useNavigate();
  const { investigation, setInvestigation, setLoading, loading, pushToast } = useInvestigation();
  const [tab, setTab] = useState<TabId>('chat');
  const [chatFile, setChatFile] = useState<File | null>(null);
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [text, setText] = useState('');
  const [url, setUrl] = useState('');
  const [error, setError] = useState<string | null>(null);

  const runAnalysis = async (fn: () => Promise<InvestigationResult>) => {
    setLoading(true);
    setError(null);
    try {
      const result = await fn();
      setInvestigation(result);
      pushToast('success', 'Real backend analysis data loaded.');
      setTimeout(() => navigate('/dashboard'), 700);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Analysis failed unexpectedly.';
      setError(message);
      pushToast('error', message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title="New Investigation"
        subtitle="Supported workflows use the local CrowdXray backend. Unsupported OCR or URL responses are reported explicitly."
        breadcrumbs={[{ label: 'Home', to: '/' }, { label: 'Investigation' }]}
        actions={<span className={getProvenanceBadgeClass(investigation)}>{getProvenanceLabel(investigation)}</span>}
      />

      {!isBackendConfigured() && (
        <div className="mb-6 flex items-start gap-2.5 rounded-xl border border-warning-400/30 bg-warning-400/10 p-4 text-sm text-warning-400" role="note">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>The analysis backend is not configured. Real investigations cannot run; no mock result will be substituted.</span>
        </div>
      )}

      <div className="mb-6 flex flex-wrap gap-2" role="tablist" aria-label="Input type">
        {TABS.map(({ id, label, icon: Icon }) => (
          <button key={id} role="tab" aria-selected={tab === id} onClick={() => setTab(id)} className={`chip ${tab === id ? 'chip-active' : ''} px-4 py-2 text-sm`}>
            <Icon className="h-4 w-4" /> {label}
          </button>
        ))}
      </div>

      {error && <div className="mb-6"><ErrorState title="Analysis could not start" message={error} onRetry={() => setError(null)} /></div>}

      {loading && (
        <div className="card card-pad mb-6" role="status">
          <p className="flex items-center gap-2 text-sm text-slate-300">
            <Radar className="h-4 w-4 animate-pulse text-primary-400" /> Processing backend analysis…
          </p>
        </div>
      )}

      {tab === 'chat' && (
        <section className="card card-pad">
          <h2 className="text-base font-semibold">Chat Export</h2>
          <p className="mt-1 text-xs text-slate-500">WhatsApp .txt · Telegram .json, .html, or .htm</p>
          <div className="mt-4">
            <FileDropzone accept={CHAT_ACCEPT} label="Drag & drop a chat export here" hint="Supported exports up to 10 MB" file={chatFile} onFile={setChatFile} validate={validateChat} uploading={loading} />
          </div>
          <button onClick={() => void runAnalysis(() => analyzeChat(chatFile!))} disabled={!chatFile || loading} className="btn-primary mt-4 w-full">
            <Radar className="h-4 w-4" /> Analyse Chat Export
          </button>
        </section>
      )}

      {tab === 'text' && (
        <section className="card card-pad">
          <h2 className="text-base font-semibold">Pasted Chat Text</h2>
          <textarea className="mt-4 min-h-48 w-full rounded-xl border border-navy-700 bg-navy-850 p-3 text-sm" value={text} onChange={(event) => setText(event.target.value)} placeholder="Paste chat messages or investment promotion text…" />
          <button onClick={() => void runAnalysis(() => analyzeText(text))} disabled={!text.trim() || loading} className="btn-primary mt-4 w-full">Analyse Pasted Text</button>
        </section>
      )}

      {tab === 'screenshot' && (
        <section className="card card-pad">
          <h2 className="text-base font-semibold">Screenshot OCR</h2>
          <p className="mt-1 text-xs text-slate-500">JPG/JPEG/PNG, processed by the backend when Tesseract OCR is available.</p>
          <div className="mt-4">
            <FileDropzone accept={IMAGE_ACCEPT} label="Upload a screenshot" hint="JPG, JPEG or PNG up to 10 MB" file={imageFile} onFile={setImageFile} validate={validateImage} uploading={loading} />
          </div>
          <button onClick={() => void runAnalysis(() => analyzeScreenshot(imageFile!))} disabled={!imageFile || loading} className="btn-primary mt-4 w-full">Analyse Screenshot</button>
        </section>
      )}

      {tab === 'url' && (
        <section className="card card-pad">
          <h2 className="text-base font-semibold">Public URL Investigation</h2>
          <p className="mt-1 text-xs text-slate-500">Uses the backend’s safe public HTTP(S) webpage workflow; private/internal destinations are rejected.</p>
          <input className="mt-4 w-full rounded-xl border border-navy-700 bg-navy-850 p-3 text-sm" value={url} onChange={(event) => setUrl(event.target.value)} placeholder="https://example.com" />
          <button onClick={() => void runAnalysis(() => analyzeUrl(url))} disabled={!url.trim() || loading} className="btn-primary mt-4 w-full">Analyse Public URL</button>
        </section>
      )}

      <div className="card mt-6 flex flex-col items-start justify-between gap-4 p-5 sm:flex-row sm:items-center">
        <div className="flex items-start gap-3">
          <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-success-400" />
          <div><h3 className="text-sm font-semibold text-white">Backend-supported analysis inputs</h3><p className="mt-1 text-xs text-slate-400">Real responses are stored as the selected investigation; failures do not fall back to mock data.</p></div>
        </div>
        <button onClick={() => navigate('/dashboard')} className="btn-ghost shrink-0" disabled={loading}>Go to Dashboard <ArrowRight className="h-4 w-4" /></button>
      </div>
    </div>
  );
}
