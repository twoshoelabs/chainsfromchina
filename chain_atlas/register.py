"""
The international register: which PRC-origin chains have set up in which markets.

A REGISTER, NOT A CENSUS, and the distinction is the whole design. Everything else in this
project is something the collector saw for itself and can produce a gzipped raw capture for.
Nothing here is. These are facts read out of company filings, exchange announcements and the
trade press, typed in by hand — so every row carries the date it was true, how far it should be
trusted, and where it came from, and the reader is told which kind of claim they are looking at.

Three rules keep it honest:

  * A count that is not published is `null`. Never inferred, never interpolated from a regional
    total. Super Hi reports 13 restaurants across Japan AND South Korea; this file records that
    as a note on both and a count on neither, because an invented split is worse than a blank.
  * `no_evidence` is not `none`. It means a search did not find a presence, which is a statement
    about the search. A chain that quietly opened in Osaka last month is `no_evidence` here and
    the register says so rather than asserting absence.
  * A row can be SUPERSEDED. When the collector starts covering a market the register only
    guessed at, the measured count replaces the typed one and the row is marked `collected` —
    with the hand-typed claim left underneath it, so the promotion from research to evidence is
    visible rather than a silent overwrite. MINISO in the UAE was the first to make that move.
  * IT SERVES A US READER. This is not a world atlas of Chinese retail and does not try to be.
    Its job is to answer "which chains are expanding outside China, and therefore might turn up
    here" — so breadth matters (how many markets a chain has entered, and how fast) and depth in
    any single foreign market does not. A precise count of ChaPanda's Korean stores is a nice
    fact; that ChaPanda entered Korea, Australia, Malaysia, Thailand and then New York in August
    2025 is the useful one.
  * Nothing is daily. Entries carry a `reviewed` date and go stale; `--stale` lists what has not
    been looked at in ninety days, because the failure mode of a hand-kept register is not being
    wrong on the day it is written, it is being believed a year later.
"""
import json
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from .config import TZ

REGISTER_PATH = Path(__file__).resolve().parents[1] / "register.json"
STALE_DAYS = 90

STATUSES = {"present", "announced", "exited", "no_evidence"}
CONFIDENCE = {"high", "medium", "low"}
PRECISION = {"day", "month", "year", None}

# Phase 1 (intelligence): sectors. `format` is the store-format descriptor an adapter already
# carries; `sector` is the retail category the intelligence product groups by. Most brands map
# cleanly from format; a brand may override with an explicit `sector` in register.json.
SECTORS = {"food_drink", "tea", "coffee", "bakery", "grocery_convenience", "snacks",
           "apparel", "beauty", "lifestyle_variety", "electronics", "home", "jewelry", "pharmacy"}
SECTOR_BY_FORMAT = {
    "tea": "tea", "coffee": "coffee", "bakery": "bakery",
    "restaurant": "food_drink", "hotpot": "food_drink", "fastfood": "food_drink",
    "snack": "snacks",
    "lifestyle": "lifestyle_variety", "toys": "lifestyle_variety", "variety": "lifestyle_variety",
    "convenience": "grocery_convenience", "supermarket": "grocery_convenience",
    "grocery": "grocery_convenience",
    "apparel": "apparel", "beauty": "beauty", "electronics": "electronics", "home": "home",
    "jewelry": "jewelry",
    "pharmacy": "pharmacy", "tcm": "pharmacy",
}


def sector_of(chain: dict) -> str | None:
    """
    name:      sector_of
    purpose:   The intelligence sector for a brand: its explicit `sector`, else mapped from `format`.
    arguments: chain — a register.json chain dict (anything with sector/format keys)
    returns:   a sector string, or None if neither is set nor mappable
    effects:   None
    other:     The format->sector map lets brands that predate the intelligence fields (including
               US-only adapter chains) get a sector without hand-editing each one.
    """
    s = chain.get("sector")
    if s:
        return s
    return SECTOR_BY_FORMAT.get(chain.get("format"))


