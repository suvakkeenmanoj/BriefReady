"""Deterministic conflict verification, conditional/exception guardrails, and scope protection."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
import math
import re

from app.schemas.brief import (
    ConflictItem,
    ConflictRelationship,
    ConflictResolutionStatus,
    EvidenceItem,
    EvidenceSourceId,
    EvidenceStatus,
    ExtractedConflictCandidate,
    ExtractedConflictEvidenceCandidate,
    RequirementChangeStatus,
    RequirementItem,
    RequirementStatus,
)
from app.services.completeness import infer_requirement_dimension
from app.services.evidence_verifier import verify_quote_in_sources

_CLAUSE_SPLIT_RE = re.compile(r"[^\n;!?]+(?:[.;!?]+)?")
_SENTENCE_BREAK_RE = re.compile(
    r"(?:\n+|;\s*|(?<!\brs)(?<!\bmr)(?<!\bdr)(?<!\bapprox)(?<!e\.g)(?<!i\.e)\.(?!\d)(?=\s|$)|[!?]+)",
    re.IGNORECASE,
)
_SUBCLAUSE_SPLIT_RE = re.compile(
    r",\s*(?=(?:but|however|though|although|yet|while|except|unless)\b)"
    r"|,\s*(?:and\s+)?(?=(?:shipping|delivery|large\s+appliances?|orders?|payments?|cash\s+on\s+delivery|online\s+payments?|budget|total\s+budget|launch|no\s+)\b)"
    r"|\s+(?:but|however|whereas)\s+",
    re.IGNORECASE,
)

_PHASE_FUTURE_RE = re.compile(
    r"\b(?:phase\s*2|second\s+phase|future\s+phase|later\s+phase|next\s+phase|v2)\b",
    re.IGNORECASE,
)

_UNIVERSAL_QUANTIFIER_RE = re.compile(
    r"\b("
    r"for\s+all\s+orders?|on\s+all\s+orders?|all\s+orders?|every\s+order|"
    r"always\s+free|completely\s+free\s+for\s+all|never\s+(?:charge|accept|allow|support)"
    r")\b",
    re.IGNORECASE,
)

_SCOPED_CONDITION_RE = re.compile(
    r"(?:"
    r"\b(?:except(?:\s+for)?|unless|only\s+(?:for|on|when|if|above|below|under)|"
    r"for\s+(?:premium|vip|loyalty|club|paid)\s+members?|"
    r"for\s+large\s+appliances?|for\s+heavy\s+items?|for\s+bulk\s+orders?)\b"
    r"|(?:\bfor\s+orders?\s+)?(?:\b(?:above|over|under|below|exceeding|at\s+least|at\s+most|up\s+to)|<=|>=|<|>)\s*"
    r"(?:₹|\$|€|£|rs\.?|inr|usd)?\s*\d[\d,]*(?:\.\d+)?\b"
    r"|\b\d[\d,]*\s+and\s+(?:above|over)\b"
    r"|\badditional\s+[^.;\n]{0,40}\b(?:handling\s+)?(?:charge|fee|surcharge)\b"
    r"|\bhandling\s+(?:charge|fee)\b|\bsurcharge\b"
    r")",
    re.IGNORECASE,
)

_STACKING_EXPLICIT_RE = re.compile(
    r"\b("
    r"still\s+(?:applies?|pays?|incur(?:s|red)?)|waives?\s+(?:the\s+)?(?:handling|surcharge)|"
    r"even\s+for\s+premium|in\s+addition\s+to\s+free\s+shipping|does\s+not\s+waive"
    r")\b",
    re.IGNORECASE,
)

_UPPER_THRESHOLD_RE = re.compile(
    r"(?:"
    r"(?P<op_prefix>\b(?:above|over|at\s+least|minimum(?:\s+of)?)|>=|>)\s*(?:₹|\$|€|£|rs\.?|inr|usd)?\s*(?P<num1>\d[\d,]*(?:\.\d+)?)"
    r"|(?<!\w)(?:₹|\$|€|£|rs\.?|inr|usd)?\s*(?P<num2>\d[\d,]*(?:\.\d+)?)\s*(?P<op_suffix>\+|and\s+(?:above|over|more))"
    r")",
    re.IGNORECASE,
)

_LOWER_THRESHOLD_RE = re.compile(
    r"(?P<op_prefix>\b(?:below|under|less\s+than|up\s+to|at\s+most|no\s+more\s+than|not\s+exceed)|<=|<)\s*(?:₹|\$|€|£|rs\.?|inr|usd)?\s*(?P<num1>\d[\d,]*(?:\.\d+)?)",
    re.IGNORECASE,
)

_ORTHOGONAL_CONDITION_RE = re.compile(
    r"\b(premium|vip|member|members|appliance|appliances|handling\s+(?:charge|fee)|surcharge|express|international|weekend)\b",
    re.IGNORECASE,
)

# --- Domain Contradiction Patterns ---

_EXPLICIT_ONLINE_PAY_EXCL_RE = re.compile(
    r"(?:"
    r"\b(?:do(?:es)?\s+not|don'?t|doesn'?t|will\s+not|won'?t)\s+"
    r"(?:require|need|include|have|support|accept|process|allow)\b[^.;\n]{0,55}\b(?:online|digital|card)\s+payments?\b"
    r"|\bno\s+(?:online|digital|electronic)\s+payments?\b(?!\s+(?:fee|fees|limit|cap))"
    r"|\b(?:without|excluding|exclude[sd]?)\b[^.;\n]{0,35}\b(?:online|digital)\s+payments?\b"
    r"|\b(?:online|digital)\s+payments?\s+(?:is|are)\s+(?:not\s+(?:required|needed|allowed|supported)|excluded)\b"
    r")",
    re.IGNORECASE,
)

_EXPLICIT_ALL_PAY_EXCL_RE = re.compile(
    r"(?:"
    r"\b(?:do(?:es)?\s+not|don'?t|doesn'?t|will\s+not|won'?t)\s+"
    r"(?:require|need|include|have|support|accept|process|allow)\s+(?:any\s+)?payments?\b"
    r"|\bno\s+payments?(?:\s+at\s+all)?\b(?!\s+(?:fee|fees|limit|cap|page|step|for|above|below|under))"
    r"|\bpayments?\s+(?:is|are)\s+(?:not\s+(?:required|needed|allowed|supported)|excluded)\b"
    r")",
    re.IGNORECASE,
)

_ONLINE_PAY_INCL_RE = re.compile(
    r"\b("
    r"(?:accept|support|supports|enable|allow|use|via|with|offer|offers|integrate)\s+"
    r"(?:[\w]+\s+){0,3}(?:upi|razorpay|stripe|paypal|paytm|phonepe|payu|cashfree|"
    r"credit\s+cards?|debit\s+cards?|net\s+banking|online\s+payments?|digital\s+wallets?)"
    r"|pay\s+online|online\s+payments?\s+(?:only|supported|enabled|required)"
    r"|must\s+pay\s+online"
    r")\b",
    re.IGNORECASE,
)

_CLAUSE_PAYMENT_NEGATION_RE = re.compile(
    r"(?:"
    r"\b(?:do(?:es)?\s+not|don'?t|doesn'?t|will\s+not|won'?t|never|cannot|can'?t)\s+"
    r"(?:support|accept|allow|require|need|include|have|use|offer|enable|process)\b"
    r"|\b(?:without|excluding|excluded?\s+from)\b[^.;\n]{0,45}\b(?:online|digital|card|payments?|upi|stripe|razorpay|paypal|paytm|phonepe|cod|cash\s+on\s+delivery)\b"
    r"|\bno\s+(?:(?:online|digital|electronic)\s+)?(?:payments?|upi|stripe|razorpay|paypal|paytm|phonepe|cashfree|payu|credit\s+cards?|debit\s+cards?|cash\s+on\s+delivery|\bcod\b)\b"
    r"(?!\s+(?:fee|fees|charge|charges|surcharge|surcharges|limit|cap|minimum|page|step|for|above|below|under))"
    r")",
    re.IGNORECASE,
)

_COD_EXCL_RE = re.compile(
    r"(?:"
    r"\b(?:not\s+to\s+offer|not\s+offer(?:ing)?|decided\s+against(?:\s+offering)?|no\s+longer\s+offer(?:ing)?|disable|remove|discontinue)\s+(?:cash\s+on\s+delivery|\bcod\b)"
    r"|\bno\s+(?:cash\s+on\s+delivery|\bcod\b)\b"
    r"|\b(?:cash\s+on\s+delivery|\bcod\b)\s+(?:is|are|will\s+be)?\s*(?:not\s+(?:offered|available|supported|allowed)|excluded|disabled)\b"
    r"|\bonline\s+payments?\s+only\b|\bmust\s+pay\s+online\s+only\b"
    r")",
    re.IGNORECASE,
)

_COD_INCL_RE = re.compile(
    r"\b(?:accept|support|supports|offer|offers|enable|allow|with|including)\b[^.;\n]{0,35}\b(?:cash\s+on\s+delivery|\bcod\b)\b"
    r"|\b(?:cash\s+on\s+delivery|\bcod\b)\b",
    re.IGNORECASE,
)

_NON_PHYSICAL_DELIVERY_RE = re.compile(
    r"\b("
    r"(?:project|software|service|system|application|solution|feature|continuous|milestone|on[- ]time|sprint|agile|saas)\s+deliver(?:y|ies)"
    r"|deliver(?:y|ies)\s+(?:timeline|schedule|date|milestone|milestones|tracking|tracker|status|pipeline|phase|cadence)"
    r")\b",
    re.IGNORECASE,
)

_SHIPPING_EXCL_RE = re.compile(
    r"(?:"
    r"\bno\s+(?:physical\s+(?:product\s+)?)?(?:shipping|deliver(?:y|ies))\b"
    r"(?!\s+(?:address|fee|fees|charge|charges|cost|costs|zone|zones|option|options|method|methods|timeline|date|schedule|tracking))"
    r"|\b(?:do(?:es)?\s+not|don'?t|doesn'?t|will\s+not|won'?t)\s+"
    r"(?:require|need|include|have|support|offer)\b[^.;\n]{0,55}\b(?:physical\s+(?:product\s+)?deliver(?:y|ies)|shipping|courier)\b"
    r"|\b(?:local|in-store|store)\s+pickup\s+only\b|\bpickup\s+only\b"
    r")",
    re.IGNORECASE,
)

_SHIPPING_INCL_RE = re.compile(
    r"\b("
    r"nationwide\s+shipping|ship\s+(?:nationwide|orders?|products?|across)|"
    r"home\s+delivery|doorstep\s+delivery|courier\s+delivery|"
    r"(?:offer|provide|support|include)\s+(?:[\w]+\s+){0,2}(?:shipping|home\s+delivery|courier)|"
    r"shipping\s+(?:is\s+free|costs?|fee|charge)|delivery\s+(?:is\s+free|fee|charge)"
    r")\b",
    re.IGNORECASE,
)

_FREE_SHIPPING_RE = re.compile(
    r"\b(?:shipping|delivery)\s+(?:is|will\s+be)?\s*free\b|\bfree\s+(?:shipping|delivery)\b",
    re.IGNORECASE,
)

_SHIPPING_OR_HANDLING_CONTEXT_RE = re.compile(
    r"\b(?:shipping|delivery|handling|appliances?|courier|dispatch)\b",
    re.IGNORECASE,
)

_SHIPPING_BASE_FEE_CONTEXT_RE = re.compile(
    r"\b(?:shipping|delivery|courier|dispatch)\b",
    re.IGNORECASE,
)

_HANDLING_SURCHARGE_RE = re.compile(
    r"\b(?:handling\s+(?:charge|fee)|appliances?|heavy\s+items?|special\s+(?:item|handling)s?|surcharge)\b",
    re.IGNORECASE,
)

_FEE_CLAUSE_RE = re.compile(
    r"(?:"
    r"\b(?:costs?|fee|charge|charges|surcharge)\b[^.;\n]{0,30}(?:₹|\$|€|£|rs\.?|inr|usd)?\s*\d[\d,]*(?:\.\d+)?"
    r"|\b(?:shipping|delivery|handling)\s+(?:is|will\s+be|at)\s+(?:₹|\$|€|£|rs\.?|inr|usd)\s*\d[\d,]*(?:\.\d+)?"
    r"|(?:₹|\$|€|£|rs\.?)\s*\d[\d,]*(?:\.\d+)?[^.;\n]{0,35}\b(?:shipping|delivery|handling|fee|charge|surcharge)\b"
    r"|\badditional\s+(?:₹|\$|€|£|rs\.?)?\s*\d[\d,]*(?:\.\d+)?[^.;\n]{0,35}\b(?:charge|fee|surcharge)\b"
    r")",
    re.IGNORECASE,
)

_FEE_AMOUNT_RE = re.compile(
    r"(?:"
    r"(?:₹|\$|€|£|\b(?:rs\.?|inr|usd|eur|gbp)\b)\s*(?P<n1>\d[\d,]*(?:\.\d+)?)"
    r"|(?P<n2>\d[\d,]*(?:\.\d+)?)\s*(?:₹|\$|€|£|\b(?:rs\.?|inr|usd|eur|gbp)\b)"
    r"|\b(?:costs?|fee|charge|charges|surcharge|is|will\s+be|at)\s+(?P<n3>\d[\d,]*(?:\.\d+)?)"
    r")",
    re.IGNORECASE,
)

_CLOUD_HOSTING_RE = re.compile(
    r"\b(aws|amazon\s+web\s+services|gcp|google\s+cloud|azure|vercel|render|netlify|heroku|public\s+cloud)\b",
    re.IGNORECASE,
)

_ONPREM_ONLY_RE = re.compile(
    r"\b(?:"
    r"on[- ]premise\s+only|strictly\s+on[- ]premise|exclusively\s+on\s+(?:internal|private|company)\s+servers?"
    r"|no\s+(?:public\s+)?cloud(?:\s+hosting)?|internal\s+servers?\s+only"
    r")\b",
    re.IGNORECASE,
)

_ANALYTICS_EXCL_RE = re.compile(
    r"\b(?:no\s+(?:google\s+)?analytics|(?:google\s+)?analytics\s+(?:is|are)\s+(?:not\s+required|excluded)|"
    r"(?:do(?:es)?\s+not|will\s+not)\s+(?:require|include|need|support)\s+(?:any\s+)?(?:google\s+)?analytics)\b",
    re.IGNORECASE,
)

_ANALYTICS_INCL_RE = re.compile(
    r"\b(?:integrate|include|use|add|enable|require|support|track\s+via)\s+(?:[\w]+\s+){0,2}(?:google\s+)?analytics\b",
    re.IGNORECASE,
)

_BUDGET_CONTEXT_RE = re.compile(
    r"\b(budget|spend\s+limit|allocated(?:\s+amount)?|funding|cost\s+cap|financial\s+cap|project\s+cost|total\s+cost)\b",
    re.IGNORECASE,
)

_BUDGET_RANGE_RE = re.compile(
    r"(?:₹|\$|€|£|\b(?:inr|usd|eur|gbp|rs\.?)\b)\s*\d[\d,]*(?:\s*[kKlLmM]|\s*(?:lakhs?|crores?|thousand|million))?"
    r"\s*(?:-|to|and)\s*"
    r"(?:₹|\$|€|£|\b(?:inr|usd|eur|gbp|rs\.?)\b)?\s*\d[\d,]*(?:\s*[kKlLmM]|\s*(?:lakhs?|crores?|thousand|million))?",
    re.IGNORECASE,
)

_MONEY_RE = re.compile(
    r"(?:"
    r"(?P<cur1>₹|\$|€|£|\b(?:inr|usd|eur|gbp|rs\.?)\b)\s*(?P<num1>\d[\d,]*(?:\.\d+)?)\s*(?P<unit1>[kKlLmM]\b|lakhs?|crores?|thousand|million)?"
    r"|(?P<num2>\d[\d,]*(?:\.\d+)?)\s*(?P<unit2>[kKlLmM]\b|lakhs?|crores?|thousand|million)?\s*(?P<cur2>₹|\$|€|£|\b(?:inr|usd|eur|gbp|rs\.?)\b)"
    r")",
    re.IGNORECASE,
)

_TIMELINE_PROJECT_CONTEXT_RE = re.compile(
    r"\b(project|website|web\s+app|application|portal|platform|store|mvp|launch|go[- ]live|"
    r"release|completion|completed?|deadline|timeline|schedule|final\s+delivery|ready\s+in|delivery\s+date)\b",
    re.IGNORECASE,
)

_ORDER_SLA_ONLY_RE = re.compile(
    r"\b(orders?\s+(?:delivered|fulfilled|shipped)|food\s+delivery|meal\s+delivery|delivery\s+sla)\b",
    re.IGNORECASE,
)

_MILESTONE_SUBSET_RE = re.compile(
    r"\b(beta|alpha|prototype|mvp\s+demo|first\s+milestone|phase\s*1\s+milestone)\b",
    re.IGNORECASE,
)

_WRITTEN_NUMS: dict[str, int] = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "fourteen": 14,
    "fifteen": 15,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "ninety": 90,
}

_WRITTEN_KEYS = "|".join(_WRITTEN_NUMS.keys())
_DURATION_RANGE_RE = re.compile(
    rf"(?:\b(?P<qualifier>around|approximately|approx|about|within|under|in|for|over)\s+)?"
    rf"\b(?:(?P<lo_digits>\d+)|(?P<lo_word>{_WRITTEN_KEYS}))"
    rf"(?:\s+(?P<lo_unit>days?|weeks?|months?|years?))?"
    rf"\s*(?:to|-|\u2013|\u2014)\s*"
    rf"(?:(?P<hi_digits>\d+)|(?P<hi_word>{_WRITTEN_KEYS}))\s+(?P<hi_unit>days?|weeks?|months?|years?)\b",
    re.IGNORECASE,
)
_DURATION_RE = re.compile(
    rf"(?:\b(?P<qualifier>"
    rf"no\s+later\s+than|no\s+more\s+than|no\s+earlier\s+than|not\s+before|"
    rf"at\s+most|up\s+to|at\s+least|minimum(?:\s+of)?|"
    rf"within|under|(?<!\bnot\s)before|min|after|"
    rf"around|approximately|approx|about|in|for"
    rf")\s+)?"
    rf"\b(?:(?P<digits>\d+)|(?P<word>{_WRITTEN_KEYS}))\s+(?P<unit>days?|weeks?|months?|years?)\b",
    re.IGNORECASE,
)
_HISTORICAL_AFTER_RE = re.compile(
    r"^\s+of\b(?![^.;\n]{0,35}\b(?:testing|qa|review|approval|sign[- ]?off|kickoff|payment)\b)",
    re.IGNORECASE,
)

_OPPOSING_POLARITY_LEFT_RE = re.compile(
    r"\b(free|no\s+(?:online|digital|shipping|delivery|cod|cash\s+on\s+delivery|cloud)|never|only|excluded|not\s+(?:required|allowed|offered))\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ConflictAnalysisOutcome:
    """Verified conflicts, safety-downgraded requirements, conflict question targets, and warnings."""

    requirements: list[RequirementItem] = field(default_factory=list)
    conflicts: list[ConflictItem] = field(default_factory=list)
    suggested_questions: dict[str, tuple[str, str]] = field(default_factory=dict)
    conflict_target_by_id: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


@dataclass
class _Clause:
    source_id: str
    text: str
    start_offset: int
    end_offset: int


@dataclass(frozen=True)
class _SelectedSpan:
    """Selected passage carrying optional verified source offsets to prevent offset-0 fallback drift."""

    source_id: str
    text: str
    start_offset: int | None = None
    end_offset: int | None = None

    @classmethod
    def from_clause(cls, clause: _Clause) -> "_SelectedSpan":
        return cls(
            source_id=clause.source_id,
            text=clause.text,
            start_offset=clause.start_offset,
            end_offset=clause.end_offset,
        )

    @classmethod
    def from_evidence(cls, evidence: EvidenceItem) -> "_SelectedSpan":
        return cls(
            source_id=evidence.source_id.value,
            text=evidence.quote,
            start_offset=evidence.start_offset,
            end_offset=evidence.end_offset,
        )


_VALID_SOURCE_IDS = frozenset(item.value for item in EvidenceSourceId)


def _validate_sources_contract(sources: Mapping[str, str]) -> None:
    """Reject unsupported source keys upfront rather than mid-verification."""
    invalid_keys = [key for key in sources if key not in _VALID_SOURCE_IDS]
    if invalid_keys:
        supported = ", ".join(sorted(_VALID_SOURCE_IDS))
        bad_list = ", ".join(repr(key) for key in invalid_keys)
        raise ValueError(
            f"Unsupported evidence source key(s): {bad_list}. Expected subset of: {supported}."
        )


def _resolve_conflict_id(raw_id: str, index: int, used_ids: set[str]) -> str:
    candidate = raw_id.strip()
    if candidate and candidate not in used_ids:
        used_ids.add(candidate)
        return candidate
    seq = index + 1
    generated = f"conf-{seq}"
    while generated in used_ids:
        seq += 1
        generated = f"conf-{seq}"
    used_ids.add(generated)
    return generated


def _resolve_req_id(prefix: str, used_ids: set[str]) -> str:
    if prefix not in used_ids:
        used_ids.add(prefix)
        return prefix
    seq = 2
    while f"{prefix}-{seq}" in used_ids:
        seq += 1
    unique = f"{prefix}-{seq}"
    used_ids.add(unique)
    return unique


def _extract_clauses(sources: Mapping[str, str]) -> list[_Clause]:
    """Extract verified sentence- and subclause-level passages from each named source."""
    clauses: list[_Clause] = []
    for source_id, source_text in sources.items():
        if not source_text or not source_text.strip():
            continue
        cursor = 0
        raw_parts = _SENTENCE_BREAK_RE.split(source_text)
        seen_spans: set[tuple[str, int, int]] = set()
        for raw_part in raw_parts:
            stripped = raw_part.strip()
            if not stripped:
                cursor += len(raw_part)
                continue
            pos = source_text.find(stripped, cursor)
            if pos == -1:
                pos = source_text.find(stripped)
            if pos == -1:
                continue
            cursor = pos + len(stripped)
            subparts = _SUBCLAUSE_SPLIT_RE.split(stripped)
            if len(subparts) > 1:
                sub_cursor = pos
                for sub in subparts:
                    sub_stripped = sub.strip(" ,;")
                    if len(sub_stripped) < 4:
                        continue
                    sub_pos = source_text.find(sub_stripped, sub_cursor)
                    if sub_pos == -1:
                        continue
                    sub_cursor = sub_pos + len(sub_stripped)
                    span_key = (source_id, sub_pos, sub_cursor)
                    if span_key not in seen_spans:
                        seen_spans.add(span_key)
                        clauses.append(_Clause(source_id, sub_stripped, sub_pos, sub_cursor))
            else:
                span_key = (source_id, pos, pos + len(stripped))
                if span_key not in seen_spans:
                    seen_spans.add(span_key)
                    clauses.append(_Clause(source_id, stripped, pos, pos + len(stripped)))
    return clauses


def _verify_candidate_conflict_passages(
    sources: Mapping[str, str],
    passages: Sequence[ExtractedConflictEvidenceCandidate],
    title: str,
    warnings: list[str],
) -> list[EvidenceItem]:
    """Verify every conflict passage against its exact named source_id with repeated-span and nesting guards."""
    _validate_sources_contract(sources)
    verified: list[EvidenceItem] = []
    used_spans: set[tuple[str, int, int]] = set()

    for passage in passages:
        res = verify_quote_in_sources(
            sources,
            passage.quote,
            source_id=passage.source_id,
            excluded_spans=used_spans,
        )
        if not res.is_verified or res.matched_quote is None or res.start_offset is None or res.end_offset is None:
            warnings.append(
                f"Rejected unverified conflict passage for '{title}' in source '{passage.source_id}': "
                f"{res.reason or 'Quote could not be verified.'}"
            )
            continue

        resolved_source = res.source_id or passage.source_id
        if resolved_source not in _VALID_SOURCE_IDS:
            warnings.append(
                f"Rejected conflict passage for '{title}' with unsupported source '{resolved_source}'."
            )
            continue
        span_key = (resolved_source, res.start_offset, res.end_offset)
        if span_key in used_spans:
            warnings.append(
                f"Ignored duplicate evidence span for conflict '{title}' in source '{resolved_source}'."
            )
            continue

        new_item = EvidenceItem(
            source_id=EvidenceSourceId(resolved_source),
            quote=res.matched_quote,
            start_offset=res.start_offset,
            end_offset=res.end_offset,
            verification_status=EvidenceStatus.VERIFIED,
        )
        # Reject nested sub-spans contained inside another passage for the same candidate
        # (prevents carving a nested affirmative fragment out of a negated statement).
        is_nested = any(
            existing.source_id == new_item.source_id
            and existing.start_offset is not None
            and existing.end_offset is not None
            and (
                (existing.start_offset <= res.start_offset and res.end_offset <= existing.end_offset)
                or (res.start_offset <= existing.start_offset and existing.end_offset <= res.end_offset)
            )
            for existing in verified
        )
        if is_nested:
            warnings.append(
                f"Ignored overlapping nested evidence span for conflict '{title}' in source '{resolved_source}'."
            )
            continue

        used_spans.add(span_key)
        verified.append(new_item)

    return verified


def _verify_selected_spans(
    sources: Mapping[str, str],
    candidates: Sequence[_SelectedSpan | _Clause | tuple[str, str]],
    *,
    preserved_stage_spans: Mapping[tuple[str, int, int, str], EvidenceItem] | None = None,
) -> list[EvidenceItem]:
    """Verify deterministic conflict passages while preserving exact pre-selected source offsets."""
    _validate_sources_contract(sources)
    verified: list[EvidenceItem] = []
    used_spans: set[tuple[str, int, int]] = set()
    for raw_candidate in candidates:
        if isinstance(raw_candidate, _SelectedSpan):
            span = raw_candidate
        elif isinstance(raw_candidate, _Clause):
            span = _SelectedSpan.from_clause(raw_candidate)
        else:
            span = _SelectedSpan(source_id=raw_candidate[0], text=raw_candidate[1])

        if span.source_id not in _VALID_SOURCE_IDS:
            continue

        if span.source_id not in sources:
            if (
                span.source_id == EvidenceSourceId.PREVIOUS_ACCEPTED_STAGE.value
                and preserved_stage_spans
                and span.start_offset is not None
                and span.end_offset is not None
            ):
                preserved_ev = preserved_stage_spans.get(
                    (span.source_id, span.start_offset, span.end_offset, span.text)
                )
                if preserved_ev is not None:
                    span_key = (
                        preserved_ev.source_id.value,
                        preserved_ev.start_offset or 0,
                        preserved_ev.end_offset or 0,
                    )
                    if span_key not in used_spans:
                        used_spans.add(span_key)
                        verified.append(preserved_ev)
            continue

        source_text = sources[span.source_id]
        if (
            span.start_offset is not None
            and span.end_offset is not None
            and 0 <= span.start_offset < span.end_offset <= len(source_text)
            and source_text[span.start_offset : span.end_offset] == span.text
        ):
            span_key = (span.source_id, span.start_offset, span.end_offset)
            if span_key in used_spans:
                continue
            used_spans.add(span_key)
            verified.append(
                EvidenceItem(
                    source_id=EvidenceSourceId(span.source_id),
                    quote=span.text,
                    start_offset=span.start_offset,
                    end_offset=span.end_offset,
                    verification_status=EvidenceStatus.VERIFIED,
                )
            )
            continue

        res = verify_quote_in_sources(
            sources,
            span.text,
            source_id=span.source_id,
            excluded_spans=used_spans,
        )
        if (
            res.is_verified
            and res.matched_quote is not None
            and res.start_offset is not None
            and res.end_offset is not None
        ):
            resolved_source = res.source_id or span.source_id
            if resolved_source not in _VALID_SOURCE_IDS:
                continue
            span_key = (resolved_source, res.start_offset, res.end_offset)
            if span_key in used_spans:
                continue
            used_spans.add(span_key)
            verified.append(
                EvidenceItem(
                    source_id=EvidenceSourceId(resolved_source),
                    quote=res.matched_quote,
                    start_offset=res.start_offset,
                    end_offset=res.end_offset,
                    verification_status=EvidenceStatus.VERIFIED,
                )
            )
    return verified


def _verify_clause_pairs(
    sources: Mapping[str, str],
    candidates: Sequence[tuple[str, str]],
) -> list[EvidenceItem]:
    """Verify synthetic/deterministic clause strings strictly against their sources."""
    return _verify_selected_spans(sources, candidates)


def _extract_threshold_bounds(match: re.Match[str], *, is_high_tier_min: bool) -> tuple[float, bool] | None:
    groups = match.groupdict()
    raw = groups.get("num1") or groups.get("num2")
    if not raw:
        return None
    digits = raw.replace(",", "")
    if len(digits) > 18:
        return None
    try:
        val = float(digits)
    except ValueError:
        return None
    if not math.isfinite(val):
        return None

    op_prefix = (groups.get("op_prefix") or "").strip().lower()
    op_suffix = (groups.get("op_suffix") or "").strip().lower()
    if is_high_tier_min:
        if op_prefix in {"above", "over", ">"}:
            return val, False
        if op_suffix or op_prefix == ">=" or op_prefix.startswith(("at", "min")):
            return val, True
        return val, True

    if op_prefix in {"below", "under", "less than", "<"} or op_prefix.startswith("less"):
        return val, False
    return val, True


def _is_cleanly_disjoint_rules(quotes: Sequence[str]) -> bool:
    """Return True when conditional rules strictly partition non-overlapping numeric thresholds."""
    if len(quotes) != 2:
        return False
    combined = " ".join(quotes)
    if _UNIVERSAL_QUANTIFIER_RE.search(combined) or _ORTHOGONAL_CONDITION_RE.search(combined):
        return False

    thresholds: list[tuple[str, float, bool]] = []
    for text in quotes:
        high_mins = [
            bound
            for m in _UPPER_THRESHOLD_RE.finditer(text)
            if (bound := _extract_threshold_bounds(m, is_high_tier_min=True)) is not None
        ]
        low_maxes = [
            bound
            for m in _LOWER_THRESHOLD_RE.finditer(text)
            if (bound := _extract_threshold_bounds(m, is_high_tier_min=False)) is not None
        ]
        if high_mins and not low_maxes:
            thresholds.append(("high_min", high_mins[0][0], high_mins[0][1]))
        elif low_maxes and not high_mins:
            thresholds.append(("low_max", low_maxes[0][0], low_maxes[0][1]))
        else:
            return False

    kinds = {k for k, _, _ in thresholds}
    if kinds != {"high_min", "low_max"}:
        return False
    _, high_min_val, high_min_incl = next(t for t in thresholds if t[0] == "high_min")
    _, low_max_val, low_max_incl = next(t for t in thresholds if t[0] == "low_max")
    if high_min_val > low_max_val:
        return True
    if high_min_val < low_max_val:
        return False
    return not (high_min_incl and low_max_incl)


def _has_independent_exclusion_inclusion(
    quotes: Sequence[str],
    excl_patterns: tuple[re.Pattern[str], ...],
    incl_patterns: tuple[re.Pattern[str], ...],
    *,
    block_incl_if: tuple[re.Pattern[str], ...] = (),
) -> bool:
    """Require distinct, unnegated opposing quotes rather than substring matches within one negated rule."""
    excl_indices = [
        idx
        for idx, q in enumerate(quotes)
        if not _PHASE_FUTURE_RE.search(q) and any(p.search(q) for p in excl_patterns)
    ]
    if not excl_indices:
        return False
    blocked_patterns = (*excl_patterns, *block_incl_if)
    incl_indices = [
        idx
        for idx, q in enumerate(quotes)
        if not _PHASE_FUTURE_RE.search(q)
        and any(p.search(q) for p in incl_patterns)
        and not any(bp.search(q) for bp in blocked_patterns)
    ]
    return any(i != j for i in excl_indices for j in incl_indices)


def _is_explicit_exclusion_inclusion_pair(quotes: Sequence[str]) -> bool:
    if len(quotes) < 2:
        return False
    if _has_independent_exclusion_inclusion(
        quotes,
        (_EXPLICIT_ONLINE_PAY_EXCL_RE,),
        (_ONLINE_PAY_INCL_RE,),
        block_incl_if=(_EXPLICIT_ALL_PAY_EXCL_RE, _CLAUSE_PAYMENT_NEGATION_RE),
    ):
        return True
    if _has_independent_exclusion_inclusion(
        quotes,
        (_EXPLICIT_ALL_PAY_EXCL_RE,),
        (_ONLINE_PAY_INCL_RE, _COD_INCL_RE),
        block_incl_if=(_EXPLICIT_ONLINE_PAY_EXCL_RE, _COD_EXCL_RE, _CLAUSE_PAYMENT_NEGATION_RE),
    ):
        return True
    if _has_independent_exclusion_inclusion(
        quotes,
        (_COD_EXCL_RE,),
        (_COD_INCL_RE,),
        block_incl_if=(_CLAUSE_PAYMENT_NEGATION_RE,),
    ):
        return True
    if _has_independent_exclusion_inclusion(
        quotes,
        (_SHIPPING_EXCL_RE,),
        (_SHIPPING_INCL_RE,),
    ):
        return True
    if _has_independent_exclusion_inclusion(
        quotes,
        (_ONPREM_ONLY_RE,),
        (_CLOUD_HOSTING_RE,),
    ):
        return True
    if _has_independent_exclusion_inclusion(
        quotes,
        (_ANALYTICS_EXCL_RE,),
        (_ANALYTICS_INCL_RE,),
    ):
        return True
    return False


def _clause_has_positive_fee_amount(text: str) -> bool:
    """Return True only when fee/cost wording specifies a strictly positive charge rather than $0."""
    amounts: list[float] = []
    for match in _FEE_AMOUNT_RE.finditer(text):
        raw = match.group("n1") or match.group("n2") or match.group("n3")
        if not raw:
            continue
        cleaned = raw.replace(",", "")
        if len(cleaned) > 18:
            continue
        try:
            val = float(cleaned)
        except ValueError:
            continue
        if math.isfinite(val):
            amounts.append(val)
    if not amounts:
        return False
    return any(val > 0.0 for val in amounts)


def _is_base_shipping_fee_quote(text: str) -> bool:
    """Return True when a fee clause charges a positive base shipping/delivery fee rather than $0 or special-item handling."""
    if not (_SHIPPING_BASE_FEE_CONTEXT_RE.search(text) and _FEE_CLAUSE_RE.search(text)):
        return False
    if not _clause_has_positive_fee_amount(text):
        return False
    if not _HANDLING_SURCHARGE_RE.search(text):
        return True
    return bool(re.search(r"\b(?:shipping|delivery)\s+(?:fee|charge|cost)s?\b", text, re.IGNORECASE))


def _is_handling_surcharge_quote(text: str) -> bool:
    return bool(
        _HANDLING_SURCHARGE_RE.search(text)
        and _FEE_CLAUSE_RE.search(text)
        and _clause_has_positive_fee_amount(text)
    )


def _is_free_shipping_vs_handling_only(quotes: Sequence[str]) -> bool:
    """Return True for free shipping paired with handling-only surcharge (no base fee, unstacked)."""
    has_free_shipping = any(_FREE_SHIPPING_RE.search(q) for q in quotes)
    has_handling = any(_is_handling_surcharge_quote(q) for q in quotes)
    if not (has_free_shipping and has_handling):
        return False
    has_base_shipping_fee = any(_is_base_shipping_fee_quote(q) for q in quotes)
    if has_base_shipping_fee:
        return False
    return not any(_STACKING_EXPLICIT_RE.search(q) for q in quotes)


def _is_explicit_free_shipping_handling_stack(quotes: Sequence[str]) -> bool:
    has_free_shipping = any(_FREE_SHIPPING_RE.search(q) for q in quotes)
    has_handling = any(_is_handling_surcharge_quote(q) for q in quotes)
    if not (has_free_shipping and has_handling):
        return False
    if any(_is_base_shipping_fee_quote(q) for q in quotes):
        return False
    return any(_STACKING_EXPLICIT_RE.search(q) for q in quotes)


def _is_conditional_exception_guardrail_hit(quotes: Sequence[str]) -> bool:
    """Return True when statements are scoped conditional tiers/exceptions without universal conflict."""
    if _is_explicit_exclusion_inclusion_pair(quotes):
        return False
    if _is_free_shipping_vs_handling_only(quotes):
        return True
    if any(_UNIVERSAL_QUANTIFIER_RE.search(q) for q in quotes):
        return False
    scoped_count = sum(1 for q in quotes if _SCOPED_CONDITION_RE.search(q))
    if scoped_count >= 2:
        return True
    has_orthogonal_exception = any(_ORTHOGONAL_CONDITION_RE.search(q) for q in quotes)
    if scoped_count >= 1 and has_orthogonal_exception:
        return True
    # Single-threshold conditional refinement on COD (e.g., 'Cash on delivery' vs 'only for orders below ₹2,000')
    has_cod_inclusion = any(_COD_INCL_RE.search(q) for q in quotes)
    has_cod_exclusion = any(_COD_EXCL_RE.search(q) for q in quotes)
    return scoped_count >= 1 and has_cod_inclusion and not has_cod_exclusion


_CANDIDATE_NEG_OR_EXCL_RE = re.compile(
    r"(?:"
    r"\bno\s+(?:online|digital|electronic|physical|public|cloud|google|cash\s+on\s+delivery|\bcod\b|shipping|delivery|payments?)\b"
    r"|\b(?:never|without|excluded?|disable[sd]?|discontinue[sd]?|offline[- ]only|only|exclusively|single[- ](?:user|tenant|language))\b"
    r"|\bnot\s+(?:required|needed|allowed|offered|supported|enabled|available|permitted)\b"
    r"|\b(?:do(?:es)?|will|must|should|can|could|would)\s+not\s+(?:require|need|include|have|support|accept|process|allow|offer|use|enable)\b"
    r"|\b(?:cannot|can'?t|won'?t|don'?t|doesn'?t|mustn'?t|shouldn'?t)\s+(?:require|need|include|have|support|accept|process|allow|offer|use|enable)\b"
    r")",
    re.IGNORECASE,
)

_WEAK_TENSION_CUE_RE = re.compile(
    r"\b(?:but|however|although|yet|unclear|confusing|ambiguous|either|might|may|prefer(?:ence)?|priority|only|except|unless)\b",
    re.IGNORECASE,
)

_CONTENT_STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "into", "only", "never",
    "not", "are", "was", "were", "will", "would", "can", "could", "should", "must",
    "have", "has", "had", "does", "did", "all", "any", "per", "orders",
    "order", "project", "app", "application", "website", "site", "system", "portal",
    "store", "storefront", "platform", "need", "needs", "require", "requires",
    "support", "supports", "allow", "allows", "offer", "offers", "include", "includes",
    "use", "using", "via", "also", "when", "more", "than", "without", "exclusively",
})

_RELATIONSHIP_PRIORITY: dict[ConflictRelationship, int] = {
    ConflictRelationship.CONTRADICTION: 3,
    ConflictRelationship.CONDITIONAL_OVERLAP: 2,
    ConflictRelationship.POSSIBLE_CONFLICT: 1,
}


def _normalize_conflict_statement(quote: str) -> str:
    return " ".join(quote.casefold().split()).strip(" .,;:!?\"'")


def _subject_tokens(text: str) -> set[str]:
    tokens = set(re.findall(r"[a-z0-9]{3,}", text.casefold())) - _CONTENT_STOPWORDS
    # Map common domain terms to coarse semantic tags so opposing phrasing on the same domain connects
    if any(t in tokens for t in {"upi", "razorpay", "stripe", "paypal", "paytm", "cod", "card", "cards", "payment", "payments", "checkout", "cash"}):
        tokens.add("__domain_payments__")
    if any(t in tokens for t in {"shipping", "delivery", "courier", "pickup", "nationwide", "doorstep"}):
        tokens.add("__domain_shipping__")
    if any(t in tokens for t in {"aws", "gcp", "azure", "vercel", "render", "cloud", "premise", "servers", "hosting"}):
        tokens.add("__domain_hosting__")
    if any(t in tokens for t in {"english", "french", "spanish", "hindi", "german", "language", "languages", "translation", "translations", "multilingual"}):
        tokens.add("__domain_language__")
    return tokens


@dataclass(frozen=True)
class _TimelinePairAssessment:
    """Explicit separation of mathematical incompatibility, material significance, and conflict severity."""

    is_incompatible: bool
    is_materially_significant: bool
    gap_days: float
    ratio: float
    relationship: ConflictRelationship | None
    resolution_status: ConflictResolutionStatus | None


def _evaluate_candidate_timelines(quotes: Sequence[str]) -> _TimelinePairAssessment | None:
    parsed: list[tuple[float, float]] = []
    for quote in quotes:
        iv = _extract_timeline_interval(quote, require_project_context=False)
        if iv is not None:
            parsed.append(iv)
    if len(parsed) < 2:
        return None
    best: _TimelinePairAssessment | None = None
    for i in range(len(parsed)):
        for j in range(i + 1, len(parsed)):
            assessment = _assess_timeline_intervals(parsed[i], parsed[j])
            if not assessment.is_incompatible:
                continue
            if best is None or (
                (assessment.is_materially_significant, assessment.gap_days)
                > (best.is_materially_significant, best.gap_days)
            ):
                best = assessment
    if best is not None:
        return best
    # All parsed timeline bounds are compatible
    return _assess_timeline_intervals(parsed[0], parsed[0])


def _is_universal_free_shipping_vs_base_fee(quotes: Sequence[str]) -> bool:
    """Return True when quotes oppose universal free shipping against a conditional base shipping fee."""
    has_universal_free_ship = any(
        _FREE_SHIPPING_RE.search(q)
        and _UNIVERSAL_QUANTIFIER_RE.search(q)
        and not _SCOPED_CONDITION_RE.search(q)
        for q in quotes
    )
    has_base_shipping_fee = any(_is_base_shipping_fee_quote(q) for q in quotes)
    return has_universal_free_ship and has_base_shipping_fee


def _budget_intervals_with_indices(quotes: Sequence[str]) -> list[tuple[int, str, float, float]]:
    parsed: list[tuple[int, str, float, float]] = []
    for idx, quote in enumerate(quotes):
        if not quote or not quote.strip():
            continue
        iv = _extract_budget_interval(quote)
        if iv is not None:
            parsed.append((idx, iv[0], iv[1], iv[2]))
    return parsed


def _has_disjoint_candidate_budgets(quotes: Sequence[str]) -> tuple[bool, bool]:
    """Return (has_comparable_budget_pair, has_disjoint_incompatible_budgets)."""
    parsed = _budget_intervals_with_indices(quotes)
    if len(parsed) < 2:
        return False, False
    has_comparable_pair = False
    for i in range(len(parsed)):
        _, cur1, lo1, hi1 = parsed[i]
        for j in range(i + 1, len(parsed)):
            _, cur2, lo2, hi2 = parsed[j]
            if cur1 != cur2 and "GENERIC" not in {cur1, cur2}:
                continue
            has_comparable_pair = True
            if hi1 < lo2 or hi2 < lo1:
                lower_hi = min(hi1, hi2)
                higher_lo = max(lo1, lo2)
                if lower_hi > 0 and (higher_lo - lower_hi) / lower_hi > 0.10:
                    return True, True
    return has_comparable_pair, False


def _extract_non_budget_clauses(quotes: Sequence[str]) -> list[str]:
    """Extract sub-clauses from `quotes` that do not express a concrete project budget figure."""
    non_budget: list[str] = []
    for quote in quotes:
        if not quote or not quote.strip():
            continue
        for sent in _SENTENCE_BREAK_RE.split(quote):
            sent_clean = sent.strip()
            if not sent_clean:
                continue
            subparts = _SUBCLAUSE_SPLIT_RE.split(sent_clean)
            if len(subparts) > 1:
                for sub in subparts:
                    sub_clean = sub.strip(" ,;")
                    if sub_clean and _extract_budget_interval(sub_clean) is None:
                        non_budget.append(sub_clean)
            elif _extract_budget_interval(sent_clean) is None:
                non_budget.append(sent_clean)
    return non_budget


def _are_compatible_non_conflicting_budgets(quotes: Sequence[str]) -> bool:
    """Return True only when comparable budget intervals all overlap with no mixed incompatible pair."""
    if (
        _is_explicit_exclusion_inclusion_pair(quotes)
        or _is_universal_free_shipping_vs_base_fee(quotes)
    ):
        return False
    timeline_eval = _evaluate_candidate_timelines(quotes)
    if timeline_eval is not None and timeline_eval.is_incompatible:
        return False

    non_empty = [q for q in quotes if q and q.strip()]
    parsed = _budget_intervals_with_indices(non_empty)
    if len(parsed) < 2:
        return False

    non_budget_clauses = _extract_non_budget_clauses(non_empty)
    if non_budget_clauses and (
        _is_explicit_exclusion_inclusion_pair(non_budget_clauses)
        or _has_asymmetric_polarity_opposition(non_budget_clauses)
    ):
        return False

    has_comparable_pair = False
    for i in range(len(parsed)):
        _, cur1, lo1, hi1 = parsed[i]
        for j in range(i + 1, len(parsed)):
            _, cur2, lo2, hi2 = parsed[j]
            if cur1 != cur2 and "GENERIC" not in {cur1, cur2}:
                continue
            has_comparable_pair = True
            if hi1 < lo2 or hi2 < lo1:
                return False

    return has_comparable_pair


def _has_asymmetric_polarity_opposition(quotes: Sequence[str]) -> bool:
    neg_or_excl = [q for q in quotes if _CANDIDATE_NEG_OR_EXCL_RE.search(q)]
    non_neg = [q for q in quotes if not _CANDIDATE_NEG_OR_EXCL_RE.search(q)]
    if not neg_or_excl or not non_neg:
        return False
    for q_neg in neg_or_excl:
        tok_neg = _subject_tokens(q_neg)
        for q_pos in non_neg:
            if _normalize_conflict_statement(q_neg) == _normalize_conflict_statement(q_pos):
                continue
            if tok_neg & _subject_tokens(q_pos):
                return True
    return False


def _has_verifiable_opposing_evidence(quotes: Sequence[str]) -> bool:
    """Verify that quotes contain genuinely opposing positions before emitting CONTRADICTION."""
    if _is_free_shipping_vs_handling_only(quotes) or _is_explicit_free_shipping_handling_stack(quotes):
        return False
    if _is_explicit_exclusion_inclusion_pair(quotes):
        return True

    if _is_universal_free_shipping_vs_base_fee(quotes):
        return True

    non_budget_clauses = _extract_non_budget_clauses(quotes)
    if non_budget_clauses and (
        _is_explicit_exclusion_inclusion_pair(non_budget_clauses)
        or _has_asymmetric_polarity_opposition(non_budget_clauses)
    ):
        return True

    has_budgets, disjoint_budgets = _has_disjoint_candidate_budgets(quotes)
    if disjoint_budgets:
        return True
    if has_budgets and _are_compatible_non_conflicting_budgets(quotes):
        return False

    timeline_eval = _evaluate_candidate_timelines(quotes)
    if timeline_eval is not None:
        return timeline_eval.is_incompatible

    return _has_asymmetric_polarity_opposition(quotes)


def _classify_candidate_relationship(
    candidate: ExtractedConflictCandidate,
    evidence_items: Sequence[EvidenceItem],
) -> tuple[ConflictRelationship | None, ConflictResolutionStatus, str]:
    quotes = [ev.quote for ev in evidence_items]
    if _is_cleanly_disjoint_rules(quotes) or _is_explicit_free_shipping_handling_stack(quotes):
        return None, ConflictResolutionStatus.RESOLVED, candidate.explanation

    proposed = candidate.proposed_relationship
    if (
        proposed in {ConflictRelationship.CONTRADICTION, ConflictRelationship.POSSIBLE_CONFLICT}
        and _are_compatible_non_conflicting_budgets(quotes)
    ):
        return None, ConflictResolutionStatus.RESOLVED, candidate.explanation
    if proposed == ConflictRelationship.CONTRADICTION and _is_conditional_exception_guardrail_hit(quotes):
        explanation = (
            f"{candidate.explanation.rstrip('.')} These appear to be compatible conditional rules or "
            "exceptions whose interaction/precedence is unstated and requires client confirmation."
        )
        return ConflictRelationship.CONDITIONAL_OVERLAP, ConflictResolutionStatus.NEEDS_REVIEW, explanation

    if proposed == ConflictRelationship.CONTRADICTION:
        timeline_eval = _evaluate_candidate_timelines(quotes)
        if (
            timeline_eval is not None
            and timeline_eval.is_incompatible
            and not timeline_eval.is_materially_significant
        ):
            explanation = (
                f"{candidate.explanation.rstrip('.')} These timeline bounds are mathematically disjoint "
                f"with a narrow gap ({timeline_eval.gap_days:g} days) and require client confirmation."
            )
            return ConflictRelationship.POSSIBLE_CONFLICT, ConflictResolutionStatus.NEEDS_REVIEW, explanation

        if _has_verifiable_opposing_evidence(quotes):
            return ConflictRelationship.CONTRADICTION, ConflictResolutionStatus.UNRESOLVED, candidate.explanation

        # Reject unopposed restatements/same-side negations; downgrade ambiguous tension cues cleanly
        if quotes and all(_CANDIDATE_NEG_OR_EXCL_RE.search(q) for q in quotes):
            return None, ConflictResolutionStatus.RESOLVED, candidate.explanation
        combined = " ".join(quotes)
        if timeline_eval is not None and not timeline_eval.is_incompatible:
            return None, ConflictResolutionStatus.RESOLVED, candidate.explanation
        if _WEAK_TENSION_CUE_RE.search(combined):
            explanation = (
                f"{candidate.explanation.rstrip('.')} No direct logical contradiction was verified across the "
                "quoted statements; flagged for clarification review instead."
            )
            return ConflictRelationship.POSSIBLE_CONFLICT, ConflictResolutionStatus.NEEDS_REVIEW, explanation
        return None, ConflictResolutionStatus.RESOLVED, candidate.explanation

    return proposed, ConflictResolutionStatus.NEEDS_REVIEW, candidate.explanation


def _spans_overlap(a: EvidenceItem, b: EvidenceItem) -> bool:
    if a.source_id != b.source_id:
        return False
    if a.start_offset is None or a.end_offset is None or b.start_offset is None or b.end_offset is None:
        return a.quote.casefold() in b.quote.casefold() or b.quote.casefold() in a.quote.casefold()
    return max(a.start_offset, b.start_offset) < min(a.end_offset, b.end_offset)


_CONFLICT_META_STOPWORDS = frozenset({
    "conflict", "conflicting", "contradiction", "contradicts", "statement", "statements",
    "requirement", "requirements", "overlap", "overlapping", "possible", "mismatch",
    "tension", "policy", "policies", "rule", "rules", "scope", "same", "appear",
    "between", "one", "another", "unresolved", "conditional", "interaction",
})

_PROPOSITION_SPLIT_RE = re.compile(
    r"(?:\n+|[.;!?]+|,\s*(?:and|but|however|though|although|while|except|unless)\b|\s+(?:and|but|however|though|although|while|whereas)\s+|,\s+)",
    re.IGNORECASE,
)


def _split_proposition_segments(quote: str) -> list[tuple[int, int, str]]:
    """Split a passage into local (rel_start, rel_end, text) proposition segments."""
    segments: list[tuple[int, int, str]] = []
    cursor = 0
    for part in _PROPOSITION_SPLIT_RE.split(quote):
        stripped = part.strip(" ,;.")
        if not stripped:
            cursor += len(part)
            continue
        pos = quote.find(stripped, cursor)
        if pos == -1:
            pos = quote.find(stripped)
        if pos == -1:
            continue
        cursor = pos + len(stripped)
        segments.append((pos, pos + len(stripped), stripped))
    if not segments and quote.strip():
        s = quote.strip()
        start = quote.find(s)
        return [(start, start + len(s), s)]
    return segments


def _detect_conflict_domain_kind(quotes: Sequence[str], title: str) -> str:
    """Classify the conflict's specific domain kind when recognizable from verified passages."""
    if _has_independent_exclusion_inclusion(
        quotes,
        (_EXPLICIT_ONLINE_PAY_EXCL_RE, _EXPLICIT_ALL_PAY_EXCL_RE),
        (_ONLINE_PAY_INCL_RE,),
        block_incl_if=(_CLAUSE_PAYMENT_NEGATION_RE,),
    ):
        return "online_payments"
    if _has_independent_exclusion_inclusion(
        quotes,
        (_COD_EXCL_RE, _EXPLICIT_ALL_PAY_EXCL_RE),
        (_COD_INCL_RE,),
        block_incl_if=(_CLAUSE_PAYMENT_NEGATION_RE,),
    ):
        return "cod"
    if _has_independent_exclusion_inclusion(quotes, (_SHIPPING_EXCL_RE,), (_SHIPPING_INCL_RE,)):
        return "shipping_scope"
    if _is_universal_free_shipping_vs_base_fee(quotes):
        return "shipping_fee_universal"
    if _has_independent_exclusion_inclusion(quotes, (_ONPREM_ONLY_RE,), (_CLOUD_HOSTING_RE,)):
        return "hosting"
    if _has_independent_exclusion_inclusion(quotes, (_ANALYTICS_EXCL_RE,), (_ANALYTICS_INCL_RE,)):
        return "analytics"
    _, disjoint_budgets = _has_disjoint_candidate_budgets(quotes)
    if disjoint_budgets:
        return "budget"
    timeline_eval = _evaluate_candidate_timelines(quotes)
    if timeline_eval is not None and timeline_eval.is_incompatible:
        return "timeline"
    title_low = title.casefold()
    if "online payment" in title_low:
        return "online_payments"
    if "cash on delivery" in title_low or "cod" in title_low:
        return "cod"
    if "shipping scope" in title_low:
        return "shipping_scope"
    if "free shipping" in title_low:
        return "shipping_fee_universal"
    return "general"


