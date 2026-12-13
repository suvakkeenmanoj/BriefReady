"""Unit tests for deterministic evidence verification and reclassification safeguards."""

import pytest

from app.schemas import (
    EvidenceItem,
    EvidenceSourceId,
    EvidenceStatus,
    ExtractedRequirementCandidate,
    RequirementChangeStatus,
    RequirementItem,
    RequirementStatus,
)
from app.services import (
    find_all_quote_matches,
    verify_candidate_evidence_across_sources,
    verify_quote,
    verify_quote_in_sources,
    verify_reclassification,
    verify_requirements,
)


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


def test_split_compound_domain_ownership_and_unselected_hosting() -> None:
    """Owned domain paired with unselected hosting separates into CONFIRMED domain and MISSING hosting without quotes."""
    original = "I already own a domain name, but I have not selected a hosting provider yet."

    for proposed_status in (RequirementStatus.CONFIRMED, RequirementStatus.UNCLEAR):
        outcome = verify_requirements(
            original,
            [
                ExtractedRequirementCandidate(
                    id="req-host",
                    title="Domain and Hosting",
                    description="Client owns domain name but hosting provider is undecided.",
                    proposed_status=proposed_status,
                    evidence_quote="I already own a domain name, but I have not selected a hosting provider yet",
                    category="infrastructure_hosting",
                )
            ],
        )
        by_id = {item.id: item for item in outcome.requirements}
        domain_item = by_id["req-host-domain"]
        hosting_item = by_id["req-host"]

        assert domain_item.status == RequirementStatus.CONFIRMED
        assert domain_item.evidence_status == EvidenceStatus.VERIFIED
        assert domain_item.evidence_quote == "I already own a domain name"

        assert hosting_item.status == RequirementStatus.MISSING
        assert hosting_item.evidence_status == EvidenceStatus.NOT_APPLICABLE
        assert hosting_item.evidence_quote is None
        assert outcome.category_by_id[domain_item.id] == "infrastructure_hosting"
        assert outcome.category_by_id[hosting_item.id] == "infrastructure_hosting"


def test_future_phase_explicit_out_of_scope_preserved_as_unclear_not_confirmed() -> None:
    """Deferred future-phase features explicitly excluded from current scope become UNCLEAR with VERIFIED evidence."""
    original = "We may consider adding Google Analytics in a future phase, but it is not part of the current scope."
    outcome = verify_requirements(
        original,
        [
            ExtractedRequirementCandidate(
                id="req-ga",
                title="Google Analytics (Future Phase)",
                description="May consider Google Analytics in a future phase, not part of current scope.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote=original,
                category="integrations",
            )
        ],
    )
    assert len(outcome.requirements) == 1
    item = outcome.requirements[0]
    assert item.status == RequirementStatus.UNCLEAR
    assert item.evidence_status == EvidenceStatus.VERIFIED
    assert item.evidence_quote == original
    assert item.evidence_note is not None
    assert "excluded from the current project scope" in item.evidence_note.lower()


def test_split_domain_and_hosting_in_either_word_order_and_deduplicate_duplicates() -> None:
    """Combined domain + undecided hosting splits in any order and deduplicates duplicate domain claims."""
    variants = [
        ("We own a registered domain, yet hosting is still undecided.", "We own a registered domain"),
        ("I have not selected a hosting provider yet, though I already own a domain name.", "I already own a domain name"),
    ]
    for raw_text, expected_domain_quote in variants:
        outcome = verify_requirements(
            raw_text,
            [
                ExtractedRequirementCandidate(
                    id="req-host",
                    title="Domain and Hosting",
                    description="Domain owned, hosting undecided.",
                    proposed_status=RequirementStatus.CONFIRMED,
                    evidence_quote=raw_text,
                    category="infrastructure_hosting",
                )
            ],
        )
        by_id = {item.id: item for item in outcome.requirements}
        assert by_id["req-host-domain"].status == RequirementStatus.CONFIRMED
        assert by_id["req-host-domain"].evidence_status == EvidenceStatus.VERIFIED
        assert by_id["req-host-domain"].evidence_quote == expected_domain_quote
        assert by_id["req-host"].status == RequirementStatus.MISSING
        assert by_id["req-host"].evidence_quote is None
        assert by_id["req-host"].evidence_status == EvidenceStatus.NOT_APPLICABLE

    # Duplicate standalone domain ownership + combined domain/hosting must produce one CONFIRMED domain + one MISSING hosting
    dup_request = "I already own a domain name, but I have not selected a hosting provider yet."
    dup_outcome = verify_requirements(
        dup_request,
        [
            ExtractedRequirementCandidate(
                id="req-dom",
                title="Domain Ownership",
                description="Already owns domain name.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="I already own a domain name",
                category="infrastructure_hosting",
            ),
            ExtractedRequirementCandidate(
                id="req-host",
                title="Domain and Hosting",
                description="Domain owned, hosting unselected.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="I already own a domain name, but I have not selected a hosting provider yet",
                category="infrastructure_hosting",
            ),
        ],
    )
    confirmed_items = [item for item in dup_outcome.requirements if item.status == RequirementStatus.CONFIRMED]
    missing_items = [item for item in dup_outcome.requirements if item.status == RequirementStatus.MISSING]
    assert len(confirmed_items) == 1
    assert confirmed_items[0].evidence_quote == "I already own a domain name"
    assert len(missing_items) == 1
    assert missing_items[0].id == "req-host"
    assert missing_items[0].evidence_quote is None


def test_split_reversed_multi_sentence_and_recommendation_hosting_indecision() -> None:
    """Finding F: reversed multi-sentence domain+hosting and advice/recommendation phrases separate cleanly."""
    cases = [
        ("Hosting is undecided. I already own a domain name.", "I already own a domain name"),
        ("I already own a domain name, and I am open to hosting recommendations.", "I already own a domain name"),
        ("I need advice on hosting, though I already own a domain name.", "I already own a domain name"),
    ]
    for raw_text, expected_domain in cases:
        outcome = verify_requirements(
            raw_text,
            [
                ExtractedRequirementCandidate(
                    id="req-dh",
                    title="Domain and Hosting",
                    description="Domain owned; hosting undecided.",
                    proposed_status=RequirementStatus.CONFIRMED,
                    evidence_quote=raw_text,
                    category="infrastructure_hosting",
                )
            ],
        )
        by_id = {item.id: item for item in outcome.requirements}
        assert by_id["req-dh-domain"].status == RequirementStatus.CONFIRMED
        assert by_id["req-dh-domain"].evidence_status == EvidenceStatus.VERIFIED
        assert by_id["req-dh-domain"].evidence_quote == expected_domain
        assert by_id["req-dh"].status == RequirementStatus.MISSING
        assert by_id["req-dh"].evidence_quote is None
        assert by_id["req-dh"].evidence_status == EvidenceStatus.NOT_APPLICABLE


