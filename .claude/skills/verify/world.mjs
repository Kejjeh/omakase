// Seven invented omakase counters for verify.mjs, in the shape of the files in
// scripts/data/omakase/. Only the coordinates are real, so neighborhoods can be checked.
//
// EXPECTED is worked out by hand from the rows here and the method in README.md.
// If you change a row, redo its sum. Never paste in what the page printed.
//
// The arithmetic (z = 1.96, so z*z = 3.8416):
//   Infatuation: (rating - 1) / 9 * 4 + 1.          10 -> 5.00    7.75 -> 4.00    5.5 -> 3.00
//   Yelp 5.0 from 384 reviews: every review full marks, so the lower bound is
//     1 / (1 + 3.8416/384) = 0.99010, times 4 plus 1 = 4.960
//   Google 5.0 from 10,000: 5.0 * 0.97 = 4.85, which is 0.9625 of the scale.
//     (0.962692 - 1.96 * sqrt(0.03618979 / 10000)) / 1.00038416 = 0.958595, times 4 plus 1 = 4.834
import { HOSTILE } from './rig.mjs';

export const NOW = new Date('2026-12-10T17:00:00Z');
// Shaped like Google's: 27 characters. family.json files a place under the 8 before the last, "----aoki".
const pid = (name) => `ChIJ${name.padStart(22, '-')}x`;
export const ID = { aoki: pid('aoki'), ebi: pid('ebi') };

const WEST_VILLAGE = { lat: 40.7337, lng: -74.0041 };
const ASTORIA = { lat: 40.7644, lng: -73.9235 };
const trusted = (name, id, at, more = {}) => ({ rating: null, review_count: null, google_name: name, address: '1 Example St', place_id: id, business_status: 'OPERATIONAL', ...at, ...more });
const row = (name, min_price, neighborhood) => ({ name, min_price, price_str: min_price ? `$${min_price}` : '', neighborhood, format: 'omakase', pacing: '', vibe: '' });

/** path in the scratch copy -> contents */
export const FILES = {
  'scripts/data/omakase/restaurants.json': [
    row('Aoki Counter', 100, 'Manhattan (typed by hand)'),
    row('Bento and Blade', null, 'Manhattan (typed by hand)'),
    row('Chidori', 100, 'Manhattan (Somewhere)'),
    row('Daikon Room', 100, 'Manhattan (Somewhere)'),
    row('Ebi House', 100, 'Queens'),
    row('Fugu Lane', 250, 'Manhattan (typed by hand)'),
    row('Goma', null, 'Queens'),
  ],
  'scripts/data/omakase/ratings_cache.json': {
    'Aoki Counter': trusted('Aoki Counter', ID.aoki, WEST_VILLAGE, { rating: 5.0, review_count: 10000, fetched_at: '2026-11-30T23:30:00Z' }),
    'Bento and Blade': trusted('Bento and Blade', pid('bento'), WEST_VILLAGE, { fetched_at: '2026-07-01T00:30:00Z' }),
    // Google answered with somebody else's business: its rating must not count.
    Chidori: trusted(`Totally Other Grill ${HOSTILE}`, pid('grill'), WEST_VILLAGE, { rating: 3.1, review_count: 900, fetched_at: '2025-03-01T12:00:00Z' }),
    'Daikon Room': trusted('Harbor Pizza', pid('harbor'), { lat: null, lng: null }, { rating: 4.9, review_count: 5000, fetched_at: '2026-12-09T12:00:00Z' }),
    'Ebi House': trusted('Ebi House', ID.ebi, ASTORIA, { rating: 5.0, review_count: 10000, business_status: 'CLOSED_PERMANENTLY', fetched_at: '2026-09-01T12:00:00Z' }),
    'Fugu Lane': trusted('Fugu Lane', pid('fugu'), WEST_VILLAGE),
    Goma: trusted('Goma', pid('goma'), ASTORIA),
  },
  'scripts/data/omakase/yelp_cache.json': {
    'Aoki Counter': { yelp_rating: 5.0, review_count: 384 },
    Chidori: { yelp_rating: 5.0, review_count: 384 },
  },
  'scripts/data/omakase/infatuation_cache.json': {
    'Aoki Counter': { rating: 10 }, 'Bento and Blade': { rating: 7.75 }, 'Ebi House': { rating: 10 }, 'Fugu Lane': { rating: 10 }, Goma: { rating: 5.5 },
  },
  'scripts/data/omakase/user_state.json': { 'Aoki Counter': { visited: true, subway_walk_min: 4, nearest_456: 'Example St' } },
  'research_input/omakase/specialties.json': [{ name: 'Fugu Lane', ayce_wagyu_offered: true, ayce_wagyu_notes: `Ask first ${HOSTILE}` }],
};

