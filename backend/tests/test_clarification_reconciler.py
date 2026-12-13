"""Unit tests for deterministic M3 clarification reconciliation and human reclassification."""

import asyncio
import json
from types import SimpleNamespace

from app.core.config import Settings
from app.schemas import (
    AnalysisRequest,
    AnalysisResponse,
    ClarificationResolutionStatus,
    ConflictRelationship,
    ConflictResolutionStatus,
    EvidenceSourceId,
    EvidenceStatus,
    RequirementChangeStatus,
    RequirementStatus,
)
from app.services.analyzer import analyze_client_request
from app.services.clarification_reconciler import clarify_project_state
from app.schemas.brief import ClarifyRequest
from app.services.gemini_client import GeminiRequirementExtractor


def _make_multi_extractor(responses: list[dict]) -> tuple[GeminiRequirementExtractor, list[int]]:
    """Return a deterministic mock GeminiRequirementExtractor tracking call_count."""
    call_counts = [0]
    queue = list(responses)

    class _AsyncModels:
        async def generate_content(self, **_):
            call_counts[0] += 1
            payload = queue.pop(0) if queue else {"requirements": [], "clarification_questions": []}
            return SimpleNamespace(text=json.dumps(payload))

    client = SimpleNamespace(aio=SimpleNamespace(models=_AsyncModels()))
    settings = Settings(
        _env_file=None,
        gemini_api_key="dummy-key",
        gemini_model="gemini-3.5-flash",
    )
    extractor = GeminiRequirementExtractor(settings, client_factory=lambda _: client)
    return extractor, call_counts


def _initial_ecommerce_snapshot() -> tuple[str, AnalysisResponse, Settings]:
    orig = (
        "Build an e-commerce website. It should support online payments and cash on delivery. "
        "Delivery should be completed within five days."
    )
    init_payload = {
        "requirements": [
            {
                "id": "req-online",
                "title": "Online Payments",
                "description": "Support online payment checkout.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "online payments",
                "category": "payments",
            },
            {
                "id": "req-cod",
                "title": "Cash on Delivery",
                "description": "Support cash on delivery option.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "cash on delivery",
                "category": "payments",
            },
            {
                "id": "req-deliv",
                "title": "Five-Day Order Delivery",
                "description": "Complete order delivery within five days.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "Delivery should be completed within five days",
                "category": "delivery_fulfillment",
            },
        ],
        "clarification_questions": [
            {
                "id": "q-cod-init",
                "question": "Are there any order limits or provider rules for cash on delivery?",
                "target_item_id": "req-cod",
            }
        ],
    }
    extractor, calls = _make_multi_extractor([init_payload])
    settings = Settings(_env_file=None, gemini_api_key="dummy-key", gemini_model="gemini-3.5-flash")
    baseline = asyncio.run(
        analyze_client_request(
            AnalysisRequest(client_request=orig),
            settings,
            extractor=extractor,
        )
    )
    assert calls[0] == 1
    return orig, baseline, settings


