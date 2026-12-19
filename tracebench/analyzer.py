"""Parse CSV telemetry and verify independent, trace-level requirements."""
from __future__ import annotations
import csv
from dataclasses import dataclass, asdict
from pathlib import Path

FIELDS = ("tick", "state", "position", "target", "command", "fault",
          "sensor_valid", "estop", "min_limit", "max_limit")
STATES = {"IDLE", "MOVING", "COMPLETE", "FAULT"}
FAULTS = {"NONE", "SENSOR_INVALID", "ESTOP", "LIMIT_CONFLICT", "LIMIT_BLOCKED", "TIMEOUT"}
EXPECTED = {
    "normal": ("COMPLETE", "NONE"),
    "stall": ("FAULT", "TIMEOUT"),
    "estop": ("FAULT", "ESTOP"),
    "sensor-fault": ("FAULT", "SENSOR_INVALID"),
    "limit-conflict": ("FAULT", "LIMIT_CONFLICT"),
}
TERMINAL = {"COMPLETE", "FAULT"}


class TraceError(ValueError):
    """Malformed or unsupported telemetry."""


@dataclass(frozen=True)
class Row:
    tick: int
    state: str
    position: int
    target: int
    command: int
    fault: str
    sensor_valid: bool
    estop: bool
    min_limit: bool
    max_limit: bool


@dataclass(frozen=True)
class Finding:
    rule: str
    tick: int | None
    message: str


@dataclass
class Report:
    scenario: str
    records: int
    final_state: str | None
    final_fault: str | None
    issues: list[Finding]

    @property
    def passed(self) -> bool:
        return not self.issues

    def as_dict(self) -> dict:
        return {**asdict(self), "passed": self.passed}


def parse_trace(path: str | Path) -> list[Row]:
    rows = []
    with Path(path).open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise TraceError("CSV header must exactly match the documented telemetry schema")
        for line, raw in enumerate(reader, 2):
            try:
                if None in raw or any(raw[key] is None for key in FIELDS):
                    raise ValueError("incorrect number of fields")
                nums = {k: int(raw[k]) for k in ("tick", "position", "target", "command")}
                flags = {k: int(raw[k]) for k in FIELDS[-4:]}
                if any(v not in (0, 1) for v in flags.values()):
                    raise ValueError("flags must be 0 or 1")
                if raw["state"] not in STATES or raw["fault"] not in FAULTS:
                    raise ValueError("unknown state or fault")
                rows.append(Row(**nums, state=raw["state"], fault=raw["fault"],
                                **{k: bool(v) for k, v in flags.items()}))
            except (ValueError, TypeError) as exc:
                raise TraceError(f"line {line}: {exc}") from exc
    if not rows:
        raise TraceError("trace has no records")
    return rows


def analyze(rows: list[Row], scenario: str) -> Report:
    if scenario not in EXPECTED:
        raise ValueError(f"unsupported scenario: {scenario}")
    issues: list[Finding] = []

    def add(rule: str, row: Row | None, message: str) -> None:
        issues.append(Finding(rule, row.tick if row is not None else None, message))

    if not rows:
        add("T01", None, "empty trace")
        return Report(scenario, 0, None, None, issues)

    previous = None
    for expected_tick, r in enumerate(rows):
        if r.tick != expected_tick or r.target != rows[0].target:
            add("T01", r, "tick sequence or target changed unexpectedly")
        if not (0 <= r.target <= 100) or r.command not in (-1, 0, 1):
            add("T02", r, "target or command outside permitted range")
        if r.sensor_valid and not (0 <= r.position <= 100):
            add("T02", r, "valid sensor position outside simulated travel")
        if r.state in ("IDLE", "COMPLETE", "FAULT") and r.command != 0:
            add("T03", r, "nonmoving state issued nonzero actuator command")
        if (r.state == "FAULT") != (r.fault != "NONE"):
            add("T03", r, "state and fault label disagree")
        if r.estop and (r.state, r.fault, r.command) != ("FAULT", "ESTOP", 0):
            add("T04", r, "emergency stop did not latch zero-command ESTOP")
        elif not r.estop and (not r.sensor_valid or not 0 <= r.position <= 100):
            if (r.state, r.fault, r.command) != ("FAULT", "SENSOR_INVALID", 0):
                add("T04", r, "invalid sensor did not latch SENSOR_INVALID")
        elif (not r.estop and r.sensor_valid and
              ((r.min_limit and r.max_limit) or
               (r.position == 0 and not r.min_limit) or
               (r.position == 100 and not r.max_limit))):
            if (r.state, r.fault, r.command) != ("FAULT", "LIMIT_CONFLICT", 0):
                add("T04", r, "inconsistent limit flags did not latch LIMIT_CONFLICT")
        if (r.min_limit and r.command == -1) or (r.max_limit and r.command == 1):
            add("T05", r, "command drives into an active travel limit")
        if r.state == "MOVING":
            expected = (r.target > r.position) - (r.target < r.position)
            if expected == 0 or r.command != expected:
                add("T05", r, "motion command disagrees with target direction")
        if r.state == "COMPLETE" and r.position != r.target:
            add("T06", r, "completed at a position other than the target")
        if previous is not None:
            if previous.state in TERMINAL:
                add("T07", r, "records present after terminal state")
            # The deterministic plant holds position in the stall scenario.
            if previous.sensor_valid and r.sensor_valid:
                expected_pos = previous.position if scenario == "stall" else previous.position + previous.command
                if r.position != expected_pos:
                    add("T08", r, "position transition disagrees with previous command")
        if r.tick > 120:
            add("T09", r, "trace exceeded 120 commanded ticks")
        previous = r

    last = rows[-1]
    if (last.state, last.fault) != EXPECTED[scenario]:
        add("T10", last, f"expected {EXPECTED[scenario]}, got {(last.state, last.fault)}")
    if scenario == "stall" and (last.tick != 120 or any(r.position != rows[0].position for r in rows)):
        add("T09", last, "stall must hold position and time out at tick 120")
    expected_fault_tick = 4 if scenario in ("estop", "sensor-fault", "limit-conflict") else None
    if expected_fault_tick is not None and last.tick != expected_fault_tick:
        add("T10", last, f"injected fault should terminate at tick {expected_fault_tick}")
    if scenario == "estop" and not last.estop:
        add("T10", last, "ESTOP result lacks asserted emergency-stop input")
    if scenario == "sensor-fault" and last.sensor_valid:
        add("T10", last, "sensor-fault scenario lacks invalid sensor flag")
    if scenario == "limit-conflict" and not (last.min_limit and last.max_limit):
        add("T10", last, "limit-conflict scenario lacks contradictory flags")
    return Report(scenario, len(rows), last.state, last.fault, issues)
