"""
MINISO's CMS is a working business system, not a dataset, and the parser that turns 462 rows
into a store count is the most intricate thing in this project. The fixture is a real slice of
the 21 Sep 2026 capture, chosen to carry every shape that matters:

  USBS, USFK, USL8   the same store entered twice by the 1 July 2026 re-import  -> must merge
  USCL, USFA         one code covering two genuinely different stores           -> must NOT merge
                     (Southlake Mall IN vs GA; Chinatown Center Houston vs Austin — same state,
                      so only distance and city separate them)
  storeCode Closed   three shut stores kept in the CMS, no address              -> must be dropped
  storeCode #N/A     real stores whose stateTag literally reads "#N/A"          -> state from address
                     (one of the two, Westfield Montgomery, has since shut and is dropped by
                      the adapter's PERMANENTLY_CLOSED list                    -> must be dropped)

Run: .venv/bin/python tests/test_miniso.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chain_atlas.adapters.miniso import MinisoAdapter  # noqa: E402

RAW = json.loads((Path(__file__).parent / "fixtures" / "miniso_sample.json").read_text())


def main():
    recs = MinisoAdapter().parse(RAW)
    by_code = {}
    for r in recs:
        by_code.setdefault(r.flags.get("code"), []).append(r)
    fails = []

    def check(label, got, want):
        ok = got == want
        print(f"  {'PASS' if ok else 'FAIL'}  {label}: {got}" + ("" if ok else f"  (want {want})"))
        if not ok:
            fails.append(label)

    # 16 rows - 3 closed = 13; - 1 operator-verified closure (Westfield Montgomery #1340, in
    # PERMANENTLY_CLOSED since 1 Nov 2026) = 12; USBS, USFK and USL8 each merge two rows into
    # one = 9 stores. This read 10 until that closure was added and the fixture was not revisited.
    check("16 rows collapse to 9 stores", len(recs), 9)
    check("operator-verified closure is dropped (Westfield Montgomery)",
          any("7101 Democracy" in (r.addr_raw or "") for r in recs), False)
    check("re-import duplicates merge (USBS)", len(by_code.get("USBS", [])), 1)
    check("re-import duplicates merge (USFK)", len(by_code.get("USFK", [])), 1)
    check("near-identical rows merge (USL8)", len(by_code.get("USL8", [])), 1)
    check("same code, different states stays two (USCL)", len(by_code.get("USCL", [])), 2)
    check("same code, same state, 219km apart stays two (USFA)", len(by_code.get("USFA", [])), 2)
    check("closed rows are dropped", any(r.flags.get("code") == "Closed" for r in recs), False)

    # The merged row must be the usable one, not whichever happened to sort first.
    usfk = by_code["USFK"][0]
    check("merge keeps a placeable record", usfk.lat is not None, True)
    check("merge records how many rows it stood for", usfk.flags.get("merged_rows"), 2)

    # The two USCL stores are the two different Southlake Malls, and must not have the same key.
    keys = {r.store_code for r in by_code["USCL"]}
    check("distinct stores get distinct keys", len(keys), 2)
    check("USCL states", sorted(r.state for r in by_code["USCL"]), ["GA", "IN"])
    check("USFA cities differ", sorted(r.city.lower() for r in by_code["USFA"]), ["austin", "houston"])

    # stateTag is "#N/A" on these; the state has to come from the address instead.
    # The fixture has two such rows; Westfield Montgomery is one of them and is now dropped as
    # closed (above), which leaves 1540 Broadway.
    na = by_code.get("#N/A", [])
    check("#N/A rows are kept as real stores", len(na), 1)
    check("...the surviving one is 1540 Broadway", [r.addr_raw for r in na],
          ["1540 Broadway, New York, NY 10036"])
    check("#N/A rows still get a state", all(r.state and len(r.state) == 2 for r in na), True)

    check("every store has a key", all(r.store_code for r in recs), True)
    check("keys are unique", len({r.store_code for r in recs}), len(recs))
    check("all trading (no Coming Soon in fixture)", all(r.trading for r in recs), True)

    # The store type. `reference` comes in two shapes in ONE feed: a plain string on most rows,
    # and on the rest the referenced item expanded into a dict labeled by `title_fld`. The reader
    # once looked only for dict["title"], got None for every one of the 462 rows, and so could
    # never have seen a Coming Soon store. Both shapes are in the fixture as captured.
    from chain_atlas.adapters.miniso import _type, _not_yet_open
    check("type from a plain string", _type({"reference": "Open Air"}), "Open Air")
    check("type from an expanded dict (title_fld)", _type({"reference": {"title_fld": "Mall"}}), "Mall")
    check("type from an older-style dict (title)", _type({"reference": {"title": "Outlet"}}), "Outlet")
    check("title_fld wins over title", _type({"reference": {"title_fld": "Mall", "title": "x"}}), "Mall")
    check("import debris is not a type", [_type({"reference": v}) for v in ("#N/A", "0", "", None)],
          [None] * 4)
    check("no reference at all", _type({}), None)
    check("fixture: dict-shaped rows read as Mall",
          {r.flags["store_type"] for c in ("USBS", "USFK", "USL8") for r in by_code[c]}, {"Mall"})
    check("fixture: string-shaped rows read as Open Air",
          {r.flags["store_type"] for r in by_code["USFA"]}, {"Open Air"})
    check("fixture: both shapes under one code (USCL)",
          [r.flags["store_type"] for r in by_code["USCL"]], ["Mall", "Mall"])
    check("fixture: #N/A type stays None", {r.flags["store_type"] for r in na}, {None})
    check("fixture: every coded store has a type",
          all(r.flags["store_type"] for r in recs if r.flags.get("code") != "#N/A"), True)

    # A store listed before it trades must not be counted as open. SYNTHETIC rows: no capture
    # from 21 Sep to 29 Nov 2026 has ever held such a marker, so its real shape is unknown. These
    # pin the behavior for the places it could plausibly land; replace them with a real captured
    # row the first time MINISO publishes one.
    import copy
    base = next(i for i in RAW["items"] if i.get("storeCode") == "USNH")

    def soon(uid, code, title, ref, street, city, st, zc, lat, lon):
        row = copy.deepcopy(base)
        row.update({"_id": uid, "storeCode": code, "title_fld": title, "reference": ref,
                    "plainTextAddress": f"{street}, {city}, {st} {zc}"})
        row["address"].update({"formatted": f"{street}, {city}, {st} {zc}, USA", "city": city,
                               "subdivision": st, "postalCode": zc,
                               "location": {"latitude": lat, "longitude": lon}})
        return row

    synthetic = [
        soon("syn-1", "USZ1", "Test Plaza", "Coming Soon",
             "1 Test Plaza", "Reno", "NV", "89501", 39.5296, -119.8138),
        soon("syn-2", "USZ2", "Sample Center", {"title_fld": "coming soon "},
             "2 Sample Way", "Boise", "ID", "83702", 43.6150, -116.2023),
        soon("syn-3", "Coming Soon", "Example Mall", "Mall",
             "3 Example Rd", "Fargo", "ND", "58102", 46.8772, -96.7898),
        soon("syn-4", "USZ4", "Soonville Commons", "Mall",
             "4 Soonville Ave", "Tulsa", "OK", "74103", 36.1540, -95.9928),
    ]
    with_soon = MinisoAdapter().parse({"items": RAW["items"] + synthetic})
    by_name = {r.name: r for r in with_soon}
    check("synthetic rows are all kept as records", len(with_soon), len(recs) + 4)
    check("Coming Soon as a string type is not trading", by_name["Test Plaza"].trading, False)
    check("Coming Soon as a dict type is not trading", by_name["Sample Center"].trading, False)
    check("Coming Soon in storeCode is not trading", by_name["Example Mall"].trading, False)
    check("an ordinary Mall row still trades (no false match on 'Soonville')",
          by_name["Soonville Commons"].trading, True)
    check("the not-yet-open rows add nothing to the trading count",
          sum(r.trading for r in with_soon), len(recs) + 1)
    check("a normal row is not flagged", _not_yet_open(base), False)

    # A row MINISO still lists for something that is gone: the "Zootopia Pop-up" at Washington
    # Square, a temporary pop-up that closed in December 2025 (operator call 2026-11-29) and was
    # counted as a store from the first day of the census. It is dropped by its Wix row id, not
    # its address — the address is the bare mall address, so a permanent store opening in the
    # same mall must still come through. The first row below is the real one, trimmed.
    def wsq(uid, code, addr):
        return {"_id": uid, "storeCode": code, "title_fld": "Washington Square",
                "reference": "#N/A", "stateTag": "#N/A", "plainTextAddress": addr,
                "_createdDate": {"$date": "2026-04-29T23:07:22.470Z"},
                "address": {"formatted": addr + ", USA", "city": "Portland", "subdivision": "OR",
                            "postalCode": "97223",
                            "location": {"latitude": 45.450881, "longitude": -122.7818032}}}

    wsq_addr = "9585 SW Washington Square Rd, Portland, OR 97223"
    popup = wsq("a1a98ab3-899d-413f-9109-42585d282ced", "Zootopia Pop-up", wsq_addr)
    with_popup = MinisoAdapter().parse({"items": RAW["items"] + [popup]})
    check("ended pop-up row is dropped", len(with_popup), len(recs))
    check("...and leaves no record behind",
          any(r.flags.get("code") == "Zootopia Pop-up" for r in with_popup), False)
    later_store = wsq("syn-wsq", "USZ9", wsq_addr)
    with_both = MinisoAdapter().parse({"items": RAW["items"] + [popup, later_store]})
    check("a later store at the same mall address is still counted",
          [r.flags.get("code") for r in with_both if r.city == "Portland"], ["USZ9"])

    # How fresh the store list itself is. MINISO stopped editing the CMS collection behind its
    # locator on 8 Sep 2026 while the rest of its site kept changing, so every capture since has
    # been the same bytes. The capture carries the evidence (each row's created/updated stamps);
    # the site's sitemap index states the same date independently.
    from chain_atlas.adapters.miniso import _sitemap_lastmod
    ad = MinisoAdapter()
    check("last edit read from the capture", ad.source_last_edit(RAW), "2026-09-08")
    check("...and from the archived text form", ad.source_last_edit(json.dumps(RAW)), "2026-09-08")
    check("no rows, no date", ad.source_last_edit({"items": []}), None)
    check("rows without stamps, no date", ad.source_last_edit({"items": [{"_id": "x"}]}), None)
    # Stamps are UTC; site dates are New York. 02:00 UTC on the 9th is still the 8th in New York.
    check("a UTC stamp is dated in New York time", ad.source_last_edit({"items": [
        {"_createdDate": {"$date": "2026-04-29T23:07:22.470Z"},
         "_updatedDate": {"$date": "2026-09-09T02:00:00.000Z"}}]}), "2026-09-08")
    check("a newer created stamp counts too", ad.source_last_edit({"items": [
        {"_createdDate": {"$date": "2026-10-20T15:00:00.000Z"}},
        {"_updatedDate": {"$date": "2026-09-08T23:32:54.598Z"}}]}), "2026-10-20")

    # The sitemap index as MINISO served it on 29 Nov 2026, trimmed to three entries.
    index = """<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<sitemap>
