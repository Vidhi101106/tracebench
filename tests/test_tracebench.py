from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest

from tracebench.analyzer import EXPECTED, TraceError, analyze, parse_trace
from tracebench.cli import check_file, main, run_suite, save_reports

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class AnalyzerTests(unittest.TestCase):
    def rows(self, scenario="normal"):
        return parse_trace(EXAMPLES / f"{scenario}.csv")

    def assert_rule(self, rows, rule, scenario="normal"):
        report = analyze(rows, scenario)
        self.assertFalse(report.passed)
        self.assertIn(rule, [f.rule for f in report.issues])

    def test_all_known_good_traces(self):
        for scenario in EXPECTED:
            with self.subTest(scenario=scenario):
                self.assertTrue(analyze(self.rows(scenario), scenario).passed)

    def test_empty_trace(self):
        self.assert_rule([], "T01")

    def test_missing_tick(self):
        rows = self.rows()
        del rows[3]
        self.assert_rule(rows, "T01")

    def test_target_changes(self):
        rows = self.rows()
        rows[2] = replace(rows[2], target=30)
        self.assert_rule(rows, "T01")

    def test_invalid_command(self):
        rows = self.rows()
        rows[3] = replace(rows[3], command=7)
        self.assert_rule(rows, "T02")

    def test_nonzero_command_after_completion(self):
        rows = self.rows()
        rows[-1] = replace(rows[-1], command=1)
        self.assert_rule(rows, "T03")

    def test_estop_ignored(self):
        rows = self.rows("estop")
        rows[-1] = replace(rows[-1], state="MOVING", fault="NONE", command=1)
        self.assert_rule(rows, "T04", "estop")

    def test_sensor_fault_ignored(self):
        rows = self.rows("sensor-fault")
        rows[-1] = replace(rows[-1], state="MOVING", command=1, fault="NONE")
        self.assert_rule(rows, "T04", "sensor-fault")

    def test_inconsistent_limits_ignored(self):
        rows = self.rows("limit-conflict")
        rows[-1] = replace(rows[-1], state="MOVING", command=1, fault="NONE")
        self.assert_rule(rows, "T04", "limit-conflict")

    def test_drives_into_active_limit(self):
        rows = self.rows()
        rows[0] = replace(rows[0], command=-1)
        self.assert_rule(rows, "T05")

    def test_completion_at_wrong_position(self):
        rows = self.rows()
        rows[-1] = replace(rows[-1], position=11)
        self.assert_rule(rows, "T06")

    def test_trace_continues_after_terminal(self):
        rows = self.rows()
        rows.append(replace(rows[-1], tick=rows[-1].tick + 1))
        self.assert_rule(rows, "T07")

    def test_position_jumps(self):
        rows = self.rows()
        rows[2] = replace(rows[2], position=8)
        self.assert_rule(rows, "T08")

    def test_timeout_wrong_tick(self):
        rows = self.rows("stall")
        rows[-1] = replace(rows[-1], tick=119)
        self.assert_rule(rows, "T09", "stall")

    def test_wrong_scenario_result(self):
        self.assert_rule(self.rows("normal"), "T10", "estop")

    def test_fault_label_without_input(self):
        rows = self.rows("estop")
        rows[-1] = replace(rows[-1], estop=False)
        self.assert_rule(rows, "T10", "estop")


class ParserAndCliTests(unittest.TestCase):
    def test_malformed_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "bad.csv"
            p.write_text("foo,bar\n1,2\n")
            with self.assertRaises(TraceError):
                parse_trace(p)

    def test_extra_field(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "bad.csv"
            lines = (EXAMPLES / "normal.csv").read_text().splitlines()
            p.write_text(lines[0] + "\n" + lines[1] + ",7\n")
            with self.assertRaises(TraceError):
                parse_trace(p)

    def test_invalid_boolean(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "bad.csv"
            lines = (EXAMPLES / "normal.csv").read_text().splitlines()
            fields = lines[1].split(","); fields[6] = "2"
            p.write_text(lines[0] + "\n" + ",".join(fields) + "\n")
            with self.assertRaises(TraceError):
                parse_trace(p)

    def test_missing_file_fails(self):
        self.assertFalse(check_file(EXAMPLES / "missing.csv", "normal").passed)

    def test_report_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            report = check_file(EXAMPLES / "normal.csv", "normal")
            save_reports([report], folder)
            data = json.loads((folder / "summary.json").read_text())
            self.assertEqual(data["passed"], 1)
            self.assertTrue(data["reports"][0]["passed"])
            self.assertIn("1/1 scenarios passed", (folder / "summary.md").read_text())

    def test_cli_exit_on_wrong_scenario(self):
        with tempfile.TemporaryDirectory() as directory:
            result = main(["check", str(EXAMPLES / "normal.csv"), "--scenario", "stall",
                           "--out", directory])
            self.assertEqual(result, 1)

    def test_missing_executable_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            results = run_suite(Path(directory) / "absent", Path(directory) / "out", 1)
            self.assertEqual(len(results), 5)
            self.assertTrue(all(r.issues[0].rule == "EXEC" for r in results))


if __name__ == "__main__":
    unittest.main()
