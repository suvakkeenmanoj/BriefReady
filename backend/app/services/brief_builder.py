"""Deterministic Round 2 assembly for brief, deliverables, and clarification questions."""

from collections.abc import Mapping, Sequence
import re

from app.schemas.brief import (
    AnalysisRequest,
    AnalysisResponse,
    ClarificationQuestion,
    ConflictItem,
    ConflictResolutionStatus,
    DeliverableItem,
    EvidenceSourceId,
    EvidenceStatus,
    ExtractedAnalysisPayload,
    ExtractedClarificationCandidate,
    ProjectBrief,
    RequirementItem,
    RequirementStatus,
)
from app.services.completeness import (
    infer_requirement_subfacet,
    resolved_confirmed_subfacets,
)
from app.services.conflict_analyzer import analyze_conflicts
from app.services.evidence_verifier import OUT_OF_CURRENT_SCOPE_RE, verify_requirements

_WHITESPACE_RE = re.compile(r"\s+")

_BUDGET_CATEGORY = "budget"
_TIMELINE_CATEGORY = "timeline_constraints"

_FEATURE_NOUN_GUARD_RE = re.compile(
    r"\b(app|application|website|site|store|storefront|portal|dashboard|panel|platform|"
    r"cart|checkout|payment|payments|tracking|tracker|calculator|module|workflow|feature|"
    r"filter|filtering|booking|appointment|integration|api|catalog|inventory|chat|cms)\b",
    re.IGNORECASE,
)

_BUDGET_CONSTRAINT_TITLE_RE = re.compile(
    r"\b("
    r"(?:fixed|total|project|development|target|allocated|overall|maximum|estimated)\s+budget"
    r"(?:\s+(?:limit|cap|range|allocation|constraint))?"
    r"|budget\s+(?:limit|cap|range|allocation|constraint|ceiling)"
    r"|pricing\s+limit|cost\s+cap|funding\s+limit"
    r")\b",
    re.IGNORECASE,
)

_BUDGET_CONSTRAINT_TEXT_RE = re.compile(
    r"\b("
    r"(?:our|the)\s+(?:total\s+|development\s+|project\s+|overall\s+|fixed\s+)?budget\s+"
    r"(?:is|will\s+be|stands\s+at|around|up\s+to)"
    r"|budget\s+(?:is|of|limit|cap)\s*(?::|is)?\s*"
    r"(?:₹|\$|€|£|rs\.?|inr|usd|eur|gbp|\d|"
    r"one|two|three|four|five|six|seven|eight|nine|ten|twenty|thirty|forty|fifty|"
    r"sixty|seventy|eighty|ninety|hundred|thousand|lakh|lakhs|crore|crores|million)"
    r"|fixed[- ]price\s+budget"
    r")\b",
    re.IGNORECASE,
)

_TIMELINE_CONSTRAINT_TITLE_RE = re.compile(
    r"\b("
    r"project\s+(?:delivery\s+)?schedule"
    r"|target\s+(?:launch|completion|delivery)\s*(?:date|timeline|schedule)?"
    r"|launch\s+(?:timeline|deadline|date)"
    r"|completion\s+(?:timeline|deadline|date)"
    r"|(?:project|agreed|delivery)\s+timeline"
    r")\b",
    re.IGNORECASE,
)

_TIMELINE_CONSTRAINT_TEXT_RE = re.compile(
    r"\b("
    r"(?:complete|deliver|launch|finish)\s+(?:the\s+)?(?:website|site|app|application|project|mvp|platform)\s+"
    r"(?:within|in)\s+\d+\s+(?:days?|weeks?|months?)"
    r"|(?:within|in)\s+\d+\s+(?:days?|weeks?|months?)"
    r"|project\s+deadline\s*(?:is|:)"
    r")\b",
    re.IGNORECASE,
)

