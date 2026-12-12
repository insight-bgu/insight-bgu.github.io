"""Accessibility check of the built site (dist/): the parts of WCAG 2.0 and 2.1 level AA that a
machine can test, plus a pass with the keyboard. It backs the accessibility statement, so run it
after changing a template, the stylesheet or the script, and before changing the date in
`accessibility.checked` in data/site.yml. It does not replace testing with a screen reader.

    python build.py
    pip install playwright && playwright install chromium      (once)
    python scripts/check_accessibility.py

Checks every page at 1280 px and at 320 px, in the light theme and, when the site has one
(`night` in data/site.yml), in the dark theme as well:
  structure   lang, title, one h1, heading order, landmarks, skip link, duplicate ids, broken ARIA refs
  names       every link, button and form control has an accessible name; images have alt
  contrast    text against its background (4.5:1, or 3:1 for large text)
              and the hint (placeholder) inside an empty field against the field (4.5:1)
  keyboard    every tab stop shows a visible focus ring and is not hidden or covered
  reflow      no sideways scrolling at 320 px; text survives the WCAG text-spacing overrides
  targets     pointer targets of at least 24 x 24 px (WCAG 2.2), inline text links excepted
"""
from __future__ import annotations

import collections
import functools
import http.server
import pathlib
import sys
import threading

from playwright.sync_api import sync_playwright