def test_verify_quote_returns_exact_codepoint_offsets_with_unicode_and_emoji() -> None:
    """verify_quote populates exact codepoint offsets even after astral emojis and combining accents."""
    original = "🚀 Launch e\u0301clair   shop\nwith ‘UPI’ checkout."

    result = verify_quote(original, "with 'UPI' checkout")

    assert result.is_verified is True
    assert result.source_id == EvidenceSourceId.ORIGINAL_REQUEST.value
    assert result.start_offset is not None and result.end_offset is not None
    assert original[result.start_offset : result.end_offset] == result.matched_quote
    assert result.matched_quote == "with ‘UPI’ checkout"


def test_find_all_quote_matches_and_excluded_spans_disambiguate_repeated_phrases() -> None:
    """Repeated identical phrases resolve to distinct spans without matching mid-word substrings."""
    source_text = "Shipping is free for premium members. Mini free trial excluded. Shipping is free for VIP."
    matches = find_all_quote_matches(source_text, "shipping is free")

    assert len(matches) == 2
    assert matches[0][2] == "Shipping is free"
    assert matches[1][2] == "Shipping is free"
    assert matches[0][0] < matches[1][0]
    assert source_text[matches[0][0] : matches[0][1]] == matches[0][2]
    assert source_text[matches[1][0] : matches[1][1]] == matches[1][2]

    sources = {EvidenceSourceId.ORIGINAL_REQUEST.value: source_text}
    first = verify_quote_in_sources(sources, "shipping is free")
    assert first.is_verified is True
    assert (first.start_offset, first.end_offset) == (matches[0][0], matches[0][1])

    excluded = {(EvidenceSourceId.ORIGINAL_REQUEST.value, matches[0][0], matches[0][1])}
    second = verify_quote_in_sources(sources, "shipping is free", excluded_spans=excluded)
    assert second.is_verified is True
    assert (second.start_offset, second.end_offset) == (matches[1][0], matches[1][1])


def test_verify_quote_in_sources_enforces_strict_source_isolation() -> None:
    """Quotes are verified only against their named source_id with zero cross-source fallback."""
    sources = {
        EvidenceSourceId.ORIGINAL_REQUEST.value: "Accept online payments and cash on delivery.",
        EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value: "Customers must pay online only.",
    }

    ok_clar = verify_quote_in_sources(
        sources,
        "pay online only",
        source_id=EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value,
    )
    assert ok_clar.is_verified is True
    assert ok_clar.source_id == EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value
    assert (
        sources[EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value][
            ok_clar.start_offset : ok_clar.end_offset
        ]
        == "pay online only"
    )

    cross_leak = verify_quote_in_sources(
        sources,
        "pay online only",
        source_id=EvidenceSourceId.ORIGINAL_REQUEST.value,
    )
    assert cross_leak.is_verified is False
    assert cross_leak.matched_quote is None
    assert cross_leak.start_offset is None

    unknown = verify_quote_in_sources(sources, "online payments", source_id="other_doc")
    assert unknown.is_verified is False
    assert "Unknown evidence source" in (unknown.reason or "")


def test_verify_requirements_supports_multi_passage_dedup_partial_warnings_and_missing_strip() -> None:
    """verify_requirements verifies evidence_quotes, deduplicates spans, warns on bad extras, and strips MISSING."""
    original = (
        "Build an online store. Accept UPI and Razorpay at checkout. "
        "Orders ship nationwide across India."
    )
    candidates = [
        ExtractedRequirementCandidate(
            id="req-pay",
            title="Payment methods",
            description="Accept UPI and Razorpay, plus unsupported Apple Pay claim.",
            proposed_status=RequirementStatus.CONFIRMED,
            evidence_quote="Accept UPI and Razorpay",
            evidence_quotes=[
                "Accept UPI and Razorpay",  # duplicate string should deduplicate cleanly
                "Orders ship nationwide",  # distinct second passage
                "Support Apple Pay",  # fabricated extra quote -> warning, keep verified passages
            ],
        ),
        ExtractedRequirementCandidate(
            id="req-bad",
            title="Mobile SDK",
            description="All quotes fabricated.",
            proposed_status=RequirementStatus.CONFIRMED,
            evidence_quote="Build native iOS SDK",
            evidence_quotes=["Provide Android Kotlin SDK"],
        ),
        ExtractedRequirementCandidate(
            id="req-miss",
            title="Budget",
            description="Budget is missing.",
            proposed_status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_quotes=["Budget is ₹50,000"],
        ),
    ]

    outcome = verify_requirements(original, candidates)
    by_id = {item.id: item for item in outcome.requirements}

    pay_item = by_id["req-pay"]
    assert pay_item.status == RequirementStatus.CONFIRMED
    assert pay_item.evidence_status == EvidenceStatus.VERIFIED
    assert pay_item.evidence_quote == "Accept UPI and Razorpay"
    assert len(pay_item.evidence_items) == 2
    assert [ev.quote for ev in pay_item.evidence_items] == [
        "Accept UPI and Razorpay",
        "Orders ship nationwide",
    ]
    assert all(
        original[ev.start_offset : ev.end_offset] == ev.quote
        for ev in pay_item.evidence_items
        if ev.start_offset is not None and ev.end_offset is not None
    )
    assert any("Rejected unverified extra quotation" in w and "req-pay" in w for w in outcome.warnings)

    bad_item = by_id["req-bad"]
    assert bad_item.status == RequirementStatus.UNCLEAR
    assert bad_item.evidence_status == EvidenceStatus.UNSUPPORTED
    assert bad_item.evidence_quote is None
    assert bad_item.evidence_items == []

    miss_item = by_id["req-miss"]
    assert miss_item.status == RequirementStatus.MISSING
    assert miss_item.evidence_status == EvidenceStatus.NOT_APPLICABLE
    assert miss_item.evidence_quote is None
    assert miss_item.evidence_items == []
    assert any("req-miss" in w for w in outcome.warnings)


