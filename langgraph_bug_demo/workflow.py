"""LangGraph parent/subgraph demo for a local, deliberately buggy project."""

from __future__ import annotations

import json
import operator
import os
import selectors
import signal
import shutil
import subprocess
import sys
import threading
import time
import traceback
import uuid
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send


BASE_DIR = Path(__file__).resolve().parent
RUNS_DIR = BASE_DIR / "runs"


class BugRunState(TypedDict, total=False):
    run_id: str
    source_project: str
    workspace: str
    ticket: dict[str, str]
    agent_mode: Literal["codex", "simulated"]
    fixer_mode: Literal["codex", "rules", "auto"]
    demo_scenario: Literal["happy", "rework_once"]
    visual_delay_ms: int
    triage: dict[str, Any]
    investigation_plan: list[str]
    assignment: str
    investigation_results: Annotated[list[dict[str, Any]], operator.add]
    repo_inspection: dict[str, Any]
    test_failure_analysis: dict[str, Any]
    investigation_summary: dict[str, Any]
    fix_proposal: dict[str, Any]
    test_result: dict[str, Any]
    review_result: dict[str, Any]
    iteration: int
    max_iterations: int
    final_status: str
    error: str


class RunRegistry:
    """Small file-backed registry used by the local dashboard."""

    def __init__(self) -> None:
        self.runs: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()

    @staticmethod
    def _touch(run: dict[str, Any]) -> None:
        run["revision"] = int(run.get("revision", 0)) + 1
        run["updated_at"] = datetime.now(UTC).isoformat()

    def start(self, run_id: str, state: dict[str, Any]) -> None:
        with self._lock:
            self.runs[run_id] = {
                "run_id": run_id,
                "status": "running",
                "current_node": "queued",
                "events": [],
                "state": state,
            }
            self._touch(self.runs[run_id])
            self._persist(run_id)

    def event(self, run_id: str, node: str, input_summary: str, output_summary: str, status: str = "completed") -> None:
        with self._lock:
            run = self.runs.setdefault(run_id, {"run_id": run_id, "events": []})
            event = {
                "sequence": len(run.setdefault("events", [])) + 1,
                "timestamp": datetime.now(UTC).isoformat(),
                "kind": "node",
                "node": node,
                "status": status,
                "input": input_summary,
                "output": output_summary,
            }
            run["events"].append(event)
            run["current_node"] = node
            self._touch(run)
            self._persist(run_id)

    def progress(self, run_id: str, node: str, output_summary: str) -> None:
        """Update a running node in place so the dashboard receives heartbeats."""
        with self._lock:
            run = self.runs.setdefault(run_id, {"run_id": run_id, "events": []})
            for event in reversed(run.setdefault("events", [])):
                if event.get("kind") == "node" and event.get("node") == node and event.get("status") == "running":
                    event["output"] = output_summary
                    event["updated_at"] = datetime.now(UTC).isoformat()
                    break
            run["current_node"] = node
            self._touch(run)
            self._persist(run_id)

    def transition(self, run_id: str, source: str, target: str, reason: str) -> None:
        """Record conditional routing separately from a worker-node completion."""
        with self._lock:
            run = self.runs.setdefault(run_id, {"run_id": run_id, "events": []})
            event = {
                "sequence": len(run.setdefault("events", [])) + 1,
                "timestamp": datetime.now(UTC).isoformat(),
                "kind": "transition",
                "source": source,
                "target": target,
                "reason": reason,
                "status": "routed",
            }
            run["events"].append(event)
            run["current_node"] = target
            self._touch(run)
            self._persist(run_id)

    def finish(self, run_id: str, state: dict[str, Any], status: str) -> None:
        with self._lock:
            run = self.runs.setdefault(run_id, {"run_id": run_id, "events": []})
            run["state"] = state
            run["status"] = status
            run["current_node"] = "finished"
            self._touch(run)
            self._persist(run_id)

    def fail(self, run_id: str, error: str, summary: str) -> None:
        """Persist a node-level failure instead of leaving its last event running."""
        with self._lock:
            run = self.runs.setdefault(run_id, {"run_id": run_id, "events": []})
            failed_node = str(run.get("current_node") or "workflow")
            if failed_node in {"queued", "finished", "failed"}:
                running = next(
                    (
                        event
                        for event in reversed(run.setdefault("events", []))
                        if event.get("kind") == "node" and event.get("status") == "running"
                    ),
                    None,
                )
                failed_node = str(running.get("node")) if running else "workflow"
            run.setdefault("events", []).append(
                {
                    "sequence": len(run["events"]) + 1,
                    "timestamp": datetime.now(UTC).isoformat(),
                    "kind": "node",
                    "node": failed_node,
                    "status": "failed",
                    "input": "node execution",
                    "output": summary[-2_000:],
                }
            )
            run["status"] = "failed"
            run["error"] = error
            run["error_summary"] = summary[-2_000:]
            run["failed_node"] = failed_node
            run["current_node"] = failed_node
            self._touch(run)
            self._persist(run_id)

    def get(self, run_id: str) -> dict[str, Any] | None:
        with self._lock:
            run = self.runs.get(run_id)
            return deepcopy(run) if run is not None else None

    def _persist(self, run_id: str) -> None:
        run_dir = RUNS_DIR / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        payload = self.runs.get(run_id, {})
        destination = run_dir / "run.json"
        temporary = run_dir / "run.json.tmp"
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        temporary.replace(destination)


