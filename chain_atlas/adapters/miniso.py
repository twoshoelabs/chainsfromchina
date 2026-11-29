"""
MINISO US — https://www.miniso-us.com/store-locator

The largest footprint in this project by an order of magnitude: 462 rows, ~425 real stores.

HOW IT IS COLLECTED. The locator is a Wix site whose store list is neither in the HTML nor in
any XHR the page itself makes — the fetch happens inside a Wix web worker, which is why an
ordinary network capture shows nothing. The page's own router config names the collection
backing /locations/<slug>:

    "prefix":"locations" ... "config":{"collection":"Locations", ...}

so the collector asks Wix Data for that collection directly, exactly as the site's own worker
does: GET /_api/v1/access-tokens for a session instance, then POST to the CMS query endpoint
with the site's gridAppId. Two requests a day for the whole estate.

WHAT THE DATA IS LIKE, which is the real work here. Miniso's CMS is a working business system,
not a published dataset, and taking its 462 rows at face value would overstate the chain by
about 9%:

  * `storeCode` is NOT unique. 33 codes appear on 67 rows because a bulk re-import on 1 July
    2026 re-added stores first entered on 8-9 June 2026. Same store, two rows, addresses written
    differently ("6191 S StateStreet, Ste. D311" and "6191 S State St #1195").
  * `storeCode` is also NOT unambiguous. Five codes cover genuinely different stores hundreds of
    kilometres apart, because America has more than one Southlake Mall, Columbia Mall, Northpark
    Mall and SouthPark Mall — and USFA covers two different Chinatown Centers, in Houston and in
    Austin, so the STATE does not separate them either. The city does.
  * Three rows carry `storeCode: "Closed"` with no address at all: stores Miniso has shut and
    kept in the CMS. They are excluded from the roster and reported, never counted as trading.
  * `stateTag` is unreliable — seven real stores carry the literal string "#N/A" — so the state
    is read from the address with this project's own parser instead, and the CMS field is
    ignored rather than trusted.

IDENTITY is therefore (storeCode, city), which merges the re-import duplicates and keeps the
same-name malls apart. Rows whose storeCode is not a real code ("#N/A", "Zootopia Pop-up") fall
back to the Wix item id, which is unique. (The "Zootopia Pop-up" row itself is no longer in the
roster: the pop-up ended in December 2025 — see PERMANENTLY_CLOSED_IDS.) A group whose members turn out to be more than
SPLIT_KM apart is split back to per-row identity rather than silently merged: the key failing to
discriminate must cost an unmerged duplicate, not a disappeared store.

LEGAL: robots.txt allows /store-locator (it disallows only *?lightbox= and, for other agents,
some internal paths). This is the site's own public store locator read through the site's own
public endpoint, once a day, with an identifying User-Agent.
"""
import json
import math
import re
from datetime import datetime

from .base import Adapter, StoreRecord
from .. import capture
from ..config import TZ
from ..identity import norm_addr
from ..usaddr import split_tail

TOKENS_URL = "https://www.miniso-us.com/_api/v1/access-tokens"
QUERY_URL = "https://www.miniso-us.com/_api/cloud-data/v1/wix-data/collections/query"
GRID_APP_ID = "4fdbf1a9-6e82-4028-b0b9-ef4bf6824697"
COLLECTION = "Locations"
# The Velo app, whose session instance the CMS query accepts. Unauthenticated queries are 400.
VELO_APP = "22bef345-3c5b-4c18-b782-74d4085112ff"
# The site's sitemap index. Its entry for the /locations/<slug> pages carries a <lastmod>, which
# is MINISO's own statement of when the store list last changed — an independent check on the
# edit dates inside the capture. Read on demand by probe(), never by the daily pass.
SITEMAP_URL = "https://www.miniso-us.com/sitemap.xml"
PAGE = 500
EXPECTED_MIN = 300
SPLIT_KM = 2.0
_REAL_CODE = re.compile(r"US[A-Z0-9]{2,4}\Z")
CLOSED_CODE = "Closed"

