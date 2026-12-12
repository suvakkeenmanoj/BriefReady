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
    _confirmed_evidence_answers_missing_decision,
    infer_requirement_dimension,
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


_SCOPE_EXCLUSION_SPLIT_RE = re.compile(
    r"(?:"
    r"[.;!\n]+"
    r"|(?:\s*,\s*|\s+)\b(?:but|however|though|although|while)\b\s+"
    r"|,\s*\band\b\s+(?=(?:it|this|that|these|those|they|which)\b)"
    r"|\s+\band\b\s+(?=(?:it|this|that|these|those|they|which)\s+(?:is|are|will|would|should|may|might)\b)"
    r")",
    re.IGNORECASE,
)

_SCOPE_TRAILING_CONTEXT_RE = re.compile(
    r"\bfor\s+(?:the\s+)?(?:orders?|customers?|users?|admins?|products?|items?|store|website|app|clients?|checkout)\b",
    re.IGNORECASE,
)

_SCOPE_FRAGMENT_SPLIT_RE = re.compile(r"\s*(?:,|/|\band\b|\bor\b)\s*", re.IGNORECASE)

_SCOPE_WRAPPER_AND_PROPOSAL_WORDS = frozenset(
    {
        "this",
        "that",
        "these",
        "those",
        "it",
        "they",
        "which",
        "not",
        "part",
        "we",
        "our",
        "you",
        "your",
        "i",
        "my",
        "only",
        "also",
        "just",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "will",
        "would",
        "shall",
        "should",
        "may",
        "might",
        "can",
        "could",
        "the",
        "a",
        "an",
        "in",
        "on",
        "of",
        "to",
        "for",
        "with",
        "from",
        "by",
        "as",
        "feature",
        "features",
        "functionality",
        "functionalities",
        "capability",
        "capabilities",
        "option",
        "options",
        "item",
        "items",
        "requirement",
        "requirements",
        "phase",
        "future",
        "later",
        "v2",
        "mvp",
        "current",
        "initial",
        "optional",
        "planned",
        "additional",
        "extra",
        "1",
        "2",
        "consider",
        "considering",
        "considered",
        "add",
        "adding",
        "added",
        "include",
        "including",
        "included",
        "implement",
        "implementing",
        "implemented",
        "support",
        "supporting",
        "supported",
        "build",
        "building",
        "built",
        "generate",
        "generating",
        "generated",
        "create",
        "creating",
        "created",
        "use",
        "using",
        "used",
        "enable",
        "enabling",
        "enabled",
        "need",
        "needs",
        "needed",
        "want",
        "wants",
        "wanted",
        "require",
        "requires",
        "required",
    }
)

_GENERIC_CAPABILITY_ACTION_HEADS = frozenset(
    {
        "export",
        "download",
        "integration",
        "module",
        "system",
        "workflow",
        "tool",
        "service",
        "file",
        "support",
        "sync",
        "mode",
        "report",
    }
)

_SCOPE_PLURAL_NORMALIZE = {
    "spreadsheets": "spreadsheet",
    "exports": "export",
    "downloads": "download",
    "integrations": "integration",
    "modules": "module",
    "systems": "system",
    "workflows": "workflow",
    "tools": "tool",
    "services": "service",
    "files": "file",
    "reports": "report",
    "analytics": "analytics",
    "orders": "order",
    "customers": "customer",
    "users": "user",
    "admins": "admin",
    "products": "product",
    "payments": "payment",
    "receipts": "receipt",
    "pdfs": "pdf",
}

_SCOPE_TARGET_STOPWORDS = frozenset(
    {"the", "a", "an", "and", "or", "for", "of", "to", "in", "on", "with", "by", "as", "is", "are"}
)