def _conflict_disputed_tokens(
    evidence_items: Sequence[EvidenceItem],
    title: str,
    conflict_kind: str,
) -> set[str]:
    """Compute subject and domain tokens actually in dispute across the conflict passages."""
    quotes = [ev.quote for ev in evidence_items]
    per_quote_tokens: list[set[str]] = []
    for q in quotes:
        # Exclude compatible budget filler clauses when the conflict itself is non-budget.
        tok_source = (
            " ".join(_extract_non_budget_clauses([q]))
            if conflict_kind != "budget" and _extract_non_budget_clauses([q])
            else q
        )
        per_quote_tokens.append(_subject_tokens(tok_source))

    disputed: set[str] = set()
    for i in range(len(per_quote_tokens)):
        for j in range(i + 1, len(per_quote_tokens)):
            disputed.update(per_quote_tokens[i] & per_quote_tokens[j])

    title_tokens = _subject_tokens(title) - _CONFLICT_META_STOPWORDS
    disputed.update(title_tokens)

    if conflict_kind in {"online_payments", "cod"}:
        disputed.add("__domain_payments__")
        if conflict_kind == "online_payments":
            disputed.update({"online", "payment", "payments", "card", "credit", "debit", "upi", "stripe", "razorpay", "paypal", "paytm", "phonepe", "netbanking", "wallet"})
        else:
            disputed.update({"cod", "cash", "delivery"})
    elif conflict_kind in {"shipping_scope", "shipping_fee_universal"}:
        disputed.update({"__domain_shipping__", "shipping", "delivery", "courier", "pickup", "fee", "free"})
    elif conflict_kind == "hosting":
        disputed.update({"__domain_hosting__", "cloud", "aws", "gcp", "azure", "premise", "servers", "hosting"})
    elif conflict_kind == "analytics":
        disputed.update({"analytics", "google"})
    elif conflict_kind == "budget":
        disputed.add("budget")
    elif conflict_kind == "timeline":
        disputed.update({"launch", "timeline", "deadline", "release", "completion"})
    return disputed


