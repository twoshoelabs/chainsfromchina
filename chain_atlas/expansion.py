"""
US Expansion Index: are China-origin chains growing or shrinking in the US, and in which categories?
A Pro-tier measure (owner, 2 Dec 2026), modeled on China's monthly restaurant climate index but built
from this project's own census instead of an operator survey.

WHAT IT MEASURES. For a period (a month or a quarter) and a set of chains, the stores trading at the
start, the openings and closures dated inside it, and the stores trading at the end. The index is
100 x end / start: 102.5 means the network grew 2.5% in the period, 97.0 that it shrank 3%. Breadth
says how many chains grew, held flat or shrank, so one big chain (MINISO) cannot hide the rest.

WHY ONLY DAILY-CENSUS CHAINS COUNT. A chain read every day from its own locator has openings AND
closures dated the same way (first day listed trading; first day missing for N collected days), so
its net change is symmetric. Hand-tracked chains are not: we find their new stores on sweeps and their
closures on re-checks, and the date on a hand record is usually the day WE saw it, not the day it
happened. Mixing them in would turn our own research calendar into a fake growth signal. So the index
covers daily-census chains only, and dated hand records are reported beside it as `hand_signals`,
never added to it. As more chains get daily feeds the index widens; `coverage` says how much of the
governing US outlet count it rests on.

DATING RULES (from the stores table, not the events log, which missed some early closures):
  * A store counts as trading on day d if it opened on or before d and had not closed by d.
  * Opening date = `opened_on`, the first day the census saw it trading. Stores present on a chain's
    first collected day are its BASELINE, not openings: they count as trading from before the start.
  * Closure date = `closed_on`, else the day after `last_seen` for a store marked closed. A census
    closure is the day the brand dropped the store from its locator, which can lag the real closing.
  * A relocation is a closure plus an opening, so it nets to zero, as it should.
  * HAND-DATED CLOSURES. When a brand keeps listing a store that has closed, a person confirms the
    closure (pro/closings.json) and closes the census row on the day of that check. Such a closure is
    real, but its date is our check, not the closing, which may be months earlier (Möge Tee's retreat
    of Oct-Nov 2026 is mostly this). They are counted, and also tallied as `closures_hand_dated`, with
    `index_ex_hand_dated` showing the period without them, so a reader can separate timing from trend.
  * Announced (coming-soon) and withdrawn stores never count. POP MART ROBO SHOPs (format
    vending_robo) are not storefronts and are excluded, as in the governing count.
  * A chain joins a period only if the census was already reading it on the period's first day.

PRO ONLY. Written to pro/expansion_index.json (private repository), never to map/data.
`python -m chain_atlas expansion [--write]`. Spec: docs/expansion_index.md.
"""
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

_ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = _ROOT / "pro" / "expansion_index.json"
SERIES_START = "2026-10"     # first full month of daily collection (collection began 21 Sep 2026)
DEC = 1                      # index decimals


def ny_today() -> str:
    """Today's date in New York, YYYY-MM-DD (every date this project publishes is New York time)."""
    return datetime.now(ZoneInfo("America/New_York")).date().isoformat()


# ---------------------------------------------------------------- periods

def month_periods(first: str, today: str) -> list:
    """Months from `first` (YYYY-MM) through the month containing `today`, as (label, start, end, partial)."""
    y, m = int(first[:4]), int(first[5:7])
    t = date.fromisoformat(today)
    out = []
    while (y, m) <= (t.year, t.month):
        s = date(y, m, 1)
        nxt = date(y + (m == 12), m % 12 + 1, 1)
        e = nxt - timedelta(days=1)
        partial = e > t
        out.append((f"{y}-{m:02d}", s.isoformat(), min(e, t).isoformat(), partial))
        y, m = nxt.year, nxt.month
    return out


