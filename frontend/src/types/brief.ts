export type RequirementStatus = "CONFIRMED" | "UNCLEAR" | "MISSING";

export type EvidenceStatus = "VERIFIED" | "UNSUPPORTED" | "NOT_APPLICABLE";

export type EvidenceSourceId =
  | "original_request"
  | "latest_clarification_response"
  | "previous_accepted_stage";

export type ClarificationResolutionStatus =
  | "ANSWERED"
  | "PARTIALLY_ANSWERED"
  | "UNANSWERED"
  | "SUPERSEDED";

export type RequirementChangeStatus =
  | "UNCHANGED"
  | "NEW"
  | "CHANGED"
  | "SUPERSEDED"
  | "CONFLICTED";

export type DecisionOwner = "CLIENT" | "DEVELOPER";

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
  decision_owner?: DecisionOwner | null;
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
  change_status?: RequirementChangeStatus | null;
  decision_owner?: DecisionOwner | null;
  parent_requirement_id?: string | null;
  subfacet_key?: string | null;
  is_future_phase?: boolean;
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
  future_phase_scope?: string[];
  superseded_scope?: string[];
  developer_notes?: string[];
  client_clarification_questions?: string[];
  deliverables: DeliverableItem[];
  rendered_markdown: string;
}

export interface QuestionResolutionRecord {
  question_id: string;
  previous_question: string;
  target_item_id: string;
  resolution_status: ClarificationResolutionStatus;
  evidence_items: EvidenceItem[];
  explanation: string;
}

export interface RequirementChangeRecord {
  requirement_id: string;
  title: string;
  change_status: RequirementChangeStatus;
  previous_status: RequirementStatus | null;
  current_status: RequirementStatus | null;
  summary: string;
}

export interface ClarificationSummary {
  answered_count: number;
  partially_answered_count: number;
  unanswered_count: number;
  superseded_count: number;
  new_requirements: string[];
  changed_requirements: string[];
  superseded_requirements: string[];
  question_resolutions: QuestionResolutionRecord[];
  requirement_changes: RequirementChangeRecord[];
  concise_summary: string;
}

export interface AnalysisResponse {
  original_request: string;
  requirements: RequirementItem[];
  clarification_questions: ClarificationQuestion[];
  conflicts?: ConflictItem[];
  prioritized_decisions?: PrioritizedDecision[];
  project_brief: ProjectBrief;
  warnings: string[];
  latest_clarification_response?: string | null;
  clarification_summary?: ClarificationSummary | null;
}

export interface ClarifyRequest {
  original_request: string;
  latest_clarification_response: string;
  previous_analysis: AnalysisResponse;
}

export interface ReclassifyApiRequest {
  original_request: string;
  latest_clarification_response?: string | null;
  current_analysis: AnalysisResponse;
  requirement_id: string;
  target_status: RequirementStatus;
}

export interface CustomChecklistItem {
  id: string;
  title: string;
  description: string;
  completed: boolean;
  created_at: string;
}

export interface ProjectSnapshotState {
  analysis: AnalysisResponse;
  brief_draft: string;
  deliverable_checks_by_req_id: Record<string, boolean>;
}

export interface StoredProjectRecord {
  project_id: string;
  name: string;
  schema_version: number;
  updated_at: string;
  original_request: string;
  latest_clarification_response: string | null;
  previous_project_snapshot: ProjectSnapshotState | null;
  current_project_snapshot: ProjectSnapshotState | null;
  change_summary: ClarificationSummary | null;
  custom_tasks: CustomChecklistItem[];
}

export interface ExportedProjectEnvelope extends StoredProjectRecord {
  exported_at: string;
  storage_notice: string;
}

export interface ErrorResponse {
  error_code: string;
  message: string;
  details: string[];
}