def _req_matches_domain_conflict(
    req_text: str,
    conflict_kind: str,
) -> bool:
    """Return True when a verified requirement directly asserts a proposition targeted by `conflict_kind`."""
    if _PHASE_FUTURE_RE.search(req_text) or _SCOPED_CONDITION_RE.search(req_text):
        return False
    if conflict_kind == "online_payments":
        is_excl = bool(_EXPLICIT_ONLINE_PAY_EXCL_RE.search(req_text) or _EXPLICIT_ALL_PAY_EXCL_RE.search(req_text))
        is_incl = bool(_ONLINE_PAY_INCL_RE.search(req_text) and not _CLAUSE_PAYMENT_NEGATION_RE.search(req_text))
        return is_excl or is_incl
    if conflict_kind == "cod":
        is_excl = bool(_COD_EXCL_RE.search(req_text))
        is_incl = bool(_COD_INCL_RE.search(req_text) and not _CLAUSE_PAYMENT_NEGATION_RE.search(req_text) and not _COD_EXCL_RE.search(req_text))
        return is_excl or is_incl
    if conflict_kind == "shipping_scope":
        if _NON_PHYSICAL_DELIVERY_RE.search(req_text):
            return False
        return bool(_SHIPPING_EXCL_RE.search(req_text) or _SHIPPING_INCL_RE.search(req_text))
    if conflict_kind == "shipping_fee_universal":
        return bool(
            (_FREE_SHIPPING_RE.search(req_text) and _UNIVERSAL_QUANTIFIER_RE.search(req_text))
            or _is_base_shipping_fee_quote(req_text)
        )
    if conflict_kind == "hosting":
        return bool(_ONPREM_ONLY_RE.search(req_text) or _CLOUD_HOSTING_RE.search(req_text))
    if conflict_kind == "analytics":
        return bool(_ANALYTICS_EXCL_RE.search(req_text) or _ANALYTICS_INCL_RE.search(req_text))
    return False