PAGE_JS = r"""
() => {
  const out = [];
  const add = (rule, el, note) => out.push({rule, where: el ? describe(el) : '', note: note || ''});
  const describe = (el) => {
    let s = el.tagName.toLowerCase();
    if (el.id) s += '#' + el.id;
    const c = (el.getAttribute('class') || '').trim().split(/\s+/).filter(Boolean).slice(0, 2).join('.');
    if (c) s += '.' + c;
    const t = (el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 40);
    return s + (t ? ' "' + t + '"' : '');
  };
  const visible = (el) => {
    if (!el.getClientRects().length) return false;
    const cs = getComputedStyle(el);
    return cs.visibility !== 'hidden' && cs.display !== 'none';
  };
  const hiddenFromAT = (el) => !!el.closest('[aria-hidden="true"], [hidden]');

  // ---- document
  const html = document.documentElement;
  if (!html.getAttribute('lang')) add('html-lang', html);
  if (!document.title.trim()) add('title', html);
  const vp = document.querySelector('meta[name=viewport]');
  if (vp && /user-scalable\s*=\s*(no|0)|maximum-scale\s*=\s*1(\.0)?\b/.test(vp.content)) add('viewport-zoom', vp, vp.content);
  const isRedirect = !!document.querySelector('meta[http-equiv=refresh]');
  if (!isRedirect) {
    const h1 = document.querySelectorAll('h1');
    if (h1.length !== 1) add('h1-count', html, String(h1.length));
    let prev = 0;
    document.querySelectorAll('h1,h2,h3,h4,h5,h6').forEach(h => {
      if (hiddenFromAT(h) || !visible(h)) return;
      const lv = +h.tagName[1];
      if (prev && lv > prev + 1) add('heading-skip', h, 'h' + prev + ' -> h' + lv);
      if (!h.textContent.trim() && !h.querySelector('img[alt]')) add('heading-empty', h);
      prev = lv;
    });
    if (document.querySelectorAll('main').length !== 1) add('landmark-main', html);
    if (!document.querySelector('header')) add('landmark-header', html);
    if (!document.querySelector('footer')) add('landmark-footer', html);
    const navs = [...document.querySelectorAll('nav')];
    const navNames = navs.map(n => n.getAttribute('aria-label') || (n.getAttribute('aria-labelledby') && document.getElementById(n.getAttribute('aria-labelledby'))?.textContent) || '');
    if (navs.length > 1) navs.forEach((n, i) => { if (!navNames[i]) add('nav-unnamed', n); else if (navNames.indexOf(navNames[i]) !== i) add('nav-duplicate-name', n, navNames[i]); });
    const firstLink = document.querySelector('a[href]');
    if (!firstLink || !/^#/.test(firstLink.getAttribute('href')) || !document.getElementById(firstLink.getAttribute('href').slice(1))) add('skip-link', firstLink || html);
    // content outside landmarks
    [...document.body.children].forEach(ch => { if (!['HEADER', 'MAIN', 'FOOTER', 'SCRIPT', 'A', 'NAV', 'NOSCRIPT'].includes(ch.tagName) && visible(ch) && ch.textContent.trim()) add('outside-landmark', ch); });
  }
  // ---- ids and ARIA references
  const ids = {};
  document.querySelectorAll('[id]').forEach(e => { ids[e.id] = (ids[e.id] || 0) + 1; });
  Object.keys(ids).forEach(k => { if (ids[k] > 1) add('duplicate-id', document.getElementById(k), k); });
  ['aria-labelledby', 'aria-describedby', 'aria-controls', 'aria-owns'].forEach(attr => document.querySelectorAll('[' + attr + ']').forEach(e => e.getAttribute(attr).split(/\s+/).forEach(id => { if (id && !document.getElementById(id)) add('aria-broken-ref', e, attr + '=' + id); })));
  document.querySelectorAll('label[for]').forEach(l => { if (!document.getElementById(l.htmlFor)) add('label-broken-for', l, l.htmlFor); });
  document.querySelectorAll('[tabindex]').forEach(e => { if (+e.getAttribute('tabindex') > 0) add('tabindex-positive', e); });
  document.querySelectorAll('[role]').forEach(e => { if (!/^(button|link|list|listitem|navigation|main|banner|contentinfo|region|img|presentation|none|status|alert|tablist|tab|tabpanel|group|search|complementary|heading|dialog|switch|checkbox|radio|radiogroup|menu|menuitem|separator|note|figure|article|form|table|row|cell|columnheader|rowheader|toolbar|progressbar|tooltip|log|marquee|timer|application|document|feed|math|definition|term|directory|grid|gridcell|listbox|option|combobox|textbox|searchbox|slider|spinbutton|scrollbar|tree|treeitem|treegrid|menubar|menuitemcheckbox|menuitemradio|alertdialog)$/.test(e.getAttribute('role'))) add('aria-role-invalid', e, e.getAttribute('role')); });
  document.querySelectorAll('[aria-hidden="true"]').forEach(e => { if (e.matches('a[href],button,input,select,textarea,[tabindex]:not([tabindex="-1"])') || e.querySelector('a[href],button:not([disabled]),input,select,textarea,[tabindex]:not([tabindex="-1"])')) { const f = e.matches('a[href],button') ? e : e.querySelector('a[href],button:not([disabled]),input,select,textarea,[tabindex]:not([tabindex="-1"])'); if (f && visible(f) && f.getAttribute('tabindex') !== '-1') add('aria-hidden-focusable', f); } });

  // ---- names
  const textOf = (el) => {
    let s = '';
    const walk = (n) => {
      if (n.nodeType === 3) { s += n.nodeValue; return; }
      if (n.nodeType !== 1) return;
      if (n.getAttribute('aria-hidden') === 'true' || n.hidden) return;
      const cs = getComputedStyle(n);
      if (cs.display === 'none' || cs.visibility === 'hidden') return;
      if (n.getAttribute('aria-label')) { s += ' ' + n.getAttribute('aria-label') + ' '; return; }
      if (n.tagName === 'IMG') { s += ' ' + (n.getAttribute('alt') || '') + ' '; return; }
      if (n.tagName === 'SVG' || n.tagName === 'svg') { const t = n.querySelector('title'); s += t ? ' ' + t.textContent + ' ' : ''; return; }
      n.childNodes.forEach(walk);
    };
    walk(el);
    return s.replace(/\s+/g, ' ').trim();
  };
  const nameOf = (el) => {
    const lb = el.getAttribute('aria-labelledby');
    if (lb) { const t = lb.split(/\s+/).map(id => document.getElementById(id)?.textContent || '').join(' ').trim(); if (t) return t; }
    if (el.getAttribute('aria-label')) return el.getAttribute('aria-label').trim();
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(el.tagName)) {
      if (el.id) { const l = document.querySelector('label[for="' + CSS.escape(el.id) + '"]'); if (l && l.textContent.trim()) return l.textContent.trim(); }
      const wrap = el.closest('label'); if (wrap && textOf(wrap)) return textOf(wrap);
      if (el.type === 'submit' || el.type === 'button') return el.value || '';
      return (el.getAttribute('title') || '').trim();
    }
    return textOf(el) || (el.getAttribute('title') || '').trim();
  };
  const names = {};
  document.querySelectorAll('a[href], button, input:not([type=hidden]), select, textarea, summary, [role=button], [role=link]').forEach(el => {
    if (hiddenFromAT(el) || !visible(el)) return;
    const n = nameOf(el);
    if (!n) { add(el.tagName === 'A' ? 'link-name' : /^(INPUT|SELECT|TEXTAREA)$/.test(el.tagName) ? 'control-label' : 'button-name', el, el.outerHTML.slice(0, 110)); return; }
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(el.tagName) && !el.getAttribute('aria-label') && !el.getAttribute('aria-labelledby') && !(el.id && document.querySelector('label[for="' + CSS.escape(el.id) + '"]')) && !el.closest('label')) add('control-label-weak', el, 'named only by title/placeholder');
    if (el.tagName === 'A') {
      if (/^(here|click here|more|read more|link|this|details)$/i.test(n)) add('link-generic', el, n);
      const key = n.toLowerCase();
      (names[key] = names[key] || new Set()).add(el.href.split('#')[0]);
    }
  });
  const ambiguous = Object.keys(names).filter(k => names[k].size > 1);
  if (ambiguous.length) out.push({rule: 'link-same-name-different-target', where: '', note: ambiguous.slice(0, 8).map(k => k + ' x' + names[k].size).join(' | ')});
  document.querySelectorAll('[onclick], [role=button]').forEach(e => { if (!e.matches('a[href],button,input,select,textarea,summary') && e.getAttribute('tabindex') === null) add('click-not-focusable', e); });

  // ---- images, media, tables, frames
  document.querySelectorAll('img').forEach(i => {
    if (!i.hasAttribute('alt')) { add('img-alt-missing', i, i.getAttribute('src')); return; }
    const a = i.getAttribute('alt');
    if (/\.(png|jpe?g|gif|svg|webp)$/i.test(a) || /^(image|photo|picture|img)\b/i.test(a.trim())) add('img-alt-suspicious', i, a);
    if (a.length > 160) add('img-alt-long', i, String(a.length));
    const link = i.closest('a');
    if (link && !a && !nameOf(link) && !(hiddenFromAT(link) && link.getAttribute('tabindex') === '-1')) add('img-link-no-name', i);
  });
  document.querySelectorAll('svg').forEach(s => { if (!hiddenFromAT(s) && !s.getAttribute('role') && !s.querySelector('title') && !s.getAttribute('aria-label') && visible(s) && !s.closest('a,button')) add('svg-untitled', s); });
  document.querySelectorAll('iframe').forEach(f => { if (!f.title) add('iframe-title', f); });
  document.querySelectorAll('video, audio').forEach(v => { if (v.autoplay) add('media-autoplay', v); if (v.tagName === 'VIDEO' && !v.querySelector('track')) add('video-captions', v); });
  document.querySelectorAll('table').forEach(t => { if (!t.querySelector('th')) add('table-headers', t); });
  document.querySelectorAll('li').forEach(li => { if (!li.parentElement.matches('ul,ol,menu')) add('list-structure', li); });
  document.querySelectorAll('ul,ol').forEach(l => { [...l.children].forEach(c => { if (!c.matches('li,script,template')) add('list-child', c); }); });
  document.querySelectorAll('marquee, blink').forEach(e => add('moving-content', e));
  // language of parts: Hebrew or Arabic text needs lang
  const tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let node; const seenLang = new Set();
  while ((node = tw.nextNode())) {
    if (/[֐-׿؀-ۿ]/.test(node.nodeValue)) { const p = node.parentElement; const l = p.closest('[lang]')?.getAttribute('lang') || ''; if (!/^(he|ar|iw)/.test(l) && !seenLang.has(p)) { seenLang.add(p); add('lang-of-part', p, node.nodeValue.trim().slice(0, 30)); } }
  }

  // ---- contrast
  const parse = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[,\/\s]+/).filter(Boolean).map(Number); return {r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1}; };
  const over = (top, under) => ({r: top.r * top.a + under.r * (1 - top.a), g: top.g * top.a + under.g * (1 - top.a), b: top.b * top.a + under.b * (1 - top.a), a: 1});
  const lum = (c) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
  const ratio = (a, b) => { const l1 = lum(a), l2 = lum(b); return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05); };
  const bgOf = (el) => {
    const layers = []; let image = false; let e = el;
    while (e && e.nodeType === 1) {
      const cs = getComputedStyle(e);
      if (cs.backgroundImage && cs.backgroundImage !== 'none') image = true;
      const c = parse(cs.backgroundColor);
      if (c && c.a > 0) { layers.push(c); if (c.a >= 1) break; }
      e = e.parentElement;
    }
    let base = {r: 255, g: 255, b: 255, a: 1};
    for (let i = layers.length - 1; i >= 0; i--) base = over(layers[i], base);
    return {color: base, image};
  };
  const seen = new Set();
  const tw2 = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while ((node = tw2.nextNode())) {
    if (!node.nodeValue.trim()) continue;
    const el = node.parentElement;
    if (!el || seen.has(el) || hiddenFromAT(el) || !visible(el)) continue;
    if (el.closest('script,style,noscript,canvas,svg')) continue;
    seen.add(el);
    const r = el.getBoundingClientRect(); if (r.width < 1 || r.height < 1) continue;
    const cs = getComputedStyle(el);
    if (parseFloat(cs.opacity) === 0) continue;
    let fg = parse(cs.color); if (!fg) continue;
    const bg = bgOf(el);
    let op = 1; for (let e = el; e && e.nodeType === 1; e = e.parentElement) op *= parseFloat(getComputedStyle(e).opacity);
    fg = over({...fg, a: fg.a * op}, bg.color);
    const size = parseFloat(cs.fontSize), bold = parseInt(cs.fontWeight, 10) >= 700;
    const large = size >= 24 || (size >= 18.66 && bold);
    const cr = ratio(fg, bg.color);
    if (cr < (large ? 3 : 4.5) - 0.005) out.push({rule: bg.image ? 'contrast-over-image' : 'contrast', where: describe(el), note: cr.toFixed(2) + ':1 ' + cs.color + ' on rgb(' + [bg.color.r, bg.color.g, bg.color.b].map(Math.round).join(',') + ') ' + Math.round(size) + 'px' + (bold ? ' bold' : '')});
  }
  // form control boundaries (non-text contrast 3:1)
  document.querySelectorAll('input:not([type=hidden]), select, textarea').forEach(el => {
    if (!visible(el)) return; const cs = getComputedStyle(el);
    const border = parse(cs.borderTopColor), inner = parse(cs.backgroundColor), outer = bgOf(el.parentElement).color;
    const innerC = inner && inner.a > 0 ? over(inner, outer) : outer;
    const hasBorder = parseFloat(cs.borderTopWidth) > 0 && border && border.a > 0;
    const edge = hasBorder ? ratio(over(border, outer), outer) : ratio(innerC, outer);
    if (edge < 3) add('control-boundary-contrast', el, edge.toFixed(2) + ':1');
  });
  // the hint inside an empty field (placeholder) is text too: 4.5:1 against the field
  document.querySelectorAll('input[placeholder], textarea[placeholder]').forEach(el => {
    if (!visible(el) || !(el.getAttribute('placeholder') || '').trim()) return;
    const ps = getComputedStyle(el, '::placeholder');
    let fg = parse(ps.color); if (!fg) return;
    const bg = bgOf(el).color;
    const op = parseFloat(ps.opacity); fg = over({...fg, a: fg.a * (isNaN(op) ? 1 : op)}, bg);
    const cr = ratio(fg, bg);
    if (cr < 4.5 - 0.005) add('placeholder-contrast', el, cr.toFixed(2) + ':1 ' + ps.color + ' on rgb(' + [bg.r, bg.g, bg.b].map(Math.round).join(',') + ')');
  });

  // ---- reflow and targets
  const vw = document.documentElement.clientWidth;
  if (document.documentElement.scrollWidth > vw + 1) {
    const wide = [...document.querySelectorAll('body *')].filter(e => visible(e) && e.getBoundingClientRect().right > vw + 1 && !e.closest('[data-scroller], .carousel__track, pre, table')).slice(0, 3);
    add('reflow-horizontal-scroll', wide[0] || html, document.documentElement.scrollWidth + ' > ' + vw);
  }
  document.querySelectorAll('a[href], button, input:not([type=hidden]), select, summary').forEach(el => {
    if (!visible(el) || hiddenFromAT(el)) return;
    const r = el.getBoundingClientRect(); if (r.width === 0) return;
    const inline = el.tagName === 'A' && getComputedStyle(el).display === 'inline' && el.parentElement && (el.parentElement.textContent || '').trim().length > (el.textContent || '').trim().length + 2;
    if (inline) return;
    if (r.width < 24 || r.height < 24) {
      // WCAG 2.2 spacing exception: a 24px circle centred on the target must not touch another target
      const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      const clash = [...document.querySelectorAll('a[href], button, input:not([type=hidden]), select, summary')].some(o => { if (o === el || !visible(o) || o.contains(el) || el.contains(o)) return false; const q = o.getBoundingClientRect(); const dx = Math.max(q.left - cx, 0, cx - q.right), dy = Math.max(q.top - cy, 0, cy - q.bottom); return Math.hypot(dx, dy) < 12; });
      if (clash) add('target-size', el, Math.round(r.width) + 'x' + Math.round(r.height));
    }
  });
  return out;
}
"""

