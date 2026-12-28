export interface AnalysisResult {
  investigationId: string;
  source: 'synthetic-demo' | 'api';
  messages?: ChatMessage[];
  similarityGroups?: SimilarityGroup[];
  claims?: InvestmentClaim[];
  bursts?: ActivityBurst[];
  urls?: SharedUrl[];
  evidence?: EvidenceRecord[];
  raw?: unknown;
}

export interface BackendAnalysisResponse {
  filename: string;
  platform: string;
  format: string;
  parse_summary: unknown;
  overall_score: number;
  max_possible_score: number;
  risk_level: string;
  total_messages: number;
  explanation: string;
  disclaimer: string;
  categories: Record<string, {
    status?: string;
    score?: number;
    max_score?: number;
    summary?: string;
    evidence?: Record<string, unknown>;
  }>;
  missing_categories: unknown;
  top_suspicious_senders: unknown;
  weights_used: unknown;
  thresholds_used: unknown;
  analysis_messages?: Array<{
    index: number;
    timestamp?: string | null;
    sender?: string;
    message?: string;
  }>;
  semantic_analysis?: {
    status?: string;
    match_count?: number;
    matches?: unknown[];
  };
  ml_analysis?: {
    status?: string;
    messages?: unknown[];
  };
  message_grades?: Array<Record<string, unknown>>;
  normalized?: {
    messages: ChatMessage[];
    similarityGroups: SimilarityGroup[];
    claims: InvestmentClaim[];
    bursts: ActivityBurst[];
    urls: SharedUrl[];
  };
}

export type InvestigationResult = AnalysisResult | BackendAnalysisResponse;

export function isBackendAnalysisResponse(
  result: InvestigationResult,
): result is BackendAnalysisResponse {
  return 'filename' in result && 'overall_score' in result;
}

export interface ChatMessage {
  id: number;
  sender: string;
  timestamp: string; // ISO
  content: string;
  category: 'promotional' | 'claim' | 'normal';
  clusterId?: string;
  flags: string[];
}

export interface SimilarityGroup {
  id: string;
  label: string;
  preview: string;
  similarity: number;
  messageCount: number;
  senders: string[];
  firstSeen: string;
  lastSeen: string;
  messages: { sender: string; timestamp: string; content: string }[];
  evidence: string;
  risk: 'low' | 'medium' | 'high';
}

export interface InvestmentClaim {
  id: string;
  claim: string;
  occurrences: number;
  senders: string[];
  example: string;
  risk: 'low' | 'medium' | 'high';
  timestamps?: string[];
  claimOccurrences?: Array<{
    timestamp?: string;
    categories: string[];
  }>;
  evidence?: Array<{
    message: string;
    sender: string;
    timestamp?: string;
    reasons?: string[];
  }>;
}

export interface ActivityBurst {
  id: string;
  start: string;
  end: string;
  messageCount: number;
  avgBaseline: number;
  description: string;
  dominantSender: string;
}

export interface SharedUrl {
  id: string;
  url: string;
  appearances: number;
  firstSeen: string;
  senders: string[];
  indicator: 'high' | 'medium' | 'low';
  note: string;
}

export interface TimelineEvent {
  id: string;
  timestamp: string;
  type: 'burst' | 'promo' | 'claim' | 'url';
  title: string;
  description: string;
  severity: 'low' | 'medium' | 'high';
}

export interface EvidenceRecord {
  id: string;
  category: string;
  timestamp: string;
  description: string;
  messageRef: string;
}

export interface Finding {
  id: string;
  title: string;
  category: string;
  timestamp: string;
  evidence: string;
  risk: 'low' | 'medium' | 'high' | 'critical';
  sender?: string;
}

export interface GraphNode {
  id: string;
  type: 'participant' | 'cluster' | 'claim' | 'url';
  label: string;
}
