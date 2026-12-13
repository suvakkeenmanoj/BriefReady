"""Deterministic M3 latest-stage clarification reconciliation and reclassification service."""

from collections.abc import Mapping, Sequence
import logging
import re
import time
from uuid import uuid4

from fastapi import HTTPException

from app.core.config import Settings
from app.schemas.brief import (
    MIN_CLARIFICATION_RESPONSE_PRINTABLE_CHARS,
    AnalysisResponse,
    ClarificationQuestion,
    ClarificationResolutionStatus,
    ClarificationSummary,
    ClarifyRequest,
    ConflictItem,
    ConflictRelationship,
    ConflictResolutionStatus,
    DecisionOwner,
    EvidenceItem,
    EvidenceSourceId,
    EvidenceStatus,
    ExtractedClarificationCandidate,
    ExtractedClarificationRequirementCandidate,
    ExtractedConflictCandidate,
    ExtractedConflictEvidenceCandidate,
    QuestionResolutionRecord,
    ReclassifyApiRequest,
    RequirementChangeRecord,
    RequirementChangeStatus,
    RequirementItem,
    RequirementStatus,
)
from app.services.analyzer import RequestLimitValidationError
from app.services.brief_builder import (
    build_clarification_questions,
    build_project_brief,
    reconcile_conflict_questions,
)
from app.services.completeness import (
    classify_decision_owner,
    evaluate_completeness,
    infer_requirement_dimension,
)
from app.services.conflict_analyzer import (
    _COD_EXCL_RE,
    _COD_INCL_RE,
    _ONLINE_PAY_INCL_RE,
    _SCOPED_CONDITION_RE,
    analyze_conflicts,
)
from app.services.evidence_verifier import (
    _is_scope_exclusion_applicable_to_item,
    verify_candidate_evidence_across_sources,
    verify_quote_in_sources,
    verify_reclassification,
)
from app.services.gemini_client import GeminiRequirementExtractor
from app.services.prioritizer import prioritize_decisions

logger = logging.getLogger(__name__)

_COD_TERM_RE = re.compile(r"\b(?:cash\s+on\s+delivery|cod)\b", re.IGNORECASE)
_PAYMENT_REENABLE_RE = re.compile(
    r"\b(?:re-?enable|restore|bring\s+back|also\s+(?:offer|accept|allow|support))\b[^.;\n]{0,35}\b(?:cash\s+on\s+delivery|cod)\b",
    re.IGNORECASE,
)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?\n;])\s+")


def _validate_clarify_configured_limits(
    original_request: str,
    latest_clarification_response: str,
    settings: Settings,
) -> None:
    """Enforce configured length limits with concise-clarification support."""
    if len(original_request.strip()) < settings.min_request_chars:
        raise RequestLimitValidationError(
            f"original_request must contain at least {settings.min_request_chars} "
            "non-whitespace characters."
        )
    if len(original_request) > settings.max_request_chars:
        raise RequestLimitValidationError(
            f"original_request exceeds configured maximum length of {settings.max_request_chars} characters."
        )

    printable_chars = sum(
        1
        for ch in latest_clarification_response.strip()
        if ch.isprintable() and not ch.isspace()
    )
    if printable_chars < MIN_CLARIFICATION_RESPONSE_PRINTABLE_CHARS:
        raise RequestLimitValidationError(
            f"latest_clarification_response must contain at least {MIN_CLARIFICATION_RESPONSE_PRINTABLE_CHARS} "
            "printable non-whitespace characters."
        )
    if len(latest_clarification_response) > settings.max_request_chars:
        raise RequestLimitValidationError(
            f"latest_clarification_response exceeds configured maximum length of "
            f"{settings.max_request_chars} characters."
        )


def _roll_forward_evidence_list(evidence_items: Sequence[EvidenceItem]) -> list[EvidenceItem]:
    """Transition prior-turn clarification evidence to `previous_accepted_stage` provenance."""
    rolled: list[EvidenceItem] = []
    for ev in evidence_items:
        if ev.source_id == EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE:
            rolled.append(ev.model_copy(update={"source_id": EvidenceSourceId.PREVIOUS_ACCEPTED_STAGE}))
        else:
            rolled.append(ev)
    return rolled


def _roll_forward_requirement(item: RequirementItem) -> RequirementItem:
    """Return a copy of a carried-forward requirement with Stage N-1 clarification sources preserved."""
    rolled_ev = _roll_forward_evidence_list(item.evidence_items)
    if rolled_ev == item.evidence_items:
        return item
    return item.model_copy(update={"evidence_items": rolled_ev})


def _roll_forward_conflict(conflict: ConflictItem) -> ConflictItem:
    """Return a copy of a carried-forward conflict with Stage N-1 clarification sources preserved."""
    rolled_ev = _roll_forward_evidence_list(conflict.evidence_items)
    if rolled_ev == conflict.evidence_items:
        return conflict
    return conflict.model_copy(update={"evidence_items": rolled_ev})


def _build_previous_summary(previous: AnalysisResponse) -> str:
    """Construct a compact, stateless snapshot summary for single-call clarification extraction."""
    lines: list[str] = ["Requirements:"]
    for item in previous.requirements:
        change_note = f", change={item.change_status.value}" if item.change_status else ""
        quote_preview = f' | quote="{item.evidence_quote}"' if item.evidence_quote else ""
        lines.append(
            f"- {item.id} ({item.status.value}{change_note}): {item.title} — {item.description}{quote_preview}"
        )

    if previous.conflicts:
        lines.append("\nConflicts:")
        for conflict in previous.conflicts:
            lines.append(
                f"- {conflict.conflict_id} ({conflict.relationship.value}, {conflict.resolution_status.value}): "
                f"{conflict.title} [involved={','.join(conflict.involved_requirement_ids)}] — {conflict.explanation}"
            )

    if previous.clarification_questions:
        lines.append("\nClarification Questions:")
        for q in previous.clarification_questions:
            conflict_tag = f", conflict={q.linked_conflict_id}" if q.linked_conflict_id else ""
            lines.append(
                f"- {q.id} (target={q.target_item_id}, status={q.target_status.value}{conflict_tag}): {q.question}"
            )

    return "\n".join(lines)


