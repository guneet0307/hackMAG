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
  source?: 'api';
  restored?: boolean;
  investigationId?: string;
  messages?: ChatMessage[];
  similarityGroups?: SimilarityGroup[];
  claims?: InvestmentClaim[];
  bursts?: ActivityBurst[];
  urls?: SharedUrl[];
  evidence?: EvidenceRecord[];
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
  categories: unknown;
  missing_categories: unknown;
  top_suspicious_senders: unknown;
  weights_used: unknown;
  thresholds_used: unknown;
  message_grades?: Array<{
    index: number;
    sender: string;
    timestamp: string | null;
    message: string;
    grade: 'Low' | 'Medium' | 'High';
    reasons: string[];
    ml_labels: string[];
    is_repeated: boolean;
    suspicious_link: boolean;
  }>;
  semantic_analysis?: unknown;
  ml_analysis?: unknown;
}

export interface TextAnalysisResponse {
  investigationId?: string;
  messages?: ChatMessage[];
  similarityGroups?: SimilarityGroup[];
  claims?: InvestmentClaim[];
  bursts?: ActivityBurst[];
  urls?: SharedUrl[];
  evidence?: EvidenceRecord[];
  input_type: 'pasted_text';
  extracted_text: string;
  original_text: string;
  total_messages: number;
  overall_score: number;
  max_possible_score: number;
  risk_level: string;
  explanation: string;
  categories: unknown;
  missing_categories: unknown;
  top_suspicious_senders: unknown;
  disclaimer: string;
  extracted_urls: string[];
  extracted_upi_ids: string[];
  extracted_amounts: string[];
  extracted_percentages: string[];
  extracted_bank_details: string[];
  flagged_messages: unknown[];
  detection_reasons: unknown;
  source: 'api';
}

export interface ScreenshotAnalysisResponse {
  investigationId?: string;
  messages?: ChatMessage[];
  similarityGroups?: SimilarityGroup[];
  claims?: InvestmentClaim[];
  bursts?: ActivityBurst[];
  urls?: SharedUrl[];
  evidence?: EvidenceRecord[];
  filename: string;
  extracted_text: string;
  ocr_confidence: number | null;
  detected_claims: unknown[];
  extracted_urls: string[];
  extracted_upi_ids: string[];
  extracted_amounts: string[];
  extracted_percentages: string[];
  extracted_bank_details: string[];
  overall_risk_score: number;
  overall_risk_level: string;
  warnings: string[];
  source: 'api';
  status?: 'no_meaningful_text';
}

export interface URLAnalysisResponse {
  investigationId?: string;
  messages?: ChatMessage[];
  similarityGroups?: SimilarityGroup[];
  claims?: InvestmentClaim[];
  bursts?: ActivityBurst[];
  urls?: SharedUrl[];
  evidence?: EvidenceRecord[];
  url_submitted?: string;
  url?: string;
  final_url: string;
  status_code: number;
  page_title: string | null;
  meta_description: string | null;
  visible_text: string;
  outgoing_links: string[];
  source: 'api';
}

export type InvestigationResult =
  | AnalysisResult
  | BackendAnalysisResponse
  | TextAnalysisResponse
  | ScreenshotAnalysisResponse
  | URLAnalysisResponse;

export function isBackendAnalysisResponse(
  result: InvestigationResult,
): result is BackendAnalysisResponse {
  return (
    ('filename' in result && 'overall_score' in result)
    || ('source' in result && result.source === 'api')
  );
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
  risk: 'low' | 'medium' | 'high';
}

export interface GraphNode {
  id: string;
  type: 'participant' | 'cluster' | 'claim' | 'url';
  label: string;
}
