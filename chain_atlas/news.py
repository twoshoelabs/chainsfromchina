"""
The news ledger — dated reports ABOUT the tracked chains and about this project, accumulated over time.

Four streams, one ledger, because they share a shape (who published what, when, about which chain)
and differ only in who may see them:

  chain     News relevant to an individual chain that is NOT a new-outlet announcement: a special
            offering, a collaboration, a themed store, a promotion, a brand move at its US stores.
            Also a chain's announced ENTRY into the US (topic 'entry'), which may be about a brand
            that is not tracked yet. For general users. Public by default.
  filing    A quarterly / interim / annual report, results release or earnings call (English or
            Chinese) INSOFAR AS IT MENTIONS THE US. Each item carries `us`: our summary of what the
            document says about the chain's US presence, plans and operations. Pro only, always.
  china     A source published INSIDE CHINA that says something about a chain's US expansion plans
            or status: a primary source (company announcement, exchange notice, the brand's official
            account), a media article (trade or business press), or a self-published piece (a
            creator or commentary account; kept for reference, its figures treated as claims). Each item carries `us`: our
            summary of what it says about the US. Pro only, always. A periodic report stays a
            `filing` whatever its language.
  mention   A news story that quotes or references chainsfromchina.com. Public by default.

One more store opening is deliberately out of scope here: an opening is a census fact (sightings /
events), not a news item. A brand announcing that it is coming to the US at all is news ('entry').

WHO AN ITEM IS ABOUT. `chains` lists tracked chain ids. A brand with no record yet (an announced
entrant on a watchlist) goes in `brands` instead, as {"name": ..., "name_zh": ...}; only an 'entry'
chain item or a china item may rely on `brands` alone.

A CHINESE-LANGUAGE REPORT may be posted on the site when it is about a particular chain's US
business and recent (owner ruling, 1 Dec 2026): file it as a public `chain` item with our English
`summary`, `summary_zh`, and `title_en`, our English rendering of the headline. The `china` stream
remains the Pro home for China-side material that is not posted.

WHAT IS STORED. Citation metadata plus OUR OWN summary. Never the article text: that is copyrighted
and belongs, if kept at all, in the git-ignored source library (`sources.py`); an item may point at
it through `source_id`. A `quote` is optional, short, and attributed by the citation itself.

THE GATE. Two independent switches decide what reaches the public site:
  tier    'public' or 'pro'. A filing or china item is always 'pro'. A chain item may be marked 'pro'
          when the owner wants it kept as intelligence rather than shown.
  status  'published', 'held', 'reference' or 'rejected'. Anything a routine finds, and anything not
          yet looked at by the owner, is 'held'. 'reference' is kept for internal reference and
          awareness and is never shown at any tier. Only 'published' items are ever exported.

WHAT THE SITE POSTS (owner rulings, 30 Nov 2026). Only news about particular chains: a general piece
about China chains in the US as a group (topic 'landscape') is kept for internal reference and can
never be public. And only recent news: the public file carries chain items from the last
PUBLIC_WINDOW_DAYS days, counted in New York time, so an item drops off the site on its own.
`export()` writes ONLY public + published items, field by field from an allowlist, so a Pro summary
cannot leak into map/data even if the item shape grows. Pro items ride the tier export instead.

WHERE IT LIVES. Two files, split by tier, because the repository is public on GitHub:
  manual/news.json   public-tier items (committed). Held public items wait here too.
  pro/news.json      Pro-tier items (git-ignored, on this machine only): filings' and China-side
                     sources' US read-outs, and chain items kept as intelligence. A Pro item in the committed file is an error.
`load()` reads both as one ledger and `save()` files each item by its tier, so callers never choose.

`python -m chain_atlas news [--chain X] [--stream S] [--held]`, `news validate`,
`news publish|hold|reject <id>`.
"""
import hashlib
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

_ROOT = Path(__file__).resolve().parents[1]
NEWS_PATH = _ROOT / "manual" / "news.json"       # public-tier items, committed
PRO_PATH = _ROOT / "pro" / "news.json"           # Pro-tier items, git-ignored (never on GitHub)