def test_clarify_reconciles_cod_removal_to_online_only_with_cross_stage_evidence() -> None:
    """ANTIGRAVITY.md Example 1: 'online only' removes COD from deliverables and resolves cross-stage conflict."""
    orig, baseline, settings = _initial_ecommerce_snapshot()
    clarification = "We have decided not to offer cash on delivery. Customers must pay online only."

    clar_payload = {
        "requirements": [
            {
                "id": "req-cod",
                "replaces_requirement_id": "req-cod",
                "title": "Cash on Delivery Discontinued",
                "description": "Cash on delivery removed in favor of online payments only.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "We have decided not to offer cash on delivery.",
                "evidence_passages": [
                    {
                        "source_id": "latest_clarification_response",
                        "quote": "We have decided not to offer cash on delivery.",
                    }
                ],
                "proposed_change_status": "SUPERSEDED",
                "category": "payments",
            },
            {
                "id": "req-online",
                "title": "Online Payments",
                "description": "Customers must pay online only.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "Customers must pay online only.",
                "evidence_passages": [
                    {"source_id": "original_request", "quote": "online payments"},
                    {
                        "source_id": "latest_clarification_response",
                        "quote": "Customers must pay online only.",
                    },
                ],
                "proposed_change_status": "CHANGED",
                "category": "payments",
            },
        ],
        "question_updates": [
            {
                "previous_question_id": "q-gap-budget",
                "target_item_id": "req-gap-budget",
                "proposed_resolution": "UNANSWERED",
                "explanation": "Budget not mentioned.",
            }
        ],
        "clarification_questions": [],
        "conflicts": [],
    }
    clar_extractor, calls = _make_multi_extractor([clar_payload])
    result = asyncio.run(
        clarify_project_state(
            ClarifyRequest(
                original_request=orig,
                latest_clarification_response=clarification,
                previous_analysis=baseline,
            ),
            settings,
            extractor=clar_extractor,
        )
    )

    assert calls[0] == 1
    assert result.original_request == orig
    assert result.latest_clarification_response == clarification

    # Deliverables keep Online Payments and never include COD; 5-day timeline remains confirmed scope
    deliverable_titles = [d.title for d in result.project_brief.deliverables]
    assert any("Online Payments" in t for t in deliverable_titles)
    assert any("Five-Day" in s or "Delivery" in s for s in result.project_brief.confirmed_scope)
    assert not any("Cash on Delivery" in t for t in deliverable_titles)
    assert not any("Cash on Delivery" in s for s in result.project_brief.confirmed_scope)

    by_id = {r.id: r for r in result.requirements}
    assert by_id["req-online"].status == RequirementStatus.CONFIRMED
    assert by_id["req-deliv"].status == RequirementStatus.CONFIRMED
    assert by_id["req-deliv"].change_status == RequirementChangeStatus.UNCHANGED
    assert by_id["req-cod"].change_status == RequirementChangeStatus.SUPERSEDED

    # Resolved cross-stage conflict cites both original_request & latest_clarification_response
    cod_conflicts = [c for c in result.conflicts if c.resolution_status == ConflictResolutionStatus.RESOLVED]
    assert len(cod_conflicts) == 1
    sources_in_conflict = {ev.source_id for ev in cod_conflicts[0].evidence_items}
    assert {
        EvidenceSourceId.ORIGINAL_REQUEST,
        EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE,
    }.issubset(sources_in_conflict)
    assert not any(
        c.resolution_status == ConflictResolutionStatus.UNRESOLVED and "Cash on Delivery" in c.title
        for c in result.conflicts
    )

    summary = result.clarification_summary
    assert summary is not None
    assert "Cash on Delivery" in " ".join(summary.superseded_requirements)
    assert any(
        r.resolution_status == ClarificationResolutionStatus.UNANSWERED
        for r in summary.question_resolutions
    )
    assert "change_history" not in result.model_dump()


