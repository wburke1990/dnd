"""The CLI and the dev server must accept the same commands."""

import re
from pathlib import Path

from vtt.owlbear import agent_cli

PLUGIN = Path(agent_cli.__file__).parent / "extension" / "agent-plugin.js"


def test_cli_and_dev_server_ops_match() -> None:
    match = re.search(r"OPS = new Set\(\[(.*?)\]\)", PLUGIN.read_text(), re.S)
    assert match is not None
    assert set(re.findall(r'"(\w+)"', match.group(1))) == set(agent_cli.OPS)
