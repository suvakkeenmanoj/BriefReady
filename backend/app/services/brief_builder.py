"""Deterministic Round 2 assembly for brief, deliverables, and clarification questions."""

from collections.abc import Mapping, Sequence
import re

from app.schemas.brief import (
    AnalysisRequest,
    AnalysisResponse,
    ClarificationQuestion,
    ConflictItem,
    ConflictResolutionStatus,
    DecisionOwner,
    DeliverableItem,
    EvidenceSourceId,
    EvidenceStatus,
    ExtractedAnalysisPayload,
    ExtractedClarificationCandidate,
    ProjectBrief,
    RequirementChangeStatus,
    RequirementItem,
    RequirementStatus,
)
from app.services.completeness import (
    _INTEGRATION_SUBDECISION_TOKEN_RE,
    _budget_commercial_subtopics,
    _budget_commercial_subtopics_answered,
    _canonical_payment_providers,
    _confirmed_evidence_answers_missing_decision,
    _strip_non_deferred_confirmed_clauses,
    build_contextual_operating_env_question,
    build_contextual_security_question,
    classify_decision_owner,
    infer_requirement_dimension,
    infer_requirement_subfacet,
    resolved_confirmed_subfacets,
)
from app.services.conflict_analyzer import analyze_conflicts
from app.services.evidence_verifier import _is_scope_exclusion_applicable_to_item, verify_requirements
from app.services.prioritizer import prioritize_decisions

_WHITESPACE_RE = re.compile(r"\s+")

_BUDGET_CATEGORY = "budget"
_TIMELINE_CATEGORY = "timeline_constraints"

_FEATURE_NOUN_GUARD_RE = re.compile(
    r"\b(app|application|website|site|store|storefront|portal|dashboard|panel|platform|"
    r"cart|checkout|payment|payments|tracking|tracker|calculator|module|workflow|feature|"
    r"filter|filtering|booking|appointment|integration|api|catalog|inventory|chat|cms|"
    r"export|exports|download|downloads|report|reports)\b",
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


def _has_applicable_scope_exclusion(item: RequirementItem) -> bool:
    """Return True only when an out-of-current-scope clause targets this item rather than a separate feature."""
    return _is_scope_exclusion_applicable_to_item(item)


def _is_explicitly_out_of_current_scope(item: RequirementItem) -> bool:
    if item.change_status in {
        RequirementChangeStatus.SUPERSEDED,
        RequirementChangeStatus.CONFLICTED,
    }:
        return False
    return bool(item.is_future_phase or _has_applicable_scope_exclusion(item))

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
        "defined",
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
    "hosted": "host",
    "hosting": "host",
    "servers": "server",
    "platforms": "platform",
    "deploy": "deployment",
    "deployed": "deployment",
    "deploying": "deployment",
    "deployments": "deployment",
    "own": "owner",
    "owns": "owner",
    "owners": "owner",
    "ownership": "owner",
    "handles": "handle",
    "handling": "handle",
    "handled": "handle",
    "manages": "manage",
    "managing": "manage",
    "management": "manage",
    "domains": "domain",
    "certificates": "certificate",
    "pipelines": "pipeline",
    "roles": "role",
    "permissions": "permission",
    "accounts": "account",
    "users": "user",
    "deliveries": "delivery",
    "fulfilment": "fulfillment",
    "charges": "charge",
    "fees": "fee",
    "rates": "rate",
    "thresholds": "threshold",
    "zones": "zone",
    "regions": "region",
    "areas": "area",
    "destinations": "destination",
    "locations": "location",
    "partners": "partner",
    "couriers": "courier",
    "carriers": "carrier",
    "riders": "rider",
    "options": "option",
    "rules": "rule",
    "orders": "order",
    "applies": "apply",
    "styles": "style",
    "colors": "color",
    "devices": "device",
    "integrations": "integration",
    "services": "service",
    "notifications": "notification",
    "updates": "update",
    "requirements": "requirement",
    "invoicing": "invoice",
    "invoices": "invoice",
    "receipts": "receipt",
    "refunds": "refund",
    "refunded": "refund",
    "refunding": "refund",
    "cancellations": "cancellation",
    "subscriptions": "subscription",
    "plans": "plan",
    "tiers": "tier",
    "currencies": "currency",
    "cards": "card",
    "wallets": "wallet",
    "supported": "support",
    "supporting": "support",
    "supports": "support",
}

_CONCRETE_PAYMENT_PROVIDER_TOKENS = frozenset(
    {
        "upi",
        "stripe",
        "razorpay",
        "paypal",
        "paytm",
        "phonepe",
        "cashfree",
        "payu",
        "square",
        "adyen",
        "braintree",
        "cod",
        "card",
        "wallet",
    }
)

