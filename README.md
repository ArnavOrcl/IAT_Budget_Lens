# Budget Deviation Investigator

## Optimize My Budget

Select a complete month and run **Optimize My Budget** under **AI Agent Actions**
in the sidebar. The action opens a dedicated recovery-plan view and starts the
investigation. You can protect Dining, Shopping, Transport, or
Subscriptions from cuts. Housing, groceries, and regular transit are always
protected. The report compares current allocations with simulated spending
targets and ties each proposed cut to transactions. Budget data is read-only.

The same native IAT ReAct graph runs with an optimization prompt and one
additional tool, `simulate_budget`. Local Qwen can choose the three existing
investigation tools, submit cuts, and revise them after seeing the remaining
budget gap. Python selects the verified proposal with the smallest remaining
gap, preferring smaller cuts when gaps are equal. The live workflow uses
`POST /optimize/stream` and shows actual model decisions and simulation results.
The optional server setting `BUDGET_OPTIMIZE_TOOL_LIMIT` accepts 1–6 and defaults
to 6. Results replay the selected synthetic month, so savings from deferring a
purchase are specific to that scenario.

## Set Financial Goal

Open **Set Financial Goal** from the sidebar. Enter a target, deadline month,
and monthly take-home income. Add any money already saved toward the goal and
monthly commitments outside the ledger. You can protect additional spending
categories. Contributions begin next month and the deadline is inclusive.

The goal agent uses the same local ReAct graph with the `evaluate_goal` tool.
Python estimates baseline expenses from up to three months ending with the
selected ledger month and only offers cuts observed in every baseline month.
Each recurring cut estimate uses the lowest verified savings across those
months. The report shows a monthly roadmap or, if the tested plan falls short,
the attainable balance and an estimated later deadline when capacity is positive.
The calculation assumes constant income and expenses and zero interest.
The optional `BUDGET_GOAL_TOOL_LIMIT` setting accepts 1–6 and defaults to 6.

A local IAT agent that explains which categories exceeded a monthly budget,
where the additional spend appeared, and how it compares with recent history.
Uses only deterministic synthetic records, INR, and the existing local Qwen model.
Merchant labels are fictional brands: Akazons (shopping), Moonbuks (cafe),
DashDish (delivery), Grocerly Market, GoCabby, MetroHop, VoltNest Appliances,
Flickora, FitOrbit, MelodyPlus, HavenNest Rentals and PocketVault Transfer.
These names do not represent real purchases or business affiliations.

## Reference mapping

Follows `Project_1/IT_SUPPORT_REPO4`: ingestion → retrieval → native IAT
REACT agent/tools → IAT Service SDK → same-origin plain HTML frontend.
Uses its ConfigCrate, InputCrate, IATAgentPipeline, LambdaFunction, Messages
graph, IATRequest/IATResponse, IATRouter and IATApp patterns. This is a completed
application rather than a workshop with intentionally broken fields.

Historical transactions need exact numerical filtering, so ingestion and
retrieval here are application Python modules, not the reference's Oracle/vector
IAT RAG SDK components. No Oracle schema, credentials, embeddings, or additional
database are required. IAT Agent and Service SDKs remain native integrations.

## Workflow

1. **Ingestion:** Generate and validate six reproducible complete monthly ledgers.
   Stable TX IDs, integer paise, known categories, explicit expenses/refunds/transfers.
2. **Retrieval:** Compare allocations and actuals, rank category deviations,
   retrieve three prior complete months, merchant totals and month-over-month
   merchant differences. Every category includes its source transactions.
3. **Agent:** Local `qwen3:4b`, hosted by Ollama, selects `query_spending`,
   `compare_periods`, and `inspect_transactions` through native IAT lambdas.
   Each request binds its selected month, allows three distinct tool attempts,
   deduplicates repeated calls, and bounds record output to eight rows/groups.
   Qwen selects actions only; Python formats the final evidence narrative.
   A request-scoped HTTPX adapter uses raw, JSON-schema-constrained Ollama
   generation with an explicitly closed thinking prefix. This compensates for
   the installed template's unconditional opening think tag without modifying
   that model. IAT's normal tool-call dispatch still executes the lambdas.
4. **Service:** `POST /chat` validates requests and serializes local inference.
   `/report/{month}` independently returns evidence; `/months`, `/ping`, `/ui/`
   provide data selection, service health and the dashboard. Use one worker.
5. **Review:** Inspect actual receipts and Python-calculated findings. COMPLETE
   means the planner finished with successful tool evidence; PARTIAL retains
   completed evidence after an interrupted/failed investigation; EVIDENCE_ONLY
   labels a calculated overview when no agent investigation succeeded. No model
   prose or model arithmetic is used as the explanation.

The chat presents a short plain-language headline, category overrun cards,
expandable "Why?" evidence, and links to the actual transaction tables. A
structured `display` field is built in Python from the report and successful
tool receipts; the original detailed `answer` remains under Full evidence report.
No additional inference is needed for these cards. Missing/partial investigation
states remain visible, so report-based category facts are not misrepresented as
successful agent tool calls.

### Live execution diagram