STREAMS = ("chain", "filing", "china", "mention")
TIERS = ("public", "pro")
STATUSES = ("published", "held", "reference", "rejected")
# What a chain item is about. 'expansion' covers plans and strategy of a chain already in the US,
# not individual openings. 'entry' is a brand announcing that it is coming to the US.
# 'landscape' is a general piece about China chains in the US as a group; it is never public.
TOPICS = ("offering", "collaboration", "theme", "promotion", "brand", "operations", "expansion",
          "entry", "legal", "landscape", "other")
PUBLIC_WINDOW_DAYS = 31    # the site posts only the most recent month of chain news
# Where a china item comes from: the company itself, the edited press, or a self-published piece
# (a creator or commentary account on a publishing platform). Self-published pieces are kept for
# retrieval and reference; their figures are claims, not checked reporting.
SOURCE_KINDS = ("primary", "media", "self_published")
DOC_TYPES = ("quarterly", "interim", "annual", "call", "prospectus", "other")
MENTION_HOW = ("quoted", "cited", "linked", "data_used")
LANGS = ("en", "zh")

_DATE = re.compile(r"^\d{4}-\d{2}(-\d{2})?$")
SUMMARY_MAX = 600          # a summary is a pointer to the report, not a substitute for it
QUOTE_MAX_WORDS = 15

# The only fields a public item may carry into map/data. Everything else stays behind.
PUBLIC_FIELDS = ("id", "stream", "chains", "brands", "date", "publisher", "author", "title", "title_en",
                 "url", "lang", "topic", "summary", "summary_zh", "how", "quote")
PRO_FIELDS = PUBLIC_FIELDS + ("tier", "doc_type", "period", "source_kind", "us", "us_relevant", "note",
                              "source_id")


def item_id(item: dict) -> str:
    """A stable id from the citation: the URL when there is one, else publisher|date|title."""
    key = (item.get("url") or "").strip() or "|".join(
        str(item.get(k) or "").strip().lower() for k in ("publisher", "date", "title"))
    return "news_" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


def _read(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"items": []}


def _write(d: dict, p: Path) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def _newest_first(items: list) -> list:
    return sorted(items, key=lambda x: (str(x.get("date")), str(x.get("id"))), reverse=True)


def load(path: Path | None = None) -> dict:
    """
    name:      load
    purpose:   Read the ledger.
    arguments: path — one explicit file (tests); omitted, the real ledger
    returns:   {"items": [...], ...}. With no path, the committed public file and the git-ignored
               Pro file are merged into one list, newest first.
    """
    if path is not None:
        return _read(Path(path))
    d = _read(NEWS_PATH)
    d["items"] = _newest_first(list(d.get("items", [])) + list(_read(PRO_PATH).get("items", [])))
    return d


def save(d: dict, path: Path | None = None) -> None:
    """
    name:      save
    purpose:   Write the ledger.
    arguments: d — the ledger; path — one explicit file (tests); omitted, the real ledger
    effects:   With no path, files each item by tier: public-tier items to manual/news.json
               (committed), Pro-tier items to pro/news.json (git-ignored).
    """
    if path is not None:
        _write(d, Path(path))
        return
    items = d.get("items", [])
    pub = dict(d, items=[x for x in items if x.get("tier") != "pro"])
    _write(pub, NEWS_PATH)
    _write({"_readme": ["Pro-tier news items. Git-ignored: this file exists on this machine only "
                        "and is never committed. Rules: chain_atlas/news.py."],
            "items": [x for x in items if x.get("tier") == "pro"]}, PRO_PATH)


def misfiled() -> list:
    """Pro-tier items sitting in the committed file (they would be readable on GitHub)."""
    return [f"{x.get('id')} {str(x.get('title') or '')[:40]!r}: a Pro item is in manual/news.json, "
            "which is committed to the public repository (it belongs in pro/news.json)"
            for x in _read(NEWS_PATH).get("items", []) if x.get("tier") == "pro"]


def known_chains() -> set:
    """Every chain_id an item may name: the register's chains plus the collected/blocked adapters."""
    ids = set(json.loads((_ROOT / "register.json").read_text(encoding="utf-8")).get("chains", {}))
    try:
        from .adapters import REGISTRY
        ids |= {a.chain_id for a in REGISTRY if getattr(a, "chain_id", None)}
    except Exception:                                            # noqa: BLE001
        pass
    return ids


