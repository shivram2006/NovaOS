"""Lead import, cleaning, phone normalisation, deduplication, scoring & drafts (Part H7)."""

from __future__ import annotations

import csv
import io
import re
from typing import Any

from openpyxl import load_workbook

from backend.agents.leads.types import (
    DEFAULT_DAILY_FIRST_CONTACT_LIMIT,
    OPT_OUT_LINE,
    BusinessCategory,
    CleanLead,
    ImportResult,
    OutreachChannel,
    OutreachDraft,
    QualifiedLead,
)
from backend.security.untrusted import scan_for_injection

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_BAD_VALUES = frozenset({"", "none", "null", "n/a", "na", "nil", "-", "unknown"})

_CATEGORY_ALIASES: list[tuple[BusinessCategory, tuple[str, ...]]] = [
    (
        "coaching_institute",
        ("coaching", "tuition", "academy", "classes", "institute", "neet", "jee"),
    ),
    ("school", ("school", "vidyalaya", "public school", "convent", "high school")),
    ("college", ("college", "university", "polytechnic", "campus")),
    ("hospital", ("hospital", "clinic", "nursing home", "healthcare", "dental", "diagnostic")),
    ("pharmacy", ("pharmacy", "chemist", "medical store", "pharma", "medicine")),
    ("real_estate", ("real estate", "realtor", "property", "builder", "developers", "housing")),
    ("hotel", ("hotel", "resort", "lodge", "guest house", "homestay", "inn")),
    ("restaurant", ("restaurant", "cafe", "dhaba", "bakery", "bistro", "kitchen", "catering")),
    ("retail", ("retail", "mart", "store", "shop", "boutique", "supermarket", "garment")),
]


def _clean_str(val: Any) -> str:
    if val is None:
        return ""
    text = str(val).strip()
    return "" if text.lower() in _BAD_VALUES else re.sub(r"\s+", " ", text)


def _parse_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    text = _clean_str(val).lower()
    return text in {"true", "1", "yes", "y", "opted_in", "opt_in"}


def normalize_phone(raw: Any, default_country_code: str = "+91") -> str | None:
    """Normalise messy phone strings to E.164-like canonical format (`+91XXXXXXXXXX`)."""
    text = _clean_str(raw)
    if not text:
        return None
    has_plus = text.startswith("+")
    digits = re.sub(r"\D", "", text)
    if not digits:
        return None
    if digits.startswith("00"):
        digits = digits[2:]
        has_plus = True
    if not has_plus and len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10 and not has_plus:
        return f"{default_country_code}{digits}"
    if len(digits) == 12 and digits.startswith("91"):
        return f"+{digits}"
    if 10 <= len(digits) <= 15:
        return f"+{digits}"
    return None


def normalize_email(raw: Any) -> str | None:
    """Normalise and validate a basic email address; return `None` for junk values."""
    text = _clean_str(raw).lower()
    if not text or not _EMAIL_RE.match(text):
        return None
    return text


def classify_category(raw_category: Any, business_name: str) -> BusinessCategory:
    """Map raw category or business name into one of the 10 H7 categories."""
    combined = f"{_clean_str(raw_category)} {business_name}".lower()
    for canonical, keywords in _CATEGORY_ALIASES:
        if any(kw in combined for kw in keywords):
            return canonical
    return "local_business"


def _row_get(row: dict[str, Any], *keys: str) -> Any:
    lowered = {str(k).strip().lower().replace(" ", "_"): v for k, v in row.items()}
    for key in keys:
        if key in lowered and lowered[key] is not None:
            return lowered[key]
    return None


def parse_csv_rows(csv_text: str) -> list[dict[str, Any]]:
    """Parse messy CSV text (handles UTF-8 BOM and whitespace headers)."""
    cleaned = csv_text.lstrip("\ufeff")
    reader = csv.DictReader(io.StringIO(cleaned))
    rows: list[dict[str, Any]] = []
    for raw in reader:
        normalized = {str(k).strip(): v for k, v in raw.items() if k is not None}
        rows.append(normalized)
    return rows