_SUBFACET_DECISION_TOPICS: dict[str, dict[str, frozenset[str]]] = {
    "infrastructure_hosting": {
        "hosting_provider": frozenset(
            {"host", "cloud", "server", "platform", "environment", "provider", "aws", "gcp", "azure", "vercel", "render", "railway"}
        ),
        "deployment_ownership": frozenset({"owner", "manage", "handle", "responsibility", "responsible"}),
        "cicd_dns_ssl": frozenset({"ci", "cd", "pipeline", "dns", "ssl", "certificate", "domain"}),
    },
    "payments": {
        "payment_methods": frozenset(
            {"payment", "gateway", "method", "checkout", "provider", "upi", "stripe", "razorpay", "paypal", "paytm", "phonepe", "cashfree", "payu", "square", "adyen", "cod", "card", "wallet"}
        ),
        "refunds": frozenset({"refund", "cancellation", "chargeback", "dispute"}),
        "tax_invoicing": frozenset({"tax", "gst", "vat", "invoice", "receipt"}),
        "billing_cadence": frozenset({"billing", "cadence", "cycle", "subscription", "monthly", "annual", "tier", "plan"}),
        "currency": frozenset({"currency", "inr", "usd", "eur"}),
    },
    "delivery_fulfillment": {
        "delivery_zones": frozenset(
            {"zone", "region", "area", "coverage", "destination", "location", "radius", "local", "nationwide", "international"}
        ),
        "delivery_charges": frozenset({"fee", "charge", "cost", "rate", "threshold", "free", "price"}),
        "courier_method": frozenset(
            {"courier", "partner", "carrier", "rider", "fleet", "dispatch", "pickup", "fulfillment"}
        ),
        "special_handling": frozenset({"perishable", "handling", "cold", "fragile"}),
    },
    "maintenance_support": {
        "support_sla": frozenset({"sla", "support", "maintenance", "retainer", "bug", "backup", "uptime"}),
        "content_ownership": frozenset({"owner", "content", "data", "update", "manage"}),
    },
    "budget": {
        "budget_amount": frozenset({"budget", "cost", "spend", "cap", "funding", "price"}),
        "deposit_advance": frozenset({"deposit", "advance", "upfront"}),
        "milestone_schedule": frozenset({"milestone", "installment", "delivery", "terms"}),
        "retainer": frozenset({"retainer"}),
        "pricing_model": frozenset({"pricing", "structure", "model", "tier", "fixed", "hourly"}),
        "invoicing_schedule": frozenset({"invoice", "billing", "cycle"}),
    },
    "timeline_constraints": {
        "launch_date": frozenset({"launch", "release", "deadline", "timeline", "date"}),
        "milestones": frozenset({"milestone", "phase", "schedule", "cadence", "breakdown"}),
    },
}

_SINGLE_TOPIC_INTENT_ALIASES: dict[tuple[str, str], frozenset[str]] = {
    ("infrastructure_hosting", "hosting_provider"): frozenset(
        {"host", "cloud", "server", "platform", "environment", "provider", "aws", "gcp", "azure", "vercel", "render", "railway", "deployment"}
    ),
    ("payments", "payment_methods"): frozenset(
        {"payment", "gateway", "method", "checkout", "provider", "upi", "stripe", "razorpay", "paypal", "cod", "card", "wallet"}
    ),
    ("budget", "budget_amount"): frozenset({"budget", "cost", "price", "spend", "funding", "cap"}),
    ("timeline_constraints", "launch_date"): frozenset({"timeline", "deadline", "launch", "release", "date", "schedule"}),
    ("maintenance_support", "support_sla"): frozenset({"maintenance", "support", "sla", "retainer", "bug", "backup", "uptime"}),
    ("acceptance_criteria", "acceptance_criteria"): frozenset({"acceptance", "sign", "done", "criteria", "uat", "metric"}),
}


def _question_decision_topics(subfacet: str, tokens: frozenset[str]) -> set[str]:
    """Identify which distinct decision sub-topics within `subfacet` are referenced by `tokens`."""
    topic_map = _SUBFACET_DECISION_TOPICS.get(subfacet)
    if not topic_map:
        return set()
    matched = {
        topic
        for topic, keywords in topic_map.items()
        if tokens & keywords
    }
    if (
        subfacet == "infrastructure_hosting"
        and "deployment" in tokens
        and not (matched & {"deployment_ownership", "cicd_dns_ssl"})
    ):
        matched.add("hosting_provider")
    if (
        subfacet == "delivery_fulfillment"
        and (tokens & {"shipping", "delivery"})
        and not (matched & {"delivery_zones", "delivery_charges", "special_handling"})
    ):
        matched.add("courier_method")
    if (
        subfacet == "budget"
        and "schedule" in tokens
        and not (matched & {"invoicing_schedule", "retainer", "deposit_advance", "pricing_model"})
    ):
        matched.add("milestone_schedule")
    return matched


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

    cur_topics = _question_decision_topics(subfacet, tokens)
    cur_providers = tokens & _CONCRETE_PAYMENT_PROVIDER_TOKENS if subfacet == "payments" else frozenset()
    for prev in prior_list:
        if not prev:
            continue
        prev_topics = _question_decision_topics(subfacet, prev)
        if cur_topics and prev_topics and cur_topics != prev_topics:
            continue
        if cur_providers:
            prev_providers = prev & _CONCRETE_PAYMENT_PROVIDER_TOKENS
            if prev_providers and not (cur_providers & prev_providers):
                continue

        intersection = len(tokens & prev)
        union = len(tokens | prev)
        min_len = min(len(tokens), len(prev))
        jaccard = intersection / union if union else 0.0
        overlap = intersection / min_len if min_len else 0.0
        if (jaccard >= 0.5 or overlap >= 0.5) and (
            not cur_topics or not prev_topics or cur_topics == prev_topics
        ):
            return True

        if len(cur_topics) == 1 and cur_topics == prev_topics:
            single_topic = next(iter(cur_topics))
            intent_group = _SINGLE_TOPIC_INTENT_ALIASES.get((subfacet, single_topic))
            if intent_group and (tokens & intent_group) and (prev & intent_group):
                return True
    return False


_TIMELINE_MILESTONE_SUBTOPIC_RE = re.compile(
    r"\b(?:milestones?|phase\s+breakdown|release\s+cadence)\b",
    re.IGNORECASE,
)

_ROLE_GRANULAR_PERMISSIONS_RE = re.compile(
    r"\b(?:granular\s+permissions?|rbac|permission\s+matrix|approval\s+hierarch(?:y|ies))\b",
    re.IGNORECASE,
)

_ROLE_PERMISSION_EVIDENCE_RE = re.compile(
    r"\b(?:permissions?|rbac|approval|matrix|role[- ]based)\b",
    re.IGNORECASE,
)