def validate(d: dict | None = None, chains: set | None = None) -> list:
    """
    name:      validate
    purpose:   Check every item against the ledger's rules.
    arguments: d — the loaded ledger (defaults to manual/news.json); chains — the known chain ids
               (defaults to known_chains(); injectable for tests)
    returns:   a list of problem strings, empty when clean
    other:     The rules that matter most are the gate rules: a filing or china item is Pro and says
               what the source says about the US; a public chain item is about the chain's US
               business.
    """
    errs = misfiled() if d is None else []
    d = d if d is not None else load()
    chains = chains if chains is not None else known_chains()
    seen = set()
    for i, it in enumerate(d.get("items", [])):
        at = f"items[{i}] {str(it.get('title') or '')[:40]!r}"
        iid = it.get("id")
        if not iid:
            errs.append(f"{at}: missing id")
        elif iid in seen:
            errs.append(f"{at}: duplicate id {iid}")
        seen.add(iid)
        if it.get("stream") not in STREAMS:
            errs.append(f"{at}: stream must be one of {STREAMS}")
            continue
        if it.get("tier") not in TIERS:
            errs.append(f"{at}: tier must be one of {TIERS}")
        if it.get("status") not in STATUSES:
            errs.append(f"{at}: status must be one of {STATUSES}")
        for k in ("date", "publisher", "title", "summary", "added"):
            if not str(it.get(k) or "").strip():
                errs.append(f"{at}: missing {k}")
        for k in ("date", "added"):
            if it.get(k) and not _DATE.match(str(it[k])):
                errs.append(f"{at}: {k} must be YYYY-MM-DD or YYYY-MM")
        if it.get("lang") not in LANGS:
            errs.append(f"{at}: lang must be one of {LANGS}")
        for k in ("summary", "summary_zh"):
            if len(it.get(k) or "") > SUMMARY_MAX:
                errs.append(f"{at}: {k} over {SUMMARY_MAX} characters")
        # A Chinese-language report may be posted on the site (owner, 1 Dec 2026), but the English
        # site must not show a headline its readers cannot read: `title_en` is our own English
        # rendering, shown there in place of the published title.
        if it.get("tier") == "public" and it.get("lang") == "zh" and not str(it.get("title_en") or "").strip():
            errs.append(f"{at}: a public Chinese-language item needs title_en (our English rendering)")
        if it.get("quote") and len(str(it["quote"]).split()) > QUOTE_MAX_WORDS:
            errs.append(f"{at}: quote over {QUOTE_MAX_WORDS} words")
        cs = it.get("chains") or []
        if not isinstance(cs, list):
            errs.append(f"{at}: chains must be a list")
            cs = []
        for c in cs:
            if c not in chains:
                errs.append(f"{at}: unknown chain {c!r}")

        bs = it.get("brands") or []
        if not isinstance(bs, list) or any(
                not isinstance(b, dict) or not str(b.get("name") or "").strip()
                or set(b) - {"name", "name_zh"} for b in bs):
            errs.append(f"{at}: brands must be a list of {{name, name_zh}} with a name")
            bs = []

        s = it["stream"]
        # An untracked brand may stand in for a chain id only where the item is about a brand that
        # is not in the US yet: an entry announcement, or a China-side source.
        by_brand = bool(bs) and (s == "china" or (s == "chain" and it.get("topic") == "entry"))
        if bs and not by_brand:
            errs.append(f"{at}: brands is for an 'entry' chain item or a china item")
        if s in ("chain", "filing", "china") and not cs and not by_brand:
            errs.append(f"{at}: a {s} item names at least one chain")
        if s == "chain":
            if it.get("topic") not in TOPICS:
                errs.append(f"{at}: topic must be one of {TOPICS}")
            if not isinstance(it.get("us_relevant"), bool):
                errs.append(f"{at}: us_relevant must be true or false")
            if it.get("topic") == "landscape" and it.get("tier") == "public":
                errs.append(f"{at}: a general 'landscape' piece is internal reference, never public "
                            "(set tier to 'pro')")
            elif isinstance(it.get("us_relevant"), bool) and it.get("tier") == "public" and not it["us_relevant"]:
                errs.append(f"{at}: a public chain item must be about the chain's US business "
                            "(set tier to 'pro' to keep it as context)")
        elif s == "filing":
            if it.get("tier") != "pro":
                errs.append(f"{at}: a filing item is always tier 'pro'")
            if it.get("doc_type") not in DOC_TYPES:
                errs.append(f"{at}: doc_type must be one of {DOC_TYPES}")
            if not str(it.get("period") or "").strip():
                errs.append(f"{at}: a filing item names its period")
            if not str(it.get("us") or "").strip():
                errs.append(f"{at}: a filing item says what the document says about the US")
        elif s == "china":
            if it.get("tier") != "pro":
                errs.append(f"{at}: a china item is always tier 'pro'")
            if it.get("source_kind") not in SOURCE_KINDS:
                errs.append(f"{at}: source_kind must be one of {SOURCE_KINDS}")
            if not str(it.get("us") or "").strip():
                errs.append(f"{at}: a china item says what the source says about the US")
        elif s == "mention":
            if it.get("how") not in MENTION_HOW:
                errs.append(f"{at}: how must be one of {MENTION_HOW}")
            if not str(it.get("url") or "").strip():
                errs.append(f"{at}: a mention carries the URL of the story")
    return errs


