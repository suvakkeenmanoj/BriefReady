"""Deterministic Python evidence verification and reclassification safeguards."""

from collections.abc import Sequence
from dataclasses import dataclass, field
import unicodedata

from app.schemas.brief import (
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


@dataclass(frozen=True)
class QuoteVerificationResult:
    """Result of verifying a candidate quotation against the original request."""

    is_verified: bool
    matched_quote: str | None
    reason: str | None = None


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


def verify_quote(original_request: str, candidate_quote: str | None) -> QuoteVerificationResult:
    """Verify deterministically that `candidate_quote` originates from `original_request`."""
    if candidate_quote is None or not candidate_quote.strip():
        return QuoteVerificationResult(
            is_verified=False,
            matched_quote=None,
            reason="No supporting quotation was provided.",
        )

    norm_quote, _ = _normalize_with_spans(candidate_quote)
    alnum_count = sum(1 for ch in norm_quote if ch.isalnum())
    if alnum_count < _MIN_ALNUM_EVIDENCE_CHARS:
        return QuoteVerificationResult(
            is_verified=False,
            matched_quote=None,
            reason="Supporting quotation does not contain substantive text.",
        )

    norm_source, source_spans = _normalize_with_spans(original_request)
    search_from = 0
    while search_from <= len(norm_source) - len(norm_quote):
        pos = norm_source.find(norm_quote, search_from)
        if pos == -1:
            break

        if _has_word_boundaries(norm_source, pos, norm_quote):
            orig_start = source_spans[pos][0]
            orig_end = source_spans[pos + len(norm_quote) - 1][1]
            exact_slice = original_request[orig_start:orig_end]
            return QuoteVerificationResult(
                is_verified=True,
                matched_quote=exact_slice,
            )

        search_from = pos + 1

    return QuoteVerificationResult(
        is_verified=False,
        matched_quote=None,
        reason="Supporting quotation could not be verified in the original request.",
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


def verify_requirements(
    original_request: str,
    candidates: Sequence[ExtractedRequirementCandidate],
) -> VerificationOutcome:
    """Verify candidate requirements deterministically against `original_request`."""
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
            if candidate.evidence_quote and candidate.evidence_quote.strip():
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
                    evidence_note=note,
                )
            )
            continue

        quote_result = verify_quote(original_request, candidate.evidence_quote)

        if candidate.proposed_status == RequirementStatus.CONFIRMED:
            if quote_result.is_verified and quote_result.matched_quote is not None:
                verified_items.append(
                    RequirementItem(
                        id=resolved_id,
                        title=candidate.title,
                        description=candidate.description,
                        status=RequirementStatus.CONFIRMED,
                        evidence_quote=quote_result.matched_quote,
                        evidence_status=EvidenceStatus.VERIFIED,
                    )
                )
            else:
                reason = quote_result.reason or "Supporting quotation could not be verified."
                warnings.append(
                    f"Downgraded '{candidate.title}' ({resolved_id}) from CONFIRMED to UNCLEAR: {reason}"
                )
                verified_items.append(
                    RequirementItem(
                        id=resolved_id,
                        title=candidate.title,
                        description=candidate.description,
                        status=RequirementStatus.UNCLEAR,
                        evidence_quote=None,
                        evidence_status=EvidenceStatus.UNSUPPORTED,
                        evidence_note=f"Downgraded from CONFIRMED: {reason}",
                    )
                )
            continue

        # proposed_status == RequirementStatus.UNCLEAR
        if quote_result.is_verified and quote_result.matched_quote is not None:
            verified_items.append(
                RequirementItem(
                    id=resolved_id,
                    title=candidate.title,
                    description=candidate.description,
                    status=RequirementStatus.UNCLEAR,
                    evidence_quote=quote_result.matched_quote,
                    evidence_status=EvidenceStatus.VERIFIED,
                )
            )
        else:
            reason = quote_result.reason or "Supporting quotation could not be verified."
            if candidate.evidence_quote and candidate.evidence_quote.strip():
                warnings.append(
                    f"Rejected unverified quotation for UNCLEAR item '{candidate.title}' ({resolved_id}): {reason}"
                )
            verified_items.append(
                RequirementItem(
                    id=resolved_id,
                    title=candidate.title,
                    description=candidate.description,
                    status=RequirementStatus.UNCLEAR,
                    evidence_quote=None,
                    evidence_status=EvidenceStatus.UNSUPPORTED,
                    evidence_note=reason,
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
) -> RequirementItem:
    """Reclassify a requirement while enforcing deterministic evidence verification."""
    request = ReclassificationRequest(item=item, target_status=target_status)

    if target_status == RequirementStatus.CONFIRMED:
        quote_result = verify_quote(original_request, item.evidence_quote)
        if not quote_result.is_verified or quote_result.matched_quote is None:
            raise ValueError(
                "Unsupported or unverified evidence cannot be reclassified to CONFIRMED."
            )
        return RequirementItem(
            id=item.id,
            title=item.title,
            description=item.description,
            status=RequirementStatus.CONFIRMED,
            evidence_quote=quote_result.matched_quote,
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_note=item.evidence_note,
        )

    if target_status == RequirementStatus.UNCLEAR:
        quote_result = verify_quote(original_request, item.evidence_quote)
        if quote_result.is_verified and quote_result.matched_quote is not None:
            return RequirementItem(
                id=item.id,
                title=item.title,
                description=item.description,
                status=RequirementStatus.UNCLEAR,
                evidence_quote=quote_result.matched_quote,
                evidence_status=EvidenceStatus.VERIFIED,
                evidence_note=item.evidence_note,
            )
        return RequirementItem(
            id=item.id,
            title=item.title,
            description=item.description,
            status=RequirementStatus.UNCLEAR,
            evidence_quote=None,
            evidence_status=EvidenceStatus.UNSUPPORTED,
            evidence_note=quote_result.reason or item.evidence_note,
        )

    return request.apply()
