"""
The news ledger holds four streams in one file, and the thing that must never slip is the gate:
a filing's US read-out is Pro, a held item is invisible, and the public file carries only
allowlisted fields. These checks pin the rules and the gate.

Run: .venv/bin/python tests/test_news.py
"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chain_atlas import news  # noqa: E402

CHAINS = {"miniso", "popmart", "haidilao"}


def base(**kw):
    it = {"stream": "chain", "tier": "public", "status": "published", "chains": ["popmart"],
          "date": "2026-11-20", "lang": "en", "publisher": "Example Daily", "title": "A themed store",
          "url": "https://example.com/a", "topic": "theme", "us_relevant": True,
          "summary": "Our own summary.", "added": "2026-11-29"}
    it.update(kw)
    it["id"] = news.item_id(it)
    return it


def main():
    fails = []

    def check(label, got, want):
        ok = got == want
        print(f"  {'PASS' if ok else 'FAIL'}  {label}: {got}" + ("" if ok else f"  (want {want})"))
        if not ok:
            fails.append(label)

    def problems(it):
        return news.validate({"items": [it]}, chains=CHAINS)

    def has(it, text):
        return any(text in e for e in problems(it))

    check("a well-formed public chain item is clean", problems(base()), [])
    check("an unknown chain is refused", has(base(chains=["nosuchchain"]), "unknown chain"), True)
    check("a chain item needs a known topic", has(base(topic="gossip"), "topic must be"), True)
    check("a public chain item must be about the US business",
          has(base(us_relevant=False), "about the chain's US business"), True)
    check("...but the same item is fine as Pro context", problems(base(us_relevant=False, tier="pro")), [])
    check("a long quote is refused", has(base(quote=" ".join(["word"] * 16)), "quote over"), True)
    check("a summary that is really the article is refused",
          has(base(summary="x" * (news.SUMMARY_MAX + 1)), "summary over"), True)

    filing = base(stream="filing", tier="pro", chains=["miniso"], doc_type="quarterly",
                  period="2026Q3", us="What the report says about the US.", url="https://example.com/f")
    check("a well-formed filing item is clean", problems(filing), [])
    check("a filing can never be public", has(dict(filing, tier="public"), "always tier 'pro'"), True)
    check("a filing must say what it says about the US", has(dict(filing, us=""), "about the US"), True)
    check("a filing names its period", has(dict(filing, period=""), "names its period"), True)

    mention = base(stream="mention", chains=[], how="cited", url="https://example.com/m")
    check("a well-formed mention is clean", problems(mention), [])
    check("a mention needs the story's URL", has(dict(mention, url=""), "carries the URL"), True)
    check("a mention says how the site was used", has(dict(mention, how="seen"), "how must be"), True)

    # --- entry announcements: a brand coming to the US is news, and may not be tracked yet ---
    newcomer = [{"name": "Example Tea", "name_zh": "示例茶"}]
    entry = base(topic="entry", chains=[], brands=newcomer, url="https://example.com/e")
    check("an entry announcement may name an untracked brand", problems(entry), [])
    check("...and may name a tracked chain as well", problems(dict(entry, chains=["haidilao"])), [])
    check("an entry item still names someone", has(dict(entry, brands=[]), "names at least one chain"), True)
    check("only an entry item may rely on brands", has(dict(entry, topic="theme"), "brands is for"), True)
    check("a brand needs a name", has(dict(entry, brands=[{"name_zh": "示例茶"}]), "brands must be"), True)

    # --- China-side sources: what is said inside China about a chain's US plans or status ---
    china = base(stream="china", tier="pro", lang="zh", chains=["haidilao"], source_kind="media",
                 us="What the article says about the US.", url="https://example.com/c")
    check("a well-formed china item is clean", problems(china), [])
    check("a china item can never be public", has(dict(china, tier="public"), "always tier 'pro'"), True)
    check("a self-published piece is an accepted kind of china item",
          problems(dict(china, source_kind="self_published")), [])
    check("a china item says where it comes from", has(dict(china, source_kind="rumor"), "source_kind"), True)
    check("a china item must say what it says about the US", has(dict(china, us=""), "about the US"), True)
    check("a china item may be about an untracked brand", problems(dict(china, chains=[], brands=newcomer)), [])

    check("same citation, same id", news.item_id(base()), news.item_id(base(summary="edited")))

    # --- the gate ---
    held = base(url="https://example.com/held", status="held")
    pro_chain = base(url="https://example.com/pro", tier="pro", note="internal")
    ledger = {"items": [base(), held, pro_chain, filing, mention, entry, china]}
    pub = news.select(ledger, tier="public")
    pro = news.select(ledger, tier="pro")
    check("public sees only public + published", sorted(x["url"] for x in pub),
          ["https://example.com/a", "https://example.com/e", "https://example.com/m"])
    check("pro adds the filing, the china item and the Pro-held chain item", len(pro), 6)
    check("an entry item keeps its brands on the public slice",
          [x.get("brands") for x in pub if x["url"] == "https://example.com/e"], [newcomer])
    check("a held item is invisible at every tier",
          any(x["url"] == "https://example.com/held" for x in pub + pro), False)
    check("public items carry only allowlisted fields",
          all(set(x) <= set(news.PUBLIC_FIELDS) for x in pub), True)
    check("no Pro field reaches the public slice",
          any(k in x for x in pub for k in ("us", "note", "tier", "period", "source_kind")), False)
    check("per-chain filter", [x["stream"] for x in news.select(ledger, tier="pro", chain="miniso")],
          ["filing"])
    check("a chain's Pro slice carries its China-side items",
          sorted(x["stream"] for x in news.select(ledger, tier="pro", chain="haidilao")), ["china"])

    tmp = Path(tempfile.mkdtemp())
    out = news.export(tmp, ledger, today="2026-11-29")
    written = json.loads((tmp / "news.json").read_text(encoding="utf-8"))
    check("export counts", out, {"items": 3, "chain": 2, "entry": 1, "mention": 1})
    check("the exported file never contains a filing's US read-out",
          "What the report says about the US." in json.dumps(written), False)
    check("the exported file never contains a China-side read-out",
          "What the article says about the US." in json.dumps(written), False)

    zh_item = base(lang="zh", title="中文标题", url="https://example.com/zh")
    check("a public Chinese-language item needs an English headline", has(zh_item, "needs title_en"), True)
    check("...and is clean with one", problems(dict(zh_item, title_en="Our English rendering")), [])
    check("the English headline reaches the public slice",
          news.select({"items": [dict(zh_item, title_en="Our English rendering")]}, tier="public")[0].get("title_en"),
          "Our English rendering")

    # --- what the site posts: particular chains only, and only the last month ---
    landscape = base(topic="landscape", chains=["miniso", "popmart"], url="https://example.com/l")
    check("a general landscape piece can never be public", has(landscape, "never public"), True)
    check("...it is kept as internal reference", problems(dict(landscape, tier="pro", status="reference")), [])
    ref = base(url="https://example.com/r", status="reference")
    check("a reference item is invisible at every tier",
          news.select({"items": [ref]}, tier="pro") + news.select({"items": [ref]}, tier="public"), [])
    old = base(url="https://example.com/old", date="2026-10-20")
    edge = base(url="https://example.com/edge", date="2026-10-29")
    old_mention = dict(mention, url="https://example.com/m-old", date="2026-01-05")
    old_mention["id"] = news.item_id(old_mention)
    news.export(tmp, {"items": [base(), old, edge, old_mention]}, today="2026-11-29")
    kept = sorted(x["url"] for x in json.loads((tmp / "news.json").read_text(encoding="utf-8"))["items"])
    check("the site carries only the last month of chain news; a press mention does not age out",
          kept, ["https://example.com/a", "https://example.com/edge", "https://example.com/m-old"])
    check("a month-only date counts to the end of its month",
          (news.in_public_window(base(date="2026-10"), "2026-11-29"),
           news.in_public_window(base(date="2026-09"), "2026-11-29")), (True, False))

    # add(): validates, derives the id, replaces on re-add
    path = tmp / "ledger.json"
    news.save({"items": []}, path)
    raw = {k: v for k, v in base().items() if k != "id"}
    first = news.add(raw, path=path, chains=CHAINS)
    news.add(dict(raw, summary="Edited summary."), path=path, chains=CHAINS)
    stored = news.load(path)["items"]
    check("re-adding the same report updates it", (len(stored), stored[0]["summary"], stored[0]["id"]),
          (1, "Edited summary.", first["id"]))
    try:
        news.add(dict(raw, chains=["nosuchchain"]), path=path, chains=CHAINS)
        refused = False
    except ValueError:
        refused = True
    check("add() refuses an invalid item", refused, True)

    # --- two files, split by tier: the repository is public, so a Pro item never sits in manual/ ---
    real = (news.NEWS_PATH, news.PRO_PATH)
    news.NEWS_PATH, news.PRO_PATH = tmp / "manual" / "news.json", tmp / "pro" / "news.json"
    try:
        news.save({"_readme": ["kept"], "items": [base(), pro_chain, filing, held]})
        pub_file = json.loads(news.NEWS_PATH.read_text(encoding="utf-8"))
        pro_file = json.loads(news.PRO_PATH.read_text(encoding="utf-8"))
        check("the committed file gets public-tier items only (held ones included)",
              sorted(x["tier"] + "/" + x["status"] for x in pub_file["items"]), ["public/held", "public/published"])
        check("the committed file keeps its readme", pub_file["_readme"], ["kept"])
        check("the private file gets the Pro items", sorted(x["stream"] for x in pro_file["items"]),
              ["chain", "filing"])
        check("no filing read-out in the committed file",
              "What the report says about the US." in news.NEWS_PATH.read_text(encoding="utf-8"), False)
        check("load() merges both files", len(news.load()["items"]), 4)
        check("a split ledger has nothing misfiled", news.misfiled(), [])
        news._write({"items": [filing]}, news.NEWS_PATH)
        check("a Pro item in the committed file is caught", len(news.misfiled()), 1)
        news.save({"items": [base(), filing, held]})
        news.add(dict({k: v for k, v in filing.items() if k != "id"}, period="2026Q4",
                      url="https://example.com/f2"), chains=CHAINS)
        check("add() files a new Pro item privately",
              (len(news._read(news.NEWS_PATH)["items"]), len(news._read(news.PRO_PATH)["items"])), (2, 2))
        got = news.set_status(held["id"], "published")
        check("set_status() approves a held item", (got["status"], len(news.select(tier="public"))),
              ("published", 2))
        try:
            news.set_status("news_nope", "published")
            unknown = False
        except ValueError:
            unknown = True
        check("set_status() refuses an unknown id", unknown, True)
    finally:
        news.NEWS_PATH, news.PRO_PATH = real

    check("the committed ledger is valid", news.validate(), [])
    check("the committed file holds no Pro item", news.misfiled(), [])

    print(f"\n{'ALL PASS' if not fails else 'FAILURES: ' + ', '.join(fails)}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