# Stores that are shut on the ground but that Miniso's CMS still carries with a live code (it has
# not yet flipped them to storeCode "Closed"). Operator-verified against Google's listing. Keyed by
# this project's normalised address (norm_addr), trailing " USA" stripped. Drop an entry only once
# a replacement store is actually trading there — e.g. a pre-listed mall return opening.
PERMANENTLY_CLOSED = frozenset({
    # Westfield Montgomery #1340, Bethesda MD — Google shows the unit permanently closed; MINISO
    # relocated to Federal Plaza, Rockville (open). A return to the mall is only "coming soon".
    "7101 DEMOCRACY BLVD STE 1340 BETHESDA MD 20817",
    # San Francisco Centre #C18 — the ENTIRE mall (865 Market St) closed permanently in late
    # January 2026 (KTVU / ABC7); MINISO's locator still lists the unit. Operator call 2026-11-25.
    "865 MARKET ST STE C18 SAN FRANCISCO CA 94103",
    # Woodfield Mall, Schaumburg IL (code US89) — gone from the mall's own (Simon) directory and
    # from Simon's MINISO mall list on 2026-11-29; MINISO's locator, unedited since 8 Sep 2026,
    # still lists it. Operator call 2026-11-29.
    "5 WOODFIELD MALL SCHAUMBURG IL 60173",
})

# The same, for a row whose address cannot safely stand as the key. Keyed by the Wix item `_id`,
# which names exactly one CMS row, so nothing else at the site is hidden with it.
PERMANENTLY_CLOSED_IDS = frozenset({
    # storeCode "Zootopia Pop-up", Washington Square, 9585 SW Washington Square Rd, Portland OR
    # 97223 — a temporary pop-up, not a store, which closed in December 2025 (operator call
    # 2026-11-29). The CMS has carried the row unchanged in every capture since 21 Sep 2026, so
    # it was counted as an open store from the first day of the census. Its address is the bare
    # mall address with no suite: keyed by address, this entry would also swallow a permanent
    # MINISO store opening anywhere in that mall, which is why it is keyed by row instead.
    "a1a98ab3-899d-413f-9109-42585d282ced",
})


def _norm_row_addr(item) -> str:
    addr = (item.get("plainTextAddress") or
            (item.get("address") or {}).get("formatted") or "")
    return (norm_addr(addr) or "").removesuffix(" USA")


def _km(a, b):
    if not a or not b:
        return None
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    x = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(x))


def _loc(item):
    l = (item.get("address") or {}).get("location") or {}
    lat, lon = l.get("latitude"), l.get("longitude")
    return (lat, lon) if lat is not None and lon is not None else None


# Spreadsheet debris the CMS carries where a store type should be: a failed lookup and a blank.
_NO_TYPE = {"", "#N/A", "0"}
# The wording a locator uses for a store it lists before it trades. No MINISO capture has ever
# carried one (see _not_yet_open), so this is matched loosely rather than as one exact value.
_SOON = re.compile(r"\b(coming|opening)\s+soon\b", re.I)


def _type(item):
    """
    name:      _type
    purpose:   The store-type label MINISO files a row under ("Mall", "Open Air", "Outlet", ...).
    arguments: item — one CMS row
    returns:   str, or None when the row carries no usable label
    effects:   None
    other:     `reference` arrives in TWO shapes in one feed. About three rows in four hold the
               label as a plain string; the rest hold the referenced "type" item expanded into a
               dict whose label is `title_fld` (`title`, the key this reader used to expect, is
               kept as a fallback; no capture has carried it). Reading only dict["title"]
               returned None for all 462 rows, which silently disabled the Coming Soon check
               below. "#N/A" and "0" are import debris, not types, and read as None.
    """
    r = item.get("reference")
    if isinstance(r, dict):
        r = r.get("title_fld") or r.get("title")
    if not isinstance(r, str):
        return None
    r = r.strip()
    return None if r in _NO_TYPE else r


