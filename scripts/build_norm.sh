#!/usr/bin/env bash
# Release library (shared) for ganak; run from build/
set -euo pipefail

rm -rf .cmake CMake* cmake* Make* lib
cmake -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=ON ..
make -j$(nproc) kahypar
