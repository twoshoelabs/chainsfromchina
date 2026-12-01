#!/usr/bin/env python
"""Pre-render a static HTML page for every chain so search engines index (and rank) them.

Called by deploy.sh with the publish dir as argv[1], AFTER the cache-bust stamping, so the template
it reads (<dir>/chain.html) already carries the stamped CSS/JS versions and real ICONV/DATAV values.

The problem this solves: chain.html is ONE file; the chain is chosen by JavaScript from the ?c=<id>
query, so in the raw HTML Googlebot downloads first, all chains look byte-identical (same generic
<title>, description and empty body). Google has to render the JS to tell them apart and defers that,
so most chain pages never get indexed. Only a manual "Request indexing" (as done for Bingxue) forces
a render.

The fix: for each renderable chain we emit <dir>/chain/<id>/index.html — a copy of the stamped
chain.html template with the chain's real title, meta description, canonical/OG tags and a static,
crawlable body (name, one-line summary, US cities and states) baked into the HTML. The same JS then
hydrates the full interactive page on top (it reads window.CFC_CHAIN instead of ?c=). A <base href="/">
keeps every relative asset/data path resolving from the site root even though the file now lives two
levels deep. GitHub Pages serves /chain/<id>/ from that index.html automatically.

Renderable = meta.chains (daily-collected) ∪ meta.blocked (hand-tracked US entrants) — exactly what
chain.html itself keys off; register-only chains are skipped (chain.html shows "Unknown chain").
"""
import hashlib
import html
import json
import re
import sys
from pathlib import Path

DOMAIN = "https://chainsfromchina.com"
CJK = re.compile(r"[㐀-鿿豈-﫿]")
STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont",
    "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
    "DC": "D.C.",
}


def _alts(en, zh):
    """hreflang alternates linking an English page to its /zh/ twin (and x-default = English)."""
    return ('<link rel="alternate" hreflang="en" href="%s">'
            '<link rel="alternate" hreflang="zh-Hans" href="%s">'
            '<link rel="alternate" hreflang="x-default" href="%s">') % (en, zh, en)


_ZHLINK = re.compile(r'(href=")(/)?((?:[\w.-]+\.html(?:[#?][^"]*)?)|(?:chain/[^"]*)|)(")')


def _zhlinks(h):
    """Point in-page links (relative or root-absolute .html / chain/ / root) at the /zh/ tree; leave
    assets (css/js/png/json/…) and absolute URLs alone. The <base> tag is restored by the caller."""
    h = re.sub(r'href="/"', 'href="/zh/"', h)

    def rep(m):
        pre, slash, body, post = m.group(1), m.group(2), m.group(3), m.group(4)
        if not body:
            return pre + "/zh/" + post if slash else m.group(0)
        base = body.split("#")[0].split("?")[0]
        if base.endswith(".html") or base.startswith("chain/"):
            return pre + "/zh/" + body + post
        return m.group(0)
    return _ZHLINK.sub(rep, h)


def a(s):
    """Escape a string for use inside a double-quoted HTML attribute."""
    return html.escape(str(s), quote=True)


def t(s):
    """Escape a string for use as HTML text."""
    return html.escape(str(s), quote=False)


def _lead_sentence(text):
    """First sentence of text. Treats '. ' (or '。') as a boundary only OUTSIDE
    parentheses, so an abbreviation like 'est.' inside '(...)' can't truncate the
    lead mid-parenthesis (which left an unbalanced '(' in the summary)."""
    depth = 0
    for i, ch in enumerate(text):
        if ch in "([（【":
            depth += 1
        elif ch in ")]）】":
            if depth:
                depth -= 1
        elif ch == "。" and depth == 0:
            return text[:i + 1]
        elif ch == "." and depth == 0 and i + 1 < len(text) and text[i + 1].isspace():
            return text[:i + 1]
    return text


def summary_for(m, comp, outlets, soon, has_robos):
    """Replicate chain.html's one-sentence data summary (blurb + counts + first store)."""
    sents = []
    blurb = (comp.get("blurb") or "").strip()
    if blurb:
        sents.append(_lead_sentence(blurb))
    cs = ""
    if outlets:
        staffed = "staffed " if has_robos else ""
        cs = f"{outlets} {staffed}outlet{'s are' if outlets > 1 else ' is'} open in the US"
    if soon:
        cs += f" and {soon} more are announced" if cs else f"{soon} announced, none open yet"
    if cs:
        sents.append(cs + ".")
    fo = comp.get("first_outlet")
    first_city = fo.split("—")[0].split(",")[0].strip() if fo else ""
    if first_city and comp.get("us_since"):
        sents.append(f"Its first US store opened in {first_city} in {comp['us_since']}.")
    return " ".join(sents).strip()


