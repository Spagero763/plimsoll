# Telling a book from a random one

The manager's result for an epoch is what it keeps above the line or pays below it, at a quote of
zero. The random manager picks one of the books below at each open. The last two columns are how
many epochs it takes for the difference to show at the 5% level with four chances in five, when
the two are compared on the same epochs and when each is only seen on its own.

## vol 60%, weekly epochs, arbitrage flow only

| book | mean result, bps a week | standard deviation | against the random manager, bps | epochs to tell them apart on the same weeks | on different weeks |
|---|---|---|---|---|---|
| at rest | 30.9 | 1.9 | +83.4 | 16 | 16 |
| 10% | -10.1 | 67.8 | +42.4 | 28 | 75 |
| 5% | -51.7 | 115.4 | +0.8 | 64,187 | 300,580 |
| 2% | -87.5 | 142.4 | -35.0 | 40 | 189 |
| 1% | -103.0 | 148.5 | -50.5 | 21 | 95 |
| 0.5% | -112.0 | 150.8 | -59.5 | 16 | 70 |
| random | -52.5 | 130.4 | | | |

## tape bootstrap, weekly epochs, arbitrage flow only

| book | mean result, bps a week | standard deviation | against the random manager, bps | epochs to tell them apart on the same weeks | on different weeks |
|---|---|---|---|---|---|
| at rest | 22.0 | 1.9 | +49.6 | 34 | 34 |
| 10% | 0.4 | 48.2 | +28.0 | 60 | 123 |
| 5% | -24.2 | 94.7 | +3.4 | 2,751 | 12,007 |
| 2% | -47.2 | 128.2 | -19.6 | 89 | 479 |
| 1% | -57.2 | 139.8 | -29.6 | 45 | 232 |
| 0.5% | -63.3 | 144.3 | -35.7 | 34 | 166 |
| random | -27.6 | 115.1 | | | |

## Real tape, seven daily epochs, price taker

Seven days is not a sample to rest anything on. It is here because it is the only world with
real order flow, where the ordering of the books is the other way round.

| book | mean result, bps a day | standard deviation | against the random manager, bps | epochs to tell them apart on the same days | on different days |
|---|---|---|---|---|---|
| at rest | 11.5 | 4.3 | -21.6 | 31 | 33 |
| 10% | 17.5 | 7.5 | -15.6 | 53 | 63 |
| 5% | 29.3 | 14.2 | -3.7 | 775 | 1,155 |
| 2% | 53.1 | 41.8 | +20.1 | 19 | 64 |
| 1% | 65.3 | 70.3 | +32.2 | 19 | 44 |
| 0.5% | 70.9 | 76.9 | +37.9 | 18 | 36 |
| random | 33.0 | 49.1 | | | |