def _effective_question_subfacet(
    item: RequirementItem,
    category_by_id: Mapping[str, str] | None,
) -> str | None:
    """Resolve question subfacet while keeping budget commercial-term items separate from checkout payments."""
    resolved = infer_requirement_subfacet(item, category_by_id)
    if (
        resolved == "payments"
        and (category_by_id or {}).get(item.id) == _BUDGET_CATEGORY
        and _budget_commercial_subtopics(f"{item.title} {item.description}")
    ):
        return _BUDGET_CATEGORY
    return resolved


_DOWNGRADED_CONFLICT_ID_RE = re.compile(
    r"Downgraded from CONFIRMED due to [^()]*\((?P<conflict_id>[^)]+)\)",
    re.IGNORECASE,
)


_VAGUE_QUESTION_RE = re.compile(
    r"(?:"
    r"^\s*what\s+specific\s+scope(?:,\s*constraints,\s*or\s+acceptance\s+details\s+are\s+expected\s+for|\s+is\s+required)?\s*\??$"
    r"|^\s*what\s+specific\s+scope,\s*constraints,\s*or\s+acceptance\s+details\s+are\s+expected\s+for\b"
    r"|^\s*how\s+should\s+(?:this|that|it|['\"][^'\"]+['\"])\s+be\s+(?:defined(?:\s+for\s+this\s+project)?|implemented)\b"
    r"|^\s*(?:can\s+you\s+)?please\s+(?:clarify|provide)\s+(?:more\s+)?details(?:\s+(?:about|for|on)\s+(?:this|that|it))?\s*[.?!]*$"
    r"|^\s*anything\s+else\s+(?:to\s+add|we\s+should\s+know)\b"
    r"|^\s*what\s+are\s+(?:your|the)\s+requirements\s+for\b"
    r")",
    re.IGNORECASE,
)

_DEV_JARGON_QUESTION_RE = re.compile(
    r"\b("
    r"authentication\s+protocol|authorization\s+mechanism"
    r"|database\s+(?:technology|engine|architecture|schema|stack)\b"
    r"|(?:which|what)\s+(?:programming|coding)\s+language"
    r"|(?:which|what)\s+(?:frontend|backend|ui|web|css|js)\s+framework"
    r"|caching\s+(?:strategy|layer|mechanism|policy)"
    r"|code\s+(?:organization|structure|architecture)"
    r"|internal\s+api\s+(?:architecture|design|endpoints?)"
    r"|rest\s+vs\.?\s+graphql|password\s+hashing|sql\s+injection"
    r")\b",
    re.IGNORECASE,
)

_ILLUSTRATIVE_EXAMPLE_RE = re.compile(
    r"\((?:for\s+example|e\.g\.|such\s+as)[^)]*\)"
    r"|(?:for\s+example|such\s+as),\s*[^?.!;]+",
    re.IGNORECASE,
)

_OUT_OF_CONTEXT_SPECULATION_RE = re.compile(
    r"\b(blockchain|cryptocurrency|crypto\s+wallet|web3|nft|metaverse|drone\s+delivery|vr|virtual\s+reality)\b",
    re.IGNORECASE,
)


def _strip_example_phrases(text: str) -> str:
    return _ILLUSTRATIVE_EXAMPLE_RE.sub(" ", text)


def _extract_brand_subject_phrase(item: RequirementItem) -> str:
    match = re.search(
        r"\b([a-z0-9][a-z0-9'-]*(?:\s+[a-z0-9][a-z0-9'-]*)?)\s+brand\b",
        f"{item.title} {item.description} {_item_evidence_text(item)}",
        re.IGNORECASE,
    )
    if match:
        prefix = match.group(1).strip()
        if prefix.casefold() not in {"our", "the", "a", "an", "your", "their", "this", "visual"}:
            return f"{prefix} brand"
    return "brand"