def quarter_periods(first: str, today: str) -> list:
    """Quarters from the one containing `first` through the one containing `today`."""
    y, m = int(first[:4]), int(first[5:7])
    q = (m - 1) // 3
    t = date.fromisoformat(today)
    out = []
    while (y, q) <= (t.year, (t.month - 1) // 3):
        s = date(y, 3 * q + 1, 1)
        nq = q + 1
        ny_, nq = (y + 1, 0) if nq == 4 else (y, nq)
        e = date(ny_, 3 * nq + 1, 1) - timedelta(days=1)
        out.append((f"{y}Q{q + 1}", s.isoformat(), min(e, t).isoformat(), e > t))
        y, q = ny_, nq
    return out


# ---------------------------------------------------------------- census stores

def census_stores(con) -> list:
    """
    name:      census_stores
    purpose:   The US daily-census storefronts with the dates the index needs.
    arguments: con — the archive
    returns:   [{chain, category, opened, closed, first_collected, addr}] — dates ISO or None
    effects:   None
    other:     Excludes vending_robo, and stores that never traded (announced, withdrawn).
    """
    rows = con.execute(
        "SELECT s.chain_id chain, c.format category, s.status, s.opened_on, s.closed_on, s.last_seen,"
        " s.first_seen, COALESCE(s.addr_norm, s.addr_raw) addr FROM stores s JOIN chains c USING(chain_id)"
        " WHERE s.country='US' AND c.country='US' AND COALESCE(s.format,'')<>'vending_robo'").fetchall()
    first = {}
    for r in rows:
        first[r["chain"]] = min(first.get(r["chain"], r["first_seen"]), r["first_seen"])
    out = []
    for r in rows:
        if not r["opened_on"]:
            continue                               # never seen trading: announced or withdrawn
        closed = None                              # still trading (or reopened): no closure date
        if r["status"] == "closed":
            closed = r["closed_on"] or (date.fromisoformat(r["last_seen"]) + timedelta(days=1)).isoformat()
        out.append({"chain": r["chain"], "category": r["category"] or "other",
                    "opened": r["opened_on"], "closed": closed,
                    "first_collected": first[r["chain"]], "addr": r["addr"]})
    return out


def addr_key(addr) -> tuple | None:
    """A loose street key, house number plus the next word: '9820 Chapman Ave, ...' -> ('9820', 'CHAPMAN')."""
    import re
    m = re.match(r"\s*(\d+[A-Z]?)\s+(?:[NSEW]\.?\s+)?([A-Z0-9]+)", str(addr or "").upper())
    return (m.group(1), m.group(2)) if m else None


def mark_hand_dated(stores: list, closings: dict) -> list:
    """Flag census closures that a person confirmed (a matching US row in pro/closings.json)."""
    keys = {(r.get("chain"), addr_key(r.get("address"))) for r in closings.get("closings", [])
            if not r.get("country") and addr_key(r.get("address"))}
    for st in stores:
        st["hand_dated"] = bool(st["closed"]) and (st["chain"], addr_key(st.get("addr"))) in keys
    return stores


def pipeline_now(con) -> dict:
    """Announced (coming-soon) daily-census storefronts today, by category: the pipeline, never counted."""
    out = {}
    for r in con.execute(
            "SELECT c.format category, COUNT(*) n FROM stores s JOIN chains c USING(chain_id)"
            " WHERE s.country='US' AND c.country='US' AND s.status='pre_opening'"
            " AND COALESCE(s.format,'')<>'vending_robo' GROUP BY 1").fetchall():
        out[r["category"] or "other"] = r["n"]
    return out


# ---------------------------------------------------------------- the index (pure)

def _trading(st: dict, day: str) -> bool:
    """Whether a store was trading at the end of `day`. Baseline stores trade from before collection."""
    opened = st["opened"] if st["opened"] > st["first_collected"] else "0000-00-00"
    return opened <= day and (st["closed"] is None or st["closed"] > day)


def chain_flows(stores: list, start: str, end: str) -> dict:
    """
    name:      chain_flows
    purpose:   Per-chain start, openings, closures and end for one period.
    arguments: stores — census_stores() rows; start, end — the period's first and last day (inclusive)
    returns:   {chain: {category, start, openings, closures, end, net}} for chains collected by `start`
    effects:   None
    other:     start = trading at the end of the day before `start`; openings and closures are the
               stores whose dates fall inside [start, end]; end = start + openings - closures.
    """
    before = (date.fromisoformat(start) - timedelta(days=1)).isoformat()
    out = {}
    for st in stores:
        if st["first_collected"] > start:
            continue
        c = out.setdefault(st["chain"], {"category": st["category"], "start": 0, "openings": 0,
                                         "closures": 0, "closures_hand_dated": 0, "end": 0})
        was, now = _trading(st, before), _trading(st, end)
        c["start"] += was
        c["end"] += now
        if st["opened"] > st["first_collected"] and start <= st["opened"] <= end:
            c["openings"] += 1
        if st["closed"] and start <= st["closed"] <= end:
            c["closures"] += 1
            c["closures_hand_dated"] += bool(st.get("hand_dated"))
    for c in out.values():
        c["net"] = c["end"] - c["start"]
    return out


def roll_up(flows: dict, chains=None) -> dict:
    """Sum chain flows into one row: stores, index, and breadth (chains growing / flat / shrinking)."""
    rows = [v for k, v in flows.items() if chains is None or k in chains]
    tot = {k: sum(r[k] for r in rows)
           for k in ("start", "openings", "closures", "closures_hand_dated", "end", "net")}
    tot["chains"] = len(rows)
    tot["index"] = round(100.0 * tot["end"] / tot["start"], DEC) if tot["start"] else None
    tot["index_ex_hand_dated"] = (round(100.0 * (tot["end"] + tot["closures_hand_dated"]) / tot["start"], DEC)
                                  if tot["start"] else None)
    tot["growing"] = sum(1 for r in rows if r["net"] > 0)
    tot["flat"] = sum(1 for r in rows if r["net"] == 0)
    tot["shrinking"] = sum(1 for r in rows if r["net"] < 0)
    return tot


def period_row(stores: list, label: str, start: str, end: str, partial: bool) -> dict:
    """One period: overall, by category and by chain."""
    flows = chain_flows(stores, start, end)
    cats = sorted({v["category"] for v in flows.values()})
    return {"period": label, "start_date": start, "end_date": end, "partial": partial,
            "overall": roll_up(flows),
            "by_category": {c: roll_up(flows, {k for k, v in flows.items() if v["category"] == c})
                            for c in cats},
            "by_chain": {k: flows[k] for k in sorted(flows)},
            "movers": movers(flows)}


def movers(flows: dict, n: int = 3) -> list:
    """The chains with the largest net change, so a reader sees when one chain drives a category."""
    ranked = sorted((k for k, v in flows.items() if v["net"]), key=lambda k: (-abs(flows[k]["net"]), k))
    return [{"chain": k, "category": flows[k]["category"], "net": flows[k]["net"]} for k in ranked[:n]]


# ---------------------------------------------------------------- hand-tracked signals

def _in_period(d, start: str, end: str) -> bool:
    """A full date must fall in [start, end]; a YYYY-MM date counts if that month lies inside it."""
    if not d or not isinstance(d, str) or not d[:4].isdigit():
        return False
    if len(d) >= 10:
        return start <= d[:10] <= end
    if len(d) == 7:
        return start[:7] <= d <= end[:7]
    return False                                    # year-only: too coarse for a month or quarter


def hand_signals(start: str, end: str, census: set, sightings: dict, closings: dict, register: dict,
                 flagships=frozenset()) -> dict:
    """
    name:      hand_signals
    purpose:   Dated openings and recorded closings for chains WITHOUT a daily census, in a period.
    arguments: start, end — the period; census — daily-census chain ids; sightings, closings,
               register — the loaded manual/sightings.json, pro/closings.json and register.json;
               flagships — Brand Flagships chain ids (companies.json lane), left out
    returns:   {openings: [...], closings_recorded: [...]} — each {chain, category, name, city/address, date}
    effects:   None
    other:     Reported beside the index, never added to it: these dates are mostly when we saw a
               store, not when it opened or closed. Brand-flagship chains are left out, as they are
               out of the governing count.
    """
    chains = register.get("chains", {})

    def cat(ch):
        return (chains.get(ch) or {}).get("format") or "other"

    def flagship(ch):
        return ch in flagships

    opens = []
    for g in sightings.get("sightings", []):
        ch = g.get("chain")
        if ch in census or flagship(ch):
            continue
        for loc in g.get("locations", []):
            d = loc.get("opened") or loc.get("first_opened")
            if _in_period(d, start, end):
                opens.append({"chain": ch, "category": cat(ch), "name": loc.get("name"),
                              "address": loc.get("address"), "opened": d})
    closes = []
    for r in closings.get("closings", []):
        ch = r.get("chain")
        if r.get("country") or ch in census or flagship(ch):
            continue
        if _in_period(r.get("closed_on"), start, end):
            closes.append({"chain": ch, "category": cat(ch), "name": r.get("name"),
                           "city": r.get("city"), "state": r.get("state"),
                           "closed_on": r.get("closed_on"), "confidence": r.get("confidence")})
    key = lambda x: (x["category"], x["chain"], x.get("opened") or x.get("closed_on") or "")
    return {"openings": sorted(opens, key=key), "closings_recorded": sorted(closes, key=key)}


# ---------------------------------------------------------------- build, write, report

def _load(rel: str) -> dict:
    p = _ROOT / rel
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def build(con, today: str | None = None) -> dict:
    """
    name:      build
    purpose:   The full index: monthly and quarterly periods from SERIES_START to today.
    arguments: con; today — New York date (default: now)
    returns:   the document written to pro/expansion_index.json
    effects:   None
    """
    today = today or ny_today()
    closings = _load("pro/closings.json")
    stores = mark_hand_dated(census_stores(con), closings)
    census = {s["chain"] for s in stores}
    covered = sum(1 for s in stores if _trading(s, today))
    totals = _load("map/data/stores.json").get("meta", {}).get("totals", {})
    sightings, register = _load("manual/sightings.json"), _load("register.json")
    from .mapdata import _flagship_chains
    flagships = _flagship_chains()

    def with_signals(p):
        row = period_row(stores, *p)
        row["hand_signals"] = hand_signals(p[1], p[2], census, sightings, closings, register, flagships)
        return row

    return {
        "generated": today,
        "method": ("Index = 100 x stores trading at period end / stores trading at period start, for chains "
                   "read daily from their own locators (openings and closures dated the same way). "
                   "Hand-tracked chains' dated records are listed under hand_signals and are NOT in the index."),
        "coverage": {"census_chains": len(census), "census_stores_today": covered,
                     "us_outlets_today": totals.get("outlets"),
                     "share": round(covered / totals["outlets"], 3) if totals.get("outlets") else None},
        "pipeline_now": pipeline_now(con),
        "months": [with_signals(p) for p in month_periods(SERIES_START, today)],
        "quarters": [with_signals(p) for p in quarter_periods(SERIES_START, today)],
    }


def write(doc: dict, path: Path | None = None) -> Path:
    """Write the index to the private Pro repository (never map/data)."""
    p = path or OUT_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return p


def _fmt(r: dict) -> str:
    idx = "  n/a" if r["index"] is None else f"{r['index']:6.1f}"
    hd = (f" [{r['closures_hand_dated']} hand-dated; ex {r['index_ex_hand_dated']:.1f}]"
          if r["closures_hand_dated"] else "")
    return (f"{idx}  {r['start']:>4} -> {r['end']:>4}  +{r['openings']:<3} -{r['closures']:<3}{hd} "
            f"chains {r['chains']} (up {r['growing']}, flat {r['flat']}, down {r['shrinking']})")


def report(doc: dict) -> None:
    """Print the index as a short table."""
    cv = doc["coverage"]
    print(f"US Expansion Index, generated {doc['generated']} (New York). Daily-census chains: "
          f"{cv['census_chains']}, {cv['census_stores_today']} of {cv['us_outlets_today']} US outlets "
          f"({(cv['share'] or 0) * 100:.0f}%).")
    for key in ("months", "quarters"):
        for p in doc[key]:
            tag = " (to date)" if p["partial"] else ""
            print(f"\n{p['period']}{tag}   overall {_fmt(p['overall'])}")
            for c, r in p["by_category"].items():
                print(f"   {c:<10} {_fmt(r)}")
            if p["movers"]:
                print("   largest movers: " + ", ".join(f"{m['chain']} {m['net']:+d}" for m in p["movers"]))
            hs = p["hand_signals"]
            if hs["openings"] or hs["closings_recorded"]:
                print(f"   hand-tracked (not in index): {len(hs['openings'])} dated openings, "
                      f"{len(hs['closings_recorded'])} recorded closings")
    if doc["pipeline_now"]:
        print("\nPipeline now (announced, not counted): " +
              ", ".join(f"{c} {n}" for c, n in sorted(doc["pipeline_now"].items())))
