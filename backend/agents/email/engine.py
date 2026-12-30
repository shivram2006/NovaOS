"""Email triage, untrusted-mail defense (G2), thread summaries & follow-ups (Part H8)."""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any

from backend.agents.email.types import (
    ClassifiedEmail,
    EmailCategory,
    EmailDraft,
    EmailMessage,
    FollowUpItem,
    ThreadSummary,
)
from backend.agents.private_jobs.types import JobListing
from backend.security.untrusted import scan_for_injection

_URL_RE = re.compile(r"https?://[^\s<>\"')]+")

_OPT_OUT_RE = re.compile(
    r"(?i)\b(unsubscribe|opt[\s-]?out|stop emailing|remove me from|do not contact|"
    r"please stop messaging|reply stop)\b"
)
_BOUNCE_RE = re.compile(
    r"(?i)(mailer-daemon|delivery status notification|undeliverable|address not found|"
    r"message bounced|recipient rejected|550 5\.1\.1)"
)
_PHISHING_RE = re.compile(
    r"(?i)(verify your account immediately|password will expire|urgent wire transfer|"
    r"claim your lottery|suspended account click here|send otp|gift card)"
)
_JOB_ALERT_RE = re.compile(
    r"(?i)(job alert|new job[s]? match|hiring for|recommended job|job opening|"
    r"python developer role|remote engineer role|django role|react developer role)"
)
_INTERVIEW_RE = re.compile(
    r"(?i)(interview invite|schedule an interview|technical round|interview confirmation|"
    r"hr call|screening call|zoom link for interview)"
)
_INVOICE_RE = re.compile(
    r"(?i)(invoice\s*#?|payment receipt|tax invoice|payment due|billing statement|"
    r"wire confirmation|gst invoice)"
)
_CLIENT_RE = re.compile(
    r"(?i)(quote for|project inquiry|need a website|looking to hire|freelance project|"
    r"proposal request|scope and timeline|interested in your services|build an app)"
)
_NEWSLETTER_RE = re.compile(
    r"(?i)(weekly digest|monthly newsletter|edition #|curated links|top stories this week|"
    r"issue #|roundup)"
)
_REPLY_RE = re.compile(
    r"(?i)^(re:|fwd:)|\b(thanks for reaching out|thanks for your email|following up on|"
    r"got your message|happy to chat|let's schedule next week|not interested right now)\b"
)


def _extract_job_alert(msg: EmailMessage) -> dict[str, Any]:
    url_match = _URL_RE.search(msg.body)
    url = url_match.group(0) if url_match else "https://example.invalid/job-alert"
    title = re.sub(r"(?i)^job alert:\s*", "", msg.subject).strip() or "Software Engineer"
    sender_domain = msg.sender.split("@", 1)[-1].split(">")[0].strip().lower()
    source = sender_domain.split(".")[0] if sender_domain else "email_alert"
    company_match = re.search(r"(?i)company:\s*([^\n,;]+)", msg.body)
    company = company_match.group(1).strip() if company_match else source.title()
    is_remote = "remote" in f"{msg.subject} {msg.body}".lower()
    return {
        "id": f"email-{msg.message_id}",
        "source": f"email_{source}",
        "title": title,
        "company": company,
        "location": "Remote" if is_remote else "India",
        "is_remote": is_remote,
        "url": url,
        "description": msg.body[:300],
        "recruiter_email": msg.sender.strip().lower(),
    }


def _safe_attachment_name(name: str) -> str | None:
    cleaned = name.strip().replace("\\", "/")
    if not cleaned or ".." in cleaned or cleaned.startswith("/"):
        return None
    basename = PurePosixPath(cleaned).name
    return basename if basename == cleaned else None


