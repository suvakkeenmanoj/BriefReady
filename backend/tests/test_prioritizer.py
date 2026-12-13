"""Unit tests for M2 deterministic impact-based decision prioritisation (prioritizer.py)."""

from app.schemas import (
    ClarificationQuestion,
    ConflictItem,
    ConflictRelationship,
    ConflictResolutionStatus,
    EvidenceItem,
    EvidenceSourceId,
    EvidenceStatus,
    ImpactLevel,
    RequirementItem,
    RequirementStatus,
)
from app.services.completeness import build_project_context_profile
from app.services.prioritizer import (
    HIGH_PRIORITY_THRESHOLD,
    MEDIUM_PRIORITY_THRESHOLD,
    prioritize_decisions,
)


def _missing(req_id: str, title: str, description: str) -> RequirementItem:
    return RequirementItem(
        id=req_id,
        title=title,
        description=description,
        status=RequirementStatus.MISSING,
        evidence_quote=None,
        evidence_status=EvidenceStatus.NOT_APPLICABLE,
    )


def _unclear(req_id: str, title: str, description: str, quote: str) -> RequirementItem:
    return RequirementItem(
        id=req_id,
        title=title,
        description=description,
        status=RequirementStatus.UNCLEAR,
        evidence_quote=quote,
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote=quote,
                start_offset=0,
                end_offset=len(quote),
                verification_status=EvidenceStatus.VERIFIED,
            )
        ],
    )


def _confirmed(req_id: str, title: str, description: str, quote: str) -> RequirementItem:
    return RequirementItem(
        id=req_id,
        title=title,
        description=description,
        status=RequirementStatus.CONFIRMED,
        evidence_quote=quote,
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote=quote,
                start_offset=0,
                end_offset=len(quote),
                verification_status=EvidenceStatus.VERIFIED,
            )
        ],
    )


def _question(
    q_id: str,
    target_id: str,
    status: RequirementStatus,
    text: str,
    *,
    conflict_id: str | None = None,
) -> ClarificationQuestion:
    return ClarificationQuestion(
        id=q_id,
        question=text,
        target_item_id=target_id,
        target_status=status,  # type: ignore[arg-type]
        linked_conflict_id=conflict_id,
    )


