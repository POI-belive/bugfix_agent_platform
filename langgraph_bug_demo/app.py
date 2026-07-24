from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel

from workflow import BASE_DIR, REGISTRY, graph_mermaid, new_run_state, run_workflow


app = FastAPI(title="LangGraph Bug Fix Demo")


class StartRunRequest(BaseModel):
    source_project: str
    title: str
    description: str
    fixer_mode: Literal["codex", "rules", "auto"] = "auto"
    agent_mode: Literal["codex", "simulated"] = "codex"
    demo_scenario: Literal["happy", "rework_once"] = "happy"
    visual_delay_ms: Literal[0, 250, 500, 800] = 500


def run_in_background(state: dict) -> None:
    try:
        run_workflow(state)
    except Exception:
        # The full exception is persisted in RunRegistry and rendered by the UI.
        pass


@app.get("/api/default-project")
def default_project() -> dict[str, str]:
    return {"path": str(BASE_DIR / "sample_bug_project")}


@app.get("/api/graph")
def graph() -> dict[str, str]:
    return {"mermaid": graph_mermaid()}


@app.post("/api/runs")
def start_run(request: StartRunRequest) -> dict[str, str]:
    if not Path(request.source_project).expanduser().is_dir():
        raise HTTPException(status_code=400, detail="Source project path does not exist")
    state = new_run_state(
        request.source_project,
        request.title,
        request.description,
        request.fixer_mode,
        request.demo_scenario,
        request.visual_delay_ms,
        request.agent_mode,
    )
    worker = threading.Thread(target=run_in_background, args=(state,), daemon=True)
    worker.start()
    return {"run_id": state["run_id"]}


