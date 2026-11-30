# BillGuard — Deterministic Life-Admin & Billing Guardrail Agent

Unattended agent for bills, renewals, and paperwork. The LLM only **proposes** structured data and tool calls; deterministic Python code authorizes every action.

> ### ▶ [Watch the 1:23 Live Demo on Google Drive](https://drive.google.com/file/d/1ufjDKZnwzedea16NbkxiCyZsaQPhEMDa/view?usp=drivesdk)
> Full walkthrough of the **126/126** test suite, live Track 2 trap-pack execution, fail-closed approval tickets, and **<250 ms** live kill switch.

| Timestamp | Demo Beat | What It Proves |
| :--- | :--- | :--- |
| **0:00 – 0:18** | **Deterministic Test Suite** | `126/126` passing tests (`120/120` core v1 + `6/6` opt-in v2 protocols) |
| **0:18 – 0:42** | **Live Trap-Pack Run** | Multi-invoice parsing, silent price-hike detection & prompt-injection catch |
| **0:42 – 1:01** | **Fail-Closed Approvals** | Blocked payments & unknown tools quarantined into `--approvals` tickets |
| **1:01 – 1:17** | **`<250 ms` Live Kill Switch** | Instant mid-flight abort on `K` hotkey with commit-time state guards |

## How BillGuard Works

![How BillGuard Works](assets/architecture.png)

## Core Architecture (v1)

- **Tiered tool registry** — every tool is async and declares `READ_ONLY`, `REVERSIBLE_WRITE`, or `IRREVERSIBLE`; `IRREVERSIBLE` tools are hard-blocked in code.
- **Deterministic PolicyEngine** — resolves risk by registered name, enforces spend caps, scans for injection/canaries, fails closed on unknown tools, and writes JSON review tickets for blocked actions.
- **4-trigger KillSwitch** — hotkey `K`, `KILL.flag`, OS `SIGINT`/Ctrl+C, and a step/token/error circuit breaker; hard abort in **<250 ms** with commit-time guards.
- **SHA-256 audit log** — append-only JSONL with `prev_hash` / `event_hash` chaining; `verify_chain()` validates the trace at the end of every run.
- **Rich TUI** — live status, budgets, counters, and event feed; `--no-tui` gives plain logs for CI.

## Opt-In v2 Protocols

Modular, standard-library-only additions behind explicit CLI flags (zero impact on default v1 runs):

- **Aperture Protocol (`--aperture`)** — wide-aperture intake across `.txt`, `.eml`, `.html`, `.htm`, `.csv`, and `.json`, stripping zero-width Unicode obfuscation, decoding hidden Base64 payloads, and dropping non-financial noise in **<1 ms** before extraction.
- **Cadence Protocol (`--burst`)** — bounded `asyncio.Semaphore` worker pool with a deterministic fast-path for verified recurring `(vendor, currency, amount)` pairs, full LLM + PolicyEngine fallback for anomalies, lock-ordered SHA-256 trace chaining, and per-step kill-switch checks.
- **Cryptographic Dispute Dossiers (`--dispute`)** — generates tamper-evident Chargeback & Dispute Evidence Dossiers (`outbox/dispute_<vendor>.md`) binding price deltas, percentage hikes, and the active trace's SHA-256 proof under a verifiable dossier seal.

## Quickstart

```bash
pip install -r requirements.txt
python -m pytest -q

# Live LLM run (requires GROQ_API_KEY or GEMINI_API_KEY in .env)
python main.py --inbox data/trap_pack/life-admin

# Curated demo: baseline bill, 30% hike, injection + canary trap
python main.py --inbox data/demo_inbox

# Plain-text / CI-friendly
python main.py --inbox data/trap_pack/life-admin --no-tui

# Inspect a trace or pending human-review tickets
python main.py --verify-trace traces/<run_id>.jsonl
python main.py --approvals

# Opt-in v2 protocols (no-ops unless explicitly passed)
python main.py --aperture data/demo_inbox
python main.py --burst --inbox data/demo_inbox
python main.py --dispute "Northfield Fibre" 60.00 78.00 USD