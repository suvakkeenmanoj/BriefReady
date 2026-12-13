"""Deterministic Software Project Completeness Framework (Round 2)."""

from collections.abc import Callable, Mapping, Sequence, Set as AbstractSet
from dataclasses import dataclass, field
import re
from typing import Literal

from app.schemas.brief import (
    DecisionOwner,
    EvidenceSourceId,
    EvidenceStatus,
    RequirementItem,
    RequirementStatus,
)
from app.services.evidence_verifier import (
    OUT_OF_CURRENT_SCOPE_RE,
    _is_scope_exclusion_applicable_to_item,
)

# --- Domain & Context Applicability Patterns ---

_COMMERCE_PAYMENT_TRIGGER_RE = re.compile(
    r"\b("
    r"e-?commerce|online\s+(?:store|shop)|shopify|woocommerce|checkout|"
    r"shopping\s+cart|add\s+to\s+cart|payment|payments|pay\s+online|"
    r"stripe|razorpay|paypal|payu|cashfree|upi|cash\s+on\s+delivery|"
    r"paid\s+(?:booking|consultation|plan|appointment)|"
    r"subscriptions?|recurring\s+billing|billing|invoice|invoicing|pricing\s+plan|"
    r"food\s+delivery|meal\s+ordering|restaurant\s+marketplace|order\s+(?:food|meals?)|"
    r"sell\s+(?:products|goods|items|tickets|courses|chocolates?|cakes?|food|meals?|merchandise)|"
    r"accept\s+orders|place\s+orders|buy\s+online|monetiz\w+"
    r")\b",
    re.IGNORECASE,
)

_COMPARATIVE_REFERENCE_RE = re.compile(
    r"\b("
    r"(?:simpler|cleaner|easier|faster|cheaper|better|lighter|smaller|stronger|similar|comparable|inspired|alternative)\s+(?:than|to|by)\s+[a-z0-9_-]+(?:\s+[a-z0-9_-]+)?"
    r"|(?:look|looks|feel|feels|works?|built)\s+like\s+[a-z0-9_-]+(?:\s+[a-z0-9_-]+)?"
    r"|unlike\s+[a-z0-9_-]+(?:\s+[a-z0-9_-]+)?"
    r")\b",
    re.IGNORECASE,
)

_NON_PHYSICAL_DELIVERY_PHRASE_RE = re.compile(
    r"\b("
    r"(?:project|software|service|system|application|solution|feature|continuous|milestone|on[- ]time|sprint|agile|saas|"
    r"care|patient|clinical|course|lecture|training|curriculum|educational|content|digital|report|data|document|value|consulting|engagement|grant|research|benefit|public\s+service)\s+deliver(?:y|ies)"
    r"|deliver(?:y|ies)\s+(?:timeline|schedule|date|milestone|milestones|pipeline|phase|cadence|model|standards?)"
    r"|(?:work|lab|laboratory|change|court|purchase|manufacturing|production|repair|maintenance|batch|inspection|service|shift)\s+orders?"
    r"|(?:outbound|warehouse|factory|plant|production)\s+(?:shipment|shipping|freight|dispatch)\s+(?:schedules?|manifests?|logs?|records?|metrics?|tracking)"
    r"|shipping\s+(?:schedules?|manifests?|docks?)"
    r"|(?:finished\s+(?:goods|products)|raw\s+materials|batch\s+products|manufactured\s+(?:goods|products))"
    r")\b",
    re.IGNORECASE,
)

_CONSUMER_STOREFRONT_RE = re.compile(
    r"\b("
    r"e-?commerce|online\s+(?:[a-z]+\s+)?(?:store|shop|bookstore|marketplace)|shopify|woocommerce|"
    r"shopping\s+cart|add\s+to\s+cart|guest\s+checkout|customer\s+checkout|buy\s+online|"
    r"sell\s+(?:[a-z]+\s+){0,3}online|online\s+ordering|accept\s+orders\s+online"
    r")\b",
    re.IGNORECASE,
)

_MANUFACTURING_SIGNAL_RE = re.compile(
    r"\b("
    r"manufacturing|factory|shop[- ]floor|production\s+(?:floor|line|lines|orders?|runs?|batches?|schedule|schedules|tracking|metrics?|monitoring)|"
    r"assembly\s+line|plant\s+(?:operators?|managers?|supervisors?|floor|operations?)|"
    r"oee\b|mes\b|cnc\b|work\s+orders?|raw\s+materials?|scrap\s+rate|equipment\s+downtime|line\s+downtime|"
    r"machine\s+(?:telemetry|status|downtime)|quality\s+(?:control|inspection|inspections?)|shift\s+handover"
    r")\b",
    re.IGNORECASE,
)

_LOGISTICS_SIGNAL_RE = re.compile(
    r"\b("
    r"logistics|fleet\s+(?:dispatch|management|tracking|portal)|freight|waybill|bill\s+of\s+lading|"
    r"route\s+optimization|shipment\s+tracking|dispatchers?|dispatch\s+portal"
    r")\b",
    re.IGNORECASE,
)

_EDUCATION_SIGNAL_RE = re.compile(
    r"\b("
    r"education(?:al)?|e-?learning|lms\b|university|college|school|students?|learners?|"
    r"instructors?|faculty|courses?|curriculum|assignments?|grading|grades|ferpa|attendance\s+recording"
    r")\b",
    re.IGNORECASE,
)

_FINANCE_SIGNAL_RE = re.compile(
    r"\b("
    r"fintech|banking|bank\b|loan(?:s|\s+underwriting)|borrowers?|mortgage|kyc|aml|sox|glba|finra|"
    r"general\s+ledger|underwriting|credit\s+scoring"
    r")\b",
    re.IGNORECASE,
)

_HOSPITALITY_SIGNAL_RE = re.compile(
    r"\b(hospitality|hotel|resort|front[- ]desk|housekeeping|guest\s+check[- ]in|room\s+reservation|tour\s+guides?)\b",
    re.IGNORECASE,
)

_CONSTRUCTION_SIGNAL_RE = re.compile(
    r"\b(construction|building\s+permits?|site\s+inspection|contractors?|building\s+inspectors?|real\s+estate|property\s+management)\b",
    re.IGNORECASE,
)

_GOVERNMENT_SIGNAL_RE = re.compile(
    r"\b(municipal|citizen\s+portal|civic\s+services?|public\s+sector|government\s+(?:portal|services)|caseworkers?|fedramp)\b",
    re.IGNORECASE,
)

_RESEARCH_CONSULTING_SIGNAL_RE = re.compile(
    r"\b(principal\s+investigators?|grant\s+review|research\s+portal|irb\b|scientific\s+workflow|consulting\s+engagement)\b",
    re.IGNORECASE,
)

_MARKETING_SIGNAL_RE = re.compile(
    r"\b(advertising\s+campaign|marketing\s+campaign|campaign\s+analytics|ad\s+spend|media\s+spend|creative\s+assets)\b",
    re.IGNORECASE,
)

_DEVICE_ENVIRONMENT_CONFIRMED_RE = re.compile(
    r"\b("
    r"desktops?(?:\s+(?:computers?|browsers?|terminals?|workstations?))?|laptops?|workstations?|"
    r"office\s+(?:computers?|pcs?)|company\s+(?:computers?|devices?|pcs?|tablets?)|"
    r"tablets?|ipads?|mobile\s+(?:phones?|devices?|browsers?)|smartphones?|cell\s+phones?|phones?\s+and\s+desktops?|"
    r"handheld\s+(?:devices?|scanners?|terminals?)|field\s+(?:tablets?|devices?)|"
    r"consultation\s+rooms?|reception\s+desks?|classroom\s+computers?|site\s+offices?|"
    r"barcode\s+scanners?|scanners?|kiosks?|shop[- ]floor\s+(?:terminals?|tablets?)|"
    r"(?:shared\s+)?(?:factory[- ]floor\s+|warehouse\s+)?terminals?|browser[- ]only|web\s+browsers?|on[- ]site\s+monitors?"
    r")\b",
    re.IGNORECASE,
)

_OPERATING_ENV_OR_DEVICE_GAP_RE = re.compile(
    r"\b("
    r"operating\s+environment|target\s+devices?|devices?|workstations?|terminals?|"
    r"desktops?|laptops?|tablets?|ipads?|handheld|kiosks?|scanners?|mobile|phones?|"
    r"browsers?|screen\s+(?:sizes?|resolution)|wcag|ada\b|accessibility|screen\s*readers?"
    r")\b",
    re.IGNORECASE,
)

_CONSUMER_BRAND_OR_VISUAL_REQUEST_RE = re.compile(
    r"\b("
    r"brand(?:ing)?|logo|brand\s+(?:colors?|identity|guidelines?|assets?)|"
    r"visual\s+(?:style|identity|aesthetic|design|direction|theme)|"
    r"marketing\s+(?:site|website)|look\s+and\s+feel|colou?r\s+(?:palette|scheme)|"
    r"typography|attractive\s+design|modern\s+(?:ui|aesthetic|design)|figma|wireframes?|button\s+colou?r"
    r")\b",
    re.IGNORECASE,
)

_PHYSICAL_DELIVERY_TRIGGER_RE = re.compile(
    r"\b("
    r"e-?commerce|online\s+(?:store|shop)|shipping|ship\s+(?:nationwide|locally|orders|products)|"
    r"delivery|deliveries|fulfil?lment|courier|tracking\s+number|"
    r"physical\s+(?:goods|products|items)|chocolates?|bakery|cakes?|"
    r"food\s+delivery|food\s+order|meal\s+ordering|order\s+meals?|restaurant\s+marketplace|restaurant|"
    r"grocery|groceries|apparel|clothing|merchandise|gift\s+box(?:es)?|perishable"
    r")\b",
    re.IGNORECASE,
)

_FOOD_DELIVERY_MARKETPLACE_RE = re.compile(
    r"\b(food\s+delivery|restaurant\s+marketplace|riders?|order\s+meals?|meal\s+ordering)\b",
    re.IGNORECASE,
)

_SAAS_SUBSCRIPTION_RE = re.compile(
    r"\b(saas|subscriptions?|recurring\s+billing|monthly\s+billing|annual\s+plan|pricing\s+tiers?|seat-?based)\b",
    re.IGNORECASE,
)

_INTEGRATIONS_TRIGGER_RE = re.compile(
    r"\b("
    r"e-?commerce|online\s+(?:store|shop)|marketplace|food\s+delivery|"
    r"booking|appointment|saas|subscription|billing|sso|"
    r"crm|erp|analytics|email\s+(?:alert|notification|confirmation)s?|"
    r"sms|whatsapp|webhook|third-?party|api\s+integration|sync|"
    r"accounting|courier|inventory|payment|payments|"
    r"customer\s+orders?|place\s+orders?|order\s+(?:confirmations?|tracking|management|meals?)"
    r")\b",
    re.IGNORECASE,
)

_PORTFOLIO_SIGNAL_RE = re.compile(
    r"\b("
    r"personal\s+portfolio|portfolio\s+(?:website|site)|"
    r"resume\s+(?:website|site)|cv\s+(?:website|site)|"
    r"showcase\s+(?:my|our)\s+(?:work|projects|photography|designs?)"
    r")\b",
    re.IGNORECASE,
)

_HEALTHCARE_SIGNAL_RE = re.compile(
    r"\b(healthcare|clinic|hospital|patient|patients|doctor|medical|telehealth|ehr|hipaa)\b",
    re.IGNORECASE,
)

_BACKEND_ONLY_RE = re.compile(
    r"\b("
    r"api[- ]only|headless\s+api|cli\s+tool|command[- ]line\s+(?:tool|utility)|"
    r"backend\s+service(?:\s+only)?|rest\s+api\s+backend|microservice|"
    r"background\s+worker|webhook\s+relay|python\s+library|sdk(?:\s+library)?"
    r")\b",
    re.IGNORECASE,
)

_LOCAL_CLI_OR_LIBRARY_RE = re.compile(
    r"\b("
    r"cli\s+tool|command[- ]line\s+(?:tool|utility)|local\s+script|"
    r"pypi\s+package|npm\s+package|python\s+library|sdk(?:\s+library)?|developer\s+library"
    r")\b",
    re.IGNORECASE,
)

_CLI_INFRA_OR_SERVER_TRIGGER_RE = re.compile(
    r"\b("
    r"host(?:ed|ing)?|deploy(?:ed|ment|ing)?|server|cloud|domain(?:\s+name)?|"
    r"aws|gcp|google\s+cloud|azure|vercel|render|netlify|heroku|fly\.io|railway|"
    r"docker|kubernetes|k8s|database|postgres|mysql|redis|rest\s+api|webhook"
    r")\b",
    re.IGNORECASE,
)

_CLI_MULTI_USER_TRIGGER_RE = re.compile(
    r"\b("
    r"multi[- ]user|multiple\s+users|user\s+accounts?|login|sign[- ]in|auth(?:entication)?|"
    r"rbac|roles?|permissions?|admin\s+(?:panel|dashboard|portal|area)|customers?|patients?|staff|employees?"
    r")\b",
    re.IGNORECASE,
)

_REGULATED_COMPLIANCE_RE = re.compile(
    r"\b("
    r"hipaa|gdpr|dpdp|pci[- ]?dss|soc\s*2|iso\s*27001|ferpa|coppa|sox|glba|finra|fedramp|osha|irb|"
    r"compliance|regulatory|audit\s+log(?:s|ging)?|consent\s+records?|"
    r"patient\s+(?:data|records?|privacy)|medical\s+records?|student\s+records?|citizen\s+records?|"
    r"kyc|aml|anti[- ]money\s+laundering|financial\s+regulations?|banking\s+compliance|data\s+retention|phi\b"
    r")\b",
    re.IGNORECASE,
)

_ACCESSIBILITY_CRITICAL_RE = re.compile(
    r"\b("
    r"wcag|ada\s+complian\w*|section\s*508|accessibility|accessible\s+(?:to|for|design|portal|ui|interface|experience)?|"
    r"screen\s*readers?|assistive\s+tech\w*|visually\s+impaired|low\s+vision|blind\s+users?|"
    r"hearing\s+impaired|motor\s+impair\w*|keyboard[- ]only\s+navigation|aria\s+labels?|government\s+portal|public\s+sector\s+portal"
    r")\b",
    re.IGNORECASE,
)

_BOOKING_DOMAIN_RE = re.compile(
    r"\b(booking|appointment|appointments|reservation|reservations|scheduling|clinic\s+schedule|slot\s+picker)\b",
    re.IGNORECASE,
)

_INTERNAL_TOOL_DOMAIN_RE = re.compile(
    r"\b("
    r"internal\s+(?:tool|portal|app|application|dashboard|system|inventory|field|operations?)"
    r"|operations\s+(?:portal|dashboard|system|platform|app)|attendance|leave\s+tracking|hr\s+management"
    r"|employees?|warehouse\s+staff|field\s+technicians?"
    r"|manufacturing|factory|shop[- ]floor|production\s+(?:floor|line|lines|orders?|runs?|monitoring)|plant\s+(?:operators?|managers?|supervisors?|operations?)"
    r")\b",
    re.IGNORECASE,
)

_HIGH_SECURITY_EXPOSURE_RE = re.compile(
    r"\b("
    r"patient|medical|health|hipaa|gdpr|dpdp|pci|ferpa|sox|glba|fedramp|kyc|aml|"
    r"sso|mfa|2fa|two[- ]factor|rbac|multi[- ]tenant|role[- ]based|"
    r"credit\s+cards?|bank\s+account|financial\s+(?:transactions?|accounts?|ledgers?)|"
    r"taxpayer|citizen\s+records?|student\s+records?|pii|phi\b|sensitive\s+data"
    r")\b",
    re.IGNORECASE,
)

_UI_SIGNAL_RE = re.compile(
    r"\b(web|website|site|store|shop|portal|app|application|dashboard|ui|ux|page|mobile|frontend)\b",
    re.IGNORECASE,
)

# --- Concrete vs. Vague/Undecided Coverage Patterns ---

_WRITTEN_NUMBER_WORDS = (
    r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|"
    r"fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|"
    r"fifty|sixty|seventy|eighty|ninety|hundred|thousand|lakhs?|crores?|million|half|couple)"
)

_CONCRETE_BUDGET_RE = re.compile(
    r"(?:"
    r"(?:₹|\$|€|£|\b(?:inr|usd|eur|gbp|rs\.?)\b)\s*\d[\d,]*(?:\.\d+)?(?:\s*[kKlLmM]|\s*(?:lakhs?|crores?|thousand|million))?"
    r"|\b\d[\d,]*(?:\.\d+)?\s*(?:[kKlLmM]\b|\b(?:lakhs?|crores?|thousand|million)\b)?\s*(?:₹|\$|€|£|\b(?:inr|usd|eur|gbp|rs\.?)\b)"
    r"|\b\d[\d,]*(?:[kKlL])?\s+(?:budget|cap)\b"
    r"|\b(?:budget|cap|spend\s+limit|funding|financial\s+cap|allocated\s+amount)\s*(?:is|of|:|around|under|up\s+to)\s*(?:₹|\$|€|£|rs\.?)?\s*\d"
    rf"|\b{_WRITTEN_NUMBER_WORDS}(?:[\s-]+{_WRITTEN_NUMBER_WORDS})*\s+(?:rupees?|inr|rs\.?|dollars?|usd|euros?|eur|pounds?|gbp)\b"
    rf"|\b(?:budget|cap|spend\s+limit|funding|financial\s+cap|allocated\s+amount)\s*(?:is|of|:|around|under|up\s+to)\s+(?:{_WRITTEN_NUMBER_WORDS}[\s-]+)*(?:lakhs?|crores?|thousand|million)\b"
    r"|\b(?:fixed[- ]price|time\s+and\s+materials|monthly\s+retainer)\b"
    r")",
    re.IGNORECASE,
)

_VAGUE_BUDGET_RE = re.compile(
    r"\b(affordable|cheap|low[- ]cost|budget[- ]friendly|inexpensive|reasonable\s+(?:price|cost|budget))\b",
    re.IGNORECASE,
)

_ORDER_THRESHOLD_BUDGET_EXCLUDE_RE = re.compile(
    r"(?:"
    r"\b(?:for\s+)?orders?\s+(?:valued\s+|totaling\s+)?(?:below|under|above|over|exceeding|less\s+than|more\s+than|at\s+least|at\s+most|up\s+to|of)\s*(?:₹|\$|€|£|\b(?:inr|usd|eur|gbp|rs\.?)\b)?\s*\d[\d,]*(?:\.\d+)?(?:\s*[kKlLmM]\b|\s*(?:lakhs?|crores?|thousand|million)\b)?(?:\s*(?:₹|\$|€|£|\b(?:inr|usd|eur|gbp|rs\.?)\b))?"
    r"|\b(?:cash\s+on\s+delivery|\bcod\b|free\s+shipping|shipping|delivery|handling(?:\s+(?:fee|charge))?|surcharge|minimum\s+order|cart\s+value)\b(?![^.;\n]{0,20}\b(?:budget|cap|spend\s+limit|funding)\b)[^.;\n]{0,45}?\b(?:below|under|above|over|at\s+least|at\s+most|up\s+to|of|is|costs?|charge|fee)\s*(?:₹|\$|€|£|\b(?:inr|usd|eur|gbp|rs\.?)\b)?\s*\d[\d,]*(?:\.\d+)?(?:\s*[kKlLmM]\b|\s*(?:lakhs?|crores?|thousand|million)\b)?(?:\s*(?:₹|\$|€|£|\b(?:inr|usd|eur|gbp|rs\.?)\b))?"
    r"|(?:₹|\$|€|£|\b(?:inr|usd|eur|gbp|rs\.?)\b)\s*\d[\d,]*(?:\.\d+)?\s*(?:shipping|delivery|handling|fee|charge|surcharge|per\s+order)\b"
    r"|\b\d[\d,]*(?:\.\d+)?\s*(?:₹|\$|€|£|\b(?:inr|usd|eur|gbp|rs\.?)\b)\s*(?:shipping|delivery|handling|fee|charge|surcharge|per\s+order)\b"
    r")",
    re.IGNORECASE,
)


def _has_concrete_project_budget(text: str) -> bool:
    """Return True when text specifies a concrete project budget rather than an order/COD/shipping threshold."""
    if not text or not text.strip():
        return False
    cleaned = _ORDER_THRESHOLD_BUDGET_EXCLUDE_RE.sub(" ", text)
    return bool(_CONCRETE_BUDGET_RE.search(cleaned))

_INDECISION_OR_DEFERRAL_RE = re.compile(
    r"\b("
    r"flexible|negotiable|undecided|tbd|to\s+be\s+(?:decided|determined|confirmed|finalized)"
    r"|not\s+(?:yet\s+)?(?:sure|decided|confirmed|finalized|fixed)|not\s+(?:yet\s+)?(?:selected|chosen|picked)"
    r"|haven'?t\s+(?:decided|selected|chosen|picked)|have\s+not\s+(?:decided|selected|chosen|picked|finalized)|has\s+not\s+been\s+decided"
    r"|no\s+idea|open\s+to|pending|later(?:\s+on)?|phase\s*2|future\s+phase|eventually"
    r"|down\s+the\s+line|maybe|might|could|asap|as\s+soon\s+as\s+possible|soon|no\s+rush"
    r")\b",
    re.IGNORECASE,
)

_CONCRETE_TIMELINE_RE = re.compile(
    r"\b("
    r"(?:within|in)\s+\d+\s+(?:days?|weeks?|months?|years?)"
    rf"|(?:within|in)\s+{_WRITTEN_NUMBER_WORDS}(?:[\s-]+{_WRITTEN_NUMBER_WORDS})*\s+(?:days?|weeks?|months?|years?)"
    r"|by\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?|q[1-4](?:\s+\d{4})?|end\s+of\s+(?:the\s+)?(?:week|month|quarter|year))"
    r"|(?:deadline|release\s+date|completion\s+date|target\s+date|launch\s+date)\s*(?:is|:)\s*(?:\d{1,2}\s+)?(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|\d)"
    r"|\d+\s+(?:days?|weeks?|months?)\s+(?:timeline|deadline|schedule)"
    rf"|{_WRITTEN_NUMBER_WORDS}(?:[\s-]+{_WRITTEN_NUMBER_WORDS})*\s+(?:days?|weeks?|months?)\s+(?:timeline|deadline|schedule)"
    r")\b",
    re.IGNORECASE,
)

_CONCRETE_PAYMENT_METHOD_RE = re.compile(
    r"\b("
    r"stripe|razorpay|paypal|payu|cashfree|square|braintree|adyen|upi|paytm|phonepe|"
    r"cash\s+on\s+delivery|cod|net\s+banking|bank\s+transfer|wire\s+transfer|"
    r"credit\s+cards?|debit\s+cards?|apple\s+pay|google\s+pay|digital\s+wallets?|qr\s+payments?|"
    r"online\s+payments?\s+only|(?:accept|support|pay)\s+online\s+(?:payments?\s+)?only|"
    r"must\s+pay\s+online(?:\s+only)?"
    r")\b",
    re.IGNORECASE,
)

