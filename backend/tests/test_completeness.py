"""Tests for the hybrid Software Project Completeness Framework."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.schemas import (
    AnalysisRequest,
    EvidenceStatus,
    RequirementItem,
    RequirementStatus,
)
from app.services.analyzer import analyze_client_request
from app.services.completeness import COMPLETENESS_DIMENSIONS, evaluate_completeness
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
            "expect_deliverables": {"r1", "r2-confirmed", "r3-confirmed"},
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
