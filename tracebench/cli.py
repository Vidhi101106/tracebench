"""Validate a recorded trace or execute a five-scenario regression suite."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import subprocess
import sys
from .analyzer import EXPECTED, Finding, Report, TraceError, analyze, parse_trace


def check_file(path: Path, scenario: str) -> Report:
    try:
        return analyze(parse_trace(path), scenario)
    except (OSError, TraceError, UnicodeError) as exc:
        return Report(scenario, 0, None, None, [Finding("T01", None, str(exc))])


def save_reports(reports: list[Report], output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    summary = {"passed": sum(r.passed for r in reports),
               "total": len(reports), "reports": [r.as_dict() for r in reports]}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    lines = ["# TraceBench verification report", "",
             f"**{summary['passed']}/{summary['total']} scenarios passed**", "",
             "| Scenario | Result | Records | Final state | Fault |",
             "|---|---|---:|---|---|"]
    for r in reports:
        lines.append(f"| {r.scenario} | {'PASS' if r.passed else 'FAIL'} | {r.records} | "
                     f"{r.final_state or '-'} | {r.final_fault or '-'} |")
    lines += ["", "## Findings", ""]
    for r in reports:
        for f in r.issues:
            safe_message = f.message.replace("\n", " ").replace("<", "&lt;").replace(">", "&gt;")
            lines.append(f"- {r.scenario}: {f.rule}, tick {f.tick} — {safe_message}")
    if all(r.passed for r in reports):
        lines.append("No rule violations detected.")
    lines += ["", "Scope: deterministic simulator traces, not hardware validation.", ""]
    (output / "summary.md").write_text("\n".join(lines), encoding="utf-8")


def run_suite(executable: Path, output: Path, timeout: float) -> list[Report]:
    output.mkdir(parents=True, exist_ok=True)
    traces = output / "traces"
    traces.mkdir(exist_ok=True)
    results = []
    for scenario in EXPECTED:
        path = traces / f"{scenario}.csv"
        try:
            proc = subprocess.run([str(executable.resolve()), scenario, "12"],
                                  capture_output=True, text=True,
                                  timeout=timeout, check=False)
            path.write_text(proc.stdout, encoding="utf-8")
            if proc.returncode != 0:
                results.append(Report(scenario, 0, None, None,
                                      [Finding("EXEC", None, f"exit {proc.returncode}: {proc.stderr.strip()}")]))
            else:
                results.append(check_file(path, scenario))
        except (OSError, subprocess.TimeoutExpired, UnicodeError) as exc:
            results.append(Report(scenario, 0, None, None,
                                  [Finding("EXEC", None, str(exc))]))
    save_reports(results, output)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)
    check = sub.add_parser("check", help="validate an existing CSV trace")
    check.add_argument("trace", type=Path)
    check.add_argument("--scenario", choices=EXPECTED, required=True)
    check.add_argument("--out", type=Path, default=Path("reports"))
    run = sub.add_parser("run", help="execute the full controller regression suite")
    run.add_argument("executable", type=Path)
    run.add_argument("--out", type=Path, default=Path("reports"))
    run.add_argument("--timeout", type=float, default=5.0)
    args = parser.parse_args(argv)
    try:
        if args.operation == "check":
            reports = [check_file(args.trace, args.scenario)]
            save_reports(reports, args.out)
        else:
            if not 0 < args.timeout <= 60:
                parser.error("--timeout must be greater than 0 and at most 60 seconds")
            reports = run_suite(args.executable, args.out, args.timeout)
    except OSError as exc:
        print(f"Report write failed: {exc}", file=sys.stderr)
        return 2
    for r in reports:
        print(f"{'PASS' if r.passed else 'FAIL'} {r.scenario}: {r.records} records, {len(r.issues)} findings")
    print(f"Reports: {args.out / 'summary.md'} and {args.out / 'summary.json'}")
    return 0 if all(r.passed for r in reports) else 1
