#!/bin/bash
# Publish the static site (map/, WITH its exported data) to the gh-pages branch, which GitHub Pages
# serves at chainsfromchina.com. map/data/*.json is gitignored on main (it is derived), so it lives
# only here, on the deploy branch. Idempotent: re-run any time, and the nightly job can call it.
# Also syncs the SOURCE (main) to origin, so the GitHub source of truth never drifts behind what we
# publish — the register, sightings and code are backed up and the cloud routines see the real data.
set -euo pipefail
cd "$(dirname "$0")/.."
REPO="https://github.com/twoshoelabs/chainsfromchina.git"
PY=".venv/bin/python"

# Keep the source of truth (main) in step with what we publish. Best-effort: a deploy must still
# succeed if main can't fast-forward (diverged upstream, e.g. a merged routine PR) or we are offline.
if git push -q origin main 2>/dev/null; then
  echo "pushed source to origin/main"
else
  echo "WARNING: could not push main to origin (diverged or offline) — reconcile and push manually"
fi
# Back up the private Pro material (pro/, its own private repository). Never fatal.
"$(dirname "$0")/backup_pro.sh" || true

"$PY" -m chain_atlas export >/dev/null           # fresh data into map/data

# The demographics snapshot (map/data/demographics.json) is a SLOW periodic job — a Census tract
# lookup per outlet — not part of the daily census, so it drifts behind the live roster between runs.
# Refresh it whenever it has fallen behind the fresh stores.geojson export just wrote: on the first
# deploy of each NY day, AND on any later deploy where the storefront count has moved (stores added or
# removed the same day), so its "N of M storefronts" always matches the live open-outlet count. The
# lookup cache makes a same-day refresh cheap: only the new coordinates are queried. If an attempt is
# cut short (the Census endpoint rate-limits bursts), it BACKS OFF ~4h before retrying, so repeated
# deploys don't hammer a throttled endpoint; a successful refresh clears that back-off. Never fails
# the deploy.
STALE="$("$PY" - <<'PYEOF' 2>/dev/null || echo "yes: staleness check failed"
import os, time
try:
    from chain_atlas import demographics
    why = demographics.stale_reason()
    if why is None:
        print("no")                                       # generated today AND covers the live count
    else:
        last = os.path.getmtime(".demo_attempt") if os.path.exists(".demo_attempt") else 0
        # .demo_attempt survives only a FAILED or capped attempt (a success removes it): back off 4h
        print("no" if (time.time() - last) < 4 * 3600 else "yes: " + why)
except Exception:
    print("yes: staleness check failed")
PYEOF
)"
if [ "${STALE%%:*}" = "yes" ]; then
  echo "refreshing demographics snapshot (${STALE#yes: })…"
  touch .demo_attempt                                     # record the attempt for the 4h back-off
  # The Census pass can be very slow on a bad day, so CAP it — it must never hang the deploy. The
  # pass caches its coord/tract lookups as it goes, so a capped run still makes progress and the next
  # run resumes; the snapshot updates once the cache is warm enough to finish within the cap. (macOS
  # has no `timeout`, so a background job + a watchdog kill does the same portably.)
  "$PY" -m chain_atlas demographics >/dev/null 2>&1 &
  DEMO_PID=$!
  ( sleep 900; kill "$DEMO_PID" ) >/dev/null 2>&1 &
  WATCH_PID=$!
  if wait "$DEMO_PID" 2>/dev/null; then
    "$PY" -c "from pathlib import Path; from chain_atlas import demographics as d; d.export(Path('map/data'))" >/dev/null 2>&1 \
      && { rm -f .demo_attempt; echo "  demographics refreshed"; } || echo "  demographics export skipped (error)"
  else
    echo "  demographics pass capped or failed — keeping previous snapshot (cache progress saved)"
  fi
  kill "$WATCH_PID" >/dev/null 2>&1 || true
fi

TMP="$(mktemp -d)"
cp -R map/. "$TMP"/
rm -f "$TMP"/img/README.md                        # a dev note, not part of the site
# Co-tenancy is a PAID/Pro feature: never publish its data or its renderer. export already omits
# centers.json; this removes the leftover renderer and guards the data file belt-and-suspenders.
# (centers.html stays — it is the public Pro gate.) See cfc-analytics-paywall.
rm -f "$TMP"/centers.js "$TMP"/data/centers.json
echo "chainsfromchina.com" > "$TMP"/CNAME         # custom domain
touch "$TMP"/.nojekyll                            # serve data/ and dot-paths as-is

