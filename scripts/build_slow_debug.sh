#!/bin/bash
# Debug build with every expensive check (KAHYPAR_SLOW_DEBUG), only to hunt a hard bug.
# usage: scripts/build_slow_debug.sh [BUILD_DIR (default build-slow)] [extra cmake args, e.g. -DCMAKE_CXX_FLAGS_DEBUG="-O0 -g"]
set -e
src=$(cd "$(dirname "$0")/.." && pwd)
dir=${1:-$src/build-slow}
shift || true
cmake -S "$src" -B "$dir" -DCMAKE_BUILD_TYPE=Debug -DKAHYPAR_SLOW_DEBUG=ON -DBUILD_SHARED_LIBS=ON "$@"
cmake --build "$dir" -j"$(nproc)" --target KaHyPar HgrRunner