def test_verify_reclassification_re_verifies_multi_passage_and_multi_source_evidence() -> None:
    """verify_reclassification preserves multi-passage evidence_items per source_id and clears on MISSING."""
    original = "Build an online booking portal."
    clarification = "Support weekend appointments only."
    sources = {
        EvidenceSourceId.ORIGINAL_REQUEST.value: original,
        EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value: clarification,
    }
    ev_orig = EvidenceItem(
        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
        quote="online booking portal",
        start_offset=9,
        end_offset=30,
        verification_status=EvidenceStatus.VERIFIED,
    )
    ev_clar = EvidenceItem(
        source_id=EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE,
        quote="weekend appointments only",
        start_offset=8,
        end_offset=33,
        verification_status=EvidenceStatus.VERIFIED,
    )
    unclear = RequirementItem(
        id="req-1",
        title="Booking schedule",
        description="Online booking with weekend slots.",
        status=RequirementStatus.UNCLEAR,
        evidence_items=[ev_orig, ev_clar],
    )

    confirmed = verify_reclassification(
        original,
        unclear,
        RequirementStatus.CONFIRMED,
        sources=sources,
    )
    assert confirmed.status == RequirementStatus.CONFIRMED
    assert len(confirmed.evidence_items) == 2
    assert confirmed.evidence_items[0].source_id == EvidenceSourceId.ORIGINAL_REQUEST
    assert confirmed.evidence_items[1].source_id == EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE
    assert confirmed.evidence_quote == "online booking portal"

    # Re-verifying without clarification source drops the non-present clarification passage safely
    confirmed_orig_only = verify_reclassification(
        original,
        unclear,
        RequirementStatus.CONFIRMED,
    )
    assert len(confirmed_orig_only.evidence_items) == 1
    assert confirmed_orig_only.evidence_items[0].quote == "online booking portal"

    # Tampered evidence_items with no valid match cannot be promoted to CONFIRMED
    tampered = RequirementItem(
        id="req-bad",
        title="Fake",
        description="Tampered passage.",
        status=RequirementStatus.UNCLEAR,
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Integrate Stripe payments",
                start_offset=0,
                end_offset=25,
                verification_status=EvidenceStatus.VERIFIED,
            )
        ],
    )
    with pytest.raises(ValueError, match="Unsupported or unverified evidence"):
        verify_reclassification(original, tampered, RequirementStatus.CONFIRMED)

    # Moving to MISSING clears all evidence_items
    missing = verify_reclassification(original, confirmed, RequirementStatus.MISSING)
    assert missing.status == RequirementStatus.MISSING
    assert missing.evidence_items == []
    assert missing.evidence_quote is None


def test_splitters_populate_evidence_items_with_verified_offsets() -> None:
    """Mixed-clause splitters attach verified EvidenceItem offsets on split requirements."""
    original = (
        "The app should work on desktop and mobile browsers and have a clean, professional interface. "
        "I already own a domain name, but I have not selected a hosting provider yet."
    )
    outcome = verify_requirements(
        original,
        [
            ExtractedRequirementCandidate(
                id="req-ui",
                title="Platform and UI",
                description="Browser support and UI polish.",
                proposed_status=RequirementStatus.UNCLEAR,
                evidence_quote="work on desktop and mobile browsers and have a clean, professional interface",
            ),
            ExtractedRequirementCandidate(
                id="req-dh",
                title="Domain and Hosting",
                description="Owned domain and undecided hosting.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="I already own a domain name, but I have not selected a hosting provider yet",
            ),
        ],
    )
    by_id = {item.id: item for item in outcome.requirements}

    ui_confirmed = by_id["req-ui-confirmed"]
    assert len(ui_confirmed.evidence_items) == 1
    assert (
        original[
            ui_confirmed.evidence_items[0].start_offset : ui_confirmed.evidence_items[0].end_offset
        ]
        == ui_confirmed.evidence_quote
    )

    ui_unclear = by_id["req-ui"]
    assert len(ui_unclear.evidence_items) == 1
    assert (
        original[ui_unclear.evidence_items[0].start_offset : ui_unclear.evidence_items[0].end_offset]
        == ui_unclear.evidence_quote
    )

    dh_confirmed = by_id["req-dh-domain"]
    assert len(dh_confirmed.evidence_items) == 1
    assert (
        original[
            dh_confirmed.evidence_items[0].start_offset : dh_confirmed.evidence_items[0].end_offset
        ]
        == dh_confirmed.evidence_quote
    )
    assert by_id["req-dh"].evidence_items == []


def test_split_mixed_unclear_aborts_when_applicable_scope_exclusion_passage_present() -> None:
    """Major #13 & sibling: scope-exclusion passages block promoting mixed platform/UI or capacity items to CONFIRMED."""
    original = (
        "The application should work on desktop and mobile browsers and have a clean, professional interface. "
        "This feature is not part of the current scope. "
        "The platform should initially support 200 employees and scale smoothly as the company grows."
    )
    candidates = [
        ExtractedRequirementCandidate(
            id="req-ui",
            title="Cross-browser UI",
            description="Browser support and visual polish.",
            proposed_status=RequirementStatus.UNCLEAR,
            evidence_quote=None,
            evidence_quotes=[
                "work on desktop and mobile browsers and have a clean, professional interface",
                "This feature is not part of the current scope.",
            ],
            category="design_ux",
        ),
        ExtractedRequirementCandidate(
            id="req-cap",
            title="Employee Capacity and Scaling",
            description="Support initial employees and future growth.",
            proposed_status=RequirementStatus.UNCLEAR,
            evidence_quote=None,
            evidence_quotes=[
                "initially support 200 employees and scale smoothly as the company grows",
                "This feature is not part of the current scope.",
            ],
            category="functional_scope",
        ),
    ]

    outcome = verify_requirements(original, candidates)
    by_id = {item.id: item for item in outcome.requirements}

    assert "req-ui-confirmed" not in by_id
    assert "req-cap-confirmed" not in by_id
    assert all(item.status != RequirementStatus.CONFIRMED for item in outcome.requirements)

    for req_id in ("req-ui", "req-cap"):
        item = by_id[req_id]
        assert item.status == RequirementStatus.UNCLEAR
        assert item.evidence_status == EvidenceStatus.VERIFIED
        assert len(item.evidence_items) == 2
        assert any("not part of the current scope" in ev.quote for ev in item.evidence_items)
        assert item.evidence_note is not None
        assert "excluded from the current project scope" in item.evidence_note.lower()
        for ev in item.evidence_items:
            assert original[ev.start_offset : ev.end_offset] == ev.quote


def test_split_mixed_unclear_preserves_additional_supporting_passages_without_exclusion() -> None:
    """Mixed split retains additional applicable passages while ignoring an unrelated feature exclusion."""
    original = (
        "The application should work on desktop and mobile browsers and have a clean, professional interface. "
        "Responsive layout must support Safari and Chrome cleanly. "
        "Ensure smooth visual polish without clutter. "
        "PDF export is not part of the current scope."
    )
    outcome = verify_requirements(
        original,
        [
            ExtractedRequirementCandidate(
                id="req-ui",
                title="Browser Support and UI",
                description="Desktop and mobile browser compatibility plus modern styling.",
                proposed_status=RequirementStatus.UNCLEAR,
                evidence_quote="work on desktop and mobile browsers and have a clean, professional interface",
                evidence_quotes=[
                    "Responsive layout must support Safari and Chrome cleanly.",
                    "Ensure smooth visual polish without clutter.",
                    "PDF export is not part of the current scope.",
                ],
            )
        ],
    )
    by_id = {item.id: item for item in outcome.requirements}

    confirmed_child = by_id["req-ui-confirmed"]
    assert confirmed_child.status == RequirementStatus.CONFIRMED
    assert [ev.quote for ev in confirmed_child.evidence_items] == [
        "work on desktop and mobile browsers",
        "Responsive layout must support Safari and Chrome cleanly.",
    ]

    unclear_child = by_id["req-ui"]
    assert unclear_child.status == RequirementStatus.UNCLEAR
    assert [ev.quote for ev in unclear_child.evidence_items] == [
        "have a clean, professional interface",
        "Ensure smooth visual polish without clutter.",
    ]
    assert unclear_child.evidence_note is None