def _build_client_friendly_fallback_question(
    item: RequirementItem,
    *,
    subfacet: str | None,
    category_by_id: Mapping[str, str] | None = None,
    original_request: str = "",
) -> tuple[str, str]:
    """Generate a specific, plain-language client clarification question without technical jargon."""
    title_desc = f"{item.title} {item.description}".strip()
    evidence = _item_evidence_text(item)
    combined = f"{title_desc} {evidence}".strip()
    rationale = item.description.strip()

    if item.subfacet_key == "design_simplicity":
        return (
            "What does a simple design mean for your visitors (for example, fewer pages, short copy, or clean navigation menus)?",
            "Clarifying layout simplicity prevents redesigns and sets expectations for page density.",
        )
    if item.subfacet_key == "visual_aesthetic":
        return (
            "Are there 1–2 websites or visual styles you like as examples of the attractive look you want?",
            "Concrete visual examples align layout, typography, and aesthetic direction before design work starts.",
        )
    if item.subfacet_key == "brand_guidelines":
        brand_label = _extract_brand_subject_phrase(item)
        return (
            f"Do you already have a logo, colors, or photos for your {brand_label}, or would you like our team to help define that visual style?",
            f"Knowing whether {brand_label} visual assets exist determines branding effort and design scope.",
        )

    effective_subfacet = subfacet or infer_requirement_subfacet(item, category_by_id)
    if effective_subfacet == "budget":
        if re.search(r"\b(?:milestone|installment)\b", combined, re.IGNORECASE):
            return (
                "How should project payments be scheduled across milestones (for example, split across design, build, and launch)?",
                rationale,
            )
        if re.search(r"\bretainer\b", combined, re.IGNORECASE):
            return (
                "Do you want a monthly support retainer after launch, or pay-as-you-go updates?",
                rationale,
            )
        if re.search(r"\b(?:pricing|structure|model|tier|fixed|hourly)\b", combined, re.IGNORECASE):
            return (
                "Do you prefer a fixed-price quote for the full scope or flexible time-and-materials pricing?",
                rationale,
            )
        if re.search(r"\b(?:invoic|billing|terms)\b", combined, re.IGNORECASE):
            return (
                "What invoicing schedule and commercial billing details does your team need?",
                rationale,
            )
        if re.search(r"\b(?:deposit|advance|upfront)\b", combined, re.IGNORECASE):
            return (
                "What upfront deposit amount or percentage works for starting the project?",
                rationale,
            )
        return (
            "What is your target total budget or budget range for building and launching this project?",
            rationale,
        )
    if effective_subfacet == "timeline_constraints":
        if re.search(r"\b(?:milestone|phase|cadence|sprint)\b", combined, re.IGNORECASE):
            return (
                "Are there key review milestones or phased release dates needed before final launch?",
                rationale,
            )
        return (
            "What target launch date or deadline are you aiming for?",
            rationale,
        )
    if effective_subfacet == "payments":
        if re.search(r"\b(?:refund|cancellation|chargeback|dispute)\b", combined, re.IGNORECASE):
            return (
                "What refund or order cancellation policy should apply (for example, return window or conditions)?",
                rationale,
            )
        if re.search(r"\b(?:tax|gst|vat|invoic|receipt)\b", combined, re.IGNORECASE):
            return (
                "Do customer orders need GST or tax breakdowns and downloadable invoices or receipts?",
                rationale,
            )
        if re.search(r"\b(?:billing\s+cadence|subscription|monthly|annual)\b", combined, re.IGNORECASE):
            return (
                "How often should customers be billed (for example, monthly vs. annual plans)?",
                rationale,
            )
        providers = sorted(_canonical_payment_providers(combined))
        if providers:
            provider_list = ", ".join(p.upper() if p in {"upi", "cod"} else p.title() for p in providers)
            return (
                f"Should {provider_list} be connected for live customer payments (for example, cards, UPI, or wallets)?",
                rationale,
            )
        return (
            "Which payment methods should customers be able to use (for example, UPI, cards, or Cash on Delivery)?",
            rationale,
        )
    if effective_subfacet == "delivery_fulfillment":
        if re.search(r"\b(?:courier|partner|carrier|rider|fleet|dispatch|pickup)\b", combined, re.IGNORECASE):
            return (
                "Who will deliver orders to customers (for example, your own riders, a courier service, or local pickup)?",
                rationale,
            )
        if re.search(r"\b(?:zone|region|area|coverage|destination|location|radius|nationwide|local)\b", combined, re.IGNORECASE):
            return (
                "Where will you deliver orders (for example, one city, selected pin codes, or nationwide)?",
                rationale,
            )
        if re.search(r"\b(?:fee|charge|cost|rate|threshold|free)\b", combined, re.IGNORECASE):
            return (
                "What delivery fees or free-shipping rules should apply at checkout?",
                rationale,
            )
        if re.search(r"\b(?:perishable|handling|cold|fragile)\b", combined, re.IGNORECASE):
            return (
                "Do orders need special handling instructions (for example, insulated packaging or time slots)?",
                rationale,
            )
        return (
            "Where will you deliver orders (for example, one city or nationwide), and what shipping fee or pickup rules apply?",
            rationale,
        )
    if effective_subfacet == "delivery_tracking":
        return (
            "What order tracking functionality or status updates should customers see after placing an order (for example, packed, shipped, or live status)?",
            rationale,
        )
    if effective_subfacet == "users_roles":
        if re.search(r"\b(?:rbac|granular\s+permissions?|permissions?)\b", combined, re.IGNORECASE):
            return (
                "What specific actions should staff or admin members be allowed vs. restricted from viewing or changing?",
                rationale,
            )
        return (
            "Who should be allowed to log in or manage the admin area (for example, only the business owner, staff members, or customers)?",
            rationale,
        )
    if effective_subfacet == "infrastructure_hosting":
        if re.search(r"\b(?:deployment\s+ownership|owns?\s+deployment|manage(?:s|ment)?\s+(?:the\s+)?deployment)\b", combined, re.IGNORECASE):
            return (
                "Who should set up and manage the live website hosting and domain name (our development team, or someone on your side)?",
                rationale,
            )
        return (
            "Do you already have a preferred hosting provider, or would you like our development team to recommend one?",
            rationale,
        )
    if effective_subfacet == "security_privacy":
        return build_contextual_security_question(
            f"{original_request} {combined}".strip(),
            [item],
            rationale_override=rationale,
        )
    if effective_subfacet == "maintenance_support":
        if (
            re.search(r"\b(?:store|shop(?!-floor)|portfolio|catalog|restaurant|menu|hotel|blog|online\s+shop)\b", combined, re.IGNORECASE)
            and not re.search(
                r"\b(?:erp|manufacturing|factory|shop[- ]floor|bank|fintech|government|clinical|hospital|university|school|lms|consulting|logistics|fleet)\b",
                combined,
                re.IGNORECASE,
            )
        ):
            return (
                "After launch, who will update text, products, or photos on the site, and do you expect ongoing support from our team?",
                rationale,
            )
        return (
            "After launch, who will handle ongoing operational updates and content changes, and what support or SLA do you expect?",
            rationale,
        )
    if effective_subfacet == "integrations":
        return (
            "Which external systems or automated notifications should connect at launch (for example, email/SMS alerts, calendar sync, analytics, CRM, or internal systems)?",
            rationale,
        )
    if (
        re.search(r"\b(?:super\s+fast|ultra[- ]fast|fast|speed|latency|load(?:ing)?\s+time|response\s+time|throughput|concurrency|performance)\b", combined, re.IGNORECASE)
        and not re.search(r"\b(?:brand|logo|colou?r|palette|aesthetic|button\s+colou?r|uat|sign[- ]off|approval|audit)\b", combined, re.IGNORECASE)
    ):
        return (
            "What loading speed or response-time goal matters most for your users (for example, pages or searches completing in under 2 seconds)?",
            rationale,
        )
    if re.search(r"\b(?:scale|scaling|grow|growth|future\s+capacity)\b", combined, re.IGNORECASE):
        return (
            "Roughly how many users or daily transactions should the system comfortably handle as your organization grows?",
            rationale,
        )
    if effective_subfacet == "acceptance_criteria":
        return (
            "What key workflows or launch checks will confirm the project is ready to go live?",
            rationale,
        )
    if effective_subfacet == "design_ux":
        clean_title = item.title.strip().rstrip(".")
        if clean_title and "brand color" in clean_title.lower():
            return (
                f"Which {clean_title} or existing brand style guidelines should we follow?",
                rationale,
            )
        if re.search(
            r"\b(?:target\s+devices?|operating\s+environment|shop[- ]floor|factory[- ]floor|workstations?|terminals?|tablets?|scanners?|kiosks?|handheld|office\s+computers?|consultation\s+rooms?|reception\s+desks?|classroom\s+computers?|site\s+offices?)\b",
            combined,
            re.IGNORECASE,
        ) and not re.search(r"\b(?:brand|logo|colou?r|aesthetic|visual\s+style)\b", combined, re.IGNORECASE):
            return build_contextual_operating_env_question(
                f"{original_request} {combined}".strip(),
                rationale_override=rationale,
            )
        return (
            "Do you already have a logo, brand colors, or 1–2 websites whose look and feel you like?",
            rationale,
        )

    if re.search(r"\b(?:excellent|great|world[- ]class|top[- ]notch)\s+(?:customer\s+)?(?:service|support)\b|\bcustomer\s+service\b", combined, re.IGNORECASE):
        return (
            "Which support channels and target response times (for example, live chat or email replies within 24 hours) should the team provide?",
            "Defining concrete service channels and response-time targets turns qualitative service goals into testable launch criteria.",
        )
    if re.search(r"\b(?:operational\s+efficiency|improve\s+efficiency|streamline\s+(?:operations|workflows)|workflow\s+efficiency)\b", combined, re.IGNORECASE):
        return (
            "Which specific manual steps or delays should improve first, and how will your team measure success?",
            "Pinpointing target bottlenecks and measurable outcomes avoids ambiguity about what efficiency improvements mean in practice.",
        )

    clean_title = item.title.strip().rstrip(".")
    if item.status == RequirementStatus.UNCLEAR:
        return (
            f"What concrete user behavior or measurable outcome do you expect for '{clean_title}'?",
            rationale,
        )
    return (
        f"What rules or preferences should we plan for regarding '{clean_title}'?",
        rationale,
    )


