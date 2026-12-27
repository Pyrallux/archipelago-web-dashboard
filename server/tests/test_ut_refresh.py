"""Tests for the periodic Universal Tracker sweep and the BK/accessible slot state."""

from __future__ import annotations

import asyncio
import pathlib
import pickle
import sys
import time
import zlib

import pytest
from fastapi.testclient import TestClient

from server.config import RoomConfig, load_config
from server.main import build_app
from server.multidata import multidata_from_sanitized
from server.state import WorldState
from server.ut_tracker import TrackerSweeper, UTTimeoutError, tracker_result


def _fixture_state() -> WorldState:
    games = ["GameA", "GameB", "GameC", "GameD", "GameE"]
    names = ["Alice", "Bob", "Carol", "Dave", "Eve"]
    locations = {1: ["Chest", "Box"], 2: ["Jar"], 3: ["Pot"], 4: ["Well"], 5: ["Gate"]}
    slot_info = {i + 1: (names[i], games[i], 1, ()) for i in range(5)}
    loc_tables = {
        i + 1: {100 * (i + 1) + j: (5000 + i, i + 1, 0) for j in range(len(locations[i + 1]))}
        for i in range(5)
    }
    datapackage = {
        games[i]: {
            "item_name_to_id": {f"Item{i}": 5000 + i},
            "location_name_to_id": {name: 100 * (i + 1) + j for j, name in enumerate(locations[i + 1])},
        }
        for i in range(5)
    }
    multidata = multidata_from_sanitized({
        "seed_name": "test-seed",
        "slot_info": slot_info,
        "locations": loc_tables,
        "datapackage": datapackage,
        "slot_data": {i + 1: {} for i in range(5)},
        "games": {i + 1: games[i] for i in range(5)},
    })
    return WorldState(multidata)


class _FakeRunner:
    def __init__(self, yaml_slots: set[str], results: dict[str, list[str] | Exception]) -> None:
        self.yaml_slots = yaml_slots
        self.results = results
        self.calls: list[str] = []

    def has_yaml(self, slot_name: str) -> bool:
        return slot_name in self.yaml_slots

    async def run(self, slot_name: str) -> list[str]:
        self.calls.append(slot_name)
        result = self.results[slot_name]
        if isinstance(result, Exception):
            raise result
        return result


def _alice(snapshot: dict) -> dict:
    return next(s for s in snapshot["slots"] if s["name"] == "Alice")


def test_slot_dict_blocked_only_when_checks_remain_and_none_accessible() -> None:
    state = _fixture_state()
    alice = state.slots[1]

    assert alice.to_dict()["accessible"] is None
    assert alice.to_dict()["blocked"] is False

    state.set_slot_accessible(1, 0)
    assert alice.to_dict()["accessible"] == 0
    assert alice.to_dict()["blocked"] is True

    state.set_slot_accessible(1, 2)
    assert alice.to_dict()["blocked"] is False

    # A completed goal never shows BK, even with leftover checks out of logic.
    state.set_slot_accessible(1, 0)
    alice.goal_completed = True
    assert alice.to_dict()["blocked"] is False

    # Nor does a slot with no checks left.
    bob = state.slots[2]
    state.set_slot_accessible(2, 0)
    assert bob.to_dict()["blocked"] is True
    state.apply_slot_checks(2, [200], replace=True)
    assert bob.to_dict()["remaining"] == 0
    assert bob.to_dict()["blocked"] is False


def test_set_slot_accessible_emits_snapshot_only_on_change() -> None:
    state = _fixture_state()
    q = state.subscribe()

    state.set_slot_accessible(1, 0)
    event = q.get_nowait()
    assert event["type"] == "room_update"
    alice = _alice(event["snapshot"])
    assert alice["accessible"] == 0
    assert alice["blocked"] is True

    state.set_slot_accessible(1, 0)
    assert q.empty()


def test_sweep_updates_eligible_slots_and_skips_rest() -> None:
    state = _fixture_state()
    state.slots[5].goal_completed = True  # Eve is goaled -> skip
    state.set_slot_accessible(3, 2)       # Carol's run will fail -> keep last known value
    runner = _FakeRunner(
        yaml_slots={"Alice", "Bob", "Carol", "Eve"},
        results={
            "Alice": ["Box"],
            "Bob": [],
            "Carol": UTTimeoutError("timed out"),
            "Eve": ["Gate"],
        },
    )
    sweeper = TrackerSweeper(state, runner, interval=60)

    asyncio.run(sweeper.sweep_once())

    assert runner.calls == ["Alice", "Bob", "Carol"]
    assert state.slots[1].accessible == 1
    assert state.slots[1].to_dict()["blocked"] is False
    assert state.slots[2].accessible == 0
    assert state.slots[2].to_dict()["blocked"] is True
    assert state.slots[3].accessible == 2
    assert state.slots[3].to_dict()["blocked"] is False
    assert state.slots[4].accessible is None
    assert state.slots[4].to_dict()["blocked"] is False
    assert state.slots[5].accessible is None
    assert state.slots[5].to_dict()["blocked"] is False


