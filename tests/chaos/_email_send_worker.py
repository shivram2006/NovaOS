"""Subprocess worker helper for Phase 13 kill-mid-send email chaos test."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from backend.actions.ledger import execute_external_action
from backend.database.session import Database


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db-url", required=True)
    parser.add_argument("--action-id", required=True)
    parser.add_argument("--send-log", required=True)
    parser.add_argument("--ready-file", required=True)
    args = parser.parse_args()

    db = Database(args.db_url)
    send_log = Path(args.send_log)
    ready_file = Path(args.ready_file)

    def _mock_gmail_send(idempotency_key: str, payload: dict[str, Any]) -> dict[str, Any]:
        with send_log.open("a", encoding="utf-8") as fh:
            fh.write(
                json.dumps(
                    {
                        "idempotency_key": idempotency_key,
                        "to": payload.get("to"),
                        "subject": payload.get("subject"),
                    }
                )
                + "\n"
            )
        # Signal parent that external send happened while DB row is still SENDING.
        ready_file.write_text("IN_FLIGHT", encoding="utf-8")
        time.sleep(15.0)
        return {"receipt_id": "gmail-msg-once"}

    execute_external_action(
        db.session,
        action_id=args.action_id,
        sender=_mock_gmail_send,
        worker_id="email-chaos-worker",
    )


if __name__ == "__main__":
    main()