def _not_yet_open(item) -> bool:
    """
    name:      _not_yet_open
    purpose:   Whether the CMS marks a row as a store that is listed but not yet trading.
    arguments: item — one CMS row
    returns:   bool
    effects:   None
    other:     UNCONFIRMED VOCABULARY. Every capture from 21 Sep to 29 Nov 2026 was checked and
               none holds a not-yet-open marker in any field, so the value MINISO would use is
               not known. The type label is the natural home for it; `storeCode` is checked too
               because this CMS already uses that field as a status slot ("Closed"), and the
               title because other locators mark it there. When a real one appears, pin its
               exact shape in tests/test_miniso.py.
    """
    r = item.get("reference")
    label = (r.get("title_fld") or r.get("title")) if isinstance(r, dict) else r
    return any(isinstance(v, str) and _SOON.search(v)
               for v in (label, item.get("storeCode"), item.get("title_fld")))


def _created(item):
    return ((item.get("_createdDate") or {}).get("$date")) or ""


def _updated(item):
    return ((item.get("_updatedDate") or {}).get("$date")) or ""


_SITEMAP_ENTRY = re.compile(r"<sitemap>\s*<loc>([^<]+)</loc>\s*(?:<lastmod>([^<]+)</lastmod>)?", re.S)


def _sitemap_lastmod(xml) -> str | None:
    """
    name:      _sitemap_lastmod
    purpose:   The <lastmod> of the store-pages entry in MINISO's sitemap index.
    arguments: xml — the text of /sitemap.xml
    returns:   'YYYY-MM-DD', or None when there is no such entry or it carries no date
    effects:   None
    other:     The entry is named dynamic-locations_p_<id>_0_5000-sitemap.xml; only the
               "dynamic-locations" part is matched, since the id belongs to the page, not to us.
    """
    for loc, lastmod in _SITEMAP_ENTRY.findall(xml or ""):
        if "/dynamic-locations" in loc:
            return (lastmod or "").strip()[:10] or None
    return None


def sitemap_last_edit() -> str | None:
    """
    name:      sitemap_last_edit
    purpose:   Ask MINISO's sitemap when its store pages last changed.
    arguments: none
    returns:   'YYYY-MM-DD' or None
    effects:   One GET of /sitemap.xml (robots.txt names it as the site's sitemap).
    other:     A cross-check for source_last_edit(), run by probe(). It is deliberately NOT part
               of fetch_raw(): storing it in the capture would change the archived bytes and
               reset the status report's byte-identical counter, hiding the very freeze it is
               meant to explain.
    """
    return _sitemap_lastmod(capture.fetch(SITEMAP_URL).text)