const FAMILY = 'https://kejjeh.github.io/';
/** What the owner's other sites publish. family.json joins them and is read first: 8 characters a place, then per
 *  site a number a place (0 = no label, else 1 + its place in `values`). When it can't be had, each site's own file
 *  is read; the score there is an older one, so a check can tell which was read. Two are missing on purpose: badges are extra. */
const SITES = { eats: { name: 'NYC Eats', url: `${FAMILY}nyc-eats/#place={place_id}` }, omakase: { name: 'Omakase list', url: `${FAMILY}omakase/omakase/#place={place_id}` } };
export const FAMILY_FILES = {
  '/nyc-food/family.json': { sites: SITES, ids: '-----ebi' + '----aoki',
    labels: { eats: { values: [`NYC Eats score 4.50 ${HOSTILE}`], at: [0, 1] }, omakase: { values: ['Omakase list #1 of 6', 'Omakase list #2 of 6'], at: [2, 1] } } },
  '/nyc-deals/links.json': { sites: SITES, places: { [ID.aoki]: { eats: 'NYC Eats score 4.40', omakase: 'Omakase list #1 of 6' } } },
  '/nyc-health-grades/grades.json': null,
  '/nyc-food/places.json': null,
};

export const EXPECTED = {
  // Opening filters: $200 or less, rated, not closed. An unknown price is not "$200 or less".
  opening: ['Chidori', 'Aoki Counter'],                 // 4.96 (Yelp alone); 4.92
  // The oldest and newest Google answer the list trusts: Bento's and Aoki's. Chidori's older one and
  // Daikon's newer one were other businesses.
  checked: 'NYC Restaurants • Multi-source Ratings • Google checked July to November 2026',
  average: '4.94',                                      // (4.960 + 4.924) / 2
  bestValue: 'Aoki Counter',                            // Chidori scores higher but on one source only
  // Aoki: 0.35 * 4.834 + 0.45 * 4.960 + 0.20 * 5.00 = 4.924. At $100 the value score equals the rating.
  // Fourth of the six rated: (4 - 1) / (6 - 1) = 60%.
  aoki: ['Manhattan (West Village)', '$100', '4.92', '4.83', '4.96', '5.00', 'G+Y+I', '4.92', '60%', '4m', '-'],
  daikonHood: 'Manhattan (Somewhere) (unverified)',
  // Ebi, closed: (0.35 * 4.834 + 0.20 * 5.00) / 0.55 = 4.895
  everything: ['Fugu Lane 5.00', 'Chidori 4.96', 'Aoki Counter 4.92', 'Ebi House 4.89', 'Bento and Blade 4.00', 'Goma 3.00', 'Daikon Room -'],
  // [what a person picks, the names left], from everything
  filters: [
    [{ 'f-borough': 'Queens' }, ['Ebi House', 'Goma']],
    [{ 'f-borough': 'Queens', 'f-closed': 'yes' }, ['Goma']],
    [{ 'f-price-max': '100' }, ['Chidori', 'Aoki Counter', 'Ebi House', 'Daikon Room']],
    [{ 'f-sources': '2' }, ['Aoki Counter', 'Ebi House']],
    [{ 'f-visited': 'yes' }, ['Aoki Counter']],
    [{ 'f-walk-max': '5' }, ['Aoki Counter']],
    [{ 'f-specialty': 'ayce_wagyu' }, ['Fugu Lane']],
    [{ 'f-price-max': '0' }, []],
  ],
  byPrice: 'Fugu Lane',            // dearest first
  noPrice: ['Bento and Blade', 'Goma'],     // last whichever way the column sorts
};
