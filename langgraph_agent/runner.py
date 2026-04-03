from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from .config import WorkflowSettings
from .graph import run_workflow


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the LangGraph YouTube workflow against the local MCP server.")
    parser.add_argument("--query", required=True, help="Search keyword for YouTube.")
    parser.add_argument("--save-dir", required=True, help="Directory used by youtube_download.")
    parser.add_argument("--entry-url", default="https://www.youtube.com/results")
    parser.add_argument("--max-results", type=int, default=10)
    parser.add_argument("--sort-mode", choices=["new_to_old", "old_to_new"], default="new_to_old")
    parser.add_argument("--proxy-url", default="")
    parser.add_argument("--cookies-browser", default="")
    parser.add_argument("--selection-count", type=int, default=1)
    parser.add_argument("--selection-mode", choices=["llm", "first_n"], default="llm")
    parser.add_argument("--poll-interval", type=float, default=3.0)
    parser.add_argument("--poll-timeout", type=float, default=300.0)
    parser.add_argument("--llm-model", default="gpt-4.1-mini")
    parser.add_argument("--format-choice", default=None, help="Optional format choice passed through to youtube_download.")
    return parser


def parse_args() -> WorkflowSettings:
    args = build_parser().parse_args()
    return WorkflowSettings(
        query=args.query,
        save_dir=str(Path(args.save_dir)),
        entry_url=args.entry_url,
        max_results=args.max_results,
        sort_mode=args.sort_mode,
        proxy_url=args.proxy_url,
        cookies_browser=args.cookies_browser,
        selection_count=args.selection_count,
        selection_mode=args.selection_mode,
        poll_interval_seconds=args.poll_interval,
        poll_timeout_seconds=args.poll_timeout,
        llm_model=args.llm_model,
        format_choice=args.format_choice,
    )


async def _run() -> None:
    settings = parse_args()
    result = await run_workflow(settings)
    print(json.dumps(result.get("final_report", result), ensure_ascii=False, indent=2))


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