class MinisoAdapter(Adapter):
    chain_id, name, name_zh = "miniso", "MINISO", "名创优品"
    parent, format = "MINISO Group Holding", "lifestyle"
    closure_n_days = 7
    ENABLED = True

    def fetch_raw(self):
        tok = capture.fetch(TOKENS_URL).json()
        inst = (tok.get("apps") or {}).get(VELO_APP, {}).get("instance")
        if not inst:
            raise RuntimeError("MINISO: no Velo app instance in /_api/v1/access-tokens;"
                               " the site's app set has changed — refusing the pass")
        headers = {"Content-Type": "application/json", "Authorization": inst}
        items, total, offset = [], None, 0
        while True:
            body = {"collectionName": COLLECTION, "segment": "LIVE", "gridAppId": GRID_APP_ID,
                    "includeReferencedItems": ["reference"],
                    "query": {"paging": {"offset": offset, "limit": PAGE}}}
            page = capture.fetch(QUERY_URL, method="POST", headers=headers,
                                 data=json.dumps(body)).json()
            batch = page.get("items") or []
            items.extend(batch)
            total = page.get("totalCount") if total is None else total
            offset += len(batch)
            if not batch or total is None or offset >= total:
                break
            if offset > 5000:
                raise RuntimeError("MINISO: paging ran past 5000 rows; refusing to loop")
        if total is not None and len(items) != total:
            raise RuntimeError(f"MINISO: collected {len(items)} rows but the collection reports"
                               f" {total}; refusing a partial footprint")
        # Only the query result is archived. The access token is transient authentication, not
        # evidence, and a session identifier has no business sitting in a permanent archive.
        raw = {"collection": COLLECTION, "totalCount": total, "items": items}
        recs = self.parse(raw)
        if len(recs) < EXPECTED_MIN:
            raise RuntimeError(f"only {len(recs)} MINISO stores (expected >= {EXPECTED_MIN});"
                               " refusing a partial footprint")
        return raw

    def parse(self, raw) -> list[StoreRecord]:
        d = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
        rows = [r for r in (d.get("items") or [])
                if (r.get("storeCode") or "") != CLOSED_CODE
                and r.get("_id") not in PERMANENTLY_CLOSED_IDS
                and _norm_row_addr(r) not in PERMANENTLY_CLOSED]

        # Group by the identity key, then split any group whose members are too far apart to be
        # the same shop.
        groups: dict[str, list] = {}
        for r in rows:
            code = (r.get("storeCode") or "").strip()
            city = ((r.get("address") or {}).get("city") or "").strip().lower()
            key = f"{code}:{city}" if _REAL_CODE.match(code) and city else f"wix:{r['_id']}"
            groups.setdefault(key, []).append(r)

        out = []
        for key, members in groups.items():
            for cluster in _split_far(members):
                out.append(self._record(key if len(members) == len(cluster) else
                                        f"wix:{cluster[0]['_id']}", cluster))
        return _merge_same_store(out)

    def source_last_edit(self, raw) -> str | None:
        # Every CMS row carries when it was created and last updated. The newest of those is
        # the last day anyone at MINISO touched the store list: 8 Sep 2026 in every capture from
        # 21 Sep to 29 Nov 2026, while the rest of the site kept changing. A deleted row leaves
        # no stamp behind, so this cannot see a removal; the byte comparison in run.py does.
        d = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
        stamps = [s for r in (d.get("items") or []) for s in (_created(r), _updated(r)) if s]
        if not stamps:
            return None
        newest = max(stamps)                    # ISO-8601 UTC strings sort chronologically
        return datetime.fromisoformat(newest.replace("Z", "+00:00")).astimezone(TZ).date().isoformat()

    def _record(self, key, cluster) -> StoreRecord:
        # Prefer the row that can be placed on a map, then the most recently created: the
        # 1 July 2026 re-import carries the tidier addresses.
        best = sorted(cluster, key=lambda r: (_loc(r) is not None, _created(r)))[-1]
        addr = (best.get("plainTextAddress") or
                (best.get("address") or {}).get("formatted") or "").strip()
        city, state, zc = split_tail(addr)
        a = best.get("address") or {}
        city = city or (a.get("city") or None)
        # stateTag holds "#N/A" for seven real stores, so the CMS field is a last resort only.
        state = state or (a.get("subdivision") or None)
        if state and len(state) != 2:
            state = None
        zc = zc or (a.get("postalCode") or None)
        loc = _loc(best)
        kind = _type(best)
        return StoreRecord(
            store_code=key, name=best.get("title_fld"), addr_raw=addr,
            city=city, state=state, zip=zc,
            lat=loc[0] if loc else None, lon=loc[1] if loc else None,
            trading=not _not_yet_open(best),
            flags={"store_type": kind, "code": best.get("storeCode"),
                   "merged_rows": len(cluster) if len(cluster) > 1 else None})


_SUITE_MARK = {"STE", "UNIT", "SPC", "BLDG", "FL", "RM"}
_MERGE_KM = 0.06  # 60 m: a mall centroid and its storefront, or an address reworded between imports


