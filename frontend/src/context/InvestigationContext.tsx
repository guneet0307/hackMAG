import { useCallback, useMemo, useState, type ReactNode } from 'react';
import { isBackendAnalysisResponse, type BackendAnalysisResponse, type InvestigationResult } from '@/types/investigation';
import { InvestigationContext, type Toast } from './InvestigationState';

let toastSeq = 1;
const PERSISTED_INVESTIGATION_KEY = 'ig-forensics.previous-investigation';

function persistInvestigation(result: InvestigationResult | null) {
  if (typeof window === 'undefined') return;
  if (!result) {
    window.sessionStorage.removeItem(PERSISTED_INVESTIGATION_KEY);
    return;
  }
  if (isBackendAnalysisResponse(result)) {
    const backend = result as BackendAnalysisResponse;
    const restored: BackendAnalysisResponse = {
      ...backend,
      source: 'api',
      restored: true,
      filename: backend.platform && backend.format ? 'previous-investigation' : backend.filename,
      platform: backend.platform ?? 'Previous backend analysis',
      format: backend.format ?? 'previous',
      parse_summary: {},
      explanation: `Previous backend assessment: ${backend.risk_level ?? 'unknown'} risk, ${backend.overall_score ?? 0} / ${backend.max_possible_score ?? 100}.`,
      categories: {},
      missing_categories: backend.missing_categories ?? [],
      top_suspicious_senders: [],
      weights_used: {},
      thresholds_used: backend.thresholds_used ?? {},
      semantic_analysis: {},
      ml_analysis: {},
      messages: [],
      claims: [],
      bursts: [],
      urls: [],
      evidence: [],
      message_grades: [],
    };
    window.sessionStorage.setItem(PERSISTED_INVESTIGATION_KEY, JSON.stringify(restored));
  } else if (result.source !== 'synthetic-demo') {
    window.sessionStorage.removeItem(PERSISTED_INVESTIGATION_KEY);
  }
}

function restoreInvestigation(): InvestigationResult | null {
  if (typeof window === 'undefined') return null;
  const stored = window.sessionStorage.getItem(PERSISTED_INVESTIGATION_KEY);
  if (!stored) return null;
  try {
    const result = JSON.parse(stored) as BackendAnalysisResponse;
    if (typeof result.overall_score !== 'number' || typeof result.total_messages !== 'number') return null;
    return { ...result, source: 'api', restored: true };
  } catch {
    window.sessionStorage.removeItem(PERSISTED_INVESTIGATION_KEY);
    return null;
  }
}

export function InvestigationProvider({ children }: { children: ReactNode }) {
  const [investigation, setInvestigationState] = useState<InvestigationResult | null>(restoreInvestigation);
  const [loading, setLoading] = useState(false);
  const [toasts, setToasts] = useState<Toast[]>([]);

  const setInvestigation = useCallback((result: InvestigationResult | null) => {
    setInvestigationState(result);
    persistInvestigation(result);
  }, []);

  const pushToast = useCallback((kind: Toast['kind'], message: string) => {
    const id = toastSeq++;
    setToasts((t) => [...t, { id, kind, message }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4500);
  }, []);

  const dismissToast = useCallback((id: number) => {
    setToasts((t) => t.filter((x) => x.id !== id));
  }, []);

  const value = useMemo(
    () => ({
      investigation,
      loading,
      toasts,
      setInvestigation,
      setLoading,
      pushToast,
      dismissToast,
    }),
    [investigation, loading, toasts, setInvestigation, pushToast, dismissToast],
  );

  return <InvestigationContext.Provider value={value}>{children}</InvestigationContext.Provider>;
}