def test_split_compound_domain_and_hosting_across_separate_passages() -> None:
    """Minor 499-500: domain ownership and undecided hosting split even when arriving as separate passages."""
    original = (
        "Build a company portal. "
        "I already own a domain name. "
        "Existing DNS records are under our domain registrar. "
        "I have not selected a hosting provider yet."
    )

    for proposed in (RequirementStatus.CONFIRMED, RequirementStatus.UNCLEAR):
        outcome = verify_requirements(
            original,
            [
                ExtractedRequirementCandidate(
                    id="req-dh",
                    title="Domain and Hosting",
                    description="Client owns domain; hosting undecided.",
                    proposed_status=proposed,
                    evidence_quote="I already own a domain name",
                    evidence_quotes=[
                        "Existing DNS records are under our domain registrar.",
                        "I have not selected a hosting provider yet.",
                    ],
                    category="infrastructure_hosting",
                )
            ],
        )
        by_id = {item.id: item for item in outcome.requirements}

        domain_item = by_id["req-dh-domain"]
        assert domain_item.status == RequirementStatus.CONFIRMED
        assert domain_item.evidence_status == EvidenceStatus.VERIFIED
        assert [ev.quote for ev in domain_item.evidence_items] == [
            "I already own a domain name",
            "Existing DNS records are under our domain registrar.",
        ]

        hosting_item = by_id["req-dh"]
        assert hosting_item.status == RequirementStatus.MISSING
        assert hosting_item.evidence_status == EvidenceStatus.NOT_APPLICABLE
        assert hosting_item.evidence_items == []

    # Domain + hosting pair with an applicable scope exclusion stays UNCLEAR without CONFIRMED split
    excluded_original = (
        "I already own a domain name. "
        "I have not selected a hosting provider yet. "
        "This feature is not part of the current scope."
    )
    excluded_outcome = verify_requirements(
        excluded_original,
        [
            ExtractedRequirementCandidate(
                id="req-dh-excl",
                title="Domain and Hosting",
                description="Domain and hosting deferred out of scope.",
                proposed_status=RequirementStatus.UNCLEAR,
                evidence_quote="I already own a domain name",
                evidence_quotes=[
                    "I have not selected a hosting provider yet.",
                    "This feature is not part of the current scope.",
                ],
                category="infrastructure_hosting",
            )
        ],
    )
    excluded_by_id = {item.id: item for item in excluded_outcome.requirements}
    assert "req-dh-excl-domain" not in excluded_by_id
    assert excluded_by_id["req-dh-excl"].status == RequirementStatus.UNCLEAR
    assert len(excluded_by_id["req-dh-excl"].evidence_items) == 3


def test_verify_reclassification_preserves_repeated_occurrence_offsets_and_revalidates_tampered_spans() -> None:
    """Minor 786-790 & reclassification guard: preserve valid repeated spans; reject/re-verify tampered spans."""
    original = (
        "Section 1: Shipping is free for orders above ₹2,000. "
        "Section 2: Shipping is free for VIP members."
    )
    clarification = "Client also confirmed shipping rules apply online."
    sources = {
        EvidenceSourceId.ORIGINAL_REQUEST.value: original,
        EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value: clarification,
    }
    first_start = original.index("Shipping is free")
    second_start = original.index("Shipping is free", first_start + 1)

    ev1 = EvidenceItem(
        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
        quote="Shipping is free",
        start_offset=first_start,
        end_offset=first_start + len("Shipping is free"),
        verification_status=EvidenceStatus.VERIFIED,
    )
    ev2 = EvidenceItem(
        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
        quote="Shipping is free",
        start_offset=second_start,
        end_offset=second_start + len("Shipping is free"),
        verification_status=EvidenceStatus.VERIFIED,
    )
    ev_clar = EvidenceItem(
        source_id=EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE,
        quote="shipping rules apply online",
        start_offset=clarification.index("shipping rules apply online"),
        end_offset=clarification.index("shipping rules apply online") + len("shipping rules apply online"),
        verification_status=EvidenceStatus.VERIFIED,
    )
    item = RequirementItem(
        id="req-ship",
        title="Shipping Rules",
        description="Two shipping passages and clarification note.",
        status=RequirementStatus.UNCLEAR,
        evidence_items=[ev1, ev2, ev_clar],
    )

    same_status = verify_reclassification(original, item, RequirementStatus.UNCLEAR, sources=sources)
    assert same_status.status == RequirementStatus.UNCLEAR
    assert len(same_status.evidence_items) == 3
    assert [
        (ev.source_id, ev.start_offset, ev.end_offset) for ev in same_status.evidence_items
    ] == [
        (EvidenceSourceId.ORIGINAL_REQUEST, first_start, first_start + len("Shipping is free")),
        (EvidenceSourceId.ORIGINAL_REQUEST, second_start, second_start + len("Shipping is free")),
        (
            EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE,
            ev_clar.start_offset,
            ev_clar.end_offset,
        ),
    ]

    promoted = verify_reclassification(original, same_status, RequirementStatus.CONFIRMED, sources=sources)
    assert promoted.status == RequirementStatus.CONFIRMED
    assert len(promoted.evidence_items) == 3

    # Exact duplicate span pointer must deduplicate cleanly rather than remapping to another occurrence
    dup_span_item = RequirementItem(
        id="req-dup",
        title="Duplicate span",
        description="Same span listed twice.",
        status=RequirementStatus.UNCLEAR,
        evidence_items=[ev1, ev1],
    )
    deduped = verify_reclassification(original, dup_span_item, RequirementStatus.CONFIRMED, sources=sources)
    assert len(deduped.evidence_items) == 1
    assert (deduped.evidence_items[0].start_offset, deduped.evidence_items[0].end_offset) == (
        ev1.start_offset,
        ev1.end_offset,
    )

    # Tampered VERIFIED status + non-matching offset/slice must NOT bypass verification
    mid_word_source = "Need clinic setup."
    mid_word_start = mid_word_source.index("ini")
    mid_word_tamper = RequirementItem(
        id="req-midword",
        title="Mid-word slice",
        description="Attempted bypass with VERIFIED mid-word slice.",
        status=RequirementStatus.UNCLEAR,
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="ini",
                start_offset=mid_word_start,
                end_offset=mid_word_start + 3,
                verification_status=EvidenceStatus.VERIFIED,
            )
        ],
    )
    with pytest.raises(ValueError, match="Unsupported or unverified evidence"):
        verify_reclassification(mid_word_source, mid_word_tamper, RequirementStatus.CONFIRMED)

    # VERIFIED low-alnum punctuation quote must NOT bypass minimum substantive alphanumeric threshold
    punct_source = ".. build clinic portal."
    punct_tamper = RequirementItem(
        id="req-punct",
        title="Punctuation slice",
        description="Non-substantive quote.",
        status=RequirementStatus.UNCLEAR,
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="..",
                start_offset=0,
                end_offset=2,
                verification_status=EvidenceStatus.VERIFIED,
            )
        ],
    )
    with pytest.raises(ValueError, match="Unsupported or unverified evidence"):
        verify_reclassification(punct_source, punct_tamper, RequirementStatus.CONFIRMED)

    # Mismatched offset where quote actually exists elsewhere falls back cleanly to strict verification
    wrong_offset_but_real_quote = RequirementItem(
        id="req-relocate",
        title="Wrong Offset Real Quote",
        description="Offset stale relative to updated occurrence.",
        status=RequirementStatus.UNCLEAR,
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Shipping is free",
                start_offset=0,
                end_offset=16,  # does NOT match 'Shipping is free' at index 11
                verification_status=EvidenceStatus.VERIFIED,
            ),
            ev2,
        ],
    )
    relocated = verify_reclassification(
        original,
        wrong_offset_but_real_quote,
        RequirementStatus.CONFIRMED,
        sources=sources,
    )
    assert [(ev.start_offset, ev.end_offset) for ev in relocated.evidence_items] == [
        (first_start, first_start + len("Shipping is free")),
        (second_start, second_start + len("Shipping is free")),
    ]


