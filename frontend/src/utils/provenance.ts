import { isBackendAnalysisResponse, type InvestigationResult } from '@/types/investigation';

export type ProvenanceLabel =
  | 'Synthetic demonstration data'
  | 'Backend analysis result'
  | 'Previous backend investigation'
  | 'No investigation selected';

export function getProvenanceLabel(result: InvestigationResult | null): ProvenanceLabel {
  if (!result) return 'No investigation selected';
  if (isBackendAnalysisResponse(result) && result.restored) return 'Previous backend investigation';
  if (isBackendAnalysisResponse(result) || result.source === 'api') return 'Backend analysis result';
  return 'Synthetic demonstration data';
}

export function getProvenanceBadgeClass(result: InvestigationResult | null): string {
  if (!result) return 'provenance-badge provenance-none';
  if (isBackendAnalysisResponse(result) || result.source === 'api') return 'provenance-badge provenance-backend';
  return 'provenance-badge provenance-demo';
}