def _overlapping_subclause_is_relevant(
    req: RequirementItem,
    req_quote: str,
    req_start: int | None,
    req_end: int | None,
    conflict_ev: EvidenceItem,
    other_quote_tokens: set[str],
    disputed_tokens: set[str],
    conflict_kind: str,
) -> bool:
    """Prevent co-occurring unrelated features inside a bundled passage from being attributed to the conflict."""
    segments = _split_proposition_segments(conflict_ev.quote)
    if len(segments) <= 1 and conflict_kind not in {"budget", "general"}:
        return True

    overlapping_segments: list[str] = []
    if (
        conflict_ev.start_offset is not None
        and conflict_ev.end_offset is not None
        and req_start is not None
        and req_end is not None
    ):
        for rel_s, rel_e, seg_text in segments:
            abs_s = conflict_ev.start_offset + rel_s
            abs_e = conflict_ev.start_offset + rel_e
            if max(abs_s, req_start) < min(abs_e, req_end):
                overlapping_segments.append(seg_text)
    else:
        for _, _, seg_text in segments:
            if req_quote.casefold() in seg_text.casefold() or seg_text.casefold() in req_quote.casefold():
                overlapping_segments.append(seg_text)

    if not overlapping_segments:
        overlapping_segments = [req_quote]

    # If requirement covers only a subset of segments in a multi-clause passage (e.g.
    # "provide wishlist" inside "Accept credit cards and provide wishlist."), verify that
    # the covered segment actually intersects the disputed topic/domain rather than riding
    # on a co-occurring clause.
    is_partial_overlap = len(segments) >= 2 and len(overlapping_segments) < len(segments)
    req_surface_text = f"{req.title} {req.description} {' '.join(overlapping_segments)} {req_quote}"
    req_tokens = _subject_tokens(req_surface_text)

    if conflict_kind != "budget" and all(_extract_budget_interval(seg) is not None for seg in overlapping_segments):
        return False

    if is_partial_overlap:
        if conflict_kind in {"online_payments", "cod", "shipping_scope", "shipping_fee_universal", "hosting", "analytics"}:
            return _req_matches_domain_conflict(req_surface_text, conflict_kind) or bool(
                req_tokens & (other_quote_tokens | disputed_tokens)
            )
        return bool(req_tokens & (other_quote_tokens | disputed_tokens))

    if conflict_kind != "budget" and disputed_tokens:
        # Full passage match where an item specifically tracks an unrelated subtopic alongside a non-budget conflict.
        req_only_budget = _extract_budget_interval(req_quote) is not None and not (_subject_tokens(req_quote) & disputed_tokens)
        if req_only_budget:
            return False

    return True


