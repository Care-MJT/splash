#!/bin/sh
set -eu
kit=$(cd "$(dirname "$0")" && pwd)
test -f build/engine/libsplash.a
xcrun -sdk macosx clang++ -std=c++20 -O3 -Wall -Wextra -Werror -Iruntime -Idev -I. \
  -mmacosx-version-min=26.4 -fobjc-arc "$kit/gate_control.mm" build/engine/libsplash.a \
  -framework Foundation -framework Metal -framework IOKit -framework IOSurface \
  -framework AVFoundation -framework CoreMedia -framework CoreVideo -o build/projection-control
build/projection-control