def test_clarify_reconciles_conditional_cod_below_2000_without_breaking_budget() -> None:
    """ANTIGRAVITY.md Example 2: COD < ₹2,000 updates COD conditionally, avoids CONTRADICTION, keeps missing budget."""
    orig, baseline, settings = _initial_ecommerce_snapshot()
    clarification = "Cash on delivery should remain available only for orders below ₹2,000."

    clar_payload = {
        "requirements": [
            {
                "id": "req-cod",
                "title": "Cash on Delivery",
                "description": "Cash on delivery only for orders below ₹2,000.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": clarification,
                "evidence_passages": [
                    {"source_id": "original_request", "quote": "cash on delivery"},
                    {"source_id": "latest_clarification_response", "quote": clarification},
                ],
                "proposed_change_status": "CHANGED",
                "category": "payments",
            }
        ],
        "question_updates": [],
        "clarification_questions": [],
        "conflicts": [],
    }
    clar_extractor, calls = _make_multi_extractor([clar_payload])
    result = asyncio.run(
        clarify_project_state(
            ClarifyRequest(
                original_request=orig,
                latest_clarification_response=clarification,
                previous_analysis=baseline,
            ),
            settings,
            extractor=clar_extractor,
        )
    )

    assert calls[0] == 1
    by_id = {r.id: r for r in result.requirements}
    assert by_id["req-online"].status == RequirementStatus.CONFIRMED
    assert by_id["req-cod"].status == RequirementStatus.CONFIRMED
    assert by_id["req-cod"].change_status == RequirementChangeStatus.CHANGED
    cod_sources = {ev.source_id for ev in by_id["req-cod"].evidence_items}
    assert {
        EvidenceSourceId.ORIGINAL_REQUEST,
        EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE,
    }.issubset(cod_sources)

    # Both Online Payments and Conditional COD remain in deliverables
    deliverable_ids = {d.source_requirement_id for d in result.project_brief.deliverables}
    assert "req-online" in deliverable_ids
    assert "req-cod" in deliverable_ids

    # Conditional overlap only, NEVER hard CONTRADICTION
    assert any(c.relationship == ConflictRelationship.CONDITIONAL_OVERLAP for c in result.conflicts)
    assert not any(c.relationship == ConflictRelationship.CONTRADICTION for c in result.conflicts)

    # ₹2,000 order threshold MUST NOT mark total project budget as covered
    assert "req-gap-budget" in by_id
    assert by_id["req-gap-budget"].status == RequirementStatus.MISSING