def test_run_forever_resweeps_until_cancelled() -> None:
    state = _fixture_state()
    runner = _FakeRunner(yaml_slots={"Alice"}, results={"Alice": ["Chest"]})

    async def scenario() -> list[str]:
        sweeper = TrackerSweeper(state, runner, interval=0.01)
        task = asyncio.create_task(sweeper.run_forever())
        for _ in range(200):
            if len(runner.calls) >= 2:
                break
            await asyncio.sleep(0.005)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        return runner.calls

    calls = asyncio.run(scenario())
    assert len(calls) >= 2
    assert state.slots[1].accessible == 1


def test_tracker_result_filters_checked_and_sorts_accessible_first() -> None:
    state = _fixture_state()

    result = tracker_result(state, "Alice", {"Box"})
    assert result == {
        "slot": "Alice",
        "total": 2,
        "checked": 0,
        "remaining": 2,
        "accessible": 1,
        "locations": [
            {"id": 101, "name": "Box", "accessible": True},
            {"id": 100, "name": "Chest", "accessible": False},
        ],
    }

    state.apply_slot_checks(1, [100], replace=True)
    result = tracker_result(state, "Alice", {"Box"})
    assert result["checked"] == 1
    assert result["remaining"] == 1
    assert result["accessible"] == 1
    assert result["locations"] == [{"id": 101, "name": "Box", "accessible": True}]

    result = tracker_result(state, "Alice", set())
    assert result["accessible"] == 0

    with pytest.raises(KeyError):
        tracker_result(state, "Nobody", set())


def _write_two_slot_multidata(path: pathlib.Path) -> None:
    data = {
        "seed_name": "test-seed",
        "slot_info": {1: ("Alice", "GameA", 1, ()), 2: ("Bob", "GameB", 1, ())},
        "locations": {1: {100: (5000, 1, 0), 101: (5000, 2, 0)}, 2: {200: (5001, 2, 0)}},
        "datapackage": {
            "GameA": {"item_name_to_id": {"Sword": 5000}, "location_name_to_id": {"Chest": 100, "Box": 101}},
            "GameB": {"item_name_to_id": {"Potion": 5001}, "location_name_to_id": {"Jar": 200}},
        },
        "slot_data": {1: {}, 2: {}},
        "games": {1: "GameA", 2: "GameB"},
    }
    path.write_bytes(b"\x03" + zlib.compress(pickle.dumps(data)))


def test_build_app_periodic_sweep_updates_state(tmp_path: pathlib.Path) -> None:
    ap_file = tmp_path / "test.archipelago"
    _write_two_slot_multidata(ap_file)

    # Stand-in for the AP launcher: the real UTRunner runs it once per slot.
    launcher = tmp_path / "launcher.py"
    launcher.write_text(
        "import sys\n"
        "slot = sys.argv[-1].split('://', 1)[1].split(':', 1)[0]\n"
        "if slot == 'Alice':\n"
        "    print('Chest')\n",
        encoding="utf-8",
    )
    players = tmp_path / "Players"
    players.mkdir()
    (players / "Alice.yaml").write_text("name: Alice\ngame: GameA\n", encoding="utf-8")
    (players / "Bob.yaml").write_text("name: Bob\ngame: GameB\n", encoding="utf-8")

    cfg = load_config(tmp_path / "missing.toml")
    cfg["tracker"]["enabled"] = True
    room = RoomConfig(
        config=cfg,
        ap_file=str(ap_file),
        ap_host="127.0.0.1",
        ap_port=1,
        ap_password="",
        ap_secure=False,
        hint_cost=None,
        deaths_file=tmp_path / "deaths.json",
        items_file=tmp_path / "items.json",
        tags_file=tmp_path / "tags.json",
        assets_dir=tmp_path / "assets",
        hall_of_fame_dir=tmp_path / "hall-of-fame",
        static_dir=tmp_path / "dist",
        ut_launcher=launcher,
        ut_python_bin=sys.executable,
        ut_yaml_dir=players,
        ut_timeout=10.0,
        ut_refresh_seconds=0.2,
    )

    app = build_app(room)
    with TestClient(app) as client:
        deadline = time.monotonic() + 10
        snapshot = None
        while time.monotonic() < deadline:
            snapshot = client.get("/api/state").json()
            if all(s["accessible"] is not None for s in snapshot["slots"]):
                break
            time.sleep(0.05)

    assert snapshot is not None
    slots = {s["name"]: s for s in snapshot["slots"]}
    assert slots["Alice"]["accessible"] == 1
    assert slots["Alice"]["blocked"] is False
    assert slots["Bob"]["accessible"] == 0
    assert slots["Bob"]["blocked"] is True
