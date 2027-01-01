"""Drive an Owlbear Rodeo room through the Nila pilot extension.

The extension's Vite dev server (``npm run dev`` in ``extension/``) is the
command service: POST /agent/cmd forwards one JSON command to the extension
running in the GM's browser, and GET /agent/state returns the tokens, HP and
initiative order the extension last reported.

Run::

    uv --directory scripts run python -m vtt.owlbear.agent_cli state
    uv --directory scripts run python -m vtt.owlbear.agent_cli list
    uv --directory scripts run python -m vtt.owlbear.agent_cli move '{"id": "Satyr 1", "dx": 150}'
    uv --directory scripts run python -m vtt.owlbear.agent_cli setHp '{"id": "Satyr 1", "hp": 20}'
    uv --directory scripts run python -m vtt.owlbear.agent_cli roll '{"expr": "1d20+5"}'
    uv --directory scripts run python -m vtt.owlbear.agent_cli loadBundle
    uv --directory scripts run python -m vtt.owlbear.agent_cli next

Standard library only. Talks to 127.0.0.1 and nothing else.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from collections.abc import Sequence
from typing import Any

BASE_URL = "http://127.0.0.1:5173"
OPS = (
    "list",
    "move",
    "setHp",
    "next",
    "initiative",
    "loadBundle",
    "roll",
    "players",
    "assign",
    "sheet",
    "addActions",
    "setInitiative",
)
# loadBundle with "pick": true waits for the GM to choose images (120 s on
# the server), so the client waits a little longer than that.
TIMEOUT_S = 130.0

USAGE = f"usage: python -m vtt.owlbear.agent_cli state | <op> [json-args]\n  ops: {', '.join(OPS)}"


def build_request(
    op: str, args: dict[str, Any], base_url: str = BASE_URL
) -> urllib.request.Request:
    """The HTTP request for one command. ``op`` wins over any "op" in ``args``."""
    if op == "state":
        return urllib.request.Request(f"{base_url}/agent/state", method="GET")
    if op not in OPS:
        raise ValueError(f"unknown op {op!r}; ops: {', '.join(OPS)}")
    body = json.dumps({**args, "op": op}).encode("utf-8")
    return urllib.request.Request(
        f"{base_url}/agent/cmd",
        data=body,
        method="POST",
        headers={"Content-Type": "application/json"},
    )


def send(request: urllib.request.Request, timeout: float = TIMEOUT_S) -> tuple[int, dict[str, Any]]:
    """Send the request; return the HTTP status and the JSON reply.

    Error statuses (400, 503, 504 ...) still carry a JSON body explaining what
    went wrong, so they are returned rather than raised.
    """
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = int(response.status)
            raw = response.read()
    except urllib.error.HTTPError as err:
        status = err.code
        raw = err.read()
    except urllib.error.URLError as err:
        return 0, {
            "ok": False,
            "error": f"dev server not reachable at {BASE_URL} ({err.reason}); "
            "start it with `npm run dev` in scripts/vtt/owlbear/extension",
        }
    try:
        reply = json.loads(raw.decode("utf-8") or "{}")
    except json.JSONDecodeError:
        reply = {"ok": False, "error": f"non-JSON reply: {raw[:200]!r}"}
    if not isinstance(reply, dict):
        reply = {"ok": False, "error": f"unexpected reply: {reply!r}"}
    return status, reply


def parse_args(argv: Sequence[str]) -> tuple[str, dict[str, Any]]:
    if not argv or argv[0] in ("-h", "--help"):
        raise ValueError(USAGE)
    op = argv[0]
    args: dict[str, Any] = {}
    if len(argv) > 1:
        loaded = json.loads(" ".join(argv[1:]))
        if not isinstance(loaded, dict):
            raise ValueError(
                'json-args must be a JSON object, e.g. \'{"id": "Satyr 1", "hp": 20}\''
            )
        args = loaded
    return op, args


def main(argv: Sequence[str] | None = None) -> int:
    try:
        op, args = parse_args(sys.argv[1:] if argv is None else argv)
        request = build_request(op, args)
    except (ValueError, json.JSONDecodeError) as err:
        print(err, file=sys.stderr)
        return 2
    status, reply = send(request)
    print(json.dumps(reply, indent=2, ensure_ascii=False))
    return 0 if status == 200 and reply.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
