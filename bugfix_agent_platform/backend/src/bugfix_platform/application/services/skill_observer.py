"""Hermes Skill 隔离与学习效果观测服务。"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_IGNORED_DIRS = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}


class SkillObserver:
    """扫描项目 Skill 与 Hermes 生成 Skill，记录运行前后差异。

    该服务只做确定性文件观测，不判断模型是否真的“理解并复用”了某个 Skill。
    真正的复用证据需要后续结合 Hermes 事件、工具调用或 Prompt 上下文继续增强。
    """

    def __init__(self, project_root: Path, generated_root: Path) -> None:
        self._project_root = project_root.resolve()
        self._generated_root = generated_root.resolve()

    @property
    def project_root(self) -> Path:
        """返回版本受控、只读挂载的项目 Skill 根目录。"""

        return self._project_root

    @property
    def generated_root(self) -> Path:
        """返回 Hermes 自主生成 Skill 的宿主机观测目录。"""

        return self._generated_root

    def begin_run(self, run_id: str) -> dict[str, Any]:
        """记录 Run 启动时的 Skill 快照。"""

        project_snapshot = self._snapshot(self._project_root, "project")
        generated_snapshot = self._snapshot(self._generated_root, "generated")
        return {
            "run_id": run_id,
            "status": "observing",
            "project_root": str(self._project_root),
            "generated_root": str(self._generated_root),
            "started_at": _now(),
            "project_before": project_snapshot,
            "generated_before": generated_snapshot,
            "summary": {
                "project_skill_count": len(project_snapshot["files"]),
                "generated_skill_count_before": len(generated_snapshot["files"]),
                "generated_added_count": 0,
                "generated_modified_count": 0,
                "generated_removed_count": 0,
                "project_mutated": False,
                "conflict_count": 0,
            },
            "events": [],
            "warnings": [
                *project_snapshot["warnings"],
                *generated_snapshot["warnings"],
            ],
        }

    def complete_run(self, run_id: str, observation: dict[str, Any] | None) -> dict[str, Any]:
        """记录 Run 当前时刻的 Skill 差异，可被多次调用并覆盖最新结果。"""

        baseline = observation or self.begin_run(run_id)
        project_before = _files_by_path(baseline.get("project_before", {}))
        generated_before = _files_by_path(baseline.get("generated_before", {}))
        project_after = self._snapshot(self._project_root, "project")
        generated_after = self._snapshot(self._generated_root, "generated")

        generated_delta = _diff_files(generated_before, _files_by_path(generated_after))
        project_delta = _diff_files(project_before, _files_by_path(project_after))
        conflicts = _find_conflicts(project_after["files"], generated_after["files"])
        project_mutated = bool(
            project_delta["added"] or project_delta["modified"] or project_delta["removed"]
        )
        generated_changed = bool(
            generated_delta["added"]
            or generated_delta["modified"]
            or generated_delta["removed"]
        )
        events = [
            *[
                {
                    "kind": "generated_skill_added",
                    "path": item["path"],
                    "sha256": item["sha256"],
                }
                for item in generated_delta["added"]
            ],
            *[
                {
                    "kind": "generated_skill_modified",
                    "path": item["path"],
                    "before_sha256": item["before_sha256"],
                    "after_sha256": item["sha256"],
                }
                for item in generated_delta["modified"]
            ],
            *[
                {
                    "kind": "generated_skill_removed",
                    "path": item["path"],
                    "before_sha256": item["sha256"],
                }
                for item in generated_delta["removed"]
            ],
        ]

        return {
            **baseline,
            "run_id": run_id,
            "status": "completed",
            "completed_at": _now(),
            "project_after": project_after,
            "generated_after": generated_after,
            "generated_delta": generated_delta,
            "project_delta": project_delta,
            "conflicts": conflicts,
            "events": events,
            "warnings": [
                *baseline.get("warnings", []),
                *project_after["warnings"],
                *generated_after["warnings"],
            ],
            "summary": {
                "project_skill_count": len(project_after["files"]),
                "generated_skill_count_before": len(generated_before),
                "generated_skill_count_after": len(generated_after["files"]),
                "generated_added_count": len(generated_delta["added"]),
                "generated_modified_count": len(generated_delta["modified"]),
                "generated_removed_count": len(generated_delta["removed"]),
                "generated_changed": generated_changed,
                "project_mutated": project_mutated,
                "conflict_count": len(conflicts),
            },
        }

    def _snapshot(self, root: Path, kind: str) -> dict[str, Any]:
        warnings: list[dict[str, str]] = []
        if not root.exists():
            return {
                "kind": kind,
                "root": str(root),
                "exists": False,
                "captured_at": _now(),
                "files": [],
                "warnings": [
                    {
                        "code": "SKILL_ROOT_MISSING",
                        "message": f"{kind} Skill 目录不存在：{root}",
                    }
                ],
            }
        if not root.is_dir():
            return {
                "kind": kind,
                "root": str(root),
                "exists": False,
                "captured_at": _now(),
                "files": [],
                "warnings": [
                    {
                        "code": "SKILL_ROOT_NOT_DIRECTORY",
                        "message": f"{kind} Skill 路径不是目录：{root}",
                    }
                ],
            }

        files: list[dict[str, Any]] = []
        for path in sorted(root.rglob("*")):
            if _should_skip(path, root) or not path.is_file():
                continue
            try:
                stat = path.stat()
                files.append(
                    {
                        "path": path.relative_to(root).as_posix(),
                        "size_bytes": stat.st_size,
                        "sha256": _sha256(path),
                        "modified_at": datetime.fromtimestamp(
                            stat.st_mtime,
                            tz=UTC,
                        ).isoformat(),
                    }
                )
            except OSError as exc:
                warnings.append(
                    {
                        "code": "SKILL_FILE_UNREADABLE",
                        "message": f"无法读取 {path}: {exc}",
                    }
                )
        return {
            "kind": kind,
            "root": str(root),
            "exists": True,
            "captured_at": _now(),
            "files": files,
            "warnings": warnings,
        }


def _diff_files(
    before: dict[str, dict[str, Any]],
    after: dict[str, dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    added = [after[path] for path in sorted(after.keys() - before.keys())]
    removed = [before[path] for path in sorted(before.keys() - after.keys())]
    modified: list[dict[str, Any]] = []
    for path in sorted(before.keys() & after.keys()):
        if before[path].get("sha256") != after[path].get("sha256"):
            modified.append(
                {
                    **after[path],
                    "before_sha256": before[path].get("sha256", ""),
                }
            )
    return {"added": added, "modified": modified, "removed": removed}


def _find_conflicts(
    project_files: list[dict[str, Any]],
    generated_files: list[dict[str, Any]],
) -> list[dict[str, str]]:
    project_by_path = _files_by_path({"files": project_files})
    generated_by_path = _files_by_path({"files": generated_files})
    conflicts: list[dict[str, str]] = []
    for path in sorted(project_by_path.keys() & generated_by_path.keys()):
        conflicts.append(
            {
                "path": path,
                "project_sha256": str(project_by_path[path].get("sha256", "")),
                "generated_sha256": str(generated_by_path[path].get("sha256", "")),
            }
        )
    return conflicts


def _files_by_path(snapshot: dict[str, Any]) -> dict[str, dict[str, Any]]:
    files = snapshot.get("files", [])
    if not isinstance(files, list):
        return {}
    return {
        str(item["path"]): item
        for item in files
        if isinstance(item, dict) and isinstance(item.get("path"), str)
    }


def _should_skip(path: Path, root: Path) -> bool:
    try:
        relative = path.relative_to(root)
    except ValueError:
        return True
    return any(part in _IGNORED_DIRS for part in relative.parts)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _now() -> str:
    return datetime.now(tz=UTC).isoformat()