def test_prioritiser_separates_high_medium_low_and_excludes_confirmed() -> None:
    """Budget/payments/deadline score HIGH, admin permissions score MEDIUM, visual colour scores LOW, and CONFIRMED is excluded."""
    original = (
        "Build an e-commerce store for handmade candles with a modern purple button colour aesthetic."
    )
    req_catalog = _confirmed(
        "req-catalog",
        "Product Catalog",
        "Display handmade candles catalog.",
        "handmade candles",
    )
    req_color = _unclear(
        "req-color",
        "Button colour preference",
        "Clarify primary purple button colour palette and visual style.",
        "modern purple button colour aesthetic",
    )
    req_roles = _missing(
        "req-roles",
        "Administrator Permissions",
        "Admin and staff permission levels are not specified.",
    )
    req_budget = _missing(
        "req-budget",
        "Total project budget",
        "Target project budget has not been provided.",
    )
    req_pay = _missing(
        "req-pay",
        "Payment gateway and methods",
        "Accepted checkout payment methods and gateway are unspecified.",
    )
    req_deadline = _missing(
        "req-deadline",
        "Launch deadline",
        "Target launch deadline is unspecified.",
    )
    questions = [
        _question("q-color", "req-color", RequirementStatus.UNCLEAR, "Which button colour shades do you prefer?"),
        _question("q-roles", "req-roles", RequirementStatus.MISSING, "Which administrator permissions are required?"),
        _question("q-budget", "req-budget", RequirementStatus.MISSING, "What is your target budget?"),
        _question("q-pay", "req-pay", RequirementStatus.MISSING, "Which payment gateway should checkout support?"),
        _question("q-deadline", "req-deadline", RequirementStatus.MISSING, "What is your target launch deadline?"),
    ]
    categories = {
        "req-catalog": "functional_scope",
        "req-color": "design_ux",
        "req-roles": "users_roles",
        "req-budget": "budget",
        "req-pay": "payments",
        "req-deadline": "timeline_constraints",
    }

    outcome = prioritize_decisions(
        original,
        [req_catalog, req_color, req_roles, req_budget, req_pay, req_deadline],
        questions,
        [],
        category_by_id=categories,
    )

    by_req_id = {d.related_requirement_id: d for d in outcome.prioritized_decisions}
    assert "req-catalog" not in by_req_id
    req_out_by_id = {r.id: r for r in outcome.requirements}
    assert req_out_by_id["req-catalog"].impact_level is None
    assert req_out_by_id["req-catalog"].impact_reason is None
    assert req_out_by_id["req-catalog"].risk_if_unresolved is None

    assert by_req_id["req-pay"].priority == ImpactLevel.HIGH
    assert by_req_id["req-budget"].priority == ImpactLevel.HIGH
    assert by_req_id["req-deadline"].priority == ImpactLevel.HIGH
    assert by_req_id["req-roles"].priority == ImpactLevel.MEDIUM
    assert by_req_id["req-color"].priority == ImpactLevel.LOW

    assert by_req_id["req-pay"].score >= HIGH_PRIORITY_THRESHOLD
    assert MEDIUM_PRIORITY_THRESHOLD <= by_req_id["req-roles"].score < HIGH_PRIORITY_THRESHOLD
    assert by_req_id["req-color"].score < MEDIUM_PRIORITY_THRESHOLD

    for decision in outcome.prioritized_decisions:
        assert decision.reason.strip()
        assert decision.risk_if_unresolved.strip()
        assert decision.linked_question_id is not None

    # HIGH questions precede MEDIUM, which precede LOW
    q_levels = [q.impact_level for q in outcome.clarification_questions]
    assert q_levels[:3] == [ImpactLevel.HIGH, ImpactLevel.HIGH, ImpactLevel.HIGH]
    assert q_levels[3] == ImpactLevel.MEDIUM
    assert q_levels[4] == ImpactLevel.LOW


def test_contextual_escalation_for_accessibility_and_healthcare_compliance() -> None:
    """Accessibility UI rules and healthcare/HIPAA compliance elevate decisions to HIGH contextually."""
    civic_request = (
        "Build a public government benefit portal supporting screen readers and WCAG AA accessibility."
    )
    req_a11y = _unclear(
        "req-a11y",
        "Screen reader and WCAG accessibility targets",
        "Clarify WCAG conformance level and assistive screen reader testing criteria.",
        "screen readers and WCAG AA accessibility",
    )
    req_theme = _unclear(
        "req-theme",
        "Header accent colour",
        "Clarify preferred neutral header button colour.",
        "neutral accent",
    )
    civic_outcome = prioritize_decisions(
        civic_request,
        [req_a11y, req_theme],
        [
            _question("q-a11y", "req-a11y", RequirementStatus.UNCLEAR, "Which WCAG version and assistive checks apply?"),
            _question("q-theme", "req-theme", RequirementStatus.UNCLEAR, "What header accent colour do you prefer?"),
        ],
        [],
        category_by_id={"req-a11y": "design_ux", "req-theme": "design_ux"},
    )
    civic_by_req = {d.related_requirement_id: d for d in civic_outcome.prioritized_decisions}
    assert civic_by_req["req-a11y"].priority == ImpactLevel.HIGH
    assert civic_by_req["req-theme"].priority == ImpactLevel.LOW

    clinic_request = "Build a healthcare patient portal storing medical records under HIPAA rules."
    req_sec = _missing(
        "req-sec",
        "Patient privacy and HIPAA retention",
        "Patient consent records, audit logs, and HIPAA compliance controls are unspecified.",
    )
    req_rbac = _missing(
        "req-rbac",
        "Doctor vs patient RBAC permissions",
        "Role-based permissions for patient records and doctor access are undefined.",
    )
    clinic_profile = build_project_context_profile(clinic_request, [req_sec, req_rbac])
    assert clinic_profile.regulated_compliance is True
    clinic_outcome = prioritize_decisions(
        clinic_request,
        [req_sec, req_rbac],
        [
            _question("q-sec", "req-sec", RequirementStatus.MISSING, "What HIPAA consent and retention rules apply?"),
            _question("q-rbac", "req-rbac", RequirementStatus.MISSING, "What doctor vs patient RBAC rules apply?"),
        ],
        [],
        context_profile=clinic_profile,
        category_by_id={"req-sec": "security_privacy", "req-rbac": "users_roles"},
    )
    clinic_by_req = {d.related_requirement_id: d for d in clinic_outcome.prioritized_decisions}
    assert clinic_by_req["req-sec"].priority == ImpactLevel.HIGH
    assert clinic_by_req["req-rbac"].priority == ImpactLevel.HIGH