def _is_low_quality_client_question(
    prompt: str,
    target_item: RequirementItem,
    *,
    original_request: str | None = None,
    subfacet: str | None = None,
) -> bool:
    """Reject vague, overly technical, compound, or ungrounded candidate questions so clean replacements emit."""
    stripped = prompt.strip()
    if not stripped or len(stripped) < 12:
        return True
    if _VAGUE_QUESTION_RE.search(stripped):
        return True
    if stripped.count("?") >= 2:
        return True
    if _DEV_JARGON_QUESTION_RE.search(stripped):
        return True

    context_text = f"{original_request or ''} {target_item.title} {target_item.description} {_item_evidence_text(target_item)}".casefold()
    lowered_question = stripped.casefold()
    if (
        "extra staff login verification code" in lowered_question
        and not any(
            token in context_text
            for token in (
                "verification code",
                "two-factor",
                "multi-factor",
                "2fa",
                "mfa",
                "otp",
            )
        )
    ):
        return True
    if ("gdpr" in lowered_question or "dpdp" in lowered_question) and not any(
        token in context_text
        for token in (
            "gdpr",
            "dpdp",
            "europe",
            "eu ",
            "india",
            "privacy law",
            "data protection",
            "regulation",
            "compliance",
            "customer",
            "patient",
            "student",
            "consumer",
            "shopper",
            "buyer",
            "storefront",
            "checkout",
            "payment",
            "bank",
            "financial",
        )
    ):
        return True

    stripped_no_examples = _strip_example_phrases(stripped)
    for spec_match in _OUT_OF_CONTEXT_SPECULATION_RE.finditer(stripped_no_examples):
        if spec_match.group(0).casefold() not in context_text:
            return True

    # If original_request is supplied, check that candidate question shares semantic grounding
    # with either the original request OR the target requirement item itself.
    if original_request:
        q_tokens = _question_content_tokens(stripped_no_examples)
        target_tokens = _question_content_tokens(
            f"{target_item.title} {target_item.description} {_item_evidence_text(target_item)}"
        )
        orig_tokens = _question_content_tokens(original_request)
        subfacet_tokens = _question_content_tokens(subfacet.replace("_", " ")) if subfacet else frozenset()
        domain_vocab: set[str] = set()
        if subfacet and subfacet in _SUBFACET_DECISION_TOPICS:
            for kws in _SUBFACET_DECISION_TOPICS[subfacet].values():
                domain_vocab.update(kws)
        grounding_tokens = target_tokens | orig_tokens | subfacet_tokens | domain_vocab
        if q_tokens and not (q_tokens & grounding_tokens):
            return True

    return False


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
    *,
    original_request: str | None = None,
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

    resolved_cats = category_by_id or {}
    confirmed_items = [req for req in requirements if req.status == RequirementStatus.CONFIRMED]

    def _confirmed_dimension_text(dimension_id: str | None) -> str:
        if not dimension_id:
            return ""
        return " ".join(
            _combined_item_text(req)
            for req in confirmed_items
            if infer_requirement_dimension(req, resolved_cats) == dimension_id
        )

    def _is_answered_in_confirmed_state(item: RequirementItem, subfacet: str | None) -> bool:
        if item.id in target_to_conflict:
            return False
        if not (
            item.status == RequirementStatus.MISSING
            or item.evidence_status == EvidenceStatus.UNSUPPORTED
        ):
            return False
        if not subfacet or subfacet not in confirmed_subfacets:
            return False

        inferred_dim = infer_requirement_dimension(item, resolved_cats)
        item_text = f"{item.title} {item.description}"
        confirmed_budget_text = _strip_non_deferred_confirmed_clauses(_confirmed_dimension_text("budget"))
        if (
            (subfacet == "budget" or resolved_cats.get(item.id) == "budget")
            and _budget_commercial_subtopics(item_text)
            and not _budget_commercial_subtopics_answered(item_text, confirmed_budget_text)
        ):
            return False
        item_topics = _question_decision_topics(
            subfacet,
            _question_content_tokens(item_text),
        )
        eval_requirements: list[RequirementItem] = []
        for req in requirements:
            if req.status == RequirementStatus.CONFIRMED:
                eval_requirements.append(req)
            elif req.status == RequirementStatus.MISSING:
                if req.id != item.id:
                    eval_requirements.append(req)
            elif req.status == RequirementStatus.UNCLEAR and req.id != item.id:
                if req.evidence_status != EvidenceStatus.VERIFIED:
                    continue
                if infer_requirement_dimension(req, resolved_cats) != inferred_dim:
                    eval_requirements.append(req)
                    continue
                req_subfacet = infer_requirement_subfacet(req, resolved_cats) or subfacet
                req_topics = _question_decision_topics(
                    req_subfacet,
                    _question_content_tokens(f"{req.title} {req.description}"),
                )
                if not item_topics or not req_topics or (item_topics & req_topics):
                    eval_requirements.append(req)

        if not _confirmed_evidence_answers_missing_decision(
            item,
            inferred_dim,
            subfacet,
            "",
            eval_requirements,
            resolved_cats,
        ):
            return False

        confirmed_text = _confirmed_dimension_text(inferred_dim)
        if subfacet == "payments":
            item_providers = _canonical_payment_providers(item_text)
            if item_providers:
                confirmed_providers = _canonical_payment_providers(
                    _strip_non_deferred_confirmed_clauses(confirmed_text)
                )
                if not item_providers.issubset(confirmed_providers):
                    return False
        elif subfacet == "infrastructure_hosting":
            ops_topics = item_topics - {"hosting_provider"}
            if ops_topics:
                confirmed_hosting_topics = _question_decision_topics(
                    "infrastructure_hosting",
                    _question_content_tokens(confirmed_text),
                )
                if not ops_topics.issubset(confirmed_hosting_topics):
                    return False
        elif subfacet == "budget" and _budget_commercial_subtopics(item_text):
            if not _budget_commercial_subtopics_answered(
                item_text, _strip_non_deferred_confirmed_clauses(confirmed_text)
            ):
                return False
        elif subfacet == "timeline_constraints" and _TIMELINE_MILESTONE_SUBTOPIC_RE.search(item_text):
            if not _TIMELINE_MILESTONE_SUBTOPIC_RE.search(confirmed_text):
                return False
        elif subfacet == "users_roles" and _ROLE_GRANULAR_PERMISSIONS_RE.search(item_text):
            if not _ROLE_PERMISSION_EVIDENCE_RE.search(confirmed_text):
                return False
        elif subfacet == "integrations":
            missing_tokens = {m.group(1).casefold() for m in _INTEGRATION_SUBDECISION_TOKEN_RE.finditer(item_text)}
            confirmed_tokens = {m.group(1).casefold() for m in _INTEGRATION_SUBDECISION_TOKEN_RE.finditer(confirmed_text)}
            if missing_tokens and not missing_tokens.issubset(confirmed_tokens):
                return False

        return True

    def _is_secondary_downgraded_conflict_sibling(item: RequirementItem) -> bool:
        if item.id in target_to_conflict or not item.evidence_note:
            return False
        match = _DOWNGRADED_CONFLICT_ID_RE.search(item.evidence_note)
        return bool(match and match.group("conflict_id") in active_conflict_ids)

    conflict_involved_ids: set[str] = set(target_to_conflict.keys())
    for conflict in conflicts:
        if conflict.resolution_status != ConflictResolutionStatus.RESOLVED:
            conflict_involved_ids.update(conflict.involved_requirement_ids)

    def _effective_owner(item: RequirementItem) -> DecisionOwner:
        if item.id in conflict_involved_ids or _is_secondary_downgraded_conflict_sibling(item):
            return DecisionOwner.CLIENT
        if item.decision_owner is not None:
            return item.decision_owner
        return classify_decision_owner(
            item,
            original_request=original_request or "",
            category_by_id=resolved_cats,
            conflict_involved_ids=conflict_involved_ids,
        )

    suggested_questions_map: dict[str, tuple[str, str]] = dict(suggested_questions or {})
    conflict_questions_map: dict[str, tuple[str, str]] = dict(conflict_questions or {})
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
        if is_conflict_target:
            # Reserve conflict-assigned requirements strictly for conflict-specific questions in Loop 2.
            continue

        if _effective_owner(target_item) == DecisionOwner.DEVELOPER:
            covered_item_ids.add(target_item.id)
            continue

        if _is_explicitly_out_of_current_scope(target_item):
            covered_item_ids.add(target_item.id)
            continue

        subfacet = _effective_question_subfacet(target_item, category_by_id)
        if _is_answered_in_confirmed_state(target_item, subfacet):
            covered_item_ids.add(target_item.id)
            continue

        if _is_low_quality_client_question(
            candidate.question,
            target_item,
            original_request=original_request,
            subfacet=subfacet,
        ):
            # Reject poor model question without marking the target covered so Loop 2 replaces it cleanly.
            continue

        question_key = _normalize_question_key(candidate.question)
        if target_item.id in covered_item_ids:
            continue
        if question_key in seen_question_keys:
            # Avoid emitting a redundant fallback when Gemini repeats the same question for an overlapping item.
            if target_item.id not in suggested_questions_map:
                covered_item_ids.add(target_item.id)
            continue

        content_tokens = _question_content_tokens(candidate.question)
        if _is_semantically_duplicate_question(
            subfacet,
            content_tokens,
            seen_topic_tokens,
        ):
            if target_item.id not in suggested_questions_map:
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
                linked_conflict_id=None,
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
        if not is_conflict_target and _effective_owner(item) == DecisionOwner.DEVELOPER:
            covered_item_ids.add(item.id)
            continue
        if not is_conflict_target and _is_explicitly_out_of_current_scope(item):
            continue
        if _is_secondary_downgraded_conflict_sibling(item):
            covered_item_ids.add(item.id)
            continue

        subfacet = _effective_question_subfacet(item, category_by_id)
        if _is_answered_in_confirmed_state(item, subfacet):
            covered_item_ids.add(item.id)
            continue

        linked_conflict_id = target_to_conflict.get(item.id)
        if linked_conflict_id and item.id in conflict_questions_map:
            prompt, rationale = conflict_questions_map[item.id]
        elif linked_conflict_id and linked_conflict_id in conflict_by_id:
            conflict_obj = conflict_by_id[linked_conflict_id]
            prompt = f"How should conflicting requirements for '{conflict_obj.title}' be resolved?"
            rationale = conflict_obj.explanation
        elif item.id in suggested_questions_map:
            prompt, rationale = suggested_questions_map[item.id]
        else:
            prompt, rationale = _build_client_friendly_fallback_question(
                item,
                subfacet=subfacet,
                category_by_id=resolved_cats,
                original_request=original_request or "",
            )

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

    if item.is_future_phase or _has_applicable_scope_exclusion(item) or _NEGATED_TITLE_EXCLUSION_RE.search(title):
        return False
    if item.change_status == RequirementChangeStatus.SUPERSEDED:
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


