# TraceBench

A Python engineering verification utility for deterministic software-in-the-loop traces. It runs a companion C motor-stage simulator through five scenarios, validates the emitted CSV against independently specified behavior, and writes machine-readable JSON and a Markdown test report with rule IDs and failing ticks.

The project is aimed at software test automation and defect investigation, not physical hardware qualification. All included traces originate from a fictional software simulator.

## Quick start

Python 3.10+; no external Python packages required.

```sh
python3 -m unittest discover -s tests -v
python3 -m tracebench check examples/normal.csv --scenario normal --out reports
python3 -m tracebench check examples/estop.csv --scenario estop --out reports
```

To run the full regression suite, build the companion project, [Bench Motion Controller](https://github.com/Vidhi101106/bench-motion-controller), first:

```sh
cd ../bench-motion-controller
make all test
cd ../tracebench
python3 -m tracebench run ../bench-motion-controller/build/bench_controller --out reports
```

The runner invokes the simulator without a shell, enforces a configurable timeout, captures telemetry per scenario and reports findings. It exits 0 when all checks pass, 1 if a scenario fails or the executable cannot run, and 2 for argument or report-writing errors.

## Example results

| Scenario | Records | Final state | Fault | Result |
|---|---:|---|---|---|
| normal | 13 | COMPLETE | NONE | PASS |
| stall | 121 | FAULT | TIMEOUT | PASS |
| estop | 5 | FAULT | ESTOP | PASS |
| sensor-fault | 5 | FAULT | SENSOR_INVALID | PASS |
| limit-conflict | 5 | FAULT | LIMIT_CONFLICT | PASS |

The local run passed all five scenarios and 23 named Python unit tests. Mutation tests deliberately corrupt the sample traces to verify that the checker detects bad outputs, not just accepted outputs.

## Components

```mermaid
flowchart LR
  A[CLI] --> R[Scenario runner]
  R --> S[Controller executable]
  S --> C[CSV telemetry]
  F[Saved trace] --> P[Strict CSV parser]
  C --> P
  P --> V[Requirements-based analyzer]
  V --> J[JSON summary]
  V --> M[Markdown report]
```

- `tracebench/analyzer.py`: typed telemetry parser, invariant checking, diagnostic findings.
- `tracebench/cli.py`: subprocess harness, timeout/error handling, JSON/Markdown reporting.
- `examples/`: reproducible CSV traces from the companion controller.
- `tests/`: positive cases, malformed-input tests, deliberately corrupted traces, report and CLI tests.
- [Verification rules and design](docs/verification.md)
- [Example report](docs/sample-report.md)

## Limitations

Checks target a specific trace format and simplified plant assumptions. This tool does not certify an embedded system, test medical hardware, infer unobserved physical behavior, or replace independent hardware verification. A zero finding count means the selected trace satisfied the implemented checks.

This portfolio starter was built with AI assistance for study and iteration. Review, run, and extend it before presenting it as personal engineering experience.