def load(path: Path | None = None) -> dict:
    """
    name:      load
    purpose:   Read and validate register.json.
    arguments: path — defaults to the repo's register.json
    returns:   dict
    effects:   None
    other:     Raises ValueError listing every problem at once rather than the first, because a
               hand-edited file usually has more than one.
    """
    d = json.loads((path or REGISTER_PATH).read_text(encoding="utf-8"))
    problems = validate(d)
    if problems:
        raise ValueError("register.json is invalid:\n  " + "\n  ".join(problems))
    return d


def validate(d: dict) -> list[str]:
    """
    name:      validate
    purpose:   Check every entry against the schema and the project's own evidence rules.
    arguments: d — the parsed register
    returns:   list of human-readable problems, empty when clean
    effects:   None
    other:     The interesting checks are not the type checks: a claim of presence with no
               source and no note is rejected, and a count with no as-of date is rejected,
               because an undated number is the thing this file exists to prevent.
    """
    out, seen = [], set()
    for i, e in enumerate(d.get("entries", [])):
        at = f"entry {i} ({e.get('chain')}/{e.get('market')})"
        if e.get("chain") not in d.get("chains", {}):
            out.append(f"{at}: unknown chain")
        if e.get("market") not in d.get("markets", {}):
            out.append(f"{at}: unknown market")
        key = (e.get("chain"), e.get("market"))
        if key in seen:
            out.append(f"{at}: duplicate chain/market pair")
        seen.add(key)
        if e.get("status") not in STATUSES:
            out.append(f"{at}: status must be one of {sorted(STATUSES)}")
        if e.get("confidence") not in CONFIDENCE:
            out.append(f"{at}: confidence must be one of {sorted(CONFIDENCE)}")
        if e.get("precision") not in PRECISION:
            out.append(f"{at}: precision must be one of day/month/year/null")
        if e.get("locations") is not None:
            if not isinstance(e["locations"], int) or e["locations"] < 0:
                out.append(f"{at}: locations must be a non-negative integer or null")
            if not e.get("locations_as_of"):
                out.append(f"{at}: a count needs locations_as_of — an undated number is a rumour")
        # locations_floor marks a count the SOURCE states as a floor ("surpassed 700", ">330"),
        # shown as 700+. It is a statement about the source's wording, so it is only ever true
        # or absent, and it cannot stand without the number it qualifies.
        if "locations_floor" in e:
            if e["locations_floor"] is not True:
                out.append(f"{at}: locations_floor must be true or omitted")
            if e.get("locations") is None:
                out.append(f"{at}: locations_floor needs a count to qualify")
        if e.get("first_opened") and not e.get("precision"):
            out.append(f"{at}: first_opened needs a precision (day/month/year)")
        if e.get("status") == "present" and not e.get("sources") and not e.get("note"):
            out.append(f"{at}: a claim of presence needs a source or an explaining note")
        if not e.get("reviewed"):
            out.append(f"{at}: missing reviewed date")
    return out


def matrix(d: dict) -> tuple[list[str], list[str], dict]:
    """
    name:      matrix
    purpose:   Arrange the register as chains x markets for display.
    arguments: d
    returns:   (chain_ids, market_codes, {(chain, market): entry})
    effects:   None
    other:     Markets are ordered by region so Europe reads as a block.
    """
    cells = {(e["chain"], e["market"]): e for e in d["entries"]}
    chains = sorted(d["chains"], key=lambda c: (-sum(1 for k in cells if k[0] == c), c))
    order = ["East Asia", "Southeast Asia", "Central Asia", "Gulf", "Oceania",
             "North America", "Europe"]
    markets = sorted(d["markets"],
                     key=lambda m: (order.index(d["markets"][m]["region"])
                                    if d["markets"][m]["region"] in order else 99, m))
    return chains, markets, cells


def _cell(e) -> str:
    """One cell: what is there, and how much to trust it."""
    if e is None:
        return "."
    if e["status"] == "no_evidence":
        return "-"
    if e["status"] == "exited":
        return "x"
    n = e.get("locations")
    if e.get("collected"):
        return f"{n}*"                      # measured, not typed
    mark = {"high": "", "medium": "?", "low": "??"}[e["confidence"]]
    plus = "+" if e.get("locations_floor") else ""    # the source gives a floor: "at least n"
    return f"{n}{plus}{mark}" if n is not None else f"Y{mark}"


