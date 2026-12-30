"""Data models for the Lead Generation and CRM agent (Part H7)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

BusinessCategory = Literal[
    "school",
    "college",
    "hospital",
    "pharmacy",
    "real_estate",
    "retail",
    "hotel",
    "restaurant",
    "coaching_institute",
    "local_business",
]

OutreachChannel = Literal["email", "whatsapp"]

DEFAULT_DAILY_FIRST_CONTACT_LIMIT = 10
OPT_OUT_LINE = (
    "Reply STOP or opt out anytime and we will immediately remove you from future messages."
)


class CleanLead(BaseModel):
    """Normalised, deduplicated business lead with provenance and consent fields."""

    business_name: str
    category: BusinessCategory = "local_business"
    contact_name: str = ""
    phone: str | None = None
    email: str | None = None
    website: str | None = None
    city: str = ""
    source: str = "manual"
    consent_basis: str = "public_business_inquiry"
    whatsapp_opt_in: bool = False
    public_info: str = ""
    injection_flagged: bool = False
    merged_sources: list[str] = Field(default_factory=list)


class ImportResult(BaseModel):
    total_rows: int
    cleaned_leads: list[CleanLead]
    duplicates_removed: int
    invalid_rows: int
    injection_flagged_count: int


class QualifiedLead(BaseModel):
    lead: CleanLead
    score: float
    score_reasons: list[str]
    identified_need: str
    evidence: str


class OutreachDraft(BaseModel):
    lead_business_name: str
    channel: OutreachChannel
    recipient: str
    subject: str
    body: str
    opt_out_line: str
    source: str
    consent_basis: str
    whatsapp_opt_in: bool
    compliance_passed: bool
    compliance_issues: list[str] = Field(default_factory=list)
