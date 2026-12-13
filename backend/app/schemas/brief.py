"""Domain and API schemas for Round 2 BriefReady workflows."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MIN_CLIENT_REQUEST_CHARS = 10
MIN_CLARIFICATION_RESPONSE_PRINTABLE_CHARS = 2
MAX_CLIENT_REQUEST_CHARS = 15000


class RequirementStatus(StrEnum):
    """Three-state classification for extracted project requirements."""

    CONFIRMED = "CONFIRMED"
    UNCLEAR = "UNCLEAR"
    MISSING = "MISSING"


class EvidenceStatus(StrEnum):
    """Deterministic verification state for supporting quotations."""

    VERIFIED = "VERIFIED"
    UNSUPPORTED = "UNSUPPORTED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class EvidenceSourceId(StrEnum):
    """Named source document identifier for deterministic quote verification."""

    ORIGINAL_REQUEST = "original_request"
    LATEST_CLARIFICATION_RESPONSE = "latest_clarification_response"
    PREVIOUS_ACCEPTED_STAGE = "previous_accepted_stage"


class ConflictRelationship(StrEnum):
    """Semantic relationship between potentially conflicting client statements."""

    CONTRADICTION = "CONTRADICTION"
    CONDITIONAL_OVERLAP = "CONDITIONAL_OVERLAP"
    POSSIBLE_CONFLICT = "POSSIBLE_CONFLICT"


class ConflictResolutionStatus(StrEnum):
    """Resolution state tracked for detected conflicts."""

    UNRESOLVED = "UNRESOLVED"
    RESOLVED = "RESOLVED"
    NEEDS_REVIEW = "NEEDS_REVIEW"


class ImpactLevel(StrEnum):
    """Deterministic business and delivery impact level for unresolved decisions."""

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class ClarificationResolutionStatus(StrEnum):
    """Resolution state tracked for prior clarification questions after M3 reconciliation."""

    ANSWERED = "ANSWERED"
    PARTIALLY_ANSWERED = "PARTIALLY_ANSWERED"
    UNANSWERED = "UNANSWERED"
    SUPERSEDED = "SUPERSEDED"


class RequirementChangeStatus(StrEnum):
    """Lifecycle change indicator relative to the immediately previous accepted snapshot."""

    UNCHANGED = "UNCHANGED"
    NEW = "NEW"
    CHANGED = "CHANGED"
    SUPERSEDED = "SUPERSEDED"
    CONFLICTED = "CONFLICTED"


class DecisionOwner(StrEnum):
    """Responsibility owner for an unresolved requirement or project decision."""

    CLIENT = "CLIENT"
    DEVELOPER = "DEVELOPER"


class ImpactFactorScores(BaseModel):
    """Transparent per-factor breakdown behind an unresolved decision score."""

    model_config = ConfigDict(extra="forbid")

    scope: int = Field(ge=0, le=3)
    budget_cost: int = Field(ge=0, le=3)
    timeline: int = Field(ge=0, le=3)
    architecture: int = Field(ge=0, le=3)
    operational_risk: int = Field(ge=0, le=3)
    total_score: int = Field(ge=0, le=15)

    @model_validator(mode="after")
    def enforce_total_score_sum(self) -> "ImpactFactorScores":
        expected = (
            self.scope
            + self.budget_cost
            + self.timeline
            + self.architecture
            + self.operational_risk
        )
        if self.total_score != expected:
            raise ValueError(
                f"ImpactFactorScores.total_score ({self.total_score}) must equal factor sum ({expected})."
            )
        return self


class EvidenceItem(BaseModel):
    """Source-aware verbatim evidence passage with deterministic character offsets."""

    model_config = ConfigDict(extra="forbid")

    source_id: EvidenceSourceId = EvidenceSourceId.ORIGINAL_REQUEST
    quote: str
    start_offset: int | None = Field(default=None, ge=0)
    end_offset: int | None = Field(default=None, gt=0)
    verification_status: EvidenceStatus = EvidenceStatus.VERIFIED

    @field_validator("quote")
    @classmethod
    def validate_quote_non_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("quote must not be empty or whitespace-only.")
        return value

    @model_validator(mode="after")
    def enforce_offset_invariants(self) -> "EvidenceItem":
        if self.verification_status == EvidenceStatus.VERIFIED:
            if (
                self.start_offset is None
                or self.end_offset is None
                or self.start_offset >= self.end_offset
            ):
                raise ValueError(
                    "Verified EvidenceItem must include offsets with 0 <= start_offset < end_offset."
                )
        elif self.start_offset is not None or self.end_offset is not None:
            raise ValueError(
                "Unverified or non-applicable EvidenceItem must not carry character offsets."
            )
        return self


def _require_non_blank(value: str, field_name: str) -> str:
    """Validate that a string contains non-whitespace characters."""
    if not value or not value.strip():
        raise ValueError(f"{field_name} must not be empty or whitespace-only.")
    return value.strip()


def _validate_full_request_text(value: str, field_name: str = "client_request") -> str:
    """Validate an initial client request while preserving exact text and offsets."""
    if "\x00" in value:
        raise ValueError(f"{field_name} contains invalid null bytes.")

    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_name} must not be empty or whitespace-only.")

    if len(stripped) < MIN_CLIENT_REQUEST_CHARS:
        raise ValueError(
            f"{field_name} must contain at least {MIN_CLIENT_REQUEST_CHARS} non-whitespace characters."
        )

    if len(value) > MAX_CLIENT_REQUEST_CHARS:
        raise ValueError(
            f"{field_name} exceeds maximum length of {MAX_CLIENT_REQUEST_CHARS} characters."
        )

    printable_chars = sum(1 for ch in stripped if ch.isprintable() and not ch.isspace())
    if printable_chars < 5:
        raise ValueError(f"{field_name} must contain readable requirement text.")

    return value


def _validate_clarification_text(
    value: str,
    field_name: str = "latest_clarification_response",
) -> str:
    """Validate a concise latest-stage clarification response while preserving exact text."""
    if "\x00" in value:
        raise ValueError(f"{field_name} contains invalid null bytes.")

    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_name} must not be empty or whitespace-only.")

    if len(value) > MAX_CLIENT_REQUEST_CHARS:
        raise ValueError(
            f"{field_name} exceeds maximum length of {MAX_CLIENT_REQUEST_CHARS} characters."
        )

    printable_chars = sum(1 for ch in stripped if ch.isprintable() and not ch.isspace())
    if printable_chars < MIN_CLARIFICATION_RESPONSE_PRINTABLE_CHARS:
        raise ValueError(
            f"{field_name} must contain at least {MIN_CLARIFICATION_RESPONSE_PRINTABLE_CHARS} "
            "printable non-whitespace characters."
        )

    return value


class AnalysisRequest(BaseModel):
    """Client request payload submitted for analysis.

    Preserves `client_request` verbatim without mutating whitespace or formatting.
    """

    model_config = ConfigDict(extra="forbid")

    client_request: str = Field(
        ...,
        description="Informal client message preserved verbatim for evidence verification.",
    )

    @field_validator("client_request")
    @classmethod
    def validate_client_request(cls, value: str) -> str:
        return _validate_full_request_text(value, "client_request")


class RequirementItem(BaseModel):
    """Single extracted requirement or missing decision with evidence metadata."""

    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    description: str
    status: RequirementStatus
    evidence_quote: str | None = None
    evidence_status: EvidenceStatus = EvidenceStatus.NOT_APPLICABLE
    evidence_items: list[EvidenceItem] = Field(default_factory=list)
    evidence_note: str | None = None
    impact_level: ImpactLevel | None = None
    impact_reason: str | None = None
    risk_if_unresolved: str | None = None
    change_status: RequirementChangeStatus | None = None
    decision_owner: DecisionOwner | None = None
    parent_requirement_id: str | None = None
    subfacet_key: str | None = None
    is_future_phase: bool = False

    @field_validator("id", "title", "description")
    @classmethod
    def validate_required_text(cls, value: str, info) -> str:
        return _require_non_blank(value, info.field_name)

    @field_validator(
        "impact_reason",
        "risk_if_unresolved",
        "parent_requirement_id",
        "subfacet_key",
    )
    @classmethod
    def validate_optional_priority_text(cls, value: str | None, info) -> str | None:
        if value is None:
            return None
        return _require_non_blank(value, info.field_name)

    @field_validator("evidence_quote")
    @classmethod
    def validate_evidence_quote(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value.strip():
            raise ValueError("evidence_quote must not be blank whitespace.")
        return value

    @model_validator(mode="after")
    def enforce_evidence_invariants(self) -> "RequirementItem":
        if self.evidence_items:
            if self.status == RequirementStatus.MISSING:
                raise ValueError("Missing requirements must not contain source quotations.")
            if any(
                item.verification_status != EvidenceStatus.VERIFIED
                for item in self.evidence_items
            ):
                raise ValueError(
                    "RequirementItem.evidence_items may contain only VERIFIED evidence items."
                )
            if self.evidence_status == EvidenceStatus.UNSUPPORTED:
                raise ValueError(
                    "Unsupported evidence quotations must be removed rather than attached as evidence."
                )
            if self.evidence_quote is None:
                self.evidence_quote = self.evidence_items[0].quote
            elif self.evidence_quote not in {item.quote for item in self.evidence_items}:
                raise ValueError(
                    "evidence_quote must match one of the quotes in evidence_items."
                )
            if self.evidence_status == EvidenceStatus.NOT_APPLICABLE:
                self.evidence_status = EvidenceStatus.VERIFIED

        if self.status == RequirementStatus.CONFIRMED:
            if self.evidence_status != EvidenceStatus.VERIFIED or not self.evidence_quote:
                raise ValueError(
                    "Confirmed requirements must have verified supporting evidence from the original request."
                )
            if (
                self.impact_level is not None
                or self.impact_reason is not None
                or self.risk_if_unresolved is not None
            ):
                raise ValueError(
                    "Confirmed requirements must not carry unresolved impact prioritization metadata."
                )

        elif self.status == RequirementStatus.UNCLEAR:
            if self.evidence_status == EvidenceStatus.VERIFIED and not self.evidence_quote:
                raise ValueError(
                    "Unclear requirements marked VERIFIED must include an evidence_quote."
                )
            if self.evidence_status == EvidenceStatus.UNSUPPORTED and self.evidence_quote is not None:
                raise ValueError(
                    "Unsupported evidence quotations must be removed rather than attached as evidence."
                )
            if self.evidence_status == EvidenceStatus.NOT_APPLICABLE:
                raise ValueError(
                    "Unclear requirements must have VERIFIED or UNSUPPORTED evidence status."
                )

        elif self.status == RequirementStatus.MISSING:
            if self.evidence_quote is not None:
                raise ValueError("Missing requirements must not contain source quotations.")
            if self.evidence_status != EvidenceStatus.NOT_APPLICABLE:
                raise ValueError(
                    "Missing requirements must have evidence_status set to NOT_APPLICABLE."
                )

        return self


class ReclassificationRequest(BaseModel):
    """Validates human reclassification of an existing requirement item."""

    model_config = ConfigDict(extra="forbid")

    item: RequirementItem
    target_status: RequirementStatus

    @model_validator(mode="after")
    def validate_reclassification(self) -> "ReclassificationRequest":
        if self.target_status == RequirementStatus.CONFIRMED:
            has_verified_evidence = bool(self.item.evidence_quote or self.item.evidence_items)
            if (
                self.item.evidence_status != EvidenceStatus.VERIFIED
                or not has_verified_evidence
            ):
                raise ValueError(
                    "Unsupported or missing evidence cannot be reclassified to CONFIRMED."
                )
        return self

    def apply(self) -> RequirementItem:
        """Return a new RequirementItem with the validated target_status applied."""
        if self.target_status == RequirementStatus.MISSING:
            return RequirementItem(
                id=self.item.id,
                title=self.item.title,
                description=self.item.description,
                status=RequirementStatus.MISSING,
                evidence_quote=None,
                evidence_status=EvidenceStatus.NOT_APPLICABLE,
                evidence_items=[],
                evidence_note=self.item.evidence_note,
                change_status=self.item.change_status,
                decision_owner=self.item.decision_owner,
                parent_requirement_id=self.item.parent_requirement_id,
                subfacet_key=self.item.subfacet_key,
            )

        return RequirementItem(
            id=self.item.id,
            title=self.item.title,
            description=self.item.description,
            status=self.target_status,
            evidence_quote=self.item.evidence_quote,
            evidence_status=self.item.evidence_status,
            evidence_items=list(self.item.evidence_items),
            evidence_note=self.item.evidence_note,
            impact_level=None
            if self.target_status == RequirementStatus.CONFIRMED
            else self.item.impact_level,
            impact_reason=None
            if self.target_status == RequirementStatus.CONFIRMED
            else self.item.impact_reason,
            risk_if_unresolved=None
            if self.target_status == RequirementStatus.CONFIRMED
            else self.item.risk_if_unresolved,
            change_status=self.item.change_status,
            decision_owner=self.item.decision_owner,
            parent_requirement_id=self.item.parent_requirement_id,
            subfacet_key=self.item.subfacet_key,
        )


class ClarificationQuestion(BaseModel):
    """Client-facing clarification question linked to an UNCLEAR or MISSING item."""

    model_config = ConfigDict(extra="forbid")

    id: str
    question: str
    target_item_id: str
    target_status: Literal[RequirementStatus.UNCLEAR, RequirementStatus.MISSING]
    rationale: str | None = None
    linked_conflict_id: str | None = None
    impact_level: ImpactLevel | None = None
    impact_score: int | None = Field(default=None, ge=0)
    impact_reason: str | None = None
    risk_if_unresolved: str | None = None

    @field_validator("id", "question", "target_item_id")
    @classmethod
    def validate_non_blank_fields(cls, value: str, info) -> str:
        return _require_non_blank(value, info.field_name)

    @field_validator("linked_conflict_id")
    @classmethod
    def validate_linked_conflict_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _require_non_blank(value, "linked_conflict_id")

    @field_validator("impact_reason", "risk_if_unresolved")
    @classmethod
    def validate_optional_question_priority_text(cls, value: str | None, info) -> str | None:
        if value is None:
            return None
        return _require_non_blank(value, info.field_name)


class ConflictItem(BaseModel):
    """Verified contradiction, conditional overlap, or possible conflict between passages."""

    model_config = ConfigDict(extra="forbid")

    conflict_id: str
    title: str
    involved_requirement_ids: list[str] = Field(default_factory=list)
    relationship: ConflictRelationship
    explanation: str
    evidence_items: list[EvidenceItem]
    resolution_status: ConflictResolutionStatus
    linked_question_id: str | None = None
    impact_level: ImpactLevel | None = None

    @field_validator("conflict_id", "title", "explanation")
    @classmethod
    def validate_non_blank_fields(cls, value: str, info) -> str:
        return _require_non_blank(value, info.field_name)

    @field_validator("linked_question_id")
    @classmethod
    def validate_linked_question_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _require_non_blank(value, "linked_question_id")

    @field_validator("involved_requirement_ids")
    @classmethod
    def validate_involved_requirement_ids(cls, values: list[str]) -> list[str]:
        return [_require_non_blank(item, "involved_requirement_ids") for item in values]

    @model_validator(mode="after")
    def enforce_conflict_evidence_invariants(self) -> "ConflictItem":
        if len(self.evidence_items) < 2:
            raise ValueError("ConflictItem must include at least two verified evidence items.")
        if any(
            ev.verification_status != EvidenceStatus.VERIFIED
            for ev in self.evidence_items
        ):
            raise ValueError("ConflictItem.evidence_items may contain only VERIFIED evidence items.")
        return self


class DeliverableItem(BaseModel):
    """Actionable deliverable derived strictly from a confirmed requirement."""

    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    description: str
    source_requirement_id: str
    completed: bool = False

    @field_validator("id", "title", "description", "source_requirement_id")
    @classmethod
    def validate_non_blank_fields(cls, value: str, info) -> str:
        return _require_non_blank(value, info.field_name)


class ProjectBrief(BaseModel):
    """Confirmed-only structured project brief with explicit unresolved markers."""

    model_config = ConfigDict(extra="forbid")

    summary: str
    confirmed_scope: list[str] = Field(default_factory=list)
    superseded_scope: list[str] = Field(default_factory=list)
    unresolved_decisions: list[str] = Field(default_factory=list)
    future_phase_scope: list[str] = Field(default_factory=list)
    client_clarification_questions: list[str] = Field(default_factory=list)
    developer_notes: list[str] = Field(default_factory=list)
    deliverables: list[DeliverableItem] = Field(default_factory=list)
    rendered_markdown: str

    @field_validator("summary", "rendered_markdown")
    @classmethod
    def validate_text_fields(cls, value: str, info) -> str:
        return _require_non_blank(value, info.field_name)


class PrioritizedDecision(BaseModel):
    """Ranked unresolved decision with deterministic impact rationale and risk."""

    model_config = ConfigDict(extra="forbid")

    decision_id: str
    rank: int = Field(ge=1)
    priority: ImpactLevel
    score: int = Field(ge=0)
    factor_scores: ImpactFactorScores
    title: str
    target_type: Literal["REQUIREMENT", "CONFLICT"]
    target_status: RequirementStatus | ConflictResolutionStatus
    related_requirement_id: str | None = None
    related_conflict_id: str | None = None
    linked_question_id: str | None = None
    dimension_id: str | None = None
    reason: str
    risk_if_unresolved: str
    dependency_notes: list[str] = Field(default_factory=list)
    decision_owner: DecisionOwner | None = None

    @field_validator("decision_id", "title", "reason", "risk_if_unresolved")
    @classmethod
    def validate_non_blank_required(cls, value: str, info) -> str:
        return _require_non_blank(value, info.field_name)

    @field_validator(
        "related_requirement_id",
        "related_conflict_id",
        "linked_question_id",
        "dimension_id",
    )
    @classmethod
    def validate_optional_ids(cls, value: str | None, info) -> str | None:
        if value is None:
            return None
        return _require_non_blank(value, info.field_name)

    @field_validator("dependency_notes")
    @classmethod
    def validate_dependency_notes(cls, values: list[str]) -> list[str]:
        return [_require_non_blank(item, "dependency_notes") for item in values]

    @model_validator(mode="after")
    def enforce_unresolved_target_invariants(self) -> "PrioritizedDecision":
        if self.target_status == RequirementStatus.CONFIRMED:
            raise ValueError("Confirmed requirements must not appear in PrioritizedDecision.")
        if self.target_status == ConflictResolutionStatus.RESOLVED:
            raise ValueError("Resolved conflicts must not appear in PrioritizedDecision.")

        if self.target_type == "REQUIREMENT":
            if not isinstance(self.target_status, RequirementStatus):
                raise ValueError(
                    "PrioritizedDecision with target_type='REQUIREMENT' must use RequirementStatus."
                )
            if self.related_requirement_id is None:
                raise ValueError(
                    "PrioritizedDecision with target_type='REQUIREMENT' must set related_requirement_id."
                )
        elif self.target_type == "CONFLICT":
            if not isinstance(self.target_status, ConflictResolutionStatus):
                raise ValueError(
                    "PrioritizedDecision with target_type='CONFLICT' must use ConflictResolutionStatus."
                )
            if self.related_conflict_id is None:
                raise ValueError(
                    "PrioritizedDecision with target_type='CONFLICT' must set related_conflict_id."
                )

        return self


class QuestionResolutionRecord(BaseModel):
    """Latest-stage resolution record for a single prior clarification question."""

    model_config = ConfigDict(extra="forbid")

    question_id: str
    previous_question: str
    target_item_id: str
    resolution_status: ClarificationResolutionStatus
    evidence_items: list[EvidenceItem] = Field(default_factory=list)
    explanation: str

    @field_validator("question_id", "previous_question", "target_item_id", "explanation")
    @classmethod
    def validate_required_fields(cls, value: str, info) -> str:
        return _require_non_blank(value, info.field_name)

    @model_validator(mode="after")
    def enforce_verified_evidence(self) -> "QuestionResolutionRecord":
        if any(ev.verification_status != EvidenceStatus.VERIFIED for ev in self.evidence_items):
            raise ValueError("QuestionResolutionRecord.evidence_items may contain only VERIFIED items.")
        return self


class RequirementChangeRecord(BaseModel):
    """Concise diff record describing how a requirement changed at the latest clarification stage."""

    model_config = ConfigDict(extra="forbid")

    requirement_id: str
    title: str
    change_status: RequirementChangeStatus
    previous_status: RequirementStatus | None = None
    current_status: RequirementStatus | None = None
    summary: str

    @field_validator("requirement_id", "title", "summary")
    @classmethod
    def validate_required_fields(cls, value: str, info) -> str:
        return _require_non_blank(value, info.field_name)


class ClarificationSummary(BaseModel):
    """Concise summary of the latest-stage clarification reconciliation without chat-history logs."""

    model_config = ConfigDict(extra="forbid")

    answered_count: int = Field(ge=0)
    partially_answered_count: int = Field(ge=0)
    unanswered_count: int = Field(ge=0)
    superseded_count: int = Field(ge=0)
    new_requirements: list[str] = Field(default_factory=list)
    changed_requirements: list[str] = Field(default_factory=list)
    superseded_requirements: list[str] = Field(default_factory=list)
    question_resolutions: list[QuestionResolutionRecord] = Field(default_factory=list)
    requirement_changes: list[RequirementChangeRecord] = Field(default_factory=list)
    concise_summary: str

    @field_validator("concise_summary")
    @classmethod
    def validate_concise_summary(cls, value: str) -> str:
        return _require_non_blank(value, "concise_summary")

    @field_validator("new_requirements", "changed_requirements", "superseded_requirements")
    @classmethod
    def validate_requirement_labels(cls, values: list[str], info) -> list[str]:
        return [_require_non_blank(item, info.field_name) for item in values]


class AnalysisResponse(BaseModel):
    """Complete Round 2/3 analysis payload returned to the client workspace."""

    model_config = ConfigDict(extra="forbid")

    original_request: str
    requirements: list[RequirementItem] = Field(default_factory=list)
    clarification_questions: list[ClarificationQuestion] = Field(default_factory=list)
    conflicts: list[ConflictItem] = Field(default_factory=list)
    prioritized_decisions: list[PrioritizedDecision] = Field(default_factory=list)
    project_brief: ProjectBrief
    warnings: list[str] = Field(default_factory=list)
    latest_clarification_response: str | None = None
    clarification_summary: ClarificationSummary | None = None

    @field_validator("latest_clarification_response")
    @classmethod
    def validate_optional_clarification_response(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_clarification_text(value, "latest_clarification_response")

    @model_validator(mode="after")
    def enforce_cross_references(self) -> "AnalysisResponse":
        items_by_id = {item.id: item for item in self.requirements}
        if len(items_by_id) != len(self.requirements):
            raise ValueError("Requirement item IDs must be unique.")

        conflicts_by_id: dict[str, ConflictItem] = {}
        for conflict in self.conflicts:
            if conflict.conflict_id in conflicts_by_id:
                raise ValueError(f"ConflictItem IDs must be unique: duplicate '{conflict.conflict_id}'.")
            conflicts_by_id[conflict.conflict_id] = conflict

        questions_by_id: dict[str, ClarificationQuestion] = {}
        for question in self.clarification_questions:
            target = items_by_id.get(question.target_item_id)
            if target is None:
                raise ValueError(
                    f"ClarificationQuestion '{question.id}' references unknown item '{question.target_item_id}'."
                )
            if target.status != question.target_status:
                raise ValueError(
                    f"ClarificationQuestion '{question.id}' target_status '{question.target_status}' "
                    f"does not match requirement status '{target.status}'."
                )
            if question.linked_conflict_id is not None and question.linked_conflict_id not in conflicts_by_id:
                raise ValueError(
                    f"ClarificationQuestion '{question.id}' references unknown conflict '{question.linked_conflict_id}'."
                )
            questions_by_id[question.id] = question

        for conflict in self.conflicts:
            for req_id in conflict.involved_requirement_ids:
                involved_req = items_by_id.get(req_id)
                if involved_req is None:
                    raise ValueError(
                        f"ConflictItem '{conflict.conflict_id}' references unknown requirement '{req_id}'."
                    )
                if involved_req.status == RequirementStatus.MISSING:
                    raise ValueError(
                        f"ConflictItem '{conflict.conflict_id}' cannot involve MISSING requirement '{req_id}'."
                    )
            if conflict.linked_question_id is not None:
                linked_q = questions_by_id.get(conflict.linked_question_id)
                if linked_q is None:
                    raise ValueError(
                        f"ConflictItem '{conflict.conflict_id}' references unknown question '{conflict.linked_question_id}'."
                    )
                if (
                    linked_q.linked_conflict_id is not None
                    and linked_q.linked_conflict_id != conflict.conflict_id
                ):
                    raise ValueError(
                        f"ConflictItem '{conflict.conflict_id}' linked_question_id '{conflict.linked_question_id}' "
                        f"conflicts with question.linked_conflict_id '{linked_q.linked_conflict_id}'."
                    )

        for question in self.clarification_questions:
            if question.linked_conflict_id is not None:
                linked_conflict = conflicts_by_id[question.linked_conflict_id]
                if (
                    linked_conflict.linked_question_id is not None
                    and linked_conflict.linked_question_id != question.id
                ):
                    raise ValueError(
                        f"ClarificationQuestion '{question.id}' linked_conflict_id '{question.linked_conflict_id}' "
                        f"conflicts with conflict.linked_question_id '{linked_conflict.linked_question_id}'."
                    )

        for deliverable in self.project_brief.deliverables:
            source = items_by_id.get(deliverable.source_requirement_id)
            if source is None:
                raise ValueError(
                    f"DeliverableItem '{deliverable.id}' references unknown requirement '{deliverable.source_requirement_id}'."
                )
            if source.status != RequirementStatus.CONFIRMED:
                raise ValueError(
                    f"DeliverableItem '{deliverable.id}' must reference a CONFIRMED requirement."
                )

        decisions_by_id: dict[str, PrioritizedDecision] = {}
        for expected_rank, decision in enumerate(self.prioritized_decisions, start=1):
            if decision.decision_id in decisions_by_id:
                raise ValueError(
                    f"PrioritizedDecision IDs must be unique: duplicate '{decision.decision_id}'."
                )
            decisions_by_id[decision.decision_id] = decision
            if decision.rank != expected_rank:
                raise ValueError(
                    f"PrioritizedDecision '{decision.decision_id}' rank {decision.rank} "
                    f"must be monotonic (expected {expected_rank})."
                )
            if decision.related_requirement_id is not None:
                linked_req = items_by_id.get(decision.related_requirement_id)
                if linked_req is None:
                    raise ValueError(
                        f"PrioritizedDecision '{decision.decision_id}' references unknown requirement "
                        f"'{decision.related_requirement_id}'."
                    )
                if linked_req.status == RequirementStatus.CONFIRMED:
                    raise ValueError(
                        f"PrioritizedDecision '{decision.decision_id}' cannot reference CONFIRMED requirement "
                        f"'{decision.related_requirement_id}'."
                    )
                if (
                    decision.target_type == "REQUIREMENT"
                    and decision.target_status != linked_req.status
                ):
                    raise ValueError(
                        f"PrioritizedDecision '{decision.decision_id}' target_status '{decision.target_status}' "
                        f"does not match requirement status '{linked_req.status}'."
                    )
            if decision.related_conflict_id is not None:
                linked_conf = conflicts_by_id.get(decision.related_conflict_id)
                if linked_conf is None:
                    raise ValueError(
                        f"PrioritizedDecision '{decision.decision_id}' references unknown conflict "
                        f"'{decision.related_conflict_id}'."
                    )
                if linked_conf.resolution_status == ConflictResolutionStatus.RESOLVED:
                    raise ValueError(
                        f"PrioritizedDecision '{decision.decision_id}' cannot reference RESOLVED conflict "
                        f"'{decision.related_conflict_id}'."
                    )
                if (
                    decision.target_type == "CONFLICT"
                    and decision.target_status != linked_conf.resolution_status
                ):
                    raise ValueError(
                        f"PrioritizedDecision '{decision.decision_id}' target_status '{decision.target_status}' "
                        f"does not match conflict resolution_status '{linked_conf.resolution_status}'."
                    )
            if (
                decision.linked_question_id is not None
                and decision.linked_question_id not in questions_by_id
            ):
                raise ValueError(
                    f"PrioritizedDecision '{decision.decision_id}' references unknown question "
                    f"'{decision.linked_question_id}'."
                )

        return self


class ClarifyRequest(BaseModel):
    """Stateless latest-stage clarification reconciliation request (no conversation transcript archive)."""

    model_config = ConfigDict(extra="forbid")

    original_request: str
    latest_clarification_response: str
    previous_analysis: AnalysisResponse

    @field_validator("original_request")
    @classmethod
    def validate_original_request(cls, value: str) -> str:
        return _validate_full_request_text(value, "original_request")

    @field_validator("latest_clarification_response")
    @classmethod
    def validate_latest_clarification_response(cls, value: str) -> str:
        return _validate_clarification_text(value, "latest_clarification_response")

    @model_validator(mode="after")
    def enforce_baseline_match(self) -> "ClarifyRequest":
        if self.previous_analysis.original_request != self.original_request:
            raise ValueError(
                "original_request must match previous_analysis.original_request."
            )
        return self


class ReclassifyApiRequest(BaseModel):
    """Stateless human requirement reclassification request against the active analysis snapshot."""

    model_config = ConfigDict(extra="forbid")

    original_request: str
    latest_clarification_response: str | None = None
    current_analysis: AnalysisResponse
    requirement_id: str
    target_status: RequirementStatus

    @field_validator("original_request")
    @classmethod
    def validate_original_request(cls, value: str) -> str:
        return _validate_full_request_text(value, "original_request")

    @field_validator("latest_clarification_response")
    @classmethod
    def validate_optional_latest_clarification(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_clarification_text(value, "latest_clarification_response")

    @field_validator("requirement_id")
    @classmethod
    def validate_requirement_id(cls, value: str) -> str:
        return _require_non_blank(value, "requirement_id")

    @model_validator(mode="after")
    def enforce_baseline_match(self) -> "ReclassifyApiRequest":
        if self.current_analysis.original_request != self.original_request:
            raise ValueError(
                "original_request must match current_analysis.original_request."
            )
        return self


class HealthResponse(BaseModel):
    """Health check response payload."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ok"]
    app_name: str
    environment: str