def _suite_tokens(norm):
    toks = norm.split()
    return {toks[i + 1] for i, w in enumerate(toks[:-1]) if w in _SUITE_MARK}


def _same_store(a, b) -> bool:
    """One MINISO shop seen twice: same normalised street address, or within 60 m with no
    conflicting suite. A conflict is two non-empty suite sets that share nothing (STE 100 vs
    STE 200 — two real counters); a suite on one side only, or shared, is the same door."""
    an, bn = norm_addr(a.addr_raw), norm_addr(b.addr_raw)
    if an and an == bn:
        return True
    if a.lat is None or b.lat is None:
        return False
    d = _km((a.lat, a.lon), (b.lat, b.lon))
    if d is None or d > _MERGE_KM:
        return False
    sa, sb = _suite_tokens(an), _suite_tokens(bn)
    return not (sa and sb and sa.isdisjoint(sb))


def _merge_same_store(records):
    """
    name:      _merge_same_store
    purpose:   Fold two rows that are one physical MINISO store into a single record.
    arguments: records — StoreRecords from parse()
    returns:   list[StoreRecord]
    effects:   None
    other:     The Wix CMS carries a handful of shops twice — 320 W Kimberly Rd under both USY5
               and USM1, 490 Broadway once coded and once as a bare wix row — and the identity key
               (storeCode, else _id) cannot join them, so they survived as twin stores and
               inflated the count. MINISO runs no roboshop or kiosk estate, so unlike POP MART two
               nearby rows are never two real points; proximity is safe here. The kept record is
               the one that can be placed, then the coded one, then the one trading, then (for a
               stable, repeatable choice) its store_code, so the survivor does not flap runs.
    """
    def rank(r):
        return (r.lat is not None,
                bool(_REAL_CODE.match((r.store_code or "").split(":")[0])),
                r.trading,
                (r.store_code or "~"))

    clusters: list[list] = []
    for r in records:
        for c in clusters:
            if _same_store(c[0], r):
                c.append(r)
                break
        else:
            clusters.append([r])
    out = []
    for c in clusters:
        c.sort(key=rank, reverse=True)
        out.append(c[0])
    return out


def _split_far(members):
    """
    name:      _split_far
    purpose:   Break a same-key group into clusters of rows that are plausibly one shop.
    arguments: members — rows sharing an identity key
    returns:   list of lists
    effects:   None
    other:     Single-linkage on SPLIT_KM. Rows with no coordinates cannot be shown to be far
               from anything, so they stay with the first cluster rather than becoming phantom
               extra stores.
    """
    if len(members) == 1:
        return [members]
    clusters: list[list] = []
    for r in sorted(members, key=_created, reverse=True):
        here = _loc(r)
        for c in clusters:
            if here is None or any((_km(here, _loc(x)) or 0) <= SPLIT_KM for x in c):
                c.append(r)
                break
        else:
            clusters.append([r])
    return clusters


def probe():
    a = MinisoAdapter()
    raw = a.fetch_raw()
    recs = a.parse(raw)
    from collections import Counter
    print(f"  {len(recs)} stores; states: {len(set(r.state for r in recs if r.state))}")
    # How fresh is the list itself? Two independent readings of the same fact.
    edited = a.source_last_edit(raw)
    try:
        mapped = sitemap_last_edit()
    except Exception as e:                                      # noqa: BLE001 — a cross-check only
        mapped = f"unavailable ({type(e).__name__})"
    from ..config import today_ny
    age = (datetime.fromisoformat(today_ny()) - datetime.fromisoformat(edited)).days if edited else None
    print(f"  store list last edited: {edited} per the capture"
          + (f" ({age} days ago)" if age is not None else "") + f"; {mapped} per the sitemap")
    for st, n in Counter(r.state for r in recs).most_common(8):
        print(f"    {st}: {n}")
