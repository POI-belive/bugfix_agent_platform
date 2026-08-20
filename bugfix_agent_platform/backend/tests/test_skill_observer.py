"""Hermes Skill 观测与隔离测试。"""

from __future__ import annotations

from pathlib import Path

from bugfix_platform.application.services.skill_observer import SkillObserver


def test_skill_observer_detects_generated_skill_changes(tmp_path: Path) -> None:
    """运行后新增或修改的 Hermes 生成 Skill 必须被记录。"""

    project_root = tmp_path / "project-skills"
    generated_root = tmp_path / "generated-skills"
    project_root.mkdir()
    generated_root.mkdir()
    (project_root / "python-bugfix.md").write_text("项目经验", encoding="utf-8")
    reusable = generated_root / "division.md"
    reusable.write_text("旧经验", encoding="utf-8")
    observer = SkillObserver(project_root=project_root, generated_root=generated_root)

    baseline = observer.begin_run("run-1")
    reusable.write_text("更新后的经验", encoding="utf-8")
    (generated_root / "zero-division.md").write_text("新经验", encoding="utf-8")

    completed = observer.complete_run("run-1", baseline)

    assert completed["summary"]["generated_added_count"] == 1
    assert completed["summary"]["generated_modified_count"] == 1
    assert completed["summary"]["project_mutated"] is False
    assert completed["generated_delta"]["added"][0]["path"] == "zero-division.md"
    assert completed["generated_delta"]["modified"][0]["path"] == "division.md"
    assert {event["kind"] for event in completed["events"]} == {
        "generated_skill_added",
        "generated_skill_modified",
    }


def test_skill_observer_flags_project_skill_mutation_and_conflict(tmp_path: Path) -> None:
    """项目 Skill 应保持只读；与 generated 同名时要提示冲突。"""

    project_root = tmp_path / "project-skills"
    generated_root = tmp_path / "generated-skills"
    project_root.mkdir()
    generated_root.mkdir()
    project_skill = project_root / "python-bugfix.md"
    project_skill.write_text("项目经验 v1", encoding="utf-8")
    (generated_root / "python-bugfix.md").write_text("生成经验", encoding="utf-8")
    observer = SkillObserver(project_root=project_root, generated_root=generated_root)

    baseline = observer.begin_run("run-2")
    project_skill.write_text("项目经验被错误修改", encoding="utf-8")

    completed = observer.complete_run("run-2", baseline)

    assert completed["summary"]["project_mutated"] is True
    assert completed["project_delta"]["modified"][0]["path"] == "python-bugfix.md"
    assert completed["summary"]["conflict_count"] == 1
    assert completed["conflicts"][0]["path"] == "python-bugfix.md"