class ErrorResponse(BaseModel):
    """Structured API error response without internal stack traces."""

    model_config = ConfigDict(extra="forbid")

    error_code: str
    message: str
    details: list[str] = Field(default_factory=list)


class ExtractedRequirementCandidate(BaseModel):
    """Untrusted candidate requirement prior to deterministic evidence verification."""

    model_config = ConfigDict(extra="ignore")

    id: str = ""
    title: str
    description: str
    proposed_status: RequirementStatus
    evidence_quote: str | None = None
    evidence_quotes: list[str] = Field(default_factory=list)
    category: str | None = None

    @field_validator("evidence_quotes", mode="before")
    @classmethod
    def normalize_evidence_quotes(cls, value: object) -> object:
        if value is None:
            return []
        if isinstance(value, list):
            return [item for item in value if isinstance(item, str)]
        return value

    @field_validator("title", "description")
    @classmethod
    def validate_required_text(cls, value: str, info) -> str:
        return _require_non_blank(value, info.field_name)


class ExtractedClarificationCandidate(BaseModel):
    """Untrusted candidate clarification question prior to cross-reference validation."""

    model_config = ConfigDict(extra="ignore")

    id: str = ""
    question: str
    target_item_id: str = ""
    rationale: str | None = None

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str, info) -> str:
        return _require_non_blank(value, info.field_name)