@app.get("/api/runs/{run_id}")
def get_run(run_id: str) -> dict:
    run = REGISTRY.get(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


@app.get("/api/runs/{run_id}/events")
def stream_run_events(run_id: str) -> StreamingResponse:
    """Push registry changes to the browser without waiting for a polling interval."""

    def event_stream():
        revision = -1
        status = ""
        for _ in range(3_600):  # Fifteen minutes at 250ms, enough for a full real-agent demo.
            run = REGISTRY.get(run_id)
            if run is None:
                yield "event: error\ndata: {\"detail\": \"run not found\"}\n\n"
                return
            current_revision = int(run.get("revision", len(run.get("events", []))))
            current_status = str(run.get("status", "running"))
            if current_revision != revision or current_status != status:
                yield f"event: run\ndata: {json.dumps(run, ensure_ascii=False, default=str)}\n\n"
                revision = current_revision
                status = current_status
            if current_status != "running":
                return
            time.sleep(0.25)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return HTML


HTML = r'''<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>LangGraph 多智能体 Bug 修复 Demo</title>
  <style>
    :root { color-scheme: dark; --bg:#0a1020; --surface:#111a2e; --surface-2:#16213a; --ink:#e7edf8; --muted:#9aa9c2; --line:#2a3959; --blue:#67c5ff; --mint:#58d6b3; --amber:#ffc56b; --red:#ff8787; --violet:#aeb4ff; --radius:12px; }
    * { box-sizing:border-box; }
    body { margin:0; background:var(--bg); color:var(--ink); font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif; }
    button,input,textarea,select { font:inherit; }
    header { max-width:1500px; margin:auto; padding:30px 28px 20px; display:flex; align-items:flex-end; justify-content:space-between; gap:20px; }
    h1,h2,h3,p { margin:0; } h1 { font-size:clamp(25px,3vw,38px); letter-spacing:-.04em; } h2 { font-size:15px; } h3 { font-size:13px; }
    .intro { margin-top:8px; max-width:710px; color:var(--muted); line-height:1.55; }
    .run-chip { padding:8px 11px; border:1px solid var(--line); border-radius:999px; color:var(--muted); font:12px ui-monospace,SFMono-Regular,Menlo,monospace; white-space:nowrap; }
    main { max-width:1500px; margin:auto; padding:0 28px 52px; display:grid; gap:16px; }
    .panel { border:1px solid var(--line); border-radius:var(--radius); background:var(--surface); }
    .setup { padding:16px; display:grid; grid-template-columns:1.8fr 1fr 1fr auto; gap:12px; align-items:end; }
    .wide { grid-column:span 2; }
    label { display:grid; gap:6px; font-size:12px; color:var(--muted); }
    input,textarea,select { width:100%; color:var(--ink); border:1px solid #3b4e73; border-radius:8px; background:#0d1629; padding:10px; outline:none; }
    textarea { min-height:74px; resize:vertical; } input:focus,textarea:focus,select:focus { border-color:var(--blue); box-shadow:0 0 0 3px #67c5ff20; }
    button { min-height:40px; padding:10px 16px; border:1px solid #82d3ff; border-radius:8px; background:var(--blue); color:#07101e; font-weight:760; cursor:pointer; white-space:nowrap; }
    button:hover { filter:brightness(1.07); } button:active { transform:translateY(1px); } button:disabled { opacity:.55; cursor:wait; }
    .graph-panel { overflow:hidden; }
    .graph-head { padding:16px 18px 10px; display:flex; align-items:center; justify-content:space-between; gap:16px; }
    .graph-help { color:var(--muted); font-size:12px; line-height:1.45; }
    .legend { display:flex; flex-wrap:wrap; gap:12px; color:var(--muted); font-size:11px; }
    .key { display:flex; align-items:center; gap:5px; }.key i { width:9px; height:9px; border-radius:50%; background:#51617d; }.key .done { background:var(--mint); }.key .now { background:var(--blue); }.key .loop { background:var(--red); }
    .graph-scroll { overflow:auto; border-top:1px solid var(--line); }
    .graph-canvas { position:relative; width:1420px; height:720px; background:#0d1629; isolation:isolate; }
    .subgraph { position:absolute; border:1px dashed #405372; border-radius:var(--radius); background:#111a2e66; z-index:1; }
    .subgraph b { position:absolute; left:12px; top:10px; color:#b8c6de; font-size:12px; letter-spacing:.02em; }
    .subgraph span { position:absolute; left:12px; top:30px; color:#7385a3; font-size:11px; }
    .triage-box { left:190px; top:240px; width:286px; height:158px; }.investigation-box { left:500px; top:34px; width:400px; height:300px; }.fix-box { left:588px; top:382px; width:190px; height:142px; }.validation-box { left:856px; top:352px; width:330px; height:210px; }
    svg { position:absolute; inset:0; width:100%; height:100%; z-index:0; overflow:visible; }.edge { fill:none; stroke:#3d4e70; stroke-width:2; marker-end:url(#arrow); }.edge.rework { stroke:#8d4d58; stroke-dasharray:7 6; }.edge.complete { stroke:#6da7bd; }.edge.active { stroke:var(--blue); stroke-width:3; }.edge.active.rework { stroke:var(--red); }
    .edge-label { fill:#91a2bf; font-size:11px; }.edge-label.rework { fill:#ff9a9a; }
    .node { position:absolute; z-index:2; width:132px; min-height:58px; padding:10px 9px; border:1px solid #435677; border-radius:10px; background:#16213a; color:#dce7fa; text-align:left; cursor:pointer; transition:transform .16s ease,border-color .16s ease,box-shadow .16s ease,background .16s ease; }
    .node:hover { transform:translateY(-2px); border-color:#7898c9; }.node:focus-visible { outline:3px solid #67c5ff66; outline-offset:2px; }.node .role { display:block; color:#91a3bf; font-size:10px; margin-bottom:3px; }.node .label { display:block; font-size:12px; font-weight:720; line-height:1.25; }.node .count { float:right; color:#80e6c7; font:10px ui-monospace,SFMono-Regular,Menlo,monospace; }.node.done { border-color:#4fa990; background:#12362f; }.node.active { border-color:var(--blue); background:#12344a; box-shadow:0 0 0 3px #67c5ff22; }.node.failed { border-color:var(--red); background:#3a2028; }.node.selected { outline:2px solid var(--amber); outline-offset:2px; }
    [data-node="prepare_workspace"] { left:28px; top:290px; }.node[data-node="normalize_ticket"] { left:220px; top:298px; }.node[data-node="triage"] { left:365px; top:298px; }.node[data-node="human_required"] { left:342px; top:500px; }.node[data-node="investigation_supervisor"] { left:632px; top:75px; }.node[data-node="repo_inspector"] { left:525px; top:180px; }.node[data-node="test_failure_analyst"] { left:748px; top:180px; }.node[data-node="synthesize_investigation"] { left:637px; top:258px; }.node[data-node="fixer"] { left:618px; top:432px; }.node[data-node="tester"] { left:875px; top:405px; }.node[data-node="reviewer"] { left:1030px; top:405px; }.node[data-node="quality_gate"] { left:952px; top:498px; }.node[data-node="finalize"] { left:1222px; top:445px; }.node[data-node="max_iterations_reached"] { left:1216px; top:595px; }
    .replay-bar { padding:13px 18px; border-top:1px solid var(--line); display:grid; grid-template-columns:auto 1fr auto; gap:12px; align-items:center; }.replay-bar input { padding:0; accent-color:var(--blue); }.replay-bar span { color:var(--muted); font-size:12px; white-space:nowrap; }
    .status-grid { display:grid; grid-template-columns:1.25fr .75fr; gap:16px; }.content-panel { min-height:410px; padding:16px; }.title-row { display:flex; align-items:center; justify-content:space-between; gap:12px; margin-bottom:13px; }.badge { border-radius:999px; padding:5px 9px; color:#c9d6e9; background:#273751; font:11px ui-monospace,SFMono-Regular,Menlo,monospace; }.badge.ready_for_review { color:#a9f3d8; background:#174538; }.badge.needs_human,.badge.failed { color:#ffc0c0; background:#4a252e; }.badge.running,.badge.rework { color:#ffe0a5; background:#513b20; }
    .timeline { display:grid; gap:8px; max-height:590px; overflow:auto; padding-right:4px; }.event { border:1px solid #314361; border-left:3px solid #607897; border-radius:8px; padding:10px; background:#0d1629; cursor:pointer; }.event:hover,.event.selected { border-color:var(--amber); }.event.transition { border-left-color:var(--red); }.event.running { border-left-color:var(--blue); background:#102a3a; }.event.failed { border-color:#7d3c4b; border-left-color:var(--red); background:#351d26; }.event-head { display:flex; gap:8px; align-items:center; justify-content:space-between; }.event small { color:var(--muted); }.event p { color:#b5c3d9; font-size:12px; line-height:1.45; margin-top:7px; white-space:pre-wrap; }.event .output { color:#a9ddce; }.event.failed .output { color:#ffc0c0; }.event .route { color:#ffb1b1; }.empty { color:var(--muted); padding:14px 0; font-size:13px; }.details { display:grid; gap:12px; }.detail-title { color:#90a1bd; font-size:12px; }.detail-value { min-height:64px; border:1px solid #30415f; border-radius:8px; padding:11px; background:#0d1629; color:#d5dfef; white-space:pre-wrap; overflow:auto; font:12px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace; }.notice { border:1px solid #3b4e73; border-radius:8px; padding:11px; color:#afbed5; background:#0d1629; font-size:12px; line-height:1.5; }
    @media (prefers-reduced-motion:reduce) { *,*::before,*::after { transition:none !important; animation:none !important; } }
    @media (max-width:900px) { header { align-items:flex-start; flex-direction:column; }.setup,.status-grid { grid-template-columns:1fr; }.wide { grid-column:auto; } }
  </style>
</head>
<body>
<header>
  <div><h1>多智能体 Bug 修复运行台</h1><p class="intro">父图将分诊、调查、修复和验证子图串联。调查与验证在图中并行执行，质量门禁可把失败的修复明确打回到 Fixer。</p></div>
  <span id="run-chip" class="run-chip">尚未启动运行</span>
</header>
<main>
  <form id="start-form" class="panel setup">
    <label class="wide">本机测试项目路径<input id="source_project" required /></label>
    <label>认知 Agent<select id="agent_mode"><option value="codex">Codex - 每个认知角色独立调用</option><option value="simulated">离线模拟 - 仅回归测试</option></select></label>
    <label>修复执行器<select id="fixer_mode"><option value="codex">codex CLI</option><option value="auto">auto - Codex 失败时规则回退</option><option value="rules">rules - 确定性修复</option></select></label>
    <label>演示路径<select id="demo_scenario"><option value="happy">一次通过</option><option value="rework_once">首轮模拟失败后返工（第 1 轮不调用 Agent）</option></select></label>
    <label>展示节奏<select id="visual_delay_ms"><option value="800">慢速 - 便于讲解</option><option value="500" selected>标准 - 逐步显示</option><option value="250">快速</option><option value="0">即时 - 仅验证结果</option></select></label>
    <label class="wide">Bug 标题<input id="title" value="20% 优惠券显示错误的结算金额" required /></label>
    <label class="wide">Bug 描述<textarea id="description" required>Expected total: 80.00. Actual total: 20.00. A 20% coupon is applied to a 100.00 item.</textarea></label>
    <button id="start" type="submit">运行工作流</button>
  </form>

  <section class="panel graph-panel">
    <div class="graph-head"><div><h2>执行拓扑与实时路径</h2><p class="graph-help">点击节点或时间线事件可查看该步骤的输入和输出。红色虚线是质量门禁触发的返工边。</p></div><div class="legend"><span class="key"><i class="done"></i>已完成</span><span class="key"><i class="now"></i>当前</span><span class="key"><i class="loop"></i>返工</span></div></div>
    <div class="graph-scroll"><div class="graph-canvas" id="graph-canvas">
      <svg aria-label="LangGraph workflow diagram" role="img" viewBox="0 0 1420 720">
        <defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#3d4e70"/></marker></defs>
        <path class="edge" data-edge="prepare_workspace->normalize_ticket" d="M160 319 H220"/><path class="edge" data-edge="normalize_ticket->triage" d="M352 327 H365"/>
        <path class="edge" data-edge="triage->investigation_supervisor" d="M497 327 C550 327 560 104 632 104"/><path class="edge" data-edge="triage->human_required" d="M431 356 V500"/><text class="edge-label" x="444" y="445">信息不足</text>
        <path class="edge" data-edge="investigation_supervisor->repo_inspector" d="M698 133 C650 145 600 160 590 180"/><path class="edge" data-edge="investigation_supervisor->test_failure_analyst" d="M698 133 C750 145 800 160 814 180"/>
        <path class="edge" data-edge="repo_inspector->synthesize_investigation" d="M591 238 C612 250 639 260 637 287"/><path class="edge" data-edge="test_failure_analyst->synthesize_investigation" d="M814 238 C792 250 766 260 769 287"/>
        <path class="edge" data-edge="synthesize_investigation->fixer" d="M703 316 V432"/><path class="edge" data-edge="fixer->tester" d="M750 461 H875"/><path class="edge" data-edge="fixer->reviewer" d="M750 461 C835 461 930 432 1030 432"/>
        <path class="edge" data-edge="tester->quality_gate" d="M941 463 C954 472 972 484 980 498"/><path class="edge" data-edge="reviewer->quality_gate" d="M1096 463 C1080 476 1067 487 1084 498"/>
        <path class="edge" data-edge="quality_gate->finalize" d="M1084 527 H1222"/><text class="edge-label" x="1124" y="518">通过</text>
        <path class="edge rework" data-edge="quality_gate->fixer" d="M1018 557 V675 H684 V490"/><text class="edge-label rework" x="800" y="668">失败，回到 Fixer</text>
        <path class="edge" data-edge="quality_gate->max_iterations_reached" d="M1084 527 C1165 540 1220 560 1225 595"/><text class="edge-label" x="1135" y="577">重试耗尽</text>
      </svg>
      <div class="subgraph triage-box"><b>分诊子图</b><span>规范化反馈，决定是否可自动处理</span></div>
      <div class="subgraph investigation-box"><b>调查子图</b><span>主管派单，两个专家并行并在结论处汇合</span></div>
      <div class="subgraph fix-box"><b>修复子图</b><span>受控工作区</span></div>
      <div class="subgraph validation-box"><b>验证子图</b><span>测试与审查并行，门禁决定后续路径</span></div>
      <button class="node" type="button" data-node="prepare_workspace"><span class="role">父图</span><span class="label">准备隔离副本</span></button>
      <button class="node" type="button" data-node="normalize_ticket"><span class="role">工具节点</span><span class="label">规范化 Bug 单</span></button>
      <button class="node" type="button" data-node="triage"><span class="role">分诊 Agent</span><span class="label">风险与完整性判断</span></button>
      <button class="node" type="button" data-node="human_required"><span class="role">人工节点</span><span class="label">补充信息</span></button>
      <button class="node" type="button" data-node="investigation_supervisor"><span class="role">主管 Agent</span><span class="label">调查任务分派</span></button>
      <button class="node" type="button" data-node="repo_inspector"><span class="role">定位 Agent</span><span class="label">检查代码</span></button>
      <button class="node" type="button" data-node="test_failure_analyst"><span class="role">复现 Agent</span><span class="label">分析失败测试</span></button>
      <button class="node" type="button" data-node="synthesize_investigation"><span class="role">调查 Agent</span><span class="label">汇总根因</span></button>
      <button class="node" type="button" data-node="fixer"><span class="role">Fixer Agent</span><span class="label">生成最小修复</span></button>
      <button class="node" type="button" data-node="tester"><span class="role">工具节点</span><span class="label">运行测试</span></button>
      <button class="node" type="button" data-node="reviewer"><span class="role">Reviewer Agent</span><span class="label">审查改动</span></button>
      <button class="node" type="button" data-node="quality_gate"><span class="role">质量门禁</span><span class="label">汇合并决策</span></button>
      <button class="node" type="button" data-node="finalize"><span class="role">父图终点</span><span class="label">提交人工审核</span></button>
      <button class="node" type="button" data-node="max_iterations_reached"><span class="role">人工节点</span><span class="label">重试预算耗尽</span></button>
    </div></div>
    <div class="replay-bar"><span>运行回放</span><input id="replay" type="range" min="0" value="0" disabled /><span id="replay-label">等待事件</span></div>
  </section>

  <section class="status-grid">
    <section class="panel content-panel"><div class="title-row"><h2>事件时间线</h2><span id="run-status" class="badge">未启动</span></div><div id="timeline" class="timeline"><p class="empty">返工演示的第 1 轮是模拟失败，不调用 Agent；第 2 轮才按所选执行器运行。</p></div></section>
    <section class="panel content-panel"><div class="title-row"><h2>节点证据</h2><span id="selected-name" class="badge">未选择</span></div><div id="details" class="details"><p class="empty">点击工作流中的节点，查看该 Agent 的输入、输出或路由理由。</p></div></section>
  </section>
</main>
<script>
  let runId = null, poller = null, eventStream = null, latestRun = null, replayIndex = 0, selectedNode = null;
  const $ = id => document.getElementById(id);
  const nodeLabel = {prepare_workspace:'准备隔离副本',normalize_ticket:'规范化 Bug 单',triage:'风险与完整性判断',human_required:'补充信息',investigation_supervisor:'调查任务分派',repo_inspector:'检查代码',test_failure_analyst:'分析失败测试',synthesize_investigation:'汇总根因',fixer:'生成最小修复',tester:'运行测试',reviewer:'审查改动',quality_gate:'汇合并决策',finalize:'提交人工审核',max_iterations_reached:'重试预算耗尽'};
  const esc = text => String(text ?? '无').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#039;'}[char]));
  function visibleEvents() { return (latestRun?.events || []).slice(0, replayIndex); }
  function setClass(element, classes) { element.className = classes; }
  function renderGraph(events) {
    const nodeEvents = events.filter(event => event.kind === 'node');
    const completed = nodeEvents.filter(event => event.status === 'completed');
    const counts = completed.reduce((all,event) => ({...all,[event.node]:(all[event.node] || 0)+1}), {});
    const seen = new Set(completed.map(event => event.node));
    const lastNodeStatus = nodeEvents.reduce((all,event) => ({...all,[event.node]:event.status}), {});
    const transitions = events.filter(event => event.kind === 'transition');
    document.querySelectorAll('.node').forEach(element => {
      const node = element.dataset.node; let classes = 'node';
      if (lastNodeStatus[node] === 'completed') classes += ' done';
      if (lastNodeStatus[node] === 'running') classes += ' active';
      if (lastNodeStatus[node] === 'failed' || (latestRun?.status === 'failed' && latestRun.current_node === node)) classes += ' failed';
      if (selectedNode === node) classes += ' selected'; setClass(element, classes);
      const old = element.querySelector('.count'); if (old) old.remove();
      if (counts[node]) { const badge = document.createElement('span'); badge.className = 'count'; badge.textContent = `×${counts[node]}`; element.append(badge); }
    });
    document.querySelectorAll('.edge').forEach(edge => {
      const [source,target] = edge.dataset.edge.split('->'); const exact = transitions.some(event => event.source === source && event.target === target);
      const regular = seen.has(source) && seen.has(target); edge.classList.toggle('complete', regular || exact); edge.classList.toggle('active', exact);
    });
  }
  function detailForNode(node) {
    if (!node || !latestRun) return null;
    const events = visibleEvents();
    for (let index = events.length - 1; index >= 0; index -= 1) {
      const event = events[index]; if (event.kind === 'node' && event.node === node) return event;
      if (event.kind === 'transition' && (event.source === node || event.target === node)) return event;
    }
    return null;
  }
  function renderDetails() {
    const detail = detailForNode(selectedNode); $('selected-name').textContent = selectedNode ? (nodeLabel[selectedNode] || selectedNode) : '未选择';
    if (!detail) { $('details').innerHTML = '<p class="empty">此节点尚未在当前回放位置执行。</p>'; return; }
    if (detail.kind === 'transition') {
      $('details').innerHTML = `<div class="notice"><b>条件路由</b><br>${esc(detail.source)} → ${esc(detail.target)}<br>${esc(detail.reason)}</div>`; return;
    }
    $('details').innerHTML = `<div><p class="detail-title">输入</p><div class="detail-value">${esc(detail.input)}</div></div><div><p class="detail-title">输出</p><div class="detail-value">${esc(detail.output)}</div></div><div class="notice">事件 #${detail.sequence}，${esc(detail.timestamp)}，状态：${esc(detail.status)}</div>`;
  }
  function renderTimeline(events) {
    const holder = $('timeline'); if (!events.length) { holder.innerHTML = '<p class="empty">等待节点事件。</p>'; return; }
    holder.innerHTML = events.map(event => event.kind === 'transition'
      ? `<article class="event transition" data-event="${event.sequence}"><div class="event-head"><h3>条件路由：${esc(event.source)} → ${esc(event.target)}</h3><small>#${event.sequence}</small></div><p class="route">${esc(event.reason)}</p></article>`
      : `<article class="event ${event.status === 'running' ? 'running' : event.status === 'failed' ? 'failed' : ''}" data-event="${event.sequence}" data-node-event="${esc(event.node)}"><div class="event-head"><h3>${esc(nodeLabel[event.node] || event.node)}</h3><small>#${event.sequence} · ${esc(event.status)}</small></div><p><b>输入：</b>${esc(event.input)}</p><p class="output"><b>输出：</b>${esc(event.output)}</p></article>`
    ).join('');
    holder.querySelectorAll('[data-node-event]').forEach(item => item.addEventListener('click', () => { selectedNode = item.dataset.nodeEvent; render(); }));
  }
  function render() {
    if (!latestRun) return; const all = latestRun.events || []; const events = visibleEvents(); const status = $('run-status');
    status.textContent = latestRun.status || 'running'; status.className = `badge ${latestRun.status || ''}`; $('run-chip').textContent = `运行 ${latestRun.run_id} · ${events.length}/${all.length} 事件`;
    $('replay').max = all.length; $('replay').value = replayIndex; $('replay').disabled = !all.length; $('replay-label').textContent = all.length ? `事件 ${replayIndex} / ${all.length}` : '等待事件';
    renderGraph(events); renderTimeline(events); renderDetails();
  }
  function acceptRun(incoming) { const wasAtEnd = !latestRun || replayIndex === (latestRun.events || []).length; latestRun = incoming; if (wasAtEnd) replayIndex = (incoming.events || []).length; render(); if (incoming.status !== 'running') { if (poller) clearInterval(poller); if (eventStream) eventStream.close(); $('start').disabled = false; } }
  async function poll() { if (!runId) return; const response = await fetch(`/api/runs/${runId}`); if (!response.ok) return; acceptRun(await response.json()); }
  function connectRunStream() { if (eventStream) eventStream.close(); eventStream = new EventSource(`/api/runs/${runId}/events`); eventStream.addEventListener('run', event => acceptRun(JSON.parse(event.data))); eventStream.onerror = () => { eventStream.close(); if (!poller) poller = setInterval(poll, 160); }; }
  $('replay').addEventListener('input', event => { replayIndex = Number(event.target.value); render(); });
  document.querySelectorAll('.node').forEach(node => node.addEventListener('click', () => { selectedNode = node.dataset.node; render(); }));
  $('start-form').addEventListener('submit', async event => { event.preventDefault(); $('start').disabled = true; if (poller) clearInterval(poller); if (eventStream) eventStream.close(); selectedNode = null; latestRun = null; replayIndex = 0; render(); const body = {source_project:$('source_project').value,title:$('title').value,description:$('description').value,agent_mode:$('agent_mode').value,fixer_mode:$('fixer_mode').value,demo_scenario:$('demo_scenario').value,visual_delay_ms:Number($('visual_delay_ms').value)}; const response = await fetch('/api/runs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}); const data = await response.json(); if (!response.ok) { alert(data.detail || '启动失败'); $('start').disabled=false; return; } runId=data.run_id; connectRunStream(); });
  (async function init() { const response = await fetch('/api/default-project'); const data = await response.json(); $('source_project').value = data.path; })();
</script>
</body></html>'''


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
