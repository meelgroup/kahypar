#!/usr/bin/env python3
# Fuzzes KaHyPar (CLI and C API) with hypergraphs built from random CNFs.
# usage: ./fuzz.py [--seed S] [--num N] [--build DIR]; in parallel: seq 1 12 | xargs -P 12 -I{} ./fuzz.py --seed {}
import argparse
import glob
import os
import random
import re
import shutil
import subprocess
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
GEN = os.path.join(HERE, "generators")

ap = argparse.ArgumentParser()
ap.add_argument("--seed", type=int, default=1)
ap.add_argument("--num", type=int, default=0, help="number of tests, 0 = forever")
ap.add_argument("-j", "--jobs", type=int, default=1, help="parallel workers, seeds SEED..SEED+J-1")
ap.add_argument("--test", type=int, default=None, help="rerun only this test of --seed")
ap.add_argument("--build", default=os.path.join(ROOT, "build"), help="KaHyPar build dir (Debug: asserts on)")
ap.add_argument("--build2", default=None,
                help="also run every test on this build and require the same partition (asserts must not change the search)")
ap.add_argument("-t", "--timeout", type=float, default=10, help="per KaHyPar call; a run past it is counted as timeout, never a failure")
ap.add_argument("--out", default=os.path.join(HERE, "fuzz-out"))
ap.add_argument("--ganak", type=float, default=0.35, help="share of tests set up as ganak uses KaHyPar")
ap.add_argument("--eps0", action="store_true", help="also epsilon = 0")
ap.add_argument("--evo", action="store_true", help="also the evolutionary presets (time-limited, nondeterministic)")
ap.add_argument("-v", "--verbose", action="store_true")
opts = ap.parse_args()
opts.build = os.path.abspath(opts.build)
if opts.build2:
    opts.build2 = os.path.abspath(opts.build2)
opts.out = os.path.abspath(opts.out)

CLI = os.path.join(opts.build, "kahypar", "application", "KaHyPar")
RUNNER = os.path.join(opts.build, "tools", "HgrRunner")
for b in (CLI, RUNNER):
    if not os.access(b, os.X_OK):
        sys.exit(f"missing {b}: cmake --build {opts.build} --target KaHyPar HgrRunner")

GANAK_PRESETS = [os.path.join(HERE, "configs", "ganak_fast.ini")] * 2 + [os.path.join(HERE, "configs", "ganak_quality.ini")]
PRESETS = sorted([os.path.join(ROOT, "config", f) for f in os.listdir(os.path.join(ROOT, "config")) if f.endswith(".ini")]
                 + GANAK_PRESETS[1:])


def preset_val(preset, key):
    with open(preset) as f:
        for line in f:
            if line.startswith(key + "="):
                return line.strip().split("=", 1)[1]
    return None


def is_evo(preset):
    return preset_val(preset, "partition-evolutionary") == "true"


if not opts.evo:
    PRESETS = [p for p in PRESETS if not is_evo(p)]


class Fail(Exception):
    pass


class Timeout(Exception):
    pass


def biere_bin():
    b = os.path.join(opts.out, "biere-fuzz")
    if not os.path.exists(b):
        os.makedirs(opts.out, exist_ok=True)
        tmp = f"{b}.{os.getpid()}"
        subprocess.check_call(["c++", "-O2", "-o", tmp, os.path.join(GEN, "cnf-fuzz-biere.cpp")])
        os.replace(tmp, b)
    return b


SIZES = {
    "biere": {"small": ["5", "12", "1"], "mid": [], "big": ["50", "120", "3"]},
    "brummayer": {"small": ["-i", "3", "-I", "12"], "mid": [], "big": ["-i", "40", "-I", "90"]},
    "csp": {"small": ["-n", "3", "-N", "10"], "mid": [], "big": ["-n", "60", "-N", "200"]},
    "blocks": {"small": ["-n", "6", "-N", "16"], "mid": [], "big": ["-n", "100", "-N", "300"]},
}