class ExtractedConflictEvidenceCandidate(BaseModel):
    """Untrusted supporting passage proposed inside a candidate conflict."""

    model_config = ConfigDict(extra="ignore")

    source_id: str = EvidenceSourceId.ORIGINAL_REQUEST.value
    quote: str

    @field_validator("source_id", mode="before")
    @classmethod
    def normalize_source_id(cls, value: object) -> str:
        if isinstance(value, str) and value.strip():
            return value.strip()
        return EvidenceSourceId.ORIGINAL_REQUEST.value


class ExtractedConflictCandidate(BaseModel):
    """Untrusted candidate conflict prior to deterministic passage & rule verification."""

    model_config = ConfigDict(extra="ignore")

    id: str = ""
    title: str
    involved_requirement_ids: list[str] = Field(default_factory=list)
    proposed_relationship: ConflictRelationship
    explanation: str
    evidence_passages: list[ExtractedConflictEvidenceCandidate] = Field(default_factory=list)
    clarification_question: str | None = None

    @field_validator("involved_requirement_ids", mode="before")
    @classmethod
    def normalize_involved_ids(cls, value: object) -> object:
        if value is None:
            return []
        if isinstance(value, list):
            return [item for item in value if isinstance(item, str) and item.strip()]
        return value

    @field_validator("evidence_passages", mode="before")
    @classmethod
    def normalize_evidence_passages(cls, value: object) -> object:
        if value is None:
            return []
        return value

    @field_validator("title", "explanation")
    @classmethod
    def validate_required_text(cls, value: str, info) -> str:
        return _require_non_blank(value, info.field_name)


