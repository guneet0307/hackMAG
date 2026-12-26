import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  FileText, ImageIcon, Link2, Type, Eye, Radar, AlertTriangle, CheckCircle2, ArrowRight,
} from 'lucide-react';
import PageHeader from '@/components/navigation/PageHeader';
import FileDropzone from '@/components/upload/FileDropzone';
import URLInput from '@/components/upload/URLInput';
import TextInput from '@/components/upload/TextInput';
import ErrorState from '@/components/common/ErrorState';
import { useInvestigation } from '@/context/InvestigationState';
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
const MAX_CHAT_FILE_SIZE = 10 * 1024 * 1024;
const SCREENSHOT_ACCEPT = '.jpg,.jpeg,.png,image/jpeg,image/png';
const MAX_SCREENSHOT_FILE_SIZE = 10 * 1024 * 1024;

function validateChat(f: File): string | null {
  const ok = /\.(txt|json|html|htm)$/i.test(f.name);
  if (!ok) return 'Unsupported file type. Upload a WhatsApp .txt or Telegram .json, .html, or .htm export.';
  if (f.size > MAX_CHAT_FILE_SIZE) return 'File is too large. Maximum size is 10 MB.';
  return null;
}

function validateScreenshot(f: File): string | null {
  if (!/\.(jpg|jpeg|png)$/i.test(f.name)) return 'Unsupported file type. Upload a JPG, JPEG, or PNG screenshot.';
  if (!['image/jpeg', 'image/png'].includes(f.type) && f.type !== '') return 'Unsupported image content type.';
  if (f.size > MAX_SCREENSHOT_FILE_SIZE) return 'File is too large. Maximum size is 10 MB.';
  return null;
}