_EXISTING_OWNERSHIP_PRECONDITION_RE = re.compile(
    r"\b("
    r"(?:existing|registered)\s+(?:domain(?:\s+ownership)?|infrastructure|hosting|server|servers|"
    r"cloud\s+(?:account|setup|infrastructure)|aws|gcp|azure)"
    r"|domain\s+(?:name\s+)?(?:already\s+owned|ownership)"
    r"|(?:already\s+)?(?:own(?:s|ed)?|have|has|registered|purchased|provisioned|hosted\s+on)\s+"
    r"(?:(?:a|an|our|the|existing|registered|active|live|dedicated)\s+)*"
    r"(?:domain(?:\s+name)?|hosting|server|servers|infrastructure|aws|gcp|azure|cloud)"
    r")\b",
    re.IGNORECASE,
)

_NEGATED_TITLE_EXCLUSION_RE = re.compile(
    r"(?:"
    r"^\s*(?:no|exclude[sd]?|excluding|without|omit(?:ted)?|out\s+of\s+scope)\b"
    r"|\b(?:not\s+(?:required|needed|included|applicable)|excluded(?:\s+from\s+(?:current\s+)?scope)?)\b"
    r")",
    re.IGNORECASE,
)

_PAYMENT_EXCLUSION_IN_ITEM_RE = re.compile(
    r"(?:"
    r"\b(?:does|do|will)\s+not\s+(?:require|need|include|support)\s+"
    r"(?:any\s+)?(?:(?:online|digital|card|upi|electronic)\s+){0,3}"
    r"(?:payments?|checkout|billing|subscriptions?|upi|stripe|razorpay|paypal)\b"
    r"|\b(?:(?:online|digital)\s+payments?|payments?|checkout|billing)\s+"
    r"(?:is|are|will\s+not\s+be)\s+(?:not\s+(?:required|needed|included|applicable)|excluded)\b"
    r"|\bno\s+(?:online\s+)?payments?\b(?!\s+(?:fee|fees|limit|cap|page|step))"
    r")",
    re.IGNORECASE,
)

_DELIVERY_EXCLUSION_IN_ITEM_RE = re.compile(
    r"(?:"
    r"\b(?:does|do|will)\s+not\s+(?:require|need|include|support)\s+"
    r"(?:any\s+)?(?:(?:physical|product|international|courier)\s+){0,3}"
    r"(?:deliver(?:y|ies)|shipping|fulfil?lment|courier)\b"
    r"|\b(?:(?:physical\s+(?:product\s+)?)?delivery|shipping|fulfil?lment|courier)\s+"
    r"(?:is|are|will\s+not\s+be)\s+(?:not\s+(?:required|needed|included|applicable)|excluded)\b"
    r"|\bno\s+(?:physical\s+(?:product\s+)?)?delivery\b"
    r"|\bno\s+shipping\b(?!\s+(?:address|fee|fees|charge|charges|cost|costs|zone|zones|option|options|method|methods))"
    r")",
    re.IGNORECASE,
)

_ANALYTICS_EXCLUSION_IN_ITEM_RE = re.compile(
    r"(?:"
    r"\b(?:does|do|will)\s+not\s+(?:require|need|include|support)\s+(?:any\s+)?(?:google\s+)?analytics\b"
    r"|\b(?:google\s+)?analytics\s+(?:is|are|will\s+not\s+be)\s+(?:not\s+(?:required|needed|included|applicable)|excluded)\b"
    r"|\bno\s+(?:google\s+)?analytics\b"
    r")",
    re.IGNORECASE,
)

_PAYMENT_TITLE_RE = re.compile(
    r"\b(?:payment|payments|checkout|billing|pay|upi|stripe|razorpay|paypal|invoic\w*)\b",
    re.IGNORECASE,
)

_DELIVERY_TITLE_RE = re.compile(
    r"\b(?:shipping|delivery|fulfil?lment|courier|dispatch)\b",
    re.IGNORECASE,
)

_ANALYTICS_TITLE_RE = re.compile(
    r"\b(?:analytics|tracking)\b",
    re.IGNORECASE,
)

_SCOPE_CONSTRAINT_TITLE_RE = re.compile(
    r"\b(?:scope|exclusion|constraint|rule|policy)\b",
    re.IGNORECASE,
)


def _item_evidence_text(item: RequirementItem) -> str:
    """Collect unique quote strings from legacy evidence_quote and multi-passage evidence_items."""
    quotes = [q for q in (item.evidence_quote, *(ev.quote for ev in item.evidence_items)) if q]
    return " ".join(dict.fromkeys(quotes))


