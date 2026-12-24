"""Runs the OneWorld Hub reload harness against the real Hub script.

`tests/lua/hub_reload_runtime.lua` loads `tts/lua/TS_Save_19/55c90c.lua` with
the map floors (vBase, wBase) mocked so that the old handle raises once the
floor is reloaded, as a destroyed TTS object does. It drives NoBase, a map
switch and both Parent View branches and fails if the Hub touches a floor
after reloading it, which TTS 2.0 (Dec 2026) may not allow.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from dnd_tools._lua_build import ensure_lua

REPO_ROOT = Path(__file__).resolve().parents[2]
HARNESS = REPO_ROOT / "scripts" / "tests" / "lua" / "hub_reload_runtime.lua"
HUB = REPO_ROOT / "tts" / "lua" / "TS_Save_19" / "55c90c.lua"


def test_hub_never_uses_a_reloaded_base() -> None:
    lua = ensure_lua()
    assert HUB.exists(), f"hub script not present: {HUB}"

    result = subprocess.run(
        [lua, str(HARNESS), str(HUB)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    combined = result.stdout + result.stderr
    assert result.returncode == 0, f"hub harness failed:\n{combined}"
    assert "ALL CHECKS PASSED" in result.stdout, combined
