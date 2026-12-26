import { createContext, useContext } from 'react';
import type { InvestigationResult } from '@/types/investigation';

export interface Toast {
  id: number;
  kind: 'success' | 'error' | 'info';
  message: string;
}

export interface InvestigationContextValue {
  investigation: InvestigationResult | null;
  loading: boolean;
  toasts: Toast[];
  setInvestigation: (result: InvestigationResult | null) => void;
  setLoading: (v: boolean) => void;
  pushToast: (kind: Toast['kind'], message: string) => void;
  dismissToast: (id: number) => void;
}

export const InvestigationContext = createContext<InvestigationContextValue | null>(null);

export function useInvestigation() {
  const ctx = useContext(InvestigationContext);
  if (!ctx) throw new Error('useInvestigation must be used within InvestigationProvider');
  return ctx;
}
