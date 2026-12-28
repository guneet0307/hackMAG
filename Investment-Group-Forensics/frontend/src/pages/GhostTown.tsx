import { useCallback, useMemo, useState } from 'react';
import { EyeOff, RotateCcw } from 'lucide-react';
import PageHeader from '@/components/navigation/PageHeader';
import { formatTime } from '@/utils/format';
import EmptyState from '@/components/common/EmptyState';
import { useInvestigation } from '@/context/InvestigationContext';
import { isBackendAnalysisResponse, type ChatMessage, type SimilarityGroup } from '@/types/investigation';
import { getProvenanceBadgeClass, getProvenanceLabel } from '@/utils/provenance';

type ReplayFilter = 'all' | 'clusters' | 'claims' | 'normal';

const FILTERS: { id: ReplayFilter; label: string }[] = [
  { id: 'all', label: 'All messages' },
  { id: 'clusters', label: 'Promotional clusters' },
  { id: 'claims', label: 'Investment claims' },
  { id: 'normal', label: 'Normal discussion' },
];

const EMPTY_MESSAGES: ChatMessage[] = [];
const EMPTY_GROUPS: SimilarityGroup[] = [];

const CLUSTER_COLORS: Record<string, string> = {
  P1: 'bg-danger-500/15 border-danger-500/40',
  P2: 'bg-warning-400/10 border-warning-400/40',
  P3: 'bg-primary-600/10 border-primary-500/40',
  P4: 'bg-accent-500/10 border-accent-500/40',
};

