"""Deterministic Round 2 assembly for brief, deliverables, and clarification questions."""

from collections.abc import Mapping, Sequence

from app.schemas.brief import (
    AnalysisRequest,
    AnalysisResponse,
    ClarificationQuestion,
    DeliverableItem,
    ExtractedAnalysisPayload,
    ExtractedClarificationCandidate,
    ProjectBrief,
    RequirementItem,
    RequirementStatus,
)
from app.services.evidence_verifier import verify_requirements


def build_clarification_questions(
    requirements: Sequence[RequirementItem],
    candidates: Sequence[ExtractedClarificationCandidate] = (),
    id_mapping: Mapping[str, str] | None = None,
) -> tuple[list[ClarificationQuestion], list[str]]:
    """Link clarification questions strictly to UNCLEAR and MISSING requirements."""
    items_by_id = {item.id: item for item in requirements}
    warnings: list[str] = []
    questions: list[ClarificationQuestion] = []
    covered_item_ids: set[str] = set()
    used_question_ids: set[str] = set()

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

        question_id = _next_question_id(candidate.id, idx)
        rationale = candidate.rationale.strip() if candidate.rationale and candidate.rationale.strip() else None

        questions.append(
            ClarificationQuestion(
                id=question_id,
                question=candidate.question,
                target_item_id=target_item.id,
                target_status=target_item.status,
                rationale=rationale,
            )
        )
        covered_item_ids.add(target_item.id)

    next_index = len(questions) + 1
    for item in requirements:
        if item.status == RequirementStatus.CONFIRMED or item.id in covered_item_ids:
            continue

        question_id = _next_question_id("", next_index)
        next_index += 1

        if item.status == RequirementStatus.UNCLEAR:
            prompt = f"Could you clarify the specific scope and expectations for '{item.title}'?"
        else:
            prompt = f"What decision would you like to confirm regarding '{item.title}'?"

        questions.append(
            ClarificationQuestion(
                id=question_id,
                question=prompt,
                target_item_id=item.id,
                target_status=item.status,
                rationale=item.description,
            )
        )
        covered_item_ids.add(item.id)

    return questions, warnings


def build_deliverables(requirements: Sequence[RequirementItem]) -> list[DeliverableItem]:
    """Generate actionable deliverables strictly from verified CONFIRMED requirements."""
    deliverables: list[DeliverableItem] = []
    for idx, item in enumerate(
        (req for req in requirements if req.status == RequirementStatus.CONFIRMED),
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


def build_project_brief(requirements: Sequence[RequirementItem]) -> ProjectBrief:
    """Assemble a confirmed-only ProjectBrief with `[To be confirmed]` unresolved markers."""
    confirmed_items = [item for item in requirements if item.status == RequirementStatus.CONFIRMED]
    unresolved_items = [item for item in requirements if item.status != RequirementStatus.CONFIRMED]

    confirmed_scope = [f"{item.title}: {item.description}" for item in confirmed_items]
    unresolved_decisions = [
        f"{item.title} — [To be confirmed]: {item.description}" for item in unresolved_items
    ]
    deliverables = build_deliverables(requirements)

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
    """Verify candidate extractions and assemble a validated Round 2 AnalysisResponse."""
    validated_request = AnalysisRequest(client_request=original_request)
    verbatim_request = validated_request.client_request

    verification = verify_requirements(verbatim_request, payload.requirements)
    questions, question_warnings = build_clarification_questions(
        requirements=verification.requirements,
        candidates=payload.clarification_questions,
        id_mapping=verification.id_mapping,
    )
    brief = build_project_brief(verification.requirements)

    return AnalysisResponse(
        original_request=verbatim_request,
        requirements=verification.requirements,
        clarification_questions=questions,
        project_brief=brief,
        warnings=[*verification.warnings, *question_warnings],
    )