def _norm_title_key(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def _merge_evidence_items(
    existing: Sequence[EvidenceItem],
    additions: Sequence[EvidenceItem],
) -> list[EvidenceItem]:
    """Merge verified EvidenceItems while deduplicating identical source offsets and quotes."""
    merged: list[EvidenceItem] = []
    seen_spans: set[tuple[str, int | None, int | None]] = set()
    for ev in [*existing, *additions]:
        if ev.verification_status != EvidenceStatus.VERIFIED:
            continue
        span_key = (ev.source_id.value, ev.start_offset, ev.end_offset)
        if span_key in seen_spans:
            continue
        seen_spans.add(span_key)
        merged.append(ev)
    return merged


def _apply_scope_exclusion_if_applicable(item: RequirementItem) -> RequirementItem:
    """Keep explicitly deferred future-phase items out of confirmed Phase 1 commitments."""
    if (
        item.status in {RequirementStatus.CONFIRMED, RequirementStatus.UNCLEAR}
        and item.change_status not in {RequirementChangeStatus.SUPERSEDED, RequirementChangeStatus.CONFLICTED}
        and _is_scope_exclusion_applicable_to_item(item)
    ):
        return item.model_copy(
            update={
                "status": RequirementStatus.UNCLEAR,
                "evidence_note": "Future-phase consideration explicitly excluded from the current project scope.",
                "is_future_phase": True,
            }
        )
    if item.status == RequirementStatus.CONFIRMED or item.change_status == RequirementChangeStatus.SUPERSEDED:
        if item.is_future_phase:
            return item.model_copy(update={"is_future_phase": False})
    return item


def _find_matching_baseline_id(
    cand: ExtractedClarificationRequirementCandidate,
    baseline_by_id: Mapping[str, RequirementItem],
    title_index: Mapping[str, str],
) -> str | None:
    if cand.replaces_requirement_id:
        rep = cand.replaces_requirement_id.strip()
        if rep in baseline_by_id:
            return rep
    cid = cand.id.strip()
    if cid and cid in baseline_by_id:
        return cid
    norm = _norm_title_key(cand.title)
    if norm and norm in title_index:
        return title_index[norm]
    return None


def _next_unique_req_id(candidate_id: str, used_ids: set[str], seq_start: int = 1) -> str:
    cleaned = candidate_id.strip()
    if cleaned and cleaned not in used_ids:
        used_ids.add(cleaned)
        return cleaned
    seq = seq_start
    while f"req-clar-{seq}" in used_ids:
        seq += 1
    generated = f"req-clar-{seq}"
    used_ids.add(generated)
    return generated


def _verify_candidate_evidence_items(
    cand: ExtractedClarificationRequirementCandidate,
    sources: Mapping[str, str],
) -> tuple[list[EvidenceItem], list[str]]:
    pairs: list[tuple[str, str]] = []
    if cand.evidence_passages:
        for passage in cand.evidence_passages:
            if passage.quote and passage.quote.strip():
                pairs.append((passage.source_id, passage.quote))
    else:
        default_source = cand.source_id or EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value
        for q in [cand.evidence_quote, *cand.evidence_quotes]:
            if q and q.strip():
                pairs.append((default_source, q))
    if not pairs:
        return [], []
    return verify_candidate_evidence_across_sources(sources, pairs)


def _find_verified_clarification_clauses(
    clarification_text: str,
    pattern: re.Pattern[str],
    *,
    exclude_pattern: re.Pattern[str] | None = None,
) -> list[EvidenceItem]:
    """Extract and verify clause-level matches from latest_clarification_response."""
    sources = {EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value: clarification_text}
    found: list[EvidenceItem] = []
    seen_spans: set[tuple[str, int, int]] = set()
    for part in _SENTENCE_SPLIT_RE.split(clarification_text.strip()):
        cleaned = part.strip()
        if not cleaned:
            continue
        if not pattern.search(cleaned):
            continue
        if exclude_pattern is not None and exclude_pattern.search(cleaned):
            continue
        res = verify_quote_in_sources(
            sources,
            cleaned,
            source_id=EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value,
            excluded_spans=seen_spans,
        )
        if res.is_verified and res.matched_quote is not None and res.start_offset is not None and res.end_offset is not None:
            span_key = (
                EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value,
                res.start_offset,
                res.end_offset,
            )
            if span_key not in seen_spans:
                seen_spans.add(span_key)
                found.append(
                    EvidenceItem(
                        source_id=EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE,
                        quote=res.matched_quote,
                        start_offset=res.start_offset,
                        end_offset=res.end_offset,
                        verification_status=EvidenceStatus.VERIFIED,
                    )
                )
    return found


def _find_cod_evidence_on_item(item: RequirementItem) -> EvidenceItem | None:
    for ev in item.evidence_items:
        if _COD_TERM_RE.search(ev.quote) and not _COD_EXCL_RE.search(ev.quote):
            return ev
    return item.evidence_items[0] if item.evidence_items and _COD_TERM_RE.search(item.description) else None


def _item_mentions_online_payments(item: RequirementItem) -> bool:
    combined = f"{item.title} {item.description} {item.evidence_quote or ''}"
    return bool(_ONLINE_PAY_INCL_RE.search(combined) or re.search(r"\bonline\s+payments?\b", combined, re.IGNORECASE))


def _item_mentions_cod(item: RequirementItem) -> bool:
    if item.change_status == RequirementChangeStatus.SUPERSEDED:
        return False
    combined = f"{item.title} {item.description} {item.evidence_quote or ''}"
    return bool(_COD_TERM_RE.search(combined))


def _reconcile_cod_overrides_and_conditions(
    *,
    sources: Mapping[str, str],
    working_items: list[RequirementItem],
    previous_items: Sequence[RequirementItem],
    previous_conflicts: Sequence[ConflictItem],
    category_by_id: dict[str, str],
) -> tuple[list[RequirementItem], list[ConflictItem], list[ExtractedConflictCandidate], set[str]]:
    """Deterministically enforce explicit COD removal and conditional COD (< ₹2,000) updates."""
    clar_text = sources[EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value]
    orig_text = sources[EvidenceSourceId.ORIGINAL_REQUEST.value]

    pre_resolved_conflicts: list[ConflictItem] = [
        conflict
        for conflict in previous_conflicts
        if conflict.resolution_status == ConflictResolutionStatus.RESOLVED
    ]
    extra_candidate_conflicts: list[ExtractedConflictCandidate] = []
    cod_superseded_ids: set[str] = set()

    has_clar_cod_excl = bool(_COD_EXCL_RE.search(clar_text))
    has_clar_cod_cond = bool(
        _COD_INCL_RE.search(clar_text)
        and _SCOPED_CONDITION_RE.search(clar_text)
        and not has_clar_cod_excl
    )

    if has_clar_cod_excl:
        excl_evs = _find_verified_clarification_clauses(clar_text, _COD_EXCL_RE)
        if not excl_evs:
            excl_evs = _find_verified_clarification_clauses(clar_text, _ONLINE_PAY_INCL_RE)
        online_evs = _find_verified_clarification_clauses(clar_text, _ONLINE_PAY_INCL_RE)

        # Locate baseline COD quote across previous snapshot or original request
        baseline_cod_ev: EvidenceItem | None = None
        for prev_item in previous_items:
            if _item_mentions_cod(prev_item):
                baseline_cod_ev = _find_cod_evidence_on_item(prev_item)
                if baseline_cod_ev is not None:
                    break
        if baseline_cod_ev is None and _COD_TERM_RE.search(orig_text):
            orig_cod_match = _COD_TERM_RE.search(orig_text)
            if orig_cod_match:
                res = verify_quote_in_sources(
                    sources,
                    orig_cod_match.group(0),
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST.value,
                )
                if res.is_verified and res.matched_quote and res.start_offset is not None and res.end_offset is not None:
                    baseline_cod_ev = EvidenceItem(
                        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                        quote=res.matched_quote,
                        start_offset=res.start_offset,
                        end_offset=res.end_offset,
                        verification_status=EvidenceStatus.VERIFIED,
                    )

        if excl_evs:
            updated: list[RequirementItem] = []
            used_ids = {item.id for item in working_items}
            saw_standalone_superseded_cod = False
            involved_ids: list[str] = []

            for item in working_items:
                if item.change_status == RequirementChangeStatus.SUPERSEDED:
                    updated.append(item)
                    cod_superseded_ids.add(item.id)
                    continue
                if item.status == RequirementStatus.MISSING:
                    updated.append(item)
                    continue

                mentions_cod = _item_mentions_cod(item)
                mentions_online = _item_mentions_online_payments(item)

                if mentions_cod and not mentions_online:
                    saw_standalone_superseded_cod = True
                    cod_superseded_ids.add(item.id)
                    involved_ids.append(item.id)
                    category_by_id.setdefault(item.id, "payments")
                    updated.append(
                        RequirementItem(
                            id=item.id,
                            title="Cash on Delivery Removed (Online Payments Only)",
                            description=(
                                "Cash on delivery was explicitly excluded per the latest client clarification; "
                                "customers must pay online only."
                            ),
                            status=RequirementStatus.CONFIRMED,
                            evidence_quote=excl_evs[0].quote,
                            evidence_status=EvidenceStatus.VERIFIED,
                            evidence_items=list(excl_evs),
                            evidence_note=(
                                "Explicitly superseded at latest clarification stage; removed from active deliverables."
                            ),
                            change_status=RequirementChangeStatus.SUPERSEDED,
                        )
                    )
                elif mentions_cod and mentions_online:
                    preserved_online_evs = [
                        ev
                        for ev in item.evidence_items
                        if _ONLINE_PAY_INCL_RE.search(ev.quote) or not _COD_TERM_RE.search(ev.quote)
                    ]
                    merged_online = _merge_evidence_items(preserved_online_evs, online_evs or excl_evs)
                    if merged_online:
                        category_by_id.setdefault(item.id, "payments")
                        involved_ids.append(item.id)
                        updated.append(
                            RequirementItem(
                                id=item.id,
                                title="Online Payments Only",
                                description=(
                                    "Support online payments only (cash on delivery explicitly removed per latest clarification)."
                                ),
                                status=RequirementStatus.CONFIRMED,
                                evidence_quote=merged_online[0].quote,
                                evidence_status=EvidenceStatus.VERIFIED,
                                evidence_items=merged_online,
                                evidence_note=None,
                                change_status=RequirementChangeStatus.CHANGED,
                            )
                        )
                    else:
                        updated.append(item)
                elif mentions_online:
                    merged_online = _merge_evidence_items(item.evidence_items, online_evs or excl_evs)
                    category_by_id.setdefault(item.id, "payments")
                    involved_ids.append(item.id)
                    updated.append(
                        item.model_copy(
                            update={
                                "status": RequirementStatus.CONFIRMED,
                                "evidence_quote": merged_online[0].quote,
                                "evidence_status": EvidenceStatus.VERIFIED,
                                "evidence_items": merged_online,
                                "impact_level": None,
                                "impact_reason": None,
                                "risk_if_unresolved": None,
                                "change_status": item.change_status or RequirementChangeStatus.UNCHANGED,
                            }
                        )
                    )
                else:
                    updated.append(item)

            if baseline_cod_ev is not None and not saw_standalone_superseded_cod:
                sup_id = _next_unique_req_id("req-cod-superseded", used_ids)
                cod_superseded_ids.add(sup_id)
                involved_ids.append(sup_id)
                category_by_id[sup_id] = "payments"
                updated.append(
                    RequirementItem(
                        id=sup_id,
                        title="Cash on Delivery Removed (Online Payments Only)",
                        description=(
                            "Baseline Cash on Delivery was explicitly discontinued in favor of online-only payments."
                        ),
                        status=RequirementStatus.CONFIRMED,
                        evidence_quote=excl_evs[0].quote,
                        evidence_status=EvidenceStatus.VERIFIED,
                        evidence_items=list(excl_evs),
                        evidence_note="Superseded by latest client clarification; excluded from deliverables.",
                        change_status=RequirementChangeStatus.SUPERSEDED,
                    )
                )

            if baseline_cod_ev is not None:
                conflict_evs = _merge_evidence_items([baseline_cod_ev], excl_evs)
                if len(conflict_evs) >= 2:
                    pre_resolved_conflicts.append(
                        ConflictItem(
                            conflict_id="conf-cod-override",
                            title="Cash on Delivery Removed by Online-Only Clarification",
                            involved_requirement_ids=involved_ids,
                            relationship=ConflictRelationship.CONTRADICTION,
                            explanation=(
                                "Original project scope included Cash on Delivery, whereas the latest client "
                                "clarification explicitly removes Cash on Delivery in favor of online payments only. "
                                "Resolved according to the latest client instruction."
                            ),
                            evidence_items=conflict_evs,
                            resolution_status=ConflictResolutionStatus.RESOLVED,
                        )
                    )

            return updated, pre_resolved_conflicts, extra_candidate_conflicts, cod_superseded_ids

    if has_clar_cod_cond:
        raw_cond_evs = _find_verified_clarification_clauses(clar_text, _SCOPED_CONDITION_RE)
        cond_evs = [ev for ev in raw_cond_evs if _COD_TERM_RE.search(ev.quote)] or raw_cond_evs
        baseline_cod_ev = None
        for prev_item in previous_items:
            if _COD_TERM_RE.search(f"{prev_item.title} {prev_item.description} {prev_item.evidence_quote or ''}"):
                baseline_cod_ev = _find_cod_evidence_on_item(prev_item)
                if baseline_cod_ev is not None:
                    break
        if baseline_cod_ev is None and _COD_TERM_RE.search(orig_text):
            orig_cod_match = _COD_TERM_RE.search(orig_text)
            if orig_cod_match:
                res = verify_quote_in_sources(
                    sources,
                    orig_cod_match.group(0),
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST.value,
                )
                if res.is_verified and res.matched_quote and res.start_offset is not None and res.end_offset is not None:
                    baseline_cod_ev = EvidenceItem(
                        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                        quote=res.matched_quote,
                        start_offset=res.start_offset,
                        end_offset=res.end_offset,
                        verification_status=EvidenceStatus.VERIFIED,
                    )

        if cond_evs:
            updated = []
            used_ids = {item.id for item in working_items}
            updated_cod_req_id: str | None = None
            cond_clause = cond_evs[0].quote.rstrip(". ")
            cond_label_match = re.search(
                r"\b((?:below|under|above|over|up\s+to|at\s+most|at\s+least)\s+(?:₹|\$|€|£|rs\.?|inr|usd)?\s*\d[\d,]*(?:\.\d+)?)\b",
                cond_clause,
                re.IGNORECASE,
            )
            cond_suffix = (
                f" (Conditional: Orders {cond_label_match.group(1)})"
                if cond_label_match
                else " (Conditional Order Threshold)"
            )

            for item in working_items:
                if item.status == RequirementStatus.MISSING:
                    updated.append(item)
                    continue
                mentions_cod = _COD_TERM_RE.search(
                    f"{item.title} {item.description} {item.evidence_quote or ''}"
                )
                mentions_online = _item_mentions_online_payments(item)
                if mentions_cod and not mentions_online:
                    merged_evs = _merge_evidence_items(item.evidence_items, cond_evs)
                    category_by_id.setdefault(item.id, "payments")
                    updated_cod_req_id = item.id
                    updated.append(
                        RequirementItem(
                            id=item.id,
                            title=f"Cash on Delivery{cond_suffix}",
                            description=f"Support Cash on Delivery conditionally: {cond_clause}.",
                            status=RequirementStatus.CONFIRMED,
                            evidence_quote=merged_evs[0].quote,
                            evidence_status=EvidenceStatus.VERIFIED,
                            evidence_items=merged_evs,
                            evidence_note=None,
                            change_status=RequirementChangeStatus.CHANGED,
                        )
                    )
                elif mentions_cod and mentions_online:
                    # Split bundled "online payments and cash on delivery" into separate deliverables
                    online_only_evs = [
                        ev for ev in item.evidence_items if _ONLINE_PAY_INCL_RE.search(ev.quote) or "online" in ev.quote.casefold()
                    ] or list(item.evidence_items)
                    category_by_id.setdefault(item.id, "payments")
                    updated.append(
                        RequirementItem(
                            id=item.id,
                            title="Online Payments",
                            description="Support online payment methods at checkout.",
                            status=RequirementStatus.CONFIRMED,
                            evidence_quote=online_only_evs[0].quote,
                            evidence_status=EvidenceStatus.VERIFIED,
                            evidence_items=online_only_evs,
                            change_status=item.change_status or RequirementChangeStatus.UNCHANGED,
                        )
                    )
                    if not any(
                        r is not item
                        and _COD_TERM_RE.search(f"{r.title} {r.description}")
                        and not _item_mentions_online_payments(r)
                        for r in working_items
                    ):
                        cod_id = _next_unique_req_id("req-cod-conditional", used_ids)
                        updated_cod_req_id = cod_id
                        category_by_id[cod_id] = "payments"
                        cod_evs = _merge_evidence_items(
                            [baseline_cod_ev] if baseline_cod_ev else [],
                            cond_evs,
                        )
                        updated.append(
                            RequirementItem(
                                id=cod_id,
                                title=f"Cash on Delivery{cond_suffix}",
                                description=f"Support Cash on Delivery conditionally: {cond_clause}.",
                                status=RequirementStatus.CONFIRMED,
                                evidence_quote=cod_evs[0].quote,
                                evidence_status=EvidenceStatus.VERIFIED,
                                evidence_items=cod_evs,
                                change_status=RequirementChangeStatus.CHANGED,
                            )
                        )
                else:
                    updated.append(item)

            if baseline_cod_ev is not None and updated_cod_req_id is not None:
                extra_candidate_conflicts.append(
                    ExtractedConflictCandidate(
                        id="conf-cod-conditional",
                        title="Conditional Cash on Delivery Eligibility Rule",
                        involved_requirement_ids=[updated_cod_req_id],
                        proposed_relationship=ConflictRelationship.CONDITIONAL_OVERLAP,
                        explanation=(
                            f"Original scope supported Cash on Delivery broadly, whereas the latest clarification "
                            f"restricts it conditionally ({cond_clause}). Confirm checkout handling for orders "
                            "outside that threshold."
                        ),
                        evidence_passages=[
                            ExtractedConflictEvidenceCandidate(
                                source_id=baseline_cod_ev.source_id.value,
                                quote=baseline_cod_ev.quote,
                            ),
                            ExtractedConflictEvidenceCandidate(
                                source_id=EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value,
                                quote=cond_evs[0].quote,
                            ),
                        ],
                        clarification_question=(
                            f"For orders outside '{cond_clause}', should checkout allow online payments only "
                            "or enforce a different fallback?"
                        ),
                    )
                )

            return updated, pre_resolved_conflicts, extra_candidate_conflicts, cod_superseded_ids

    # Preserve prior explicit supersessions on Stage N -> N+1 transitions unless re-enabled
    if not _PAYMENT_REENABLE_RE.search(clar_text):
        for item in previous_items:
            if item.change_status == RequirementChangeStatus.SUPERSEDED:
                cod_superseded_ids.add(item.id)

    return working_items, pre_resolved_conflicts, extra_candidate_conflicts, cod_superseded_ids


def _resolve_prior_questions(
    *,
    previous_questions: Sequence[ClarificationQuestion],
    previous_items_by_id: Mapping[str, RequirementItem],
    final_requirements: Sequence[RequirementItem],
    final_questions: Sequence[ClarificationQuestion],
    final_conflicts: Sequence[ConflictItem],
    dimension_assessments_by_id: Mapping[str, object],
    question_updates: Sequence[object],
    sources: Mapping[str, str],
    category_by_id: Mapping[str, str],
    cod_superseded_ids: set[str],
) -> tuple[list[QuestionResolutionRecord], list[ClarificationQuestion], set[str]]:
    """Classify each prior question into ANSWERED, PARTIALLY_ANSWERED, UNANSWERED, or SUPERSEDED."""
    final_req_by_id = {item.id: item for item in final_requirements}
    final_q_by_target = {q.target_item_id: q for q in final_questions}
    final_conf_by_id = {c.conflict_id: c for c in final_conflicts}
    clar_text = sources[EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value]

    update_by_q_id = {}
    update_by_target_id = {}
    for upd in question_updates:
        pq_id = getattr(upd, "previous_question_id", "").strip()
        tgt_id = getattr(upd, "target_item_id", "").strip()
        if pq_id:
            update_by_q_id[pq_id] = upd
        if tgt_id:
            update_by_target_id[tgt_id] = upd

    resolutions: list[QuestionResolutionRecord] = []
    superseded_target_ids: set[str] = set(cod_superseded_ids)
    superseded_non_confirmed_req_ids: set[str] = set(cod_superseded_ids)

    for prev_q in previous_questions:
        upd = update_by_q_id.get(prev_q.id) or update_by_target_id.get(prev_q.target_item_id)
        current_target = final_req_by_id.get(prev_q.target_item_id)
        prev_target = previous_items_by_id.get(prev_q.target_item_id)

        # Verify optional update quote strictly against latest clarification text
        verified_upd_evs: list[EvidenceItem] = []
        raw_upd_quote = getattr(upd, "evidence_quote", None) if upd is not None else None
        if raw_upd_quote and str(raw_upd_quote).strip():
            q_res = verify_quote_in_sources(
                sources,
                str(raw_upd_quote),
                source_id=EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value,
            )
            if (
                q_res.is_verified
                and q_res.matched_quote is not None
                and q_res.start_offset is not None
                and q_res.end_offset is not None
            ):
                verified_upd_evs.append(
                    EvidenceItem(
                        source_id=EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE,
                        quote=q_res.matched_quote,
                        start_offset=q_res.start_offset,
                        end_offset=q_res.end_offset,
                        verification_status=EvidenceStatus.VERIFIED,
                    )
                )

        clar_evs_on_target = [
            ev
            for ev in (current_target.evidence_items if current_target else ())
            if ev.source_id == EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE
            and ev.verification_status == EvidenceStatus.VERIFIED
        ]
        all_supporting_evs = _merge_evidence_items(clar_evs_on_target, verified_upd_evs)

        linked_conflict = (
            final_conf_by_id.get(prev_q.linked_conflict_id)
            if prev_q.linked_conflict_id
            else None
        )
        proposed_res = getattr(upd, "proposed_resolution", None) if upd is not None else None
        upd_explanation = str(getattr(upd, "explanation", "") or "").strip() if upd is not None else ""

        is_target_superseded = (
            prev_q.target_item_id in superseded_target_ids
            or (
                current_target is not None
                and current_target.change_status == RequirementChangeStatus.SUPERSEDED
            )
            or (
                prev_q.linked_conflict_id is not None
                and any(
                    c.resolution_status == ConflictResolutionStatus.RESOLVED
                    and (
                        c.conflict_id == prev_q.linked_conflict_id
                        or prev_q.target_item_id in c.involved_requirement_ids
                    )
                    for c in final_conflicts
                )
            )
            or (
                cod_superseded_ids
                and bool(_COD_TERM_RE.search(prev_q.question))
            )
            or (
                proposed_res == ClarificationResolutionStatus.SUPERSEDED
                and (
                    bool(all_supporting_evs)
                    or current_target is None
                    or bool(_COD_EXCL_RE.search(clar_text) and _COD_TERM_RE.search(prev_q.question))
                )
            )
        )

        # Synthetic req-gap-{dim} settlement check
        synthetic_dim: str | None = None
        if prev_q.target_item_id.startswith("req-gap-"):
            synthetic_dim = prev_q.target_item_id.removeprefix("req-gap-").split("-", 1)[0]
            # Handle underscore dimension IDs like req-gap-timeline_constraints
            for dim_key in dimension_assessments_by_id:
                if prev_q.target_item_id == f"req-gap-{dim_key}" or prev_q.target_item_id.startswith(f"req-gap-{dim_key}-"):
                    synthetic_dim = dim_key
                    break

        dim_assessment = dimension_assessments_by_id.get(synthetic_dim) if synthetic_dim else None
        dim_settled = (
            dim_assessment is not None
            and getattr(dim_assessment, "status", None) in {"CONFIRMED", "NOT_APPLICABLE"}
        )

        target_deferred_out_of_scope = (
            current_target is not None
            and current_target.change_status != RequirementChangeStatus.CONFLICTED
            and (
                current_target.is_future_phase
                or _is_scope_exclusion_applicable_to_item(current_target)
            )
        )

        target_now_confirmed = (
            current_target is not None
            and current_target.status == RequirementStatus.CONFIRMED
            and current_target.change_status != RequirementChangeStatus.SUPERSEDED
        )
        is_target_changed_cod_conditional = bool(
            _COD_TERM_RE.search(prev_q.question)
            and any(
                c.relationship == ConflictRelationship.CONDITIONAL_OVERLAP
                and _COD_TERM_RE.search(c.title)
                for c in final_conflicts
            )
        )

        if is_target_superseded:
            status_out = ClarificationResolutionStatus.SUPERSEDED
            superseded_target_ids.add(prev_q.target_item_id)
            if current_target is not None:
                superseded_non_confirmed_req_ids.add(prev_q.target_item_id)
            if not all_supporting_evs:
                for c in final_conflicts:
                    if c.resolution_status == ConflictResolutionStatus.RESOLVED:
                        all_supporting_evs = [
                            ev
                            for ev in c.evidence_items
                            if ev.source_id == EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE
                        ]
                        if all_supporting_evs:
                            break
            explanation = (
                upd_explanation
                or "The prior requirement or decision was explicitly superseded in the latest clarification."
            )
        elif target_deferred_out_of_scope:
            status_out = ClarificationResolutionStatus.ANSWERED
            superseded_target_ids.add(prev_q.target_item_id)
            explanation = (
                upd_explanation
                or "Explicitly deferred to a future phase and moved to scope notes."
            )
        elif is_target_changed_cod_conditional or (
            proposed_res == ClarificationResolutionStatus.PARTIALLY_ANSWERED and bool(all_supporting_evs)
        ):
            status_out = ClarificationResolutionStatus.PARTIALLY_ANSWERED
            if not all_supporting_evs and is_target_changed_cod_conditional:
                for c in final_conflicts:
                    if c.relationship == ConflictRelationship.CONDITIONAL_OVERLAP and _COD_TERM_RE.search(c.title):
                        all_supporting_evs = [
                            ev
                            for ev in c.evidence_items
                            if ev.source_id == EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE
                        ]
                        if all_supporting_evs:
                            break
            explanation = (
                upd_explanation
                or "Partially clarified in the latest response; a narrowed follow-up remains open."
            )
        elif (
            target_now_confirmed
            or (linked_conflict is not None and linked_conflict.resolution_status == ConflictResolutionStatus.RESOLVED)
            or (synthetic_dim is not None and dim_settled and prev_q.target_item_id not in final_req_by_id)
        ):
            status_out = ClarificationResolutionStatus.ANSWERED
            if not all_supporting_evs and synthetic_dim is not None:
                for req in final_requirements:
                    if (
                        req.status == RequirementStatus.CONFIRMED
                        and infer_requirement_dimension(req, category_by_id) == synthetic_dim
                    ):
                        clar_evs = [
                            ev
                            for ev in req.evidence_items
                            if ev.source_id == EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE
                        ]
                        if clar_evs:
                            all_supporting_evs = clar_evs
                            break
            explanation = (
                upd_explanation
                or "Resolved by verified evidence in the latest clarification response."
            )
        elif (
            proposed_res == ClarificationResolutionStatus.ANSWERED
            and bool(all_supporting_evs)
            and (
                current_target is None
                or (
                    current_target.change_status != RequirementChangeStatus.CONFLICTED
                    and any(
                        req.status == RequirementStatus.CONFIRMED
                        and req.change_status != RequirementChangeStatus.SUPERSEDED
                        and req.change_status != RequirementChangeStatus.CONFLICTED
                        and infer_requirement_dimension(req, category_by_id)
                        == infer_requirement_dimension(current_target, category_by_id)
                        and (
                            current_target.subfacet_key is None
                            or req.subfacet_key == current_target.subfacet_key
                        )
                        and any(
                            ev.source_id == EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE
                            for ev in req.evidence_items
                        )
                        for req in final_requirements
                        if infer_requirement_dimension(current_target, category_by_id) is not None
                    )
                )
            )
            and (prev_target is None or prev_target.id not in final_q_by_target or proposed_res == ClarificationResolutionStatus.ANSWERED)
        ):
            status_out = ClarificationResolutionStatus.ANSWERED
            if current_target is not None and current_target.status != RequirementStatus.CONFIRMED:
                superseded_target_ids.add(prev_q.target_item_id)
                superseded_non_confirmed_req_ids.add(prev_q.target_item_id)
            explanation = (
                upd_explanation
                or "Answered by verified evidence in the latest clarification response."
            )
        else:
            status_out = ClarificationResolutionStatus.UNANSWERED
            all_supporting_evs = []
            explanation = "No resolving evidence provided in the latest clarification response."

        resolutions.append(
            QuestionResolutionRecord(
                question_id=prev_q.id,
                previous_question=prev_q.question,
                target_item_id=prev_q.target_item_id,
                resolution_status=status_out,
                evidence_items=all_supporting_evs,
                explanation=explanation,
            )
        )

    # Filter out redundant questions whose target was superseded
    filtered_questions = [
        q
        for q in final_questions
        if q.target_item_id not in superseded_target_ids
    ]
    return resolutions, filtered_questions, superseded_non_confirmed_req_ids


async def clarify_project_state(
    payload: ClarifyRequest,
    settings: Settings,
    extractor: GeminiRequirementExtractor | None = None,
) -> AnalysisResponse:
    """Reconcile original request, latest clarification response, and previous snapshot into updated AnalysisResponse."""
    verbatim_orig = payload.original_request
    verbatim_clar = payload.latest_clarification_response
    _validate_clarify_configured_limits(verbatim_orig, verbatim_clar, settings)

    previous_analysis = payload.previous_analysis
    request_id = uuid4().hex[:12]
    started_at = time.perf_counter()
    logger.info("stage=clarify_start request_id=%s", request_id)

    sources: dict[str, str] = {
        EvidenceSourceId.ORIGINAL_REQUEST.value: verbatim_orig,
        EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value: verbatim_clar,
    }

    rolled_previous_items = [_roll_forward_requirement(item) for item in previous_analysis.requirements]
    rolled_previous_conflicts = [
        _roll_forward_conflict(conflict) for conflict in previous_analysis.conflicts
    ]
    rolled_previous_snapshot = previous_analysis.model_copy(
        update={
            "requirements": rolled_previous_items,
            "conflicts": rolled_previous_conflicts,
        }
    )

    active_extractor = extractor or GeminiRequirementExtractor(settings)
    extracted = await active_extractor.extract_clarification(
        original_request=verbatim_orig,
        latest_clarification_response=verbatim_clar,
        previous_summary=_build_previous_summary(rolled_previous_snapshot),
        request_id=request_id,
    )

    # Build baseline working map excluding stale synthetic req-gap-* entries (completeness recomputes current gaps)
    baseline_items: list[RequirementItem] = []
    baseline_by_id: dict[str, RequirementItem] = {}
    previous_by_id: dict[str, RequirementItem] = {item.id: item for item in rolled_previous_items}
    title_index: dict[str, str] = {}
    category_by_id: dict[str, str] = {}

    for item in rolled_previous_items:
        inferred_dim = infer_requirement_dimension(item)
        if inferred_dim:
            category_by_id[item.id] = inferred_dim
        if item.id.startswith("req-gap-"):
            continue
        baseline_items.append(item)
        baseline_by_id[item.id] = item
        norm = _norm_title_key(item.title)
        if norm and norm not in title_index:
            title_index[norm] = item.id

    working_by_id: dict[str, RequirementItem] = {item.id: item for item in baseline_items}
    working_order: list[str] = [item.id for item in baseline_items]
    used_ids: set[str] = {item.id for item in rolled_previous_items}
    explicit_change_by_id: dict[str, RequirementChangeStatus] = {}
    verification_warnings: list[str] = []

    for idx, cand in enumerate(extracted.requirements, start=1):
        verified_evs, failure_reasons = _verify_candidate_evidence_items(cand, sources)
        matched_id = _find_matching_baseline_id(cand, baseline_by_id, title_index)

        if cand.category and cand.category.strip():
            resolved_cat = cand.category.strip()
        else:
            resolved_cat = None

        if matched_id is not None:
            existing = working_by_id[matched_id]
            target_change = cand.proposed_change_status
            if resolved_cat:
                category_by_id[matched_id] = resolved_cat

            if cand.proposed_status == RequirementStatus.MISSING:
                updated_item = RequirementItem(
                    id=matched_id,
                    title=cand.title,
                    description=cand.description,
                    status=RequirementStatus.MISSING,
                    evidence_quote=None,
                    evidence_status=EvidenceStatus.NOT_APPLICABLE,
                    evidence_items=[],
                    evidence_note="Clarification left requirement unresolved.",
                    change_status=target_change or RequirementChangeStatus.CHANGED,
                    decision_owner=existing.decision_owner,
                    parent_requirement_id=existing.parent_requirement_id,
                    subfacet_key=existing.subfacet_key,
                )
            elif target_change == RequirementChangeStatus.SUPERSEDED and verified_evs:
                updated_item = RequirementItem(
                    id=matched_id,
                    title=cand.title,
                    description=cand.description,
                    status=RequirementStatus.CONFIRMED,
                    evidence_quote=verified_evs[0].quote,
                    evidence_status=EvidenceStatus.VERIFIED,
                    evidence_items=verified_evs,
                    evidence_note="Superseded per latest client clarification.",
                    change_status=RequirementChangeStatus.SUPERSEDED,
                    decision_owner=existing.decision_owner,
                    parent_requirement_id=existing.parent_requirement_id,
                    subfacet_key=existing.subfacet_key,
                )
            elif verified_evs:
                merged_evs = _merge_evidence_items(existing.evidence_items, verified_evs)
                updated_item = RequirementItem(
                    id=matched_id,
                    title=cand.title,
                    description=cand.description,
                    status=cand.proposed_status,
                    evidence_quote=merged_evs[0].quote,
                    evidence_status=EvidenceStatus.VERIFIED,
                    evidence_items=merged_evs,
                    evidence_note=existing.evidence_note if cand.proposed_status == RequirementStatus.UNCLEAR else None,
                    change_status=target_change or RequirementChangeStatus.CHANGED,
                    decision_owner=existing.decision_owner,
                    parent_requirement_id=existing.parent_requirement_id,
                    subfacet_key=existing.subfacet_key,
                )
            elif existing.evidence_items:
                # Re-use carried-forward verified evidence cleanly
                reverted_status = (
                    cand.proposed_status
                    if cand.proposed_status in {RequirementStatus.CONFIRMED, RequirementStatus.UNCLEAR}
                    else existing.status
                )
                did_change = reverted_status != existing.status or cand.description != existing.description
                updated_item = RequirementItem(
                    id=matched_id,
                    title=cand.title,
                    description=cand.description,
                    status=reverted_status,
                    evidence_quote=existing.evidence_items[0].quote,
                    evidence_status=EvidenceStatus.VERIFIED,
                    evidence_items=list(existing.evidence_items),
                    evidence_note=existing.evidence_note if reverted_status == RequirementStatus.UNCLEAR else None,
                    change_status=target_change
                    or (RequirementChangeStatus.CHANGED if did_change else RequirementChangeStatus.UNCHANGED),
                    decision_owner=existing.decision_owner,
                    parent_requirement_id=existing.parent_requirement_id,
                    subfacet_key=existing.subfacet_key,
                )
            else:
                reason = "; ".join(failure_reasons) or "Supporting quotation could not be verified."
                if cand.proposed_status == RequirementStatus.CONFIRMED:
                    verification_warnings.append(
                        f"Downgraded unverified requirement '{cand.title}' to UNCLEAR: {reason}"
                    )
                updated_item = RequirementItem(
                    id=matched_id,
                    title=cand.title,
                    description=cand.description,
                    status=RequirementStatus.UNCLEAR,
                    evidence_quote=None,
                    evidence_status=EvidenceStatus.UNSUPPORTED,
                    evidence_items=[],
                    evidence_note=reason,
                    change_status=target_change or RequirementChangeStatus.CHANGED,
                    decision_owner=existing.decision_owner,
                    parent_requirement_id=existing.parent_requirement_id,
                    subfacet_key=existing.subfacet_key,
                )

            updated_item = _apply_scope_exclusion_if_applicable(updated_item)
            working_by_id[matched_id] = updated_item
            if updated_item.change_status is not None:
                explicit_change_by_id[matched_id] = updated_item.change_status
        else:
            new_id = _next_unique_req_id(cand.id, used_ids, seq_start=idx)
            if resolved_cat:
                category_by_id[new_id] = resolved_cat
            if cand.proposed_status == RequirementStatus.MISSING:
                new_item = RequirementItem(
                    id=new_id,
                    title=cand.title,
                    description=cand.description,
                    status=RequirementStatus.MISSING,
                    evidence_quote=None,
                    evidence_status=EvidenceStatus.NOT_APPLICABLE,
                    evidence_items=[],
                    change_status=RequirementChangeStatus.NEW,
                )
            elif verified_evs:
                new_item = RequirementItem(
                    id=new_id,
                    title=cand.title,
                    description=cand.description,
                    status=cand.proposed_status,
                    evidence_quote=verified_evs[0].quote,
                    evidence_status=EvidenceStatus.VERIFIED,
                    evidence_items=verified_evs,
                    change_status=cand.proposed_change_status or RequirementChangeStatus.NEW,
                )
            else:
                reason = "; ".join(failure_reasons) or "No verified supporting quotation provided."
                if cand.proposed_status == RequirementStatus.CONFIRMED:
                    verification_warnings.append(
                        f"Downgraded unverified clarification requirement '{cand.title}' to UNCLEAR: {reason}"
                    )
                new_item = RequirementItem(
                    id=new_id,
                    title=cand.title,
                    description=cand.description,
                    status=RequirementStatus.UNCLEAR,
                    evidence_quote=None,
                    evidence_status=EvidenceStatus.UNSUPPORTED,
                    evidence_items=[],
                    evidence_note=reason,
                    change_status=cand.proposed_change_status or RequirementChangeStatus.NEW,
                )
            new_item = _apply_scope_exclusion_if_applicable(new_item)
            working_by_id[new_id] = new_item
            working_order.append(new_id)
            if new_item.change_status is not None:
                explicit_change_by_id[new_id] = new_item.change_status

    working_items = [working_by_id[rid] for rid in working_order]

    # Deterministic COD superseding override & conditional COD refinement safety nets
    (
        working_items,
        pre_resolved_conflicts,
        extra_conflict_candidates,
        cod_superseded_ids,
    ) = _reconcile_cod_overrides_and_conditions(
        sources=sources,
        working_items=working_items,
        previous_items=rolled_previous_items,
        previous_conflicts=rolled_previous_conflicts,
        category_by_id=category_by_id,
    )

    for item in working_items:
        if item.change_status is not None:
            explicit_change_by_id[item.id] = item.change_status

    conflict_candidates = [*extracted.conflicts, *extra_conflict_candidates]
    conflict_outcome = analyze_conflicts(
        sources,
        working_items,
        conflict_candidates,
        category_by_id=category_by_id,
        pre_resolved_conflicts=pre_resolved_conflicts,
    )

    # Mark requirements involved in unresolved/review-required contradictions or possible conflicts as CONFLICTED
    # (confirmed conditional refinements remain CHANGED unless downgraded to UNCLEAR)
    conflicted_req_ids: set[str] = set()
    for conflict in conflict_outcome.conflicts:
        if conflict.resolution_status == ConflictResolutionStatus.RESOLVED:
            continue
        if conflict.relationship == ConflictRelationship.CONDITIONAL_OVERLAP:
            continue
        conflicted_req_ids.update(conflict.involved_requirement_ids)

    requirements_after_conflicts: list[RequirementItem] = []
    for req in conflict_outcome.requirements:
        if req.id in conflicted_req_ids and req.change_status != RequirementChangeStatus.SUPERSEDED:
            explicit_change_by_id[req.id] = RequirementChangeStatus.CONFLICTED
            requirements_after_conflicts.append(
                req.model_copy(update={"change_status": RequirementChangeStatus.CONFLICTED})
            )
        else:
            requirements_after_conflicts.append(req)

    completeness = evaluate_completeness(
        original_request=verbatim_orig,
        verified_requirements=requirements_after_conflicts,
        category_by_id=category_by_id,
        additional_source_text=verbatim_clar,
    )
    dimension_assessments_by_id = {
        a.dimension_id: a for a in completeness.dimension_assessments
    }

    # Build follow-up / open questions combining newly extracted questions + carried unanswered prompts
    id_mapping = {item.id: item.id for item in completeness.requirements}
    carried_question_candidates: list[ExtractedClarificationCandidate] = []
    seen_upd_targets = {
        upd.target_item_id.strip()
        for upd in extracted.question_updates
        if getattr(upd, "target_item_id", "").strip()
    }
    for prev_q in previous_analysis.clarification_questions:
        if prev_q.target_item_id in cod_superseded_ids:
            continue
        if prev_q.target_item_id in seen_upd_targets:
            continue
        carried_question_candidates.append(
            ExtractedClarificationCandidate(
                id=prev_q.id,
                question=prev_q.question,
                target_item_id=prev_q.target_item_id,
                rationale=prev_q.rationale,
            )
        )

    combined_q_candidates = [*extracted.clarification_questions, *carried_question_candidates]
    built_questions, question_warnings = build_clarification_questions(
        requirements=completeness.requirements,
        candidates=combined_q_candidates,
        id_mapping=id_mapping,
        suggested_questions=completeness.suggested_questions,
        category_by_id=category_by_id,
        conflicts=conflict_outcome.conflicts,
        conflict_target_by_id=conflict_outcome.conflict_target_by_id,
        conflict_questions=conflict_outcome.suggested_questions,
        original_request=f"{verbatim_orig}\n{verbatim_clar}",
    )
    linked_conflicts = reconcile_conflict_questions(conflict_outcome.conflicts, built_questions)

    question_resolutions, filtered_questions, resolved_superseded_ids = _resolve_prior_questions(
        previous_questions=previous_analysis.clarification_questions,
        previous_items_by_id=previous_by_id,
        final_requirements=completeness.requirements,
        final_questions=built_questions,
        final_conflicts=linked_conflicts,
        dimension_assessments_by_id=dimension_assessments_by_id,
        question_updates=extracted.question_updates,
        sources=sources,
        category_by_id=category_by_id,
        cod_superseded_ids=cod_superseded_ids,
    )
    synced_conflicts = reconcile_conflict_questions(linked_conflicts, filtered_questions)

    # Stamp clean change_status and ensure conflict-involved items keep CLIENT ownership
    stamped_requirements: list[RequirementItem] = []
    for req in completeness.requirements:
        if req.id in explicit_change_by_id:
            desired_change = explicit_change_by_id[req.id]
        elif req.id in resolved_superseded_ids and req.id not in conflicted_req_ids:
            desired_change = RequirementChangeStatus.SUPERSEDED
        elif req.id in previous_by_id:
            prev_req = previous_by_id[req.id]
            desired_change = (
                RequirementChangeStatus.CHANGED
                if prev_req.status != req.status
                else (req.change_status or RequirementChangeStatus.UNCHANGED)
            )
        elif req.id.startswith("req-gap-"):
            desired_change = RequirementChangeStatus.UNCHANGED
        else:
            desired_change = req.change_status or RequirementChangeStatus.NEW
        owner_update = (
            {"decision_owner": DecisionOwner.CLIENT}
            if req.id in conflicted_req_ids and req.status != RequirementStatus.CONFIRMED
            else {}
        )
        stamped_updates: dict[str, object] = {"change_status": desired_change, **owner_update}
        if desired_change in {RequirementChangeStatus.SUPERSEDED, RequirementChangeStatus.CONFLICTED}:
            stamped_updates["is_future_phase"] = False
        elif (
            req.status != RequirementStatus.CONFIRMED
            and (req.is_future_phase or _is_scope_exclusion_applicable_to_item(req))
        ):
            stamped_updates["is_future_phase"] = True
        stamped_requirements.append(
            req.model_copy(update=stamped_updates)
        )

    prioritization = prioritize_decisions(
        verbatim_orig,
        stamped_requirements,
        filtered_questions,
        synced_conflicts,
        context_profile=completeness.context_profile,
        dimension_reasons=completeness.dimension_reasons,
        category_by_id=category_by_id,
    )
    brief = build_project_brief(
        prioritization.requirements,
        category_by_id=category_by_id,
        clarification_questions=prioritization.clarification_questions,
    )

    # Assemble concise ClarificationSummary without conversation archive
    answered_count = sum(
        1 for r in question_resolutions if r.resolution_status == ClarificationResolutionStatus.ANSWERED
    )
    partially_answered_count = sum(
        1
        for r in question_resolutions
        if r.resolution_status == ClarificationResolutionStatus.PARTIALLY_ANSWERED
    )
    unanswered_count = sum(
        1 for r in question_resolutions if r.resolution_status == ClarificationResolutionStatus.UNANSWERED
    )
    superseded_count = sum(
        1 for r in question_resolutions if r.resolution_status == ClarificationResolutionStatus.SUPERSEDED
    )

    new_requirements: list[str] = []
    changed_requirements: list[str] = []
    superseded_requirements: list[str] = []
    requirement_changes: list[RequirementChangeRecord] = []
    for req in prioritization.requirements:
        prev_item = previous_by_id.get(req.id)
        prev_status = prev_item.status if prev_item is not None else None
        ch = req.change_status or RequirementChangeStatus.UNCHANGED
        if ch == RequirementChangeStatus.NEW:
            new_requirements.append(req.title)
            requirement_changes.append(
                RequirementChangeRecord(
                    requirement_id=req.id,
                    title=req.title,
                    change_status=ch,
                    previous_status=prev_status,
                    current_status=req.status,
                    summary=f"Added from latest clarification as {req.status.value}.",
                )
            )
        elif ch == RequirementChangeStatus.CHANGED:
            changed_requirements.append(req.title)
            change_note = (
                "Moved to future-phase scope per latest clarification."
                if req.is_future_phase
                else f"Updated by latest clarification ({req.status.value})."
            )
            requirement_changes.append(
                RequirementChangeRecord(
                    requirement_id=req.id,
                    title=req.title,
                    change_status=ch,
                    previous_status=prev_status,
                    current_status=req.status,
                    summary=change_note,
                )
            )
        elif ch == RequirementChangeStatus.SUPERSEDED:
            superseded_requirements.append(req.title)
            requirement_changes.append(
                RequirementChangeRecord(
                    requirement_id=req.id,
                    title=req.title,
                    change_status=ch,
                    previous_status=prev_status,
                    current_status=req.status,
                    summary="Superseded or removed from scope per latest clarification.",
                )
            )
        elif ch == RequirementChangeStatus.CONFLICTED:
            changed_requirements.append(req.title)
            requirement_changes.append(
                RequirementChangeRecord(
                    requirement_id=req.id,
                    title=req.title,
                    change_status=ch,
                    previous_status=prev_status,
                    current_status=req.status,
                    summary="Flagged with unresolved cross-stage or intra-stage conflict.",
                )
            )

    summary_parts: list[str] = []
    if new_requirements:
        summary_parts.append(f"{len(new_requirements)} new requirement(s)")
    if changed_requirements:
        summary_parts.append(f"{len(changed_requirements)} updated requirement(s)")
    if superseded_requirements:
        summary_parts.append(f"{len(superseded_requirements)} superseded item(s)")
    summary_parts.append(
        f"Questions: {answered_count} answered, {partially_answered_count} partially answered, "
        f"{unanswered_count} unanswered, {superseded_count} superseded"
    )
    concise_summary = "; ".join(summary_parts) + "."

    clarification_summary = ClarificationSummary(
        answered_count=answered_count,
        partially_answered_count=partially_answered_count,
        unanswered_count=unanswered_count,
        superseded_count=superseded_count,
        new_requirements=new_requirements,
        changed_requirements=changed_requirements,
        superseded_requirements=superseded_requirements,
        question_resolutions=question_resolutions,
        requirement_changes=requirement_changes,
        concise_summary=concise_summary,
    )

    elapsed_ms = max(0, round((time.perf_counter() - started_at) * 1000))
    logger.info(
        "stage=clarify_complete request_id=%s elapsed_ms=%d requirements=%d conflicts=%d "
        "questions=%d deliverables=%d",
        request_id,
        elapsed_ms,
        len(prioritization.requirements),
        len(prioritization.conflicts),
        len(prioritization.clarification_questions),
        len(brief.deliverables),
    )

    return AnalysisResponse(
        original_request=verbatim_orig,
        requirements=prioritization.requirements,
        clarification_questions=prioritization.clarification_questions,
        conflicts=prioritization.conflicts,
        prioritized_decisions=prioritization.prioritized_decisions,
        project_brief=brief,
        warnings=[*verification_warnings, *conflict_outcome.warnings, *question_warnings],
        latest_clarification_response=verbatim_clar,
        clarification_summary=clarification_summary,
    )


def reclassify_project_requirement(payload: ReclassifyApiRequest) -> AnalysisResponse:
    """Apply deterministic human reclassification and synchronize brief, deliverables, questions, and priorities."""
    current = payload.current_analysis
    target_item: RequirementItem | None = None
    target_idx = -1
    for idx, item in enumerate(current.requirements):
        if item.id == payload.requirement_id:
            target_item = item
            target_idx = idx
            break

    if target_item is None:
        raise HTTPException(
            status_code=404,
            detail=f"Requirement '{payload.requirement_id}' was not found in current_analysis.",
        )

    clar_text = payload.latest_clarification_response or current.latest_clarification_response
    active_sources: dict[str, str] = {
        EvidenceSourceId.ORIGINAL_REQUEST.value: payload.original_request,
    }
    if clar_text:
        active_sources[EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value] = clar_text

    try:
        updated_item = verify_reclassification(
            payload.original_request,
            target_item,
            payload.target_status,
            sources=active_sources,
        )
    except ValueError as exc:
        raise RequestLimitValidationError(str(exc)) from exc

    updated_requirements = list(current.requirements)
    updated_requirements[target_idx] = updated_item

    category_by_id: dict[str, str] = {}
    for req in updated_requirements:
        dim = infer_requirement_dimension(req)
        if dim:
            category_by_id[req.id] = dim

    updated_by_id = {req.id: req for req in updated_requirements}

    # Synchronize conflicts so MISSING items are removed from involved_requirement_ids
    synchronized_conflicts: list[ConflictItem] = []
    reclass_conflict_ids: set[str] = set()
    for conflict in current.conflicts:
        filtered_involved = [
            rid
            for rid in conflict.involved_requirement_ids
            if (req_obj := updated_by_id.get(rid)) is not None
            and req_obj.status != RequirementStatus.MISSING
        ]
        if conflict.resolution_status != ConflictResolutionStatus.RESOLVED:
            reclass_conflict_ids.update(filtered_involved)
        synchronized_conflicts.append(
            conflict.model_copy(
                update={
                    "involved_requirement_ids": filtered_involved,
                    "linked_question_id": None,
                }
            )
        )

    if updated_item.status != RequirementStatus.CONFIRMED and (
        updated_item.decision_owner is None or updated_item.id in reclass_conflict_ids
    ):
        updated_item = updated_item.model_copy(
            update={
                "decision_owner": classify_decision_owner(
                    updated_item,
                    original_request=(
                        f"{payload.original_request}\n{clar_text}".strip()
                        if clar_text
                        else payload.original_request
                    ),
                    category_by_id=category_by_id,
                    conflict_involved_ids=reclass_conflict_ids,
                )
            }
        )
        updated_requirements[target_idx] = updated_item
        updated_by_id[updated_item.id] = updated_item

    # Preserve existing non-CONFIRMED questions cleanly and ensure newly UNCLEAR/MISSING targets receive questions
    preserved_candidates: list[ExtractedClarificationCandidate] = []
    seen_target_ids: set[str] = set()
    for q in current.clarification_questions:
        req_obj = updated_by_id.get(q.target_item_id)
        if req_obj is None or req_obj.status == RequirementStatus.CONFIRMED:
            continue
        preserved_candidates.append(
            ExtractedClarificationCandidate(
                id=q.id,
                question=q.question,
                target_item_id=q.target_item_id,
                rationale=q.rationale,
            )
        )
        seen_target_ids.add(q.target_item_id)

    suggested_for_reclass: dict[str, tuple[str, str]] = {}
    if updated_item.status != RequirementStatus.CONFIRMED and updated_item.id not in seen_target_ids:
        linked_conflict = next(
            (c for c in synchronized_conflicts if updated_item.id in c.involved_requirement_ids),
            None,
        )
        if linked_conflict is not None:
            suggested_for_reclass[updated_item.id] = (
                f"How should conflicting requirements for '{linked_conflict.title}' be resolved?",
                linked_conflict.explanation,
            )

    conflict_target_by_id: dict[str, str] = {}
    conflict_questions_map: dict[str, tuple[str, str]] = {}
    for conflict in synchronized_conflicts:
        if conflict.resolution_status == ConflictResolutionStatus.RESOLVED:
            continue
        unresolved_rid = next(
            (
                rid
                for rid in conflict.involved_requirement_ids
                if (obj := updated_by_id.get(rid)) is not None and obj.status != RequirementStatus.CONFIRMED
            ),
            None,
        )
        if unresolved_rid is not None:
            conflict_target_by_id[conflict.conflict_id] = unresolved_rid
            existing_q = next(
                (q for q in current.clarification_questions if q.linked_conflict_id == conflict.conflict_id),
                None,
            )
            prompt = (
                existing_q.question
                if existing_q is not None
                else f"How should conflicting requirements for '{conflict.title}' be resolved?"
            )
            conflict_questions_map[unresolved_rid] = (prompt, conflict.explanation)

    reclass_source_text = (
        f"{payload.original_request}\n{payload.latest_clarification_response}".strip()
        if payload.latest_clarification_response
        else payload.original_request
    )
    built_questions, _ = build_clarification_questions(
        requirements=updated_requirements,
        candidates=preserved_candidates,
        id_mapping={req.id: req.id for req in updated_requirements},
        suggested_questions=suggested_for_reclass,
        category_by_id=category_by_id,
        conflicts=synchronized_conflicts,
        conflict_target_by_id=conflict_target_by_id,
        conflict_questions=conflict_questions_map,
        original_request=reclass_source_text,
    )
    linked_conflicts = reconcile_conflict_questions(synchronized_conflicts, built_questions)
    prioritization = prioritize_decisions(
        payload.original_request,
        updated_requirements,
        built_questions,
        linked_conflicts,
        category_by_id=category_by_id,
    )
    brief = build_project_brief(
        prioritization.requirements,
        category_by_id=category_by_id,
        clarification_questions=prioritization.clarification_questions,
    )

    return AnalysisResponse(
        original_request=payload.original_request,
        requirements=prioritization.requirements,
        clarification_questions=prioritization.clarification_questions,
        conflicts=prioritization.conflicts,
        prioritized_decisions=prioritization.prioritized_decisions,
        project_brief=brief,
        warnings=list(current.warnings),
        latest_clarification_response=current.latest_clarification_response,
        clarification_summary=current.clarification_summary,
    )
