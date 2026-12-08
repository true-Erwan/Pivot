import math
import re
import unicodedata
from collections import Counter
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple


PERSONAL_EMAIL_DOMAINS = {
    "gmail.com",
    "googlemail.com",
    "hotmail.com",
    "hotmail.fr",
    "outlook.com",
    "outlook.fr",
    "live.com",
    "live.fr",
    "yahoo.com",
    "yahoo.fr",
    "orange.fr",
    "wanadoo.fr",
    "free.fr",
    "sfr.fr",
    "laposte.net",
    "icloud.com",
    "me.com",
    "proton.me",
    "protonmail.com",
}

ASCII_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
UNICODE_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")

DEAL_STAGE_SCORES = {
    "qualification": (10, 0.15),
    "qualified": (10, 0.15),
    "discovery": (12, 0.20),
    "decouverte": (12, 0.20),
    "demo": (16, 0.35),
    "audit_erp": (18, 0.45),
    "proposal": (22, 0.55),
    "proposition": (22, 0.55),
    "negotiation": (27, 0.75),
    "negociation": (27, 0.75),
    "legal": (28, 0.80),
    "closing": (30, 0.85),
    "contract": (30, 0.85),
    "closed_won": (30, 1.00),
    "won": (30, 1.00),
    "gagne": (30, 1.00),
    "closed_lost": (0, 0.00),
    "lost": (0, 0.00),
    "perdu": (0, 0.00),
}

ACTIVITY_WEIGHTS = {
    "meeting": 1.0,
    "demo": 1.0,
    "call": 0.9,
    "appel": 0.9,
    "workshop": 1.0,
    "proposal_sent": 1.0,
    "email_reply": 0.8,
    "email": 0.6,
    "linkedin": 0.5,
    "note": 0.4,
}


def strip_accents(text: str) -> str:
    if not text:
        return ""
    nfkd = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def norm_str(val: Any) -> str:
    if val is None:
        return ""
    return strip_accents(str(val).strip()).lower()


def clean_phone(phone: Any) -> str:
    if phone is None:
        return ""
    return re.sub(r"\D+", "", str(phone))


