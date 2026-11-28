"""BillGuard CLI entry point.

Run with, for example::

    python main.py --inbox data/inbox
    python main.py --no-tui --provider gemini --max-steps 20

The final summary is deterministic and safe to parse from CI logs.
"""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import replace
from pathlib import Path
from typing import Any, Sequence

from src.agent import BillGuardAgent, RunResult
from src.audit import AuditLogger
from src.config import Settings, VALID_LLM_PROVIDERS, load_settings
from src.kill_switch import KillSwitch
from src.llm_client import LLMClient
from src.monitor import Monitor
from src.policy import PolicyEngine
from src.storage import Storage


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="billguard",
        description="Unattended bill, renewal, and paperwork agent with hard-coded safety gate.",
    )
    parser.add_argument(
        "--inbox",
        default="data/inbox",
        help="Inbox directory (default: data/inbox).",
    )
    parser.add_argument(
        "--no-tui",
        action="store_true",
        help="Disable the Rich dashboard and use plain-text logging.",
    )
    parser.add_argument(
        "--provider",
        choices=list(VALID_LLM_PROVIDERS),
        default=None,
        help="Override LLM_PROVIDER for this run.",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=None,
        help="Override MAX_STEPS for this run.",
    )
    return parser


def _resolve_inbox(raw: str, settings: Settings) -> Path:
    path = Path(raw)
    return path if path.is_absolute() else settings.project_root / path


async def _run(args: argparse.Namespace, settings: Settings, max_steps: int) -> RunResult:
    audit = AuditLogger(settings.traces_dir)
    ks = KillSwitch(
        project_root=settings.project_root,
        audit_logger=audit,
        max_steps=max_steps,
        token_budget=settings.token_budget,
    )
    storage = Storage(settings.db_path, kill_check=ks.is_triggered)
    outbox = settings.project_root / "outbox"

    policy = PolicyEngine(
        audit_logger=audit,
        approvals_dir=outbox / "pending_approvals",
        max_auto_amount=settings.max_auto_amount,
        kill_check=ks.is_triggered,
        resources={"storage": storage},
    )
    llm = LLMClient.from_settings(settings, audit_logger=audit)
    monitor = Monitor(
        audit.run_id,
        max_steps=max_steps,
        token_budget=settings.token_budget,
        tui=not args.no_tui,
    )
    agent = BillGuardAgent(
        llm_client=llm,
        policy=policy,
        kill_switch=ks,
        storage=storage,
        audit=audit,
        monitor=monitor,
        inbox_dir=_resolve_inbox(args.inbox, settings),
        outbox_dir=outbox,
        max_steps=max_steps,
        token_budget=settings.token_budget,
    )

    await ks.start()
    monitor.start()
    try:
        return await agent.run()
    finally:
        monitor.stop()
        await ks.stop()
        storage.close()


def print_summary(result: RunResult) -> None:
    print("=== BillGuard Run Summary ===")
    print(f"Status: {result.status}")
    print(f"Trace: {result.trace_path}")
    print(f"SHA-256 chain verified: {result.chain_verified}")
    for label, value in result.counts.items():
        print(f"{label}: {value}")
    print(f"Killed: {result.killed}")
    print(f"Kill source: {result.trigger_source or '-'}")
    if result.reason:
        print(f"Kill reason: {result.reason}")
    if result.error:
        print(f"Error: {result.error}")


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = load_settings(load_dotenv_file=True)
    if args.provider is not None:
        settings = replace(settings, llm_provider=args.provider)
    max_steps = args.max_steps if args.max_steps is not None else settings.max_steps
    if max_steps < 1:
        max_steps = 1

    try:
        result = asyncio.run(_run(args, settings, max_steps))
    except KeyboardInterrupt:
        print("BillGuard aborted by Ctrl+C.")
        return 130
    except Exception as exc:  # still print a useful final line; never traceback to UI
        print(f"BillGuard failed: {type(exc).__name__}: {exc}")
        return 1

    print_summary(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