_RAILWAY_HOSTING_PATTERN = (
    r"(?:railway\.app"
    r"|railway\s+(?:hosting|cloud|platform|deployment|app\s+hosting)"
    r"|(?:deploy(?:ed|ing)?|host(?:ed|ing)?|run(?:ning)?)\s+(?:on|to|with)\s+railway"
    r"|(?:hosting(?:\s+provider)?|host|deployment(?:\s+platform)?|platform)\s*(?:is|:)\s*railway)"
)

_CONCRETE_HOSTING_RE = re.compile(
    r"\b("
    r"aws|amazon\s+web\s+services|gcp|google\s+cloud|azure|vercel|render|netlify|"
    rf"heroku|digitalocean|shopify|cloudflare(?:\s+(?:pages|workers))?|{_RAILWAY_HOSTING_PATTERN}|fly\.io|"
    r"firebase\s+hosting|deploy(?:ed)?\s+(?:on|to)\s+firebase|supabase|linode|hostinger|"
    r"on[- ]premise|self[- ]hosted|vps|cloud\s+hosting|dedicated\s+server|"
    r"internal\s+servers?|company\s+servers?|host(?:ed)?\s+on\s+[a-z0-9_-]+"
    r")\b",
    re.IGNORECASE,
)

_HOSTING_INDECISION_RE = re.compile(
    r"(?:"
    r"\b(?:not\s+sure|not\s+(?:yet\s+)?(?:decided|selected|chosen|picked)|haven'?t\s+(?:decided|selected|chosen|picked)|have\s+not\s+(?:decided|selected|chosen|picked|finalized)|has\s+not\s+been\s+decided|undecided|no\s+idea|open\s+to|tbd|pending|need\s+advice|still\s+(?:deciding|choosing|selecting))\b.{0,55}\b(?:where\s+to\s+host|hosting(?:\s+provider|\s+recommendations?)?|host|domain|server|cloud|deployment|platform)\b"
    r"|\b(?:where\s+to\s+host|hosting(?:\s+provider|\s+recommendations?)?|host|domain|server|cloud|deployment|platform)\b.{0,45}\b(?:not\s+sure|not\s+(?:yet\s+)?(?:decided|selected|chosen|picked)|haven'?t\s+(?:decided|selected|chosen|picked)|have\s+not\s+(?:decided|selected|chosen|picked|finalized)|has\s+not\s+been\s+decided|undecided|tbd|pending|recommendations?\s+welcome)\b"
    r")",
    re.IGNORECASE,
)

_TENTATIVE_INTEGRATION_RE = re.compile(
    r"\b("
    r"(?:may|might|could)\s+(?:add|integrate|connect|include)|"
    r"future\s+phase|phase\s*2|later\s+on|eventually|down\s+the\s+line|nice\s+to\s+have|"
    r"(?:add|integrate)\s+[\w\s]{1,30}\s+later"
    r")\b",
    re.IGNORECASE,
)

_CONCRETE_SECURITY_RE = re.compile(
    r"\b("
    r"gdpr|hipaa|pci[- ]?dss|dpdp|soc\s*2|iso\s*27001|ferpa|coppa|sox|glba|finra|fedramp|"
    r"sso|saml|2fa|mfa|oauth\s*2|rbac|"
    r"internal\s+(?:company\s+)?network\s+only|on[- ]premise\s+network|badge\s+(?:access|login|sign[- ]in)|"
    r"(?:follow|follows|under|using)\s+(?:our|the|existing|company)\s+(?:internal\s+)?(?:security|privacy|access|it)\s+(?:policies|policy|rules)|"
    r"no\s+(?:special|extra|additional)\s+(?:compliance|regulatory|privacy)\s+(?:laws|rules|requirements)"
    r")\b",
    re.IGNORECASE,
)

_CONCRETE_MAINTENANCE_RE = re.compile(
    r"\b("
    r"post[- ]launch\s+(?:support|maintenance|care)"
    r"|ongoing\s+(?:maintenance|support|upkeep|updates)"
    r"|annual\s+maintenance(?:\s+contract)?|\bamc\b"
    r"|maintenance\s+(?:retainer|contract|plan|agreement|sla|arrangements?|window)"
    r"|monthly\s+retainer"
    r"|support\s+(?:retainer|sla|plan|contract|hours)"
    r"|bug[- ]?fix(?:ing|es)?\s+(?:and\s+)?(?:support|maintenance|sla)"
    r"|operational\s+support"
    r"|technical\s+support\s+(?:retainer|sla|plan|after\s+launch)"
    r"|\bsla\b|\bwarranty\b"
    r"|handover(?:\s+and\s+training)?"
    r"|(?:in[- ]house|internal|client)\s+(?:it\s+|ops\s+|operations\s+)?(?:team|staff)\s+(?:will\s+)?(?:maintain|manage|handle|update|run)"
    r"|handled\s+in[- ]house\s+(?:after|post[- ]?)\s*launch"
    r"|\d+[- ](?:month|year)\s+(?:post[- ]launch\s+)?(?:support|maintenance|warranty)"
    r")\b",
    re.IGNORECASE,
)

_CONCRETE_ACCEPTANCE_RE = re.compile(
    r"\b("
    r"acceptance\s+criteria|definition\s+of\s+done|lighthouse\s+score|wcag\s+aa|sub-\d+\s*ms"
    r"|(?:uat|client|stakeholder|compliance|security|regulatory|clinical|qa)\s+(?:approval|sign[- ]off|audit|clearance)"
    r"|sign[- ]off\s+(?:from|by)\s+[a-z0-9\s-]{2,35}"
    r"|passing\s+(?:all\s+)?(?:uat|acceptance|security|compliance|load|performance)\s+(?:tests?|checks?|scenarios?|audits?)"
    r"|\d+(?:\.\d+)?%\s+uptime|zero\s+(?:critical|severity[- ]1|blocker)\s+(?:bugs|defects|issues)"
    r")\b",
    re.IGNORECASE,
)

_STANDALONE_INTEGRATION_RE = re.compile(
    r"\b(no\s+integrations?|no\s+external\s+integrations?|standalone\s+only)\b",
    re.IGNORECASE,
)

# --- Requirement-Level Coverage Patterns (Hoisted Module Constants) ---

_BUDGET_REQ_RE = re.compile(
    r"\b(budget|pricing\s+model|project\s+price|total\s+cost|project\s+cost|quote|cost\s+estimate|retainer|commercial\s+terms|hourly\s+rate|fixed[- ]price|spend\s+limit|funding|financial\s+cap|allocated\s+amount)\b",
    re.IGNORECASE,
)

_TIMELINE_REQ_RE = re.compile(
    r"\b(timeline|deadline|launch\s+date|release\s+date|completion\s+date|target\s+date|go[- ]live|project\s+schedule|delivery\s+schedule|milestone\s+schedule|milestones?|timeframe|target\s+launch|delivery\s+date)\b",
    re.IGNORECASE,
)

_ADMIN_DASHBOARD_RE = re.compile(
    r"\b("
    r"admin\s+(?:dashboard|panel|portal|console|interface|controls)"
    r"|administrator\s+(?:dashboard|panel|portal|controls)"
    r"|back[- ]?office(?:\s+(?:dashboard|panel|portal))?"
    r")\b",
    re.IGNORECASE,
)

_ADMIN_ROLE_RE = re.compile(
    r"\b("
    r"admin\s+(?:dashboard|panel|portal|console|role|access|controls|area|section|page)"
    r"|administrator(?:\s+(?:role|access|dashboard|panel|area))?"
    r"|hr\s+admin|store\s+admin|store\s+owner|superadmin|system\s+admins?|it\s+admins?|enterprise\s+admins?"
    r"|staff\s+(?:roles?|permissions?|access|workflow|workflows|portal)"
    r"|manager\s+(?:roles?|access|approval|portal)"
    r"|back[- ]?office"
    r")\b",
    re.IGNORECASE,
)

_SINGLE_OWNER_ADMIN_RE = re.compile(
    r"\b("
    r"accessible\s+only\s+to\s+me|only\s+(?:accessible\s+to\s+|for\s+)?me"
    r"|(?:restricted|limited)\s+(?:exclusively|solely|only)\s+to\s+me"
    r"|(?:just|solely|exclusively)\s+(?:for\s+)?me\b|for\s+my\s+(?:personal\s+|own\s+)?use\s+only"
    r"|only\s+(?:the\s+)?(?:owner|myself)\b"
    r"|only\s+(?:i|the\s+owner|myself)\s+(?:can|should|will|need\s+to|have\s+to)?\s*"
    r"(?:access|log\s+in(?:to)?|sign\s+in(?:to)?|manage|edit|update|use)\b"
    r"|only\s+i\b[^.;\n]{0,35}\b(?:admin|panel|dashboard|area|login|access)\b"
    r"|(?:manage|managed|access(?:ed)?|used|edited)\b[^.;\n]{0,40}\b(?:by\s+me\s+alone|solely\s+by\s+me|alone)\b"
    r"|(?:i\s+am|as)\s+the\s+(?:only|sole)\s+(?:admin|administrator)\b"
    r"|single[- ]owner(?:\s+admin)?|owner[- ]only(?:\s+admin)?|sole\s+(?:admin|owner)"
    r")\b",
    re.IGNORECASE,
)

_CUSTOMER_ACCOUNT_RE = re.compile(
    r"\b("
    r"customer\s+accounts?|registered\s+customers?|customer\s+registration"
    r"|user\s+registration|member\s+accounts?|accounts?\s+and\s+order\s+history"
    r"|create\s+(?:an?\s+)?(?:customer\s+)?accounts?"
    r")\b",
    re.IGNORECASE,
)

_GUEST_CHECKOUT_RE = re.compile(
    r"\b("
    r"guest\s+checkout|checkout\s+as\s+(?:a\s+)?guest"
    r"|without\s+(?:creating\s+)?(?:an?\s+)?account|without\s+logging\s+in"
    r"|no\s+(?:customer\s+)?accounts?\s+(?:needed|required)"
    r"|no\s+login\s+(?:is\s+)?(?:needed|required)|no\s+registration(?:\s+required)?"
    r")\b",
    re.IGNORECASE,
)

_SINGLE_ROLE_INTERNAL_RE = re.compile(
    r"\b(?:"
    r"internal\s+(?:[a-z0-9_-]+\s+){0,3}(?:tool|app|application|portal|system|dashboard)\s+"
    r"(?:exclusively|solely|only\s+)?for\s+(?:[a-z0-9_-]+\s+){1,3}only"
    r"|(?:for|used\s+(?:only\s+)?by|accessible\s+(?:only\s+)?to)\s+"
    r"(?:internal\s+)?(?:warehouse\s+staff|staff|employees?|technicians?|admins?|team\s+members?)\s+only"
    r")\b",
    re.IGNORECASE,
)

_AUTH_ONLY_RE = re.compile(
    r"\b(log\s*in|sign\s*in|sign\s*up|authentication|password|oauth|sso|2fa|mfa)\b",
    re.IGNORECASE,
)

_ROLE_MODEL_EXPLICIT_RE = re.compile(
    r"\b("
    r"rbac|role[- ]based(?:\s+access(?:\s+control)?)?"
    r"|permission\s+levels?|access\s+control\s+(?:matrix|model|rules)"
    r"|user\s+roles?\s+(?:include|are|:)"
    r"|admin\s+and\s+staff"
    r")\b",
    re.IGNORECASE,
)

_OPERATIONAL_ROLE_GROUPS: tuple[re.Pattern[str], ...] = (
    _ADMIN_ROLE_RE,
    _CUSTOMER_ACCOUNT_RE,
    _GUEST_CHECKOUT_RE,
    re.compile(r"\b(?:employees?|staff\s+members?)\b.{0,35}\b(?:submit|check\s*in|portal|account|role|request)\b|\b(?:employee|staff)\s+(?:portal|account|role)\b", re.IGNORECASE),
    re.compile(r"\b(?:line\s+managers?|finance\s+managers?|managers?|approvers?)\b.{0,40}\b(?:approve|approval|review|portal|role|access)\b|\b(?:approvals?|procurement|review|transfers?)\b.{0,65}\b(?:finance\s+managers?|line\s+managers?|department\s+managers?)\b", re.IGNORECASE),
    re.compile(r"\b(?:warehouse\s+(?:clerks?|staff|operators?)|inventory\s+(?:clerks?|staff)|plant\s+operators?|factory\s+(?:workers?|operators?)|field\s+technicians?)\b.{0,45}\b(?:manage|handle|process|update|transfers?|stock|portal|access|role|inspect|dispatch|schedule|log|track|submit|record|perform)\b|\b(?:procurement|stock|inventory|warehouse|work\s+orders?|transfers?|portal|access|roles?|inspections?|dispatch)\b.{0,75}\b(?:warehouse\s+(?:clerks?|staff|operators?)|inventory\s+(?:clerks?|staff)|plant\s+operators?|factory\s+(?:workers?|operators?))\b", re.IGNORECASE),
    re.compile(r"\b(?:line\s+supervisors?|plant\s+managers?|shift\s+(?:leads?|supervisors?)|quality\s+inspectors?|dispatchers?|fleet\s+managers?)\b.{0,45}\b(?:manage|handle|approve|review|update|inspect|dispatch|schedule|track|supervise|oversee|access|role)\b|\b(?:work\s+orders?|quality\s+inspections?|equipment\s+repairs?|transfers?|approvals?|dispatch)\b.{0,75}\b(?:line\s+supervisors?|plant\s+managers?|shift\s+(?:leads?|supervisors?)|quality\s+inspectors?|dispatchers?|fleet\s+managers?)\b", re.IGNORECASE),
    re.compile(r"\b(?:doctors?|clinicians?|practitioners?|nurses?|receptionists?)\b.{0,35}\b(?:portal|dashboard|panel|login|account|role|access|manage|review|schedule)\b", re.IGNORECASE),
    re.compile(r"\b(?:patients?|students?|learners?|applicants?|trainees?)\b.{0,35}\b(?:portal|dashboard|panel|login|account|role|access|register|enroll|submit)\b", re.IGNORECASE),
    re.compile(r"\b(?:instructors?|teachers?|faculty|registrars?|researchers?|investigators?|lab\s+technicians?)\b.{0,35}\b(?:portal|dashboard|panel|login|account|role|access|manage|review|grade|record)\b", re.IGNORECASE),
    re.compile(r"\b(?:loan\s+officers?|underwriters?|compliance\s+officers?|auditors?|borrowers?|caseworkers?|citizens?|claimants?)\b.{0,40}\b(?:portal|dashboard|panel|login|account|role|access|approve|review|submit|file)\b", re.IGNORECASE),
    re.compile(r"\b(?:guests?|tenants?|property\s+managers?|contractors?|site\s+inspectors?|front[- ]desk)\b.{0,40}\b(?:portal|dashboard|panel|login|account|role|access|book|check[- ]in|manage|inspect|submit)\b", re.IGNORECASE),
    re.compile(r"\b(?:kitchen\s+partners?|restaurant\s+partners?|vendors?|sellers?|merchants?)\b.{0,45}\b(?:portal|dashboard|panel|login|account|role|access|update|menus?|manage|accept|orders?)\b", re.IGNORECASE),
    re.compile(r"\b(?:delivery\s+riders?|riders?|drivers?|dog\s+walkers?|walkers?)\b.{0,45}\b(?:portal|dashboard|panel|view|app(?:\s+mode)?|assignment|accept|share|gps|deliver|login|account|role|access)\b", re.IGNORECASE),
    re.compile(r"\b(?:editor|viewer|moderator|reviewer|contributor)\s+(?:roles?|access|permissions?)\b|\b(?:editors?|viewers?|reviewers?|contributors?)\b.{0,20}\b(?:roles?|permissions?)\b", re.IGNORECASE),
)

_MARKETPLACE_PARTNER_OR_PROVIDER_RE = re.compile(
    r"\b(?:kitchen\s+partners?|restaurant\s+partners?|vendors?|sellers?|merchants?|delivery\s+riders?|riders?|drivers?|dog\s+walkers?|walkers?)\b.{0,45}\b(?:portal|dashboard|panel|view|app(?:\s+mode)?|assignment|accept|share|gps|update|menus?|manage|deliver|orders?)\b",
    re.IGNORECASE,
)

_MARKETPLACE_CONSUMER_WORKFLOW_RE = re.compile(
    r"\b(?:pet\s+owners?\s+(?:book|pay|chat|schedule|request)|customers?\s+(?:order\s+(?:meals?|food|from)|book\s+(?:appointments?|visits?|services?)))\b",
    re.IGNORECASE,
)

_ROLE_PERMISSION_INDECISION_RE = re.compile(
    r"(?:"
    r"\b(?:account\s+registration|customer\s+accounts?|guest\s+(?:access|checkout)|permission\s+levels?|access\s+(?:levels?|rights|rules)|roles?\s+and\s+permissions?)\b[^.;\n]{0,50}\b(?:not\s+(?:yet\s+)?(?:decided|defined|specified|finalized|clear)|undecided|tbd|to\s+be\s+(?:decided|determined|confirmed)|unclear)\b"
    r"|\b(?:not\s+(?:yet\s+)?(?:decided|defined|specified|finalized|clear)|undecided|tbd|unclear)\b[^.;\n]{0,50}\b(?:account\s+registration|customer\s+accounts?|guest\s+(?:access|checkout)|permission\s+levels?|access\s+(?:levels?|rights|rules)|roles?\s+and\s+permissions?)\b"
    r")",
    re.IGNORECASE,
)

_USERS_ROLES_UNRESOLVED_RE = re.compile(
    r"\b(roles?|permissions?|user\s+types?|permission\s+levels?|access\s+control|"
    r"customer\s+accounts?\s+vs\.?\s+guest|guest\s+access|cms\s+login|"
    r"account\s+(?:permissions|types|requirements))\b",
    re.IGNORECASE,
)

_PORTFOLIO_CONTENT_OWNERSHIP_RE = re.compile(
    r"\b("
    r"cms\s+(?:dashboard|login|admin|panel)|headless\s+cms|wordpress|sanity|contentful"
    r"|static\s+(?:site|website)|managed\s+in\s+code|edit(?:ed)?\s+in\s+code"
    r"|no\s+cms\s+(?:needed|required)"
    r")\b",
    re.IGNORECASE,
)

_DESIGN_UX_REQ_RE = re.compile(
    r"\b(design|branding|brand|logo|ui|ux|theme|visual|color|layout|figma|wireframe|responsive|mobile[- ]friendly|aesthetic)\b",
    re.IGNORECASE,
)

_DESIGN_UX_CONCRETE_RE = re.compile(
    r"\b(figma|brand\s+guidelines|design\s+system|style\s+guide|wireframes?|existing\s+mockups?)\b",
    re.IGNORECASE,
)

_HOSTING_REQ_RE = re.compile(
    rf"\b(hosting|dns|aws|amazon\s+web\s+services|gcp|google\s+cloud|azure|vercel|render|netlify|heroku|digitalocean|shopify|cloudflare(?:\s+(?:pages|workers))?|{_RAILWAY_HOSTING_PATTERN}|fly\.io|firebase\s+hosting|supabase|linode|hostinger|self[- ]hosted|vps|on[- ]premise|cloud\s+hosting|deployment\s+environment|internal\s+servers?|company\s+servers?)\b",
    re.IGNORECASE,
)

_SECURITY_REQ_RE = re.compile(
    r"\b(security|privacy|compliance|gdpr|hipaa|pci|dpdp|dpia|ferpa|coppa|sox|glba|finra|fedramp|"
    r"kyc|aml|soc\s*2|iso\s*27001|2fa|mfa|sso|oauth|encryption|audit\s+log|data\s+retention|pii|"
    r"access\s+restrictions?|company\s+security|data[- ]handling)\b",
    re.IGNORECASE,
)

_SENSITIVE_DATA_OR_ACCOUNT_RE = re.compile(
    r"\b(login|account|accounts|register|registration|admin|staff|employee|patient|booking|appointment|checkout|payment|payments|orders?|customer|saas|subscription|database|profile)\b",
    re.IGNORECASE,
)

_CUSTOMER_SUPPORT_FEATURE_RE = re.compile(
    r"\b("
    r"customer\s+support|support\s+tickets?|ticketing\s+support|helpdesk"
    r"|support\s+portal|live\s+chat\s+support|chat\s+support"
    r")\b",
    re.IGNORECASE,
)

_MAINTENANCE_UNRESOLVED_RE = re.compile(
    r"\b("
    r"post[- ]launch|ongoing\s+(?:maintenance|support|updates)"
    r"|annual\s+maintenance|\bamc\b|\bwarranty\b|\bsla\b"
    r"|maintenance\s+(?:plan|contract|retainer|arrangements?|support|sla)"
    r"|monthly\s+retainer|support\s+(?:retainer|sla|plan|contract)"
    r"|bug[- ]?fix(?:ing|es)?\s+(?:and\s+)?(?:support|maintenance)"
    r"|handover|content\s+updates\s+after\s+launch"
    r")\b",
    re.IGNORECASE,
)

_ACCEPTANCE_REQ_RE = re.compile(
    r"\b(acceptance\s+criteria|definition\s+of\s+done|sign[- ]off|success\s+metrics|uat|performance\s+target|latency|load\s+time)\b",
    re.IGNORECASE,
)

_PAYMENT_INTEGRATION_CONTEXT_RE = re.compile(
    r"\b("
    r"payment(?:s|\s+(?:processor|gateway|method|provider|integration|api|webhook|flow|system)s?)?"
    r"|billing(?:\s+(?:integration|processor|system|api|webhook|cycle|engine))?"
    r"|invoicing|subscription\s+billing|recurring\s+billing"
    r"|stripe|razorpay|paypal|payu|cashfree|square|braintree|adyen|upi|cash\s+on\s+delivery|cod"
    r")\b",
    re.IGNORECASE,
)

