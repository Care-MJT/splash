# M5 Max projection failures on Inco Splash 1.9.3

**Two numerical test failures reproduce on unmodified upstream code with Metal shader validation enabled.** A fork change is unnecessary to trigger them. The evidence does not establish incorrect model responses, a specific Apple compiler fault or a race in Splash. These are weight-free native tests.

[Build identities](evidence/builds.txt)

## Discovery and evidence

The broader tests of the Apple7/8 port first showed 910 failed matrix comparisons and four INT8 failures on an M5 Max. That long run included a pause. To isolate the port, we used a clean [1.9.3 checkout](https://github.com/incoai/splash/tree/0f6074d4fb75d46f692ba410fe993916ae7b6cec), built the native test and its combined library, and ran the two filtered sections serially. Each leg ran matrix first, then INT8. No pause occurred inside those eight commands. The [status file](evidence/status) records the actual order and exit codes.

| Section | Plain | Validated | Validated | Plain |
| --- | ---: | ---: | ---: | ---: |
| Matrix, filter q2k | [0](evidence/upstream-matrix-plain.log) | [28](evidence/upstream-matrix-validated.log) | [33](evidence/upstream-matrix-validated2.log) | [0](evidence/upstream-matrix-plain2.log) |
| INT8, filter q4k | [0](evidence/upstream-int8-plain.log) | [1](evidence/upstream-int8-validated.log) | [8](evidence/upstream-int8-validated2.log) | [0](evidence/upstream-int8-plain2.log) |

Each number counts failed comparisons. A single bad projection can fail several. The test prints at most eight examples per section. Plain logs matched each other byte for byte within each section. The logs contain summaries, so this cannot establish equality of all raw output tensors. A focused filter can change the random inputs by changing which previous cases consumed the generator. Treat these as separate reproductions of the failure patterns.

The original run stopped the known competing test queue. It did not record every inherited Metal variable or guarantee machine-wide GPU exclusivity. The [upstream guide](https://github.com/incoai/splash/blob/0f6074d4fb75d46f692ba410fe993916ae7b6cec/docs/validate.md#L26-L38) warns about concurrent Metal work and altered instrumentation. Our new runner clears inherited Metal variables. The saved eight logs predate that runner. The original build log reached linking. Its exit status was not recorded separately. We rehashed both files against the recorded digests.

## Why the printed formats matter

**Matrix.** [The fixture](https://github.com/incoai/splash/blob/0f6074d4fb75d46f692ba410fe993916ae7b6cec/dev/tests/engine/gguf_projection_test.mm#L551-L600) selects the up weight by format and the gate three positions later. The full matrix format list puts Q2_K at 8 and IQ2_XS at 11. The host control confirmed this exact pair. Both first failures name the gate. The first run saw −0.201171875 outside the fp64 interval [−0.171875, −0.13671875] at row 32, column 0, with four splits and seven lanes. A rounding-tolerance change would obscure a material error.

**INT8.** [The fixture](https://github.com/incoai/splash/blob/0f6074d4fb75d46f692ba410fe993916ae7b6cec/dev/tests/engine/gguf_projection_test.mm#L135-L157) keeps Q4_K as the base format and marks uniform codes separately. The q4k filter includes both. The first failure was a split reduction at 600 rows, K 1280. The second run failed eight row comparisons at 96 rows, K 5120. The text “fused plain” refers to the epilogue, even under validation. The old log cannot identify the exact split count, rows or segment. A shared root cause with the matrix test remains unproven.

## Proposed changes, in order

1. **Review the [test-only patch](patches/projection-checks.patch) first.** It checks the intermediate gate independently of the output, names both weights and records the effective INT8 format, starting column, row and split count where applicable. It leaves tolerances and production code untouched. Its Metal library matched the original byte for byte. [Host negative controls](evidence/host-control.log) caught a gate-only error and a separate output error. The two FAIL lines are intentional. The patched test still needs a full GPU pass.
2. **Test [@taljeon's existing PR 1536](https://github.com/incoai/splash/pull/1536) on this mixed pair.** The [included adaptation](patches/1536-on-1.9.3.patch) applies the author's hunks from head `4764c668ae6a405c9568719e6a94f609cd5f0753` to 1.9.3. It stores two sums in float2. The author reports success with IQ2_XS on an M5 Pro. Our case exercises a split BF16 gate. We compiled this change here and checked kernel memory. Numerical verification remains open. Keep credit and review on that PR. If [#1567](https://github.com/incoai/splash/pull/1567) lands first, also check its new tile_sums callers.
3. **Treat [the INT8 patch](patches/experiment-int8-pairs.patch) as an experiment only.** It holds the two row fragments for each element in a float2 through the K loop and writes the existing layout at the end. It retains the same per-element FMA order. The helper also feeds other matrix and expert kernels. It passed compilation and the static kernel memory check. Neither numerical behavior nor speed has been verified. Do not merge on these results. If it fails, isolate the team reduction and fused versus standalone schedules with fixed inputs. Discard the change unless it removes the failures and preserves ordinary results and performance.

Do not suppress validation, exclude M5 checks or loosen their bounds. If the matrix failure persists, capture the gate before the up pass in separate submissions and compare with the joined run. An already incorrect first gate would rule out later reuse of its scratch by the up pass for that case. Keep this diagnostic out of the production scheduler.

## Review record

Three reviewers each completed three passes. Panel A (Astra) traced the gate pairing, inspected dispatch and scratch reuse, and proposed the independent gate check. Panel B (Opus 5.5) traced the uniform prefill path, reviewed prior validation exceptions and proposed isolating instrumentation. The clerk (Sol) checked the logs and hashes, reviewed the documented limits and identified missing environment records.

We declined to add a validation exemption. The current `unjudged` pass does not repeat the mixed matrix case. The hardening patch keeps failures visible. The original eight captures and the [CPU control](gate_control.mm) serve different purposes. The injected failures confirm detection, and cannot establish that a runtime change fixes the hardware result.

## Reproduce

Use a dedicated idle M5 Max, Xcode with Metal tools, Git and Python 3.12 or 3.13. Run commands from the extracted directory. The Git tag includes the tests. GitHub's exported source archives may omit them. No model files or serving process are needed.

```sh
shasum -a 256 -c SHA256SUMS
python3.13 -B -m unittest -v test_reproduce
python3.13 -B reproduce.py --audit evidence
```

The offline audit deliberately exits **1** for the saved failures. Exit **0** means all eight checks passed. Exit **2** means an incomplete or invalid run. The [offline tests](evidence/offline-tests.txt) include a simulated launch sequence and twelve malformed cases.

```sh
sh build.sh base ../stock
sh build.sh matrix ../matrix
sh build.sh int8 ../int8
sh build.sh checks ../checks
python3.13 -B reproduce.py --source ../stock --out ../stock-results
python3.13 -B reproduce.py --source ../matrix --out ../matrix-results
python3.13 -B reproduce.py --source ../int8 --out ../int8-results
python3.13 -B reproduce.py --source ../checks --out ../checks-results
```

Run each command separately and keep every exit code. Each checkout and output path must be new. Each GPU invocation runs both sections in each mode and writes full logs, source differences and hashes. The first three builds use the same test code. Evaluate each section independently. The INT8 failures can make the matrix candidate exit 1 and vice versa. The checks variant can report additional failures. Use `sh build.sh checks-matrix ../checks-matrix` for the stronger gate comparison together with #1536.

For confirmation repeat on another idle M5 and OS build. Add `--repeat 10` with a fresh output directory for 20 plain and 20 validated samples per section. Verify that the baseline still fails on that host. A quiet baseline makes the trial inconclusive. Check raw ordinary outputs against unchanged seeds, then test all formats, LoRA, the full native suite and performance before recommending any runtime patch. A separate Metal suite occupied the M5 during patch review. We used the saved upstream runs and offline builds to avoid interference. Patched GPU results are pending.
