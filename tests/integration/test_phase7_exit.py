"""Phase 7 exit test (H2): 7-day calendar, 2 rendered posts, QA checks, approval, Buffer mock."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from backend.agents.base import AgentContext, run_agent_lifecycle
from backend.agents.registry import discover_manifests, load_agent
from backend.agents.social_media.buffer import BufferAdapter
from backend.agents.social_media.engine import check_post_qa, get_brand_profile
from backend.agents.social_media.types import CalendarDayItem
from backend.api.main import create_app
from backend.core.config import Settings
from evals.runner import run_eval


def test_exit_social_calendar_2_posts_qa_approval_and_buffer_contract(tmp_path: Path) -> None:
    """Exit test (H2): 7-day calendar + 2 posts, 1 approved and saved via Buffer contract."""
    manifests = discover_manifests()
    assert "social_media" in manifests
    assert manifests["social_media"].test_only is False

    # Plug-in lifecycle test (rendering HTML files into tmp_path)
    plugin = load_agent("social_media")
    res = run_agent_lifecycle(
        plugin,
        AgentContext(
            task_id="h2-test",
            description="Generate 7-day calendar and 2 posts",
            inputs={"brand": "CodeSarthi", "post_count": 2, "output_dir": str(tmp_path)},
        ),
    )
    assert res.validated is True
    assert len(res.raw_output["calendar"]) == 7
    assert len(res.raw_output["rendered_posts"]) == 2
    for post in res.raw_output["rendered_posts"]:
        assert post["qa_passed"] is True
        assert post["render_mode"] == "html_template"
        assert len(post["html_paths"]) >= 1
        assert Path(post["html_paths"][0]).is_file()

    # QA catches duplicate caption, missing CTA, unsafe margin, unknown media rights
    brand = get_brand_profile("CodeSarthi")
    bad_item = CalendarDayItem(
        day_index=1,
        brand="CodeSarthi",
        format="post",
        topic="Test",
        hook="Hook",
        caption="No CTA here",
        cta=brand.cta,
        hashtags=["#test"],
        media_rights="unknown",
    )
    errs = check_post_qa(
        bad_item,
        brand,
        ["<html><body style='padding:4px'>oops</body></html>"],
        {"no cta here"},
    )
    assert any("CTA" in e for e in errs)
    assert any("Duplicate" in e for e in errs)
    assert any("Media rights" in e for e in errs)
    assert any("safe-margin" in e for e in errs)

    # Buffer GraphQL API mock contract test (zero live posts!)
    def buffer_handler(req: httpx.Request) -> httpx.Response:
        assert req.headers["Authorization"] == "Bearer buf-tok"
        body = json.loads(req.content.decode())
        assert "createPost" in body["query"]
        assert body["variables"]["input"]["saveToDraft"] is True
        return httpx.Response(
            200,
            json={
                "data": {
                    "createPost": {
                        "post": {
                            "id": "buf-post-123",
                            "externalLink": "https://publish.buffer.com/drafts/buf-post-123",
                            "status": "draft",
                        }
                    }
                }
            },
        )

    buf = BufferAdapter(access_token="buf-tok", transport=httpx.MockTransport(buffer_handler))
    receipt = buf.create_draft_post(channel_id="ch-1", text="Hello CodeSarthi!")
    assert receipt.post_id == "buf-post-123"
    assert "buffer.com" in receipt.url
    assert BufferAdapter(access_token="").status == "AWAITING_CONFIGURATION"

    # Full API flow: generate -> approve 1 -> save Buffer draft receipt
    db_url = f"sqlite:///{(tmp_path / 'p7.db').as_posix()}"
    app = create_app(Settings(profile="local", host="127.0.0.1", database_url=db_url))
    with TestClient(app) as client:
        setup = client.post(
            "/api/auth/setup", json={"username": "owner", "password": "VeryStrongPassword99!"}
        )
        headers = {"X-CSRF-Token": setup.json()["csrf_token"]}

        gen = client.post(
            "/api/social/generate",
            json={"brand": "CodeSarthi", "post_count": 2},
            headers=headers,
        ).json()
        assert gen["calendar_days"] == 7
        assert len(gen["rendered_posts"]) == 2
        assert len(gen["approval_ids"]) == 2

        ap_id = gen["approval_ids"][0]
        ap_resp = client.post(
            f"/api/approvals/{ap_id}/approve", json={"note": "Looks sharp"}, headers=headers
        )
        assert ap_resp.status_code == 200
        assert ap_resp.json()["status"] == "APPROVED"

        item_id = gen["content_item_ids"][0]
        saved = client.post(
            f"/api/social/items/{item_id}/mark-draft",
            json={"post_id": receipt.post_id, "url": receipt.url},
            headers=headers,
        )
        assert saved.status_code == 200
        assert saved.json()["external_post_id"] == "buf-post-123"

        cal = client.get("/api/social/calendar").json()
        assert len(cal) == 7

    metrics = run_eval()
    assert metrics["total_commands"] >= 65
    assert metrics["failures"] == []
