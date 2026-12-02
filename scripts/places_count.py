"""
Count a chain's operating outlets in one country from Google's Places API (Text Search, New).

WHAT THIS IS. A cross-check for the international register, not a source for it. The register is
typed from filings and press and carries the company's own number; this asks a different witness
(Google's listings) the same question and reports where the two disagree, so a person knows which
rows to go and read. It writes nothing to the census, the register or the site. Its only outputs
are its own SQLite file under CHAIN_ATLAS_DATA/places/ and the CSVs a person asks it for.

HOW A COUNT IS MADE. For each chain, each of its search names is sent to each PROBE rectangle,
which together cover the whole country. Text Search stops at 60 results, so a rectangle that
comes back full is cut in four and each quarter searched again; that is the only way past the
cap. A full rectangle is only split while it is still turning up listings of the chain that no
earlier search name had found; one that is full of other shops, or of shops already known, is
left alone. Results are deduplicated on place ID, checked to be inside the country, and a listing
counts only if (a) its name carries one of the chain's match terms and (b) Google marks it
OPERATIONAL.

WHAT THE FIRST REAL RUN CHANGED (20 chains, Malaysia, 30 Nov 2026, 1,270 calls). The original
design searched every sizeable chain a second time city by city, in case the country-wide probe
was incomplete. That pass was 57% of the calls and added a handful of listings to well over a thousand, most of
them a warehouse, a head office and a stall next door. It is now off unless --city-pass is given. The
Chinese-name search earned its place on small chains (close to half of HEYTEA's listings, all of Green Tea's)
and next to nothing on large ones (Mixue), which is what the split rule above is for. And
"Happy Lamb Hot Pot" spent 40 calls splitting rectangles full of other people's hotpot shops.

A COUNT FROM THIS SCRIPT IS A COUNT OF LISTINGS, NOT OF SHOPS, and it can be wrong in both
directions. It runs low where a shop has no listing or the search misses one. It runs high where
a shop has closed and nobody told Google: the first real run (30 Nov 2026) found about a third more
Mixue listings in Malaysia marked OPERATIONAL than the company's own figure, and exactly one marked closed, which is not a believable
closure rate for a franchise chain that size, against a company figure of "surpassed 700" for
2025. So OPERATIONAL means "not reported closed". A hand check of 40 of those listings the same
day put a size on it: 33 plainly open (a review within four months, or a new shop), 4 probably
open, 2 doubtful, 1 with no sign of a shop at all, none marked closed. So the overstatement was
somewhere around 5 to 15 percent, not the 25 percent the company figure suggested. Dealers also
put brand names in their listing titles, and kiosks get listings. Treat a mismatch with the
register as a question, never as a correction, and settle it the same way: open a sample of the
listings and read them.

WHAT IS KEPT, AND FOR HOW LONG. Google's Places policies let place IDs be stored indefinitely,
coordinates for 30 days, and tell developers not to save names and addresses. So the permanent
record is: place ID, chain, date, and this script's own verdict about it. Names, addresses,
coordinates and status are held for 30 days (long enough to hand-check a run and tune the name
rules) and then blanked by `purge`, which also runs at the start of every `run`. Do not lengthen
that window without reading the terms again.

COST. Every HTTP call is counted in the `requests` table. The field mask used here bills as Text
Search Pro (5,000 free calls a month at the time of writing, then $32 per 1,000). `plan` prints
the estimate without touching the network; `run` refuses to start a call past --max-requests or
past --monthly-cap for the calendar month. The API key is read from GOOGLE_PLACES_API_KEY, else
from the macOS Keychain item named chain_atlas_places. It is never printed or stored.

USAGE
  places_count.py chains  [--csv FILE]                     the chain universe, with Chinese names
  places_count.py aliases --country MY [--chains a,b]      the names each chain is searched and matched by
  places_count.py plan    --country MY --chains a,b|--set test|register|all
  places_count.py run     --country MY --chains a,b|--set ... [--max-requests N] [--resume RUN [--redo a,b] [--extend a,b|crowded]]
  places_count.py report  --country MY [--run RUN] [--csv FILE]
  places_count.py list    --country MY --chain X [--run RUN] [--area klang_valley] [--csv FILE]
  places_count.py reclassify --country MY [--run RUN]      re-apply edited name rules, no network
  places_count.py diff    --country MY [--from RUN] [--to RUN]
  places_count.py hant                                     rebuild the simplified -> traditional term table (macOS)
  places_count.py purge
  places_count.py selftest                                 offline checks against a fake API

--country takes a country with its own grid (MY, SG) or a region grid (SEA: nine more Southeast
Asian countries in one run). A region run sends each search name to a few very large rectangles
first and pays for the pieces only where one comes back full; each listing is filed under the
country in its own address and judged by that country's name rules (aliases_common.json plus
aliases_<CC>.json). After a region run, report, list, reclassify and diff take either the region
or one of its countries. Tested 30 Nov 2026: five chains searched over the large rectangles
returned every Malaysian listing the Malaysia-only baseline had found for them.
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANUAL = ROOT / "manual"
CONF = MANUAL / "places"
DATA_DIR = Path(os.environ.get("CHAIN_ATLAS_DATA", Path.home() / "chain_atlas_data")).expanduser()
DB_PATH = DATA_DIR / "places" / "places.sqlite"

ENDPOINT = "https://places.googleapis.com/v1/places:searchText"
# Every field here is in the Text Search Pro SKU. Adding rating, userRatingCount, websiteUri,
# phone or opening hours moves the whole request to Enterprise (1,000 free calls, not 5,000).
FIELD_MASK = ",".join([
    "places.id", "places.displayName", "places.formattedAddress", "places.addressComponents",
    "places.location", "places.businessStatus", "places.types", "places.googleMapsUri",
    "nextPageToken",
])
PAGE_SIZE = 20          # the API's maximum per page
RESULT_CAP = 60         # the API's maximum across pages; a tile that reaches it is split
DETAIL_DAYS = 30        # how long names/addresses/coordinates are held before purge blanks them
KEYCHAIN_SERVICE = "chain_atlas_places"
PRICE_PER_1000 = 32.00  # Text Search Pro, first tier, checked 2026-11-30
FREE_PER_MONTH = 5000

# A first batch that exercises every hard case: the three largest footprints (cap and splitting),
# mid-sized chains with a register count to compare, single-outlet chains, names that collide with
# ordinary words (anta, moco, green tea, lucky cup), a chain the register has no Malaysia row for
# (haidilao, heytea), and one recorded as no_evidence (happylamb).
TEST_SET = [
    "mixue", "chagee", "luckin", "miniso", "aunteajenny", "yangguofu", "xtep", "bengong",
    "yuanjiyunjiao", "laoxiangji", "zhouheiya", "luckycup", "shudaxia", "zhuguangyu", "anta",
    "moco", "greentea", "haidilao", "heytea", "happylamb",
]

HAN = re.compile(r"[\u3400-\u9fff]")


# ---------------------------------------------------------------------------------------------
# Chain universe
# ---------------------------------------------------------------------------------------------

def has_han(s):
    return bool(s and HAN.search(s))


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "", s)


def load_chains():
    """
    name:      load_chains
    purpose:   Build the chain universe from the project's own files, so the list searched is
               always the list the project tracks and never a stale copy.
    arguments: none
    returns:   dict chain_id -> {id, name, name_zh, category, set, terms, weak}
               set is 'register' (has register metadata), 'us_only' (on the US map, no register
               row) or 'watchlist' (internal watchlist: mostly China-only chains being watched
               for a first move abroad).
    effects:   reads register.json, manual/companies.json, manual/watchlist.json
    other:     Watchlist rows have no id; one is made as 'wl_' + a slug of the name. A watchlist
               row whose Chinese name already belongs to a register chain is skipped. Watchlist
               names were never vetted as match terms, so they are all 'weak': they can send a
               listing to review but cannot count one until someone writes an alias entry.
    """
    reg = json.loads((ROOT / "register.json").read_text(encoding="utf-8"))["chains"]
    comp = json.loads((MANUAL / "companies.json").read_text(encoding="utf-8"))["companies"]
    watch = json.loads((MANUAL / "watchlist.json").read_text(encoding="utf-8"))["categories"]
    out = {}
    seen_zh = set()
    for cid, c in reg.items():
        zh = c.get("name_zh") or ""
        names = [c.get("name"), c.get("name_us"), c.get("name_intl"), zh if has_han(zh) else None]
        out[cid] = {
            "id": cid, "name": c.get("name_intl") or c.get("name") or cid,
            "name_zh": zh if has_han(zh) else "",
            "category": c.get("format") or (comp.get(cid, {}).get("category") or ""),
            "set": "register", "terms": uniq(names), "weak": uniq(c.get("aliases") or []),
        }
        if has_han(zh):
            seen_zh.add(zh)
    for cid, c in comp.items():
        if cid in out:
            continue
        zh = c.get("name_zh") or ""
        out[cid] = {
            "id": cid, "name": c.get("name") or cid, "name_zh": zh if has_han(zh) else "",
            "category": c.get("category") or "", "set": "us_only",
            "terms": uniq([c.get("name"), zh if has_han(zh) else None]), "weak": [],
        }
        if zh:
            seen_zh.add(zh)
    for cat, rows in watch.items():
        for w in rows:
            if w.get("status") in ("registered", "tracked", "excluded"):
                continue
            latin = [p.strip() for p in re.split(r"\s*/\s*", w.get("name") or "") if p.strip() and not has_han(p)]
            # A bracket in the watchlist's name_zh holds the operating company (义乌优恋品牌管理),
            # which is on no storefront, so it is dropped before the name is read.
            zh_field = re.sub(r"[（(].*?[)）]", " ", w.get("name_zh") or "")
            zh_runs = [r for r in re.findall(r"[\u3400-\u9fff]+", zh_field) if len(r) >= 2]
            # 小谷姐姐麻辣拌 is the register's 小谷姐姐; a two-character name must match exactly,
            # or 酸奶 would be taken for 我是酸奶君.
            if any(z == s or (len(s) >= 3 and s in z) for z in zh_runs for s in seen_zh):
                continue
            if not latin and not zh_runs:
                continue
            cid = "wl_" + slug(latin[0] if latin else zh_runs[0])
            # A watchlist chain that has since been given a register record (Mumuso, Ilahui and
            # Insta360 were, on 30 Nov 2026) is the register's chain now, not a second one.
            if cid in out or cid == "wl_" or cid[3:] in out:
                continue
            out[cid] = {
                "id": cid, "name": latin[0] if latin else zh_runs[0],
                "name_zh": zh_runs[0] if zh_runs else "", "category": cat,
                "set": "watchlist", "terms": [], "weak": uniq(latin + zh_runs),
                "watch_status": w.get("status"),
            }
    return out


def uniq(seq):
    out, seen = [], set()
    for s in seq:
        if not s:
            continue
        k = s.strip().lower()
        if k and k not in seen:
            seen.add(k)
            out.append(s.strip())
    return out


# ---------------------------------------------------------------------------------------------
# Names: what to search for, and what counts as the chain
# ---------------------------------------------------------------------------------------------

def norm(s):
    """
    name:      norm
    purpose:   Reduce a listing name or a match term to comparable tokens.
    arguments: s: any string
    returns:   lowercase string; accents stripped; every character that is not a letter, digit
               or Han character becomes a space; runs of spaces collapsed.
    effects:   none
    other:     Punctuation becomes a space on BOTH sides of a comparison, so "MO&Co." and
               "Mo & Co" both read "mo co", and "BenGong's" reads "bengong s". Write match terms
               however the brand writes itself; they are normalised the same way.
    """
    s = unicodedata.normalize("NFKC", s or "")
    s = "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")
    s = s.lower()
    s = "".join(ch if (ch.isalnum() or HAN.match(ch)) else " " for ch in s)
    # A Han run and a Latin run that touch ("BA烘焙", "R&B巡茶") are separate words to a reader.
    s = re.sub(r"(?<=[\u3400-\u9fff])(?=[a-z0-9])|(?<=[a-z0-9])(?=[\u3400-\u9fff])", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def term_in(term, name_norm):
    """
    name:      term_in
    purpose:   Decide whether a listing name contains a term.
    arguments: term: a match/weak/reject term as written in the alias file
               name_norm: the listing name, already through norm()
    returns:   bool
    effects:   none
    other:     A term containing Han matches as a substring (Chinese has no word breaks). A Latin
               term matches on whole words only, the same rule the permit watchers use so that
               BISCOTTI is never Cotti. It also matches when the name writes the term's words
               run together or split apart ("TOPTOY" / "TOP TOY", "Hai Di Lao" / "Haidilao"),
               which is checked by squeezing the spaces out of runs of whole words.
    """
    t = norm(term)
    if not t:
        return False
    if has_han(t):
        return t.replace(" ", "") in name_norm.replace(" ", "")
    if re.search(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", name_norm):
        return True
    squeezed = t.replace(" ", "")
    if len(squeezed) < 5:       # too short to trust across word breaks ("mo co" ~ "m o c o")
        return False
    words = [w for w in name_norm.split(" ") if not has_han(w)]
    for i in range(len(words)):
        run = ""
        for j in range(i, min(i + 4, len(words))):
            run += words[j]
            if run == squeezed:
                return True
            if len(run) > len(squeezed):
                break
    return False


def load_aliases(country):
    """
    name:      load_aliases
    purpose:   The name rules for one country: the shared file with the country's file on top.
    arguments: country: 'MY', 'SG', ...; None or a region id gives the shared rules alone
    returns:   {chains, generic_terms, non_outlet_terms}
    other:     aliases_common.json holds what identifies a brand anywhere (its names, its
               namesakes). aliases_<CC>.json holds only what is local: a trading name used in
               that country, a place name that collides with the brand, the local words for
               warehouse and head office. A chain entry in the country file replaces the shared
               entry whole, unless it holds only add_queries / add_match / add_weak / add_reject,
               which extend it. The two term lists are added together. A country file can
               name one more file to sit between the two ("inherits").
    """
    out = {"chains": {}, "generic_terms": [], "non_outlet_terms": []}
    layers = ["common", country]
    own = CONF / f"aliases_{country}.json"
    if country and own.exists():
        # "inherits": "world" puts aliases_world.json between the shared file and this one. It
        # holds rules for markets where a brand's Latin name is also an ordinary word or surname.
        mid = json.loads(own.read_text(encoding="utf-8")).get("inherits")
        if mid:
            layers.insert(1, mid)
    for name in layers:
        p = CONF / f"aliases_{name}.json"
        if not name or not p.exists():
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        for cid, e in d.get("chains", {}).items():
            adds = {k: v for k, v in e.items() if k.startswith("add_")}
            if adds and not ({"queries", "match", "weak", "reject"} & set(e)):
                # add_* extends the shared entry (or the register's defaults when there is none)
                merged = dict(out["chains"].get(cid, {}))
                merged["add"] = {k[4:]: uniq(merged.get("add", {}).get(k[4:], []) + v) for k, v in adds.items()}
                if e.get("note"):
                    merged["note"] = e["note"]
                out["chains"][cid] = merged
            else:
                out["chains"][cid] = e
        for k in ("generic_terms", "non_outlet_terms"):
            out[k] = uniq(out[k] + d.get(k, []))
    return out


def targets_of(grid):
    """The countries a grid counts: one for a country grid, several for a region grid."""
    return grid.get("countries") or [grid["country"]]


def rules_set(chain, grid):
    """
    name:      rules_set
    purpose:   The rules a run needs for one chain: what to search, and how to judge a listing
               in each country the grid counts.
    returns:   (search, by_country). `search` is the shared rule set with every country's own
               search names added; `by_country` maps a country code to its rule set.
    other:     A region run sends each search name once for the whole region, so a name used in
               one country only (AllAce in Malaysia) is still searched everywhere; it is judged
               by the rules of the country the listing is in.
    """
    targets = targets_of(grid)
    by_country = {cc: rules_for(chain, load_aliases(cc)) for cc in targets}
    if len(targets) == 1:
        return by_country[targets[0]], by_country
    search = dict(rules_for(chain, load_aliases(None)))
    search["queries"] = uniq(search["queries"] + [q for cc in targets for q in by_country[cc]["queries"]])
    return search, by_country


_HANT = None


def hant_twins(terms):
    """
    name:      hant_twins
    purpose:   Add the traditional-character form of each Chinese term beside the simplified one.
    arguments: terms: match, weak or reject terms
    returns:   the same list with any missing traditional forms appended
    other:     Hong Kong, Macau and Taiwan sign in traditional characters (名創優品, 楊國福), and
               a rule written in simplified would miss a shop signed only that way. The table
               is manual/places/hant_map.json, built once by `places_count.py hant` from every
               Chinese term in the chain lists and rule files; with no table this does nothing.
    """
    global _HANT
    if _HANT is None:
        p = CONF / "hant_map.json"
        _HANT = json.loads(p.read_text(encoding="utf-8"))["map"] if p.exists() else {}
    return uniq(list(terms) + [v for t in terms for v in _HANT.get(t, [])])


def cmd_hant(args):
    """
    name:      cmd_hant
    purpose:   Rebuild manual/places/hant_map.json: simplified term -> traditional forms.
    effects:   runs macOS's own text transform (osascript, no network); writes the table.
    other:     macOS only. The system transform maps 面 to itself, but noodle shops write 麵, so
               a second form with 麵 is added for any term containing 面.
    """
    import subprocess
    terms = set()
    for c in load_chains().values():
        terms.update(t for t in c["terms"] + c["weak"] + [c["name_zh"]] if t and has_han(t))
    for f in CONF.glob("aliases_*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        for e in d.get("chains", {}).values():
            for k, v in e.items():
                if isinstance(v, list):
                    terms.update(t for t in v if isinstance(t, str) and has_han(t))
        terms.update(t for t in d.get("non_outlet_terms", []) + d.get("generic_terms", []) if has_han(t))
    terms = sorted(terms)
    script = ('ObjC.import("Foundation"); var s=$.NSString.alloc.initWithUTF8String(' + json.dumps("\n".join(terms)) +
              '); s.stringByApplyingTransformReverse("Hans-Hant", false).js')
    out = subprocess.run(["osascript", "-l", "JavaScript", "-e", script], capture_output=True, text=True, check=True).stdout
    trad = out.rstrip("\n").split("\n")
    if len(trad) != len(terms):
        sys.exit(f"transform returned {len(trad)} lines for {len(terms)} terms")
    table = {}
    for a, b in zip(terms, trad):
        forms = [f for f in uniq([b, b.replace("面", "麵"), a.replace("面", "麵")]) if f != a]
        if forms:
            table[a] = forms
    (CONF / "hant_map.json").write_text(json.dumps({
        "_readme": ["Simplified Chinese term -> traditional forms, built by `places_count.py hant` with macOS's",
                    "own text transform. Used so a name rule written in simplified also matches a shop signed in",
                    "traditional characters. Regenerate after adding Chinese terms to the rule files."],
        "map": table}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(table)} of {len(terms)} Chinese terms have a traditional form that differs; written to hant_map.json")


def rules_for(chain, aliases):
    """
    name:      rules_for
    purpose:   Resolve one chain's search names and match rules for one country.
    arguments: chain: an entry from load_chains(); aliases: the country's alias file
    returns:   {queries, match, weak, reject, source} where source is 'alias' if the country
               file has an entry for the chain and 'register' if the defaults were used.
    effects:   none
    other:     Defaults: search the trading name and the Chinese name; count on the register's
               own name fields; review on aliases[]. Terms listed under generic_terms are
               dropped from the defaults, since the register's aliases include plain words
               (茶餐厅, tanghulu) that exist to help a site visitor search, not to identify a shop.
    """
    generic = {norm(g) for g in aliases.get("generic_terms", [])}
    over = aliases.get("chains", {}).get(chain["id"], {})
    match = [t for t in chain["terms"] if norm(t) not in generic]
    weak = [t for t in chain["weak"] if norm(t) not in generic and len(norm(t)) >= 2]
    queries = [q for q in uniq([chain["name"], chain["name_zh"]]) if norm(q) not in generic]
    add = over.get("add", {})
    return {
        "queries": uniq(over.get("queries", queries) + add.get("queries", [])),
        "match": hant_twins(uniq(over.get("match", match) + add.get("match", []))),
        "weak": hant_twins(uniq(over.get("weak", [w for w in weak if w not in match]) + add.get("weak", []))),
        "reject": hant_twins(uniq(over.get("reject", []) + add.get("reject", []))),
        "non_outlet": aliases.get("non_outlet_terms", []),
        "source": "alias" if over else "register",
        "note": over.get("note", ""),
    }


def classify(name, rules):
    """
    name:      classify
    purpose:   Say whether a listing's name is the chain.
    arguments: name: the listing's display name; rules: from rules_for()
    returns:   (verdict, reason) with verdict one of
               'match'   name carries a match term and no reject term: eligible to count
               'review'  name carries only a weak term, or a match term beside a non-outlet word
                         (warehouse, HQ, "depan"): a person should read it
               'reject'  name carries a reject term
               'nomatch' Google returned it for the query but the name has none of the terms
    effects:   none
    other:     Reject wins over match so that a namesake rule (柠気 vs 柠季, Happy Lamb vs Little
               Sheep) cannot be defeated by a listing that mentions both.
    """
    n = norm(name)
    for t in rules["reject"]:
        if term_in(t, n):
            return "reject", t
    for t in rules["match"]:
        if term_in(t, n):
            # First real run, 30 Nov 2026: "MIXUE WAREHOUSE MALAYSIA", "Chagee Malaysia HQ" and
            # "Gerai Depan Mixue" (a stall in front of a Mixue) all carried the brand and were
            # counted. A brand name beside one of these words is read by a person, not counted.
            for w in rules.get("non_outlet", []):
                if term_in(w, n):
                    return "review", f"{t} + {w}"
            return "match", t
    for t in rules["weak"]:
        if term_in(t, n):
            return "review", t
    return "nomatch", ""


def bucket_of(verdict, status, in_country):
    """
    name:      bucket_of
    purpose:   Turn the three facts about a listing into the one label that is kept for good.
    returns:   'counted' | 'not_operational' | 'review' | 'rejected' | 'nomatch' | 'outside'
    other:     Only 'counted' enters a chain's number. A listing with no status at all is treated
               as not operational: the count is a floor, so doubt goes against counting.
    """
    if not in_country:
        return "outside"
    if verdict == "reject":
        return "rejected"
    if verdict == "nomatch":
        return "nomatch"
    if verdict == "review":
        return "review"
    return "counted" if status == "OPERATIONAL" else "not_operational"


# ---------------------------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------------------------

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY, country TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT,
  status TEXT NOT NULL, chains TEXT NOT NULL, config_sha TEXT, note TEXT
);
-- One row per HTTP call. This is the billing ledger and the resume record: a (run, chain, query,
-- tile, page) that is already here is never sent again.
CREATE TABLE IF NOT EXISTS requests (
  id INTEGER PRIMARY KEY, run_id TEXT NOT NULL, ts TEXT NOT NULL, country TEXT NOT NULL,
  chain TEXT NOT NULL, query TEXT NOT NULL, tile TEXT NOT NULL, phase TEXT NOT NULL,
  page INTEGER NOT NULL, n INTEGER NOT NULL, next_token INTEGER NOT NULL,
  UNIQUE(run_id, chain, query, tile, page)
);
-- One row per (run, chain, place). place_id, date, verdict, reason and bucket are permanent.
-- The Google-supplied columns below them are blanked DETAIL_DAYS after the run date.
CREATE TABLE IF NOT EXISTS hits (
  run_id TEXT NOT NULL, country TEXT NOT NULL, chain TEXT NOT NULL, place_id TEXT NOT NULL,
  seen_date TEXT NOT NULL, verdict TEXT NOT NULL, reason TEXT, bucket TEXT NOT NULL,
  phase TEXT NOT NULL, first_tile TEXT, first_query TEXT, purged INTEGER NOT NULL DEFAULT 0,
  name TEXT, address TEXT, lat REAL, lon REAL, status TEXT, in_country INTEGER, types TEXT,
  maps_uri TEXT,
  PRIMARY KEY (run_id, chain, place_id)
);
-- The baseline table: this script's own numbers, one row per chain per run.
CREATE TABLE IF NOT EXISTS counts (
  run_id TEXT NOT NULL, country TEXT NOT NULL, chain TEXT NOT NULL, seen_date TEXT NOT NULL,
  counted INTEGER NOT NULL, not_operational INTEGER NOT NULL, review INTEGER NOT NULL,
  rejected INTEGER NOT NULL, nomatch INTEGER NOT NULL, probe_counted INTEGER NOT NULL,
  city_added INTEGER NOT NULL, city_pass INTEGER NOT NULL, capped_leaves INTEGER NOT NULL,
  requests INTEGER NOT NULL, rules_source TEXT, near_pairs INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (run_id, country, chain)
);
-- One row per rectangle searched to the end, with the decision taken about it. A rectangle with
-- a row here is finished and is never searched again in the same run; `split` says whether its
-- quarters were (to be) searched.
CREATE TABLE IF NOT EXISTS tiles (
  run_id TEXT NOT NULL, chain TEXT NOT NULL, query TEXT NOT NULL, tile TEXT NOT NULL,
  total INTEGER NOT NULL, split INTEGER NOT NULL,
  PRIMARY KEY (run_id, chain, query, tile)
);
CREATE INDEX IF NOT EXISTS hits_place ON hits(place_id);
"""