def _format_brief_clarification_question_pairs(
    requirements: Sequence[RequirementItem],
    clarification_questions: Sequence[ClarificationQuestion],
) -> list[tuple[str, str]]:
    """Return ordered `(label, question)` tuples for active client-owned clarification items."""
    req_by_id = {item.id: item for item in requirements}
    seen_targets: set[str] = set()
    seen_prompts: set[str] = set()
    entries: list[tuple[str, str]] = []

    for question in clarification_questions:
        target = req_by_id.get(question.target_item_id)
        if target is None:
            continue
        if target.status == RequirementStatus.CONFIRMED:
            continue
        if target.change_status == RequirementChangeStatus.SUPERSEDED:
            continue
        if target.decision_owner == DecisionOwner.DEVELOPER:
            continue
        if (
            _is_explicitly_out_of_current_scope(target)
            and target.change_status != RequirementChangeStatus.CONFLICTED
        ):
            continue

        norm_prompt = _normalize_question_key(question.question)
        if not norm_prompt or question.target_item_id in seen_targets or norm_prompt in seen_prompts:
            continue

        seen_targets.add(question.target_item_id)
        seen_prompts.add(norm_prompt)

        severity = question.impact_level or target.impact_level
        severity_prefix = f"[{severity.value.capitalize()} severity] " if severity is not None else ""
        entries.append((f"{severity_prefix}{target.title}", question.question.strip()))

    return entries