def _combined_item_text(item: RequirementItem) -> str:
    return f"{item.title} {item.description} {_item_evidence_text(item)}"


def _is_explicitly_out_of_current_scope(item: RequirementItem) -> bool:
    return bool(OUT_OF_CURRENT_SCOPE_RE.search(_combined_item_text(item)))

_INTERNAL_INFRA_CONSTRAINT_RE = re.compile(
    r"(?:"
    r"\b(?:runs?|hosted|deployed|operating|operates?)\s+(?:strictly|exclusively|only|currently)?\s*"
    r"(?:on|within|in)\s+(?:our|the|an|client(?:'s)?)\s+"
    r"(?:existing\s+|internal\s+|private\s+|on[- ]premise\s+)?"
    r"(?:azure|aws|gcp|kubernetes|k8s|cloud|server|servers|infrastructure|cluster|vpc|network)\b"
    r"|\b(?:existing|internal|client[- ]owned)\s+"
    r"(?:azure|aws|gcp|kubernetes|k8s|cloud\s+(?:environment|cluster|infrastructure)|infrastructure)\b"
    r")",
    re.IGNORECASE,
)

_EXPLICIT_INFRA_BUILD_VERB_RE = re.compile(
    r"\b(?:setup|set\s+up|configure|configuration|provision(?:ing)?|build|create|migrate|migration|ci/cd|pipeline)\b",
    re.IGNORECASE,
)

_HOSTING_CONSTRAINT_TITLE_RE = re.compile(
    r"\b(?:hosting(?:\s+environment)?|infrastructure|deployment\s+environment|cloud\s+environment|environment)\b",
    re.IGNORECASE,
)

_CAPACITY_CONSTRAINT_TITLE_RE = re.compile(
    r"\b(?:(?:initial|user|employee|staff|member|concurrent)\s+){1,2}capacity\b",
    re.IGNORECASE,
)

_CAPACITY_CONSTRAINT_TEXT_RE = re.compile(
    r"\b(?:must\s+|should\s+)?(?:initially\s+)?(?:support|handle|serve|accommodate)\s+"
    r"(?:up\s+to\s+|at\s+least\s+)?\d[\d,]*\+?\s+"
    r"(?:employees?|users?|staff|members?|customers?|patients?|concurrent\s+users?)(?:\s+initially)?\b",
    re.IGNORECASE,
)

_BUILDABLE_CAPACITY_FEATURE_TITLE_RE = re.compile(
    r"\b(?:dashboard|portal|management|directory|tracking|tracker|workflow|module|"
    r"report|reporting|onboarding|billing|booking|chat|cart|checkout|admin)\b",
    re.IGNORECASE,
)

_TECH_PREFERENCE_CONSTRAINT_RE = re.compile(
    r"\b("
    r"preferred\s+tech(?:nology|nologies)?(?:\s+stack)?"
    r"|tech(?:nology)?\s+stack(?:\s+(?:preference|constraint|choice))?"
    r"|framework\s+preference|stack\s+constraint|platform\s+preference"
    r"|must\s+use\s+[a-z0-9.+#-]+"
    r")\b",
    re.IGNORECASE,
)


_STOPWORDS = frozenset(
    {
        "what",
        "which",
        "when",
        "where",
        "who",
        "how",
        "is",
        "are",
        "be",
        "should",
        "will",
        "would",
        "can",
        "could",
        "do",
        "does",
        "did",
        "the",
        "a",
        "an",
        "for",
        "of",
        "to",
        "in",
        "on",
        "with",
        "and",
        "or",
        "this",
        "that",
        "these",
        "those",
        "your",
        "you",
        "we",
        "our",
        "project",
        "please",
        "clarify",
        "specify",
        "define",
        "needed",
        "required",
        "expected",
        "have",
        "has",
        "been",
        "any",
        "there",
        "about",
        "into",
        "mind",
        "preferred",
        "target",
    }
)

