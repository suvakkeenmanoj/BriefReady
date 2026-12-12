export type RequirementStatus = "CONFIRMED" | "UNCLEAR" | "MISSING";

export type EvidenceStatus = "VERIFIED" | "UNSUPPORTED" | "NOT_APPLICABLE";

export type EvidenceSourceId = "original_request" | "latest_clarification_response";

export interface EvidenceItem {
  source_id: EvidenceSourceId;
  quote: string;
  start_offset: number | null;
  end_offset: number | null;
  verification_status: EvidenceStatus;
}

export interface HighlightTarget {
  source_id: EvidenceSourceId;
  quote: string;
  start_offset: number | null;
  end_offset: number | null;
}

export type ConflictRelationship =
  | "CONTRADICTION"
  | "CONDITIONAL_OVERLAP"
  | "POSSIBLE_CONFLICT";

export type ConflictResolutionStatus = "UNRESOLVED" | "RESOLVED" | "NEEDS_REVIEW";

export type ImpactLevel = "HIGH" | "MEDIUM" | "LOW";

export interface ImpactFactorScores {
  scope: number;
  budget_cost: number;
  timeline: number;
  architecture: number;
  operational_risk: number;
  total_score: number;
}

export interface PrioritizedDecision {
  decision_id: string;
  rank: number;
  priority: ImpactLevel;
  score: number;
  factor_scores: ImpactFactorScores;
  title: string;
  target_type: "REQUIREMENT" | "CONFLICT";
  target_status: RequirementStatus | ConflictResolutionStatus;
  related_requirement_id: string | null;
  related_conflict_id: string | null;
  linked_question_id: string | null;
  dimension_id: string | null;
  reason: string;
  risk_if_unresolved: string;
  dependency_notes: string[];
}

export interface ConflictItem {
  conflict_id: string;
  title: string;
  involved_requirement_ids: string[];
  relationship: ConflictRelationship;
  explanation: string;
  evidence_items: EvidenceItem[];
  resolution_status: ConflictResolutionStatus;
  linked_question_id: string | null;
  impact_level?: ImpactLevel | null;
}

export interface AnalysisRequest {
  client_request: string;
}

export interface RequirementItem {
  id: string;
  title: string;
  description: string;
  status: RequirementStatus;
  evidence_quote: string | null;
  evidence_status: EvidenceStatus;
  evidence_items?: EvidenceItem[];
  evidence_note: string | null;
  impact_level?: ImpactLevel | null;
  impact_reason?: string | null;
  risk_if_unresolved?: string | null;
}

export interface ClarificationQuestion {
  id: string;
  question: string;
  target_item_id: string;
  target_status: "UNCLEAR" | "MISSING";
  rationale: string | null;
  linked_conflict_id?: string | null;
  impact_level?: ImpactLevel | null;
  impact_score?: number | null;
  impact_reason?: string | null;
  risk_if_unresolved?: string | null;
}

export interface DeliverableItem {
  id: string;
  title: string;
  description: string;
  source_requirement_id: string;
  completed: boolean;
}

export interface ProjectBrief {
  summary: string;
  confirmed_scope: string[];
  unresolved_decisions: string[];
  deliverables: DeliverableItem[];
  rendered_markdown: string;
}

export interface AnalysisResponse {
  original_request: string;
  requirements: RequirementItem[];
  clarification_questions: ClarificationQuestion[];
  conflicts?: ConflictItem[];
  prioritized_decisions?: PrioritizedDecision[];
  project_brief: ProjectBrief;
  warnings: string[];
}

export interface ErrorResponse {
  error_code: string;
  message: string;
  details: string[];
}
