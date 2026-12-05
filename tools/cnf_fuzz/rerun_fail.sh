#!/bin/bash
# Reruns the saved command of fuzz-out failure dirs (10 s cutoff, a timeout is no failure).
# usage: rerun_fail.sh FAIL_DIR...   prints "DIR ok|timeout|FAIL <last line>"
for d in "$@"; do
  cmd=$(grep '^cmd: ' "$d/info.txt" | sed 's/^cmd: //')
  out=$(cd "$d" && timeout 10 $cmd < /dev/null 2>&1); rc=$?
  if [ $rc -eq 0 ]; then echo "$d ok"
  elif [ $rc -eq 124 ]; then echo "$d timeout"
  else echo "$d FAIL rc=$rc $(echo "$out" | tail -1 | cut -c1-150)"; fi
done