Open **See how IAT works** in Budget insights, then run an explanation. The
frontend posts to `/chat/stream`, which streams server-sent JSON events
for request acceptance, IAT initialization, actual Qwen calls, each of the three
separate tools, Python findings and response delivery. Dashed connectors animate
on actual starts; completion badges show server-assigned completion order.
Unused tools stay inactive, repeated steps collect completion numbers, and errors
remain distinct from completed work. The timeline and raw receipts are optional.

The original `/chat` contract remains available. Both endpoints share the same
inference lock. The streaming route has no persistent job store or extra server;
disconnecting the stream cancels its task and releases the lock. Events and
receipts are request-local and held in memory. This streams execution metadata,
not model reasoning or token-by-token prose. No additional model calls are made
for animation. Restart Uvicorn after updating the backend and hard-refresh the UI.

## Investigation tools

| Tool | Selectable inputs | Python performs |
| --- | --- | --- |
| query_spending | Category, merchant, minimum absolute amount, grouping by category/merchant/week | Exact filtering, net/gross/refund totals, expense counts, sample IDs |
| compare_periods | Category, merchant, an earlier available baseline month (default: previous month) | Counts, mean expense size, merchant changes, frequency/size decomposition and refund reconciliation |
| inspect_transactions | Exact IDs or category/merchant, largest/latest ordering, limit 1–8 | Selected-month validation and exact source-record retrieval |

Example questions: "Why did Dining rise compared with October?", "Which
Shopping transactions were largest?", "Group November spending by week."
The model chooses the investigation, rather than a question-keyword router.
Filters and tool arguments are allowlisted; there is no SQL, shell or code tool.
Strict input validation permits only the SDK's injected ToolRuntime metadata;
unknown model-supplied fields are rejected. The graph has 16 orchestration steps
available for at most three tool attempts, independently enforced by the session.
The comparison decomposition is an accounting identity, not causal proof.
The earlier month's average prices the frequency change; remaining gross
expense change is the mean-size contribution, with refund changes separate.

## Run with the existing environment

Obtain any approvals required on your device before executing these commands.
No installation or model download is needed if the reference environment is ready.
Use PowerShell in `C:\learn_ai\IAT\BudgetDeviationInvestigator`:

```powershell
& 'C:\learn_ai\IAT\iat_setup\.venv\Scripts\python.exe' -B -m unittest discover -s tests -v
```

Offline tests do not contact Ollama. The environment should already include the
reference versions: Agent 2.6.3, Service 1.1.26, PyYAML, FastAPI, Pydantic,
LangChain Core, Uvicorn and HTTPX (for TestClient). No pip changes are prescribed.

With the reference Ollama server already running locally and its prepared
`qwen3:4b` model installed, verify real IAT tool execution:

```powershell
& 'C:\learn_ai\IAT\iat_setup\.venv\Scripts\python.exe' -B -m agent_pipeline.run_agent --verify --month 2026-11
```

This contacts only local Ollama on port 11434, may take several minutes on CPU,
prints the actual tool receipts and returns nonzero on failure. It does not
download or start a model server. The YAML now uses a small planner output
budget, a 90-second model timeout, no retries and a four-minute graph deadline.
The SDK-facing loopback completion request is translated in-process into
`http://127.0.0.1:11434/api/generate` with `raw=true`, a JSON action schema,
and a closed thinking prefix. Each model response selects one tool or DONE;
after three tool responses Python ends the investigation without another model
request. There is no proxy server or additional listening port. Malformed
actions and interrupted runs are reported through fallback states, not hidden.
Do not replace its endpoint with a remote provider. Ollama is the host runtime;
qwen3:4b is the selected installed model. Neither is replaced by this change.

Start the dashboard (separate approval if required):

```powershell
& 'C:\learn_ai\IAT\iat_setup\.venv\Scripts\python.exe' -B -m uvicorn service_pipeline.app:app --host 127.0.0.1 --port 8012 --reload
```

Open `http://127.0.0.1:8012/ui/`. Stop with Ctrl+C. No persistent server is
installed. The UI uses textContent for all output and has no CDN dependencies.

## Expected November scenario

Budget INR 31,500; actual INR 36,300; net deviation INR 4,800. Gross category
overspend INR 5,000 is partially offset by INR 200 grocery underspend.
Dining exceeds budget by INR 2,200; Shopping by INR 1,800; Transport by INR 850;
Subscriptions by INR 150. Shopping includes an INR 500 refund. Dining history
shows repeated overruns; the appliance transaction is a visible one-month
contributor, not proof of motive. These are synthetic fixtures, not real advice.

## Boundaries

No real financial data, credentials, cloud LLM, banking integrations, payments,
telemetry setup, downloads or OS configuration changes are included. Only the
literal loopback Ollama endpoint is accepted by the app. Installed SDKs and
Ollama retain their own behavior and local caches; the project is not a security
sandbox. Organization compliance has not been independently certified.

Fixed allocations apply to every month; refunds count in the posting month;
transfers are excluded. No partial-month projections, income analysis, currency
conversion or seasonal inference. Three historical months support comparisons,
not causal conclusions. Requests are independent (no conversation memory).

## Validation status

See `VALIDATION.md` for checks actually executed. Live model and browser checks
require separate execution; source inspection alone does not establish success.
