# Validation

## Live execution diagram — 2026-12-07

Added actual backend start/completion/error events and `/chat/stream` NDJSON.
The diagram has request, IAT, Qwen, three distinct investigation tools, Python,
and response nodes. Only real completion events receive sequence badges;
inactive tools are not simulated. Raw receipts update on tool completion.

Approved offline suite: **28 tests passed**, 12.105 seconds, exit code 0.
Verified cross-thread event order, completion-only numbering, stream delivery
before investigation completion, cancellation/lock cleanup on disconnect, and
three actual IAT-dispatched tools emitting matching receipts with mocked model
HTTP. Existing arithmetic, API, transport and presentation tests remain passing.

No live model calls, downloads, SDK changes or preview server starts were made
for this update. Browser preview was attempted but its access host was unavailable;
visual animation and live-browser delivery have not been verified.

## Simplified finding cards — 2026-12-07

Added a deterministic Python `display` response with a short headline, ranked
category cards, plain-language evidence, underspend offsets, and scoped tool
findings. UI exposes Why?, View transactions, and Full evidence report without
additional inference. Partial/unavailable agent states remain explicit.

Approved offline run: **25 tests passed**, 5.824 seconds, exit code 0. Covers
November amounts, no false overrun for an under-budget month, merchant-scoped
comparison wording, and the existing real IAT dispatch/transport tests. Model
HTTP was mocked. Browser presentation has not been visually verified.
Restart Uvicorn to load the new API response and hard-refresh the browser.

## Tool-dispatch fix — 2026-12-07

Root cause reproduced through the actual IAT graph with mocked model HTTP:
LangGraph injects a ToolRuntime object into each tool input; the strict application
schemas rejected the runtime extra before invoking a lambda. ToolNode masked
the detailed validation error, leading to retries and the recursion error.

The shared input validator now removes only an actual ToolRuntime instance.
Unknown JSON fields, including a fake runtime supplied by the model, remain
forbidden. Explicit lambda signatures match the reference. The graph step limit
is 16 to accommodate three bounded tool cycles; executed attempts remain capped
at three, with no fourth model call after three tool responses.

Final approved offline run: **22 tests passed**, 5.422 seconds, exit code 0.
This includes direct SDK tool invocation, the real IAT graph executing all three
tools and stopping, strict input rejection, transport mapping, arithmetic,
refund reconciliation, API checks, and partial-result recovery. Only model HTTP
was mocked in the graph integration test. No SDK or environment files modified.
Live Qwen verification of this fix is still pending approval.

## Investigation tools update — 2026-12-07

Added read-only query_spending, compare_periods and inspect_transactions native
IAT lambdas with typed schemas, selected-month binding, duplicate suppression
and a three-attempt budget. Python formats findings and exact history counts
in rupees; model output is used only to select investigations and signal DONE.
The UI displays COMPLETE, PARTIAL or EVIDENCE_ONLY honestly.

First approved offline run: 15 tests executed; 12 passed, 2 failed and 1 errored
because a list[str] annotation in YAML needed quoting. That syntax is corrected.
Approved rerun: all 15 tests passed (5.279 seconds, exit code 0).
The first live check returned EVIDENCE_ONLY: Qwen used its 384-token planner
allowance on reasoning, with no executed tools. It also exposed terminal
cp1252 debug-log encoding errors; the prompt/logging adjustment is implemented.

Approved `ollama show qwen3:4b --modelfile` inspection established that the local
template unconditionally opens a think block. Added request-scoped raw/JSON
planner transport to avoid that template without altering the installed model.
Adapter tests and another live check are pending approval. No live model
success is claimed yet. No dependency or model changes installed.

## 2026-12-07 timeout investigation

User-provided live log confirms compare_budget executed, followed by a second
model call failing with APITimeoutError at 180.02 seconds; request duration
254.53 seconds. The prompt included a long first-call reasoning passage.
Ollama tags/ps diagnostics confirmed qwen3:4b installed and loaded.

Added in-panel progress/error feedback, trailing user /no_think, a smaller
evidence packet with exact merchant-linked sample IDs, and a shorter output
budget. Existing timeout retained. Added compact evidence integrity test.
These changes await offline rerun and live verification; the earlier six-test
result below predates them. Restart Uvicorn and hard-refresh to load changes.

Offline suite executed with explicit user approval on 2026-12-02 using
`C:\learn_ai\IAT\iat_setup\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`.

Result: **6 tests passed**, exit code 0 (9.916 seconds).

- Known November totals and gross/net/offset reconciliation.
- Refund inclusion, transfer exclusion and source-transaction reconciliation.
- Three-month history, repeated overspending and no future-month leakage.
- Duplicate IDs, non-integer money, unsupported months/categories rejected.
- Actual IAT ConfigCrate construction and two tool definitions.
- In-process API routes, frontend delivery, OpenAPI and invalid request rejection.

Installed Starlette/HTTPX/AnyIO emitted deprecation warnings. Dependencies were
not changed. SDK exception logs from deliberately invalid requests were expected;
the assertions confirmed HTTP 422 responses.

Live IAT/Ollama inference is awaiting separate user approval. Browser visual
presentation has not been verified. No dependencies installed, environment
modified, or background server started. No production/compliance certification
is implied by these tests.
