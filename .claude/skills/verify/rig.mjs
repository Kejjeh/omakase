// A small stand-in for a browser, plus the check printer, for verify.mjs.
//
// It opens a page of the site in jsdom at its real address and runs the shipped
// scripts, unmodified, in page order. fetch() is answered from the site's own
// files and from the `family` answers the caller gives. Nothing leaves the
// machine: any other address is recorded and fails the run.
//
// Copied, not shared, into nyc-deals, nyc-food and omakase, like family.js. A
// change to one copy is worth making in the others, but nothing depends on it.
import { createRequire } from 'node:module';
import { existsSync, readFileSync, statSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import vm from 'node:vm';

const log = console.log.bind(console);

/** jsdom lives outside the repo, which has no JavaScript dependencies. Exits 2 when it is missing. */
export function loadJsdom(repo) {
  const cache = process.env.VERIFY_DEPS || join(homedir(), '.cache', `${repo}-verify`);
  if (!existsSync(join(cache, 'node_modules', 'jsdom'))) {
    console.error(`jsdom is missing. It stays outside the repo:\n  npm install --prefix "${cache}" jsdom@31`);
    process.exit(2);
  }
  const require = createRequire(join(cache, 'x.js'));
  // jsdom doesn't load another page when a link is followed; note where it would have gone (`page.wentTo`).
  const nav = require('jsdom/lib/jsdom/living/window/navigation.js');
  const { serializeURL } = require('whatwg-url');
  const { navigate } = nav;
  nav.navigate = (window, to, flags) => {
    const here = serializeURL(window._document._URL, true), there = serializeURL(to, true);
    if (here === there || to.scheme === 'javascript') { navigate(window, to, flags); return; }
    window.wentTo = serializeURL(to);
  };
  return require('jsdom');
}

/** One line per check. `done()` prints the verdict and sets the exit code. */
export function reporter() {
  let passed = 0, failed = 0;
  return {
    title: (t) => log(`\n${t}`),
    check(name, ok, got) {
      if (ok) { passed += 1; log(`  ok    ${name}`); return; }
      failed += 1;
      log(`  FAIL  ${name}${got === undefined ? '' : `\n          got: ${String(got).slice(0, 400)}`}`);
    },
    done() {
      log(`\n${passed} passed, ${failed} failed\n${failed ? 'VERIFY FAILED' : 'VERIFY PASSED'}`);
      process.exitCode = failed ? 1 : 0;
    },
  };
}

/** Markup planted in invented data. It must reach the screen as text; if an <i class="planted"> appears, escaping broke. */
export const HOSTILE = '"><i class="planted">x</i>';

export class Browser {
  /**
   * base:    the site's address, e.g. https://kejjeh.github.io/nyc-deals/
   * dirs:    folders that hold its files, searched in order (a fresh build first, then docs/)
   * family:  {path: object} for files other sites on the same origin publish. null means "answers 404".
   * foreign: {url: source} for a script the page loads from another host. null means "does not load".
   * now:     the moment the page believes it is
   */
  constructor(jsdom, { base, dirs, family = {}, foreign = {}, now, report }) {
    Object.assign(this, { jsdom, base: new URL(base), dirs, family, foreign, now, report });
    this.problems = []; this.unknown = []; this.storage = {}; this.down = new Set(); this.page = null;
    process.on('unhandledRejection', (e) => this.problems.push(`unhandled rejection: ${e?.message || e}`));
    process.on('uncaughtException', (e) => this.problems.push(`uncaught: ${e?.message || e}`));
  }

  /** The file behind one of the site's own addresses, or null. */
  file(url) {
    if (url.origin !== this.base.origin || !url.pathname.startsWith(this.base.pathname)) return null;
    let rel = decodeURIComponent(url.pathname.slice(this.base.pathname.length));
    if (rel === '' || rel.endsWith('/')) rel += 'index.html';
    return this.dirs.map((d) => join(d, rel)).find((f) => existsSync(f) && statSync(f).isFile()) || null;
  }

  async answer(input, from) {
    const url = new URL(String(input?.url ?? input), from);
    await new Promise((r) => setTimeout(r, 1));
    if (this.down.has(url.pathname)) return new Response('down', { status: 503 });
    const f = this.file(url);
    if (f) return new Response(readFileSync(f), { status: 200, headers: { 'Last-Modified': (this.now || new Date()).toUTCString() } });
    if (url.origin === this.base.origin && url.pathname in this.family) {
      const body = this.family[url.pathname];
      return body === null ? new Response('no such file', { status: 404 }) : new Response(JSON.stringify(body), { status: 200 });
    }
    this.unknown.push(url.href);
    return new Response('unknown', { status: 404 });
  }

  /** Open a page (closing the one before; localStorage carries over). */
  async open(address, { phone = false } = {}) {
    this.close();
    const url = new URL(address, this.base);
    const html = this.file(url);
    if (!html) throw new Error(`no page at ${url.href}`);
    const { JSDOM, VirtualConsole } = this.jsdom;
    const con = new VirtualConsole();
    for (const level of ['error', 'warn']) con.on(level, (...a) => this.problems.push(`console.${level}: ${a.map((x) => x?.message || x).join(' ')}`));
    con.on('jsdomError', (e) => { if (!/^Not implemented/.test(e.message)) this.problems.push(`page error: ${e.cause?.message || e.message}`); });
    const dom = new JSDOM(readFileSync(html, 'utf8'), {
      url: url.href, runScripts: 'outside-only', pretendToBeVisual: true, virtualConsole: con,
      beforeParse: (w) => {
        for (const [k, v] of Object.entries(this.storage)) w.localStorage.setItem(k, v);
        w.fetch = (input) => this.answer(input, w.document.baseURI);
        w.matchMedia = (q) => ({ matches: phone && /max-width/.test(q), media: q, addEventListener() {}, removeEventListener() {} });
        w.Element.prototype.scrollIntoView = function () { w.scrolledTo = this; };
        // No layout engine: give boxes a size, or the map would think it is 0 pixels wide.
        for (const [k, v] of [['clientWidth', 800], ['clientHeight', 600], ['offsetWidth', 800], ['offsetHeight', 600]]) {
          Object.defineProperty(w.HTMLElement.prototype, k, { value: v, configurable: true });
        }
      },
    });
    const { window } = dom;
    const context = dom.getInternalVMContext();
    if (this.now) {
      new vm.Script(`{ const Real = Date, at = ${this.now.getTime()};
        globalThis.Date = class extends Real { constructor(...a) { super(...(a.length ? a : [at])); } static now() { return at; } }; }`).runInContext(context);
    }
    const $ = (s) => window.document.querySelector(s);
    this.page = {
      window, document: window.document, $,
      $$: (s) => [...window.document.querySelectorAll(s)],
      text: (s) => ((typeof s === 'string' ? $(s) : s)?.textContent || '').replace(/\s+/g, ' ').trim(),
      click: (s) => { const e = typeof s === 'string' ? $(s) : s; if (!e) throw new Error(`nothing to click: ${s}`); e.dispatchEvent(new window.MouseEvent('click', { bubbles: true, cancelable: true })); },
      key: (s, k) => $(s).dispatchEvent(new window.KeyboardEvent('keydown', { key: k, bubbles: true, cancelable: true })),
      get wentTo() { return window.wentTo || null; },
      set: (s, v) => {
        const e = $(s); if (!e) throw new Error(`no control: ${s}`);
        e.value = v;
        if (e.value !== v) throw new Error(`${s} has no choice "${v}"`);
        for (const t of ['input', 'change']) e.dispatchEvent(new window.Event(t, { bubbles: true }));
      },
    };

    // Everything the page's HTML names must exist, and its scripts run in order.
    for (const l of this.page.$$('link[href], img[src]')) {
      const u = new URL(l.getAttribute('href') || l.getAttribute('src'), url);
      if (/^https?:/.test(u.protocol) && !this.file(u)) this.problems.push(`the page names a file that isn't there: ${u.href}`);
    }
    const load = async (tag) => {
      const src = tag.getAttribute('src');
      const at = src ? new URL(src, url) : null;
      const f = at && this.file(at);
      let code = src ? null : tag.textContent;
      if (f) code = readFileSync(f, 'utf8');
      else if (at && at.href in this.foreign) code = this.foreign[at.href];
      else if (at) this.unknown.push(at.href);
      if (code === null) { tag.dispatchEvent(new window.Event('error')); return; }
      const name = src || 'inline script';
      try {
        if (tag.type === 'module') {
          const m = new vm.SourceTextModule(code, { context, identifier: name });
          await m.link(() => { throw new Error(`${name} imports another module: teach rig.mjs to load it`); });
          await m.evaluate();
        } else new vm.Script(code, { filename: name }).runInContext(context);
      } catch (e) { this.problems.push(`${name}: ${e.message}`); }
      tag.dispatchEvent(new window.Event('load'));
    };
    const parsed = this.page.$$('script');
    new window.MutationObserver((list) => {
      for (const m of list) for (const n of m.addedNodes) if (n.tagName === 'SCRIPT') load(n);
    }).observe(window.document, { childList: true, subtree: true });
    for (const tag of parsed) await load(tag);
    return this.page;
  }

  /** Links on the open page to pages of this site that don't exist. */
  deadLinks() {
    return [...new Set(this.page.$$('a[href]').map((a) => a.href))]
      .filter((h) => { const u = new URL(h); return u.origin === this.base.origin && u.pathname.startsWith(this.base.pathname) && !this.file(u); });
  }

  close() {
    if (!this.page) return;
    const { localStorage } = this.page.window;
    this.storage = Object.fromEntries(Array.from({ length: localStorage.length }, (_, i) => [localStorage.key(i), localStorage.getItem(localStorage.key(i))]));
    this.page.window.close();
    this.page = null;
  }

  /** Wait for something to become true; a timeout is a failed check. */
  async until(name, fn, ms = 5000) {
    const end = Date.now() + ms;
    while (Date.now() < end) {
      if (fn()) { this.report.check(name, true); return; }
      await new Promise((r) => setTimeout(r, 10));
    }
    this.report.check(`${name} (waited ${ms / 1000} s)`, false, this.problems.join(' | ') || undefined);
  }

  /** Errors, unknown addresses, planted markup and "undefined" on screen, since the last call. */
  bad() {
    const bad = [...this.problems.splice(0), ...this.unknown.splice(0).map((u) => `unknown address ${u}`)];
    if (this.page) {
      const planted = this.page.$('.planted');
      if (planted) bad.push(`markup from outside data was rendered in <${planted.parentElement.tagName.toLowerCase()} class="${planted.parentElement.className}">`);
      const body = this.page.document.body.cloneNode(true);
      body.querySelectorAll('script, style').forEach((n) => n.remove());
      const junk = /.{0,40}(\bundefined\b|\bNaN\b|\[object ).{0,20}/.exec(body.textContent);
      if (junk) bad.push(`on screen: "${junk[0].trim()}"`);
    }
    return bad;
  }

  quiet(step) {
    const bad = this.bad();
    this.report.check(`${step}: no errors, unknown addresses or planted markup`, !bad.length, bad.slice(0, 4).join(' | '));
  }
}
