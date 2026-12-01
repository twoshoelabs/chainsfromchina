# News ledger

Dated reports about the tracked chains and about this project, accumulated over time. Rules in
[`chain_atlas/news.py`](../chain_atlas/news.py).

## Where it lives

The repository is public, so the ledger is two files split by tier:

| file | holds | in git |
|---|---|---|
| [`manual/news.json`](../manual/news.json) | public-tier items, including held ones awaiting approval | yes |
| `pro/news.json` | Pro-tier items: every filing, every China-side source, and chain items kept as intelligence | not in this repository: `pro/` is the private Pro repository, see [pro_private.md](pro_private.md) |

`news.load()` reads both as one ledger and `news.save()` files each item by its tier. `news validate`
fails if a Pro item is found in the committed file. The private file is backed up to the private Pro repository on every deploy
([pro_private.md](pro_private.md)).

## The four streams

| stream | what it holds | who sees it |
|---|---|---|
| `chain` | News about one chain that is **not** a new-outlet announcement: a special offering, a collaboration, a themed store, a promotion, a brand move at its US stores. Also a brand's announced **entry** into the US (topic `entry`) | General users (public), unless the owner marks an item Pro |
| `filing` | Quarterly, interim and annual reports, results releases and earnings calls, in English or Chinese, **insofar as they mention the US**. Each item's `us` field is our summary of what the document says about US presence, plans and operations | Pro only, always |
| `china` | Sources published **inside China** that say something about a chain's US expansion plans or status: primary sources (company announcements, exchange notices, the company's own releases) and media articles (business and trade press). Each item's `us` field is our summary of what it says about the US. A periodic report stays a `filing` whatever its language | Pro only, always |
| `mention` | News stories that quote or reference chainsfromchina.com | General users (public) |

One more store opening stays out: an opening is a census fact (sightings, events), not a news item.
A brand announcing that it is coming to the US at all is news: topic `entry` (owner ruling,
30 Nov 2026). An entry item is about a brand with no US store yet, or its very first one.

## What an item stores

Citation metadata (`date`, `publisher`, `author`, `title`, `url`, `lang`) plus **our own**
`summary`, and optionally `summary_zh` for the /zh/ site (English is shown when it is absent). Never
the article text. An optional `quote` is capped at 15 words. Stream-specific fields:

- `chain`: `topic` (offering, collaboration, theme, promotion, brand, operations, expansion, entry,
  legal, landscape, other) and `us_relevant` (true or false).
- `china`: `source_kind` (primary, media or self_published) and `us`. A self-published piece is a
  creator or commentary account on a publishing platform (Sohu, Autohome's Chejiahao, Baijiahao and
  the like): kept for retrieval and reference, with its figures recorded as claims. Its full text
  goes in the source library and the item points at it through `source_id`.
- `filing`: `doc_type` (quarterly, interim, annual, call, prospectus, other), `period`, and `us`.
- `mention`: `how` (quoted, cited, linked, data_used); `url` is required.

`chains` lists the chain ids the item is about (required for `chain`, `filing` and `china`). A brand
with no record yet, such as an announced entrant, goes in `brands` instead, as
`{"name": ..., "name_zh": ...}`; only an `entry` chain item or a `china` item may rely on `brands`
alone. `note` is an
internal remark and `source_id` can point at the git-ignored source library where the full document
is kept.

## The gate

Two switches decide what reaches the site:

- `tier`: `public` or `pro`. A filing or a China-side source is always `pro`. A public chain item must be about the
  chain's US business; news about a tracked chain elsewhere is kept as `pro` context.
- `status`: `published`, `held`, `reference` or `rejected`. Anything a routine finds, and anything
  the owner has not approved, is `held`. `reference` is kept for internal reference and awareness and
  is never shown at any tier.

A Chinese-language report may be posted on the site when it is about a particular chain's US
business and recent (owner ruling, 1 Dec 2026). File it as a public `chain` item with our English
`summary`, a `summary_zh`, and `title_en`: our own English rendering of the headline, which the
English site shows in place of the published title, marked "(in Chinese)". The validator requires
`title_en` on any public item whose `lang` is `zh`. China-side material that is not posted stays in
the Pro `china` stream.