def test_clarify_sequential_two_stage_cycle_transitions_evidence_to_previous_accepted_stage() -> None:
    """Sequential refinement (S1 -> C1 -> S2 -> C2 -> S3) transitions Stage-2 evidence safely with no chat history."""
    orig = "Build an internal admin portal with staff login."
    s1_payload = {
        "requirements": [
            {
                "id": "req-portal",
                "title": "Internal Admin Portal",
                "description": "Web portal with staff login.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "internal admin portal with staff login",
                "category": "functional_scope",
            }
        ],
        "clarification_questions": [],
    }
    extractor1, _ = _make_multi_extractor([s1_payload])
    settings = Settings(_env_file=None, gemini_api_key="dummy-key", gemini_model="gemini-3.5-flash")
    s1 = asyncio.run(analyze_client_request(AnalysisRequest(client_request=orig), settings, extractor=extractor1))

    # Turn 1 (C1): Specify AWS hosting and accept Cash on delivery -> Stage 2
    c1 = "Deploy on AWS Mumbai and support Cash on delivery."
    c1_payload = {
        "requirements": [
            {
                "id": "req-aws",
                "title": "AWS Mumbai Cloud Hosting",
                "description": "Deploy on AWS Mumbai.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "Deploy on AWS Mumbai",
                "proposed_change_status": "NEW",
                "category": "infrastructure_hosting",
            },
            {
                "id": "req-cod-s2",
                "title": "Cash on Delivery",
                "description": "Support cash on delivery.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "support Cash on delivery",
                "proposed_change_status": "NEW",
                "category": "payments",
            },
        ],
        "question_updates": [],
        "clarification_questions": [],
        "conflicts": [],
    }
    ext_c1, _ = _make_multi_extractor([c1_payload])
    s2 = asyncio.run(
        clarify_project_state(
            ClarifyRequest(original_request=orig, latest_clarification_response=c1, previous_analysis=s1),
            settings,
            extractor=ext_c1,
        )
    )
    aws_s2 = next(r for r in s2.requirements if r.id == "req-aws")
    assert aws_s2.evidence_items[0].source_id == EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE
    aws_s2_offsets = (aws_s2.evidence_items[0].start_offset, aws_s2.evidence_items[0].end_offset)

    # Turn 2 (C2): Clarify new PDF export AND contradict AWS via on-premise-only servers + drop COD
    c2 = "Add invoice PDF export. Hosts must use strictly on-premise servers only and no COD."
    c2_payload = {
        "requirements": [
            {
                "id": "req-pdf",
                "title": "Invoice PDF Export",
                "description": "Generate PDF invoices.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "Add invoice PDF export.",
                "proposed_change_status": "NEW",
                "category": "functional_scope",
            },
            {
                "id": "req-onprem",
                "title": "On-Premise Hosting",
                "description": "Deploy strictly on internal on-premise servers.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "strictly on-premise servers only",
                "proposed_change_status": "NEW",
                "category": "infrastructure_hosting",
            },
        ],
        "question_updates": [],
        "clarification_questions": [],
        "conflicts": [],
    }
    ext_c2, _ = _make_multi_extractor([c2_payload])
    s3 = asyncio.run(
        clarify_project_state(
            ClarifyRequest(original_request=orig, latest_clarification_response=c2, previous_analysis=s2),
            settings,
            extractor=ext_c2,
        )
    )

    by_id_s3 = {r.id: r for r in s3.requirements}
    # Carried-forward AWS quote keeps its exact Turn-1 offsets under PREVIOUS_ACCEPTED_STAGE
    aws_ev = by_id_s3["req-aws"].evidence_items[0]
    assert aws_ev.source_id == EvidenceSourceId.PREVIOUS_ACCEPTED_STAGE
    assert (aws_ev.start_offset, aws_ev.end_offset) == aws_s2_offsets
    assert by_id_s3["req-aws"].status == RequirementStatus.UNCLEAR
    assert by_id_s3["req-aws"].change_status == RequirementChangeStatus.CONFLICTED

    # Hosting contradiction spans PREVIOUS_ACCEPTED_STAGE and LATEST_CLARIFICATION_RESPONSE
    assert any(
        c.relationship == ConflictRelationship.CONTRADICTION
        and any(ev.source_id == EvidenceSourceId.PREVIOUS_ACCEPTED_STAGE for ev in c.evidence_items)
        and any(ev.source_id == EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE for ev in c.evidence_items)
        for c in s3.conflicts
    )
    # New requirement verified strictly against C2, and COD stays SUPERSEDED out of deliverables
    assert by_id_s3["req-pdf"].status == RequirementStatus.CONFIRMED
    assert by_id_s3["req-pdf"].change_status == RequirementChangeStatus.NEW
    assert by_id_s3["req-pdf"].evidence_items[0].source_id == EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE
    assert by_id_s3["req-cod-s2"].change_status == RequirementChangeStatus.SUPERSEDED
    assert "req-cod-s2" not in {d.source_requirement_id for d in s3.project_brief.deliverables}