def _normalize_scope_capability_tokens(
    text: str,
    *,
    strip_wrapper_words: bool = True,
    strip_action_heads: bool = False,
) -> frozenset[str]:
    """Tokenize capability terms with consistent plural folding for scope-exclusion matching."""
    cleaned = _SCOPE_TRAILING_CONTEXT_RE.sub(" ", text) if strip_wrapper_words else text
    tokens: set[str] = set()
    for raw in re.findall(r"[a-z0-9]+", cleaned.casefold()):
        if strip_wrapper_words and raw in _SCOPE_WRAPPER_AND_PROPOSAL_WORDS:
            continue
        if not strip_wrapper_words and raw in _SCOPE_TARGET_STOPWORDS:
            continue
        norm = _SCOPE_PLURAL_NORMALIZE.get(raw)
        if norm is None:
            if len(raw) > 4 and raw.endswith("s") and not raw.endswith(("ss", "us", "is", "cs")):
                norm = raw[:-1]
            else:
                norm = raw
        if strip_wrapper_words and norm in _SCOPE_WRAPPER_AND_PROPOSAL_WORDS:
            continue
        if strip_action_heads and norm in _GENERIC_CAPABILITY_ACTION_HEADS:
            continue
        tokens.add(norm)
    return frozenset(tokens)


def _clause_targets_positive_capability(
    clause_prefix: str,
    positive_tokens: frozenset[str],
) -> bool | None:
    """Return True if named fragment matches item, False if naming another capability, None if bare/pronominal."""
    has_named_fragment = False
    for fragment in _SCOPE_FRAGMENT_SPLIT_RE.split(clause_prefix):
        frag_tokens = _normalize_scope_capability_tokens(
            fragment,
            strip_wrapper_words=True,
            strip_action_heads=False,
        )
        if not frag_tokens:
            continue
        has_named_fragment = True
        specific_frag = frag_tokens - _GENERIC_CAPABILITY_ACTION_HEADS
        if specific_frag:
            if specific_frag <= positive_tokens:
                return True
        elif frag_tokens <= positive_tokens:
            return True
    return False if has_named_fragment else None


def _has_applicable_scope_exclusion(item: RequirementItem) -> bool:
    """Return True only when an out-of-current-scope clause targets this item rather than a separate feature."""
    if OUT_OF_CURRENT_SCOPE_RE.search(item.title):
        return True

    candidate_texts = [
        text.strip()
        for text in (item.description, item.evidence_quote, *(ev.quote for ev in item.evidence_items))
        if text and text.strip()
    ]
    unique_texts = list(dict.fromkeys(candidate_texts))
    if not unique_texts:
        return False

    exclusion_free_target_texts = [item.title]
    exclusion_clauses: list[tuple[list[str], int, str]] = []
    for text in unique_texts:
        if not OUT_OF_CURRENT_SCOPE_RE.search(text):
            exclusion_free_target_texts.append(text)
            continue
        clause_list = [
            clause.strip()
            for clause in _SCOPE_EXCLUSION_SPLIT_RE.split(text)
            if clause and clause.strip()
        ]
        for idx, clause in enumerate(clause_list):
            if OUT_OF_CURRENT_SCOPE_RE.search(clause):
                exclusion_clauses.append((clause_list, idx, clause))

    if not exclusion_clauses:
        return False

    positive_tokens = _normalize_scope_capability_tokens(
        " ".join(exclusion_free_target_texts),
        strip_wrapper_words=False,
        strip_action_heads=False,
    )
    for clause_list, idx, excl_clause in exclusion_clauses:
        match = OUT_OF_CURRENT_SCOPE_RE.search(excl_clause)
        if match is None:
            continue
        prefix = excl_clause[: match.start()]
        match_status = _clause_targets_positive_capability(prefix, positive_tokens)
        if match_status is True:
            return True
        if match_status is False:
            continue
        if idx == 0:
            return True
        prev_status = _clause_targets_positive_capability(clause_list[idx - 1], positive_tokens)
        if prev_status is not False:
            return True

    return False


