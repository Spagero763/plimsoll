"""Writes test/vectors/*.hex: cases and the integer model's answers, ABI-encoded as
arrays for the Solidity differential tests. Run from anywhere: python3 model/vectors.py"""
import math
import os
import random

import fixed
from cases import CAPITAL, integer_case, line_extras

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "test", "vectors", "margin.hex")
COUNT = 1000


def word(n):
    return (n % (1 << 256)).to_bytes(32, "big")


def marks():
    rng = random.Random(77)
    count, steps, body = 300, 8, b""
    for _ in range(count):
        start = rng.randrange(-300_000, 300_000)
        tau = rng.choice((300, 900, 1800, 3600))
        mark = fixed.Mark(start, 0, tau)
        now, tick = 0, start
        ticks, gaps, xs, prices = [], [], [], []
        for _ in range(steps):
            dt = rng.choice((0, 1, 1, 2, 12, 600, 86_400))
            tick += rng.randrange(-400, 400)
            now += dt
            mark.update(tick, now)
            ticks.append(tick)
            gaps.append(dt)
            xs.append(mark.x)
            prices.append(fixed.sqrt_price_at_smoothed(mark.x))
        body += b"".join(word(f) for f in [start, tau, *ticks, *gaps, *xs, *prices])
    write("mark.hex", count, body)


def write(name, count, body):
    path = os.path.join(os.path.dirname(OUT), name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write("0x" + (word(32) + word(count) + body).hex())
    print(f"{count} cases -> {path}")


def main():
    marks()
    rng = random.Random(2024)
    body = b""
    for _ in range(COUNT):
        mark, ref, legs, held0, held1 = integer_case(rng)
        u = math.exp(rng.uniform(0.002, 0.2))
        lo, hi = int(mark / u), int(mark * u)
        bond = rng.randrange(0, CAPITAL // 5)
        wall, line_held = line_extras(rng, mark, ref[0])
        iref = fixed.Book([(ref[0], ref[3], ref[4]), wall], *line_held)
        book = fixed.Book([(liq, sa, sb) for liq, _, _, sa, sb in legs], held0, held1)
        fields = [mark, lo, hi, ref[0], ref[3], ref[4], *wall, *line_held]
        for leg in book.legs:
            fields += leg
        fields += [
            held0,
            held1,
            bond,
            book.value(mark, False),
            book.value(mark, True),
            fixed.gap(iref, book, mark, False),
            fixed.gap(iref, book, mark, True),
            fixed.worst_gap(iref, book, lo, hi),
            fixed.worst_gap(iref, book),
            fixed.settle(bond, iref, book, mark),
        ]
        body += b"".join(word(f) for f in fields)
    write("margin.hex", COUNT, body)


if __name__ == "__main__":
    main()