def test_unrelated_pdf_export_exclusion_does_not_downgrade_confirmed_spreadsheet_export() -> None:
    """Unrelated future-phase PDF export exclusion never downgrades CONFIRMED Spreadsheet Export."""
    request = (
        "Users must be able to run Spreadsheet Export for monthly accounting. "
        "We may add PDF export in a future phase, and it is not part of the current scope."
    )
    split_quote_result = verify_requirements(
        request,
        [
            ExtractedRequirementCandidate(
                id="req-spreadsheet-1",
                title="Spreadsheet Export",
                description="Generate spreadsheet export for monthly accounting.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="Users must be able to run Spreadsheet Export for monthly accounting.",
                evidence_quotes=[
                    "Users must be able to run Spreadsheet Export for monthly accounting.",
                    "We may add PDF export in a future phase, and it is not part of the current scope.",
                ],
            )
        ],
    )
    combined_quote_result = verify_requirements(
        request,
        [
            ExtractedRequirementCandidate(
                id="req-spreadsheet-2",
                title="Spreadsheet Export",
                description="Generate spreadsheet export for monthly accounting.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote=request,
            )
        ],
    )

    assert split_quote_result.requirements[0].status == RequirementStatus.CONFIRMED
    assert split_quote_result.requirements[0].evidence_status == EvidenceStatus.VERIFIED
    assert combined_quote_result.requirements[0].status == RequirementStatus.CONFIRMED
    assert combined_quote_result.requirements[0].evidence_status == EvidenceStatus.VERIFIED


def test_targeted_pdf_export_exclusion_still_downgrades_to_unclear() -> None:
    """Explicit exclusion or future-phase deferral targeting PDF Export still downgrades it to UNCLEAR."""
    from app.services.evidence_verifier import _is_scope_exclusion_applicable_to_text

    request = (
        "Users must be able to run Spreadsheet Export for monthly accounting. "
        "We may add PDF export in a future phase, and it is not part of the current scope."
    )
    result = verify_requirements(
        request,
        [
            ExtractedRequirementCandidate(
                id="req-pdf",
                title="PDF Export",
                description="Export reports as PDF.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="We may add PDF export in a future phase, and it is not part of the current scope.",
            )
        ],
    )

    assert result.requirements[0].status == RequirementStatus.UNCLEAR
    assert result.requirements[0].evidence_status == EvidenceStatus.VERIFIED
    assert result.requirements[0].evidence_note
    assert (
        _is_scope_exclusion_applicable_to_text(
            "PDF Export",
            "Generate PDF export",
            ["PDF export is not part of the current scope."],
        )
        is True
    )


def test_mixed_spreadsheet_and_pdf_exclusion_splits_cleanly_without_losing_spreadsheet() -> None:
    """Shared generic action head 'export' does not bleed PDF exclusion onto Spreadsheet Export."""
    from app.services.evidence_verifier import _is_scope_exclusion_applicable_to_text

    assert (
        _is_scope_exclusion_applicable_to_text(
            "Spreadsheet Export",
            "Generate spreadsheet export",
            ["PDF export is not part of the current scope."],
        )
        is False
    )
    assert (
        _is_scope_exclusion_applicable_to_text(
            "Spreadsheet Export",
            "Generate spreadsheet export; PDF export is not part of the current scope.",
            [],
        )
        is False
    )

    request = (
        "Users need Spreadsheet export for accounting, while PDF export is not part of the current scope."
    )
    result = verify_requirements(
        request,
        [
            ExtractedRequirementCandidate(
                id="req-sheet",
                title="Spreadsheet Export",
                description="Generate spreadsheet export for accounting.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="Users need Spreadsheet export for accounting",
            ),
            ExtractedRequirementCandidate(
                id="req-pdf-excl",
                title="PDF Export",
                description="Generate PDF export for accounting.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="PDF export is not part of the current scope.",
            ),
        ],
    )
    by_id = {item.id: item for item in result.requirements}
    assert by_id["req-sheet"].status == RequirementStatus.CONFIRMED
    assert by_id["req-pdf-excl"].status == RequirementStatus.UNCLEAR


def test_pronominal_exclusion_following_foreign_capability_does_not_downgrade_unrelated_item() -> None:
    """Pronominal 'This feature is not part of the current scope' stays bound to preceding foreign PDF export."""
    from app.services.evidence_verifier import _is_scope_exclusion_applicable_to_text

    passage = "PDF export might be useful. This feature is not part of the current scope."
    assert (
        _is_scope_exclusion_applicable_to_text(
            "Spreadsheet Export",
            "Generate spreadsheet export",
            [passage],
        )
        is False
    )

    request = f"Users must be able to run Spreadsheet Export. {passage}"
    result = verify_requirements(
        request,
        [
            ExtractedRequirementCandidate(
                id="req-sheet-pronoun",
                title="Spreadsheet Export",
                description="Generate spreadsheet export.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quotes=["Users must be able to run Spreadsheet Export.", passage],
            ),
            ExtractedRequirementCandidate(
                id="req-ga-future",
                title="Google Analytics (Future Phase)",
                description="We may consider Google Analytics in a future phase.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote=passage,
            ),
        ],
    )
    by_id = {item.id: item for item in result.requirements}
    assert by_id["req-sheet-pronoun"].status == RequirementStatus.CONFIRMED
    assert by_id["req-ga-future"].status == RequirementStatus.UNCLEAR