def add(item: dict, path: Path | None = None, chains: set | None = None) -> dict:
    """
    name:      add
    purpose:   Append one item to the ledger, or replace the item with the same id.
    arguments: item — the item without an id (one is derived); path, chains — for tests
    returns:   the stored item
    effects:   Rewrites manual/news.json. Raises ValueError if the item breaks a rule.
    other:     Same citation in, same id out, so re-adding a report updates it instead of
               duplicating it.
    """
    d = load(path)
    it = dict(item)
    it["id"] = item_id(it)
    items = [x for x in d.get("items", []) if x.get("id") != it["id"]]
    errs = validate({"items": [it]}, chains=chains)
    if errs:
        raise ValueError("invalid news item: " + "; ".join(errs))
    items.append(it)
    d["items"] = _newest_first(items)
    save(d, path)
    return it


def set_status(iid: str, status: str, path: Path | None = None) -> dict:
    """
    name:      set_status
    purpose:   Move one item through the approval gate.
    arguments: iid — the item id; status — 'published', 'held', 'reference' or 'rejected'
    returns:   the updated item
    effects:   Rewrites the ledger. Raises ValueError for an unknown id or status.
    other:     'published' on a public-tier item puts it on the site at the next export.
    """
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    d = load(path)
    for it in d.get("items", []):
        if it.get("id") == iid:
            it["status"] = status
            save(d, path)
            return it
    raise ValueError(f"no news item with id {iid!r}")


def _slim(it: dict, fields) -> dict:
    return {k: it[k] for k in fields if it.get(k) not in (None, "", [])}


def select(d: dict | None = None, tier: str = "public", chain: str | None = None,
           stream: str | None = None) -> list:
    """
    name:      select
    purpose:   The published items a tier may see, newest first.
    arguments: d — the ledger; tier — 'public' or 'pro'; chain, stream — optional filters
    returns:   a list of items reduced to that tier's allowlisted fields
    other:     'public' returns public items only. 'pro' returns public and Pro items. Held and
               rejected items are never returned at any tier.
    """
    if tier not in TIERS:
        raise ValueError(f"tier must be one of {TIERS}")
    d = d if d is not None else load()
    out = []
    for it in d.get("items", []):
        if it.get("status") != "published":
            continue
        if tier == "public" and it.get("tier") != "public":
            continue
        if chain and chain not in (it.get("chains") or []):
            continue
        if stream and it.get("stream") != stream:
            continue
        out.append(_slim(it, PUBLIC_FIELDS if tier == "public" else PRO_FIELDS))
    out.sort(key=lambda x: str(x.get("date")), reverse=True)
    return out