def gen_one(rng):
    g = rng.choice(list(SIZES))
    size = rng.choices(["small", "mid", "big"], [3, 4, 2])[0]
    s = str(rng.randint(0, 10**9))
    if g == "biere":
        cmd = [biere_bin(), s, "0"] + SIZES[g][size]
    else:
        cmd = [sys.executable, os.path.join(GEN, f"cnf-fuzz-{g}.py"), "-s", s, "-T", "0"] + SIZES[g][size]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=opts.timeout, check=True).stdout
    except subprocess.TimeoutExpired:
        raise Timeout()
    nv = 0
    cls = []
    for line in out.splitlines():
        line = line.strip()
        if not line or line[0] in "cp":
            continue
        cl = [int(x) for x in line.split()[:-1]]
        cls.append(cl)
        for lit in cl:
            nv = max(nv, abs(lit))
    return nv, cls, " ".join(cmd)


def gen_cnf(rng, ganak):
    nv = 0
    cls = []
    cmds = []
    for _ in range(rng.choice([1, 1, 1, 2, 3, 4])):
        n, c, cmd = gen_one(rng)
        cls += [[l + nv if l > 0 else l - nv for l in cl] for cl in c]
        nv += n
        cmds.append(cmd)
    if nv > 1 and rng.random() < 0.3:
        for _ in range(rng.randint(1, 5)):
            cls.append([rng.choice([1, -1]) * rng.randint(1, nv) for _ in range(rng.randint(2, 4))])
    if not ganak:
        if cls and rng.random() < 0.15:
            cls += [list(rng.choice(cls)) for _ in range(rng.randint(1, max(1, len(cls)//10)))]
        if nv > 0 and rng.random() < 0.1:
            nv += rng.randint(1, 20)
    return nv, cls, cmds


def ganak_hypergraph(rng, nv, cls):
    # as Counter::hyper_cut(): clauses as var sets, a part of them at deeper levels,
    # vars in > maxnet clauses cut up front, only vars in >= 2 clauses take part
    cls = [sorted({abs(l) - 1 for l in cl}) for cl in cls]
    cls = [c for c in cls if c]
    if cls and rng.random() < 0.4:
        a = rng.randrange(len(cls))
        b = rng.randrange(a, len(cls)) + 1
        cls = cls[a:b]
    maxnet = rng.choice([2000, 2000, 50, 10])
    occ = {}
    for i, c in enumerate(cls):
        for v in c:
            occ.setdefault(v, []).append(i)
    vs = sorted(v for v, o in occ.items() if 2 <= len(o) <= maxnet)
    if rng.random() < 0.5:
        vid = {v: i for i, v in enumerate(vs)}
        nets = []
        for c in cls:
            pins = [vid[v] for v in c if v in vid]
            if 2 <= len(pins) <= maxnet:
                nets.append(pins)
        return "ganak-dual", len(vs), nets
    return "ganak-primal", len(cls), [occ[v] for v in vs]


def free_hypergraph(rng, nv, cls):
    model = rng.choice(["dual", "dual", "primal", "lit"])
    if model == "dual":
        return model, nv, [sorted({abs(l) - 1 for l in cl}) for cl in cls]
    if model == "primal":
        occ = [[] for _ in range(nv)]
        for i, cl in enumerate(cls):
            for v in {abs(l) - 1 for l in cl}:
                occ[v].append(i)
        return model, len(cls), occ
    nets = [sorted({2 * (abs(l) - 1) + (l < 0) for l in cl}) for cl in cls]
    nets += [[2 * v, 2 * v + 1] for v in range(nv)]
    return model, 2 * nv, nets


def random_weights(rng, n, nets):
    fmt = rng.choice([0, 0, 1, 10, 11])
    ew = None
    vw = None
    if fmt in (1, 11):
        ew = [rng.choice([1, 1, rng.randint(1, 10), rng.randint(1, 1000)]) for _ in nets]
        if ew and rng.random() < 0.1:
            for _ in range(rng.randint(1, 3)):
                ew[rng.randrange(len(ew))] = 0
    if fmt in (10, 11):
        vw = [rng.choice([1, 1, rng.randint(1, 5), rng.randint(1, 30)]) for _ in range(n)]
    return fmt, ew, vw


def write_hgr(path, n, nets, fmt, ew, vw):
    with open(path, "w") as f:
        f.write(f"{len(nets)} {n}" + (f" {fmt}" if fmt else "") + "\n")
        for i, net in enumerate(nets):
            pre = [str(ew[i])] if ew is not None else []
            f.write(" ".join(pre + [str(p + 1) for p in net]) + "\n")
        if vw is not None:
            for w in vw:
                f.write(f"{w}\n")


def metrics(n, nets, ew, vw, k, part):
    cut = 0
    km1 = 0
    for i, net in enumerate(nets):
        w = ew[i] if ew is not None else 1
        lam = len({part[p] for p in set(net)})
        if lam > 1:
            cut += w
            km1 += w * (lam - 1)
    pw = [0] * k
    for v in range(n):
        pw[part[v]] += vw[v] if vw is not None else 1
    return cut, km1, pw


def read_part(path, n, k):
    if not os.path.exists(path):
        raise Fail(f"no partition file {path}")
    with open(path) as f:
        part = [int(x) for x in f.read().split()]
    if len(part) != n:
        raise Fail(f"partition has {len(part)} entries, need {n}")
    bad = [(v, p) for v, p in enumerate(part) if not 0 <= p < k]
    if bad:
        raise Fail(f"vertex {bad[0][0]} in block {bad[0][1]}, k = {k}")
    return part


def run(cmd, d):
    if opts.verbose:
        print(" ".join(cmd))
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=opts.timeout, cwd=d, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise Timeout()
    with open(os.path.join(d, "stdout.txt"), "w") as f:
        f.write(r.stdout)
    with open(os.path.join(d, "stderr.txt"), "w") as f:
        f.write(r.stderr)
    if r.returncode != 0:
        tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
        raise Fail(f"exit code {r.returncode}: " + " | ".join(tail))
    return r.stdout


B = ["true", "false"]
TWOWAY = ["twoway_fm", "twoway_hyperflow_cutter", "twoway_fm_hyperflow_cutter"]
KWAY = {"cut": ["kway_fm", "kway_fm_hyperflow_cutter", "kway_hyperflow_cutter"],
        "km1": ["kway_fm_km1", "kway_fm_hyperflow_cutter_km1", "kway_hyperflow_cutter"]}
IP_ALGOS = ["pool", "greedy_sequential", "greedy_global", "greedy_round", "greedy_sequential_maxpin",
            "greedy_global_maxpin", "greedy_round_maxpin", "greedy_sequential_maxnet", "greedy_global_maxnet",
            "greedy_round_maxnet", "lp", "bfs", "random"]


def flow_opts(rng, pre):
    size = rng.choice(["mf-style", "pw", "mpw"])
    return [f"--{pre}flow-execution-policy", rng.choice(["constant", "exponential", "multilevel"]),
            f"--{pre}flow-beta", str(rng.choice([1, 2, 128])),
            f"--{pre}hfc-size-constraint", size,
            f"--{pre}hfc-scaling", str(rng.choice([1.25, 2, 16] if size == "mf-style" else [0.2, 0.5, 1])),
            f"--{pre}hfc-distance-based-piercing", rng.choice(B),
            f"--{pre}hfc-mbc", rng.choice(B)]


def rich_cli_opts(rng, preset, objective):
    # context.h sanityCheck: recursive needs a flat direct IP; direct with a direct IP
    # needs it flat with a k-way IP refiner. Anything else aborts or asks on stdin.
    o = []

    def maybe(p, *args):
        if rng.random() < p:
            o.extend(args)

    direct = preset_val(preset, "mode") == "direct"
    ip_direct = preset_val(preset, "i-mode") == "direct"
    ip_rtype = preset_val(preset, "i-r-type")
    new_mode = rng.random() < 0.3
    if new_mode:
        direct = rng.random() < 0.5
        o += ["-m", "direct" if direct else "recursive"]
    if new_mode or rng.random() < 0.3:
        r = rng.choice(KWAY[objective]) if direct else rng.choice(TWOWAY)
        o += ["--r-type", r] + (flow_opts(rng, "r-") if "hyperflow" in r else [])
    ip_technique = None
    if not direct:
        ip_direct = True
        ip_technique = "flat"
    elif rng.random() < 0.2 or (new_mode and ip_direct):
        ip_direct = rng.random() < 0.3
        ip_technique = "flat" if ip_direct else rng.choice(["flat", "multi"])
    elif not ip_direct and rng.random() < 0.2:
        ip_technique = rng.choice(["flat", "multi"])
    elif ip_direct:
        ip_technique = "flat"
    o += ["--i-mode", "direct" if ip_direct else "recursive"]
    if ip_technique:
        o += ["--i-technique", ip_technique]
    ip_coarsening = ip_technique == "multi" and preset_val(preset, "i-c-type") is None
    ip_kway = direct and ip_direct
    ip_ok = KWAY[objective] if ip_kway else TWOWAY
    if ip_rtype not in ip_ok or rng.random() < 0.2:
        r = rng.choice(ip_ok)
        o += ["--i-r-type", r] + (flow_opts(rng, "i-r-") if "hyperflow" in r else [])
    maybe(0.2, "--r-runs", str(rng.choice([-1, 1, 2])))
    maybe(0.2, "--r-fm-stop", rng.choice(["simple", "adaptive_opt"]))
    maybe(0.2, "--r-fm-stop-i", str(rng.choice([1, 10, 350])))
    maybe(0.1, "--r-fm-stop-alpha", str(rng.choice([1, 4])))
    maybe(0.2, "--i-r-fm-stop", rng.choice(["simple", "adaptive_opt"]))
    maybe(0.2, "--i-r-fm-stop-i", str(rng.choice([1, 50])))
    maybe(0.2, "--i-r-runs", str(rng.choice([-1, 1])))
    for pre in ["c-", "i-c-"]:
        maybe(0.2, f"--{pre}type", rng.choice(["ml_style", "heavy_full", "heavy_lazy"]))
        maybe(0.2, f"--{pre}s", str(rng.choice([1, 2, 3.25])))
        maybe(0.2, f"--{pre}t", str(rng.choice([1, 10, 150, 160])))
        maybe(0.2, f"--{pre}rating-use-communities", rng.choice(B))
        maybe(0.2, f"--{pre}rating-heavy_node_penalty", rng.choice(["no_penalty", "multiplicative"]))
        maybe(0.2, f"--{pre}rating-acceptance-criterion", rng.choice(["best", "best_prefer_unmatched"]))
        maybe(0.1, f"--{pre}fixed-vertex-acceptance-criterion",
              rng.choice(["free_vertex_only", "fixed_vertex_allowed", "equivalent_vertices"]))
    maybe(0.3, "--i-algo", rng.choice(IP_ALGOS))
    maybe(0.3, "--i-runs", str(rng.choice([1, 2, 5, 20])))
    maybe(0.2, "--i-bp-algorithm", rng.choice(["worst_fit", "first_fit"]))
    maybe(0.2, "--i-bp-early-restart", rng.choice(B))
    maybe(0.2, "--i-bp-late-restart", rng.choice(B))
    maybe(0.2, "--i-bp-heuristic-prepacking", rng.choice(B))
    maybe(0.2, "--p-enable-deduplication", rng.choice(B))
    maybe(0.2, "--p-use-sparsifier", rng.choice(B))
    maybe(0.2, "--p-sparsifier-min-median-he-size", str(rng.choice([1, 2, 28])))
    maybe(0.1, "--p-sparsifier-max-hyperedge-size", str(rng.choice([3, 1200])))
    maybe(0.1, "--p-sparsifier-max-cluster-size", str(rng.choice([2, 10])))
    maybe(0.1, "--p-sparsifier-min-cluster-size", str(rng.choice([1, 2])))
    maybe(0.1, "--p-sparsifier-num-hash-func", str(rng.choice([1, 5])))
    maybe(0.1, "--p-sparsifier-combined-num-hash-func", str(rng.choice([10, 100])))
    maybe(0.2, "--p-detect-communities", rng.choice(B))
    maybe(0.2, "--p-detect-communities-in-ip", rng.choice(B))
    maybe(0.2, "--p-max-louvain-pass-iterations", str(rng.choice([1, 3, 100])))
    maybe(0.1, "--p-min-eps-improvement", str(rng.choice([0.0001, 0.5])))
    maybe(0.2, "--p-louvain-edge-weight", rng.choice(["hybrid", "uniform", "non_uniform", "degree"]))
    maybe(0.2, "--p-reuse-communities", rng.choice(B))
    maybe(0.1, "--p-large-he-threshold", str(rng.choice([2, 1000])))
    maybe(0.1, "--p-smallest-maxnet-threshold", str(rng.choice([2, 50000])))
    maybe(0.1, "--p-maxnet-removal-factor", str(rng.choice([0.001, 0.01, 0.5])))
    maybe(0.15, "--cmaxnet", str(rng.choice([2, 5, 20, 100])))
    if direct:
        maybe(0.2, "--vcycles", str(rng.randint(1, 3)))
    if any(x.startswith("--p-sparsifier") or x == "--p-use-sparsifier" for x in o):
        for key, val in [("max-hyperedge-size", "1200"), ("max-cluster-size", "10"), ("min-cluster-size", "2"),
                         ("num-hash-func", "5"), ("combined-num-hash-func", "100"), ("min-median-he-size", "28")]:
            if preset_val(preset, "p-sparsifier-" + key) is None and "--p-sparsifier-" + key not in o:
                o += ["--p-sparsifier-" + key, val]
    if ip_coarsening:
        for key, val in [("--i-c-type", "ml_style"), ("--i-c-s", "1"), ("--i-c-t", "150"),
                         ("--i-c-rating-score", "heavy_edge"), ("--i-c-rating-use-communities", "true"),
                         ("--i-c-rating-heavy_node_penalty", "no_penalty"),
                         ("--i-c-rating-acceptance-criterion", "best_prefer_unmatched"),
                         ("--i-c-fixed-vertex-acceptance-criterion", "fixed_vertex_allowed")]:
            if key not in o:
                o += [key, val]
    return o


def setup(rng, d, desc):
    ganak = rng.random() < opts.ganak
    nv, cls, cmds = gen_cnf(rng, ganak)
    desc["gen"] = cmds
    if ganak:
        model, n, nets = ganak_hypergraph(rng, nv, cls)
        fmt, ew, vw = 0, None, None
        preset = rng.choice(GANAK_PRESETS)
        k = 2
        eps = rng.choice([0.1, 0.1, 0.1, 0.03, 0.3])
        seed = 42
        api = rng.choice(["array", "array", "cli"])
    else:
        model, n, nets = free_hypergraph(rng, nv, cls)
        nets = [net for net in nets if net]  # hMetis cannot express an empty net
        fmt, ew, vw = random_weights(rng, n, nets)
        preset = rng.choice(PRESETS)
        k = rng.choice([2, 2, 2, 2, 3, 4, rng.randint(2, 16)])
        eps = rng.choice(([0.0] if opts.eps0 else []) + [0.001, 0.01, 0.03, 0.03, 0.1, 0.5, 1.0])
        seed = rng.randint(0, 10**6)
        api = "cli" if is_evo(preset) else rng.choice(["cli", "cli", "array", "object"])
    return ganak, model, n, nets, fmt, ew, vw, preset, k, eps, seed, api


def one_test(rng, d, desc):
    ganak, model, n, nets, fmt, ew, vw, preset, k, eps, seed, api = setup(rng, d, desc)
    if n < 2 or not nets:
        return "skip"
    k = min(k, n)
    hgr = os.path.join(d, "in.hgr")
    write_hgr(hgr, n, nets, fmt, ew, vw)
    direct = preset_val(preset, "mode") == "direct"
    objective = preset_val(preset, "objective")
    evo = is_evo(preset)
    tot_w = sum(vw) if vw is not None else n
    max_vw = max(vw) if vw is not None else 1

    fixed = None
    block_w = None
    improve = None
    if not ganak:
        if rng.random() < 0.15:
            fixed = [-1] * n
            for v in range(n):
                if rng.random() < 0.05:
                    fixed[v] = rng.randrange(k)
            with open(os.path.join(d, "fixed.txt"), "w") as f:
                f.write("".join(f"{x}\n" for x in fixed))
        if rng.random() < 0.1 and not evo:
            slack = rng.choice([1.0, 1.05, 1.3, 2.0])
            shares = [rng.randint(1, 5) for _ in range(k)]
            block_w = [max(1, -(-int(tot_w * slack * s) // sum(shares))) for s in shares]
            while sum(block_w) < tot_w:
                block_w[rng.randrange(k)] += 1
        if api != "cli" and direct and not evo and fixed is None and block_w is None and rng.random() < 0.3:
            improve = [v % k for v in range(n)]
            rng.shuffle(improve)
            with open(os.path.join(d, "start.txt"), "w") as f:
                f.write("".join(f"{x}\n" for x in improve))

    desc.update(ganak=ganak, model=model, n=n, nets=len(nets), fmt=fmt, preset=os.path.relpath(preset, ROOT),
                k=k, eps=eps, api=api, fixed=fixed is not None, block_w=block_w, improve=improve is not None)
    out_part = os.path.join(d, "out.part")
    extra = []
    if api == "cli":
        cmd = [CLI, "-h", hgr, "-k", str(k), "-e", str(eps), "-p", preset, "--seed", str(seed),
               "-w", "true", "-s", "true", "-q", "true", "-o", objective]
        extra = [] if ganak or rng.random() < 0.2 else rich_cli_opts(rng, preset, objective)
        if "-m" not in extra:
            cmd += ["-m", "direct" if direct else "recursive"]
        cmd += extra
        if evo:
            cmd += ["--time-limit", "1"]
        if fixed is not None:
            cmd += ["-f", os.path.join(d, "fixed.txt")]
        if block_w is not None:
            cmd += ["--use-individual-part-weights", "true", "--part-weights"] + [str(w) for w in block_w]
    else:
        cmd = [RUNNER, preset, hgr, str(k), str(eps), str(seed), out_part]
        if fixed is not None:
            cmd.append(f"fixed={os.path.join(d, 'fixed.txt')}")
        if block_w is not None:
            cmd.append("blockweights=" + ",".join(map(str, block_w)))
        if improve is not None:
            cmd.append(f"improve={os.path.join(d, 'start.txt')}:{rng.randint(1, 3)}")
        cmd.append(f"api={api}")
    desc["cmd"] = " ".join(cmd)

    def take_cli_part():
        for p in glob.glob(hgr + ".part*.KaHyPar"):
            shutil.move(p, out_part)

    out = run(cmd, d)
    if api == "cli":
        take_cli_part()
        m = re.search(r"\bcut=(\d+) .*\bkm1=(\d+) .*\bimbalance=", out)
        if not m:
            raise Fail("no RESULT line")
        rep = {"cut": int(m.group(1)), "km1": int(m.group(2))}
        m = re.search(r"\bL_max=(\d+)", out)
        lmax = int(m.group(1)) if m else None
    else:
        m = re.search(r"^objective (-?\d+)", out, re.M)
        if not m:
            raise Fail("no objective printed (exited early?): " + " | ".join(out.strip().splitlines()[-2:]))
        rep = {objective: int(m.group(1))}
        lmax = None
    part = read_part(out_part, n, k)
    cut, km1, pw = metrics(n, nets, ew, vw, k, part)
    real = {"cut": cut, "km1": km1}
    for key, val in rep.items():
        if val != real[key]:
            raise Fail(f"reported {key} {val}, real {real[key]}")
    if fixed is not None:
        for v in range(n):
            if fixed[v] != -1 and part[v] != fixed[v]:
                raise Fail(f"fixed vertex {v} of block {fixed[v]} ended up in {part[v]}")
    if improve is not None:
        start_cut, start_km1, start_pw = metrics(n, nets, ew, vw, k, improve)
        start = start_km1 if objective == "km1" else start_cut
        if max(start_pw) <= (1 + eps) * -(-tot_w // k) and real[objective] > start:
            raise Fail(f"improve made {objective} worse: {start} -> {real[objective]}")
    limits = block_w if block_w is not None else [lmax if lmax is not None else int((1 + eps) * -(-tot_w // k))] * k
    over = [b for b in range(k) if pw[b] > limits[b]]
    plain = api != "cli" or not extra
    if over and plain and max_vw == 1 and fixed is None and block_w is None:
        raise Fail(f"block {over[0]} weight {pw[over[0]]} > limit {limits[over[0]]} (weights {pw})")
    if not evo and rng.random() < 0.3:
        os.rename(out_part, out_part + ".1")
        run(cmd, d)
        if api == "cli":
            take_cli_part()
        with open(out_part) as f1, open(out_part + ".1") as f2:
            if f1.read() != f2.read():
                raise Fail("same seed, different partition")
    if opts.build2 and not evo:
        os.replace(out_part, out_part + ".b1")
        run([c.replace(opts.build, opts.build2, 1) if i == 0 else c for i, c in enumerate(cmd)], d)
        if api == "cli":
            take_cli_part()
        with open(out_part) as f1, open(out_part + ".b1") as f2:
            if f1.read() != f2.read():
                raise Fail(f"{opts.build2} gives a different partition")
    return ("imbalanced" if over else "ok") + ("-ganak" if ganak else "")


def unique_dir(prefix):
    # mkdir is atomic: parallel fuzzers never share or overwrite a directory
    n = 1
    while True:
        d = os.path.join(opts.out, f"{prefix}_{n}")
        try:
            os.mkdir(d)
            return d
        except FileExistsError:
            n += 1


def run_jobs():
    args = [a for a in sys.argv[1:]]
    for flag in ("-j", "--jobs", "--seed"):
        while flag in args:
            k = args.index(flag)
            del args[k:k + 2]
    procs = [subprocess.Popen([sys.executable, sys.argv[0], "--seed", str(opts.seed + k)] + args)
             for k in range(opts.jobs)]
    codes = [p.wait() for p in procs]  # not any(): it would stop waiting at the first failure
    sys.exit(1 if any(codes) else 0)


def main():
    os.makedirs(opts.out, exist_ok=True)
    if opts.jobs > 1:
        run_jobs()
    stats = {}
    i = opts.test if opts.test is not None else 0
    while True:
        rng = random.Random(opts.seed * 1000003 + i)
        d = unique_dir(f"run-{opts.seed}")
        desc = {}
        try:
            res = one_test(rng, d, desc)
        except Timeout:
            res = "timeout"
        except Exception as e:
            if not isinstance(e, Fail):
                e = Fail("fuzzer exception: " + traceback.format_exc())
            fd = unique_dir(f"fail-{opts.seed}-{i}")
            for x in os.listdir(d):
                shutil.move(os.path.join(d, x), fd)
            with open(os.path.join(fd, "info.txt"), "w") as f:
                f.write(f"error: {e}\nrerun: {sys.argv[0]} --seed {opts.seed} --test {i} --build {opts.build}"
                        + (f" --build2 {opts.build2}" if opts.build2 else "") + "\n")
                for key, val in desc.items():
                    f.write(f"{key}: {str(val).replace(d, fd)}\n")
            print(f"FAIL seed {opts.seed} test {i}: {str(e).splitlines()[0]}\n  {desc.get('cmd', '').replace(d, fd)}\n  saved in {fd}",
                  flush=True)
            res = "FAIL"
        stats[res] = stats.get(res, 0) + 1
        shutil.rmtree(d, ignore_errors=True)
        i += 1
        if opts.test is not None or (opts.num and i >= opts.num):
            break
        if i % 50 == 0:
            print(f"seed {opts.seed}: {i} tests {stats}", flush=True)
    print(f"seed {opts.seed} done: {stats}")
    sys.exit(1 if "FAIL" in stats else 0)


main()