# (sitemap.xml is generated further below — after the Simplified-Chinese /zh/ tree is built — so it
# can mirror every page's /zh/ twin with hreflang alternates. robots.txt (static) points crawlers here.)

# Cache-bust local CSS/JS: append a per-deploy version query to every style.css/app.js
# reference. Without this the CDN and browsers keep serving a stale stylesheet, so a redesign
# sits invisible until a manual hard refresh. perl -pi is used (not sed -i) to stay portable.
STAMP="$(date -u +%Y%m%d%H%M%S)"
# Logo cache-bust: a short content hash of all icon files. It changes only when an icon changes, so
# brand logos are cached normally but a swapped logo appears on a plain reload (no hard refresh). Each
# page carries window.CFC_ICON_V="?v=__ICONV__"; the JS appends it to every icons/<id>.png request.
ICONV="$(cat "$TMP"/icons/*.png 2>/dev/null | shasum | cut -c1-10)"
# Data cache-bust: a short content hash of the published data files. Like the logo hash, it changes
# only when the data changes, so the JSON/GeoJSON the pages fetch is cached normally but a fresh
# census (or a new register alias) appears on a plain reload — no manual hard refresh. Each page
# carries window.CFC_DATA_V="?v=__DATAV__"; the JS appends it to every data fetch (see DATAV in the
# scripts). us-states.geojson is included so a boundary update busts too.
DATAV="$(cat "$TMP"/data/*.json "$TMP"/us-states.geojson 2>/dev/null | shasum | cut -c1-10)"
find "$TMP" -name '*.html' -print0 | xargs -0 perl -pi -e \
  "s{(href=\"[\w.-]+\.css)\"}{\$1?v=$STAMP\"}g; s{(src=\"[\w.-]+\.js)\"}{\$1?v=$STAMP\"}g; s{__ICONV__}{$ICONV}g; s{__DATAV__}{$DATAV}g"

# Simplified-Chinese mirror: build the /zh/ tree from the just-stamped English pages (one shared data
# set via <base href="/">, baked [data-i18n], hreflang/canonical, /zh/-prefixed links) plus the
# /zh-strings.js runtime catalog. Runs AFTER stamping so the zh pages inherit the stamped CSS/JS, and
# BEFORE the sitemap + prerender so both pick up the zh tree. Never fail the deploy over it.
"$PY" scripts/build_zh.py "$TMP" || echo "WARNING: zh mirror build failed"

# SEO: regenerate sitemap.xml now (after build_zh) so it lists every page's English + /zh/ twin with
# hreflang alternates, with today's NY date as lastmod. Never fail the deploy over it.
"$PY" scripts/gen_sitemap.py "$TMP" || echo "WARNING: sitemap generation failed"

# SEO: pre-render a real static page per chain at /chain/<id>/index.html from the just-stamped
# chain.html template (unique title/description/canonical + crawlable body), so every chain indexes
# and ranks without Googlebot having to render the JS first. Runs AFTER stamping so the generated
# pages inherit the stamped CSS/JS versions and ICONV/DATAV. Never fail the deploy over it.
"$PY" scripts/prerender_chains.py "$TMP" || echo "WARNING: chain prerender failed"
(
  cd "$TMP"
  git init -q
  git remote add gh "$REPO"
  # Learn the current gh-pages blob SHAs (tree only, no blob contents via --filter) so the
  # push omits every unchanged file and sends just the delta. Without this, a fresh repo
  # can't dedup against the server and force-pushes the whole ~70MB tree every deploy — a
  # large single HTTPS POST that intermittently drops (curl 55/56, broken pipe / reset).
  # Fall back to a shallow fetch (downloads blobs), then to no fetch (full push) if needed.
  git fetch -q --depth=1 --filter=blob:none gh gh-pages 2>/dev/null \
    || git fetch -q --depth=1 gh gh-pages 2>/dev/null || true
  git checkout -q -b gh-pages
  git add -A
  git -c user.name="Twoshoe Labs" -c user.email="hello@twoshoelabs.com" \
      commit -q -m "Deploy $(date -u +%FT%TZ)"
  # HTTP/1.1 + large postBuffer as belt-and-braces for whatever still has to transfer.
  git -c http.version=HTTP/1.1 -c http.postBuffer=524288000 push -qf gh gh-pages
)
rm -rf "$TMP"
echo "deployed to gh-pages ($(date -u +%FT%TZ))"
