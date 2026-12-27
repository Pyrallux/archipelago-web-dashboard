"""
Spawns Universal Tracker (FarisTheAncient's Archipelago apworld) headlessly to
compute which of a slot's remaining locations are currently in logic. See
config.toml's [tracker] block for setup.
"""

from __future__ import annotations

import asyncio
import logging
import os
import pathlib
import re
import sys
from typing import Any

from .state import WorldState

log = logging.getLogger("ap.ut_tracker")

MAX_YAML_BYTES = 256 * 1024

# Log/status lines to drop, matched by pattern rather than position: 
# the location list's position relative to the connect handshake isn't stable
# (observed both before and after it across different real captures), so filtering can't anchor on line order.
_NOISE_RES = [re.compile(p, re.IGNORECASE) for p in (
    r"^\[",                                    # bracketed log lines, e.g. "[Info]"
    r"^Archipelago \(.*logging initialized",
    r"^Invalid or missing manifest file for",
    r"^compatible_version\b",
    r"^There is no item named",
    r"^P\d+ Weights:",
    r"^Generating for \d+ players,",
    r"^Now that you are connected\b",
    r"^Notice \(",
    r"\(Team #\d+\)",                          # join/part notices
    r"adding \d+ filler items",
    r"Warning:",
    r"^(Kivy|KivyMD|Python|Audio|Factory|Image|Text|Window|App|GL|Clipboard|Loader|Base):",
    r"^Could not identify Component",
    r"^Connection refused by the server",
    r"^Traceback \(most recent call last\)",
    r"^\s*File \"",
    r"^\w+Error[:\)]",
    r"^Exception[:\b]",
    r"^Internal generation failed",
    r"^Run the /faris_asked",
    r"^\d+\.\s+File \S+\.ya?ml",                # numbered per-file validation errors
    r"^\d+(\s+\d+)*$",                          # bare fill-progress counters, e.g. "0 2 3"
)]


class UTError(Exception):
    """Base for tracker-run failures; message is safe to show the user."""


class NoYamlError(UTError):
    pass


class UTTimeoutError(UTError):
    pass


class UTProcessError(UTError):
    pass


def _yaml_player_name(path: pathlib.Path) -> str | None:
    """Top-level `name:` scalar from a YAML file, or None. No PyYAML needed."""
    try:
        with open(path, encoding="utf-8") as fp:
            for line in fp:
                if line.startswith(("name:", "name :")):
                    return line.split(":", 1)[1].strip().strip("\"'")
    except OSError:
        pass
    return None


def find_duplicate_player_name(yaml_dir: pathlib.Path) -> str | None:
    """A player name shared by two+ YAML files in yaml_dir, or None.

    Universal Tracker regenerates from every YAML in that folder at once, and
    crashes (then hangs indefinitely instead of exiting) on a name collision.
    Checking this upfront turns a silent multi-minute hang into an instant,
    actionable error.
    """
    seen: dict[str, str] = {}
    for path in sorted(yaml_dir.glob("*.yaml")):
        name = _yaml_player_name(path)
        if not name:
            continue
        key = name.lower()
        if key in seen and seen[key] != path.name:
            return name
        seen[key] = path.name
    return None


def parse_ut_output(stdout: str) -> list[str]:
    """Pure text filter; standalone so it's unit-testable without a subprocess.
    """
    out = []
    in_traceback = False
    for raw_line in stdout.split("\n"):
        line = raw_line.strip()
        if not line:
            in_traceback = False
            continue
        if line.startswith("Traceback (most recent call last):"):
            in_traceback = True
            continue
        if in_traceback:
            continue
        if any(p.search(line) for p in _NOISE_RES):
            continue
        out.append(line)
    return out


