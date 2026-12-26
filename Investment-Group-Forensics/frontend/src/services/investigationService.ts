/**
 * Investigation service \u2014 the single integration surface for the FastAPI backend.
 *
 * Chat exports use the confirmed POST /analyze multipart endpoint. When the
 * backend is not configured, only this flow returns labelled demo data.
 */
import api, { ApiError, isBackendConfigured, normalizeError } from './api';
import type { AnalysisResult, BackendAnalysisResponse, InvestigationResult } from '@/types/investigation';
import {
  activityBursts as mockBursts,
  chatMessages as mockMessages,
  evidenceRecords as mockEvidence,
  investmentClaims as mockClaims,
  sharedUrls as mockUrls,
  similarityGroups as mockGroups,
} from '@/data/mockData';

function syntheticResult(source: AnalysisResult['source'] = 'synthetic-demo'): AnalysisResult {
  return {
    investigationId: 'INV-2026-0017',
    source,
    messages: mockMessages,
    similarityGroups: mockGroups,
    claims: mockClaims,
    bursts: mockBursts,
    urls: mockUrls,
    evidence: mockEvidence,
  };
}

export function getSyntheticDemoInvestigation(): AnalysisResult {
  return syntheticResult();
}

function sleep(ms: number) {
  return new Promise((r) => setTimeout(r, ms));
}

export async function analyzeChat(file: File): Promise<InvestigationResult> {
  if (!isBackendConfigured()) {
    await sleep(900 + Math.random() * 700);
    return syntheticResult();
  }

  const formData = new FormData();
  formData.append('file', file);

  try {
    const { data } = await api.post<BackendAnalysisResponse>('/analyze', formData);
    return data;
  } catch (err) {
    throw normalizeError(err);
  }
}

export { ApiError };
