"""Bar H6: half a year of the whole vault, with exits, deposits, bond withdrawals, a change
of manager and a spell with nobody in the seat. Usage: python3 exp_vault.py"""
import math
import os
import random
import statistics
from multiprocessing import Pool

from clmath import amounts, range_around
from paths import gbm
from policies import fit
from rules import DAY, Params, strike
from vault import Refused, Vault

HERE = os.path.dirname(os.path.abspath(__file__))
SEEDS = range(10_000, 10_048)
DT = 300
WEEKS = 26
WEEK = 7 * DAY
CAPITAL = 1e6
WIDTH = 0.05
QUOTE = 0.002


def tokens(p, capital, spot):
    ref = strike(p, capital, spot)
    return amounts(ref.liq, ref.sa, ref.sb, spot)


def run(seed):
    p = Params()
    rng = random.Random(seed)
    k = p.fee / (1 - p.fee)
    floor, ceil = math.sqrt(1 - p.fee), 1 / math.sqrt(1 - p.fee)
    path = gbm(seed, WEEKS * WEEK // DT, DT, 0.6)
    pool = path[0]
    v = Vault(p, 0, pool)
    v.bid("first", QUOTE, 0.2 * CAPITAL, 0, pool)

    out = dict(events=0, breaches=0, short=0, exits=0, deposits=0, moves=0, refused=0, withdrawals=0, stranded={}, held={}, waits=[], seats=0, vacant=0, closes=0, drift=[], identity=0.0)
    centre = pool
    closed = 0

    def check():
        out["events"] += 1
        if v.manager is not None and v.requirement() > v.bond * (1 + 1e-9) + 1e-6:
            out["breaches"] += 1

    def attempt(call, *args):
        try:
            call(*args)
            check()
            return True
        except Refused:
            return False

    for i in range(1, len(path)):
        t = i * DT
        week = t // WEEK
        v.observe(t, pool)
        nxt = min(max(pool, path[i] * floor), path[i] * ceil)
        if nxt != pool:
            v.book.accrue(pool, nxt, k)
            pool = nxt

        if t >= v.deadline:
            old, supply, holder = v.ref, v.supply, v.manager
            outside = v.span is not None and not v.span[0] <= pool <= v.span[1]
            v.poke(t, pool)
            check()
            _, m, _, _, paid, issued, value, after = v.closes[-1]
            out["closes"] += 1
            out["held"][holder] = out["held"].get(holder, 0) + 1
            if v.manager is None and v.supply > 0 and not v.seatable(m):
                out["stranded"][holder] = out["stranded"].get(holder, 0) + 1
            closed = t
            if holder is None:
                out["vacant"] += 1
            elif supply > 0:
                line = old.value(m)
                if value < line * (1 - 1e-9):
                    out["short"] += 1
                out["identity"] = max(out["identity"], abs(value / after - line / supply) / (line / supply))
                promised = old.value(path[i]) / supply
                real = v.book.value(path[i]) / v.supply
                joined = v.supply / after - 1
                out["drift"].append((holder, real / promised - 1, outside, joined > 1e-9))
            if v.manager != holder:
                out["seats"] += 1
            if v.manager == "first":
                if attempt(v.reposition, "first", *fit(v.ref, *range_around(pool, WIDTH, p.spacing), pool, p.spacing), t, pool):
                    out["moves"] += 1
                    centre = pool
            continue

        if v.manager == "first" and not math.sqrt(1 - WIDTH / 2) <= pool / centre <= math.sqrt(1 + WIDTH / 2):
            if attempt(v.reposition, "first", *fit(v.ref, *range_around(pool, WIDTH, p.spacing), pool, p.spacing), t, pool):
                out["moves"] += 1
                centre = pool
            else:
                out["refused"] += 1
                centre = pool

        if not v.rested and not v.locked() and attempt(v.rest, t, pool):
            out["waits"].append(t - closed)
        if v.locked():
            continue
        left = v.deadline - p.lock - t
        band = (v.mark() / 1.004, v.mark() * 1.004)
        if left <= DT and v.supply == 0:
            x, y = tokens(p, CAPITAL, v.mark())
            for who, part in (("ann", 0.5), ("bob", 0.3), ("cat", 0.2)):
                attempt(v.commit, who, part * x, part * y, t, pool, band)
        elif left <= DT and rng.random() < 0.5:
            hx, hy = v.book.tokens(v.mark())
            part = rng.uniform(0.01, 0.1)
            if attempt(v.commit, "dan", part * hx * rng.uniform(1, 2), part * hy * rng.uniform(1, 2), t, pool, band):
                out["deposits"] += 1
        if v.manager is not None and left <= DT:
            m = v.mark()
            behind = max(0.0, v.ref.value(m) - v.book.value(m))
            want = 1.3 * v.need(v.standing if v.standing is not None else v.quote, v.book.value(m) + behind, m) + 2 * behind
            if v.bond < want:
                attempt(v.add_bond, v.manager, want - v.bond, t, pool)
        if week == 7 and v.rival is None and v.manager == "first":
            attempt(v.bid, "second", QUOTE + 0.0005, 0.2 * v.book.value(pool), t, pool)
        if week == 15 and v.manager == "second" and v.standing is not None:
            attempt(v.resign, "second", t, pool)
        if week == 18 and v.manager is None and v.rival is None:
            attempt(v.bid, "third", QUOTE, 0.2 * v.book.value(pool), t, pool)
        roll = rng.random()
        if roll < 1 / 1500:
            who = rng.choice(("ann", "bob", "cat", "dan"))
            if v.shares.get(who, 0.0) > 1.0 and attempt(v.exit, who, rng.uniform(0.05, 0.4) * v.shares[who], t, pool):
                out["exits"] += 1
        elif roll < 3 / 1500 and v.manager is not None:
            spare = v.bond - 1.5 * v.requirement()
            if spare > 0 and attempt(v.withdraw_bond, v.manager, 0.5 * spare, t, pool):
                out["withdrawals"] += 1
    return out


def main():
    with Pool() as pool:
        runs = pool.map(run, SEEDS, chunksize=1)
    total = {key: sum(r[key] for r in runs) for key in runs[0] if key not in ("drift", "identity", "stranded", "held", "waits")}
    names = {"first": "a +-5% book, re-centred", "second": "a vault at rest", "third": "a vault at rest, later", None: "nobody"}
    waits = sorted(w for r in runs for w in r["waits"])
    held = [d for r in runs for d in r["drift"]]
    drift = [d[1] for d in held]
    mean, se = statistics.fmean(drift), statistics.stdev(drift) / math.sqrt(len(drift))
    books = {"first": f"+-{100 * WIDTH:.0f}%, re-centred", "second": "at rest", "third": "at rest"}
    lines = [
        "# Half a year of the vault",
        "",
        f"{len(runs)} seeds, {WEEKS} weekly epochs each, 60% volatility. A manager quoting {1e4 * QUOTE:.0f} bps a week runs a",
        f"+-{100 * WIDTH:.0f}% book and re-centres it; a second manager outbids and sits passive, then resigns; the vault",
        "stands empty-seated for a spell; a third manager takes it. Depositors come and go throughout and",
        "the managers pull spare bond. Deposits are committed just before each lock, in the vault's own",
        "proportions. A vault left holding too little of one token has no seat.",
        "",
        "| | |",
        "|---|---|",
        f"| closes | {total['closes']:,} |",
        f"| closes with nobody in the seat | {total['vacant']:,} |",
        f"| changes of seat | {total['seats']:,} |",
        f"| exits | {total['exits']:,} |",
        f"| deposits | {total['deposits']:,} |",
        f"| bond withdrawals | {total['withdrawals']:,} |",
        f"| repositions accepted | {total['moves']:,} |",
        f"| repositions refused | {total['refused']:,} |",
        f"| events checked | {total['events']:,} |",
        f"| events after which the bond was below the requirement | {total['breaches']:,} |",
        f"| closes short at the mark | {total['short']:,} |",
        f"| largest error in value per share against the line at a close, at the mark | {max(r['identity'] for r in runs):.1e} |",
        "",
        "The vault never swaps, so a book that is run through leaves it in one token, and a vault holding",
        "too little of one token has no seat. How often a close left it that way, by what had the seat.",
        "(In this script nobody bids for an empty seat until week 18, so the last row is long.)",
        "",
        "| the seat was held by | closes | left unseatable |",
        "|---|---|---|",
        *[
            f"| {names[who]} | {sum(r['held'].get(who, 0) for r in runs):,} | {sum(r['stranded'].get(who, 0) for r in runs):,} |"
            for who in ("first", "second", "third", None)
        ],
        "",
        f"After a close the vault rests once the pool price is within {Params().guard} ticks of the mark. Someone tried every",
        f"five minutes: the wait was {waits[len(waits) // 2] // 60:,} minutes at the median, {waits[int(0.95 * len(waits))] // 60:,} at the 95th percentile, {waits[-1] // 60:,} at most.",
        "",
        "Depositors who stay, at the true price at each close, against what the line promised them:",
        f"mean {1e4 * mean:.2f} bps per epoch, standard error {1e4 * se:.2f}, standard deviation {1e4 * statistics.stdev(drift):.1f}, over {len(drift):,} closes.",
        "",
        "By who held the seat:",
        "",
        "| manager | book | closes | mean, bps | standard error |",
        "|---|---|---|---|---|",
    ]
    for who, book in books.items():
        xs = [d[1] for d in held if d[0] == who]
        lines.append(f"| {who} | {book} | {len(xs):,} | {1e4 * statistics.fmean(xs):.2f} | {1e4 * statistics.stdev(xs) / math.sqrt(len(xs)):.2f} |")
    lines += [
        "",
        "By what happened at the close:",
        "",
        "| price | deposits joined | closes | mean, bps | standard error | standard deviation |",
        "|---|---|---|---|---|---|",
    ]
    for outside in (False, True):
        for joined in (False, True):
            xs = [d[1] for d in held if d[2] == outside and d[3] == joined]
            if len(xs) > 1:
                lines.append(
                    f"| {'past the resting liquidity' if outside else 'inside the resting liquidity'} | {'yes' if joined else 'no'} | {len(xs):,} | "
                    f"{1e4 * statistics.fmean(xs):.2f} | {1e4 * statistics.stdev(xs) / math.sqrt(len(xs)):.2f} | {1e4 * statistics.stdev(xs):.1f} |"
                )
    lines += [
        "",
        f"H6. Bond never below the requirement: {'pass' if total['breaches'] == 0 else 'fail'}. No close short at the mark: "
        f"{'pass' if total['short'] == 0 else 'fail'}. Drift inside two standard errors of zero: {'pass' if abs(mean) <= 2 * se else 'fail'}.",
    ]
    with open(os.path.join(HERE, "results", "vault.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