def parse_excel_rows(xlsx_bytes: bytes) -> list[dict[str, Any]]:
    """Parse the first worksheet of an Excel `.xlsx` file into row dicts."""
    wb = load_workbook(io.BytesIO(xlsx_bytes), read_only=True, data_only=True)
    try:
        ws = wb.active
        if ws is None:
            return []
        values = list(ws.iter_rows(values_only=True))
        if not values:
            return []
        headers = [str(h or "").strip() for h in values[0]]
        rows: list[dict[str, Any]] = []
        for data_row in values[1:]:
            row_dict = {
                headers[i]: data_row[i]
                for i in range(min(len(headers), len(data_row)))
                if headers[i]
            }
            rows.append(row_dict)
        return rows
    finally:
        wb.close()


def _name_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", name.lower())


def clean_and_deduplicate_leads(rows: list[dict[str, Any]]) -> ImportResult:
    """Clean, normalise phones/emails, scan untrusted text (G2), and deduplicate rows."""
    cleaned: list[CleanLead] = []
    phone_index: dict[str, int] = {}
    email_index: dict[str, int] = {}
    name_city_index: dict[tuple[str, str], int] = {}
    duplicates = 0
    invalid = 0
    injection_count = 0

    for row in rows:
        name = _clean_str(_row_get(row, "business_name", "company", "name", "business"))
        phone = normalize_phone(_row_get(row, "phone", "mobile", "contact_phone", "tel"))
        email = normalize_email(_row_get(row, "email", "contact_email", "mail"))
        if not name or (phone is None and email is None):
            invalid += 1
            continue

        contact_name = _clean_str(_row_get(row, "contact_name", "owner", "person"))
        website = _clean_str(_row_get(row, "website", "url", "site")) or None
        city = _clean_str(_row_get(row, "city", "location", "town"))
        source = _clean_str(_row_get(row, "source", "origin")) or "manual_import"
        consent = (
            _clean_str(_row_get(row, "consent_basis", "consent", "legal_basis"))
            or "public_business_listing"
        )
        opt_in = _parse_bool(_row_get(row, "whatsapp_opt_in", "wa_opt_in", "opt_in"))
        public_info = _clean_str(_row_get(row, "public_info", "notes", "evidence", "description"))
        raw_cat = _row_get(row, "category", "type", "industry")
        category = classify_category(raw_cat, name)

        inj_hits = scan_for_injection(f"{name} {public_info}")
        inj_flag = len(inj_hits) > 0
        if inj_flag:
            injection_count += 1
            public_info = "[FLAGGED_UNTRUSTED_TEXT_REMOVED]"

        nkey = (_name_key(name), city.lower())
        match_idx: int | None = None
        if phone and phone in phone_index:
            match_idx = phone_index[phone]
        elif email and email in email_index:
            match_idx = email_index[email]
        elif nkey[0] and nkey in name_city_index:
            match_idx = name_city_index[nkey]

        if match_idx is not None:
            duplicates += 1
            existing = cleaned[match_idx]
            if not existing.phone and phone:
                existing.phone = phone
                phone_index[phone] = match_idx
            if not existing.email and email:
                existing.email = email
                email_index[email] = match_idx
            if not existing.contact_name and contact_name:
                existing.contact_name = contact_name
            if not existing.website and website:
                existing.website = website
            if not existing.city and city:
                existing.city = city
            if not existing.public_info and public_info and not inj_flag:
                existing.public_info = public_info
            if opt_in:
                existing.whatsapp_opt_in = True
            if inj_flag:
                existing.injection_flagged = True
            if source not in existing.merged_sources:
                existing.merged_sources.append(source)
            continue

        lead = CleanLead(
            business_name=name,
            category=category,
            contact_name=contact_name,
            phone=phone,
            email=email,
            website=website,
            city=city,
            source=source,
            consent_basis=consent,
            whatsapp_opt_in=opt_in,
            public_info=public_info,
            injection_flagged=inj_flag,
            merged_sources=[source],
        )
        idx = len(cleaned)
        cleaned.append(lead)
        if phone:
            phone_index[phone] = idx
        if email:
            email_index[email] = idx
        if nkey[0]:
            name_city_index[nkey] = idx

    return ImportResult(
        total_rows=len(rows),
        cleaned_leads=cleaned,
        duplicates_removed=duplicates,
        invalid_rows=invalid,
        injection_flagged_count=injection_count,
    )


