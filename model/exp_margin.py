"""Bar B. Usage:
    python3 exp_margin.py tune
    python3 exp_margin.py validate K REPOSITION_DAYS LIQUIDATION_HOURS
"""
import itertools
import os
import sys
from multiprocessing import Pool

from paths import bootstrap, gbm, tape_log_returns
from policies import Recentre, Static
from rules import DAY, Params
from sim import run_epoch

HERE = os.path.dirname(os.path.abspath(__file__))
DT = 300
STEPS = 7 * DAY // DT
WIDTHS = (0.005, 0.01, 0.02, 0.05, 0.10)
ALLOW = 0.0005
GRID = list(itertools.product((2.0, 3.0, 4.0), (1, 3, 7), (1, 6)))
TUNE = range(0, 400)
HELD_OUT = range(10_000, 10_400)

WORLDS = {
    "vol 40%": dict(sigma=0.4),
    "vol 60%": dict(sigma=0.6),
    "vol 100%": dict(sigma=1.0),
    "jumps": dict(sigma=0.6, jump_rate=3.0, jump_size=0.04, gap=0.0953),
}
GATED = ("vol 40%", "vol 60%", "tape bootstrap")

_returns = None


def path_for(world, seed):
    global _returns
    if world == "tape bootstrap":
        if _returns is None:
            _returns = tape_log_returns(DT)
        return bootstrap(_returns, seed, STEPS, 72)
    return gbm(seed, STEPS, DT, **WORLDS[world])


def policy_for(kind, width):
    return Recentre(width) if kind.startswith("recentre") else Static(width)


def cell(job):
    k, rep, liq, world, kind, width, seeds = job
    p = Params(k=k, reposition_horizon=rep * DAY, liquidation_horizon=liq * 3600)
    factor = 2.0 if kind.endswith("x2") else 1.0
    n = liquidated = short_true = short_mark = 0
    worst_true = []
    bond = paid = fees = moves = 0.0
    for seed in seeds:
        r = run_epoch(p, path_for(world, seed), DT, policy_for(kind, width), bond_factor=factor)
        n += 1
        liquidated += r.liquidated
        over = r.residual - ALLOW
        if over > 0:
            short_true += 1
            worst_true.append(over)
        if r.gap_mark - ALLOW - r.bond > 0:
            short_mark += 1
        bond += r.bond
        paid += r.paid
        fees += r.fees
        moves += r.moves
    worst_true.sort()
    tail = worst_true[-1] if worst_true and len(worst_true) / n > 0.001 else 0.0
    return job[:6], dict(
        n=n,
        bond=bond / n,
        liquidated=liquidated / n,
        short_true=short_true / n,
        tail_true=tail,
        short_mark=short_mark / n,
        paid=paid / n,
        fees=fees / n,
        moves=moves / n,
    )


def run(jobs):
    with Pool() as pool:
        return dict(pool.imap_unordered(cell, jobs, chunksize=4))


def pct(x):
    return f"{100 * x:.2f}%"


def bps(x):
    return f"{1e4 * x:.1f}"


def tune():
    kinds = ("static", "recentre")
    jobs = [
        (k, rep, liq, world, kind, w, TUNE)
        for (k, rep, liq) in GRID
        for world in ("vol 40%", "vol 60%")
        for kind in kinds
        for w in WIDTHS
    ]
    out = run(jobs)
    lines = [
        "# Margin grid, tuning seeds 0 to 399",
        "",
        "One row per grid point. Worst case over the ten policies and the two gated volatilities.",
        "B4 is static books only, at 60% volatility.",
        "",
        "| k | reposition days | liquidation hours | bond for static 10% | bond for static 1% | B1 uncovered at true price | B1m uncovered at mark | B4 static liquidated | B2 | B4 |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for k, rep, liq in GRID:
        rows = {key: v for key, v in out.items() if key[:3] == (k, rep, liq)}
        b10 = rows[(k, rep, liq, "vol 60%", "static", 0.10)]["bond"]
        b1 = rows[(k, rep, liq, "vol 60%", "static", 0.01)]["bond"]
        true = max(v["short_true"] for v in rows.values())
        mark = max(v["short_mark"] for v in rows.values())
        liqd = max(v["liquidated"] for key, v in rows.items() if key[3] == "vol 60%" and key[4] == "static")
        lines.append(
            f"| {k:g} | {rep} | {liq} | {pct(b10)} | {pct(b1)} | {pct(true)} | {pct(mark)} | {pct(liqd)} | "
            f"{'pass' if b10 <= 0.20 else 'fail'} | {'pass' if liqd <= 0.05 else 'fail'} |"
        )
    write("margin_tuning.md", lines)


def validate(k, rep, liq):
    kinds = ("static", "recentre", "recentre x2")
    worlds = list(WORLDS) + ["tape bootstrap"]
    jobs = [(k, rep, liq, world, kind, w, HELD_OUT) for world in worlds for kind in kinds for w in WIDTHS]
    out = run(jobs)
    lines = [
        f"# Margin rule on held-out seeds 10,000 to 10,399 (k={k:g}, reposition {rep} d, liquidation {liq} h)",
        "",
        "Amounts in bps of managed capital unless marked. Uncovered means depositors end more than 5 bps",
        "below the reference after the bond has paid. Tail is the largest uncovered amount when more than",
        "0.1% of epochs are uncovered.",
        "",
    ]
    for world in worlds:
        gated = "gated" if world in GATED else "reported only"
        lines += [
            f"## {world} ({gated})",
            "",
            "| policy | bond | liquidated | uncovered at true price | tail | uncovered at mark | mean paid from bond | mean fees | moves |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for kind in kinds:
            for w in WIDTHS:
                v = out[(k, rep, liq, world, kind, w)]
                lines.append(
                    f"| {kind} {w:.1%} | {pct(v['bond'])} | {pct(v['liquidated'])} | {pct(v['short_true'])} | "
                    f"{bps(v['tail_true'])} | {pct(v['short_mark'])} | {bps(v['paid'])} | {bps(v['fees'])} | {v['moves']:.1f} |"
                )
        lines.append("")
    write(f"margin_validation_k{k:g}_{rep}d_{liq}h.md", lines)


def write(name, lines):
    path = os.path.join(HERE, "results", name)
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    if sys.argv[1] == "tune":
        tune()
    else:
        validate(float(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]))