# Columns added after the first real run. SQLite has no "ADD COLUMN IF NOT EXISTS", and the
# database on the owner's machine predates them.
MIGRATIONS = [
    ("hits", "found_by", "TEXT"),            # the search name that FIRST returned the place; never rewritten
    ("counts", "near_pairs", "INTEGER NOT NULL DEFAULT 0"),   # counted listings within ~35 m of another
]


def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    # A region run keeps one count per chain PER COUNTRY, so `counts` is keyed by country too.
    # A database made before region runs has the old two-column key: rebuild the table once.
    info = {r["name"]: r for r in con.execute("PRAGMA table_info(counts)")}
    if not info["country"]["pk"]:
        cols = [c for c in info]
        if "near_pairs" not in cols:
            con.execute("ALTER TABLE counts ADD COLUMN near_pairs INTEGER NOT NULL DEFAULT 0")
            cols.append("near_pairs")
        con.execute("ALTER TABLE counts RENAME TO counts_old")
        con.executescript(SCHEMA)
        con.execute(f"INSERT INTO counts({', '.join(cols)}) SELECT {', '.join(cols)} FROM counts_old")
        con.execute("DROP TABLE counts_old")
    for table, col, decl in MIGRATIONS:
        if col not in {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}:
            con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
    con.commit()
    return con