class UTRunner:
    def __init__(
        self,
        *,
        launcher: pathlib.Path,
        python_bin: str,
        yaml_dir: pathlib.Path,
        host: str,
        port: int,
        password: str,
        timeout: float,
    ) -> None:
        self.launcher = launcher
        self.python_bin = python_bin
        self.yaml_dir = yaml_dir
        self.host = host
        self.port = port
        self.password = password
        self.timeout = timeout
        # UT processes are heavy (a full AP client re-running game logic); only
        # run one at a time rather than letting concurrent requests pile up.
        self._lock = asyncio.Lock()

    def _yaml_path(self, slot_name: str) -> pathlib.Path:
        # Slot names are validated against multidata by callers before reaching
        # here, but keep the on-disk name inert regardless.
        safe = re.sub(r"[^\w.\- ]", "_", slot_name)
        return self.yaml_dir / f"{safe}.yaml"

    def has_yaml(self, slot_name: str) -> bool:
        return self._yaml_path(slot_name).is_file()

    def save_yaml(self, slot_name: str, content: bytes) -> None:
        if len(content) > MAX_YAML_BYTES:
            raise ValueError(f"YAML file exceeds the {MAX_YAML_BYTES} byte limit")
        self.yaml_dir.mkdir(parents=True, exist_ok=True)
        self._yaml_path(slot_name).write_bytes(content)

    def _argv(self, slot_name: str) -> list[str]:
        connect = f"archipelago://{slot_name}:{self.password or 'None'}@{self.host}:{self.port}"
        program = str(self.launcher)
        args = [program]
        if self.launcher.suffix.lower() == ".py":
            args = [self.python_bin, program]
        return [*args, "Universal Tracker", "--", "--nogui", "--list", connect]

    async def run(self, slot_name: str) -> list[str]:
        if not self.has_yaml(slot_name):
            raise NoYamlError(f"no YAML on file for slot {slot_name!r}; upload one first")
        dup = find_duplicate_player_name(self.yaml_dir)
        if dup:
            raise UTProcessError(
                f"two YAML files in {self.yaml_dir} both use player name {dup!r}; "
                f"Universal Tracker's generation fails on that, remove or rename one"
            )

        argv = self._argv(slot_name)
        log.info("running UT for slot %r: %s", slot_name, " ".join(argv).replace(self.password, "***") if self.password else " ".join(argv))
        # Piped stdout isn't a tty, so Python block-buffers it instead of flushing per line;
        # without this, output sits unseen the child's buffer until it exits,
        # defeating the timeout diagnostics.
        env = {**os.environ, "PYTHONUNBUFFERED": "1"}
        if sys.platform.startswith("linux"):
            # The launcher is Kivy-based and tries to open a real window even with --nogui;
            # on a headless Linux server with no display it hangs forever with zero output
            # instead of erroring. Force a no-op backend there. Windows' Kivy build has no
            # mock window provider, so forcing these makes it abort before UT can run.
            env["SDL_VIDEODRIVER"] = "dummy"
            env["KIVY_WINDOW"] = "mock"
        async with self._lock:
            try:
                proc = await asyncio.create_subprocess_exec(
                    *argv,
                    cwd=str(self.launcher.parent),
                    stdin=asyncio.subprocess.DEVNULL,  # never let UT block waiting on input
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    env=env,
                )
            except OSError as e:
                raise UTProcessError(f"could not start Universal Tracker: {e}") from e

            try:
                stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=self.timeout)
            except asyncio.TimeoutError:
                proc.kill()
                stdout, stderr = await proc.communicate()  # drain whatever it had already printed
                log.warning(
                    "UT timed out for slot %r after %.0fs; stdout=%r stderr=%r",
                    slot_name, self.timeout, stdout.decode(errors="replace")[-2000:], stderr.decode(errors="replace")[-2000:],
                )
                raise UTTimeoutError(
                    f"Universal Tracker did not finish within {self.timeout:.0f}s for slot {slot_name!r}"
                ) from None
            except asyncio.CancelledError:
                # Don't leave a full AP client running when the periodic sweeper is stopped.
                proc.kill()
                await proc.wait()
                raise

        text = stdout.decode(errors="replace")
        locations = parse_ut_output(text)
        log.info(
            "UT for slot %r returned %d locations (exit %s); raw stdout=%r",
            slot_name, len(locations), proc.returncode, text[-3000:],
        )
        if proc.returncode != 0:
            # Any non-zero exit means the launcher failed (missing UT apworld, no window
            # provider, generation error, ...). Never trust leftover stdout as a list:
            # a single bogus "location" would otherwise read as 0 accessible checks -> BK.
            log.warning(
                "UT exited %s for slot %r: %s",
                proc.returncode, slot_name, stderr.decode(errors="replace")[-2000:],
            )
            raise UTProcessError(f"Universal Tracker failed (exit {proc.returncode}); check server logs")
        return locations


def tracker_result(world: WorldState, slot_name: str, accessible_names: set[str]) -> dict[str, Any]:
    """Combine a UT location list with the slot's live checked set, for the
    Tracker tab and the periodic sweep alike."""
    md = world.multidata
    slot_info = md.slot_by_name(slot_name)
    if slot_info is None:
        raise KeyError(f"unknown slot {slot_name!r}")
    slot_num = slot_info.slot
    slot_state = world.slots.get(slot_num)
    checked = slot_state.checked if slot_state is not None else set()
    total = slot_state.total if slot_state is not None else md.total_locations_for(slot_num)

    locations_payload = []
    for loc_id in md.locations.get(slot_num, {}):
        if loc_id in checked:
            continue
        name = md.location_name(slot_num, loc_id)
        locations_payload.append({"id": loc_id, "name": name, "accessible": name in accessible_names})
    locations_payload.sort(key=lambda x: (not x["accessible"], x["name"]))

    return {
        "slot": slot_name,
        "total": total,
        "checked": len(checked),
        "remaining": len(locations_payload),
        "accessible": sum(1 for l in locations_payload if l["accessible"]),
        "locations": locations_payload,
    }


class TrackerSweeper:
    """Periodically runs Universal Tracker for every eligible slot so the
    dashboard's accessible counts and BK badge stay fresh without user action."""

    def __init__(self, world: WorldState, runner: UTRunner, interval: float) -> None:
        self.world = world
        self.runner = runner
        self.interval = interval

    async def sweep_once(self) -> None:
        for slot in list(self.world.slots.values()):
            if slot.goal_completed or len(slot.checked) >= slot.total:
                continue
            if not self.runner.has_yaml(slot.name):
                continue
            try:
                accessible_names = set(await self.runner.run(slot.name))
            except UTError as e:
                # Keep the last known count rather than turning a failed run into a false BK.
                log.warning("periodic UT refresh failed for slot %r: %s", slot.name, e)
                continue
            result = tracker_result(self.world, slot.name, accessible_names)
            self.world.set_slot_accessible(slot.slot, result["accessible"])

    async def run_forever(self) -> None:
        while True:
            try:
                await self.sweep_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("periodic UT refresh crashed; retrying in %.0fs", self.interval)
            await asyncio.sleep(self.interval)
