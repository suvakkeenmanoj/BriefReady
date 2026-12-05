"""Unit tests for deterministic evidence verification and reclassification safeguards."""

import pytest

from app.schemas import (
    EvidenceStatus,
    ExtractedRequirementCandidate,
    RequirementItem,
    RequirementStatus,
)
from app.services import verify_quote, verify_reclassification, verify_requirements


def test_verify_quote_matches_exact_and_case_insensitive_returning_original_slice() -> None:
    """Case-insensitive match returns the exact substring from the original request."""
    original = "  We need an Online Appointment Portal for patients.\n"

    result = verify_quote(original, "online appointment portal")

    assert result.is_verified is True
    assert result.matched_quote == "Online Appointment Portal"
    assert original == "  We need an Online Appointment Portal for patients.\n"


def test_verify_quote_normalizes_whitespace_and_unicode_punctuation() -> None:
    """Newlines, tabs, NBSP, curly quotes, dashes, ligatures, and accents normalize safely."""
    original = (
        "Build\u00a0a\u200b ‘fast’\n\tclinic—portal for e\u0301clair ﬁling."
    )

    quote_result = verify_quote(original, "build a 'fast' clinic-portal for éclair filing")

    assert quote_result.is_verified is True
    assert quote_result.matched_quote == "Build\u00a0a\u200b ‘fast’\n\tclinic—portal for e\u0301clair ﬁling"


@pytest.mark.parametrize(
    "fabricated_quote",
    [
        None,
        "",
        "   \n\t ",
        ".",
        "a",
        "ini",  # partial word inside 'clinic'
        "Integrate Stripe payments",
        "HIPAA compliant AWS hosting",
    ],
)
def test_verify_quote_rejects_missing_trivial_partial_word_and_fabricated_quotes(
    fabricated_quote: str | None,
) -> None:
    """Empty, punctuation-only, mid-word slice, and absent quotations are rejected."""
    original = "Need a clinic website with online booking."

    result = verify_quote(original, fabricated_quote)

    assert result.is_verified is False
    assert result.matched_quote is None
    assert result.reason


def test_verify_quote_finds_later_whole_word_match_after_partial_word_hit() -> None:
    """Search continues past mid-word occurrences to match a real word boundary."""
    original = "Need clinic setup in Mumbai."

    result = verify_quote(original, "in Mumbai")

    assert result.is_verified is True
    assert result.matched_quote == "in Mumbai"


def test_verify_requirements_downgrades_unsupported_confirmed_and_strips_fabricated_quotes() -> None:
    """Unsupported CONFIRMED becomes UNCLEAR(UNSUPPORTED); MISSING strips fabricated quotes."""
    original = "We need a booking page for our dental clinic. Make it look modern."
    candidates = [
        ExtractedRequirementCandidate(
            id="req-1",
            title="Online booking page",
            description="Patients can book dental appointments online.",
            proposed_status=RequirementStatus.CONFIRMED,
            evidence_quote="booking page for our dental clinic",
        ),
        ExtractedRequirementCandidate(
            id="req-2",
            title="Stripe checkout",
            description="Accept credit card deposits via Stripe.",
            proposed_status=RequirementStatus.CONFIRMED,
            evidence_quote="Accept Stripe payments",
        ),
        ExtractedRequirementCandidate(
            id="req-3",
            title="Visual style",
            description="Modern visual aesthetic needs definition.",
            proposed_status=RequirementStatus.UNCLEAR,
            evidence_quote="Use pastel blue minimal theme",
        ),
        ExtractedRequirementCandidate(
            id="req-4",
            title="Launch deadline",
            description="Target launch date is not specified.",
            proposed_status=RequirementStatus.MISSING,
            evidence_quote="Launch next month",
        ),
    ]

    outcome = verify_requirements(original, candidates)

    assert len(outcome.requirements) == 4

    confirmed, downgraded, unclear_unsupported, missing = outcome.requirements
    assert confirmed.status == RequirementStatus.CONFIRMED
    assert confirmed.evidence_status == EvidenceStatus.VERIFIED
    assert confirmed.evidence_quote == "booking page for our dental clinic"

    assert downgraded.status == RequirementStatus.UNCLEAR
    assert downgraded.evidence_status == EvidenceStatus.UNSUPPORTED
    assert downgraded.evidence_quote is None
    assert downgraded.evidence_note is not None
    assert "Downgraded from CONFIRMED" in downgraded.evidence_note

    assert unclear_unsupported.status == RequirementStatus.UNCLEAR
    assert unclear_unsupported.evidence_status == EvidenceStatus.UNSUPPORTED
    assert unclear_unsupported.evidence_quote is None

    assert missing.status == RequirementStatus.MISSING
    assert missing.evidence_status == EvidenceStatus.NOT_APPLICABLE
    assert missing.evidence_quote is None
    assert len(outcome.warnings) == 3


def test_verify_requirements_handles_blank_and_duplicate_candidate_ids() -> None:
    """Duplicate or blank candidate IDs are resolved deterministically without collisions."""
    original = "Build a web dashboard with CSV export."
    candidates = [
        ExtractedRequirementCandidate(
            id="",
            title="Web dashboard",
            description="Provide a web dashboard.",
            proposed_status=RequirementStatus.CONFIRMED,
            evidence_quote="web dashboard",
        ),
        ExtractedRequirementCandidate(
            id="dup",
            title="CSV export",
            description="Export data to CSV.",
            proposed_status=RequirementStatus.CONFIRMED,
            evidence_quote="CSV export",
        ),
        ExtractedRequirementCandidate(
            id="dup",
            title="Authentication",
            description="Login requirements not stated.",
            proposed_status=RequirementStatus.MISSING,
        ),
    ]

    outcome = verify_requirements(original, candidates)

    ids = [item.id for item in outcome.requirements]
    assert len(set(ids)) == 3