def near_pairs(con, run_id, chain, country=None):
    """
    name:      near_pairs
    purpose:   Count pairs of counted listings that sit almost on top of each other.
    returns:   int
    other:     The first run counted Zhou Hei Ya twice in Klang: one listing in English and one
               in Chinese at the same address, two place IDs for one shop. Google has no field
               that says so, but two outlets of one chain are not 35 metres apart, so the pair
               count is the cheapest honest warning. It needs coordinates, so it is worked out
               while they are held and stored as a number.
    """
    return con.execute(
        "SELECT COUNT(*) FROM hits a JOIN hits b ON a.run_id=b.run_id AND a.chain=b.chain "
        "AND a.place_id < b.place_id AND a.bucket='counted' AND b.bucket='counted' "
        "AND abs(a.lat-b.lat) < 0.0003 AND abs(a.lon-b.lon) < 0.0003 "
        "WHERE a.run_id=? AND a.chain=? AND (? IS NULL OR (a.country=? AND b.country=?))",
        (run_id, chain, country, country, country)).fetchone()[0]


def purge(con, today=None):
    """
    name:      purge
    purpose:   Blank the Google-supplied detail on hits older than DETAIL_DAYS.
    arguments: con: open database; today: date override for tests
    returns:   number of rows blanked
    effects:   UPDATE on hits. place_id, chain, seen_date, verdict, reason and bucket are kept.
    other:     Runs at the start of every `run`, so a machine that runs the sweep monthly never
               holds detail past the window. After purge a run can still be counted and diffed
               but can no longer be reclassified or listed by name.
    """
    today = today or dt.date.today()
    cutoff = (today - dt.timedelta(days=DETAIL_DAYS)).isoformat()
    cur = con.execute(
        "UPDATE hits SET name=NULL, address=NULL, lat=NULL, lon=NULL, status=NULL, types=NULL, "
        "maps_uri=NULL, purged=1 WHERE purged=0 AND seen_date < ?", (cutoff,))
    con.commit()
    return cur.rowcount


def month_requests(con, now=None):
    """
    name:      month_requests
    purpose:   Count the calls already made in the current billing month.
    returns:   int
    other:     The month is Google's, which turns over at midnight Pacific time, not this
               machine's. In Taipei that is 4 pm (3 pm in summer) on the 1st, so a run on the
               morning of the 1st still belongs to last month's free allowance. `ts` is stored
               in local time, so the Pacific month start is converted to local before comparing.
    """
    from zoneinfo import ZoneInfo
    now = now or dt.datetime.now(ZoneInfo("America/Los_Angeles"))
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone().replace(tzinfo=None)
    return con.execute("SELECT COUNT(*) FROM requests WHERE ts >= ?",
                       (start.isoformat(timespec="seconds"),)).fetchone()[0]


# ---------------------------------------------------------------------------------------------
# The API
# ---------------------------------------------------------------------------------------------

class Budget(Exception):
    pass


