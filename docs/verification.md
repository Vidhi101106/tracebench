# TraceBench verification design

## Requirements

The trace schema is defined in the companion simulator. All ten columns are mandatory: tick, state, position, target, command, fault, sensor_valid, estop, min_limit, max_limit. Flags must be binary and state / fault labels must be known.

| Rule | Check | Example negative test |
|---|---|---|
| T01 | Exact header/field count, nonempty records, sequential ticks, constant target | test_missing_tick, test_extra_field |
| T02 | Target and valid position within simulated travel, command in {-1, 0, 1} | test_invalid_command |
| T03 | Nonmoving state issues zero command; fault label matches state | test_nonzero_command_after_completion |
| T04 | Faulty input produces corresponding zero-command fault | test_estop_ignored, test_sensor_fault_ignored, test_inconsistent_limits_ignored |
| T05 | Travel direction follows target and must not drive into active end limits | test_drives_into_active_limit |
| T06 | Completion occurs at requested target | test_completion_at_wrong_position |
| T07 | No records after terminal state | test_trace_continues_after_terminal |
| T08 | Position change matches prior command or stalled-plant assumption | test_position_jumps |
| T09 | Stall holds position and times out at tick 120 | test_timeout_wrong_tick |
| T10 | Scenario-specific terminal state, fault reason, injected input and fault tick are correct | test_wrong_scenario_result, test_fault_label_without_input |
| EXEC | Failed or unlaunchable subprocess creates a diagnostic finding | test_missing_executable_reported |

## Test procedure

1. Run `python3 -m unittest discover -s tests -v`: 23 named test methods, including subtests for all five valid scenarios.
2. Validate a recorded trace using the `check` command. To reproduce a fault, edit a copy of a CSV row (e.g., change the command in the final COMPLETE record from 0 to 1); the report should identify T03 and the tick.
3. Run the actual companion executable via the `run` command, which executes every scenario using target 12.
4. Inspect the Markdown summary and JSON findings. The stored trace makes a failed observation reproducible without rerunning the simulator.

## Design considerations

The parser rejects malformed input instead of silently skipping rows. Findings use stable rule IDs and tick numbers for debugging. Launch errors and timeout exceptions are reported per scenario so remaining scenarios can still run. Test cases are deterministic and need no network or hardware. Report data describes software-in-the-loop behavior only.