export default function Investigation() {
  const navigate = useNavigate();
  const { investigation, setInvestigation, setLoading, loading, pushToast } = useInvestigation();

  const [tab, setTab] = useState<TabId>('chat');
  const [chatFile, setChatFile] = useState<File | null>(null);
  const [screenshotFile, setScreenshotFile] = useState<File | null>(null);
  const [url, setUrl] = useState('');
  const [text, setText] = useState('');
  const [error, setError] = useState<string | null>(null);

  const runAnalysis = async (fn: () => Promise<InvestigationResult>) => {
    setLoading(true);
    setError(null);
    try {
      const result = await fn();
      setInvestigation(result);
      pushToast(
        'success',
        isBackendConfigured()
          ? 'Analysis complete. Investigation data loaded.'
          : 'Analysis complete in demonstration mode (synthetic data).',
      );
      setTimeout(() => navigate('/dashboard'), 700);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Analysis failed unexpectedly.');
      pushToast('error', 'Analysis failed. See the error message and try again.');
    } finally {
      setLoading(false);
    }
  };

  const handleChat = () => {
    if (!chatFile) return;
    void runAnalysis(() => analyzeChat(chatFile));
  };

  const handleScreenshot = () => {
    if (!screenshotFile) return;
    void runAnalysis(() => analyzeScreenshot(screenshotFile));
  };

  const handleUrl = () => {
    if (!url.trim()) return;
    void runAnalysis(() => analyzeUrl(url.trim()));
  };

  const handleText = () => {
    if (!text.trim()) return;
    void runAnalysis(() => analyzeText(text.trim()));
  };

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title="New Investigation"
        subtitle="Analyze a chat export, screenshot, public URL, or pasted promotion text."
        breadcrumbs={[{ label: 'Home', to: '/' }, { label: 'Investigation' }]}
        actions={<span className={getProvenanceBadgeClass(investigation)}>{getProvenanceLabel(investigation)}</span>}
      />

      {!isBackendConfigured() && (
        <div className="mb-6 flex items-start gap-2.5 rounded-xl border border-warning-400/30 bg-warning-400/10 p-4 text-sm text-warning-400" role="note">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>
            The analysis backend is not connected. Chat uploads may use clearly labelled synthetic demonstration data;
            screenshot, standalone URL, and pasted-text analysis require a configured backend.
          </span>
        </div>
      )}

      {/* Input type selection */}
      <div className="mb-6 flex flex-wrap gap-2" role="tablist" aria-label="Input type">
        {TABS.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            role="tab"
            aria-selected={tab === id}
            onClick={() => setTab(id)}
            className={`chip ${tab === id ? 'chip-active' : ''} px-4 py-2 text-sm`}
          >
            <Icon className="h-4 w-4" /> {label}
          </button>
        ))}
      </div>

      {error && <div className="mb-6"><ErrorState title="Analysis could not start" message={error} onRetry={() => setError(null)} /></div>}

      {loading && (
        <div className="card card-pad mb-6" role="status" aria-live="polite">
          <p className="flex items-center gap-2 text-sm text-slate-300">
            <Radar className="h-4 w-4 animate-pulse text-primary-400" /> Processing investigation…
          </p>
          <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-navy-700" aria-hidden="true">
            <div className="h-full w-1/3 animate-pulse rounded-full bg-gradient-to-r from-primary-500 to-accent-500" />
          </div>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Card 1: Chat export */}
        <section className={`card card-pad ${tab === 'chat' ? 'ring-1 ring-primary-500/40' : ''}`} aria-labelledby="chat-card-title">
          <div className="mb-4 flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary-600/20 text-primary-300"><FileText className="h-5 w-5" /></span>
            <div>
              <h2 id="chat-card-title" className="text-base font-semibold">Chat Export</h2>
              <p className="text-xs text-slate-500">WhatsApp .txt · Telegram .json, .html, or .htm</p>
            </div>
          </div>
          <FileDropzone
            accept={CHAT_ACCEPT}
            label="Drag & drop your chat export here"
            hint="or click to browse — supported export formats up to 10 MB"
            file={chatFile}
            onFile={setChatFile}
            validate={validateChat}
            uploading={loading && tab === 'chat'}
          />
          {chatFile && (
            <div className="mt-3 rounded-xl border border-navy-700 bg-navy-850/70 p-3">
              <p className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                <Eye className="h-3.5 w-3.5" /> File preview
              </p>
              <pre className="max-h-32 overflow-auto whitespace-pre-wrap font-mono text-xs text-slate-300">
                {chatFile.name} · ready to upload for analysis.
              </pre>
            </div>
          )}
          <button onClick={handleChat} disabled={!chatFile || loading} className="btn-primary mt-4 w-full">
            <Radar className="h-4 w-4" /> Analyse Chat Export
          </button>
        </section>

        {/* Card 2: Screenshot */}
        <section className={`card card-pad ${tab === 'screenshot' ? 'ring-1 ring-primary-500/40' : ''}`} aria-labelledby="screenshot-card-title">
          <div className="mb-4 flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary-600/20 text-primary-300"><ImageIcon className="h-5 w-5" /></span>
            <div>
              <h2 id="screenshot-card-title" className="text-base font-semibold">Screenshot Analysis</h2>
              <p className="text-xs text-slate-500">JPG, JPEG, or PNG · up to 10 MB</p>
            </div>
          </div>
          <FileDropzone
            accept={SCREENSHOT_ACCEPT}
            label="Drop a screenshot here"
            hint="or click to browse — JPG, JPEG, or PNG up to 10 MB"
            file={screenshotFile}
            onFile={setScreenshotFile}
            validate={validateScreenshot}
            preview
            uploading={loading && tab === 'screenshot'}
          />
          <button onClick={handleScreenshot} disabled={!screenshotFile || loading} className="btn-primary mt-4 w-full">
            <Radar className="h-4 w-4" /> Analyse Screenshot
          </button>
        </section>

        {/* Card 3: URL */}
        <section className={`card card-pad ${tab === 'url' ? 'ring-1 ring-primary-500/40' : ''}`} aria-labelledby="url-card-title">
          <div className="mb-4 flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary-600/20 text-primary-300"><Link2 className="h-5 w-5" /></span>
            <div>
              <h2 id="url-card-title" className="text-base font-semibold">URL Investigation</h2>
              <p className="text-xs text-slate-500">Public HTTP or HTTPS webpage</p>
            </div>
          </div>
          <URLInput value={url} onChange={setUrl} onAnalyse={handleUrl} busy={loading && tab === 'url'} />
        </section>

        {/* Card 4: Text */}
        <section className={`card card-pad ${tab === 'text' ? 'ring-1 ring-primary-500/40' : ''}`} aria-labelledby="text-card-title">
          <div className="mb-4 flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary-600/20 text-primary-300"><Type className="h-5 w-5" /></span>
            <div>
              <h2 id="text-card-title" className="text-base font-semibold">Text Investigation</h2>
              <p className="text-xs text-slate-500">Pasted message or promotion · up to 1 MB</p>
            </div>
          </div>
          <TextInput value={text} onChange={setText} onAnalyse={handleText} busy={loading && tab === 'text'} maxChars={1_000_000} />
        </section>
      </div>

      <div className="card mt-6 flex flex-col items-start justify-between gap-4 p-5 sm:flex-row sm:items-center">
        <div className="flex items-start gap-3">
          <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-success-400" />
          <div>
            <h3 className="text-sm font-semibold text-white">Supported analysis input</h3>
            <p className="mt-1 text-xs leading-relaxed text-slate-400">
              Successful analysis responses are stored in shared investigation state. In demo mode, chat uploads use
              labelled synthetic data; image, URL, and text inputs require the FastAPI backend.
            </p>
          </div>
        </div>
        <button onClick={() => navigate('/dashboard')} className="btn-ghost shrink-0" disabled={loading}>
          Go to Dashboard <ArrowRight className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}