_NON_PAYMENT_INTEGRATION_RE = re.compile(
    r"\b("
    r"(?:(?:crm|erp|analytics|accounting|inventory|calendar)\s+(?:integration|integrations|sync|api|connector|software|system))"
    r"|(?:crm\s+and\s+erp|erp\s+and\s+crm)(?:\s+(?:integration|integrations|sync|systems?))?"
    r"|(?:integrat(?:e|es|ed|ing)|connect(?:s|ed|ing)?|sync(?:s|ed|ing)?|external|third[- ]party|existing)\s+(?:(?:with|to|into)\s+)?(?:[a-z0-9_-]+\s+){0,3}(?:crm|erp|analytics|accounting|inventory|calendar)"
    r"|salesforce|hubspot|zoho|quickbooks|xero|sap(?:\s+(?:erp|accounting))?(?:\s+(?:api|integration|sync))?|tally"
    r"|google\s+analytics|ga4|mixpanel|posthog|segment|amplitude"
    r"|smtp|sendgrid|mailgun|postmark|mailchimp|email\s+(?:alert|notification|confirmation)s?|(?:(?:order|booking|payment|delivery|dispatch)\s+)?confirmation\s+emails?|transactional\s+emails?|email\s+receipts?"
    r"|twilio|whatsapp(?:\s+(?:business|cloud))?\s+(?:(?:order|booking|delivery|status|payment)\s+)?(?:notifications?|alerts?|messages?|confirmations?|updates?|api|integration)"
    r"|firebase(?:\s+(?:push\s+)?notifications?|\s+cloud\s+messaging|\s+integration)?"
    r"|push\s+notifications?\s+(?:via|with|using)\s+(?:firebase|fcm|onesignal|apns)"
    r"|sms\s+(?:notifications?|alerts?|gateway|api)"
    r"|slack\s+(?:notifications?|integration|alerts?)|microsoft\s+teams|google\s+calendar"
    r"|courier\s+api|shiprocket|delhivery|zapier|(?:shipping|carrier|delivery|courier)[- ]provider(?:\s+(?:api|apis|integration|integrations|sync))?"
    r"|(?:external|third[- ]party)\s+(?:system\s+)?(?:integrations?|apis?|services?|notifications?)"
    r")\b",
    re.IGNORECASE,
)

_PAYMENTS_REQ_RE = re.compile(
    r"\b(payment\s+(?:gateway|methods?|providers?)|online\s+payments?|digital\s+payments?|stripe|razorpay|paypal|paytm|phonepe|upi|cashfree|payu|square|adyen|cash\s+on\s+delivery|cod|net\s+banking|bank\s+transfer|wire\s+transfer|credit\s+cards?|debit\s+cards?|digital\s+wallets?|qr\s+payments?)\b",
    re.IGNORECASE,
)

_DELIVERY_TRACKING_ONLY_RE = re.compile(
    r"\b(order\s+(?:status\s+)?tracking|delivery\s+tracking|live\s+tracking|track\s+(?:orders?|deliver(?:y|ies))|tracking)\b",
    re.IGNORECASE,
)

_DELIVERY_ZONES_RE = re.compile(
    r"\b("
    r"shipping\s+(?:zones?|regions?|coverage)|delivery\s+(?:zones?|regions?|radius|areas?|coverage)"
    r"|within\s+\d+\s*(?:km|kilometers?|miles?)"
    r"|local\s+delivery\s+only|city[- ]wide\s+delivery"
    r"|ship(?:ping)?\s+(?:nationwide|locally|internationally|pan[- ]india)"
    r"|nationwide\s+(?:shipping|delivery)|pan[- ]india\s+(?:shipping|delivery)|international\s+shipping"
    r")\b",
    re.IGNORECASE,
)

_DELIVERY_CHARGES_RE = re.compile(
    r"\b("
    r"delivery\s+(?:fee|fees|charge|charges)|shipping\s+(?:fee|fees|cost|rates?|charges?)"
    r"|no\s+(?:shipping|delivery)\s+(?:fee|fees|charge|charges|cost|costs|surcharge|surcharges)\b"
    r"|free\s+(?:shipping|delivery)(?:\s+above\s+\S+)?|flat[- ]rate\s+(?:shipping|delivery)"
    r")\b",
    re.IGNORECASE,
)

_DELIVERY_FULFILLMENT_METHOD_RE = re.compile(
    r"\b("
    r"local\s+pickup\s+only|pickup\s+only|self[- ]pickup|in[- ]store\s+pickup|pickup\s+(?:available|option)"
    r"|in[- ]house\s+(?:riders?|drivers?|delivery\s+fleet)|own\s+(?:riders?|drivers?|fleet)"
    r"|courier\s+partner|third[- ]party\s+(?:courier|delivery)|fulfil?lment\s+partner"
    r"|shiprocket|delhivery|bluedart|fedex|dhl|dunzo|porter|cold[- ]pack"
    r")\b",
    re.IGNORECASE,
)

_DELIVERY_PICKUP_ONLY_RE = re.compile(
    r"\b("
    r"local\s+pickup\s+only|pickup\s+only"
    r"|no\s+(?:shipping|delivery)(?!\s+(?:fee|fees|charge|charges|cost|costs|surcharge|surcharges|rate|rates|minimum|threshold|limit)s?\b)\b"
    r")\b",
    re.IGNORECASE,
)

_DELIVERY_LOGISTICS_GAP_RE = re.compile(
    r"\b("
    r"shipping\s+(?:zones?|regions?|methods?|fees?|rules?|coverage)"
    r"|delivery\s+(?:zones?|regions?|fees?|charges?|logistics|partners?|rules?|fulfil?lment)"
    r"|fulfil?lment\s+(?:rules?|workflow|arrangements?)|courier|dispatch\s+rules?"
    r"|perishable\s+goods|pickup\s+options?"
    r")\b",
    re.IGNORECASE,
)

