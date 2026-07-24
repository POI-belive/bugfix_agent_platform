from __future__ import annotations

import argparse
import json
from pathlib import Path

from workflow import graph_mermaid, new_run_state, run_workflow


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the LangGraph bug-fix demo")
    parser.add_argument("project", help="Local project path to copy and repair")
    parser.add_argument("--fixer", choices=["codex", "rules", "auto"], default="auto")
    parser.add_argument("--agents", choices=["codex", "simulated"], default="codex", help="Run cognitive roles through Codex or deterministic test doubles")
    args = parser.parse_args()
    report_path = Path(args.project) / "BUG_REPORT.md"
    description = report_path.read_text(encoding="utf-8") if report_path.exists() else "Expected price differs from actual price."
    state = new_run_state(args.project, "Coupon returns the wrong checkout total", description, args.fixer, agent_mode=args.agents)
    final_state = run_workflow(state)
    print(json.dumps(final_state, ensure_ascii=False, indent=2, default=str))
    print("\nMermaid graph:\n")
    print(graph_mermaid())


if __name__ == "__main__":
    main()
