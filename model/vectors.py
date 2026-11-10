"""Writes test/vectors/margin.hex: cases and the integer model's answers, ABI-encoded as
Case[] for the Solidity differential test. Run from anywhere: python3 model/vectors.py"""
import math
import os
import random

import fixed
from cases import CAPITAL, integer_case

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "test", "vectors", "margin.hex")
COUNT = 1000


def word(n):
    return (n % (1 << 256)).to_bytes(32, "big")


def main():
    rng = random.Random(2024)
    body = b""
    for _ in range(COUNT):
        mark, ref, legs, held0, held1 = integer_case(rng)
        u = int(math.exp(rng.uniform(0.002, 0.2)) * fixed.Q96)
        bond = rng.randrange(0, CAPITAL // 5)
        allowance = CAPITAL // 2000
        iref = (ref[0], ref[3], ref[4])
        book = fixed.Book([(liq, sa, sb) for liq, _, _, sa, sb in legs], held0, held1)
        fields = [mark, u, *iref]
        for leg in book.legs:
            fields += leg
        fields += [
            held0,
            held1,
            bond,
            allowance,
            book.value(mark, False),
            book.value(mark, True),
            fixed.gap(iref, book, mark, False),
            fixed.gap(iref, book, mark, True),
            fixed.worst_gap(iref, book, mark, u),
            fixed.settle(bond, iref, book, mark, allowance),
        ]
        body += b"".join(word(f) for f in fields)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        f.write("0x" + (word(32) + word(COUNT) + body).hex())
    print(f"{COUNT} cases -> {OUT}")


if __name__ == "__main__":
    main()