SPACING_JS = r"""
() => {
  const st = document.createElement('style');
  st.textContent = '* { line-height: 1.5 !important; letter-spacing: 0.12em !important; word-spacing: 0.16em !important; } p { margin-bottom: 2em !important; }';
  document.head.appendChild(st);
  const out = [];
  const vw = document.documentElement.clientWidth;
  if (document.documentElement.scrollWidth > vw + 1) out.push({rule: 'text-spacing-overflow', where: '', note: document.documentElement.scrollWidth + ' > ' + vw});
  document.querySelectorAll('body *').forEach(e => {
    if (!e.getClientRects().length || !e.textContent.trim()) return;
    const cs = getComputedStyle(e);
    if (e.closest('.visually-hidden, .skip, canvas, svg')) return;
    const own = [...e.childNodes].some(n => n.nodeType === 3 && n.nodeValue.trim());
    if (own && (cs.overflowY === 'hidden' || cs.overflow === 'hidden') && e.scrollHeight > e.clientHeight + 2 && e.clientHeight > 0 && cs.display !== 'inline') out.push({rule: 'text-spacing-clipped', where: e.tagName.toLowerCase() + '.' + (e.className || '').toString().split(' ')[0], note: e.scrollHeight + ' > ' + e.clientHeight});
  });
  st.remove();
  return out;
}
"""

