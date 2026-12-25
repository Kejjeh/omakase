// Runs the real pipeline on the invented counters in world.mjs, then opens the
// real dashboard on what it wrote and uses it the way a person would. Then opens
// all six dashboards on the data that is committed now.
//
//   node .claude/skills/verify/verify.mjs
//
// Offline and free. There is no layout engine here, so it cannot see CSS or the
// chart itself; SKILL.md step 4 covers that.
// Exit 0 all passed, 1 a check failed, 2 a tool is missing.
import { spawnSync } from 'node:child_process';
import { cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { Browser, loadJsdom, reporter } from './rig.mjs';
import { EXPECTED, FAMILY_FILES, FILES, ID, NOW } from './world.mjs';

process.exitCode = 1;       // until done() says otherwise: a run that dies early has not passed
process.env.TZ = 'UTC';
const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..', '..');
const BASE = 'https://kejjeh.github.io/omakase/';
const jsdom = loadJsdom('omakase');
const python = [process.env.PYTHON, 'python3', 'python'].filter(Boolean).find((p) => spawnSync(p, ['-c', 'import openpyxl']).status === 0);
if (!python) { console.error('Python with openpyxl is missing: pip install -r requirements.txt (or set PYTHON to its path).'); process.exit(2); }

// The chart library comes from another host. This stands in for it and keeps what it was asked to draw.
const CHART_URL = 'https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js';
const CHART = 'globalThis.Chart = class { constructor(at, o) { Object.assign(this, o); globalThis.drawn = this; } update() {} };';

const report = reporter();
const { check } = report;
const scratch = mkdtempSync(join(tmpdir(), 'omakase-verify-'));

const rows = (page) => page.$$('#data-table tbody tr').filter((r) => r.cells.length > 1);
const name = (row) => row.cells[0].firstChild.textContent.trim();
const names = (page) => rows(page).map(name);
const cells = (page, row) => [...row.cells].slice(1).map((c) => page.text(c));
const open = { 'f-borough': '', 'f-price-max': '', 'f-sources': '0', 'f-visited': '', 'f-walk-max': '', 'f-specialty': '', 'f-closed': '' };
function pick(page, choices) { for (const [id, v] of Object.entries(choices)) if (page.$(`#${id}`) && page.$(`#${id}`).value !== v) page.set(`#${id}`, v); }
const DASHBOARD = `${BASE}omakase/`;
const BUILT = [join(scratch, 'docs'), join(ROOT, 'docs')];

try {
  if (pipeline()) { await readList(); await linkAndMap(); await troubles(); }
  await committedLists();
} catch (e) {
  check('the run gets to the end', false, e?.stack || e);
} finally {
  rmSync(scratch, { recursive: true, force: true });
}
report.done();

/* ---------- the pipeline ---------- */

function pipeline() {
  report.title('Score seven invented counters');
  // The pipeline writes beside itself, so a scratch copy keeps the repo clean. The real data and caches stay behind.
  const data = join(ROOT, 'scripts', 'data');
  cpSync(join(ROOT, 'scripts'), join(scratch, 'scripts'), { recursive: true, filter: (f) => f !== data && !f.startsWith(data + sep) && !f.endsWith('config.py') });
  for (const [path, body] of Object.entries(FILES)) {
    mkdirSync(dirname(join(scratch, path)), { recursive: true });
    writeFileSync(join(scratch, path), JSON.stringify(body));
  }
  symlinkSync(join(data, 'geo'), join(scratch, 'scripts', 'data', 'geo'), 'junction');
  // The run also puts each list's length on the site's front page.
  const front = join(scratch, 'docs', 'index.html');
  mkdirSync(dirname(front), { recursive: true });
  cpSync(join(ROOT, 'docs', 'index.html'), front);
  const counts = () => [...readFileSync(front, 'utf8').matchAll(/<a href="(\w+)\/" class="cuisine-card">.*?(\d+) restaurants/gs)].map((m) => [m[1], m[2]]);
  const before = counts();
  const env = { ...process.env, PYTHONUTF8: '1' };
  const run = spawnSync(python, ['scripts/run.py', '--cuisine', 'omakase', '--strict'], { cwd: scratch, encoding: 'utf8', env });
  check('run.py finishes', run.status === 0, run.stderr || run.stdout);
  if (run.status !== 0) return false;
  same('the front page now says 7 for this list, and the others are left alone', counts(), before.map(([list, n]) => [list, list === 'omakase' ? '7' : n]));
  check('the front page has a card for each of the six lists', before.length === 6, before);
  check('it says whose Google rating it withheld', /excluded: 2 untrusted Google reading\(s\) \(2 name_mismatch\)/.test(run.stdout) && /no trusted source left for 1: Daikon Room/.test(run.stdout), run.stdout);
  const excel = spawnSync(python, ['-c', "import openpyxl; rows = list(openpyxl.load_workbook('Omakase_Ratings.xlsx').active.iter_rows(values_only=True)); rating, why = rows[0].index('Adj. Rating'), rows[0].index('Excluded Sources'); [print(r[0], r[rating], r[why] or '', sep='|') for r in rows[1:]]"], { cwd: scratch, encoding: 'utf8', env });
  check('the Excel file has the same ratings and says why one was left out', /^Aoki Counter\|4\.924\|\s*$/m.test(excel.stdout) && /^Chidori\|4\.96\|Google rating 3\.1 excluded/m.test(excel.stdout), excel.stdout || excel.stderr);
  return true;
}

/* ---------- the dashboard ---------- */

function browser(dirs, chart = CHART) { return new Browser(jsdom, { base: BASE, dirs, family: { ...FAMILY_FILES }, foreign: { [CHART_URL]: chart }, now: NOW, report }); }
function same(name, got, want) { check(name, JSON.stringify(got) === JSON.stringify(want), JSON.stringify(got)); }

async function readList() {
  report.title('Read the list, filter it and sort it');
  const b = browser(BUILT);
  let page = await b.open(DASHBOARD);
  await b.until("the table fills, with another site's badge", () => /NYC Eats score 4\.50/.test(page.text('#data-table')));
  same('it opens on rated, open places at $200 or less, best first', names(page), EXPECTED.opening);
  same('the headline figures', ['#stat-count', '#stat-avg-rating', '#stat-avg-price', '#stat-best-value'].map((s) => page.text(s)), ['2', EXPECTED.average, '$100', EXPECTED.bestValue]);
  const [chidori, aoki] = rows(page);
  same('each source, the blend, value and rank of one row', cells(page, aoki), EXPECTED.aoki);
  check('it is marked visited, and only the other site is linked', /✓/.test(page.text(aoki.cells[0])) && [...aoki.querySelectorAll('.family a')].map((a) => a.href).join() === `https://kejjeh.github.io/nyc-eats/#place=${ID.aoki}`, page.text(aoki));
  check('a withheld Google rating is said and explained', cells(page, chidori)[3] === '-' && /G EXCLUDED/.test(page.text(chidori)) && /Totally Other Grill/.test(chidori.querySelector('.excluded-badge').title), page.text(chidori));
  check('the chart is given the same two', page.window.drawn?.data.datasets[0].data.map((d) => d.label).sort().join() === 'Aoki Counter,Chidori');
  same('the date is that of the Google ratings the list trusts', page.text('.masthead-meta'), EXPECTED.checked);
  b.quiet('opening');

  pick(page, open);
  same('with every filter open, all seven, unrated last', rows(page).map((r) => `${name(r)} ${cells(page, r)[2]}`), EXPECTED.everything);
  check('the average says how many it covers', page.text('#stat-rating-note') === 'over 6 of 7 rated', page.text('#stat-rating-note'));
  check('closed and unrated rows are labelled', /CLOSED/.test(page.text(rows(page)[3])) && /UNRATED/.test(page.text(rows(page)[6])));
  check('a place with no location says its label is unverified', cells(page, rows(page)[6])[0] === EXPECTED.daikonHood, cells(page, rows(page)[6])[0]);
  for (const [picked, want] of EXPECTED.filters) {
    pick(page, { ...open, ...picked });
    same(`filter ${Object.entries(picked).map(([k, v]) => `${k.slice(2)}=${v}`).join(' ')}: ${want.length}`, names(page), want);
  }
  check('an empty result says so', /No restaurants match these filters/.test(page.text('#data-table tbody')));
  pick(page, open);
  b.quiet('filters');

  page.click('th[data-col="min_price"]');
  const dearest = names(page);
  page.key('th[data-col="min_price"]', 'Enter');
  const cheapest = names(page);
  check('a column sorts by click and by keyboard', dearest[0] === EXPECTED.byPrice && cheapest[0] !== EXPECTED.byPrice && cheapest.at(-3) === EXPECTED.byPrice && page.$('th[data-col="min_price"]').getAttribute('aria-sort') === 'ascending', `${dearest} / ${cheapest}`);
  same('an unknown price sorts last both ways', [dearest, cheapest].map((l) => l.slice(-2).sort()), [EXPECTED.noPrice, EXPECTED.noPrice]);
  page.click('#theme-toggle');
  page = await b.open(DASHBOARD);
  check('dark mode is remembered', page.document.documentElement.classList.contains('dark-mode'));
  await b.until('and the list still opens', () => names(page).length === 2);
  b.quiet('sorting and theme');
  b.close();
}

async function linkAndMap() {
  report.title('Follow a link from another site, then use the map');
  const b = browser(BUILT);
  let page = await b.open(`${DASHBOARD}#place=${ID.ebi}`);
  const dots = () => page.$$('#map .leaflet-overlay-pane path');
  await b.until('the link opens that restaurant, though it is closed', () => names(page).join() === 'Ebi House' && !page.$('#place-note').hidden);
  page.click('#place-note a');
  await b.until('"Show all restaurants" goes back to the list', () => names(page).join() === EXPECTED.opening.join() && page.$('#place-note').hidden);
  await b.until('the map shows only a trusted location, and counts the other', () => dots().length === 1 && /^1 of 2 aren't on the map/.test(page.text('#map-note')));
  page.click(dots()[0]);
  check('a dot opens its card', /^Aoki Counter ?Manhattan \(West Village\) ?Composite 4\.92 · top 40% of this list · G\+Y\+I ?\$100 ?Visited/.test(page.text('.leaflet-popup .rm-pop')), page.text('.leaflet-popup'));
  pick(page, open);
  await b.until('filters apply to the map', () => dots().length === 5);
  page.click('[data-engine="google"]');
  await b.until('the Google map opens in its own page', () => /google-map\.html/.test(page.$('#gmap').getAttribute('src') || '') && !page.$('#gmap').hidden && page.$('#map').hidden);
  page.click('#map-toggle');
  check('the map can be hidden', page.$('#map-box').hidden && page.text('#map-toggle') === 'Show map');
  b.quiet('link and map');
  page = await b.open(`${DASHBOARD}#place=nobody-knows-this`);
  await b.until('an unknown link shows the whole list', () => names(page).length === 2);
  check('and the map stays hidden on the next visit', page.$('#map-box').hidden);
  b.quiet('return visit');
  b.close();
}

async function troubles() {
  report.title('When something is down');
  const b = browser(BUILT, null);
  b.down.add('/nyc-food/family.json');
  let page = await b.open(DASHBOARD);
  await b.until("without the joined badge file, each site's own file is read", () => /NYC Eats score 4\.40/.test(page.text('#data-table')));
  b.down.add('/nyc-deals/links.json');
  page = await b.open(DASHBOARD);
  await b.until('without the chart library or the other sites the list still works', () => names(page).length === 2);
  check('and the chart says why it is missing', /chart unavailable/.test(page.text('.chart-container')));
  b.quiet('no chart');
  b.down.add('/omakase/omakase/data.json');
  page = await b.open(DASHBOARD);
  await b.until('without its data the page says so', () => /Failed to load data\.json/.test(page.text('body')));
  b.problems.length = 0;      // it also logs the failure, on purpose
  b.close();
}

/** "July to November 2026": the first and last month a list's trusted Google ratings were read. */
function months(data) {
  const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  const read = data.filter((r) => r.google_trusted && r.google_checked).map((r) => r.google_checked.slice(0, 7)).sort();
  const [[y1, m1], [y2, m2]] = [read[0], read.at(-1)].map((d) => d.split('-').map(Number));
  const end = `${MONTHS[m2 - 1]} ${y2}`;
  if (y1 === y2 && m1 === m2) return end;
  return `${MONTHS[m1 - 1]}${y1 === y2 ? '' : ` ${y1}`} to ${end}`;
}

async function committedLists() {
  report.title('Open every committed list');
  const b = browser([join(ROOT, 'docs')]);
  b.storage['rankings.map.open'] = 'no';      // the map was used above; drawing 877 dots per filter is slow here
  let page = await b.open(BASE);
  const cards = page.$$('a.cuisine-card').filter((a) => a.href.startsWith(BASE)).map((a) => ({ href: a.href, says: parseInt(page.text(a.querySelector('.cuisine-count')), 10) }));
  check('the front page links six lists', cards.length === 6 && !b.deadLinks().length, `${cards.length}; ${b.deadLinks()}`);
  for (const { href, says } of cards) {
    const list = href.slice(BASE.length, -1);
    const data = JSON.parse(readFileSync(join(ROOT, 'docs', list, 'data.json'), 'utf8'));
    page = await b.open(href);
    for (let i = 0; i < 300 && page.$('#f-borough').options.length < 2; i += 1) await new Promise((r) => setTimeout(r, 10));
    pick(page, open);
    const ratings = rows(page).map((r) => parseFloat(cells(page, r)[2])).filter((n) => !Number.isNaN(n));
    const bad = b.bad();
    if (data.length !== says) bad.push(`the front page says ${says}`);
    if (rows(page).length !== data.length) bad.push(`${rows(page).length} rows for ${data.length} restaurants`);
    const dated = page.text('.masthead-meta').split(' • ').at(-1);
    if (dated !== `Google checked ${months(data)}`) bad.push(`it says "${dated}", the rows say ${months(data)}`);
    if (ratings.some((n, i) => i && n > ratings[i - 1])) bad.push('not in rating order');
    check(`${list}: all ${data.length}, best first, dated by its rows, no errors`, !bad.length, bad.slice(0, 4).join(' | '));
  }
  b.close();
}