def _match_involved_requirements(
    evidence_items: Sequence[EvidenceItem],
    requirements: Sequence[RequirementItem],
    *,
    title: str = "",
    explanation: str = "",
    explicit_candidate_ids: Sequence[str] = (),
) -> list[str]:
    """Associate requirements via proposition-aligned span overlap and domain contradiction scope."""
    matched_ids: list[str] = []
    seen: set[str] = set()
    conflict_kind = _detect_conflict_domain_kind([ev.quote for ev in evidence_items], title)
    disputed_tokens = _conflict_disputed_tokens(evidence_items, f"{title} {explanation}", conflict_kind)
    explicit_set = set(explicit_candidate_ids)

    per_ev_other_tokens: list[set[str]] = []
    for idx in range(len(evidence_items)):
        others: set[str] = set()
        for j, other_ev in enumerate(evidence_items):
            if j == idx:
                continue
            tok_source = (
                " ".join(_extract_non_budget_clauses([other_ev.quote]))
                if conflict_kind != "budget" and _extract_non_budget_clauses([other_ev.quote])
                else other_ev.quote
            )
            others.update(_subject_tokens(tok_source))
        per_ev_other_tokens.append(others)

    for req in requirements:
        if req.status == RequirementStatus.MISSING:
            continue
        req_evidence = list(req.evidence_items)
        matched_here = False

        if not req_evidence and req.evidence_quote:
            for ev_idx, ev in enumerate(evidence_items):
                if (
                    req.evidence_quote.casefold() in ev.quote.casefold()
                    or ev.quote.casefold() in req.evidence_quote.casefold()
                ):
                    if _overlapping_subclause_is_relevant(
                        req,
                        req.evidence_quote,
                        None,
                        None,
                        ev,
                        per_ev_other_tokens[ev_idx],
                        disputed_tokens,
                        conflict_kind,
                    ):
                        matched_here = True
                        break
        else:
            for req_ev in req_evidence:
                for ev_idx, ev in enumerate(evidence_items):
                    if _spans_overlap(ev, req_ev) and _overlapping_subclause_is_relevant(
                        req,
                        req_ev.quote,
                        req_ev.start_offset,
                        req_ev.end_offset,
                        ev,
                        per_ev_other_tokens[ev_idx],
                        disputed_tokens,
                        conflict_kind,
                    ):
                        matched_here = True
                        break
                if matched_here:
                    break

        if not matched_here and conflict_kind not in {"budget", "timeline"}:
            req_full_text = " ".join(
                part
                for part in (req.evidence_quote, *(ev.quote for ev in req_evidence))
                if part and part.strip()
            )
            if conflict_kind != "general":
                matched_here = _req_matches_domain_conflict(req_full_text, conflict_kind)
            elif req.id in explicit_set and req_full_text:
                # Non-overlapping model-nominated IDs in general conflicts are admitted only
                # if their own evidence shares disputed subject tokens AND opposes polarity.
                req_toks = _subject_tokens(req_full_text)
                if req_toks & disputed_tokens:
                    if not any(
                        _normalize_conflict_statement(req_full_text) == _normalize_conflict_statement(ev.quote)
                        for ev in evidence_items
                    ):
                        matched_here = any(
                            bool(_CANDIDATE_NEG_OR_EXCL_RE.search(req_full_text))
                            != bool(_CANDIDATE_NEG_OR_EXCL_RE.search(ev.quote))
                            for ev in evidence_items
                        )

        if matched_here and req.id not in seen:
            seen.add(req.id)
            matched_ids.append(req.id)

    return matched_ids


