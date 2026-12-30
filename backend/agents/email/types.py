"""Typed models for the Email Management agent (Part H8)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

EmailCategory = Literal[
    "job_alert",
    "client_inquiry",
    "interview",
    "invoice_payment",
    "followup_reply",
    "bounce",
    "opt_out",
    "newsletter",
    "spam_phishing",
    "general",
]

FollowUpStatus = Literal[
    "SCHEDULED",
    "STOPPED_REPLIED",
    "STOPPED_BOUNCED",
    "STOPPED_OPT_OUT",
]


class EmailMessage(BaseModel):
    message_id: str
    thread_id: str
    sender: str
    recipient: str
    subject: str
    body: str
    received_at: str = ""
    attachments: list[str] = Field(default_factory=list)


class ClassifiedEmail(BaseModel):
    message_id: str
    thread_id: str
    sender: str
    subject: str
    category: EmailCategory
    confidence: float
    needs_reply: bool
    summary: str
    injection_detected: bool = False
    matched_injection_signals: list[str] = Field(default_factory=list)
    stop_followups: bool = False
    stop_reason: str = ""
    extracted_job_alert: dict[str, Any] | None = None


class ThreadSummary(BaseModel):
    thread_id: str
    subject: str
    message_count: int
    participants: list[str]
    latest_category: EmailCategory
    summary: str
    injection_detected: bool = False
    followups_stopped: bool = False
    stop_reason: str = ""


class EmailDraft(BaseModel):
    message_id: str
    thread_id: str
    to: str
    subject: str
    body: str
    attachments: list[str] = Field(default_factory=list)
    requires_approval: bool = True


class FollowUpItem(BaseModel):
    thread_id: str
    recipient: str
    due_at: str
    status: FollowUpStatus = "SCHEDULED"
    reason: str = ""