def report(d: dict, chain: str | None = None, market: str | None = None):
    """
    name:      report
    purpose:   Print the register as a matrix, then the detail behind it.
    arguments: d; optional chain / market filters
    returns:   None
    effects:   Prints.
    other:     The matrix is the answer to "who is where"; the detail lines carry the dates and
               the caveats, because the matrix alone would flatten a retreat-and-re-entry into
               a tick.
    """
    apply_collected(d)
    chains, markets, cells = matrix(d)
    if chain:
        chains = [c for c in chains if c == chain]
    if market:
        markets = [m for m in markets if m == market]

    width = max(len(d["chains"][c]["name"]) for c in chains) + 2
    # One column width for the whole grid, sized to the widest cell: a count like "32??" is
    # four characters and would otherwise shove every column to its right out of line.
    cw = max([len(_cell(cells.get((c, m)))) for c in chains for m in markets] + [2]) + 1
    print(" " * width + "".join(m.rjust(cw) for m in markets))
    for c in chains:
        row = "".join(_cell(cells.get((c, m))).rjust(cw) for m in markets)
        print(d["chains"][c]["name"].ljust(width) + row)
    print(f"\n  number = locations (n+ = at least n), Y = present but count unpublished, - = no evidence found,"
          f"\n  x = exited, . = not looked at.  ? = medium confidence, ?? = low,"
          f"\n  * = collected daily by this project rather than typed in by hand.\n")

    for c in chains:
        rows = [(m, cells[(c, m)]) for m in markets if (c, m) in cells]
        if not rows:
            continue
        info = d["chains"][c]
        zh = f" ({info['name_zh']})" if info.get("name_zh") else ""
        scale = f" — {info['global']}" if info.get("global") else ""
        print(f"{info['name']}{zh}{scale}")
        for m, e in rows:
            bits = []
            if e.get("first_opened"):
                bits.append(f"first {e['first_opened']}")
            if e.get("locations") is not None:
                bits.append(f"{'at least ' if e.get('locations_floor') else ''}{e['locations']} "
                            f"locations as of {e['locations_as_of']}")
            bits.append(e["confidence"])
            print(f"    {d['markets'][m]['name']:<16} {e['status']:<12} {', '.join(bits)}")
            if e.get("note"):
                for line in _wrap(e["note"], 78):
                    print(f"        {line}")
        print()


def stale(d: dict, days: int = STALE_DAYS) -> list[tuple[str, str, int]]:
    """
    name:      stale
    purpose:   List entries not reviewed within `days`.
    arguments: d, days
    returns:   list of (chain, market, age_days), oldest first
    effects:   None
    other:     This is the register's only scheduled obligation. It replaces a daily crawl with
               a periodic human pass, which is the right cadence for facts that come from press
               releases rather than from locators.
    """
    today = datetime.now(TZ).date()     # NY day (site-wide zone)
    cutoff = today - timedelta(days=days)
    out = []
    for e in d["entries"]:
        r = date.fromisoformat(e["reviewed"])
        if r < cutoff:
            out.append((e["chain"], e["market"], (today - r).days))
    return sorted(out, key=lambda t: -t[2])


def gaps(d: dict) -> list[tuple[str, str]]:
    """
    name:      gaps
    purpose:   Chain/market pairs nobody has looked at at all.
    arguments: d
    returns:   list of (chain, market)
    effects:   None
    other:     A register's blank cells are as informative as its filled ones, so they are
               enumerated rather than left to be noticed.
    """
    cells = {(e["chain"], e["market"]) for e in d["entries"]}
    return [(c, m) for c in d["chains"] for m in d["markets"] if (c, m) not in cells]