FOCUS_JS = r"""
() => {
  const el = document.activeElement;
  if (!el || el === document.body) return null;
  const cs = getComputedStyle(el);
  const r = el.getBoundingClientRect();
  const ring = (cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) >= 1) || (cs.boxShadow && cs.boxShadow !== 'none');
  let covered = false;
  if (r.width && r.height) {
    const q = el.getClientRects()[0] || r;   // first line box: a wrapped inline link's bounding box has empty corners
    const x = Math.min(Math.max(q.left + q.width / 2, 1), innerWidth - 1), y = Math.min(Math.max(q.top + q.height / 2, 1), innerHeight - 1);
    const top = document.elementFromPoint(x, y);
    covered = !!top && top !== el && !el.contains(top) && !top.contains(el);
  }
  let s = el.tagName.toLowerCase(); const c = (el.getAttribute('class') || '').trim().split(/\s+/)[0]; if (c) s += '.' + c;
  const t = (el.getAttribute('aria-label') || el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 36);
  return {desc: s + (t ? ' "' + t + '"' : ''), ring, outline: cs.outlineColor + ' ' + cs.outlineWidth, zero: r.width < 1 || r.height < 1, off: r.right < 0 || r.bottom < 0 || r.left > innerWidth, covered, top: Math.round(r.top)};
}
"""


