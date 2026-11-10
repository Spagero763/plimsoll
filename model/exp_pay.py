"""Bar D on the real tape, in daily epochs. Usage: python3 exp_pay.py"""
import os

from paths import tape_blocks
from policies import Churn, Passive, Static
from rules import DAY, Params, pay_fee_share, pay_over_credit, pay_over_hurdle
from sim import run_blocks

HERE = os.path.dirname(os.path.abspath(__file__))
SHARE = 0.20
FIT_DAYS = 3

BOOKS = (
    ("passive", Passive, 1.0),
    ("static 5%", lambda: Static(0.05), 1.0),
    ("static 2%", lambda: Static(0.02), 1.0),
    ("churn 2% / 100 ticks", lambda: Churn(0.02, 100), 4.0),
    ("churn 0.5% / 50 ticks", lambda: Churn(0.005, 50), 4.0),
)


def days(blocks):
    start = blocks[0][0]
    out = [[] for _ in range(7)]
    for b in blocks:
        i = (b[0] - start) // DAY
        if i < 7:
            out[i].append(b)
    return out


def bps(x):
    return f"{1e4 * x:.1f}"


def main():
    p = Params(epoch=DAY)
    tape = days(tape_blocks())
    runs = {name: [run_blocks(p, day, make(), bond_factor=f) for day in tape] for name, make, f in BOOKS}

    passive = runs["passive"]
    scale = sum(r.fees for r in passive[:FIT_DAYS]) / sum(r.credit for r in passive[:FIT_DAYS])
    hurdle = sum(r.fees for r in passive[:FIT_DAYS]) / FIT_DAYS

    def pays(r):
        excess = -r.gap_mark
        return (
            pay_fee_share(SHARE, r.fees, excess),
            pay_over_credit(SHARE, excess, scale * r.credit),
            pay_over_hurdle(SHARE, excess, hurdle),
        )

    lines = [
        "# Manager pay on the real tape",
        "",
        "Seven daily epochs, share 20%. Amounts in bps of capital, for a vault small enough not to move",
        "the pool: the whole pool collected about 6,700 USDC in fees that week. The fee-credit scale and the hurdle",
        f"are fitted on days 1 to {FIT_DAYS} and judged on the rest.",
        "",
        f"Fitted scale on the block-sampled credit: {scale:.3f}. Fitted hurdle: {bps(hurdle)} bps a day.",
        "",
        "## Credit against what the reference range really collected",
        "",
        "| day | reference fees | raw credit | credit / fees | scaled credit / fees |",
        "|---|---|---|---|---|",
    ]
    for i, r in enumerate(passive):
        lines.append(
            f"| {i + 1} | {bps(r.fees)} | {bps(r.credit)} | {r.credit / r.fees:.2f} | {scale * r.credit / r.fees:.2f} |"
        )

    lines += [
        "",
        "## D1. Paid to a manager who never leaves the reference range, days 4 to 7, scaled to a week",
        "",
        "| rule | pay | bar (1 bp) |",
        "|---|---|---|",
    ]
    held = passive[FIT_DAYS:]
    week = 7 / len(held)
    for label, i in (("P1 fee share", 0), ("P2 over fee credit", 1), ("P4 over fixed hurdle", 2)):
        total = week * sum(pays(r)[i] for r in held)
        lines.append(f"| {label} | {bps(total)} | {'pass' if total <= 1e-4 else 'fail'} |")

    lines += [
        "",
        "## D1 with the split reversed",
        "",
        "Added after the table above showed P2 and P4 both passing with one fitted number each, which",
        "the bar's tie-break does not separate. Fitted on days 4 to 7, judged on days 1 to 3.",
        "",
        "| rule | pay | bar (1 bp) |",
        "|---|---|---|",
    ]
    late, early = passive[FIT_DAYS:], passive[:FIT_DAYS]
    scale_r = sum(r.fees for r in late) / sum(r.credit for r in late)
    hurdle_r = sum(r.fees for r in late) / len(late)
    week_r = 7 / len(early)
    p2 = week_r * sum(pay_over_credit(SHARE, -r.gap_mark, scale_r * r.credit) for r in early)
    p4 = week_r * sum(pay_over_hurdle(SHARE, -r.gap_mark, hurdle_r) for r in early)
    lines.append(f"| P2 over fee credit (scale {scale_r:.3f}) | {bps(p2)} | {'pass' if p2 <= 1e-4 else 'fail'} |")
    lines.append(f"| P4 over fixed hurdle ({bps(hurdle_r)} bps a day) | {bps(p4)} | {'pass' if p4 <= 1e-4 else 'fail'} |")

    lines += [
        "",
        "## Every book, whole week",
        "",
        "| book | bond | fees | excess over reference | taken from bond | moves | pay P1 | pay P2 | pay P4 | days below reference with pay |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, _, _ in BOOKS:
        rs = runs[name]
        paid_below = sum(1 for r in rs if r.gap_mark > 0 and max(pays(r)) > 0)
        lines.append(
            f"| {name} | {bps(max(r.bond for r in rs))} | {bps(sum(r.fees for r in rs))} | "
            f"{bps(-sum(r.gap_mark for r in rs))} | {bps(sum(r.paid for r in rs))} | "
            f"{sum(r.moves for r in rs)} | "
            + " | ".join(bps(sum(pays(r)[i] for r in rs)) for i in range(3))
            + f" | {paid_below} |"
        )

    lines += [
        "",
        "## The same week for a vault that is not small",
        "",
        "Above, the vault is a price taker. Here it only takes its share of the fees the pool really",
        "collected, as if it had brought no extra volume. The truth for a vault of this size lies between.",
        "Whole week, bps of capital.",
        "",
        "| book | capital, USDC | fees as price taker | fees shared | excess as price taker | excess shared | taken from bond, shared |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, make, f in BOOKS:
        for dollars in (10_000, 100_000, 1_000_000):
            rs = [run_blocks(p, day, make(), capital=dollars * 1e6, bond_factor=f, shared=True) for day in tape]
            lines.append(
                f"| {name} | {dollars:,} | {bps(sum(r.fees for r in runs[name]))} | {bps(sum(r.fees for r in rs))} | "
                f"{bps(-sum(r.gap_mark for r in runs[name]))} | {bps(-sum(r.gap_mark for r in rs))} | {bps(sum(r.paid for r in rs))} |"
            )

    lines += ["", "## Day by day", "", "| book | day | fees | excess | taken from bond | moves | refused |", "|---|---|---|---|---|---|---|"]
    for name, _, _ in BOOKS:
        for i, r in enumerate(runs[name]):
            lines.append(
                f"| {name} | {i + 1} | {bps(r.fees)} | {bps(-r.gap_mark)} | {bps(r.paid)} | {r.moves} | {r.rejected} |"
            )

    with open(os.path.join(HERE, "results", "pay_tape.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