REGISTRY = RunRegistry()


def emit(state: BugRunState, node: str, input_summary: str, output_summary: str) -> dict[str, Any]:
    REGISTRY.event(state["run_id"], node, input_summary, output_summary)
    pause_for_visualization(state)
    # Events are written to the run registry instead of graph state. Returning a
    # full event history from nested subgraphs would be appended repeatedly by
    # the parent reducer and make the final artifact noisy.
    return {}


def begin_node(state: BugRunState, node: str, input_summary: str) -> None:
    """Persist the start before potentially slow work such as an LLM invocation."""
    REGISTRY.event(state["run_id"], node, input_summary, "执行中", status="running")


def pause_for_visualization(state: BugRunState) -> None:
    """Slow only the interactive demo so individual graph events stay visible."""
    delay_seconds = max(0, min(int(state.get("visual_delay_ms", 0)), 2_000)) / 1_000
    if delay_seconds:
        time.sleep(delay_seconds)


def emit_transition(state: BugRunState, source: str, target: str, reason: str) -> None:
    REGISTRY.transition(state["run_id"], source, target, reason)
    pause_for_visualization(state)


def extract_json_object(message: str) -> dict[str, Any] | None:
    """Extract the single JSON artifact requested from a specialist agent."""
    cleaned = message.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
    decoder = json.JSONDecoder()
    for index, character in enumerate(cleaned):
        if character != "{":
            continue
        try:
            value, _ = decoder.raw_decode(cleaned[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return None


def codex_runtime_settings() -> dict[str, Any]:
    """Return bounded runtime settings suitable for unattended workflow nodes."""
    try:
        timeout_seconds = int(os.getenv("BUG_DEMO_CODEX_TIMEOUT_SECONDS", "180"))
    except ValueError:
        timeout_seconds = 180
    try:
        max_attempts = int(os.getenv("BUG_DEMO_CODEX_MAX_ATTEMPTS", "2"))
    except ValueError:
        max_attempts = 2
    return {
        "model": os.getenv("BUG_DEMO_CODEX_MODEL", "gpt-5.6-terra"),
        "timeout_seconds": max(30, min(timeout_seconds, 600)),
        "max_attempts": max(1, min(max_attempts, 3)),
    }


def build_codex_command(workspace: Path, sandbox: str, output_file: Path) -> list[str]:
    """Build a deterministic CLI command without interactive or remote-plugin startup work."""
    settings = codex_runtime_settings()
    command = [
        "codex",
        "exec",
        "--ignore-user-config",
        "--ignore-rules",
        "--ephemeral",
        "--skip-git-repo-check",
        "--sandbox",
        sandbox,
        "--model",
        settings["model"],
    ]
    for feature in ("apps", "remote_plugin", "plugins", "hooks"):
        command.extend(["--disable", feature])
    command.extend(["-C", str(workspace), "--output-last-message", str(output_file), "-"])
    return command


def _stop_process_group(process: subprocess.Popen[str]) -> None:
    """Stop only the Codex process tree created for this workflow attempt."""
    if process.poll() is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        process.terminate()
    try:
        process.wait(timeout=5)
        return
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        process.kill()
    process.wait(timeout=5)


def _run_codex_attempt(
    state: BugRunState,
    node_name: str,
    agent_name: str,
    prompt: str,
    sandbox: str,
    attempt: int,
    max_attempts: int,
    timeout_seconds: int,
    invocation_id: str,
) -> dict[str, Any]:
    """Run one CLI attempt while streaming output into a durable transcript."""
    workspace = Path(state["workspace"])
    safe_name = agent_name.lower().replace(" ", "-")
    run_dir = workspace.parent
    output_file = run_dir / f"{safe_name}-{invocation_id}-attempt-{attempt}-last.txt"
    transcript_file = run_dir / f"{safe_name}-{invocation_id}-attempt-{attempt}.log"
    command = build_codex_command(workspace, sandbox, output_file)
    started = time.monotonic()
    timed_out = False
    lines: list[str] = []
    process: subprocess.Popen[str] | None = None

    REGISTRY.progress(
        state["run_id"],
        node_name,
        f"正在调用 {agent_name} · 尝试 {attempt}/{max_attempts} · 超时 {timeout_seconds}s\nCLI 日志：{transcript_file}",
    )
    try:
        process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            start_new_session=True,
        )
        assert process.stdin is not None
        try:
            process.stdin.write(prompt)
        except BrokenPipeError:
            pass
        finally:
            process.stdin.close()
    except FileNotFoundError:
        return {
            "exit_code": 127,
            "message": "codex CLI not found",
            "stdout": "",
            "timed_out": False,
            "elapsed_seconds": 0.0,
            "transcript": str(transcript_file),
            "output_file": str(output_file),
        }

    assert process.stdout is not None
    selector = selectors.DefaultSelector()
    selector.register(process.stdout, selectors.EVENT_READ)
    next_heartbeat = started + 5
    with transcript_file.open("w", encoding="utf-8") as transcript:
        try:
            while True:
                for key, _ in selector.select(timeout=0.5):
                    line = key.fileobj.readline()
                    if line:
                        lines.append(line)
                        transcript.write(line)
                        transcript.flush()
                now = time.monotonic()
                elapsed = now - started
                if process.poll() is not None:
                    remainder = process.stdout.read()
                    if remainder:
                        lines.append(remainder)
                        transcript.write(remainder)
                    break
                if elapsed >= timeout_seconds:
                    timed_out = True
                    _stop_process_group(process)
                    break
                if now >= next_heartbeat:
                    recent = "".join(lines[-8:])[-900:].strip() or "CLI 已启动，等待模型响应"
                    REGISTRY.progress(
                        state["run_id"],
                        node_name,
                        (
                            f"正在调用 {agent_name} · 尝试 {attempt}/{max_attempts} · 已等待 {int(elapsed)}s\n"
                            f"最近输出：{recent}\nCLI 日志：{transcript_file}"
                        ),
                    )
                    next_heartbeat = now + 5
        finally:
            selector.close()

    elapsed_seconds = round(time.monotonic() - started, 2)
    stdout = "".join(lines)
    if timed_out:
        message = f"{agent_name} attempt {attempt} timed out after {timeout_seconds} seconds"
        exit_code = 124
    else:
        exit_code = int(process.returncode or 0)
        message = output_file.read_text(encoding="utf-8") if output_file.exists() else stdout[-5_000:]
    return {
        "exit_code": exit_code,
        "message": message[-5_000:],
        "stdout": stdout[-10_000:],
        "timed_out": timed_out,
        "elapsed_seconds": elapsed_seconds,
        "transcript": str(transcript_file),
        "output_file": str(output_file),
    }


def run_codex_cli(
    state: BugRunState,
    node_name: str,
    agent_name: str,
    prompt: str,
    *,
    writable: bool = False,
) -> dict[str, Any]:
    """Run Codex with heartbeats and one bounded retry for transient failures."""
    settings = codex_runtime_settings()
    max_attempts = settings["max_attempts"]
    timeout_seconds = settings["timeout_seconds"]
    sandbox = "workspace-write" if writable else "read-only"
    last_result: dict[str, Any] = {}
    transient_markers = (
        "reconnecting",
        "http/request failed",
        "transport channel closed",
        "failed to refresh available models",
        "timed out",
        "timeout",
    )
    invocation_id = uuid.uuid4().hex[:8]

    for attempt in range(1, max_attempts + 1):
        result = _run_codex_attempt(
            state,
            node_name,
            agent_name,
            prompt,
            sandbox,
            attempt,
            max_attempts,
            timeout_seconds,
            invocation_id,
        )
        result["attempt"] = attempt
        result["max_attempts"] = max_attempts
        last_result = result
        if result["exit_code"] == 0:
            return result
        diagnostic = f"{result.get('message', '')}\n{result.get('stdout', '')}".lower()
        retryable = result.get("timed_out", False) or any(marker in diagnostic for marker in transient_markers)
        if attempt >= max_attempts or not retryable:
            return result
        REGISTRY.progress(
            state["run_id"],
            node_name,
            (
                f"{agent_name} 第 {attempt} 次调用失败，2 秒后自动重试 {attempt + 1}/{max_attempts}\n"
                f"原因：{result.get('message', 'unknown error')}\nCLI 日志：{result.get('transcript')}"
            ),
        )
        time.sleep(2)
    return last_result


def run_codex_specialist(
    state: BugRunState,
    node_name: str,
    agent_name: str,
    task: str,
    *,
    writable: bool = False,
) -> dict[str, Any]:
    """Run one independent Codex specialist and preserve its original response."""
    workspace = Path(state["workspace"])
    prompt = f'''You are the {agent_name} in a multi-agent software-repair workflow.

You work in this isolated workspace: {workspace}
Bug report:
Title: {state["ticket"]["title"]}
Description: {state["ticket"]["description"]}

Your specialization and task:
{task}

Rules:
- Work only in the isolated workspace.
- Do not use network access.
- {"You may make the minimum source-code change needed for your assigned repair." if writable else "Do not modify any file."}
- Return exactly one JSON object, without Markdown fences or prose. Include concrete evidence such as files read, test output, or reasoning in the JSON fields requested by your task.
'''
    result = run_codex_cli(state, node_name, agent_name, prompt, writable=writable)
    message = result["message"]
    if result["exit_code"] != 0:
        raise RuntimeError(
            f"{agent_name} failed after {result['attempt']} attempt(s), exit code {result['exit_code']}: "
            f"{message[-1_200:]}; CLI log: {result['transcript']}"
        )
    artifact = extract_json_object(message)
    if artifact is None:
        raise RuntimeError(
            f"{agent_name} did not return a JSON artifact: {message[-1_500:]}; "
            f"CLI log: {result['transcript']}"
        )
    return {
        "agent": agent_name,
        "exit_code": result["exit_code"],
        "message": message[-5_000:],
        "artifact": artifact,
        "attempt": result["attempt"],
        "elapsed_seconds": result["elapsed_seconds"],
        "transcript": result["transcript"],
    }


def agent_event_output(result: dict[str, Any]) -> str:
    """Expose the specialist's original structured conclusion in the dashboard."""
    return json.dumps(
        {
            "agent_called": True,
            "agent": result["agent"],
            "exit_code": result["exit_code"],
            "attempt": result["attempt"],
            "elapsed_seconds": result["elapsed_seconds"],
            "cli_log": result["transcript"],
            "artifact": result["artifact"],
            "raw_agent_output": result["message"],
        },
        ensure_ascii=False,
    )


def is_real_multi_agent_run(state: BugRunState) -> bool:
    return state.get("agent_mode") == "codex"


def required_artifact_fields(agent_name: str, artifact: dict[str, Any], fields: set[str]) -> dict[str, Any]:
    missing = sorted(field for field in fields if field not in artifact)
    if missing:
        raise RuntimeError(f"{agent_name} JSON artifact is missing fields: {', '.join(missing)}")
    return artifact


def prepare_workspace(state: BugRunState) -> dict[str, Any]:
    begin_node(state, "prepare_workspace", "source project")
    source = Path(state["source_project"]).expanduser().resolve()
    if not source.is_dir():
        raise ValueError(f"Source project does not exist: {source}")
    workspace = RUNS_DIR / state["run_id"] / "project"
    if workspace.exists():
        shutil.rmtree(workspace)
    shutil.copytree(source, workspace)
    update = {"workspace": str(workspace)}
    update.update(emit(state, "prepare_workspace", f"source={source}", f"isolated copy={workspace}"))
    return update


def normalize_ticket(state: BugRunState) -> dict[str, Any]:
    begin_node(state, "normalize_ticket", "manual BugTicket")
    ticket = state["ticket"]
    normalized = {"title": ticket["title"].strip(), "description": ticket["description"].strip(), "source": "manual-demo"}
    update = {"ticket": normalized}
    update.update(emit(state, "normalize_ticket", "manual BugTicket", f"title={normalized['title']}"))
    return update


def triage(state: BugRunState) -> dict[str, Any]:
    begin_node(state, "triage", "normalized ticket")
    if is_real_multi_agent_run(state):
        agent_result = run_codex_specialist(
            state,
            "triage",
            "Triage Agent",
            '''Assess whether the bug report contains enough reproducible evidence for automated repair.
Return JSON with exactly these fields:
{"risk":"low|medium|high","complete":true|false,"domain":"short domain","decision":"investigate|needs_human","reasoning":"brief evidence-based explanation"}.''',
        )
        triage_result = required_artifact_fields("Triage Agent", agent_result["artifact"], {"risk", "complete", "domain", "decision", "reasoning"})
        if triage_result["decision"] not in {"investigate", "needs_human"}:
            raise RuntimeError("Triage Agent returned an unsupported decision")
        output = agent_event_output(agent_result)
    else:
        text = (state["ticket"]["title"] + " " + state["ticket"]["description"]).lower()
        complete = "expected" in text and "actual" in text
        triage_result = {
            "risk": "low" if "discount" in text else "medium",
            "complete": complete,
            "domain": "pricing" if "discount" in text or "coupon" in text else "unknown",
            "decision": "investigate" if complete else "needs_human",
            "reasoning": "simulated triage rule",
        }
        output = json.dumps({"agent_called": False, "artifact": triage_result}, ensure_ascii=False)
    update = {"triage": triage_result}
    update.update(emit(state, "triage", "normalized ticket", output))
    return update


def route_after_triage(state: BugRunState) -> str:
    target = "investigation_supervisor" if state["triage"]["decision"] == "investigate" else "human_required"
    emit_transition(
        state,
        "triage",
        target,
        "bug report has sufficient expected/actual evidence" if target == "investigation_supervisor" else "bug report needs human clarification",
    )
    return "investigate" if target == "investigation_supervisor" else "human_required"


def human_required(state: BugRunState) -> dict[str, Any]:
    begin_node(state, "human_required", "triage result")
    update = {"final_status": "needs_human"}
    update.update(emit(state, "human_required", "triage result", "missing expected/actual evidence"))
    return update


def investigation_supervisor(state: BugRunState) -> dict[str, Any]:
    begin_node(state, "investigation_supervisor", "triage=investigate")
    if is_real_multi_agent_run(state):
        agent_result = run_codex_specialist(
            state,
            "investigation_supervisor",
            "Investigation Supervisor Agent",
            '''Turn the triage decision into an investigation plan. Available specialists are repo_inspector and test_failure_analyst. Select only the specialists justified by this bug, but use both when code evidence and failure reproduction are both needed.
Return JSON with fields {"delegated_agents":["repo_inspector","test_failure_analyst"],"objectives":{"repo_inspector":"...","test_failure_analyst":"..."},"handoff_contract":"what synthesis needs"}.''',
        )
        artifact = required_artifact_fields("Investigation Supervisor Agent", agent_result["artifact"], {"delegated_agents", "objectives", "handoff_contract"})
        plan = artifact["delegated_agents"]
        allowed = {"repo_inspector", "test_failure_analyst"}
        if not isinstance(plan, list) or not plan or any(agent not in allowed for agent in plan):
            raise RuntimeError("Investigation Supervisor Agent returned an invalid delegation plan")
        plan = list(dict.fromkeys(plan))
        output = agent_event_output(agent_result)
    else:
        plan = ["repo_inspector", "test_failure_analyst"]
        output = json.dumps({"agent_called": False, "artifact": {"delegated_agents": plan}}, ensure_ascii=False)
    update = {"investigation_plan": plan}
    update.update(emit(state, "investigation_supervisor", "triage=investigate", output))
    return update


def dispatch_investigation(state: BugRunState) -> list[Send]:
    """Turn the supervisor's runtime plan into LangGraph map tasks."""
    sends: list[Send] = []
    for specialist in state["investigation_plan"]:
        REGISTRY.transition(
            state["run_id"],
            "investigation_supervisor",
            specialist,
            f"supervisor dynamically dispatched {specialist}",
        )
        sends.append(Send("investigation_specialist", {**state, "assignment": specialist}))
    pause_for_visualization(state)
    return sends


def investigation_specialist(state: BugRunState) -> dict[str, Any]:
    specialist = state["assignment"]
    if specialist == "repo_inspector":
        update = repo_inspector(state)
        artifact = update["repo_inspection"]
    elif specialist == "test_failure_analyst":
        update = test_failure_analyst(state)
        artifact = update["test_failure_analysis"]
    else:
        raise RuntimeError(f"Unsupported investigation specialist: {specialist}")
    update["investigation_results"] = [{"specialist": specialist, "artifact": artifact}]
    return update


def repo_inspector(state: BugRunState) -> dict[str, Any]:
    begin_node(state, "repo_inspector", "workspace source")
    if is_real_multi_agent_run(state):
        agent_result = run_codex_specialist(
            state,
            "repo_inspector",
            "Repository Inspector Agent",
            '''Inspect the repository and tests without modifying files. Locate the most likely source of the reported bug.
Return JSON with fields {"target_file":"relative path","files_checked":["..."],"suspicion":"...","evidence":["specific code observations"],"recommended_focus":"..."}.''',
        )
        result = required_artifact_fields("Repository Inspector Agent", agent_result["artifact"], {"target_file", "files_checked", "suspicion", "evidence", "recommended_focus"})
        output = agent_event_output(agent_result)
    else:
        workspace = Path(state["workspace"])
        pricing_file = workspace / "shopping" / "pricing.py"
        source = pricing_file.read_text(encoding="utf-8") if pricing_file.exists() else ""
        result = {
            "target_file": "shopping/pricing.py",
            "suspicion": "discounted_total returns the discount amount" if "cents * discount_percent" in source else "no known pricing pattern found",
            "files_checked": ["shopping/pricing.py", "tests/test_pricing.py"],
            "evidence": ["simulated repository inspection"],
            "recommended_focus": "shopping/pricing.py",
        }
        output = json.dumps({"agent_called": False, "artifact": result}, ensure_ascii=False)
    update = {"repo_inspection": result}
    update.update(emit(state, "repo_inspector", "workspace source", output))
    return update


def test_failure_analyst(state: BugRunState) -> dict[str, Any]:
    begin_node(state, "test_failure_analyst", "baseline test run")
    if is_real_multi_agent_run(state):
        agent_result = run_codex_specialist(
            state,
            "test_failure_analyst",
            "Test Failure Analyst Agent",
            '''Read the existing tests and reproduce the failure. You may run the test command if useful, but do not modify files.
Return JSON with fields {"command":"...","passed":true|false,"failure_excerpt":"...","hypothesis":"...","reproduction":"..."}.''',
        )
        analysis = required_artifact_fields("Test Failure Analyst Agent", agent_result["artifact"], {"command", "passed", "failure_excerpt", "hypothesis", "reproduction"})
        output = agent_event_output(agent_result)
    else:
        result = run_tests(Path(state["workspace"]))
        analysis = {
            "command": result["command"],
            "passed": result["passed"],
            "failure_excerpt": result["output"][-1200:],
            "hypothesis": "discount result should subtract the discount from the original price",
            "reproduction": "discounted_total(10000, 20) returns 2000 but should return 8000",
        }
        output = json.dumps({"agent_called": False, "artifact": analysis}, ensure_ascii=False)
    update = {"test_failure_analysis": analysis}
    update.update(emit(state, "test_failure_analyst", "baseline test run", output))
    return update


def synthesize_investigation(state: BugRunState) -> dict[str, Any]:
    begin_node(state, "synthesize_investigation", "specialist artifacts")
    specialist_artifacts = {
        item["specialist"]: item["artifact"]
        for item in state.get("investigation_results", [])
    }
    if is_real_multi_agent_run(state):
        agent_result = run_codex_specialist(
            state,
            "synthesize_investigation",
            "Investigation Synthesis Agent",
            f'''Reconcile these two specialist artifacts into a repair-ready conclusion.
Supervisor-selected specialist artifacts: {json.dumps(specialist_artifacts, ensure_ascii=False)}
Return JSON with fields {{"root_cause":"...","reproduction":"...","target_file":"relative path","repair_constraints":["..."],"ready_for_fix":true|false}}.''',
        )
        summary = required_artifact_fields("Investigation Synthesis Agent", agent_result["artifact"], {"root_cause", "reproduction", "target_file", "repair_constraints", "ready_for_fix"})
        output = agent_event_output(agent_result)
    else:
        repo_artifact = specialist_artifacts.get("repo_inspector", state.get("repo_inspection", {}))
        test_artifact = specialist_artifacts.get("test_failure_analyst", state.get("test_failure_analysis", {}))
        summary = {
            "root_cause": repo_artifact.get("suspicion", test_artifact.get("hypothesis", "requires investigation")),
            "reproduction": test_artifact.get("reproduction", "repository evidence only"),
            "target_file": repo_artifact.get("target_file", "shopping/pricing.py"),
            "repair_constraints": ["minimal change", "do not modify tests"],
            "ready_for_fix": not test_artifact.get("passed", False),
        }
        output = json.dumps({"agent_called": False, "artifact": summary}, ensure_ascii=False)
    update = {"investigation_summary": summary}
    update.update(emit(state, "synthesize_investigation", "specialist artifacts", output))
    return update


def apply_rule_fix(workspace: Path) -> dict[str, Any]:
    target = workspace / "shopping" / "pricing.py"
    before = target.read_text(encoding="utf-8")
    new = "return cents * (100 - discount_percent) // 100"
    old_patterns = [
        "return cents * discount_percent // 100",
        "return cents * (discount_percent // 2) // 100",
    ]
    old = next((pattern for pattern in old_patterns if pattern in before), None)
    if old is None:
        return {"changed": False, "reason": "expected demo bug pattern not found"}
    target.write_text(before.replace(old, new), encoding="utf-8")
    return {"changed": True, "file": str(target), "summary": "return final price after discount"}


def apply_deliberately_incomplete_demo_fix(workspace: Path) -> dict[str, Any]:
    """Create one reproducible failed patch so the return edge can be demonstrated.

    This is only selected by the dashboard's explicit ``rework_once`` scenario.
    A production fixer never intentionally applies a known-bad patch.
    """
    target = workspace / "shopping" / "pricing.py"
    before = target.read_text(encoding="utf-8")
    old = "return cents * discount_percent // 100"
    new = "return cents * (discount_percent // 2) // 100"
    if old not in before:
        return {"changed": False, "reason": "expected demo bug pattern not found"}
    target.write_text(before.replace(old, new), encoding="utf-8")
    return {
        "changed": True,
        "file": str(target),
        "summary": "intentional demo-only incomplete patch; validation must reject it",
        "demo_only": True,
    }


def run_codex_fix(state: BugRunState) -> dict[str, Any]:
    workspace = Path(state["workspace"])
    ticket = state["ticket"]
    investigation_summary = state["investigation_summary"]
    prompt = f'''You are the Fixer Agent in a local educational demo. Work only inside the current workspace.

Bug report:
Title: {ticket['title']}
Description: {ticket['description']}

Investigation handoff from the other agents:
{json.dumps(investigation_summary, ensure_ascii=False)}

Tasks:
1. Read BUG_REPORT.md and the existing tests.
2. Diagnose and minimally fix the bug in the source code.
3. Run `python3 -m unittest discover -s tests -v`.
4. Do not use network, do not delete unrelated files, and do not change tests merely to hide a failure.
5. Finish with a concise summary of files changed and test result.
'''
    result = run_codex_cli(state, "fixer", "Fixer Agent", prompt, writable=True)
    return {
        "exit_code": result["exit_code"],
        "message": result["message"][-3_000:],
        "command": "codex exec",
        "attempt": result["attempt"],
        "elapsed_seconds": result["elapsed_seconds"],
        "cli_log": result["transcript"],
    }


def fixer(state: BugRunState) -> dict[str, Any]:
    begin_node(state, "fixer", "investigation summary")
    workspace = Path(state["workspace"])
    mode = state["fixer_mode"]
    iteration = state.get("iteration", 0) + 1
    details: dict[str, Any]
    fallback = False
    if state.get("demo_scenario") == "rework_once" and iteration == 1:
        details = apply_deliberately_incomplete_demo_fix(workspace)
        details["command"] = "demo rework scenario"
    elif mode in {"codex", "auto"}:
        details = run_codex_fix(state)
        if details["exit_code"] != 0 and mode == "auto":
            fallback = True
            details["fallback"] = apply_rule_fix(workspace)
    else:
        details = apply_rule_fix(workspace)
        details["command"] = "built-in rule fixer"

    proposal = {
        "iteration": iteration,
        "mode": mode,
        "executor": details.get("command", "unknown"),
        "agent_called": details.get("command") == "codex exec",
        "fallback_used": fallback,
        "details": details,
        "target": "shopping/pricing.py",
    }
    update = {"iteration": iteration, "fix_proposal": proposal}
    execution_report = {
        "mode": mode,
        "iteration": iteration,
        "executor": proposal["executor"],
        "agent_called": proposal["agent_called"],
        "exit_code": details.get("exit_code"),
        "fallback_used": fallback,
    }
    if proposal["agent_called"]:
        execution_report["agent_last_message"] = str(details.get("message", ""))[-500:]
    update.update(
        emit(
            state,
            "fixer",
            "investigation summary",
            json.dumps(execution_report, ensure_ascii=False),
        )
    )
    return update


def run_tests(workspace: Path) -> dict[str, Any]:
    command = [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"]
    completed = subprocess.run(command, cwd=workspace, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60, check=False)
    return {"command": " ".join(command), "passed": completed.returncode == 0, "output": completed.stdout, "exit_code": completed.returncode}


def tester(state: BugRunState) -> dict[str, Any]:
    begin_node(state, "tester", "fixed workspace")
    result = run_tests(Path(state["workspace"]))
    update = {"test_result": result}
    update.update(emit(state, "tester", "fixed workspace", f"passed={result['passed']}, exit_code={result['exit_code']}"))
    return update


def reviewer(state: BugRunState) -> dict[str, Any]:
    begin_node(state, "reviewer", "fixed source")
    if is_real_multi_agent_run(state):
        agent_result = run_codex_specialist(
            state,
            "reviewer",
            "Code Review Agent",
            f'''Review the current source after the Fixer Agent's change. Do not modify files. Check that the implementation addresses this investigation handoff:
{json.dumps(state["investigation_summary"], ensure_ascii=False)}
Return JSON with fields {{"approved":true|false,"summary":"...","files_reviewed":["..."],"concerns":["..."]}}. Approval must be false if the source change does not address the bug or introduces an obvious issue.''',
        )
        result = required_artifact_fields("Code Review Agent", agent_result["artifact"], {"approved", "summary", "files_reviewed", "concerns"})
        output = agent_event_output(agent_result)
    else:
        target = Path(state["workspace"]) / "shopping" / "pricing.py"
        source = target.read_text(encoding="utf-8")
        approved = "(100 - discount_percent)" in source
        result = {
            "approved": approved,
            "summary": "Formula returns remaining price after the discount." if approved else "Pricing formula still appears incorrect.",
            "files_reviewed": ["shopping/pricing.py"],
            "concerns": [] if approved else ["formula is still incorrect"],
        }
        output = json.dumps({"agent_called": False, "artifact": result}, ensure_ascii=False)
    update = {"review_result": result}
    update.update(emit(state, "reviewer", "fixed source", output))
    return update


def quality_gate(state: BugRunState) -> dict[str, Any]:
    begin_node(state, "quality_gate", "test + review")
    passed = state["test_result"]["passed"] and state["review_result"]["approved"]
    final = "ready_for_review" if passed else "rework"
    update = {"final_status": final}
    update.update(emit(state, "quality_gate", "test + review", f"decision={final}"))
    return update


def route_after_validation(state: BugRunState) -> str:
    if state["final_status"] == "ready_for_review":
        emit_transition(state, "quality_gate", "finalize", "test and review both passed")
        return "finalize"
    if state.get("iteration", 0) < state.get("max_iterations", 2):
        emit_transition(
            state,
            "quality_gate",
            "fixer",
            f"validation rejected iteration {state.get('iteration', 0)}; return to fixer",
        )
        return "fix"
    emit_transition(state, "quality_gate", "max_iterations_reached", "retry budget exhausted")
    return "max_iterations_reached"


def max_iterations_reached(state: BugRunState) -> dict[str, Any]:
    begin_node(state, "max_iterations_reached", "quality gate failed")
    update = {"final_status": "needs_human"}
    update.update(emit(state, "max_iterations_reached", "quality gate failed", "manual intervention required"))
    return update


def finalize(state: BugRunState) -> dict[str, Any]:
    begin_node(state, "finalize", "validated artifacts")
    update = {"final_status": state.get("final_status", "ready_for_review")}
    update.update(emit(state, "finalize", "validated artifacts", f"workspace={state['workspace']}"))
    return update


def make_triage_graph():
    builder = StateGraph(BugRunState)
    builder.add_node("normalize_ticket", normalize_ticket)
    builder.add_node("triage", triage)
    builder.add_edge(START, "normalize_ticket")
    builder.add_edge("normalize_ticket", "triage")
    builder.add_edge("triage", END)
    return builder.compile()


def make_investigation_graph():
    builder = StateGraph(BugRunState)
    builder.add_node("investigation_supervisor", investigation_supervisor)
    builder.add_node("investigation_specialist", investigation_specialist)
    builder.add_node("synthesize_investigation", synthesize_investigation)
    builder.add_edge(START, "investigation_supervisor")
    builder.add_conditional_edges("investigation_supervisor", dispatch_investigation, ["investigation_specialist"])
    builder.add_edge("investigation_specialist", "synthesize_investigation")
    builder.add_edge("synthesize_investigation", END)
    return builder.compile()


def make_fix_graph():
    builder = StateGraph(BugRunState)
    builder.add_node("fixer", fixer)
    builder.add_edge(START, "fixer")
    builder.add_edge("fixer", END)
    return builder.compile()


def make_validation_graph():
    builder = StateGraph(BugRunState)
    builder.add_node("tester", tester)
    builder.add_node("reviewer", reviewer)
    builder.add_node("quality_gate", quality_gate)
    builder.add_edge(START, "tester")
    builder.add_edge(START, "reviewer")
    builder.add_edge(["tester", "reviewer"], "quality_gate")
    builder.add_edge("quality_gate", END)
    return builder.compile()


def build_graph():
    triage_graph = make_triage_graph()
    investigation_graph = make_investigation_graph()
    fix_graph = make_fix_graph()
    validation_graph = make_validation_graph()

    builder = StateGraph(BugRunState)
    builder.add_node("prepare_workspace", prepare_workspace)
    builder.add_node("triage", triage_graph)
    builder.add_node("human_required", human_required)
    builder.add_node("investigate", investigation_graph)
    builder.add_node("fix", fix_graph)
    builder.add_node("validate", validation_graph)
    builder.add_node("max_iterations_reached", max_iterations_reached)
    builder.add_node("finalize", finalize)
    builder.add_edge(START, "prepare_workspace")
    builder.add_edge("prepare_workspace", "triage")
    builder.add_conditional_edges("triage", route_after_triage, {"investigate": "investigate", "human_required": "human_required"})
    builder.add_edge("human_required", END)
    builder.add_edge("investigate", "fix")
    builder.add_edge("fix", "validate")
    builder.add_conditional_edges("validate", route_after_validation, {"fix": "fix", "finalize": "finalize", "max_iterations_reached": "max_iterations_reached"})
    builder.add_edge("max_iterations_reached", END)
    builder.add_edge("finalize", END)
    return builder.compile()


GRAPH = build_graph()


def new_run_state(
    source_project: str,
    title: str,
    description: str,
    fixer_mode: Literal["codex", "rules", "auto"] = "auto",
    demo_scenario: Literal["happy", "rework_once"] = "happy",
    visual_delay_ms: int = 0,
    agent_mode: Literal["codex", "simulated"] = "simulated",
) -> BugRunState:
    return {
        "run_id": uuid.uuid4().hex[:12],
        "source_project": source_project,
        "ticket": {"title": title, "description": description},
        "agent_mode": agent_mode,
        "fixer_mode": fixer_mode,
        "demo_scenario": demo_scenario,
        "visual_delay_ms": visual_delay_ms,
        "iteration": 0,
        "max_iterations": 2,
    }


def run_workflow(initial_state: BugRunState) -> dict[str, Any]:
    run_id = initial_state["run_id"]
    REGISTRY.start(run_id, initial_state)
    try:
        final_state = GRAPH.invoke(initial_state, {"recursion_limit": 30})
        REGISTRY.finish(run_id, final_state, final_state.get("final_status", "finished"))
        return final_state
    except Exception as exc:  # Dashboard needs a visible failure rather than a silent worker crash.
        error = "".join(traceback.format_exception(exc))
        REGISTRY.fail(run_id, error, str(exc))
        raise


def graph_mermaid() -> str:
    return GRAPH.get_graph().draw_mermaid()