def test_clarify_tracks_all_question_resolutions_and_downgrades_fabricated_claims() -> None:
    """Clarification reconciler tracks ANSWERED/PARTIALLY_ANSWERED/UNANSWERED/SUPERSEDED and blocks hallucinations."""
    orig = "Build an online shop with vague fast UI and undecided hosting."
    s1_payload = {
        "requirements": [
            {
                "id": "req-shop",
                "title": "Online Shop",
                "description": "E-commerce storefront.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "online shop",
                "category": "functional_scope",
            },
            {
                "id": "req-fast",
                "title": "Performance Expectations",
                "description": "Clarify 'fast UI' expectation.",
                "proposed_status": "UNCLEAR",
                "evidence_quote": "fast UI",
                "category": "design_ux",
            },
            {
                "id": "req-host",
                "title": "Hosting Environment",
                "description": "Hosting provider undecided.",
                "proposed_status": "MISSING",
                "evidence_quote": None,
                "category": "infrastructure_hosting",
            },
            {
                "id": "req-blog",
                "title": "Company Blog",
                "description": "Optional blog feature.",
                "proposed_status": "MISSING",
                "evidence_quote": None,
                "category": "functional_scope",
            },
        ],
        "clarification_questions": [
            {
                "id": "q-host",
                "question": "Which hosting platform should we use?",
                "target_item_id": "req-host",
            },
            {
                "id": "q-fast",
                "question": "What target load time and design references do you want for 'fast UI'?",
                "target_item_id": "req-fast",
            },
            {
                "id": "q-blog",
                "question": "Should we include a company blog?",
                "target_item_id": "req-blog",
            },
        ],
    }
    settings = Settings(_env_file=None, gemini_api_key="dummy-key", gemini_model="gemini-3.5-flash")
    ext1, _ = _make_multi_extractor([s1_payload])
    s1 = asyncio.run(analyze_client_request(AnalysisRequest(client_request=orig), settings, extractor=ext1))

    clar = (
        "Host the app on AWS. Pages must load under 2 seconds, though brand colors remain undecided. "
        "We also decided the company blog is not needed in Phase 1. Email receipts via SendGrid."
    )
    clar_payload = {
        "requirements": [
            {
                "id": "req-host",
                "title": "AWS Cloud Hosting",
                "description": "Deploy storefront on AWS.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "Host the app on AWS.",
                "proposed_change_status": "CHANGED",
                "category": "infrastructure_hosting",
            },
            {
                "id": "req-fast",
                "title": "Performance Target (Under 2s)",
                "description": "Load under 2s while brand colors are still undecided.",
                "proposed_status": "UNCLEAR",
                "source_id": "latest_clarification_response",
                "evidence_quote": "Pages must load under 2 seconds, though brand colors remain undecided.",
                "proposed_change_status": "CHANGED",
                "category": "design_ux",
            },
            {
                "id": "req-blog",
                "title": "Company Blog Removed",
                "description": "Company blog excluded from Phase 1.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "the company blog is not needed in Phase 1.",
                "proposed_change_status": "SUPERSEDED",
                "category": "functional_scope",
            },
            {
                "id": "req-email",
                "title": "SendGrid Email Receipts",
                "description": "Send customer email receipts using SendGrid.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "Email receipts via SendGrid.",
                "proposed_change_status": "NEW",
                "category": "integrations",
            },
            {
                "id": "req-hallucinated",
                "title": "Blockchain Loyalty Tokens",
                "description": "Fabricated AI requirement.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "Enable Solana NFT tokens",
                "proposed_change_status": "NEW",
                "category": "functional_scope",
            },
        ],
        "question_updates": [
            {
                "previous_question_id": "q-host",
                "target_item_id": "req-host",
                "proposed_resolution": "ANSWERED",
                "evidence_quote": "Host the app on AWS.",
                "explanation": "Client selected AWS.",
            },
            {
                "previous_question_id": "q-fast",
                "target_item_id": "req-fast",
                "proposed_resolution": "PARTIALLY_ANSWERED",
                "evidence_quote": "Pages must load under 2 seconds",
                "explanation": "Speed target answered; brand colors remain open.",
            },
            {
                "previous_question_id": "q-blog",
                "target_item_id": "req-blog",
                "proposed_resolution": "SUPERSEDED",
                "evidence_quote": "company blog is not needed in Phase 1",
                "explanation": "Blog excluded.",
            },
        ],
        "clarification_questions": [
            {
                "id": "q-colors",
                "question": "What brand color palette should we apply for the storefront?",
                "target_item_id": "req-fast",
            }
        ],
        "conflicts": [],
    }
    ext2, _ = _make_multi_extractor([clar_payload])
    result = asyncio.run(
        clarify_project_state(
            ClarifyRequest(original_request=orig, latest_clarification_response=clar, previous_analysis=s1),
            settings,
            extractor=ext2,
        )
    )

    summary = result.clarification_summary
    assert summary is not None
    res_by_q = {r.question_id: r for r in summary.question_resolutions}
    assert res_by_q["q-host"].resolution_status == ClarificationResolutionStatus.ANSWERED
    assert res_by_q["q-fast"].resolution_status == ClarificationResolutionStatus.PARTIALLY_ANSWERED
    assert res_by_q["q-blog"].resolution_status == ClarificationResolutionStatus.SUPERSEDED
    assert any(
        r.resolution_status == ClarificationResolutionStatus.UNANSWERED
        for r in summary.question_resolutions
    )
    assert summary.answered_count >= 1
    assert summary.partially_answered_count >= 1
    assert summary.unanswered_count >= 1
    assert summary.superseded_count >= 1

    # Verified NEW requirement enters deliverables; hallucinated one is downgraded & blocked
    by_id = {r.id: r for r in result.requirements}
    assert by_id["req-email"].status == RequirementStatus.CONFIRMED
    assert by_id["req-email"].change_status == RequirementChangeStatus.NEW
    assert "req-email" in {d.source_requirement_id for d in result.project_brief.deliverables}
    assert by_id["req-hallucinated"].status == RequirementStatus.UNCLEAR
    assert by_id["req-hallucinated"].evidence_status == EvidenceStatus.UNSUPPORTED
    assert "req-hallucinated" not in {d.source_requirement_id for d in result.project_brief.deliverables}
    assert by_id["req-blog"].change_status == RequirementChangeStatus.SUPERSEDED
    assert "req-blog" not in {d.source_requirement_id for d in result.project_brief.deliverables}


