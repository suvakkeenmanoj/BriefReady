"""Deterministic conflict verification, conditional/exception guardrails, and scope protection."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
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
    RequirementItem,
    RequirementStatus,
)
from app.services.completeness import infer_requirement_dimension
from app.services.evidence_verifier import verify_quote_in_sources

_CLAUSE_SPLIT_RE = re.compile(r"[^\n;!?]+(?:[.;!?]+)?")
_SENTENCE_BREAK_RE = re.compile(r"(?:\n+|;\s*|(?<!\d)\.(?!\d)(?=\s|$)|[!?]+)")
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
    r"\b("
    r"except(?:\s+for)?|unless|only\s+(?:for|on|when|if|above|below|under)|"
    r"for\s+(?:premium|vip|loyalty|club|paid)\s+members?|"
    r"for\s+large\s+appliances?|for\s+heavy\s+items?|for\s+bulk\s+orders?|"
    r"(?:for\s+orders?\s+)?(?:above|over|under|below|exceeding|at\s+least)\s+"
    r"(?:₹|\$|€|£|rs\.?|inr|usd)?\s*\d|"
    r"\d[\d,]*\s+and\s+(?:above|over)|"
    r"additional\s+[^.;\n]{0,40}\b(?:handling\s+)?(?:charge|fee|surcharge)|"
    r"handling\s+(?:charge|fee)|surcharge"
    r")\b",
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
    r"(?:\b(?:above|over|at\s+least|minimum(?:\s+of)?)|>=)\s*(?:₹|\$|€|£|rs\.?|inr|usd)?\s*(\d[\d,]*)"
    r"|(?<!\w)(?:₹|\$|€|£|rs\.?|inr|usd)?\s*(\d[\d,]*)\s*(?:\+|and\s+(?:above|over|more))"
    r")",
    re.IGNORECASE,
)

_LOWER_THRESHOLD_RE = re.compile(
    r"(?:\b(?:below|under|less\s+than)|<=|<)\s*(?:₹|\$|€|£|rs\.?|inr|usd)?\s*(\d[\d,]*)",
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

_COD_EXCL_RE = re.compile(
    r"(?:"
    r"\b(?:not\s+offer(?:ing)?|no\s+longer\s+offer(?:ing)?|disable|remove|discontinue)\s+(?:cash\s+on\s+delivery|\bcod\b)"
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

_FEE_CLAUSE_RE = re.compile(
    r"(?:"
    r"\b(?:costs?|fee|charge|charges|surcharge)\b[^.;\n]{0,30}(?:₹|\$|€|£|rs\.?|inr|usd)?\s*\d"
    r"|\b(?:shipping|delivery|handling)\s+(?:is|will\s+be|at)\s+(?:₹|\$|€|£|rs\.?|inr|usd)\s*\d[\d,]*"
    r"|(?:₹|\$|€|£|rs\.?)\s*\d[\d,]*(?:\.\d+)?[^.;\n]{0,35}\b(?:shipping|delivery|handling|fee|charge|surcharge)\b"
    r"|\badditional\s+(?:₹|\$|€|£|rs\.?)?\s*\d[\d,]*[^.;\n]{0,35}\b(?:charge|fee|surcharge)\b"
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
_DURATION_RE = re.compile(
    rf"\b(?:within|in|for)?\s*(?:(?P<digits>\d+)|(?P<word>{_WRITTEN_KEYS}))\s+(?P<unit>days?|weeks?|months?|years?)\b",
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
    """Verify every conflict passage against its exact named source_id with repeated-span disambiguation."""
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
        span_key = (resolved_source, res.start_offset, res.end_offset)
        if span_key in used_spans:
            warnings.append(
                f"Ignored duplicate evidence span for conflict '{title}' in source '{resolved_source}'."
            )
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
    verified: list[EvidenceItem] = []
    used_spans: set[tuple[str, int, int]] = set()
    for source_id, quote in candidates:
        res = verify_quote_in_sources(
            sources,
            quote,
            source_id=source_id,
            excluded_spans=used_spans,
        )
        if (
            res.is_verified
            and res.matched_quote is not None
            and res.start_offset is not None
            and res.end_offset is not None
        ):
            resolved_source = res.source_id or source_id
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


def _extract_numeric_val(match: re.Match[str]) -> int | None:
    raw = next((grp for grp in match.groups() if grp), None)
    if not raw:
        return None
    try:
        return int(raw.replace(",", ""))
    except ValueError:
        return None


def _is_cleanly_disjoint_rules(quotes: Sequence[str]) -> bool:
    """Return True when conditional rules strictly partition non-overlapping numeric thresholds."""
    if len(quotes) != 2:
        return False
    combined = " ".join(quotes)
    if _UNIVERSAL_QUANTIFIER_RE.search(combined) or _ORTHOGONAL_CONDITION_RE.search(combined):
        return False

    thresholds: list[tuple[str, int]] = []
    for text in quotes:
        uppers = [_extract_numeric_val(m) for m in _UPPER_THRESHOLD_RE.finditer(text)]
        lowers = [_extract_numeric_val(m) for m in _LOWER_THRESHOLD_RE.finditer(text)]
        uppers_clean = [v for v in uppers if v is not None]
        lowers_clean = [v for v in lowers if v is not None]
        if uppers_clean and not lowers_clean:
            thresholds.append(("upper", uppers_clean[0]))
        elif lowers_clean and not uppers_clean:
            thresholds.append(("lower", lowers_clean[0]))
        else:
            return False

    kinds = {k for k, _ in thresholds}
    if kinds != {"upper", "lower"}:
        return False
    upper_val = next(val for k, val in thresholds if k == "upper")
    lower_val = next(val for k, val in thresholds if k == "lower")
    return upper_val >= lower_val


def _is_explicit_exclusion_inclusion_pair(quotes: Sequence[str]) -> bool:
    combined = " ".join(quotes)
    if _EXPLICIT_ONLINE_PAY_EXCL_RE.search(combined) and _ONLINE_PAY_INCL_RE.search(combined):
        return True
    if _EXPLICIT_ALL_PAY_EXCL_RE.search(combined) and (
        _ONLINE_PAY_INCL_RE.search(combined) or _COD_INCL_RE.search(combined)
    ):
        return True
    if _COD_EXCL_RE.search(combined) and _COD_INCL_RE.search(combined):
        return True
    if _SHIPPING_EXCL_RE.search(combined) and _SHIPPING_INCL_RE.search(combined):
        return True
    if _ONPREM_ONLY_RE.search(combined) and _CLOUD_HOSTING_RE.search(combined):
        return True
    return False


def _is_conditional_exception_guardrail_hit(quotes: Sequence[str]) -> bool:
    """Return True when statements are scoped conditional tiers/exceptions without universal conflict."""
    if _is_explicit_exclusion_inclusion_pair(quotes):
        return False
    if any(_UNIVERSAL_QUANTIFIER_RE.search(q) for q in quotes):
        return False
    scoped_count = sum(1 for q in quotes if _SCOPED_CONDITION_RE.search(q))
    if scoped_count >= 2:
        return True
    has_orthogonal_exception = any(_ORTHOGONAL_CONDITION_RE.search(q) for q in quotes)
    return scoped_count >= 1 and has_orthogonal_exception


def _classify_candidate_relationship(
    candidate: ExtractedConflictCandidate,
    evidence_items: Sequence[EvidenceItem],
) -> tuple[ConflictRelationship | None, ConflictResolutionStatus, str]:
    quotes = [ev.quote for ev in evidence_items]
    if _is_cleanly_disjoint_rules(quotes):
        return None, ConflictResolutionStatus.RESOLVED, candidate.explanation

    proposed = candidate.proposed_relationship
    if proposed == ConflictRelationship.CONTRADICTION and _is_conditional_exception_guardrail_hit(quotes):
        explanation = (
            f"{candidate.explanation.rstrip('.')} These appear to be compatible conditional rules or "
            "exceptions whose interaction/precedence is unstated and requires client confirmation."
        )
        return ConflictRelationship.CONDITIONAL_OVERLAP, ConflictResolutionStatus.NEEDS_REVIEW, explanation

    if proposed == ConflictRelationship.CONTRADICTION:
        return ConflictRelationship.CONTRADICTION, ConflictResolutionStatus.UNRESOLVED, candidate.explanation
    return proposed, ConflictResolutionStatus.NEEDS_REVIEW, candidate.explanation


def _spans_overlap(a: EvidenceItem, b: EvidenceItem) -> bool:
    if a.source_id != b.source_id:
        return False
    if a.start_offset is None or a.end_offset is None or b.start_offset is None or b.end_offset is None:
        return a.quote.casefold() in b.quote.casefold() or b.quote.casefold() in a.quote.casefold()
    return max(a.start_offset, b.start_offset) < min(a.end_offset, b.end_offset)


def _match_involved_requirements(
    evidence_items: Sequence[EvidenceItem],
    requirements: Sequence[RequirementItem],
) -> list[str]:
    matched_ids: list[str] = []
    seen: set[str] = set()
    for req in requirements:
        if req.status == RequirementStatus.MISSING:
            continue
        req_evidence = list(req.evidence_items)
        if not req_evidence and req.evidence_quote:
            # Synthesize comparison-only spanless wrapper cleanly without mutating schema item
            for ev in evidence_items:
                if (
                    req.evidence_quote.casefold() in ev.quote.casefold()
                    or ev.quote.casefold() in req.evidence_quote.casefold()
                ):
                    if req.id not in seen:
                        seen.add(req.id)
                        matched_ids.append(req.id)
                    break
            continue

        for req_ev in req_evidence:
            if any(_spans_overlap(ev, req_ev) for ev in evidence_items):
                if req.id not in seen:
                    seen.add(req.id)
                    matched_ids.append(req.id)
                break
    return matched_ids


def _conflict_already_covered(
    candidate_evidence: Sequence[EvidenceItem],
    existing_conflicts: Sequence[ConflictItem],
    relationship: ConflictRelationship,
) -> bool:
    for existing in existing_conflicts:
        if existing.relationship != relationship and not (
            existing.relationship == ConflictRelationship.CONDITIONAL_OVERLAP
            and relationship == ConflictRelationship.CONDITIONAL_OVERLAP
        ):
            # Allow separate universal contradiction and conditional overlap on overlapping shipping rules
            if {existing.relationship, relationship} == {
                ConflictRelationship.CONTRADICTION,
                ConflictRelationship.CONDITIONAL_OVERLAP,
            }:
                continue
        overlap_count = sum(
            1
            for ev in candidate_evidence
            if any(_spans_overlap(ev, ex_ev) for ex_ev in existing.evidence_items)
        )
        if overlap_count >= 2:
            return True
    return False


def _normalize_money_amount(num_str: str, unit: str | None) -> float | None:
    try:
        base = float(num_str.replace(",", ""))
    except ValueError:
        return None
    u = (unit or "").strip().lower()
    if u == "k" or u == "thousand":
        return base * 1_000
    if u in {"l", "lakh", "lakhs"}:
        return base * 100_000
    if u in {"m", "million"}:
        return base * 1_000_000
    if u.startswith("crore"):
        return base * 10_000_000
    return base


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
    if re.search(r"\b(?:up\s+to|maximum|max|under|below|not\s+exceed)\b", clause_text, re.IGNORECASE):
        return (currency, 0.0, amount)
    if re.search(r"\b(?:at\s+least|minimum)\b", clause_text, re.IGNORECASE):
        return (currency, amount, float("inf"))
    if re.search(r"\b(?:around|approx|approximately|about)\b", clause_text, re.IGNORECASE):
        return (currency, amount * 0.85, amount * 1.15)
    return (currency, amount, amount)


def _extract_timeline_days(clause_text: str, *, require_project_context: bool = True) -> tuple[float, float] | None:
    if _PHASE_FUTURE_RE.search(clause_text) or _ORDER_SLA_ONLY_RE.search(clause_text) or _MILESTONE_SUBSET_RE.search(clause_text):
        return None
    if require_project_context and not _TIMELINE_PROJECT_CONTEXT_RE.search(clause_text):
        return None
    matches = list(_DURATION_RE.finditer(clause_text))
    if len(matches) != 1:
        return None
    m = matches[0]
    val: int | None = None
    if m.group("digits"):
        val = int(m.group("digits"))
    elif m.group("word"):
        val = _WRITTEN_NUMS.get(m.group("word").casefold())
    if val is None or val <= 0:
        return None
    unit = m.group("unit").lower()
    if unit.startswith("day"):
        days = float(val)
    elif unit.startswith("week"):
        days = float(val * 7)
    elif unit.startswith("month"):
        days = float(val * 30)
    else:
        days = float(val * 365)
    return (days, days)


def _detect_deterministic_conflicts(
    sources: Mapping[str, str],
    requirements: Sequence[RequirementItem],
    existing_conflicts: Sequence[ConflictItem],
    category_by_id: Mapping[str, str],
    used_conflict_ids: set[str],
) -> list[ConflictItem]:
    """Run conservative deterministic checks when extracted conflicts omit real contradictions or overlaps."""
    clauses = _extract_clauses(sources)
    detected: list[ConflictItem] = []

    def _add_conflict(
        *,
        title: str,
        relationship: ConflictRelationship,
        resolution_status: ConflictResolutionStatus,
        explanation: str,
        evidence_pairs: Sequence[tuple[str, str]],
    ) -> None:
        all_existing = [*existing_conflicts, *detected]
        ev_items = _verify_clause_pairs(sources, evidence_pairs)
        if len(ev_items) < 2:
            return
        if _conflict_already_covered(ev_items, all_existing, relationship):
            return
        involved_ids = _match_involved_requirements(ev_items, requirements)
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
            evidence_pairs=[(online_excl[0].source_id, online_excl[0].text), (online_incl[0].source_id, online_incl[0].text)],
        )

    cod_excl = [
        c for c in clauses
        if _COD_EXCL_RE.search(c.text) and not _SCOPED_CONDITION_RE.search(c.text)
    ]
    cod_incl = [
        c for c in clauses
        if _COD_INCL_RE.search(c.text)
        and not _COD_EXCL_RE.search(c.text)
        and not _PHASE_FUTURE_RE.search(c.text)
    ]
    if cod_excl and cod_incl:
        _add_conflict(
            title="Conflicting Cash on Delivery Policy",
            relationship=ConflictRelationship.CONTRADICTION,
            resolution_status=ConflictResolutionStatus.UNRESOLVED,
            explanation=(
                "Statements disagree on whether Cash on Delivery is supported alongside online payments."
            ),
            evidence_pairs=[(cod_excl[0].source_id, cod_excl[0].text), (cod_incl[0].source_id, cod_incl[0].text)],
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
            evidence_pairs=[(ship_excl[0].source_id, ship_excl[0].text), (ship_incl[0].source_id, ship_incl[0].text)],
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
            evidence_pairs=[(onprem_only[0].source_id, onprem_only[0].text), (cloud_host[0].source_id, cloud_host[0].text)],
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
            evidence_pairs=[(analytics_excl[0].source_id, analytics_excl[0].text), (analytics_incl[0].source_id, analytics_incl[0].text)],
        )

    # 2. Universal free shipping vs shipping fee & conditional overlap rules
    universal_free_ship = [
        c for c in clauses
        if _FREE_SHIPPING_RE.search(c.text)
        and _UNIVERSAL_QUANTIFIER_RE.search(c.text)
        and not _SCOPED_CONDITION_RE.search(c.text)
    ]
    shipping_fee_clauses = [
        c for c in clauses
        if _SHIPPING_OR_HANDLING_CONTEXT_RE.search(c.text)
        and _FEE_CLAUSE_RE.search(c.text)
    ]
    scoped_free_ship = [
        c for c in clauses
        if _FREE_SHIPPING_RE.search(c.text)
        and _SCOPED_CONDITION_RE.search(c.text)
        and not _UNIVERSAL_QUANTIFIER_RE.search(c.text)
    ]

    if universal_free_ship and shipping_fee_clauses:
        pairs = [(universal_free_ship[0].source_id, universal_free_ship[0].text)]
        pairs.append((shipping_fee_clauses[0].source_id, shipping_fee_clauses[0].text))
        _add_conflict(
            title="Universal Free Shipping vs. Conditional Fee Contradiction",
            relationship=ConflictRelationship.CONTRADICTION,
            resolution_status=ConflictResolutionStatus.UNRESOLVED,
            explanation=(
                "A universal free-shipping rule for all orders directly contradicts an order or handling fee rule."
            ),
            evidence_pairs=pairs,
        )

    conditional_pool = [*scoped_free_ship, *shipping_fee_clauses]
    # Deduplicate same span inside conditional_pool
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
            # Focus conditional overlap on scoped rules/exceptions (e.g. premium members, threshold fee, handling surcharge)
            if len(unique_conditional_pool) > 2 or not (universal_free_ship and shipping_fee_clauses):
                _add_conflict(
                    title="Conditional Shipping & Handling Rule Interaction",
                    relationship=ConflictRelationship.CONDITIONAL_OVERLAP,
                    resolution_status=ConflictResolutionStatus.NEEDS_REVIEW,
                    explanation=(
                        "Multiple conditional shipping and handling rules exist (such as member exemptions, order thresholds, "
                        "or special item charges), and how they stack or take precedence is unstated."
                    ),
                    evidence_pairs=[(c.source_id, c.text) for c in unique_conditional_pool],
                )

    # 3. Distant incompatible single-phase project budgets
    budget_entries: list[tuple[str, str, str, float, float]] = []
    seen_budget_quotes: set[str] = set()
    for c in clauses:
        if _BUDGET_CONTEXT_RE.search(c.text):
            interval = _extract_budget_interval(c.text)
            if interval is not None:
                budget_entries.append((c.source_id, c.text, interval[0], interval[1], interval[2]))
                seen_budget_quotes.add(c.text.casefold())

    for req in requirements:
        if req.status == RequirementStatus.MISSING:
            continue
        if infer_requirement_dimension(req, category_by_id) != "budget":
            continue
        for ev in req.evidence_items:
            if ev.quote.casefold() in seen_budget_quotes:
                continue
            interval = _extract_budget_interval(ev.quote)
            if interval is not None:
                budget_entries.append((ev.source_id.value, ev.quote, interval[0], interval[1], interval[2]))
                seen_budget_quotes.add(ev.quote.casefold())

    if len(budget_entries) >= 2:
        src1, q1, cur1, lo1, hi1 = budget_entries[0]
        for src2, q2, cur2, lo2, hi2 in budget_entries[1:]:
            if cur1 != cur2 and "GENERIC" not in {cur1, cur2}:
                continue
            disjoint = hi1 < lo2 or hi2 < lo1
            if not disjoint:
                continue
            lower_hi = min(hi1, hi2)
            higher_lo = max(lo1, lo2)
            if lower_hi > 0 and (higher_lo - lower_hi) / lower_hi > 0.10:
                _add_conflict(
                    title="Conflicting Project Budget Amounts",
                    relationship=ConflictRelationship.CONTRADICTION,
                    resolution_status=ConflictResolutionStatus.UNRESOLVED,
                    explanation=(
                        "Multiple incompatible budget figures appear for the same project scope."
                    ),
                    evidence_pairs=[(src1, q1), (src2, q2)],
                )
                break

    # 4. Distant incompatible single-phase project timelines
    timeline_entries: list[tuple[str, str, float, float]] = []
    seen_timeline_quotes: set[str] = set()
    for c in clauses:
        span_days = _extract_timeline_days(c.text, require_project_context=True)
        if span_days is not None:
            timeline_entries.append((c.source_id, c.text, span_days[0], span_days[1]))
            seen_timeline_quotes.add(c.text.casefold())
    for req in requirements:
        if req.status == RequirementStatus.MISSING:
            continue
        if infer_requirement_dimension(req, category_by_id) != "timeline_constraints":
            continue
        for ev in req.evidence_items:
            if ev.quote.casefold() in seen_timeline_quotes:
                continue
            span_days = _extract_timeline_days(ev.quote, require_project_context=False)
            if span_days is not None:
                timeline_entries.append((ev.source_id.value, ev.quote, span_days[0], span_days[1]))
                seen_timeline_quotes.add(ev.quote.casefold())

    if len(timeline_entries) >= 2:
        src1, q1, lo1, hi1 = timeline_entries[0]
        for src2, q2, lo2, hi2 in timeline_entries[1:]:
            if max(lo1, lo2) == min(lo1, lo2):
                continue
            shorter = min(lo1, lo2)
            longer = max(lo1, lo2)
            if longer - shorter >= 7.0 and longer / max(1.0, shorter) >= 1.5:
                _add_conflict(
                    title="Conflicting Project Launch Timelines",
                    relationship=ConflictRelationship.CONTRADICTION,
                    resolution_status=ConflictResolutionStatus.UNRESOLVED,
                    explanation=(
                        "Multiple incompatible project timeline deadlines appear in the same project phase."
                    ),
                    evidence_pairs=[(src1, q1), (src2, q2)],
                )
                break

    return detected


def _is_mutually_exclusive_possible_conflict(conflict: ConflictItem) -> bool:
    quotes = [ev.quote for ev in conflict.evidence_items]
    combined = " ".join(quotes)
    if _is_explicit_exclusion_inclusion_pair(quotes):
        return True
    has_polarity = any(_OPPOSING_POLARITY_LEFT_RE.search(q) for q in quotes)
    has_fee_or_num = bool(re.search(r"(?:₹|\$|€|£|\d)", combined))
    if has_polarity and has_fee_or_num:
        return True
    return len(re.findall(r"\b(?:only|never|exclusively)\b", combined, re.IGNORECASE)) >= 1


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
) -> ConflictAnalysisOutcome:
    """Verify candidate conflicts deterministically, apply safety-net checks, and downgrade contradicted CONFIRMED scope."""
    resolved_categories = category_by_id or {}
    reqs_by_id = {item.id: item for item in requirements}
    used_conflict_ids: set[str] = set()
    accepted_conflicts: list[ConflictItem] = []
    candidate_question_by_conflict_id: dict[str, str] = {}
    warnings: list[str] = []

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

        relationship, resolution_status, explanation = _classify_candidate_relationship(
            candidate,
            verified_evidence,
        )
        if relationship is None:
            warnings.append(
                f"Ignored conflict candidate '{candidate.title}': rules apply to cleanly disjoint conditions."
            )
            continue

        filtered_involved: list[str] = []
        seen_involved: set[str] = set()
        for rid in raw_involved:
            item = reqs_by_id.get(rid)
            if item is None or item.status == RequirementStatus.MISSING or rid in seen_involved:
                continue
            seen_involved.add(rid)
            filtered_involved.append(rid)

        if not filtered_involved:
            filtered_involved = _match_involved_requirements(verified_evidence, requirements)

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

    safety_conflicts = _detect_deterministic_conflicts(
        sources=sources,
        requirements=requirements,
        existing_conflicts=accepted_conflicts,
        category_by_id=resolved_categories,
        used_conflict_ids=used_conflict_ids,
    )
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