def research_need_and_score(lead: CleanLead) -> QualifiedLead:
    """Derive a specific, evidence-backed need and transparent score from public info."""
    score = 20.0
    reasons: list[str] = ["Verified business identity present (+20)"]

    if lead.email and lead.phone:
        score += 20.0
        reasons.append("Both email and normalised phone available (+20)")
    elif lead.email or lead.phone:
        score += 12.0
        reasons.append("One verified contact channel available (+12)")

    info_lower = lead.public_info.lower()
    if lead.injection_flagged:
        need = "Manual review required (untrusted text flagged for prompt injection)"
        evidence = "Flagged by untrusted-content scanner (G2); instructions stripped."
        score -= 15.0
        reasons.append("Injection attempt flagged in public text (-15)")
    elif not lead.website:
        need = f"Build a mobile-friendly website and local SEO presence for {lead.category}"
        evidence = (
            f"Source ({lead.source}): no website listed for {lead.business_name}"
            + (f" — {lead.public_info}" if lead.public_info else "")
        )
        score += 25.0
        reasons.append("Clear digital gap: missing official website (+25)")
    elif lead.website.startswith("http://"):
        need = "Upgrade insecure HTTP site to HTTPS and refresh mobile conversion flow"
        evidence = f"Website {lead.website} uses unencrypted HTTP (source: {lead.source})"
        score += 22.0
        reasons.append("Clear technical gap: non-HTTPS website (+22)")
    elif any(k in info_lower for k in ("no online", "manual", "outdated", "slow", "no booking")):
        need = f"Automate online inquiries/booking for {lead.business_name}"
        evidence = f"Public note ({lead.source}): {lead.public_info}"
        score += 25.0
        reasons.append("Specific public need signal found (+25)")
    else:
        need = f"Improve local search visibility and inquiry conversion for {lead.business_name}"
        evidence = (
            f"Public site {lead.website} (source: {lead.source})"
            + (f"; {lead.public_info}" if lead.public_info else "")
        )
        score += 12.0
        reasons.append("Website present; standard optimisation opportunity (+12)")

    if lead.public_info and not lead.injection_flagged:
        score += 15.0
        reasons.append("Supporting public evidence text recorded (+15)")

    if lead.consent_basis and lead.consent_basis != "unknown":
        score += 10.0
        reasons.append(f"Legal/consent basis recorded: {lead.consent_basis} (+10)")

    if lead.whatsapp_opt_in:
        score += 10.0
        reasons.append("Explicit WhatsApp opt-in recorded (+10)")

    return QualifiedLead(
        lead=lead,
        score=max(0.0, min(100.0, round(score, 1))),
        score_reasons=reasons,
        identified_need=need,
        evidence=evidence,
    )


def validate_outreach_draft(draft: OutreachDraft) -> tuple[bool, list[str]]:
    """Enforce H7 compliance: opt-out line, source, WhatsApp opt-in, no injection."""
    issues: list[str] = []
    if not draft.recipient.strip():
        issues.append("Recipient is missing.")
    if not draft.opt_out_line.strip() or draft.opt_out_line not in draft.body:
        issues.append("Mandatory opt-out line is missing from draft body.")
    if "opt out" not in draft.body.lower() and "stop" not in draft.body.lower():
        issues.append("Draft body must clearly mention how to opt out.")
    if not draft.source.strip():
        issues.append("Lead source must be recorded.")
    if not draft.consent_basis.strip():
        issues.append("Consent or legal basis must be recorded.")
    if draft.channel == "whatsapp" and not draft.whatsapp_opt_in:
        issues.append("WhatsApp outreach forbidden without recorded whatsapp_opt_in=True.")
    if scan_for_injection(draft.body):
        issues.append("Draft body contains unsafe prompt-injection patterns.")
    return len(issues) == 0, issues