def test_clarify_detects_cross_stage_contradiction_and_downgrades_confirmed_scope() -> None:
    """Direct contradiction between baseline original_request and clarification downgrades CONFIRMED scope to UNCLEAR/CONFLICTED."""
    orig = "Build an e-commerce mobile platform. The platform must support Android devices."
    s1_payload = {
        "requirements": [
            {
                "id": "req-android",
                "title": "Android Device Support",
                "description": "Support Android devices.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "support Android devices",
                "category": "functional_scope",
            }
        ],
        "clarification_questions": [],
    }
    settings = Settings(_env_file=None, gemini_api_key="dummy-key", gemini_model="gemini-3.5-flash")
    ext1, _ = _make_multi_extractor([s1_payload])
    s1 = asyncio.run(analyze_client_request(AnalysisRequest(client_request=orig), settings, extractor=ext1))
    assert "req-android" in {d.source_requirement_id for d in s1.project_brief.deliverables}

    clar = "Do not support Android devices at launch."
    clar_payload = {
        "requirements": [
            {
                "id": "req-no-android",
                "title": "No Android Devices",
                "description": "Exclude Android devices at launch.",
                "proposed_status": "CONFIRMED",
                "source_id": "latest_clarification_response",
                "evidence_quote": "Do not support Android devices at launch.",
                "proposed_change_status": "NEW",
                "category": "functional_scope",
            }
        ],
        "question_updates": [],
        "clarification_questions": [],
        "conflicts": [
            {
                "id": "conf-android",
                "title": "Conflicting Android Support",
                "involved_requirement_ids": ["req-android"],
                "proposed_relationship": "CONTRADICTION",
                "explanation": "Baseline requires Android devices while clarification forbids Android devices.",
                "evidence_passages": [
                    {"source_id": "original_request", "quote": "support Android devices"},
                    {"source_id": "latest_clarification_response", "quote": "Do not support Android devices"},
                ],
                "clarification_question": "Should Android device support be included or excluded?",
            }
        ],
    }
    ext2, calls = _make_multi_extractor([clar_payload])
    s2 = asyncio.run(
        clarify_project_state(
            ClarifyRequest(original_request=orig, latest_clarification_response=clar, previous_analysis=s1),
            settings,
            extractor=ext2,
        )
    )
    assert calls[0] == 1
    by_id = {r.id: r for r in s2.requirements}
    assert by_id["req-android"].status == RequirementStatus.UNCLEAR
    assert by_id["req-android"].change_status == RequirementChangeStatus.CONFLICTED
    assert "req-android" not in {d.source_requirement_id for d in s2.project_brief.deliverables}
    assert any(
        c.relationship == ConflictRelationship.CONTRADICTION
        and c.resolution_status == ConflictResolutionStatus.UNRESOLVED
        for c in s2.conflicts
    )
