# TraceBench verification report

**5/5 scenarios passed**

| Scenario | Result | Records | Final state | Fault |
|---|---|---:|---|---|
| normal | PASS | 13 | COMPLETE | NONE |
| stall | PASS | 121 | FAULT | TIMEOUT |
| estop | PASS | 5 | FAULT | ESTOP |
| sensor-fault | PASS | 5 | FAULT | SENSOR_INVALID |
| limit-conflict | PASS | 5 | FAULT | LIMIT_CONFLICT |

## Findings

No rule violations detected.

Scope: deterministic simulator traces, not hardware validation.
