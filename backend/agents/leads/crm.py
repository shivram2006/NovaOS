"""Database-backed CRM helpers, suppression list, and ledger integration (Part H7)."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.actions.ledger import prepare_external_action
from backend.agents.leads.engine import normalize_email, normalize_phone
from backend.agents.leads.types import OutreachChannel, OutreachDraft, QualifiedLead
from backend.core.errors import LedgerError
from backend.database.models import Company, Contact, ExternalAction, Outreach, SuppressionEntry
from backend.database.session import utcnow
from backend.security.audit import record_audit


def _normalize_suppression_value(channel: str, value: str) -> str:
    if channel == "whatsapp":
        phone = normalize_phone(value)
        return (phone or value.strip()).lower()
    if channel == "email":
        email = normalize_email(value)
        return email or value.strip().lower()
    return value.strip().lower()


def add_suppression(
    db: Session,
    *,
    channel: str,
    value: str,
    reason: str = "opt_out",
    actor: str = "operator",
) -> SuppressionEntry:
    """Add a normalised opt-out entry to `suppression_list` and audit it."""
    norm_channel = channel.strip().lower()
    norm_value = _normalize_suppression_value(norm_channel, value)
    existing = db.scalar(
        select(SuppressionEntry).where(
            SuppressionEntry.channel == norm_channel,
            SuppressionEntry.value == norm_value,
        )
    )
    if existing is not None:
        return existing

    entry = SuppressionEntry(
        channel=norm_channel,
        value=norm_value,
        reason=reason,
    )
    db.add(entry)
    db.flush()

    # Cancel any unsent draft outreach targeting this suppressed contact.
    if norm_channel == "email":
        contacts = db.scalars(select(Contact).where(Contact.email == norm_value)).all()
    elif norm_channel == "whatsapp":
        contacts = db.scalars(select(Contact).where(Contact.phone == norm_value.upper())).all()
        if not contacts:
            contacts = [
                c
                for c in db.scalars(select(Contact)).all()
                if c.phone and c.phone.strip().lower() == norm_value
            ]
    else:
        contacts = []

    for contact in contacts:
        drafts = db.scalars(
            select(Outreach).where(
                Outreach.contact_id == contact.id,
                Outreach.channel == norm_channel,
                Outreach.status.in_(["DRAFT", "AWAITING_APPROVAL"]),
            )
        ).all()
        for d in drafts:
            d.status = "SUPPRESSED"

    record_audit(
        db,
        category="suppression",
        action="suppression_added",
        actor=actor,
        target_type="suppression_entry",
        target_id=entry.id,
        details={"channel": norm_channel, "value": norm_value, "reason": reason},
    )
    return entry


def get_suppressed_set(db: Session, channel: str | None = None) -> set[str]:
    stmt = select(SuppressionEntry)
    if channel is not None:
        stmt = stmt.where(SuppressionEntry.channel == channel.strip().lower())
    return {entry.value.strip().lower() for entry in db.scalars(stmt).all()}


def count_first_contacts_today(db: Session, *, tz_name: str = "Asia/Kolkata") -> int:
    """Count outreach drafts/sends created today in the operator timezone."""
    tz = ZoneInfo(tz_name)
    today_local = datetime.now(tz).date()
    rows = db.scalars(
        select(Outreach).where(
            Outreach.status.in_(["DRAFT", "AWAITING_APPROVAL", "SENT", "CONFIRMED"])
        )
    ).all()
    count = 0
    for row in rows:
        created = row.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=ZoneInfo("UTC"))
        if created.astimezone(tz).date() == today_local:
            count += 1
    return count


def persist_leads_to_crm(
    db: Session,
    qualified_leads: list[QualifiedLead],
    drafts: list[OutreachDraft],
) -> list[tuple[Contact, Outreach]]:
    """Persist qualified companies, contacts, and compliant outreach drafts to the CRM DB."""
    draft_by_name = {d.lead_business_name: d for d in drafts}
    persisted: list[tuple[Contact, Outreach]] = []

    for q in qualified_leads:
        lead = q.lead
        company = db.scalar(select(Company).where(Company.name == lead.business_name))
        if company is None:
            company = Company(
                name=lead.business_name,
                category=lead.category,
                website=lead.website,
                details_json={"city": lead.city, "merged_sources": lead.merged_sources},
            )
            db.add(company)
            db.flush()

        contact: Contact | None = None
        if lead.email:
            contact = db.scalar(select(Contact).where(Contact.email == lead.email))
        if contact is None and lead.phone:
            contact = db.scalar(select(Contact).where(Contact.phone == lead.phone))
        if contact is None:
            contact = Contact(
                company_id=company.id,
                name=lead.contact_name or lead.business_name,
                email=lead.email,
                phone=lead.phone,
                source=lead.source,
                consent_basis=lead.consent_basis,
                whatsapp_opt_in=lead.whatsapp_opt_in,
                details_json={
                    "score": q.score,
                    "score_reasons": q.score_reasons,
                    "identified_need": q.identified_need,
                    "evidence": q.evidence,
                    "city": lead.city,
                },
            )
            db.add(contact)
            db.flush()

        draft = draft_by_name.get(lead.business_name)
        if draft is not None:
            outreach = Outreach(
                contact_id=contact.id,
                channel=draft.channel,
                status="DRAFT",
                body=draft.body,
                created_at=utcnow(),
            )
            db.add(outreach)
            db.flush()
            persisted.append((contact, outreach))

    return persisted


def prepare_outreach_send_action(
    db: Session,
    *,
    task_id: str,
    contact: Contact,
    outreach: Outreach,
    approval_id: str,
    channel: OutreachChannel,
    actor: str = "operator",
) -> ExternalAction:
    """Prepare a ledger-tracked outreach send action (checks WhatsApp opt-in first)."""
    if channel == "whatsapp":
        if not contact.whatsapp_opt_in:
            raise LedgerError(
                f"WhatsApp outreach blocked for '{contact.name}': no recorded opt-in."
            )
        target = normalize_phone(contact.phone) or ""
        action_type = "outreach_whatsapp"
    else:
        target = normalize_email(contact.email) or ""
        action_type = "outreach_email"

    if not target:
        raise LedgerError(f"Missing valid {channel} target for contact '{contact.name}'.")

    return prepare_external_action(
        db,
        task_id=task_id,
        action_type=action_type,
        target=target,
        payload={
            "outreach_id": outreach.id,
            "contact_id": contact.id,
            "channel": channel,
            "recipient": target,
            "body": outreach.body,
        },
        approval_id=approval_id,
        actor=actor,
    )
