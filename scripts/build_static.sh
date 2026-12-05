#!/usr/bin/env bash
# Release library (static) for ganak's static build; run from build/
set -euo pipefail

rm -rf .cmake CMake* cmake* Make* lib
cmake -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF ..
make -j$(nproc) kahypar