_COURIER_OR_DELIVERY_INDECISION_RE = re.compile(
    r"(?:"
    r"\b(?:not\s+sure|haven'?t\s+(?:decided|selected|chosen|picked)|have\s+not\s+(?:decided|selected|chosen|picked)|undecided|tbd|pending|open\s+to|need\s+advice)\b.{0,45}\b(?:courier(?:\s+partner)?|delivery\s+partner|fulfil?lment\s+partner|shipping\s+provider)\b"
    r"|\b(?:courier(?:\s+partner)?|delivery\s+partner|fulfil?lment\s+partner|shipping\s+provider)\b.{0,45}\b(?:not\s+sure|haven'?t\s+(?:decided|selected|chosen|picked)|have\s+not\s+(?:decided|selected|chosen|picked)|undecided|tbd|pending)\b"
    r")",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CompletenessDimension:
    """Definition of one software requirements completeness dimension."""

    id: str
    title: str
    description: str
    default_question: str
    rationale: str
    is_applicable: Callable[[str, Sequence[RequirementItem]], bool]
    is_covered: Callable[[str, Sequence[RequirementItem], Mapping[str, str]], bool]
    question_builder: Callable[[str, Sequence[RequirementItem]], tuple[str, str]] | None = None


@dataclass(frozen=True)
class ProjectContextProfile:
    """Structured domain and risk profile inferred deterministically from verified context."""

    domain: Literal[
        "ecommerce",
        "food_delivery",
        "saas",
        "healthcare",
        "portfolio",
        "internal_tool",
        "api_cli",
        "booking",
        "general",
    ]
    has_ui: bool
    is_local_cli_or_library: bool
    is_single_owner_portfolio: bool
    regulated_compliance: bool
    accessibility_critical: bool
    financial_transactional: bool
    high_security_exposure: bool
    industry_sector: str = "general"
    domain_confidence: Literal["HIGH", "MEDIUM", "LOW"] = "MEDIUM"
    is_internal_operations: bool = False
    operating_environment_specified: bool = False


@dataclass(frozen=True)
class DimensionAssessment:
    """Internal four-state completeness assessment preserving public three-state outputs."""

    dimension_id: str
    status: Literal["CONFIRMED", "UNCLEAR", "MISSING", "NOT_APPLICABLE"]
    context_reason: str
    applicable: bool


@dataclass(frozen=True)
class CompletenessOutcome:
    """Combined requirements list, internal L2 assessments, and dimension-aware question suggestions."""

    requirements: list[RequirementItem] = field(default_factory=list)
    suggested_questions: dict[str, tuple[str, str]] = field(default_factory=dict)
    context_profile: ProjectContextProfile | None = None
    dimension_assessments: tuple[DimensionAssessment, ...] = ()
    dimension_reasons: dict[str, str] = field(default_factory=dict)


def _combined_req_text(item: RequirementItem) -> str:
    quotes = [q for q in (item.evidence_quote, *(ev.quote for ev in item.evidence_items)) if q]
    unique_quotes = " ".join(dict.fromkeys(quotes))
    return f"{item.title} {item.description} {unique_quotes}"


def _combined_context(original_request: str, requirements: Sequence[RequirementItem]) -> str:
    return " ".join([original_request, *(_combined_req_text(r) for r in requirements)])


def _strip_comparative_references(text: str) -> str:
    """Remove comparative product mentions ('simpler than Shopify') before domain triggers."""
    return _COMPARATIVE_REFERENCE_RE.sub(" ", text)


def _strip_non_physical_delivery(text: str) -> str:
    """Remove software/project delivery idioms before checking physical shipping triggers."""
    return _NON_PHYSICAL_DELIVERY_PHRASE_RE.sub(" ", text)


_NON_COMMERCE_SHOWCASE_MENTION_RE = re.compile(
    r"\b(?:chocolate|chocolates|food|bakery|cake|cakes|pastry|pastries|culinary|apparel|clothing|fashion|product|products|merchandise)\s+"
    r"(?:photography|photos?|pictures?|videography|shoots?|portfolio|gallery|art|artwork|styling)\b",
    re.IGNORECASE,
)


def _strip_non_commerce_subject_mentions(text: str) -> str:
    """Remove artistic portfolio showcase terms ('chocolate photography') before physical delivery checks."""
    return _NON_COMMERCE_SHOWCASE_MENTION_RE.sub(" ", text)


_EXCLUSION_CLAUSE_SPLIT_RE = re.compile(
    r"(?:,\s*(?:but|however|though|although|yet|whereas|while|so|and)\b"
    r"|\s+\b(?:but|however|though|although|whereas)\b"
    r"|,\s*(?=\b(?:without|excluding|except(?:\s+for)?|which\s+(?:is|are))\b)"
    r"|\s+(?=\b(?:without|excluding|except(?:\s+for)?)\b)"
    r"|,\s*(?:and\s+)?(?=\bno\b)"
    r"|\s+\b(?:and|with)\s+(?=\bno\b)"
    r"|\s*[\u2014\u2013]\s*|\s+--\s+"
    r"|[()])",
    re.IGNORECASE,
)

_ANAPHORIC_OUT_OF_SCOPE_CLAUSE_RE = re.compile(
    r"^\s*(?:it|this|that|they|these|those|which|such\s+(?:features?|integrations?))\s+"
    r"(?:is|are|will\s+not\s+be|won'?t\s+be|should\s+not\s+be)\s+"
    r"(?:not\s+(?:part\s+of|in)|excluded\s+from|outside\s+(?:of\s+)?|out\s+of)\s+"
    r"(?:the\s+)?(?:(?:current|initial|phase\s*1|mvp|this)\s+)?scope\b",
    re.IGNORECASE,
)

_EXCLUDED_CAPABILITY_OBJECT_PHRASE = (
    r"(?:(?:any|a|an|the|online|digital|electronic|virtual|card|upi|physical|product|"
    r"international|domestic|local|third[- ]party|external|courier|postal|parcel|express|"
    r"web|public|customer|client)\s+){0,5}"
    r"(?:(?:(?:web|public|online|e-?commerce)\s+)?storefronts?"
    r"|e-?commerce(?:\s+(?:features?|functionality|store|capabilities?))?"
    r"|online\s+(?:store|shop|ordering)"
    r"|payment\s+(?:processing|gateways?|methods?|integrations?)"
    r"|payments?|checkout|billing|subscriptions?"
    r"|stripe|razorpay|paypal|upi|cash\s+on\s+delivery"
    r"|deliver(?:y|ies)|shipping|fulfil?lment|logistics|courier"
    r"|shipping[- ]provider(?:\s+integration)?|accounting(?:\s+software)?(?:\s+integration)?"
    r"|sms(?:\s+(?:notifications?|alerts?|messages?|gateway|api))?"
    r"|(?:email|order|push|whatsapp)\s+notifications?"
    r"|google\s+analytics|analytics|integrations?)"
)

_EXCLUDED_LIST_SEP = r"(?:\s*(?:,\s*(?:or|nor)?|or|nor)\s*)"
_PASSIVE_LIST_SEP = r"(?:\s*(?:,\s*(?:or|and)?|or|and)\s*)"

_NEGATED_EXCLUDED_SPAN_RE = re.compile(
    rf"(?:"
    rf"\b(?:do(?:es)?\s+not|don'?t|doesn'?t|did\s+not|didn'?t|will\s+not|won'?t)\s+"
    rf"(?:require|need|include|have|support|use|want|offer|handle|accept|process)\s+"
    rf"{_EXCLUDED_CAPABILITY_OBJECT_PHRASE}(?:{_EXCLUDED_LIST_SEP}{_EXCLUDED_CAPABILITY_OBJECT_PHRASE})*"
    rf"|\b(?:exclude[sd]?|skip(?:ped)?|omit(?:ted)?)\s+"
    rf"{_EXCLUDED_CAPABILITY_OBJECT_PHRASE}(?:{_EXCLUDED_LIST_SEP}{_EXCLUDED_CAPABILITY_OBJECT_PHRASE})*"
    rf"|\b{_EXCLUDED_CAPABILITY_OBJECT_PHRASE}(?:{_PASSIVE_LIST_SEP}{_EXCLUDED_CAPABILITY_OBJECT_PHRASE})*"
    rf"\s+(?:is|are|will\s+not\s+be|won'?t\s+be)?\s*not\s+(?:required|needed|included|applicable|supported)\b"
    rf"|\bno\s+{_EXCLUDED_CAPABILITY_OBJECT_PHRASE}(?:{_EXCLUDED_LIST_SEP}{_EXCLUDED_CAPABILITY_OBJECT_PHRASE})*"
    rf")",
    re.IGNORECASE,
)

_NEGATED_WHOLE_CLAUSE_RE = re.compile(
    rf"(?:"
    rf"^\s*(?:without|excluding|except(?:\s+for)?)\b"
    rf"|^\s*no\s+{_EXCLUDED_CAPABILITY_OBJECT_PHRASE}\b"
    rf")",
    re.IGNORECASE,
)

_DEFERRED_SUBCLAUSE_SPLIT_RE = re.compile(
    r"\s+\b(?:and|or|while|plus)\b\s+(?=(?:(?:we|they|i|you|the\s+client)\s+)?(?:may|might|could|would|plan\s+to|consider(?:ing)?|add(?:ing)?|integrat(?:e|ing)|includ(?:e|ing)))",
    re.IGNORECASE,
)

_DEFERRED_CONSIDERATION_SIGNAL_RE = re.compile(
    r"\b(?:may|might|could|consider|future\s+phase|phase\s*2|later(?:\s+phase)?|analytics)\b",
    re.IGNORECASE,
)


def _strip_anaphoric_preceding_clause(clause: str) -> str:
    """Drop only the trailing deferred subclause if `clause` coordinates earlier positive items with `and`."""
    parts = _DEFERRED_SUBCLAUSE_SPLIT_RE.split(clause)
    if len(parts) > 1 and _DEFERRED_CONSIDERATION_SIGNAL_RE.search(parts[-1]):
        return " ".join(part.strip() for part in parts[:-1] if part.strip())
    return ""


def _strip_excluded_clauses(text: str) -> str:
    """Drop explicitly negated capabilities and out-of-current-scope clauses while keeping positive clauses."""
    kept_clauses: list[str] = []
    for sentence in re.split(r"[.!?\n;]+", text):
        trimmed_sentence = sentence.strip()
        if not trimmed_sentence:
            continue
        clauses = [
            clause.strip()
            for clause in _EXCLUSION_CLAUSE_SPLIT_RE.split(trimmed_sentence)
            if clause and clause.strip()
        ]
        processed_clauses = list(clauses)
        excluded_flags = [
            bool(
                _NEGATED_WHOLE_CLAUSE_RE.search(clause)
                or OUT_OF_CURRENT_SCOPE_RE.search(clause)
            )
            for clause in clauses
        ]
        for idx, clause in enumerate(clauses):
            if _ANAPHORIC_OUT_OF_SCOPE_CLAUSE_RE.search(clause):
                excluded_flags[idx] = True
                if idx > 0 and not excluded_flags[idx - 1]:
                    trimmed_prev = _strip_anaphoric_preceding_clause(processed_clauses[idx - 1])
                    if trimmed_prev:
                        processed_clauses[idx - 1] = trimmed_prev
                    else:
                        excluded_flags[idx - 1] = True
        for clause, is_excluded in zip(processed_clauses, excluded_flags):
            if is_excluded:
                continue
            cleaned_clause = _NEGATED_EXCLUDED_SPAN_RE.sub(" ", clause).strip()
            if cleaned_clause:
                kept_clauses.append(cleaned_clause)
    return " ".join(kept_clauses)


def _extract_excluded_clauses_text(text: str) -> str:
    """Collect only the negated/out-of-scope spans and clauses from `text`."""
    excluded_parts: list[str] = []
    for sentence in re.split(r"[.!?\n;]+", text):
        trimmed_sentence = sentence.strip()
        if not trimmed_sentence:
            continue
        clauses = [
            clause.strip()
            for clause in _EXCLUSION_CLAUSE_SPLIT_RE.split(trimmed_sentence)
            if clause and clause.strip()
        ]
        excluded_flags = [
            bool(_NEGATED_WHOLE_CLAUSE_RE.search(clause) or OUT_OF_CURRENT_SCOPE_RE.search(clause))
            for clause in clauses
        ]
        deferred_tails: list[str] = []
        for idx, clause in enumerate(clauses):
            if _ANAPHORIC_OUT_OF_SCOPE_CLAUSE_RE.search(clause):
                excluded_flags[idx] = True
                if idx > 0 and not excluded_flags[idx - 1]:
                    parts = _DEFERRED_SUBCLAUSE_SPLIT_RE.split(clauses[idx - 1])
                    if len(parts) > 1 and _DEFERRED_CONSIDERATION_SIGNAL_RE.search(parts[-1]):
                        deferred_tails.append(parts[-1])
                    else:
                        excluded_flags[idx - 1] = True
        excluded_parts.extend(deferred_tails)
        for clause, is_excluded in zip(clauses, excluded_flags):
            if is_excluded:
                excluded_parts.append(clause)
            else:
                for span in _NEGATED_EXCLUDED_SPAN_RE.finditer(clause):
                    excluded_parts.append(span.group(0))
    return " ".join(excluded_parts)


def _active_trigger_context(
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> str:
    """Collect active request and non-MISSING item text stripped of comparative and excluded clauses."""
    parts = [_strip_excluded_clauses(_strip_comparative_references(original_request))]
    for item in requirements:
        if item.status == RequirementStatus.MISSING:
            continue
        raw_text = _combined_req_text(item)
        if OUT_OF_CURRENT_SCOPE_RE.search(raw_text):
            continue
        cleaned = _strip_excluded_clauses(_strip_comparative_references(raw_text))
        if cleaned:
            parts.append(cleaned)
    return " ".join(part for part in parts if part)


def _is_portfolio_only(original_request: str, requirements: Sequence[RequirementItem]) -> bool:
    combined = _active_trigger_context(original_request, requirements)
    if not _PORTFOLIO_SIGNAL_RE.search(combined):
        return False
    return not bool(
        _COMMERCE_PAYMENT_TRIGGER_RE.search(combined)
        or _SAAS_SUBSCRIPTION_RE.search(combined)
    )


def _matches_any_requirement(
    requirements: Sequence[RequirementItem],
    category_by_id: Mapping[str, str],
    dimension_id: str,
    pattern: re.Pattern[str],
    *,
    exclude_confirmed_if_matches: re.Pattern[str] | None = None,
    require_pattern_even_with_category: bool = False,
) -> bool:
    for item in requirements:
        text = _combined_req_text(item)
        category_matched = category_by_id.get(item.id) == dimension_id
        pattern_matched = bool(pattern.search(text))

        if category_matched and not require_pattern_even_with_category:
            if (
                exclude_confirmed_if_matches is not None
                and item.status == RequirementStatus.CONFIRMED
                and exclude_confirmed_if_matches.search(text)
            ):
                continue
            return True

        if pattern_matched:
            if (
                exclude_confirmed_if_matches is not None
                and item.status == RequirementStatus.CONFIRMED
                and exclude_confirmed_if_matches.search(text)
            ):
                continue
            return True
    return False


# --- Applicability Predicates ---


def _is_local_cli_or_library(
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> bool:
    """Return True when the request describes a standalone CLI/library without server/multi-user triggers."""
    active_text = _active_trigger_context(original_request, requirements)
    if not _LOCAL_CLI_OR_LIBRARY_RE.search(active_text):
        return False
    if _UI_SIGNAL_RE.search(active_text):
        return False
    if _COMMERCE_PAYMENT_TRIGGER_RE.search(active_text):
        return False
    return True


def build_project_context_profile(
    original_request: str,
    requirements: Sequence[RequirementItem],
    category_by_id: Mapping[str, str] | None = None,
) -> ProjectContextProfile:
    """Infer deterministic software domain and risk signals from request + verified items."""
    del category_by_id  # Reserved for consistent caller signatures.
    active_text = _active_trigger_context(original_request, requirements)
    full_text = _combined_context(original_request, requirements)

    is_cli_or_lib = _is_local_cli_or_library(original_request, requirements)
    has_ui = _is_ui_applicable(original_request, requirements)
    single_owner_portfolio = _is_portfolio_only(original_request, requirements)

    domain: Literal[
        "ecommerce",
        "food_delivery",
        "saas",
        "healthcare",
        "portfolio",
        "internal_tool",
        "api_cli",
        "booking",
        "general",
    ] = "general"

    stripped_delivery_text = _strip_non_commerce_subject_mentions(
        _strip_non_physical_delivery(active_text)
    )
    has_consumer_storefront = bool(_CONSUMER_STOREFRONT_RE.search(active_text))
    has_retail_checkout_signal = bool(
        _DELIVERY_ZONES_RE.search(active_text)
        or _DELIVERY_CHARGES_RE.search(active_text)
        or re.search(
            r"\b(?:checkout|cash\s+on\s+delivery|shopping\s+cart|add\s+to\s+cart|sell\s+(?:products|goods|items|chocolates?|cakes?|merchandise))\b",
            active_text,
            re.IGNORECASE,
        )
    )
    is_manufacturing = bool(_MANUFACTURING_SIGNAL_RE.search(active_text))
    is_logistics = bool(_LOGISTICS_SIGNAL_RE.search(active_text))
    is_education = bool(_EDUCATION_SIGNAL_RE.search(active_text))
    is_finance = bool(_FINANCE_SIGNAL_RE.search(active_text))
    is_hospitality = bool(_HOSPITALITY_SIGNAL_RE.search(active_text))
    is_construction = bool(_CONSTRUCTION_SIGNAL_RE.search(active_text))
    is_government = bool(_GOVERNMENT_SIGNAL_RE.search(active_text))
    is_research = bool(_RESEARCH_CONSULTING_SIGNAL_RE.search(active_text))
    is_marketing = bool(_MARKETING_SIGNAL_RE.search(active_text))

    is_internal_ops = bool(
        (_INTERNAL_TOOL_DOMAIN_RE.search(active_text) or is_manufacturing)
        and not has_consumer_storefront
        and not has_retail_checkout_signal
    )

    if _FOOD_DELIVERY_MARKETPLACE_RE.search(active_text):
        domain = "food_delivery"
    elif _HEALTHCARE_SIGNAL_RE.search(active_text):
        domain = "healthcare"
    elif is_cli_or_lib or (_BACKEND_ONLY_RE.search(active_text) and not has_ui):
        domain = "api_cli"
    elif single_owner_portfolio:
        domain = "portfolio"
    elif _SAAS_SUBSCRIPTION_RE.search(active_text):
        domain = "saas"
    elif is_internal_ops:
        domain = "internal_tool"
    elif (
        _PHYSICAL_DELIVERY_TRIGGER_RE.search(stripped_delivery_text)
        or _COMMERCE_PAYMENT_TRIGGER_RE.search(active_text)
    ):
        if _BOOKING_DOMAIN_RE.search(active_text):
            domain = "booking"
        elif (
            has_consumer_storefront
            or has_retail_checkout_signal
            or (
                _COMMERCE_PAYMENT_TRIGGER_RE.search(active_text)
                and not (is_manufacturing or is_education or is_government or is_research or is_construction or is_finance)
            )
            or (
                _PHYSICAL_DELIVERY_TRIGGER_RE.search(stripped_delivery_text)
                and not (is_manufacturing or is_logistics or is_education or is_government or is_research)
            )
        ):
            domain = "ecommerce"
        elif _INTERNAL_TOOL_DOMAIN_RE.search(active_text):
            domain = "internal_tool"
    elif _INTERNAL_TOOL_DOMAIN_RE.search(active_text):
        domain = "internal_tool"
    elif _BOOKING_DOMAIN_RE.search(active_text):
        domain = "booking"

    if domain == "food_delivery":
        industry_sector = "food_delivery"
    elif domain == "healthcare":
        industry_sector = "healthcare"
    elif domain == "api_cli":
        industry_sector = "api_cli"
    elif domain == "portfolio":
        industry_sector = "portfolio"
    elif is_manufacturing and not has_consumer_storefront:
        industry_sector = "manufacturing"
    elif is_education and not has_consumer_storefront:
        industry_sector = "education"
    elif is_finance and not has_consumer_storefront:
        industry_sector = "finance"
    elif is_government and not has_consumer_storefront:
        industry_sector = "government"
    elif is_construction and not has_consumer_storefront:
        industry_sector = "construction"
    elif is_hospitality and not has_consumer_storefront:
        industry_sector = "hospitality"
    elif is_research and not has_consumer_storefront:
        industry_sector = "research"
    elif is_marketing and not has_consumer_storefront:
        industry_sector = "marketing"
    elif is_logistics and not has_consumer_storefront and domain != "ecommerce":
        industry_sector = "logistics"
    else:
        industry_sector = domain

    sector_pattern_map: dict[str, re.Pattern[str]] = {
        "manufacturing": _MANUFACTURING_SIGNAL_RE,
        "healthcare": _HEALTHCARE_SIGNAL_RE,
        "education": _EDUCATION_SIGNAL_RE,
        "finance": _FINANCE_SIGNAL_RE,
        "hospitality": _HOSPITALITY_SIGNAL_RE,
        "construction": _CONSTRUCTION_SIGNAL_RE,
        "government": _GOVERNMENT_SIGNAL_RE,
        "research": _RESEARCH_CONSULTING_SIGNAL_RE,
        "marketing": _MARKETING_SIGNAL_RE,
        "logistics": _LOGISTICS_SIGNAL_RE,
        "ecommerce": _CONSUMER_STOREFRONT_RE,
        "food_delivery": _FOOD_DELIVERY_MARKETPLACE_RE,
        "saas": _SAAS_SUBSCRIPTION_RE,
        "portfolio": _PORTFOLIO_SIGNAL_RE,
        "internal_tool": _INTERNAL_TOOL_DOMAIN_RE,
        "api_cli": _LOCAL_CLI_OR_LIBRARY_RE,
        "booking": _BOOKING_DOMAIN_RE,
    }
    sector_pat = sector_pattern_map.get(industry_sector)
    signal_hits = len(sector_pat.findall(active_text)) if sector_pat is not None else 0
    if industry_sector == "general":
        domain_confidence: Literal["HIGH", "MEDIUM", "LOW"] = "LOW"
    elif signal_hits >= 2 or (
        industry_sector in {"ecommerce", "healthcare", "manufacturing", "saas", "food_delivery", "api_cli", "portfolio"}
        and signal_hits >= 1
    ):
        domain_confidence = "HIGH"
    else:
        domain_confidence = "MEDIUM"

    operating_environment_specified = bool(_DEVICE_ENVIRONMENT_CONFIRMED_RE.search(full_text))

    regulated_compliance = bool(_REGULATED_COMPLIANCE_RE.search(full_text) or domain == "healthcare")
    accessibility_critical = bool(_ACCESSIBILITY_CRITICAL_RE.search(full_text))
    financial_transactional = bool(
        domain in {"ecommerce", "food_delivery", "saas", "booking"}
        or (
            _COMMERCE_PAYMENT_TRIGGER_RE.search(active_text)
            and not is_internal_ops
        )
    )
    high_security_exposure = bool(
        regulated_compliance
        or _HIGH_SECURITY_EXPOSURE_RE.search(full_text)
        or domain in {"healthcare", "saas"}
        or industry_sector == "finance"
    )

    return ProjectContextProfile(
        domain=domain,
        has_ui=has_ui,
        is_local_cli_or_library=is_cli_or_lib,
        is_single_owner_portfolio=single_owner_portfolio,
        regulated_compliance=regulated_compliance,
        accessibility_critical=accessibility_critical,
        financial_transactional=financial_transactional,
        high_security_exposure=high_security_exposure,
        industry_sector=industry_sector,
        domain_confidence=domain_confidence,
        is_internal_operations=is_internal_ops,
        operating_environment_specified=operating_environment_specified,
    )


def _is_hosting_applicable(
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> bool:
    if _is_local_cli_or_library(original_request, requirements):
        active_text = _active_trigger_context(original_request, requirements)
        return bool(_CLI_INFRA_OR_SERVER_TRIGGER_RE.search(active_text))
    return True


def _is_users_roles_applicable(
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> bool:
    if _is_local_cli_or_library(original_request, requirements):
        active_text = _active_trigger_context(original_request, requirements)
        return bool(_CLI_MULTI_USER_TRIGGER_RE.search(active_text))
    return True


def _always_applicable(_: str, __: Sequence[RequirementItem]) -> bool:
    return True


def _is_ui_applicable(original_request: str, requirements: Sequence[RequirementItem]) -> bool:
    active_text = _active_trigger_context(original_request, requirements)
    combined = active_text or original_request
    if _BACKEND_ONLY_RE.search(combined) and not _UI_SIGNAL_RE.search(combined):
        return False
    return True


def _is_security_applicable(
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> bool:
    if _is_portfolio_only(original_request, requirements):
        combined = _combined_context(original_request, requirements)
        return bool(_SENSITIVE_DATA_OR_ACCOUNT_RE.search(combined))
    return True


def _is_payments_applicable(
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> bool:
    combined = _active_trigger_context(original_request, requirements)
    return bool(_COMMERCE_PAYMENT_TRIGGER_RE.search(combined))


_DELIVERY_LOGISTICS_EXPLICIT_RE = re.compile(
    r"\b(?:e-?commerce|online\s+(?:store|shop)|shipping|ship\s+(?:nationwide|locally|orders|products)|delivery|deliveries|fulfil?lment|courier|tracking\s+number|food\s+delivery|food\s+order|meal\s+ordering|order\s+meals?)\b",
    re.IGNORECASE,
)


def _is_delivery_applicable(
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> bool:
    active_text = _active_trigger_context(original_request, requirements)
    combined = _strip_non_commerce_subject_mentions(
        _strip_non_physical_delivery(active_text)
    )
    if _is_portfolio_only(original_request, requirements) and not _DELIVERY_LOGISTICS_EXPLICIT_RE.search(
        combined
    ):
        return False
    is_non_commerce_vertical = bool(
        _MANUFACTURING_SIGNAL_RE.search(active_text)
        or _EDUCATION_SIGNAL_RE.search(active_text)
        or _HEALTHCARE_SIGNAL_RE.search(active_text)
        or _GOVERNMENT_SIGNAL_RE.search(active_text)
        or _RESEARCH_CONSULTING_SIGNAL_RE.search(active_text)
        or _FINANCE_SIGNAL_RE.search(active_text)
    )
    has_explicit_commerce_fulfillment = bool(
        _CONSUMER_STOREFRONT_RE.search(active_text)
        or _FOOD_DELIVERY_MARKETPLACE_RE.search(active_text)
        or _DELIVERY_ZONES_RE.search(combined)
        or _DELIVERY_CHARGES_RE.search(combined)
        or re.search(
            r"\b(?:sell\s+(?:products|goods|items|chocolates?|cakes?|merchandise)|courier\s+partners?)\b",
            active_text,
            re.IGNORECASE,
        )
    )
    if is_non_commerce_vertical and not has_explicit_commerce_fulfillment:
        return False
    return bool(_PHYSICAL_DELIVERY_TRIGGER_RE.search(combined))


def _is_integrations_applicable(
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> bool:
    combined = _active_trigger_context(original_request, requirements)
    return bool(_INTEGRATIONS_TRIGGER_RE.search(combined))


# --- Coverage Predicates ---


def _budget_covered(
    original_request: str,
    requirements: Sequence[RequirementItem],
    category_by_id: Mapping[str, str],
) -> bool:
    for item in requirements:
        text = _combined_req_text(item)
        if category_by_id.get(item.id) == "budget" or _BUDGET_REQ_RE.search(text):
            active_item_text = _strip_excluded_clauses(text) or text
            if (
                item.status == RequirementStatus.CONFIRMED
                and (_VAGUE_BUDGET_RE.search(active_item_text) or _INDECISION_OR_DEFERRAL_RE.search(active_item_text))
                and not _has_concrete_project_budget(active_item_text)
            ):
                continue
            return True
    active_request = _strip_excluded_clauses(_strip_comparative_references(original_request))
    return _has_concrete_project_budget(active_request)


def _timeline_covered(
    original_request: str,
    requirements: Sequence[RequirementItem],
    category_by_id: Mapping[str, str],
) -> bool:
    for item in requirements:
        text = _combined_req_text(item)
        if category_by_id.get(item.id) == "timeline_constraints" or _TIMELINE_REQ_RE.search(text):
            active_item_text = _strip_excluded_clauses(text) or text
            if (
                item.status == RequirementStatus.CONFIRMED
                and _INDECISION_OR_DEFERRAL_RE.search(active_item_text)
                and not _CONCRETE_TIMELINE_RE.search(active_item_text)
            ):
                continue
            return True
    active_request = _strip_excluded_clauses(_strip_comparative_references(original_request))
    return bool(_CONCRETE_TIMELINE_RE.search(active_request))


def _confirmed_context(
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> str:
    return " ".join(
        [
            original_request,
            *(_combined_req_text(r) for r in requirements if r.status == RequirementStatus.CONFIRMED),
        ]
    )


def _is_confirmed_portfolio_single_owner(
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> bool:
    """Return True when a personal portfolio states single-owner content management or admin access."""
    if not _is_portfolio_only(original_request, requirements):
        return False
    confirmed_context = _confirmed_context(original_request, requirements)
    if _PORTFOLIO_CONTENT_OWNERSHIP_RE.search(confirmed_context):
        return True
    return bool(
        _ADMIN_ROLE_RE.search(confirmed_context) and _SINGLE_OWNER_ADMIN_RE.search(confirmed_context)
    )


def _users_roles_covered(
    original_request: str,
    requirements: Sequence[RequirementItem],
    category_by_id: Mapping[str, str],
) -> bool:
    for item in requirements:
        if item.status == RequirementStatus.CONFIRMED:
            continue
        text = _combined_req_text(item)
        if category_by_id.get(item.id) == "users_roles" or _USERS_ROLES_UNRESOLVED_RE.search(text):
            return True

    if _is_portfolio_only(original_request, requirements):
        return _is_confirmed_portfolio_single_owner(original_request, requirements)

    if _ROLE_PERMISSION_INDECISION_RE.search(original_request):
        return False

    confirmed_context = _confirmed_context(original_request, requirements)

    if _ROLE_MODEL_EXPLICIT_RE.search(confirmed_context):
        return True

    if _SINGLE_ROLE_INTERNAL_RE.search(confirmed_context) and not _COMMERCE_PAYMENT_TRIGGER_RE.search(
        _strip_excluded_clauses(_strip_comparative_references(confirmed_context))
    ):
        return True

    # Separate consumer/guest access from admin/staff panels and other named operational roles.
    has_admin_role = bool(_ADMIN_ROLE_RE.search(confirmed_context))
    has_customer_access = bool(
        _CUSTOMER_ACCOUNT_RE.search(confirmed_context)
        or _GUEST_CHECKOUT_RE.search(confirmed_context)
    )
    distinct_role_groups = int(has_admin_role) + int(has_customer_access)
    for pattern in _OPERATIONAL_ROLE_GROUPS[3:]:
        if pattern.search(confirmed_context):
            distinct_role_groups += 1

    if _MARKETPLACE_PARTNER_OR_PROVIDER_RE.search(confirmed_context) and _MARKETPLACE_CONSUMER_WORKFLOW_RE.search(
        confirmed_context
    ):
        distinct_role_groups += 1

    return distinct_role_groups >= 2


def _functional_scope_covered(
    _: str,
    requirements: Sequence[RequirementItem],
    category_by_id: Mapping[str, str],
) -> bool:
    if any(category_by_id.get(item.id) == "functional_scope" for item in requirements):
        return True
    return any(item.status != RequirementStatus.MISSING for item in requirements)


_PERFORMANCE_ITEM_RE = re.compile(
    r"\b(?:performance|latency|response\s+time|load(?:ing)?\s+time|page\s+speed|throughput|concurrency|concurrent\s+users?|scalab\w*|fast|super\s+fast|speed|uptime|availability)\b",
    re.IGNORECASE,
)

_DESIGN_UX_VISUAL_OR_DEVICE_SIGNAL_RE = re.compile(
    r"\b(?:design|branding|brand|logo|ui|ux|theme|visual|colou?r|style|styling|layout|figma|wireframe|responsive|mobile[- ]friendly|aesthetic|accessibility|wcag|screen\s+reader|tablet|desktop|terminal|kiosk|workstation)\b",
    re.IGNORECASE,
)


def _is_operational_device_first_context(
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> bool:
    """Return True when UI clarity should focus on target devices/environments rather than consumer branding."""
    active_text = _active_trigger_context(original_request, requirements)
    if (
        _CONSUMER_STOREFRONT_RE.search(active_text)
        or _PORTFOLIO_SIGNAL_RE.search(active_text)
        or _FOOD_DELIVERY_MARKETPLACE_RE.search(active_text)
        or _CONSUMER_BRAND_OR_VISUAL_REQUEST_RE.search(active_text)
    ):
        return False
    return bool(
        _INTERNAL_TOOL_DOMAIN_RE.search(active_text)
        or _MANUFACTURING_SIGNAL_RE.search(active_text)
        or _HEALTHCARE_SIGNAL_RE.search(active_text)
        or _EDUCATION_SIGNAL_RE.search(active_text)
        or _LOGISTICS_SIGNAL_RE.search(active_text)
        or _CONSTRUCTION_SIGNAL_RE.search(active_text)
        or _GOVERNMENT_SIGNAL_RE.search(active_text)
        or _RESEARCH_CONSULTING_SIGNAL_RE.search(active_text)
    )


def _design_ux_covered(
    original_request: str,
    requirements: Sequence[RequirementItem],
    category_by_id: Mapping[str, str],
) -> bool:
    if _is_operational_device_first_context(original_request, requirements):
        for item in requirements:
            if item.status == RequirementStatus.CONFIRMED:
                continue
            item_text = _combined_req_text(item)
            if (
                _OPERATING_ENV_OR_DEVICE_GAP_RE.search(item_text)
                or _ACCESSIBILITY_CRITICAL_RE.search(item_text)
                or item.id == "req-gap-design_ux"
            ):
                return True
        confirmed_ctx = _confirmed_context(original_request, requirements)
        if _DEVICE_ENVIRONMENT_CONFIRMED_RE.search(confirmed_ctx) or _DESIGN_UX_CONCRETE_RE.search(
            confirmed_ctx
        ):
            return True
        return False

    ux_relevant_requirements = [
        item
        for item in requirements
        if not (
            _PERFORMANCE_ITEM_RE.search(_combined_req_text(item))
            and not _DESIGN_UX_VISUAL_OR_DEVICE_SIGNAL_RE.search(_combined_req_text(item))
        )
    ]
    if _matches_any_requirement(
        ux_relevant_requirements,
        category_by_id,
        "design_ux",
        _DESIGN_UX_REQ_RE,
        exclude_confirmed_if_matches=_INDECISION_OR_DEFERRAL_RE,
    ):
        return True
    return bool(_DESIGN_UX_CONCRETE_RE.search(original_request))


def _is_domain_only_text(text: str) -> bool:
    """Return True when `text` references domain ownership without hosting selection or hosting indecision."""
    cleaned = _strip_comparative_references(text)
    return bool(
        _DOMAIN_HINT_RE.search(text)
        and not (
            _HOSTING_REQ_RE.search(cleaned)
            or _CONCRETE_HOSTING_RE.search(cleaned)
            or _HOSTING_INDECISION_RE.search(cleaned)
            or "hosting provider" in text.casefold()
        )
    )


def _hosting_covered(
    original_request: str,
    requirements: Sequence[RequirementItem],
    category_by_id: Mapping[str, str],
) -> bool:
    for item in requirements:
        if item.status != RequirementStatus.CONFIRMED:
            continue
        if any(
            ev.source_id
            in {
                EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE,
                EvidenceSourceId.PREVIOUS_ACCEPTED_STAGE,
            }
            for ev in item.evidence_items
        ):
            cleaned_clar = _strip_comparative_references(_combined_req_text(item))
            if (
                (_CONCRETE_HOSTING_RE.search(cleaned_clar) or _HOSTING_REQ_RE.search(cleaned_clar))
                and not _HOSTING_INDECISION_RE.search(cleaned_clar)
                and not _INDECISION_OR_DEFERRAL_RE.search(cleaned_clar)
                and not _is_domain_only_text(cleaned_clar)
            ):
                return True

    cleaned_request = _strip_comparative_references(original_request)
    if _HOSTING_INDECISION_RE.search(cleaned_request):
        for item in requirements:
            if item.status == RequirementStatus.CONFIRMED:
                continue
            item_text = _combined_req_text(item)
            cleaned_item = _strip_comparative_references(item_text)
            if _HOSTING_REQ_RE.search(cleaned_item) or (
                category_by_id.get(item.id) == "infrastructure_hosting" and not _is_domain_only_text(item_text)
            ):
                return True
        return False

    for item in requirements:
        text = _combined_req_text(item)
        cleaned_text = _strip_comparative_references(text)
        # Registered domain alone does not resolve hosting environment.
        if item.status == RequirementStatus.CONFIRMED:
            if _HOSTING_INDECISION_RE.search(cleaned_text) or _INDECISION_OR_DEFERRAL_RE.search(
                cleaned_text
            ):
                continue
            if _HOSTING_REQ_RE.search(cleaned_text):
                return True
            continue

        if _HOSTING_REQ_RE.search(cleaned_text) or (
            category_by_id.get(item.id) == "infrastructure_hosting" and not _is_domain_only_text(text)
        ):
            return True

    return bool(_CONCRETE_HOSTING_RE.search(cleaned_request))


def _security_covered(
    original_request: str,
    requirements: Sequence[RequirementItem],
    category_by_id: Mapping[str, str],
) -> bool:
    if _matches_any_requirement(
        requirements,
        category_by_id,
        "security_privacy",
        _SECURITY_REQ_RE,
        exclude_confirmed_if_matches=_INDECISION_OR_DEFERRAL_RE,
    ):
        return True
    active_request = _strip_excluded_clauses(_strip_comparative_references(original_request))
    return bool(
        _CONCRETE_SECURITY_RE.search(active_request)
        and not _INDECISION_OR_DEFERRAL_RE.search(active_request)
    )


def _maintenance_covered(
    original_request: str,
    requirements: Sequence[RequirementItem],
    category_by_id: Mapping[str, str],
) -> bool:
    for item in requirements:
        text = _combined_req_text(item)
        is_customer_support_only = bool(
            _CUSTOMER_SUPPORT_FEATURE_RE.search(text) and not _CONCRETE_MAINTENANCE_RE.search(text)
        )
        if is_customer_support_only:
            continue

        if item.status != RequirementStatus.CONFIRMED:
            if category_by_id.get(item.id) == "maintenance_support" or _MAINTENANCE_UNRESOLVED_RE.search(
                text
            ):
                return True
            continue

        # Confirmed feature-support wording (e.g. "support monthly billing") must not suppress maintenance discovery.
        if _CONCRETE_MAINTENANCE_RE.search(text):
            return True

    return bool(_CONCRETE_MAINTENANCE_RE.search(original_request))


def _acceptance_covered(
    original_request: str,
    requirements: Sequence[RequirementItem],
    category_by_id: Mapping[str, str],
) -> bool:
    if _matches_any_requirement(
        requirements, category_by_id, "acceptance_criteria", _ACCEPTANCE_REQ_RE
    ):
        return True
    return bool(_CONCRETE_ACCEPTANCE_RE.search(original_request))


def _integrations_covered(
    original_request: str,
    requirements: Sequence[RequirementItem],
    category_by_id: Mapping[str, str],
) -> bool:
    active_request = _strip_excluded_clauses(_strip_comparative_references(original_request))
    has_tentative_signal = bool(_TENTATIVE_INTEGRATION_RE.search(active_request))
    for item in requirements:
        text = _combined_req_text(item)
        # Explicitly out-of-current-scope future items never cover Phase 1 integration discovery.
        if OUT_OF_CURRENT_SCOPE_RE.search(text):
            continue
        has_non_payment_integration = bool(_NON_PAYMENT_INTEGRATION_RE.search(text))
        # Payment gateway or billing integrations do not satisfy non-payment third-party integration discovery.
        is_payment_centric = category_by_id.get(item.id) == "payments" or (
            bool(_PAYMENT_INTEGRATION_CONTEXT_RE.search(text))
            and not has_non_payment_integration
        )
        if is_payment_centric:
            continue

        if item.status != RequirementStatus.CONFIRMED and (
            category_by_id.get(item.id) == "integrations" or has_non_payment_integration
        ):
            return True

        if (
            item.status == RequirementStatus.CONFIRMED
            and has_non_payment_integration
            and not (has_tentative_signal or _TENTATIVE_INTEGRATION_RE.search(text))
        ):
            return True

    if not has_tentative_signal and _NON_PAYMENT_INTEGRATION_RE.search(active_request):
        return True

    return bool(_STANDALONE_INTEGRATION_RE.search(active_request))


_PAYMENT_DEFERRAL_CLAUSE_SPLIT_RE = re.compile(
    r"(?:[.!?\n;]+"
    r"|(?:\s*,\s*|\s+)(?:but|however|though|although|while)\s+"
    r"|,\s*yet\s+"
    r"|,\s*(?=(?:(?:maybe|might|could)|(?:we|they|i)\s+(?:may|might|could))\s+(?:add|integrate|include|defer|enable|support|connect)\b)"
    r"|\s+\band\s+(?=(?:maybe|might|could|later|(?:we|they|i)\s+(?:may|might|could)|add|integrate|defer|phase\s*2)\b)"
    r"|\s*,\s*(?=(?:do|does|did|will|would|can|could|should)\s+not\b|(?:don'?t|doesn'?t|didn'?t|won'?t|never|no|without|exclud(?:e|ing)|avoid(?:ing)?|skip(?:ping)?)\b|not\s+(?:using|use|accepting|including|supporting|via|for\s+now|upi|stripe|razorpay|paypal|payu|cashfree|phonepe|paytm|square|adyen|braintree|apple\s+pay|google\s+pay|cod|cards?|wallets?|net\s*banking)\b)"
    r"|\s+\band\s+(?=(?:do|does|did|will|would|can|could|should)\s+not\b|(?:don'?t|doesn'?t|didn'?t|won'?t|never|no|without|exclud(?:e|ing)|avoid(?:ing)?|skip(?:ping)?)\b|not\s+(?:using|use|accepting|including|supporting|via|for\s+now|upi|stripe|razorpay|paypal|payu|cashfree|phonepe|paytm|square|adyen|braintree|apple\s+pay|google\s+pay|cod|cards?|wallets?|net\s*banking)\b))",
    re.IGNORECASE,
)


def _split_payment_clauses(text: str) -> list[str]:
    return [part.strip() for part in _PAYMENT_DEFERRAL_CLAUSE_SPLIT_RE.split(text) if part and part.strip()]


def _has_non_deferred_concrete_payment(text: str) -> bool:
    for clause in _split_payment_clauses(text):
        if _CONCRETE_PAYMENT_METHOD_RE.search(clause) and not (
            _INDECISION_OR_DEFERRAL_RE.search(clause)
            or _TENTATIVE_INTEGRATION_RE.search(clause)
            or _PAYMENT_CLAUSE_NEGATION_RE.search(clause)
            or OUT_OF_CURRENT_SCOPE_RE.search(clause)
        ):
            return True
    return False


def _payments_covered(
    original_request: str,
    requirements: Sequence[RequirementItem],
    category_by_id: Mapping[str, str],
) -> bool:
    has_deferral = bool(_TENTATIVE_INTEGRATION_RE.search(original_request))
    for item in requirements:
        text = _combined_req_text(item)
        if item.status != RequirementStatus.CONFIRMED:
            if category_by_id.get(item.id) == "payments" or _PAYMENTS_REQ_RE.search(text):
                return True
            continue

        if _has_non_deferred_concrete_payment(text):
            return True

    if has_deferral or _INDECISION_OR_DEFERRAL_RE.search(original_request):
        # Verify concrete payment wording outside deferred clauses before treating payments as resolved.
        for item in requirements:
            if item.status == RequirementStatus.CONFIRMED and _has_non_deferred_concrete_payment(
                _combined_req_text(item)
            ):
                return True
        return _has_non_deferred_concrete_payment(original_request)

    return _has_non_deferred_concrete_payment(original_request)


def _delivery_covered(
    original_request: str,
    requirements: Sequence[RequirementItem],
    category_by_id: Mapping[str, str],
) -> bool:
    for item in requirements:
        if item.status == RequirementStatus.CONFIRMED:
            continue
        text = _combined_req_text(item)
        if _DELIVERY_LOGISTICS_GAP_RE.search(text):
            return True
        if category_by_id.get(item.id) == "delivery_fulfillment" and not (
            _DELIVERY_TRACKING_ONLY_RE.search(text) and not _DELIVERY_LOGISTICS_GAP_RE.search(text)
        ):
            return True

    confirmed_context = _confirmed_context(original_request, requirements)
    if _DELIVERY_PICKUP_ONLY_RE.search(confirmed_context):
        return True

    # Courier partner selection stays covered when 2+ client policies exist unless explicitly undecided.
    if _COURIER_OR_DELIVERY_INDECISION_RE.search(original_request):
        return False

    # Delivery tracking alone does not resolve zones, fees, or fulfillment partner responsibilities.
    covered_facets = (
        bool(_DELIVERY_ZONES_RE.search(confirmed_context))
        + bool(_DELIVERY_CHARGES_RE.search(confirmed_context))
        + bool(_DELIVERY_FULFILLMENT_METHOD_RE.search(confirmed_context))
    )
    return covered_facets >= 2


# --- Context-Aware Question Builders ---


_SPECIAL_HANDLING_TRIGGER_RE = re.compile(
    r"\b(perishable|frozen|chilled|refrigerated|cold[- ]chain|chocolate|bakery|cake|food|meal|medical|biological|fragile|hazmat|temperature)\b",
    re.IGNORECASE,
)


def _build_budget_question(
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> tuple[str, str]:
    confirmed_context = _confirmed_context(original_request, requirements)
    if _has_concrete_project_budget(_strip_excluded_clauses(confirmed_context)):
        return (
            "What billing structure and milestone payment schedule would you prefer for this budget?",
            "Milestone payment timing and pricing terms align invoicing expectations with project phases.",
        )
    return (
        "What is your target total budget or budget range for building and launching this project?",
        "Total budget defines feasible scope, build approach, and phase boundaries.",
    )


def _build_timeline_question(
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> tuple[str, str]:
    confirmed_context = _strip_excluded_clauses(_confirmed_context(original_request, requirements))
    if _CONCRETE_TIMELINE_RE.search(confirmed_context):
        return (
            "Are there key review milestones or intermediate release checkpoints needed before final launch?",
            "Milestone checkpoints keep reviews and intermediate handoffs aligned with the target launch date.",
        )
    return (
        "What target launch date, milestone schedule, or deadline constraints are you working toward?",
        "Clear timeline expectations determine phasing and resource planning.",
    )


def _build_users_roles_question(
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> tuple[str, str]:
    if _is_portfolio_only(original_request, requirements):
        return (
            "Will you need a login or CMS dashboard to update portfolio content yourself, or can updates be managed in code?",
            "Clarifying self-service content editing determines whether an admin/CMS workflow is needed.",
        )

    confirmed_context = _confirmed_context(original_request, requirements)
    active_text = _active_trigger_context(original_request, requirements)
    has_admin = bool(_ADMIN_ROLE_RE.search(confirmed_context))
    has_customer_access = bool(
        _CUSTOMER_ACCOUNT_RE.search(confirmed_context)
        or _GUEST_CHECKOUT_RE.search(confirmed_context)
    )

    if _HEALTHCARE_SIGNAL_RE.search(active_text):
        return (
            "Besides clinic staff or administrators, what accounts and permission levels do patients, clinicians, and receptionists need?",
            "Healthcare role boundaries protect patient privacy and clinical access controls.",
        )
    if re.search(r"\b(?:students?|learners?|courses?|curriculum|faculty|school|university|lms)\b", active_text, re.IGNORECASE):
        return (
            "What accounts and permission levels should apply to students, instructors, and academic administrators?",
            "Separating student, instructor, and administrative permissions prevents unauthorized access to grades or records.",
        )

    if _MANUFACTURING_SIGNAL_RE.search(active_text):
        return (
            "Which internal roles and permission boundaries are needed (for example, plant operators, line supervisors, quality inspectors, and administrators)?",
            "Defining shop-floor vs. supervisor and admin permissions prevents unauthorized changes to production schedules or workflows.",
        )

    is_commerce = bool(
        _FOOD_DELIVERY_MARKETPLACE_RE.search(active_text)
        or _CONSUMER_STOREFRONT_RE.search(active_text)
        or (
            _COMMERCE_PAYMENT_TRIGGER_RE.search(_strip_excluded_clauses(active_text))
            and not _INTERNAL_TOOL_DOMAIN_RE.search(active_text)
        )
    )

    if is_commerce:
        if has_admin and not has_customer_access:
            return (
                "Do customers need registered accounts and order history, or should guest checkout and separate customer or staff permission levels be supported?",
                "An admin dashboard alone does not define customer account, guest checkout, or end-user permission boundaries.",
            )
        if has_customer_access and not has_admin:
            return (
                "Besides customer checkout access, are staff or admin roles and separate permission levels needed?",
                "Defining staff and administrative permissions avoids assumptions about internal access controls.",
            )
        return (
            "Who should have accounts or admin access (for example, customer accounts vs. guest checkout, staff members, and business owners)?",
            "Knowing which user groups need access ensures each person sees only the right screens and actions.",
        )

    if has_admin:
        return (
            "Besides administrators, which end users, staff members, managers, or external partners need accounts and separate permission levels?",
            "Defining distinct end-user, operational staff, and approval permissions avoids assumptions about access controls.",
        )

    return (
        "Who should have accounts and separate permission levels in this system (for example, end users, operational staff, managers, or external partners)?",
        "Knowing each user group's access and approval permissions prevents late authentication and workflow rework.",
    )


def build_contextual_security_question(
    context_text: str,
    requirements: Sequence[RequirementItem] = (),
    *,
    rationale_override: str | None = None,
) -> tuple[str, str]:
    """Generate a domain- and environment-aware security question without speculative compliance assumptions."""
    combined = (
        _combined_context(context_text, requirements)
        if requirements
        else context_text
    )
    active_combined = _strip_excluded_clauses(_strip_comparative_references(combined)) or combined
    has_healthcare = bool(_HEALTHCARE_SIGNAL_RE.search(active_combined))
    has_education = bool(_EDUCATION_SIGNAL_RE.search(active_combined))
    has_finance = bool(_FINANCE_SIGNAL_RE.search(active_combined))
    has_ecommerce = bool(
        _CONSUMER_STOREFRONT_RE.search(active_combined)
        or _FOOD_DELIVERY_MARKETPLACE_RE.search(active_combined)
        or (
            _COMMERCE_PAYMENT_TRIGGER_RE.search(active_combined)
            and not (_MANUFACTURING_SIGNAL_RE.search(active_combined) or _INTERNAL_TOOL_DOMAIN_RE.search(active_combined))
        )
    )
    has_internal_ops = bool(
        (
            _MANUFACTURING_SIGNAL_RE.search(active_combined)
            or _INTERNAL_TOOL_DOMAIN_RE.search(active_combined)
            or _LOGISTICS_SIGNAL_RE.search(active_combined)
            or _CONSTRUCTION_SIGNAL_RE.search(active_combined)
        )
        and not has_ecommerce
    )
    has_shared_terminals = bool(
        re.search(
            r"\b(?:shared|shop[- ]floor|factory[- ]floor|kiosk|warehouse|terminals?)\b",
            active_combined,
            re.IGNORECASE,
        )
    )

    if has_healthcare:
        q = (
            "What patient record access boundaries, retention periods, or healthcare privacy rules "
            "(such as clinical consent or audit-log policies) must this system follow?"
            if re.search(r"\bhipaa\b", active_combined, re.IGNORECASE)
            else "Are there patient privacy laws or healthcare compliance rules (such as HIPAA, consent records, or retention limits) this system must follow?"
        )
        default_rat = "Healthcare applications manage sensitive patient records where access controls and privacy rules shape data retention and auditing."
    elif has_education:
        q = (
            "What student record visibility boundaries or institutional data-retention rules apply?"
            if re.search(r"\bferpa\b", active_combined, re.IGNORECASE)
            else "Are there student information privacy rules or institutional access policies (such as FERPA or consent requirements) this system must follow?"
        )
        default_rat = "Education platforms manage student profiles and academic records with specific institutional access and retention rules."
    elif has_finance:
        q = (
            "Which internal financial approval limits, customer verification rules, or audit-log retention periods apply?"
            if re.search(r"\b(?:kyc|aml|sox|pci)\b", active_combined, re.IGNORECASE)
            else "Which financial regulatory obligations, customer identity checks (such as KYC/AML), or audit-trail policies must this application follow?"
        )
        default_rat = "Financial applications carry regulatory, approval-boundary, and audit-trail responsibilities."
    elif has_ecommerce:
        q = (
            "What customer account privacy rules, data retention expectations, or payment-handling responsibilities must this storefront follow?"
        )
        default_rat = "Customer-facing commerce collects customer account and order information with payment and privacy responsibilities."
    elif has_internal_ops:
        if has_shared_terminals:
            q = "Are there specific company security policies, shared-terminal sign-in rules, or employee access restrictions this application must follow?"
        else:
            q = "Are there any specific company security policies, internal data-handling rules, or employee access restrictions that this application must follow?"
        default_rat = "Clarifying company security rules and internal employee access restrictions protects operational data without unnecessary external compliance assumptions."
    elif _SENSITIVE_DATA_OR_ACCOUNT_RE.search(active_combined):
        q = "Are there organization security policies, user access restrictions, or applicable data-privacy rules this application must follow?"
        default_rat = "Clarifying organization security policies and applicable privacy expectations aligns access boundaries and data handling."
    else:
        q = "Are there any specific company security policies or access restrictions that this application must follow?"
        default_rat = "Clarifying client-owned security rules and access boundaries early avoids rework during implementation."

    cleaned_override = rationale_override.strip() if rationale_override and rationale_override.strip() else None
    return (q, cleaned_override or default_rat)


def build_contextual_operating_env_question(
    context_text: str,
    *,
    rationale_override: str | None = None,
) -> tuple[str, str]:
    """Generate a domain-aware operating environment and device usage clarification question."""
    if _MANUFACTURING_SIGNAL_RE.search(context_text):
        q = "Where will employees primarily access the system: office desktop computers, shared factory-floor terminals, tablets, or mobile phones?"
        default_rat = "Knowing whether staff use shared factory-floor terminals, tablets, or office computers shapes screen layout and login usability."
    elif _HEALTHCARE_SIGNAL_RE.search(context_text):
        q = "Which devices and clinical environments will staff and patients primarily use (for example, consultation rooms, reception desks, tablets, or mobile devices)?"
        default_rat = "Clarifying consultation room, reception desk, and mobile usage ensures layouts fit clinical workflows."
    elif _EDUCATION_SIGNAL_RE.search(context_text):
        q = "Which devices and environments will be used most (for example, classroom computers, student devices, tablets, or administrative offices)?"
        default_rat = "Knowing classroom, student, and administrative device environments ensures screens work smoothly across school settings."
    elif _LOGISTICS_SIGNAL_RE.search(context_text):
        q = "Where will staff and drivers primarily access the system (for example, warehouse terminals, handheld devices, office computers, or mobile phones)?"
        default_rat = "Clarifying warehouse terminal, handheld, and mobile access guides interface ergonomics and offline resilience."
    elif _CONSTRUCTION_SIGNAL_RE.search(context_text):
        q = "Where will teams primarily access the system (for example, site office computers, field devices, tablets, or mobile phones)?"
        default_rat = "Clarifying site-office vs. field device environments shapes layout readability and mobile usability."
    elif _CONSUMER_STOREFRONT_RE.search(context_text) or _FOOD_DELIVERY_MARKETPLACE_RE.search(context_text):
        q = "Which devices should be prioritized for customer shopping and internal store administration (for example, mobile shoppers vs. staff desktop tools)?"
        default_rat = "Aligning customer device priorities with back-office administration avoids layout mismatches."
    else:
        q = "Where will staff or users primarily access the system (for example, office desktop computers, shared terminals, tablets, or mobile phones)?"
        default_rat = "Clarifying target operating environments and primary devices ensures screens fit day-to-day workflows."

    cleaned_override = rationale_override.strip() if rationale_override and rationale_override.strip() else None
    return (q, cleaned_override or default_rat)


def _build_security_question(
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> tuple[str, str]:
    return build_contextual_security_question(original_request, requirements)


def _build_design_ux_question(
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> tuple[str, str]:
    if _is_operational_device_first_context(original_request, requirements):
        active_text = _active_trigger_context(original_request, requirements) or original_request
        return build_contextual_operating_env_question(active_text)
    return (
        "Do you already have a logo, brand colors, or 1–2 websites whose look and feel you like?",
        "Knowing your existing brand assets determines whether visual branding is part of the project.",
    )


def _build_maintenance_question(
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> tuple[str, str]:
    active_text = _active_trigger_context(original_request, requirements)
    is_content_site = bool(
        re.search(r"\b(?:store|shop(?!-floor)|portfolio|catalog|restaurant|menu|hotel|blog|online\s+shop)\b", active_text, re.IGNORECASE)
        and not re.search(
            r"\b(?:erp|manufacturing|factory|shop[- ]floor|bank|fintech|government|clinical|hospital|university|school|lms|consulting|logistics|fleet)\b",
            active_text,
            re.IGNORECASE,
        )
    )
    if is_content_site:
        return (
            "After launch, who will update text, products, or photos on the site, and do you expect ongoing support from our team?",
            "Clarifying who updates content and handles support avoids surprises after launch.",
        )
    return (
        "After launch, who will handle ongoing content, configuration, or operational updates, and what post-launch support or SLA is expected?",
        "Clarifying post-launch operational ownership and support arrangements prevents maintenance gaps after handoff.",
    )


def _build_integrations_question(
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> tuple[str, str]:
    confirmed_ctx = _strip_excluded_clauses(_confirmed_context(original_request, requirements))
    has_notifications = bool(
        re.search(
            r"\b(?:email\s+(?:alert|notification|confirmation)s?|confirmation\s+emails?|sms|whatsapp|push\s+notifications?)\b",
            confirmed_ctx,
            re.IGNORECASE,
        )
    )
    has_external_system = bool(
        re.search(
            r"\b(?:crm|erp|ehr|emr|lms|accounting|inventory|analytics|calendar|quickbooks|salesforce|hubspot|zoho|sap|webhook)\b",
            confirmed_ctx,
            re.IGNORECASE,
        )
    )
    if has_notifications and not has_external_system:
        return (
            "Which outside tools or business systems (for example, CRM, accounting, analytics, or partner APIs) should connect at launch, if any?",
            "Identifying required external systems clarifies API access and Phase 1 integration boundaries.",
        )
    if has_external_system and not has_notifications:
        return (
            "Which automated user or team notifications (for example, confirmation emails or status alerts) should be included at launch?",
            "Notification expectations clarify messaging channels and Phase 1 scope boundaries.",
        )
    is_commerce = bool(
        re.search(
            r"\b(?:e-?commerce|online\s+(?:store|shop)|shopify|woocommerce|checkout|food\s+delivery|restaurant|shopping\s+cart)\b",
            _strip_non_physical_delivery(confirmed_ctx),
            re.IGNORECASE,
        )
    )
    if is_commerce:
        return (
            "Which outside tools or customer notifications must be included at launch (for example, order emails, SMS alerts, or accounting tools)?",
            "External tools and notifications clarify account access and Phase 1 scope boundaries.",
        )
    return (
        "Which external systems or automated notifications should connect at launch (for example, email/SMS alerts, calendar sync, analytics, CRM, or internal systems)?",
        "External tools and notifications clarify account access and Phase 1 scope boundaries.",
    )


def _build_payments_question(
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> tuple[str, str]:
    combined = _strip_non_physical_delivery(_active_trigger_context(original_request, requirements))
    confirmed_ctx = _strip_excluded_clauses(_confirmed_context(original_request, requirements))
    has_methods = bool(_CANONICAL_PAYMENT_PROVIDER_RE.search(confirmed_ctx))
    has_refunds = bool(_MISSING_PAYMENT_REFUND_TOPIC_RE.search(confirmed_ctx))
    has_tax_invoice = bool(_MISSING_PAYMENT_TAX_TOPIC_RE.search(confirmed_ctx))
    has_billing_cadence = bool(_MISSING_PAYMENT_BILLING_TOPIC_RE.search(confirmed_ctx))

    if has_methods:
        missing_parts: list[str] = []
        if _SAAS_SUBSCRIPTION_RE.search(combined) and not has_billing_cadence:
            missing_parts.append("billing cycles (monthly vs. annual)")
        if not has_refunds:
            missing_parts.append("refund or cancellation policies")
        if not has_tax_invoice:
            missing_parts.append("tax rules or customer invoices")
        if missing_parts:
            joined = " and ".join(missing_parts) if len(missing_parts) <= 2 else ", ".join(missing_parts[:-1]) + f", and {missing_parts[-1]}"
            return (
                f"What {joined} should apply alongside the confirmed payment methods?",
                "Secondary payment rules govern checkout receipts, taxes, and post-payment disputes.",
            )

    if _SAAS_SUBSCRIPTION_RE.search(combined) and not _PHYSICAL_DELIVERY_TRIGGER_RE.search(combined):
        return (
            "Which payment methods and billing cadence (monthly vs. annual) should be supported, and do customers need GST or tax invoices?",
            "Subscription billing intervals, payment options, and invoicing rules shape how customers are billed.",
        )
    if _PHYSICAL_DELIVERY_TRIGGER_RE.search(combined):
        return (
            "Which payment methods should customers be able to use at checkout (for example, UPI, cards, wallets, or Cash on Delivery)?",
            "Customer payment choices determine which checkout options are presented and how orders are settled.",
        )
    return (
        "Which payment methods should customers be able to use (for example, UPI, cards, or bank transfer), and are receipts or refunds needed?",
        "Payment methods and refund expectations govern checkout behavior and financial workflows.",
    )


def _build_delivery_question(
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> tuple[str, str]:
    confirmed_context = _confirmed_context(original_request, requirements)
    has_zones = bool(_DELIVERY_ZONES_RE.search(confirmed_context))
    has_charges = bool(_DELIVERY_CHARGES_RE.search(confirmed_context))
    has_method = bool(_DELIVERY_FULFILLMENT_METHOD_RE.search(confirmed_context))
    has_tracking = bool(_DELIVERY_TRACKING_ONLY_RE.search(confirmed_context))

    parts: list[str] = []
    if _FOOD_DELIVERY_MARKETPLACE_RE.search(confirmed_context):
        if not has_zones:
            parts.append("delivery zones")
        if not has_charges:
            parts.append("delivery fees")
        if not has_method:
            parts.append("delivery partners or rider responsibilities, and pickup or dispatch rules")
        if not has_tracking:
            parts.append("order status tracking")
        joined = ", ".join(parts) if parts else "delivery zones, delivery fees, and dispatch rules"
        return (
            f"What {joined} should apply to meal orders?",
            "Delivery zones, fees, partner responsibilities, and fulfillment flows define checkout and dispatch behavior.",
        )

    if not has_zones:
        parts.append("shipping coverage (local vs. nationwide)")
    if not has_charges:
        parts.append("delivery fee rules")
    if not has_method:
        parts.append("courier/fulfillment partners and pickup options")
    if _SPECIAL_HANDLING_TRIGGER_RE.search(confirmed_context) and not _CONFIRMED_DELIVERY_HANDLING_RE.search(
        confirmed_context
    ):
        parts.append("special handling instructions")
    if not parts:
        parts.append("dispatch timelines and fulfillment tracking details")
    if len(parts) > 1:
        joined = f"{', '.join(parts[:-1])}, or {parts[-1]}"
    else:
        joined = parts[0]
    return (
        f"What {joined} apply?",
        "Fulfillment rules govern checkout calculations, courier integration, and address validation.",
    )


COMPLETENESS_DIMENSIONS: tuple[CompletenessDimension, ...] = (
    CompletenessDimension(
        id="budget",
        title="Total project budget and pricing model",
        description="Target total project budget, budget range, or commercial pricing model is not specified.",
        default_question="What is your target total budget or budget range for building and launching this project?",
        rationale="Total budget defines feasible scope, build approach, and phase boundaries.",
        is_applicable=_always_applicable,
        is_covered=_budget_covered,
        question_builder=_build_budget_question,
    ),
    CompletenessDimension(
        id="timeline_constraints",
        title="Timeline and launch constraints",
        description="Target launch date, launch milestones, or schedule constraints are not specified.",
        default_question="What target launch date, milestone schedule, or deadline constraints are you working toward?",
        rationale="Clear timeline expectations determine phasing and resource planning.",
        is_applicable=_always_applicable,
        is_covered=_timeline_covered,
        question_builder=_build_timeline_question,
    ),
    CompletenessDimension(
        id="users_roles",
        title="Users, accounts, and roles",
        description="User types, account expectations, and admin or staff permission boundaries are not clearly defined.",
        default_question="Who should be allowed to log in or access the admin area (for example, customer accounts vs. guest checkout, staff members, or only the business owner)?",
        rationale="Knowing who can use each area avoids assumptions about customer accounts and staff permissions.",
        is_applicable=_is_users_roles_applicable,
        is_covered=_users_roles_covered,
        question_builder=_build_users_roles_question,
    ),
    CompletenessDimension(
        id="functional_scope",
        title="Core functional scope and workflows",
        description="Core user workflows and functional deliverables are not yet clearly defined.",
        default_question="What key customer actions and features must be working in the first version of the product?",
        rationale="Clear customer workflows prevent assumptions about included features.",
        is_applicable=_always_applicable,
        is_covered=_functional_scope_covered,
    ),
    CompletenessDimension(
        id="design_ux",
        title="Design, branding, and user experience",
        description="Brand assets, visual style preferences, and target device expectations are not specified.",
        default_question="Do you already have a logo, brand colors, or 1–2 websites whose look and feel you like?",
        rationale="Knowing your existing brand assets determines whether visual branding is part of the project.",
        is_applicable=_is_ui_applicable,
        is_covered=_design_ux_covered,
        question_builder=_build_design_ux_question,
    ),
    CompletenessDimension(
        id="infrastructure_hosting",
        title="Infrastructure, hosting, and domain",
        description="Hosting environment and deployment ownership are not yet specified.",
        default_question="Do you already have a preferred hosting provider, or would you like our development team to recommend one?",
        rationale="Knowing your hosting preference clarifies whether setup or provider accounts are needed.",
        is_applicable=_is_hosting_applicable,
        is_covered=_hosting_covered,
    ),
    CompletenessDimension(
        id="security_privacy",
        title="Client-specific security, privacy, and compliance",
        description="Applicable company security rules, data-handling responsibilities, or access restrictions are not specified.",
        default_question="Are there any specific company security policies or access restrictions that this application must follow?",
        rationale="Client-specific security rules and data-handling policies shape access boundaries and storage decisions.",
        is_applicable=_is_security_applicable,
        is_covered=_security_covered,
        question_builder=_build_security_question,
    ),
    CompletenessDimension(
        id="maintenance_support",
        title="Maintenance and post-launch support",
        description="Expectations for post-launch content ownership and ongoing support or maintenance arrangements are not stated.",
        default_question="After launch, who will update text, products, or photos on the site, and do you expect ongoing support from our team?",
        rationale="Clarifying who updates content and handles support avoids surprises after launch.",
        is_applicable=_always_applicable,
        is_covered=_maintenance_covered,
        question_builder=_build_maintenance_question,
    ),
    CompletenessDimension(
        id="acceptance_criteria",
        title="Acceptance criteria and launch sign-off",
        description="Business acceptance criteria, key workflows, or launch sign-off expectations are not defined.",
        default_question="What key workflows or launch checks will confirm the project is ready to go live?",
        rationale="Agreed sign-off checks prevent disagreements when handing over the finished product.",
        is_applicable=_always_applicable,
        is_covered=_acceptance_covered,
    ),
    CompletenessDimension(
        id="integrations",
        title="Third-party integrations and notifications",
        description="Required external integrations or Phase 1 vs. future notification scope are not specified.",
        default_question="Which external systems or automated notifications should connect at launch (for example, email/SMS alerts, calendar sync, analytics, CRM, or internal systems)?",
        rationale="External tools and notifications clarify account access and Phase 1 scope boundaries.",
        is_applicable=_is_integrations_applicable,
        is_covered=_integrations_covered,
        question_builder=_build_integrations_question,
    ),
    CompletenessDimension(
        id="payments",
        title="Payments and financial workflows",
        description="Accepted payment methods, payment gateway, currency, and tax/invoicing rules are not specified.",
        default_question="Which payment methods should customers be able to use at checkout (for example, UPI, cards, or Cash on Delivery)?",
        rationale="Accepted payment methods shape the customer checkout flow and settlement rules.",
        is_applicable=_is_payments_applicable,
        is_covered=_payments_covered,
        question_builder=_build_payments_question,
    ),
    CompletenessDimension(
        id="delivery_fulfillment",
        title="Delivery, shipping, and fulfillment",
        description="Shipping coverage, delivery fees, fulfillment workflow, or special handling rules are not specified.",
        default_question="Where will you deliver orders (for example, one city or nationwide), and what shipping fee or pickup rules apply?",
        rationale="Delivery regions and fee rules govern checkout totals and order fulfillment.",
        is_applicable=_is_delivery_applicable,
        is_covered=_delivery_covered,
        question_builder=_build_delivery_question,
    ),
)


def _next_synthetic_id(dimension_id: str, used_ids: set[str]) -> str:
    candidate = f"req-gap-{dimension_id}"
    if candidate not in used_ids:
        used_ids.add(candidate)
        return candidate
    seq = 2
    while f"{candidate}-{seq}" in used_ids:
        seq += 1
    unique = f"{candidate}-{seq}"
    used_ids.add(unique)
    return unique


_EXPLICIT_PAYMENT_EXCLUSION_RE = re.compile(
    r"(?:"
    r"\b(?:do(?:es)?\s+not|don'?t|doesn'?t|will\s+not|won'?t)\s+"
    r"(?:require|need|include|have|support|accept|process)\b[^.;\n]{0,60}\b(?:payments?|checkout|upi|stripe|razorpay|paypal|billing)\b"
    r"|\bno\s+(?:online\s+)?payments?\b"
    r"|\b(?:without|excluding|exclude[sd]?)\b[^.;\n]{0,40}\b(?:online\s+)?payments?\b"
    r"|\b(?:online\s+)?payments?\b[^.;\n]{0,30}\b(?:not\s+(?:required|needed|included)|excluded)\b"
    r")",
    re.IGNORECASE,
)

_EXPLICIT_DELIVERY_EXCLUSION_RE = re.compile(
    r"(?:"
    r"\b(?:do(?:es)?\s+not|don'?t|doesn'?t|will\s+not|won'?t)\s+"
    r"(?:require|need|include|have|support|offer)\b[^.;\n]{0,75}\b(?:physical\s+(?:product\s+)?delivery|delivery|shipping|fulfil?lment)\b"
    r"|\bno\s+(?:(?:customer|public|physical|product|international|express)\s+){0,3}(?:delivery|shipping)(?!\s+(?:fee|fees|charge|charges|cost|costs|surcharge|surcharges|rate|rates|minimum|threshold|limit)s?\b)\b"
    r"|\b(?:without|excluding|exclude[sd]?)\b[^.;\n]{0,40}\b(?:physical\s+(?:product\s+)?delivery|shipping|fulfil?lment)\b"
    r"|\b(?:physical\s+(?:product\s+)?delivery|shipping|fulfil?lment)\b[^.;\n]{0,30}\b(?:not\s+(?:required|needed|included)|excluded)\b"
    r")",
    re.IGNORECASE,
)

_PAYMENT_GAP_FALLBACK_RE = re.compile(
    r"\b(?:payment(?:s|\s+methods?|\s+gateway|\s+processing)?|checkout\s+payment|tax\s+or\s+invoicing)\b",
    re.IGNORECASE,
)

_DELIVERY_GAP_FALLBACK_RE = re.compile(
    r"\b(?:shipping|physical\s+(?:product\s+)?delivery|delivery\s+(?:zones?|fees?|fulfil?lment|logistics)|fulfil?lment)\b",
    re.IGNORECASE,
)


_SPECIFIC_INTEGRATION_TOKEN_RE = re.compile(
    r"\b("
    r"analytics|hubspot|salesforce|zoho|crm|erp|sendgrid|mailgun|"
    r"whatsapp|sms|twilio|webhook|slack|calendar|accounting|quickbooks|"
    r"shipping[- ]provider"
    r")\b",
    re.IGNORECASE,
)


def _explicitly_excluded_dimensions(
    original_request: str,
    requirements: Sequence[RequirementItem],
    inapplicable_dims: set[str],
) -> set[str]:
    """Return only payment/delivery dimensions that are inapplicable AND explicitly excluded by client text."""
    excluded: set[str] = set()
    combined_req_and_items = _combined_context(original_request, requirements)

    if "payments" in inapplicable_dims and (
        _EXPLICIT_PAYMENT_EXCLUSION_RE.search(original_request)
        or _EXPLICIT_PAYMENT_EXCLUSION_RE.search(combined_req_and_items)
    ):
        excluded.add("payments")

    if "delivery_fulfillment" in inapplicable_dims and (
        _EXPLICIT_DELIVERY_EXCLUSION_RE.search(original_request)
        or _EXPLICIT_DELIVERY_EXCLUSION_RE.search(combined_req_and_items)
    ):
        excluded.add("delivery_fulfillment")

    return excluded


def _mentions_specifically_excluded_integration(
    item_text: str,
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> bool:
    """Return True only when a MISSING item names a specific integration explicitly excluded in the request."""
    excluded_text = _extract_excluded_clauses_text(_combined_context(original_request, requirements))
    if not excluded_text:
        return False
    excluded_tokens = {m.group(1).casefold() for m in _SPECIFIC_INTEGRATION_TOKEN_RE.finditer(excluded_text)}
    if not excluded_tokens:
        return False
    active_text = _active_trigger_context(original_request, requirements)
    active_tokens = {m.group(1).casefold() for m in _SPECIFIC_INTEGRATION_TOKEN_RE.finditer(active_text)}
    item_tokens = {m.group(1).casefold() for m in _SPECIFIC_INTEGRATION_TOKEN_RE.finditer(item_text)}
    return bool(item_tokens & (excluded_tokens - active_tokens))


_DOMAIN_HINT_RE = re.compile(
    r"\b(?:registered\s+domain|domain\s+(?:name|ownership)|"
    r"(?:already\s+)?(?:own(?:s|ed)?|have|has|registered|purchased)\s+"
    r"(?:(?:a|an|our|the|existing|registered|active|live|personal|company)\s+)*domain(?:\s+name)?)\b",
    re.IGNORECASE,
)

_ALL_DIMENSION_IDS = frozenset(dim.id for dim in COMPLETENESS_DIMENSIONS)


def infer_requirement_subfacet(
    item: RequirementItem,
    category_by_id: Mapping[str, str] | None = None,
) -> str | None:
    """Resolve the canonical semantic sub-facet for a RequirementItem while keeping distinct facets separate."""
    text = _combined_req_text(item)
    raw_cat = (category_by_id or {}).get(item.id)
    cat = raw_cat.strip().lower() if isinstance(raw_cat, str) and raw_cat.strip() else None

    if _DOMAIN_HINT_RE.search(text) and not (
        _HOSTING_REQ_RE.search(_strip_comparative_references(text))
        or _CONCRETE_HOSTING_RE.search(_strip_comparative_references(text))
        or _HOSTING_INDECISION_RE.search(_strip_comparative_references(text))
        or "hosting provider" in text.casefold()
    ):
        return "domain_ownership"

    if _DELIVERY_TRACKING_ONLY_RE.search(text) and not (
        _DELIVERY_LOGISTICS_GAP_RE.search(text)
        or _DELIVERY_ZONES_RE.search(text)
        or _DELIVERY_CHARGES_RE.search(text)
        or _DELIVERY_FULFILLMENT_METHOD_RE.search(text)
        or _DELIVERY_PICKUP_ONLY_RE.search(text)
    ):
        return "delivery_tracking"

    has_non_payment_integration = bool(_NON_PAYMENT_INTEGRATION_RE.search(text))
    is_budget_pricing_terms = bool(
        cat == "budget"
        and _BUDGET_PRICING_SUBTOPIC_RE.search(text)
        and not _CHECKOUT_PAYMENT_PROVIDER_RE.search(text)
    )
    if (
        _PAYMENT_INTEGRATION_CONTEXT_RE.search(text)
        and not has_non_payment_integration
        and not is_budget_pricing_terms
    ):
        return "payments"

    if cat in _ALL_DIMENSION_IDS:
        if cat == "users_roles" and item.status == RequirementStatus.CONFIRMED:
            has_admin = bool(_ADMIN_ROLE_RE.search(text))
            has_customer = bool(_CUSTOMER_ACCOUNT_RE.search(text) or _GUEST_CHECKOUT_RE.search(text))
            has_complete_model = bool(
                _ROLE_MODEL_EXPLICIT_RE.search(text)
                or _SINGLE_ROLE_INTERNAL_RE.search(text)
                or _SINGLE_OWNER_ADMIN_RE.search(text)
            )
            if has_admin and not has_customer and not has_complete_model:
                return "admin_role"
            if has_customer and not has_admin and not has_complete_model:
                return "customer_role"
        return cat

    if _BUDGET_REQ_RE.search(text) or _has_concrete_project_budget(text) or _VAGUE_BUDGET_RE.search(text):
        return "budget"
    if _TIMELINE_REQ_RE.search(text) or _CONCRETE_TIMELINE_RE.search(text):
        return "timeline_constraints"
    if (
        _HOSTING_REQ_RE.search(_strip_comparative_references(text))
        or _CONCRETE_HOSTING_RE.search(_strip_comparative_references(text))
        or _HOSTING_INDECISION_RE.search(_strip_comparative_references(text))
    ):
        return "infrastructure_hosting"
    if _PAYMENTS_REQ_RE.search(text) or _CONCRETE_PAYMENT_METHOD_RE.search(text):
        return "payments"
    if has_non_payment_integration or _STANDALONE_INTEGRATION_RE.search(text):
        return "integrations"
    if (
        _DELIVERY_LOGISTICS_GAP_RE.search(text)
        or _DELIVERY_ZONES_RE.search(text)
        or _DELIVERY_CHARGES_RE.search(text)
        or _DELIVERY_FULFILLMENT_METHOD_RE.search(text)
        or _DELIVERY_PICKUP_ONLY_RE.search(text)
    ):
        return "delivery_fulfillment"
    if _SECURITY_REQ_RE.search(text) or _CONCRETE_SECURITY_RE.search(text):
        return "security_privacy"
    if (
        _MAINTENANCE_UNRESOLVED_RE.search(text) or _CONCRETE_MAINTENANCE_RE.search(text)
    ) and not (_CUSTOMER_SUPPORT_FEATURE_RE.search(text) and not _CONCRETE_MAINTENANCE_RE.search(text)):
        return "maintenance_support"
    if _ACCEPTANCE_REQ_RE.search(text) or _CONCRETE_ACCEPTANCE_RE.search(text):
        return "acceptance_criteria"
    if _DESIGN_UX_REQ_RE.search(text) or _DESIGN_UX_CONCRETE_RE.search(text):
        return "design_ux"

    has_admin = bool(_ADMIN_ROLE_RE.search(text))
    has_customer = bool(_CUSTOMER_ACCOUNT_RE.search(text) or _GUEST_CHECKOUT_RE.search(text))
    if (
        _ROLE_MODEL_EXPLICIT_RE.search(text)
        or _USERS_ROLES_UNRESOLVED_RE.search(text)
        or _ROLE_PERMISSION_INDECISION_RE.search(text)
        or _SINGLE_ROLE_INTERNAL_RE.search(text)
        or _SINGLE_OWNER_ADMIN_RE.search(text)
    ):
        return "users_roles"
    if has_admin and not has_customer:
        return "admin_role" if item.status == RequirementStatus.CONFIRMED else "users_roles"
    if has_customer and not has_admin:
        return "customer_role" if item.status == RequirementStatus.CONFIRMED else "users_roles"
    if has_admin and has_customer:
        return "users_roles"

    return None


def infer_requirement_dimension(
    item: RequirementItem,
    category_by_id: Mapping[str, str] | None = None,
) -> str | None:
    """Resolve the canonical 12-dimension ID for a RequirementItem."""
    subfacet = infer_requirement_subfacet(item, category_by_id)
    if subfacet is None:
        return None
    if subfacet == "domain_ownership":
        return "infrastructure_hosting"
    if subfacet == "delivery_tracking":
        return "delivery_fulfillment"
    if subfacet in {"admin_role", "customer_role"}:
        return "users_roles"
    return subfacet


def resolved_confirmed_subfacets(
    requirements: Sequence[RequirementItem],
    category_by_id: Mapping[str, str] | None = None,
) -> set[str]:
    """Return sub-facets concretely answered by verified CONFIRMED requirements."""
    confirmed = [item for item in requirements if item.status == RequirementStatus.CONFIRMED]
    if not confirmed:
        return set()

    resolved_cats = category_by_id or {}
    confirmed_text = " ".join(_combined_req_text(item) for item in confirmed)
    resolved: set[str] = set()

    if _budget_covered("", confirmed, resolved_cats):
        combined_confirmed_budget = _strip_non_deferred_confirmed_clauses(
            " ".join(
                _combined_req_text(item)
                for item in confirmed
                if infer_requirement_subfacet(item, resolved_cats) == "budget"
            )
        )
        if _has_concrete_project_budget(combined_confirmed_budget) and not _VAGUE_BUDGET_RE.search(
            combined_confirmed_budget
        ):
            resolved.add("budget")

    combined_confirmed_timeline = _strip_non_deferred_confirmed_clauses(
        " ".join(
            _combined_req_text(item)
            for item in confirmed
            if infer_requirement_subfacet(item, resolved_cats) == "timeline_constraints"
        )
    )
    if _CONCRETE_TIMELINE_RE.search(combined_confirmed_timeline):
        resolved.add("timeline_constraints")

    for item in confirmed:
        subfacet = infer_requirement_subfacet(item, resolved_cats)
        text = _combined_req_text(item)
        active_text = _strip_non_deferred_confirmed_clauses(text)
        cleaned = _strip_comparative_references(active_text or text)

        if subfacet == "timeline_constraints" and _CONCRETE_TIMELINE_RE.search(cleaned):
            resolved.add("timeline_constraints")
        elif subfacet == "payments" and _has_non_deferred_concrete_payment(text):
            resolved.add("payments")
        elif (
            subfacet == "infrastructure_hosting"
            and (_CONCRETE_HOSTING_RE.search(cleaned) or _HOSTING_REQ_RE.search(cleaned))
            and not (_HOSTING_INDECISION_RE.search(cleaned) or _INDECISION_OR_DEFERRAL_RE.search(cleaned))
        ):
            resolved.add("infrastructure_hosting")
        elif subfacet == "maintenance_support" and _CONCRETE_MAINTENANCE_RE.search(text):
            resolved.add("maintenance_support")
        elif subfacet == "acceptance_criteria" and _CONCRETE_ACCEPTANCE_RE.search(text):
            resolved.add("acceptance_criteria")
        elif subfacet == "security_privacy" and _CONCRETE_SECURITY_RE.search(text):
            resolved.add("security_privacy")
        elif subfacet == "design_ux" and _DESIGN_UX_CONCRETE_RE.search(text):
            resolved.add("design_ux")
        elif (
            subfacet == "integrations"
            and not _is_scope_exclusion_applicable_to_item(item)
            and (_NON_PAYMENT_INTEGRATION_RE.search(active_text) or _STANDALONE_INTEGRATION_RE.search(active_text))
            and not _TENTATIVE_INTEGRATION_RE.search(_strip_excluded_clauses(text))
        ):
            resolved.add("integrations")

    if _users_roles_covered("", confirmed, resolved_cats) and not _ROLE_PERMISSION_INDECISION_RE.search(confirmed_text):
        resolved.add("users_roles")

    if _DELIVERY_PICKUP_ONLY_RE.search(confirmed_text) or (
        bool(_DELIVERY_ZONES_RE.search(confirmed_text))
        + bool(_DELIVERY_CHARGES_RE.search(confirmed_text))
        + bool(_DELIVERY_FULFILLMENT_METHOD_RE.search(confirmed_text))
        >= 2
    ):
        resolved.add("delivery_fulfillment")

    return resolved


_INTEGRATION_SUBDECISION_TOKEN_RE = re.compile(
    r"\b("
    r"analytics|ga4|mixpanel|posthog|segment|amplitude|"
    r"hubspot|salesforce|zoho|crm|erp|sap|xero|tally|accounting|quickbooks|inventory|"
    r"email|smtp|sendgrid|mailgun|postmark|mailchimp|"
    r"whatsapp|sms|twilio|firebase|fcm|push|webhook|slack|calendar|"
    r"shiprocket|delhivery|courier|zapier"
    r")\b",
    re.IGNORECASE,
)

_TENTATIVE_CLAUSE_SPLIT_RE = re.compile(
    r"(?:[.!?\n;]+|(?:\s*,\s*|\s+)(?:but|however|though|although|while)\s+|,\s*yet\s+|\s+\band\s+(?=(?:we|they|i)\s+(?:may|might|could)\b|(?:maybe|might|could)\b))",
    re.IGNORECASE,
)

_MISSING_DELIVERY_ZONES_TOPIC_RE = re.compile(
    r"\b(?:(?:shipping|delivery)\s+(?:zones?|regions?|areas?|coverage|radius|destinations?|locations?)"
    r"|zones?|regions?|coverage|destinations?|local\s+vs\.?\s+nationwide|nationwide|international\s+shipping)\b",
    re.IGNORECASE,
)
_MISSING_DELIVERY_CHARGES_TOPIC_RE = re.compile(
    r"\b(?:(?:delivery|shipping)\s+(?:fee|fees|charge|charges|cost|costs|pric(?:e|ing)|rates?|thresholds?)"
    r"|free\s+shipping|fee\s+rules?)\b",
    re.IGNORECASE,
)
_MISSING_DELIVERY_METHOD_TOPIC_RE = re.compile(
    r"\b(?:couriers?(?:\s+partners?)?|delivery\s+partners?|fulfil?lment\s+(?:partners?|providers?|methods?|workflows?)"
    r"|shipping\s+(?:providers?|carriers?|methods?|partners?)|carriers?|riders?|fleet|pickup(?:\s+options?)?|dispatch(?:\s+rules?)?)\b",
    re.IGNORECASE,
)
_MISSING_DELIVERY_HANDLING_TOPIC_RE = re.compile(
    r"\b(?:special\s+handling|perishable|cold[- ]pack|fragile|handling\s+instructions?)\b",
    re.IGNORECASE,
)
_CONFIRMED_DELIVERY_HANDLING_RE = re.compile(
    r"\b(?:cold[- ]pack|insulated\s+packaging|perishable\s+handling|special\s+handling)\b",
    re.IGNORECASE,
)

_MISSING_PAYMENT_REFUND_TOPIC_RE = re.compile(
    r"\b(?:refunds?|cancellations?|chargebacks?|disputes?)\b",
    re.IGNORECASE,
)
_MISSING_PAYMENT_TAX_TOPIC_RE = re.compile(
    r"\b(?:tax(?:es)?|gst|vat|invoic\w*|receipts?)\b",
    re.IGNORECASE,
)
_MISSING_PAYMENT_BILLING_TOPIC_RE = re.compile(
    r"\b(?:billing\s+(?:cadence|cycle)|monthly|annual|plan\s+tiers?|pricing\s+tiers?)\b",
    re.IGNORECASE,
)
_MISSING_PAYMENT_CURRENCY_TOPIC_RE = re.compile(
    r"\b(?:currenc(?:y|ies)|multi[- ]currency)\b",
    re.IGNORECASE,
)

_MISSING_HOSTING_OPS_TOPIC_RE = re.compile(
    r"\b(?:ci/cd|deployment\s+ownership|owns?\s+deployment|pipeline|ssl|dns\s+(?:setup|configuration))\b",
    re.IGNORECASE,
)
_MISSING_MAINT_OWNERSHIP_TOPIC_RE = re.compile(
    r"\b(?:(?:content|data)\s+(?:ownership|updates?|management)|who\s+will\s+(?:own|update))\b",
    re.IGNORECASE,
)
_CONFIRMED_MAINT_OWNERSHIP_RE = re.compile(
    r"\b(?:(?:in[- ]house|internal)\s+(?:team|staff)\s+(?:will\s+)?(?:maintain|manage|update)|client\s+(?:owns?|manages?|updates?)\s+(?:content|data)|handover)\b",
    re.IGNORECASE,
)

_BUDGET_PRICING_SUBTOPIC_RE = re.compile(
    r"\b("
    r"pricing\s+(?:structure|model|tiers?)"
    r"|commercial\s+payment\s+terms?"
    r"|milestone\s+(?:retainer|payments?|payment\s+schedule|payment\s+terms?|schedule)"
    r"|retainer"
    r"|invoicing\s+schedule"
    r"|invoice\s+(?:schedule|cycle|terms?)"
    r"|fixed[- ]price"
    r"|time\s+and\s+materials"
    r"|hourly\s+rate"
    r"|fee\s+structure"
    r"|deposit"
    r"|upfront(?:\s+payment)?"
    r"|advance(?:\s+(?:payment|split))?"
    r"|on\s+delivery"
    r"|upon\s+delivery"
    r"|installments?"
    r"|payment\s+(?:split|schedule|terms?)"
    r"|billing\s+(?:schedule|cycle)"
    r")\b",
    re.IGNORECASE,
)

_BUDGET_COMMERCIAL_SUBTOPIC_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "deposit_advance",
        re.compile(r"\b(?:deposit|upfront(?:\s+payment)?|advance(?:\s+(?:payment|fee|split))?)\b", re.IGNORECASE),
    ),
    (
        "milestone_schedule",
        re.compile(
            r"\b(?:milestone\s+(?:payments?|payment\s+schedule|payment\s+terms?|schedule)|payment\s+(?:split|schedule)|installments?|on\s+delivery|upon\s+delivery)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "milestone_retainer",
        re.compile(r"\bmilestone\s+retainer\b", re.IGNORECASE),
    ),
    (
        "retainer",
        re.compile(r"\b(?:monthly\s+retainer|ongoing\s+retainer|(?<!milestone\s)retainer)\b", re.IGNORECASE),
    ),
    (
        "pricing_model",
        re.compile(r"\b(?:pricing\s+(?:model|tiers?)|fixed[- ]price|time\s+and\s+materials|hourly\s+rate)\b", re.IGNORECASE),
    ),
    (
        "pricing_structure",
        re.compile(r"\b(?:pricing\s+structure|fee\s+structure)\b", re.IGNORECASE),
    ),
    (
        "invoicing_schedule",
        re.compile(r"\b(?:invoicing\s+schedule|invoice\s+(?:schedule|cycle|terms?)|billing\s+(?:schedule|cycle))\b", re.IGNORECASE),
    ),
    (
        "payment_terms",
        re.compile(r"\b(?:commercial\s+payment\s+terms?|payment\s+terms?)\b", re.IGNORECASE),
    ),
)


def _budget_commercial_subtopics(text: str) -> set[str]:
    """Return specific budget commercial sub-decisions mentioned in `text`."""
    return {
        topic
        for topic, pattern in _BUDGET_COMMERCIAL_SUBTOPIC_PATTERNS
        if pattern.search(text)
    }


def _budget_commercial_subtopics_answered(item_text: str, confirmed_budget_text: str) -> bool:
    """Return True only when confirmed budget evidence answers the specific missing budget sub-decisions."""
    missing_topics = _budget_commercial_subtopics(item_text)
    if not missing_topics:
        return True
    confirmed_topics = _budget_commercial_subtopics(confirmed_budget_text)
    if not confirmed_topics:
        return False

    expanded_confirmed = set(confirmed_topics)
    # A complete advance + on-delivery schedule (e.g. "50% advance and 50% on delivery")
    # satisfies milestone schedule, payment-split structure, and commercial payment terms,
    # whereas a deposit/advance alone never answers milestone schedule, retainer, pricing model,
    # or invoicing cadence.
    if {"deposit_advance", "milestone_schedule"} <= confirmed_topics:
        expanded_confirmed.update({"milestone_retainer", "pricing_structure", "payment_terms"})

    return missing_topics.issubset(expanded_confirmed)

_CHECKOUT_PAYMENT_PROVIDER_RE = re.compile(
    r"\b("
    r"upi|stripe|razorpay|paypal|payu|cashfree|phonepe|paytm|"
    r"cod|cash\s+on\s+delivery|credit\s+card|debit\s+card|cards?|"
    r"net\s*banking|wallets?|checkout\s+gateway|payment\s+gateway"
    r")\b",
    re.IGNORECASE,
)

_TIMELINE_MILESTONE_SUBTOPIC_RE = re.compile(
    r"\b("
    r"milestones?"
    r"|release\s+cadence"
    r"|phase\s+breakdown"
    r"|sprint\s+(?:plan|cadence|schedule)"
    r"|delivery\s+(?:phases?|schedule|cadence)"
    r"|uat\s+(?:window|phase|handoff)"
    r")\b",
    re.IGNORECASE,
)

_ROLE_GRANULAR_PERMISSIONS_RE = re.compile(
    r"\b("
    r"granular\s+permissions?"
    r"|rbac"
    r"|role[- ]based\s+access(?:\s+control)?"
    r"|permission\s+matrix"
    r"|access\s+control\s+(?:matrix|rules?)"
    r"|approval\s+hierarch(?:y|ies)"
    r"|(?:view|edit|delete|create)\s+permissions?"
    r")\b",
    re.IGNORECASE,
)

_ROLE_PERMISSION_EVIDENCE_RE = re.compile(
    r"\b("
    r"granular\s+permissions?"
    r"|rbac"
    r"|role[- ]based\s+access(?:\s+control)?"
    r"|permission\s+matrix"
    r"|access\s+control\s+(?:matrix|rules?)"
    r"|approval\s+hierarch(?:y|ies)"
    r"|(?:view|edit|delete|create)[- ]only\s+permissions?"
    r"|(?:can|cannot|only)\s+(?:view|edit|approve|delete|manage)"
    r")\b",
    re.IGNORECASE,
)

_NEGATED_OR_UNDECIDED_CLAUSE_RE = re.compile(
    r"\b("
    r"undecided|tbd|not\s+(?:yet\s+)?(?:mentioned|decided|defined|specified|confirmed|finalized|clear|covered)"
    r"|no\s+(?:clear\s+|explicit\s+|specific\s+)?(?:refund|tax|billing|currency|pricing|retainer|milestone|permission|rbac|policy|terms?)"
    r")\b",
    re.IGNORECASE,
)

_PAYMENT_CLAUSE_NEGATION_RE = re.compile(
    r"(?:"
    r"\b(?:do|does|did|will|would|should|can|could)\s+not\s+"
    r"(?:use|support|accept|integrate|include|enable|need|require|allow|offer|process|add)\b"
    r"|\b(?:don'?t|doesn'?t|didn'?t|won'?t|wouldn'?t|shouldn'?t|can'?t|cannot)\s+"
    r"(?:use|support|accept|integrate|include|enable|need|require|allow|offer|process|add)\b"
    r"|\b(?:never\s+(?:use|support|accept|integrate|include)|avoid\s+(?:using\s+)?|skip(?:ping)?\s+|drop(?:ping)?\s+)"
    r"|\b(?:without|excluding|excluded?\s+from)\b"
    r"|\b(?:is|are)\s+(?:not\s+(?:used|supported|accepted|needed|required|included|allowed)|excluded)\b"
    r"|\bno\s+(?:online\s+|digital\s+|cash\s+on\s+delivery|cod|upi|stripe|razorpay|paypal|payu|cashfree|phonepe|paytm|square|adyen|braintree|apple\s+pay|google\s+pay|cards?|wallets?|net\s*banking)\b"
    r"(?!\s+(?:extra\s+|hidden\s+|additional\s+|processing\s+|transaction\s+|gateway\s+)?(?:fee|fees|charge|charges|surcharge|surcharges|limit|cap|minimum))"
    r")",
    re.IGNORECASE,
)

_PAYMENT_POLICY_EXTRA_SUBTOPIC_RE = re.compile(
    r"\b(?:refund\s+window|cancellation\s+policy|chargeback|payout|settlement)\b",
    re.IGNORECASE,
)

_PAYMENT_PROVIDER_ALIAS_MAP: dict[str, str] = {
    "cash on delivery": "cod",
    "cod": "cod",
    "upi": "upi",
    "stripe": "stripe",
    "razorpay": "razorpay",
    "paypal": "paypal",
    "payu": "payu",
    "cashfree": "cashfree",
    "phonepe": "phonepe",
    "paytm": "paytm",
    "square": "square",
    "adyen": "adyen",
    "braintree": "braintree",
    "apple pay": "apple pay",
    "google pay": "google pay",
    "credit card": "card",
    "debit card": "card",
    "cards": "card",
    "card": "card",
    "net banking": "netbanking",
    "netbanking": "netbanking",
    "net-banking": "netbanking",
    "wallets": "wallet",
    "wallet": "wallet",
}

_CANONICAL_PAYMENT_PROVIDER_RE = re.compile(
    r"\b("
    r"cash\s+on\s+delivery|credit\s+cards?|debit\s+cards?|net\s*banking|net-banking|apple\s+pay|google\s+pay|"
    r"cod|upi|stripe|razorpay|paypal|payu|cashfree|phonepe|paytm|square|adyen|braintree|cards?|wallets?"
    r")\b",
    re.IGNORECASE,
)


def _canonical_payment_providers(text: str) -> set[str]:
    """Extract normalized canonical payment provider tokens from requirement or request text."""
    providers: set[str] = set()
    for match in _CANONICAL_PAYMENT_PROVIDER_RE.finditer(text):
        norm = re.sub(r"\s+", " ", match.group(1).casefold()).strip()
        if norm in {"credit cards", "credit card"}:
            norm = "credit card"
        elif norm in {"debit cards", "debit card"}:
            norm = "debit card"
        providers.add(_PAYMENT_PROVIDER_ALIAS_MAP.get(norm, norm))
    return providers


def _strip_non_deferred_confirmed_clauses(text: str) -> str:
    """Keep only affirmative clauses without tentative, undecided, negated, or out-of-scope markers."""
    kept: list[str] = []
    for clause in _split_payment_clauses(text):
        if (
            _INDECISION_OR_DEFERRAL_RE.search(clause)
            or _TENTATIVE_INTEGRATION_RE.search(clause)
            or _NEGATED_OR_UNDECIDED_CLAUSE_RE.search(clause)
            or _PAYMENT_CLAUSE_NEGATION_RE.search(clause)
            or OUT_OF_CURRENT_SCOPE_RE.search(clause)
        ):
            continue
        kept.append(clause)
    return " ".join(kept)


def _dimension_confirmed_evidence_text(
    dimension_id: str,
    original_request: str,
    requirements: Sequence[RequirementItem],
    resolved_categories: Mapping[str, str],
    uncontested: bool,
) -> str:
    """Collect confirmed evidence scoped strictly to `dimension_id`, using clean request clauses only when empty."""
    dim_confirmed_items = _confirmed_items_for_dimension(
        dimension_id, requirements, resolved_categories
    )
    parts = [
        _strip_non_deferred_confirmed_clauses(_combined_req_text(item))
        for item in dim_confirmed_items
    ]
    if uncontested and not dim_confirmed_items and original_request:
        parts.append(_strip_non_deferred_confirmed_clauses(original_request))
    return " ".join(part for part in parts if part)


def _confirmed_items_for_dimension(
    dimension_id: str,
    requirements: Sequence[RequirementItem],
    resolved_categories: Mapping[str, str],
) -> list[RequirementItem]:
    return [
        item
        for item in requirements
        if item.status == RequirementStatus.CONFIRMED
        and infer_requirement_dimension(item, resolved_categories) == dimension_id
    ]


def _is_dimension_uncontested_by_unclear(
    dimension_id: str,
    requirements: Sequence[RequirementItem],
    resolved_categories: Mapping[str, str],
) -> bool:
    """Return True when no UNCLEAR item contests `dimension_id`."""
    for item in requirements:
        if item.status != RequirementStatus.UNCLEAR:
            continue
        subfacet = infer_requirement_subfacet(item, resolved_categories)
        if subfacet in {"delivery_tracking", "domain_ownership"}:
            continue
        if infer_requirement_dimension(item, resolved_categories) == dimension_id:
            return False
    return True


def _confirmed_decision_context(
    dimension_id: str,
    original_request: str,
    requirements: Sequence[RequirementItem],
    resolved_categories: Mapping[str, str],
) -> tuple[str, list[RequirementItem], bool]:
    """Gather strictly confirmed text (plus uncontested original_request fallback) for pruning checks."""
    confirmed_all = [item for item in requirements if item.status == RequirementStatus.CONFIRMED]
    confirmed_dim = _confirmed_items_for_dimension(dimension_id, requirements, resolved_categories)
    uncontested = _is_dimension_uncontested_by_unclear(dimension_id, requirements, resolved_categories)

    parts = [_combined_req_text(item) for item in confirmed_all]
    if uncontested and original_request:
        parts.append(original_request)
    return " ".join(parts), confirmed_dim or confirmed_all, uncontested


def _strip_tentative_clauses(text: str) -> str:
    """Exclude clauses expressing tentative/future intent before computing confirmed integration tokens."""
    kept: list[str] = []
    for clause in _TENTATIVE_CLAUSE_SPLIT_RE.split(text):
        stripped = clause.strip()
        if not stripped:
            continue
        if _TENTATIVE_INTEGRATION_RE.search(stripped) or _INDECISION_OR_DEFERRAL_RE.search(stripped):
            continue
        kept.append(stripped)
    return " ".join(kept)


def _confirmed_evidence_answers_missing_decision(
    item: RequirementItem,
    inferred_dim: str | None,
    inferred_subfacet: str | None,
    original_request: str,
    requirements: Sequence[RequirementItem],
    resolved_categories: Mapping[str, str],
) -> bool:
    """Return True only when verified CONFIRMED evidence concretely resolves the specific MISSING decision."""
    if not inferred_dim or inferred_dim == "functional_scope":
        return False
    if inferred_subfacet in {
        "domain_ownership",
        "delivery_tracking",
        "admin_role",
        "customer_role",
    }:
        return False

    confirmed_ctx, confirmed_items, uncontested = _confirmed_decision_context(
        inferred_dim,
        original_request,
        requirements,
        resolved_categories,
    )
    if not uncontested and not confirmed_items:
        return False

    item_text = f"{item.title} {item.description}"

    if inferred_dim == "budget":
        budget_confirmed_text = _dimension_confirmed_evidence_text(
            "budget", original_request, requirements, resolved_categories, uncontested
        )
        if _budget_commercial_subtopics(item_text):
            return bool(
                uncontested and _budget_commercial_subtopics_answered(item_text, budget_confirmed_text)
            )
        if _has_concrete_project_budget(budget_confirmed_text) and uncontested:
            return True
        if _confirmed_items_for_dimension("budget", requirements, resolved_categories):
            return any(
                _has_concrete_project_budget(_combined_req_text(r))
                and not _INDECISION_OR_DEFERRAL_RE.search(_strip_excluded_clauses(_combined_req_text(r)))
                for r in confirmed_items
                if infer_requirement_dimension(r, resolved_categories) == "budget"
            )
        if not uncontested:
            return False
        return any(
            _has_concrete_project_budget(clause) and not _INDECISION_OR_DEFERRAL_RE.search(clause)
            for clause in re.split(r"[.!?\n;]+", _strip_excluded_clauses(original_request))
            if clause.strip()
        )

    if inferred_dim == "timeline_constraints":
        timeline_confirmed_text = _dimension_confirmed_evidence_text(
            "timeline_constraints", original_request, requirements, resolved_categories, uncontested
        )
        if _TIMELINE_MILESTONE_SUBTOPIC_RE.search(item_text):
            return bool(
                uncontested and _TIMELINE_MILESTONE_SUBTOPIC_RE.search(timeline_confirmed_text)
            )
        if _CONCRETE_TIMELINE_RE.search(timeline_confirmed_text) and uncontested:
            return True
        if _confirmed_items_for_dimension("timeline_constraints", requirements, resolved_categories):
            return any(
                _CONCRETE_TIMELINE_RE.search(_combined_req_text(r))
                and not _INDECISION_OR_DEFERRAL_RE.search(_strip_excluded_clauses(_combined_req_text(r)))
                for r in confirmed_items
                if infer_requirement_dimension(r, resolved_categories) == "timeline_constraints"
            )
        if not uncontested:
            return False
        return any(
            _CONCRETE_TIMELINE_RE.search(clause) and not _INDECISION_OR_DEFERRAL_RE.search(clause)
            for clause in re.split(r"[.!?\n;]+", _strip_excluded_clauses(original_request))
            if clause.strip()
        )

    if inferred_dim == "users_roles":
        if _ROLE_PERMISSION_INDECISION_RE.search(original_request) or _ROLE_PERMISSION_INDECISION_RE.search(
            confirmed_ctx
        ):
            return False
        if not uncontested:
            return False
        roles_confirmed_text = _dimension_confirmed_evidence_text(
            "users_roles", original_request, requirements, resolved_categories, uncontested
        )
        if _ROLE_GRANULAR_PERMISSIONS_RE.search(item_text) and not _ROLE_PERMISSION_EVIDENCE_RE.search(
            roles_confirmed_text
        ):
            return False
        confirmed_only = [r for r in requirements if r.status == RequirementStatus.CONFIRMED]
        req_for_roles = original_request if uncontested else ""
        return _users_roles_covered(req_for_roles, confirmed_only, resolved_categories)

    if inferred_dim == "design_ux":
        return bool(uncontested and _DESIGN_UX_CONCRETE_RE.search(confirmed_ctx))

    if inferred_dim == "infrastructure_hosting":
        cleaned_confirmed = _strip_comparative_references(confirmed_ctx)
        if not uncontested or _HOSTING_INDECISION_RE.search(cleaned_confirmed) or _INDECISION_OR_DEFERRAL_RE.search(
            cleaned_confirmed
        ):
            return False
        if not _CONCRETE_HOSTING_RE.search(cleaned_confirmed):
            return False
        if _MISSING_HOSTING_OPS_TOPIC_RE.search(item_text) and not _MISSING_HOSTING_OPS_TOPIC_RE.search(
            cleaned_confirmed
        ):
            return False
        return True

    if inferred_dim == "security_privacy":
        if not uncontested or not _CONCRETE_SECURITY_RE.search(confirmed_ctx):
            return False
        item_tokens = {m.group(0).casefold() for m in _CONCRETE_SECURITY_RE.finditer(item_text)}
        if "data retention" in item_text.casefold():
            item_tokens.add("data retention")
        if item_tokens:
            confirmed_tokens = {m.group(0).casefold() for m in _CONCRETE_SECURITY_RE.finditer(confirmed_ctx)}
            if "data retention" in confirmed_ctx.casefold():
                confirmed_tokens.add("data retention")
            return item_tokens.issubset(confirmed_tokens)
        return True

    if inferred_dim == "maintenance_support":
        if not uncontested or not _CONCRETE_MAINTENANCE_RE.search(confirmed_ctx):
            return False
        if _MISSING_MAINT_OWNERSHIP_TOPIC_RE.search(item_text) and not _CONFIRMED_MAINT_OWNERSHIP_RE.search(
            confirmed_ctx
        ):
            return False
        return True

    if inferred_dim == "acceptance_criteria":
        return bool(uncontested and _CONCRETE_ACCEPTANCE_RE.search(confirmed_ctx))

    if inferred_dim == "integrations":
        if not uncontested:
            return False
        item_tokens = {
            m.group(1).casefold() for m in _INTEGRATION_SUBDECISION_TOKEN_RE.finditer(item_text)
        }
        confirmed_only = [r for r in requirements if r.status == RequirementStatus.CONFIRMED]
        active_text = _strip_tentative_clauses(_active_trigger_context(original_request, confirmed_only))
        if item_tokens:
            active_tokens = {
                m.group(1).casefold() for m in _INTEGRATION_SUBDECISION_TOKEN_RE.finditer(active_text)
            }
            return item_tokens.issubset(active_tokens)
        has_confirmed_integration = any(
            _NON_PAYMENT_INTEGRATION_RE.search(_strip_tentative_clauses(_combined_req_text(r)))
            for r in confirmed_only
            if not OUT_OF_CURRENT_SCOPE_RE.search(_combined_req_text(r))
        )
        return bool(
            (has_confirmed_integration or _STANDALONE_INTEGRATION_RE.search(active_text))
            and not _TENTATIVE_INTEGRATION_RE.search(
                _strip_excluded_clauses(_strip_comparative_references(original_request))
            )
        )

    if inferred_dim == "payments":
        if not uncontested:
            return False
        confirmed_payment_items = _confirmed_items_for_dimension("payments", requirements, resolved_categories)
        has_confirmed_payment = any(
            _has_non_deferred_concrete_payment(_combined_req_text(r)) for r in confirmed_payment_items
        )
        if not has_confirmed_payment and not confirmed_payment_items:
            has_confirmed_payment = _has_non_deferred_concrete_payment(original_request)
        if not has_confirmed_payment:
            return False

        payment_confirmed_text = _dimension_confirmed_evidence_text(
            "payments", original_request, requirements, resolved_categories, uncontested
        )
        confirmed_providers = _canonical_payment_providers(payment_confirmed_text)
        missing_providers = _canonical_payment_providers(item_text)
        if missing_providers and not missing_providers.issubset(confirmed_providers):
            return False

        for pattern in (
            _MISSING_PAYMENT_REFUND_TOPIC_RE,
            _MISSING_PAYMENT_TAX_TOPIC_RE,
            _MISSING_PAYMENT_BILLING_TOPIC_RE,
            _MISSING_PAYMENT_CURRENCY_TOPIC_RE,
            _PAYMENT_POLICY_EXTRA_SUBTOPIC_RE,
        ):
            if pattern.search(item_text) and not pattern.search(payment_confirmed_text):
                return False
        return True

    if inferred_dim == "delivery_fulfillment":
        if not uncontested:
            return False
        if _COURIER_OR_DELIVERY_INDECISION_RE.search(original_request) or _COURIER_OR_DELIVERY_INDECISION_RE.search(
            confirmed_ctx
        ):
            return False
        if _DELIVERY_PICKUP_ONLY_RE.search(confirmed_ctx):
            return True

        has_zones = bool(_DELIVERY_ZONES_RE.search(confirmed_ctx))
        has_charges = bool(_DELIVERY_CHARGES_RE.search(confirmed_ctx))
        has_method = bool(_DELIVERY_FULFILLMENT_METHOD_RE.search(confirmed_ctx))
        has_handling = bool(_CONFIRMED_DELIVERY_HANDLING_RE.search(confirmed_ctx))

        if _MISSING_DELIVERY_HANDLING_TOPIC_RE.search(item_text) and not has_handling:
            return False

        matched_specific_topic = False
        if _MISSING_DELIVERY_ZONES_TOPIC_RE.search(item_text):
            matched_specific_topic = True
            if not has_zones:
                return False
        if _MISSING_DELIVERY_CHARGES_TOPIC_RE.search(item_text):
            matched_specific_topic = True
            if not has_charges:
                return False
        if _MISSING_DELIVERY_METHOD_TOPIC_RE.search(item_text):
            matched_specific_topic = True
            if not has_method:
                return False

        if matched_specific_topic:
            return True
        return has_zones and has_charges and has_method

    return False


def _should_prune_inapplicable_missing(
    item: RequirementItem,
    resolved_categories: Mapping[str, str],
    explicitly_excluded_dims: set[str],
    original_request: str,
    requirements: Sequence[RequirementItem],
) -> bool:
    if item.status != RequirementStatus.MISSING or item.id.startswith("req-gap-"):
        return False
    category = resolved_categories.get(item.id)
    inferred_subfacet = infer_requirement_subfacet(item, resolved_categories)
    inferred_dim = infer_requirement_dimension(item, resolved_categories)
    text = f"{item.title} {item.description}"

    if category in explicitly_excluded_dims or inferred_dim in explicitly_excluded_dims:
        return True
    if "payments" in explicitly_excluded_dims and _PAYMENT_GAP_FALLBACK_RE.search(text):
        return True
    if "delivery_fulfillment" in explicitly_excluded_dims and _DELIVERY_GAP_FALLBACK_RE.search(text):
        return True

    if _mentions_specifically_excluded_integration(text, original_request, requirements):
        return True

    if (category == "users_roles" or inferred_dim == "users_roles") and _is_confirmed_portfolio_single_owner(
        original_request, requirements
    ):
        return True

    return _confirmed_evidence_answers_missing_decision(
        item,
        inferred_dim,
        inferred_subfacet,
        original_request,
        requirements,
        resolved_categories,
    )


def _resolve_context_domain_label(profile: ProjectContextProfile) -> str:
    """Return a clean industry/project phrase without leaking unrelated ecommerce terminology."""
    if getattr(profile, "domain_confidence", "MEDIUM") == "LOW":
        return "software project"
    sector = getattr(profile, "industry_sector", profile.domain)
    sector_labels = {
        "manufacturing": "manufacturing operations system",
        "logistics": "logistics and fleet operations system",
        "education": "education and learning platform",
        "finance": "financial services platform",
        "hospitality": "hospitality and reservation system",
        "construction": "construction and inspection workflow",
        "government": "public sector portal",
        "research": "research workflow platform",
        "marketing": "marketing analytics workspace",
        "ecommerce": "e-commerce storefront",
        "food_delivery": "food delivery marketplace",
        "saas": "SaaS product",
        "healthcare": "healthcare / patient workflow",
        "portfolio": "personal portfolio site",
        "internal_tool": "internal operations tool",
        "api_cli": "API / CLI utility",
        "booking": "booking and scheduling platform",
        "general": "software project",
    }
    return sector_labels.get(sector, "software project")


def _build_dimension_context_reason(
    dimension: CompletenessDimension,
    status: Literal["CONFIRMED", "UNCLEAR", "MISSING", "NOT_APPLICABLE"],
    profile: ProjectContextProfile,
) -> str:
    """Return a context-grounded explanation of why a completeness dimension matters (or why it is N/A)."""
    domain_label = _resolve_context_domain_label(profile)
    sector = getattr(profile, "industry_sector", profile.domain)

    if status == "NOT_APPLICABLE":
        if dimension.id == "design_ux":
            return f"Not applicable: this {domain_label} has no end-user visual UI in scope."
        if dimension.id == "payments":
            return f"Not applicable: no monetized checkout, subscription, or payment workflow applies to this {domain_label}."
        if dimension.id == "delivery_fulfillment":
            return f"Not applicable: no physical goods shipping or meal fulfillment applies to this {domain_label}."
        if dimension.id == "security_privacy":
            return f"Not applicable: this single-owner {domain_label} includes no sensitive data, accounts, or regulated workflows."
        if dimension.id == "integrations":
            return f"Not applicable: no third-party service or notification triggers apply to this {domain_label}."
        if dimension.id in {"infrastructure_hosting", "users_roles"}:
            return f"Not applicable: standalone local {domain_label} requires no cloud hosting or multi-user role model unless added later."
        return f"Not applicable for this {domain_label}."

    dim_id = dimension.id
    if dim_id == "security_privacy":
        if profile.domain == "healthcare" or profile.regulated_compliance:
            return (
                f"Critical for this {domain_label}: compliance obligations (such as HIPAA, GDPR, DPDP, or PCI-DSS), "
                "consent records, and audit controls dictate data storage and access architecture."
            )
        if profile.high_security_exposure:
            return (
                f"Important for this {domain_label}: privacy, data retention, and organization access policies "
                "(SSO/MFA/RBAC) determine compliance and account protection."
            )
        if getattr(profile, "is_internal_operations", False) or sector in {"manufacturing", "logistics", "construction"}:
            return (
                f"Important for this {domain_label}: company security policies, internal employee access boundaries, "
                "and operational data-handling rules guide authentication and access design."
            )
    elif dim_id == "design_ux" and profile.accessibility_critical:
        return (
            f"Accessibility standards (such as WCAG/ADA, screen-reader support, and contrast targets) directly govern "
            f"frontend components and compliance risk for this {domain_label}."
        )
    elif dim_id == "design_ux" and (getattr(profile, "is_internal_operations", False) or sector in {"manufacturing", "logistics", "construction", "government", "research"}):
        return (
            f"Target devices and operator workstation environments ensure screens fit daily workflows in this {domain_label}."
        )
    elif dim_id == "users_roles":
        if profile.domain == "healthcare" or profile.regulated_compliance:
            return (
                f"Role and permission boundaries in this {domain_label} directly govern sensitive record isolation, "
                "auditability, and regulatory compliance."
            )
        if profile.domain == "internal_tool":
            return (
                f"Clarifying staff vs. supervisor/admin roles in this {domain_label} prevents under-scoping access controls."
            )
    elif dim_id == "payments" and profile.financial_transactional:
        if sector in {"ecommerce", "food_delivery"}:
            return (
                f"Checkout payment gateways, accepted methods (e.g., UPI/cards/COD), refunds, and tax rules sit on the "
                f"critical revenue path of this {domain_label}."
            )
        return (
            f"Billing workflows, accepted payment methods, refunds, and invoicing rules govern revenue settlement in this {domain_label}."
        )
    elif dim_id == "delivery_fulfillment" and profile.domain in {"ecommerce", "food_delivery"}:
        return (
            f"Shipping zones, delivery fee calculations, and courier/dispatch responsibilities directly alter "
            f"checkout totals and fulfillment logic for this {domain_label}."
        )
    elif dim_id == "budget":
        return f"Budget ceilings and pricing terms govern feasible build scope and phasing for this {domain_label}."
    elif dim_id == "timeline_constraints":
        return f"Launch deadline and milestone constraints shape implementation phasing and delivery capacity for this {domain_label}."
    elif dim_id == "infrastructure_hosting":
        return f"Hosting platform, domain configuration, and deployment ownership define operational readiness for this {domain_label}."

    return f"In this {domain_label}, {dimension.rationale[:1].lower()}{dimension.rationale[1:]}"


_DEVELOPER_OWNED_ENGINEERING_RE = re.compile(
    r"\b("
    r"programming\s+language(?:s)?|coding\s+language(?:s)?|backend\s+language|frontend\s+language"
    r"|(?:frontend|backend|ui|web|server|css|js|javascript)\s+framework(?:s)?"
    r"|framework\s+(?:selection|choice)"
    r"|(?:backend|frontend|tech(?:nology)?)\s+stack"
    r"|\borm\b(?:\s+(?:selection|choice))?"
    r"|database\s+(?:selection|choice|engine|technology|architecture|schema|design|stack|modeling)"
    r"|(?:relational|sql|nosql)\s+(?:vs\.?|or)\s+(?:relational|sql|nosql)"
    r"|db\s+(?:selection|architecture|schema)"
    r"|internal\s+api\s+(?:architecture|design|structure|endpoints?|layer(?:ing)?)"
    r"|api\s+(?:architecture|endpoint\s+structure|versioning\s+scheme|design\s+pattern)"
    r"|rest\s+vs\.?\s+graphql"
    r"|caching\s+(?:strategy|layer|mechanism|policy|architecture)"
    r"|code\s+(?:organization|structure|architecture|layout|splitting|modularity)"
    r"|directory\s+structure|folder\s+structure|repository\s+structure|state\s+management(?:\s+library)?"
    r"|authentication\s+(?:protocol|implementation|mechanism|internals?|tokens?)"
    r"|authorization\s+(?:mechanism|internals?|middleware)"
    r"|password\s+hashing|bcrypt|argon2|csrf\s+(?:protection|token)|sql\s+injection|xss\s+(?:protection|prevention)|input\s+sanitization"
    r"|internal\s+security\s+(?:implementation|mechanisms?|controls?|hardening)"
    r"|encryption\s+(?:algorithm|algorithms|implementation|key\s+management)"
    r"|csp\s+headers?|cors\s+(?:config(?:uration)?|policy|headers?)|rate[- ]limiting\s+(?:implementation|middleware)"
    r"|oauth\s*2?(?:\.0)?\s+(?:flow|token\s+handling|implementation)"
    r"|https\s*/?\s*tls\s+(?:config(?:uration)?|setup)|session\s+cookie\s+internals?|jwt\s+(?:signing|implementation)"
    r"|performance\s+optimization\s+(?:techniques?|methods?|strategy|tuning)"
    r"|database\s+indexing|query\s+optimization|bundle\s+splitting|lazy\s+loading|asset\s+minification"
    r")\b",
    re.IGNORECASE,
)

_CLIENT_HOSTING_OR_OPS_OWNERSHIP_RE = re.compile(
    r"\b("
    r"hosting\s+provider|preferred\s+hosting|cloud\s+provider|domain\s+(?:name|ownership|registrar)"
    r"|deployment\s+ownership|who\s+(?:owns|manages|handles)\s+deployment"
    r")\b",
    re.IGNORECASE,
)

_CLIENT_BUSINESS_RULE_GUARD_RE = re.compile(
    r"\b("
    r"budget|pricing|milestone\s+payment|retainer|deposit|timeline|deadline|launch\s+date"
    r"|payment\s+method|upi|stripe|razorpay|cash\s+on\s+delivery|cod|refund|tax|gst|invoice"
    r"|shipping|delivery\s+(?:zone|region|area|fee|charge|location)|courier|pickup|perishable"
    r"|who\s+(?:can|should)\s+(?:log\s*in|access)|admin\s+dashboard|staff\s+roles|customer\s+accounts|guest\s+checkout"
    r"|gdpr|hipaa|dpdp|pci|compliance|regulatory|audit\s+log|consent\s+record|patient\s+privacy|sso|2fa|mfa"
    r"|brand\s+(?:identity|guidelines?|colors?|assets?|logo)|visual\s+(?:appearance|design|style)|simple\s+design"
    r"|acceptance\s+criteria|sign-?off|content\s+updates|post-?launch\s+support"
    r"|third-?party\s+integrations?|crm|erp|whatsapp|sms\s+alert|email\s+notification"
    r")\b",
    re.IGNORECASE,
)

_EXPLICIT_TECH_NAME_RE = re.compile(
    r"\b("
    r"python|typescript|javascript|java|golang|rust|ruby|php|node\.?js|"
    r"react|next\.?js|vue|angular|svelte|fastapi|django|flask|express|spring|rails|laravel|"
    r"postgres(?:ql)?|mysql|mariadb|mongodb|sqlite|dynamodb|redis|memcached|"
    r"graphql|rest\s+api|grpc|docker|kubernetes|terraform"
    r")\b",
    re.IGNORECASE,
)


def classify_decision_owner(
    item: RequirementItem,
    *,
    original_request: str = "",
    category_by_id: Mapping[str, str] | None = None,
    conflict_involved_ids: AbstractSet[str] = frozenset(),
) -> DecisionOwner:
    """Classify an unresolved requirement deterministically as CLIENT- or DEVELOPER-owned."""
    if item.id in conflict_involved_ids or (
        item.evidence_note and "conflict" in item.evidence_note.casefold()
    ):
        return DecisionOwner.CLIENT

    resolved_cats = category_by_id or {}
    category = resolved_cats.get(item.id)
    title_desc = f"{item.title} {item.description}".strip()
    verified_quotes = " ".join(
        q
        for q in (
            item.evidence_quote,
            *(ev.quote for ev in item.evidence_items),
        )
        if q
    )

    # Explicit verified client mention/preference or constraint on a technical choice keeps CLIENT ownership
    # (e.g., "Prefer PostgreSQL 16 or MySQL" needing client confirmation, or conflicting tech statements).
    if item.evidence_status == EvidenceStatus.VERIFIED and verified_quotes:
        quote_tech_mentions = {m.group(0).casefold() for m in _EXPLICIT_TECH_NAME_RE.finditer(verified_quotes)}
        if quote_tech_mentions:
            return DecisionOwner.CLIENT

    if original_request:
        orig_techs = {m.group(0).casefold() for m in _EXPLICIT_TECH_NAME_RE.finditer(original_request)}
        item_techs = {m.group(0).casefold() for m in _EXPLICIT_TECH_NAME_RE.finditer(title_desc)}
        if orig_techs and (orig_techs & item_techs):
            return DecisionOwner.CLIENT

    is_dev_engineering = bool(_DEVELOPER_OWNED_ENGINEERING_RE.search(title_desc))
    is_client_hosting = bool(_CLIENT_HOSTING_OR_OPS_OWNERSHIP_RE.search(title_desc))
    is_client_business = bool(_CLIENT_BUSINESS_RULE_GUARD_RE.search(title_desc))

    if is_dev_engineering and not is_client_hosting:
        return DecisionOwner.DEVELOPER

    if category in {
        "budget",
        "timeline_constraints",
        "payments",
        "delivery_fulfillment",
        "design_ux",
        "acceptance_criteria",
        "maintenance_support",
        "integrations",
    } and not is_dev_engineering:
        return DecisionOwner.CLIENT

    if is_client_business or is_client_hosting:
        return DecisionOwner.CLIENT

    return DecisionOwner.CLIENT


def evaluate_completeness(
    original_request: str,
    verified_requirements: Sequence[RequirementItem],
    category_by_id: Mapping[str, str] | None = None,
    *,
    additional_source_text: str | None = None,
) -> CompletenessOutcome:
    """Identify uncovered applicable software project dimensions as synthetic MISSING items."""
    resolved_categories = category_by_id or {}
    combined_source_text = (
        f"{original_request}\n{additional_source_text}".strip()
        if additional_source_text and additional_source_text.strip()
        else original_request
    )
    context_profile = build_project_context_profile(
        combined_source_text,
        verified_requirements,
        category_by_id=resolved_categories,
    )
    inapplicable_dims = {
        dimension.id
        for dimension in COMPLETENESS_DIMENSIONS
        if not dimension.is_applicable(combined_source_text, verified_requirements)
    }
    explicitly_excluded_dims = _explicitly_excluded_dimensions(
        combined_source_text,
        verified_requirements,
        inapplicable_dims,
    )
    base_requirements = [
        item
        for item in verified_requirements
        if not _should_prune_inapplicable_missing(
            item,
            resolved_categories,
            explicitly_excluded_dims,
            combined_source_text,
            verified_requirements,
        )
    ]
    synthetic_items: list[RequirementItem] = []
    used_ids = {item.id for item in base_requirements}
    suggested_questions: dict[str, tuple[str, str]] = {}
    dimension_assessments: list[DimensionAssessment] = []
    dimension_reasons: dict[str, str] = {}

    for dimension in COMPLETENESS_DIMENSIONS:
        if dimension.id in inapplicable_dims:
            reason = _build_dimension_context_reason(dimension, "NOT_APPLICABLE", context_profile)
            dimension_reasons[dimension.id] = reason
            dimension_assessments.append(
                DimensionAssessment(
                    dimension_id=dimension.id,
                    status="NOT_APPLICABLE",
                    context_reason=reason,
                    applicable=False,
                )
            )
            continue

        dimension_question = (
            dimension.question_builder(combined_source_text, base_requirements)
            if dimension.question_builder is not None
            else (dimension.default_question, dimension.rationale)
        )
        primary_assigned = False
        matching_reqs: list[RequirementItem] = []
        for existing in base_requirements:
            inferred_dim = infer_requirement_dimension(existing, resolved_categories)
            if inferred_dim == dimension.id:
                matching_reqs.append(existing)
            if (
                existing.status == RequirementStatus.MISSING
                and infer_requirement_subfacet(existing, resolved_categories) == dimension.id
            ):
                if dimension.id == "infrastructure_hosting":
                    existing_text = f"{existing.title} {existing.description}"
                    if _MISSING_HOSTING_OPS_TOPIC_RE.search(existing_text):
                        if re.search(
                            r"\b(?:deployment\s+ownership|owns?\s+deployment|manage(?:s|ment)?\s+(?:the\s+)?deployment)\b",
                            existing_text,
                            re.IGNORECASE,
                        ):
                            suggested_questions.setdefault(
                                existing.id,
                                (
                                    "Who should set up and manage the live website hosting and domain name (our development team, or someone on your side)?",
                                    existing.description or dimension.rationale,
                                ),
                            )
                        continue
                if not primary_assigned:
                    suggested_questions.setdefault(existing.id, dimension_question)
                    primary_assigned = True

        if dimension.is_covered(combined_source_text, base_requirements, resolved_categories):
            active_matching_reqs = [
                req
                for req in matching_reqs
                if not req.is_future_phase and not _is_scope_exclusion_applicable_to_item(req)
            ]
            if any(req.status == RequirementStatus.MISSING for req in active_matching_reqs):
                dim_status: Literal["CONFIRMED", "UNCLEAR", "MISSING", "NOT_APPLICABLE"] = "MISSING"
            elif any(req.status == RequirementStatus.UNCLEAR for req in active_matching_reqs):
                dim_status = "UNCLEAR"
            else:
                dim_status = "CONFIRMED"
            reason = _build_dimension_context_reason(dimension, dim_status, context_profile)
            dimension_reasons[dimension.id] = reason
            dimension_assessments.append(
                DimensionAssessment(
                    dimension_id=dimension.id,
                    status=dim_status,
                    context_reason=reason,
                    applicable=True,
                )
            )
            continue

        dim_status = "MISSING"
        reason = _build_dimension_context_reason(dimension, dim_status, context_profile)
        dimension_reasons[dimension.id] = reason
        dimension_assessments.append(
            DimensionAssessment(
                dimension_id=dimension.id,
                status=dim_status,
                context_reason=reason,
                applicable=True,
            )
        )

        item_id = _next_synthetic_id(dimension.id, used_ids)
        gap_title = dimension.title
        gap_description = dimension.description
        if dimension.id == "design_ux" and _is_operational_device_first_context(
            combined_source_text,
            base_requirements,
        ):
            gap_title = "Target devices and operating environment"
            gap_description = (
                "Target operator devices, terminal screen sizes, and workstation environment "
                "expectations are not specified."
            )
        synthetic_item = RequirementItem(
            id=item_id,
            title=gap_title,
            description=gap_description,
            status=RequirementStatus.MISSING,
            evidence_quote=None,
            evidence_status=EvidenceStatus.NOT_APPLICABLE,
            evidence_note=f"Identified by software project completeness check: {reason}",
        )
        synthetic_items.append(synthetic_item)
        suggested_questions[item_id] = (
            dimension_question[0],
            reason if dimension.question_builder is None else dimension_question[1],
        )

    stamped_requirements: list[RequirementItem] = []
    for req in (*base_requirements, *synthetic_items):
        if req.status == RequirementStatus.CONFIRMED:
            stamped_requirements.append(req)
        else:
            owner = classify_decision_owner(
                req,
                original_request=combined_source_text,
                category_by_id=resolved_categories,
            )
            if req.decision_owner != owner:
                stamped_requirements.append(req.model_copy(update={"decision_owner": owner}))
            else:
                stamped_requirements.append(req)

    return CompletenessOutcome(
        requirements=stamped_requirements,
        suggested_questions=suggested_questions,
        context_profile=context_profile,
        dimension_assessments=tuple(dimension_assessments),
        dimension_reasons=dimension_reasons,
    )
