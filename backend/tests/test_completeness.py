"""Tests for the hybrid Software Project Completeness Framework."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.schemas import (
    AnalysisRequest,
    EvidenceItem,
    EvidenceSourceId,
    EvidenceStatus,
    RequirementItem,
    RequirementStatus,
)
from app.services.analyzer import analyze_client_request
from app.services.brief_builder import build_clarification_questions
from app.services.completeness import (
    COMPLETENESS_DIMENSIONS,
    evaluate_completeness,
    infer_requirement_dimension,
    infer_requirement_subfacet,
)
from app.services.evidence_verifier import verify_reclassification
from app.services.gemini_client import GeminiRequirementExtractor


def _make_extractor(payload_dict: dict) -> GeminiRequirementExtractor:
    async def fake_generate(**_):
        return SimpleNamespace(text=json.dumps(payload_dict))

    fake_client = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(generate_content=fake_generate)
        )
    )
    settings = Settings(
        _env_file=None,
        gemini_api_key="dummy-key",
        gemini_model="gemini-3.5-flash",
    )
    return GeminiRequirementExtractor(settings, client_factory=lambda _: fake_client)


def test_chocolate_ecommerce_omitted_budget_and_delivery_are_discovered() -> None:
    """Chocolate e-commerce request omitting budget/delivery still surfaces MISSING gaps."""
    raw_request = (
        "  We want an online store to sell our handmade chocolates.\n"
        "Customers should browse flavors, add boxes to cart, and place orders.  "
    )
    gemini_payload = {
        "requirements": [
            {
                "id": "req-1",
                "title": "Chocolate flavor catalog",
                "description": "Customers browse chocolate flavors online.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "browse flavors",
                "category": "functional_scope",
            },
            {
                "id": "req-2",
                "title": "Cart and order placement",
                "description": "Customers add boxes to cart and place orders.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "add boxes to cart, and place orders",
                "category": "functional_scope",
            },
        ],
        "clarification_questions": [],
    }
    settings = Settings(_env_file=None, gemini_api_key="dummy", gemini_model="gemini-3.5-flash")

    result = asyncio.run(
        analyze_client_request(
            AnalysisRequest(client_request=raw_request),
            settings,
            extractor=_make_extractor(gemini_payload),
        )
    )

    assert result.original_request == raw_request

    by_id = {req.id: req for req in result.requirements}
    assert "req-gap-budget" in by_id
    assert "req-gap-payments" in by_id
    assert "req-gap-delivery_fulfillment" in by_id

    for gap_id in ("req-gap-budget", "req-gap-payments", "req-gap-delivery_fulfillment"):
        gap = by_id[gap_id]
        assert gap.status == RequirementStatus.MISSING
        assert gap.evidence_quote is None
        assert gap.evidence_status == EvidenceStatus.NOT_APPLICABLE

    # Synthetic items must never enter confirmed_scope or deliverables
    deliverable_sources = {d.source_requirement_id for d in result.project_brief.deliverables}
    assert deliverable_sources == {"req-1", "req-2"}
    assert "Total project budget" not in " ".join(result.project_brief.confirmed_scope)
    assert any("Total project budget" in item for item in result.project_brief.unresolved_decisions)

    question_targets = {q.target_item_id for q in result.clarification_questions}
    assert {"req-gap-budget", "req-gap-payments", "req-gap-delivery_fulfillment"}.issubset(
        question_targets
    )


def test_explicit_budget_timeline_and_payments_do_not_create_duplicate_questions() -> None:
    """Explicitly specified budget, timeline, and payment methods produce no duplicate gaps."""
    request = (
        "Build an online store for our handmade chocolates. "
        "Total budget is ₹1,20,000, launch within 6 weeks, and accept UPI and Razorpay payments."
    )
    verified = [
        RequirementItem(
            id="req-1",
            title="Total budget",
            description="Client set total budget at ₹1,20,000.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Total budget is ₹1,20,000",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-2",
            title="Launch timeline",
            description="Target launch within 6 weeks.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="launch within 6 weeks",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-3",
            title="Payment methods",
            description="Accept UPI and Razorpay payments.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="accept UPI and Razorpay payments",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
    ]

    outcome = evaluate_completeness(request, verified)
    ids = {item.id for item in outcome.requirements}

    assert "req-gap-budget" not in ids
    assert "req-gap-timeline_constraints" not in ids
    assert "req-gap-payments" not in ids

    # Also verify concrete values in original_request suppress duplicates even if verified list is minimal
    minimal_outcome = evaluate_completeness(
        request,
        [
            RequirementItem(
                id="req-store",
                title="Chocolate online store",
                description="Store for chocolates.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="online store for our handmade chocolates",
                evidence_status=EvidenceStatus.VERIFIED,
            )
        ],
    )
    minimal_ids = {item.id for item in minimal_outcome.requirements}
    assert "req-gap-budget" not in minimal_ids
    assert "req-gap-timeline_constraints" not in minimal_ids
    assert "req-gap-payments" not in minimal_ids


def test_vague_budget_statement_still_requires_budget_clarification() -> None:
    """Vague terms like 'affordable' never suppress budget clarification."""
    request = "We want an affordable online store for handmade chocolates."
    verified = [
        RequirementItem(
            id="req-1",
            title="Online chocolate store",
            description="E-commerce storefront for chocolates.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="online store for handmade chocolates",
            evidence_status=EvidenceStatus.VERIFIED,
        )
    ]

    outcome = evaluate_completeness(request, verified)
    ids = {item.id for item in outcome.requirements}
    assert "req-gap-budget" in ids
    assert "budget" in outcome.suggested_questions["req-gap-budget"][0].lower()


def test_hosting_explicitly_undecided_triggers_hosting_question() -> None:
    """Explicit indecision on hosting ('haven't decided on hosting') still ensures a hosting gap."""
    request = "Build a dental booking website. We haven't decided on hosting or a domain yet."
    verified = [
        RequirementItem(
            id="req-1",
            title="Dental booking website",
            description="Appointment booking site.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="dental booking website",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-bad-host",
            title="Hosting status",
            description="Client hasn't decided on hosting.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="haven't decided on hosting",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
    ]

    outcome = evaluate_completeness(request, verified)
    ids = {item.id for item in outcome.requirements}
    assert "req-gap-infrastructure_hosting" in ids


def test_internal_attendance_app_does_not_trigger_payments_or_delivery() -> None:
    """Internal employee attendance application omits irrelevant commerce/shipping gaps."""
    request = (
        "Build an internal attendance tracking app for our 30 office employees "
        "to check in each morning and deliver monthly attendance reports to HR."
    )
    verified = [
        RequirementItem(
            id="req-1",
            title="Employee check-in",
            description="Office employees check in and HR views monthly attendance reports.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="check in each morning",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-2",
            title="HR administrator access",
            description="HR managers view monthly reports.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="monthly attendance reports to HR",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
    ]

    outcome = evaluate_completeness(request, verified)
    ids = {item.id for item in outcome.requirements}

    assert "req-gap-payments" not in ids
    assert "req-gap-delivery_fulfillment" not in ids
    assert "req-gap-budget" in ids


def test_gemini_generated_missing_items_are_not_duplicated() -> None:
    """Dimensions already emitted by Gemini as MISSING or UNCLEAR are not duplicated."""
    request = "Build a booking website for our clinic."
    gemini_payload = {
        "requirements": [
            {
                "id": "req-1",
                "title": "Clinic booking website",
                "description": "Web booking flow.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "booking website for our clinic",
                "category": "functional_scope",
            },
            {
                "id": "req-2",
                "title": "Project budget",
                "description": "Budget was omitted.",
                "proposed_status": "MISSING",
                "evidence_quote": None,
                "category": "budget",
            },
        ],
        "clarification_questions": [
            {
                "id": "q-1",
                "question": "What is your estimated budget for the clinic booking website?",
                "target_item_id": "req-2",
            }
        ],
    }
    settings = Settings(_env_file=None, gemini_api_key="dummy", gemini_model="gemini-3.5-flash")

    result = asyncio.run(
        analyze_client_request(
            AnalysisRequest(client_request=request),
            settings,
            extractor=_make_extractor(gemini_payload),
        )
    )

    budget_items = [r for r in result.requirements if "budget" in r.title.lower()]
    assert len(budget_items) == 1
    assert budget_items[0].id == "req-2"


def test_synthetic_missing_items_cannot_be_reclassified_to_confirmed() -> None:
    """Synthetic MISSING items fail verification if reclassified to CONFIRMED."""
    request = "Build an online chocolate store with flavor catalog."
    outcome = evaluate_completeness(request, [])
    budget_item = next(item for item in outcome.requirements if item.id == "req-gap-budget")

    assert budget_item.status == RequirementStatus.MISSING
    assert budget_item.evidence_quote is None
    assert budget_item.evidence_status == EvidenceStatus.NOT_APPLICABLE

    with pytest.raises(ValueError, match="Unsupported or missing evidence"):
        verify_reclassification(request, budget_item, RequirementStatus.CONFIRMED)


def test_in_order_to_does_not_trigger_integrations_payments_or_delivery() -> None:
    """Ordinary phrase 'in order to' in an internal app must not trigger commerce checks."""
    request = "Build an internal attendance application in order to track staff hours."
    verified = [
        RequirementItem(
            id="req-1",
            title="Staff attendance tracking",
            description="Track employee attendance hours internally.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="attendance application in order to track staff hours",
            evidence_status=EvidenceStatus.VERIFIED,
        )
    ]

    outcome = evaluate_completeness(request, verified)
    ids = {item.id for item in outcome.requirements}

    assert "req-gap-integrations" not in ids
    assert "req-gap-payments" not in ids
    assert "req-gap-delivery_fulfillment" not in ids


def test_food_delivery_triggers_payments_and_fulfillment() -> None:
    """Food delivery platforms trigger both payment and delivery/fulfillment checks."""
    request = (
        "Build a food delivery platform and restaurant marketplace where customers order meals."
    )
    verified = [
        RequirementItem(
            id="req-1",
            title="Meal ordering",
            description="Customers order meals from restaurants.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="customers order meals",
            evidence_status=EvidenceStatus.VERIFIED,
        )
    ]

    outcome = evaluate_completeness(request, verified)
    ids = {item.id for item in outcome.requirements}

    assert "req-gap-payments" in ids
    assert "req-gap-delivery_fulfillment" in ids
    assert "meal orders" in outcome.suggested_questions["req-gap-delivery_fulfillment"][0].lower()


def test_saas_subscription_triggers_payments_and_integrations_without_cod() -> None:
    """SaaS subscription apps trigger payment gateway & integration checks without COD."""
    request = "Build a B2B SaaS subscription app with monthly subscription billing."
    verified = [
        RequirementItem(
            id="req-1",
            title="Monthly subscription billing",
            description="Recurring monthly subscription model.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="monthly subscription billing",
            evidence_status=EvidenceStatus.VERIFIED,
        )
    ]

    outcome = evaluate_completeness(request, verified)
    ids = {item.id for item in outcome.requirements}

    assert "req-gap-payments" in ids
    assert "req-gap-integrations" in ids
    assert "req-gap-delivery_fulfillment" not in ids
    payment_q = outcome.suggested_questions["req-gap-payments"][0]
    assert "cash on delivery" not in payment_q.lower()
    assert "billing cadence" in payment_q.lower()


def test_personal_portfolio_avoids_commerce_and_enterprise_security_questions() -> None:
    """Personal portfolios omit commerce/enterprise security and tailor CMS access wording."""
    request = "Build a personal portfolio website to showcase my photography projects and a contact form."
    verified = [
        RequirementItem(
            id="req-1",
            title="Photography gallery",
            description="Showcase photography projects.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="showcase my photography projects",
            evidence_status=EvidenceStatus.VERIFIED,
        )
    ]

    outcome = evaluate_completeness(request, verified)
    ids = {item.id for item in outcome.requirements}

    assert "req-gap-payments" not in ids
    assert "req-gap-delivery_fulfillment" not in ids
    assert "req-gap-integrations" not in ids
    assert "req-gap-security_privacy" not in ids
    assert "req-gap-users_roles" in ids
    roles_q = outcome.suggested_questions["req-gap-users_roles"][0].lower()
    assert "cms" in roles_q
    assert "staff" not in roles_q


def test_healthcare_appointment_scheduling_preserves_timeline_discovery() -> None:
    """Appointment scheduling and duration do not suppress project timeline discovery."""
    request = (
        "Build a healthcare appointment booking app for patients to schedule doctor visits "
        "with selectable appointment duration."
    )
    verified = [
        RequirementItem(
            id="req-1",
            title="Doctor appointment scheduling",
            description="Patients schedule doctor visits and pick appointment duration.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="schedule doctor visits",
            evidence_status=EvidenceStatus.VERIFIED,
        )
    ]

    outcome = evaluate_completeness(request, verified)
    ids = {item.id for item in outcome.requirements}

    assert "req-gap-timeline_constraints" in ids
    assert "req-gap-delivery_fulfillment" not in ids
    assert "hipaa" in outcome.suggested_questions["req-gap-security_privacy"][0].lower()


def test_product_price_filtering_does_not_suppress_budget_discovery() -> None:
    """Catalog price filters do not count as a resolved project budget."""
    request = "Build an online store where customers can filter chocolates by price."
    verified = [
        RequirementItem(
            id="req-1",
            title="Filter chocolates by price",
            description="Allow shoppers to filter chocolates by price.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="filter chocolates by price",
            evidence_status=EvidenceStatus.VERIFIED,
        )
    ]

    outcome = evaluate_completeness(request, verified)
    assert "req-gap-budget" in {item.id for item in outcome.requirements}


def test_registered_domain_alone_does_not_suppress_hosting_discovery() -> None:
    """Having a registered domain does not mean hosting is selected."""
    request = "Build a clinic website. Our domain is already registered."
    verified = [
        RequirementItem(
            id="req-1",
            title="Registered domain",
            description="Client already registered a domain.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="domain is already registered",
            evidence_status=EvidenceStatus.VERIFIED,
        )
    ]

    outcome = evaluate_completeness(
        request, verified, category_by_id={"req-1": "infrastructure_hosting"}
    )
    assert "req-gap-infrastructure_hosting" in {item.id for item in outcome.requirements}


def test_explicit_hosting_selection_suppresses_duplicate_hosting_question() -> None:
    """Explicit hosting choice suppresses redundant hosting questions."""
    request = "Build a clinic website and host on Vercel."
    verified = [
        RequirementItem(
            id="req-1",
            title="Vercel hosting",
            description="Deploy site on Vercel.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="host on Vercel",
            evidence_status=EvidenceStatus.VERIFIED,
        )
    ]

    outcome = evaluate_completeness(request, verified)
    assert "req-gap-infrastructure_hosting" not in {item.id for item in outcome.requirements}


def test_tentative_future_whatsapp_integration_remains_unresolved() -> None:
    """Tentative future integrations ('may add ... later') stay unresolved even if CONFIRMED."""
    request = "Build a dental appointment site. We may add WhatsApp notifications later."
    verified = [
        RequirementItem(
            id="req-1",
            title="WhatsApp notifications",
            description="Client may add WhatsApp notifications later.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="WhatsApp notifications",
            evidence_status=EvidenceStatus.VERIFIED,
        )
    ]

    outcome = evaluate_completeness(request, verified, category_by_id={"req-1": "integrations"})
    assert "req-gap-integrations" in {item.id for item in outcome.requirements}


def test_rupee_lakh_budget_suppresses_duplicate_and_affordable_does_not() -> None:
    """'Budget is ₹1 lakh.' suppresses budget gap; 'affordable solution' does not."""
    explicit_request = "Build an online store for chocolates. Budget is ₹1 lakh."
    explicit_outcome = evaluate_completeness(explicit_request, [])
    assert "req-gap-budget" not in {item.id for item in explicit_outcome.requirements}

    vague_request = "We need an affordable solution for our clinic website."
    vague_verified = [
        RequirementItem(
            id="req-1",
            title="Budget expectation",
            description="Client wants an affordable solution.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="affordable solution",
            evidence_status=EvidenceStatus.VERIFIED,
        )
    ]
    vague_outcome = evaluate_completeness(
        vague_request, vague_verified, category_by_id={"req-1": "budget"}
    )
    assert "req-gap-budget" in {item.id for item in vague_outcome.requirements}


def test_login_alone_does_not_establish_roles_and_permissions() -> None:
    """Mentioning login alone still triggers user-role and permission discovery."""
    request = "Build a customer portal where users can log in."
    verified = [
        RequirementItem(
            id="req-1",
            title="User login",
            description="Users can log in to the portal.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="users can log in",
            evidence_status=EvidenceStatus.VERIFIED,
        )
    ]

    outcome = evaluate_completeness(request, verified, category_by_id={"req-1": "users_roles"})
    assert "req-gap-users_roles" in {item.id for item in outcome.requirements}


def test_security_and_maintenance_questions_avoid_developer_implementation_boilerplate() -> None:
    """Clarification questions do not ask clients about HTTPS, hashing, or routine backups."""
    request = "Build an online chocolate store."
    outcome = evaluate_completeness(request, [])

    security_q = outcome.suggested_questions["req-gap-security_privacy"][0].lower()
    maintenance_q = outcome.suggested_questions["req-gap-maintenance_support"][0].lower()

    assert "https" not in security_q
    assert "hashing" not in security_q
    assert "backups" not in maintenance_q
    assert "catalog" not in maintenance_q


def test_admin_dashboard_alone_does_not_suppress_customer_role_discovery() -> None:
    """Admin dashboard alone must still trigger customer account vs. guest checkout discovery."""
    request = (
        "Build an online chocolate store where customers browse products and we need an "
        "admin dashboard to manage products and orders."
    )
    verified = [
        RequirementItem(
            id="req-1",
            title="Admin Dashboard for Product and Order Management",
            description="Admin dashboard to manage products and orders.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="admin dashboard to manage products and orders",
            evidence_status=EvidenceStatus.VERIFIED,
        )
    ]

    outcome = evaluate_completeness(
        request, verified, category_by_id={"req-1": "users_roles"}
    )
    ids = {item.id for item in outcome.requirements}
    assert "req-gap-users_roles" in ids
    role_q = outcome.suggested_questions["req-gap-users_roles"][0].lower()
    assert "registered accounts" in role_q or "customer accounts" in role_q
    assert "guest checkout" in role_q


def test_explicit_customer_accounts_guest_checkout_and_multi_role_models() -> None:
    """Complete role models suppress duplicate user-role gaps; partial access tailors questions."""
    # Complete: customer accounts + admin dashboard
    accounts_and_admin = (
        "Build an online store with customer accounts for order history and an admin dashboard."
    )
    outcome_accounts_admin = evaluate_completeness(
        accounts_and_admin,
        [
            RequirementItem(
                id="req-1",
                title="Customer accounts",
                description="Customers create customer accounts and view order history.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="customer accounts for order history",
                evidence_status=EvidenceStatus.VERIFIED,
            ),
            RequirementItem(
                id="req-2",
                title="Admin dashboard",
                description="Admin dashboard for store management.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="admin dashboard",
                evidence_status=EvidenceStatus.VERIFIED,
            ),
        ],
    )
    assert "req-gap-users_roles" not in {item.id for item in outcome_accounts_admin.requirements}

    # Customer accounts explicitly requested without admin: asks staff/admin, does not re-ask guest vs registered
    accounts_only = "Build an online store where customers create customer accounts to place orders."
    outcome_accounts_only = evaluate_completeness(accounts_only, [])
    if "req-gap-users_roles" in outcome_accounts_only.suggested_questions:
        q = outcome_accounts_only.suggested_questions["req-gap-users_roles"][0].lower()
        assert "staff or admin roles" in q
        assert "guest checkout" not in q

    # Complete: guest checkout + admin dashboard
    guest_and_admin = (
        "Build an online store with guest checkout so no registration is needed, plus an admin panel."
    )
    outcome_guest_admin = evaluate_completeness(guest_and_admin, [])
    assert "req-gap-users_roles" not in {item.id for item in outcome_guest_admin.requirements}

    # Guest checkout explicitly requested without admin: does not ask customer accounts vs guest checkout
    guest_only = "Build an online store where customers place orders via guest checkout."
    outcome_guest_only = evaluate_completeness(guest_only, [])
    if "req-gap-users_roles" in outcome_guest_only.suggested_questions:
        q = outcome_guest_only.suggested_questions["req-gap-users_roles"][0].lower()
        assert "staff or admin roles" in q

    # Multiple explicit operational roles suppress duplicate users_roles gap
    multi_role = (
        "Build an internal portal where employees submit leave requests, line managers approve "
        "them, and HR admins configure policies."
    )
    outcome_multi = evaluate_completeness(multi_role, [])
    assert "req-gap-users_roles" not in {item.id for item in outcome_multi.requirements}

    # Healthcare phrasing ("patients schedule doctor visits") must NOT count as multi-role access defined
    healthcare = (
        "Build a healthcare appointment app where patients can schedule doctor visits."
    )
    outcome_health = evaluate_completeness(healthcare, [])
    assert "req-gap-users_roles" in {item.id for item in outcome_health.requirements}


def test_personal_portfolio_users_roles_applicability() -> None:
    """Portfolio without content ownership asks CMS question; static/CMS portfolio suppresses it."""
    open_portfolio = "Create a personal portfolio website to showcase my projects."
    open_outcome = evaluate_completeness(open_portfolio, [])
    assert "req-gap-users_roles" in {item.id for item in open_outcome.requirements}
    open_q = open_outcome.suggested_questions["req-gap-users_roles"][0].lower()
    assert "cms" in open_q
    assert "rbac" not in open_q
    assert "staff" not in open_q

    static_portfolio = (
        "Create a personal portfolio static site managed in code to showcase my projects."
    )
    static_outcome = evaluate_completeness(static_portfolio, [])
    assert "req-gap-users_roles" not in {item.id for item in static_outcome.requirements}


def test_delivery_tracking_alone_does_not_suppress_delivery_logistics() -> None:
    """Delivery/order tracking must not suppress zones, fees, and delivery partner discovery."""
    request = (
        "We need a food ordering application. Customers should order meals and pay online. "
        "We want delivery tracking."
    )
    verified = [
        RequirementItem(
            id="req-1",
            title="Delivery Tracking Capability",
            description="Customers can track live meal delivery.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="delivery tracking",
            evidence_status=EvidenceStatus.VERIFIED,
        )
    ]

    outcome = evaluate_completeness(
        request, verified, category_by_id={"req-1": "delivery_fulfillment"}
    )
    ids = {item.id for item in outcome.requirements}
    assert "req-gap-delivery_fulfillment" in ids
    delivery_q = outcome.suggested_questions["req-gap-delivery_fulfillment"][0].lower()
    assert "delivery zones" in delivery_q
    assert "delivery fees" in delivery_q
    assert "delivery partners" in delivery_q
    assert "order status tracking" not in delivery_q


def test_explicit_delivery_logistics_or_pickup_only_suppresses_duplicate_question() -> None:
    """Concrete zones + fees + partners (or local pickup only) suppress redundant logistics gaps."""
    fully_specified_food = (
        "Build a food ordering app delivering within 5 km using our own riders "
        "for a ₹30 delivery fee."
    )
    food_outcome = evaluate_completeness(fully_specified_food, [])
    assert "req-gap-delivery_fulfillment" not in {item.id for item in food_outcome.requirements}

    pickup_only_store = "Build a bakery online store with local pickup only."
    pickup_outcome = evaluate_completeness(pickup_only_store, [])
    assert "req-gap-delivery_fulfillment" not in {item.id for item in pickup_outcome.requirements}

    partial_store = "Build an online chocolate store with free shipping above ₹999."
    partial_outcome = evaluate_completeness(partial_store, [])
    partial_ids = {item.id for item in partial_outcome.requirements}
    assert "req-gap-delivery_fulfillment" in partial_ids
    partial_q = partial_outcome.suggested_questions["req-gap-delivery_fulfillment"][0].lower()
    assert "delivery fee" not in partial_q
    assert "shipping coverage" in partial_q


def test_generic_support_wording_does_not_suppress_maintenance_while_explicit_sla_does() -> None:
    """Feature support or customer support ticketing never suppresses post-launch maintenance."""
    saas_request = (
        "Build a B2B SaaS application to support monthly subscriptions and customer support tickets."
    )
    verified = [
        RequirementItem(
            id="req-1",
            title="Monthly Subscription Support",
            description="Application must support monthly billing and customer support tickets.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="support monthly subscriptions",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-2",
            title="Customer Support Portal",
            description="Customer support ticket helpdesk.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="customer support tickets",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
    ]

    saas_outcome = evaluate_completeness(
        saas_request, verified, category_by_id={"req-1": "maintenance_support"}
    )
    assert "req-gap-maintenance_support" in {item.id for item in saas_outcome.requirements}

    explicit_maintenance_request = (
        "Build a B2B SaaS application with post-launch support and ongoing bug-fixing SLA "
        "under an annual maintenance contract."
    )
    maint_outcome = evaluate_completeness(explicit_maintenance_request, [])
    assert "req-gap-maintenance_support" not in {item.id for item in maint_outcome.requirements}


def test_all_twelve_completeness_dimensions_preserved_without_question_cap() -> None:
    """All 12 completeness dimensions remain registered and sparse commerce inputs have no artificial cap."""
    assert len(COMPLETENESS_DIMENSIONS) == 12
    outcome = evaluate_completeness("Build an online chocolate store.", [])
    assert len(outcome.requirements) >= 10
    assert len(outcome.suggested_questions) >= 10


def test_payment_processor_and_billing_integration_does_not_suppress_integrations() -> None:
    """'Payment Processor and Billing Integration' alone must not suppress third-party integration discovery."""
    request = (
        "Build a B2B SaaS application with monthly subscriptions, "
        "customer accounts, and an admin dashboard."
    )
    verified = [
        RequirementItem(
            id="req-1",
            title="B2B SaaS Application",
            description="Subscription SaaS platform.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="B2B SaaS application with monthly subscriptions",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-4",
            title="Payment Processor and Billing Integration",
            description="Payment processor and subscription billing integration details are missing.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
    ]

    # Even if categorized as payments or omitted, integrations gap must remain active
    outcome_payments_cat = evaluate_completeness(
        request, verified, category_by_id={"req-4": "payments"}
    )
    assert "req-gap-integrations" in {item.id for item in outcome_payments_cat.requirements}
    assert "req-gap-payments" not in {item.id for item in outcome_payments_cat.requirements}

    # Even if Gemini accidentally labels a payment item as integrations, non-payment gap remains active
    outcome_no_cat = evaluate_completeness(request, verified)
    assert "req-gap-integrations" in {item.id for item in outcome_no_cat.requirements}


def test_razorpay_alone_does_not_suppress_crm_erp_or_third_party_integration_discovery() -> None:
    """Selecting Razorpay resolves payment gateway only, leaving non-payment integrations open."""
    request = "Build a B2B SaaS application using Razorpay for monthly subscriptions."
    verified = [
        RequirementItem(
            id="req-1",
            title="Razorpay Payment Integration",
            description="Integrate Razorpay payment gateway API for recurring billing.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Razorpay for monthly subscriptions",
            evidence_status=EvidenceStatus.VERIFIED,
        )
    ]

    outcome = evaluate_completeness(
        request, verified, category_by_id={"req-1": "payments"}
    )
    ids = {item.id for item in outcome.requirements}
    assert "req-gap-payments" not in ids
    assert "req-gap-integrations" in ids


def test_explicit_crm_and_erp_or_whatsapp_suppress_duplicate_integration_questions() -> None:
    """Explicit external CRM/ERP or confirmed WhatsApp notifications cover integrations cleanly."""
    crm_erp_request = (
        "Build a B2B SaaS subscription application with monthly billing and CRM and ERP "
        "integrations (Salesforce and SAP ERP)."
    )
    crm_erp_verified = [
        RequirementItem(
            id="req-1",
            title="CRM and ERP Integrations",
            description="Integrate with Salesforce CRM and SAP ERP.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="CRM and ERP integrations (Salesforce and SAP ERP)",
            evidence_status=EvidenceStatus.VERIFIED,
        )
    ]
    crm_erp_outcome = evaluate_completeness(crm_erp_request, crm_erp_verified)
    crm_erp_ids = {item.id for item in crm_erp_outcome.requirements}
    assert "req-gap-integrations" not in crm_erp_ids
    # Payment dimension remains independent when payment gateway is still missing
    assert "req-gap-payments" in crm_erp_ids

    whatsapp_request = (
        "Build an online store for chocolates where customers place orders and receive "
        "WhatsApp notifications for order updates."
    )
    whatsapp_verified = [
        RequirementItem(
            id="req-1",
            title="WhatsApp Order Notifications",
            description="Send confirmed WhatsApp notifications when orders ship.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="WhatsApp notifications for order updates",
            evidence_status=EvidenceStatus.VERIFIED,
        )
    ]
    whatsapp_outcome = evaluate_completeness(whatsapp_request, whatsapp_verified)
    whatsapp_ids = {item.id for item in whatsapp_outcome.requirements}
    assert "req-gap-integrations" not in whatsapp_ids
    assert "req-gap-payments" in whatsapp_ids


def test_personal_portfolio_receives_no_irrelevant_integration_or_payment_questions() -> None:
    """Personal portfolio websites do not trigger third-party integration or payment questions."""
    request = "Create a personal portfolio website to showcase my projects and contact details."
    outcome = evaluate_completeness(request, [])
    ids = {item.id for item in outcome.requirements}
    assert "req-gap-integrations" not in ids
    assert "req-gap-payments" not in ids
    assert "req-gap-delivery_fulfillment" not in ids


def test_written_out_budgets_and_flexible_deferral_indecision_handling() -> None:
    """Written-out budgets suppress budget gaps; flexible/deferred/ASAP wording keeps gaps open."""
    for written_req in (
        "Build a small business website. Our budget is one lakh rupees.",
        "Build a SaaS dashboard. Our budget is fifty thousand dollars.",
    ):
        outcome = evaluate_completeness(written_req, [])
        assert "req-gap-budget" not in {item.id for item in outcome.requirements}

    flexible_req = (
        "Build a B2B SaaS app. Target budget and timeline are still flexible. "
        "We will decide on Stripe payment integration in phase 2 and need it ASAP."
    )
    flexible_verified = [
        RequirementItem(
            id="req-budget-flex",
            title="Flexible Budget",
            description="Target budget is still flexible.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Target budget and timeline are still flexible",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-timeline-flex",
            title="ASAP Timeline",
            description="Timeline is flexible / ASAP.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="timeline are still flexible",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
    ]
    flex_outcome = evaluate_completeness(
        flexible_req,
        flexible_verified,
        category_by_id={"req-budget-flex": "budget", "req-timeline-flex": "timeline_constraints"},
    )
    flex_ids = {item.id for item in flex_outcome.requirements}
    assert "req-gap-budget" in flex_ids
    assert "req-gap-timeline_constraints" in flex_ids
    assert "req-gap-payments" in flex_ids


def test_comparative_references_and_software_project_delivery_do_not_mis_trigger() -> None:
    """Phrases like 'simpler than Shopify' and 'project delivery' never trigger shipping or Shopify hosting."""
    request = (
        "Build a SaaS project management workspace simpler than Shopify and cleaner than Asana "
        "to improve software delivery milestones and project delivery speed."
    )
    verified = [
        RequirementItem(
            id="req-1",
            title="Software project delivery workspace",
            description="Workspace simpler than Shopify for faster project delivery.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="project management workspace simpler than Shopify",
            evidence_status=EvidenceStatus.VERIFIED,
        )
    ]

    outcome = evaluate_completeness(request, verified)
    ids = {item.id for item in outcome.requirements}
    assert "req-gap-delivery_fulfillment" not in ids
    assert "req-gap-payments" not in ids
    assert "req-gap-infrastructure_hosting" in ids


def test_cross_domain_seven_project_regression_matrix() -> None:
    """Validate applicability, separation, invariants, and deliverables across 7 software project types."""
    settings = Settings(_env_file=None, gemini_api_key="dummy-key", gemini_model="gemini-3.5-flash")

    scenarios = [
        {
            "name": "ecommerce",
            "request": "Build an e-commerce website to sell handmade chocolates with UPI payments and order tracking.",
            "payload": {
                "requirements": [
                    {
                        "id": "r1",
                        "title": "Chocolate e-commerce store",
                        "description": "Sell handmade chocolates online.",
                        "proposed_status": "CONFIRMED",
                        "evidence_quote": "e-commerce website to sell handmade chocolates",
                        "category": "functional_scope",
                    },
                    {
                        "id": "r2",
                        "title": "UPI payments",
                        "description": "Accept UPI payments.",
                        "proposed_status": "CONFIRMED",
                        "evidence_quote": "UPI payments",
                        "category": "payments",
                    },
                ],
                "clarification_questions": [],
            },
            "expect_gaps": {"req-gap-delivery_fulfillment", "req-gap-budget"},
            "forbid_gaps": {"req-gap-payments"},
            "expect_deliverables": {"r1", "r2"},
        },
        {
            "name": "saas_pm",
            "request": (
                "Build a B2B SaaS project management app with monthly subscriptions, "
                "customer accounts, an admin dashboard, and project delivery tracking."
            ),
            "payload": {
                "requirements": [
                    {
                        "id": "r1",
                        "title": "B2B SaaS project management",
                        "description": "Monthly subscriptions and project delivery tracking.",
                        "proposed_status": "CONFIRMED",
                        "evidence_quote": "B2B SaaS project management app with monthly subscriptions",
                        "category": "functional_scope",
                    },
                    {
                        "id": "r2",
                        "title": "Customer accounts and admin dashboard",
                        "description": "Customer accounts plus admin dashboard.",
                        "proposed_status": "CONFIRMED",
                        "evidence_quote": "customer accounts, an admin dashboard",
                        "category": "users_roles",
                    },
                ],
                "clarification_questions": [],
            },
            "expect_gaps": {"req-gap-payments", "req-gap-integrations", "req-gap-maintenance_support"},
            "forbid_gaps": {"req-gap-delivery_fulfillment", "req-gap-users_roles"},
            "expect_deliverables": {"r1", "r2"},
        },
        {
            "name": "portfolio",
            "request": "Create a personal portfolio website to showcase my UI projects.",
            "payload": {
                "requirements": [
                    {
                        "id": "r1",
                        "title": "Portfolio website",
                        "description": "Showcase UI projects.",
                        "proposed_status": "CONFIRMED",
                        "evidence_quote": "personal portfolio website to showcase my UI projects",
                        "category": "functional_scope",
                    }
                ],
                "clarification_questions": [],
            },
            "expect_gaps": {"req-gap-users_roles", "req-gap-budget"},
            "forbid_gaps": {"req-gap-payments", "req-gap-delivery_fulfillment", "req-gap-integrations", "req-gap-security_privacy"},
            "expect_deliverables": {"r1"},
        },
        {
            "name": "mobile_app",
            "request": "Build an internal iOS and Android field inspection mobile application for technicians.",
            "payload": {
                "requirements": [
                    {
                        "id": "r1",
                        "title": "Field inspection mobile app",
                        "description": "iOS and Android app for field technicians.",
                        "proposed_status": "CONFIRMED",
                        "evidence_quote": "iOS and Android field inspection mobile application",
                        "category": "functional_scope",
                    }
                ],
                "clarification_questions": [],
            },
            "expect_gaps": {"req-gap-budget", "req-gap-timeline_constraints", "req-gap-users_roles"},
            "forbid_gaps": {"req-gap-payments", "req-gap-delivery_fulfillment"},
            "expect_deliverables": {"r1"},
        },
        {
            "name": "food_delivery",
            "request": "We need a food ordering application with online payments and delivery tracking.",
            "payload": {
                "requirements": [
                    {
                        "id": "r1",
                        "title": "Food ordering application",
                        "description": "Meal ordering platform.",
                        "proposed_status": "CONFIRMED",
                        "evidence_quote": "food ordering application",
                        "category": "functional_scope",
                    },
                    {
                        "id": "r2",
                        "title": "Delivery tracking",
                        "description": "Track live delivery.",
                        "proposed_status": "CONFIRMED",
                        "evidence_quote": "delivery tracking",
                        "category": "delivery_fulfillment",
                    },
                ],
                "clarification_questions": [],
            },
            "expect_gaps": {"req-gap-payments", "req-gap-delivery_fulfillment"},
            "forbid_gaps": set(),
            "expect_deliverables": {"r1", "r2"},
        },
        {
            "name": "enterprise_erp",
            "request": (
                "Build an enterprise inventory management portal hosted on Azure with RBAC across warehouse staff and admins."
            ),
            "payload": {
                "requirements": [
                    {
                        "id": "r1",
                        "title": "Enterprise inventory portal",
                        "description": "Inventory portal with RBAC and Azure hosting.",
                        "proposed_status": "CONFIRMED",
                        "evidence_quote": "enterprise inventory management portal hosted on Azure with RBAC",
                        "category": "functional_scope",
                    }
                ],
                "clarification_questions": [],
            },
            "expect_gaps": {"req-gap-budget", "req-gap-timeline_constraints", "req-gap-integrations"},
            "forbid_gaps": {"req-gap-infrastructure_hosting", "req-gap-users_roles", "req-gap-payments", "req-gap-delivery_fulfillment"},
            "expect_deliverables": {"r1"},
        },
        {
            "name": "hr_management",
            "request": (
                "Build an HR management system for attendance and leave tracking. "
                "The application should work on desktop and mobile browsers and have a clean, professional interface. "
                "The platform should initially support 200 employees and scale smoothly as the company grows. "
                "Our budget is one lakh rupees."
            ),
            "payload": {
                "requirements": [
                    {
                        "id": "r1",
                        "title": "HR attendance and leave tracking",
                        "description": "Attendance and leave workflows.",
                        "proposed_status": "CONFIRMED",
                        "evidence_quote": "HR management system for attendance and leave tracking",
                        "category": "functional_scope",
                    },
                    {
                        "id": "r2",
                        "title": "Browser compatibility and visual style",
                        "description": "Desktop/mobile browsers and clean professional interface.",
                        "proposed_status": "UNCLEAR",
                        "evidence_quote": "work on desktop and mobile browsers and have a clean, professional interface",
                        "category": "design_ux",
                    },
                    {
                        "id": "r3",
                        "title": "User capacity and scaling",
                        "description": "200 initial employees and future growth.",
                        "proposed_status": "UNCLEAR",
                        "evidence_quote": "initially support 200 employees and scale smoothly as the company grows",
                    },
                    {
                        "id": "r4",
                        "title": "Project budget",
                        "description": "Fixed budget of one lakh rupees.",
                        "proposed_status": "CONFIRMED",
                        "evidence_quote": "Our budget is one lakh rupees.",
                        "category": "budget",
                    },
                ],
                "clarification_questions": [],
            },
            "expect_gaps": {"req-gap-timeline_constraints", "req-gap-users_roles", "req-gap-maintenance_support"},
            "forbid_gaps": {"req-gap-budget", "req-gap-payments", "req-gap-delivery_fulfillment"},
            # Non-functional initial user capacity stays in confirmed_scope, not deliverables.
            "expect_deliverables": {"r1", "r2-confirmed"},
        },
    ]

    for scenario in scenarios:
        result = asyncio.run(
            analyze_client_request(
                AnalysisRequest(client_request=scenario["request"]),
                settings,
                extractor=_make_extractor(scenario["payload"]),
            )
        )
        assert result.original_request == scenario["request"]
        req_ids = {r.id for r in result.requirements}
        assert scenario["expect_gaps"].issubset(req_ids), f"{scenario['name']} missing {scenario['expect_gaps']}"
        assert not (scenario["forbid_gaps"] & req_ids), f"{scenario['name']} had forbidden {scenario['forbid_gaps'] & req_ids}"
        assert {d.source_requirement_id for d in result.project_brief.deliverables} == scenario["expect_deliverables"]
        for gap in result.requirements:
            if gap.id.startswith("req-gap-"):
                assert gap.status == RequirementStatus.MISSING
                assert gap.evidence_quote is None
                assert gap.evidence_status == EvidenceStatus.NOT_APPLICABLE


def test_clause_aware_exclusions_preserve_positive_capabilities() -> None:
    """Explicit negations suppress inapplicable gaps without blocking positively stated capabilities in other clauses."""
    assert len(COMPLETENESS_DIMENSIONS) == 12

    # 1) Both payments and physical delivery explicitly excluded, plus contradictory LLM MISSING items
    excluded_req = (
        "Build an architectural portfolio website. "
        "The website does not require online payments or physical product delivery."
    )
    contradictory_llm_items = [
        RequirementItem(
            id="req-1",
            title="Portfolio Website",
            description="Showcase architectural portfolio projects.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="architectural portfolio website",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-bad-pay",
            title="Online Payments",
            description="Accepted payment methods not specified.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="req-bad-ship",
            title="Shipping and Delivery",
            description="Physical delivery zones missing.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
    ]
    excluded_outcome = evaluate_completeness(
        excluded_req,
        contradictory_llm_items,
        {"req-1": "functional_scope", "req-bad-pay": "payments", "req-bad-ship": "delivery_fulfillment"},
    )
    excluded_ids = {r.id for r in excluded_outcome.requirements}
    assert "req-bad-pay" not in excluded_ids
    assert "req-bad-ship" not in excluded_ids
    assert "req-gap-payments" not in excluded_ids
    assert "req-gap-delivery_fulfillment" not in excluded_ids

    # 2) Negated delivery in one clause MUST NOT suppress positively requested payments in another clause
    mixed_req = (
        "Build a digital design download store. "
        "The website does not require physical product delivery, but customers should pay online for downloads."
    )
    mixed_items = [
        RequirementItem(
            id="req-1",
            title="Online Checkout for Downloads",
            description="Customers pay online for digital downloads.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="customers should pay online for downloads",
            evidence_status=EvidenceStatus.VERIFIED,
        )
    ]
    mixed_outcome = evaluate_completeness(
        mixed_req,
        mixed_items,
        {"req-1": "functional_scope"},
    )
    mixed_ids = {r.id for r in mixed_outcome.requirements}
    assert "req-gap-delivery_fulfillment" not in mixed_ids
    assert "req-gap-payments" in mixed_ids  # payment method/gateway rules still discovered for positive payments

    # 3) Positive delivery + partial shipping restriction still keeps delivery dimension applicable
    partial_ship_req = (
        "Build an online chocolate store where customers place physical orders with online payments, "
        "though no international shipping."
    )
    partial_outcome = evaluate_completeness(
        partial_ship_req,
        [
            RequirementItem(
                id="req-1",
                title="Chocolate Store Orders",
                description="Online orders with payments.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="place physical orders with online payments",
                evidence_status=EvidenceStatus.VERIFIED,
            )
        ],
        {"req-1": "functional_scope"},
    )
    partial_ids = {r.id for r in partial_outcome.requirements}
    assert "req-gap-payments" in partial_ids
    assert "req-gap-delivery_fulfillment" in partial_ids


def test_portfolio_website_end_to_end_five_findings() -> None:
    """Full portfolio workflow enforces exclusions, splits domain vs hosting, protects owner-only admin, and avoids out-of-scope questions."""
    settings = Settings(_env_file=None, gemini_api_key="dummy-key", gemini_model="gemini-3.5-flash")
    raw_request = (
        "I need a personal portfolio website to showcase my photography projects, bio, and client testimonials, "
        "with a contact form for inquiries. The website does not require online payments or physical product delivery. "
        "I already own a domain name, but I have not selected a hosting provider yet. "
        "We may consider adding Google Analytics in a future phase, but it is not part of the current scope. "
        "The admin area should be accessible only to me."
    )
    gemini_payload = {
        "requirements": [
            {
                "id": "r1",
                "title": "Photography Portfolio Showcase and Contact Form",
                "description": "Showcase projects, bio, testimonials, and inquiry form.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "personal portfolio website to showcase my photography projects, bio, and client testimonials, with a contact form for inquiries",
                "category": "functional_scope",
            },
            {
                "id": "r2",
                "title": "Domain Ownership and Hosting Selection",
                "description": "Client owns domain name but hosting provider is undecided.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "I already own a domain name, but I have not selected a hosting provider yet",
                "category": "infrastructure_hosting",
            },
            {
                "id": "r3",
                "title": "Future Google Analytics Consideration",
                "description": "Google Analytics may be added later; not part of current scope.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "We may consider adding Google Analytics in a future phase, but it is not part of the current scope.",
                "category": "integrations",
            },
            {
                "id": "r4",
                "title": "Owner-Only Admin Area",
                "description": "Admin area restricted to the portfolio owner.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "The admin area should be accessible only to me.",
                "category": "users_roles",
            },
            {
                "id": "r5",
                "title": "Online Payment Gateway",
                "description": "Payment methods missing.",
                "proposed_status": "MISSING",
                "evidence_quote": None,
                "category": "payments",
            },
        ],
        "clarification_questions": [
            {
                "id": "q-ga",
                "question": "Should Google Analytics be added in this release?",
                "target_item_id": "r3",
                "rationale": "Clarify analytics.",
            }
        ],
    }

    result = asyncio.run(
        analyze_client_request(
            AnalysisRequest(client_request=raw_request),
            settings,
            extractor=_make_extractor(gemini_payload),
        )
    )

    assert len(COMPLETENESS_DIMENSIONS) == 12
    assert result.original_request == raw_request

    by_id = {r.id: r for r in result.requirements}
    # Payments & physical delivery excluded cleanly
    assert "r5" not in by_id
    assert "req-gap-payments" not in by_id
    assert "req-gap-delivery_fulfillment" not in by_id

    # Domain confirmed (not deliverable); hosting MISSING without quote and gets question
    assert by_id["r2-domain"].status == RequirementStatus.CONFIRMED
    assert by_id["r2-domain"].evidence_status == EvidenceStatus.VERIFIED
    assert by_id["r2-domain"].evidence_quote == "I already own a domain name"

    assert by_id["r2"].status == RequirementStatus.MISSING
    assert by_id["r2"].evidence_quote is None
    assert by_id["r2"].evidence_status == EvidenceStatus.NOT_APPLICABLE

    # Future Google Analytics preserved as UNCLEAR with VERIFIED quote, not deliverable, no question
    assert by_id["r3"].status == RequirementStatus.UNCLEAR
    assert by_id["r3"].evidence_status == EvidenceStatus.VERIFIED
    assert "r3" not in {d.source_requirement_id for d in result.project_brief.deliverables}
    assert "r2-domain" not in {d.source_requirement_id for d in result.project_brief.deliverables}
    assert "r1" in {d.source_requirement_id for d in result.project_brief.deliverables}

    # Single-owner admin satisfies users_roles while keeping security_privacy discoverable
    assert "req-gap-users_roles" not in by_id
    assert "req-gap-security_privacy" in by_id

    question_targets = {q.target_item_id for q in result.clarification_questions}
    assert "r2" in question_targets
    assert "req-gap-security_privacy" in question_targets
    assert "r3" not in question_targets
    assert all(
        "payment" not in q.question.lower() and "shipping" not in q.question.lower() and "analytics" not in q.question.lower()
        for q in result.clarification_questions
    )


def test_ambiguous_future_phase_notifications_still_generates_question() -> None:
    """Ambiguous future-phase integration requests without explicit scope exclusion still prompt clarification."""
    settings = Settings(_env_file=None, gemini_api_key="dummy-key", gemini_model="gemini-3.5-flash")
    raw_request = (
        "Build an interior design studio website showcasing past projects and client testimonials. "
        "We may add WhatsApp notifications in a future phase."
    )
    payload = {
        "requirements": [
            {
                "id": "r1",
                "title": "Design Portfolio Website",
                "description": "Showcase projects and testimonials.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "interior design studio website showcasing past projects and client testimonials",
                "category": "functional_scope",
            },
            {
                "id": "r2",
                "title": "Future WhatsApp Notifications",
                "description": "Tentative future notification integration.",
                "proposed_status": "UNCLEAR",
                "evidence_quote": "We may add WhatsApp notifications in a future phase.",
                "category": "integrations",
            },
        ],
        "clarification_questions": [],
    }

    result = asyncio.run(
        analyze_client_request(
            AnalysisRequest(client_request=raw_request),
            settings,
            extractor=_make_extractor(payload),
        )
    )
    assert any(q.target_item_id == "r2" for q in result.clarification_questions)


def test_generic_negations_and_anaphoric_exclusions_preserve_positive_capabilities() -> None:
    """Bug 1 & Bug 2 regression: general negations and trailing scope exclusions never drop earlier positive clauses."""
    from app.services.completeness import _is_delivery_applicable, _is_payments_applicable

    # Bug 1: General UI/complexity/admin negations without commas do not strip positive payments/delivery
    simple_shop = "I don't want anything complicated for my online chocolate shop with cart and UPI payments."
    assert _is_payments_applicable(simple_shop, []) is True
    assert _is_delivery_applicable(simple_shop, []) is True

    app_needs_payments = "The app doesn't have an admin panel yet and needs Stripe payments and order delivery."
    assert _is_payments_applicable(app_needs_payments, []) is True
    assert _is_delivery_applicable(app_needs_payments, []) is True

    # Bug 2: Unrelated earlier positive clause survives anaphoric current-scope exclusion
    mixed_future = (
        "We need Stripe payments now and may add Google Analytics in a future phase, "
        "but it is not part of the current scope."
    )
    assert _is_payments_applicable(mixed_future, []) is True
    assert _is_delivery_applicable(mixed_future, []) is False

    # Mixed positive/negative pairs in both directions
    pos_pay_neg_del = "The website does not require physical delivery, but customers should pay online via UPI."
    assert _is_payments_applicable(pos_pay_neg_del, []) is True
    assert _is_delivery_applicable(pos_pay_neg_del, []) is False

    neg_pay_pos_del = "We do not require online payments, however we need physical product shipping."
    assert _is_payments_applicable(neg_pay_pos_del, []) is False
    assert _is_delivery_applicable(neg_pay_pos_del, []) is True
    neg_pay_outcome = evaluate_completeness(
        neg_pay_pos_del,
        [
            RequirementItem(
                id="r1",
                title="Physical Product Shipping",
                description="Ship products physically.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="physical product shipping",
                evidence_status=EvidenceStatus.VERIFIED,
            )
        ],
        {"r1": "delivery_fulfillment"},
    )
    assert "req-gap-payments" not in {r.id for r in neg_pay_outcome.requirements}
    assert "req-gap-delivery_fulfillment" in {r.id for r in neg_pay_outcome.requirements}


def test_only_explicitly_excluded_missing_items_pruned_and_valid_findings_retained() -> None:
    """Bug 3 regression: valid Missing integrations/design/security findings are preserved when not excluded."""
    req = "Build a personal portfolio website where clients can message me to book design consultations."
    items = [
        RequirementItem(
            id="r1",
            title="Portfolio Website",
            description="Portfolio with booking messages.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="personal portfolio website",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="r-int",
            title="Notification Email Service",
            description="Email provider for consultation inquiries.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="r-ux",
            title="Portfolio Visual Style",
            description="No visual style guidelines stated.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="r-sec",
            title="Client Privacy Compliance",
            description="Privacy rules for consultation messages missing.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
    ]
    outcome = evaluate_completeness(
        req,
        items,
        {"r1": "functional_scope", "r-int": "integrations", "r-ux": "design_ux", "r-sec": "security_privacy"},
    )
    ids = {r.id for r in outcome.requirements}
    assert {"r-int", "r-ux", "r-sec"}.issubset(ids)


def test_single_owner_portfolio_admin_wording_variations() -> None:
    """Single-owner admin phrasings satisfy users_roles while keeping security_privacy discoverable."""
    variations = [
        "Build a portfolio site to showcase my photography. Only I should log into the admin panel.",
        "Build a personal portfolio website with a contact form. I manage content through the admin dashboard alone.",
    ]
    for raw_request in variations:
        outcome = evaluate_completeness(
            raw_request,
            [
                RequirementItem(
                    id="r1",
                    title="Portfolio Showcase",
                    description="Personal portfolio website.",
                    status=RequirementStatus.CONFIRMED,
                    evidence_quote="portfolio",
                    evidence_status=EvidenceStatus.VERIFIED,
                )
            ],
            {"r1": "functional_scope"},
        )
        gap_ids = {r.id for r in outcome.requirements if r.id.startswith("req-gap-")}
        assert "req-gap-users_roles" not in gap_ids
        assert "req-gap-security_privacy" in gap_ids


def test_cross_domain_ecom_out_of_scope_analytics_still_discovers_integrations() -> None:
    """Finding A: out-of-current-scope Google Analytics must not suppress Phase 1 integration discovery."""
    settings = Settings(_env_file=None, gemini_api_key="dummy-key", gemini_model="gemini-3.5-flash")
    raw_request = (
        "Build an e-commerce store with Razorpay payments and shipping. "
        "Google Analytics may be added in a future phase, but it is not part of the current scope."
    )
    payload = {
        "requirements": [
            {
                "id": "r1",
                "title": "E-Commerce Storefront",
                "description": "Online store with shipping.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "e-commerce store with Razorpay payments and shipping",
                "category": "functional_scope",
            },
            {
                "id": "r2",
                "title": "Razorpay Payment Gateway",
                "description": "Accept Razorpay payments.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "Razorpay payments",
                "category": "payments",
            },
            {
                "id": "r3",
                "title": "Google Analytics (Future Phase)",
                "description": "Optional future analytics outside current scope.",
                "proposed_status": "UNCLEAR",
                "evidence_quote": "Google Analytics may be added in a future phase, but it is not part of the current scope.",
                "category": "integrations",
            },
        ],
        "clarification_questions": [
            {
                "id": "q-ga",
                "question": "Should Google Analytics be added now?",
                "target_item_id": "r3",
                "rationale": "Clarify analytics.",
            }
        ],
    }

    result = asyncio.run(
        analyze_client_request(
            AnalysisRequest(client_request=raw_request),
            settings,
            extractor=_make_extractor(payload),
        )
    )
    req_ids = {r.id for r in result.requirements}
    assert "req-gap-integrations" in req_ids
    q_targets = {q.target_item_id for q in result.clarification_questions}
    assert "req-gap-integrations" in q_targets
    assert "r3" not in q_targets
    assert "r3" not in {d.source_requirement_id for d in result.project_brief.deliverables}


def test_portfolio_with_contact_form_and_deferred_analytics_keeps_valid_missing_integrations() -> None:
    """Finding B: excluding Google Analytics must not prune unrelated Missing integrations like Contact Form Email Provider."""
    settings = Settings(_env_file=None, gemini_api_key="dummy-key", gemini_model="gemini-3.5-flash")
    raw_request = (
        "Build a personal portfolio website with a contact form. "
        "We may consider adding Google Analytics in a future phase, but it is not part of the current scope."
    )
    payload = {
        "requirements": [
            {
                "id": "r1",
                "title": "Portfolio with Contact Form",
                "description": "Showcase work and provide a contact form.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "personal portfolio website with a contact form",
                "category": "functional_scope",
            },
            {
                "id": "r-email",
                "title": "Contact Form Email Provider",
                "description": "Email delivery provider for contact form submissions is unspecified.",
                "proposed_status": "MISSING",
                "evidence_quote": None,
                "category": "integrations",
            },
            {
                "id": "r-bad-ga",
                "title": "Google Analytics Integration",
                "description": "Analytics provider missing.",
                "proposed_status": "MISSING",
                "evidence_quote": None,
                "category": "integrations",
            },
            {
                "id": "r-ux",
                "title": "Brand Color Palette",
                "description": "No color palette or guidelines provided.",
                "proposed_status": "MISSING",
                "evidence_quote": None,
                "category": "design_ux",
            },
            {
                "id": "r-sec",
                "title": "Contact Form Spam & Privacy Protection",
                "description": "Data handling policy for inquiries not specified.",
                "proposed_status": "MISSING",
                "evidence_quote": None,
                "category": "security_privacy",
            },
        ],
        "clarification_questions": [],
    }

    result = asyncio.run(
        analyze_client_request(
            AnalysisRequest(client_request=raw_request),
            settings,
            extractor=_make_extractor(payload),
        )
    )
    req_ids = {r.id for r in result.requirements}
    assert {"r-email", "r-ux", "r-sec"}.issubset(req_ids)
    assert "r-bad-ga" not in req_ids
    q_targets = {q.target_item_id for q in result.clarification_questions}
    assert "r-email" in q_targets


def test_compound_exclusions_em_dash_and_chocolate_photography_boundaries() -> None:
    """Finding C & Finding E regression tests covering Oxford commas, em dashes, brochure negations, and portfolio photography."""
    from app.services.completeness import _is_delivery_applicable, _is_payments_applicable

    # C1: Oxford comma + adjacent capability nouns ('courier delivery')
    c1 = "We do not require online payments, physical shipping, or courier delivery."
    assert _is_payments_applicable(c1, []) is False
    assert _is_delivery_applicable(c1, []) is False

    # C2: Em-dash deferred clause preserves earlier Stripe payment requirement
    c2 = "We need Stripe payments now \u2014 Google Analytics may be added later, though it is not part of the current scope."
    assert _is_payments_applicable(c2, []) is True
    assert _is_delivery_applicable(c2, []) is False

    # C3: Brochure site excluding e-commerce and checkout
    c3 = "No e-commerce or checkout needed for this brochure site."
    assert _is_payments_applicable(c3, []) is False
    assert _is_delivery_applicable(c3, []) is False

    # C4: Mixed negative payment and positive physical delivery in same sentence
    c4 = "The website does not require online payments, and physical delivery is included."
    assert _is_payments_applicable(c4, []) is False
    assert _is_delivery_applicable(c4, []) is True

    # E1: Portfolio for chocolate photography does not trigger physical delivery
    photo_req = "Build a portfolio site for chocolate photography and client testimonials."
    assert _is_delivery_applicable(photo_req, []) is False
    photo_outcome = evaluate_completeness(
        photo_req,
        [
            RequirementItem(
                id="r1",
                title="Chocolate Photography Portfolio",
                description="Showcase chocolate photography and client testimonials.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="portfolio site for chocolate photography",
                evidence_status=EvidenceStatus.VERIFIED,
            )
        ],
        {"r1": "functional_scope"},
    )
    assert "req-gap-delivery_fulfillment" not in {r.id for r in photo_outcome.requirements}
    assert "req-gap-payments" not in {r.id for r in photo_outcome.requirements}

    # E2: Real food commerce with chocolates still triggers physical delivery
    shop_req = "Build an online store to sell handmade chocolates with cart and order placement."
    assert _is_delivery_applicable(shop_req, []) is True
    assert _is_payments_applicable(shop_req, []) is True


def test_hosting_indecision_expressions_and_sole_admin_variations() -> None:
    """Finding F: hosting advice/recommendations/no-idea expressions and explicit sole-admin variants."""
    for hosting_text in (
        "Build a company website. I have no idea where to host it.",
        "Build a company website. I am open to hosting recommendations.",
        "Build a company website. I need advice on hosting.",
    ):
        outcome = evaluate_completeness(
            hosting_text,
            [
                RequirementItem(
                    id="r1",
                    title="Company Website",
                    description="Web presence.",
                    status=RequirementStatus.CONFIRMED,
                    evidence_quote="company website",
                    evidence_status=EvidenceStatus.VERIFIED,
                )
            ],
            {"r1": "functional_scope"},
        )
        assert "req-gap-infrastructure_hosting" in {r.id for r in outcome.requirements}

    # Additional sole-admin portfolio variation
    sole_req = "Build a personal portfolio website. I am the sole administrator of the admin panel."
    sole_outcome = evaluate_completeness(
        sole_req,
        [
            RequirementItem(
                id="r1",
                title="Portfolio Website",
                description="Personal portfolio.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="personal portfolio website",
                evidence_status=EvidenceStatus.VERIFIED,
            )
        ],
        {"r1": "functional_scope"},
    )
    sole_gaps = {r.id for r in sole_outcome.requirements if r.id.startswith("req-gap-")}
    assert "req-gap-users_roles" not in sole_gaps
    assert "req-gap-security_privacy" in sole_gaps


def test_delivery_exclusions_and_ecommerce_courier_facet_policy() -> None:
    """Findings A & E: storefront/customer shipping negations stay excluded and 2+ delivery facets avoid courier noise unless undecided."""
    from app.services.completeness import _is_delivery_applicable, _is_payments_applicable

    for text in (
        "We do not need a web storefront or physical product shipping.",
        "There is no customer shipping.",
        "No public storefront or courier delivery is required.",
        "We need a mobile dog-walking app and do not need physical product shipping.",
    ):
        assert _is_delivery_applicable(text, []) is False, f"Unexpected delivery trigger on: {text}"
        assert _is_payments_applicable(text, []) is False

    # Coverage + delivery-fee policy satisfies delivery without adding an automatic courier question
    ecom_req = (
        "We want an e-commerce store where customers browse products, add to cart, and pay via UPI. "
        "We ship nationwide for orders under ₹999 with a ₹60 shipping fee."
    )
    covered_out = evaluate_completeness(
        ecom_req,
        [
            RequirementItem(
                id="r1",
                title="E-Commerce Shipping Rules",
                description="Ship nationwide with ₹60 fee.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="ship nationwide for orders under ₹999 with a ₹60 shipping fee",
                evidence_status=EvidenceStatus.VERIFIED,
            )
        ],
        {"r1": "delivery_fulfillment"},
    )
    assert "req-gap-delivery_fulfillment" not in {r.id for r in covered_out.requirements}

    # Explicit courier partner indecision STILL triggers clarification even when zones & fees exist
    undecided_courier_req = (
        f"{ecom_req} We haven't decided on a courier partner yet."
    )
    undecided_out = evaluate_completeness(
        undecided_courier_req,
        [
            RequirementItem(
                id="r1",
                title="E-Commerce Shipping Rules",
                description="Ship nationwide with ₹60 fee.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="ship nationwide for orders under ₹999 with a ₹60 shipping fee",
                evidence_status=EvidenceStatus.VERIFIED,
            )
        ],
        {"r1": "delivery_fulfillment"},
    )
    assert "req-gap-delivery_fulfillment" in {r.id for r in undecided_out.requirements}


def test_live_scenario_4_mobile_app_end_to_end_pipeline() -> None:
    """Reproduce live Scenario 4: dog-walking mobile app must not emit delivery, roles, or integration false positives."""
    settings = Settings(_env_file=None, gemini_api_key="dummy-key", gemini_model="gemini-3.5-flash")
    raw_request = (
        "We want a cross-platform mobile app for iOS and Android where pet owners book local dog-walking visits, "
        "pay online via Apple Pay or cards, and chat with walkers in real time. "
        "Walkers need an app mode to accept bookings and share live GPS walks. "
        "Push notifications via Firebase are required for booking reminders. "
        "We do not need a web storefront or physical product shipping. "
        "Our budget is five lakh rupees, launch target is within 60 days, and we need advice on backend hosting."
    )
    payload = {
        "requirements": [
            {
                "id": "REQ-1",
                "title": "Cross-Platform Mobile App",
                "description": "Mobile app for iOS and Android.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "cross-platform mobile app for iOS and Android",
                "category": "functional_scope",
            },
            {
                "id": "REQ-2",
                "title": "Pet Owner Bookings",
                "description": "Pet owners book local dog-walking visits.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "pet owners book local dog-walking visits",
                "category": "functional_scope",
            },
            {
                "id": "REQ-3",
                "title": "Online Payments",
                "description": "Pay via Apple Pay or cards.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "pay online via Apple Pay or cards",
                "category": "payments",
            },
            {
                "id": "REQ-5",
                "title": "Walker Mode and Live GPS",
                "description": "Walkers need an app mode to accept bookings and share live GPS walks.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "Walkers need an app mode to accept bookings and share live GPS walks",
                "category": "functional_scope",
            },
            {
                "id": "REQ-6",
                "title": "Firebase Push Notifications",
                "description": "Push notifications via Firebase for booking reminders.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "Push notifications via Firebase are required for booking reminders",
                "category": "integrations",
            },
            {
                "id": "REQ-7",
                "title": "Budget",
                "description": "Five lakh rupees.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "budget is five lakh rupees",
                "category": "budget",
            },
            {
                "id": "REQ-8",
                "title": "Launch Timeline",
                "description": "Within 60 days.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "launch target is within 60 days",
                "category": "timeline_constraints",
            },
        ],
        "clarification_questions": [],
    }
    result = asyncio.run(
        analyze_client_request(
            AnalysisRequest(client_request=raw_request),
            settings,
            extractor=_make_extractor(payload),
        )
    )
    assert result.original_request == raw_request
    req_ids = {r.id for r in result.requirements}
    assert "req-gap-delivery_fulfillment" not in req_ids
    assert "req-gap-users_roles" not in req_ids
    assert "req-gap-integrations" not in req_ids
    assert "req-gap-infrastructure_hosting" in req_ids
    assert "req-gap-security_privacy" in req_ids


def test_live_scenario_5_food_delivery_end_to_end_pipeline() -> None:
    """Reproduce live Scenario 5: customers + kitchen partners + delivery riders and WhatsApp order confirmations satisfy coverage."""
    settings = Settings(_env_file=None, gemini_api_key="dummy-key", gemini_model="gemini-3.5-flash")
    raw_request = (
        "We are building a neighborhood food delivery app where customers order meals from local tiffin kitchens, "
        "track rider status, and pay via UPI or cash on delivery. "
        "Kitchen partners need a portal to update daily menus, and delivery riders need an assignment view. "
        "We also require WhatsApp order confirmations for customers and delivery zones within a 5 km radius, "
        "with a ₹30 delivery charge. Budget is flexible right now and we have no idea where to host it."
    )
    payload = {
        "requirements": [
            {
                "id": "REQ-001",
                "title": "Customer Meal Ordering and Payments",
                "description": "Customers order meals, track riders, and pay via UPI or cash on delivery.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "customers order meals from local tiffin kitchens, track rider status, and pay via UPI or cash on delivery",
                "category": "functional_scope",
            },
            {
                "id": "REQ-002",
                "title": "Kitchen Partner Portal",
                "description": "Kitchen partners portal to update daily menus.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "Kitchen partners need a portal to update daily menus",
                "category": "functional_scope",
            },
            {
                "id": "REQ-003",
                "title": "Delivery Rider Assignment View",
                "description": "Delivery riders need an assignment view.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "delivery riders need an assignment view",
                "category": "functional_scope",
            },
            {
                "id": "REQ-004",
                "title": "WhatsApp Order Confirmations",
                "description": "WhatsApp order confirmations for customers.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "WhatsApp order confirmations for customers",
                "category": "integrations",
            },
            {
                "id": "REQ-005",
                "title": "Delivery Zones and Fees",
                "description": "5 km radius with ₹30 delivery charge.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "delivery zones within a 5 km radius, with a ₹30 delivery charge",
                "category": "delivery_fulfillment",
            },
            {
                "id": "REQ-006",
                "title": "Flexible Budget",
                "description": "Budget is flexible.",
                "proposed_status": "UNCLEAR",
                "evidence_quote": "Budget is flexible right now",
                "category": "budget",
            },
        ],
        "clarification_questions": [],
    }
    result = asyncio.run(
        analyze_client_request(
            AnalysisRequest(client_request=raw_request),
            settings,
            extractor=_make_extractor(payload),
        )
    )
    req_ids = {r.id for r in result.requirements}
    assert "req-gap-users_roles" not in req_ids
    assert "req-gap-integrations" not in req_ids
    assert "req-gap-security_privacy" in req_ids
    assert "req-gap-infrastructure_hosting" in req_ids
    assert "req-gap-timeline_constraints" in req_ids


def test_live_scenario_6_enterprise_erp_end_to_end_pipeline() -> None:
    """Reproduce live Scenario 6: internal ERP suppresses customer shipping and B2C role prompts and excludes existing infra from deliverables."""
    settings = Settings(_env_file=None, gemini_api_key="dummy-key", gemini_model="gemini-3.5-flash")
    raw_request = (
        "We need an internal enterprise ERP portal for our manufacturing company to manage raw-material procurement, "
        "warehouse stock transfers, and purchase approvals across warehouse clerks, finance managers, and system admins. "
        "The system runs strictly on our internal Azure Kubernetes infrastructure, requires SSO with 2FA, "
        "and must sync nightly with our existing SAP accounting API. "
        "There is no public storefront, no online payments, and no customer shipping. "
        "Budget is fixed at $40,000, and our target go-live is Q3 2026."
    )
    payload = {
        "requirements": [
            {
                "id": "REQ-001",
                "title": "Internal Enterprise ERP Portal",
                "description": "Manage procurement, stock transfers, and purchase approvals.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "internal enterprise ERP portal for our manufacturing company to manage raw-material procurement, warehouse stock transfers, and purchase approvals",
                "category": "functional_scope",
            },
            {
                "id": "REQ-002",
                "title": "Operational Roles",
                "description": "Warehouse clerks, finance managers, and system admins.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "across warehouse clerks, finance managers, and system admins.",
                "category": "users_roles",
            },
            {
                "id": "REQ-003",
                "title": "Hosting Environment",
                "description": "Runs strictly on internal Azure Kubernetes infrastructure.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "runs strictly on our internal Azure Kubernetes infrastructure",
                "category": "infrastructure_hosting",
            },
            {
                "id": "REQ-004",
                "title": "Authentication & Security",
                "description": "SSO with 2FA.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "requires SSO with 2FA",
                "category": "security_privacy",
            },
            {
                "id": "REQ-005",
                "title": "SAP Accounting API Sync",
                "description": "Nightly sync with SAP accounting API.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "must sync nightly with our existing SAP accounting API.",
                "category": "integrations",
            },
            {
                "id": "REQ-006",
                "title": "Fixed Budget",
                "description": "Fixed at $40,000.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "Budget is fixed at $40,000",
                "category": "budget",
            },
            {
                "id": "REQ-007",
                "title": "Target Go-Live",
                "description": "Q3 2026.",
                "proposed_status": "CONFIRMED",
                "evidence_quote": "our target go-live is Q3 2026.",
                "category": "timeline_constraints",
            },
        ],
        "clarification_questions": [],
    }
    result = asyncio.run(
        analyze_client_request(
            AnalysisRequest(client_request=raw_request),
            settings,
            extractor=_make_extractor(payload),
        )
    )
    req_ids = {r.id for r in result.requirements}
    assert "req-gap-delivery_fulfillment" not in req_ids
    assert "req-gap-payments" not in req_ids
    assert "req-gap-users_roles" not in req_ids
    deliverable_sources = {d.source_requirement_id for d in result.project_brief.deliverables}
    assert "REQ-003" not in deliverable_sources  # existing internal Azure infra constraint
    assert {"REQ-001", "REQ-002", "REQ-004", "REQ-005"}.issubset(deliverable_sources)
    assert any("Hosting Environment" in cs for cs in result.project_brief.confirmed_scope)


def test_role_and_integration_guardrails_retain_questions_when_genuinely_unclear() -> None:
    """Findings B & C negative tests: arbitrary nouns, unclear permissions, generic notifications, and partial integrations retain questions."""
    # Arbitrary nouns do not satisfy roles
    arbitrary_nouns = evaluate_completeness(
        "Build a dashboard tracking coffee sales and shipping boxes for retail stores.",
        [
            RequirementItem(
                id="r1",
                title="Sales Dashboard",
                description="Track coffee sales.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="dashboard tracking coffee sales",
                evidence_status=EvidenceStatus.VERIFIED,
            )
        ],
        {"r1": "functional_scope"},
    )
    assert "req-gap-users_roles" in {r.id for r in arbitrary_nouns.requirements}

    # Explicit role groups still keep users_roles gap when permissions/account rules remain undecided
    unclear_perms = evaluate_completeness(
        "Build an ERP portal for warehouse clerks and finance managers approve requests, though permission levels are not decided yet.",
        [
            RequirementItem(
                id="r1",
                title="ERP Portal",
                description="Warehouse clerks and finance managers.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="warehouse clerks and finance managers",
                evidence_status=EvidenceStatus.VERIFIED,
            )
        ],
        {"r1": "functional_scope"},
    )
    assert "req-gap-users_roles" in {r.id for r in unclear_perms.requirements}

    # WhatsApp order confirmations + tentative later integration still keeps integration question open
    partial_int = evaluate_completeness(
        "Build a food delivery app with WhatsApp order confirmations, and we may add ERP sync later.",
        [
            RequirementItem(
                id="r1",
                title="WhatsApp Order Confirmations",
                description="WhatsApp confirmations.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="WhatsApp order confirmations",
                evidence_status=EvidenceStatus.VERIFIED,
            )
        ],
        {"r1": "integrations"},
    )
    assert "req-gap-integrations" in {r.id for r in partial_int.requirements}

    # Generic notifications without a named service still ask for integration provider
    generic_notif = evaluate_completeness(
        "Build a booking app that sends push notifications for appointments.",
        [
            RequirementItem(
                id="r1",
                title="Appointment Notifications",
                description="Push notifications for appointments.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="push notifications for appointments",
                evidence_status=EvidenceStatus.VERIFIED,
            )
        ],
        {"r1": "functional_scope"},
    )
    assert "req-gap-integrations" in {r.id for r in generic_notif.requirements}


def test_l1_semantic_coverage_for_exclusive_online_payments_timelines_budgets_hosts_and_single_role() -> None:
    """L1 semantic coverage resolves clearly stated policies without breaking bare Round 2 checks."""
    # Policy-scoped online payments only covers payments; bare 'online payments' stays uncovered
    only_online = evaluate_completeness(
        "Build an online store for digital books. We accept online payments only.",
        [
            RequirementItem(
                id="r-pay",
                title="Payment Policy",
                description="Customers pay online only.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="accept online payments only",
                evidence_status=EvidenceStatus.VERIFIED,
            )
        ],
    )
    assert "req-gap-payments" not in {r.id for r in only_online.requirements}

    # Written-out timeline, release date, spend limit, Cloudflare / internal servers, single-role internal tool
    full_internal = (
        "Build an internal inventory tool for warehouse staff only. "
        "Spend limit is ₹75,000 and we need to launch within two weeks. "
        "Deploy on Cloudflare Pages."
    )
    internal_outcome = evaluate_completeness(
        full_internal,
        [
            RequirementItem(
                id="r-tool",
                title="Warehouse Inventory Tool",
                description="Internal tool for warehouse staff only.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="internal inventory tool for warehouse staff only",
                evidence_status=EvidenceStatus.VERIFIED,
            )
        ],
    )
    internal_ids = {r.id for r in internal_outcome.requirements}
    assert "req-gap-budget" not in internal_ids
    assert "req-gap-timeline_constraints" not in internal_ids
    assert "req-gap-users_roles" not in internal_ids
    assert "req-gap-infrastructure_hosting" not in internal_ids

    release_outcome = evaluate_completeness(
        "Build a booking site. Release date is 15 May and it will be hosted on internal servers.",
        [],
    )
    release_ids = {r.id for r in release_outcome.requirements}
    assert "req-gap-timeline_constraints" not in release_ids
    assert "req-gap-infrastructure_hosting" not in release_ids


def test_l1_clause_scoped_payment_deferral_preserves_concrete_payment_clauses() -> None:
    """Unrelated 'and maybe ... later' subclauses do not negate concrete payment methods."""
    mixed_clause = evaluate_completeness(
        "Build an online shop. Accept Razorpay and maybe add gift cards later.",
        [],
    )
    assert "req-gap-payments" not in {r.id for r in mixed_clause.requirements}

    deferred_payment = evaluate_completeness(
        "Build an online shop. Maybe accept Razorpay and Stripe later.",
        [],
    )
    assert "req-gap-payments" in {r.id for r in deferred_payment.requirements}


def test_l1_prunes_redundant_gemini_missing_items_without_dropping_real_gaps_or_subfacets() -> None:
    """Redundant MISSING items already satisfied by verified multi-passage evidence are pruned cleanly."""
    request = (
        "Build an online store. Accept UPI and Razorpay. Spend limit is ₹75,000. "
        "I already own a domain name."
    )
    verified = [
        RequirementItem(
            id="r-pay",
            title="Checkout Gateways",
            description="Support checkout gateways.",
            status=RequirementStatus.CONFIRMED,
            evidence_items=[
                EvidenceItem(
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                    quote="Accept UPI and Razorpay",
                    start_offset=23,
                    end_offset=46,
                    verification_status=EvidenceStatus.VERIFIED,
                )
            ],
        ),
        RequirementItem(
            id="r-bud",
            title="Financial Cap",
            description="Client stated total spend limit.",
            status=RequirementStatus.CONFIRMED,
            evidence_items=[
                EvidenceItem(
                    source_id=EvidenceSourceId.ORIGINAL_REQUEST,
                    quote="Spend limit is ₹75,000",
                    start_offset=48,
                    end_offset=70,
                    verification_status=EvidenceStatus.VERIFIED,
                )
            ],
        ),
        RequirementItem(
            id="r-dom",
            title="Registered Domain",
            description="Client owns domain name.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="already own a domain name",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="r-dup-pay",
            title="Payment Gateway",
            description="Payment provider missing.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="r-dup-bud",
            title="Project Budget",
            description="Budget missing.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="r-real-host",
            title="Hosting Provider Selection",
            description="Where to host the store is unspecified.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        ),
    ]

    assert infer_requirement_subfacet(verified[0]) == "payments"
    assert infer_requirement_dimension(verified[1]) == "budget"
    assert infer_requirement_subfacet(verified[2], {"r-dom": "infrastructure_hosting"}) == "domain_ownership"
    assert infer_requirement_dimension(verified[2], {"r-dom": "infrastructure_hosting"}) == "infrastructure_hosting"

    outcome = evaluate_completeness(
        request,
        verified,
        category_by_id={"r-dom": "infrastructure_hosting"},
    )
    ids = {item.id for item in outcome.requirements}
    assert "r-dup-pay" not in ids
    assert "r-dup-bud" not in ids
    assert "req-gap-payments" not in ids
    assert "req-gap-budget" not in ids
    assert "r-real-host" in ids
    assert "req-gap-infrastructure_hosting" not in ids


def test_railway_subject_keeps_hosting_gap_while_railway_hosting_satisfies_it() -> None:
    """Minor 163/373: transport subjects mentioning Railway keep hosting open; PaaS hosting satisfies it."""
    ticket_app = evaluate_completeness(
        "Build an app for railway ticket reservations.",
        [],
    )
    assert "req-gap-infrastructure_hosting" in {r.id for r in ticket_app.requirements}

    rail_services = evaluate_completeness(
        "Build a portal for Indian railway services and booking.",
        [],
    )
    assert "req-gap-infrastructure_hosting" in {r.id for r in rail_services.requirements}

    deploy_railway = evaluate_completeness(
        "Build a booking portal and deploy on Railway.",
        [],
    )
    assert "req-gap-infrastructure_hosting" not in {r.id for r in deploy_railway.requirements}

    use_railway_hosting = evaluate_completeness(
        "Build a booking portal and use Railway hosting for this app.",
        [],
    )
    assert "req-gap-infrastructure_hosting" not in {r.id for r in use_railway_hosting.requirements}


@pytest.mark.parametrize(
    ("request_text", "expected_gap_open"),
    [
        ("Build an online shop. Accept Razorpay, maybe.", True),
        ("Build an online shop. Accept Razorpay, not yet decided.", True),
        ("Build an online shop. We have not yet selected Razorpay.", True),
        ("Build an online shop. Accept Razorpay, we might skip it.", True),
        ("Build an online shop. Accept Razorpay, TBD.", True),
        ("Build an online shop. Accept UPI, or maybe Razorpay.", True),
        ("Build an online shop. Accept Razorpay for a while, maybe later.", True),
        ("Build an online shop. Accept Razorpay, maybe add gift cards later.", False),
        ("Build an online shop. Accept Razorpay and maybe add gift cards later.", False),
    ],
)
def test_trailing_payment_qualifier_keeps_payment_gap_open(
    request_text: str,
    expected_gap_open: bool,
) -> None:
    """Minor 1098-1099 & 129: trailing qualifiers/reversals keep payments uncovered; additive proposals split cleanly."""
    outcome = evaluate_completeness(request_text, [])
    has_gap = "req-gap-payments" in {r.id for r in outcome.requirements}
    assert has_gap is expected_gap_open


def test_unclear_item_does_not_prune_distinct_missing_requirement_in_same_dimension() -> None:
    """Major #5: UNCLEAR items and single-facet CONFIRMED facts never prune distinct undecided MISSING items."""
    # 1. UNCLEAR delivery fee + MISSING courier partners -> preserve MISSING courier without synthetic duplicate
    delivery_outcome = evaluate_completeness(
        "Build an e-commerce store. Customers will pay online.",
        [
            RequirementItem(
                id="req-del-fee",
                title="Delivery Fees",
                description="Delivery fees need clarification.",
                status=RequirementStatus.UNCLEAR,
                evidence_quote="e-commerce store",
                evidence_status=EvidenceStatus.VERIFIED,
            ),
            RequirementItem(
                id="req-courier",
                title="Courier Partners",
                description="Courier partners and serviceable zones are unspecified.",
                status=RequirementStatus.MISSING,
                evidence_quote=None,
                evidence_status=EvidenceStatus.NOT_APPLICABLE,
            ),
        ],
        category_by_id={"req-del-fee": "delivery_fulfillment", "req-courier": "delivery_fulfillment"},
    )
    delivery_ids = {r.id for r in delivery_outcome.requirements}
    assert "req-courier" in delivery_ids
    assert "req-gap-delivery_fulfillment" not in delivery_ids

    # 2. Partial CONFIRMED delivery (zones + charges only, no courier method) preserves MISSING courier selection
    partial_delivery = evaluate_completeness(
        "Build an e-commerce store. Ship nationwide with flat ₹50 shipping.",
        [
            RequirementItem(
                id="req-zones",
                title="Shipping Coverage",
                description="Ship nationwide.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="Ship nationwide",
                evidence_status=EvidenceStatus.VERIFIED,
            ),
            RequirementItem(
                id="req-flat",
                title="Shipping Charges",
                description="Flat ₹50 shipping fee.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="flat ₹50 shipping",
                evidence_status=EvidenceStatus.VERIFIED,
            ),
            RequirementItem(
                id="req-courier-partner",
                title="Courier Partners Selection",
                description="Which courier partner will deliver orders?",
                status=RequirementStatus.MISSING,
                evidence_quote=None,
                evidence_status=EvidenceStatus.NOT_APPLICABLE,
            ),
        ],
        category_by_id={
            "req-zones": "delivery_fulfillment",
            "req-flat": "delivery_fulfillment",
            "req-courier-partner": "delivery_fulfillment",
        },
    )
    assert "req-courier-partner" in {r.id for r in partial_delivery.requirements}

    # 3. CONFIRMED UPI preserves MISSING refund window while pruning duplicate broad Payment Gateway item
    pay_confirmed_partial = evaluate_completeness(
        "Build an e-commerce store accepting UPI.",
        [
            RequirementItem(
                id="req-upi",
                title="UPI Payments",
                description="Accept UPI payments.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="accepting UPI",
                evidence_status=EvidenceStatus.VERIFIED,
            ),
            RequirementItem(
                id="req-refund",
                title="Refund Window Policy",
                description="Refund and cancellation policy is unspecified.",
                status=RequirementStatus.MISSING,
                evidence_quote=None,
                evidence_status=EvidenceStatus.NOT_APPLICABLE,
            ),
            RequirementItem(
                id="req-dup-gateway",
                title="Payment Gateway",
                description="Payment gateway provider unspecified.",
                status=RequirementStatus.MISSING,
                evidence_quote=None,
                evidence_status=EvidenceStatus.NOT_APPLICABLE,
            ),
        ],
        category_by_id={
            "req-upi": "payments",
            "req-refund": "payments",
            "req-dup-gateway": "payments",
        },
    )
    pay_ids = {r.id for r in pay_confirmed_partial.requirements}
    assert "req-refund" in pay_ids
    assert "req-dup-gateway" not in pay_ids

    # 4. UNCLEAR payment sub-topic preserves MISSING Payment gateway selection
    pay_unclear_sibling = evaluate_completeness(
        "Build an online store.",
        [
            RequirementItem(
                id="req-tax",
                title="Checkout tax uncertainty",
                description="Tax calculation approach is unclear.",
                status=RequirementStatus.UNCLEAR,
                evidence_quote="online store",
                evidence_status=EvidenceStatus.VERIFIED,
            ),
            RequirementItem(
                id="req-gateway",
                title="Payment gateway selection",
                description="Payment gateway not yet chosen.",
                status=RequirementStatus.MISSING,
                evidence_quote=None,
                evidence_status=EvidenceStatus.NOT_APPLICABLE,
            ),
        ],
        category_by_id={"req-tax": "payments", "req-gateway": "payments"},
    )
    assert "req-gateway" in {r.id for r in pay_unclear_sibling.requirements}

    # 5. Sub-decision & concrete guards across security, design, hosting, and integrations
    multi_dim_outcome = evaluate_completeness(
        (
            "Build a portal with GDPR compliance, responsive layout, existing DNS records, "
            "WhatsApp notifications, and may add CRM later."
        ),
        [
            RequirementItem(
                id="r-gdpr",
                title="GDPR Compliance",
                description="Must comply with GDPR.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="GDPR compliance",
                evidence_status=EvidenceStatus.VERIFIED,
            ),
            RequirementItem(
                id="r-mfa-miss",
                title="SSO and MFA Policy",
                description="Whether SSO and MFA are required is unspecified.",
                status=RequirementStatus.MISSING,
                evidence_quote=None,
                evidence_status=EvidenceStatus.NOT_APPLICABLE,
            ),
            RequirementItem(
                id="r-ux",
                title="Responsive Layout",
                description="Responsive layout required.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="responsive layout",
                evidence_status=EvidenceStatus.VERIFIED,
            ),
            RequirementItem(
                id="r-brand-miss",
                title="Brand Guidelines",
                description="Brand guidelines and visual assets are missing.",
                status=RequirementStatus.MISSING,
                evidence_quote=None,
                evidence_status=EvidenceStatus.NOT_APPLICABLE,
            ),
            RequirementItem(
                id="r-dns",
                title="Existing DNS Records",
                description="Existing DNS records are managed internally.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="existing DNS records",
                evidence_status=EvidenceStatus.VERIFIED,
            ),
            RequirementItem(
                id="r-host-miss",
                title="Hosting Provider Selection",
                description="Where to host is undecided.",
                status=RequirementStatus.MISSING,
                evidence_quote=None,
                evidence_status=EvidenceStatus.NOT_APPLICABLE,
            ),
            RequirementItem(
                id="r-wa",
                title="WhatsApp Notifications",
                description="Send WhatsApp notifications.",
                status=RequirementStatus.CONFIRMED,
                evidence_quote="WhatsApp notifications",
                evidence_status=EvidenceStatus.VERIFIED,
            ),
            RequirementItem(
                id="r-email-miss",
                title="Email Notification Provider",
                description="Email notification provider not specified.",
                status=RequirementStatus.MISSING,
                evidence_quote=None,
                evidence_status=EvidenceStatus.NOT_APPLICABLE,
            ),
            RequirementItem(
                id="r-crm-miss",
                title="CRM Sync",
                description="CRM sync scope not confirmed.",
                status=RequirementStatus.MISSING,
                evidence_quote=None,
                evidence_status=EvidenceStatus.NOT_APPLICABLE,
            ),
        ],
        category_by_id={
            "r-gdpr": "security_privacy",
            "r-mfa-miss": "security_privacy",
            "r-ux": "design_ux",
            "r-brand-miss": "design_ux",
            "r-dns": "infrastructure_hosting",
            "r-host-miss": "infrastructure_hosting",
            "r-wa": "integrations",
            "r-email-miss": "integrations",
            "r-crm-miss": "integrations",
        },
    )
    multi_ids = {r.id for r in multi_dim_outcome.requirements}
    assert {"r-mfa-miss", "r-brand-miss", "r-host-miss", "r-email-miss", "r-crm-miss"}.issubset(
        multi_ids
    )


def test_order_tracking_and_domain_missing_keep_separate_logistics_and_hosting_questions() -> None:
    """Major #6 & domain sibling: tracking and domain ownership MISSING items stay separate from logistics/hosting prompts."""
    store_request = "Build an online store selling books with UPI payments."
    tracking_missing = RequirementItem(
        id="req-track",
        title="Order Tracking Functionality",
        description="Clarify what order tracking capabilities customers need.",
        status=RequirementStatus.MISSING,
        evidence_quote=None,
        evidence_status=EvidenceStatus.NOT_APPLICABLE,
    )
    store_item = RequirementItem(
        id="req-store",
        title="Online Storefront",
        description="Sell books online with UPI.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="online store selling books with UPI payments",
        evidence_status=EvidenceStatus.VERIFIED,
    )

    outcome = evaluate_completeness(store_request, [store_item, tracking_missing])
    assert "req-track" not in outcome.suggested_questions
    assert "req-gap-delivery_fulfillment" in outcome.suggested_questions

    questions, _ = build_clarification_questions(
        outcome.requirements,
        suggested_questions=outcome.suggested_questions,
    )
    by_target = {q.target_item_id: q.question for q in questions}
    assert "req-track" in by_target
    assert "req-gap-delivery_fulfillment" in by_target
    assert "order tracking functionality" in by_target["req-track"].lower()
    assert "shipping coverage" in by_target["req-gap-delivery_fulfillment"].lower()

    # Sibling: MISSING domain ownership (both category-less and categorized) stays separate from hosting gap
    for domain_cat in ({}, {"req-dom": "infrastructure_hosting"}):
        domain_missing = RequirementItem(
            id="req-dom",
            title="Domain Ownership",
            description="Clarify domain ownership details.",
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
        )
        host_outcome = evaluate_completeness(
            "Build a company booking portal.",
            [domain_missing],
            category_by_id=domain_cat,
        )
        assert "req-dom" not in host_outcome.suggested_questions
        assert "req-gap-infrastructure_hosting" in host_outcome.suggested_questions
        host_questions, _ = build_clarification_questions(
            host_outcome.requirements,
            suggested_questions=host_outcome.suggested_questions,
            category_by_id=domain_cat,
        )
        host_by_target = {q.target_item_id: q.question for q in host_questions}
        assert "req-dom" in host_by_target
        assert "req-gap-infrastructure_hosting" in host_by_target
        assert host_by_target["req-dom"] != host_by_target["req-gap-infrastructure_hosting"]


def test_l1_pruning_uses_secondary_evidence_items_passages_not_only_primary_quote() -> None:
    """Nitpick 2210-2218: pruning inspects secondary evidence_items passages even when primary quote & request are neutral."""
    neutral_request = "Build a portal for our team."
    ev_pay_primary = EvidenceItem(
        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
        quote="Build a portal",
        start_offset=0,
        end_offset=14,
        verification_status=EvidenceStatus.VERIFIED,
    )
    ev_pay_secondary = EvidenceItem(
        source_id=EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE,
        quote="Accept UPI and Razorpay",
        start_offset=0,
        end_offset=23,
        verification_status=EvidenceStatus.VERIFIED,
    )
    ev_bud_primary = EvidenceItem(
        source_id=EvidenceSourceId.ORIGINAL_REQUEST,
        quote="Agreed project terms",
        start_offset=0,
        end_offset=20,
        verification_status=EvidenceStatus.VERIFIED,
    )
    ev_bud_secondary = EvidenceItem(
        source_id=EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE,
        quote="Spend limit is ₹75,000",
        start_offset=0,
        end_offset=22,
        verification_status=EvidenceStatus.VERIFIED,
    )
    dup_pay = RequirementItem(
        id="r-dup-pay",
        title="Payment Gateway",
        description="Payment provider missing.",
        status=RequirementStatus.MISSING,
        evidence_quote=None,
        evidence_status=EvidenceStatus.NOT_APPLICABLE,
    )
    dup_bud = RequirementItem(
        id="r-dup-bud",
        title="Project Budget",
        description="Budget missing.",
        status=RequirementStatus.MISSING,
        evidence_quote=None,
        evidence_status=EvidenceStatus.NOT_APPLICABLE,
    )

    without_secondary = evaluate_completeness(
        neutral_request,
        [
            RequirementItem(
                id="r-pay",
                title="Portal checkout capability",
                description="Confirmed capability.",
                status=RequirementStatus.CONFIRMED,
                evidence_items=[ev_pay_primary],
            ),
            RequirementItem(
                id="r-bud",
                title="Commercial agreement",
                description="Agreed project terms.",
                status=RequirementStatus.CONFIRMED,
                evidence_items=[ev_bud_primary],
            ),
            dup_pay,
            dup_bud,
        ],
    )
    assert {"r-dup-pay", "r-dup-bud"}.issubset({r.id for r in without_secondary.requirements})

    with_secondary = evaluate_completeness(
        neutral_request,
        [
            RequirementItem(
                id="r-pay",
                title="Portal checkout capability",
                description="Confirmed capability.",
                status=RequirementStatus.CONFIRMED,
                evidence_items=[ev_pay_primary, ev_pay_secondary],
            ),
            RequirementItem(
                id="r-bud",
                title="Commercial agreement",
                description="Agreed project terms.",
                status=RequirementStatus.CONFIRMED,
                evidence_items=[ev_bud_primary, ev_bud_secondary],
            ),
            dup_pay,
            dup_bud,
        ],
    )
    with_sec_ids = {r.id for r in with_secondary.requirements}
    assert "r-dup-pay" not in with_sec_ids
    assert "r-dup-bud" not in with_sec_ids


def test_confirmed_upi_preserves_missing_stripe_integration() -> None:
    """CONFIRMED UPI payments must not prune a distinct MISSING Stripe Integration item."""
    req_upi = RequirementItem(
        id="r-upi",
        title="Accept UPI Payments",
        description="Customers can pay via UPI at checkout.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Accept UPI payments",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    missing_stripe = RequirementItem(
        id="m-stripe",
        title="Stripe Integration",
        description="Confirm whether Stripe card payments should also be supported.",
        status=RequirementStatus.MISSING,
    )

    outcome_standalone = evaluate_completeness(
        "Build an e-commerce store. Accept UPI payments.",
        [req_upi, missing_stripe],
        category_by_id={"r-upi": "payments", "m-stripe": "payments"},
    )
    outcome_tentative = evaluate_completeness(
        "Build an e-commerce store. Accept UPI payments. We might add Stripe later.",
        [req_upi, missing_stripe],
        category_by_id={"r-upi": "payments", "m-stripe": "payments"},
    )

    assert "m-stripe" in {r.id for r in outcome_standalone.requirements}
    assert "m-stripe" in {r.id for r in outcome_tentative.requirements}


def test_confirmed_upi_preserves_missing_refund_window_policy() -> None:
    """CONFIRMED UPI payments preserve distinct MISSING Refund Window Policy without raw/undecided leakage."""
    req_upi = RequirementItem(
        id="r-upi",
        title="Accept UPI Payments",
        description="Accept UPI payments at checkout.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Accept UPI payments",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    missing_refund = RequirementItem(
        id="m-refund",
        title="Refund Window Policy",
        description="Define refund window policy and eligibility rules for cancelled orders.",
        status=RequirementStatus.MISSING,
    )

    outcome = evaluate_completeness(
        "Build an e-commerce store. Accept UPI payments. Refunds are undecided.",
        [req_upi, missing_refund],
        category_by_id={"r-upi": "payments", "m-refund": "payments"},
    )

    assert "m-refund" in {r.id for r in outcome.requirements}


def test_confirmed_budget_amount_preserves_missing_pricing_structure_and_retainer() -> None:
    """Confirmed total budget cap preserves distinct MISSING Pricing Structure and Milestone Retainer."""
    req_budget = RequirementItem(
        id="r-budget",
        title="Project Budget",
        description="Total budget is $10,000.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Budget is $10,000",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    missing_pricing = RequirementItem(
        id="m-pricing",
        title="Pricing Structure and Milestone Retainer",
        description="Define commercial pricing structure, advance split, and milestone retainer terms.",
        status=RequirementStatus.MISSING,
    )

    outcome_with_item = evaluate_completeness(
        "Build a web platform. Budget is $10,000.",
        [req_budget, missing_pricing],
        category_by_id={"r-budget": "budget", "m-pricing": "budget"},
    )
    outcome_fallback = evaluate_completeness(
        "Build a web platform. Budget is $10,000.",
        [missing_pricing],
        category_by_id={"m-pricing": "budget"},
    )

    assert "m-pricing" in {r.id for r in outcome_with_item.requirements}
    assert "m-pricing" in {r.id for r in outcome_fallback.requirements}


def test_confirmed_timeline_preserves_missing_release_milestones_and_cadence() -> None:
    """Confirmed launch window preserves distinct MISSING Release Milestones and Cadence."""
    req_timeline = RequirementItem(
        id="r-timeline",
        title="Launch Timeline",
        description="Launch within 6 weeks.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Launch within 6 weeks",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    missing_milestones = RequirementItem(
        id="m-milestones",
        title="Release Milestones and Cadence",
        description="Confirm phase breakdown, sprint milestones, and release cadence.",
        status=RequirementStatus.MISSING,
    )

    outcome_with_item = evaluate_completeness(
        "Build an internal portal. Launch within 6 weeks.",
        [req_timeline, missing_milestones],
        category_by_id={"r-timeline": "timeline_constraints", "m-milestones": "timeline_constraints"},
    )
    outcome_fallback = evaluate_completeness(
        "Build an internal portal. Launch within 6 weeks.",
        [missing_milestones],
        category_by_id={"m-milestones": "timeline_constraints"},
    )

    assert "m-milestones" in {r.id for r in outcome_with_item.requirements}
    assert "m-milestones" in {r.id for r in outcome_fallback.requirements}


def test_confirmed_roles_preserve_missing_granular_permissions_and_rbac() -> None:
    """High-level roles covering Admin and Customer do not prune MISSING Granular Permissions and RBAC."""
    missing_rbac = RequirementItem(
        id="m-rbac",
        title="Granular Permissions and RBAC",
        description="Define role-based access control matrix and granular permissions per action.",
        status=RequirementStatus.MISSING,
    )

    outcome_prose_roles = evaluate_completeness(
        "Build an e-commerce site with Admin dashboard and customer accounts.",
        [missing_rbac],
        category_by_id={"m-rbac": "users_roles"},
    )

    confirmed_roles = [
        RequirementItem(
            id="r-admin",
            title="Admin Dashboard Access",
            description="Include an Admin dashboard for staff.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Admin dashboard",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="r-customer",
            title="Customer Accounts",
            description="Customers can register customer accounts.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="customer accounts",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
    ]
    outcome_confirmed_items = evaluate_completeness(
        "Build an e-commerce site with Admin dashboard and customer accounts.",
        [*confirmed_roles, missing_rbac],
        category_by_id={
            "r-admin": "users_roles",
            "r-customer": "users_roles",
            "m-rbac": "users_roles",
        },
    )

    assert "m-rbac" in {r.id for r in outcome_prose_roles.requirements}
    assert "m-rbac" in {r.id for r in outcome_confirmed_items.requirements}


def test_budget_tagged_commercial_payment_terms_not_classified_as_payments() -> None:
    """Budget-tagged Commercial Payment Terms stays classified under budget instead of payments."""
    req_upi = RequirementItem(
        id="r-upi",
        title="Accept UPI Payments",
        description="Accept UPI checkout payments.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Accept UPI payments",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    req_budget = RequirementItem(
        id="r-budget",
        title="Budget Cap",
        description="Budget is $10,000.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Budget is $10,000",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    commercial_terms = RequirementItem(
        id="m-comm-terms",
        title="Commercial Payment Terms",
        description="Confirm milestone retainer and commercial payment terms for project invoices.",
        status=RequirementStatus.MISSING,
    )
    categories = {
        "r-upi": "payments",
        "r-budget": "budget",
        "m-comm-terms": "budget",
    }

    assert infer_requirement_subfacet(commercial_terms, categories) == "budget"
    outcome = evaluate_completeness(
        "Build a store. Accept UPI payments. Budget is $10,000.",
        [req_upi, req_budget, commercial_terms],
        category_by_id=categories,
    )
    assert "m-comm-terms" in {r.id for r in outcome.requirements}


def test_redundant_missing_decisions_still_pruned_positive_controls() -> None:
    """Positive controls: genuinely redundant MISSING items answered by confirmed evidence are still pruned."""
    req_upi = RequirementItem(
        id="r-upi",
        title="Accept UPI",
        description="Accept UPI payments at checkout.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Accept UPI",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    dup_upi = RequirementItem(
        id="m-dup-upi",
        title="UPI Support",
        description="Confirm UPI payment support.",
        status=RequirementStatus.MISSING,
    )
    dup_generic_pay = RequirementItem(
        id="m-dup-pay",
        title="Payment Methods",
        description="Clarify supported online payment methods.",
        status=RequirementStatus.MISSING,
    )
    pay_outcome = evaluate_completeness(
        "Build a store and accept UPI.",
        [req_upi, dup_upi, dup_generic_pay],
        category_by_id={
            "r-upi": "payments",
            "m-dup-upi": "payments",
            "m-dup-pay": "payments",
        },
    )
    pay_ids = {r.id for r in pay_outcome.requirements}
    assert "m-dup-upi" not in pay_ids
    assert "m-dup-pay" not in pay_ids

    req_budget = RequirementItem(
        id="r-budget",
        title="Project Budget",
        description="Budget is $10,000.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Budget is $10,000",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    dup_budget = RequirementItem(
        id="m-dup-budget",
        title="Project Budget",
        description="Confirm target budget amount.",
        status=RequirementStatus.MISSING,
    )
    req_timeline = RequirementItem(
        id="r-time",
        title="Launch Timeline",
        description="Launch within 6 weeks.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Launch within 6 weeks",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    dup_timeline = RequirementItem(
        id="m-dup-time",
        title="Launch Timeline",
        description="Confirm target launch date.",
        status=RequirementStatus.MISSING,
    )
    dup_outcome = evaluate_completeness(
        "Build a portal. Budget is $10,000. Launch within 6 weeks.",
        [req_budget, dup_budget, req_timeline, dup_timeline],
        category_by_id={
            "r-budget": "budget",
            "m-dup-budget": "budget",
            "r-time": "timeline_constraints",
            "m-dup-time": "timeline_constraints",
        },
    )
    dup_ids = {r.id for r in dup_outcome.requirements}
    assert "m-dup-budget" not in dup_ids
    assert "m-dup-time" not in dup_ids

    req_pricing_confirmed = RequirementItem(
        id="r-pricing",
        title="Budget and Schedule",
        description="Budget is $10,000 with 50% advance and 50% on delivery.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Budget is $10,000 with 50% advance and 50% on delivery",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    dup_pricing = RequirementItem(
        id="m-dup-pricing",
        title="Pricing Structure and Milestone Retainer",
        description="Define pricing structure and milestone retainer terms.",
        status=RequirementStatus.MISSING,
    )
    pricing_outcome = evaluate_completeness(
        "Build a portal. Budget is $10,000 with 50% advance and 50% on delivery.",
        [req_pricing_confirmed, dup_pricing],
        category_by_id={"r-pricing": "budget", "m-dup-pricing": "budget"},
    )
    assert "m-dup-pricing" not in {r.id for r in pricing_outcome.requirements}


def test_denied_payment_provider_not_treated_as_confirmed_and_upi_duplicate_still_pruned() -> None:
    """Wave 2 (#1): 'Accept UPI. Do not use Stripe in the prototype.' keeps MISSING Stripe while pruning UPI duplicates."""
    for separator in (". ", ", "):
        request = f"Build an e-commerce store. Accept UPI{separator}Do not use Stripe in the prototype."
        confirmed_pay = RequirementItem(
            id="r-pay",
            title="Checkout Payments",
            description="Accept UPI.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote=f"Accept UPI{separator}Do not use Stripe in the prototype",
            evidence_status=EvidenceStatus.VERIFIED,
        )
        missing_stripe = RequirementItem(
            id="m-stripe",
            title="Stripe integration for production",
            description="Clarify whether Stripe integration is needed for production checkout.",
            status=RequirementStatus.MISSING,
        )
        dup_upi = RequirementItem(
            id="m-dup-upi",
            title="UPI Payment Support",
            description="Confirm UPI payment gateway support.",
            status=RequirementStatus.MISSING,
        )
        outcome = evaluate_completeness(
            request,
            [confirmed_pay, missing_stripe, dup_upi],
            category_by_id={
                "r-pay": "payments",
                "m-stripe": "payments",
                "m-dup-upi": "payments",
            },
        )
        out_ids = {r.id for r in outcome.requirements}
        assert "m-stripe" in out_ids
        assert "m-dup-upi" not in out_ids

    # Denied-only request fallback never suppresses payment discovery
    denied_only_req = "Build an e-commerce store. Do not use Stripe in the prototype."
    denied_only_out = evaluate_completeness(denied_only_req, [])
    assert "req-gap-payments" in {r.id for r in denied_only_out.requirements}


def test_deposit_does_not_suppress_milestone_schedule_retainer_pricing_model_or_invoicing() -> None:
    """Wave 2 (#2): '50% deposit before work starts' prunes deposit terms but keeps milestone/retainer/model/invoicing."""
    request = "Build a client portal. Budget is $10,000 with a 50% deposit before work starts."
    confirmed_budget = RequirementItem(
        id="r-budget",
        title="Budget and Deposit",
        description="Budget is $10,000 with a 50% deposit before work starts.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Budget is $10,000 with a 50% deposit before work starts",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    missing_items = [
        RequirementItem(
            id="m-deposit",
            title="Upfront Deposit Terms",
            description="Confirm upfront deposit percentage before work starts.",
            status=RequirementStatus.MISSING,
        ),
        RequirementItem(
            id="m-ms",
            title="Milestone Payment Schedule",
            description="Define milestone payment schedule for subsequent phases.",
            status=RequirementStatus.MISSING,
        ),
        RequirementItem(
            id="m-retainer",
            title="Monthly Retainer",
            description="Confirm ongoing monthly retainer terms.",
            status=RequirementStatus.MISSING,
        ),
        RequirementItem(
            id="m-model",
            title="Pricing Model",
            description="Clarify fixed-price vs time and materials pricing model.",
            status=RequirementStatus.MISSING,
        ),
        RequirementItem(
            id="m-invoice",
            title="Invoicing Schedule",
            description="Define invoicing schedule and billing cycle.",
            status=RequirementStatus.MISSING,
        ),
    ]
    cats = {r.id: "budget" for r in [confirmed_budget, *missing_items]}
    outcome = evaluate_completeness(request, [confirmed_budget, *missing_items], category_by_id=cats)
    out_ids = {r.id for r in outcome.requirements}

    assert "m-deposit" not in out_ids
    assert {"m-ms", "m-retainer", "m-model", "m-invoice"} <= out_ids


def test_no_shipping_fees_not_treated_as_pickup_only_while_real_pickup_only_still_prunes() -> None:
    """Wave 2 (#3): 'No shipping fees' preserves courier partner gap while genuine pickup-only still prunes it."""
    free_fee_request = "Build an online shop with nationwide shipping. No shipping fees."
    confirmed_ship = RequirementItem(
        id="r-ship",
        title="Nationwide Free Shipping",
        description="Offer nationwide shipping with no shipping fees.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="nationwide shipping. No shipping fees",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    missing_courier = RequirementItem(
        id="m-courier",
        title="Courier partner selection",
        description="Which courier or fulfillment partner will ship nationwide orders?",
        status=RequirementStatus.MISSING,
    )

    free_fee_outcome = evaluate_completeness(
        free_fee_request,
        [confirmed_ship, missing_courier],
        category_by_id={"r-ship": "delivery_fulfillment", "m-courier": "delivery_fulfillment"},
    )
    assert "m-courier" in {r.id for r in free_fee_outcome.requirements}

    # Positive control: genuine pickup-only suppresses courier selection
    pickup_request = "Build an online shop with local pickup only."
    confirmed_pickup = RequirementItem(
        id="r-pickup",
        title="Local Pickup Only",
        description="Orders use local pickup only.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="local pickup only",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    pickup_outcome = evaluate_completeness(
        pickup_request,
        [confirmed_pickup, missing_courier],
        category_by_id={"r-pickup": "delivery_fulfillment", "m-courier": "delivery_fulfillment"},
    )
    assert "m-courier" not in {r.id for r in pickup_outcome.requirements}


def test_categoryless_hosting_provider_and_deployment_ownership_receive_distinct_questions() -> None:
    """Wave 2 (#4): Category-less MISSING Hosting Provider and Deployment Ownership keep separate questions."""
    from app.services.brief_builder import build_clarification_questions

    m_host = RequirementItem(
        id="m-host",
        title="Hosting Provider",
        description="Hosting provider has not been specified.",
        status=RequirementStatus.MISSING,
    )
    m_own = RequirementItem(
        id="m-own",
        title="Deployment Ownership",
        description="Clarify who manages deployment and hosting setup.",
        status=RequirementStatus.MISSING,
    )

    for ordered in ([m_host, m_own], [m_own, m_host]):
        outcome = evaluate_completeness("Build a customer portal.", ordered)
        questions, warnings = build_clarification_questions(
            outcome.requirements,
            suggested_questions=outcome.suggested_questions,
        )
        assert warnings == []
        by_target = {q.target_item_id: q.question for q in questions}
        assert {"m-host", "m-own"} <= set(by_target)
        assert by_target["m-host"] != by_target["m-own"]


def test_l2_cross_domain_internal_not_applicable_and_contextual_rationales_matrix() -> None:
    """Exit gate L2: Internal 4-state DimensionAssessment and contextual reasons work across 6 distinct domains."""
    cases = [
        (
            "ecommerce",
            "Build an e-commerce store for selling handmade leather bags with UPI.",
            {"payments", "delivery_fulfillment", "security_privacy"},
            set(),
        ),
        (
            "healthcare",
            "Build a clinic doctor appointment portal for patient scheduling.",
            {"security_privacy", "users_roles"},
            {"payments", "delivery_fulfillment"},
        ),
        (
            "portfolio",
            "Create a personal portfolio site to display my photography and bio.",
            {"functional_scope", "budget"},
            {"payments", "delivery_fulfillment", "security_privacy", "integrations"},
        ),
        (
            "api_cli",
            "Build a local Python CLI tool distributed as a PyPI package for JSON validation.",
            {"budget", "timeline_constraints"},
            {"design_ux", "payments", "delivery_fulfillment", "infrastructure_hosting", "users_roles"},
        ),
        (
            "internal_tool",
            "Build an internal HR attendance and leave tracking portal for employees.",
            {"users_roles", "security_privacy"},
            {"payments", "delivery_fulfillment"},
        ),
        (
            "saas",
            "Build a B2B SaaS subscription dashboard with team workspaces and billing.",
            {"payments", "integrations", "security_privacy"},
            {"delivery_fulfillment"},
        ),
    ]

    for expected_domain, request, expected_applicable, expected_na in cases:
        req = RequirementItem(
            id="r-core",
            title="Core Project Capability",
            description=request,
            status=RequirementStatus.CONFIRMED,
            evidence_quote=request[:45],
            evidence_status=EvidenceStatus.VERIFIED,
        )
        outcome = evaluate_completeness(
            request,
            [req],
            category_by_id={"r-core": "functional_scope"},
        )
        assert outcome.context_profile is not None, expected_domain
        assert outcome.context_profile.domain == expected_domain, expected_domain
        by_dim = {a.dimension_id: a for a in outcome.dimension_assessments}
        assert len(by_dim) == 12, expected_domain
        for dim_id in expected_applicable:
            assert by_dim[dim_id].applicable is True, f"{expected_domain}:{dim_id}"
            assert by_dim[dim_id].status in {"CONFIRMED", "UNCLEAR", "MISSING"}
            assert by_dim[dim_id].context_reason.strip()
        for dim_id in expected_na:
            assert by_dim[dim_id].applicable is False, f"{expected_domain}:{dim_id}"
            assert by_dim[dim_id].status == "NOT_APPLICABLE", f"{expected_domain}:{dim_id}"
            assert "not applicable" in by_dim[dim_id].context_reason.lower()


def test_l2_internal_not_applicable_states_and_cli_domain_accuracy() -> None:
    """L2: Local CLI/library utility marks UI, payments, delivery, hosting, and users_roles as NOT_APPLICABLE internally."""
    cli_request = (
        "Build a local Python CLI tool distributed as a PyPI package to validate OpenAPI schemas cleanly."
    )
    confirmed_cli = RequirementItem(
        id="req-cli",
        title="OpenAPI schema validation CLI",
        description="Local Python CLI tool and PyPI package to validate OpenAPI schemas.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="local Python CLI tool distributed as a PyPI package to validate OpenAPI schemas",
        evidence_status=EvidenceStatus.VERIFIED,
    )

    outcome = evaluate_completeness(
        cli_request,
        [confirmed_cli],
        category_by_id={"req-cli": "functional_scope"},
    )
    assert outcome.context_profile is not None
    assert outcome.context_profile.domain == "api_cli"
    assert outcome.context_profile.is_local_cli_or_library is True

    by_dim = {item.dimension_id: item for item in outcome.dimension_assessments}
    assert len(by_dim) == 12
    for expected_na in (
        "design_ux",
        "payments",
        "delivery_fulfillment",
        "infrastructure_hosting",
        "users_roles",
    ):
        assert by_dim[expected_na].status == "NOT_APPLICABLE"
        assert by_dim[expected_na].applicable is False
        assert "Not applicable" in by_dim[expected_na].context_reason

    gap_ids = {item.id for item in outcome.requirements if item.id.startswith("req-gap-")}
    assert "req-gap-design_ux" not in gap_ids
    assert "req-gap-payments" not in gap_ids
    assert "req-gap-delivery_fulfillment" not in gap_ids
    assert "req-gap-infrastructure_hosting" not in gap_ids
    assert "req-gap-users_roles" not in gap_ids
    assert {"req-gap-budget", "req-gap-timeline_constraints"} <= gap_ids
    assert all(
        item.status == RequirementStatus.MISSING
        and item.evidence_status == EvidenceStatus.NOT_APPLICABLE
        for item in outcome.requirements
        if item.id.startswith("req-gap-")
    )


def test_l2_context_grounded_explanations_differ_by_domain_and_preserve_three_states() -> None:
    """L2: Synthetic MISSING findings explain why they matter in healthcare, accessible portal, and ecommerce contexts."""
    clinic_request = "Build an online clinic patient booking portal for appointment scheduling."
    clinic_confirmed = RequirementItem(
        id="req-clinic",
        title="Patient booking portal",
        description="Online clinic appointment scheduling for patients.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="clinic patient booking portal",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    clinic_outcome = evaluate_completeness(
        clinic_request,
        [clinic_confirmed],
        category_by_id={"req-clinic": "functional_scope"},
    )
    assert clinic_outcome.context_profile is not None
    assert clinic_outcome.context_profile.domain == "healthcare"
    assert clinic_outcome.context_profile.regulated_compliance is True

    clinic_by_id = {item.id: item for item in clinic_outcome.requirements}
    sec_gap = clinic_by_id["req-gap-security_privacy"]
    assert sec_gap.status == RequirementStatus.MISSING
    assert sec_gap.evidence_note is not None
    assert "healthcare" in sec_gap.evidence_note.lower()
    assert "hipaa" in sec_gap.evidence_note.lower() or "compliance" in sec_gap.evidence_note.lower()

    portal_request = "Build a public civic services portal that is WCAG accessible for screen reader users."
    portal_confirmed = RequirementItem(
        id="req-portal",
        title="Public civic portal",
        description="Public portal requiring WCAG screen reader accessibility.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="public civic services portal that is WCAG accessible for screen reader users",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    portal_outcome = evaluate_completeness(
        portal_request,
        [portal_confirmed],
        category_by_id={"req-portal": "functional_scope"},
    )
    assert portal_outcome.context_profile is not None
    assert portal_outcome.context_profile.accessibility_critical is True
    assert "accessibility" in portal_outcome.dimension_reasons["design_ux"].lower()

    # Negative / internal NOT_APPLICABLE check for static portfolio with no commerce/integrations/sensitive data
    portfolio_request = "Create a personal portfolio website showcasing my typography work."
    portfolio_confirmed = RequirementItem(
        id="req-port",
        title="Typography portfolio",
        description="Showcase personal typography work.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="personal portfolio website showcasing my typography work",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    portfolio_outcome = evaluate_completeness(
        portfolio_request,
        [portfolio_confirmed],
        category_by_id={"req-port": "functional_scope"},
    )
    assert portfolio_outcome.context_profile is not None
    assert portfolio_outcome.context_profile.domain == "portfolio"
    port_assess = {a.dimension_id: a for a in portfolio_outcome.dimension_assessments}
    assert port_assess["payments"].status == "NOT_APPLICABLE"
    assert port_assess["delivery_fulfillment"].status == "NOT_APPLICABLE"
    assert port_assess["security_privacy"].status == "NOT_APPLICABLE"
    assert port_assess["functional_scope"].status == "CONFIRMED"


def test_cod_order_threshold_below_2000_does_not_satisfy_project_budget() -> None:
    """COD order threshold ('below ₹2,000') must never mark total project budget covered."""
    from app.services.completeness import _budget_covered, _has_concrete_project_budget, resolved_confirmed_subfacets

    cod_quote = "Cash on delivery should remain available only for orders below ₹2,000."
    assert _has_concrete_project_budget(cod_quote) is False
    assert _has_concrete_project_budget("Shipping costs ₹50 for orders below ₹2,000.") is False
    assert _has_concrete_project_budget("Project budget up to ₹50,000 for MVP delivery.") is True
    assert _has_concrete_project_budget("Total budget is $15,000 and COD is limited below $50.") is True

    cod_item = RequirementItem(
        id="req-cod-cond",
        title="Conditional Cash on Delivery",
        description="Cash on delivery only for orders below ₹2,000.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote=cod_quote,
        evidence_status=EvidenceStatus.VERIFIED,
        evidence_items=[
            EvidenceItem(
                source_id=EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE,
                quote=cod_quote,
                start_offset=0,
                end_offset=len(cod_quote),
                verification_status=EvidenceStatus.VERIFIED,
            )
        ],
    )
    assert infer_requirement_subfacet(cod_item) == "payments"
    assert _budget_covered("Build an online store.", [cod_item], {"req-cod-cond": "payments"}) is False
    assert "budget" not in resolved_confirmed_subfacets([cod_item], {"req-cod-cond": "payments"})

    outcome = evaluate_completeness(
        "Build an online store supporting online payments and cash on delivery.",
        [cod_item],
        {"req-cod-cond": "payments"},
        additional_source_text=cod_quote,
    )
    assert "req-gap-budget" in {item.id for item in outcome.requirements}


def test_decision_ownership_classification_separates_developer_from_client_and_respects_constraints() -> None:
    """Wave 2: Engineering gaps stay MISSING + DEVELOPER while client decisions & explicit tech preferences stay CLIENT."""
    from app.schemas import DecisionOwner
    from app.services.completeness import classify_decision_owner

    store_request = "Build an online shop for ceramic mugs with shopping cart and checkout."

    dev_items = [
        RequirementItem(
            id="req-db",
            title="Database Selection",
            description="No database technology or schema specified.",
            status=RequirementStatus.MISSING,
        ),
        RequirementItem(
            id="req-lang",
            title="Programming Language",
            description="Backend programming language has not been chosen.",
            status=RequirementStatus.MISSING,
        ),
        RequirementItem(
            id="req-api",
            title="Internal API Architecture",
            description="Internal REST vs GraphQL API architecture and endpoints are undefined.",
            status=RequirementStatus.MISSING,
        ),
        RequirementItem(
            id="req-cache",
            title="Caching Strategy",
            description="Redis caching layer and query optimization strategy not specified.",
            status=RequirementStatus.MISSING,
        ),
        RequirementItem(
            id="req-code",
            title="Code Organization",
            description="Repository folder structure and code organization conventions not defined.",
            status=RequirementStatus.MISSING,
        ),
        RequirementItem(
            id="req-sec-int",
            title="Internal Security Implementation",
            description="Password hashing and internal input sanitization mechanics.",
            status=RequirementStatus.MISSING,
        ),
    ]
    client_items = [
        RequirementItem(
            id="req-pay",
            title="Payment Methods",
            description="Accepted checkout payment methods not specified.",
            status=RequirementStatus.MISSING,
        ),
        RequirementItem(
            id="req-del",
            title="Delivery Regions",
            description="Delivery locations and shipping fees undecided.",
            status=RequirementStatus.MISSING,
        ),
        RequirementItem(
            id="req-roles",
            title="Admin Dashboard Access",
            description="Who can open and manage the admin dashboard.",
            status=RequirementStatus.MISSING,
        ),
        RequirementItem(
            id="req-host",
            title="Hosting Provider Preference",
            description="Whether client prefers a hosting provider or team recommendation.",
            status=RequirementStatus.MISSING,
        ),
    ]

    outcome = evaluate_completeness(store_request, [*dev_items, *client_items])
    by_id = {req.id: req for req in outcome.requirements}

    # Every developer gap remains present as MISSING in completeness without dropping detection.
    for dev_req in dev_items:
        assert by_id[dev_req.id].status == RequirementStatus.MISSING
        assert by_id[dev_req.id].decision_owner == DecisionOwner.DEVELOPER

    for client_req in client_items:
        assert by_id[client_req.id].decision_owner == DecisionOwner.CLIENT

    # Client-stated explicit PostgreSQL preference stays CLIENT-owned.
    pg_req = RequirementItem(
        id="req-pg",
        title="PostgreSQL Database Constraint",
        description="Clarify whether PostgreSQL 16 is mandatory or flexible.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="Prefer PostgreSQL 16 for orders",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    assert (
        classify_decision_owner(
            pg_req,
            original_request="Build an online shop. Prefer PostgreSQL 16 for orders.",
        )
        == DecisionOwner.CLIENT
    )

    # Conflicting technical item stays CLIENT-owned.
    assert (
        classify_decision_owner(
            dev_items[0],
            original_request="Use PostgreSQL for database. Actually use MongoDB instead.",
            conflict_involved_ids={"req-db"},
        )
        == DecisionOwner.CLIENT
    )

    # Generated completeness questions stay plain-language without technical DevOps/protocol jargon.
    for q_text, _ in outcome.suggested_questions.values():
        lowered = q_text.lower()
        assert "authentication protocol" not in lowered
        assert "authorization mechanism" not in lowered
        assert "environment configuration" not in lowered


def test_madeline_chocolates_explicit_integration_answers_and_future_shipping_deferral() -> None:
    """Madeline Chocolates regression: confirmed launch email + excluded SMS/accounting + deferred shipping settle integrations."""
    orig = "Build an online store for Madeline Chocolates to sell artisan chocolates online."
    clar = (
        "Order confirmation emails are required at launch. "
        "SMS notifications are not required. "
        "Accounting software integration is not required. "
        "Shipping-provider integration is deferred to a future phase."
    )
    verified = [
        RequirementItem(
            id="req-email",
            title="Order confirmation emails",
            description="Send order confirmation emails at launch.",
            status=RequirementStatus.CONFIRMED,
            evidence_quote="Order confirmation emails are required at launch.",
            evidence_status=EvidenceStatus.VERIFIED,
        ),
        RequirementItem(
            id="req-ship-future",
            title="Shipping-provider integration",
            description="Shipping-provider integration deferred to a future phase.",
            status=RequirementStatus.UNCLEAR,
            evidence_quote="Shipping-provider integration is deferred to a future phase.",
            evidence_status=EvidenceStatus.VERIFIED,
            evidence_note="Future-phase consideration explicitly excluded from the current project scope.",
        ),
    ]

    outcome = evaluate_completeness(
        orig,
        verified,
        category_by_id={
            "req-email": "integrations",
            "req-ship-future": "integrations",
        },
        additional_source_text=clar,
    )
    req_ids = {r.id for r in outcome.requirements}
    assert "req-gap-integrations" not in req_ids

    by_dim = {a.dimension_id: a for a in outcome.dimension_assessments}
    assert by_dim["integrations"].status == "CONFIRMED"


def test_manufacturing_and_internal_ops_avoid_ecommerce_labels_and_branding_noise() -> None:
    """Manufacturing/internal ops requests do not get mislabeled ecommerce or asked for consumer logos/brand colors."""
    # 1) Manufacturing request with finished goods / shipping schedule + specified operator devices
    mfg_with_devices = (
        "Build a shop-floor manufacturing operations portal for plant operators and line supervisors "
        "to track production work orders, equipment downtime, quality inspections, finished products, "
        "and outbound shipment schedules on shop-floor tablets and desktop terminals."
    )
    req_mfg = RequirementItem(
        id="req-mfg-1",
        title="Shop-floor work orders and shipment tracking",
        description="Operators and supervisors track production work orders, inspections, and outbound shipment schedules.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="track production work orders, equipment downtime, quality inspections, finished products, and outbound shipment schedules",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    out_with_devices = evaluate_completeness(
        mfg_with_devices,
        [req_mfg],
        category_by_id={"req-mfg-1": "functional_scope"},
    )
    assert out_with_devices.context_profile is not None
    assert out_with_devices.context_profile.domain == "internal_tool"
    assert out_with_devices.context_profile.industry_sector == "manufacturing"
    assert out_with_devices.context_profile.domain_confidence == "HIGH"
    assert out_with_devices.context_profile.operating_environment_specified is True

    gap_ids_1 = {item.id for item in out_with_devices.requirements}
    assert "req-gap-delivery_fulfillment" not in gap_ids_1
    assert "req-gap-payments" not in gap_ids_1
    # Target devices already confirmed for an internal manufacturing tool -> NO marketing branding gap
    assert "req-gap-design_ux" not in gap_ids_1
    for reason in out_with_devices.dimension_reasons.values():
        lowered = reason.casefold()
        assert "e-commerce" not in lowered
        assert "storefront" not in lowered
        assert "manufacturing operations system" in lowered

    # 2) Manufacturing request WITHOUT target devices asks operating-environment devices, NOT logos/brand colors
    mfg_without_devices = (
        "Build an internal factory operations system for plant operators and supervisors "
        "to manage assembly line work orders and shift handovers."
    )
    out_no_devices = evaluate_completeness(mfg_without_devices, [])
    ux_gap = next(item for item in out_no_devices.requirements if item.id == "req-gap-design_ux")
    assert ux_gap.title == "Target devices and operating environment"
    ux_question, _ = out_no_devices.suggested_questions["req-gap-design_ux"]
    assert "logo" not in ux_question.casefold()
    assert "brand colors" not in ux_question.casefold()
    assert (
        "office desktop computers" in ux_question.casefold()
        or "factory-floor terminals" in ux_question.casefold()
        or "devices" in ux_question.casefold()
    )

    # 3) Low-confidence neutral request falls back to neutral 'software project' wording
    neutral_req = "Build a team KPI review portal where quarterly notes are organized by department."
    out_neutral = evaluate_completeness(neutral_req, [])
    assert out_neutral.context_profile is not None
    assert out_neutral.context_profile.domain == "general"
    assert out_neutral.context_profile.domain_confidence == "LOW"
    for reason in out_neutral.dimension_reasons.values():
        assert "e-commerce" not in reason.casefold()
        assert "software project" in reason.casefold()


def test_context_aware_security_clarification_by_domain_and_answered_rules() -> None:
    """Issue 2: Security clarification adapts to domain/app context, never pushing GDPR/DPDP/technical items onto internal ops."""
    from app.schemas import DecisionOwner

    # 1) Manufacturing internal portal -> company security policies & shared terminals, no GDPR/DPDP/verification codes
    mfg_request = (
        "Build FactoryFlow, an internal factory operations portal for machine operators and "
        "line supervisors to track work orders, downtime logs, and shift handovers."
    )
    out_mfg = evaluate_completeness(mfg_request, [])
    sec_q_mfg, sec_reason_mfg = out_mfg.suggested_questions["req-gap-security_privacy"]
    lowered_mfg = sec_q_mfg.casefold()
    assert "gdpr" not in lowered_mfg
    assert "dpdp" not in lowered_mfg
    assert "verification code" not in lowered_mfg
    assert "company security policies" in lowered_mfg
    assert "factory-floor" in lowered_mfg or "shared-terminal" in lowered_mfg or "employee" in lowered_mfg
    assert "company security rules" in sec_reason_mfg.casefold()
    assert "operational data" in sec_reason_mfg.casefold()
    assert "without unnecessary external compliance" in sec_reason_mfg.casefold()

    # 2) Healthcare portal -> patient privacy / clinical access
    hc_request = (
        "Build a clinic patient intake and doctor appointment scheduling portal for "
        "nurses, physicians, and reception staff."
    )
    out_hc = evaluate_completeness(hc_request, [])
    sec_q_hc, _ = out_hc.suggested_questions["req-gap-security_privacy"]
    assert "patient" in sec_q_hc.casefold()
    assert "hipaa" in sec_q_hc.casefold() or "clinic" in sec_q_hc.casefold()
    assert "dpdp" not in sec_q_hc.casefold()

    # 3) Education portal -> student records / institutional policies
    edu_request = (
        "Build a university student coursework portal where professors grade assignments "
        "and students review feedback."
    )
    out_edu = evaluate_completeness(edu_request, [])
    sec_q_edu, _ = out_edu.suggested_questions["req-gap-security_privacy"]
    assert "student" in sec_q_edu.casefold()
    assert "ferpa" in sec_q_edu.casefold() or "institutional" in sec_q_edu.casefold()

    # 4) E-commerce store -> customer personal data / payment privacy
    shop_request = (
        "Build an online store for customers to browse handmade ceramics, manage shopping carts, "
        "and pay at checkout with card or UPI."
    )
    out_shop = evaluate_completeness(shop_request, [])
    sec_q_shop, _ = out_shop.suggested_questions["req-gap-security_privacy"]
    assert "customer" in sec_q_shop.casefold() or "payment" in sec_q_shop.casefold()

    # 5) Already-answered security policies -> no duplicate security_privacy gap
    answered_mfg = (
        f"{mfg_request} Access follows company IT security policy with employee SSO only."
    )
    req_sec_confirmed = RequirementItem(
        id="req-sec-ok",
        title="Company IT Security Policy and SSO",
        description="Access follows company IT security policy with employee SSO.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="Access follows company IT security policy with employee SSO only.",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    out_answered = evaluate_completeness(
        answered_mfg,
        [req_sec_confirmed],
        category_by_id={"req-sec-ok": "security_privacy"},
    )
    assert "req-gap-security_privacy" not in {item.id for item in out_answered.requirements}

    # 6) Technical security implementation items stay DEVELOPER-owned
    from app.schemas import DecisionOwner
    from app.services.completeness import classify_decision_owner

    tech_sec_req = RequirementItem(
        id="req-sec-tech",
        title="Encryption algorithm, CSP/CORS middleware, and OAuth token rotation",
        description="Define password hashing, encryption algorithm, CSP/CORS headers, and rate-limiting middleware.",
        status=RequirementStatus.MISSING,
    )
    assert (
        classify_decision_owner(
            tech_sec_req,
            category_by_id={"req-sec-tech": "security_privacy"},
        )
        == DecisionOwner.DEVELOPER
    )


def test_context_aware_operating_environment_with_usability_and_domain_context() -> None:
    """Issue 3: Operational apps detect missing physical operating environment even alongside combined usability items."""
    # 1) Manufacturing portal with combined "System performance and usability" item still detects missing devices
    mfg_req_text = (
        "Build an internal factory operations portal for plant supervisors and machine operators "
        "to track production work orders and downtime. System performance and usability are important."
    )
    perf_usability = RequirementItem(
        id="req-perf-ux",
        title="System performance and usability",
        description="System should perform fast and be usable.",
        status=RequirementStatus.UNCLEAR,
        evidence_quote="System performance and usability are important.",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    out_mfg = evaluate_completeness(
        mfg_req_text,
        [perf_usability],
        category_by_id={"req-perf-ux": "design_ux"},
    )
    mfg_ids = {item.id for item in out_mfg.requirements}
    assert "req-gap-design_ux" in mfg_ids
    mfg_ux_q, _ = out_mfg.suggested_questions["req-gap-design_ux"]
    assert "office desktop computers" in mfg_ux_q.casefold()
    assert "factory-floor terminals" in mfg_ux_q.casefold()
    assert "logo" not in mfg_ux_q.casefold()
    assert "brand colors" not in mfg_ux_q.casefold()

    # 2) Healthcare clinic portal without devices -> consultation rooms / reception desks / tablets
    hc_text = "Build a hospital clinic portal for nurses and doctors to review patient vitals and room assignments."
    out_hc = evaluate_completeness(hc_text, [perf_usability], category_by_id={"req-perf-ux": "design_ux"})
    hc_ux_q, _ = out_hc.suggested_questions["req-gap-design_ux"]
    assert "consultation rooms" in hc_ux_q.casefold() or "reception desks" in hc_ux_q.casefold()

    # 3) Logistics warehouse app without devices -> warehouse terminals / handheld devices
    log_text = "Build a warehouse freight dispatch portal for inventory supervisors and dock coordinators."
    out_log = evaluate_completeness(log_text, [perf_usability], category_by_id={"req-perf-ux": "design_ux"})
    log_ux_q, _ = out_log.suggested_questions["req-gap-design_ux"]
    assert "warehouse terminals" in log_ux_q.casefold() or "handheld devices" in log_ux_q.casefold()

    # 4) Manufacturing app WITH explicit office desktop computers & factory-floor terminals -> NO duplicate question
    mfg_answered = (
        f"{mfg_req_text} Staff access it from office desktop computers and shared factory-floor terminals."
    )
    dev_confirmed = RequirementItem(
        id="req-devices",
        title="Target access devices",
        description="Office desktop computers and shared factory-floor terminals.",
        status=RequirementStatus.CONFIRMED,
        evidence_quote="office desktop computers and shared factory-floor terminals",
        evidence_status=EvidenceStatus.VERIFIED,
    )
    out_mfg_done = evaluate_completeness(
        mfg_answered,
        [perf_usability, dev_confirmed],
        category_by_id={"req-perf-ux": "design_ux", "req-devices": "design_ux"},
    )
    assert out_mfg_done.context_profile is not None
    assert out_mfg_done.context_profile.operating_environment_specified is True
    assert "req-gap-design_ux" not in {item.id for item in out_mfg_done.requirements}

    # 5) Consumer e-commerce & developer CLI do NOT receive internal factory-terminal operating-env prompt
    cli_text = "Build a Python command-line utility that converts local CSV sales reports into JSON files."
    out_cli = evaluate_completeness(cli_text, [])
    assert "req-gap-design_ux" not in {item.id for item in out_cli.requirements}

    store_text = "Build an online chocolate store where shoppers browse truffle boxes and buy gifts."
    out_store = evaluate_completeness(store_text, [])
    if "req-gap-design_ux" in out_store.suggested_questions:
        store_ux_q, _ = out_store.suggested_questions["req-gap-design_ux"]
        assert "factory-floor terminals" not in store_ux_q.casefold()
        assert "warehouse terminals" not in store_ux_q.casefold()