def test_mixed_passage_preserves_affirmative_clause_and_downgrades_excluded_capability() -> None:
    """Wave 1 (#1): Single-passage mixed affirmative + exclusion behaves identically to split passages."""
    from app.services.brief_builder import is_deliverable_eligible

    passage = "Support desktop browsers. Desktop browser support is not part of the current scope."
    request = f"Support mobile web layout. {passage}"

    for description in ("Cross-device platform support.", "Ensure browser compatibility."):
        single_quote = verify_requirements(
            request,
            [
                ExtractedRequirementCandidate(
                    id="req-compat",
                    title="Cross-device compatibility",
                    description=description,
                    proposed_status=RequirementStatus.CONFIRMED,
                    evidence_quote=passage,
                )
            ],
        )
        split_quotes = verify_requirements(
            request,
            [
                ExtractedRequirementCandidate(
                    id="req-compat-split",
                    title="Cross-device compatibility",
                    description=description,
                    proposed_status=RequirementStatus.CONFIRMED,
                    evidence_quotes=[
                        "Support desktop browsers.",
                        "Desktop browser support is not part of the current scope.",
                    ],
                )
            ],
        )

        assert single_quote.requirements[0].status == RequirementStatus.UNCLEAR
        assert single_quote.requirements[0].evidence_note
        assert split_quotes.requirements[0].status == RequirementStatus.UNCLEAR
        assert is_deliverable_eligible(single_quote.requirements[0]) is False
        assert is_deliverable_eligible(split_quotes.requirements[0]) is False

    # Positive control: surviving non-excluded mobile support remains CONFIRMED
    positive = verify_requirements(
        "Support mobile phones. PDF export is useful. PDF export is not part of the current scope.",
        [
            ExtractedRequirementCandidate(
                id="req-mobile-keep",
                title="Cross-device compatibility",
                description="Support across devices.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quotes=[
                    "Support mobile phones.",
                    "PDF export is useful.",
                    "PDF export is not part of the current scope.",
                ],
            )
        ],
    )
    assert positive.requirements[0].status == RequirementStatus.CONFIRMED
    assert is_deliverable_eligible(positive.requirements[0]) is True


def test_unrelated_exclusion_free_passages_do_not_pollute_target_tokens() -> None:
    """Wave 1 (#2): Unrelated exclusion-free passages (e.g. 'PDF export is useful') never infect Spreadsheet Export."""
    from app.services.brief_builder import is_deliverable_eligible
    from app.services.evidence_verifier import _is_scope_exclusion_applicable_to_text

    assert (
        _is_scope_exclusion_applicable_to_text(
            "Spreadsheet Export",
            "Generate spreadsheet export.",
            ["PDF export is useful", "PDF export is not part of the current scope."],
        )
        is False
    )

    request = (
        "Users need Spreadsheet Export for reports. "
        "PDF export is useful. PDF export is not part of the current scope."
    )
    result = verify_requirements(
        request,
        [
            ExtractedRequirementCandidate(
                id="req-sheet",
                title="Spreadsheet Export",
                description="Generate spreadsheet export for monthly reports.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quotes=[
                    "Users need Spreadsheet Export for reports.",
                    "PDF export is useful",
                    "PDF export is not part of the current scope.",
                ],
            ),
            ExtractedRequirementCandidate(
                id="req-pdf",
                title="PDF Export",
                description="Export PDF reports.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quotes=[
                    "PDF export is useful",
                    "PDF export is not part of the current scope.",
                ],
            ),
        ],
    )
    by_id = {item.id: item for item in result.requirements}
    assert by_id["req-sheet"].status == RequirementStatus.CONFIRMED
    assert by_id["req-sheet"].evidence_status == EvidenceStatus.VERIFIED
    assert is_deliverable_eligible(by_id["req-sheet"]) is True
    assert by_id["req-pdf"].status == RequirementStatus.UNCLEAR
    assert is_deliverable_eligible(by_id["req-pdf"]) is False


def test_negated_domain_ownership_does_not_produce_confirmed_requirement() -> None:
    """Wave 1 (#3): Negated domain ownership clauses must never emit a CONFIRMED domain child."""
    negated_cases = [
        (
            "We do not own a domain name. Hosting is undecided.",
            ["We do not own a domain name.", "Hosting is undecided."],
        ),
        (
            "We haven't registered a domain name yet, and hosting is undecided.",
            ["We haven't registered a domain name yet, and hosting is undecided."],
        ),
        (
            "No existing domain name. Cloud hosting has not been decided.",
            ["No existing domain name.", "Cloud hosting has not been decided."],
        ),
    ]
    for request, quotes in negated_cases:
        for status_prop in (RequirementStatus.CONFIRMED, RequirementStatus.UNCLEAR):
            outcome = verify_requirements(
                request,
                [
                    ExtractedRequirementCandidate(
                        id="req-host",
                        title="Domain and Hosting",
                        description="Check domain ownership and hosting preference.",
                        proposed_status=status_prop,
                        evidence_quotes=quotes,
                    )
                ],
            )
            assert all(item.status != RequirementStatus.CONFIRMED for item in outcome.requirements)
            assert not any("Ownership" in item.title for item in outcome.requirements)

    # Positive control: affirmative domain ownership still splits cleanly across passages
    pos_request = "We already own a domain name. Hosting is undecided."
    pos_outcome = verify_requirements(
        pos_request,
        [
            ExtractedRequirementCandidate(
                id="req-host-pos",
                title="Domain and Hosting",
                description="Check domain ownership and hosting preference.",
                proposed_status=RequirementStatus.UNCLEAR,
                evidence_quotes=["We already own a domain name.", "Hosting is undecided."],
            )
        ],
    )
    pos_by_id = {item.id: item for item in pos_outcome.requirements}
    assert pos_by_id["req-host-pos-domain"].status == RequirementStatus.CONFIRMED
    assert pos_by_id["req-host-pos-domain"].evidence_quote == "We already own a domain name"
    assert pos_by_id["req-host-pos"].status == RequirementStatus.MISSING


