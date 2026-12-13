"""Deterministic impact-based prioritisation engine for unresolved project decisions (M2)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
import re
from typing import Literal

from app.schemas.brief import (
    ClarificationQuestion,
    ConflictItem,
    ConflictRelationship,
    ConflictResolutionStatus,
    DecisionOwner,
    ImpactFactorScores,
    ImpactLevel,
    PrioritizedDecision,
    RequirementChangeStatus,
    RequirementItem,
    RequirementStatus,
)
from app.services.completeness import (
    ProjectContextProfile,
    build_project_context_profile,
    classify_decision_owner,
    infer_requirement_dimension,
    infer_requirement_subfacet,
)
from app.services.evidence_verifier import _is_scope_exclusion_applicable_to_item

HIGH_PRIORITY_THRESHOLD = 9
MEDIUM_PRIORITY_THRESHOLD = 5
MAX_DEPENDENCY_BONUS = 2

_PRIORITY_RANK: dict[ImpactLevel, int] = {
    ImpactLevel.HIGH: 0,
    ImpactLevel.MEDIUM: 1,
    ImpactLevel.LOW: 2,
}

_DIMENSION_TIE_ORDER: dict[str | None, int] = {
    "payments": 0,
    "budget": 1,
    "timeline_constraints": 2,
    "security_privacy": 3,
    "functional_scope": 4,
    "users_roles": 5,
    "delivery_fulfillment": 6,
    "integrations": 7,
    "infrastructure_hosting": 8,
    "domain_ownership": 9,
    "acceptance_criteria": 10,
    "maintenance_support": 11,
    "design_ux": 12,
    "delivery_tracking": 13,
    None: 99,
}

_DOMAIN_LABELS: dict[str, str] = {
    "ecommerce": "e-commerce project",
    "food_delivery": "food delivery platform",
    "saas": "SaaS product",
    "healthcare": "healthcare workflow",
    "portfolio": "personal portfolio",
    "internal_tool": "internal operations tool",
    "api_cli": "API/CLI system",
    "booking": "booking platform",
    "manufacturing": "manufacturing operations system",
    "logistics": "logistics and fleet operations system",
    "education": "education and learning platform",
    "finance": "financial services platform",
    "hospitality": "hospitality and reservation system",
    "construction": "construction and inspection workflow",
    "government": "public sector portal",
    "research": "research workflow platform",
    "marketing": "marketing analytics workspace",
    "general": "software project",
}


def _resolve_domain_label(profile: ProjectContextProfile) -> tuple[str, str]:
    """Return (sector_key, human_domain_label) honoring domain confidence with neutral fallback."""
    if getattr(profile, "domain_confidence", "MEDIUM") == "LOW":
        return "general", "software project"
    sector = getattr(profile, "industry_sector", None) or profile.domain
    if sector in _DOMAIN_LABELS:
        return sector, _DOMAIN_LABELS[sector]
    return profile.domain, _DOMAIN_LABELS.get(profile.domain, "software project")

_ACCESSIBILITY_SIGNAL_RE = re.compile(
    r"\b("
    r"wcag|ada\b|section\s*508|accessibility|accessible|screen\s*readers?|"
    r"assistive\s+tech\w*|visually\s+impaired|low\s+vision|blind\s+users?|"
    r"hearing\s+impaired|motor\s+impair\w*|keyboard[- ]only|aria\b|a11y"
    r")\b",
    re.IGNORECASE,
)

_COMPLIANCE_OR_HIGH_SEC_SIGNAL_RE = re.compile(
    r"\b("
    r"hipaa|gdpr|dpdp|pci[- ]?dss|soc\s*2|iso\s*27001|ferpa|coppa|kyc|aml|"
    r"compliance|regulatory|audit\s+log\w*|consent\s+records?|patient\s+(?:data|records?|privacy)|"
    r"medical\s+records?|data\s+retention|sso|mfa|2fa|two[- ]factor|encryption|pii"
    r")\b",
    re.IGNORECASE,
)

_VISUAL_PREFERENCE_RE = re.compile(
    r"\b("
    r"colou?rs?|colou?r\s+(?:palette|scheme|theme)|palette|fonts?|typography|"
    r"visual\s+(?:style|direction|aesthetic|references?|look|theme|appearance|identity)|"
    r"modern\s+(?:aesthetic|look|design|style|interface)|clean\s+(?:look|interface)|"
    r"simple\s+design|attractive\s+(?:visual\s+)?(?:appearance|design)|aesthetic(?:s)?|"
    r"dark\s+mode|light\s+mode|button\s+colou?r|card\s+styling|"
    r"brand\s+(?:assets?|colou?rs?|logo|identity|guidelines?)|brand\s+look"
    r")\b",
    re.IGNORECASE,
)

_PERFORMANCE_SLA_RE = re.compile(
    r"\b("
    r"performance|latency|response\s+time|load\s+time|page\s+speed|throughput|"
    r"concurrency|concurrent\s+users?|scalab\w*|super\s+fast|fast\s+(?:performance|loading|response|system|dashboard)|"
    r"run\s+fast|real[- ]time\s+(?:updates?|telemetry|sync|latency|monitoring)|"
    r"sub-?\d+\s*(?:ms|s|sec)|low\s+latency|uptime|availability|\bsla\b"
    r")\b",
    re.IGNORECASE,
)

_DEVICE_ENVIRONMENT_RE = re.compile(
    r"\b("
    r"target\s+devices?|operating\s+environment|"
    r"shop[- ]floor\s+(?:tablets?|terminals?)|factory[- ]floor\s+terminals?|shared\s+terminals?|"
    r"office\s+(?:desktop\s+)?computers?|warehouse\s+terminals?|handheld\s+(?:devices?|scanners?)|"
    r"consultation\s+rooms?|reception\s+desks?|classroom\s+computers?|site\s+offices?|field\s+devices?|"
    r"workstations?|kiosks?|scanners?|tablets?|desktops?|mobile\s+(?:devices?|phones?)|screen\s+sizes?"
    r")\b",
    re.IGNORECASE,
)


def _score_performance_requirement(sector: str, domain_label: str) -> tuple[ImpactFactorScores, str, str]:
    """Build domain-accurate factor scores, reason, and risk for unresolved performance/SLA items."""
    risk_by_sector = {
        "manufacturing": (
            f"Unclear speed, latency, or update-frequency targets affect shop-floor visibility and capacity sizing in this {domain_label}.",
            "Production delays, stale line status, and operational disruption across manufacturing shifts.",
        ),
        "logistics": (
            f"Unclear speed, latency, or concurrency targets affect dispatch tracking and telemetry throughput in this {domain_label}.",
            "Delayed fleet dispatch updates, stale route status, and operational coordination disruption.",
        ),
        "healthcare": (
            f"Unclear response-time and availability expectations affect clinical speed and intake reliability in this {domain_label}.",
            "Delayed patient workflows, slower clinical scheduling, and care coordination bottlenecks.",
        ),
        "ecommerce": (
            f"Unclear page-load speed and peak concurrency targets affect browsing and checkout stability in this {domain_label}.",
            "Slower shopping flows, sluggish checkout pages, and potential conversion drop-off under traffic spikes.",
        ),
        "food_delivery": (
            f"Unclear response-time and peak-load expectations affect live ordering and dispatch responsiveness in this {domain_label}.",
            "Slower customer ordering flows and delayed live order updates during meal peaks.",
        ),
        "education": (
            f"Unclear response-time and concurrency targets affect class access and submission stability in this {domain_label}.",
            "Disrupted learning sessions, slow grading tools, and administrative delays during peak deadlines.",
        ),
        "finance": (
            f"Unclear transaction latency and throughput targets affect processing reliability and capacity sizing in this {domain_label}.",
            "Delayed financial workflows, reporting timeouts, and operational bottlenecks during peak processing.",
        ),
        "hospitality": (
            f"Unclear response-time targets affect booking search and front-desk responsiveness in this {domain_label}.",
            "Slow reservation lookup and guest check-in delays during peak occupancy.",
        ),
    }
    if sector in risk_by_sector:
        reason, risk = risk_by_sector[sector]
    else:
        reason = (
            f"Unclear performance, latency, or concurrency targets affect system sizing, caching, and architecture in this {domain_label}."
        )
        risk = "Sluggish workflows, unpredictable latency under load, and costly performance rework after launch."
    return (_make_factors(2, 1, 1, 2, 2), reason, risk)

_BUDGET_SUBPOLICY_RE = re.compile(
    r"\b(milestone\s+payment|retainer|invoicing\s+(?:schedule|terms)|payment\s+schedule|commercial\s+terms|billing\s+cadence)\b",
    re.IGNORECASE,
)

_PAYMENT_SUBPOLICY_RE = re.compile(
    r"\b(refunds?|cancellation|receipts?|invoice\s+template|currency\s+display)\b",
    re.IGNORECASE,
)

_PAYMENT_PRIMARY_RE = re.compile(
    r"\b(payment\s+(?:methods?|gateway|processing|providers?)|checkout|stripe|razorpay|upi|cod|cash\s+on\s+delivery|billing)\b",
    re.IGNORECASE,
)

_TIMELINE_SUBPOLICY_RE = re.compile(
    r"\b(release\s+milestones?|sprint\s+cadence|post[- ]launch\s+phases?)\b",
    re.IGNORECASE,
)

_PORTFOLIO_CMS_PREF_RE = re.compile(
    r"\b(cms\s+dashboard|update\s+portfolio\s+content|managed\s+in\s+code|self[- ]service\s+content)\b",
    re.IGNORECASE,
)

_CORE_SCOPE_SIGNAL_RE = re.compile(
    r"\b(core\s+(?:functional|workflow|workflows|platform|architecture|feature)|entire\s+app|primary\s+workflow|checkout\s+flow|booking\s+flow)\b",
    re.IGNORECASE,
)

_CRITICAL_INTEGRATION_SIGNAL_RE = re.compile(
    r"\b(payment\s+gateway|stripe|razorpay|erp|crm|ehr|hipaa|sso|auth|inventory\s+sync|real[- ]time\s+sync)\b",
    re.IGNORECASE,
)

_DOWNGRADED_CONFLICT_ID_RE = re.compile(
    r"\(conflict\s+(?P<conflict_id>[a-zA-Z0-9_-]+)\)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PrioritizationOutcome:
    """Enriched unresolved items, prioritized questions, and ranked decision queue."""

    requirements: list[RequirementItem] = field(default_factory=list)
    clarification_questions: list[ClarificationQuestion] = field(default_factory=list)
    conflicts: list[ConflictItem] = field(default_factory=list)
    prioritized_decisions: list[PrioritizedDecision] = field(default_factory=list)


@dataclass(frozen=True)
class _ScoreSpec:
    dimension_id: str | None
    factors: ImpactFactorScores
    bonus: int
    total_score: int
    priority: ImpactLevel
    reason: str
    risk_if_unresolved: str
    dependency_notes: tuple[str, ...]


def _item_text(item: RequirementItem) -> str:
    quotes = [q for q in (item.evidence_quote, *(ev.quote for ev in item.evidence_items)) if q]
    return f"{item.title} {item.description} {' '.join(dict.fromkeys(quotes))}"


def _conflict_text(conflict: ConflictItem, items_by_id: Mapping[str, RequirementItem]) -> str:
    parts = [
        conflict.title,
        conflict.explanation,
        *(ev.quote for ev in conflict.evidence_items),
    ]
    for rid in conflict.involved_requirement_ids:
        req = items_by_id.get(rid)
        if req is not None:
            parts.append(req.title)
            parts.append(req.description)
    return " ".join(parts)


def _priority_from_score(score: int) -> ImpactLevel:
    if score >= HIGH_PRIORITY_THRESHOLD:
        return ImpactLevel.HIGH
    if score >= MEDIUM_PRIORITY_THRESHOLD:
        return ImpactLevel.MEDIUM
    return ImpactLevel.LOW


def _make_factors(
    scope: int,
    budget_cost: int,
    timeline: int,
    architecture: int,
    operational_risk: int,
) -> ImpactFactorScores:
    clamped = (
        max(0, min(3, scope)),
        max(0, min(3, budget_cost)),
        max(0, min(3, timeline)),
        max(0, min(3, architecture)),
        max(0, min(3, operational_risk)),
    )
    return ImpactFactorScores(
        scope=clamped[0],
        budget_cost=clamped[1],
        timeline=clamped[2],
        architecture=clamped[3],
        operational_risk=clamped[4],
        total_score=sum(clamped),
    )


def _infer_text_dimension(
    text: str,
    context_item_id: str = "tmp",
    category_by_id: Mapping[str, str] | None = None,
) -> tuple[str | None, str | None]:
    """Infer subfacet and canonical dimension deterministically from arbitrary requirement or conflict text."""
    probe = RequirementItem(
        id=context_item_id,
        title=text[:80].strip() or "Decision",
        description=text.strip() or "Decision detail",
        status=RequirementStatus.MISSING,
    )
    subfacet = infer_requirement_subfacet(probe, category_by_id)
    dim = infer_requirement_dimension(probe, category_by_id)
    if dim is None:
        if _ACCESSIBILITY_SIGNAL_RE.search(text) or _VISUAL_PREFERENCE_RE.search(text):
            return "design_ux", "design_ux"
        if _COMPLIANCE_OR_HIGH_SEC_SIGNAL_RE.search(text):
            return "security_privacy", "security_privacy"
        if _CORE_SCOPE_SIGNAL_RE.search(text) or re.search(
            r"\b(workflows?|features?|modules?|functionality|capabilities|behavior|scope)\b",
            text,
            re.IGNORECASE,
        ):
            return "functional_scope", "functional_scope"
    return subfacet, dim


def _score_factors_for_dimension(
    *,
    dimension_id: str | None,
    subfacet: str | None,
    text: str,
    profile: ProjectContextProfile,
    is_generic_gap: bool,
) -> tuple[ImpactFactorScores, str, str]:
    """Return deterministic (factors, base_reason, base_risk) for a given dimension/text."""
    sector, domain_label = _resolve_domain_label(profile)
    is_commerce_checkout = sector in {"ecommerce", "food_delivery"} or bool(
        re.search(r"\bcheckout\b", text, re.IGNORECASE)
    )
    has_accessibility = bool(
        _ACCESSIBILITY_SIGNAL_RE.search(text)
        or (profile.accessibility_critical and (dimension_id == "design_ux" and is_generic_gap))
    )
    has_compliance = bool(
        _COMPLIANCE_OR_HIGH_SEC_SIGNAL_RE.search(text)
        or profile.regulated_compliance
        or profile.domain == "healthcare"
    )
    is_performance_claim = bool(
        _PERFORMANCE_SLA_RE.search(text)
        and not _VISUAL_PREFERENCE_RE.search(text)
        and not has_accessibility
    )

    if is_performance_claim and dimension_id in {
        None,
        "design_ux",
        "functional_scope",
        "acceptance_criteria",
        "infrastructure_hosting",
    }:
        return _score_performance_requirement(sector, domain_label)

    if dimension_id == "budget":
        if _BUDGET_SUBPOLICY_RE.search(text) and not is_generic_gap:
            return (
                _make_factors(1, 2, 1, 1, 1),
                f"Clarifies commercial billing or milestone terms for this {domain_label}.",
                "Ambiguous invoicing or milestone schedule can delay commercial sign-off.",
            )
        return (
            _make_factors(2, 3, 2, 1, 2),
            f"Budget ceiling directly constrains feasible features, third-party services, and build approach for this {domain_label}.",
            "Without a target budget, proposed scope and architecture risk exceeding what the client can fund.",
        )

    if dimension_id == "payments":
        flow_noun = "checkout" if is_commerce_checkout else "billing and payment workflows"
        if _PAYMENT_SUBPOLICY_RE.search(text) and not _PAYMENT_PRIMARY_RE.search(text):
            return (
                _make_factors(1, 2, 1, 1, 2 if has_compliance else 1),
                f"Clarifies secondary payment policy details (refunds, cancellations, or receipts) in this {domain_label}.",
                f"Unresolved refund or receipt rules can cause post-launch {flow_noun} disputes or support rework.",
            )
        if profile.financial_transactional or _PAYMENT_PRIMARY_RE.search(text):
            return (
                _make_factors(2, 2, 2, 3, 2),
                f"Payment methods and gateway selection govern {flow_noun} architecture, fees, and compliance in this {domain_label}.",
                f"Undecided payment providers block {flow_noun} integration, test credentials, and launch readiness.",
            )
        return (
            _make_factors(1, 2, 1, 2, 1),
            f"Payment expectations clarify whether monetized workflows apply to this {domain_label}.",
            f"Deferred payment clarity can trigger late {flow_noun} rework if billing is expected.",
        )

    if dimension_id == "timeline_constraints":
        if _TIMELINE_SUBPOLICY_RE.search(text) and not is_generic_gap:
            return (
                _make_factors(1, 1, 2, 1, 1),
                f"Milestone cadence shapes phased rollout planning for this {domain_label}.",
                "Unclear phase checkpoints risk misaligned intermediate delivery reviews.",
            )
        return (
            _make_factors(2, 2, 3, 1, 2),
            f"Target delivery deadline sets critical-path phasing, MVP cuts, and staffing for this {domain_label}.",
            "Missing timeline constraints risk scheduling conflicts and unrealistic launch expectations.",
        )

    if dimension_id == "design_ux":
        if has_accessibility:
            return (
                _make_factors(3, 1, 1, 2, 3),
                f"Accessibility compliance requirements (e.g., WCAG/ADA or assistive navigation) impact core UI architecture and legal obligations in this {domain_label}.",
                "Leaving accessibility requirements unresolved risks excluding disabled users, failed compliance audits, and costly UI rewrites.",
            )
        if _VISUAL_PREFERENCE_RE.search(text):
            return (
                _make_factors(1, 0, 1, 0, 0),
                f"Visual and aesthetic styling preference has minimal effect on architecture, budget, or core delivery in this {domain_label}.",
                "May require minor theme or styling adjustments before final UI sign-off.",
            )
        if (
            _DEVICE_ENVIRONMENT_RE.search(text)
            or getattr(profile, "is_internal_operations", False)
            or sector in {"manufacturing", "logistics", "healthcare", "construction", "government", "research"}
        ):
            return (
                _make_factors(1, 1, 1, 2, 1),
                f"Target device and operating-environment expectations shape responsive layouts and daily operator usability in this {domain_label}.",
                "Unconfirmed workstation, tablet, or terminal environments may cause awkward layouts during live daily workflows.",
            )
        if is_generic_gap:
            return (
                _make_factors(1, 0, 1, 1, 0),
                f"Brand references and target device emphasis guide UI layout polish for this {domain_label}.",
                "Unconfirmed branding or layout direction may require modest visual revisions later.",
            )
        return (
            _make_factors(2, 1, 1, 1, 1),
            f"Clarifying user-interface expectations helps align layout structure and usability in this {domain_label}.",
            "Ambiguous interface expectations may require targeted layout adjustments during implementation.",
        )

    if dimension_id == "security_privacy":
        if has_compliance:
            return (
                _make_factors(2, 1, 2, 3, 3),
                f"Regulatory, privacy, and data-protection rules govern data storage, encryption, consent, and auditability for this {domain_label}.",
                "Omitting compliance obligations risks severe legal exposure, blocked launch sign-off, and major data-layer rework.",
            )
        return (
            _make_factors(1, 1, 1, 2, 2),
            f"Clarifies privacy, access policy, or retention boundaries applicable to this {domain_label}.",
            "Unclear access or data-handling policies can create security gaps late in implementation.",
        )

    if dimension_id == "users_roles":
        if profile.domain == "portfolio" and _PORTFOLIO_CMS_PREF_RE.search(text):
            return (
                _make_factors(1, 0, 1, 1, 0),
                "Optional content-editing workflow choice for a single-owner personal portfolio.",
                "Minor scope difference between static edits in code vs. a basic CMS login.",
            )
        if has_compliance or (
            profile.high_security_exposure
            and re.search(r"\b(rbac|granular\s+permissions?|audit|patient|multi[- ]tenant)\b", text, re.IGNORECASE)
        ):
            return (
                _make_factors(2, 1, 1, 3, 3),
                f"Role and permission boundaries protect regulated records and access isolation in this {domain_label}.",
                "Unresolved RBAC rules in a regulated or multi-tenant system risk unauthorized data exposure and auth rewrites.",
            )
        return (
            _make_factors(2, 1, 1, 2, 1),
            f"Defines user roles, login expectations, and admin/staff permission boundaries for this {domain_label}.",
            "Missing role definitions can force authentication and permission-model rework once workflows are built.",
        )

    if dimension_id == "delivery_fulfillment":
        if subfacet == "delivery_tracking":
            return (
                _make_factors(1, 1, 1, 2, 1),
                f"Order tracking visibility affects status updates and customer notifications in this {domain_label}.",
                "Unclear tracking granularity may leave fulfillment status feeds incomplete.",
            )
        if profile.domain in {"ecommerce", "food_delivery"}:
            return (
                _make_factors(2, 2, 2, 2, 2),
                f"Shipping zones, delivery fees, and courier responsibilities directly shape checkout pricing and order dispatch in this {domain_label}.",
                "Unresolved fulfillment rules leave checkout totals, address validation, and carrier integration undefined.",
            )
        return (
            _make_factors(2, 1, 1, 2, 1),
            f"Clarifies fulfillment workflow and dispatch responsibilities for this {domain_label}.",
            f"Undefined fulfillment rules can delay dispatch and carrier integration in this {domain_label}.",
        )

    if dimension_id == "integrations":
        if _CRITICAL_INTEGRATION_SIGNAL_RE.search(text):
            return (
                _make_factors(2, 2, 2, 2, 1),
                f"External API or business-system integration affects data sync, credentials, and delivery timeline in this {domain_label}.",
                "Unconfirmed critical integrations risk API onboarding delays and schema mismatches.",
            )
        return (
            _make_factors(2, 1, 1, 2, 1),
            f"Third-party services or notifications define external boundaries and Phase 1 scope in this {domain_label}.",
            "Deferred integration clarity may require late webhook or notification wiring.",
        )

    if dimension_id == "infrastructure_hosting":
        return (
            _make_factors(1, 1, 1, 2, 1),
            f"Hosting environment and deployment ownership establish environment setup and operating responsibility for this {domain_label}.",
            "Undefined hosting ownership can stall staging setup and production deployment.",
        )

    if dimension_id == "acceptance_criteria":
        if has_compliance:
            return (
                _make_factors(2, 1, 2, 1, 3),
                f"Launch sign-off criteria must verify regulated readiness and compliance checks in this {domain_label}.",
                "Unclear sign-off standards in a regulated project can block UAT approval and production release.",
            )
        return (
            _make_factors(2, 1, 1, 1, 2),
            f"Launch acceptance criteria align client and delivery team on completion milestones for this {domain_label}.",
            "Without agreed sign-off criteria, handoff and milestone completion can trigger scope disputes.",
        )

    if dimension_id == "maintenance_support":
        if profile.domain == "portfolio":
            return (
                _make_factors(1, 1, 0, 1, 1),
                "Clarifies lightweight post-launch content updates and support expectations for a personal portfolio.",
                "Minimal delivery risk, mostly clarifying whether post-launch edits are handled by the owner.",
            )
        return (
            _make_factors(1, 2, 1, 1, 1),
            f"Post-launch ownership and SLA expectations clarify ongoing operations and handoff for this {domain_label}.",
            "Undefined maintenance ownership creates ambiguity around post-launch bug fixes and content updates.",
        )

    if dimension_id == "functional_scope":
        if has_accessibility:
            return (
                _make_factors(3, 1, 2, 2, 2),
                f"Core feature accessibility requirements shape frontend engineering and QA verification in this {domain_label}.",
                "Missing accessibility clarity risks non-compliance and expensive late rework.",
            )
        if _VISUAL_PREFERENCE_RE.search(text):
            return (
                _make_factors(1, 0, 1, 0, 0),
                f"Cosmetic visual preference carries low technical or commercial risk in this {domain_label}.",
                "Minor visual adjustment if clarified later.",
            )
        if _CORE_SCOPE_SIGNAL_RE.search(text) or is_generic_gap:
            return (
                _make_factors(3, 2, 2, 2, 1),
                f"Core workflow scope defines the primary modules and deliverables to build for this {domain_label}.",
                "Undefined core workflows block accurate estimation and risk building the wrong product behavior.",
            )
        return (
            _make_factors(2, 1, 1, 2, 1),
            f"Ambiguous functional requirement needs concrete boundaries before implementation in this {domain_label}.",
            "Leaving functional details ambiguous risks rework during development or UAT.",
        )

    # Generic fallback when category metadata and dimension patterns are both absent
    if has_accessibility:
        return (
            _make_factors(3, 1, 1, 2, 3),
            f"Accessibility requirement carries high user and compliance impact in this {domain_label}.",
            "Unresolved accessibility criteria risk non-compliance and structural UI rework.",
        )
    if has_compliance and _COMPLIANCE_OR_HIGH_SEC_SIGNAL_RE.search(text):
        return (
            _make_factors(2, 1, 2, 3, 3),
            f"Compliance or regulated data requirement materially affects architecture and risk in this {domain_label}.",
            "Unresolved regulatory constraints can block release approval.",
        )
    if _VISUAL_PREFERENCE_RE.search(text):
        return (
            _make_factors(1, 0, 1, 0, 0),
            f"Visual preference has low structural or delivery impact in this {domain_label}.",
            "Minor aesthetic adjustment risk only.",
        )
    return (
        _make_factors(2, 1, 1, 2, 1),
        f"Unresolved requirement needs concrete scope confirmation for this {domain_label}.",
        "Uncertainty here may require targeted scope or architecture adjustments before delivery.",
    )


def _dependency_adjustment(
    *,
    dimension_id: str | None,
    factors: ImpactFactorScores,
    has_accessibility: bool,
    unresolved_dims: set[str],
    has_active_contradiction: bool,
) -> tuple[int, tuple[str, ...]]:
    """Compute bounded cross-decision dependency boost (<= MAX_DEPENDENCY_BONUS) without inflating cosmetics."""
    # Never escalate purely cosmetic design preferences into MEDIUM/HIGH via dependency cascade.
    if dimension_id == "design_ux" and not has_accessibility and factors.total_score < MEDIUM_PRIORITY_THRESHOLD:
        return 0, ()

    bonus = 0
    notes: list[str] = []

    if dimension_id in {"budget", "timeline_constraints", "acceptance_criteria"} and (
        "functional_scope" in unresolved_dims or has_active_contradiction
    ):
        bonus += 1
        notes.append("Depends on resolving open scope or conflicting rules before locking targets.")

    if dimension_id == "security_privacy" and "users_roles" in unresolved_dims:
        bonus += 1
        notes.append("Depends on clarifying user roles and access permissions.")

    if dimension_id in {"integrations", "delivery_fulfillment"} and "payments" in unresolved_dims:
        bonus += 1
        notes.append("Coupled with unresolved checkout and payment provider decisions.")

    if dimension_id == "payments" and "delivery_fulfillment" in unresolved_dims:
        bonus += 1
        notes.append("Coupled with unresolved shipping fee and fulfillment rules.")

    return min(MAX_DEPENDENCY_BONUS, bonus), tuple(notes)


def _score_requirement_item(
    item: RequirementItem,
    *,
    profile: ProjectContextProfile,
    dimension_reasons: Mapping[str, str],
    category_by_id: Mapping[str, str],
    unresolved_dims: set[str],
    has_active_contradiction: bool,
) -> _ScoreSpec:
    text = _item_text(item)
    subfacet = infer_requirement_subfacet(item, category_by_id)
    dim_id = infer_requirement_dimension(item, category_by_id)
    if dim_id is None and subfacet is None:
        subfacet, dim_id = _infer_text_dimension(text, context_item_id=item.id, category_by_id=category_by_id)

    if (
        item.status == RequirementStatus.UNCLEAR
        and item.change_status
        not in {RequirementChangeStatus.CONFLICTED, RequirementChangeStatus.SUPERSEDED}
        and (item.is_future_phase or _is_scope_exclusion_applicable_to_item(item))
    ):
        factors = _make_factors(1, 0, 0, 0, 0)
        return _ScoreSpec(
            dimension_id=dim_id,
            factors=factors,
            bonus=0,
            total_score=factors.total_score,
            priority=ImpactLevel.LOW,
            reason="Explicitly deferred or excluded from current Phase 1 scope; tracked for visibility only.",
            risk_if_unresolved="Minimal current-phase risk unless the client reintroduces this deferred capability.",
            dependency_notes=(),
        )

    is_generic_gap = item.id.startswith("req-gap-")
    factors, base_reason, base_risk = _score_factors_for_dimension(
        dimension_id=dim_id,
        subfacet=subfacet,
        text=text,
        profile=profile,
        is_generic_gap=is_generic_gap,
    )
    has_accessibility = bool(
        _ACCESSIBILITY_SIGNAL_RE.search(text)
        or (profile.accessibility_critical and dim_id == "design_ux" and is_generic_gap)
    )
    dep_bonus, dep_notes = _dependency_adjustment(
        dimension_id=dim_id,
        factors=factors,
        has_accessibility=has_accessibility,
        unresolved_dims=unresolved_dims,
        has_active_contradiction=has_active_contradiction,
    )
    total_score = factors.total_score + dep_bonus
    priority = _priority_from_score(total_score)

    dim_context_note = dimension_reasons.get(dim_id) if dim_id else None
    if dim_context_note and not is_generic_gap and dim_id in {"security_privacy", "payments", "budget", "timeline_constraints"}:
        reason = base_reason
    elif dim_context_note and is_generic_gap and priority != ImpactLevel.LOW:
        reason = f"{base_reason} {dim_context_note}".strip()
    else:
        reason = base_reason

    return _ScoreSpec(
        dimension_id=dim_id,
        factors=factors,
        bonus=dep_bonus,
        total_score=total_score,
        priority=priority,
        reason=reason,
        risk_if_unresolved=base_risk,
        dependency_notes=dep_notes,
    )


def _score_conflict_item(
    conflict: ConflictItem,
    *,
    profile: ProjectContextProfile,
    items_by_id: Mapping[str, RequirementItem],
    category_by_id: Mapping[str, str],
    unresolved_dims: set[str],
) -> _ScoreSpec:
    text = _conflict_text(conflict, items_by_id)
    subfacet, dim_id = _infer_text_dimension(text, context_item_id=conflict.conflict_id)

    best_dim = dim_id
    best_factors: ImpactFactorScores | None = None
    best_reason = ""
    best_risk = ""

    candidate_specs: list[tuple[str | None, ImpactFactorScores, str, str]] = []
    candidate_specs.append(
        (
            dim_id,
            *_score_factors_for_dimension(
                dimension_id=dim_id,
                subfacet=subfacet,
                text=text,
                profile=profile,
                is_generic_gap=False,
            ),
        )
    )
    for rid in conflict.involved_requirement_ids:
        req = items_by_id.get(rid)
        if req is None:
            continue
        r_text = _item_text(req)
        r_sub = infer_requirement_subfacet(req, category_by_id)
        r_dim = infer_requirement_dimension(req, category_by_id)
        factors, reason, risk = _score_factors_for_dimension(
            dimension_id=r_dim,
            subfacet=r_sub,
            text=r_text,
            profile=profile,
            is_generic_gap=False,
        )
        candidate_specs.append((r_dim, factors, reason, risk))

    for c_dim, c_factors, c_reason, c_risk in candidate_specs:
        if best_factors is None or c_factors.total_score > best_factors.total_score:
            best_dim = c_dim
            best_factors = c_factors
            best_reason = c_reason
            best_risk = c_risk

    assert best_factors is not None
    if conflict.relationship == ConflictRelationship.CONTRADICTION:
        conflict_bonus = 3
        relationship_prefix = "Direct contradiction between client statements:"
        conflict_risk = (
            f"{best_risk} Building either conflicting rule before client sign-off guarantees rework."
        )
    elif conflict.relationship == ConflictRelationship.CONDITIONAL_OVERLAP:
        conflict_bonus = 1
        relationship_prefix = "Unresolved conditional rule precedence:"
        conflict_risk = (
            f"{best_risk} Missing exception precedence can produce incorrect pricing or workflow behavior."
        )
    else:
        conflict_bonus = 1
        relationship_prefix = "Potential requirement conflict needing clarification:"
        conflict_risk = f"{best_risk} Ambiguity between passages may cause mismatched implementation."

    dep_bonus, dep_notes = _dependency_adjustment(
        dimension_id=best_dim,
        factors=best_factors,
        has_accessibility=bool(_ACCESSIBILITY_SIGNAL_RE.search(text)),
        unresolved_dims=unresolved_dims,
        has_active_contradiction=(conflict.relationship == ConflictRelationship.CONTRADICTION),
    )
    total_bonus = conflict_bonus + dep_bonus
    total_score = best_factors.total_score + total_bonus
    priority = _priority_from_score(total_score)
    if conflict.relationship == ConflictRelationship.CONTRADICTION and priority == ImpactLevel.LOW:
        priority = ImpactLevel.MEDIUM

    reason = f"{relationship_prefix} {best_reason}"
    return _ScoreSpec(
        dimension_id=best_dim,
        factors=best_factors,
        bonus=total_bonus,
        total_score=total_score,
        priority=priority,
        reason=reason,
        risk_if_unresolved=conflict_risk,
        dependency_notes=dep_notes,
    )


def _decision_sort_key(decision: PrioritizedDecision) -> tuple[int, int, int, int, str]:
    return (
        _PRIORITY_RANK[decision.priority],
        -decision.score,
        0 if decision.target_type == "CONFLICT" else 1,
        _DIMENSION_TIE_ORDER.get(decision.dimension_id, 99),
        decision.decision_id,
    )


def prioritize_decisions(
    original_request: str,
    requirements: Sequence[RequirementItem],
    clarification_questions: Sequence[ClarificationQuestion],
    conflicts: Sequence[ConflictItem],
    *,
    context_profile: ProjectContextProfile | None = None,
    dimension_reasons: Mapping[str, str] | None = None,
    category_by_id: Mapping[str, str] | None = None,
) -> PrioritizationOutcome:
    """Deterministically score, explain, and rank unresolved decisions while excluding CONFIRMED scope."""
    resolved_categories = dict(category_by_id or {})
    resolved_dim_reasons = dict(dimension_reasons or {})
    profile = context_profile or build_project_context_profile(
        original_request,
        requirements,
        category_by_id=resolved_categories,
    )

    items_by_id = {item.id: item for item in requirements}
    active_conflicts = [
        conf for conf in conflicts if conf.resolution_status != ConflictResolutionStatus.RESOLVED
    ]
    active_conflict_ids = {conf.conflict_id for conf in active_conflicts}
    has_active_contradiction = any(
        conf.relationship == ConflictRelationship.CONTRADICTION for conf in active_conflicts
    )

    questions_by_id = {q.id: q for q in clarification_questions}
    question_by_conflict_id: dict[str, ClarificationQuestion] = {}
    non_conflict_question_by_target_id: dict[str, ClarificationQuestion] = {}
    any_question_by_target_id: dict[str, ClarificationQuestion] = {}
    for question in clarification_questions:
        any_question_by_target_id.setdefault(question.target_item_id, question)
        if question.linked_conflict_id:
            question_by_conflict_id.setdefault(question.linked_conflict_id, question)
        else:
            non_conflict_question_by_target_id.setdefault(question.target_item_id, question)

    # Identify active unresolved dimensions across UNCLEAR and MISSING items for dependency coupling.
    unresolved_dims: set[str] = set()
    for item in requirements:
        if item.status == RequirementStatus.CONFIRMED:
            continue
        if (
        item.status == RequirementStatus.UNCLEAR
        and item.change_status
        not in {RequirementChangeStatus.CONFLICTED, RequirementChangeStatus.SUPERSEDED}
        and (item.is_future_phase or _is_scope_exclusion_applicable_to_item(item))
    ):
            continue
        dim_id = infer_requirement_dimension(item, resolved_categories)
        if dim_id is None:
            _, dim_id = _infer_text_dimension(_item_text(item), context_item_id=item.id, category_by_id=resolved_categories)
        if dim_id:
            unresolved_dims.add(dim_id)

    # Step 1: Score active conflicts and track which UNCLEAR items are represented by those conflicts.
    conflict_specs: dict[str, _ScoreSpec] = {}
    conflict_represented_req_specs: dict[str, _ScoreSpec] = {}
    conflict_represented_req_ids: set[str] = set()

    for conflict in active_conflicts:
        spec = _score_conflict_item(
            conflict,
            profile=profile,
            items_by_id=items_by_id,
            category_by_id=resolved_categories,
            unresolved_dims=unresolved_dims,
        )
        conflict_specs[conflict.conflict_id] = spec

        linked_q: ClarificationQuestion | None = None
        if conflict.linked_question_id and conflict.linked_question_id in questions_by_id:
            linked_q = questions_by_id[conflict.linked_question_id]
        elif conflict.conflict_id in question_by_conflict_id:
            linked_q = question_by_conflict_id[conflict.conflict_id]

        represented_for_conflict: set[str] = set(conflict.involved_requirement_ids)
        if linked_q is not None:
            represented_for_conflict.add(linked_q.target_item_id)
        for req in requirements:
            if req.status != RequirementStatus.UNCLEAR or not req.evidence_note:
                continue
            match = _DOWNGRADED_CONFLICT_ID_RE.search(req.evidence_note)
            if match and match.group("conflict_id") == conflict.conflict_id:
                represented_for_conflict.add(req.id)

        for rid in represented_for_conflict:
            req_obj = items_by_id.get(rid)
            if req_obj is not None and req_obj.status != RequirementStatus.CONFIRMED:
                conflict_represented_req_ids.add(rid)
                existing_rep = conflict_represented_req_specs.get(rid)
                if existing_rep is None or spec.total_score > existing_rep.total_score:
                    conflict_represented_req_specs[rid] = spec

    # Step 2: Score every non-CONFIRMED requirement.
    req_specs: dict[str, _ScoreSpec] = {}
    for item in requirements:
        if item.status == RequirementStatus.CONFIRMED:
            continue
        spec = _score_requirement_item(
            item,
            profile=profile,
            dimension_reasons=resolved_dim_reasons,
            category_by_id=resolved_categories,
            unresolved_dims=unresolved_dims,
            has_active_contradiction=has_active_contradiction,
        )
        # If an UNCLEAR requirement was downgraded strictly as part of an active conflict,
        # align its RequirementItem risk/priority with the conflict unless its standalone score is higher.
        conflict_spec = conflict_represented_req_specs.get(item.id)
        if conflict_spec is not None and (
            item.id.startswith("req-conflict-") or conflict_spec.total_score >= spec.total_score
        ):
            req_specs[item.id] = conflict_spec
        else:
            req_specs[item.id] = spec

    # Step 3: Assemble raw PrioritizedDecision candidates (conflicts + non-duplicated unresolved reqs).
    raw_decisions: list[PrioritizedDecision] = []

    for conflict in active_conflicts:
        spec = conflict_specs[conflict.conflict_id]
        linked_q = (
            questions_by_id.get(conflict.linked_question_id)
            if conflict.linked_question_id
            else None
        ) or question_by_conflict_id.get(conflict.conflict_id)

        related_req_id: str | None = None
        if linked_q is not None:
            q_req = items_by_id.get(linked_q.target_item_id)
            if q_req is not None and q_req.status != RequirementStatus.CONFIRMED:
                related_req_id = q_req.id
        if related_req_id is None:
            for rid in conflict.involved_requirement_ids:
                inv_req = items_by_id.get(rid)
                if inv_req is not None and inv_req.status != RequirementStatus.CONFIRMED:
                    related_req_id = rid
                    break

        raw_decisions.append(
            PrioritizedDecision(
                decision_id=f"prio-{conflict.conflict_id}",
                rank=1,
                priority=spec.priority,
                score=spec.total_score,
                factor_scores=spec.factors,
                title=conflict.title,
                target_type="CONFLICT",
                target_status=conflict.resolution_status,
                related_requirement_id=related_req_id,
                related_conflict_id=conflict.conflict_id,
                linked_question_id=linked_q.id if linked_q is not None else None,
                dimension_id=spec.dimension_id,
                reason=spec.reason,
                risk_if_unresolved=spec.risk_if_unresolved,
                dependency_notes=list(spec.dependency_notes),
                decision_owner=DecisionOwner.CLIENT,
            )
        )

    active_conflict_involved_ids: set[str] = set(conflict_represented_req_ids)
    for conflict in active_conflicts:
        active_conflict_involved_ids.update(conflict.involved_requirement_ids)

    owner_by_req_id: dict[str, DecisionOwner] = {}
    for item in requirements:
        if item.status == RequirementStatus.CONFIRMED:
            continue
        if item.id in active_conflict_involved_ids:
            owner_by_req_id[item.id] = DecisionOwner.CLIENT
        elif item.decision_owner is not None:
            owner_by_req_id[item.id] = item.decision_owner
        else:
            owner_by_req_id[item.id] = classify_decision_owner(
                item,
                original_request=original_request,
                category_by_id=resolved_categories,
                conflict_involved_ids=active_conflict_involved_ids,
            )

    for item in requirements:
        if item.status == RequirementStatus.CONFIRMED:
            continue
        is_deferred_future = (
            item.is_future_phase
            or (
                item.status == RequirementStatus.UNCLEAR
                and _is_scope_exclusion_applicable_to_item(item)
            )
        ) and item.change_status not in {
            RequirementChangeStatus.CONFLICTED,
            RequirementChangeStatus.SUPERSEDED,
        }
        if is_deferred_future:
            continue
        has_independent_question = item.id in non_conflict_question_by_target_id
        if item.id in conflict_represented_req_ids and not has_independent_question:
            continue

        spec = req_specs[item.id]
        linked_q = non_conflict_question_by_target_id.get(item.id) or any_question_by_target_id.get(item.id)
        if linked_q is not None and linked_q.linked_conflict_id in active_conflict_ids and not has_independent_question:
            continue

        raw_decisions.append(
            PrioritizedDecision(
                decision_id=f"prio-{item.id}",
                rank=1,
                priority=spec.priority,
                score=spec.total_score,
                factor_scores=spec.factors,
                title=item.title,
                target_type="REQUIREMENT",
                target_status=item.status,
                related_requirement_id=item.id,
                related_conflict_id=None,
                linked_question_id=linked_q.id if linked_q is not None else None,
                dimension_id=spec.dimension_id,
                reason=spec.reason,
                risk_if_unresolved=spec.risk_if_unresolved,
                dependency_notes=list(spec.dependency_notes),
                decision_owner=owner_by_req_id.get(item.id),
            )
        )

    raw_decisions.sort(key=_decision_sort_key)
    ranked_decisions = [
        decision.model_copy(update={"rank": idx})
        for idx, decision in enumerate(raw_decisions, start=1)
    ]

    # Step 4: Enrich requirements (STRICTLY excluding CONFIRMED items).
    enriched_requirements: list[RequirementItem] = []
    for item in requirements:
        if item.status == RequirementStatus.CONFIRMED:
            if (
                item.impact_level is not None
                or item.impact_reason is not None
                or item.risk_if_unresolved is not None
            ):
                enriched_requirements.append(
                    item.model_copy(
                        update={
                            "impact_level": None,
                            "impact_reason": None,
                            "risk_if_unresolved": None,
                        }
                    )
                )
            else:
                enriched_requirements.append(item)
            continue

        spec = req_specs[item.id]
        is_deferred_future = (
            item.is_future_phase
            or (
                item.status == RequirementStatus.UNCLEAR
                and _is_scope_exclusion_applicable_to_item(item)
            )
        ) and item.change_status not in {
            RequirementChangeStatus.CONFLICTED,
            RequirementChangeStatus.SUPERSEDED,
        }
        enriched_requirements.append(
            item.model_copy(
                update={
                    "impact_level": spec.priority,
                    "impact_reason": spec.reason,
                    "risk_if_unresolved": spec.risk_if_unresolved,
                    "decision_owner": owner_by_req_id.get(item.id, item.decision_owner),
                    "is_future_phase": is_deferred_future,
                }
            )
        )

    # Step 5: Enrich conflicts cleanly.
    enriched_conflicts: list[ConflictItem] = []
    for conflict in conflicts:
        if conflict.resolution_status == ConflictResolutionStatus.RESOLVED:
            enriched_conflicts.append(
                conflict.model_copy(update={"impact_level": None})
                if conflict.impact_level is not None
                else conflict
            )
        else:
            spec = conflict_specs[conflict.conflict_id]
            enriched_conflicts.append(
                conflict.model_copy(update={"impact_level": spec.priority})
            )

    # Step 6: Enrich and deterministically sort clarification questions (preserving IDs & 1:1 conflict links).
    question_rows: list[tuple[tuple[int, int, int, int, int], ClarificationQuestion]] = []
    for original_idx, question in enumerate(clarification_questions):
        spec: _ScoreSpec | None = None
        if question.linked_conflict_id and question.linked_conflict_id in conflict_specs:
            spec = conflict_specs[question.linked_conflict_id]
        elif question.target_item_id in req_specs:
            spec = req_specs[question.target_item_id]

        if spec is None:
            sort_key = (99, 0, 1, 99, original_idx)
            question_rows.append((sort_key, question))
            continue

        enriched_q = question.model_copy(
            update={
                "impact_level": spec.priority,
                "impact_score": spec.total_score,
                "impact_reason": spec.reason,
                "risk_if_unresolved": spec.risk_if_unresolved,
            }
        )
        sort_key = (
            _PRIORITY_RANK[spec.priority],
            -spec.total_score,
            0 if question.linked_conflict_id else 1,
            _DIMENSION_TIE_ORDER.get(spec.dimension_id, 99),
            original_idx,
        )
        question_rows.append((sort_key, enriched_q))

    question_rows.sort(key=lambda row: row[0])
    sorted_questions = [row[1] for row in question_rows]

    return PrioritizationOutcome(
        requirements=enriched_requirements,
        clarification_questions=sorted_questions,
        conflicts=enriched_conflicts,
        prioritized_decisions=ranked_decisions,
    )