class ExtractedAnalysisPayload(BaseModel):
    """Untrusted extraction container accepted by deterministic verification services."""

    model_config = ConfigDict(extra="ignore")

    requirements: list[ExtractedRequirementCandidate] = Field(default_factory=list)
    clarification_questions: list[ExtractedClarificationCandidate] = Field(default_factory=list)
    conflicts: list[ExtractedConflictCandidate] = Field(default_factory=list)

    @field_validator("conflicts", mode="before")
    @classmethod
    def normalize_conflicts(cls, value: object) -> object:
        if value is None:
            return []
        return value


class ExtractedSourceEvidenceCandidate(BaseModel):
    """Untrusted source-tagged supporting passage proposed by clarification extraction."""

    model_config = ConfigDict(extra="ignore")

    source_id: str = EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value
    quote: str

    @field_validator("source_id", mode="before")
    @classmethod
    def normalize_source_id(cls, value: object) -> str:
        if isinstance(value, str) and value.strip():
            return value.strip()
        return EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value


class ExtractedClarificationRequirementCandidate(ExtractedRequirementCandidate):
    """Untrusted requirement update or addition extracted during clarification reconciliation."""

    source_id: str = EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value
    evidence_passages: list[ExtractedSourceEvidenceCandidate] = Field(default_factory=list)
    proposed_change_status: RequirementChangeStatus | None = None
    replaces_requirement_id: str | None = None

    @field_validator("source_id", mode="before")
    @classmethod
    def normalize_source_id(cls, value: object) -> str:
        if isinstance(value, str) and value.strip():
            return value.strip()
        return EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value

    @field_validator("evidence_passages", mode="before")
    @classmethod
    def normalize_evidence_passages(cls, value: object) -> object:
        if value is None:
            return []
        return value


class ExtractedClarificationUpdateCandidate(BaseModel):
    """Untrusted candidate update proposing resolution status for an existing question."""

    model_config = ConfigDict(extra="ignore")

    previous_question_id: str = ""
    target_item_id: str = ""
    proposed_resolution: ClarificationResolutionStatus
    evidence_quote: str | None = None
    explanation: str = ""


class ExtractedClarificationPayload(BaseModel):
    """Untrusted clarification extraction container prior to deterministic verification."""

    model_config = ConfigDict(extra="ignore")

    requirements: list[ExtractedClarificationRequirementCandidate] = Field(default_factory=list)
    question_updates: list[ExtractedClarificationUpdateCandidate] = Field(default_factory=list)
    clarification_questions: list[ExtractedClarificationCandidate] = Field(default_factory=list)
    conflicts: list[ExtractedConflictCandidate] = Field(default_factory=list)

    @field_validator("question_updates", "conflicts", mode="before")
    @classmethod
    def normalize_optional_lists(cls, value: object) -> object:
        if value is None:
            return []
        return value
