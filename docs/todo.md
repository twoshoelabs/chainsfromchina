# CFC backlog / todo

Project follow-ups not yet done. Newest first.

---

## Puerto Rico sweep (added 2026-11-13)

**Context:** Puerto Rico was brought into scope on 2026-11-13 (owner decision — PR is a US territory, so China-origin chain outlets there count toward the US totals). So far only **2 Miniso PR stores** are covered (Plaza Carolina, Carolina; Puerto Rico Premium Outlets, Barceloneta), hand-added from Simon's brand page with manual coordinates.

**What's left — a proper PR sweep across all tracked chains:**

1. **Extend the locator adapters to keep PR rows.** The adapters (Miniso, Pop Mart, Mixue, etc.) currently filter to the 50 states + DC and discard PR rows their own feeds already carry. Flipping each adapter's US filter to include `PR` would pull in every PR outlet automatically — Miniso's own locator has more PR stores than the 2 Simon-listed ones, and other chains (Pop Mart roboshops, tea brands, apparel) likely have PR presence too.
2. **PR geocoding.** The Census geocoder returns nothing for PR addresses (`geocode_one` → None), so PR stores need **manual coordinates** (mall centroids), same pattern as other geocode gaps. A reusable PR geocode source (e.g., a PR address dataset or a fallback geocoder) would help.
3. **Verify `geo.py` point-in-state handles PR.** Confirm the state-shapes file includes a PR polygon before trusting coordinate-validation for adapter-pulled PR rows (Pop Mart's adapter drops rows that land in no US state — PR rows could be silently dropped).
4. **Sweep PR malls/directories by hand** for chains without good locators (the Simon/Premium-Outlets PR centers — Plaza Carolina, Puerto Rico Premium Outlets, Plaza Las Américas, etc. — plus the big SJ-metro malls).
5. **Confirm totals/count logic** fold PR into the governing US count (verified working for sightings on 2026-11-13; re-check after adapter changes).

**Notes:** `usaddr.STATES` already recognizes `PR` (and GU/VI/AS/MP). See memory `cfc-puerto-rico-scope`.

---

## Other known pending items (from memory, for visibility)

- **Geo-watch feature** — users subscribe to new-opening alerts within a zip+radius, filtered by chain type (requested 2026-10-19, not built). See `cfc-geo-watch-feature`.
- **Franchisee section** — "What it takes to be a franchisee" on chain pages for the 12 US-franchise chains (6 with FDDs → fdd.py numbers; 6 from brand pages). See `cfc-franchisee-section`.
- **closings.json surfacing** — closures are held internal for now; must be surfaced on the site later. See `cfc-closings-internal`.
- **Miniso Gurnee IL / Smith Haven NY, HeyTea Florida Mall, Molly Tea Ala Moana** — coming-soon sightings held as `uncertain`; flip to confirmed when they open.
- **US Expansion Index (Pro): BUILT 2 Dec 2026.** Monthly and quarterly growth/shrinkage of China-origin chains in the US by category, from the daily census; hand-dated closures shown separately. Code `chain_atlas/expansion.py`, output `pro/expansion_index.json`, Pro export `aggregates.expansion_index`. Spec `docs/expansion_index.md`. Still open: refresh it automatically (it is written by hand with `python -m chain_atlas expansion --write`); a payback-period metric (startup cost from franchise filings vs our revenue estimates) as the next Pro measure.
- **Private home for Pro material: DONE 1 Dec 2026.** Pro news, dossiers, China store counts, US-entry models, Pro landing data and menus live in the private repository `twoshoelabs/chainsfromchina-pro`, checked out as `pro/`. See `docs/pro_private.md`. The US app data and the closings log moved there the same day. Still open: giving the cloud routines read access to it.
- **News: China-side sources and the landing-page feed (owner note 2026-11-30)** — built 2026-11-30: the `china` stream (Pro) and the `entry` topic in the ledger, the "In the news" section on the landing page, and the weekly "CFC China Press Sweep" routine. The English "CFC News Sweep" prompt was updated the same day to propose entry announcements. Still open: China-side items about untracked brands have no Pro page to show on; the feed has one published item until sweeps are reviewed. Pro items stay in the git-ignored `pro/news.json` until the private home above is settled. See `docs/news_spec.md`.