def safe_float(val: Any, default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    if isinstance(val, (int, float)):
        return float(val) if not math.isnan(float(val)) else default
    cleaned = re.sub(r"[^\d.,-]", "", str(val)).replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return default


def safe_int(val: Any, default: int = 0) -> int:
    return int(round(safe_float(val, float(default))))


def parse_dt(val: Any) -> Optional[datetime]:
    if not val:
        return None
    if isinstance(val, datetime):
        return val if val.tzinfo else val.replace(tzinfo=timezone.utc)
    if isinstance(val, date):
        return datetime(val.year, val.month, val.day, tzinfo=timezone.utc)
    raw = str(val).strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    for candidate in (raw, raw.replace(" ", "T")):
        try:
            dt = datetime.fromisoformat(candidate)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(raw[:10], fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return None


def classify_tier(score: float) -> str:
    if score >= 80:
        return "A"
    if score >= 60:
        return "B"
    if score >= 40:
        return "C"
    return "D"


def inspect_email(raw_email: Any) -> Dict[str, Any]:
    email = str(raw_email or "").strip()
    flags: List[str] = []
    if not email:
        return {
            "email_clean": "",
            "email_domain": "",
            "email_status": "missing",
            "is_personal_email": False,
            "flags": ["missing_email"],
        }

    if any(ch.isspace() for ch in email):
        flags.append("email_contains_space")

    normalized_ascii = strip_accents(email).replace(" ", ".").lower()
    if any(ord(ch) > 127 for ch in email):
        flags.append("email_non_ascii_accents")

    if ASCII_EMAIL_RE.match(email):
        domain = email.split("@", 1)[1].lower()
        is_personal = domain in PERSONAL_EMAIL_DOMAINS
        if is_personal:
            flags.append("personal_email_domain")
        return {
            "email_clean": email.lower(),
            "email_domain": domain,
            "email_status": "personal" if is_personal else "valid_pro",
            "is_personal_email": is_personal,
            "flags": flags,
        }

    if UNICODE_EMAIL_RE.match(email) and ASCII_EMAIL_RE.match(normalized_ascii):
        domain = normalized_ascii.split("@", 1)[1].lower()
        is_personal = domain in PERSONAL_EMAIL_DOMAINS
        if is_personal:
            flags.append("personal_email_domain")
        return {
            "email_clean": normalized_ascii,
            "email_domain": domain,
            "email_status": "needs_normalization",
            "is_personal_email": is_personal,
            "flags": flags,
        }

    flags.append("invalid_email_syntax")
    domain = email.split("@", 1)[1].lower() if "@" in email else ""
    return {
        "email_clean": normalized_ascii if "@" in normalized_ascii and "." in domain else "",
        "email_domain": domain,
        "email_status": "invalid",
        "is_personal_email": domain in PERSONAL_EMAIL_DOMAINS,
        "flags": flags,
    }


def score_job_title(job_title: Any) -> Tuple[int, str]:
    jt = norm_str(job_title)
    if not jt:
        return 0, "unknown"

    c_level_tokens = ("cfo", "coo", "ceo", "chief financial", "chief operating", "chief procurement", "daf")
    if any(tok in jt for tok in c_level_tokens):
        return 10, "C-Level"

    if "adjoint" in jt:
        return 6, "Deputy / Group Lead"

    vp_dir_tokens = (
        "vp finance",
        "vp operations",
        "vp procurement",
        "directeur des achats",
        "director of procurement",
        "head of procurement",
        "head of strategic sourcing",
        "controlling director",
        "directeur des operations",
        "director of finance operations",
        "directeur financier",
    )
    if any(tok in jt for tok in vp_dir_tokens):
        return 8, "VP / Director / Head"

    group_lead_tokens = ("responsable achats groupe", "group procurement", "head of finance")
    if any(tok in jt for tok in group_lead_tokens):
        return 6, "Deputy / Group Lead"

    manager_tokens = ("procurement manager", "controller", "acheteur", "buyer", "manager")
    if any(tok in jt for tok in manager_tokens):
        return 4, "Manager / Specialist"

    return 2, "Other"


def score_role_in_deal(role: Any) -> int:
    r = norm_str(role)
    if "decideur" in r or "decision" in r or "economic" in r:
        return 15
    if "champion" in r or "sponsor" in r:
        return 13
    if "influenceur" in r or "influencer" in r:
        return 8
    if "utilisateur" in r or "user" in r:
        return 3
    return 0


def score_lead_source(source: Any) -> Tuple[int, bool]:
    s = norm_str(source)
    if not s:
        return 0, True
    if "recommandation" in s or "referral" in s:
        return 15, False
    if "inbound" in s or "site web" in s or "website" in s or "demo" in s:
        return 13, False
    if "evenement" in s or "event" in s or "salon" in s:
        return 10, False
    if "abm" in s or "outbound" in s or "linkedin" in s:
        return 7, False
    return 5, False


def score_arr_potential(spend_eur: float) -> int:
    if spend_eur >= 120000:
        return 25
    if spend_eur >= 100000:
        return 22
    if spend_eur >= 75000:
        return 16
    if spend_eur >= 50000:
        return 8
    return 0


def score_nb_entities(nb_entities: int) -> int:
    if nb_entities >= 10:
        return 15
    if nb_entities >= 6:
        return 12
    if nb_entities >= 3:
        return 8
    if nb_entities == 2:
        return 4
    return 0


def score_company_size(size: int) -> int:
    if size >= 5000:
        return 10
    if size >= 2000:
        return 8
    if size >= 1000:
        return 5
    if size >= 500:
        return 2
    return 0


def score_market(market: Any) -> int:
    m = norm_str(market).upper()
    if m in ("US", "USA", "UNITED STATES", "ETATS-UNIS"):
        return 5
    if m in ("FR", "FRANCE"):
        return 3
    if m:
        return 1
    return 0


def score_lead(
    row: Dict[str, Any],
    now_dt: Optional[datetime] = None,
    duplicate_flags: Optional[List[str]] = None,
    account_contact_count: int = 1,
) -> Dict[str, Any]:
    now_dt = now_dt or datetime.now(timezone.utc)
    spend = safe_float(row.get("avg_annual_spend_eur") or row.get("arr_potential") or row.get("estimated_arr"))
    nb_entities = safe_int(row.get("nb_entities") or row.get("entities_count"), 0)
    company_size = safe_int(row.get("company_size") or row.get("size"), 0)
    market_raw = str(row.get("market") or row.get("country") or "").strip().upper()

    pts_arr = score_arr_potential(spend)
    pts_entities = score_nb_entities(nb_entities)
    pts_size = score_company_size(company_size)
    pts_market = score_market(market_raw)
    icp_score = pts_arr + pts_entities + pts_size + pts_market

    pts_role = score_role_in_deal(row.get("role_in_deal") or row.get("role"))
    pts_title, seniority_band = score_job_title(row.get("job_title"))
    persona_score = pts_role + pts_title

    pts_source, missing_source = score_lead_source(row.get("lead_source") or row.get("source"))
    email_info = inspect_email(row.get("email"))
    phone_digits = clean_phone(row.get("phone"))
    has_valid_phone = len(phone_digits) >= 10

    if email_info["email_status"] == "valid_pro" and has_valid_phone:
        pts_reach = 5
    elif email_info["email_status"] in ("valid_pro", "needs_normalization") or (
        email_info["email_status"] == "personal" and has_valid_phone
    ):
        pts_reach = 3
    elif has_valid_phone:
        pts_reach = 2
    else:
        pts_reach = 0

    intent_score = pts_source + pts_reach
    raw_total = icp_score + persona_score + intent_score

    is_mono_entity_out_of_icp = nb_entities <= 1 and spend < 50000 and company_size <= 500
    lead_score = min(raw_total, 45) if is_mono_entity_out_of_icp else min(100, max(0, raw_total))

    dq_flags: List[str] = list(email_info["flags"])
    if missing_source:
        dq_flags.append("missing_lead_source")
    if not has_valid_phone:
        dq_flags.append("invalid_or_missing_phone")
    if is_mono_entity_out_of_icp:
        dq_flags.append("non_icp_mono_entity_small_spend")
    if duplicate_flags:
        dq_flags.extend(duplicate_flags)

    dq_score = 100
    if "invalid_email_syntax" in dq_flags or "missing_email" in dq_flags:
        dq_score -= 40
    if "email_non_ascii_accents" in dq_flags:
        dq_score -= 20
    if "personal_email_domain" in dq_flags:
        dq_score -= 15
    if "missing_lead_source" in dq_flags:
        dq_score -= 20
    if "invalid_or_missing_phone" in dq_flags:
        dq_score -= 15
    if any(f.startswith("duplicate_") for f in dq_flags):
        dq_score -= 30
    dq_score = max(0, dq_score)

    needs_verification = any(
        f in dq_flags
        for f in (
            "invalid_email_syntax",
            "missing_email",
            "email_non_ascii_accents",
            "personal_email_domain",
            "missing_lead_source",
            "invalid_or_missing_phone",
            "duplicate_exact_email",
            "duplicate_phone_same_company",
        )
    )

    created_dt = parse_dt(row.get("created_at"))
    first_reply_dt = parse_dt(row.get("first_response_at") or row.get("last_contacted_at"))
    speed_to_lead_urgent = False
    hours_unanswered: Optional[float] = None
    if created_dt and not first_reply_dt:
        hours_unanswered = round((now_dt - created_dt).total_seconds() / 3600.0, 2)
        if norm_str(row.get("lead_source") or row.get("source")).startswith("inbound") and hours_unanswered <= 24:
            speed_to_lead_urgent = True

    tier = classify_tier(lead_score)
    if "duplicate_exact_email" in dq_flags or "duplicate_phone_same_company" in dq_flags:
        next_action = "fusionner_doublon_avant_appel"
    elif "invalid_email_syntax" in dq_flags or "email_non_ascii_accents" in dq_flags:
        next_action = "corriger_email_et_verifier_lead"
    elif is_mono_entity_out_of_icp:
        next_action = "nurturing_auto_hors_icp"
    elif tier == "A" or speed_to_lead_urgent:
        next_action = "appeler_cette_semaine_priorite_1"
    elif tier == "B":
        next_action = "appeler_ou_sequence_abm_priorite_2"
    else:
        next_action = "enrichir_comite_achat"

    call_this_week = (
        (tier == "A" or (tier == "B" and pts_role >= 13))
        and not is_mono_entity_out_of_icp
        and "duplicate_exact_email" not in dq_flags
        and "duplicate_phone_same_company" not in dq_flags
        and has_valid_phone
    )
    if call_this_week and (tier == "A" or speed_to_lead_urgent):
        call_priority = "P1"
    elif call_this_week:
        call_priority = "P2"
    elif not is_mono_entity_out_of_icp and tier in ("B", "C") and has_valid_phone:
        call_priority = "P3"
    else:
        call_priority = "NONE"

    return {
        **row,
        "scoring_target": "leads",
        "lead_score": lead_score,
        "lead_tier": tier,
        "icp_fit_score": icp_score,
        "persona_score": persona_score,
        "intent_reach_score": intent_score,
        "seniority_band": seniority_band,
        "is_icp_pivot": not is_mono_entity_out_of_icp,
        "account_contacts_in_batch": account_contact_count,
        "data_quality_score": dq_score,
        "needs_verification": needs_verification,
        "data_quality_flags": dq_flags,
        "email_clean": email_info["email_clean"],
        "email_status": email_info["email_status"],
        "phone_clean": phone_digits,
        "speed_to_lead_urgent": speed_to_lead_urgent,
        "hours_unanswered": hours_unanswered,
        "call_this_week": call_this_week,
        "call_priority": call_priority,
        "recommended_action": next_action,
        "score_breakdown": {
            "arr_potential_pts": pts_arr,
            "nb_entities_pts": pts_entities,
            "company_size_pts": pts_size,
            "market_pts": pts_market,
            "role_in_deal_pts": pts_role,
            "job_title_pts": pts_title,
            "lead_source_pts": pts_source,
            "reachability_pts": pts_reach,
            "cap_applied_non_icp": is_mono_entity_out_of_icp,
        },
        "scored_at": now_dt.isoformat(),
    }


def score_buying_committee(contacts: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not contacts:
        return {
            "buying_committee_score": 0,
            "has_decision_maker": False,
            "has_champion": False,
            "has_influencer": False,
            "departments_covered": 0,
            "contact_count": 0,
            "is_single_threaded": True,
        }

    roles: List[str] = []
    titles: List[str] = []
    for c in contacts:
        nested = c.get("contacts") or c.get("contact") or {}
        if not isinstance(nested, dict):
            nested = {}
        roles.append(norm_str(c.get("role_in_deal") or c.get("role") or nested.get("role_in_deal") or nested.get("role")))
        titles.append(norm_str(c.get("job_title") or nested.get("job_title")))

    has_dm = any("decideur" in r or "decision" in r or "economic" in r for r in roles)
    has_champ = any("champion" in r or "sponsor" in r for r in roles)
    has_inf = any("influenceur" in r or "influencer" in r for r in roles)

    has_finance = any(any(k in t for k in ("cfo", "financ", "control", "daf")) for t in titles)
    has_procurement = any(any(k in t for k in ("achat", "procurement", "sourcing", "buyer")) for t in titles)
    has_ops = any(any(k in t for k in ("coo", "operation")) for t in titles)
    dept_count = sum([has_finance, has_procurement, has_ops])

    pts = 0
    if has_dm:
        pts += 35
    if has_champ:
        pts += 30
    if has_inf:
        pts += 15
    if dept_count >= 2:
        pts += 20
    elif dept_count == 1:
        pts += 8

    return {
        "buying_committee_score": min(100, pts),
        "has_decision_maker": has_dm,
        "has_champion": has_champ,
        "has_influencer": has_inf,
        "departments_covered": dept_count,
        "contact_count": len(contacts),
        "is_single_threaded": len(contacts) < 2,
    }


def score_company_and_entities(
    company: Dict[str, Any],
    entities: Optional[List[Dict[str, Any]]] = None,
    contacts: Optional[List[Dict[str, Any]]] = None,
    now_dt: Optional[datetime] = None,
) -> Dict[str, Any]:
    now_dt = now_dt or datetime.now(timezone.utc)
    entities = entities if entities is not None else (company.get("entities") or [])
    contacts = contacts if contacts is not None else (company.get("contacts") or [])

    spend = safe_float(company.get("avg_annual_spend_eur") or company.get("current_arr_eur") or company.get("arr"))
    nb_entities_declared = safe_int(company.get("nb_entities") or company.get("entities_count"), len(entities))
    nb_entities_total = max(nb_entities_declared, len(entities))
    company_size = safe_int(company.get("company_size") or company.get("size"), 0)
    market = company.get("market") or company.get("country") or ""

    icp_base = (
        score_arr_potential(spend)
        + score_nb_entities(nb_entities_total)
        + score_company_size(company_size)
        + score_market(market)
    )
    committee = score_buying_committee(contacts)
    committee_pts = round(committee["buying_committee_score"] * 0.30)

    erp_name = norm_str(company.get("erp") or company.get("erp_system"))
    erp_pts = 15 if any(k in erp_name for k in ("netsuite", "sap", "sage", "workday", "cegid", "oracle", "dynamics", "xero")) else (8 if erp_name else 5)

    account_score = min(100, icp_base + committee_pts + erp_pts)

    active_entities = 0
    onboarding_entities = 0
    for ent in entities:
        st = norm_str(ent.get("status") or ent.get("deployment_status"))
        if st in ("active", "live", "deployed", "production", "actif", "deploye"):
            active_entities += 1
        elif st in ("onboarding", "implementation", "in_progress", "en_cours"):
            onboarding_entities += 1

    if not entities:
        active_entities = safe_int(company.get("active_entities_count"), 0)

    undeployed_entities = max(0, nb_entities_total - active_entities)
    undeployed_ratio = (undeployed_entities / nb_entities_total) if nb_entities_total > 0 else 0.0

    signed_dt = parse_dt(company.get("signed_at") or company.get("contract_signed_at"))
    first_inv_dt = parse_dt(company.get("first_invoice_at"))
    days_to_first_invoice: Optional[int] = None
    if signed_dt and first_inv_dt:
        days_to_first_invoice = max(0, int((first_inv_dt - signed_dt).days))
    elif signed_dt and not first_inv_dt:
        days_to_first_invoice = max(0, int((now_dt - signed_dt).days))

    onboarding_risk = False
    if days_to_first_invoice is not None and not first_inv_dt and days_to_first_invoice >= 45:
        onboarding_risk = True
    elif days_to_first_invoice is not None and days_to_first_invoice >= 90:
        onboarding_risk = True

    arr_per_entity = (spend / max(1, active_entities)) if active_entities > 0 else (spend / max(1, nb_entities_total))
    est_expansion_arr = round(min(arr_per_entity * undeployed_entities, max(spend * 2.0, 250000.0)), 2) if active_entities > 0 else 0.0

    exp_pts = 0
    if active_entities > 0 and undeployed_entities > 0:
        exp_pts += min(45, round(undeployed_ratio * 50))
        exp_pts += 25 if est_expansion_arr >= 80000 else (18 if est_expansion_arr >= 40000 else 10)
        exp_pts += 15 if not onboarding_risk else 0
        exp_pts += round(committee["buying_committee_score"] * 0.15)
    expansion_score = min(100, exp_pts)

    return {
        **company,
        "scoring_target": "companies",
        "account_score": account_score,
        "account_tier": classify_tier(account_score),
        "buying_committee_score": committee["buying_committee_score"],
        "is_single_threaded": committee["is_single_threaded"],
        "nb_entities_total": nb_entities_total,
        "nb_entities_active": active_entities,
        "nb_entities_onboarding": onboarding_entities,
        "nb_entities_undeployed": undeployed_entities,
        "undeployed_entity_ratio": round(undeployed_ratio, 3),
        "days_to_first_invoice": days_to_first_invoice,
        "onboarding_at_risk": onboarding_risk,
        "expansion_score": expansion_score,
        "expansion_tier": classify_tier(expansion_score) if expansion_score > 0 else "N/A",
        "estimated_expansion_arr_eur": est_expansion_arr,
        "scored_at": now_dt.isoformat(),
    }


def score_deal_and_activities(
    deal: Dict[str, Any],
    activities: Optional[List[Dict[str, Any]]] = None,
    deal_contacts: Optional[List[Dict[str, Any]]] = None,
    now_dt: Optional[datetime] = None,
) -> Dict[str, Any]:
    now_dt = now_dt or datetime.now(timezone.utc)
    activities = activities if activities is not None else (deal.get("activities") or [])
    deal_contacts = deal_contacts if deal_contacts is not None else (deal.get("deal_contacts") or deal.get("contacts") or [])

    stage_norm = norm_str(deal.get("stage")).replace(" ", "_")
    stage_pts, base_win_prob = DEAL_STAGE_SCORES.get(stage_norm, (12, 0.25))
    is_closed = stage_norm in ("closed_won", "won", "gagne", "closed_lost", "lost", "perdu")

    amount = safe_float(deal.get("amount") or deal.get("arr_eur") or deal.get("value"))
    if amount >= 100000:
        amount_pts = 20
    elif amount >= 75000:
        amount_pts = 15
    elif amount >= 50000:
        amount_pts = 10
    elif amount > 0:
        amount_pts = 4
    else:
        amount_pts = 0

    latest_act_dt = parse_dt(deal.get("last_activity_at"))
    act_30d_score = 0.0
    for act in activities:
        adt = parse_dt(act.get("date") or act.get("activity_date") or act.get("created_at"))
        if adt:
            if latest_act_dt is None or adt > latest_act_dt:
                latest_act_dt = adt
            age_days = (now_dt - adt).total_seconds() / 86400.0
            if 0 <= age_days <= 30:
                atype = norm_str(act.get("type"))
                act_30d_score += ACTIVITY_WEIGHTS.get(atype, 0.5)

    days_since_activity: Optional[int] = None
    if latest_act_dt:
        days_since_activity = max(0, int((now_dt - latest_act_dt).total_seconds() // 86400))

    if days_since_activity is None:
        momentum_pts = 5
        sleeping_status = "no_activity_logged"
    elif days_since_activity <= 7:
        momentum_pts = 25
        sleeping_status = "active"
    elif days_since_activity <= 14:
        momentum_pts = 18
        sleeping_status = "warm"
    elif days_since_activity <= 30:
        momentum_pts = 10
        sleeping_status = "cooling"
    elif days_since_activity < 45:
        momentum_pts = 4
        sleeping_status = "at_risk_stalling"
    else:
        momentum_pts = 0
        sleeping_status = "sleeping_45d_plus"

    if act_30d_score >= 3.0 and momentum_pts < 25:
        momentum_pts = min(25, momentum_pts + 3)

    is_sleeping_deal = (not is_closed) and (days_since_activity is None or days_since_activity >= 45)
    is_at_risk_deal = (not is_closed) and (days_since_activity is not None and 15 <= days_since_activity < 45)

    committee = score_buying_committee(deal_contacts)
    committee_pts = round(committee["buying_committee_score"] * 0.15)

    close_dt = parse_dt(deal.get("close_date") or deal.get("expected_close_date"))
    year_end_dt = datetime(now_dt.year, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
    days_to_close: Optional[int] = None
    close_pts = 0
    is_close_this_year = False
    if close_dt:
        days_to_close = int((close_dt - now_dt).days)
        is_close_this_year = close_dt <= year_end_dt and days_to_close >= -14
        if 0 <= days_to_close <= 30:
            close_pts = 10
        elif 31 <= days_to_close <= 60:
            close_pts = 7
        elif days_to_close > 60:
            close_pts = 4
        else:
            close_pts = 2

    deal_health_score = 0 if stage_norm in ("closed_lost", "lost", "perdu") else min(
        100, stage_pts + amount_pts + momentum_pts + committee_pts + close_pts
    )

    health_multiplier = 0.45 + 0.70 * (deal_health_score / 100.0)
    adjusted_win_prob = 0.0 if stage_norm in ("closed_lost", "lost", "perdu") else (
        1.0 if stage_norm in ("closed_won", "won", "gagne") else round(min(0.95, max(0.05, base_win_prob * health_multiplier)), 3)
    )
    weighted_arr = round(amount * adjusted_win_prob, 2)

    signable_fin_annee = (
        (not is_closed)
        and is_close_this_year
        and not is_sleeping_deal
        and stage_pts >= 16
        and deal_health_score >= 55
    )

    if is_closed:
        action = "closed_archive"
    elif is_sleeping_deal:
        action = "relance_urgence_ou_disqualifier_45j"
    elif signable_fin_annee:
        action = "closable_fin_annee_appeler_cette_semaine"
    elif committee["is_single_threaded"]:
        action = "multithreader_comite_achat"
    elif is_at_risk_deal:
        action = "reactiver_deal_cette_semaine"
    else:
        action = "suivi_pipeline_standard"

    deal_call_this_week = signable_fin_annee or is_sleeping_deal or (deal_health_score >= 70 and not is_closed)
    if signable_fin_annee:
        deal_call_priority = "P1"
    elif is_sleeping_deal or (deal_health_score >= 70 and not is_closed):
        deal_call_priority = "P2"
    elif not is_closed:
        deal_call_priority = "P3"
    else:
        deal_call_priority = "NONE"

    return {
        **deal,
        "scoring_target": "deals",
        "deal_health_score": deal_health_score,
        "deal_tier": classify_tier(deal_health_score),
        "adjusted_win_probability": adjusted_win_prob,
        "weighted_arr_eur": weighted_arr,
        "days_since_last_activity": days_since_activity,
        "activity_intensity_30d": round(act_30d_score, 2),
        "sleeping_status": sleeping_status,
        "is_sleeping_deal": is_sleeping_deal,
        "is_at_risk_deal": is_at_risk_deal,
        "buying_committee_score": committee["buying_committee_score"],
        "is_single_threaded": committee["is_single_threaded"],
        "days_to_close": days_to_close,
        "signable_fin_annee": signable_fin_annee,
        "call_this_week": deal_call_this_week,
        "call_priority": deal_call_priority,
        "recommended_action": action,
        "score_breakdown": {
            "stage_pts": stage_pts,
            "amount_pts": amount_pts,
            "momentum_pts": momentum_pts,
            "committee_pts": committee_pts,
            "close_window_pts": close_pts,
        },
        "scored_at": now_dt.isoformat(),
    }


def detect_table_type(row: Dict[str, Any]) -> str:
    explicit = norm_str(row.get("_table") or row.get("table") or row.get("scoring_target"))
    if explicit in ("leads", "leads_raw", "lead"):
        return "leads"
    if explicit in ("deals", "deal", "v_deals", "v_deals_qui_dorment", "v_signable_fin_annee"):
        return "deals"
    if explicit in ("companies", "company", "entities", "v_potentiel_extension", "v_onboarding_clients"):
        return "companies"
    if "stage" in row and ("amount" in row or "close_date" in row):
        return "deals"
    if "active_entities_count" in row or "entities" in row or "signed_at" in row or "first_invoice_at" in row:
        return "companies"
    return "leads"


def score_batch(records: List[Dict[str, Any]], now_dt: Optional[datetime] = None) -> List[Dict[str, Any]]:
    now_dt = now_dt or datetime.now(timezone.utc)
    if not records:
        return []

    email_seen: Dict[str, int] = {}
    phone_comp_seen: Dict[Tuple[str, str], int] = {}
    company_lead_counts = Counter(
        norm_str(r.get("company") or r.get("company_name"))
        for r in records
        if detect_table_type(r) == "leads" and (r.get("company") or r.get("company_name"))
    )

    results: List[Dict[str, Any]] = []
    for idx, row in enumerate(records):
        ttype = detect_table_type(row)
        if ttype == "deals":
            results.append(score_deal_and_activities(row, now_dt=now_dt))
        elif ttype == "companies":
            results.append(score_company_and_entities(row, now_dt=now_dt))
        else:
            dup_flags: List[str] = []
            email_clean = inspect_email(row.get("email"))["email_clean"]
            phone_digits = clean_phone(row.get("phone"))
            comp_norm = norm_str(row.get("company") or row.get("company_name"))

            if email_clean:
                if email_clean in email_seen:
                    dup_flags.append("duplicate_exact_email")
                else:
                    email_seen[email_clean] = idx

            if phone_digits and comp_norm:
                pk = (phone_digits, comp_norm)
                if pk in phone_comp_seen and "duplicate_exact_email" not in dup_flags:
                    dup_flags.append("duplicate_phone_same_company")
                elif pk not in phone_comp_seen:
                    phone_comp_seen[pk] = idx

            results.append(
                score_lead(
                    row,
                    now_dt=now_dt,
                    duplicate_flags=dup_flags,
                    account_contact_count=company_lead_counts.get(comp_norm, 1),
                )
            )
    return results


def extract_n8n_json(item: Any) -> Dict[str, Any]:
    if hasattr(item, "to_py"):
        item = item.to_py()
    if isinstance(item, dict):
        payload = item.get("json", item)
        if hasattr(payload, "to_py"):
            payload = payload.to_py()
        return payload if isinstance(payload, dict) else {}
    if hasattr(item, "json"):
        payload = item.json
        if hasattr(payload, "to_py"):
            payload = payload.to_py()
        return payload if isinstance(payload, dict) else {}
    return {}


def run_n8n(items: List[Any]) -> List[Dict[str, Any]]:
    raw_rows = [extract_n8n_json(it) for it in items]
    scored = score_batch(raw_rows)
    return [{"json": rec} for rec in scored]


_env = {**globals(), **locals()}
if "_input" in _env and _env["_input"] is not None:
    _incoming = _env["_input"].all()
elif "_items" in _env and _env["_items"] is not None:
    _incoming = _env["_items"]
else:
    _incoming = []
return run_n8n(_incoming)
