"""
Molly Tea's feed is global and hand-entered; the adapter keeps a row only when its address ends in
a US state and ZIP. One real US store (Rockville, MD) is published without a state and with the
wrong street number, so it is kept through a row correction keyed by the feed's row id.

  row 140 as published      -> kept, as 860 Festival St, Rockville, MD 20852
  row 140 edited by brand   -> the correction stands down; the row is read as published
  another stateless row     -> still dropped (the correction is not a blanket rule)
  a foreign row             -> dropped

Run: .venv/bin/python tests/test_mollytea.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chain_atlas.adapters.mollytea import MollyTeaAdapter  # noqa: E402


def row(i, title, street, city="", postal=""):
    return {"id": str(i), "title": title, "street": street, "city": city, "state": "",
            "postal_code": postal, "country": "United States"}


ROCKVILLE = row(140, "Molly Tea Rockville", "850 Festival St, Rockville", "Rockville", "20852")
BELLEVUE = row(116, "Molly Tea Bellevue", "103 Bellevue Way NE, Bellevue, WA 98004", "Seattle")
STATELESS = row(999, "Molly Tea Somewhere", "12 Main St, Springfield", "Springfield", "12345")
LONDON = row(113, "Molly Tea Lisle St", "22 Lisle St,London,WC2H 7BA", "London")


def main():
    fails = []

    def check(label, got, want):
        ok = got == want
        print(f"  {'PASS' if ok else 'FAIL'}  {label}: {got}" + ("" if ok else f"  (want {want})"))
        if not ok:
            fails.append(label)

    recs = MollyTeaAdapter().parse([ROCKVILLE, BELLEVUE, STATELESS, LONDON])
    by_name = {r.name: r for r in recs}
    check("two US rows kept", sorted(by_name), ["Molly Tea Bellevue", "Molly Tea Rockville"])
    rk = by_name.get("Molly Tea Rockville")
    check("Rockville address corrected", rk and rk.addr_raw, "860 Festival St, Rockville, MD 20852")
    check("Rockville city, state, ZIP", rk and (rk.city, rk.state, rk.zip),
          ("Rockville", "MD", "20852"))

    edited = dict(ROCKVILLE, street="860 Festival St, Rockville, MD 20852")
    recs = MollyTeaAdapter().parse([edited])
    check("brand-corrected row read as published", [r.addr_raw for r in recs],
          ["860 Festival St, Rockville, MD 20852"])

    moved = dict(ROCKVILLE, street="1 Other Rd, Rockville")
    check("an edit the correction does not name is not overridden",
          MollyTeaAdapter().parse([moved]), [])

    print("ALL PASS" if not fails else f"FAILED: {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