function ConversationMessage({ msg, hidden, clusterId }: { msg: ChatMessage; hidden: boolean; clusterId: string | null }) {
  const isPromo = msg.category === 'promotional';
  const claimish = msg.flags.includes('recurring claim');
  const clusterStyle = clusterId ? CLUSTER_COLORS[clusterId] : undefined;

  return (
    <div
      className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-sm transition-all duration-300 ${
        hidden ? 'opacity-25 saturate-0' : ''
      } ${clusterStyle ? `${clusterStyle} border` : claimish ? 'bg-navy-800 border border-warning-400/30' : 'bg-navy-800 border border-navy-700/70'}`}
    >
      {isPromo && !hidden && (
        <span className="mb-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-warning-400">
          <EyeOff className="h-3 w-3" /> Promotional {clusterId ? `· cluster ${clusterId}` : ''}
        </span>
      )}
      <p className="text-[11px] font-semibold text-slate-300">{msg.sender}</p>
      <p className="mt-0.5 leading-relaxed text-slate-200">{msg.content}</p>
      <p className="mt-1 text-right font-mono text-[10px] text-slate-500">{formatTime(msg.timestamp)}</p>
    </div>
  );
}

export default function GhostTown() {
  const { investigation } = useInvestigation();
  const [filter, setFilter] = useState<ReplayFilter>('all');
  const [hiddenClusters, setHiddenClusters] = useState<Set<string>>(new Set());
  const [showHidden, setShowHidden] = useState(true);

  const analysisResult = investigation && !isBackendAnalysisResponse(investigation) ? investigation : null;
  const normalized = investigation && isBackendAnalysisResponse(investigation) ? investigation.normalized : undefined;
  const messages = analysisResult?.messages ?? normalized?.messages ?? EMPTY_MESSAGES;
  const groups = analysisResult?.similarityGroups ?? normalized?.similarityGroups ?? EMPTY_GROUPS;
  const validGroupIds = useMemo(() => new Set(groups.map((group) => group.id.trim()).filter(Boolean)), [groups]);
  const getClusterId = useCallback((message: ChatMessage) => {
    const id = typeof message.clusterId === 'string' ? message.clusterId.trim() : '';
    return id && validGroupIds.has(id) ? id : null;
  }, [validGroupIds]);
  const clusteredMessageIds = useMemo(() => {
    const ids = new Set<string>();
    messages.forEach((message) => {
      const clusterId = getClusterId(message);
      if (message.category === 'promotional' && clusterId) ids.add(clusterId);
    });
    return ids;
  }, [messages, getClusterId]);
  const hasClusters = clusteredMessageIds.size > 0;
  const hasClaims = messages.some((message) => message.category === 'claim' || message.flags.includes('recurring claim'));
  const hasNormalMessages = messages.some((message) => message.category === 'normal');

  const isHidden = useCallback(
    (message: ChatMessage) => {
      const clusterId = getClusterId(message);
      return !!clusterId && hiddenClusters.has(clusterId);
    },
    [getClusterId, hiddenClusters],
  );

  const visibleMessages = useMemo(() => {
    return messages.filter((message) => {
      if (!showHidden && isHidden(message)) return false;
      if (filter === 'all') return true;
      if (filter === 'clusters') return message.category === 'promotional' && !!getClusterId(message);
      if (filter === 'claims') return message.category === 'claim' || message.flags.includes('recurring claim');
      return message.category === 'normal';
    });
  }, [filter, getClusterId, isHidden, messages, showHidden]);

  const resetFilters = () => {
    setFilter('all');
    setHiddenClusters(new Set());
    setShowHidden(true);
  };

  const replayUnavailable = !investigation || (!analysisResult && !normalized) || !messages.length;

  return (
    <div className="mx-auto max-w-7xl">
      <PageHeader
        title="Ghost Town Replay"
        subtitle={replayUnavailable
          ? 'Conversation replay requires message-level data in the selected investigation.'
          : 'Replay the selected investigation conversation. Hiding promotional clusters only affects this visualisation — the underlying messages are never deleted or modified.'}
        breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Ghost Town Replay' }]}
        actions={
          <>
            <span className={getProvenanceBadgeClass(investigation)}>{getProvenanceLabel(investigation)}</span>
            {!replayUnavailable && <button onClick={resetFilters} className="btn-ghost">
              <RotateCcw className="h-4 w-4" /> Reset Filters
            </button>}
          </>
        }
      />

      {replayUnavailable ? (
        <EmptyState
          title={!investigation ? 'No investigation selected' : analysisResult && !analysisResult.messages?.length ? 'No messages in this investigation' : 'Conversation replay unavailable'}
          description={!investigation
            ? 'Select an investigation or run a chat-file analysis to view its conversation.'
            : analysisResult && !analysisResult.messages?.length
              ? 'The selected result has no message records to replay. Other pages may still show signal records that are available.'
              : 'The selected result does not contain message-level data. Synthetic sample messages are not shown as a fallback.'}
        />
      ) : (
      <div className="mx-auto flex max-w-4xl justify-center">
        {/* Conversation viewer */}
        <div className="card flex w-full max-w-3xl flex-col overflow-hidden">
          <div className="flex items-center gap-3 border-b border-navy-700/70 bg-navy-850 px-4 py-3">
            <span className="flex h-9 w-9 items-center justify-center rounded-full bg-primary-600/30 font-display text-sm font-semibold text-primary-200">IG</span>
            <div>
              <p className="text-sm font-semibold text-white">{analysisResult?.investigationId ?? (investigation && isBackendAnalysisResponse(investigation) ? investigation.filename : 'Investigation')}</p>
              <p className="text-xs text-slate-500">{messages.length} messages · {getProvenanceLabel(investigation)}</p>
            </div>
          </div>

          {/* Filters */}
          <div className="flex flex-wrap gap-2 border-b border-navy-700/70 px-4 py-3" role="group" aria-label="Conversation filters">
            {FILTERS.filter((f) => f.id === 'all'
              || (f.id === 'clusters' && hasClusters)
              || (f.id === 'claims' && hasClaims)
              || (f.id === 'normal' && hasNormalMessages)).map((f) => (
              <button key={f.id} onClick={() => setFilter(f.id)} className={`chip ${filter === f.id ? 'chip-active' : ''}`} aria-pressed={filter === f.id}>
                {f.label}
              </button>
            ))}
            {hasClusters && <label className="chip cursor-pointer select-none">
              <input
                type="checkbox"
                checked={showHidden}
                onChange={(e) => setShowHidden(e.target.checked)}
                className="h-3.5 w-3.5 accent-primary-500"
              />
              Show hidden as ghosts
            </label>}
          </div>

          <div className="max-h-[560px] flex-1 space-y-3 overflow-y-auto bg-navy-950 p-4" style={{ backgroundImage: 'radial-gradient(rgba(36,55,95,.25) 1px, transparent 1px)', backgroundSize: '22px 22px' }}>
            {visibleMessages.length === 0 && (
              <p className="flex h-40 items-center justify-center text-sm text-slate-500">No messages match the current filter.</p>
            )}
            {visibleMessages.map((message) => (
              <div key={message.id} className="flex justify-center">
                <ConversationMessage msg={message} hidden={isHidden(message)} clusterId={getClusterId(message)} />
              </div>
            ))}
          </div>
        </div>
      </div>
      )}
    </div>
  );
}