def _wrap(text: str, n: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > n:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return lines


def collected_counts() -> dict[tuple[str, str], dict]:
    """
    name:      collected_counts
    purpose:   Store counts the collector now measures for markets this register also lists.
    arguments: none
    returns:   {(register_chain, country): {"locations", "as_of", "chain_id"}}
    effects:   Reads the archive read-only.
    other:     Returns {} rather than raising if the archive is absent — the register is a
               standalone document and must render on a machine that has never run a pass.
    """
    try:
        from . import db
        from .adapters import REGISTRY
    except Exception:                                           # noqa: BLE001
        return {}
    links = {a.chain_id: (a.register_chain, a.country)
             for a in REGISTRY if a.register_chain and a.country != "US"}
    if not links:
        return {}
    out = {}
    try:
        con = db.connect()
        for chain_id, (reg_chain, country) in links.items():
            r = con.execute(
                "SELECT COUNT(*) n, MAX(last_seen) seen FROM stores"
                " WHERE chain_id=? AND status='active'", (chain_id,)).fetchone()
            if r and r["n"]:
                out[(reg_chain, country)] = {"locations": r["n"], "as_of": r["seen"],
                                             "chain_id": chain_id}
    except Exception:                                           # noqa: BLE001
        return {}
    return out


def apply_collected(d: dict) -> int:
    """
    name:      apply_collected
    purpose:   Overlay measured counts onto the register's typed rows.
    arguments: d — the parsed register, modified in place
    returns:   number of rows superseded
    effects:   Adds `collected` to matching entries and moves the typed claim to `was_typed`.
    other:     The typed claim is kept, not deleted. The point of the overlay is to show a row
               graduating from research to evidence; overwriting it would erase the graduation.
    """
    counts = collected_counts()
    n = 0
    for e in d["entries"]:
        c = counts.get((e["chain"], e["market"]))
        if not c:
            continue
        e["was_typed"] = {"locations": e.get("locations"), "confidence": e["confidence"]}
        if e.pop("locations_floor", None):
            # A collected count is measured exactly, so the typed row's "at least" goes with the
            # typed number into was_typed rather than decorating a number it never described.
            e["was_typed"]["locations_floor"] = True
        e["collected"] = c
        e["locations"] = c["locations"]
        e["locations_as_of"] = c["as_of"]
        e["confidence"] = "high"
        e["note"] = (f"Collected daily by this project as `{c['chain_id']}` since "
                     f"{c['as_of']} — this count is measured from the chain's own locator, "
                     f"not typed in. " + (e.get("note") or "")).strip()
        n += 1
    return n


def us_status() -> dict[str, dict]:
    """
    name:      us_status
    purpose:   For each chain, where it stands in the market this project actually serves.
    arguments: none
    returns:   {chain_id: {"status", "detail"}} — collected | present_not_collected | not_established
    effects:   None beyond importing the adapter registry.
    other:     Derived from the US adapters rather than typed, so it cannot drift from the
               collector. `not_established` means nobody has checked or the evidence was
               ambiguous — never "this chain is absent from America".
    """
    try:
        from .adapters import REGISTRY
    except Exception:                                           # noqa: BLE001
        return {}
    out = {}
    for a in REGISTRY:
        if a.country != "US" or a.chain_id == "fixture":
            continue
        # Carry the chain's names so the register page can list a US chain even when it is not one
        # of the register's own (international) chains — every chain trading here belongs in the
        # "Already in the United States" list, not just the ones with foreign-market rows.
        base = {"name": a.name, "name_zh": getattr(a, "name_zh", None),
                "name_us": getattr(a, "name_us", None), "format": getattr(a, "format", None)}
        state = ({"status": "collected", "detail": "counted daily from its own locator"}
                 if a.ENABLED else
                 {"status": "present_not_collected", "detail": a.BLOCKED_REASON or ""})
        out[a.chain_id] = {**base, **state}
    return out


def export(out_dir: Path) -> dict:
    """
    name:      export
    purpose:   Copy the register to the page's data directory with derived summaries.
    arguments: out_dir — usually map/data
    returns:   summary dict
    effects:   Writes register.json into out_dir.
    other:     Derived counts are computed here rather than in the page, so the page cannot
               disagree with the CLI about what the register says.
    """
    d = load()
    superseded = apply_collected(d)
    out_dir.mkdir(parents=True, exist_ok=True)
    # The register is continuously updated, not compiled once. Stamp `as_of` with the most recent
    # entry review so the page shows a true "last updated" date rather than a frozen one.
    latest = max((e.get("reviewed") for e in d["entries"] if e.get("reviewed")), default=None)
    if latest:
        d["as_of"] = latest
    by_chain = defaultdict(int)
    for e in d["entries"]:
        if e["status"] == "present":
            by_chain[e["chain"]] += 1
    us = us_status()
    # us_status covers EVERY chain that trades in the US (from the adapters). The register's own
    # chains that are not US adapters default to not_established, carrying their names so the page
    # can render them; then any US chain not already in the register is added on top.
    us_derived = {}
    for c in d["chains"]:
        us_derived[c] = us.get(c, {
            "status": "not_established", "detail": "",
            "name": d["chains"][c].get("name"), "name_zh": d["chains"][c].get("name_zh"),
            "name_us": d["chains"][c].get("name_us"), "format": d["chains"][c].get("format")})
    for c, info in us.items():
        us_derived.setdefault(c, info)
    # Phase 1: carry each brand's sector so the page (and later the pipeline/landlord views) can
    # group across sectors. Register brands map via sector_of; adapter-only chains via their format.
    for c, info in us_derived.items():
        if "sector" not in info:
            info["sector"] = (sector_of(d["chains"][c]) if c in d["chains"]
                              else SECTOR_BY_FORMAT.get(info.get("format")))
    # Worldwide store totals for the register's public "Worldwide" column. We lift ONLY the
    # worldwide `total` and its as-of out of the Pro-tier china_stores.json — never the China or
    # overseas split, which stay Pro (owner decision 2026-10-08). The worldwide total is already a
    # public fact (it appears in each chain's `global` note); exposing it as a column just keeps the
    # page in step with the filings behind china_stores. Best-effort: absent file -> no column data.
    worldwide: dict[str, dict] = {}
    try:
        cs_path = Path(__file__).resolve().parents[1] / "manual" / "china_stores.json"
        for cid, b in (json.loads(cs_path.read_text(encoding="utf-8")).get("brands") or {}).items():
            if b.get("total") is not None:
                entry = {"n": b["total"], "as_of": b.get("as_of")}
                # Mark totals not validated against a primary company filing (confidence != high) —
                # press/company-statement figures, so the public column never shows them as hard facts.
                if b.get("confidence") != "high":
                    entry["unverified"] = True
                worldwide[cid] = entry
    except Exception:                                           # noqa: BLE001
        worldwide = {}
    d["derived"] = {
        "us_status": us_derived,
        "markets_present": dict(by_chain),
        "worldwide": worldwide,
        "entries": len(d["entries"]),
        "gaps": len(gaps(d)),
        "stale": len(stale(d)),
        "superseded": superseded,
    }
    (out_dir / "register.json").write_text(json.dumps(d, ensure_ascii=False, indent=1))
    return d["derived"]


def sync_brands_to_db(con, d: dict | None = None) -> int:
    """
    name:      sync_brands_to_db
    purpose:   Make register.json the canonical brand registry: push its intelligence fields into
               the DB `chains` table, and give every collected chain a `sector`.
    arguments: con — an open DB connection; d — a register dict (defaults to the repo's register)
    returns:   number of chains updated
    effects:   UPDATEs rows in chains. Never creates or deletes rows — the collection universe is
               the adapters' to define; this only enriches the brands they already record.
    other:     For a chain the register describes, its intelligence fields (sector, sub_category,
               tickers, us_entry_date, operating_model, fdd_available, franchise_available_us) are
               authoritative. For a US-only adapter chain the register does not list, only `sector`
               is filled, mapped from the chain's `format`. Idempotent.
    """
    d = d or load()
    reg = d.get("chains", {})
    n = 0
    for row in con.execute("SELECT chain_id, format FROM chains").fetchall():
        cid = row["chain_id"]
        c = reg.get(cid)
        if c is not None:
            vals = {
                "sector": sector_of(c),
                "sub_category": c.get("sub_category"),
                "tickers": json.dumps(c["tickers"], ensure_ascii=False) if c.get("tickers") else None,
                "us_entry_date": c.get("us_entry_date"),
                "operating_model": c.get("operating_model"),
                "fdd_available": c.get("fdd_available"),
                "franchise_available_us": c.get("franchise_available_us"),
            }
        else:
            vals = {"sector": SECTOR_BY_FORMAT.get(row["format"])}
        sets = ", ".join(f"{k}=?" for k in vals)
        con.execute(f"UPDATE chains SET {sets} WHERE chain_id=?", (*vals.values(), cid))
        n += 1
    con.commit()
    return n
