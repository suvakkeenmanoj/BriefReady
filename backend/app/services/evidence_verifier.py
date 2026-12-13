"""Deterministic Python evidence verification and reclassification safeguards."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
import re
import unicodedata

from app.schemas.brief import (
    EvidenceItem,
    EvidenceSourceId,
    EvidenceStatus,
    ExtractedRequirementCandidate,
    ReclassificationRequest,
    RequirementItem,
    RequirementStatus,
)

_MIN_ALNUM_EVIDENCE_CHARS = 2

_PUNCTUATION_MAP = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201a": "'",
        "\u201b": "'",
        "\u2032": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u201e": '"',
        "\u201f": '"',
        "\u2033": '"',
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2015": "-",
        "\u2212": "-",
        "\u2026": "...",
        "\u00a0": " ",
        "\u2007": " ",
        "\u202f": " ",
    }
)

_IGNORED_CHARS = frozenset({"\u200b", "\u200c", "\u200d", "\ufeff", "\u00ad"})

_MIXED_PLATFORM_UI_RE = re.compile(
    r"(?P<left>(?:(?:work(?:s|ing)?\s+on|support(?:s|ing)?)\s+)?(?:desktop\s+and\s+mobile(?:\s+browsers?)?|mobile\s+and\s+desktop(?:\s+browsers?)?|ios\s+and\s+android(?:\s+apps?)?|web\s+and\s+mobile(?:\s+apps?)?))"
    r"\s*(?:,\s*and|and)\s+"
    r"(?P<right>(?:have\s+(?:a\s+)?|with\s+(?:a\s+)?|deliver\s+(?:a\s+)?|maintain\s+(?:a\s+)?|be\s+)?(?:clean|professional|modern|sleek|minimalist|premium|intuitive|attractive|user[- ]friendly|fast|super\s+fast)[^.;\n]*)",
    re.IGNORECASE,
)

_RESPONSIVE_PLATFORM_SUBFACET_RE = re.compile(
    r"(?:(?:work(?:s|ing)?\s+(?:properly\s+|well\s+|cleanly\s+)?on|support(?:s|ing)?|compatible\s+with)\s+)?"
    r"(?:desktops?\s+and\s+mobile(?:\s+(?:phones?|devices?|browsers?))?"
    r"|mobile(?:\s+(?:phones?|devices?|browsers?))?\s+and\s+desktops?"
    r"|ios\s+and\s+android(?:\s+(?:phones?|devices?|apps?))?"
    r"|web\s+and\s+mobile(?:\s+(?:apps?|browsers?))?)",
    re.IGNORECASE,
)

_UI_DESIGN_CONTEXT_RE = re.compile(
    r"\b(?:design|layout|interface|ui|ux|look|style|styling|appearance|aesthetic|visuals?|website|site|web\s+app|portal|store|storefront|brand)\b",
    re.IGNORECASE,
)

_CONCRETE_VISUAL_SPEC_RE = re.compile(
    r"(?:#[0-9a-fA-F]{3,8}\b"
    r"|\b(?:wcag(?:\s*(?:2\.[01]|a{1,3}))?|ada\b|section\s*508|screen\s*readers?|keyboard[- ]only|aria\b|"
    r"figma|storybook|sketch|tailwind|dark\s+mode\s+toggle|theme\s+switcher|"
    r"brand\s+guidelines?\s+(?:attached|provided|pdf|doc(?:ument)?)|"
    r"logo\s+(?:attached|provided)|provided\s+(?:logo|brand\s+guidelines?|design\s+files?))\b)",
    re.IGNORECASE,
)

_CONCRETE_CAPABILITY_OR_METRIC_RE = re.compile(
    r"(?:"
    r"\b\d+(?:\.\d+)?\s*(?:ms|s|sec|seconds?|minutes?|mins?|hours?|hrs?|days?|fps|px|rem|%|mb|gb|tb|rps|qps|users?|employees?|customers?|patients?|students?|concurrent)\b"
    r"|\b(?:cart|checkout|booking|appointment|reservation|registration|enrollment|onboarding|"
    r"search|login|sign[- ]in|dashboard|kanban|catalog|upload|audit\s+log|"
    r"api|export|csv|pdf|filter|notification|sms|email|whatsapp|upi|stripe|razorpay|"
    r"shipping|delivery|portfolio|database|postgres\w*|mysql|redis|aws|gcp|azure|vercel|render)\b"
    r")",
    re.IGNORECASE,
)

_GENERAL_SUBJECTIVE_CLAIM_RE = re.compile(
    r"\b("
    r"(?:super\s+|ultra[- ]?|very\s+)?fast|quick|speedy|snappy|high\s+performance|low\s+latency"
    r"|excellent\s+customer\s+service|great\s+customer\s+service|world[- ]class\s+(?:service|support)|top[- ]notch\s+(?:service|support)"
    r"|(?:improve|improv(?:ing|ed)|boost|enhanc(?:e|ing)|increas(?:e|ing))\s+(?:operational\s+|business\s+|team\s+|workflow\s+)?efficiency"
    r"|(?:streamlin(?:e|ing)|optimi[sz](?:e|ing))\s+(?:operations|workflows|processes)"
    r"|seamless\s+(?:experience|workflow|process)|frictionless|delightful|robust\s+and\s+reliable|high\s+quality"
    r")\b",
    re.IGNORECASE,
)

_CONCRETE_METRIC_OR_SLA_RE = re.compile(
    r"(?:"
    r"\b\d+(?:\.\d+)?\s*(?:ms|s|sec|seconds?|minutes?|mins?|hours?|hrs?|days?|%|rps|qps|mb|gb|concurrent|uptime)\b"
    r"|\b(?:wcag|hipaa|gdpr|dpdp|pci[- ]?dss|iso\s*27001|sla|24/7|within\s+\d+\s+(?:hours?|minutes?|seconds?))\b"
    r")",
    re.IGNORECASE,
)

_CONCRETE_FEATURE_VERB_NOUN_RE = re.compile(
    r"\b("
    r"book(?:ing)?\s+(?:appointments?|rooms?|tickets?|visits?|slots?)"
    r"|student\s+registration|course\s+enrollment|online\s+(?:payments?|checkout|booking|registration|application)"
    r"|generate\s+(?:invoices?|reports?|receipts?|exports?)|export\s+(?:csv|pdf|excel|reports?|data)"
    r"|role[- ]based\s+access|two[- ]factor|single\s+sign[- ]on"
    r")\b",
    re.IGNORECASE,
)

_SIMPLE_DESIGN_SUBFACET_RE = re.compile(
    r"\b(?:simple|minimal(?:ist)?|uncluttered)(?:\s+(?:and\s+(?:clean|minimal(?:ist)?|intuitive)\s+)?(?:design|layout|interface|ui))?\b",
    re.IGNORECASE,
)

_ATTRACTIVE_VISUAL_SUBFACET_RE = re.compile(
    r"\b(?:attractive|visually\s+appealing|eye[- ]catching|striking|stylish|sleek|modern|polished|aesthetic)(?:\s+(?:visual\s+)?(?:design|appearance|look|interface|ui|layout|styling))?\b",
    re.IGNORECASE,
)

_BRAND_IDENTITY_SUBFACET_RE = re.compile(
    r"\b(?:(?:reflect(?:s|ing)?|represent(?:s|ing)?|match(?:es|ing)?|express(?:es|ing)?|fit(?:s|ting)?|align(?:s|ed)?\s+with)\s+"
    r"(?:(?:our|the|their|this)\s+)?(?:(?P<prefix>[a-z0-9][a-z0-9'-]*(?:\s+[a-z0-9][a-z0-9'-]*){0,2})\s+)?brand(?:\s+(?:identity|guidelines?|aesthetic|look|style|personality|story|voice))?"
    r"|brand\s+(?:identity|guidelines?))\b",
    re.IGNORECASE,
)

_BRAND_GENERIC_PREFIX_WORDS = frozenset(
    {"our", "the", "a", "an", "new", "own", "existing", "company", "current", "visual"}
)

_SUBJECTIVE_DESIGN_CLAIM_RE = re.compile(
    r"\b(?:simple|clean|minimal(?:ist)?|uncluttered|attractive|modern|sleek|stylish|striking|"
    r"visually\s+appealing|eye[- ]catching|professional|premium|intuitive|user[- ]friendly|"
    r"aesthetic|polished|super\s+fast|very\s+fast)\b",
    re.IGNORECASE,
)

_MIXED_CAPACITY_SCALING_RE = re.compile(
    r"(?P<left>(?:initially\s+)?(?:support|handle|serve|accommodate|launch\s+(?:for|with))\s+(?:up\s+to\s+|at\s+least\s+)?\d[\d,]*\+?\s+(?:employees?|users?|staff|members?|customers?|patients?|concurrent\s+users?)(?:\s+initially)?)"
    r"\s*(?:,\s*and|and)\s+"
    r"(?P<right>[^.;\n]*\b(?:scale|scaling|scalability|grow|growth|expand|expansion|future|as\s+(?:the\s+)?(?:company|team|organization|business)\s+grows)[^.;\n]*)",
    re.IGNORECASE,
)

_DOMAIN_OWNED_CLAUSE_RE = re.compile(
    r"\b(?:(?:i|we)\s+)?(?:already\s+)?(?:own(?:s|ed)?|have|has|registered|purchased)\s+"
    r"(?:(?:a|an|our|the)\s+)?(?:(?:existing|registered|active|live|personal|company)\s+)?domain(?:\s+name)?\b",
    re.IGNORECASE,
)

_DOMAIN_NEGATED_CLAUSE_RE = re.compile(
    r"(?:"
    r"\b(?:do|does|did|have|has|will|would|could|should)\s+not\b[^.;,\n]{0,35}\bdomain(?:\s+name)?\b"
    r"|\b(?:don'?t|doesn'?t|didn'?t|haven'?t|hasn'?t|won'?t)\b[^.;,\n]{0,35}\bdomain(?:\s+name)?\b"
    r"|\b(?:no|without|neither|lack(?:s|ing)?|missing)\b[^.;,\n]{0,35}\bdomain(?:\s+name)?\b"
    r"|\bneeds?\s+to\s+(?:buy|purchase|register|acquire|get)\b[^.;,\n]{0,25}\bdomain(?:\s+name)?\b"
    r"|\bdomain(?:\s+name)?\b[^.;,\n]{0,30}\b(?:is|are)?\s*(?:not\s+(?:yet\s+)?(?:owned|purchased|registered)|undecided|tbd|missing|needed)\b"
    r")",
    re.IGNORECASE,
)

_HOSTING_UNDECIDED_CLAUSE_RE = re.compile(
    r"(?:"
    r"[^.;\n]*\b(?:have\s+not\s+(?:been\s+)?(?:decided|selected|chosen|picked|finalized)"
    r"|has\s+not\s+been\s+(?:decided|selected|chosen|picked|finalized)"
    r"|haven'?t\s+(?:decided|selected|chosen|picked)"
    r"|not\s+(?:yet\s+)?(?:decided|selected|chosen|picked|sure)"
    r"|undecided|tbd|pending|no\s+idea(?:\s+(?:where|which|what|about))?"
    r"|open\s+to(?:\s+(?:hosting\s+)?recommendations?)?"
    r"|need\s+advice(?:\s+(?:on|about|for))?"
    r"|still\s+(?:deciding|choosing|selecting|undecided)"
    r"|need\s+to\s+(?:select|choose|pick|decide))\b"
    r"[^.;\n]*\b(?:where\s+to\s+host|hosting(?:\s+provider|\s+recommendations?)?|host|server|cloud(?:\s+provider)?|deployment(?:\s+platform)?|platform)\b[^.;\n]*"
    r"|"
    r"[^.;\n]*\b(?:where\s+to\s+host|hosting(?:\s+provider|\s+recommendations?)?|host|server|cloud(?:\s+provider)?|deployment(?:\s+platform)?|platform)\b"
    r"[^.;\n]*\b(?:have\s+not\s+(?:been\s+)?(?:decided|selected|chosen|picked|finalized)"
    r"|has\s+not\s+been\s+(?:decided|selected|chosen|picked|finalized)"
    r"|haven'?t\s+(?:decided|selected|chosen|picked)"
    r"|not\s+(?:yet\s+)?(?:decided|selected|chosen|picked)"
    r"|(?:is|are)\s+(?:still\s+)?undecided|undecided|tbd|pending|recommendations?\s+welcome)\b[^.;\n]*"
    r")",
    re.IGNORECASE,
)

_DOMAIN_HOSTING_SEGMENT_SPLIT_RE = re.compile(
    r"\s*(?:,\s*(?:but|however|though|although|yet|and)\s+"
    r"|\s+\b(?:but|however|though|although|yet)\s+"
    r"|\s+\band\s+(?=(?:(?:i|we)\s+)?(?:have|has|haven'?t|not|still|already|own|registered|purchased|hosting|no\s+idea|open\s+to|need\s+advice)\b)"
    r"|[.!?;]+\s*)",
    re.IGNORECASE,
)

OUT_OF_CURRENT_SCOPE_RE = re.compile(
    r"\b("
    r"not\s+part\s+of\s+(?:the\s+)?(?:current|initial|phase\s*1|mvp|this)\s+scope"
    r"|not\s+in\s+(?:the\s+)?(?:current|initial|phase\s*1|mvp|this)\s+scope"
    r"|excluded\s+from\s+(?:the\s+)?(?:current|initial|phase\s*1|mvp|this)\s+scope"
    r"|out\s+of\s+(?:the\s+)?(?:current\s+)?scope"
    r"|outside\s+(?:the\s+)?(?:current|initial|phase\s*1|mvp|this)\s+scope"
    r"|(?:(?:is|are|will\s+be|remains?)\s+)?(?:explicitly\s+)?(?:deferred|postponed|pushed(?:\s+back)?|moved|slated)\s+(?:until|till|to|for)\s+(?:a\s+|the\s+)?(?:future\s+phase|later\s+(?:phase|release|milestone|stage)|phase\s*2|next\s+(?:phase|release|milestone|stage)|subsequent\s+(?:phase|release|milestone)|post[- ]launch)"
    r"|(?:will\s+be|scheduled\s+to\s+be|slated\s+to\s+be|planned\s+(?:to\s+be|for))\s+(?:implemented|built|added|introduced|released|launched)\s+(?:in|during|for|after)\s+(?:(?:a\s+|the\s+)?(?:future\s+phase|later\s+(?:phase|release|milestone|stage)|phase\s*2|next\s+(?:phase|release|milestone)|subsequent\s+(?:phase|release|milestone)|post[- ]launch|version\s*2|v2)|launch)"
    r"|(?:(?:is|are|will\s+be)\s+)?(?:targeted|reserved|held|saved|scoped|slated|scheduled|planned)\s+(?:exclusively\s+|strictly\s+)?(?:for|to|until)\s+(?:a\s+|the\s+)?(?:future\s+phase|future\s+phases|later\s+(?:phase|release|milestone|stage)|phase\s*2|next\s+(?:phase|release|milestone|version)|subsequent\s+(?:phase|release|milestone)|post[- ]launch|version\s*2|v2)"
    r"|(?:is|are|will\s+be)\s+(?:phase\s*2|a\s+future\s+phase|post[- ]launch\s+(?:only|scope)|in\s+(?:phase\s*2|a\s+future\s+phase|the\s+next\s+(?:phase|release|milestone)|version\s*2|v2)|for\s+(?:phase\s*2|a\s+future\s+phase|later\s+(?:phase|release)|version\s*2|v2))"
    r"|(?:(?:we|they|our\s+team|the\s+client)\s+)?(?:plan|plans|planning|intending|intend)\s+to\s+(?:introduce|add|build|implement|release|launch)\s+(?:this|that|it|[a-z0-9][a-z0-9\s-]{1,40})\s+(?:after\s+launch|post[- ]launch|in\s+phase\s*2|in\s+(?:a\s+)?future\s+phase|in\s+(?:a\s+)?later\s+(?:phase|release)|in\s+the\s+next\s+(?:phase|release|milestone))"
    r")\b",
    re.IGNORECASE,
)

UNCERTAIN_FUTURE_INTENT_RE = re.compile(
    r"\b("
    r"haven'?t\s+(?:yet\s+)?decided|have\s+not\s+(?:yet\s+)?decided|not\s+(?:yet\s+)?(?:decided|sure)|"
    r"undecided|uncertain|not\s+clear\s+whether|whether\s+(?:it\s+is|we\s+(?:need|want|should)|to\s+(?:add|include|build))"
    r")\b",
    re.IGNORECASE,
)

_SCOPE_CLAUSE_SPLIT_RE = re.compile(
    r"(?:"
    r"[.;!\n]+"
    r"|(?:\s*,\s*|\s+)\b(?:but|however|though|although|while)\b\s+"
    r"|,\s*\band\b\s+(?=(?:it|this|that|these|those|they|which)\b)"
    r"|\s+\band\b\s+(?=(?:it|this|that|these|those|they|which)\s+(?:is|are|will|would|can|could|should|may|might|does|do)\b)"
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
        "does",
        "do",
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

_SIBLING_MODALITY_HEADS = _GENERIC_CAPABILITY_ACTION_HEADS - {"support"}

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

_GENERIC_SCOPE_SUBJECT_TOKENS = _SCOPE_WRAPPER_AND_PROPOSAL_WORDS


def _has_substantive_alnum_content(norm_quote: str) -> bool:
    """Return True when normalized quote contains at least `_MIN_ALNUM_EVIDENCE_CHARS` alphanumeric characters."""
    alnum_count = sum(1 for ch in norm_quote if ch.isalnum())
    return alnum_count >= _MIN_ALNUM_EVIDENCE_CHARS


def _is_raw_span_boundary_aligned(source_text: str, start_offset: int, end_offset: int, norm_quote: str) -> bool:
    """Ensure a direct source slice respects word and Unicode combining-sequence boundaries."""
    if not norm_quote:
        return False
    if 0 <= start_offset < len(source_text) and unicodedata.combining(source_text[start_offset]) != 0:
        return False
    if norm_quote[0].isalnum():
        idx = start_offset - 1
        while idx >= 0 and (
            source_text[idx] in _IGNORED_CHARS or unicodedata.combining(source_text[idx]) != 0
        ):
            idx -= 1
        if idx >= 0 and source_text[idx].isalnum():
            return False

    right_idx = end_offset
    while right_idx < len(source_text) and source_text[right_idx] in _IGNORED_CHARS:
        right_idx += 1
    if right_idx < len(source_text) and unicodedata.combining(source_text[right_idx]) != 0:
        return False
    if norm_quote[-1].isalnum() and right_idx < len(source_text) and source_text[right_idx].isalnum():
        return False
    return True


def _validate_existing_verified_evidence_item(
    sources: Mapping[str, str],
    ev: EvidenceItem,
) -> bool:
    """Strictly validate a pre-existing VERIFIED EvidenceItem against active sources before preserving its span."""
    if ev.verification_status != EvidenceStatus.VERIFIED:
        return False
    if not isinstance(ev.source_id, EvidenceSourceId):
        return False
    try:
        resolved_source = EvidenceSourceId(ev.source_id.value)
    except ValueError:
        return False

    source_text = sources.get(resolved_source.value)
    if ev.start_offset is None or ev.end_offset is None:
        return False

    if source_text is None:
        # Sequential refinements carry prior-stage clarification quotes without archiving full chat transcripts.
        if resolved_source != EvidenceSourceId.PREVIOUS_ACCEPTED_STAGE:
            return False
        if not (0 <= ev.start_offset < ev.end_offset):
            return False
        if (ev.end_offset - ev.start_offset) != len(ev.quote):
            return False
        if unicodedata.combining(ev.quote[0]) != 0:
            return False
        norm_quote, _ = _normalize_with_spans(ev.quote)
        return _has_substantive_alnum_content(norm_quote)

    if not (0 <= ev.start_offset < ev.end_offset <= len(source_text)):
        return False
    if source_text[ev.start_offset : ev.end_offset] != ev.quote:
        return False

    norm_quote, _ = _normalize_with_spans(ev.quote)
    if not _has_substantive_alnum_content(norm_quote):
        return False
    return _is_raw_span_boundary_aligned(source_text, ev.start_offset, ev.end_offset, norm_quote)


_FUTURE_CONSIDERATION_RE = re.compile(
    r"\b(?:may|might|could)\s+(?:consider|add|integrate|include)|future\s+phase|phase\s*2|later\s+phase\b",
    re.IGNORECASE,
)


def _normalize_scope_capability_tokens(
    text: str,
    *,
    strip_wrapper_words: bool = True,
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
        tokens.add(norm)
    return frozenset(tokens)


def _normalize_subject_tokens(text: str) -> set[str]:
    return set(_normalize_scope_capability_tokens(text, strip_wrapper_words=True))


def _clause_targets_positive_capability(
    clause_prefix: str,
    positive_tokens: frozenset[str] | set[str],
) -> bool | None:
    """Return True if named fragment matches item, False if naming another capability, None if bare/pronominal."""
    has_named_fragment = False
    for fragment in _SCOPE_FRAGMENT_SPLIT_RE.split(clause_prefix):
        frag_tokens = _normalize_scope_capability_tokens(fragment, strip_wrapper_words=True)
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


def _is_scope_exclusion_clause_applicable(
    clause: str,
    target_tokens: set[str] | frozenset[str],
) -> bool:
    """Return True if an out-of-current-scope clause applies to the item rather than a separate named feature."""
    match = OUT_OF_CURRENT_SCOPE_RE.search(clause)
    if match is None:
        return False
    prefix = clause[: match.start()]
    status = _clause_targets_positive_capability(prefix, target_tokens)
    if status is None:
        return True
    return status


def _extract_scope_probe(
    clause: str,
    pattern: re.Pattern[str],
    *,
    strip_pattern_from_full_clause: bool,
) -> str | None:
    """Extract the capability subject fragment targeted by a scope exclusion or future marker."""
    if strip_pattern_from_full_clause:
        return pattern.sub(" ", clause)
    match = pattern.search(clause)
    if match is None:
        return None
    return clause[: match.start()]


def _has_applicable_scope_pattern(
    item_title: str,
    item_description: str,
    passages: Sequence[str],
    *,
    confirmed_clause_text: str = "",
    pattern: re.Pattern[str] = OUT_OF_CURRENT_SCOPE_RE,
    strip_pattern_from_full_clause: bool = False,
) -> bool:
    """Return True only when an out-of-scope or future-phase clause targets this item rather than an unrelated feature."""
    if pattern.search(item_title):
        return True

    base_sources = [
        text.strip()
        for text in (item_description, confirmed_clause_text)
        if text and text.strip()
    ]
    unique_passages = list(
        dict.fromkeys(text.strip() for text in passages if text and text.strip())
    )
    if not base_sources and not unique_passages:
        return False

    base_target_texts = [item_title]
    matched_clauses: list[tuple[list[str], int, str]] = []

    def _split_clauses(text: str) -> list[str]:
        return [
            clause.strip()
            for clause in _SCOPE_CLAUSE_SPLIT_RE.split(text)
            if clause and clause.strip()
        ]

    for text in dict.fromkeys(base_sources):
        clause_list = _split_clauses(text)
        for idx, clause in enumerate(clause_list):
            if pattern.search(clause):
                matched_clauses.append((clause_list, idx, clause))
            if not (OUT_OF_CURRENT_SCOPE_RE.search(clause) or _FUTURE_CONSIDERATION_RE.search(clause)):
                base_target_texts.append(clause)

    base_tokens = _normalize_scope_capability_tokens(
        " ".join(base_target_texts),
        strip_wrapper_words=False,
    )
    specific_base = base_tokens - _GENERIC_CAPABILITY_ACTION_HEADS

    attributable_passage_clauses: list[str] = []
    passage_affirmative_clauses: list[tuple[str, frozenset[str]]] = []

    for text in unique_passages:
        clause_list = _split_clauses(text)
        for idx, clause in enumerate(clause_list):
            if pattern.search(clause):
                matched_clauses.append((clause_list, idx, clause))
            if OUT_OF_CURRENT_SCOPE_RE.search(clause) or _FUTURE_CONSIDERATION_RE.search(clause):
                continue
            clause_tokens = _normalize_scope_capability_tokens(clause, strip_wrapper_words=True)
            clause_specific = clause_tokens - _GENERIC_CAPABILITY_ACTION_HEADS
            if clause_tokens:
                passage_affirmative_clauses.append((clause, clause_tokens))
            if clause_specific & specific_base:
                attributable_passage_clauses.append(clause)

    if not matched_clauses:
        return False

    positive_tokens = _normalize_scope_capability_tokens(
        " ".join([*base_target_texts, *attributable_passage_clauses]),
        strip_wrapper_words=False,
    )

    probes: list[str] = []
    for clause_list, idx, matched_clause in matched_clauses:
        if UNCERTAIN_FUTURE_INTENT_RE.search(matched_clause) and not re.search(
            r"\b(?:not\s+part\s+of|not\s+in|excluded\s+from|out\s+of|outside)\b[^.;\n]*\bscope\b",
            matched_clause,
            re.IGNORECASE,
        ):
            continue
        probe = _extract_scope_probe(
            matched_clause,
            pattern,
            strip_pattern_from_full_clause=strip_pattern_from_full_clause,
        )
        if probe is None:
            continue
        probes.append(probe)
        match_status = _clause_targets_positive_capability(probe, positive_tokens)
        if match_status is True:
            return True
        if match_status is False:
            if not passage_affirmative_clauses:
                probe_tokens = _normalize_scope_capability_tokens(probe, strip_wrapper_words=True)
                probe_specific = probe_tokens - _GENERIC_CAPABILITY_ACTION_HEADS
                shared_specific = probe_specific & specific_base
                if shared_specific and not (probe_tokens & (base_tokens & _SIBLING_MODALITY_HEADS) - shared_specific):
                    return True
            continue
        if idx == 0:
            return True
        prev_status = _clause_targets_positive_capability(clause_list[idx - 1], positive_tokens)
        if prev_status is not False:
            return True

    # If the item uses an abstract label without literal passage token overlap (e.g.
    # "Cross-device compatibility" backed solely by "Support desktop browsers. Desktop
    # browser support is not part of the current scope."), check whether every
    # affirmative passage clause is itself negated by an explicit exclusion probe
    # without crossing distinct sibling modalities (e.g. Spreadsheet vs PDF Export).
    if not attributable_passage_clauses and passage_affirmative_clauses and probes:
        base_sibling_heads = base_tokens & _SIBLING_MODALITY_HEADS
        eligible_probes: list[str] = []
        for probe in probes:
            probe_tokens = _normalize_scope_capability_tokens(probe, strip_wrapper_words=True)
            probe_specific = probe_tokens - _GENERIC_CAPABILITY_ACTION_HEADS
            sibling_mismatch = bool(
                (probe_tokens & base_sibling_heads)
                and specific_base
                and not (probe_specific & specific_base)
            )
            if not sibling_mismatch:
                eligible_probes.append(probe)

        if eligible_probes and all(
            any(
                _clause_targets_positive_capability(probe, aff_tokens) is True
                for probe in eligible_probes
            )
            for _, aff_tokens in passage_affirmative_clauses
        ):
            return True

    return False


def _is_scope_exclusion_applicable_to_text(
    item_title: str,
    item_description: str,
    passages: Sequence[str],
    confirmed_clause_text: str = "",
) -> bool:
    """Return True when title or an applicable clause in description, confirmed text, or passages excludes this item from scope."""
    return _has_applicable_scope_pattern(
        item_title,
        item_description,
        passages,
        confirmed_clause_text=confirmed_clause_text,
        pattern=OUT_OF_CURRENT_SCOPE_RE,
        strip_pattern_from_full_clause=False,
    )


def _is_scope_exclusion_applicable_to_item(
    item: RequirementItem,
    confirmed_clause_text: str = "",
) -> bool:
    """Check whether a RequirementItem carries an applicable current-scope exclusion."""
    return _is_scope_exclusion_applicable_to_text(
        item.title,
        item.description,
        _candidate_item_quotes(item),
        confirmed_clause_text=confirmed_clause_text,
    )


@dataclass(frozen=True)
class QuoteVerificationResult:
    """Result of verifying a candidate quotation against a named source."""

    is_verified: bool
    matched_quote: str | None
    reason: str | None = None
    start_offset: int | None = None
    end_offset: int | None = None
    source_id: str | None = None


@dataclass(frozen=True)
class VerificationOutcome:
    """Verified requirement items, resolved ID map, category hints, and verification warnings."""

    requirements: list[RequirementItem] = field(default_factory=list)
    id_mapping: dict[str, str] = field(default_factory=dict)
    category_by_id: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def _normalize_with_spans(text: str) -> tuple[str, list[tuple[int, int]]]:
    """Normalize text for deterministic matching while tracking original character spans."""
    clusters: list[tuple[int, int]] = []
    idx = 0
    total = len(text)
    while idx < total:
        start = idx
        idx += 1
        while idx < total and unicodedata.combining(text[idx]) != 0:
            idx += 1
        clusters.append((start, idx))

    normalized_chars: list[str] = []
    spans: list[tuple[int, int]] = []

    for start, end in clusters:
        raw_cluster = "".join(ch for ch in text[start:end] if ch not in _IGNORED_CHARS)
        if not raw_cluster:
            continue

        mapped = unicodedata.normalize("NFKC", raw_cluster).translate(_PUNCTUATION_MAP).casefold()
        for ch in mapped:
            if ch.isspace():
                if normalized_chars and normalized_chars[-1] != " ":
                    normalized_chars.append(" ")
                    spans.append((start, end))
            else:
                normalized_chars.append(ch)
                spans.append((start, end))

    while normalized_chars and normalized_chars[-1] == " ":
        normalized_chars.pop()
        spans.pop()

    return "".join(normalized_chars), spans


def _has_word_boundaries(norm_source: str, start_idx: int, norm_quote: str) -> bool:
    """Prevent partial-word substring spoofing (e.g., matching 'ini' inside 'clinic')."""
    end_idx = start_idx + len(norm_quote)
    left_ok = (
        not norm_quote[0].isalnum()
        or start_idx == 0
        or not norm_source[start_idx - 1].isalnum()
    )
    right_ok = (
        not norm_quote[-1].isalnum()
        or end_idx == len(norm_source)
        or not norm_source[end_idx].isalnum()
    )
    return left_ok and right_ok


def find_all_quote_matches(
    source_text: str,
    candidate_quote: str | None,
) -> list[tuple[int, int, str]]:
    """Locate every non-overlapping whole-word match of `candidate_quote` in `source_text`."""
    if candidate_quote is None or not candidate_quote.strip():
        return []

    norm_quote, _ = _normalize_with_spans(candidate_quote)
    if not _has_substantive_alnum_content(norm_quote):
        return []

    norm_source, source_spans = _normalize_with_spans(source_text)
    if len(norm_source) < len(norm_quote):
        return []

    matches: list[tuple[int, int, str]] = []
    search_from = 0
    while search_from <= len(norm_source) - len(norm_quote):
        pos = norm_source.find(norm_quote, search_from)
        if pos == -1:
            break

        if _has_word_boundaries(norm_source, pos, norm_quote):
            orig_start = source_spans[pos][0]
            orig_end = source_spans[pos + len(norm_quote) - 1][1]
            matches.append((orig_start, orig_end, source_text[orig_start:orig_end]))
            search_from = pos + len(norm_quote)
        else:
            search_from = pos + 1

    return matches


def verify_quote_in_sources(
    sources: Mapping[str, str],
    candidate_quote: str | None,
    *,
    source_id: str = EvidenceSourceId.ORIGINAL_REQUEST.value,
    excluded_spans: set[tuple[str, int, int]] | None = None,
) -> QuoteVerificationResult:
    """Verify `candidate_quote` strictly against the named `source_id` without cross-source fallback."""
    source_text = sources.get(source_id)
    if source_text is None:
        return QuoteVerificationResult(
            is_verified=False,
            matched_quote=None,
            reason=f"Unknown evidence source '{source_id}'.",
            source_id=source_id,
        )

    if candidate_quote is None or not candidate_quote.strip():
        return QuoteVerificationResult(
            is_verified=False,
            matched_quote=None,
            reason="No supporting quotation was provided.",
            source_id=source_id,
        )

    norm_quote, _ = _normalize_with_spans(candidate_quote)
    if not _has_substantive_alnum_content(norm_quote):
        return QuoteVerificationResult(
            is_verified=False,
            matched_quote=None,
            reason="Supporting quotation does not contain substantive text.",
            source_id=source_id,
        )

    matches = find_all_quote_matches(source_text, candidate_quote)
    if not matches:
        missing_reason = (
            "Supporting quotation could not be verified in the original request."
            if source_id == EvidenceSourceId.ORIGINAL_REQUEST.value
            else f"Supporting quotation could not be verified in source '{source_id}'."
        )
        return QuoteVerificationResult(
            is_verified=False,
            matched_quote=None,
            reason=missing_reason,
            source_id=source_id,
        )

    chosen = matches[0]
    if excluded_spans:
        for match in matches:
            if (source_id, match[0], match[1]) not in excluded_spans:
                chosen = match
                break

    orig_start, orig_end, exact_slice = chosen
    return QuoteVerificationResult(
        is_verified=True,
        matched_quote=exact_slice,
        start_offset=orig_start,
        end_offset=orig_end,
        source_id=source_id,
    )


def verify_quote(original_request: str, candidate_quote: str | None) -> QuoteVerificationResult:
    """Verify deterministically that `candidate_quote` originates from `original_request`."""
    return verify_quote_in_sources(
        {EvidenceSourceId.ORIGINAL_REQUEST.value: original_request},
        candidate_quote,
        source_id=EvidenceSourceId.ORIGINAL_REQUEST.value,
    )


def verify_candidate_evidence_across_sources(
    sources: Mapping[str, str],
    quote_candidates: Sequence[tuple[str, str]],
    *,
    excluded_spans: set[tuple[str, int, int]] | None = None,
) -> tuple[list[EvidenceItem], list[str]]:
    """Verify source-tagged quote candidates strictly against active named sources without cross-source fallback."""
    verified_items: list[EvidenceItem] = []
    failure_reasons: list[str] = []
    seen_spans: set[tuple[str, int, int]] = set(excluded_spans or ())

    for raw_source_id, candidate_quote in quote_candidates:
        normalized_source = raw_source_id.strip() if isinstance(raw_source_id, str) else ""
        if normalized_source == EvidenceSourceId.PREVIOUS_ACCEPTED_STAGE.value:
            failure_reasons.append(
                "Evidence source 'previous_accepted_stage' cannot be verified as new extraction evidence."
            )
            continue

        try:
            source_enum = EvidenceSourceId(normalized_source)
        except ValueError:
            failure_reasons.append(f"Unknown evidence source '{raw_source_id}'.")
            continue

        res = verify_quote_in_sources(
            sources,
            candidate_quote,
            source_id=source_enum.value,
            excluded_spans=seen_spans,
        )
        if not res.is_verified or res.matched_quote is None:
            failure_reasons.append(
                res.reason or f"Supporting quotation could not be verified in source '{source_enum.value}'."
            )
            continue

        verified_item = _build_verified_evidence_item(res, source_id=source_enum.value)
        span_key = (
            verified_item.source_id.value,
            verified_item.start_offset or 0,
            verified_item.end_offset or 0,
        )
        if span_key in seen_spans:
            continue
        seen_spans.add(span_key)
        verified_items.append(verified_item)

    return verified_items, failure_reasons


def _find_quote_within_evidence_span(
    original_request: str,
    passage: EvidenceItem | None,
    substring: str,
) -> QuoteVerificationResult:
    """Verify a matched split substring within its owning verified passage span when available."""
    if (
        passage is not None
        and passage.source_id == EvidenceSourceId.ORIGINAL_REQUEST
        and passage.start_offset is not None
        and passage.end_offset is not None
        and 0 <= passage.start_offset < passage.end_offset <= len(original_request)
    ):
        local_matches = find_all_quote_matches(
            original_request[passage.start_offset : passage.end_offset],
            substring,
        )
        if local_matches:
            rel_start, rel_end, exact_slice = local_matches[0]
            abs_start = passage.start_offset + rel_start
            abs_end = passage.start_offset + rel_end
            if original_request[abs_start:abs_end] == exact_slice:
                return QuoteVerificationResult(
                    is_verified=True,
                    matched_quote=exact_slice,
                    start_offset=abs_start,
                    end_offset=abs_end,
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST.value,
                )
    return verify_quote(original_request, substring)


def _resolve_unique_id(raw_id: str, index: int, used_ids: set[str]) -> str:
    """Produce a deterministic unique requirement identifier."""
    candidate = raw_id.strip()
    if candidate and candidate not in used_ids:
        used_ids.add(candidate)
        return candidate

    seq = index + 1
    generated = f"req-{seq}"
    while generated in used_ids:
        seq += 1
        generated = f"req-{seq}"
    used_ids.add(generated)
    return generated


def _build_verified_evidence_item(
    result: QuoteVerificationResult,
    *,
    source_id: str = EvidenceSourceId.ORIGINAL_REQUEST.value,
) -> EvidenceItem:
    """Construct a verified EvidenceItem from a positive QuoteVerificationResult."""
    resolved_source = result.source_id or source_id
    assert result.matched_quote is not None
    assert result.start_offset is not None and result.end_offset is not None
    return EvidenceItem(
        source_id=EvidenceSourceId(resolved_source),
        quote=result.matched_quote,
        start_offset=result.start_offset,
        end_offset=result.end_offset,
        verification_status=EvidenceStatus.VERIFIED,
    )


def _candidate_item_quotes(item: RequirementItem) -> list[str]:
    """Return distinct non-blank quote texts associated with a RequirementItem."""
    quotes: list[str] = []
    seen: set[str] = set()
    for raw in [item.evidence_quote, *(ev.quote for ev in item.evidence_items)]:
        if raw and raw.strip() and raw not in seen:
            seen.add(raw)
            quotes.append(raw)
    return quotes


def _verify_candidate_passages(
    sources: Mapping[str, str],
    candidate: ExtractedRequirementCandidate,
    *,
    source_id: str = EvidenceSourceId.ORIGINAL_REQUEST.value,
) -> tuple[list[EvidenceItem], list[str], str]:
    """Verify all candidate quotes for one requirement and deduplicate spans."""
    raw_quotes: list[str] = []
    seen_raw: set[str] = set()
    for raw in [candidate.evidence_quote, *candidate.evidence_quotes]:
        if raw is None or not raw.strip():
            continue
        key = raw.strip()
        if key not in seen_raw:
            seen_raw.add(key)
            raw_quotes.append(raw)

    if not raw_quotes:
        return [], [], "No supporting quotation was provided."

    verified_items: list[EvidenceItem] = []
    seen_spans: set[tuple[str, int, int]] = set()
    rejection_reasons: list[str] = []

    for raw_quote in raw_quotes:
        res = verify_quote_in_sources(sources, raw_quote, source_id=source_id)
        if res.is_verified and res.matched_quote is not None:
            ev_item = _build_verified_evidence_item(res, source_id=source_id)
            span_key = (ev_item.source_id.value, ev_item.start_offset or 0, ev_item.end_offset or 0)
            if span_key not in seen_spans:
                seen_spans.add(span_key)
                verified_items.append(ev_item)
        else:
            rejection_reasons.append(
                res.reason or "Supporting quotation could not be verified in the original request."
            )

    primary_failure = (
        rejection_reasons[0]
        if rejection_reasons
        else "Supporting quotation could not be verified in the original request."
    )
    return verified_items, rejection_reasons, primary_failure


def _evidence_spans_overlap(a: EvidenceItem, b: EvidenceItem) -> bool:
    if a.source_id != b.source_id:
        return False
    if a.start_offset is None or a.end_offset is None or b.start_offset is None or b.end_offset is None:
        return False
    return max(a.start_offset, b.start_offset) < min(a.end_offset, b.end_offset)


def _collect_additional_verified_passages(
    item: RequirementItem,
    primary_evidence: EvidenceItem,
    split_source_passage: EvidenceItem | None,
    *,
    excluded_patterns: Sequence[re.Pattern[str]] = (),
    sibling_evidence: EvidenceItem | None = None,
) -> list[EvidenceItem]:
    """Retain verified non-split supporting passages while excluding unrelated scope exclusions and sibling clauses."""
    retained: list[EvidenceItem] = [primary_evidence]
    seen_spans: set[tuple[str, int, int]] = {
        (
            primary_evidence.source_id.value,
            primary_evidence.start_offset or 0,
            primary_evidence.end_offset or 0,
        )
    }

    for ev in item.evidence_items:
        span_key = (ev.source_id.value, ev.start_offset or 0, ev.end_offset or 0)
        if span_key in seen_spans:
            continue
        if _evidence_spans_overlap(ev, primary_evidence):
            continue
        if split_source_passage is not None and _evidence_spans_overlap(ev, split_source_passage):
            continue
        if sibling_evidence is not None and _evidence_spans_overlap(ev, sibling_evidence):
            continue
        if OUT_OF_CURRENT_SCOPE_RE.search(ev.quote):
            continue
        if any(pattern.search(ev.quote) for pattern in excluded_patterns):
            continue
        seen_spans.add(span_key)
        retained.append(ev)
    return retained


def _build_split_unclear_children(
    item: RequirementItem,
    split_source_passage: EvidenceItem | None,
    left_res: QuoteVerificationResult,
    right_res: QuoteVerificationResult,
    *,
    confirmed_id: str,
    confirmed_title: str,
    confirmed_description: str,
    unclear_title: str,
    unclear_extra_exclusion_patterns: Sequence[re.Pattern[str]] = (),
    confirmed_extra_exclusion_patterns: Sequence[re.Pattern[str]] = (),
) -> list[RequirementItem]:
    """Assemble CONFIRMED + UNCLEAR split items while preserving applicable verified extra passages."""
    confirmed_primary = _build_verified_evidence_item(left_res)
    unclear_primary = _build_verified_evidence_item(right_res)

    confirmed_items = _collect_additional_verified_passages(
        item,
        confirmed_primary,
        split_source_passage,
        excluded_patterns=confirmed_extra_exclusion_patterns,
        sibling_evidence=unclear_primary,
    )
    # Attach extra context to the unclear half only when it does not duplicate the confirmed half or confirmed items
    confirmed_spans = {
        (ev.source_id.value, ev.start_offset or 0, ev.end_offset or 0) for ev in confirmed_items
    }
    unclear_items = _collect_additional_verified_passages(
        item,
        unclear_primary,
        split_source_passage,
        excluded_patterns=unclear_extra_exclusion_patterns,
        sibling_evidence=confirmed_primary,
    )
    unclear_items = [
        unclear_items[0],
        *[
            ev
            for ev in unclear_items[1:]
            if (ev.source_id.value, ev.start_offset or 0, ev.end_offset or 0) not in confirmed_spans
        ],
    ]

    return [
        RequirementItem(
            id=confirmed_id,
            title=confirmed_title,
            description=confirmed_description,
            status=RequirementStatus.CONFIRMED,
            evidence_quote=left_res.matched_quote,
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_items=confirmed_items,
        ),
        RequirementItem(
            id=item.id,
            title=unclear_title,
            description=item.description,
            status=RequirementStatus.UNCLEAR,
            evidence_quote=right_res.matched_quote,
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_items=unclear_items,
            evidence_note=item.evidence_note,
        ),
    ]


_SUBJECTIVE_UI_HINT_RE = re.compile(
    r"\b(?:clean|professional|modern|sleek|minimalist|premium|intuitive|attractive|user[- ]friendly|aesthetic|visual|animation|polish|ui)\b",
    re.IGNORECASE,
)
_SCALING_HINT_RE = re.compile(
    r"\b(?:scale|scaling|scalability|grow|growth|expand|expansion|future|phase\s*2)\b",
    re.IGNORECASE,
)


def _split_mixed_unclear_item(
    original_request: str,
    item: RequirementItem,
    used_ids: set[str],
    category_by_id: dict[str, str],
) -> list[RequirementItem] | None:
    """Split verified items combining distinct concrete + subjective clauses."""
    if item.status not in (RequirementStatus.UNCLEAR, RequirementStatus.CONFIRMED):
        return None
    if item.evidence_status != EvidenceStatus.VERIFIED:
        return None

    passage_pairs: list[tuple[str, EvidenceItem | None]] = (
        [(ev.quote, ev) for ev in item.evidence_items]
        if item.evidence_items
        else [(q, None) for q in _candidate_item_quotes(item)]
    )
    if not passage_pairs:
        return None

    for quote_text, split_passage in passage_pairs:
        platform_match = _MIXED_PLATFORM_UI_RE.search(quote_text)
        if platform_match is not None:
            left_res = _find_quote_within_evidence_span(
                original_request, split_passage, platform_match.group("left")
            )
            right_res = _find_quote_within_evidence_span(
                original_request, split_passage, platform_match.group("right")
            )
            if (
                left_res.is_verified
                and left_res.matched_quote is not None
                and right_res.is_verified
                and right_res.matched_quote is not None
            ):
                if _is_scope_exclusion_applicable_to_item(
                    item,
                    confirmed_clause_text=left_res.matched_quote,
                ):
                    return None
                confirmed_id = _resolve_unique_id(f"{item.id}-confirmed", len(used_ids), used_ids)
                category_by_id.setdefault(confirmed_id, "functional_scope")
                if item.id not in category_by_id:
                    category_by_id[item.id] = "design_ux"
                return _build_split_unclear_children(
                    item,
                    split_passage,
                    left_res,
                    right_res,
                    confirmed_id=confirmed_id,
                    confirmed_title="Responsive Desktop and Mobile Browser Support",
                    confirmed_description="Verified cross-device support explicitly stated in the client request.",
                    unclear_title="Visual Design and Interface Polish",
                    confirmed_extra_exclusion_patterns=(_SUBJECTIVE_UI_HINT_RE,),
                )

        capacity_match = _MIXED_CAPACITY_SCALING_RE.search(quote_text)
        if capacity_match is not None:
            left_res = _find_quote_within_evidence_span(
                original_request, split_passage, capacity_match.group("left")
            )
            right_res = _find_quote_within_evidence_span(
                original_request, split_passage, capacity_match.group("right")
            )
            if (
                left_res.is_verified
                and left_res.matched_quote is not None
                and right_res.is_verified
                and right_res.matched_quote is not None
            ):
                if _is_scope_exclusion_applicable_to_item(
                    item,
                    confirmed_clause_text=left_res.matched_quote,
                ):
                    return None
                confirmed_id = _resolve_unique_id(f"{item.id}-confirmed", len(used_ids), used_ids)
                category_by_id.setdefault(confirmed_id, "functional_scope")
                return _build_split_unclear_children(
                    item,
                    split_passage,
                    left_res,
                    right_res,
                    confirmed_id=confirmed_id,
                    confirmed_title="Initial User Capacity",
                    confirmed_description="Concrete initial user capacity stated in the client request.",
                    unclear_title="Future Scalability Expectations",
                    confirmed_extra_exclusion_patterns=(_SCALING_HINT_RE,),
                )

    return None


def _build_brand_subfacet_title(raw_prefix: str | None) -> str:
    if not raw_prefix:
        return "Brand identity and visual guidelines"
    words = [
        word
        for word in raw_prefix.strip().split()
        if word.casefold() not in _BRAND_GENERIC_PREFIX_WORDS
    ]
    if not words:
        return "Brand identity and visual guidelines"
    brand_phrase = " ".join(words)
    return f"{brand_phrase[0].upper()}{brand_phrase[1:]} brand identity and guidelines"


def _spans_overlap_ranges(
    span_a: tuple[str, int, int],
    span_b: tuple[str, int, int],
) -> bool:
    return span_a[0] == span_b[0] and max(span_a[1], span_b[1]) < min(span_a[2], span_b[2])


def _split_compound_design_subfacets(
    original_request: str,
    item: RequirementItem,
    used_ids: set[str],
    category_by_id: dict[str, str],
) -> tuple[list[RequirementItem], str | None] | None:
    """Decompose compound device-support + subjective aesthetic/brand items into subfacets with exact offsets."""
    if item.evidence_status != EvidenceStatus.VERIFIED:
        return None
    if item.status not in (RequirementStatus.CONFIRMED, RequirementStatus.UNCLEAR):
        return None

    passage_pairs: list[tuple[str, EvidenceItem | None]] = (
        [(ev.quote, ev) for ev in item.evidence_items]
        if item.evidence_items
        else [(q, None) for q in _candidate_item_quotes(item)]
    )
    if not passage_pairs:
        return None

    combined_quote_text = " ".join(quote for quote, _ in passage_pairs)
    single_clause_m1_ui = bool(_MIXED_PLATFORM_UI_RE.search(combined_quote_text))

    responsive_candidate: tuple[EvidenceItem, str, str] | None = None
    subjective_candidates: dict[str, tuple[EvidenceItem, str, str]] = {}
    used_sub_spans: list[tuple[str, int, int]] = []

    for quote_text, source_passage in passage_pairs:
        if responsive_candidate is None:
            resp_match = _RESPONSIVE_PLATFORM_SUBFACET_RE.search(quote_text)
            if resp_match is not None:
                resp_res = _find_quote_within_evidence_span(
                    original_request, source_passage, resp_match.group(0)
                )
                if resp_res.is_verified and resp_res.matched_quote is not None:
                    if not _is_scope_exclusion_applicable_to_item(
                        item,
                        confirmed_clause_text=resp_res.matched_quote,
                    ):
                        resp_ev = _build_verified_evidence_item(resp_res)
                        resp_span = (
                            resp_ev.source_id.value,
                            resp_ev.start_offset or 0,
                            resp_ev.end_offset or 0,
                        )
                        responsive_candidate = (
                            resp_ev,
                            "Responsive mobile and desktop support",
                            "Verified responsive mobile and desktop support explicitly stated in the request.",
                        )
                        used_sub_spans.append(resp_span)

        has_ui_context = bool(
            _UI_DESIGN_CONTEXT_RE.search(quote_text)
            or _UI_DESIGN_CONTEXT_RE.search(f"{item.title} {item.description}")
        )
        if not has_ui_context or _CONCRETE_VISUAL_SPEC_RE.search(quote_text):
            continue

        for subfacet_key, pattern, title_fn, desc_text in (
            (
                "design_simplicity",
                _SIMPLE_DESIGN_SUBFACET_RE,
                lambda _m: "Simple design",
                "Clarify layout simplicity, content density, and navigation expectations.",
            ),
            (
                "visual_aesthetic",
                _ATTRACTIVE_VISUAL_SUBFACET_RE,
                lambda m: (
                    "Attractive visual appearance"
                    if re.search(r"\b(?:attractive|appealing|eye[- ]catching|stylish|striking)\b", m.group(0), re.IGNORECASE)
                    else "Visual design and aesthetic polish"
                ),
                "Clarify visual style references, palette direction, and aesthetic expectations.",
            ),
            (
                "brand_guidelines",
                _BRAND_IDENTITY_SUBFACET_RE,
                lambda m: _build_brand_subfacet_title(
                    m.group("prefix") if "prefix" in m.re.groupindex else None
                ),
                "Clarify brand guidelines, logo assets, colors, and typography to reflect the brand.",
            ),
        ):
            if subfacet_key in subjective_candidates:
                continue
            match = pattern.search(quote_text)
            if match is None:
                continue
            sub_res = _find_quote_within_evidence_span(
                original_request, source_passage, match.group(0)
            )
            if not sub_res.is_verified or sub_res.matched_quote is None:
                continue
            sub_ev = _build_verified_evidence_item(sub_res)
            sub_span = (
                sub_ev.source_id.value,
                sub_ev.start_offset or 0,
                sub_ev.end_offset or 0,
            )
            if any(_spans_overlap_ranges(sub_span, existing) for existing in used_sub_spans):
                continue
            used_sub_spans.append(sub_span)
            subjective_candidates[subfacet_key] = (
                sub_ev,
                title_fn(match),
                desc_text,
            )

    should_decompose = (
        len(subjective_candidates) >= 2
        or (
            responsive_candidate is not None
            and len(subjective_candidates) >= 1
            and not single_clause_m1_ui
        )
    )
    if not should_decompose:
        return None

    parent_id = item.id
    parent_category = category_by_id.get(parent_id, "design_ux")
    children: list[RequirementItem] = []

    if responsive_candidate is not None:
        resp_ev, resp_title, resp_desc = responsive_candidate
        resp_id = _resolve_unique_id(f"{parent_id}-responsive", len(used_ids), used_ids)
        category_by_id.setdefault(resp_id, "functional_scope")
        children.append(
            RequirementItem(
                id=resp_id,
                title=resp_title,
                description=resp_desc,
                status=RequirementStatus.CONFIRMED,
                evidence_quote=resp_ev.quote,
                evidence_status=EvidenceStatus.VERIFIED,
                evidence_items=[resp_ev],
                decision_owner=item.decision_owner,
                parent_requirement_id=parent_id,
                subfacet_key="responsive_support",
            )
        )

    suffix_by_key = {
        "design_simplicity": "simple",
        "visual_aesthetic": "aesthetic",
        "brand_guidelines": "brand",
    }
    primary_unclear_id: str | None = None
    for subfacet_key in ("design_simplicity", "visual_aesthetic", "brand_guidelines"):
        if subfacet_key not in subjective_candidates:
            continue
        sub_ev, sub_title, sub_desc = subjective_candidates[subfacet_key]
        child_id = _resolve_unique_id(
            f"{parent_id}-{suffix_by_key[subfacet_key]}",
            len(used_ids),
            used_ids,
        )
        if primary_unclear_id is None:
            primary_unclear_id = child_id
        category_by_id.setdefault(child_id, parent_category or "design_ux")
        children.append(
            RequirementItem(
                id=child_id,
                title=sub_title,
                description=sub_desc,
                status=RequirementStatus.UNCLEAR,
                evidence_quote=sub_ev.quote,
                evidence_status=EvidenceStatus.VERIFIED,
                evidence_items=[sub_ev],
                evidence_note="Decomposed subjective subfacet requiring client clarification.",
                decision_owner=item.decision_owner,
                parent_requirement_id=parent_id,
                subfacet_key=subfacet_key,
            )
        )

    return children, primary_unclear_id


def _is_subjective_unactionable_design_claim(
    candidate: ExtractedRequirementCandidate,
    verified_evidence_items: Sequence[EvidenceItem],
) -> bool:
    """Return True when a CONFIRMED-proposed item cites only subjective design/qualitative phrases without concrete specs."""
    quotes = [ev.quote for ev in verified_evidence_items if ev.quote]
    if not quotes:
        return False

    combined_quotes = " ".join(quotes)
    combined_all = f"{candidate.title} {candidate.description} {combined_quotes}"
    if (
        _CONCRETE_VISUAL_SPEC_RE.search(combined_all)
        or _RESPONSIVE_PLATFORM_SUBFACET_RE.search(combined_quotes)
        or _CONCRETE_CAPABILITY_OR_METRIC_RE.search(combined_quotes)
    ):
        return False

    has_subjective_phrase = bool(
        _SUBJECTIVE_DESIGN_CLAIM_RE.search(combined_quotes)
        or _BRAND_IDENTITY_SUBFACET_RE.search(combined_quotes)
    )
    if not has_subjective_phrase:
        return False

    return bool(_UI_DESIGN_CONTEXT_RE.search(combined_all))


def _is_subjective_unactionable_qualitative_claim(
    candidate: ExtractedRequirementCandidate,
    verified_evidence_items: Sequence[EvidenceItem],
) -> bool:
    """Return True when a CONFIRMED-proposed requirement relies only on unquantified speed, service, or efficiency claims."""
    if _is_subjective_unactionable_design_claim(candidate, verified_evidence_items):
        return True
    quotes = [ev.quote for ev in verified_evidence_items if ev.quote]
    if not quotes:
        return False

    combined_quotes = " ".join(quotes)
    combined_all = f"{candidate.title} {candidate.description} {combined_quotes}"
    if _CONCRETE_METRIC_OR_SLA_RE.search(combined_all) or _CONCRETE_FEATURE_VERB_NOUN_RE.search(combined_all):
        return False
    return bool(_GENERAL_SUBJECTIVE_CLAIM_RE.search(combined_quotes))


def _split_mixed_domain_hosting_item(
    original_request: str,
    item: RequirementItem,
    used_ids: set[str],
    category_by_id: dict[str, str],
) -> list[RequirementItem] | None:
    """Split a verified item combining domain ownership with an undecided hosting provider across one or more passages."""
    if item.evidence_status != EvidenceStatus.VERIFIED:
        return None
    if item.status not in (RequirementStatus.CONFIRMED, RequirementStatus.UNCLEAR):
        return None

    passage_pairs: list[tuple[str, EvidenceItem | None]] = (
        [(ev.quote, ev) for ev in item.evidence_items]
        if item.evidence_items
        else [(q, None) for q in _candidate_item_quotes(item)]
    )
    if not passage_pairs:
        return None

    domain_quote: str | None = None
    domain_passage: EvidenceItem | None = None
    hosting_quote: str | None = None
    hosting_passage: EvidenceItem | None = None

    for quote_text, source_passage in passage_pairs:
        segments = [
            seg.strip()
            for seg in _DOMAIN_HOSTING_SEGMENT_SPLIT_RE.split(quote_text)
            if seg and seg.strip()
        ]
        for seg in segments:
            has_domain = (
                None if _DOMAIN_NEGATED_CLAUSE_RE.search(seg) else _DOMAIN_OWNED_CLAUSE_RE.search(seg)
            )
            has_hosting = _HOSTING_UNDECIDED_CLAUSE_RE.search(seg)
            if has_domain and not has_hosting and domain_quote is None:
                domain_quote = has_domain.group(0)
                domain_passage = source_passage
            elif has_hosting:
                if hosting_quote is None:
                    hosting_quote = seg
                    hosting_passage = source_passage
                if has_domain and domain_quote is None:
                    domain_quote = has_domain.group(0)
                    domain_passage = source_passage

    if domain_quote is None or hosting_quote is None:
        return None

    left_res = _find_quote_within_evidence_span(original_request, domain_passage, domain_quote)
    right_res = _find_quote_within_evidence_span(original_request, hosting_passage, hosting_quote)
    if (
        not left_res.is_verified
        or left_res.matched_quote is None
        or not right_res.is_verified
        or right_res.matched_quote is None
    ):
        return None

    if _is_scope_exclusion_applicable_to_item(
        item,
        confirmed_clause_text=left_res.matched_quote,
    ):
        return None

    domain_id = _resolve_unique_id(f"{item.id}-domain", len(used_ids), used_ids)
    category_by_id.setdefault(domain_id, "infrastructure_hosting")
    category_by_id[item.id] = "infrastructure_hosting"
    domain_primary = _build_verified_evidence_item(left_res)
    domain_evidence = _collect_additional_verified_passages(
        item,
        domain_primary,
        domain_passage,
        excluded_patterns=(_HOSTING_UNDECIDED_CLAUSE_RE,),
        sibling_evidence=hosting_passage,
    )
    return [
        RequirementItem(
            id=domain_id,
            title="Existing Domain Ownership",
            description="Client already owns a domain name for the project.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote=left_res.matched_quote,
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_items=domain_evidence,
        ),
        RequirementItem(
            id=item.id,
            title="Hosting Provider Selection",
            description="Hosting provider has not yet been selected for the application.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
            evidence_items=[],
            evidence_note="Hosting provider is undecided in the original request; classified as MISSING without a quotation.",
        ),
    ]


def _is_duplicate_domain_ownership_item(
    item: RequirementItem,
    existing_items: Sequence[RequirementItem],
) -> bool:
    """Return True if an identical verified CONFIRMED domain-ownership claim was already added."""
    if (
        item.status != RequirementStatus.CONFIRMED
        or item.evidence_status != EvidenceStatus.VERIFIED
        or not item.evidence_quote
    ):
        return False
    if not _DOMAIN_OWNED_CLAUSE_RE.search(item.evidence_quote) or _HOSTING_UNDECIDED_CLAUSE_RE.search(
        item.evidence_quote
    ):
        return False
    normalized_quote = re.sub(r"^(?:i|we)\s+", "", _normalize_with_spans(item.evidence_quote)[0])
    for existing in existing_items:
        if (
            existing.status == RequirementStatus.CONFIRMED
            and existing.evidence_quote
            and _DOMAIN_OWNED_CLAUSE_RE.search(existing.evidence_quote)
            and re.sub(r"^(?:i|we)\s+", "", _normalize_with_spans(existing.evidence_quote)[0])
            == normalized_quote
        ):
            return True
    return False


def verify_requirements(
    original_request: str,
    candidates: Sequence[ExtractedRequirementCandidate],
) -> VerificationOutcome:
    """Verify candidate requirements deterministically against `original_request`."""
    sources = {EvidenceSourceId.ORIGINAL_REQUEST.value: original_request}
    verified_items: list[RequirementItem] = []
    id_mapping: dict[str, str] = {}
    category_by_id: dict[str, str] = {}
    warnings: list[str] = []
    used_ids: set[str] = set()

    for idx, candidate in enumerate(candidates):
        raw_id = candidate.id.strip()
        resolved_id = _resolve_unique_id(raw_id, idx, used_ids)
        if raw_id and raw_id not in id_mapping:
            id_mapping[raw_id] = resolved_id
        if candidate.category and candidate.category.strip():
            category_by_id[resolved_id] = candidate.category.strip().lower()

        if candidate.proposed_status == RequirementStatus.MISSING:
            note: str | None = None
            has_any_quote = bool(
                (candidate.evidence_quote and candidate.evidence_quote.strip())
                or any(q and q.strip() for q in candidate.evidence_quotes)
            )
            if has_any_quote:
                note = "Stripped quotation from MISSING requirement: missing decisions have no source quote."
                warnings.append(
                    f"Requirement '{candidate.title}' ({resolved_id}) is MISSING; removed unsupported quotation."
                )

            verified_items.append(
                RequirementItem(
                    id=resolved_id,
                    title=candidate.title,
                    description=candidate.description,
                    status=RequirementStatus.MISSING,
                    evidence_quote=None,
                    evidence_status=EvidenceStatus.NOT_APPLICABLE,
                    evidence_items=[],
                    evidence_note=note,
                )
            )
            continue

        verified_evidence_items, rejection_reasons, primary_failure = _verify_candidate_passages(
            sources,
            candidate,
            source_id=EvidenceSourceId.ORIGINAL_REQUEST.value,
        )

        if candidate.proposed_status == RequirementStatus.CONFIRMED:
            if verified_evidence_items:
                for rejected_reason in rejection_reasons:
                    warnings.append(
                        f"Rejected unverified extra quotation for '{candidate.title}' ({resolved_id}): {rejected_reason}"
                    )
                primary_quote = verified_evidence_items[0].quote
                confirmed_item = RequirementItem(
                    id=resolved_id,
                    title=candidate.title,
                    description=candidate.description,
                    status=RequirementStatus.CONFIRMED,
                    evidence_quote=primary_quote,
                    evidence_status=EvidenceStatus.VERIFIED,
                    evidence_items=verified_evidence_items,
                )
                split_items = _split_mixed_domain_hosting_item(
                    original_request,
                    confirmed_item,
                    used_ids,
                    category_by_id,
                )
                if split_items is not None:
                    for split_item in split_items:
                        if not _is_duplicate_domain_ownership_item(split_item, verified_items):
                            verified_items.append(split_item)
                else:
                    verified_quotes = [e.quote for e in verified_evidence_items]
                    applicable_out_of_scope = _is_scope_exclusion_applicable_to_text(
                        candidate.title,
                        candidate.description,
                        verified_quotes,
                    )
                    applicable_future_consideration = _has_applicable_scope_pattern(
                        candidate.title,
                        candidate.description,
                        verified_quotes,
                        pattern=_FUTURE_CONSIDERATION_RE,
                        strip_pattern_from_full_clause=True,
                    )
                    if applicable_out_of_scope or applicable_future_consideration or any(
                        UNCERTAIN_FUTURE_INTENT_RE.search(q) for q in verified_quotes
                    ):
                        if any(UNCERTAIN_FUTURE_INTENT_RE.search(q) for q in verified_quotes) and not applicable_out_of_scope:
                            note = "Future possibility remains undecided and requires client clarification."
                        elif applicable_future_consideration:
                            note = "Future-phase consideration explicitly excluded from the current project scope."
                        else:
                            note = "Explicitly excluded from the current project scope."
                        verified_items.append(
                            RequirementItem(
                                id=resolved_id,
                                title=candidate.title,
                                description=candidate.description,
                                status=RequirementStatus.UNCLEAR,
                                evidence_quote=primary_quote,
                                evidence_status=EvidenceStatus.VERIFIED,
                                evidence_items=verified_evidence_items,
                                evidence_note=note,
                                is_future_phase=bool(applicable_out_of_scope),
                            )
                        )
                    elif any(_HOSTING_UNDECIDED_CLAUSE_RE.search(q) for q in verified_quotes) or (
                        any(_DOMAIN_NEGATED_CLAUSE_RE.search(q) for q in verified_quotes)
                        and not any(
                            _DOMAIN_OWNED_CLAUSE_RE.search(q) and not _DOMAIN_NEGATED_CLAUSE_RE.search(q)
                            for q in verified_quotes
                        )
                        and re.search(
                            r"\b(?:domain\s+ownership|existing\s+domain|own(?:s|ed)?\s+(?:a\s+)?domain)\b",
                            f"{candidate.title} {candidate.description}",
                            re.IGNORECASE,
                        )
                    ):
                        warnings.append(
                            f"Downgraded '{candidate.title}' ({resolved_id}) from CONFIRMED to UNCLEAR: evidence indicates hosting is undecided or domain ownership is negated."
                        )
                        verified_items.append(
                            RequirementItem(
                                id=resolved_id,
                                title=candidate.title,
                                description=candidate.description,
                                status=RequirementStatus.UNCLEAR,
                                evidence_quote=primary_quote,
                                evidence_status=EvidenceStatus.VERIFIED,
                                evidence_items=verified_evidence_items,
                                evidence_note="Downgraded from CONFIRMED: quote indicates undecided hosting or negated domain ownership.",
                            )
                        )
                    else:
                        subfacet_outcome = _split_compound_design_subfacets(
                            original_request,
                            confirmed_item,
                            used_ids,
                            category_by_id,
                        )
                        if subfacet_outcome is not None:
                            subfacet_items, primary_unclear_id = subfacet_outcome
                            if raw_id and primary_unclear_id:
                                id_mapping[raw_id] = primary_unclear_id
                            verified_items.extend(subfacet_items)
                        else:
                            mixed_confirmed_split = _split_mixed_unclear_item(
                                original_request,
                                confirmed_item,
                                used_ids,
                                category_by_id,
                            )
                            if mixed_confirmed_split is not None:
                                verified_items.extend(mixed_confirmed_split)
                            elif _is_subjective_unactionable_design_claim(
                                candidate, verified_evidence_items
                            ):
                                warnings.append(
                                    f"Downgraded '{candidate.title}' ({resolved_id}) from CONFIRMED to UNCLEAR: subjective design or qualitative expectation requires concrete clarification."
                                )
                                verified_items.append(
                                    RequirementItem(
                                        id=resolved_id,
                                        title=candidate.title,
                                        description=candidate.description,
                                        status=RequirementStatus.UNCLEAR,
                                        evidence_quote=primary_quote,
                                        evidence_status=EvidenceStatus.VERIFIED,
                                        evidence_items=verified_evidence_items,
                                        evidence_note="Downgraded from CONFIRMED: subjective design or qualitative expectation requires concrete clarification.",
                                    )
                                )
                            elif _is_subjective_unactionable_qualitative_claim(
                                candidate, verified_evidence_items
                            ):
                                warnings.append(
                                    f"Downgraded '{candidate.title}' ({resolved_id}) from CONFIRMED to UNCLEAR: subjective qualitative expectation requires concrete measurable criteria."
                                )
                                verified_items.append(
                                    RequirementItem(
                                        id=resolved_id,
                                        title=candidate.title,
                                        description=candidate.description,
                                        status=RequirementStatus.UNCLEAR,
                                        evidence_quote=primary_quote,
                                        evidence_status=EvidenceStatus.VERIFIED,
                                        evidence_items=verified_evidence_items,
                                        evidence_note="Downgraded from CONFIRMED: subjective qualitative expectation requires concrete measurable criteria.",
                                    )
                                )
                            elif not _is_duplicate_domain_ownership_item(confirmed_item, verified_items):
                                verified_items.append(confirmed_item)
            else:
                warnings.append(
                    f"Downgraded '{candidate.title}' ({resolved_id}) from CONFIRMED to UNCLEAR: {primary_failure}"
                )
                verified_items.append(
                    RequirementItem(
                        id=resolved_id,
                        title=candidate.title,
                        description=candidate.description,
                        status=RequirementStatus.UNCLEAR,
                        evidence_quote=None,
                        evidence_status=EvidenceStatus.UNSUPPORTED,
                        evidence_items=[],
                        evidence_note=f"Downgraded from CONFIRMED: {primary_failure}",
                    )
                )
            continue

        # proposed_status == RequirementStatus.UNCLEAR
        if verified_evidence_items:
            for rejected_reason in rejection_reasons:
                warnings.append(
                    f"Rejected unverified extra quotation for '{candidate.title}' ({resolved_id}): {rejected_reason}"
                )
            primary_quote = verified_evidence_items[0].quote
            is_out_of_scope = _is_scope_exclusion_applicable_to_text(
                candidate.title,
                candidate.description,
                [e.quote for e in verified_evidence_items],
            )
            out_of_scope_note = (
                "Future-phase consideration explicitly excluded from the current project scope."
                if is_out_of_scope
                else None
            )
            unclear_item = RequirementItem(
                id=resolved_id,
                title=candidate.title,
                description=candidate.description,
                status=RequirementStatus.UNCLEAR,
                evidence_quote=primary_quote,
                evidence_status=EvidenceStatus.VERIFIED,
                evidence_items=verified_evidence_items,
                evidence_note=out_of_scope_note,
                is_future_phase=is_out_of_scope,
            )
            subfacet_outcome = (
                _split_compound_design_subfacets(
                    original_request,
                    unclear_item,
                    used_ids,
                    category_by_id,
                )
                if not out_of_scope_note
                else None
            )
            if subfacet_outcome is not None:
                subfacet_items, primary_unclear_id = subfacet_outcome
                if raw_id and primary_unclear_id:
                    id_mapping[raw_id] = primary_unclear_id
                verified_items.extend(subfacet_items)
            else:
                split_items = _split_mixed_domain_hosting_item(
                    original_request,
                    unclear_item,
                    used_ids,
                    category_by_id,
                ) or _split_mixed_unclear_item(
                    original_request,
                    unclear_item,
                    used_ids,
                    category_by_id,
                )
                if split_items is not None:
                    for split_item in split_items:
                        if not _is_duplicate_domain_ownership_item(split_item, verified_items):
                            verified_items.append(split_item)
                else:
                    verified_items.append(unclear_item)
        else:
            has_candidate_quote = bool(
                (candidate.evidence_quote and candidate.evidence_quote.strip())
                or any(q and q.strip() for q in candidate.evidence_quotes)
            )
            if has_candidate_quote:
                warnings.append(
                    f"Rejected unverified quotation for UNCLEAR item '{candidate.title}' ({resolved_id}): {primary_failure}"
                )
            verified_items.append(
                RequirementItem(
                    id=resolved_id,
                    title=candidate.title,
                    description=candidate.description,
                    status=RequirementStatus.UNCLEAR,
                    evidence_quote=None,
                    evidence_status=EvidenceStatus.UNSUPPORTED,
                    evidence_items=[],
                    evidence_note=primary_failure,
                )
            )

    return VerificationOutcome(
        requirements=verified_items,
        id_mapping=id_mapping,
        category_by_id=category_by_id,
        warnings=warnings,
    )


def verify_reclassification(
    original_request: str,
    item: RequirementItem,
    target_status: RequirementStatus,
    *,
    sources: Mapping[str, str] | None = None,
) -> RequirementItem:
    """Reclassify a requirement while enforcing deterministic evidence verification."""
    request = ReclassificationRequest(item=item, target_status=target_status)
    if target_status == RequirementStatus.MISSING:
        return request.apply()

    active_sources = sources or {EvidenceSourceId.ORIGINAL_REQUEST.value: original_request}
    reverified_items: list[EvidenceItem] = []
    seen_spans: set[tuple[str, int, int]] = set()
    failure_reason: str | None = None

    if item.evidence_items:
        verified_by_index: dict[int, EvidenceItem] = {}
        validated_duplicate_indices: set[int] = set()
        for idx, ev in enumerate(item.evidence_items):
            if _validate_existing_verified_evidence_item(active_sources, ev):
                assert ev.start_offset is not None and ev.end_offset is not None
                span_key = (ev.source_id.value, ev.start_offset, ev.end_offset)
                if span_key not in seen_spans:
                    seen_spans.add(span_key)
                    verified_by_index[idx] = ev
                else:
                    validated_duplicate_indices.add(idx)

        for idx, ev in enumerate(item.evidence_items):
            if idx in verified_by_index or idx in validated_duplicate_indices:
                continue
            source_key = ev.source_id.value if isinstance(ev.source_id, EvidenceSourceId) else str(ev.source_id)
            res = verify_quote_in_sources(
                active_sources,
                ev.quote,
                source_id=source_key,
                excluded_spans=seen_spans,
            )
            if res.is_verified and res.matched_quote is not None:
                verified_ev = _build_verified_evidence_item(res, source_id=source_key)
                span_key = (
                    verified_ev.source_id.value,
                    verified_ev.start_offset or 0,
                    verified_ev.end_offset or 0,
                )
                if span_key not in seen_spans:
                    seen_spans.add(span_key)
                    verified_by_index[idx] = verified_ev
            elif failure_reason is None:
                failure_reason = res.reason

        reverified_items = [verified_by_index[idx] for idx in sorted(verified_by_index)]
    elif item.evidence_quote:
        res = verify_quote_in_sources(
            active_sources,
            item.evidence_quote,
            source_id=EvidenceSourceId.ORIGINAL_REQUEST.value,
        )
        if res.is_verified and res.matched_quote is not None:
            reverified_items.append(_build_verified_evidence_item(res))
        else:
            failure_reason = res.reason
    else:
        failure_reason = "No supporting quotation was provided."

    if target_status == RequirementStatus.CONFIRMED:
        if not reverified_items:
            raise ValueError(
                "Unsupported or unverified evidence cannot be reclassified to CONFIRMED."
            )
        return RequirementItem(
            id=item.id,
            title=item.title,
            description=item.description,
            status=RequirementStatus.CONFIRMED,
            evidence_quote=reverified_items[0].quote,
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_items=reverified_items,
            evidence_note=item.evidence_note,
            change_status=item.change_status,
            decision_owner=item.decision_owner,
            parent_requirement_id=item.parent_requirement_id,
            subfacet_key=item.subfacet_key,
        )

    # target_status == RequirementStatus.UNCLEAR
    if reverified_items:
        unclear_reverified = RequirementItem(
            id=item.id,
            title=item.title,
            description=item.description,
            status=RequirementStatus.UNCLEAR,
            evidence_quote=reverified_items[0].quote,
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_items=reverified_items,
            evidence_note=item.evidence_note,
            change_status=item.change_status,
            decision_owner=item.decision_owner,
            parent_requirement_id=item.parent_requirement_id,
            subfacet_key=item.subfacet_key,
        )
        return unclear_reverified.model_copy(
            update={"is_future_phase": _is_scope_exclusion_applicable_to_item(unclear_reverified)}
        )

    return RequirementItem(
        id=item.id,
        title=item.title,
        description=item.description,
        status=RequirementStatus.UNCLEAR,
        evidence_quote=None,
        evidence_status=EvidenceStatus.UNSUPPORTED,
        evidence_items=[],
        evidence_note=failure_reason or item.evidence_note,
        change_status=item.change_status,
        decision_owner=item.decision_owner,
        parent_requirement_id=item.parent_requirement_id,
        subfacet_key=item.subfacet_key,
        is_future_phase=False,
    )
