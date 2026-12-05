#!/usr/bin/env python3
# Drops KaHyPar CLI options (after -p PRESET) while the output still contains NEEDLE.
# usage: minimize_opts.py "KaHyPar -h in.hgr ... -p preset.ini OPTS..." NEEDLE [-t SECONDS]
# NEEDLE=TIMEOUT minimizes a hang: a try counts as failing if it runs past -t.
import argparse
import subprocess
import time

ap = argparse.ArgumentParser()
ap.add_argument("cmd")
ap.add_argument("needle")
ap.add_argument("-t", "--timeout", type=float, default=10,
                help="per try; for a non-TIMEOUT needle at most 3x the original run")
opts = ap.parse_args()

base = opts.cmd.split()
head, rest = base[:base.index("-p") + 2], base[base.index("-p") + 2:]
groups = []
for x in rest:
    if x.startswith("-") and not x.lstrip("-").replace(".", "").isdigit():
        groups.append([x])
    else:
        groups[-1].append(x)


def fails(gs, timeout):
    try:
        r = subprocess.run(head + [x for g in gs for x in g], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=timeout)
    except subprocess.TimeoutExpired:
        return opts.needle == "TIMEOUT"
    return opts.needle != "TIMEOUT" and opts.needle in r.stdout + r.stderr


start = time.time()
if not fails(groups, opts.timeout):
    raise SystemExit("the full command does not reproduce")
timeout = opts.timeout if opts.needle == "TIMEOUT" else min(opts.timeout, max(2.0, 3 * (time.time() - start)))
i = 0
while i < len(groups):
    if fails(groups[:i] + groups[i + 1:], timeout):
        groups = groups[:i] + groups[i + 1:]
    else:
        i += 1
print(" ".join(head + [x for g in groups for x in g]))
