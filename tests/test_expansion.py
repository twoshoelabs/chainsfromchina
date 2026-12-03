"""
The US Expansion Index must count only real flows: baseline stores are not openings, announced stores
never count, closures are dated, chains join a period only once the census reads them, and hand-tracked
records stay outside the index. These tests pin the pure functions (no database).

Run: .venv/bin/python tests/test_expansion.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chain_atlas import expansion  # noqa: E402


def st(chain, opened, closed=None, first="2026-09-21", category="tea"):
    return {"chain": chain, "category": category, "opened": opened, "closed": closed, "first_collected": first}


def main():
    fails = []

    def check(label, got, want=True):
        ok = got == want
        print(("PASS" if ok else "FAIL"), label, "" if ok else f"(got {got!r}, want {want!r})")
        if not ok:
            fails.append(label)

    stores = [
        st("a", "2026-09-21"),                              # baseline, still trading
        st("a", "2026-09-21", closed="2026-10-15"),         # baseline, closed in October
        st("a", "2026-10-03"),                              # opened in October
        st("a", "2026-11-02"),                              # opened in November
        st("b", "2026-09-21", category="hotpot"),           # flat chain
        st("c", "2026-10-04", first="2026-10-04"),          # chain first read 4 Oct: baseline store
        st("c", "2026-10-20", first="2026-10-04"),          # its October opening
    ]
    oct_ = expansion.chain_flows(stores, "2026-10-01", "2026-10-31")
    check("chain collected after the period start is left out", "c" in oct_, False)
    check("baseline stores count at the start, not as openings", oct_["a"]["start"], 2)
    check("openings dated inside the period", oct_["a"]["openings"], 1)
    check("closures dated inside the period", oct_["a"]["closures"], 1)
    check("end = start + openings - closures", oct_["a"]["end"], 2)
    check("net", oct_["a"]["net"], 0)

    nov = expansion.chain_flows(stores, "2026-11-01", "2026-11-30")
    check("chain joins once read by the period start", nov["c"]["start"], 2)
    check("its pre-period opening is not a November opening", nov["c"]["openings"], 0)
    check("November opening for a", nov["a"]["openings"], 1)

    r = expansion.roll_up(nov)
    check("index = 100 x end / start", r["index"], round(100.0 * r["end"] / r["start"], 1))
    check("breadth: growing", r["growing"], 1)
    check("breadth: flat", r["flat"], 2)
    check("empty roll-up has no index", expansion.roll_up({})["index"], None)

    row = expansion.period_row(stores, "2026-11", "2026-11-01", "2026-11-30", False)
    check("by_category splits tea and hotpot", sorted(row["by_category"]), ["hotpot", "tea"])
    check("movers lists only chains that moved", [m["chain"] for m in row["movers"]], ["a"])

    # hand-dated closures: counted, tallied, and an index without them
    hd = [dict(s) for s in stores]
    for s, a in zip(hd, ["1 A St", "9820 Chapman Ave, Garden Grove, CA", "3 C St", "4 D St", "5 E St",
                         "6 F St", "7 G St"]):
        s["addr"] = a
    expansion.mark_hand_dated(hd, {"closings": [
        {"chain": "a", "address": "9820 CHAPMAN AVE GARDEN GROVE CA 92841"},
        {"chain": "a", "address": "1 A St", "country": "MY"}]})
    check("closing row matched by house number and street", [s["hand_dated"] for s in hd][:2], [False, True])
    r_hd = expansion.roll_up(expansion.chain_flows(hd, "2026-10-01", "2026-10-31"))
    check("hand-dated closure tallied", r_hd["closures_hand_dated"], 1)
    check("index without hand-dated closures", r_hd["index_ex_hand_dated"],
          round(100.0 * (r_hd["end"] + 1) / r_hd["start"], 1))
    check("address key skips a directional", expansion.addr_key("3140 S Wadsworth Ct"), ("3140", "WADSWORTH"))

    # periods
    m = expansion.month_periods("2026-10", "2026-12-02")
    check("months through today", [x[0] for x in m], ["2026-10", "2026-11", "2026-12"])
    check("current month is partial and ends today", (m[-1][2], m[-1][3]), ("2026-12-02", True))
    q = expansion.quarter_periods("2026-10", "2027-01-05")
    check("quarters roll over the year", [x[0] for x in q], ["2026Q4", "2027Q1"])
    check("completed quarter ends on its last day", (q[0][2], q[0][3]), ("2026-12-31", False))

    # hand-tracked signals stay outside the index
    sightings = {"sightings": [
        {"chain": "h", "locations": [{"name": "x", "address": "1 Main", "opened": "2026-10-09"},
                                     {"name": "y", "address": "2 Main", "opened": "2026"},
                                     {"name": "z", "address": "3 Main", "opened": "2026-11"}]},
        {"chain": "a", "locations": [{"name": "census", "address": "4 Main", "opened": "2026-10-09"}]},
        {"chain": "f", "locations": [{"name": "flag", "address": "5 Main", "opened": "2026-10-09"}]}]}
    closings = {"closings": [
        {"chain": "h", "name": "gone", "city": "X", "state": "CA", "closed_on": "2026-10-19"},
        {"chain": "h", "name": "abroad", "country": "MY", "closed_on": "2026-10-19"},
        {"chain": "h", "name": "undated", "closed_on": None}]}
    register = {"chains": {"h": {"format": "restaurant"}}}
    hs = expansion.hand_signals("2026-10-01", "2026-10-31", {"a"}, sightings, closings, register, {"f"})
    check("dated hand opening in October", [o["name"] for o in hs["openings"]], ["x"])
    check("hand category from the register", hs["openings"][0]["category"], "restaurant")
    check("recorded US closing in October only", [c["name"] for c in hs["closings_recorded"]], ["gone"])
    hs_q = expansion.hand_signals("2026-10-01", "2026-12-31", {"a"}, sightings, closings, register, {"f"})
    check("month-precision opening counts in its quarter", sorted(o["name"] for o in hs_q["openings"]), ["x", "z"])

    print("\nALL PASS" if not fails else f"\n{len(fails)} FAILED")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