def _is_explicitly_out_of_current_scope(item: RequirementItem) -> bool:
    return _has_applicable_scope_exclusion(item)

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
        "pricing_structure": frozenset({"retainer", "milestone", "installment", "schedule", "structure", "terms"}),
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


_UNCONFIRMED_PAYMENT_PROVIDER_RE = re.compile(
    r"\b("
    r"upi|stripe|razorpay|paypal|paytm|phonepe|cashfree|payu|square|adyen|braintree|"
    r"apple\s+pay|google\s+pay|cod|cash\s+on\s+delivery|"
    r"credit\s+cards?|debit\s+cards?|net\s*banking"
    r")\b",
    re.IGNORECASE,
)

_BUDGET_PRICING_SUBTOPIC_RE = re.compile(
    r"\b(?:pricing\s+structure|retainer|installments?|milestone\s+payments?|payment\s+terms)\b",
    re.IGNORECASE,
)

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


def _canonical_payment_providers(text: str) -> set[str]:
    """Extract canonicalized payment provider identifiers from text."""
    providers: set[str] = set()
    for match in _UNCONFIRMED_PAYMENT_PROVIDER_RE.finditer(text):
        norm = _WHITESPACE_RE.sub(" ", match.group(1).strip().casefold())
        if norm == "cash on delivery":
            norm = "cod"
        elif norm == "credit cards":
            norm = "credit card"
        elif norm == "debit cards":
            norm = "debit card"
        elif norm == "netbanking":
            norm = "net banking"
        providers.add(norm)
    return providers


def _effective_question_subfacet(
    item: RequirementItem,
    category_by_id: Mapping[str, str] | None,
) -> str | None:
    """Resolve question subfacet while keeping budget commercial-term items separate from checkout payments."""
    resolved = infer_requirement_subfacet(item, category_by_id)
    if (
        resolved == "payments"
        and (category_by_id or {}).get(item.id) == _BUDGET_CATEGORY
        and _BUDGET_PRICING_SUBTOPIC_RE.search(f"{item.title} {item.description}")
    ):
        return _BUDGET_CATEGORY
    return resolved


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
        if (
            (subfacet == "budget" or resolved_cats.get(item.id) == "budget")
            and _BUDGET_PRICING_SUBTOPIC_RE.search(item_text)
            and not _BUDGET_PRICING_SUBTOPIC_RE.search(_confirmed_dimension_text("budget"))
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
                confirmed_providers = _canonical_payment_providers(confirmed_text)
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
        elif subfacet == "budget" and _BUDGET_PRICING_SUBTOPIC_RE.search(item_text):
            if not _BUDGET_PRICING_SUBTOPIC_RE.search(confirmed_text):
                return False
        elif subfacet == "timeline_constraints" and _TIMELINE_MILESTONE_SUBTOPIC_RE.search(item_text):
            if not _TIMELINE_MILESTONE_SUBTOPIC_RE.search(confirmed_text):
                return False
        elif subfacet == "users_roles" and _ROLE_GRANULAR_PERMISSIONS_RE.search(item_text):
            if not _ROLE_PERMISSION_EVIDENCE_RE.search(confirmed_text):
                return False

        return True

    def _is_secondary_downgraded_conflict_sibling(item: RequirementItem) -> bool:
        if item.id in target_to_conflict or not item.evidence_note:
            return False
        match = _DOWNGRADED_CONFLICT_ID_RE.search(item.evidence_note)
        return bool(match and match.group("conflict_id") in active_conflict_ids)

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

        if _is_explicitly_out_of_current_scope(target_item):
            covered_item_ids.add(target_item.id)
            continue

        subfacet = _effective_question_subfacet(target_item, category_by_id)
        if _is_answered_in_confirmed_state(target_item, subfacet):
            covered_item_ids.add(target_item.id)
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

    if _has_applicable_scope_exclusion(item) or _NEGATED_TITLE_EXCLUSION_RE.search(title):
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