def test_dependency_coupling_and_deterministic_tie_breaking() -> None:
    """Coupled unresolved scope/roles add dependency notes; priority ties stay deterministic across input orderings."""
    req_text = "Build a web app with ambiguous workflows and undefined permissions."
    req_scope = _unclear("req-scope", "Core functional workflows", "Core app workflows need definition.", "ambiguous workflows")
    req_roles = _missing("req-roles", "Users and roles", "User permissions are undefined.")
    req_sec = _missing("req-sec", "Security policy", "Privacy and access policies are undefined.")
    req_t1 = _missing("req-budget", "Total budget", "Target budget missing.")
    req_t2 = _missing("req-deadline", "Launch deadline", "Target launch date missing.")
    qs = [
        _question("q-1", "req-roles", RequirementStatus.MISSING, "Which roles exist?"),
        _question("q-2", "req-sec", RequirementStatus.MISSING, "What privacy policy applies?"),
        _question("q-3", "req-deadline", RequirementStatus.MISSING, "When must this launch?"),
        _question("q-4", "req-budget", RequirementStatus.MISSING, "What is the budget?"),
        _question("q-5", "req-scope", RequirementStatus.UNCLEAR, "Which core workflows belong in v1?"),
    ]

    forward = prioritize_decisions(
        req_text,
        [req_scope, req_roles, req_sec, req_t1, req_t2],
        qs,
        [],
    )
    reversed_order = prioritize_decisions(
        req_text,
        [req_t2, req_t1, req_sec, req_roles, req_scope],
        list(reversed(qs)),
        [],
    )

    assert [d.decision_id for d in forward.prioritized_decisions] == [
        d.decision_id for d in reversed_order.prioritized_decisions
    ]
    assert [d.rank for d in forward.prioritized_decisions] == [1, 2, 3, 4, 5]

    by_id = {d.related_requirement_id: d for d in forward.prioritized_decisions}
    assert any("roles" in note.lower() for note in by_id["req-sec"].dependency_notes)
    assert any("scope" in note.lower() for note in by_id["req-budget"].dependency_notes)