def serve(dist: pathlib.Path):
    """Serve dist/ under the same path as the live site (the 404 page needs it)."""
    import re
    import tempfile
    import urllib.parse
    found = re.search(r'rel="canonical" href="([^"]+)"', (dist / "index.html").read_text(encoding="utf-8"))
    prefix = urllib.parse.urlparse(found.group(1)).path.strip("/") if found else ""
    root = dist
    if prefix:
        root = pathlib.Path(tempfile.mkdtemp())
        (root / prefix).parent.mkdir(parents=True, exist_ok=True)
        (root / prefix).symlink_to(dist, target_is_directory=True)

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, (prefix + "/" if prefix else "")


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dist = pathlib.Path(args[0] if args else pathlib.Path(__file__).resolve().parent.parent / "dist").resolve()
    if not (dist / "index.html").exists():
        print(f"{dist} has no index.html: run `python build.py` first", file=sys.stderr)
        return 2
    sample = int(sys.argv[sys.argv.index("--sample") + 1]) if "--sample" in sys.argv else 0
    pages = sorted(p.relative_to(dist).as_posix() for p in dist.rglob("*.html") if 'http-equiv="refresh"' not in p.read_text(errors="ignore"))
    if sample:
        keep = [p for p in pages if p.count("/") <= 1]
        deep = [p for p in pages if p.count("/") > 1]
        pages = keep + deep[:: max(1, len(deep) // sample)]
    srv, prefix = serve(dist)
    base = f"http://127.0.0.1:{srv.server_address[1]}/{prefix}"
    found = collections.defaultdict(list)
    keyboard_pages = [p for p in pages if p.count("/") <= 1][:14] + [p for p in pages if p.count("/") > 1][:2]
    themes = ["light", "dark"] if "data-night=" in (dist / "index.html").read_text(encoding="utf-8") else ["light"]
    with sync_playwright() as pw:
        chrome = next((p for p in ("/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser") if pathlib.Path(p).exists()), None)
        browser = pw.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else pw.chromium.launch()
        for theme, width, height in [(t, w, h) for t in themes for w, h in ((1280, 900), (320, 640))]:
            ctx = browser.new_context(viewport={"width": width, "height": height}, reduced_motion="reduce")
            # the theme is fixed for the run, whatever the hour is
            ctx.add_init_script("try { localStorage.setItem('theme', JSON.stringify({value: '%s', until: Date.now() + 864e5})); } catch (e) {}" % theme)
            page = ctx.new_page()
            width_label = width if theme == "light" else f"{width} dark"
            for rel in pages:
                page.goto(base + rel, wait_until="load")
                for item in page.evaluate(PAGE_JS):
                    if width == 320 and item["rule"] not in ("reflow-horizontal-scroll", "target-size", "contrast", "contrast-over-image", "link-name", "button-name"):
                        continue
                    found[item["rule"]].append((rel, width_label, item["where"], item["note"]))
                for item in page.evaluate(SPACING_JS):
                    found[item["rule"]].append((rel, width_label, item["where"], item["note"]))
                if rel in keyboard_pages:
                    if width == 320:   # open the menu from the keyboard, if there is a toggle
                        toggle = page.locator("button[aria-expanded]").first
                        if toggle.count() and toggle.is_visible():
                            toggle.focus(); page.keyboard.press("Enter")
                            if toggle.get_attribute("aria-expanded") != "true":
                                found["menu-toggle-keyboard"].append((rel, width_label, "", "aria-expanded did not become true"))
                            page.keyboard.press("Escape")
                    page.evaluate("() => { document.activeElement && document.activeElement.blur(); window.scrollTo(0, 0); }")
                    stops, last = 0, None
                    expected = page.evaluate("() => { window.__reached = new Set(); return [...document.querySelectorAll('a[href], button:not([disabled]), input:not([type=hidden]):not([disabled]), select, textarea, summary, [tabindex]:not([tabindex=\"-1\"])')].filter(e => e.getAttribute('tabindex') !== '-1' && e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden').length; }")
                    for _ in range(min(expected + 5, 500)):
                        page.keyboard.press("Tab")
                        info = page.evaluate(FOCUS_JS)
                        if not info:
                            break
                        if page.evaluate("() => { const had = window.__reached.has(document.activeElement); window.__reached.add(document.activeElement); return had; }"):
                            break
                        stops += 1
                        if not info["ring"]:
                            found["focus-not-visible"].append((rel, width_label, info["desc"], info["outline"]))
                        if info["zero"] or info["off"]:
                            found["focus-on-hidden"].append((rel, width_label, info["desc"], ""))
                        elif info["covered"]:
                            found["focus-covered"].append((rel, width_label, info["desc"], f"top={info['top']}"))
                        last = info["desc"]
                    if expected < 495:
                        missed = page.evaluate("() => [...document.querySelectorAll('a[href], button:not([disabled]), input:not([type=hidden]):not([disabled]), select, textarea, summary, [tabindex]:not([tabindex=\"-1\"])')].filter(e => e.getAttribute('tabindex') !== '-1' && e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden' && !window.__reached.has(e) && !e.closest('details:not([open]) > :not(summary)')).map(e => e.tagName.toLowerCase() + '.' + (e.className || '').toString().split(' ')[0] + ' ' + (e.textContent || '').trim().slice(0, 30)).slice(0, 4)")
                        for m in missed:
                            found["keyboard-unreachable"].append((rel, width_label, m, f"{stops} stops"))
            ctx.close()
        browser.close()
    srv.shutdown()

    print(f"{dist}: {len(pages)} pages checked at 1280 px and 320 px, {' and '.join(themes)} theme; keyboard pass on {len(keyboard_pages)} pages")
    advice = {"link-same-name-different-target"}   # worth a look, not a failure: the context tells the links apart
    failures = [r for r in found if r not in advice]
    if not failures:
        print("  no failures")
    for rule in sorted(found, key=lambda r: (r in advice, -len(found[r]))):
        items = found[rule]
        groups = collections.Counter((w, n) for _, _, w, n in items)
        print(f"  {'note, ' if rule in advice else ''}{rule}: {len(items)} on {len({i[0] for i in items})} pages")
        for (where, note), count in groups.most_common(6):
            first = next(i for i in items if i[2] == where and i[3] == note)
            print(f"      x{count}  {where[:70]}  {note[:95]}  [{first[0]} @{first[1]}]")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
