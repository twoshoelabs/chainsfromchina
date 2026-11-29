# News ledger

Dated reports about the tracked chains and about this project, accumulated over time. Rules in
[`chain_atlas/news.py`](../chain_atlas/news.py).

## Where it lives

The repository is public, so the ledger is two files split by tier:

| file | holds | in git |
|---|---|---|
| [`manual/news.json`](../manual/news.json) | public-tier items, including held ones awaiting approval | yes |
| `pro/news.json` | Pro-tier items: every filing, and chain items kept as intelligence | no (git-ignored, this machine only) |

`news.load()` reads both as one ledger and `news.save()` files each item by its tier. `news validate`
fails if a Pro item is found in the committed file. The private file has no backup beyond this
machine yet; a proper private home for Pro material is an open decision (see [todo.md](todo.md)).

## The three streams

| stream | what it holds | who sees it |
|---|---|---|
| `chain` | News about one chain that is **not** a new-outlet announcement: a special offering, a collaboration, a themed store, a promotion, a brand move at its US stores | General users (public), unless the owner marks an item Pro |
| `filing` | Quarterly, interim and annual reports, results releases and earnings calls, in English or Chinese, **insofar as they mention the US**. Each item's `us` field is our summary of what the document says about US presence, plans and operations | Pro only, always |
| `mention` | News stories that quote or reference chainsfromchina.com | General users (public) |

New-outlet news stays out: an opening is a census fact (sightings, events), not a news item.

## What an item stores

Citation metadata (`date`, `publisher`, `author`, `title`, `url`, `lang`) plus **our own**
`summary`, and optionally `summary_zh` for the /zh/ site (English is shown when it is absent). Never
the article text. An optional `quote` is capped at 15 words. Stream-specific fields:

- `chain`: `topic` (offering, collaboration, theme, promotion, brand, operations, expansion, legal,
  other) and `us_relevant` (true or false).
- `filing`: `doc_type` (quarterly, interim, annual, call, prospectus, other), `period`, and `us`.
- `mention`: `how` (quoted, cited, linked, data_used); `url` is required.

`chains` lists the chain ids the item is about (required for `chain` and `filing`). `note` is an
internal remark and `source_id` can point at the git-ignored source library where the full document
is kept.

## The gate

Two switches decide what reaches the site:

- `tier`: `public` or `pro`. A filing is always `pro`. A public chain item must be about the
  chain's US business; news about a tracked chain elsewhere is kept as `pro` context.
- `status`: `published`, `held` or `rejected`. Anything a routine finds, and anything the owner has
  not approved, is `held`.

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
```

Items are added with `news.add(item)`; the id is derived from the citation, so re-adding the same
report updates it.

## Where it shows

- **Chain pages.** `chain.html` reads `data/news.json` and renders an "In the news" section (after
  the About and listing sections) from the chain's public `chain` items: date, publisher, topic, the
  linked title and our summary. No items, no section. `scripts/prerender_chains.py` bakes the same
  citations into the static body of `/chain/<id>/` for crawlers.
- **Method page.** `method.html` has an "In the press" section (`#press`) listing `mention` items.
  It stays hidden until there is at least one.
- **Pro.** `export-tier pro` gives each brand a `news` list that includes filings with their `us`
  read-out.

## Discovery

A weekly cloud routine, "CFC News Sweep" (Mondays 02:00 UTC), searches all three streams and reads
new company reports for their US passages. It is read-only: it sends a push notification and
returns the proposed items as JSON, each `held`. Nothing reaches the ledger until a person adds it
with `news.add()` and approves it with `news publish <id>`. Its prompt is kept in
[news_routine_prompt.md](news_routine_prompt.md). The routine sees only the committed file, so it
cannot tell which filings are already in the private file; `news.add()` replaces by id, so a repeat
does no harm.