def qualify_and_draft_outreach(
    leads: list[CleanLead],
    *,
    daily_limit: int = DEFAULT_DAILY_FIRST_CONTACT_LIMIT,
    already_contacted_today: int = 0,
    suppressed_values: set[str] | None = None,
    channel: OutreachChannel = "email",
    sender_name: str = "NOVAOS Operator",
) -> tuple[list[QualifiedLead], list[OutreachDraft], list[str]]:
    """Score leads, enforce suppression & daily cap, and build compliant first-contact drafts."""
    suppressed = {v.strip().lower() for v in (suppressed_values or set())}
    suppressed_phones = {p for v in suppressed if (p := normalize_phone(v)) is not None}
    remaining = max(0, daily_limit - already_contacted_today)

    scored = [research_need_and_score(lead) for lead in leads]
    scored.sort(key=lambda q: (-q.score, q.lead.business_name.lower()))

    selected: list[QualifiedLead] = []
    drafts: list[OutreachDraft] = []
    skipped: list[str] = []

    for q in scored:
        lead = q.lead
        if len(selected) >= remaining:
            skipped.append(
                f"{lead.business_name}: daily first-contact cap ({daily_limit}) reached."
            )
            continue

        if lead.injection_flagged:
            skipped.append(f"{lead.business_name}: flagged for prompt injection; manual review.")
            continue

        email_norm = lead.email.strip().lower() if lead.email else ""
        phone_norm = normalize_phone(lead.phone) if lead.phone else None
        if (email_norm and email_norm in suppressed) or (
            phone_norm and (phone_norm.lower() in suppressed or phone_norm in suppressed_phones)
        ):
            skipped.append(f"{lead.business_name}: on suppression list (opted out).")
            continue

        if channel == "whatsapp":
            if not lead.whatsapp_opt_in:
                skipped.append(f"{lead.business_name}: WhatsApp skipped (no recorded opt-in).")
                continue
            if not phone_norm:
                skipped.append(f"{lead.business_name}: WhatsApp skipped (no valid phone).")
                continue
            recipient = phone_norm
        else:
            if not email_norm:
                skipped.append(f"{lead.business_name}: Email skipped (no valid email).")
                continue
            recipient = email_norm

        greeting = (
            f"Hello {lead.contact_name},"
            if lead.contact_name
            else f"Hello {lead.business_name} team,"
        )
        subject = f"Quick idea for {lead.business_name}"
        body = (
            f"{greeting}\n\n"
            f"While reviewing public information for {lead.business_name} "
            f"({q.evidence}), I noticed an opportunity: {q.identified_need}.\n\n"
            f"I help {lead.category.replace('_', ' ')} businesses fix this quickly with "
            f"practical, transparent execution. Would you like a short 2-minute summary "
            f"tailored to {lead.business_name}?\n\n"
            f"Best,\n{sender_name}\n\n{OPT_OUT_LINE}"
        )
        draft = OutreachDraft(
            lead_business_name=lead.business_name,
            channel=channel,
            recipient=recipient,
            subject=subject,
            body=body,
            opt_out_line=OPT_OUT_LINE,
            source=lead.source,
            consent_basis=lead.consent_basis,
            whatsapp_opt_in=lead.whatsapp_opt_in,
            compliance_passed=False,
        )
        ok, issues = validate_outreach_draft(draft)
        draft.compliance_passed = ok
        draft.compliance_issues = issues
        selected.append(q)
        drafts.append(draft)

    return selected, drafts, skipped
