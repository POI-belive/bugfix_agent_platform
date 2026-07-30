"""自有前端展示接口测试。"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

import bugfix_platform.webapp as webapp
from bugfix_platform.config import get_settings
from bugfix_platform.webapp import app


def test_projects_only_return_allowed_root_children(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """项目列表只暴露白名单根目录内的一级目录。"""

    project = tmp_path / "sample_bug"
    project.mkdir()
    (project / "BUG.md").write_text(
        "# 示例项目\n\n用于测试前端项目选择。",
        encoding="utf-8",
    )
    monkeypatch.setenv("BUGFIX_LOCAL_PROJECTS_ROOT", str(tmp_path))
    get_settings.cache_clear()

    response = TestClient(app).get("/platform/api/v1/projects")

    assert response.status_code == 200
    assert response.json()["items"] == [
        {
            "id": "sample_bug",
            "label": "示例项目",
            "relative_path": "sample_bug",
            "language": "python",
            "description": "用于测试前端项目选择。",
            "default_test_command": ["python", "-m", "pytest", "-q"],
        }
    ]
    get_settings.cache_clear()


def test_ui_definition_contains_parent_and_subgraph_nodes() -> None:
    """UI 定义必须同时覆盖父图阶段和子图 Agent。"""

    response = TestClient(app).get(
        "/platform/api/v1/workflows/bugfix/ui-definition"
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["workflow_id"] == "bugfix"
    assert payload["graph_version"].startswith("sha256:")
    assert payload["nodes"]["repair"]["kind"] == "subgraph"
    assert payload["nodes"]["repair/fixer_agent"]["parent_id"] == "repair"


def test_artifact_path_rejects_invalid_run_id() -> None:
    """产物接口不得接受路径穿越或任意目录。"""

    response = TestClient(app).get(
        "/platform/api/v1/runs/not-a-run-id/artifacts"
    )

    assert response.status_code == 400


def test_artifact_list_and_read(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """只读接口可以列出并读取当前 Run 的文本产物。"""

    run_id = "a" * 32
    monkeypatch.setenv("BUGFIX_RUNTIME_ROOT", str(tmp_path))
    get_settings.cache_clear()
    artifact_dir = tmp_path / "artifacts" / run_id
    artifact_dir.mkdir(parents=True)
    (artifact_dir / "changes.patch").write_text("diff --git a/a b/a\n", encoding="utf-8")

    client = TestClient(app)
    list_response = client.get(f"/platform/api/v1/runs/{run_id}/artifacts")
    read_response = client.get(
        f"/platform/api/v1/runs/{run_id}/artifacts/changes.patch"
    )

    assert list_response.status_code == 200
    assert list_response.json()["items"][0]["id"] == "changes.patch"
    assert read_response.status_code == 200
    assert read_response.text.startswith("diff --git")
    get_settings.cache_clear()


def test_model_config_update_masks_secret_and_writes_files(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """模型配置接口只回传掩码，并写入网关热更新配置。"""

    gateway_config = tmp_path / "model-gateway" / "config.json"
    monkeypatch.setattr(webapp, "default_gateway_config_path", lambda: gateway_config)

    response = TestClient(app).put(
        "/platform/api/v1/model-config",
        json={
            "provider": "openai",
            "api_key": "sk-test-123456",
            "base_url": "https://api.openai.com",
            "model": "gpt-5.1",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["api_key_configured"] is True
    assert payload["api_key_hint"] == "已配置，末尾 3456"
    assert "sk-test" not in response.text
    assert payload["restart_required"] is False
    stored = json.loads(gateway_config.read_text(encoding="utf-8"))
    assert stored == {
        "provider": "openai",
        "api_key": "sk-test-123456",
        "base_url": "https://api.openai.com",
        "model": "gpt-5.1",
        "anthropic_version": "2023-06-01",
    }
