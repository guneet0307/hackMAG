import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react';
import type { InvestigationResult } from '@/types/investigation';

export interface Toast {
  id: number;
  kind: 'success' | 'error' | 'info';
  message: string;
}

interface InvestigationContextValue {
  investigation: InvestigationResult | null;
  investigations: InvestigationResult[];
  loading: boolean;
  toasts: Toast[];
  setInvestigation: (result: InvestigationResult | null) => void;
  setLoading: (v: boolean) => void;
  pushToast: (kind: Toast['kind'], message: string) => void;
  dismissToast: (id: number) => void;
}

const InvestigationContext = createContext<InvestigationContextValue | null>(null);

let toastSeq = 1;

export function InvestigationProvider({ children }: { children: ReactNode }) {
  const [investigation, setInvestigationState] = useState<InvestigationResult | null>(() => {
    try {
      const saved = sessionStorage.getItem('crowdxray.selected-investigation');
      return saved ? JSON.parse(saved) as InvestigationResult : null;
    } catch {
      return null;
    }
  });
  const [investigations, setInvestigations] = useState<InvestigationResult[]>(() => {
    try {
      const saved = sessionStorage.getItem('crowdxray.investigations');
      return saved ? JSON.parse(saved) as InvestigationResult[] : [];
    } catch {
      return [];
    }
  });
  const [loading, setLoading] = useState(false);
  const [toasts, setToasts] = useState<Toast[]>([]);

  const setInvestigation = useCallback((result: InvestigationResult | null) => {
    setInvestigationState(result);
    try {
      if (result) sessionStorage.setItem('crowdxray.selected-investigation', JSON.stringify(result));
      else sessionStorage.removeItem('crowdxray.selected-investigation');
    } catch {
      // Storage may be unavailable; in-memory state remains usable.
    }
    if (result) {
      setInvestigations((current) => {
        const serialized = JSON.stringify(result);
        const next = current.some((item) => JSON.stringify(item) === serialized)
          ? current
          : [result, ...current];
        try {
          sessionStorage.setItem('crowdxray.investigations', JSON.stringify(next));
        } catch {
          // Storage may be unavailable; in-memory state remains usable.
        }
        return next;
      });
    }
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
      investigations,
      loading,
      toasts,
      setInvestigation,
      setLoading,
      pushToast,
      dismissToast,
    }),
    [investigation, investigations, loading, toasts, pushToast, dismissToast, setInvestigation],
  );

  return <InvestigationContext.Provider value={value}>{children}</InvestigationContext.Provider>;
}

export function useInvestigation() {
  const ctx = useContext(InvestigationContext);
  if (!ctx) throw new Error('useInvestigation must be used within InvestigationProvider');
  return ctx;
}