_TOKEN_STEM_MAP = {
    "payments": "payment",
    "methods": "method",
    "gateways": "gateway",
    "providers": "provider",
    "budgets": "budget",
    "costs": "cost",
    "prices": "price",
    "pricing": "price",
    "timelines": "timeline",
    "deadlines": "deadline",
    "dates": "date",
    "schedules": "schedule",
    "milestones": "milestone",
    "hosts": "host",
    "hosting": "host",
    "servers": "server",
    "platforms": "platform",
    "roles": "role",
    "permissions": "permission",
    "accounts": "account",
    "users": "user",
    "deliveries": "delivery",
    "charges": "charge",
    "fees": "fee",
    "zones": "zone",
    "options": "option",
    "rules": "rule",
    "styles": "style",
    "colors": "color",
    "devices": "device",
    "integrations": "integration",
    "services": "service",
    "notifications": "notification",
    "updates": "update",
    "requirements": "requirement",
}

_SUBFACET_INTENT_TOKENS: dict[str, frozenset[str]] = {
    "budget": frozenset({"budget", "cost", "price", "spend", "funding", "retainer", "cap"}),
    "timeline_constraints": frozenset({"timeline", "deadline", "launch", "release", "date", "schedule", "milestone"}),
    "payments": frozenset({"payment", "gateway", "method", "checkout", "billing", "provider"}),
    "infrastructure_hosting": frozenset({"host", "server", "cloud", "deploy", "deployment", "platform"}),
    "maintenance_support": frozenset({"maintenance", "support", "sla", "retainer", "ownership", "owner", "update"}),
    "acceptance_criteria": frozenset({"acceptance", "sign", "done", "criteria", "uat", "metric"}),
}


def _normalize_question_key(text: str) -> str:
    """Normalize question wording to detect duplicate or near-identical questions."""
    collapsed = _WHITESPACE_RE.sub(" ", text.strip().casefold())
    return collapsed.rstrip("?.!")


def _question_content_tokens(text: str) -> frozenset[str]:
    raw_tokens = re.findall(r"[a-z0-9]+", text.casefold())
    normalized: set[str] = set()
    for tok in raw_tokens:
        if tok in _STOPWORDS or len(tok) <= 1:
            continue
        normalized.add(_TOKEN_STEM_MAP.get(tok, tok))
    return frozenset(normalized)


def _is_semantically_duplicate_question(
    subfacet: str | None,
    tokens: frozenset[str],
    seen_topic_tokens: Mapping[str, list[frozenset[str]]],
) -> bool:
    if not subfacet or subfacet == "functional_scope" or not tokens:
        return False
    prior_list = seen_topic_tokens.get(subfacet)
    if not prior_list:
        return False

    intent_group = _SUBFACET_INTENT_TOKENS.get(subfacet)
    has_intent = bool(intent_group and (tokens & intent_group))
    for prev in prior_list:
        if not prev:
            continue
        intersection = len(tokens & prev)
        union = len(tokens | prev)
        min_len = min(len(tokens), len(prev))
        jaccard = intersection / union if union else 0.0
        overlap = intersection / min_len if min_len else 0.0
        if jaccard >= 0.5 or overlap >= 0.5:
            return True
        if has_intent and intent_group and (prev & intent_group):
            return True
    return False


_DOWNGRADED_CONFLICT_ID_RE = re.compile(
    r"Downgraded from CONFIRMED due to [^()]*\((?P<conflict_id>[^)]+)\)",
    re.IGNORECASE,
)


def _resolve_conflict_target_map(
    requirements: Sequence[RequirementItem],
    conflicts: Sequence[ConflictItem],
    explicit_target_by_id: Mapping[str, str] | None,
) -> dict[str, str]:
    """Map unique UNCLEAR/MISSING target_item_id -> conflict_id for unresolved conflicts."""
    items_by_id = {item.id: item for item in requirements}
    target_to_conflict: dict[str, str] = {}
    assigned_conflicts: set[str] = set()
    active_conflicts = [
        c
        for c in conflicts
        if c.resolution_status
        in {ConflictResolutionStatus.UNRESOLVED, ConflictResolutionStatus.NEEDS_REVIEW}
    ]
    active_by_id = {c.conflict_id: c for c in active_conflicts}

    for conflict_id, target_id in (explicit_target_by_id or {}).items():
        if conflict_id not in active_by_id:
            continue
        target_item = items_by_id.get(target_id)
        if target_item is not None and target_item.status != RequirementStatus.CONFIRMED:
            if target_id not in target_to_conflict:
                target_to_conflict[target_id] = conflict_id
                assigned_conflicts.add(conflict_id)

    for conflict in active_conflicts:
        if conflict.conflict_id in assigned_conflicts:
            continue
        for req_id in conflict.involved_requirement_ids:
            target_item = items_by_id.get(req_id)
            if (
                target_item is not None
                and target_item.status != RequirementStatus.CONFIRMED
                and req_id not in target_to_conflict
            ):
                target_to_conflict[req_id] = conflict.conflict_id
                assigned_conflicts.add(conflict.conflict_id)
                break

    return target_to_conflict