def chain_names(ids, out_dir: Path) -> dict:
    """
    name:      chain_names
    purpose:   Display names for the chains the exported items mention, so the landing-page feed
               needs no second, larger data file.
    arguments: ids — chain ids; out_dir — map/data (its stores.json says which chains have a page)
    returns:   {chain_id: {"name", "name_zh", "page"}}; `page` is true when the chain has US stores
               and therefore a /chain/<id>/ page to link to
    """
    with_page = {}
    try:
        meta = json.loads((Path(out_dir) / "stores.json").read_text(encoding="utf-8")).get("meta", {})
        with_page = dict(meta.get("chains") or {})
        with_page.update({b["chain_id"]: b for b in meta.get("blocked") or [] if b.get("chain_id")})
    except (OSError, ValueError):
        pass
    try:
        reg = json.loads((_ROOT / "register.json").read_text(encoding="utf-8")).get("chains", {})
    except (OSError, ValueError):
        reg = {}
    out = {}
    for c in sorted(set(ids)):
        info = with_page.get(c) or reg.get(c) or {}
        out[c] = {"name": info.get("name") or c, "name_zh": info.get("name_zh") or None,
                  "page": c in with_page}
    return out


def ny_today() -> str:
    """Today's date in New York, YYYY-MM-DD (every date on the site is New York time)."""
    return datetime.now(ZoneInfo("America/New_York")).date().isoformat()


def in_public_window(item: dict, today: str | None = None) -> bool:
    """
    name:      in_public_window
    purpose:   Whether a chain item is recent enough for the site.
    arguments: item — a ledger item; today — YYYY-MM-DD (defaults to today in New York)
    returns:   True for a chain item dated within PUBLIC_WINDOW_DAYS of today, and for every item of
               another stream (a press mention of this site does not age out)
    other:     A month-only date counts as the last day of that month.
    """
    if item.get("stream") != "chain":
        return True
    day = datetime.strptime(today or ny_today(), "%Y-%m-%d").date()
    cutoff = (day - timedelta(days=PUBLIC_WINDOW_DAYS)).isoformat()
    date = str(item.get("date") or "")
    return (date if len(date) > 7 else date + "-31") >= cutoff


def export(out_dir: Path, d: dict | None = None, today: str | None = None) -> dict:
    """
    name:      export
    purpose:   Write the public news file the site reads.
    arguments: out_dir — map/data; d — the ledger (defaults to manual/news.json); today — the
               New York date the one-month window is counted from (defaults to today)
    returns:   {"items": n, "chain": n, "entry": n, "mention": n} ('entry' is part of 'chain')
    effects:   Writes out_dir/news.json holding public + published items only, chain items limited
               to the last PUBLIC_WINDOW_DAYS days, plus `names`: the
               display name of every chain those items mention.
    """
    items = [x for x in select(d, tier="public") if in_public_window(x, today)]
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    names = chain_names([c for x in items for c in x.get("chains") or []], Path(out_dir))
    (Path(out_dir) / "news.json").write_text(
        json.dumps({"items": items, "names": names}, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"items": len(items),
            "chain": sum(1 for x in items if x["stream"] == "chain"),
            "entry": sum(1 for x in items if x.get("topic") == "entry"),
            "mention": sum(1 for x in items if x["stream"] == "mention")}


def report(d: dict | None = None, chain: str | None = None, stream: str | None = None,
           held_only: bool = False) -> None:
    d = d if d is not None else load()
    items = [it for it in d.get("items", [])
             if (not chain or chain in (it.get("chains") or []))
             and (not stream or it.get("stream") == stream)
             and (not held_only or it.get("status") == "held")]
    by = {}
    for it in d.get("items", []):
        k = (it.get("stream"), it.get("tier"), it.get("status"))
        by[k] = by.get(k, 0) + 1
    print(f"NEWS LEDGER — {len(d.get('items', []))} item(s)")
    for (s, t, st), n in sorted(by.items(), key=str):
        print(f"  {s:8} {t:7} {st:10} {n}")
    print()
    for it in sorted(items, key=lambda x: str(x.get("date")), reverse=True):
        flag = "" if it.get("status") == "published" else f" [{it.get('status')}]"
        print(f"  {it.get('date'):10} {it.get('stream'):8} {it.get('tier'):6} "
              f"{','.join((it.get('chains') or []) + [b['name'] for b in it.get('brands') or []]) or '-':14} "
              f"{str(it.get('title'))[:60]}{flag}")
        print(f"             {it.get('publisher')}" + (f" · {it.get('url')}" if it.get("url") else ""))
