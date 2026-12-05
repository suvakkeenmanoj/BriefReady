export type RequirementStatus = "CONFIRMED" | "UNCLEAR" | "MISSING";

export type EvidenceStatus = "VERIFIED" | "UNSUPPORTED" | "NOT_APPLICABLE";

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
  evidence_note: string | null;
}

export interface ClarificationQuestion {
  id: string;
  question: string;
  target_item_id: string;
  target_status: "UNCLEAR" | "MISSING";
  rationale: string | null;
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
  project_brief: ProjectBrief;
  warnings: string[];
}

export interface ErrorResponse {
  error_code: string;
  message: string;
  details: string[];
}