def _resolve_overlap_with_existing(
    candidate_evidence: Sequence[EvidenceItem],
    existing_conflicts: Sequence[ConflictItem],
    relationship: ConflictRelationship,
) -> tuple[bool, list[str]]:
    """Return (should_suppress_new, weaker_existing_ids_to_upgrade) for overlapping conflicts."""
    weaker_ids: list[str] = []
    new_priority = _RELATIONSHIP_PRIORITY[relationship]
    for existing in existing_conflicts:
        matched_candidate_count = sum(
            1
            for ev in candidate_evidence
            if any(_spans_overlap(ev, ex_ev) for ex_ev in existing.evidence_items)
        )
        matched_existing_indices = {
            ex_idx
            for ev in candidate_evidence
            for ex_idx, ex_ev in enumerate(existing.evidence_items)
            if _spans_overlap(ev, ex_ev)
        }
        if matched_candidate_count < 2 or len(matched_existing_indices) < 2:
            continue
        if existing.resolution_status == ConflictResolutionStatus.RESOLVED:
            return True, []
        if {existing.relationship, relationship} == {
            ConflictRelationship.CONTRADICTION,
            ConflictRelationship.CONDITIONAL_OVERLAP,
        }:
            continue
        existing_priority = _RELATIONSHIP_PRIORITY[existing.relationship]
        if new_priority <= existing_priority:
            return True, []
        weaker_ids.append(existing.conflict_id)
    return False, weaker_ids


def _conflict_already_covered(
    candidate_evidence: Sequence[EvidenceItem],
    existing_conflicts: Sequence[ConflictItem],
    relationship: ConflictRelationship,
) -> bool:
    should_suppress, _ = _resolve_overlap_with_existing(
        candidate_evidence,
        existing_conflicts,
        relationship,
    )
    return should_suppress


def _normalize_money_amount(num_str: str, unit: str | None) -> float | None:
    cleaned = num_str.replace(",", "")
    if not cleaned or len(cleaned) > 18:
        return None
    try:
        base = float(cleaned)
    except (ValueError, OverflowError):
        return None
    if not math.isfinite(base):
        return None
    u = (unit or "").strip().lower()
    multiplier = 1.0
    if u == "k" or u == "thousand":
        multiplier = 1_000.0
    elif u in {"l", "lakh", "lakhs"}:
        multiplier = 100_000.0
    elif u in {"m", "million"}:
        multiplier = 1_000_000.0
    elif u.startswith("crore"):
        multiplier = 10_000_000.0
    result = base * multiplier
    return result if math.isfinite(result) else None


def _normalize_currency(raw: str | None) -> str | None:
    if not raw:
        return None
    val = raw.strip().lower().rstrip(".")
    if val in {"₹", "rs", "inr"}:
        return "INR"
    if val in {"$", "usd"}:
        return "USD"
    if val in {"€", "eur"}:
        return "EUR"
    if val in {"£", "gbp"}:
        return "GBP"
    return val.upper()


def _extract_budget_interval(clause_text: str) -> tuple[str, float, float] | None:
    if _PHASE_FUTURE_RE.search(clause_text) or _BUDGET_RANGE_RE.search(clause_text):
        return None
    if re.search(r"\b(?:orders?\s+(?:below|above|under|over)|priced\s+(?:from|at)|retainer|per\s+month|/month)\b", clause_text, re.IGNORECASE):
        return None
    matches = list(_MONEY_RE.finditer(clause_text))
    if len(matches) != 1:
        return None
    m = matches[0]
    raw_cur = m.group("cur1") or m.group("cur2")
    raw_num = m.group("num1") or m.group("num2")
    raw_unit = m.group("unit1") or m.group("unit2")
    currency = _normalize_currency(raw_cur) or "GENERIC"
    amount = _normalize_money_amount(raw_num or "", raw_unit)
    if amount is None or amount < 1000:
        return None
    if re.search(
        r"\b(?:up\s+to|maximum|max|under|below|(?:not|never|cannot|do(?:es)?\s+not)\s+exceed|at\s+most|no\s+more\s+than|cap(?:ped\s+at)?|ceiling)\b",
        clause_text,
        re.IGNORECASE,
    ):
        return (currency, 0.0, amount)
    if re.search(r"\b(?:at\s+least|minimum(?:\s+of)?)\b", clause_text, re.IGNORECASE):
        return (currency, amount, float("inf"))
    if re.search(r"\b(?:around|approx(?:imately)?|about)\b", clause_text, re.IGNORECASE):
        return (currency, amount * 0.85, amount * 1.15)
    return (currency, amount, amount)


def _parse_duration_count(digits: str | None, word: str | None) -> int | None:
    val: int | None = None
    if digits:
        if len(digits) > 12:
            return None
        try:
            val = int(digits)
        except (ValueError, OverflowError):
            return None
    elif word:
        val = _WRITTEN_NUMS.get(word.casefold())
    if val is None or val <= 0 or val > 10_000_000:
        return None
    return val


def _duration_unit_multiplier(unit: str) -> int:
    u = unit.lower()
    if u.startswith("day"):
        return 1
    if u.startswith("week"):
        return 7
    if u.startswith("month"):
        return 30
    return 365


def _extract_timeline_interval(
    clause_text: str,
    *,
    require_project_context: bool = True,
) -> tuple[float, float] | None:
    if _PHASE_FUTURE_RE.search(clause_text) or _ORDER_SLA_ONLY_RE.search(clause_text) or _MILESTONE_SUBSET_RE.search(clause_text):
        return None
    if require_project_context and not _TIMELINE_PROJECT_CONTEXT_RE.search(clause_text):
        return None

    range_matches = list(_DURATION_RANGE_RE.finditer(clause_text))
    range_spans = [(rm.start(), rm.end()) for rm in range_matches]

    single_matches: list[re.Match[str]] = []
    for m in _DURATION_RE.finditer(clause_text):
        if any(rs <= m.start() and m.end() <= re_ for rs, re_ in range_spans):
            continue
        qualifier_norm = " ".join((m.group("qualifier") or "").lower().split())
        if qualifier_norm == "after" and _HISTORICAL_AFTER_RE.match(clause_text[m.end() :]):
            continue
        single_matches.append(m)

    if len(range_matches) == 1 and not single_matches:
        rm = range_matches[0]
        lo_val = _parse_duration_count(rm.group("lo_digits"), rm.group("lo_word"))
        hi_val = _parse_duration_count(rm.group("hi_digits"), rm.group("hi_word"))
        if lo_val is None or hi_val is None:
            return None
        hi_unit = rm.group("hi_unit")
        lo_unit = rm.group("lo_unit") or hi_unit
        lo_days = float(lo_val * _duration_unit_multiplier(lo_unit))
        hi_days = float(hi_val * _duration_unit_multiplier(hi_unit))
        if not (math.isfinite(lo_days) and math.isfinite(hi_days)) or lo_days <= 0.0 or lo_days > hi_days:
            return None
        qualifier = " ".join((rm.group("qualifier") or "").lower().split())
        if qualifier in {"around", "approx", "approximately", "about"}:
            return (lo_days * 0.85, hi_days * 1.15)
        return (lo_days, hi_days)

    if range_matches or len(single_matches) != 1:
        return None
    m = single_matches[0]
    val = _parse_duration_count(m.group("digits"), m.group("word"))
    if val is None:
        return None

    try:
        days = float(val * _duration_unit_multiplier(m.group("unit")))
    except (ValueError, OverflowError):
        return None
    if not math.isfinite(days) or days <= 0.0:
        return None

    qualifier = " ".join((m.group("qualifier") or "").lower().split())
    if not qualifier and _HISTORICAL_AFTER_RE.match(clause_text[m.end() :]):
        return None

    if qualifier in {"within", "under", "up to", "at most", "before", "no later than", "no more than"}:
        return (0.0, days)
    if qualifier in {"at least", "minimum", "minimum of", "min", "no earlier than", "not before", "after"}:
        return (days, float("inf"))
    if qualifier in {"around", "approx", "approximately", "about"}:
        return (days * 0.85, days * 1.15)
    return (days, days)


def _extract_timeline_days(
    clause_text: str,
    *,
    require_project_context: bool = True,
) -> tuple[float, float] | None:
    """Backward-compatible wrapper returning normalized timeline intervals."""
    return _extract_timeline_interval(clause_text, require_project_context=require_project_context)


def _assess_timeline_intervals(
    iv1: tuple[float, float],
    iv2: tuple[float, float],
) -> _TimelinePairAssessment:
    """Evaluate interval disjointness separately from material significance and final classification."""
    lo1, hi1 = iv1
    lo2, hi2 = iv2
    is_incompatible = hi1 < lo2 or hi2 < lo1
    if not is_incompatible:
        return _TimelinePairAssessment(
            is_incompatible=False,
            is_materially_significant=False,
            gap_days=0.0,
            ratio=1.0,
            relationship=None,
            resolution_status=None,
        )

    lower_hi = min(hi1, hi2)
    higher_lo = max(lo1, lo2)
    gap_days = higher_lo - lower_hi
    ratio = float("inf") if lower_hi <= 0.0 else (higher_lo / max(1.0, lower_hi))
    is_material = gap_days >= 7.0 and ratio >= 1.5
    if is_material:
        return _TimelinePairAssessment(
            is_incompatible=True,
            is_materially_significant=True,
            gap_days=gap_days,
            ratio=ratio,
            relationship=ConflictRelationship.CONTRADICTION,
            resolution_status=ConflictResolutionStatus.UNRESOLVED,
        )

    # Disjoint bounds below major thresholds (e.g., '<= 10 days' vs '>= 12 days', or 4 weeks vs 1 month)
    # still have no valid shared completion date and require NEEDS_REVIEW rather than compatibility.
    return _TimelinePairAssessment(
        is_incompatible=True,
        is_materially_significant=False,
        gap_days=gap_days,
        ratio=ratio,
        relationship=ConflictRelationship.POSSIBLE_CONFLICT,
        resolution_status=ConflictResolutionStatus.NEEDS_REVIEW,
    )


