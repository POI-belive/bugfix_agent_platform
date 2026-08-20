"""Agent Spec、Prompt 与 Schema 资源测试。"""

from bugfix_platform.agents.catalog import AgentCatalog
from bugfix_platform.config import get_settings


def test_all_agent_resources_load_and_render() -> None:
    """修改 YAML 或 Prompt 时应立即发现路径和模板错误。"""

    catalog = AgentCatalog(get_settings().resource_root)
    common = {
        "bug": {
            "title": "测试 Bug",
            "description": "描述",
            "reproduction_steps": [],
            "expected_behavior": None,
            "actual_behavior": None,
        },
        "workspace": {"agent_path": "/workspace-data/run/project"},
        "workspace_snapshot": {
            "root": "/workspace-data/run/project",
            "files": [],
            "file_count": 0,
            "truncated": False,
        },
        "triage": {},
        "investigation_task": {"id": "task", "focus": "代码", "question": "原因"},
        "investigation_results": [],
        "validation_feedback": [],
        "iteration": 1,
        "repair_plan": {},
        "code_repair": {},
        "repair": {},
        "workspace_diff": "",
        "actual_changed_files": [],
        "test_report": {"passed": True, "exit_code": 0},
    }
    for agent_id in (
        "triage",
        "supervisor",
        "investigator",
        "repair_supervisor",
        "fixer",
        "test_engineer",
        "reviewer",
        "test_reviewer",
    ):
        spec = catalog.get(agent_id)
        system, task = catalog.render(agent_id, common)
        schema = catalog.output_schema(agent_id)
        assert spec.profile == "bugfix-shared"
        assert system.strip()
        assert task.strip()
        assert schema["type"] == "object"
