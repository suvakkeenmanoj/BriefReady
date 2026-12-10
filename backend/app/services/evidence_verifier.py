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
    r")\b",
    re.IGNORECASE,
)

_FUTURE_CONSIDERATION_RE = re.compile(
    r"\b(?:may|might|could)\s+(?:consider|add|integrate|include)|future\s+phase|phase\s*2|later\s+phase\b",
    re.IGNORECASE,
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
    alnum_count = sum(1 for ch in norm_quote if ch.isalnum())
    if alnum_count < _MIN_ALNUM_EVIDENCE_CHARS:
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
    alnum_count = sum(1 for ch in norm_quote if ch.isalnum())
    if alnum_count < _MIN_ALNUM_EVIDENCE_CHARS:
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


def _split_mixed_unclear_item(
    original_request: str,
    item: RequirementItem,
    used_ids: set[str],
    category_by_id: dict[str, str],
) -> list[RequirementItem] | None:
    """Split verified UNCLEAR items containing distinct concrete + subjective clauses."""
    if item.status != RequirementStatus.UNCLEAR or item.evidence_status != EvidenceStatus.VERIFIED:
        return None
    candidate_quotes = _candidate_item_quotes(item)
    if not candidate_quotes:
        return None

    for quote_text in candidate_quotes:
        platform_match = _MIXED_PLATFORM_UI_RE.search(quote_text)
        if platform_match is not None:
            left_res = verify_quote(original_request, platform_match.group("left"))
            right_res = verify_quote(original_request, platform_match.group("right"))
            if (
                left_res.is_verified
                and left_res.matched_quote is not None
                and right_res.is_verified
                and right_res.matched_quote is not None
            ):
                confirmed_id = _resolve_unique_id(f"{item.id}-confirmed", len(used_ids), used_ids)
                category_by_id.setdefault(confirmed_id, "functional_scope")
                if item.id not in category_by_id:
                    category_by_id[item.id] = "design_ux"
                return [
                    RequirementItem(
                        id=confirmed_id,
                        title="Responsive Desktop and Mobile Browser Support",
                        description="Verified cross-device support explicitly stated in the client request.",
                        status=RequirementStatus.CONFIRMED,
                        evidence_quote=left_res.matched_quote,
                        evidence_status=EvidenceStatus.VERIFIED,
                        evidence_items=[_build_verified_evidence_item(left_res)],
                    ),
                    RequirementItem(
                        id=item.id,
                        title="Visual Design and Interface Polish",
                        description=item.description,
                        status=RequirementStatus.UNCLEAR,
                        evidence_quote=right_res.matched_quote,
                        evidence_status=EvidenceStatus.VERIFIED,
                        evidence_items=[_build_verified_evidence_item(right_res)],
                        evidence_note=item.evidence_note,
                    ),
                ]

        capacity_match = _MIXED_CAPACITY_SCALING_RE.search(quote_text)
        if capacity_match is not None:
            left_res = verify_quote(original_request, capacity_match.group("left"))
            right_res = verify_quote(original_request, capacity_match.group("right"))
            if (
                left_res.is_verified
                and left_res.matched_quote is not None
                and right_res.is_verified
                and right_res.matched_quote is not None
            ):
                confirmed_id = _resolve_unique_id(f"{item.id}-confirmed", len(used_ids), used_ids)
                category_by_id.setdefault(confirmed_id, "functional_scope")
                return [
                    RequirementItem(
                        id=confirmed_id,
                        title="Initial User Capacity",
                        description="Concrete initial user capacity stated in the client request.",
                        status=RequirementStatus.CONFIRMED,
                        evidence_quote=left_res.matched_quote,
                        evidence_status=EvidenceStatus.VERIFIED,
                        evidence_items=[_build_verified_evidence_item(left_res)],
                    ),
                    RequirementItem(
                        id=item.id,
                        title="Future Scalability Expectations",
                        description=item.description,
                        status=RequirementStatus.UNCLEAR,
                        evidence_quote=right_res.matched_quote,
                        evidence_status=EvidenceStatus.VERIFIED,
                        evidence_items=[_build_verified_evidence_item(right_res)],
                        evidence_note=item.evidence_note,
                    ),
                ]

    return None


def _split_mixed_domain_hosting_item(
    original_request: str,
    item: RequirementItem,
    used_ids: set[str],
    category_by_id: dict[str, str],
) -> list[RequirementItem] | None:
    """Split a verified item combining domain ownership with an undecided hosting provider in either order."""
    if item.evidence_status != EvidenceStatus.VERIFIED:
        return None
    if item.status not in (RequirementStatus.CONFIRMED, RequirementStatus.UNCLEAR):
        return None
    candidate_quotes = _candidate_item_quotes(item)
    if not candidate_quotes:
        return None

    for quote_text in candidate_quotes:
        segments = [
            seg.strip()
            for seg in _DOMAIN_HOSTING_SEGMENT_SPLIT_RE.split(quote_text)
            if seg and seg.strip()
        ]
        domain_quote: str | None = None
        hosting_quote: str | None = None
        for seg in segments:
            has_domain = _DOMAIN_OWNED_CLAUSE_RE.search(seg)
            has_hosting = _HOSTING_UNDECIDED_CLAUSE_RE.search(seg)
            if has_domain and not has_hosting and domain_quote is None:
                domain_quote = has_domain.group(0)
            elif has_hosting and hosting_quote is None:
                hosting_quote = seg
                if has_domain and domain_quote is None:
                    domain_quote = has_domain.group(0)

        if domain_quote is None or hosting_quote is None:
            continue

        left_res = verify_quote(original_request, domain_quote)
        right_res = verify_quote(original_request, hosting_quote)
        if (
            not left_res.is_verified
            or left_res.matched_quote is None
            or not right_res.is_verified
            or right_res.matched_quote is None
        ):
            continue

        domain_id = _resolve_unique_id(f"{item.id}-domain", len(used_ids), used_ids)
        category_by_id.setdefault(domain_id, "infrastructure_hosting")
        category_by_id[item.id] = "infrastructure_hosting"
        return [
            RequirementItem(
                id=domain_id,
                title="Existing Domain Ownership",
                description="Client already owns a domain name for the project.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote=left_res.matched_quote,
                evidence_status=EvidenceStatus.VERIFIED,
                evidence_items=[_build_verified_evidence_item(left_res)],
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

    return None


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
                elif OUT_OF_CURRENT_SCOPE_RE.search(
                    f"{candidate.title} {candidate.description} {' '.join(e.quote for e in verified_evidence_items)}"
                ) and _FUTURE_CONSIDERATION_RE.search(
                    f"{candidate.title} {candidate.description} {' '.join(e.quote for e in verified_evidence_items)}"
                ):
                    verified_items.append(
                        RequirementItem(
                            id=resolved_id,
                            title=candidate.title,
                            description=candidate.description,
                            status=RequirementStatus.UNCLEAR,
                            evidence_quote=primary_quote,
                            evidence_status=EvidenceStatus.VERIFIED,
                            evidence_items=verified_evidence_items,
                            evidence_note="Future-phase consideration explicitly excluded from the current project scope.",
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
            all_quotes_text = " ".join(e.quote for e in verified_evidence_items)
            out_of_scope_note = (
                "Future-phase consideration explicitly excluded from the current project scope."
                if OUT_OF_CURRENT_SCOPE_RE.search(
                    f"{candidate.title} {candidate.description} {all_quotes_text}"
                )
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
            )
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
        for ev in item.evidence_items:
            res = verify_quote_in_sources(
                active_sources,
                ev.quote,
                source_id=ev.source_id.value,
            )
            if res.is_verified and res.matched_quote is not None:
                verified_ev = _build_verified_evidence_item(res, source_id=ev.source_id.value)
                span_key = (
                    verified_ev.source_id.value,
                    verified_ev.start_offset or 0,
                    verified_ev.end_offset or 0,
                )
                if span_key not in seen_spans:
                    seen_spans.add(span_key)
                    reverified_items.append(verified_ev)
            elif failure_reason is None:
                failure_reason = res.reason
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
        )

    # target_status == RequirementStatus.UNCLEAR
    if reverified_items:
        return RequirementItem(
            id=item.id,
            title=item.title,
            description=item.description,
            status=RequirementStatus.UNCLEAR,
            evidence_quote=reverified_items[0].quote,
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_items=reverified_items,
            evidence_note=item.evidence_note,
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
    )