def _detect_deterministic_conflicts(
    sources: Mapping[str, str],
    requirements: Sequence[RequirementItem],
    existing_conflicts: Sequence[ConflictItem],
    category_by_id: Mapping[str, str],
    used_conflict_ids: set[str],
    *,
    superseded_ids_out: set[str] | None = None,
) -> list[ConflictItem]:
    """Run conservative deterministic checks when extracted conflicts omit real contradictions or overlaps."""
    _validate_sources_contract(sources)
    clauses = _extract_clauses(sources)
    preserved_stage_spans: dict[tuple[str, int, int, str], EvidenceItem] = {}
    for req in requirements:
        if req.status == RequirementStatus.MISSING or req.change_status == RequirementChangeStatus.SUPERSEDED:
            continue
        for ev in req.evidence_items:
            if (
                ev.source_id == EvidenceSourceId.PREVIOUS_ACCEPTED_STAGE
                and ev.verification_status == EvidenceStatus.VERIFIED
                and ev.start_offset is not None
                and ev.end_offset is not None
            ):
                key = (ev.source_id.value, ev.start_offset, ev.end_offset, ev.quote)
                if key not in preserved_stage_spans:
                    preserved_stage_spans[key] = ev
                    clauses.append(
                        _Clause(
                            source_id=ev.source_id.value,
                            text=ev.quote,
                            start_offset=ev.start_offset,
                            end_offset=ev.end_offset,
                        )
                    )
    detected: list[ConflictItem] = []
    local_superseded: set[str] = set()

    def _add_conflict(
        *,
        title: str,
        relationship: ConflictRelationship,
        resolution_status: ConflictResolutionStatus,
        explanation: str,
        evidence_spans: Sequence[_SelectedSpan | _Clause | tuple[str, str]],
    ) -> None:
        all_active = [c for c in [*existing_conflicts, *detected] if c.conflict_id not in local_superseded]
        ev_items = _verify_selected_spans(
            sources,
            evidence_spans,
            preserved_stage_spans=preserved_stage_spans,
        )
        if len(ev_items) < 2:
            return
        should_suppress, weaker_ids = _resolve_overlap_with_existing(ev_items, all_active, relationship)
        if should_suppress:
            return
        if weaker_ids:
            local_superseded.update(weaker_ids)
            if superseded_ids_out is not None:
                superseded_ids_out.update(weaker_ids)
            detected[:] = [c for c in detected if c.conflict_id not in local_superseded]
        involved_ids = _match_involved_requirements(
            ev_items,
            requirements,
            title=title,
            explanation=explanation,
        )
        conf_id = _resolve_conflict_id("", len(used_conflict_ids), used_conflict_ids)
        detected.append(
            ConflictItem(
                conflict_id=conf_id,
                title=title,
                involved_requirement_ids=involved_ids,
                relationship=relationship,
                explanation=explanation,
                evidence_items=ev_items,
                resolution_status=resolution_status,
            )
        )

    # 1. Exclusion vs Inclusion contradictions
    online_excl = [
        c for c in clauses
        if (_EXPLICIT_ONLINE_PAY_EXCL_RE.search(c.text) or _EXPLICIT_ALL_PAY_EXCL_RE.search(c.text))
        and not _SCOPED_CONDITION_RE.search(c.text)
    ]
    online_incl = [
        c for c in clauses
        if _ONLINE_PAY_INCL_RE.search(c.text)
        and not _EXPLICIT_ONLINE_PAY_EXCL_RE.search(c.text)
        and not _EXPLICIT_ALL_PAY_EXCL_RE.search(c.text)
        and not _CLAUSE_PAYMENT_NEGATION_RE.search(c.text)
        and not _PHASE_FUTURE_RE.search(c.text)
    ]
    if online_excl and online_incl:
        _add_conflict(
            title="Conflicting Online Payment Requirement",
            relationship=ConflictRelationship.CONTRADICTION,
            resolution_status=ConflictResolutionStatus.UNRESOLVED,
            explanation=(
                "One statement excludes online payments while another statement specifies accepting online payment methods."
            ),
            evidence_spans=[online_excl[0], online_incl[0]],
        )

    cod_excl = [
        c for c in clauses
        if _COD_EXCL_RE.search(c.text) and not _SCOPED_CONDITION_RE.search(c.text)
    ]
    cod_incl = [
        c for c in clauses
        if _COD_INCL_RE.search(c.text)
        and not _COD_EXCL_RE.search(c.text)
        and not _CLAUSE_PAYMENT_NEGATION_RE.search(c.text)
        and not _PHASE_FUTURE_RE.search(c.text)
    ]
    resolved_cod_sources = {
        ev.source_id.value
        for existing in existing_conflicts
        if existing.resolution_status == ConflictResolutionStatus.RESOLVED
        and any(_COD_EXCL_RE.search(ev.quote) for ev in existing.evidence_items)
        and any(_COD_INCL_RE.search(ev.quote) for ev in existing.evidence_items)
        for ev in existing.evidence_items
    }
    if resolved_cod_sources:
        cod_excl = [c for c in cod_excl if c.source_id not in resolved_cod_sources]
        cod_incl = [c for c in cod_incl if c.source_id not in resolved_cod_sources]
    if cod_excl and cod_incl:
        _add_conflict(
            title="Conflicting Cash on Delivery Policy",
            relationship=ConflictRelationship.CONTRADICTION,
            resolution_status=ConflictResolutionStatus.UNRESOLVED,
            explanation=(
                "Statements disagree on whether Cash on Delivery is supported alongside online payments."
            ),
            evidence_spans=[cod_excl[0], cod_incl[0]],
        )

    ship_excl = [
        c for c in clauses
        if _SHIPPING_EXCL_RE.search(c.text)
        and not _NON_PHYSICAL_DELIVERY_RE.search(c.text)
        and not _SCOPED_CONDITION_RE.search(c.text)
    ]
    ship_incl = [
        c for c in clauses
        if _SHIPPING_INCL_RE.search(c.text)
        and not _SHIPPING_EXCL_RE.search(c.text)
        and not _NON_PHYSICAL_DELIVERY_RE.search(c.text)
        and not _PHASE_FUTURE_RE.search(c.text)
    ]
    if ship_excl and ship_incl:
        _add_conflict(
            title="Conflicting Physical Shipping Scope",
            relationship=ConflictRelationship.CONTRADICTION,
            resolution_status=ConflictResolutionStatus.UNRESOLVED,
            explanation=(
                "One statement excludes physical shipping/delivery while another requires physical shipping or delivery."
            ),
            evidence_spans=[ship_excl[0], ship_incl[0]],
        )

    onprem_only = [c for c in clauses if _ONPREM_ONLY_RE.search(c.text)]
    cloud_host = [c for c in clauses if _CLOUD_HOSTING_RE.search(c.text) and not _ONPREM_ONLY_RE.search(c.text)]
    if onprem_only and cloud_host:
        _add_conflict(
            title="Conflicting Hosting Environment Policy",
            relationship=ConflictRelationship.CONTRADICTION,
            resolution_status=ConflictResolutionStatus.UNRESOLVED,
            explanation=(
                "Statements conflict between restricting deployment to internal/on-premise servers and hosting on public cloud."
            ),
            evidence_spans=[onprem_only[0], cloud_host[0]],
        )

    analytics_excl = [c for c in clauses if _ANALYTICS_EXCL_RE.search(c.text)]
    analytics_incl = [
        c for c in clauses
        if _ANALYTICS_INCL_RE.search(c.text)
        and not _ANALYTICS_EXCL_RE.search(c.text)
        and not _PHASE_FUTURE_RE.search(c.text)
    ]
    if analytics_excl and analytics_incl:
        _add_conflict(
            title="Conflicting Analytics Scope",
            relationship=ConflictRelationship.CONTRADICTION,
            resolution_status=ConflictResolutionStatus.UNRESOLVED,
            explanation="Statements disagree on whether analytics tracking is excluded or required.",
            evidence_spans=[analytics_excl[0], analytics_incl[0]],
        )

    # 2. Universal free shipping vs base shipping fee vs special-item handling surcharge
    universal_free_ship = [
        c for c in clauses
        if _FREE_SHIPPING_RE.search(c.text)
        and _UNIVERSAL_QUANTIFIER_RE.search(c.text)
        and not _SCOPED_CONDITION_RE.search(c.text)
    ]
    base_shipping_fee_clauses = [
        c for c in clauses
        if _is_base_shipping_fee_quote(c.text)
    ]
    handling_surcharge_clauses = [
        c for c in clauses
        if _is_handling_surcharge_quote(c.text)
    ]
    scoped_free_ship = [
        c for c in clauses
        if _FREE_SHIPPING_RE.search(c.text)
        and _SCOPED_CONDITION_RE.search(c.text)
        and not _UNIVERSAL_QUANTIFIER_RE.search(c.text)
    ]

    if universal_free_ship and base_shipping_fee_clauses:
        _add_conflict(
            title="Universal Free Shipping vs. Conditional Fee Contradiction",
            relationship=ConflictRelationship.CONTRADICTION,
            resolution_status=ConflictResolutionStatus.UNRESOLVED,
            explanation=(
                "A universal free-shipping rule for all orders directly contradicts a base shipping fee rule."
            ),
            evidence_spans=[universal_free_ship[0], base_shipping_fee_clauses[0]],
        )

    unstacked_handling_clauses = [
        c for c in handling_surcharge_clauses
        if not _STACKING_EXPLICIT_RE.search(c.text)
    ]
    has_unstacked_handling_interaction = bool(
        unstacked_handling_clauses
        and (universal_free_ship or scoped_free_ship or base_shipping_fee_clauses)
    )
    conditional_pool = [*scoped_free_ship, *base_shipping_fee_clauses]
    if has_unstacked_handling_interaction:
        if universal_free_ship:
            conditional_pool.insert(0, universal_free_ship[0])
        conditional_pool.extend(unstacked_handling_clauses)

    seen_pool_spans: set[tuple[str, int, int]] = set()
    unique_conditional_pool: list[_Clause] = []
    for c in conditional_pool:
        key = (c.source_id, c.start_offset, c.end_offset)
        if key not in seen_pool_spans:
            seen_pool_spans.add(key)
            unique_conditional_pool.append(c)

    if len(unique_conditional_pool) >= 2:
        pool_quotes = [c.text for c in unique_conditional_pool]
        if not _is_cleanly_disjoint_rules(pool_quotes) and not any(
            _STACKING_EXPLICIT_RE.search(q) for q in pool_quotes
        ):
            # Suppress redundant CONDITIONAL_OVERLAP only when pure (u + b) with no handling interaction
            if (
                has_unstacked_handling_interaction
                or len(unique_conditional_pool) > 2
                or not (universal_free_ship and base_shipping_fee_clauses)
            ):
                _add_conflict(
                    title="Conditional Shipping & Handling Rule Interaction",
                    relationship=ConflictRelationship.CONDITIONAL_OVERLAP,
                    resolution_status=ConflictResolutionStatus.NEEDS_REVIEW,
                    explanation=(
                        "Multiple conditional shipping and handling rules exist (such as member exemptions, order thresholds, "
                        "or special item charges), and how they stack or take precedence is unstated."
                    ),
                    evidence_spans=unique_conditional_pool,
                )

    def _span_already_collected(candidate_ev: EvidenceItem, collected: Sequence[_SelectedSpan]) -> bool:
        return any(
            _spans_overlap(
                candidate_ev,
                EvidenceItem(
                    source_id=EvidenceSourceId(item.source_id),
                    quote=item.text,
                    start_offset=item.start_offset,
                    end_offset=item.end_offset,
                    verification_status=EvidenceStatus.VERIFIED,
                ),
            )
            for item in collected
        )

    # 3. Distant incompatible single-phase / total project budgets (all-pairs, order-independent)
    def _budget_scope_kind(text: str) -> str:
        if re.search(r"\b(?:total|overall|combined|project|entire|full)\b", text, re.IGNORECASE):
            return "total"
        m_phase = re.search(r"\bphase\s*(\d+)\b", text, re.IGNORECASE)
        if m_phase:
            return f"phase:{m_phase.group(1)}"
        if re.search(r"\banother\s+phase\b", text, re.IGNORECASE):
            return "other_phase"
        return "general"

    def _is_distinct_subphase_pair(scope1: str, scope2: str) -> bool:
        subphases = scope1.startswith("phase:") or scope1 == "other_phase"
        subphases2 = scope2.startswith("phase:") or scope2 == "other_phase"
        return bool(subphases and subphases2 and scope1 != scope2)

    budget_entries: list[tuple[_SelectedSpan, str, float, float, str]] = []
    for c in clauses:
        if _BUDGET_CONTEXT_RE.search(c.text):
            interval = _extract_budget_interval(c.text)
            if interval is not None:
                budget_entries.append(
                    (_SelectedSpan.from_clause(c), interval[0], interval[1], interval[2], _budget_scope_kind(c.text))
                )

    collected_budget_spans = [entry[0] for entry in budget_entries]
    for req in requirements:
        if req.status == RequirementStatus.MISSING:
            continue
        if infer_requirement_dimension(req, category_by_id) != "budget":
            continue
        for ev in req.evidence_items:
            if _span_already_collected(ev, collected_budget_spans):
                continue
            interval = _extract_budget_interval(ev.quote)
            if interval is not None:
                span = _SelectedSpan.from_evidence(ev)
                budget_entries.append(
                    (span, interval[0], interval[1], interval[2], _budget_scope_kind(ev.quote))
                )
                collected_budget_spans.append(span)

    if len(budget_entries) >= 2:
        conflicting_spans: list[_SelectedSpan] = []
        seen_budget_keys: set[tuple[str, int | None, int | None, str]] = set()
        for i in range(len(budget_entries)):
            span1, cur1, lo1, hi1, scope1 = budget_entries[i]
            for j in range(i + 1, len(budget_entries)):
                span2, cur2, lo2, hi2, scope2 = budget_entries[j]
                if _is_distinct_subphase_pair(scope1, scope2):
                    continue
                if cur1 != cur2 and "GENERIC" not in {cur1, cur2}:
                    continue
                if not (hi1 < lo2 or hi2 < lo1):
                    continue
                lower_hi = min(hi1, hi2)
                higher_lo = max(lo1, lo2)
                if lower_hi > 0 and (higher_lo - lower_hi) / lower_hi > 0.10:
                    for span in (span1, span2):
                        key = (span.source_id, span.start_offset, span.end_offset, span.text)
                        if key not in seen_budget_keys:
                            seen_budget_keys.add(key)
                            conflicting_spans.append(span)

        if len(conflicting_spans) >= 2:
            _add_conflict(
                title="Conflicting Project Budget Amounts",
                relationship=ConflictRelationship.CONTRADICTION,
                resolution_status=ConflictResolutionStatus.UNRESOLVED,
                explanation=(
                    "Multiple incompatible budget figures appear for the same project scope."
                ),
                evidence_spans=conflicting_spans,
            )

    # 4. Distant incompatible single-phase project timelines (all-pairs, separated disjointness vs material threshold)
    timeline_entries: list[tuple[_SelectedSpan, float, float]] = []
    for c in clauses:
        iv = _extract_timeline_interval(c.text, require_project_context=True)
        if iv is not None:
            timeline_entries.append((_SelectedSpan.from_clause(c), iv[0], iv[1]))

    collected_timeline_spans = [entry[0] for entry in timeline_entries]
    for req in requirements:
        if req.status == RequirementStatus.MISSING:
            continue
        if infer_requirement_dimension(req, category_by_id) != "timeline_constraints":
            continue
        for ev in req.evidence_items:
            if _span_already_collected(ev, collected_timeline_spans):
                continue
            iv = _extract_timeline_interval(ev.quote, require_project_context=False)
            if iv is not None:
                span = _SelectedSpan.from_evidence(ev)
                timeline_entries.append((span, iv[0], iv[1]))
                collected_timeline_spans.append(span)

    if len(timeline_entries) >= 2:
        best_timeline_pair: tuple[_TimelinePairAssessment, _SelectedSpan, _SelectedSpan] | None = None
        for i in range(len(timeline_entries)):
            span1, lo1, hi1 = timeline_entries[i]
            for j in range(i + 1, len(timeline_entries)):
                span2, lo2, hi2 = timeline_entries[j]
                assessment = _assess_timeline_intervals((lo1, hi1), (lo2, hi2))
                if not assessment.is_incompatible:
                    continue
                if best_timeline_pair is None or (
                    (assessment.is_materially_significant, assessment.gap_days)
                    > (best_timeline_pair[0].is_materially_significant, best_timeline_pair[0].gap_days)
                ):
                    best_timeline_pair = (assessment, span1, span2)

        if best_timeline_pair is not None:
            assessment, span1, span2 = best_timeline_pair
            if assessment.is_materially_significant:
                _add_conflict(
                    title="Conflicting Project Launch Timelines",
                    relationship=ConflictRelationship.CONTRADICTION,
                    resolution_status=ConflictResolutionStatus.UNRESOLVED,
                    explanation=(
                        "Multiple incompatible project timeline deadlines appear in the same project phase."
                    ),
                    evidence_spans=[span1, span2],
                )
            else:
                _add_conflict(
                    title="Narrowly Disjoint Project Timeline Bounds",
                    relationship=ConflictRelationship.POSSIBLE_CONFLICT,
                    resolution_status=ConflictResolutionStatus.NEEDS_REVIEW,
                    explanation=(
                        f"Timeline constraints are mathematically disjoint with a narrow gap ({assessment.gap_days:g} days), "
                        "leaving no shared completion window without client clarification."
                    ),
                    evidence_spans=[span1, span2],
                )

    return detected