def test_sparse_metadata_conflict_deduplication_conditional_overlap_and_out_of_scope_cap() -> None:
    """Missing category metadata degrades gracefully, conflicts deduplicate siblings safely, and out-of-scope stays LOW."""
    text = (
        "Build a catalog. "
        "Shipping is free for premium members. "
        "Shipping costs 50 below 2000. "
        "We may consider adding Google Analytics later, not part of the current scope."
    )
    req_conf_a = _confirmed("req-a", "Premium shipping", "Free shipping for premium members.", "Shipping is free for premium members.")
    req_conf_b = _confirmed("req-b", "Base shipping", "Fee below threshold.", "Shipping costs 50 below 2000.")
    req_synth_review = RequirementItem(
        id="req-conflict-conf-ship",
        title="Conflict Review: Premium vs Threshold Shipping",
        description="Clarify rule stacking between premium exemption and order threshold.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="Shipping is free for premium members.",
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Shipping is free for premium members.",
                start_offset=17,
                end_offset=53,
                verification_status=EvidenceStatus.VERIFIED,
            )
        ],
        evidence_note="Conflict review item generated for CONDITIONAL_OVERLAP (conf-ship).",
    )
    req_deferred = _unclear(
        "req-ga",
        "Future Google Analytics",
        "Deferred analytics outside Phase 1 scope.",
        "We may consider adding Google Analytics later, not part of the current scope.",
    )
    conflict = ConflictItem(
        conflict_id="conf-ship",
        title="Premium vs Threshold Shipping",
        involved_requirement_ids=["req-a", "req-b"],
        relationship=ConflictRelationship.CONDITIONAL_OVERLAP,
        explanation="Conditional overlap between premium status and threshold fee.",
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Shipping is free for premium members.",
                start_offset=17,
                end_offset=53,
                verification_status=EvidenceStatus.VERIFIED,
            ),
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Shipping costs 50 below 2000.",
                start_offset=54,
                end_offset=83,
                verification_status=EvidenceStatus.VERIFIED,
            ),
        ],
        resolution_status=ConflictResolutionStatus.NEEDS_REVIEW,
        linked_question_id="q-conf",
    )
    resolved_conflict = ConflictItem(
        conflict_id="conf-resolved",
        title="Already settled policy",
        involved_requirement_ids=["req-a"],
        relationship=ConflictRelationship.POSSIBLE_CONFLICT,
        explanation="Resolved earlier.",
        evidence_items=list(conflict.evidence_items),
        resolution_status=ConflictResolutionStatus.RESOLVED,
        linked_question_id=None,
    )
    q_conf = _question(
        "q-conf",
        "req-conflict-conf-ship",
        RequirementStatus.UNCLEAR,
        "How do premium and threshold shipping rules interact?",
        conflict_id="conf-ship",
    )

    outcome = prioritize_decisions(
        text,
        [req_conf_a, req_conf_b, req_synth_review, req_deferred],
        [q_conf],
        [conflict, resolved_conflict],
        category_by_id=None,
    )

    decision_ids = [d.decision_id for d in outcome.prioritized_decisions]
    assert "prio-conf-ship" in decision_ids
    assert "prio-conf-resolved" not in decision_ids
    assert "prio-req-conflict-conf-ship" not in decision_ids

    conf_decision = next(d for d in outcome.prioritized_decisions if d.decision_id == "prio-conf-ship")
    assert conf_decision.related_requirement_id == "req-conflict-conf-ship"
    assert conf_decision.linked_question_id == "q-conf"

    out_reqs = {r.id: r for r in outcome.requirements}
    assert out_reqs["req-ga"].impact_level == ImpactLevel.LOW
    assert out_reqs["req-ga"].is_future_phase is True
    assert "req-ga" not in {d.related_requirement_id for d in outcome.prioritized_decisions}
    assert out_reqs["req-a"].impact_level is None
    assert out_reqs["req-b"].impact_level is None


