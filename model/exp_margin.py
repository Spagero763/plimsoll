"""Bar B for the rule as shipped: the bond covers the worst gap at every price.
Held-out seeds only. Usage: python3 exp_margin.py"""
import os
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
SEEDS = range(10_000, 10_400)
BOOKS = [("static", 1.0), ("recentre", 1.0), ("recentre", 1.5), ("recentre", 3.0)]

WORLDS = {
    "vol 40%": dict(sigma=0.4),
    "vol 60%": dict(sigma=0.6),
    "vol 100%": dict(sigma=1.0),
    "jumps": dict(sigma=0.6, jump_rate=3.0, jump_size=0.04, gap=0.0953),
    "crash": dict(sigma=0.6, gap=0.5108),
    "tape bootstrap": None,
}

_returns = None


def path_for(world, seed):
    global _returns
    if world == "tape bootstrap":
        if _returns is None:
            _returns = tape_log_returns(DT)
        return bootstrap(_returns, seed, STEPS, 72)
    return gbm(seed, STEPS, DT, **WORLDS[world])


def cell(job):
    world, kind, factor, width = job
    p = Params()
    n = short_true = short_mark = slashed = 0
    worst_true = bond = paid = fees = moves = refused = 0.0
    for seed in SEEDS:
        policy = Recentre(width) if kind == "recentre" else Static(width)
        r = run_epoch(p, path_for(world, seed), DT, policy, bond_factor=factor)
        n += 1
        over = r.residual - ALLOW
        if over > 0:
            short_true += 1
            worst_true = max(worst_true, over)
        short_mark += r.gap_mark - ALLOW - r.bond > 1e-12
        slashed += r.paid > 0
        bond += r.bond
        paid += r.paid
        fees += r.fees
        moves += r.moves
        refused += r.rejected
    return job, dict(
        bond=bond / n,
        short_true=short_true / n,
        worst_true=worst_true,
        short_mark=short_mark / n,
        slashed=slashed / n,
        paid=paid / n,
        fees=fees / n,
        moves=moves / n,
        refused=refused / n,
    )


def pct(x):
    return f"{100 * x:.2f}%"


def bps(x):
    return f"{1e4 * x:.1f}"


def main():
    jobs = [(w, kind, f, width) for w in WORLDS for kind, f in BOOKS for width in WIDTHS]
    with Pool() as pool:
        out = dict(pool.imap_unordered(cell, jobs, chunksize=2))
    lines = [
        "# Bond rule on held-out seeds 10,000 to 10,399",
        "",
        "The bond must cover the worst gap at every price, checked when the seat is taken and at every",
        "reposition. Weekly epochs on a 5-minute grid. Amounts in bps of managed capital unless marked.",
        "Uncovered means depositors end more than 5 bps below the reference after the bond has paid.",
        "The crash world adds one 40% drop to 60% volatility.",
        "",
    ]
    for world in WORLDS:
        lines += [
            f"## {world}",
            "",
            "| book | bond | uncovered at mark | uncovered at true price | largest at true price | epochs with a payment | mean paid | mean fees | moves | refused moves |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ]
        for kind, f in BOOKS:
            for width in WIDTHS:
                v = out[(world, kind, f, width)]
                label = f"{kind} {width:.1%}" + (f", {f:g}x bond" if f != 1.0 else "")
                lines.append(
                    f"| {label} | {pct(v['bond'])} | {pct(v['short_mark'])} | {pct(v['short_true'])} | "
                    f"{bps(v['worst_true'])} | {pct(v['slashed'])} | {bps(v['paid'])} | {bps(v['fees'])} | "
                    f"{v['moves']:.1f} | {v['refused']:.0f} |"
                )
        lines.append("")
    with open(os.path.join(HERE, "results", "margin_validation.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
