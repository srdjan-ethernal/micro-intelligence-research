# Micro Reasoner v0.2

[Open the public symbolic workbench](https://srdjan-ethernal.github.io/micro-intelligence-research/workbench/).

New in v0.2: variable queries, equality/inequality filters, distinct counts, replayable derivation traces, version comparison, restricted Serbian/English location questions, JSON export, and a read-only local web workbench. The public demo contains three manually authored fictional snapshots. Its complete bounded symbolic closure and proof certificates are materialized by the Python backend, then queried in the browser; **no AI model runs in the public demo**. This is not a benchmark or a simulation of neural-model answers.

A working software scaffold for the proposed 0.5B / 1.5B external-knowledge architecture. It includes a versioned SQLite store, bounded exact-term retrieval, request controller, signed Horn-rule proof checker, and an opt-in adapter for an already-running local llama.cpp server.

**No training, model downloads, server launch, live model calls, or benchmark execution occur on installation, import, in the default commands, or in CI.** The checked-in expected proof is manually authored. Unit tests use fixed fixtures and mock model responses; their results are software checks, not model reasoning scores.

## What works now

- Immutable application-level `(world_id, version)` imports, atomic writes, source provenance, content-hash checks and read-only request connections.
- Timezone-aware `as_of` snapshots and half-open validity intervals for both facts and rules.
- Ground atoms with 1-4 arguments, explicit positive/negative facts and range-restricted Horn rules with 1-4 premises. No existential heads, function symbols, contraposition, or negation-as-failure.
- Deterministic exact-term/predicate retrieval, capped at 32 visible facts and 8 rules. Each lookup replaces the evidence window. Storage has term/predicate indexes; v0.1 retrieval scans the bounded in-memory snapshot rather than using an approximate vector index.
- `lookup`, `answer` and `abstain` model actions. An answer may include explicit `APPLY_RULE` proof steps. Rule bodies perform relational joins. The separate symbolic query API supports FIND, eq/ne filters, COUNT and distinct variables. These new symbolic operations are not exposed as new neural-controller actions yet. Free SQL and arbitrary code execution are not supported.
- Replay of the model's proposed proof using only visible evidence, followed by bounded exhaustive full-snapshot closure for definitive conflict/completeness checks.
- Equal profiles for both sizes: 4096 context tokens, at most 4 generation calls, 512 output tokens per call and 2048 reserved output tokens per request. The controller reserves the entire completion allowance, including malformed or truncated output, and refuses over-budget input.
- Loopback-only HTTP adapter with no proxy use or redirects. It checks the served model alias and uses llama.cpp `/apply-template`, `/tokenize`, and `/v1/chat/completions` endpoints. Live compatibility has not been tested in this task.

## Boundaries

The neural-controller path remains a **structured-claim prototype**, not an open-domain document assistant. Its query must already be an exact ground atom; accompanying natural-language text is not automatically translated there. The separate symbolic workbench accepts a small explicit question grammar: `Where is Neral?`, `Gde se nalazi Neral?`, `Is Neral located in Sava?`, and `Da li se Neral nalazi u Sava?`. It maps only these templates to `located_in` queries and matches canonical entity names case-insensitively. Unknown or ambiguous entities and unsupported language are rejected. General alias resolution, document extraction, vector retrieval and learned memory updates are absent.

The imported scope is capped at 1000 facts and 64 rules per immutable version. Complete symbolic verification additionally has a 5000-atom / 200000-match-work ceiling. Exceeding a bound produces an unverified result or error, never a definitive `UNKNOWN` classification. The configured local server must enforce the same context limit; client token counting includes a small admission reserve and server-reported usage is checked after generation.

`verified=true` means the answer follows from the **entire selected snapshot under this finite formal semantics**, and its positive/negative certificate replays using evidence actually shown to the model. It does not establish that source documents are true. This hybrid verification performs symbolic reasoning, so its performance must not be attributed solely to the neural model.

`UNKNOWN` is a definitive label only after exhaustive bounded closure. A model abstention or exhausted budget has `status=null, verified=false` and an explicit reason. A supported atom and its opposite produce `CONFLICT`; contradictions do not imply unrelated statements.

## Run software checks only

Python 3.11+ standard library is sufficient. From this directory:

```powershell
python -m unittest discover -s tests -v
python -m micro_reasoner profiles
```

No model files or third-party Python packages are needed for these commands. Node.js 22 is used for portable-viewer parity checks against Python over reviewed fixture queries. That check is skipped when Node is unavailable; CI installs it explicitly.

## New symbolic queries and workbench

Use a fresh database for the three reviewed demo versions:

```powershell
python -m micro_reasoner import-world --db work/workbench.sqlite --file examples/world-v1.json
python -m micro_reasoner import-world --db work/workbench.sqlite --file examples/world-v2.json
python -m micro_reasoner import-world --db work/workbench.sqlite --file examples/world-v3.json
python -m micro_reasoner question --db work/workbench.sqlite --world warehouse-demo --version 1 --as-of 2027-01-02T00:00:00Z --text "Gde se nalazi Neral?"
python -m micro_reasoner query --db work/workbench.sqlite --world warehouse-demo --version 1 --as-of 2027-01-02T00:00:00Z --query-file examples/find-locations.json
python -m micro_reasoner query --db work/workbench.sqlite --world warehouse-demo --version 3 --as-of 2027-01-02T00:00:00Z --query-file examples/count-items.json
python -m micro_reasoner compare --db work/workbench.sqlite --world warehouse-demo --from-version 1 --to-version 2 --as-of 2027-01-02T00:00:00Z
python -m micro_reasoner serve --db work/workbench.sqlite --world warehouse-demo --as-of 2027-01-02T00:00:00Z --port 8768
```

Open `http://127.0.0.1:8768/` for the local workbench; Ctrl+C stops it. The server is read-only, pinned to one world and as-of time, and has no model/inference or data-import endpoint. It accepts same-origin JSON requests on loopback, disables caching, and renders source content as text.

Version 1 places Neral in Sava; version 2 moves its box to Vault and explicitly refutes the old location; version 3 deliberately adds contrary evidence about Vault. These are **handwritten software fixtures**, not observed model results.

Structured query examples:

```json
{"operation":"find","pattern":{"pred":"located_in","args":["?item","?room"]},"filters":{"?room":{"ne":"Sava"}},"limit":20}
```

```json
{"operation":"count","pattern":{"pred":"located_in","args":["?item","?room"]},"distinct":["?item"]}
```

FIND defaults to SUPPORTED and CONFLICT and returns proof IDs, depth, total matches and a truncation flag. COUNT defaults to SUPPORTED only, so conflicts are excluded unless explicitly requested. COUNT evaluates the full bounded snapshot, never a truncated result page. An optional `statuses` list selects SUPPORTED, REFUTED and/or CONFLICT; unknown assignments are not enumerated. Negated patterns are supported. Filters are string `eq`/`ne` constraints on bound variables only.

`operation=explain` requires a ground `pattern` and returns a replayable certificate plus source records. These certificates are generated by symbolic code and explicitly tagged `origin=symbolic_execution, model_called=false`. A trace over 32 rule applications is rejected rather than silently shortened.

`question`, `query` and `compare` accept `--output work/result.json` to save a new JSON report. An existing file is never overwritten. The web UI can download its last result as JSON. Comparison uses the same world and as-of time for both versions and reports added, removed and modified active facts/rules/sources. Changes to inactive records are intentionally outside that view.

The portable public demo can be rebuilt without any model:

```powershell
python -m micro_reasoner.exporter --destination work/portable-demo
```

Open the exported `index.html` directly or serve that directory as a static site. The viewer queries only the complete exported symbolic scope; it does not connect to SQLite or perform fresh rule inference. Export limits are 10 reviewed versions, 200 signed derived atoms per version and 2 MB of packed data. This fixture export includes only the three checked-in fictional worlds. The lower-level `export_workbench` function accepts an explicitly supplied reviewed store; publishing its contents is the caller's decision.

## Inspect the reviewed toy world without a model

```powershell
python -m micro_reasoner import-world --db work/knowledge.sqlite --file examples/world-v1.json
python -m micro_reasoner inspect --db work/knowledge.sqlite --world warehouse-demo --version 1 --as-of 2027-01-02T00:00:00Z
python -m micro_reasoner verify-proof --db work/knowledge.sqlite --world warehouse-demo --version 1 --as-of 2027-01-02T00:00:00Z --query-file examples/query.json --proof-file examples/expected-proof.json
```

The last command checks a manually supplied certificate. It returns `origin=manually_supplied_certificate, model_called=false` to keep this separate from inference. Re-importing version 1 is rejected; edit the reviewed input and increment its version to create a different snapshot.

## Prepared model integration - do not run during the research-only phase

The adapter profiles are:

| Profile | Exact server alias / upstream model | Same request budget |
| --- | --- | --- |
| `0.5b` | `Qwen/Qwen2.5-0.5B-Instruct` | 4096 context / 4 calls / 512 tokens per call |
| `1.5b` | `Qwen/Qwen2.5-1.5B-Instruct` | 4096 context / 4 calls / 512 tokens per call |

Only after model inference is separately authorized: obtain and verify appropriate model weights, start a compatible llama.cpp server yourself on loopback with the exact profile alias and a 4096-token context, then invoke `ask` with explicit `--enable-inference`. No executable or weights are fetched or launched by this code. An alias check is not verification of the loaded weights; record their identity/hash and quantization separately before any future comparison.

```powershell
# FUTURE OPT-IN INFERENCE; NOT EXECUTED BY THIS PUBLICATION
python -m micro_reasoner ask --db work/knowledge.sqlite --world warehouse-demo --version 1 --as-of 2027-01-02T00:00:00Z --query-file examples/query.json --model 0.5b --server-url http://127.0.0.1:8080 --mode hybrid --enable-inference
```

Without the flag, `ask` fails before loading the database or constructing the transport. There is no training command.

Two distinct modes are prepared:

- `neural`: the model may retrieve evidence and proposes a classification. The controller does **not** invoke the symbolic answer checker or provide correctness feedback; outputs remain unverified. Independent evaluation belongs to the future experiment runner.
- `hybrid`: model-proposed certificates are checked. Rejected proposals may be revised within the same call budget; the correct answer or proof is never supplied in feedback. The verifier uses the whole bounded snapshot to check both signs.

Every result includes the world/version/as-of, snapshot hash, per-call visible evidence IDs, proposed actions, server-reported token usage and total controller elapsed time. Latency excludes loading the database and starting/loading the model, so it must not be presented as full application startup cost. There is no benchmark aggregator or fabricated result dashboard.

## Future controlled evaluation

Before actual execution, freeze checkpoint hashes/quantization, runtime version, prompts, question/world seeds, decoding and evaluation rules. Compare no-facts, directly supplied evidence, and retrieved-evidence conditions for both sizes under the same budget. Split worlds and final-test seeds from development, report retrieval preservation and correctness separately, and distinguish neural-only results from hybrid results. Missing facts, changed facts and explicit contradictions need separate reporting. No benchmark has been run as part of v0.1 implementation.

## Sources

- Architecture plan was delivered separately as `Mikro_Model_Arhitektura_Plan.pdf`.
- https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct
- https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct
- https://arxiv.org/abs/2005.11401
- https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md

The adapter endpoints were checked against the official server documentation on 2 January 2027. Mock transport tests are not a substitute for a later authorized live integration test.