<loc>https://www.miniso-us.com/blog-posts-sitemap.xml</loc>
<lastmod>2026-10-17</lastmod>
</sitemap>
<sitemap>
<loc>https://www.miniso-us.com/dynamic-locations_p_552358ee_bec5_4984_b4a9_142f445d2445_0_5000-sitemap.xml</loc>
<lastmod>2026-09-08</lastmod>
</sitemap>
<sitemap>
<loc>https://www.miniso-us.com/pages-sitemap.xml</loc>
<lastmod>2026-11-24</lastmod>
</sitemap>
</sitemapindex>"""
    check("sitemap: the store pages' lastmod, not a neighbor's", _sitemap_lastmod(index), "2026-09-08")
    check("sitemap: a full timestamp is cut to its date",
          _sitemap_lastmod(index.replace("<lastmod>2026-09-08</lastmod>",
                                         "<lastmod>2026-12-01T08:15:00+00:00</lastmod>")), "2026-12-01")
    check("sitemap: no store-pages entry", _sitemap_lastmod(index.replace("dynamic-locations", "x")), None)
    check("sitemap: entry without a lastmod",
          _sitemap_lastmod(index.replace("<lastmod>2026-09-08</lastmod>\n", "")), None)
    check("sitemap: empty or missing text", [_sitemap_lastmod(""), _sitemap_lastmod(None)], [None, None])

    # Cross-key de-duplication: the CMS carries a few shops as two rows the identity key cannot
    # join — two different real codes, or one coded and one bare wix row — at one address. These
    # are the real double-counts the site showed; _merge_same_store folds them, but must never
    # merge two genuinely distinct counters that differ by suite.
    from chain_atlas.adapters.base import StoreRecord
    from chain_atlas.adapters.miniso import _merge_same_store

    def R(code, addr, lat, lon):
        return StoreRecord(store_code=code, name="MINISO", addr_raw=addr, lat=lat, lon=lon)

    two_codes = _merge_same_store([
        R("USY5:davenport", "320 W Kimberly Rd, Davenport, IA 52806 USA", 41.56088, -90.57361),
        R("USM1:davenport", "320 W Kimberly Rd, Davenport, IA 52806", 41.56088, -90.57361)])
    check("two codes at one address merge", len(two_codes), 1)
    check("...keeping a single coded record", two_codes[0].store_code, "USY5:davenport")

    coded_and_wix = _merge_same_store([
        R("US65:new york", "490 Broadway, New York, NY 10012", 40.72193, -73.99957),
        R("wix:abc", "490 Broadway, New York, NY 10012", 40.72193, -73.99957)])
    check("coded + bare wix row at one address merge", len(coded_and_wix), 1)
    check("...preferring the coded record", coded_and_wix[0].store_code, "US65:new york")

    two_suites = _merge_same_store([
        R("USAA:mall", "100 Mall Dr Ste 100, Anytown, CA 90000", 34.0, -118.0),
        R("USBB:mall", "100 Mall Dr Ste 200, Anytown, CA 90000", 34.00005, -118.00005)])
    check("two suites at one mall stay two stores", len(two_suites), 2)

    print(f"\n{'ALL PASS' if not fails else 'FAILURES: ' + ', '.join(fails)}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