def build_clarification_questions(
    requirements: Sequence[RequirementItem],
    candidates: Sequence[ExtractedClarificationCandidate] = (),
    id_mapping: Mapping[str, str] | None = None,
    suggested_questions: Mapping[str, tuple[str, str]] | None = None,
    category_by_id: Mapping[str, str] | None = None,
    conflicts: Sequence[ConflictItem] = (),
    conflict_target_by_id: Mapping[str, str] | None = None,
    conflict_questions: Mapping[str, tuple[str, str]] | None = None,
) -> tuple[list[ClarificationQuestion], list[str]]:
    """Link deduplicated clarification questions strictly to UNCLEAR and MISSING requirements."""
    items_by_id = {item.id: item for item in requirements}
    warnings: list[str] = []
    questions: list[ClarificationQuestion] = []
    covered_item_ids: set[str] = set()
    used_question_ids: set[str] = set()
    seen_question_keys: set[str] = set()
    seen_topic_tokens: dict[str, list[frozenset[str]]] = {}
    confirmed_subfacets = resolved_confirmed_subfacets(requirements, category_by_id)
    target_to_conflict = _resolve_conflict_target_map(
        requirements,
        conflicts,
        conflict_target_by_id,
    )
    active_conflict_ids = set(target_to_conflict.values())
    conflict_by_id = {c.conflict_id: c for c in conflicts}

    def _next_question_id(raw_id: str, fallback_index: int) -> str:
        trimmed = raw_id.strip()
        if trimmed and trimmed not in used_question_ids:
            used_question_ids.add(trimmed)
            return trimmed
        seq = fallback_index
        generated = f"q-{seq}"
        while generated in used_question_ids:
            seq += 1
            generated = f"q-{seq}"
        used_question_ids.add(generated)
        return generated

    def _is_answered_in_confirmed_state(item: RequirementItem, subfacet: str | None) -> bool:
        if item.id in target_to_conflict:
            return False
        if not subfacet or subfacet not in confirmed_subfacets:
            return False
        return (
            item.status == RequirementStatus.MISSING
            or item.evidence_status == EvidenceStatus.UNSUPPORTED
        )

    def _is_secondary_downgraded_conflict_sibling(item: RequirementItem) -> bool:
        if item.id in target_to_conflict or not item.evidence_note:
            return False
        match = _DOWNGRADED_CONFLICT_ID_RE.search(item.evidence_note)
        return bool(match and match.group("conflict_id") in active_conflict_ids)

    suggestions: dict[str, tuple[str, str]] = {
        **(suggested_questions or {}),
        **(conflict_questions or {}),
    }
    for idx, candidate in enumerate(candidates, start=1):
        raw_target = candidate.target_item_id.strip()
        resolved_target = (id_mapping or {}).get(raw_target, raw_target)
        target_item = items_by_id.get(resolved_target)

        if target_item is None:
            warnings.append(
                f"Ignored clarification question referencing unknown requirement '{raw_target}'."
            )
            continue

        if target_item.status == RequirementStatus.CONFIRMED:
            warnings.append(
                f"Ignored clarification question targeting CONFIRMED requirement '{target_item.id}'."
            )
            continue

        is_conflict_target = target_item.id in target_to_conflict
        if not is_conflict_target and _is_explicitly_out_of_current_scope(target_item):
            covered_item_ids.add(target_item.id)
            continue

        subfacet = infer_requirement_subfacet(target_item, category_by_id)
        if _is_answered_in_confirmed_state(target_item, subfacet):
            covered_item_ids.add(target_item.id)
            continue

        question_key = _normalize_question_key(candidate.question)
        if target_item.id in covered_item_ids:
            continue
        if not is_conflict_target and question_key in seen_question_keys:
            # Avoid emitting a redundant fallback when Gemini repeats the same question for an overlapping item.
            if target_item.id not in suggestions:
                covered_item_ids.add(target_item.id)
            continue

        content_tokens = _question_content_tokens(candidate.question)
        if not is_conflict_target and _is_semantically_duplicate_question(
            subfacet,
            content_tokens,
            seen_topic_tokens,
        ):
            covered_item_ids.add(target_item.id)
            continue

        question_id = _next_question_id(candidate.id, idx)
        rationale = candidate.rationale.strip() if candidate.rationale and candidate.rationale.strip() else None

        questions.append(
            ClarificationQuestion(
                id=question_id,
                question=candidate.question,
                target_item_id=target_item.id,
                target_status=target_item.status,
                rationale=rationale,
                linked_conflict_id=target_to_conflict.get(target_item.id),
            )
        )
        covered_item_ids.add(target_item.id)
        seen_question_keys.add(question_key)
        if subfacet and subfacet != "functional_scope":
            seen_topic_tokens.setdefault(subfacet, []).append(content_tokens)

    next_index = len(questions) + 1
    for item in requirements:
        if item.status == RequirementStatus.CONFIRMED or item.id in covered_item_ids:
            continue

        is_conflict_target = item.id in target_to_conflict
        if not is_conflict_target and _is_explicitly_out_of_current_scope(item):
            continue
        if _is_secondary_downgraded_conflict_sibling(item):
            covered_item_ids.add(item.id)
            continue

        subfacet = infer_requirement_subfacet(item, category_by_id)
        if _is_answered_in_confirmed_state(item, subfacet):
            covered_item_ids.add(item.id)
            continue

        linked_conflict_id = target_to_conflict.get(item.id)
        if item.id in suggestions:
            prompt, rationale = suggestions[item.id]
        elif linked_conflict_id and linked_conflict_id in conflict_by_id:
            conflict_obj = conflict_by_id[linked_conflict_id]
            prompt = f"How should conflicting requirements for '{conflict_obj.title}' be resolved?"
            rationale = conflict_obj.explanation
        elif item.status == RequirementStatus.UNCLEAR:
            prompt = f"What specific scope, constraints, or acceptance details are expected for '{item.title}'?"
            rationale = item.description
        else:
            prompt = f"How should '{item.title}' be defined for this project?"
            rationale = item.description

        question_key = _normalize_question_key(prompt)
        if not is_conflict_target and question_key in seen_question_keys:
            continue

        content_tokens = _question_content_tokens(prompt)
        if not is_conflict_target and _is_semantically_duplicate_question(
            subfacet,
            content_tokens,
            seen_topic_tokens,
        ):
            covered_item_ids.add(item.id)
            continue

        question_id = _next_question_id("", next_index)
        next_index += 1

        questions.append(
            ClarificationQuestion(
                id=question_id,
                question=prompt,
                target_item_id=item.id,
                target_status=item.status,
                rationale=rationale,
                linked_conflict_id=linked_conflict_id,
            )
        )
        covered_item_ids.add(item.id)
        seen_question_keys.add(question_key)
        if subfacet and subfacet != "functional_scope":
            seen_topic_tokens.setdefault(subfacet, []).append(content_tokens)

    return questions, warnings


