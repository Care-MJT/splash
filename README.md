# Try Mistral 5 Nano on an M1 or M2 Mac

If you have an M2, the first test would help most. It checks whether Metal can run the step that picks which tokens to keep. You can run it without the model. We have no M2 results yet.

Use an Apple Silicon Mac with macOS 26.4 or later, Git, Python 3.13 and Xcode with the Metal tools. Download `nano-source.bundle`, `nano-test-kit.zip` and `SHA256SUMS` to the same new folder. Run these steps there. The Git bundle holds the source and tests. You can use it offline.

```sh
shasum -a 256 -c SHA256SUMS
unzip nano-test-kit.zip
cd nano-test-kit
python3.13 -B test_logs.py
```

## Test the small patch

```sh
shasum -a 256 -c SHA256SUMS
git clone --branch fix/nano-select-512 ../nano-source.bundle selector-src
python3.13 -B test_nano.py selector selector-src selector-logs
```

Look for two passes in `selector-logs/results.txt`. A build error or a missing row means the run did not finish. Each run needs a fresh log folder. The script checks the source tree and builds in a temp folder. It leaves your checkout alone.

To see the old result, use a fresh clone at the base of the patch. Run these lines one at a time. Save the last error if it fails.

```sh
git clone --local selector-src control-src
patch="$PWD/selector.patch"
cd control-src
git switch --detach 0479a7473cdf1a007d5eb96e0187d5c17c323cc7
git apply --index --include=dev/tests/engine/token_attention_metal_test.mm "$patch"
make -j6 build/engine-tests/token-attention build/splash.metallib
env -u MTL_SHADER_VALIDATION build/engine-tests/token-attention build/splash.metallib index-only
MTL_SHADER_VALIDATION=1 build/engine-tests/token-attention build/splash.metallib index-only
cd ..
```

On a 64 GiB M1 Max MacBook Pro with macOS 27.3.1, the old code got 448 threads with shader checks on. The select step needs 512. The new code asks for 512 and passed both runs. The raw probe still shows 448 for the default setting. The small patch leaves a build error in a later step on this Mac.

## Try the full test

Use a Mac with room for the long tests. We ran them on a 64 GiB M1 Max and a 128 GiB M5 Max. The full draft test alone took nine minutes on the MacBook.

```sh
git clone --branch preview/nano-m1-sgf1 ../nano-source.bundle trial-src
python3.13 -B test_nano.py sgf1 trial-src trial-logs
```

Expect seven passes. With shader checks off and on, the script runs the short test, all 37 token checks and 48 draft checks against the CPU. It then runs the full draft test with shader checks on. It fails if a case gets skipped. The script applies each draft patch on its own in a temp copy.

This build uses SIMD groups for seven token and eight draft kernels. The flag is off by default. Use `make -j6 SPLASH_SGF_COMPAT=1 build/splash` in the trial clone to build the engine. Keep that flag on for each build in that folder.

## Send a result

Please reply on [#217](https://github.com/paperniuk/splash/pull/217) with the chip, RAM, GPU core count, macOS build, Xcode version, Git commit and the rows from `results.txt`. If a step fails, include its first error. Remove local paths, names and private prompts. Please keep weights on your Mac.

## Check the model

Use a fresh home and cache for this test. Splash 1.9.3 can delete old cache files. Keep your normal install and data apart from this trial. To roll back, stop the test server and start your usual build with its own data folder.

We used both UD-Q4_K_XL shards from [Unsloth](https://huggingface.co/unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF/tree/230bd63684ec5070de38c6feecec8ce2767de429) and [DFlash2](https://huggingface.co/tlwu/NemoChonk-Nano-95B-A7B-DFlash2/tree/9ab9d4aa5aa89e631f4f2e8b640e96e03943abd6). Allow about 55 GB on disk for the weights. We set 8 GiB for experts, one chat at a time and 8,192 tokens. We have no results for a 32 GiB Mac.

For a fresh local test server with those weights, set PORT to its loopback port. Start each test with a cold cache. For the disk test, stop the server after the cold leg. Start it again with the same test cache and run the replay leg. Use the BF16 image file for the vision test.

```sh
python3.13 -B smoke.py --port "$PORT"
python3.13 -B smoke.py --port "$PORT" --vision
python3.13 -B smoke.py --port "$PORT" --restart-phase cold
# Stop and start the test server with the same disk cache.
python3.13 -B smoke.py --port "$PORT" --restart-phase replay
```

## What to review

For the small fix alone, use `selector.patch` on `0479a747`. For the whole trial use `full-trial.patch` on that same base. Pick just one. If you cloned the bundle you already have the changes. To see just the compiler work, compare `3e90a755` with `5c2964dc` or read `compiler-only.patch`.

See [the original report](https://github.com/paperniuk/splash/pull/217#issuecomment-8169457368) for the hardware results. A separate [clock test](benchmark/README.md) covers a time stamp that failed in the Python suite. That patch stays out of both branches.

## Before the next release

- Run the same build on an idle M1 Max Studio and an M2. Check the full model, images, tools, stream cuts and disk restore. For disk restore, look for the same answer and at least 2,080 of 2,086 tokens read back.
- Compare speed and output on the same prompts. Swap the run order. Record time to first token, tokens per second, peak memory and disk reads. Test long chats, several users and low free memory.
- Run the full project checks on the final code. List each skip and failure. Check Qwen, Muse and Inkling. Test a fresh download, install and rollback. Keep the current stable build until those checks pass.
- On M5 we still see a Q8 repeat mismatch and a sporadic INT8 prefill error with shader checks on. This kit leaves both paths alone. It also leaves out the separate matrix change in [Inco #1536](https://github.com/incoai/splash/pull/1536).

The logs for the packaged CLI name local commit `33661398`. The public source at `5c2964dc` groups the work into three commits. Both trees have Git ID `423a16d642a4d051202d0ffa16c2936d3404f734`. The checksums cover files in the kit. They do not verify who built them.