def _format_brief_clarification_questions(
    requirements: Sequence[RequirementItem],
    clarification_questions: Sequence[ClarificationQuestion],
) -> list[str]:
    """Format client-only, severity-labeled clarification questions from active unresolved items."""
    pairs = _format_brief_clarification_question_pairs(requirements, clarification_questions)
    return [
        f"{idx}. **{label}:** {q_text}"
        for idx, (label, q_text) in enumerate(pairs, start=1)
    ]


def _render_brief_markdown(
    summary: str,
    confirmed_scope: Sequence[str],
    unresolved_decisions: Sequence[str],
    deliverables: Sequence[DeliverableItem],
    superseded_scope: Sequence[str] = (),
    deferred_scope: Sequence[str] = (),
    client_questions: Sequence[str] = (),
    developer_notes: Sequence[str] = (),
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

    if superseded_scope:
        lines.extend(["", "## Superseded / Removed from Scope"])
        lines.extend(f"- {entry}" for entry in superseded_scope)

    lines.extend(["", "## Unresolved Decisions"])
    if unresolved_decisions:
        lines.extend(f"- {entry}" for entry in unresolved_decisions)
    else:
        lines.append("- None.")

    if deferred_scope:
        lines.extend(["", "## Future-Phase Scope Notes"])
        lines.extend(f"- {entry}" for entry in deferred_scope)

    lines.extend(["", "## Client Clarification Questions"])
    if client_questions:
        lines.extend(client_questions)
    else:
        lines.append("- None.")

    if developer_notes:
        lines.extend(["", "## Developer Implementation Notes"])
        lines.extend(f"- {entry}" for entry in developer_notes)

    lines.extend(["", "## Deliverables Checklist"])
    if deliverables:
        lines.extend(f"- [ ] **{item.title}** — {item.description}" for item in deliverables)
    else:
        lines.append("- [To be confirmed] Deliverables will appear once requirements are confirmed.")

    return "\n".join(lines)


def build_project_brief(
    requirements: Sequence[RequirementItem],
    category_by_id: Mapping[str, str] | None = None,
    clarification_questions: Sequence[ClarificationQuestion] = (),
) -> ProjectBrief:
    """Assemble a confirmed-only ProjectBrief with `[To be confirmed]` unresolved markers."""
    deferred_scope_items = [
        item
        for item in requirements
        if item.change_status != RequirementChangeStatus.SUPERSEDED
        and item.change_status != RequirementChangeStatus.CONFLICTED
        and _is_explicitly_out_of_current_scope(item)
    ]
    deferred_ids = {item.id for item in deferred_scope_items}

    confirmed_items = [
        item
        for item in requirements
        if item.id not in deferred_ids
        and item.status == RequirementStatus.CONFIRMED
        and item.change_status != RequirementChangeStatus.SUPERSEDED
    ]
    superseded_items = [
        item
        for item in requirements
        if item.change_status == RequirementChangeStatus.SUPERSEDED
    ]
    unresolved_items = [
        item
        for item in requirements
        if item.id not in deferred_ids
        and item.status != RequirementStatus.CONFIRMED
        and item.change_status != RequirementChangeStatus.SUPERSEDED
    ]
    client_unresolved_items = [
        item for item in unresolved_items if item.decision_owner != DecisionOwner.DEVELOPER
    ]
    developer_unresolved_items = [
        item for item in unresolved_items if item.decision_owner == DecisionOwner.DEVELOPER
    ]

    confirmed_scope = [f"{item.title}: {item.description}" for item in confirmed_items]
    superseded_scope = [f"{item.title}: {item.description}" for item in superseded_items]
    deferred_scope = [
        f"{item.title} — [Deferred to future phase]: {item.description}"
        for item in deferred_scope_items
    ]
    unresolved_decisions = [
        f"{item.title} — [To be confirmed]: {item.description}" for item in client_unresolved_items
    ]
    developer_notes = [
        f"{item.title} — [Developer responsibility]: {item.description}"
        for item in developer_unresolved_items
    ]
    question_pairs = _format_brief_clarification_question_pairs(
        requirements,
        clarification_questions,
    )
    client_questions = [
        f"{idx}. **{label}:** {q_text}"
        for idx, (label, q_text) in enumerate(question_pairs, start=1)
    ]
    client_question_entries = [
        f"{label}: {q_text}"
        for label, q_text in question_pairs
    ]
    deliverables = build_deliverables(requirements, category_by_id=category_by_id)

    if confirmed_items and client_unresolved_items:
        summary = (
            f"Project brief generated from {len(confirmed_items)} verified confirmed requirement(s); "
            f"{len(client_unresolved_items)} unresolved item(s) remain [To be confirmed]."
        )
    elif confirmed_items and developer_unresolved_items:
        summary = (
            f"Project brief generated from {len(confirmed_items)} verified confirmed requirement(s); "
            f"{len(developer_unresolved_items)} internal developer implementation note(s) recorded."
        )
    elif confirmed_items:
        summary = (
            f"Project brief generated from {len(confirmed_items)} verified confirmed requirement(s) "
            "with no unresolved decisions."
        )
    elif client_unresolved_items:
        summary = (
            "No confirmed requirements were verified from the original request. "
            f"{len(client_unresolved_items)} unresolved item(s) remain [To be confirmed]."
        )
    elif developer_unresolved_items:
        summary = (
            "No confirmed requirements were verified from the original request. "
            f"{len(developer_unresolved_items)} internal developer implementation note(s) recorded."
        )
    else:
        summary = "No requirements were extracted; project scope remains [To be confirmed]."

    rendered_markdown = _render_brief_markdown(
        summary=summary,
        confirmed_scope=confirmed_scope,
        unresolved_decisions=unresolved_decisions,
        deliverables=deliverables,
        superseded_scope=superseded_scope,
        deferred_scope=deferred_scope,
        client_questions=client_questions,
        developer_notes=developer_notes,
    )

    return ProjectBrief(
        summary=summary,
        confirmed_scope=confirmed_scope,
        superseded_scope=superseded_scope,
        unresolved_decisions=unresolved_decisions,
        future_phase_scope=deferred_scope,
        client_clarification_questions=client_question_entries,
        developer_notes=developer_notes,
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
    active_conflict_req_ids = {
        rid
        for conflict in conflict_outcome.conflicts
        if conflict.resolution_status != ConflictResolutionStatus.RESOLVED
        for rid in conflict.involved_requirement_ids
    } | set(conflict_outcome.conflict_target_by_id.values())
    classified_requirements = [
        req
        if req.status == RequirementStatus.CONFIRMED
        else (
            req.model_copy(update={"decision_owner": DecisionOwner.CLIENT})
            if req.id in active_conflict_req_ids
            else (
                req
                if req.decision_owner is not None
                else req.model_copy(
                    update={
                        "decision_owner": classify_decision_owner(
                            req,
                            original_request=verbatim_request,
                            category_by_id=verification.category_by_id,
                            conflict_involved_ids=active_conflict_req_ids,
                        )
                    }
                )
            )
        )
        for req in conflict_outcome.requirements
    ]
    questions, question_warnings = build_clarification_questions(
        requirements=classified_requirements,
        candidates=payload.clarification_questions,
        id_mapping=verification.id_mapping,
        category_by_id=verification.category_by_id,
        conflicts=conflict_outcome.conflicts,
        conflict_target_by_id=conflict_outcome.conflict_target_by_id,
        conflict_questions=conflict_outcome.suggested_questions,
        original_request=verbatim_request,
    )
    linked_conflicts = reconcile_conflict_questions(conflict_outcome.conflicts, questions)
    prioritization = prioritize_decisions(
        verbatim_request,
        classified_requirements,
        questions,
        linked_conflicts,
        category_by_id=verification.category_by_id,
    )
    brief = build_project_brief(
        prioritization.requirements,
        category_by_id=verification.category_by_id,
        clarification_questions=prioritization.clarification_questions,
    )

    return AnalysisResponse(
        original_request=verbatim_request,
        requirements=prioritization.requirements,
        clarification_questions=prioritization.clarification_questions,
        conflicts=prioritization.conflicts,
        prioritized_decisions=prioritization.prioritized_decisions,
        project_brief=brief,
        warnings=[*verification.warnings, *conflict_outcome.warnings, *question_warnings],
    )
