# NOVAOS API Setup Guide

NOVAOS runs with **zero mandatory subscriptions**. Missing credentials never crash the app: adapters report `AWAITING_CONFIGURATION` and run cleanly against mock contract tests until you add keys to `.env`.

**Never commit `.env` or paste real keys into logs, tickets, or prompts.**

## 1. Brain (LLM) Providers
| Env Variable | Provider | Official Docs | Notes |
|---|---|---|---|
| `OLLAMA_BASE_URL` | Local Ollama (`http://127.0.0.1:11434`) | https://github.com/ollama/ollama/blob/main/docs/api.md | Default local-first priority (`OLLAMA_MODE=local_first`). Zero API cost. |
| `OLLAMA_API_KEY` | Ollama Cloud backup | https://ollama.com/settings/keys | Used only as backup when local Ollama is unavailable. |
| `GEMINI_API_KEY` | Google Gemini | https://ai.google.dev/gemini-api/docs | Check current free-tier training/review terms before sending `PERSONAL` data. |
| `OPENAI_API_KEY` | OpenAI | https://platform.openai.com/docs/api-reference | Paid spend blocked while `NOVAOS_DAILY_PAID_LIMIT_USD=0`. |
| `ANTHROPIC_API_KEY` | Anthropic Claude | https://docs.anthropic.com/ | Adapter marked `AWAITING_ADAPTER` in `config/models.yaml`. |
| `XAI_API_KEY` | xAI Grok | https://docs.x.ai/ | OpenAI-compatible adapter slot. |

## 2. Specialist Integrations
| Env Variable(s) | Agent / Feature | Allowed Route & Minimal Scopes |
|---|---|---|
| `FREELANCER_API_TOKEN` | Freelance (H1) | Official Freelancer.com REST API. Every bid requires approval. |
| `UPWORK_CLIENT_ID`, `UPWORK_CLIENT_SECRET` | Freelance (H1) | Official Upwork GraphQL API / MCP only. No browser automation. |
| `BUFFER_ACCESS_TOKEN` | Social Media (H2) | Official Buffer GraphQL API (`https://api.buffer.com`). Drafts/posts need approval. |
| `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` | Leads & CRM (H7) | Official WhatsApp Business Cloud API. Explicit `whatsapp_opt_in=True` required. |
| `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET` | Email (H8) | Request `gmail.readonly` + `gmail.compose` first; `gmail.send` only when sending. |
| `OUTLOOK_CLIENT_ID`, `OUTLOOK_CLIENT_SECRET` | Email (H8) | Request `Mail.Read` + `Mail.ReadWrite` first; `Mail.Send` only when sending. |
| `TELEGRAM_BOT_TOKEN` | Notifications | Optional bot alerts for approvals, failures, and deadlines. |
| `NOVAOS_PIPER_MODEL_PATH` | Media Studio (Phase 14) | Optional local `.onnx` voice model for Piper TTS (Windows SAPI works without it). |
| `CARTESIA_API_KEY` | Media Studio (Phase 14) | Optional cloud TTS adapter (`https://docs.cartesia.ai/api-reference/tts/bytes`). |

## 3. Verifying Configuration
- Check masked status via the dashboard **Brains** page or `GET /api/brains`.
- Check specialist adapter status via:
  - `GET /api/email/status`
  - `GET /api/leads/whatsapp/status`
  - `GET /api/media/status`
- Values are masked to the last 4 characters everywhere in the API and UI.
