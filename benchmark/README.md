# Why the first time stamp can read 0.01

The Python suite checks that the first idle reading has time zero. In one run it had time 0.01. The same test passed on its own. We saw this on the trial branch. The benchmark and this test file match the base of the port.

The load test reads the idle state before it starts the clock. It then sets up the clients and writes the old reading with the new time. The list in memory already uses zero for that point.

The small test here adds a 35 ms wait to setup. The first stamp then read 0.04 on our M5 Max. The patch sets that one stamp to zero. With the same wait, the test passed. All 73 tests in the module also passed with the patch. The rest of the clock stays live.

This patch is for review on its own. It is outside the Nano branches. Set KIT to the full path of the test kit. Run each step in a fresh trial checkout with the dev tools installed. Keep the first failure.

```sh
make install-development
PYTHONPATH="$PWD" .venv/bin/python "$KIT/benchmark/clock-case.py"
git apply --check "$KIT/benchmark/idle-sample.patch"
git apply "$KIT/benchmark/idle-sample.patch"
PYTHONPATH="$PWD" .venv/bin/python "$KIT/benchmark/clock-case.py"
.venv/bin/python -m unittest dev.tests.tools.test_serving_benchmark
```