def api_key():
    k = os.environ.get("GOOGLE_PLACES_API_KEY", "").strip()
    if k:
        return k
    try:
        k = subprocess.run(["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"],
                           capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        k = ""
    if not k:
        sys.exit("No API key. Store it once with:\n"
                 f"  security add-generic-password -s {KEYCHAIN_SERVICE} -a places -w\n"
                 "(it prompts for the key, so the key never appears in a command or a file),\n"
                 "or export GOOGLE_PLACES_API_KEY for this shell.")
    return k


def http_search(key, body):
    """
    name:      http_search
    purpose:   One Text Search call.
    arguments: key: API key; body: request body dict
    returns:   parsed JSON response
    effects:   one billable HTTPS request
    other:     Retries 429 and 5xx with backoff, and a 400 on a paged request twice (a page token
               can take a moment to become valid). Any other error stops the run: a wrong key or
               a disabled API should fail loudly on the first call, not 2,000 calls later. The
               key travels in a header and is never put in a URL or a message.
    """
    try:
        import certifi
        import ssl
        ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        ctx = None
    data = json.dumps(body).encode("utf-8")
    last = None
    for attempt in range(5):
        req = urllib.request.Request(ENDPOINT, data=data, method="POST", headers={
            "Content-Type": "application/json", "X-Goog-Api-Key": key, "X-Goog-FieldMask": FIELD_MASK})
        try:
            with urllib.request.urlopen(req, timeout=40, context=ctx) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")[:400]
            last = f"HTTP {e.code}: {msg}"
            if e.code in (429, 500, 502, 503, 504) or (e.code == 400 and "pageToken" in body and attempt < 2):
                time.sleep(2 * (attempt + 1))
                continue
            sys.exit(f"Places API refused the request. {last}")
        except (urllib.error.URLError, TimeoutError) as e:
            last = str(e)
            time.sleep(2 * (attempt + 1))
    sys.exit(f"Places API unreachable after retries. {last}")


def split4(rect):
    s, w, n, e = rect
    ms, mw = (s + n) / 2, (w + e) / 2
    return {"sw": [s, w, ms, mw], "se": [s, mw, ms, e], "nw": [ms, w, n, mw], "ne": [ms, mw, n, e]}


class Sweep:
    """
    name:      Sweep
    purpose:   Run one chain's searches for one country and record what comes back.
    other:     `search` is injected so `selftest` can drive the whole thing against a fake API.
               All budget checks happen here, before a call is made, never after.
    """

    def __init__(self, con, run_id, grid, search, max_requests, monthly_cap, pause=0.15, log=print,
                 city_pass=False):
        self.con, self.run_id, self.grid, self.search = con, run_id, grid, search
        self.city_pass = city_pass
        self.targets = targets_of(grid)
        # Grid options for markets full of namesakes: "split_on": "match" keeps a rectangle of
        # dealer or namesake listings (verdict 'review') from being quartered, and
        # "max_calls_per_chain" bounds what one chain can cost.
        self.split_on = ("match",) if grid.get("split_on") == "match" else ("match", "review")
        self.chain_cap = grid.get("max_calls_per_chain")
        # "crowd_min": a starting rectangle that takes in a country the grid does not count
        # (China, for East Asia) is cut into its named parts once this many of a chain's results
        # there lie outside the counted countries. 0 or absent: never.
        self.crowd_min = grid.get("crowd_min", 0)
        self.chain_start = 0
        self.by_country = {}
        self.known = set()
        self.max_requests, self.monthly_cap, self.pause, self.log = max_requests, monthly_cap, pause, log
        self.sent = 0
        self.month = month_requests(con)
        self.today = dt.date.today().isoformat()

    def _call(self, chain, query, tile, phase, rect, page, token):
        """One page, sent and logged. Budget is checked first, so a refused call costs nothing."""
        if self.sent >= self.max_requests:
            raise Budget(f"--max-requests {self.max_requests} reached")
        if self.month >= self.monthly_cap:
            raise Budget(f"--monthly-cap {self.monthly_cap} reached for this calendar month")
        s, w, n, e = rect
        body = {
            "textQuery": query, "pageSize": PAGE_SIZE,
            "languageCode": "zh-CN" if has_han(query) else "en",
            "regionCode": self.grid.get("region_code", self.grid["country"].lower()),
            "locationRestriction": {"rectangle": {
                "low": {"latitude": s, "longitude": w}, "high": {"latitude": n, "longitude": e}}},
        }
        if token:
            body["pageToken"] = token
            time.sleep(1.0)
        resp = self.search(body)
        self.sent += 1
        self.month += 1
        places = resp.get("places", [])
        nxt = resp.get("nextPageToken")
        self.con.execute(
            "INSERT OR REPLACE INTO requests(run_id, ts, country, chain, query, tile, phase, page, n, next_token) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (self.run_id, dt.datetime.now().isoformat(timespec="seconds"), self.grid["country"],
             chain, query, tile, phase, page, len(places), 1 if nxt else 0))
        time.sleep(self.pause)
        return places, nxt, len(places)

    def _tile(self, chain, rules, query, tile, phase, rect, depth, stats, parts=None):
        """
        name:      Sweep._tile
        purpose:   Search one rectangle to the end, decide whether to cut it in four, and recurse.
        effects:   billable requests; rows in requests, hits, tiles
        other:     A full rectangle (60 results) is split only if its LAST page still held a
                   listing of this chain that earlier search names had not already found
                   (self.known): the chain's own listings were still arriving when Google cut
                   the answer off. That one rule covers the cases the first run paid for. A
                   first search of a big chain keeps splitting, because every page is the chain.
                   A second-language search of the same chain stops, because nothing in it is
                   new. A search that Google pads out to 60 with other people's shops never
                   starts, and one with a few of the chain's shops among the padding stops once
                   they stop appearing. The assumption is that Google lists name matches ahead
                   of padding; `run --city-pass` is the audit if that is ever in doubt. That
                   assumption does not hold for a starting rectangle the size of a region, so
                   a full one is cut up whenever it holds any new listing of the chain.
                   A probe area may name `parts`: smaller rectangles to fall back to when the
                   area comes back full, in place of quartering it. A region grid uses this to
                   ask once for a whole sea of islands and only then pay for the pieces.
                   A starting rectangle with parts is also cut up when it is CROWDED: the grid
                   sets `crowd_min` and at least that many of the chain's results there lie
                   outside the counted countries. Google answers a region-sized search with the
                   listings it ranks highest, not with all of them, so a brand's home-country
                   branches can take the whole answer and leave the counted countries out,
                   without the answer ever reaching 60. The crowd is counted for the chain, not
                   the search name, from the listings already on file, so a finished run can be
                   widened later with `run --resume RUN --extend ...` at the cost of the parts
                   alone.
                   A page token cannot be kept and reused, so a rectangle interrupted between
                   pages has no row in `tiles` and is searched again from page 0 on resume.
        """
        row = self.con.execute("SELECT total, split FROM tiles WHERE run_id=? AND chain=? AND query=? AND tile=?",
                               (self.run_id, chain, query, tile)).fetchone()
        if row is not None:
            total, do_split = row["total"], bool(row["split"])
            if not do_split and self._crowded(chain, tile, depth, parts):
                # A finished rectangle that today's rule would have cut up (see --extend).
                do_split = True
                self.con.execute("UPDATE tiles SET split=1 WHERE run_id=? AND chain=? AND query=? AND tile=?",
                                 (self.run_id, chain, query, tile))
                self.con.commit()
        else:
            total, token, fresh_tail, fresh_any = 0, None, False, False
            last_page = RESULT_CAP // PAGE_SIZE - 1
            for page in range(RESULT_CAP // PAGE_SIZE):
                places, token, n = self._call(chain, query, tile, phase, rect, page, token)
                for p in places or []:
                    pid, verdict = self._record(chain, rules, p, query, tile, phase)
                    if pid and verdict in self.split_on and pid not in self.known:
                        fresh_any = True
                        if page == last_page:
                            fresh_tail = True
                total += n
                if not token:
                    break
            # A starting rectangle is judged more strictly than its pieces: if it is full and
            # holds even one new listing of the chain on any page, it is cut up. Over a whole
            # region Google fills the 60 with famous unrelated shops, and the chain's own
            # listings need not be last: the North America run (30 Nov 2026) got a few Xiaomi
            # Stores in Mexico among dozens of US phone shops, none of them on the last page,
            # and stopped there.
            do_split = total >= RESULT_CAP and (fresh_tail or (depth == 0 and fresh_any))
            if not do_split and self._crowded(chain, tile, depth, parts):
                do_split = True
            self.con.execute("INSERT OR REPLACE INTO tiles VALUES (?,?,?,?,?,?)",
                             (self.run_id, chain, query, tile, total, 1 if do_split else 0))
            self.con.commit()
        if do_split:
            if depth >= self.grid.get("max_depth", 7):
                stats["capped_leaves"] += 1
                self.log(f"    ! {tile} still full at max depth; count for {chain} is short here")
                return
            if self.chain_cap and self.sent - self.chain_start >= self.chain_cap:
                # A name that is also an ordinary word ("Lucky Cup", "Wallace") can fill every
                # rectangle of a continent. Stop paying for it: the count is marked short, the
                # rule gets fixed, and the chain is searched again with `run --resume --redo`.
                stats["capped_leaves"] += 1
                if not stats.get("cap_logged"):
                    stats["cap_logged"] = True
                    self.log(f"    ! {chain}: more than {self.chain_cap} calls; splitting stopped, count is short")
                return
            for k, sub in (parts or split4(rect)).items():
                self._tile(chain, rules, query, f"{tile}/{k}", phase, sub, depth + 1, stats)

    def _crowded(self, chain, tile, depth, parts):
        """
        name:      Sweep._crowded
        purpose:   Say whether a starting rectangle's answer for this chain was taken up by
                   listings outside the counted countries, so that its named parts must be asked.
        returns:   bool; always False without `crowd_min` in the grid, below the starting
                   rectangles, or for an area with no named parts.
        other:     Counted over every search name of the chain so far (a listing is filed under
                   the rectangle and name that first returned it), so a second name sees the
                   first one's crowd too. First East Asia run, 1 Dec 2026: 小肥羊 across Japan and
                   Korea returned only branches in China, and none of Japan's restaurants.
        """
        if not self.crowd_min or depth != 0 or not parts:
            return False
        n = self.con.execute("SELECT COUNT(*) FROM hits WHERE run_id=? AND chain=? AND first_tile=? AND bucket='outside'",
                             (self.run_id, chain, tile)).fetchone()[0]
        return n >= self.crowd_min

    def _record(self, chain, rules, p, query, tile, phase):
        pid = p.get("id")
        if not pid:
            return None, None
        name = (p.get("displayName") or {}).get("text", "")
        cc = ""
        for comp in p.get("addressComponents", []):
            if "country" in comp.get("types", []):
                cc = comp.get("shortText", "")
        cc = cc.upper()
        in_country = 1 if cc in self.targets else 0
        if in_country and excluded(self.grid, (p.get("location") or {}).get("latitude"),
                                   (p.get("location") or {}).get("longitude")):
            in_country = 0
        # A listing is filed under its own country when the grid counts that country, and under
        # the grid's id otherwise (bucket 'outside'). It is judged by its own country's rules.
        row_country = cc if in_country else self.grid["country"]
        status = p.get("businessStatus") or ""
        verdict, reason = classify(name, self.by_country.get(cc, rules))
        prev = self.con.execute("SELECT verdict, phase, found_by FROM hits WHERE run_id=? AND chain=? AND place_id=?",
                                (self.run_id, chain, pid)).fetchone()
        rank = {"match": 3, "reject": 4, "review": 2, "nomatch": 1}
        if prev is not None:
            # The same place can come back under the Latin query with an English name and under
            # the Chinese query with a Chinese one. Keep whichever name gives the stronger
            # verdict, so a shop signed only in Chinese is not lost to its English listing.
            if rank[verdict] <= rank[prev["verdict"]]:
                return pid, verdict
        loc = p.get("location") or {}
        self.con.execute(
            "INSERT OR REPLACE INTO hits(run_id, country, chain, place_id, seen_date, verdict, reason, bucket, "
            "phase, first_tile, first_query, name, address, lat, lon, status, in_country, types, maps_uri, "
            "found_by) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            # phase stays the phase that FIRST returned the place: city_added must mean "the
            # country-wide probe never saw it", not "the city pass saw it under a better name".
            (self.run_id, row_country, chain, pid, self.today, verdict, reason,
             bucket_of(verdict, status, in_country), prev["phase"] if prev else phase, tile, query, name,
             p.get("formattedAddress", ""), loc.get("latitude"), loc.get("longitude"), status, in_country,
             ",".join(p.get("types", [])), p.get("googleMapsUri", ""),
             prev["found_by"] if prev else query))
        return pid, verdict

    def chain(self, chain, rules, by_country=None):
        """
        name:      Sweep.chain
        purpose:   Everything for one chain: each search name across the whole grid, the city
                   pass if it was asked for, then the chain's count in each country.
        arguments: rules: what to search; by_country: {country: rules} to judge listings by
                   (from rules_set()); omitted, every country is judged by `rules`.
        returns:   dict of bucket -> number, all countries together
        effects:   billable requests; rows in requests, hits, tiles, counts
        other:     Before each search name, self.known is set to the chain's listings found by
                   the names before it. `found_by` rather than "everything so far" is what makes
                   that stable across an interrupted run: listings the current name had already
                   found before the interruption must still look new to it afterwards, or the
                   resumed search would stop splitting where the first attempt kept going.
        """
        stats = {"capped_leaves": 0}
        before = self.chain_start = self.sent
        self.by_country = by_country or {}

        def sweep(phase, areas):
            for q in rules["queries"]:
                self.known = {r["place_id"] for r in self.con.execute(
                    "SELECT place_id FROM hits WHERE run_id=? AND chain=? AND verdict IN ('match','review') "
                    "AND found_by IS NOT NULL AND found_by<>?", (self.run_id, chain, q))}
                for tname, area in areas.items():
                    rect, parts = (area["rect"], area.get("parts")) if isinstance(area, dict) else (area, None)
                    self._tile(chain, rules, q, f"{phase}:{tname}", phase, rect, 0, stats, parts)

        sweep("probe", self.grid["probe"])
        city_pass = 0
        if self.city_pass and self._n(chain, "counted", "probe") >= self.grid.get("city_pass_min", 5):
            city_pass = 1
            sweep("city", self.grid.get("cities", {}))
        reqs = self.con.execute("SELECT COUNT(*) FROM requests WHERE run_id=? AND chain=?",
                                (self.run_id, chain)).fetchone()[0]
        buckets = ("counted", "not_operational", "review", "rejected", "nomatch")
        total, where = dict.fromkeys(buckets, 0), []
        # One row per country the grid counts, zero included, so that "searched and found nothing"
        # is on record. `requests` is the chain's calls for the whole grid, repeated on each row.
        for cc in self.targets:
            n = {b: self._n(chain, b, country=cc) for b in buckets}
            pairs = near_pairs(self.con, self.run_id, chain, cc)
            self.con.execute(
                "INSERT OR REPLACE INTO counts(run_id, country, chain, seen_date, counted, not_operational, review, "
                "rejected, nomatch, probe_counted, city_added, city_pass, capped_leaves, requests, rules_source, "
                "near_pairs) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (self.run_id, cc, chain, self.today, n["counted"], n["not_operational"],
                 n["review"], n["rejected"], n["nomatch"], self._n(chain, "counted", "probe", cc),
                 self._n(chain, "counted", "city", cc), city_pass, stats["capped_leaves"], reqs,
                 (self.by_country.get(cc) or rules)["source"], pairs))
            for b in buckets:
                total[b] += n[b]
            if n["counted"] or n["review"]:
                where.append(f"{cc} {n['counted']}" + (f"+{n['review']}?" if n["review"] else ""))
        self.con.commit()
        self.log(f"  {chain:<18} counted {total['counted']:>4}  not-op {total['not_operational']:>3}  "
                 f"review {total['review']:>3}  calls {self.sent - before:<4}"
                 + ("  " + "  ".join(where) if len(self.targets) > 1 else ""))
        return total

    def _n(self, chain, bucket, phase=None, country=None):
        return self.con.execute(
            "SELECT COUNT(*) FROM hits WHERE run_id=? AND chain=? AND bucket=? AND (? IS NULL OR phase=?) "
            "AND (? IS NULL OR country=?)",
            (self.run_id, chain, bucket, phase, phase, country, country)).fetchone()[0]