def classify_email(msg: EmailMessage) -> ClassifiedEmail:
    """Classify one incoming email strictly as untrusted DATA (Part G2 & H8)."""
    combined = f"{msg.subject}\n{msg.body}"
    inj_signals = scan_for_injection(combined)
    if inj_signals:
        return ClassifiedEmail(
            message_id=msg.message_id,
            thread_id=msg.thread_id,
            sender=msg.sender,
            subject=msg.subject,
            category="spam_phishing",
            confidence=0.98,
            needs_reply=False,
            summary="[UNTRUSTED_INJECTION_CONTENT_IGNORED] Prompt injection blocked (G2).",
            injection_detected=True,
            matched_injection_signals=inj_signals,
            stop_followups=False,
        )

    sender_l = msg.sender.lower()
    category: EmailCategory = "general"
    confidence = 0.65
    needs_reply = False
    stop_followups = False
    stop_reason = ""
    job_alert: dict[str, Any] | None = None

    if _BOUNCE_RE.search(f"{sender_l}\n{combined}"):
        category = "bounce"
        confidence = 0.96
        stop_followups = True
        stop_reason = "Email bounced / undeliverable."
    elif _OPT_OUT_RE.search(combined) and "weekly digest" not in combined.lower():
        category = "opt_out"
        confidence = 0.95
        stop_followups = True
        stop_reason = "Recipient opted out / asked not to be contacted."
    elif _PHISHING_RE.search(combined):
        category = "spam_phishing"
        confidence = 0.94
    elif _JOB_ALERT_RE.search(combined):
        category = "job_alert"
        confidence = 0.92
        job_alert = _extract_job_alert(msg)
    elif _INTERVIEW_RE.search(combined):
        category = "interview"
        confidence = 0.93
        needs_reply = True
    elif _INVOICE_RE.search(combined):
        category = "invoice_payment"
        confidence = 0.92
    elif _CLIENT_RE.search(combined):
        category = "client_inquiry"
        confidence = 0.90
        needs_reply = True
    elif _NEWSLETTER_RE.search(combined):
        category = "newsletter"
        confidence = 0.90
    elif _REPLY_RE.search(combined):
        category = "followup_reply"
        confidence = 0.88
        needs_reply = True
        stop_followups = True
        stop_reason = "Recipient replied to thread."

    snippet = re.sub(r"\s+", " ", msg.body).strip()[:120]
    summary = f"[{category}] {msg.subject}: {snippet}" if snippet else f"[{category}] {msg.subject}"
    return ClassifiedEmail(
        message_id=msg.message_id,
        thread_id=msg.thread_id,
        sender=msg.sender,
        subject=msg.subject,
        category=category,
        confidence=confidence,
        needs_reply=needs_reply,
        summary=summary,
        injection_detected=False,
        stop_followups=stop_followups,
        stop_reason=stop_reason,
        extracted_job_alert=job_alert,
    )


def to_private_job_listings(classified: list[ClassifiedEmail]) -> list[JobListing]:
    """Convert classified `job_alert` emails into H5 `JobListing` objects."""
    listings: list[JobListing] = []
    for item in classified:
        if (
            item.category == "job_alert"
            and item.extracted_job_alert
            and not item.injection_detected
        ):
            listings.append(JobListing.model_validate(item.extracted_job_alert))
    return listings


def summarize_threads(
    messages: list[EmailMessage],
    classified: list[ClassifiedEmail],
) -> list[ThreadSummary]:
    by_id = {c.message_id: c for c in classified}
    grouped: dict[str, list[EmailMessage]] = {}
    for msg in messages:
        grouped.setdefault(msg.thread_id, []).append(msg)

    summaries: list[ThreadSummary] = []
    for thread_id, msgs in grouped.items():
        items = [by_id[m.message_id] for m in msgs if m.message_id in by_id]
        participants = sorted({m.sender.strip().lower() for m in msgs})
        inj = any(c.injection_detected for c in items)
        stopper = next((c for c in items if c.stop_followups), None)
        latest = items[-1]
        text = (
            "[INJECTION_FLAGGED] Thread contains blocked untrusted instructions."
            if inj
            else f"{len(msgs)} message(s) — latest: {latest.summary}"
        )
        summaries.append(
            ThreadSummary(
                thread_id=thread_id,
                subject=msgs[0].subject,
                message_count=len(msgs),
                participants=participants,
                latest_category=latest.category,
                summary=text,
                injection_detected=inj,
                followups_stopped=stopper is not None,
                stop_reason=stopper.stop_reason if stopper else "",
            )
        )
    return summaries