def _is_mutually_exclusive_possible_conflict(conflict: ConflictItem) -> bool:
    quotes = [ev.quote for ev in conflict.evidence_items]
    if _is_free_shipping_vs_handling_only(quotes) or _is_explicit_free_shipping_handling_stack(quotes):
        return False
    if _is_explicit_exclusion_inclusion_pair(quotes):
        return True
    non_budget_clauses = _extract_non_budget_clauses(quotes)
    if non_budget_clauses and (
        _is_explicit_exclusion_inclusion_pair(non_budget_clauses)
        or _has_asymmetric_polarity_opposition(non_budget_clauses)
    ):
        return True
    _, disjoint_budgets = _has_disjoint_candidate_budgets(quotes)
    if disjoint_budgets:
        return True
    timeline_eval = _evaluate_candidate_timelines(quotes)
    if timeline_eval is not None and timeline_eval.is_incompatible:
        return True
    if _is_universal_free_shipping_vs_base_fee(quotes):
        return True
    if _are_compatible_non_conflicting_budgets(quotes):
        return False
    return _has_asymmetric_polarity_opposition(quotes)


def _build_conflict_question_prompt(
    conflict: ConflictItem,
    candidate_question: str | None = None,
) -> tuple[str, str]:
    if candidate_question and candidate_question.strip():
        return candidate_question.strip(), conflict.explanation
    if conflict.relationship == ConflictRelationship.CONDITIONAL_OVERLAP:
        return (
            f"How should these overlapping conditions interact for '{conflict.title}' (which rule takes precedence and do fees stack)?",
            conflict.explanation,
        )
    if conflict.relationship == ConflictRelationship.POSSIBLE_CONFLICT:
        return (
            f"Please clarify how '{conflict.title}' should be resolved so there is no unintended overlap or conflict.",
            conflict.explanation,
        )
    return (
        f"There are conflicting statements regarding '{conflict.title}'. Which requirement should apply for this project?",
        conflict.explanation,
    )


def analyze_conflicts(
    sources: Mapping[str, str],
    requirements: Sequence[RequirementItem],
    candidate_conflicts: Sequence[ExtractedConflictCandidate] = (),
    id_mapping: Mapping[str, str] | None = None,
    category_by_id: Mapping[str, str] | None = None,
    pre_resolved_conflicts: Sequence[ConflictItem] = (),
) -> ConflictAnalysisOutcome:
    """Verify candidate conflicts deterministically, apply safety-net checks, and downgrade contradicted CONFIRMED scope."""
    _validate_sources_contract(sources)
    resolved_categories = category_by_id or {}
    reqs_by_id = {item.id: item for item in requirements}
    used_conflict_ids: set[str] = set()
    accepted_conflicts: list[ConflictItem] = []
    candidate_question_by_conflict_id: dict[str, str] = {}
    warnings: list[str] = []

    for pre_conflict in pre_resolved_conflicts:
        conf_id = _resolve_conflict_id(pre_conflict.conflict_id, len(used_conflict_ids), used_conflict_ids)
        sanitized_involved = [
            rid
            for rid in pre_conflict.involved_requirement_ids
            if (item := reqs_by_id.get(rid)) is not None and item.status != RequirementStatus.MISSING
        ]
        accepted_conflicts.append(
            pre_conflict.model_copy(
                update={
                    "conflict_id": conf_id,
                    "involved_requirement_ids": sanitized_involved,
                    "linked_question_id": None,
                }
            )
        )

    for idx, candidate in enumerate(candidate_conflicts):
        raw_involved = [
            (id_mapping or {}).get(rid.strip(), rid.strip())
            for rid in candidate.involved_requirement_ids
            if rid and rid.strip()
        ]
        # Reject candidates explicitly tying only MISSING items to a conflict
        if raw_involved and all(
            (rid in reqs_by_id and reqs_by_id[rid].status == RequirementStatus.MISSING)
            for rid in raw_involved
        ):
            warnings.append(
                f"Ignored conflict candidate '{candidate.title}': MISSING requirements cannot be conflicts."
            )
            continue

        verified_evidence = _verify_candidate_conflict_passages(
            sources,
            candidate.evidence_passages,
            candidate.title,
            warnings,
        )
        if len(verified_evidence) < 2:
            warnings.append(
                f"Ignored conflict candidate '{candidate.title}': fewer than two distinct verified evidence passages."
            )
            continue

        distinct_statements = {
            norm
            for ev in verified_evidence
            if (norm := _normalize_conflict_statement(ev.quote))
        }
        if len(distinct_statements) < 2:
            warnings.append(
                f"Ignored conflict candidate '{candidate.title}': fewer than two distinct statements across verified evidence passages."
            )
            continue

        relationship, resolution_status, explanation = _classify_candidate_relationship(
            candidate,
            verified_evidence,
        )
        if relationship is None:
            warnings.append(
                f"Ignored conflict candidate '{candidate.title}': statements are cleanly disjoint or non-conflicting."
            )
            continue

        should_suppress, weaker_ids = _resolve_overlap_with_existing(
            verified_evidence,
            accepted_conflicts,
            relationship,
        )
        if should_suppress:
            warnings.append(
                f"Ignored duplicate conflict candidate '{candidate.title}': already covered by an equal or stronger conflict."
            )
            continue
        if weaker_ids:
            superseded_cand = set(weaker_ids)
            accepted_conflicts = [c for c in accepted_conflicts if c.conflict_id not in superseded_cand]
            for sid in superseded_cand:
                candidate_question_by_conflict_id.pop(sid, None)

        evidence_matched_ids = _match_involved_requirements(
            verified_evidence,
            requirements,
            title=candidate.title,
            explanation=explanation,
            explicit_candidate_ids=raw_involved,
        )
        evidence_matched_set = set(evidence_matched_ids)
        filtered_involved: list[str] = []
        seen_involved: set[str] = set()
        for rid in raw_involved:
            if rid in seen_involved:
                continue
            item = reqs_by_id.get(rid)
            if item is None or item.status == RequirementStatus.MISSING:
                continue
            if rid not in evidence_matched_set:
                warnings.append(
                    f"Ignored unverified requirement association '{rid}' for conflict '{candidate.title}'."
                )
                continue
            seen_involved.add(rid)
            filtered_involved.append(rid)

        for rid in evidence_matched_ids:
            if rid not in seen_involved:
                seen_involved.add(rid)
                filtered_involved.append(rid)

        conflict_id = _resolve_conflict_id(candidate.id, idx, used_conflict_ids)
        if candidate.clarification_question and candidate.clarification_question.strip():
            candidate_question_by_conflict_id[conflict_id] = candidate.clarification_question.strip()

        accepted_conflicts.append(
            ConflictItem(
                conflict_id=conflict_id,
                title=candidate.title,
                involved_requirement_ids=filtered_involved,
                relationship=relationship,
                explanation=explanation,
                evidence_items=verified_evidence,
                resolution_status=resolution_status,
            )
        )

    superseded_ids: set[str] = set()
    safety_conflicts = _detect_deterministic_conflicts(
        sources=sources,
        requirements=requirements,
        existing_conflicts=accepted_conflicts,
        category_by_id=resolved_categories,
        used_conflict_ids=used_conflict_ids,
        superseded_ids_out=superseded_ids,
    )
    if superseded_ids:
        accepted_conflicts = [c for c in accepted_conflicts if c.conflict_id not in superseded_ids]
        for sid in superseded_ids:
            candidate_question_by_conflict_id.pop(sid, None)
    all_conflicts = [*accepted_conflicts, *safety_conflicts]

    # Track requirements to downgrade from CONFIRMED -> UNCLEAR before completeness & brief build
    downgrade_reasons_by_req_id: dict[str, str] = {}
    for conflict in all_conflicts:
        if conflict.resolution_status == ConflictResolutionStatus.RESOLVED:
            continue
        should_downgrade = (
            conflict.relationship == ConflictRelationship.CONTRADICTION
            or (
                conflict.relationship == ConflictRelationship.POSSIBLE_CONFLICT
                and _is_mutually_exclusive_possible_conflict(conflict)
            )
        )
        if not should_downgrade:
            continue
        note = (
            f"Downgraded from CONFIRMED due to {conflict.relationship.value.lower()} "
            f"({conflict.conflict_id}): {conflict.title}."
        )
        for req_id in conflict.involved_requirement_ids:
            req = reqs_by_id.get(req_id)
            if req is not None and req.status == RequirementStatus.CONFIRMED:
                downgrade_reasons_by_req_id.setdefault(req_id, note)

    updated_requirements: list[RequirementItem] = []
    for req in requirements:
        downgrade_note = downgrade_reasons_by_req_id.get(req.id)
        if downgrade_note is not None:
            merged_note = (
                f"{req.evidence_note} {downgrade_note}".strip()
                if req.evidence_note
                else downgrade_note
            )
            updated_requirements.append(
                RequirementItem(
                    id=req.id,
                    title=req.title,
                    description=req.description,
                    status=RequirementStatus.UNCLEAR,
                    evidence_quote=req.evidence_quote,
                    evidence_status=req.evidence_status,
                    evidence_items=list(req.evidence_items),
                    evidence_note=merged_note,
                    change_status=req.change_status,
                )
            )
        else:
            updated_requirements.append(req)

    # Guarantee 1:1 unique UNCLEAR target_item_id for every UNRESOLVED / NEEDS_REVIEW conflict
    updated_by_id = {item.id: item for item in updated_requirements}
    used_req_ids = set(updated_by_id.keys())
    assigned_target_ids: set[str] = set()
    conflict_target_by_id: dict[str, str] = {}
    suggested_questions: dict[str, tuple[str, str]] = {}

    for conflict in all_conflicts:
        if conflict.resolution_status not in {
            ConflictResolutionStatus.UNRESOLVED,
            ConflictResolutionStatus.NEEDS_REVIEW,
        }:
            continue

        chosen_target_id: str | None = None
        for rid in conflict.involved_requirement_ids:
            req = updated_by_id.get(rid)
            if (
                req is not None
                and req.status == RequirementStatus.UNCLEAR
                and rid not in assigned_target_ids
            ):
                chosen_target_id = rid
                break

        if chosen_target_id is None:
            review_id = _resolve_req_id(f"req-conflict-{conflict.conflict_id}", used_req_ids)
            review_item = RequirementItem(
                id=review_id,
                title=f"Conflict Review: {conflict.title}",
                description=conflict.explanation,
                status=RequirementStatus.UNCLEAR,
                evidence_quote=conflict.evidence_items[0].quote,
                evidence_status=EvidenceStatus.VERIFIED,
                evidence_items=list(conflict.evidence_items),
                evidence_note=(
                    f"Conflict review item generated for {conflict.relationship.value} ({conflict.conflict_id})."
                ),
            )
            updated_requirements.append(review_item)
            updated_by_id[review_id] = review_item
            chosen_target_id = review_id

        assigned_target_ids.add(chosen_target_id)
        conflict_target_by_id[conflict.conflict_id] = chosen_target_id
        suggested_questions[chosen_target_id] = _build_conflict_question_prompt(
            conflict,
            candidate_question_by_conflict_id.get(conflict.conflict_id),
        )

    return ConflictAnalysisOutcome(
        requirements=updated_requirements,
        conflicts=all_conflicts,
        suggested_questions=suggested_questions,
        conflict_target_by_id=conflict_target_by_id,
        warnings=warnings,
    )
