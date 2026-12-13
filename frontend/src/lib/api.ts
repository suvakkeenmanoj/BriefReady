import type {
  AnalysisRequest,
  AnalysisResponse,
  ClarificationQuestion,
  ClarificationResolutionStatus,
  ClarificationSummary,
  ClarifyRequest,
  ConflictItem,
  ConflictRelationship,
  ConflictResolutionStatus,
  CustomChecklistItem,
  DecisionOwner,
  DeliverableItem,
  ErrorResponse,
  EvidenceItem,
  EvidenceSourceId,
  EvidenceStatus,
  HighlightTarget,
  ImpactFactorScores,
  ImpactLevel,
  PrioritizedDecision,
  ProjectBrief,
  QuestionResolutionRecord,
  ReclassifyApiRequest,
  RequirementChangeRecord,
  RequirementChangeStatus,
  RequirementItem,
  RequirementStatus,
} from "@/types/brief";

export const MIN_CLIENT_REQUEST_CHARS = 10;
export const MIN_CLARIFICATION_RESPONSE_PRINTABLE_CHARS = 2;
export const MAX_CLIENT_REQUEST_CHARS = 15000;

const DEFAULT_LOCAL_API_BASE_URL = "http://127.0.0.1:8000";
const REQUEST_TIMEOUT_MS = 60000;

const VALID_REQUIREMENT_STATUSES = new Set<RequirementStatus>([
  "CONFIRMED",
  "UNCLEAR",
  "MISSING",
]);

const VALID_EVIDENCE_STATUSES = new Set<EvidenceStatus>([
  "VERIFIED",
  "UNSUPPORTED",
  "NOT_APPLICABLE",
]);

const VALID_EVIDENCE_SOURCE_IDS = new Set<EvidenceSourceId>([
  "original_request",
  "latest_clarification_response",
  "previous_accepted_stage",
]);

const VALID_CLARIFICATION_RESOLUTION_STATUSES = new Set<ClarificationResolutionStatus>([
  "ANSWERED",
  "PARTIALLY_ANSWERED",
  "UNANSWERED",
  "SUPERSEDED",
]);

const VALID_REQUIREMENT_CHANGE_STATUSES = new Set<RequirementChangeStatus>([
  "UNCHANGED",
  "NEW",
  "CHANGED",
  "SUPERSEDED",
  "CONFLICTED",
]);

const VALID_CONFLICT_RELATIONSHIPS = new Set<ConflictRelationship>([
  "CONTRADICTION",
  "CONDITIONAL_OVERLAP",
  "POSSIBLE_CONFLICT",
]);

const VALID_CONFLICT_RESOLUTION_STATUSES = new Set<ConflictResolutionStatus>([
  "UNRESOLVED",
  "RESOLVED",
  "NEEDS_REVIEW",
]);

const VALID_IMPACT_LEVELS = new Set<ImpactLevel>(["HIGH", "MEDIUM", "LOW"]);

const VALID_DECISION_OWNERS = new Set<DecisionOwner>(["CLIENT", "DEVELOPER"]);

export class ApiClientError extends Error {
  readonly status?: number;
  readonly errorCode: string;
  readonly details: string[];

  constructor(
    message: string,
    options?: {
      status?: number;
      errorCode?: string;
      details?: string[];
    }
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = options?.status;
    this.errorCode = options?.errorCode ?? "request_failed";
    this.details = options?.details ?? [];
  }
}

export function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  const baseUrl = configured || DEFAULT_LOCAL_API_BASE_URL;
  return baseUrl.replace(/\/+$/, "");
}

export function validateClientRequest(value: string): string | null {
  if (value.includes("\u0000")) {
    return "The request contains invalid null characters.";
  }

  const trimmed = value.trim();
  if (!trimmed) {
    return "Paste or write a client request before analyzing.";
  }

  if (trimmed.length < MIN_CLIENT_REQUEST_CHARS) {
    return `Enter at least ${MIN_CLIENT_REQUEST_CHARS} non-whitespace characters.`;
  }

  if (value.length > MAX_CLIENT_REQUEST_CHARS) {
    return `Request exceeds the ${MAX_CLIENT_REQUEST_CHARS.toLocaleString()} character limit.`;
  }

  const nonSpaceChars = trimmed.replace(/\s+/g, "").length;
  if (nonSpaceChars < 5) {
    return "Provide readable requirement text before analyzing.";
  }

  return null;
}

