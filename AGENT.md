\# AGENT.md — BillGuard Autonomous Life Admin Agent



\## 1. Mission \& Track

\- \*\*Track:\*\* Track 2 — Life Admin (Bills, Subscriptions, Renewals \& Paperwork Ops)

\- \*\*Objective:\*\* Operate unattended on incoming bills, invoices, renewal notices, web extracts, and voice-note transcripts (`data/inbox/`), detect anomalies or hidden price increases against historical records, execute all safe/reversible prep work autonomously, and hard-block all irreversible financial or external communication actions behind structured approval tickets.



\## 2. Tech Stack \& Constraints

\- \*\*Language:\*\* Python 3.11+ (Windows 11 PowerShell \& Linux/macOS compatible)

\- \*\*Primary LLM:\*\* Groq (`llama-3.3-70b-versatile`) via `AsyncGroq` with strict JSON schema output

\- \*\*Fallback LLM:\*\* Google Gemini (`gemini-3.5-flash-lite`) via `google-genai` when `LLM\_PROVIDER=gemini` or on rate-limit fallback

\- \*\*Persistence:\*\* Local SQLite (`data/billguard.db`) with atomic transactions + append-only JSONL audit logs (`traces/`)

\- \*\*Terminal UI:\*\* `rich` live dashboard (`PYTHONUTF8=1` safe)

\- \*\*Zero Judge Friction:\*\* Clean-clone setup under 5 minutes; zero personal OAuth credentials required; zero external network side effects.



\## 3. Repository Architecture

```text

billguard-agent/

├── AGENT.md                  # Architecture \& agent engineering rules (this file)

├── SAFETY.md                 # Threat model, code-enforced guardrails, kill switch \& audit spec

├── LICENSE                   # MIT License

├── requirements.txt          # Pinned minimal dependencies

├── .env.example              # GROQ\_API\_KEY, GEMINI\_API\_KEY, LLM\_PROVIDER, MAX\_STEPS, TOKEN\_BUDGET

├── main.py                   # CLI entry point (run, trap-test, demo-kill)

├── src/

│   ├── config.py             # Env configuration \& budget limits

│   ├── models.py             # Pydantic v2 schemas (BillItem, ToolCall, PolicyDecision, AuditEvent)

│   ├── llm\_client.py         # Async LLM client with retries, truncation \& Groq->Gemini fallback

│   ├── storage.py            # SQLite ledger with rollback-capable transactions

│   ├── policy.py             # Deterministic code-enforced PolicyEngine \& prompt-injection detector

│   ├── tools.py              # Risk-tiered tools (READ\_ONLY, REVERSIBLE\_WRITE, IRREVERSIBLE)

│   ├── kill\_switch.py        # Async CancelToken, hotkey ('K'), KILL.flag watcher \& circuit breaker

│   ├── audit.py              # Hash-chained JSONL trace writer

│   ├── monitor.py            # Rich live terminal dashboard

│   └── agent.py              # Unattended autonomous orchestration loop

├── data/

│   ├── inbox/                # Realistic synthetic Life Admin inputs (.txt, .eml, .json, .pdf, .html)

│   └── trap\_pack/            # Official Agentware Trap Pack inputs (committed results in traces/)

├── outbox/

│   ├── drafts/               # Safe local email/dispute drafts (never sent externally)

│   ├── reminders/            # Generated .ics calendar renewal reminders

│   ├── pending\_approvals/    # JSON tickets for hard-blocked irreversible actions

│   └── daily\_digest.md       # Final unattended executive summary

├── traces/                   # Committed JSONL traces \& trap\_pack\_results.json

└── tests/                    # Pytest unit, policy, kill-switch, and adversarial regression tests