def test_prioritizer_retains_developer_decisions_and_client_conflicts_with_owner_metadata() -> None:
    """Wave 2: DEVELOPER items keep numeric scoring & decision_owner metadata while tech conflicts stay CLIENT-owned."""
    from app.schemas import DecisionOwner

    text = "Build a booking portal. Must use PostgreSQL for data. Actually switch database to MongoDB."
    req_db_gap = _missing(
        "req-db-arch",
        "Database Architecture",
        "Internal database index and replication architecture.",
    )
    req_pg = RequirementItem(
        id="req-pg",
        title="PostgreSQL requirement",
        description="Client asks for PostgreSQL.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="Must use PostgreSQL for data",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    req_mongo = RequirementItem(
        id="req-mongo",
        title="MongoDB requirement",
        description="Client asks for MongoDB.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="Actually switch database to MongoDB",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    conflict = ConflictItem(
        conflict_id="conf-db",
        title="PostgreSQL vs MongoDB preference",
        involved_requirement_ids=["req-pg", "req-mongo"],
        relationship=ConflictRelationship.CONTRADICTION,
        explanation="Client stated incompatible database engines.",
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Must use PostgreSQL for data",
                start_offset=24,
                end_offset=52,
                verification_status=EvidenceStatus.VERIFIED,
            ),
            EvidenceItem(
                source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                quote="Actually switch database to MongoDB",
                start_offset=54,
                end_offset=89,
                verification_status=EvidenceStatus.VERIFIED,
            ),
        ],
        resolution_status=ConflictResolutionStatus.UNRESOLVED,
        linked_question_id="q-conf-db",
    )
    q_conf = _question(
        "q-conf-db",
        "req-pg",
        RequirementStatus.UNCLEAR,
        "Which database should be used: PostgreSQL or MongoDB?",
        conflict_id="conf-db",
    )

    outcome = prioritize_decisions(
        text,
        [req_db_gap, req_pg, req_mongo],
        [q_conf],
        [conflict],
    )
    by_id = {d.decision_id: d for d in outcome.prioritized_decisions}
    assert by_id["prio-conf-db"].decision_owner == DecisionOwner.CLIENT
    assert by_id["prio-conf-db"].linked_question_id == "q-conf-db"
    assert by_id["prio-req-db-arch"].decision_owner == DecisionOwner.DEVELOPER
    assert by_id["prio-req-db-arch"].linked_question_id is None
    assert by_id["prio-req-db-arch"].score >= 0


def test_performance_risk_explanations_are_domain_aware_without_visual_styling_leak() -> None:
    """Unclear performance requirements get domain-grounded operational risks across domains, never visual styling boilerplate."""
    scenarios = [
        (
            "manufacturing",
            "Build an internal manufacturing shop-floor operations dashboard for plant operators and supervisors to monitor work orders.",
            "production delays",
            {"visual", "aesthetic", "styling", "e-commerce", "storefront"},
        ),
        (
            "healthcare",
            "Build a clinic patient scheduling and intake workflow portal for clinicians and receptionists.",
            "delayed patient workflows",
            {"visual", "aesthetic", "styling", "e-commerce", "storefront"},
        ),
        (
            "ecommerce",
            "Build an online store selling handmade ceramic mugs with customer checkout and UPI payments.",
            "slower shopping",
            {"visual", "aesthetic", "styling", "production delays"},
        ),
        (
            "education",
            "Build a university learning portal for students to submit assignments and instructors to grade courses.",
            "disrupted learning",
            {"visual", "aesthetic", "styling", "e-commerce", "storefront"},
        ),
        (
            "general_low_conf",
            "Build a web tool where team members upload quarterly status notes.",
            "sluggish workflows",
            {"visual", "aesthetic", "styling", "e-commerce", "storefront", "manufacturing"},
        ),
    ]

    for label, prompt, expected_risk_sub, forbidden_terms in scenarios:
        perf_req = _unclear(
            "req-perf",
            "System Performance and Responsiveness",
            "Clarify speed, latency, and load targets under normal and peak usage.",
            "work orders" if "work orders" in prompt else prompt[:25],
        )
        q_perf = _question(
            "q-perf",
            "req-perf",
            RequirementStatus.UNCLEAR,
            "What response-time target is required under peak usage?",
        )
        # Deliberately pass category='design_ux' to ensure line 311 bug cannot force visual styling boilerplate.
        profile = build_project_context_profile(prompt, [perf_req], {"req-perf": "design_ux"})
        out = prioritize_decisions(
            prompt,
            [perf_req],
            [q_perf],
            [],
            context_profile=profile,
            category_by_id={"req-perf": "design_ux"},
        )
        decision = out.prioritized_decisions[0]
        combined_text = f"{decision.reason} {decision.risk_if_unresolved}".casefold()
        assert expected_risk_sub in decision.risk_if_unresolved.casefold(), (label, combined_text)
        for bad in forbidden_terms:
            assert bad not in combined_text, (label, bad, combined_text)
