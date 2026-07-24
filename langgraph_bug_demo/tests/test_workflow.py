from __future__ import annotations

import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app
from create_sample_project import main as create_sample_project
from workflow import (
    BASE_DIR,
    REGISTRY,
    build_codex_command,
    dispatch_investigation,
    new_run_state,
    run_codex_cli,
    run_workflow,
)


class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        create_sample_project()

    def test_rule_mode_repairs_isolated_copy(self) -> None:
        state = new_run_state(
            str(BASE_DIR / "sample_bug_project"),
            "20% coupon shows wrong total",
            "Expected total: 80.00. Actual total: 20.00.",
            "rules",
        )
        result = run_workflow(state)
        self.assertEqual(result["final_status"], "ready_for_review")
        self.assertTrue(result["test_result"]["passed"])
        self.assertTrue(result["review_result"]["approved"])
        self.assertNotEqual(Path(result["workspace"]), BASE_DIR / "sample_bug_project")
        self.assertIn("(100 - discount_percent)", (Path(result["workspace"]) / "shopping/pricing.py").read_text())

    def test_missing_information_requires_human(self) -> None:
        state = new_run_state(str(BASE_DIR / "sample_bug_project"), "checkout wrong", "The checkout is broken.", "rules")
        result = run_workflow(state)
        self.assertEqual(result["final_status"], "needs_human")
        self.assertNotIn("investigation_summary", result)
        self.assertEqual(result["iteration"], 0)

    def test_rework_scenario_returns_to_fixer_then_repairs(self) -> None:
        state = new_run_state(
            str(BASE_DIR / "sample_bug_project"),
            "20% coupon shows wrong total",
            "Expected total: 80.00. Actual total: 20.00.",
            "rules",
            "rework_once",
        )
        result = run_workflow(state)
        run = REGISTRY.get(state["run_id"])
        self.assertEqual(result["final_status"], "ready_for_review")
        self.assertEqual(result["iteration"], 2)
        self.assertTrue(any(
            event.get("node") == "fixer" and event.get("status") == "running"
            for event in run["events"]
        ))
        self.assertTrue(any(
            event.get("kind") == "transition"
            and event.get("source") == "quality_gate"
            and event.get("target") == "fixer"
            for event in run["events"]
        ))

    def test_supervisor_plan_controls_dynamic_dispatch(self) -> None:
        sends = dispatch_investigation({
            "run_id": "unit-dynamic-dispatch",
            "investigation_plan": ["repo_inspector"],
            "visual_delay_ms": 0,
        })
        self.assertEqual(len(sends), 1)
        self.assertEqual(sends[0].node, "investigation_specialist")
        self.assertEqual(sends[0].arg["assignment"], "repo_inspector")

    def test_codex_command_disables_interactive_remote_features(self) -> None:
        command = build_codex_command(
            BASE_DIR / "sample_bug_project",
            "read-only",
            BASE_DIR / "runs" / "unit-command-last.txt",
        )
        self.assertIn("--ignore-user-config", command)
        self.assertIn("--ignore-rules", command)
        disabled = [command[index + 1] for index, value in enumerate(command[:-1]) if value == "--disable"]
        self.assertEqual(disabled, ["apps", "remote_plugin", "plugins", "hooks"])
        self.assertIn("--model", command)
        self.assertEqual(command[-1], "-")

    def test_registry_failure_closes_running_node(self) -> None:
        run_id = "unit-failed-node"
        REGISTRY.start(run_id, {"run_id": run_id})
        REGISTRY.event(run_id, "triage", "normalized ticket", "执行中", status="running")
        REGISTRY.fail(run_id, "full traceback", "Triage Agent timed out")
        run = REGISTRY.get(run_id)
        self.assertEqual(run["status"], "failed")
        self.assertEqual(run["current_node"], "triage")
        self.assertEqual(run["failed_node"], "triage")
        self.assertEqual(run["events"][-1]["status"], "failed")
        self.assertIn("timed out", run["events"][-1]["output"])

    @patch("workflow.time.sleep", return_value=None)
    @patch("workflow._run_codex_attempt")
    def test_codex_transient_timeout_is_retried(self, attempt, _sleep) -> None:
        attempt.side_effect = [
            {
                "exit_code": 124,
                "message": "timed out",
                "stdout": "Reconnecting... 2/5",
                "timed_out": True,
                "elapsed_seconds": 180.0,
                "transcript": "/tmp/attempt-1.log",
            },
            {
                "exit_code": 0,
                "message": '{"status":"ok"}',
                "stdout": "",
                "timed_out": False,
                "elapsed_seconds": 12.0,
                "transcript": "/tmp/attempt-2.log",
            },
        ]
        run_id = "unit-codex-retry"
        state = {
            "run_id": run_id,
            "workspace": str(BASE_DIR / "sample_bug_project"),
        }
        REGISTRY.start(run_id, state)
        REGISTRY.event(run_id, "triage", "normalized ticket", "执行中", status="running")
        result = run_codex_cli(state, "triage", "Triage Agent", "Return JSON.")
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["attempt"], 2)
        self.assertEqual(attempt.call_count, 2)

    def test_dashboard_exposes_live_run_events(self) -> None:
        client = TestClient(app)
        page = client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("执行拓扑与实时路径", page.text)
        self.assertIn('data-edge="quality_gate->fixer"', page.text)
        self.assertIn(".event.failed", page.text)
        default_project = client.get("/api/default-project")
        self.assertEqual(default_project.status_code, 200)
        response = client.post(
            "/api/runs",
            json={
                "source_project": default_project.json()["path"],
                "title": "20% coupon shows wrong total",
                "description": "Expected total: 80.00. Actual total: 20.00.",
                "agent_mode": "simulated",
                "fixer_mode": "rules",
                "visual_delay_ms": 0,
            },
        )
        self.assertEqual(response.status_code, 200)
        run_id = response.json()["run_id"]
        for _ in range(40):
            run = client.get(f"/api/runs/{run_id}").json()
            if run["status"] != "running":
                break
            time.sleep(0.05)
        self.assertEqual(run["status"], "ready_for_review")
        self.assertTrue(any(event.get("node") == "quality_gate" for event in run["events"]))


if __name__ == "__main__":
    unittest.main()