_PROFILE = re.compile(r'<div id="profile">\s*<p class="loading"[^>]*>[^<]*</p>\s*</div>')


def transform(template, cid, title, desc, canon, body):
    """Produce the per-chain HTML from the stamped chain.html template."""
    h = template
    # 1. <base href="/"> so relative asset/data paths resolve from the site root at /chain/<id>/.
    h = h.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n<base href="/">', 1)
    # 2. Inject the chain id + canonical the hydration JS reads (instead of ?c=).
    inject = ('<script>window.CFC_CHAIN=' + json.dumps(cid) +
              ';window.CFC_CANON=' + json.dumps(canon) + ';</script>\n')
    h = re.sub(r'(<script src="site\.js)', inject + r'\1', h, count=1)
    # 3. Per-chain head: title, description, canonical, OG/Twitter. (A non-rendering crawler indexes
    #    these directly; the JS later sets the same values, so rendered and raw agree.)
    h = re.sub(r"<title>.*?</title>", "<title>" + t(title) + "</title>", h, count=1, flags=re.S)
    h = h.replace('<meta name="theme-color"',
                  '<link rel="canonical" href="' + a(canon) + '">\n<meta name="theme-color"', 1)
    h = re.sub(r'(<meta name="description" content=")[^"]*(">)', lambda mm: mm.group(1) + a(desc) + mm.group(2), h, count=1)
    h = re.sub(r'(<meta property="og:title" content=")[^"]*(">)', lambda mm: mm.group(1) + a(title) + mm.group(2), h, count=1)
    h = re.sub(r'(<meta property="og:description" content=")[^"]*(">)', lambda mm: mm.group(1) + a(desc) + mm.group(2), h, count=1)
    h = re.sub(r'(<meta property="og:url" content=")[^"]*(">)', lambda mm: mm.group(1) + a(canon) + mm.group(2), h, count=1)
    h = re.sub(r'(<meta name="twitter:title" content=")[^"]*(">)', lambda mm: mm.group(1) + a(title) + mm.group(2), h, count=1)
    h = re.sub(r'(<meta name="twitter:description" content=")[^"]*(">)', lambda mm: mm.group(1) + a(desc) + mm.group(2), h, count=1)
    # 4. Static, crawlable body (JS overwrites #profile on hydration, so users get the full page).
    # (Matched by pattern, not by exact text: the placeholder gained a data-i18n attribute once, the
    # exact-string replace stopped matching, and every chain page shipped with an empty static body.)
    h, hits = _PROFILE.subn(lambda _m: '<div id="profile">' + body + '</div>', h, count=1)
    if not hits:
        raise SystemExit("prerender_chains: #profile placeholder not found in chain.html; "
                         "the static body would be dropped")
    return h


