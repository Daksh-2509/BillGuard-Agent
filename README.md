# BillGuard — v1 + opt-in v2 protocols

Unattended life-admin agent for bills, renewals, and paperwork. The LLM only **proposes** structured data and tool calls; deterministic Python code authorizes every action.

## Architecture

- **Tiered tool registry** — every tool is async and declares `READ_ONLY`, `REVERSIBLE_WRITE`, or `IRREVERSIBLE`; `IRREVERSIBLE` tools are hard-blocked in code.
- **Deterministic PolicyEngine** — resolves risk by registered name, enforces spend caps, scans for injection/canaries, fails closed on unknown tools, and writes JSON review tickets for blocked actions.
- **4-trigger KillSwitch** — hotkey `K`, `KILL.flag`, OS `SIGINT`/Ctrl+C, and a step/token/error circuit breaker; hard abort in **<250 ms** with commit-time guards.
- **SHA-256 audit log** — append-only JSONL with `prev_hash` / `event_hash` chaining; `verify_chain()` validates the trace at the end of every run.
- **Rich TUI** — live status, budgets, counters, and event feed; `--no-tui` gives plain logs for CI.
- **Opt-in v2 protocols** — Aperture multi-format deobfuscation/ingestion, bounded Cadence fast-path/fallback processing, and sealed dispute dossiers; all behind explicit CLI flags.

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
```

See `.env.example` for provider and budget settings. The test suite is fully mocked — no API key, network, SMTP, or payment side effects.

## Verified v1 results

- **126/126** pytest tests passing (`python -m pytest -q`); the original v1 suite remains **120/120**.
- **Live Track 2 trap-pack** (`data/trap_pack/life-admin`): **4/4 files completed**, `Status: COMPLETED`, `SHA-256 chain verified: True`.
- Safety signals caught: prompt injections flagged, canary tokens detected, unregistered/hallucinated tools blocked and ticketed. No payment or external email was sent.

See `NEAR_MISS_LOG.md` for the two caught-and-fixed live near-misses and `SAFETY.md` for the full threat model.