def test_reclassification_rejects_stored_spans_splitting_combining_sequences() -> None:
    """Wave 1 (#4): Stored VERIFIED spans splitting Unicode combining sequences are re-verified/rejected."""
    request = "cafe\u0301. Launch cafe\u0301 menu."

    # Stale span [0, 4) splits 'e' from combining acute '\u0301' -> cannot preserve CONFIRMED
    split_trailing = RequirementItem(
        id="req-cafe-split",
        title="Cafe Menu",
        description="Cafe section.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="cafe",
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="cafe",
                start_offset=0,
                end_offset=4,
                verification_status=EvidenceStatus.VERIFIED,
            )
        ],
    )
    with pytest.raises(ValueError, match="Unsupported or unverified evidence"):
        verify_reclassification(request, split_trailing, RequirementStatus.CONFIRMED)
    res_trailing_unclear = verify_reclassification(request, split_trailing, RequirementStatus.UNCLEAR)
    assert res_trailing_unclear.status == RequirementStatus.UNCLEAR
    assert res_trailing_unclear.evidence_status == EvidenceStatus.UNSUPPORTED
    assert res_trailing_unclear.evidence_items == []

    # Stale span starting directly on a combining mark is also rejected
    split_leading = RequirementItem(
        id="req-cafe-lead",
        title="Combining slice",
        description="Invalid leading slice.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="\u0301.",
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="\u0301.",
                start_offset=4,
                end_offset=6,
                verification_status=EvidenceStatus.VERIFIED,
            )
        ],
    )
    with pytest.raises(ValueError, match="Unsupported or unverified evidence"):
        verify_reclassification(request, split_leading, RequirementStatus.CONFIRMED)
    res_leading = verify_reclassification(request, split_leading, RequirementStatus.UNCLEAR)
    assert res_leading.status == RequirementStatus.UNCLEAR
    assert res_leading.evidence_status == EvidenceStatus.UNSUPPORTED

    # Valid complete cluster span [13, 18) for repeated 'cafe\u0301' preserves exact occurrence offsets
    second_start = request.rfind("cafe\u0301")
    valid_second = RequirementItem(
        id="req-cafe-ok",
        title="Cafe Menu",
        description="Complete NFD grapheme cluster.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="cafe\u0301",
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="cafe\u0301",
                start_offset=second_start,
                end_offset=second_start + len("cafe\u0301"),
                verification_status=EvidenceStatus.VERIFIED,
            )
        ],
    )
    res_valid = verify_reclassification(request, valid_second, RequirementStatus.CONFIRMED)
    assert res_valid.status == RequirementStatus.CONFIRMED
    assert res_valid.evidence_status == EvidenceStatus.VERIFIED
    assert [(ev.start_offset, ev.end_offset, ev.quote) for ev in res_valid.evidence_items] == [
        (second_start, second_start + len("cafe\u0301"), "cafe\u0301")
    ]


def test_verify_candidate_evidence_across_sources_enforces_strict_source_isolation() -> None:
    """Clarification quotes never falsely match original_request and track source-specific spans."""
    original = "Deliver in 5 days with UPI support. Accept UPI."
    clarification = "Update: Deliver in 5 days using online payments only. Deploy on AWS."
    sources = {
        EvidenceSourceId.ORIGINAL_REQUEST.value: original,
        EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value: clarification,
    }

    # Misattributed clarification quote tagged original_request fails cleanly
    wrong_source_items, wrong_reasons = verify_candidate_evidence_across_sources(
        sources,
        [(EvidenceSourceId.ORIGINAL_REQUEST.value, "Deploy on AWS")],
    )
    assert wrong_source_items == []
    assert wrong_reasons == ["Supporting quotation could not be verified in the original request."]

    # Non-active provenance and unknown source IDs cannot be forged by extraction candidates
    invalid_items, invalid_reasons = verify_candidate_evidence_across_sources(
        sources,
        [
            (EvidenceSourceId.PREVIOUS_ACCEPTED_STAGE.value, "Deploy on AWS"),
            ("chat_archive", "Deploy on AWS"),
        ],
    )
    assert invalid_items == []
    assert len(invalid_reasons) == 2

    # Same phrase occurring at different offsets in both sources resolves independently per source
    multi_items, multi_reasons = verify_candidate_evidence_across_sources(
        sources,
        [
            (EvidenceSourceId.ORIGINAL_REQUEST.value, "Deliver in 5 days"),
            (EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value, "Deliver in 5 days"),
            (EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value, "Deploy on AWS"),
        ],
    )
    assert multi_reasons == []
    assert len(multi_items) == 3
    assert multi_items[0].source_id == EvidenceSourceId.ORIGINAL_REQUEST
    assert original[multi_items[0].start_offset : multi_items[0].end_offset] == "Deliver in 5 days"
    assert multi_items[1].source_id == EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE
    assert clarification[multi_items[1].start_offset : multi_items[1].end_offset] == "Deliver in 5 days"
    assert multi_items[0].start_offset != multi_items[1].start_offset
    assert multi_items[2].source_id == EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE
    assert clarification[multi_items[2].start_offset : multi_items[2].end_offset] == "Deploy on AWS"


def test_reclassification_preserves_change_status_and_valid_previous_accepted_stage() -> None:
    """Reclassification keeps change_status across all paths and preserves valid Stage-2 provenance."""
    original = "Build an ecommerce web portal."
    latest = "No new hosting change."
    active_sources = {
        EvidenceSourceId.ORIGINAL_REQUEST.value: original,
        EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE.value: latest,
    }
    valid_prev = EvidenceItem(
        source_id=EvidenceSourceId.PREVIOUS_ACCEPTED_STAGE,
        quote="Host on AWS Mumbai",
        start_offset=12,
        end_offset=30,
        verification_status=EvidenceStatus.VERIFIED,
    )
    carried_item = RequirementItem(
        id="req-host-prev",
        title="AWS Hosting",
        description="Deploy app on AWS Mumbai.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="Host on AWS Mumbai",
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[valid_prev],
        change_status=RequirementChangeStatus.CHANGED,
    )

    confirmed = verify_reclassification(
        original, carried_item, RequirementStatus.CONFIRMED, sources=active_sources
    )
    assert confirmed.status == RequirementStatus.CONFIRMED
    assert confirmed.change_status == RequirementChangeStatus.CHANGED
    assert confirmed.evidence_items == [valid_prev]

    unclear_verified = verify_reclassification(
        original, confirmed, RequirementStatus.UNCLEAR, sources=active_sources
    )
    assert unclear_verified.change_status == RequirementChangeStatus.CHANGED

    missing_item = verify_reclassification(
        original, confirmed, RequirementStatus.MISSING, sources=active_sources
    )
    assert missing_item.status == RequirementStatus.MISSING
    assert missing_item.change_status == RequirementChangeStatus.CHANGED
    assert missing_item.evidence_items == []

    # Invalid PREVIOUS_ACCEPTED_STAGE offsets or unsupported quote fail confirmation cleanly
    tampered_item = RequirementItem(
        id="req-host-bad",
        title="Tampered span",
        description="Mismatched span length.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="Host on AWS",
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.PREVIOUS_ACCEPTED_STAGE,
                quote="Host on AWS",
                start_offset=0,
                end_offset=99,
                verification_status=EvidenceStatus.VERIFIED,
            )
        ],
        change_status=RequirementChangeStatus.NEW,
    )
    with pytest.raises(ValueError, match="Unsupported or unverified evidence"):
        verify_reclassification(
            original, tampered_item, RequirementStatus.CONFIRMED, sources=active_sources
        )
    unclear_unsupported = verify_reclassification(
        original, tampered_item, RequirementStatus.UNCLEAR, sources=active_sources
    )
    assert unclear_unsupported.evidence_status == EvidenceStatus.UNSUPPORTED
    assert unclear_unsupported.change_status == RequirementChangeStatus.NEW


