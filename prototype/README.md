# Micro Reasoner v0.1

A working software scaffold for the proposed 0.5B / 1.5B external-knowledge architecture. It includes a versioned SQLite store, bounded exact-term retrieval, request controller, signed Horn-rule proof checker, and an opt-in adapter for an already-running local llama.cpp server.

**No training, model downloads, server launch, live model calls, or benchmark execution occur on installation, import, in the default commands, or in CI.** The checked-in expected proof is manually authored. Unit tests use fixed fixtures and mock model responses; their results are software checks, not model reasoning scores.

## What works now

- Immutable application-level `(world_id, version)` imports, atomic writes, source provenance, content-hash checks and read-only request connections.
- Timezone-aware `as_of` snapshots and half-open validity intervals for both facts and rules.
- Ground atoms with 1-4 arguments, explicit positive/negative facts and range-restricted Horn rules with 1-4 premises. No existential heads, function symbols, contraposition, or negation-as-failure.
- Deterministic exact-term/predicate retrieval, capped at 32 visible facts and 8 rules. Each lookup replaces the evidence window. Storage has term/predicate indexes; v0.1 retrieval scans the bounded in-memory snapshot rather than using an approximate vector index.
- `lookup`, `answer` and `abstain` model actions. An answer may include explicit `APPLY_RULE` proof steps. Rule bodies perform relational joins. Standalone `JOIN`, `FILTER`, `COUNT`, free SQL and arbitrary code execution are **not implemented**.
- Replay of the model's proposed proof using only visible evidence, followed by bounded exhaustive full-snapshot closure for definitive conflict/completeness checks.
- Equal profiles for both sizes: 4096 context tokens, at most 4 generation calls, 512 output tokens per call and 2048 reserved output tokens per request. The controller reserves the entire completion allowance, including malformed or truncated output, and refuses over-budget input.
- Loopback-only HTTP adapter with no proxy use or redirects. It checks the served model alias and uses llama.cpp `/apply-template`, `/tokenize`, and `/v1/chat/completions` endpoints. Live compatibility has not been tested in this task.

## Boundaries

This is a **structured-claim prototype**, not an open-domain document assistant. The query must already be an exact ground atom; an optional natural-language question accompanies it but is not automatically translated into a claim. No alias resolution, document extraction, vector retrieval or learned memory update is present.

The imported scope is capped at 1000 facts and 64 rules per immutable version. Complete symbolic verification additionally has a 5000-atom / 200000-match-work ceiling. Exceeding a bound produces an unverified result or error, never a definitive `UNKNOWN` classification. The configured local server must enforce the same context limit; client token counting includes a small admission reserve and server-reported usage is checked after generation.

`verified=true` means the answer follows from the **entire selected snapshot under this finite formal semantics**, and its positive/negative certificate replays using evidence actually shown to the model. It does not establish that source documents are true. This hybrid verification performs symbolic reasoning, so its performance must not be attributed solely to the neural model.

`UNKNOWN` is a definitive label only after exhaustive bounded closure. A model abstention or exhausted budget has `status=null, verified=false` and an explicit reason. A supported atom and its opposite produce `CONFLICT`; contradictions do not imply unrelated statements.

## Run software checks only

Python 3.11+ standard library is sufficient. From this directory:

```powershell
python -m unittest discover -s tests -v
python -m micro_reasoner profiles
```

No model files or third-party Python packages are needed for these commands.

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
