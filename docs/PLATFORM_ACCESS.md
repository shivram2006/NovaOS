# Platform Access Rules (Part H0)

Recorded before writing platform adapters. Default mode across NOVAOS is **find and draft; the operator submits**. If an official route is unavailable, show it as unavailable — never switch silently to an unapproved method.

**Date Checked:** `2026-12-30`

| Platform | Allowed Method | Known Limits / Notes | Status |
|---|---|---|---|
| **LinkedIn** | Job-alert emails, pasted links, or pasted text. **No automated browsing or scraping.** | Scraping violates LinkedIn Terms; automated browser access prohibited. | Policy Locked |
| **Upwork** | Official GraphQL API (`https://api.upwork.com/graphql`) or official MCP (`https://mcp.upwork.com/mcp`) only. **No browser automation.** Operator reviews & submits every proposal. | API requires manual developer approval; docs report 300 req/min/IP and 40,000 req/day; MCP caps profile/mutation calls tightly (40 mutations/day reported). Caching >24h violates terms. | `AWAITING_CONFIGURATION` |
| **Freelancer.com** | Official REST API with operator OAuth token. Every bid requires recorded approval. | Rate limits enforced per anti-abuse policy; paginate & back off safely. | `AWAITING_CONFIGURATION` |
| **Fiverr** | Mainly seller-side. Draft gig copy & replies from operator-supplied content unless official access exists. | No general public buyer-scraping API. | Manual Input Only |
| **Indeed, Naukri, Wellfound** | Alert emails, permitted feeds, or pasted links/text. | No unauthorized scraping or anti-bot bypass. | Manual / Email Alert |
| **Instagram** | Publish/schedule via **Buffer GraphQL API** (`https://api.buffer.com`). Optional Meta Graph API adapter (`/<IG_ID>/media`, `/media_publish`). | Buffer: Free 150 req/15m (600/day), Essentials 450/15m, Team 1500/15m. Meta Graph API: 100 API posts per rolling 24h window; requires Professional account. | `AWAITING_CONFIGURATION` |
| **WhatsApp** | Official WhatsApp Business Platform Cloud API **only**, with recorded explicit opt-in & immediate opt-out handling. | No bulk unsolicited messaging; cross-channel opt-in does not transfer. | `AWAITING_CONFIGURATION` |
| **Gmail** | Official Gmail REST API with smallest scopes (`gmail.readonly` / `gmail.compose` first; `gmail.send` only when needed). | `readonly` & `modify` are Restricted scopes; `send`/`compose` are Sensitive scopes requiring OAuth verification for public apps. | `AWAITING_CONFIGURATION` |
| **Outlook** | Official Microsoft Graph Mail API with minimal read/draft scopes first. | Send scope requested only when required. | `AWAITING_CONFIGURATION` |
| **Indian Govt Boards** (SSC, UPSC, RSSB, RPSC, ISRO, DRDO, BARC, CSIR, ICAR) | Public official pages & PDFs, low request rate, respect `robots.txt`. | Detect changes via page/PDF hashes; never rely on third-party summaries alone. | Ready for Phase 11 |

## Official Doc References (checked 2026-12-30)
- Upwork Developer API / MCP: https://www.upwork.com/developer/
- Freelancer.com Developers: https://developers.freelancer.com/
- Buffer API: https://developers.buffer.com/
- Meta Instagram Publishing: https://developers.facebook.com/docs/instagram-api/guides/content-publishing
- WhatsApp Business Messaging Policy: https://business.whatsapp.com/policy
- Gmail API Scopes: https://developers.google.com/workspace/gmail/api/auth/scopes