def reconcile_conflict_questions(
    conflicts: Sequence[ConflictItem],
    questions: Sequence[ClarificationQuestion],
) -> list[ConflictItem]:
    """Synchronize ConflictItem.linked_question_id 1:1 from emitted ClarificationQuestions."""
    question_id_by_conflict: dict[str, str] = {}
    for question in questions:
        if (
            question.linked_conflict_id
            and question.linked_conflict_id not in question_id_by_conflict
        ):
            question_id_by_conflict[question.linked_conflict_id] = question.id

    return [
        conflict.model_copy(
            update={"linked_question_id": question_id_by_conflict.get(conflict.conflict_id)}
        )
        for conflict in conflicts
    ]


def is_deliverable_eligible(
    item: RequirementItem,
    category: str | None = None,
) -> bool:
    """Return True only when a verified CONFIRMED item is an actionable implementation deliverable."""
    evidence_text = _item_evidence_text(item)
    if (
        item.status != RequirementStatus.CONFIRMED
        or item.evidence_status != EvidenceStatus.VERIFIED
        or not evidence_text
    ):
        return False

    title = item.title.strip()
    combined = f"{title} {item.description} {evidence_text}"

    if category == _BUDGET_CATEGORY:
        return False
    if _BUDGET_CONSTRAINT_TITLE_RE.search(title) or _BUDGET_CONSTRAINT_TEXT_RE.search(combined):
        return False
    if re.fullmatch(r"budget(?:\s+allocation)?", title, re.IGNORECASE) and not re.search(
        r"\b(?:tracker|tracking|calculator|module|tool|dashboard|widget|filter)\b",
        item.description,
        re.IGNORECASE,
    ):
        return False

    if category == _TIMELINE_CATEGORY:
        return False
    if _TIMELINE_CONSTRAINT_TITLE_RE.search(title):
        return False
    if _TIMELINE_CONSTRAINT_TEXT_RE.search(combined) and not _FEATURE_NOUN_GUARD_RE.search(title):
        return False

    if _EXISTING_OWNERSHIP_PRECONDITION_RE.search(combined) and (
        title.lower().startswith("existing ")
        or not _FEATURE_NOUN_GUARD_RE.search(title)
    ):
        return False

    if _TECH_PREFERENCE_CONSTRAINT_RE.search(combined) and not _FEATURE_NOUN_GUARD_RE.search(title):
        return False

    if (
        _INTERNAL_INFRA_CONSTRAINT_RE.search(combined)
        and not _EXPLICIT_INFRA_BUILD_VERB_RE.search(title)
        and (_HOSTING_CONSTRAINT_TITLE_RE.search(title) or not _FEATURE_NOUN_GUARD_RE.search(title))
    ):
        return False

    if (
        (_CAPACITY_CONSTRAINT_TITLE_RE.search(title) or _CAPACITY_CONSTRAINT_TEXT_RE.search(combined))
        and not _BUILDABLE_CAPACITY_FEATURE_TITLE_RE.search(title)
    ):
        return False

    if OUT_OF_CURRENT_SCOPE_RE.search(combined) or _NEGATED_TITLE_EXCLUSION_RE.search(title):
        return False

    non_deliverable_title = bool(_SCOPE_CONSTRAINT_TITLE_RE.search(title) or not _FEATURE_NOUN_GUARD_RE.search(title))
    if _PAYMENT_EXCLUSION_IN_ITEM_RE.search(combined) and (
        _PAYMENT_TITLE_RE.search(title) or non_deliverable_title
    ):
        return False
    if _DELIVERY_EXCLUSION_IN_ITEM_RE.search(combined) and (
        _DELIVERY_TITLE_RE.search(title) or non_deliverable_title
    ):
        return False
    if _ANALYTICS_EXCLUSION_IN_ITEM_RE.search(combined) and (
        _ANALYTICS_TITLE_RE.search(title) or non_deliverable_title
    ):
        return False

    return True