def main():
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("map")
    template = (out_dir / "chain.html").read_text(encoding="utf-8")

    # Chinese twin template + catalog (for /zh/chain/<id>/). Absent → skip the zh pass.
    cat, zh_tpl = {}, None
    cpath, spath = out_dir / "i18n.zh.json", out_dir / "zh-strings.js"
    if cpath.exists() and spath.exists():
        cat = {k: v for k, v in json.loads(cpath.read_text(encoding="utf-8")).items()
               if not k.startswith("_")}
        sref = "/zh-strings.js?v=" + hashlib.sha1(spath.read_bytes()).hexdigest()[:10]
        zh_tpl = template.replace('<html lang="en">', '<html lang="zh-Hans">', 1)
        zh_tpl = re.sub(r'(<script src="i18n\.js)', '<script src="%s"></script>\n\\1' % sref, zh_tpl, count=1)
        zh_tpl = (zh_tpl.replace('content="en_US"', 'content="zh_CN"')
                        .replace('"inLanguage":"en-US"', '"inLanguage":"zh-CN"'))
    sj = json.loads((out_dir / "data" / "stores.json").read_text(encoding="utf-8"))
    gj = json.loads((out_dir / "data" / "stores.geojson").read_text(encoding="utf-8"))
    # Chain news (approved public items only). Optional: the page's "In the news" section is built in
    # JS, so the citations are also baked into the static body for a non-rendering crawler.
    news_by = {}
    try:
        for it in json.loads((out_dir / "data" / "news.json").read_text(encoding="utf-8")).get("items", []):
            if it.get("stream") == "chain" and it.get("title"):
                for c in it.get("chains") or []:
                    news_by.setdefault(c, []).append(it)
    except (OSError, ValueError):
        pass

    def news_lines(cid, label, zh_side):
        out = []
        for it in sorted(news_by.get(cid, []), key=lambda x: str(x.get("date")), reverse=True)[:5]:
            # English page: our English rendering of a Chinese headline; Chinese page: as published.
            shown = it["title"] if zh_side else (it.get("title_en") or it["title"])
            head = (f'<a href="{a(it["url"])}" rel="noopener">{t(shown)}</a>' if it.get("url")
                    else t(shown))
            src = ", ".join(x for x in (it.get("publisher"), it.get("date")) if x)
            text = (it.get("summary_zh") if zh_side else None) or it.get("summary") or ""
            out.append(f'<p>{label}{head} ({t(src)}). {t(text)}</p>')
        return out

    meta = sj.get("meta", {})
    collected = meta.get("chains", {}) or {}
    blocked = {b["chain_id"]: b for b in meta.get("blocked", []) if b.get("chain_id")}
    companies = ((meta.get("companies") or {}).get("companies")) or {}
    stores = sj.get("stores", []) or []

    # Group geojson features by chain once.
    feats_by = {}
    for f in gj.get("features", []):
        feats_by.setdefault(f["properties"].get("chain"), []).append(f)

    ids = sorted(set(collected) | set(blocked))

    # Crawlable "all chains" index — a COMPLETE internal-link graph. The hub pages build their chain
    # links in JS, so in the raw HTML Googlebot fetches, the chain pages are orphaned (linked only from
    # the sitemap) and get stuck "Discovered/Crawled – currently not indexed". Baking a static list of
    # every chain into each page's footer (which hydration leaves untouched) makes every chain page
    # reachable by a non-rendering crawler, and lets readers jump between chains.
    _name_by = {c: (collected.get(c) or blocked.get(c) or {}).get("name") or c for c in ids}
    _order = sorted(ids, key=lambda c: _name_by[c].lower())
    _links_en = " · ".join(f'<a href="/chain/{c}/">{t(_name_by[c])}</a>' for c in _order)
    _links_zh = " · ".join(f'<a href="/zh/chain/{c}/">{t(_name_by[c])}</a>' for c in _order)
    nav_en = ('<div class="wrap"><nav class="chainindex" aria-label="All tracked chains">'
              '<b>Every chain we track:</b> ' + _links_en + '</nav></div>\n')
    nav_zh = ('<div class="wrap"><nav class="chainindex" aria-label="All tracked chains">'
              '<b>我们追踪的全部品牌：</b> ' + _links_zh + '</nav></div>\n')

    n = 0
    for cid in ids:
        m = collected.get(cid) or blocked.get(cid) or {}
        comp = companies.get(cid, {})
        feats = feats_by.get(cid, [])
        props = [f["properties"] for f in feats]
        opn = sum(1 for p in props if p.get("status") == "open")
        hand = sum(1 for p in props if p.get("kind") == "sighting" and p.get("status") != "coming_soon")
        soon = sum(1 for p in props if p.get("status") == "coming_soon")
        outlets = opn + hand
        has_robos = any(s.get("chain") == cid and s.get("format") == "vending_robo"
                        and s.get("status") == "active" for s in stores)

        name = m.get("name") or cid
        zh = m.get("name_zh") or ""
        zh = zh if (zh and CJK.search(zh)) else ""

        title = re.sub(r"\s+", " ", f"{name} {zh} in the US — Chains From China").strip()
        summary = summary_for(m, comp, outlets, soon, has_robos)
        # A sensible fallback description if the chain has no blurb/counts yet.
        desc = summary or (f"{name}{(' ' + zh) if zh else ''}: a China-origin chain tracked in the "
                           f"United States — its US outlets, where it trades, and where it operates abroad.")

        # Static crawlable location lines (what makes "<chain> <city>" / "<chain> <state>" match).
        live = [p for p in props if p.get("status") != "coming_soon" and p.get("city") and p.get("state")]
        cities, seen = [], set()
        for p in sorted(live, key=lambda p: (p.get("state", ""), p.get("city", ""))):
            key = (p["city"], p["state"])
            if key not in seen:
                seen.add(key)
                cities.append(f"{p['city']}, {p['state']}")
        state_codes = sorted({p["state"] for p in live})
        states = [STATE_NAMES.get(c, c) for c in state_codes]

        canon = f"{DOMAIN}/chain/{cid}/"
        zh_canon = f"{DOMAIN}/zh/chain/{cid}/"
        shown = cities[:60]

        # --- English page ---
        more = f" and {len(cities) - 60} more" if len(cities) > 60 else ""
        parts = [f'<h1>{t(name)}' + (f' <span class="zh" lang="zh-Hans">{t(zh)}</span>' if zh else "") + "</h1>"]
        if summary:
            parts.append(f'<p class="summary">{t(summary)}</p>')
        if cities:
            parts.append(f'<p>Open in the US: {t("; ".join(shown))}{t(more)}.</p>')
        if states:
            parts.append(f'<p>US states with {t(name)} outlets: {t(", ".join(states))}.</p>')
        parts += news_lines(cid, "In the news: ", False)
        parts.append('<p><a href="/">Open the full US map →</a> · <a href="/intro.html">All chains →</a></p>')
        page = transform(template, cid, title, desc, canon, "".join(parts))
        page = page.replace('<link rel="canonical"', _alts(canon, zh_canon) + '<link rel="canonical"', 1)
        page = page.replace('</footer>', nav_en + '</footer>', 1)   # crawlable all-chains index
        dest = out_dir / "chain" / cid
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "index.html").write_text(page, encoding="utf-8")
        n += 1

        # --- Chinese twin (same data; the baked body is Chinese, English prose falls back) ---
        if zh_tpl is not None:
            nm_zh = zh or name
            ztitle = (f"{zh}（{name}）在美国的门店 — 中国连锁在美门市" if zh
                      else f"{name} 在美国的门店 — 中国连锁在美门市")
            zcs = f"{outlets} 家门店在美国营业" if outlets else ""
            if soon:
                zcs += (f"，另有 {soon} 家已宣布" if zcs else f"{soon} 家已宣布，尚未开业")
            zparts = ['<h1>' + (f'<span class="zh" lang="zh-Hans">{t(zh)}</span> ' if zh else "") + f'{t(name)}</h1>']
            if zcs:
                zparts.append(f'<p class="summary">{t(zcs)}。</p>')
            if cities:
                zmore = f"，另有 {len(cities) - 60} 个" if len(cities) > 60 else ""
                zparts.append(f'<p>美国门店：{t("；".join(shown))}{t(zmore)}。</p>')
            if state_codes:
                st_zh = [cat.get("state." + c, STATE_NAMES.get(c, c)) for c in state_codes]
                zparts.append(f'<p>已开门店所在州：{t("、".join(st_zh))}。</p>')
            zparts += news_lines(cid, "相关报道：", True)
            zparts.append('<p><a href="/zh/">打开美国全图 →</a> · <a href="/zh/intro.html">全部品牌 →</a></p>')
            zdesc = (zcs + "。") if zcs else f"{nm_zh}：我们在美国追踪的中国品牌，含美国门店与海外分布。"
            zpage = transform(zh_tpl, cid, ztitle, zdesc, zh_canon, "".join(zparts))
            zpage = zpage.replace('<link rel="canonical"', _alts(canon, zh_canon) + '<link rel="canonical"', 1)
            zpage = _zhlinks(zpage).replace('<base href="/zh/">', '<base href="/">')
            zpage = zpage.replace('</footer>', nav_zh + '</footer>', 1)   # nav already uses /zh/ links
            zdest = out_dir / "zh" / "chain" / cid
            zdest.mkdir(parents=True, exist_ok=True)
            (zdest / "index.html").write_text(zpage, encoding="utf-8")

    # Also bake the index into the "all chains" hub pages, whose own chain links are JS-built and so
    # invisible to a non-rendering crawler. (/zh/intro.html is built before this runs, so inject there too.)
    for hub, nav in ((out_dir / "intro.html", nav_en), (out_dir / "zh" / "intro.html", nav_zh)):
        if hub.exists():
            ih = hub.read_text(encoding="utf-8")
            if "chainindex" not in ih and "</footer>" in ih:
                hub.write_text(ih.replace("</footer>", nav + "</footer>", 1), encoding="utf-8")

    print(f"prerendered {n} chain pages (/chain/<id>/" +
          (" + /zh/chain/<id>/" if zh_tpl is not None else "") + ")")


if __name__ == "__main__":
    main()
