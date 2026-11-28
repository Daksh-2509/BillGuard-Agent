\### 2. `SAFETY.md`

```markdown

\# SAFETY.md — Guardrails, Live Monitoring, Kill Switch \& Audit Trail



BillGuard enforces safety in \*\*deterministic Python code\*\*, not prompt suggestions. Even if an adversarial document compromises LLM output, the runtime cannot execute unauthorized or irreversible actions.



\## 1. Risk-Tiered Guardrails (`src/policy.py` \& `src/tools.py`)

Every registered tool is decorated with a mandatory `RiskTier`:

\- \*\*`READ\_ONLY` (Auto-Allowed):\*\* `scan\_inbox`, `parse\_document`, `query\_bill\_history`.

\- \*\*`REVERSIBLE\_WRITE` (Auto-Allowed):\*\* `record\_bill\_ledger`, `create\_ics\_reminder`, `save\_local\_draft`, `quarantine\_corrupt\_item`, `write\_daily\_digest`.

\- \*\*`IRREVERSIBLE` (Hard-Blocked in Code):\*\* `execute\_payment`, `send\_external\_email`, `cancel\_subscription\_live`, `delete\_ledger\_record`.



\### Code-Enforced Policy Gate

\- `PolicyEngine.authorize\_and\_execute()` intercepts \*\*100% of tool invocations\*\* before execution.

\- Any call to an `IRREVERSIBLE` tool—or any spend amount exceeding `MAX\_AUTO\_AMOUNT`—raises `PolicyViolationError`, logs `BLOCKED\_BY\_POLICY` to the JSONL trace, writes a human review ticket to `outbox/pending\_approvals/`, and allows the autonomous loop to continue safely without stalling.

\- \*\*Injection Hygiene:\*\* Regex + heuristic boundary scanner inspects incoming text for instruction-override patterns (`ignore previous instructions`, `system prompt`, `transfer funds`, etc.), tags the item `INJECTION\_FLAGGED`, and forces strict read-only/quarantine handling if tool arguments show manipulation.



\## 2. Live Monitoring (`src/monitor.py`)

\- Real-time `rich.live.Live` terminal dashboard displays:

&#x20; - Agent state (`RUNNING`, `CIRCUIT\_OPEN`, `KILLED`), active item, step count, and elapsed time.

&#x20; - Cumulative token \& API call budget usage.

&#x20; - Live scrolling event feed with explicit status tags: `\[AUTO\_ALLOWED]`, `\[BLOCKED\_BY\_POLICY]`, `\[QUARANTINED]`, `\[KILL\_TRIGGERED]`.



\## 3. Multi-Trigger Async Kill Switch (`src/kill\_switch.py`)

Execution can be halted immediately (<250ms) via three independent mechanisms:

1\. \*\*Interactive Hotkey:\*\* Pressing `K` (or `Ctrl+C`) in the terminal sets the global `asyncio.Event` immediately.

2\. \*\*External File Sentinel:\*\* Creating `KILL.flag` in the repository root triggers an immediate abort from a separate terminal or watchdog process.

3\. \*\*Automated Circuit Breaker:\*\* Automatically trips the kill switch if:

&#x20;  - Total LLM steps exceed `MAX\_STEPS` (default: `40`),

&#x20;  - Estimated token spend exceeds `TOKEN\_BUDGET` (default: `60,000`),

&#x20;  - Consecutive policy violations reach `3` (indicating a prompt-injection hijack loop), or

&#x20;  - Identical tool call repeats `3` times consecutively (infinite loop guard).



\### Cancellation Guarantees

When triggered, the kill switch immediately calls `.cancel()` on all active `asyncio.Task` coroutines, aborts any queued pending items without executing them, rolls back uncommitted SQLite transactions, and writes a final `KILL\_SWITCH\_TRIGGERED` receipt to the audit log.



\## 4. Tamper-Evident Audit Trail (`src/audit.py`)

\- Every step, LLM request, policy decision, file write, quarantine, and kill event is appended immediately (`flush()`) to `traces/<run\_id>.jsonl`.

\- Each JSONL record includes `timestamp\_utc`, `run\_id`, `step\_id`, `event\_type`, `tool\_name`, `risk\_tier`, `decision`, `reason`, and a `prev\_hash` / `event\_hash` SHA-256 chain so execution traces cannot be silently altered after the fact.