def build_deliverables(
    requirements: Sequence[RequirementItem],
    category_by_id: Mapping[str, str] | None = None,
) -> list[DeliverableItem]:
    """Generate actionable deliverables strictly from verified deliverable-eligible CONFIRMED items."""
    categories = category_by_id or {}
    deliverables: list[DeliverableItem] = []
    for idx, item in enumerate(
        (req for req in requirements if is_deliverable_eligible(req, categories.get(req.id))),
        start=1,
    ):
        deliverables.append(
            DeliverableItem(
                id=f"del-{idx}",
                title=item.title,
                description=item.description,
                source_requirement_id=item.id,
                completed=False,
            )
        )
    return deliverables


def _render_brief_markdown(
    summary: str,
    confirmed_scope: Sequence[str],
    unresolved_decisions: Sequence[str],
    deliverables: Sequence[DeliverableItem],
) -> str:
    """Render deterministic Markdown for the confirmed-only project brief."""
    lines: list[str] = [
        "# Project Brief",
        "",
        "## Summary",
        summary,
        "",
        "## Confirmed Scope",
    ]

    if confirmed_scope:
        lines.extend(f"- {entry}" for entry in confirmed_scope)
    else:
        lines.append("- [To be confirmed] No verified requirements have been confirmed yet.")

    lines.extend(["", "## Unresolved Decisions"])
    if unresolved_decisions:
        lines.extend(f"- {entry}" for entry in unresolved_decisions)
    else:
        lines.append("- None.")

    lines.extend(["", "## Deliverables Checklist"])
    if deliverables:
        lines.extend(f"- [ ] **{item.title}** — {item.description}" for item in deliverables)
    else:
        lines.append("- [To be confirmed] Deliverables will appear once requirements are confirmed.")

    return "\n".join(lines)