export function validateClarificationResponse(value: string): string | null {
  if (value.includes("\u0000")) {
    return "The clarification response contains invalid null characters.";
  }

  const trimmed = value.trim();
  if (!trimmed) {
    return "Enter a clarification response before reconciling.";
  }

  if (value.length > MAX_CLIENT_REQUEST_CHARS) {
    return `Clarification response exceeds the ${MAX_CLIENT_REQUEST_CHARS.toLocaleString()} character limit.`;
  }

  let printableNonSpace = 0;
  for (const ch of trimmed) {
    const code = ch.codePointAt(0) ?? 0;
    if (!/\s/.test(ch) && !((code >= 0 && code <= 0x1f) || (code >= 0x7f && code <= 0x9f))) {
      printableNonSpace += 1;
    }
  }
  if (printableNonSpace < MIN_CLARIFICATION_RESPONSE_PRINTABLE_CHARS) {
    return `Enter at least ${MIN_CLARIFICATION_RESPONSE_PRINTABLE_CHARS} readable characters.`;
  }

  return null;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isStringArray(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((entry) => typeof entry === "string");
}

export function isEvidenceItem(value: unknown): value is EvidenceItem {
  if (!isRecord(value)) return false;
  if (
    typeof value.source_id !== "string" ||
    !VALID_EVIDENCE_SOURCE_IDS.has(value.source_id as EvidenceSourceId) ||
    typeof value.quote !== "string" ||
    value.quote.trim().length === 0 ||
    typeof value.verification_status !== "string" ||
    !VALID_EVIDENCE_STATUSES.has(value.verification_status as EvidenceStatus)
  ) {
    return false;
  }

  if (value.verification_status === "VERIFIED") {
    return (
      typeof value.start_offset === "number" &&
      Number.isInteger(value.start_offset) &&
      value.start_offset >= 0 &&
      typeof value.end_offset === "number" &&
      Number.isInteger(value.end_offset) &&
      value.start_offset < value.end_offset
    );
  }

  return value.start_offset === null && value.end_offset === null;
}

export function isConflictItem(value: unknown): value is ConflictItem {
  if (!isRecord(value)) return false;
  return (
    typeof value.conflict_id === "string" &&
    value.conflict_id.trim().length > 0 &&
    typeof value.title === "string" &&
    value.title.trim().length > 0 &&
    isStringArray(value.involved_requirement_ids) &&
    typeof value.relationship === "string" &&
    VALID_CONFLICT_RELATIONSHIPS.has(value.relationship as ConflictRelationship) &&
    typeof value.explanation === "string" &&
    value.explanation.trim().length > 0 &&
    Array.isArray(value.evidence_items) &&
    value.evidence_items.length >= 2 &&
    value.evidence_items.every(
      (entry) => isEvidenceItem(entry) && entry.verification_status === "VERIFIED"
    ) &&
    typeof value.resolution_status === "string" &&
    VALID_CONFLICT_RESOLUTION_STATUSES.has(
      value.resolution_status as ConflictResolutionStatus
    ) &&
    (value.linked_question_id === null || typeof value.linked_question_id === "string") &&
    (value.impact_level === undefined ||
      value.impact_level === null ||
      isImpactLevel(value.impact_level))
  );
}

export function isImpactLevel(value: unknown): value is ImpactLevel {
  return typeof value === "string" && VALID_IMPACT_LEVELS.has(value as ImpactLevel);
}

function isFactorValue(value: unknown): value is number {
  return typeof value === "number" && Number.isInteger(value) && value >= 0 && value <= 3;
}

export function isImpactFactorScores(value: unknown): value is ImpactFactorScores {
  if (!isRecord(value)) return false;
  if (
    !isFactorValue(value.scope) ||
    !isFactorValue(value.budget_cost) ||
    !isFactorValue(value.timeline) ||
    !isFactorValue(value.architecture) ||
    !isFactorValue(value.operational_risk) ||
    typeof value.total_score !== "number" ||
    !Number.isInteger(value.total_score) ||
    value.total_score < 0 ||
    value.total_score > 15
  ) {
    return false;
  }
  const sum =
    value.scope +
    value.budget_cost +
    value.timeline +
    value.architecture +
    value.operational_risk;
  return value.total_score === sum;
}

function isNonBlankString(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0;
}

function isNullableNonBlankString(value: unknown): value is string | null {
  return value === null || isNonBlankString(value);
}

export function isPrioritizedDecision(value: unknown): value is PrioritizedDecision {
  if (!isRecord(value)) return false;
  if (
    !isNonBlankString(value.decision_id) ||
    typeof value.rank !== "number" ||
    !Number.isInteger(value.rank) ||
    value.rank < 1 ||
    !isImpactLevel(value.priority) ||
    typeof value.score !== "number" ||
    !Number.isInteger(value.score) ||
    value.score < 0 ||
    !isImpactFactorScores(value.factor_scores) ||
    !isNonBlankString(value.title) ||
    !isNullableNonBlankString(value.related_requirement_id) ||
    !isNullableNonBlankString(value.related_conflict_id) ||
    !isNullableNonBlankString(value.linked_question_id) ||
    !isNullableNonBlankString(value.dimension_id) ||
    !isNonBlankString(value.reason) ||
    !isNonBlankString(value.risk_if_unresolved) ||
    !isStringArray(value.dependency_notes) ||
    (value.decision_owner !== undefined &&
      value.decision_owner !== null &&
      !isDecisionOwner(value.decision_owner))
  ) {
    return false;
  }

  if (value.target_type === "REQUIREMENT") {
    return (
      (value.target_status === "UNCLEAR" || value.target_status === "MISSING") &&
      isNonBlankString(value.related_requirement_id)
    );
  }
  if (value.target_type === "CONFLICT") {
    return (
      (value.target_status === "UNRESOLVED" || value.target_status === "NEEDS_REVIEW") &&
      isNonBlankString(value.related_conflict_id)
    );
  }
  return false;
}

export function formatEvidenceSourceLabel(sourceId: EvidenceSourceId): string {
  if (sourceId === "latest_clarification_response") {
    return "Latest clarification";
  }
  if (sourceId === "previous_accepted_stage") {
    return "Previous accepted stage";
  }
  return "Original request";
}

export function extractHighlightSegments(
  text: string,
  target: HighlightTarget | null
): { before: string; match: string; after: string } | null {
  if (!target || !target.quote) {
    return null;
  }

  if (
    target.start_offset !== null &&
    target.end_offset !== null &&
    Number.isInteger(target.start_offset) &&
    Number.isInteger(target.end_offset)
  ) {
    const codepoints = Array.from(text);
    if (
      target.start_offset >= 0 &&
      target.start_offset < target.end_offset &&
      target.end_offset <= codepoints.length
    ) {
      const candidate = codepoints.slice(target.start_offset, target.end_offset).join("");
      if (candidate === target.quote) {
        return {
          before: codepoints.slice(0, target.start_offset).join(""),
          match: candidate,
          after: codepoints.slice(target.end_offset).join(""),
        };
      }
    }
  }

  const idx = text.indexOf(target.quote);
  if (idx === -1) {
    return null;
  }

  return {
    before: text.slice(0, idx),
    match: text.slice(idx, idx + target.quote.length),
    after: text.slice(idx + target.quote.length),
  };
}

export function isClarificationResolutionStatus(
  value: unknown
): value is ClarificationResolutionStatus {
  return (
    typeof value === "string" &&
    VALID_CLARIFICATION_RESOLUTION_STATUSES.has(value as ClarificationResolutionStatus)
  );
}

export function isRequirementChangeStatus(value: unknown): value is RequirementChangeStatus {
  return (
    typeof value === "string" &&
    VALID_REQUIREMENT_CHANGE_STATUSES.has(value as RequirementChangeStatus)
  );
}

export function isDecisionOwner(value: unknown): value is DecisionOwner {
  return typeof value === "string" && VALID_DECISION_OWNERS.has(value as DecisionOwner);
}

export function isQuestionResolutionRecord(value: unknown): value is QuestionResolutionRecord {
  if (!isRecord(value)) return false;
  return (
    isNonBlankString(value.question_id) &&
    isNonBlankString(value.previous_question) &&
    isNonBlankString(value.target_item_id) &&
    isClarificationResolutionStatus(value.resolution_status) &&
    Array.isArray(value.evidence_items) &&
    value.evidence_items.every(
      (entry) => isEvidenceItem(entry) && entry.verification_status === "VERIFIED"
    ) &&
    isNonBlankString(value.explanation)
  );
}

export function isRequirementChangeRecord(value: unknown): value is RequirementChangeRecord {
  if (!isRecord(value)) return false;
  return (
    isNonBlankString(value.requirement_id) &&
    isNonBlankString(value.title) &&
    isRequirementChangeStatus(value.change_status) &&
    (value.previous_status === null ||
      (typeof value.previous_status === "string" &&
        VALID_REQUIREMENT_STATUSES.has(value.previous_status as RequirementStatus))) &&
    (value.current_status === null ||
      (typeof value.current_status === "string" &&
        VALID_REQUIREMENT_STATUSES.has(value.current_status as RequirementStatus))) &&
    isNonBlankString(value.summary)
  );
}

export function isClarificationSummary(value: unknown): value is ClarificationSummary {
  if (!isRecord(value)) return false;
  return (
    typeof value.answered_count === "number" &&
    Number.isInteger(value.answered_count) &&
    value.answered_count >= 0 &&
    typeof value.partially_answered_count === "number" &&
    Number.isInteger(value.partially_answered_count) &&
    value.partially_answered_count >= 0 &&
    typeof value.unanswered_count === "number" &&
    Number.isInteger(value.unanswered_count) &&
    value.unanswered_count >= 0 &&
    typeof value.superseded_count === "number" &&
    Number.isInteger(value.superseded_count) &&
    value.superseded_count >= 0 &&
    isStringArray(value.new_requirements) &&
    isStringArray(value.changed_requirements) &&
    isStringArray(value.superseded_requirements) &&
    Array.isArray(value.question_resolutions) &&
    value.question_resolutions.every(isQuestionResolutionRecord) &&
    Array.isArray(value.requirement_changes) &&
    value.requirement_changes.every(isRequirementChangeRecord) &&
    isNonBlankString(value.concise_summary)
  );
}

export function isCustomChecklistItem(value: unknown): value is CustomChecklistItem {
  if (!isRecord(value)) return false;
  return (
    isNonBlankString(value.id) &&
    isNonBlankString(value.title) &&
    typeof value.description === "string" &&
    typeof value.completed === "boolean" &&
    isNonBlankString(value.created_at)
  );
}

function isRequirementItem(value: unknown): value is RequirementItem {
  if (!isRecord(value)) return false;
  const baseValid =
    typeof value.id === "string" &&
    typeof value.title === "string" &&
    typeof value.description === "string" &&
    typeof value.status === "string" &&
    VALID_REQUIREMENT_STATUSES.has(value.status as RequirementStatus) &&
    (value.evidence_quote === null || typeof value.evidence_quote === "string") &&
    typeof value.evidence_status === "string" &&
    VALID_EVIDENCE_STATUSES.has(value.evidence_status as EvidenceStatus) &&
    (value.evidence_items === undefined ||
      (Array.isArray(value.evidence_items) && value.evidence_items.every(isEvidenceItem))) &&
    (value.evidence_note === null || typeof value.evidence_note === "string") &&
    (value.impact_level === undefined ||
      value.impact_level === null ||
      isImpactLevel(value.impact_level)) &&
    (value.impact_reason === undefined ||
      value.impact_reason === null ||
      typeof value.impact_reason === "string") &&
    (value.risk_if_unresolved === undefined ||
      value.risk_if_unresolved === null ||
      typeof value.risk_if_unresolved === "string") &&
    (value.change_status === undefined ||
      value.change_status === null ||
      isRequirementChangeStatus(value.change_status)) &&
    (value.decision_owner === undefined ||
      value.decision_owner === null ||
      isDecisionOwner(value.decision_owner)) &&
    (value.parent_requirement_id === undefined ||
      isNullableNonBlankString(value.parent_requirement_id)) &&
    (value.subfacet_key === undefined ||
      isNullableNonBlankString(value.subfacet_key)) &&
    (value.is_future_phase === undefined || typeof value.is_future_phase === "boolean");

  if (!baseValid) return false;
  if (
    value.status === "CONFIRMED" &&
    ((value.impact_level !== undefined && value.impact_level !== null) ||
      (value.impact_reason !== undefined && value.impact_reason !== null) ||
      (value.risk_if_unresolved !== undefined && value.risk_if_unresolved !== null))
  ) {
    return false;
  }
  return true;
}

function isClarificationQuestion(value: unknown): value is ClarificationQuestion {
  if (!isRecord(value)) return false;
  return (
    typeof value.id === "string" &&
    typeof value.question === "string" &&
    typeof value.target_item_id === "string" &&
    (value.target_status === "UNCLEAR" || value.target_status === "MISSING") &&
    (value.rationale === null || typeof value.rationale === "string") &&
    (value.linked_conflict_id === undefined ||
      value.linked_conflict_id === null ||
      typeof value.linked_conflict_id === "string") &&
    (value.impact_level === undefined ||
      value.impact_level === null ||
      isImpactLevel(value.impact_level)) &&
    (value.impact_score === undefined ||
      value.impact_score === null ||
      (typeof value.impact_score === "number" &&
        Number.isInteger(value.impact_score) &&
        value.impact_score >= 0)) &&
    (value.impact_reason === undefined ||
      value.impact_reason === null ||
      typeof value.impact_reason === "string") &&
    (value.risk_if_unresolved === undefined ||
      value.risk_if_unresolved === null ||
      typeof value.risk_if_unresolved === "string")
  );
}

function isDeliverableItem(value: unknown): value is DeliverableItem {
  if (!isRecord(value)) return false;
  return (
    typeof value.id === "string" &&
    typeof value.title === "string" &&
    typeof value.description === "string" &&
    typeof value.source_requirement_id === "string" &&
    typeof value.completed === "boolean"
  );
}

function isProjectBrief(value: unknown): value is ProjectBrief {
  if (!isRecord(value)) return false;
  return (
    typeof value.summary === "string" &&
    isStringArray(value.confirmed_scope) &&
    isStringArray(value.unresolved_decisions) &&
    (value.future_phase_scope === undefined || isStringArray(value.future_phase_scope)) &&
    (value.superseded_scope === undefined || isStringArray(value.superseded_scope)) &&
    (value.developer_notes === undefined || isStringArray(value.developer_notes)) &&
    (value.client_clarification_questions === undefined ||
      isStringArray(value.client_clarification_questions)) &&
    Array.isArray(value.deliverables) &&
    value.deliverables.every(isDeliverableItem) &&
    typeof value.rendered_markdown === "string"
  );
}

export function isAnalysisResponse(value: unknown): value is AnalysisResponse {
  if (!isRecord(value)) return false;
  if (
    typeof value.original_request !== "string" ||
    !Array.isArray(value.requirements) ||
    !value.requirements.every(isRequirementItem) ||
    !Array.isArray(value.clarification_questions) ||
    !value.clarification_questions.every(isClarificationQuestion) ||
    (value.conflicts !== undefined &&
      (!Array.isArray(value.conflicts) || !value.conflicts.every(isConflictItem))) ||
    (value.prioritized_decisions !== undefined &&
      (!Array.isArray(value.prioritized_decisions) ||
        !value.prioritized_decisions.every(isPrioritizedDecision))) ||
    !isProjectBrief(value.project_brief) ||
    !isStringArray(value.warnings) ||
    (value.latest_clarification_response !== undefined &&
      value.latest_clarification_response !== null &&
      typeof value.latest_clarification_response !== "string") ||
    (value.clarification_summary !== undefined &&
      value.clarification_summary !== null &&
      !isClarificationSummary(value.clarification_summary))
  ) {
    return false;
  }

  if (Array.isArray(value.prioritized_decisions)) {
    const confirmedIds = new Set(
      value.requirements
        .filter((req) => req.status === "CONFIRMED")
        .map((req) => req.id)
    );
    for (const decision of value.prioritized_decisions) {
      if (
        decision.related_requirement_id !== null &&
        confirmedIds.has(decision.related_requirement_id)
      ) {
        return false;
      }
    }
  }

  return true;
}

function isErrorResponse(value: unknown): value is ErrorResponse {
  if (!isRecord(value)) return false;
  return (
    typeof value.error_code === "string" &&
    typeof value.message === "string" &&
    Array.isArray(value.details)
  );
}

function mapStatusFallbackMessage(status: number): string {
  if (status === 404) {
    return "The selected requirement could not be found in the active snapshot.";
  }
  if (status === 413) {
    return "The request payload is too large for the analysis server.";
  }
  if (status === 422) {
    return "The submitted request could not be validated.";
  }
  if (status === 429) {
    return "Analysis rate limit reached. Wait a moment and try again.";
  }
  if (status === 503) {
    return "The AI analysis service is not configured or temporarily unavailable.";
  }
  if (status === 504) {
    return "The analysis timed out before completing. Please try again.";
  }
  return "The analysis server returned an unexpected error.";
}

async function postAnalysisEndpoint<TBody>(
  path: string,
  payload: TBody,
  signal?: AbortSignal
): Promise<AnalysisResponse> {
  const controller = new AbortController();
  const onExternalAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) {
      controller.abort();
    } else {
      signal.addEventListener("abort", onExternalAbort, { once: true });
    }
  }

  const timeoutId = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  try {
    const response = await fetch(`${getApiBaseUrl()}${path}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });

    let parsedBody: unknown = null;
    try {
      parsedBody = await response.json();
    } catch {
      if (!response.ok) {
        throw new ApiClientError(mapStatusFallbackMessage(response.status), {
          status: response.status,
          errorCode: "unexpected_response",
        });
      }
      throw new ApiClientError("Server returned a non-JSON response.", {
        status: response.status,
        errorCode: "invalid_json",
      });
    }

    if (!response.ok) {
      if (isErrorResponse(parsedBody)) {
        throw new ApiClientError(parsedBody.message, {
          status: response.status,
          errorCode: parsedBody.error_code,
          details: parsedBody.details.filter((item): item is string => typeof item === "string"),
        });
      }
      throw new ApiClientError(mapStatusFallbackMessage(response.status), {
        status: response.status,
        errorCode: "http_error",
      });
    }

    if (!isAnalysisResponse(parsedBody)) {
      throw new ApiClientError(
        "The analysis server returned an unexpected response structure.",
        {
          status: response.status,
          errorCode: "invalid_response_shape",
        }
      );
    }

    return parsedBody;
  } catch (error) {
    if (error instanceof ApiClientError) {
      throw error;
    }
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiClientError(
        "The request was cancelled or timed out before the server responded.",
        { errorCode: "request_aborted" }
      );
    }
    throw new ApiClientError(
      `Unable to reach the BriefReady API at ${getApiBaseUrl()}. Verify the backend server is running.`,
      { errorCode: "network_error" }
    );
  } finally {
    clearTimeout(timeoutId);
    signal?.removeEventListener("abort", onExternalAbort);
  }
}

export async function analyzeClientRequest(
  clientRequest: string,
  signal?: AbortSignal
): Promise<AnalysisResponse> {
  const validationError = validateClientRequest(clientRequest);
  if (validationError) {
    throw new ApiClientError(validationError, {
      status: 422,
      errorCode: "client_validation_error",
    });
  }

  const payload: AnalysisRequest = {
    client_request: clientRequest,
  };
  return postAnalysisEndpoint("/api/analyze", payload, signal);
}

export async function clarifyClientProject(
  payload: ClarifyRequest,
  signal?: AbortSignal
): Promise<AnalysisResponse> {
  const baselineError = validateClientRequest(payload.original_request);
  if (baselineError) {
    throw new ApiClientError(baselineError, {
      status: 422,
      errorCode: "client_validation_error",
    });
  }
  const clarError = validateClarificationResponse(payload.latest_clarification_response);
  if (clarError) {
    throw new ApiClientError(clarError, {
      status: 422,
      errorCode: "client_validation_error",
    });
  }
  return postAnalysisEndpoint("/api/clarify", payload, signal);
}

export async function reclassifyRequirement(
  payload: ReclassifyApiRequest,
  signal?: AbortSignal
): Promise<AnalysisResponse> {
  const baselineError = validateClientRequest(payload.original_request);
  if (baselineError) {
    throw new ApiClientError(baselineError, {
      status: 422,
      errorCode: "client_validation_error",
    });
  }
  if (!payload.requirement_id || !payload.requirement_id.trim()) {
    throw new ApiClientError("Requirement ID is required for reclassification.", {
      status: 422,
      errorCode: "client_validation_error",
    });
  }
  if (
    payload.latest_clarification_response !== undefined &&
    payload.latest_clarification_response !== null
  ) {
    const clarError = validateClarificationResponse(payload.latest_clarification_response);
    if (clarError) {
      throw new ApiClientError(clarError, {
        status: 422,
        errorCode: "client_validation_error",
      });
    }
  }
  return postAnalysisEndpoint("/api/reclassify", payload, signal);
}