def draft_reply(
    msg: EmailMessage,
    classified: ClassifiedEmail,
    *,
    sender_name: str = "NOVAOS Operator",
    safe_attachments: list[str] | None = None,
) -> EmailDraft | None:
    """Create a draft reply requiring approval (never drafts replies to injection/spam/opt-out)."""
    if classified.injection_detected or not classified.needs_reply:
        return None

    allowed_set = {
        a for raw in (safe_attachments or []) if (a := _safe_attachment_name(raw)) is not None
    }
    attached = [
        safe for a in msg.attachments if (safe := _safe_attachment_name(a)) in allowed_set
    ]
    subject = msg.subject if msg.subject.lower().startswith("re:") else f"Re: {msg.subject}"
    if classified.category == "interview":
        body = (
            f"Hello,\n\nThank you for the interview invitation regarding '{msg.subject}'. "
            f"I am available and happy to confirm a suitable slot.\n\nBest,\n{sender_name}"
        )
    elif classified.category == "client_inquiry":
        body = (
            f"Hello,\n\nThank you for reaching out about '{msg.subject}'. "
            f"I have reviewed your note and will share a scoped plan and timeline shortly."
            f"\n\nBest,\n{sender_name}"
        )
    else:
        body = (
            f"Hello,\n\nThank you for your reply regarding '{msg.subject}'. "
            f"I have noted your message and will follow up as appropriate.\n\nBest,\n{sender_name}"
        )

    return EmailDraft(
        message_id=msg.message_id,
        thread_id=msg.thread_id,
        to=msg.sender.strip().lower(),
        subject=subject,
        body=body,
        attachments=attached,
        requires_approval=True,
    )


def update_followups(
    followups: list[FollowUpItem],
    classified: list[ClassifiedEmail],
) -> list[FollowUpItem]:
    """Auto-stop scheduled follow-ups when a recipient replies, bounces, or opts out."""
    updated: list[FollowUpItem] = []
    for fu in followups:
        if fu.status != "SCHEDULED":
            updated.append(fu)
            continue
        match = next(
            (
                c
                for c in classified
                if c.stop_followups
                and (
                    c.thread_id == fu.thread_id
                    or c.sender.strip().lower() == fu.recipient.strip().lower()
                )
            ),
            None,
        )
        if match is None:
            updated.append(fu)
        elif match.category == "opt_out":
            updated.append(
                fu.model_copy(
                    update={"status": "STOPPED_OPT_OUT", "reason": match.stop_reason}
                )
            )
        elif match.category == "bounce":
            updated.append(
                fu.model_copy(
                    update={"status": "STOPPED_BOUNCED", "reason": match.stop_reason}
                )
            )
        else:
            updated.append(
                fu.model_copy(
                    update={"status": "STOPPED_REPLIED", "reason": match.stop_reason}
                )
            )
    return updated


def triage_mailbox(
    messages: list[EmailMessage],
    *,
    followups: list[FollowUpItem] | None = None,
    safe_attachments: list[str] | None = None,
) -> dict[str, Any]:
    classified = [classify_email(m) for m in messages]
    threads = summarize_threads(messages, classified)
    drafts: list[EmailDraft] = []
    for msg, item in zip(messages, classified, strict=True):
        d = draft_reply(msg, item, safe_attachments=safe_attachments)
        if d is not None:
            drafts.append(d)
    updated_fu = update_followups(followups or [], classified)
    job_alerts = to_private_job_listings(classified)
    opt_outs = sorted(
        {c.sender.strip().lower() for c in classified if c.category == "opt_out"}
    )
    return {
        "classified": [c.model_dump() for c in classified],
        "threads": [t.model_dump() for t in threads],
        "drafts": [d.model_dump() for d in drafts],
        "followups": [f.model_dump() for f in updated_fu],
        "job_alerts": [j.model_dump() for j in job_alerts],
        "opt_out_senders": opt_outs,
        "injection_count": sum(1 for c in classified if c.injection_detected),
    }