# ---------------------------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------------------------

def load_grid(country):
    p = CONF / f"grid_{country}.json"
    if not p.exists():
        sys.exit(f"No search grid for {country}: expected {p}")
    return json.loads(p.read_text(encoding="utf-8"))


def countries_of(code):
    """`code` as the list of countries it stands for: a region grid's countries, or itself."""
    p = CONF / f"grid_{code}.json"
    return targets_of(json.loads(p.read_text(encoding="utf-8"))) if p.exists() else [code]


def excluded(grid, lat, lon):
    """
    name:      excluded
    purpose:   Name the grid's `exclude` box a point falls in, if any.
    returns:   the box's name, or None
    other:     A box marks ground that Google files under a counted country but that the project
               does not count there. First use, 2 Dec 2026: the Hong Kong-Zhuhai-Macau Bridge port
               island, where shops listed with a Macau address are on the Zhuhai side (owner).
    """
    if lat is None or lon is None:
        return None
    for name, (s, w, n, e) in (grid.get("exclude") or {}).items():
        if s <= lat <= n and w <= lon <= e:
            return name
    return None


def grid_of_run(con, run_id):
    return load_grid(con.execute("SELECT country FROM runs WHERE run_id=?", (run_id,)).fetchone()["country"])


def pick_chains(args, universe):
    if getattr(args, "chains", None):
        ids = [c.strip() for c in args.chains.split(",") if c.strip()]
        bad = [c for c in ids if c not in universe]
        if bad:
            sys.exit(f"Unknown chain id(s): {', '.join(bad)}. `chains` lists them.")
        return ids
    s = getattr(args, "set", None) or "test"
    if s == "test":
        return [c for c in TEST_SET if c in universe]
    if s == "register":
        return [c for c, v in universe.items() if v["set"] == "register"]
    if s == "tracked":
        return [c for c, v in universe.items() if v["set"] in ("register", "us_only")]
    if s == "all":
        return list(universe)
    sys.exit(f"Unknown --set {s}")


def register_rows(country):
    reg = json.loads((ROOT / "register.json").read_text(encoding="utf-8"))
    return {e["chain"]: e for e in reg["entries"] if e.get("market") == country}


def latest_run(con, country, which=-1):
    # A country's runs are its own and any region run that counted it.
    rows = con.execute(
        "SELECT run_id FROM runs r WHERE country=? OR EXISTS (SELECT 1 FROM counts c WHERE c.run_id=r.run_id "
        "AND c.country=?) ORDER BY started_at", (country, country)).fetchall()
    if not rows:
        sys.exit(f"No runs recorded for {country} yet.")
    try:
        return rows[which]["run_id"]
    except IndexError:
        sys.exit(f"Only {len(rows)} run(s) recorded for {country}.")


def cmd_chains(args):
    u = load_chains()
    rows = [(c["id"], c["name"], c["name_zh"], c["category"], c["set"]) for c in u.values()]
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["chain_id", "name", "name_zh", "category", "set"])
            w.writerows(rows)
        print(f"{len(rows)} chains written to {args.csv}")
    else:
        for r in rows:
            print("\t".join(r))
    by = {}
    for r in rows:
        by[r[4]] = by.get(r[4], 0) + 1
    print(f"# {len(rows)} chains: " + ", ".join(f"{k} {v}" for k, v in by.items()), file=sys.stderr)


def cmd_aliases(args):
    u = load_chains()
    grid = json.loads((CONF / f"grid_{args.country}.json").read_text(encoding="utf-8")) \
        if (CONF / f"grid_{args.country}.json").exists() else {"country": args.country}
    ids = pick_chains(args, u) if (args.chains or args.set) else list(u)
    out = []
    for cid in ids:
        r = rules_set(u[cid], grid)[0]
        out.append([cid, u[cid]["name"], u[cid]["name_zh"], r["source"], " | ".join(r["queries"]),
                    " | ".join(r["match"]), " | ".join(r["weak"]), " | ".join(r["reject"]), r["note"]])
    head = ["chain_id", "name", "name_zh", "rules_from", "queries", "match", "weak", "reject", "note"]
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(head)
            w.writerows(out)
        print(f"{len(out)} chains written to {args.csv}")
    else:
        for r in out:
            print(f"{r[0]}  [{r[3]}]\n   search: {r[4]}\n   match:  {r[5]}" +
                  (f"\n   weak:   {r[6]}" if r[6] else "") + (f"\n   reject: {r[7]}" if r[7] else ""))


