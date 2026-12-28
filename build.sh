#!/bin/sh
# From this kit, build one independent checkout. No model or GPU execution.
set -eu
kit=$(cd "$(dirname "$0")" && pwd)
variant=${1:?choose base, matrix, int8, checks, or checks-matrix}
dest=${2:?pass a new checkout path}
case "$variant" in
  base) set -- ;;
  matrix) set -- 1536-on-1.9.3 ;;
  int8) set -- experiment-int8-pairs ;;
  checks) set -- projection-checks ;;
  checks-matrix) set -- projection-checks 1536-on-1.9.3 ;;
  *) echo "unknown build" >&2; exit 2 ;;
esac
if [ -e "$dest" ]; then echo "choose a new directory" >&2; exit 2; fi
git clone --quiet --no-checkout --depth 1 --branch 1.9.3 https://github.com/incoai/splash.git "$dest"
cd "$dest"
git checkout --quiet --detach 0f6074d4fb75d46f692ba410fe993916ae7b6cec
test "$(git rev-parse HEAD)" = 0f6074d4fb75d46f692ba410fe993916ae7b6cec
for patch do git apply "$kit/patches/$patch.patch"; done
git diff --check
make -j3 build/engine-tests/gguf-projection build/engine-tests/production-and-test.metallib
shasum -a 256 build/engine-tests/gguf-projection build/engine-tests/production-and-test.metallib
case "$variant" in checks*) sh "$kit/host-control.sh" ;; esac
