"""Authorized freelance platform adapters (Part H0 & H1).

Official docs checked: 2026-12-30
- Freelancer.com REST API: https://developers.freelancer.com/
  Endpoint: GET https://www.freelancer.com/api/projects/0.1/projects/active/
  Header: `Freelancer-OAuth-V1: <token>`
- Upwork GraphQL API / MCP: https://www.upwork.com/developer/
  Endpoint: POST https://api.upwork.com/graphql (manual developer approval required; NO scraping)
- Fiverr: Seller-side manual brief input only (no unauthorized scraping).
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from typing import Any

import httpx

from backend.agents.freelance.types import FreelanceProject

FREELANCER_ACTIVE_URL = "https://www.freelancer.com/api/projects/0.1/projects/active/"
UPWORK_GRAPHQL_URL = "https://api.upwork.com/graphql"


class FreelancerAdapter:
    """Official Freelancer.com REST API reader (read-only; bids require Approval + Ledger)."""

    def __init__(
        self,
        *,
        token: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._token = token if token is not None else os.getenv("FREELANCER_API_TOKEN", "").strip()
        self._transport = transport

    @property
    def status(self) -> str:
        return "READY" if self._token else "AWAITING_CONFIGURATION"

    def fetch_active_projects(
        self,
        *,
        query: str = "python",
        limit: int = 20,
        timeout_seconds: float = 15.0,
    ) -> list[FreelanceProject]:
        if not self._token:
            return []
        headers = {"Freelancer-OAuth-V1": self._token}
        params: dict[str, Any] = {
            "query[]": query,
            "limit": limit,
            "sort_field": "time_updated",
        }
        with httpx.Client(timeout=timeout_seconds, transport=self._transport) as client:
            resp = client.get(FREELANCER_ACTIVE_URL, headers=headers, params=params)
            resp.raise_for_status()
            payload = resp.json()

        raw_projects = (payload.get("result") or {}).get("projects") or []
        now_ts = datetime.now(UTC).timestamp()
        items: list[FreelanceProject] = []
        for p in raw_projects:
            budget = p.get("budget") or {}
            bid_stats = p.get("bid_stats") or {}
            jobs = p.get("jobs") or []
            submitdate = float(p.get("submitdate") or now_ts)
            age_hours = max(0.0, (now_ts - submitdate) / 3600.0)
            seo_url = str(p.get("seo_url") or p.get("id") or "")
            items.append(
                FreelanceProject(
                    id=f"fl-{p.get('id')}",
                    platform="freelancer",
                    title=str(p.get("title") or ""),
                    description=str(p.get("preview_description") or ""),
                    url=f"https://www.freelancer.com/projects/{seo_url}",
                    budget_min_usd=float(budget.get("minimum") or 0.0),
                    budget_max_usd=float(budget.get("maximum") or budget.get("minimum") or 0.0),
                    skills=[str(j.get("name") or "") for j in jobs if isinstance(j, dict)],
                    client_payment_verified=bool(p.get("owner_payment_verified", False)),
                    bid_count=int(bid_stats.get("bid_count") or 0),
                    age_hours=round(age_hours, 2),
                )
            )
        return items


class UpworkAdapter:
    """Official Upwork GraphQL API adapter (NO browser automation / NO scraping)."""

    def __init__(
        self,
        *,
        access_token: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._token = (
            access_token
            if access_token is not None
            else os.getenv("UPWORK_ACCESS_TOKEN", "").strip()
        )
        self._transport = transport

    @property
    def status(self) -> str:
        return "READY" if self._token else "AWAITING_CONFIGURATION"

    def search_jobs(
        self,
        *,
        query: str,
        limit: int = 10,
        timeout_seconds: float = 15.0,
    ) -> list[FreelanceProject]:
        if not self._token:
            return []
        gql = {
            "query": (
                "query SearchJobs($q: String!, $limit: Int!) { "
                "marketplaceJobPostings(searchExpression: $q, pagination: {first: $limit}) { "
                "edges { node { id title description amount { amount } skills { name } } } } }"
            ),
            "variables": {"q": query, "limit": limit},
        }
        headers = {"Authorization": f"Bearer {self._token}", "Content-Type": "application/json"}
        with httpx.Client(timeout=timeout_seconds, transport=self._transport) as client:
            resp = client.post(UPWORK_GRAPHQL_URL, json=gql, headers=headers)
            resp.raise_for_status()
            payload = resp.json()

        edges = ((payload.get("data") or {}).get("marketplaceJobPostings") or {}).get("edges") or []
        results: list[FreelanceProject] = []
        for edge in edges:
            node = edge.get("node") or {}
            amt = float(((node.get("amount") or {}).get("amount")) or 0.0)
            skills = [str(s.get("name") or "") for s in (node.get("skills") or [])]
            jid = str(node.get("id") or "")
            results.append(
                FreelanceProject(
                    id=f"upw-{jid}",
                    platform="upwork",
                    title=str(node.get("title") or ""),
                    description=str(node.get("description") or ""),
                    url=f"https://www.upwork.com/jobs/~{jid}",
                    budget_min_usd=amt,
                    budget_max_usd=amt,
                    skills=skills,
                    client_payment_verified=True,
                )
            )
        return results


def parse_fiverr_manual_lead(
    *,
    lead_id: str,
    title: str,
    description: str,
    budget_usd: float,
    skills: list[str],
    url: str = "https://www.fiverr.com/",
) -> FreelanceProject:
    """Create a normalized FreelanceProject from operator-supplied Fiverr brief text."""
    return FreelanceProject(
        id=f"fiv-{lead_id}",
        platform="fiverr_manual",
        title=title.strip(),
        description=description.strip(),
        url=url,
        budget_min_usd=budget_usd,
        budget_max_usd=budget_usd,
        skills=skills,
        client_payment_verified=False,
    )
