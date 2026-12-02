/*
 * Renders register.json. Deliberately plain: this is a table of claims, and any chart drawn
 * over it would imply a completeness the underlying research does not have.
 */
const esc = s => String(s ?? '').replace(/[&<>"]/g, c =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const HAS_CJK = /[㐀-鿿豈-﫿]/;   // Han ideographs (incl. Ext-A + compatibility)
const chainLabel = (c, opts = {}) => {
  // The in-market Western trading name takes precedence over the pinyin/global name: name_us for a
  // US/North-America name (TeaByDo, Naisnow, AGoodFun), else name_intl for a brand that trades
  // abroad under a different romanization without a US store (Lausanjee for 老乡鸡 Laoxiangji).
  const traded = c.name_us || c.name_intl;
  const trading = traded || c.name;
  const alias = traded && traded !== c.name ? c.name : null;
  // Only show the Chinese name when it actually IS Chinese. Some chains carry a name_zh that is just
  // their Latin name (e.g. "52TOYS", "KKV"); repeating it adds nothing, so suppress a non-CJK one.
  const zh = (c.name_zh && HAS_CJK.test(c.name_zh)) ? `<span class="zh">${esc(c.name_zh)}</span>` : '';
  // Only show the alternate romanization when it is a genuinely different name used elsewhere
  // (e.g. "ChaPanda" for the US "TeaByDo"), not when it is merely a shorter form of the trading
  // name ("Tai Er" within "Tai Er Sichuan Cuisine"). When shown, it reads in the same font as the
  // rest of the label — not the Hans face the Chinese name uses.
  const norm = s => s.toLowerCase().replace(/[^a-z0-9]/g, '');
  const redundant = alias && (norm(trading).includes(norm(alias)) || norm(alias).includes(norm(trading)));
  const also = alias && !redundant && !opts.short ? ` (${esc(alias)})` : '';
  return `${esc(trading)}${zh}${also}`;
};

const REGION_ORDER = ['East Asia', 'Southeast Asia', 'Central Asia', 'Gulf', 'Oceania', 'North America', 'Europe', 'Latin America', 'South Asia'];
// The same retail-type buckets the landing page groups its chains by, so the matrix reads the
// same way — tea with tea, toys with toys — and every chain (US or only-abroad) lands in its type.
const CAT_ORDER = ['Tea', 'Coffee', 'Ice Cream', 'Restaurants', 'Snacks & Delis', 'Bakery',
  'Grocery & Convenience', 'Apparel & Accessories', 'Beauty', 'Electronics', 'Toys & Pop Culture', 'Other'];
const CAT_BY_FORMAT = { tea: 'Tea', coffee: 'Coffee', restaurant: 'Restaurants', hotpot: 'Restaurants',
  snack: 'Snacks & Delis', bakery: 'Bakery', toys: 'Toys & Pop Culture', lifestyle: 'Toys & Pop Culture',
  convenience: 'Grocery & Convenience', supermarket: 'Grocery & Convenience', grocery: 'Grocery & Convenience',
  apparel: 'Apparel & Accessories', beauty: 'Beauty', electronics: 'Electronics', jewelry: 'Jewelry', pharmacy: 'Pharmacy & TCM' };
const CAT_OVERRIDE = { mixue: 'Ice Cream' };
let D = null;
// Every region starts folded into one narrow column, so a reader sees all the geographies at once
// and opens the ones they want (owner, 2 Dec 2026). A reader's own choice is remembered in this
// browser and wins over the default.
const FOLD_KEY = 'cfc.register.folded.v2';   // v2: the default became 'all folded'; older choices are dropped
let folded = (() => {
  try {
    const saved = JSON.parse(localStorage.getItem(FOLD_KEY) || 'null');
    if (Array.isArray(saved)) return new Set(saved);
  } catch (e) { /* storage unavailable: use the default */ }
  return null;   // no choice saved: main() folds every region once the markets are known
})();
function toggleRegion(r) {
  if (folded.has(r)) folded.delete(r); else folded.add(r);
  try { localStorage.setItem(FOLD_KEY, JSON.stringify([...folded])); } catch (e) { /* ignore */ }
  renderMatrix();
}
let M = null;   // what renderMatrix needs: { markets, chains, cells }
const catOf = c => CAT_OVERRIDE[c] || CAT_BY_FORMAT[(D.chains[c] || {}).format] || 'Other';

async function main() {
  const DATAV = (typeof window !== 'undefined' && window.CFC_DATA_V) || '';  // per-deploy data cache-bust
  D = await fetch('data/register.json' + DATAV).then(r => r.json());
  const cells = {};
  for (const e of D.entries) cells[e.chain + '/' + e.market] = e;

  const markets = Object.keys(D.markets).sort((a, b) =>
    (REGION_ORDER.indexOf(D.markets[a].region) - REGION_ORDER.indexOf(D.markets[b].region))
    || a.localeCompare(b));
  const chains = Object.keys(D.chains).sort((a, b) =>
    (D.derived.markets_present[b] || 0) - (D.derived.markets_present[a] || 0) || a.localeCompare(b));

  M = { markets, chains, cells };
  if (!folded) folded = new Set(markets.map(m => D.markets[m].region));
  renderMatrix();

  // Per-chain US store counts, taken from the SAME stores.geojson the map draws and tallied by the
  // SAME rule the map uses: OPEN outlets only (open + hand-verified sighting), with announced /
  // coming-soon held out — the governing US count for the whole site. So the register's "In the US"
  // column is identical to the US tab by construction, and updates with every deploy. See atlas.js
  // buildTally and the homepage isLocated predicate.
  const usCount = {};
  try {
    const sg = await fetch('data/stores.geojson' + DATAV).then(r => r.json());
    for (const f of (sg.features || [])) {
      const p = f.properties || {};
      if (p.chain && (p.status === 'open' || (p.kind === 'sighting' && p.status !== 'coming_soon')))
        usCount[p.chain] = (usCount[p.chain] || 0) + 1;
    }
  } catch (e) { /* no map data: US column falls back to em-dashes */ }

  usView(chains, markets, cells, usCount);
  document.getElementById('asof').textContent = t('register.asof', `Last updated ${D.as_of}.`, {date:D.as_of});
  setupRegFilter();
}

/*
 * The chains x markets grid. A folded region becomes one narrow column whose cell says in how many
 * of the region's markets the chain is present; its header is the button that opens it again.
 */
function renderMatrix() {
  const { markets, chains, cells } = M;
  // Region groups in column order, so each header spans its own markets (Europe reads as one block).
  const groups = [];
  for (const m of markets) {
    const r = D.markets[m].region;
    if (groups.length && groups[groups.length - 1].r === r) groups[groups.length - 1].ms.push(m);
    else groups.push({ r, ms: [m] });
  }
  const regName = r => t('reg.region.' + r, r);
  const head = g => {
    const shut = folded.has(g.r);
    const label = `${esc(regName(g.r))} <span class="fold-mark" aria-hidden="true">${shut ? '+' : '\u2212'}</span>`;
    const what = shut ? t('reg.fold.open', `Show the ${g.ms.length} ${regName(g.r)} markets`, { n: g.ms.length, region: regName(g.r) })
                      : t('reg.fold.close', `Fold the ${regName(g.r)} markets into one column`, { region: regName(g.r) });
    return `<th class="region${shut ? ' folded' : ''}" colspan="${shut ? 1 : g.ms.length}">` +
      `<button type="button" class="fold" data-region="${esc(g.r)}" aria-expanded="${!shut}" title="${esc(what)}">${label}</button></th>`;
  };
  const cols = groups.flatMap(g => folded.has(g.r) ? [{ fold: g }] : g.ms.map(m => ({ m })));

  let h = '<table class="reg"><thead><tr><th class="corner"></th>' + groups.map(head).join('') +
    '</tr><tr><th class="corner"></th>' +
    cols.map(col => col.fold
      ? `<th class="foldcol" title="${esc(col.fold.ms.map(m => D.markets[m].name).join(', '))}">${t('reg.fold.mkts', `${col.fold.ms.length} mkts`, { n: col.fold.ms.length })}</th>`
      : `<th title="${esc(D.markets[col.m].name)}">${esc(col.m)}</th>`).join('') +
    '</tr></thead><tbody>';
  // Rows grouped by retail type; within each type the most-widely-expanded chain leads (chains is
  // already sorted by markets present). A category band spans the whole width above its chains.
  const byCat = {};
  for (const c of chains) (byCat[catOf(c)] = byCat[catOf(c)] || []).push(c);
  const cats = [...CAT_ORDER.filter(c => byCat[c]), ...Object.keys(byCat).filter(c => !CAT_ORDER.includes(c))];
  for (const cat of cats) {
    h += `<tr class="catrow"><th class="catcell" colspan="${cols.length + 1}">${esc(t('reg.cat.'+cat, cat))}</th></tr>`;
    for (const c of byCat[cat]) {
      h += `<tr data-chain="${esc(c)}"><th class="chain">${chainLabel(D.chains[c])}</th>`;
      for (const col of cols) {
        if (col.fold) {
          const n = col.fold.ms.filter(m => (cells[c + '/' + m] || {}).status === 'present').length;
          // The number of markets the chain is present in, not a store count; styled apart from counts.
          h += `<td class="foldcell${n ? ' has' : ' c-none'}" data-fold="${esc(c + '|' + col.fold.r)}">` +
            (n ? `<span class="mk">${n}/${col.fold.ms.length}</span>` : '<span class="dotmark">\u00b7</span>') + '</td>';
        } else {
          const e = cells[c + '/' + col.m];
          h += `<td class="${cellClass(e)}" data-key="${esc(c + '/' + col.m)}">${cellText(e)}</td>`;
        }
      }
      h += '</tr>';
    }
  }
  h += '</tbody></table>';
  document.getElementById('matrix').innerHTML = h;

  for (const b of document.querySelectorAll('#matrix button.fold'))
    b.addEventListener('click', () => toggleRegion(b.dataset.region));
  for (const td of document.querySelectorAll('.reg td')) {
    td.addEventListener('pointerenter', ev => td.dataset.fold ? foldTip(ev, td.dataset.fold) : tip(ev, cells[td.dataset.key], td.dataset.key));
    td.addEventListener('pointerleave', () => { document.getElementById('tip').hidden = true; });
  }
  const box = document.getElementById('reg-filter');
  if (box && box.value) applyRegFilter(box.value);
}

// Tooltip for a folded region's cell: where the chain is present, and how to open the region.
function foldTip(ev, key) {
  const [c, r] = key.split('|');
  const ms = M.markets.filter(m => D.markets[m].region === r);
  const here = ms.filter(m => (M.cells[c + '/' + m] || {}).status === 'present').map(m => D.markets[m].name);
  const tipEl = document.getElementById('tip');
  const reg = t('reg.region.' + r, r);
  tipEl.innerHTML = `<b>${chainLabel(D.chains[c], { short: true })} · ${esc(reg)}</b>` +
    (here.length
      ? t('reg.fold.tip.in', `Present in ${here.length} of ${ms.length} markets: ${esc(here.join(', '))}.`,
          { n: here.length, of: ms.length, list: esc(here.join('\u3001')) })
      : t('reg.fold.tip.none', `Not recorded as present in any of the ${ms.length} markets.`, { of: ms.length })) +
    `<div class="meta">${t('reg.fold.tip.how', 'Click the region heading to show each market.')}</div>`;
  tipEl.hidden = false;
  tipEl.style.left = Math.min(ev.clientX + 14, innerWidth - 320) + 'px';
  tipEl.style.top = (ev.clientY + 14) + 'px';
}

// Every string a chain can be found by: its id, trading name, the alternate romanization (name_us /
// name_intl, e.g. "Lausanjee" for 老乡鸡 Laoxiangji), the Chinese name, and any explicit aliases.
function searchStr(c) {
  const us = (D.derived && D.derived.us_status) || {};
  const m = (D.chains && D.chains[c]) || us[c] || {};
  const parts = [c, m.name, m.name_us, m.name_intl, m.name_zh];
  if (Array.isArray(m.aliases)) parts.push(...m.aliases);
  return parts.filter(Boolean).join(' ').toLowerCase();
}

// Filter both the matrix and the US-reach tables by a free-text query. A category band in the matrix
// stays only while a chain beneath it is still visible, and a US-reach box hides when it empties.
function applyRegFilter(q) {
  q = (q || '').trim().toLowerCase();
  const ok = c => !q || searchStr(c).includes(q);
  let shown = 0;
  document.querySelectorAll('tr[data-chain]').forEach(tr => {
    const vis = ok(tr.dataset.chain);
    tr.hidden = !vis;
    if (vis) shown++;
  });
  const body = document.querySelector('#matrix tbody');
  if (body) {
    const kids = [...body.children];
    kids.forEach((tr, i) => {
      if (!tr.classList.contains('catrow')) return;
      let any = false;
      for (let j = i + 1; j < kids.length && !kids[j].classList.contains('catrow'); j++) {
        if (kids[j].dataset.chain && !kids[j].hidden) { any = true; break; }
      }
      tr.hidden = !any;
    });
  }
  document.querySelectorAll('#usview .usbox').forEach(box => {
    box.hidden = ![...box.querySelectorAll('tr[data-chain]')].some(tr => !tr.hidden);
  });
  const empty = document.getElementById('reg-empty');
  if (empty) empty.hidden = shown > 0;
}

function setupRegFilter() {
  const box = document.getElementById('reg-filter');
  if (!box) return;
  box.placeholder = t('register.filter.ph', box.placeholder);
  box.addEventListener('input', () => applyRegFilter(box.value));
  // Honor a ?q= query (the landing-map search links here pre-filtered for a chain that isn't on the
  // US map) or a value the browser restored on reload.
  const q0 = new URLSearchParams(location.search).get('q');
  if (q0 && !box.value) { box.value = q0; box.focus(); }
  if (box.value) applyRegFilter(box.value);
}

/*
 * The reader is American, so the first thing the page answers is "is it here yet?".
 * Chains already trading in the US sit above the ones that have only gone elsewhere — the
 * second group being the actual watchlist.
 */
function usView(chains, markets, cells, usCount) {
  const us = D.derived.us_status || {};
  const ww = (D.derived && D.derived.worldwide) || {};
  const metaOf = c => D.chains[c] || us[c] || { name: c };
  // "Here" is every chain that trades in the US, drawn from us_status (which now covers all US
  // adapters), not just the register's own international chains — so the map's US chains all show.
  // Ordered alphabetically by the name shown, so a reader can scan for one.
  const nameKey = c => String(metaOf(c).name_us || metaOf(c).name_intl || metaOf(c).name || c).toLowerCase();
  const here = Object.keys(us)
    .filter(c => us[c].status === 'collected' || us[c].status === 'present_not_collected')
    .sort((a, b) => nameKey(a).localeCompare(nameKey(b)));
  const notHere = Object.keys(D.chains).filter(c => (us[c] || {}).status === 'not_established')
    .sort((a, b) => nameKey(a).localeCompare(nameKey(b)));

  const num = n => (n != null ? Number(n).toLocaleString('en-US') : null);
  // US cell: the live count from the map (em-dash when a chain has no mapped US outlet).
  const usCell = c => {
    const n = usCount[c];
    return n ? `<td class="num">${num(n)}</td>` : `<td class="num dash">&mdash;</td>`;
  };
  // Worldwide cell: latest reported company-wide total + its as-of (blank where unknown). China
  // and overseas splits are Pro-only and never reach this page.
  const wwCell = c => {
    const w = ww[c];
    if (!w || w.n == null) return `<td class="num dash">&mdash;</td>`;
    // A "~" marks a reported figure not validated against a primary company filing.
    const fig = w.unverified
      ? `<abbr class="est" title="${t('register.us.est.t','Reported figure — not validated against a primary company filing')}">~${num(w.n)}</abbr>`
      : num(w.n);
    return `<td class="num">${fig}` +
      (w.as_of ? `<span class="asof">${t('register.us.asof', `as of ${esc(w.as_of)}`, {date:esc(w.as_of)})}</span>` : '') + `</td>`;
  };
  const body = list => list.map(c =>
    `<tr data-chain="${esc(c)}"><td class="name"><b>${chainLabel(metaOf(c))}</b></td>${usCell(c)}${wwCell(c)}</tr>`).join('');
  const table = list =>
    `<table class="ustable"><thead><tr><th>${t('register.us.th.chain','Chain')}</th>` +
    `<th class="num">${t('register.us.th.inus','In the US')}</th><th class="num">${t('register.us.th.ww','Worldwide')}</th></tr></thead>` +
    `<tbody>${body(list)}</tbody></table>`;

  document.getElementById('usview').innerHTML =
    `<section class="usbox"><h2>${t('register.us.h1','Already in the United States')}</h2>` +
    `<p class="note small">${t('register.us.note1',
      `Every Chinese chain this project tracks on the US map, A&ndash;Z. ` +
      `The <strong>In the US</strong> column is collected daily and matches the ` +
      `<a href="index.html">US map</a> exactly; <strong>Worldwide</strong> is the latest company-wide ` +
      `store total reported in filings or the press, with the date it was reported. ` +
      `A <span class="est">~</span> marks a reported figure not yet validated against a primary company filing.`)}</p>` +
    table(here) + `</section>` +
    (notHere.length ? `<section class="usbox watch"><h2>${t('register.us.h2','Expanding abroad, not yet in the US')}</h2>` +
      `<p class="note small">${t('register.us.note2',
        `The watchlist &mdash; Chinese chains that have opened outside China but ` +
        `that we have not found in the United States. If one reaches America, it moves up to the list above.`)}</p>` +
      table(notHere) + `</section>` : '');
}

function cellClass(e) {
  if (!e) return 'c-none';
  if (e.collected) return 'c-yes c-high c-collected';
  if (e.status === 'no_evidence') return 'c-noev';
  if (e.status === 'exited') return 'c-exit';
  if (e.status === 'announced') return 'c-soon';
  return 'c-yes c-' + e.confidence;
}

function cellText(e) {
  if (!e) return '<span class="dotmark">·</span>';
  if (e.status === 'no_evidence') return '–';
  if (e.status === 'exited') return '×';
  if (e.status === 'announced') return '<span class="soon" title="Announced \u2014 not yet open">\u25cb</span>';
  if (e.collected) return `${e.locations}<span class="conf c-collected">\u2605</span>`;
  const mark = e.confidence === 'high' ? '' :
    `<span class="conf c-${e.confidence}">${e.confidence === 'low' ? '??' : '?'}</span>`;
  // locations_floor: the source states a floor ("surpassed 700"), shown as 700+. Full-size, not
  // raised like the confidence mark, because it is part of the number, not a comment on it.
  return (e.locations != null ? e.locations + (e.locations_floor ? '+' : '') : 'Y') + mark;
}

function tip(ev, e, key) {
  const tipEl = document.getElementById('tip');          // (renamed from t to not shadow the i18n t())
  const [c, m] = key.split('/');
  if (!e) {
    tipEl.innerHTML = `<b>${chainLabel(D.chains[c], { short: true })} · ${esc(D.markets[m].name)}</b>` +
      `<div class="meta">${t('reg.tip.notlooked','Not looked at yet. This is not a claim of absence.')}</div>`;
  } else {
    const bits = [];
    if (e.first_opened) bits.push(t('reg.tip.firstopened', `first opened ${esc(e.first_opened)} (${esc(e.precision)})`, {date:esc(e.first_opened), precision:esc(e.precision)}));
    if (e.locations != null) bits.push(e.locations_floor && !e.collected
      ? t('reg.tip.locations_floor', `at least ${e.locations} locations as of ${esc(e.locations_as_of)}`, {n:e.locations, date:esc(e.locations_as_of)})
      : t('reg.tip.locations', `${e.locations} locations as of ${esc(e.locations_as_of)}`, {n:e.locations, date:esc(e.locations_as_of)}));
    bits.push(e.collected ? t('reg.tip.collected','collected daily, not typed') : t('reg.tip.conf', `${esc(e.confidence)} confidence`, {conf: t('reg.conf.'+e.confidence, esc(e.confidence))}));
    tipEl.innerHTML = `<b>${chainLabel(D.chains[c], { short: true })} · ${esc(D.markets[m].name)}</b>` +
      `${esc(e.status.replace('_', ' '))}: ${bits.join('; ')}` +
      (e.note ? `<div class="meta">${esc(e.note)}</div>` : '') +
      (e.sources && e.sources.length ? `<div class="meta">${t('reg.tip.sources', `${e.sources.length} source(s)`, {n:e.sources.length})}</div>`
        : `<div class="meta">${t('reg.tip.nosource','no source cited')}</div>`);
  }
  tipEl.hidden = false;
  tipEl.style.left = Math.min(ev.clientX + 14, innerWidth - 320) + 'px';
  tipEl.style.top = (ev.clientY + 14) + 'px';
}

main();
