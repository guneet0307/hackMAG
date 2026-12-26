import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react';
import type { InvestigationResult } from '@/types/investigation';

export interface Toast {
  id: number;
  kind: 'success' | 'error' | 'info';
  message: string;
}

interface InvestigationContextValue {
  investigation: InvestigationResult | null;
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
  const [investigation, setInvestigation] = useState<InvestigationResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [toasts, setToasts] = useState<Toast[]>([]);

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
    [investigation, loading, toasts, pushToast, dismissToast],
  );

  return <InvestigationContext.Provider value={value}>{children}</InvestigationContext.Provider>;
}

export function useInvestigation() {
  const ctx = useContext(InvestigationContext);
  if (!ctx) throw new Error('useInvestigation must be used within InvestigationProvider');
  return ctx;
}