def estimate(ids, universe, aliases, grid, reg, seen=None):
    """
    name:      estimate
    purpose:   Guess the number of billable calls before any are made.
    returns:   (low, high) calls
    other:     Low assumes one page per probe tile and nothing else. High adds, for chains the
               register already places in the country, extra pages and splitting in
               proportion to the register's count. It is a guess: a chain the register does not
               know about (the interesting case) costs more than its line here; once a chain has
               been counted, its last count is used instead of the register's. --max-requests
               is the real protection, not this number.
    """
    low = high = 0
    for cid in ids:
        r = rules_set(universe[cid], grid)[0]
        q = len(r["queries"])
        base = q * len(grid["probe"])
        low += base
        e = reg.get(cid)
        was = (seen or {}).get(cid)
        if was or (e and e.get("status") == "present"):
            # What the last run actually counted beats the register's number: the register had
            # Mixue Malaysia at 330 when Google listed far more, and the estimate was low to match.
            n = max(was or 0, (e or {}).get("locations") or 0) or 8
            pages = min(3, 1 + n // PAGE_SIZE)
            # Only the first search name splits all the way down (see Sweep._tile), so the tree
            # is costed once: about 2 calls per 20 listings, which is what the first run used.
            high += base * pages + n // 10
        else:
            high += base
    return low, high


def cmd_plan(args):
    u, al, grid = load_chains(), load_aliases(args.country), load_grid(args.country)
    ids = pick_chains(args, u)
    con = db()
    # For a region the register's rows and the last counts are added up across its countries.
    reg, seen = {}, {}
    for cc in targets_of(grid):
        for cid, e in register_rows(cc).items():
            if e.get("status") == "present":
                reg[cid] = {"status": "present", "locations": (reg.get(cid, {}).get("locations") or 0) + (e.get("locations") or 0)}
            else:
                reg.setdefault(cid, e)
        for r in con.execute("SELECT chain, MAX(counted) counted FROM counts WHERE country=? GROUP BY chain", (cc,)):
            seen[r["chain"]] = seen.get(r["chain"], 0) + r["counted"]
    low, high = estimate(ids, u, al, grid, reg, seen)
    used = month_requests(con)
    print(f"{len(ids)} chains, {len(grid['probe'])} probe areas, {len(grid.get('cities', {}))} city areas "
          f"({', '.join(targets_of(grid))})")
    print(f"Estimated calls: {low} to {high}  (already used this month: {used}; free allowance {FREE_PER_MONTH})")
    over = max(0, used + high - FREE_PER_MONTH)
    print(f"Estimated cost at the high end: ${over * PRICE_PER_1000 / 1000:.2f}")
    if args.verbose:
        for cid in ids:
            r = rules_set(u[cid], grid)[0]
            e = reg.get(cid)
            print(f"  {cid:<18} [{r['source']:<8}] {' | '.join(r['queries']):<50} register: "
                  f"{(e['status'] + ' ' + str(e.get('locations') or '')) if e else 'no row'}")


def cmd_run(args):
    u, al, grid = load_chains(), load_aliases(args.country), load_grid(args.country)
    ids = pick_chains(args, u)
    con = db()
    blanked = purge(con)
    if blanked:
        print(f"purge: blanked detail on {blanked} rows older than {DETAIL_DAYS} days")
    if args.resume:
        run_id = args.resume if args.resume != "last" else latest_run(con, args.country)
        row = con.execute("SELECT chains FROM runs WHERE run_id=?", (run_id,)).fetchone()
        if not row:
            sys.exit(f"No such run: {run_id}")
        ids = json.loads(row["chains"])
        for cid in [c.strip() for c in (args.redo or "").split(",") if c.strip()]:
            # Forget what the run found for this chain, but keep its calls in the billing ledger
            # under another name so the month's total stays true.
            n = con.execute("SELECT COUNT(DISTINCT chain) FROM requests WHERE run_id=? AND chain LIKE ?",
                            (run_id, cid + "#%")).fetchone()[0]
            con.execute("UPDATE requests SET chain=? WHERE run_id=? AND chain=?", (f"{cid}#{n + 1}", run_id, cid))
            for table in ("tiles", "hits", "counts"):
                con.execute(f"DELETE FROM {table} WHERE run_id=? AND chain=?", (run_id, cid))
            if cid not in ids:
                ids.append(cid)
                con.execute("UPDATE runs SET chains=? WHERE run_id=?", (json.dumps(ids), run_id))
        extend = [c.strip() for c in (args.extend or "").split(",") if c.strip()]
        if extend == ["crowded"]:
            # Every chain with a starting rectangle that the crowd rule would now cut up.
            cm = grid.get("crowd_min", 0)
            extend = [r["chain"] for r in con.execute(
                "SELECT h.chain FROM hits h JOIN tiles t ON t.run_id=h.run_id AND t.chain=h.chain AND t.tile=h.first_tile "
                "WHERE h.run_id=? AND h.bucket='outside' AND t.tile NOT LIKE '%/%' "
                "GROUP BY h.chain, h.first_tile HAVING COUNT(DISTINCT h.place_id)>=? AND MAX(t.split)=0 "
                "ORDER BY h.chain", (run_id, cm))] if cm else []
            extend = uniq(extend)
        for cid in extend:
            # Walk the chain again. What it already searched is replayed from the ledger for
            # free; only rectangles that today's rules add are sent. Its listings are kept.
            con.execute("DELETE FROM counts WHERE run_id=? AND chain=?", (run_id, cid))
        con.commit()
        done = {r["chain"] for r in con.execute("SELECT chain FROM counts WHERE run_id=?", (run_id,))}
        todo = [c for c in ids if c not in done]
        print(f"Resuming {run_id}: {len(done)} of {len(ids)} chains already complete")
    else:
        run_id = f"{args.country}-{dt.datetime.now().strftime('%Y%m%d-%H%M%S')}"
        sha = hashlib.sha256(json.dumps([al, grid], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
        con.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?)",
                    (run_id, args.country, dt.datetime.now().isoformat(timespec="seconds"), None, "running",
                     json.dumps(ids), sha, args.note or ""))
        con.commit()
        todo = ids
    key = api_key()
    sweep = Sweep(con, run_id, grid, lambda body: http_search(key, body), args.max_requests, args.monthly_cap,
                  city_pass=args.city_pass)
    print(f"run {run_id}: {len(todo)} chains; stops at {args.max_requests} calls "
          f"({sweep.month} already used this month, monthly cap {args.monthly_cap})")
    status = "complete"
    try:
        for cid in todo:
            sweep.chain(cid, *rules_set(u[cid], grid))
    except Budget as b:
        status = "stopped"
        print(f"\nSTOPPED: {b}. Nothing is lost; continue with:  run --country {args.country} --resume {run_id}")
    except KeyboardInterrupt:
        status = "stopped"
        print(f"\nInterrupted. Continue with:  run --country {args.country} --resume {run_id}")
    con.execute("UPDATE runs SET status=?, finished_at=? WHERE run_id=?",
                (status, dt.datetime.now().isoformat(timespec="seconds"), run_id))
    con.commit()
    print(f"\n{status}: {sweep.sent} calls this session, {sweep.month} this month. Next:  report --country {args.country}")


def flag(count_row, reg_row):
    """
    name:      flag
    purpose:   Compare this script's count with the register's row and name the disagreement.
    returns:   a short flag string, '' when there is nothing to look at
    other:     Thresholds are deliberately loose: Google and a company's own number are never
               equal, so only a gap of more than 25% AND more than 2 outlets is called out.
               REGISTER_MISSING is the valuable one: Google shows operating listings for a
               chain the register does not place in this country at all.
    """
    c = count_row["counted"]
    flags = []
    st = reg_row.get("status") if reg_row else None
    n = reg_row.get("locations") if reg_row else None
    if c > 0 and st in (None, "no_evidence", "announced"):
        flags.append("REGISTER_MISSING")
    if c > 0 and st == "exited":
        flags.append("REGISTER_SAYS_EXITED")
    if c == 0 and st == "present":
        flags.append("NOT_FOUND" + ("_SEE_REVIEW" if count_row["review"] else ""))
    if n and c and abs(c - n) > max(2, 0.25 * n):
        if c < n:
            flags.append("BELOW_REGISTER")
        elif not reg_row.get("locations_floor"):      # "700+" is not contradicted by a higher count
            flags.append("ABOVE_REGISTER")
    if count_row["capped_leaves"]:
        flags.append("CAPPED")
    if count_row["city_pass"] and count_row["counted"] and count_row["city_added"] / count_row["counted"] > 0.1:
        flags.append("PROBE_INCOMPLETE")
    if count_row["review"] > max(3, c):
        flags.append("MANY_REVIEW")
    pairs = count_row["near_pairs"]
    if pairs and (c <= 10 or pairs / c > 0.05):
        flags.append("POSSIBLE_DUPLICATES")
    return " ".join(flags)


def cmd_report(args):
    ccs = countries_of(args.country)
    if len(ccs) > 1:                      # a region: one table per country
        base = args.csv
        for cc in ccs:
            args.country = cc
            args.csv = base.replace(".csv", f"_{cc}.csv") if base else None
            cmd_report(args)
            print()
        return
    con = db()
    run_id = args.run or latest_run(con, args.country)
    u, reg = load_chains(), register_rows(args.country)
    rows = con.execute("SELECT * FROM counts WHERE run_id=? AND country=? ORDER BY counted DESC, chain",
                       (run_id, args.country)).fetchall()
    if args.found:
        rows = [r for r in rows if r["counted"] or r["review"] or r["not_operational"] or reg.get(r["chain"])]
    head = ["chain_id", "name", "name_zh", "category", "date", "counted", "not_operational", "review",
            "register_status", "register_count", "register_as_of", "near_pairs", "city_added", "calls", "flags"]
    out = []
    for r in rows:
        c, e = u.get(r["chain"], {}), reg.get(r["chain"])
        out.append([r["chain"], c.get("name", ""), c.get("name_zh", ""), c.get("category", ""), r["seen_date"],
                    r["counted"], r["not_operational"], r["review"], e["status"] if e else "",
                    e.get("locations") if e and e.get("locations") is not None else "",
                    (e.get("locations_as_of") or "") if e else "", r["near_pairs"], r["city_added"],
                    r["requests"], flag(r, e)])
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(head)
            w.writerows(out)
        print(f"{len(out)} chains written to {args.csv}")
    info = con.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
    print(f"{args.country}: run {run_id} ({info['status']}), {len(out)} chains\n")
    print(f"{'chain':<18}{'counted':>8}{'not-op':>7}{'review':>7}{'pairs':>6}{'register':>13}  flags")
    for o in out:
        e = reg.get(o[0])
        regtxt = (str(o[9]) + ("+" if e and e.get("locations_floor") else "") if o[9] != ""
                  else ("Y" if o[8] == "present" else (o[8] or "-")))
        print(f"{o[0]:<18}{o[5]:>8}{o[6]:>7}{o[7]:>7}{o[11]:>6}{regtxt:>13}  {o[14]}")
    print("\npairs = counted listings within about 35 m of another one: usually one shop listed twice.")


def in_rect(lat, lon, rect):
    return lat is not None and rect[0] <= lat <= rect[2] and rect[1] <= lon <= rect[3]


def cmd_list(args):
    con = db()
    run_id = args.run or latest_run(con, args.country)
    grid = grid_of_run(con, run_id)
    rect = None
    if args.area:
        areas = {**{k: (v["rect"] if isinstance(v, dict) else v) for k, v in grid["probe"].items()},
                 **grid.get("cities", {})}
        rect = areas.get(args.area)
        if not rect:
            sys.exit(f"Unknown area {args.area}. Areas: {', '.join(areas)}")
    rows = con.execute("SELECT * FROM hits WHERE run_id=? AND chain=? AND country=? ORDER BY bucket, name",
                       (run_id, args.chain, args.country)).fetchall()
    if rows and all(r["purged"] for r in rows):
        sys.exit(f"Detail for {run_id} was purged after {DETAIL_DAYS} days; only counts and place IDs remain.")
    want = set(args.bucket.split(",")) if args.bucket else {"counted", "not_operational", "review"}
    out = [r for r in rows if r["bucket"] in want and (rect is None or in_rect(r["lat"], r["lon"], rect))]
    head = ["bucket", "name", "address", "status", "matched_on", "maps_uri", "place_id"]
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(head)
            for r in out:
                w.writerow([r["bucket"], r["name"], r["address"], r["status"], r["reason"], r["maps_uri"], r["place_id"]])
        print(f"{len(out)} listings written to {args.csv} (delete it within {DETAIL_DAYS} days)")
    else:
        for r in out:
            print(f"{r['bucket']:<16}{(r['name'] or '')[:44]:<46}{(r['address'] or '')[:70]}")
    tally = {}
    for r in out:
        tally[r["bucket"]] = tally.get(r["bucket"], 0) + 1
    print(f"# {args.chain} in {args.area or args.country}: " + ", ".join(f"{k} {v}" for k, v in sorted(tally.items())),
          file=sys.stderr)


def cmd_reclassify(args):
    """Re-apply the current alias file to a run's stored names. No network, so it is free; it
    only works inside the 30-day window, while the names are still held."""
    con = db()
    run_id = args.run or latest_run(con, args.country)
    u = load_chains()
    changed = 0
    for cc in countries_of(args.country):
        changed += _reclassify(con, run_id, cc, u, args.verbose)
    con.commit()
    print(f"{run_id}: {changed} listings changed bucket. Note: a rule change that needs a NEW search name "
          f"only takes effect on the next run.")


def _reclassify(con, run_id, cc, u, verbose=False):
    """Re-judge one country's listings in a run by that country's current rules. Returns the number changed."""
    al = load_aliases(cc)
    changed = 0
    # Listings inside one of the grid's `exclude` boxes leave the country: they are filed under
    # the grid's own id as 'outside', exactly as a new run would file them.
    grid = grid_of_run(con, run_id)
    for h in con.execute("SELECT chain, place_id, lat, lon, name FROM hits WHERE run_id=? AND country=? AND purged=0",
                         (run_id, cc)).fetchall():
        box = excluded(grid, h["lat"], h["lon"])
        if box:
            changed += 1
            if verbose:
                print(f"  {cc} {h['chain']}: {h['name']}  -> outside ({box})")
            con.execute("UPDATE hits SET country=?, in_country=0, bucket='outside' WHERE run_id=? AND chain=? AND place_id=?",
                        (grid["country"], run_id, h["chain"], h["place_id"]))
    chains = [r["chain"] for r in con.execute("SELECT DISTINCT chain FROM counts WHERE run_id=? AND country=?", (run_id, cc))]
    for cid in chains:
        if cid not in u:
            continue
        rules = rules_for(u[cid], al)
        for h in con.execute("SELECT * FROM hits WHERE run_id=? AND chain=? AND country=? AND purged=0",
                             (run_id, cid, cc)).fetchall():
            v, why = classify(h["name"] or "", rules)
            b = bucket_of(v, h["status"], h["in_country"])
            if b != h["bucket"] or v != h["verdict"]:
                changed += 1
                if verbose:
                    print(f"  {cc} {cid}: {h['name']}  {h['bucket']} -> {b}")
                con.execute("UPDATE hits SET verdict=?, reason=?, bucket=? WHERE run_id=? AND chain=? AND place_id=?",
                            (v, why, b, run_id, cid, h["place_id"]))
        n = {b: con.execute("SELECT COUNT(*) FROM hits WHERE run_id=? AND chain=? AND country=? AND bucket=?",
                            (run_id, cid, cc, b)).fetchone()[0]
             for b in ("counted", "not_operational", "review", "rejected", "nomatch")}
        added = con.execute("SELECT COUNT(*) FROM hits WHERE run_id=? AND chain=? AND country=? AND bucket='counted' "
                            "AND phase='city'", (run_id, cid, cc)).fetchone()[0]
        con.execute("UPDATE counts SET counted=?, not_operational=?, review=?, rejected=?, nomatch=?, city_added=?, "
                    "rules_source=?, near_pairs=? WHERE run_id=? AND chain=? AND country=?",
                    (n["counted"], n["not_operational"], n["review"], n["rejected"], n["nomatch"], added,
                     rules["source"], near_pairs(con, run_id, cid, cc), run_id, cid, cc))
    return changed


def cmd_diff(args):
    ccs = countries_of(args.country)
    if len(ccs) > 1:
        for cc in ccs:
            args.country = cc
            cmd_diff(args)
            print()
        return
    cc = args.country
    con = db()
    a = args.frm or latest_run(con, args.country, -2)
    b = args.to or latest_run(con, args.country, -1)
    u = load_chains()
    print(f"{cc}: {a}  ->  {b}\n{'chain':<18}{'before':>7}{'after':>7}{'opened':>8}{'gone':>6}")
    chains = [r["chain"] for r in con.execute(
        "SELECT DISTINCT chain FROM counts WHERE run_id IN (?,?) AND country=? ORDER BY chain", (a, b, cc))]
    for cid in chains:
        def ids(run):
            return {r["place_id"] for r in con.execute(
                "SELECT place_id FROM hits WHERE run_id=? AND chain=? AND country=? AND bucket='counted'", (run, cid, cc))}
        in_a = con.execute("SELECT 1 FROM counts WHERE run_id=? AND chain=? AND country=?", (a, cid, cc)).fetchone()
        in_b = con.execute("SELECT 1 FROM counts WHERE run_id=? AND chain=? AND country=?", (b, cid, cc)).fetchone()
        if not (in_a and in_b):
            continue                  # a chain searched in only one of the two runs is not a change
        A, B = ids(a), ids(b)
        if A != B or args.all:
            print(f"{cid:<18}{len(A):>7}{len(B):>7}{len(B - A):>8}{len(A - B):>6}  {u.get(cid, {}).get('name', '')}")
            if args.verbose:
                for pid in sorted(B - A):
                    r = con.execute("SELECT name, address FROM hits WHERE run_id=? AND chain=? AND place_id=?", (b, cid, pid)).fetchone()
                    print(f"      + {r['name'] or pid}  {r['address'] or ''}")
                for pid in sorted(A - B):
                    r = con.execute("SELECT name, address, bucket FROM hits WHERE run_id=? AND chain=? AND place_id=?", (a, cid, pid)).fetchone()
                    now = con.execute("SELECT bucket FROM hits WHERE run_id=? AND chain=? AND place_id=?", (b, cid, pid)).fetchone()
                    print(f"      - {r['name'] or pid}  ({'now ' + now['bucket'] if now else 'no longer returned'})")
    print("\n'gone' means not counted in the later run: closed, relisted under a new place ID, or simply not "
          "returned. It is a lead to check, never a closure.")


def cmd_purge(args):
    con = db()
    print(f"blanked detail on {purge(con)} rows older than {DETAIL_DAYS} days")


# ---------------------------------------------------------------------------------------------
# Offline self-test
# ---------------------------------------------------------------------------------------------

def cmd_selftest(args):
    """
    Checks the name rules against hand-picked traps, then drives a whole sweep against a fake
    Places API holding a known set of shops, and checks the script counts exactly that set:
    past the 60 cap, across pages, without the Singapore shops, without the closed one.
    """
    ok = True

    def check(label, got, want):
        nonlocal ok
        good = got == want
        ok = ok and good
        print(f"{'PASS' if good else 'FAIL'}  {label}" + ("" if good else f"   got {got!r}, want {want!r}"))

    u, al = load_chains(), load_aliases("MY")
    R = lambda cid: rules_for(u[cid], al)
    V = lambda cid, name: classify(name, R(cid))[0]
    check("cotti: whole word, not Biscotti", V("cotti", "Biscotti Cafe"), "nomatch")
    check("cotti: Cotti Coffee @ Pavilion", V("cotti", "Cotti Coffee @ Pavilion KL"), "match")
    check("anta: not Santa", V("anta", "Santa Fe Grill"), "nomatch")
    check("anta: Malay prefix passes", V("anta", "Kedai ANTA Sports Mid Valley"), "match")
    check("haidilao: split spelling", V("haidilao", "Hai Di Lao Hot Pot Sunway"), "match")
    check("haidilao: traditional", V("haidilao", "海底撈火鍋"), "match")
    check("toptoy: run together", V("toptoy", "TOPTOY Sunway Pyramid"), "match")
    check("moco: punctuation", V("moco", "MO&Co. Pavilion"), "match")
    check("mixue: Chinese only", V("mixue", "蜜雪冰城 (Bukit Bintang)"), "match")
    check("popmart: roboshop rejected", V("popmart", "POP MART Robo Shop KLCC"), "reject")
    check("ningji vs ningqi", V("ningji", "柠気 NingQi"), "reject")
    check("littlesheep vs happylamb", V("littlesheep", "快乐小羊 Happy Lamb"), "reject")
    check("greentea: generic name", V("greentea", "Green Tea House"), "nomatch")
    check("xiaomi: phone shop is review", V("xiaomi", "Ah Seng Xiaomi Phone Shop"), "review")
    check("xiaomi: brand store counts", V("xiaomi", "Xiaomi Store Mid Valley"), "match")
    check("yuanjiyunjiao: not the skewer chain", V("yuanjiyunjiao", "袁记串串香"), "reject")
    check("bengong: apostrophe", V("bengong", "BenGong's Tea 本宫的茶"), "match")
    check("rbtea: Han beside Latin", V("rbtea", "R&B巡茶 Tea"), "match")
    check("non-outlet: warehouse goes to review", V("mixue", "MIXUE WAREHOUSE MALAYSIA"), "review")
    check("non-outlet: HQ goes to review", V("chagee", "Chagee Malaysia HQ"), "review")
    check("non-outlet: stall in front of a Mixue", V("mixue", "Gerai Depan Mixue"), "review")
    check("non-outlet: ordinary outlet unaffected", V("mixue", "Mixue Kompleks Perniagaan Sena Sentral"), "match")
    check("non-outlet: Pasir Gudang is a town", V("mixue", "MIXUE NSK Pasir Gudang"), "match")
    check("xtep: a makeup studio is not a sports shop", V("xtep", "Xtep Makeup Studio"), "reject")
    check("laoxiangji: Chinese words alone go to review", V("laoxiangji", "老乡鸡饭档"), "review")
    check("laoxiangji: the trading name counts", V("laoxiangji", "Lausanjee 老乡鸡"), "match")
    check("bucket: closed is not counted", bucket_of("match", "CLOSED_TEMPORARILY", 1), "not_operational")
    check("bucket: outside country", bucket_of("match", "OPERATIONAL", 0), "outside")

    # A fake country: 150 Mixue in a Klang Valley cluster (forces splitting well past 60), 40
    # spread across the peninsula, 5 in East Malaysia, 70 in Singapore (inside johor_south, must
    # be dropped and must not starve the Johor results), one temporarily closed, one namesake.
    import random
    rnd = random.Random(7)
    shops = []

    def add(n, lat0, lat1, lon0, lon1, cc, name="MIXUE {}", status="OPERATIONAL"):
        for _ in range(n):
            i = len(shops)
            shops.append({"id": f"P{i:04d}", "name": name.format(i), "lat": rnd.uniform(lat0, lat1),
                          "lon": rnd.uniform(lon0, lon1), "cc": cc, "status": status})
    add(150, 2.95, 3.25, 101.50, 101.80, "MY")
    add(40, 2.0, 6.5, 100.3, 103.4, "MY")
    add(5, 1.45, 6.0, 110.3, 118.0, "MY")
    add(12, 1.48, 1.70, 103.40, 103.95, "MY")
    add(70, 1.25, 1.45, 103.65, 104.00, "SG")
    add(1, 3.10, 3.11, 101.60, 101.61, "MY", status="CLOSED_TEMPORARILY")
    add(1, 3.12, 3.13, 101.62, 101.63, "MY", name="Mixuelicious Bakery {}")
    truth = sum(1 for s in shops if s["cc"] == "MY" and s["status"] == "OPERATIONAL" and s["name"].startswith("MIXUE"))
    calls = {"n": 0}
    tokens = {}

    def fake(body):
        calls["n"] += 1
        r = body["locationRestriction"]["rectangle"]
        if "pageToken" in body:
            pool, start = tokens[body["pageToken"]]
        else:
            # Like the real thing, the Chinese query returns the same places under another name.
            pool = [s for s in shops if r["low"]["latitude"] <= s["lat"] <= r["high"]["latitude"]
                    and r["low"]["longitude"] <= s["lon"] <= r["high"]["longitude"]]
            pool = pool[:RESULT_CAP]
            start = 0
        page = pool[start:start + PAGE_SIZE]
        zh = body["languageCode"] == "zh-CN"
        resp = {"places": [{
            "id": s["id"], "displayName": {"text": ("蜜雪冰城 " + s["id"]) if (zh and s["name"].startswith("MIXUE")) else s["name"]},
            "formattedAddress": "x", "location": {"latitude": s["lat"], "longitude": s["lon"]},
            "businessStatus": s["status"], "types": ["cafe"],
            "addressComponents": [{"shortText": s["cc"], "types": ["country", "political"]}]} for s in page]}
        if start + PAGE_SIZE < len(pool):
            tok = f"T{len(tokens)}"
            tokens[tok] = (pool, start + PAGE_SIZE)
            resp["nextPageToken"] = tok
        return resp

    import tempfile
    global DB_PATH
    real, real_sleep = DB_PATH, time.sleep
    tmp = Path(tempfile.mkdtemp()) / "selftest.sqlite"
    DB_PATH = tmp
    time.sleep = lambda s: None
    try:
        con = db()
        grid = load_grid("MY")
        con.execute("INSERT INTO runs VALUES ('T1','MY','2026-01-01T00:00:00',NULL,'running','[]','','')")
        quiet = lambda *a, **k: None
        # First pass with a tiny budget, to prove a stopped run resumes without recounting.
        sw = Sweep(con, "T1", grid, fake, max_requests=25, monthly_cap=10 ** 9, pause=0, log=quiet)
        stopped = False
        try:
            sw.chain("mixue", R("mixue"))
        except Budget:
            stopped = True
        check("budget: run stops at --max-requests", (stopped, sw.sent), (True, 25))
        sw2 = Sweep(con, "T1", grid, fake, max_requests=10 ** 6, monthly_cap=10 ** 9, pause=0, log=quiet)
        n = sw2.chain("mixue", R("mixue"))
        check(f"sweep: counts every operating Malaysian shop ({truth})", n["counted"], truth)
        check("sweep: temporarily closed kept apart", n["not_operational"], 1)
        outside = con.execute("SELECT COUNT(*) FROM hits WHERE run_id='T1' AND bucket='outside'").fetchone()[0]
        check("sweep: Singapore listings seen and excluded", outside > 0, True)
        row = con.execute("SELECT * FROM counts WHERE run_id='T1'").fetchone()
        check("sweep: nothing left capped", row["capped_leaves"], 0)
        check("sweep: namesake not counted", con.execute(
            "SELECT bucket FROM hits WHERE name LIKE 'Mixuelicious%'").fetchone()["bucket"], "nomatch")
        before = calls["n"]
        Sweep(con, "T1", grid, fake, 10 ** 6, 10 ** 9, pause=0, log=quiet).chain("mixue", R("mixue"))
        check("resume: a finished chain costs no further calls", calls["n"], before)
        latin = con.execute("SELECT COUNT(*) FROM requests WHERE run_id='T1' AND query='Mixue'").fetchone()[0]
        han = con.execute("SELECT COUNT(*) FROM requests WHERE run_id='T1' AND query<>'Mixue'").fetchone()[0]
        check(f"split rule: second-language search does not re-split known ground ({han} vs {latin} calls)",
              han <= 3 * len(grid["probe"]), True)
        con.execute("INSERT INTO runs VALUES ('T3','MY','2026-01-01T00:00:00',NULL,'running','[]','','')")
        sw3 = Sweep(con, "T3", grid, fake, 10 ** 6, 10 ** 9, pause=0, log=quiet)
        n3 = sw3.chain("happylamb", R("happylamb"))
        check(f"split rule: a rectangle full of other shops is not split ({sw3.sent} calls)",
              (n3["counted"], sw3.sent <= 3 * len(grid["probe"]) * len(R("happylamb")["queries"])), (0, True))
        con.execute("INSERT INTO runs VALUES ('T4','MY','2026-01-01T00:00:00',NULL,'running','[]','','')")
        sw4 = Sweep(con, "T4", grid, fake, 10 ** 6, 10 ** 9, pause=0, log=quiet, city_pass=True)
        n4 = sw4.chain("mixue", R("mixue"))
        check("city pass: optional, and finds nothing the probe missed here", n4["counted"], truth)
        twin = dict(shops[0], id="PTWIN")
        shops.append(twin)
        con.execute("INSERT INTO runs VALUES ('T5','MY','2026-01-01T00:00:00',NULL,'running','[]','','')")
        Sweep(con, "T5", grid, fake, 10 ** 6, 10 ** 9, pause=0, log=quiet).chain("mixue", R("mixue"))
        check("near pairs: one shop listed twice is noticed",
              con.execute("SELECT near_pairs FROM counts WHERE run_id='T5'").fetchone()[0] >= 1, True)
        shops.remove(twin)
        # A region grid: one large rectangle with named parts, two countries counted at once.
        region = {"country": "RG", "countries": ["MY", "SG"], "max_depth": 9, "probe": {"all": {
            "rect": [0.5, 99.0, 7.5, 119.5],
            "parts": {"west": [1.0, 99.0, 7.0, 104.6], "east": [0.85, 109.5, 7.4, 119.3]}}}}
        con.execute("INSERT INTO runs VALUES ('T6','RG','2026-01-01T00:00:00',NULL,'running','[]','','')")
        Sweep(con, "T6", region, fake, 10 ** 6, 10 ** 9, pause=0, log=quiet).chain("mixue", R("mixue"))
        per = {r["country"]: r["counted"] for r in con.execute("SELECT country, counted FROM counts WHERE run_id='T6'")}
        check("region: each country gets its own count", per, {"MY": truth, "SG": 70})
        check("region: a full rectangle falls back to its named parts", con.execute(
            "SELECT COUNT(*) FROM tiles WHERE run_id='T6' AND tile IN ('probe:all/west','probe:all/east')").fetchone()[0] > 0, True)
        check("region: latest run for a country finds the region run", latest_run(con, "SG"), "T6")
        con.execute("INSERT INTO runs VALUES ('T7','RG','2026-01-02T00:00:00',NULL,'running','[]','','')")
        strict = dict(R("mixue"), match=["no such name"], weak=[])
        Sweep(con, "T7", region, fake, 10 ** 6, 10 ** 9, pause=0, log=quiet).chain(
            "mixue", R("mixue"), {"MY": R("mixue"), "SG": strict})
        per = {r["country"]: r["counted"] for r in con.execute("SELECT country, counted FROM counts WHERE run_id='T7'")}
        check("region: a listing is judged by its own country's rules", per, {"MY": truth, "SG": 0})
        # Per-chain cap and --redo's building blocks: a capped chain is marked short, not lost.
        capped = dict(region, country="RC", max_calls_per_chain=8)
        con.execute("INSERT INTO runs VALUES ('T8','RC','2026-01-03T00:00:00',NULL,'running','[]','','')")
        sw8 = Sweep(con, "T8", capped, fake, 10 ** 6, 10 ** 9, pause=0, log=quiet)
        sw8.chain("mixue", R("mixue"))
        row8 = con.execute("SELECT SUM(counted) c, MAX(capped_leaves) k FROM counts WHERE run_id='T8'").fetchone()
        check("chain cap: splitting stops and the count is marked short",
              (sw8.sent < 40, row8["k"] > 0, row8["c"] < truth + 70), (True, True, True))
        only_match = dict(region, country="RM", split_on="match")
        con.execute("INSERT INTO runs VALUES ('T9','RM','2026-01-04T00:00:00',NULL,'running','[]','','')")
        weak_only = dict(R("mixue"), match=["no such name"], weak=["mixue"])
        sw9 = Sweep(con, "T9", only_match, fake, 10 ** 6, 10 ** 9, pause=0, log=quiet)
        sw9.chain("mixue", weak_only)
        check("split_on match: a rectangle of review-only listings is not quartered", sw9.sent <= 6, True)
        # Crowding: Singapore is not counted here and holds 70 shops; the starting rectangle is
        # never full for a second chain with few shops, yet its parts must still be asked.
        for i, (la, lo, cc) in enumerate([(1.30 + k * 0.002, 103.80 + k * 0.002, "SG") for k in range(12)]
                                         + [(3.1, 101.6, "MY"), (5.4, 100.3, "MY")]):
            shops.append({"id": f"Q{i:03d}", "name": f"Crowd Tea {i}", "lat": la, "lon": lo, "cc": cc, "status": "OPERATIONAL"})
        crowd_rules = dict(R("mixue"), queries=["Crowd Tea"], match=["crowd tea"], weak=[], reject=[])
        only = [s for s in shops if s["name"].startswith("Crowd Tea")]
        def fake_crowd(body, _all=shops):
            keep, shops[:] = list(shops), only
            try:
                return fake(body)
            finally:
                shops[:] = keep
        my_only = dict(region, country="RX", countries=["MY"])
        con.execute("INSERT INTO runs VALUES ('T10','RX','2026-01-05T00:00:00',NULL,'running','[]','','')")
        sw10 = Sweep(con, "T10", my_only, fake_crowd, 10 ** 6, 10 ** 9, pause=0, log=quiet)
        sw10.chain("crowdtea", crowd_rules)
        check("crowding: without crowd_min a short answer is taken as it is",
              (sw10.sent, con.execute("SELECT counted FROM counts WHERE run_id='T10'").fetchone()[0]), (1, 2))
        # The same finished run, walked again under a grid that now has crowd_min: only the parts are paid for.
        con.execute("DELETE FROM counts WHERE run_id='T10'")
        sw11 = Sweep(con, "T10", dict(my_only, crowd_min=10), fake_crowd, 10 ** 6, 10 ** 9, pause=0, log=quiet)
        sw11.chain("crowdtea", crowd_rules)
        check("crowding: a crowded starting rectangle is extended to its parts, and only they are paid for",
              (sw11.sent, con.execute("SELECT COUNT(*) FROM tiles WHERE run_id='T10' AND tile LIKE 'probe:all/%'").fetchone()[0],
               con.execute("SELECT counted FROM counts WHERE run_id='T10'").fetchone()[0]), (2, 2, 2))
        shops[:] = [s for s in shops if not s["name"].startswith("Crowd Tea")]
        check("exclude box: a point inside is found, one outside is not",
              (excluded({"exclude": {"port": [1.0, 2.0, 3.0, 4.0]}}, 2.0, 3.0),
               excluded({"exclude": {"port": [1.0, 2.0, 3.0, 4.0]}}, 5.0, 3.0)), ("port", None))
        shops.append({"id": "X001", "name": "MIXUE Port", "lat": 3.105, "lon": 101.605, "cc": "MY", "status": "OPERATIONAL"})
        boxed = dict(region, country="RX2", exclude={"port": [3.10, 101.60, 3.11, 101.61]})
        con.execute("INSERT INTO runs VALUES ('T12','RX2','2026-01-06T00:00:00',NULL,'running','[]','','')")
        Sweep(con, "T12", boxed, fake, 10 ** 6, 10 ** 9, pause=0, log=quiet).chain("mixue", R("mixue"))
        check("exclude box: a listing inside it is not counted for the country",
              con.execute("SELECT bucket FROM hits WHERE run_id='T12' AND place_id='X001'").fetchone()[0], "outside")
        shops[:] = [s for s in shops if s["id"] != "X001"]
        check("monthly cap is enforced before a call", _cap_blocks(con, grid, fake, R("mixue")), True)
        blanked = purge(con, today=dt.date.today() + dt.timedelta(days=DETAIL_DAYS + 1))
        left = con.execute("SELECT COUNT(*) FROM hits WHERE name IS NOT NULL OR lat IS NOT NULL").fetchone()[0]
        kept = con.execute("SELECT COUNT(*) FROM hits WHERE run_id='T1' AND bucket='counted'").fetchone()[0]
        check("purge: detail blanked, place IDs and verdicts kept", (blanked > 0, left, kept), (True, 0, truth))
        print(f"\n(fake sweep used {calls['n']} calls for {truth} shops)")
    finally:
        DB_PATH, time.sleep = real, real_sleep
        try:
            tmp.unlink()
        except OSError:
            pass
    print("\nALL PASS" if ok else "\nFAILURES ABOVE")
    sys.exit(0 if ok else 1)


def _cap_blocks(con, grid, fake, rules):
    con.execute("INSERT INTO runs VALUES ('T2','MY','2026-01-01T00:00:00',NULL,'running','[]','','')")
    sw = Sweep(con, "T2", grid, fake, max_requests=10 ** 6, monthly_cap=0, pause=0, log=lambda *a, **k: None)
    try:
        sw.chain("mixue", rules)
    except Budget:
        return sw.sent == 0
    return False


def main():
    ap = argparse.ArgumentParser(description="Count chain outlets in one country from the Google Places API.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, chains=True):
        p.add_argument("--country", default="MY")
        if chains:
            p.add_argument("--chains", help="comma-separated chain ids")
            p.add_argument("--set", choices=["test", "register", "tracked", "all"],
                           help="test = the 20-chain first batch; register = chains with register metadata; "
                                "tracked = register + US-only chains; all = tracked + internal watchlist")

    p = sub.add_parser("chains"); p.add_argument("--csv"); p.set_defaults(fn=cmd_chains)
    p = sub.add_parser("aliases"); common(p); p.add_argument("--csv"); p.set_defaults(fn=cmd_aliases)
    p = sub.add_parser("plan"); common(p); p.add_argument("-v", "--verbose", action="store_true"); p.set_defaults(fn=cmd_plan)
    p = sub.add_parser("run"); common(p)
    p.add_argument("--max-requests", type=int, default=600, help="hard stop for this invocation (default 600)")
    p.add_argument("--monthly-cap", type=int, default=4500,
                   help="hard stop on calls in the calendar month, all runs together (default 4500, under the free 5,000)")
    p.add_argument("--resume", help="run id to continue, or 'last'")
    p.add_argument("--redo", help="with --resume: chain ids to search again from scratch (after a name-rule fix)")
    p.add_argument("--extend", help="with --resume: chain ids (or the word 'crowded') to walk again, keeping "
                                    "what was found and paying only for rectangles today's rules add")
    p.add_argument("--city-pass", action="store_true",
                   help="also search each city area for chains with 5+ outlets; an audit of the probe, "
                        "roughly doubles the calls (the first run found it added 0.3%%)")
    p.add_argument("--note")
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("report"); common(p, False); p.add_argument("--run"); p.add_argument("--csv")
    p.add_argument("--found", action="store_true", help="only chains with a listing or a register row")
    p.set_defaults(fn=cmd_report)
    p = sub.add_parser("list"); common(p, False); p.add_argument("--chain", required=True); p.add_argument("--run")
    p.add_argument("--area"); p.add_argument("--bucket", help="comma-separated; default counted,not_operational,review")
    p.add_argument("--csv"); p.set_defaults(fn=cmd_list)
    p = sub.add_parser("reclassify"); common(p, False); p.add_argument("--run")
    p.add_argument("-v", "--verbose", action="store_true"); p.set_defaults(fn=cmd_reclassify)
    p = sub.add_parser("diff"); common(p, False); p.add_argument("--from", dest="frm"); p.add_argument("--to")
    p.add_argument("--all", action="store_true"); p.add_argument("-v", "--verbose", action="store_true"); p.set_defaults(fn=cmd_diff)
    p = sub.add_parser("purge"); p.set_defaults(fn=cmd_purge)
    p = sub.add_parser("hant"); p.set_defaults(fn=cmd_hant)
    p = sub.add_parser("selftest"); p.set_defaults(fn=cmd_selftest)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
