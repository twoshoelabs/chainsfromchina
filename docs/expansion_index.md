# US Expansion Index (Pro)

Adopted by the owner on 2 Dec 2026, after reading about China's monthly restaurant climate index:
"I like the idea of expansion index and growing/shrinking. Let's adopt for PRO in our U.S. data."

The index answers one question for Pro readers: are China-origin chains growing or shrinking in
the US, and in which categories? It is built from this project's own census, not from a survey.

Code: `chain_atlas/expansion.py`. Tests: `tests/test_expansion.py`. Output:
`pro/expansion_index.json`, in the private Pro repository, never in `map/data`. The Pro tier
export carries it under `aggregates.expansion_index`; the public and observer tiers do not.

```
python -m chain_atlas expansion            # print the table
python -m chain_atlas expansion --write    # also write pro/expansion_index.json
```

## What it measures

For each period (each month, and each quarter, from October 2026):

| Field | Meaning |
|---|---|
| `start` | stores trading at the end of the day before the period |
| `openings` | stores whose first trading day falls in the period |
| `closures` | stores whose closure date falls in the period |
| `end` | stores trading on the period's last day (or today, for the current period) |
| `index` | 100 × end ÷ start. 102.5 = the network grew 2.5%; 97.0 = it shrank 3% |
| `growing` / `flat` / `shrinking` | how many chains had a net gain, no change, or a net loss |
| `closures_hand_dated` | closures dated by our own check rather than by the census (see below) |
| `index_ex_hand_dated` | the index with those closures left out |
| `movers` | the three chains with the largest net change |

Each period is given overall, by category (the census `format`: tea, hotpot, coffee, lifestyle,
toys, ...) and by chain. `pipeline_now` counts announced (coming-soon) stores by category; they
are never in the index. `coverage` says how many of the governing US outlets the index rests on.

## Rules

- **Daily-census chains only.** A chain read every day from its own locator has openings and
  closures dated the same way, so its net change is fair. Hand-tracked chains are not: we find
  their new stores on sweeps and their closures on re-checks, and a hand record's date is usually
  the day we saw it. Their dated records are listed per period under `hand_signals` (dated
  openings, recorded closings) and are never added to the index. As more chains get daily feeds,
  the index widens.
- **Baseline is not growth.** Stores present on a chain's first collected day count from before the
  start; only stores that appear later are openings. A chain joins a period only if the census was
  reading it by the period's first day (Happy Lamb, first read 4 Oct 2026, joins in November).
- **Opening date** = the first day the census saw the store trading. A store the brand adds to its
  locator late is dated to that day; the census cannot tell a late listing from a new store.
- **Closure date** = the store's `closed_on`, else the day after it was last seen.
- **Relocations** are a closure plus an opening and net to zero.
- **Excluded:** announced and withdrawn stores, POP MART ROBO SHOPs, Brand Flagships.

## Hand-dated closures

When a brand keeps listing a store that has closed, a person confirms the closure (with a row in
`pro/closings.json`) and closes the census row on the day of that check. That closure is real, but
its date is our check, and the actual closing may be months earlier. The index counts it, tallies
it as `closures_hand_dated`, and shows `index_ex_hand_dated` beside the headline figure.

Example, Q4 2026 to 2 Dec: tea read 76.5, but 31 of its 35 closures were Möge Tee stores closed on
our verification sweeps of 31 Oct, 9 Nov and 28 Nov. Without them tea read 103.5. Both are true:
Möge is retreating, and the timing of that retreat in our data is set by our checks.

## Reading it

- The index is store-weighted, so MINISO (over 400 of the roughly 670 daily-census stores) dominates
  the overall figure. Read the category rows, the breadth counts and the movers with it.
- Categories with one chain (coffee = Luckin, toys = POP MART, lifestyle = MINISO) are that chain.
- The series starts in October 2026, the first full month of daily collection (collection began
  21 Sep 2026). Expect it to steady as months accumulate.

## Not built yet

- A public headline figure (the owner has adopted this for Pro only).
- Weighting by sales instead of stores.
- Adding hand-tracked chains once their records carry true opening and closing dates.