**Public or Pro (owner ruling, 1 Dec 2026).** Events lean public; metrics stay Pro.

- *Public:* things a company has said openly about its own US operations and outreach: a launch
  event, a franchising or entry announcement, a tie-up, a new format, an opening, a named plan. A
  self-published or promotional piece is acceptable when what we report is the company's own facts
  about its own operations; word the summary as the company's statements. Store counts and cities a
  company states openly are public facts.
- *Pro:* the metrics that matter, whether from a financial report or the press: revenue or sales
  per store, US or North America revenue, same-store sales, actual growth rates, margins, unit
  economics, investment amounts.
- *A piece with both* gets two items: the public one leaves the metrics out; the Pro one (a `china`
  or Pro `chain` item) carries them, with `#pro` added to its `url` so the two ids differ.

Two owner rulings of 30 Nov 2026 decide what the site posts:

- **Particular chains only.** A general piece about China chains in the US as a group takes topic
  `landscape`. It can never be public: file it as tier `pro`, status `reference`.
- **The last month only.** The public file carries chain items dated within 31 days of today in New
  York time, so an item drops off the landing page and the chain pages on its own. A press mention
  of this site does not age out. Older chain-specific items stay in the ledger as `reference`.

`python -m chain_atlas export` writes `map/data/news.json` with **public + published** items only,
copied field by field from an allowlist. Pro items ride the tier export (`export-tier pro`), where
each brand's slice gains a `news` list; the public and observer slices get public items only.

## Commands

```
python -m chain_atlas news                 # list everything, with counts by stream/tier/status
python -m chain_atlas news --chain miniso  # one chain
python -m chain_atlas news --stream filing
python -m chain_atlas news --held          # the approval queue
python -m chain_atlas news validate
python -m chain_atlas news publish <id>    # approve: a public item goes on the site at the next export
python -m chain_atlas news hold <id>
python -m chain_atlas news reject <id>     # kept in the ledger so a sweep does not propose it again
python -m chain_atlas news reference <id>  # keep for internal reference; never shown
```

Items are added with `news.add(item)`; the id is derived from the citation, so re-adding the same
report updates it.

## Where it shows

- **Landing page.** `index.html` has an "In the news" section (`#newsfeed`, after the map) fed by
  `data/news.json`: every public `chain` item, entry announcements included, newest first; five on
  the page and up to fifteen more behind a fold. Each row names the chains (linked to their pages)
  or the untracked brand. The export adds a `names` map to the file so the feed needs no other data.
  No items, no section.
- **Chain pages.** `chain.html` reads `data/news.json` and renders an "In the news" section (after
  the About and listing sections) from the chain's public `chain` items: date, publisher, topic, the
  linked title and our summary. No items, no section. `scripts/prerender_chains.py` bakes the same
  citations into the static body of `/chain/<id>/` for crawlers.
- **Method page.** `method.html` has an "In the press" section (`#press`) listing `mention` items.
  It stays hidden until there is at least one.
- **Pro.** `export-tier pro` gives each brand a `news` list that includes filings and China-side
  sources with their `us` read-outs. A China-side item about an untracked brand has no brand slice
  to ride yet.

## Discovery

Two weekly cloud routines. "CFC China Press Sweep" (Thursdays 02:00 UTC) reads what is published
inside China about the chains' US plans and status (`china` items) and proposes public `entry`
items for brands announcing a US entry when an English-language or brand-official source exists;
its prompt is kept in [china_press_routine_prompt.md](china_press_routine_prompt.md).

"CFC News Sweep" (Mondays 02:00 UTC) searches the `chain`, `filing` and `mention` streams and reads
new company reports for their US passages. Both are read-only: each sends a push notification and
returns the proposed items as JSON, each `held`. Nothing reaches the ledger until a person adds it
with `news.add()` and approves it with `news publish <id>`. The News Sweep's prompt is kept in
[news_routine_prompt.md](news_routine_prompt.md). A routine sees only the committed file, so it
cannot tell which Pro items are already in the private file; `news.add()` replaces by id, so a repeat
does no harm.