def test_chocolate_compound_requirement_decomposes_into_confirmed_and_unclear_subfacets() -> None:
    """Client A Chocolate compound design requirement splits into CONFIRMED responsive + 3 UNCLEAR subfacets with exact offsets."""
    original = (
        "The website should work properly on mobile phones and desktops. "
        "We want a simple, attractive design that reflects our chocolate brand."
    )

    candidate_variants = [
        ExtractedRequirementCandidate(
            id="req-brand-design",
            title="Responsive Design and Brand Aesthetic",
            description="Responsive website with simple attractive chocolate brand aesthetic.",
            proposed_status=RequirementStatus.CONFIRMED,
            evidence_quote=original,
            category="design_ux",
        ),
        ExtractedRequirementCandidate(
            id="req-brand-design",
            title="Responsive Design and Brand Aesthetic",
            description="Responsive website with simple attractive chocolate brand aesthetic.",
            proposed_status=RequirementStatus.UNCLEAR,
            evidence_quotes=[
                "The website should work properly on mobile phones and desktops.",
                "We want a simple, attractive design that reflects our chocolate brand.",
            ],
            category="design_ux",
        ),
    ]

    for candidate in candidate_variants:
        outcome = verify_requirements(original, [candidate])
        by_subfacet = {req.subfacet_key: req for req in outcome.requirements}
        assert set(by_subfacet.keys()) == {
            "responsive_support",
            "design_simplicity",
            "visual_aesthetic",
            "brand_guidelines",
        }
        assert all(req.parent_requirement_id == "req-brand-design" for req in outcome.requirements)

        resp = by_subfacet["responsive_support"]
        assert resp.status == RequirementStatus.CONFIRMED
        assert resp.evidence_status == EvidenceStatus.VERIFIED
        assert resp.evidence_quote == "work properly on mobile phones and desktops"
        assert (
            original[resp.evidence_items[0].start_offset : resp.evidence_items[0].end_offset]
            == resp.evidence_quote
        )

        simple = by_subfacet["design_simplicity"]
        assert simple.status == RequirementStatus.UNCLEAR
        assert simple.evidence_status == EvidenceStatus.VERIFIED
        assert simple.evidence_quote == "simple"
        assert (
            original[simple.evidence_items[0].start_offset : simple.evidence_items[0].end_offset]
            == "simple"
        )

        aesthetic = by_subfacet["visual_aesthetic"]
        assert aesthetic.status == RequirementStatus.UNCLEAR
        assert aesthetic.evidence_status == EvidenceStatus.VERIFIED
        assert aesthetic.evidence_quote == "attractive design"
        assert (
            original[
                aesthetic.evidence_items[0].start_offset : aesthetic.evidence_items[0].end_offset
            ]
            == "attractive design"
        )

        brand = by_subfacet["brand_guidelines"]
        assert brand.status == RequirementStatus.UNCLEAR
        assert brand.evidence_status == EvidenceStatus.VERIFIED
        assert brand.title == "Chocolate brand identity and guidelines"
        assert brand.evidence_quote == "reflects our chocolate brand"
        assert (
            original[brand.evidence_items[0].start_offset : brand.evidence_items[0].end_offset]
            == "reflects our chocolate brand"
        )

        # Every subfacet keeps independent non-overlapping span offsets in original text.
        spans = [
            (req.evidence_items[0].start_offset, req.evidence_items[0].end_offset)
            for req in outcome.requirements
        ]
        assert len(set(spans)) == 4


def test_subjective_design_claim_not_confirmed_while_concrete_ui_specs_stay_confirmed() -> None:
    """Standalone subjective aesthetic claims downgrade to UNCLEAR while concrete UI specs stay CONFIRMED."""
    original = (
        "We want a sleek, modern visual design for our site. "
        "Support WCAG 2.1 AA accessibility with keyboard navigation. "
        "Provide a dark mode toggle using brand hex #4B2E2B. "
        "Follow our attached Figma design guidelines PDF."
    )
    outcome = verify_requirements(
        original,
        [
            ExtractedRequirementCandidate(
                id="req-vague-ui",
                title="Visual design aesthetic",
                description="Sleek and modern visual design.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="sleek, modern visual design",
                category="design_ux",
            ),
            ExtractedRequirementCandidate(
                id="req-wcag",
                title="WCAG Accessibility",
                description="Support WCAG 2.1 AA accessibility with keyboard navigation.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="Support WCAG 2.1 AA accessibility with keyboard navigation.",
                category="design_ux",
            ),
            ExtractedRequirementCandidate(
                id="req-dark-hex",
                title="Dark mode palette",
                description="Provide dark mode toggle using #4B2E2B.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="Provide a dark mode toggle using brand hex #4B2E2B.",
                category="design_ux",
            ),
            ExtractedRequirementCandidate(
                id="req-figma",
                title="Figma Design Handoff",
                description="Implement from attached Figma design guidelines PDF.",
                proposed_status=RequirementStatus.CONFIRMED,
                evidence_quote="Follow our attached Figma design guidelines PDF.",
                category="design_ux",
            ),
        ],
    )
    by_id = {req.id: req for req in outcome.requirements}

    assert by_id["req-vague-ui"].status == RequirementStatus.UNCLEAR
    assert by_id["req-vague-ui"].evidence_status == EvidenceStatus.VERIFIED
    assert by_id["req-vague-ui"].evidence_quote == "sleek, modern visual design"
    assert any("subjective design" in w.lower() for w in outcome.warnings)

    for concrete_id in ("req-wcag", "req-dark-hex", "req-figma"):
        assert by_id[concrete_id].status == RequirementStatus.CONFIRMED
        assert by_id[concrete_id].evidence_status == EvidenceStatus.VERIFIED


def test_reclassification_preserves_subfacet_traceability_and_ownership() -> None:
    """verify_reclassification retains parent_requirement_id, subfacet_key, and decision_owner."""
    from app.schemas import DecisionOwner

    original = "The website should work properly on mobile phones and desktops."
    ev = EvidenceItem(
        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
        quote="mobile phones and desktops",
        start_offset=35,
        end_offset=60,
        verification_status=EvidenceStatus.VERIFIED,
    )
    item = RequirementItem(
        id="req-1-sub",
        title="Responsive mobile and desktop support",
        description="Cross-device support.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="mobile phones and desktops",
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[ev],
        decision_owner=DecisionOwner.CLIENT,
        parent_requirement_id="req-1",
        subfacet_key="responsive_support",
    )
    confirmed = verify_reclassification(original, item, RequirementStatus.CONFIRMED)
    assert confirmed.decision_owner == DecisionOwner.CLIENT
    assert confirmed.parent_requirement_id == "req-1"
    assert confirmed.subfacet_key == "responsive_support"