def test_verify_reclassification_blocks_unsupported_missing_and_tampered_evidence() -> None:
    """Reclassification to CONFIRMED fails if evidence is unsupported, missing, or tampered."""
    original = "Build a booking portal for our clinic."

    unsupported = RequirementItem(
        id="req-u1",
        title="Payment provider",
        description="Unclear payment provider.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote=None,
        evidence_status=EvidenceStatus.UNSUPPORTED,
    )
    missing = RequirementItem(
        id="req-m1",
        title="Budget",
        description="Budget not mentioned.",
        status=RequirementStatus.MISSING,
        evidence_quote=None,
        evidence_status=EvidenceStatus.NOT_APPLICABLE,
    )
    tampered = RequirementItem(
        id="req-t1",
        title="Fake verified item",
        description="Claims VERIFIED without matching original text.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="Integrate PayPal immediately",
        evidence_status=EvidenceStatus.VERIFIED,
    )

    for bad_item in (unsupported, missing, tampered):
        with pytest.raises(ValueError, match="Unsupported or"):
            verify_reclassification(original, bad_item, RequirementStatus.CONFIRMED)


def test_verify_reclassification_allows_verified_promotion_and_clears_quote_on_missing() -> None:
    """Verified evidence can move between UNCLEAR and CONFIRMED; moving to MISSING clears quote."""
    original = "  Build a booking portal for our clinic.  "
    verified_unclear = RequirementItem(
        id="req-1",
        title="Booking portal",
        description="Patient appointment portal.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="BOOKING PORTAL",
        evidence_status=EvidenceStatus.VERIFIED,
    )

    promoted = verify_reclassification(original, verified_unclear, RequirementStatus.CONFIRMED)
    assert promoted.status == RequirementStatus.CONFIRMED
    assert promoted.evidence_status == EvidenceStatus.VERIFIED
    assert promoted.evidence_quote == "booking portal"
    assert original == "  Build a booking portal for our clinic.  "

    moved_to_missing = verify_reclassification(original, promoted, RequirementStatus.MISSING)
    assert moved_to_missing.status == RequirementStatus.MISSING
    assert moved_to_missing.evidence_quote is None
    assert moved_to_missing.evidence_status == EvidenceStatus.NOT_APPLICABLE


def test_split_mixed_compound_platform_and_capacity_requirements_with_verified_quotes() -> None:
    """Mixed verifiable + subjective HR statements separate cleanly with exact quotes for each half."""
    original = (
        "Build an HR management system. The application should work on desktop and mobile browsers "
        "and have a clean, professional interface. The platform should initially support 200 employees "
        "and scale smoothly as the company grows."
    )
    candidates = [
        ExtractedRequirementCandidate(
            id="req-ui",
            title="Cross-browser support and interface design",
            description="Support desktop/mobile browsers with clean professional UI.",
            proposed_status=RequirementStatus.UNCLEAR,
            evidence_quote=(
                "work on desktop and mobile browsers and have a clean, professional interface"
            ),
            category="design_ux",
        ),
        ExtractedRequirementCandidate(
            id="req-scale",
            title="Employee capacity and future scaling",
            description="Initially 200 employees and scale as company grows.",
            proposed_status=RequirementStatus.UNCLEAR,
            evidence_quote="initially support 200 employees and scale smoothly as the company grows",
        ),
        ExtractedRequirementCandidate(
            id="req-trivial",
            title="Visual pacing",
            description="Modern and fast UI.",
            proposed_status=RequirementStatus.CONFIRMED,
            evidence_quote="modern and fast",  # fabricated: not in original -> downgraded, not split!
        ),
    ]

    outcome = verify_requirements(original, candidates)
    by_id = {item.id: item for item in outcome.requirements}

    # Platform capability confirmed cleanly; subjective UI aesthetics stay UNCLEAR on original ID
    assert by_id["req-ui-confirmed"].status == RequirementStatus.CONFIRMED
    assert by_id["req-ui-confirmed"].evidence_status == EvidenceStatus.VERIFIED
    assert by_id["req-ui-confirmed"].evidence_quote == "work on desktop and mobile browsers"

    assert by_id["req-ui"].status == RequirementStatus.UNCLEAR
    assert by_id["req-ui"].evidence_status == EvidenceStatus.VERIFIED
    assert by_id["req-ui"].evidence_quote == "have a clean, professional interface"

    # Initial user count confirmed cleanly; future scaling stays UNCLEAR on original ID
    assert by_id["req-scale-confirmed"].status == RequirementStatus.CONFIRMED
    assert by_id["req-scale-confirmed"].evidence_status == EvidenceStatus.VERIFIED
    assert by_id["req-scale-confirmed"].evidence_quote == "initially support 200 employees"

    assert by_id["req-scale"].status == RequirementStatus.UNCLEAR
    assert by_id["req-scale"].evidence_status == EvidenceStatus.VERIFIED
    assert by_id["req-scale"].evidence_quote == "scale smoothly as the company grows"

    # Unverified item downgraded safely without splitting
    assert by_id["req-trivial"].status == RequirementStatus.UNCLEAR
    assert by_id["req-trivial"].evidence_status == EvidenceStatus.UNSUPPORTED
    assert by_id["req-trivial"].evidence_quote is None