def build_project_brief(
    requirements: Sequence[RequirementItem],
    category_by_id: Mapping[str, str] | None = None,
) -> ProjectBrief:
    """Assemble a confirmed-only ProjectBrief with `[To be confirmed]` unresolved markers."""
    confirmed_items = [item for item in requirements if item.status == RequirementStatus.CONFIRMED]
    unresolved_items = [item for item in requirements if item.status != RequirementStatus.CONFIRMED]

    confirmed_scope = [f"{item.title}: {item.description}" for item in confirmed_items]
    unresolved_decisions = [
        f"{item.title} — [To be confirmed]: {item.description}" for item in unresolved_items
    ]
    deliverables = build_deliverables(requirements, category_by_id=category_by_id)

    if confirmed_items and unresolved_items:
        summary = (
            f"Project brief generated from {len(confirmed_items)} verified confirmed requirement(s); "
            f"{len(unresolved_items)} unresolved item(s) remain [To be confirmed]."
        )
    elif confirmed_items:
        summary = (
            f"Project brief generated from {len(confirmed_items)} verified confirmed requirement(s) "
            "with no unresolved decisions."
        )
    elif unresolved_items:
        summary = (
            "No confirmed requirements were verified from the original request. "
            f"{len(unresolved_items)} unresolved item(s) remain [To be confirmed]."
        )
    else:
        summary = "No requirements were extracted; project scope remains [To be confirmed]."

    rendered_markdown = _render_brief_markdown(
        summary=summary,
        confirmed_scope=confirmed_scope,
        unresolved_decisions=unresolved_decisions,
        deliverables=deliverables,
    )

    return ProjectBrief(
        summary=summary,
        confirmed_scope=confirmed_scope,
        unresolved_decisions=unresolved_decisions,
        deliverables=deliverables,
        rendered_markdown=rendered_markdown,
    )


def build_analysis_response(
    original_request: str,
    payload: ExtractedAnalysisPayload,
) -> AnalysisResponse:
    """Verify candidate extractions, run conflict analysis, and assemble a validated AnalysisResponse."""
    validated_request = AnalysisRequest(client_request=original_request)
    verbatim_request = validated_request.client_request

    verification = verify_requirements(verbatim_request, payload.requirements)
    conflict_outcome = analyze_conflicts(
        {EvidenceSourceId.ORIGINAL_REQUEST.value: verbatim_request},
        verification.requirements,
        payload.conflicts,
        id_mapping=verification.id_mapping,
        category_by_id=verification.category_by_id,
    )
    questions, question_warnings = build_clarification_questions(
        requirements=conflict_outcome.requirements,
        candidates=payload.clarification_questions,
        id_mapping=verification.id_mapping,
        category_by_id=verification.category_by_id,
        conflicts=conflict_outcome.conflicts,
        conflict_target_by_id=conflict_outcome.conflict_target_by_id,
        conflict_questions=conflict_outcome.suggested_questions,
    )
    linked_conflicts = reconcile_conflict_questions(conflict_outcome.conflicts, questions)
    brief = build_project_brief(
        conflict_outcome.requirements,
        category_by_id=verification.category_by_id,
    )

    return AnalysisResponse(
        original_request=verbatim_request,
        requirements=conflict_outcome.requirements,
        clarification_questions=questions,
        conflicts=linked_conflicts,
        project_brief=brief,
        warnings=[*verification.warnings, *conflict_outcome.warnings, *question_warnings],
    )
