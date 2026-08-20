"""M6 真实 Bug 样例验收测试。"""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from bugfix_platform.application.ports.agent_runtime import AgentRequest
from bugfix_platform.workflows.bugfix.graph import build_graph


@pytest.fixture(autouse=True)
def clear_sample_modules() -> Iterator[None]:
    """避免样例包在不同测试之间被 Python 模块缓存污染。"""

    yield
    for module_name in [
        "calculator",
        "calculator.core",
        "texttools",
        "texttools.slug",
        "shopcart",
        "shopcart.cart",
        "statslite",
        "statslite.summary",
    ]:
        sys.modules.pop(module_name, None)


@pytest.mark.parametrize(
    ("project", "package", "assert_bug"),
    [
        (
            "division_bug",
            "calculator",
            lambda module: module.safe_divide(10, 0) == 0,
        ),
        (
            "slug_normalizer",
            "texttools",
            lambda module: module.slugify(" Hello,  AI   World!! ") != "hello-ai-world",
        ),
        (
            "price_cart",
            "shopcart",
            lambda module: module.cart_total(
                [{"name": "book", "price": 12.5, "quantity": 3}]
            )
            == 12.5,
        ),
        (
            "ambiguous_stats_bug",
            "statslite",
            lambda module: module.average([]) == 0.0,
        ),
    ],
)
def test_m6_sample_projects_contain_real_bug(
    sample_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    project: str,
    package: str,
    assert_bug,
) -> None:
    """样例项目源码本身必须保留真实缺陷，工作流只能修改隔离副本。"""

    monkeypatch.syspath_prepend(str(sample_root / project / "src"))

    module = importlib.import_module(package)

    assert assert_bug(module)
    assert (sample_root / project / "BUG.md").is_file()


@pytest.mark.asyncio
async def test_m6_happy_path_sample_generates_patch_and_summary(
    install_container,
) -> None:
    """M6 Happy Path：除零样例应修复到人工审批，并在批准后交付产物。"""

    install_container()
    graph = build_graph(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "m6-division-happy"}}

    waiting = await graph.ainvoke(_input("division_bug"), config)

    assert waiting["__interrupt__"][0].value["kind"] == "patch_approval"
    assert waiting["iteration"] == 1
    assert waiting["quality_gate_report"]["passed"] is True
    assert waiting["skill_observation"]["status"] == "completed"

    completed = await graph.ainvoke(Command(resume={"approved": True}), config)

    assert completed["final_status"] == "approved"
    assert Path(completed["artifact_refs"]["patch"]).is_file()
    assert Path(completed["artifact_refs"]["summary"]).is_file()


@pytest.mark.asyncio
async def test_m6_failed_tests_trigger_rework_on_slug_sample(
    install_container,
) -> None:
    """M6 返工路径：第一次测试失败后，Slug 样例应进入第二轮再等待审批。"""

    install_container(test_outcomes=[False, True])
    graph = build_graph(checkpointer=InMemorySaver())

    waiting = await graph.ainvoke(
        _input(
            "slug_normalizer",
            title="Slug 结果包含重复连字符",
            description="复杂标题生成 URL slug 时，会出现连续或首尾连字符。",
        ),
        {"configurable": {"thread_id": "m6-slug-rework"}},
    )

    assert waiting["iteration"] == 2
    assert waiting["test_report"]["passed"] is True
    assert waiting["__interrupt__"][0].value["kind"] == "patch_approval"
    assert waiting["code_repair"]["changed_files"] == ["src/texttools/slug.py"]
    assert waiting["test_repair"]["changed_files"] == ["tests/test_slug.py"]


@pytest.mark.asyncio
async def test_m6_sparse_input_can_request_human_information_then_continue(
    install_container,
) -> None:
    """M6 信息不足路径：模糊输入先请求补充，补充后进入修复审批。"""

    calls = 0

    def triage_responder(_: AgentRequest) -> dict[str, Any]:
        nonlocal calls
        calls += 1
        return {
            "ready": calls > 1,
            "risk_level": "medium",
            "normalized_bug": "报表平均值空数据语义不明确",
            "missing_information": [] if calls > 1 else ["请确认无数据时的期望行为"],
            "reasoning": "首次输入极少，但项目 BUG.md 提供了调查方向；仍请求人工确认。",
        }

    install_container(responders={"triage": triage_responder})
    graph = build_graph(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "m6-ambiguous-info"}}

    needs_info = await graph.ainvoke(
        {
            "project_path": "ambiguous_stats_bug",
            "test_command": ["python", "-m", "pytest", "-q"],
        },
        config,
    )

    assert needs_info["__interrupt__"][0].value["kind"] == "bug_information_required"

    waiting = await graph.ainvoke(
        Command(
            resume={
                "additional_description": "无数据平均值应抛出 ValueError，而不是显示 0。",
            }
        ),
        config,
    )

    assert waiting["__interrupt__"][0].value["kind"] == "patch_approval"
    assert waiting["code_repair"]["changed_files"] == ["src/statslite/summary.py"]
    assert "人工补充" in waiting["bug"]["description"]


@pytest.mark.asyncio
async def test_m6_reviewer_rejection_returns_price_cart_to_repair_team(
    install_container,
) -> None:
    """M6 Reviewer 拒绝路径：第一次审查拒绝后必须完整返工，第二轮再审批。"""

    calls = 0

    def reviewer_responder(_: AgentRequest) -> dict[str, Any]:
        nonlocal calls
        calls += 1
        if calls == 1:
            return {
                "approved": False,
                "summary": "第一次审查拒绝：请确认缺省 quantity 的行为。",
                "findings": ["缺少 quantity 缺省为 1 的回归测试。"],
            }
        return {
            "approved": True,
            "summary": "第二轮审查通过。",
            "findings": [],
        }

    install_container(responders={"reviewer": reviewer_responder})
    graph = build_graph(checkpointer=InMemorySaver())

    waiting = await graph.ainvoke(
        _input(
            "price_cart",
            title="购物车总价没有乘以数量",
            description="商品数量大于 1 时，总价只计算了一件商品。",
        ),
        {"configurable": {"thread_id": "m6-price-reviewer-rework"}},
    )

    assert calls == 2
    assert waiting["iteration"] == 2
    assert waiting["__interrupt__"][0].value["kind"] == "patch_approval"
    assert waiting["code_repair"]["changed_files"] == ["src/shopcart/cart.py"]
    assert waiting["test_repair"]["changed_files"] == ["tests/test_cart.py"]


def _input(
    project_path: str,
    *,
    title: str = "除零错误被静默吞掉",
    description: str = "safe_divide(10, 0) 应抛出 ValueError，当前返回 0。",
) -> dict[str, Any]:
    return {
        "project_path": project_path,
        "bug_title": title,
        "bug_description": description,
        "test_command": ["python", "-m", "pytest", "-q"],
    }
