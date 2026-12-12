/* Progressive enhancement only: every page reads fine with scripts off.
   1. Publication list: search and filters.
   2. Photo carousel: buttons, counter and optional auto-advance.
   3. Lab home page: the hero picture refines itself around the pointer.
   4. A paper's page: the "Copy BibTeX" button.
   5. Home page: a link to a section that has become a page of its own is sent on to that page.
   6. The button that switches between the light and the dark theme. (Which theme a page opens
      in is decided by the short script in its <head>, before anything is painted.)
   7. Phones: the menu row starts with the current page in view.
   8. Shortcuts to the sections of a long page: the section on screen is marked. */
(function () {
  "use strict";

  /* ---------------------------------------------------------- copy buttons */
  if (navigator.clipboard) {
    document.querySelectorAll("[data-copy]").forEach(function (button) {
      var source = document.querySelector(button.getAttribute("data-copy"));
      if (!source) return;
      var label = button.textContent;
      button.hidden = false;
      button.addEventListener("click", function () {
        navigator.clipboard.writeText(source.textContent).then(function () {
          button.textContent = "Copied";
          setTimeout(function () { button.textContent = label; }, 1600);
        });
      });
    });
  }

  /* ---------------------------------------------------------- publications */
  document.querySelectorAll("[data-pubs]").forEach(function (root) {
    var items = Array.prototype.slice.call(root.querySelectorAll(".pub"));
    var groups = Array.prototype.slice.call(root.querySelectorAll(".yeargroup"));
    var controls = root.querySelector("[data-pub-controls]");
    var search = root.querySelector("[data-pub-search]");
    var count = root.querySelector("[data-pub-count]");
    var empty = root.querySelector("[data-pub-empty]");
    if (!controls) return;

    var state = {
      view: root.getAttribute("data-default-view") || "all",
      type: "all",
      area: "all",
      year: "all",
      q: ""
    };
    var keys = ["view", "type", "area", "year", "q"];
    var defaults = Object.assign({}, state);

    try {
      var params = new URLSearchParams(window.location.search);
      keys.forEach(function (k) {
        if (params.get(k)) state[k] = params.get(k);
      });
    } catch (e) { /* older browsers: start from defaults */ }

    function matches(el) {
      if (state.view === "selected" && el.getAttribute("data-selected") !== "true") return false;
      var type = el.getAttribute("data-type");
      if (state.type === "other") {
        if (type !== "thesis" && type !== "patent") return false;
      } else if (state.type !== "all" && type !== state.type) {
        return false;
      }
      if (state.area !== "all" && (" " + el.getAttribute("data-areas") + " ").indexOf(" " + state.area + " ") < 0) return false;
      if (state.year !== "all" && el.getAttribute("data-year") !== state.year) return false;
      if (state.q) {
        var hay = el.getAttribute("data-search") || "";
        var words = state.q.toLowerCase().split(/\s+/);
        for (var i = 0; i < words.length; i++) {
          if (words[i] && hay.indexOf(words[i]) < 0) return false;
        }
      }
      return true;
    }

    function sync() {
      controls.querySelectorAll("button[data-set]").forEach(function (b) {
        b.setAttribute("aria-pressed", String(state[b.getAttribute("data-set")] === b.getAttribute("data-value")));
      });
      controls.querySelectorAll("select[data-set]").forEach(function (s) {
        s.value = state[s.getAttribute("data-set")];
        if (s.value !== state[s.getAttribute("data-set")]) {
          state[s.getAttribute("data-set")] = "all";
          s.value = "all";
        }
      });
      if (search && search.value !== state.q) search.value = state.q;
    }

    function apply(pushUrl) {
      var shown = 0;
      items.forEach(function (el) {
        var ok = matches(el);
        el.hidden = !ok;
        if (ok) shown++;
      });
      groups.forEach(function (g) {
        g.hidden = !g.querySelector(".pub:not([hidden])");
      });
      if (count) count.textContent = shown + (shown === 1 ? " publication" : " publications");
      if (empty) empty.hidden = shown !== 0;
      sync();
      if (pushUrl) {
        try {
          var next = new URLSearchParams();
          keys.forEach(function (k) {
            if (state[k] && state[k] !== defaults[k]) next.set(k, state[k]);
          });
          var qs = next.toString();
          window.history.replaceState(null, "", window.location.pathname + (qs ? "?" + qs : "") + window.location.hash);
        } catch (e) { /* not essential */ }
      }
    }

    controls.addEventListener("click", function (ev) {
      var b = ev.target.closest("button[data-set]");
      if (!b) return;
      var key = b.getAttribute("data-set");
      state[key] = b.getAttribute("data-value");
      if (key !== "view" && state[key] !== "all") state.view = "all";
      apply(true);
    });
    controls.addEventListener("change", function (ev) {
      var s = ev.target.closest("select[data-set]");
      if (!s) return;
      state[s.getAttribute("data-set")] = s.value;
      if (s.value !== "all") state.view = "all";
      apply(true);
    });
    if (search) {
      search.addEventListener("input", function () {
        state.q = search.value.trim();
        if (state.q) state.view = "all";
        apply(true);
      });
    }
    var reset = root.querySelector("[data-pub-reset]");
    if (reset) {
      reset.addEventListener("click", function () {
        state = Object.assign({}, defaults, { view: "all" });
        apply(true);
      });
    }

    controls.hidden = false;
    apply(false);
  });

  /* ---------------------------------------------------------- photo carousel */
  // The track is a scroll-snap list, so it already works with touch, trackpad and without
  // this script. The script adds the buttons, the counter and (optionally) auto-advance.
  document.querySelectorAll("[data-carousel]").forEach(function (root) {
    var track = root.querySelector("[data-carousel-track]");
    var bar = root.querySelector("[data-carousel-bar]");
    if (!track || !bar) return;
    var slides = Array.prototype.slice.call(track.children);
    if (slides.length < 2) return;
    var count = root.querySelector("[data-carousel-count]");
    var toggle = root.querySelector("[data-carousel-toggle]");
    var reduce = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    var seconds = reduce ? 0 : parseFloat(root.getAttribute("data-autoplay")) || 0;
    var index = 0, timer = null, settle = null;
    var paused = false, held = false, onScreen = true;

    var left = function (i) { return slides[i].offsetLeft - slides[0].offsetLeft; };
    var show = function () { if (count) count.textContent = (index + 1) + " / " + slides.length; };
    var nearest = function () {
      var x = track.scrollLeft;
      if (x >= track.scrollWidth - track.clientWidth - 2) return slides.length - 1;
      var best = 0, dist = Infinity;
      slides.forEach(function (s, i) {
        var d = Math.abs(left(i) - x);
        if (d < dist) { dist = d; best = i; }
      });
      return best;
    };
    var go = function (i) {
      index = (i + slides.length) % slides.length;
      track.scrollTo({ left: left(index), behavior: reduce ? "auto" : "smooth" });
      show();
    };
    var stop = function () { if (timer) { window.clearInterval(timer); timer = null; } };
    var start = function () {
      stop();
      if (seconds && !paused && !held && onScreen && !document.hidden) {
        timer = window.setInterval(function () { go(index + 1); }, seconds * 1000);
      }
    };
    var hold = function (on) { held = on; start(); };

    root.querySelector("[data-carousel-prev]").addEventListener("click", function () { go(index - 1); start(); });
    root.querySelector("[data-carousel-next]").addEventListener("click", function () { go(index + 1); start(); });
    track.addEventListener("keydown", function (ev) {
      if (ev.key === "ArrowRight") { ev.preventDefault(); go(index + 1); }
      if (ev.key === "ArrowLeft") { ev.preventDefault(); go(index - 1); }
    });
    track.addEventListener("scroll", function () {
      window.clearTimeout(settle);
      settle = window.setTimeout(function () { index = nearest(); show(); }, 140);
    }, { passive: true });

    // Auto-advance waits while someone is pointing at, touching or tabbing through the photos.
    root.addEventListener("pointerenter", function () { hold(true); });
    root.addEventListener("pointerleave", function () { hold(false); });
    root.addEventListener("focusin", function () { hold(true); });
    root.addEventListener("focusout", function () { hold(false); });
    document.addEventListener("visibilitychange", start);
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(function (entries) {
        onScreen = entries[0].isIntersecting;
        start();
      }, { threshold: 0.35 }).observe(root);
    }
    if (toggle && seconds) {
      toggle.hidden = false;
      toggle.addEventListener("click", function () {
        paused = !paused;
        toggle.textContent = paused ? "Play" : "Pause";
        start();
      });
    }

    root.classList.add("carousel--js");
    bar.hidden = false;
    show();
    start();
  });

  /* ---------------------------------------------------------- hero picture */
  var figure = document.querySelector("[data-mosaic]");
  if (figure && window.requestAnimationFrame) {
    var cfg;
    try { cfg = JSON.parse(figure.getAttribute("data-mosaic")); } catch (e) { cfg = null; }
    var canvas = document.createElement("canvas");
    var ctx = cfg && canvas.getContext && canvas.getContext("2d");
    if (ctx) {
      var W = cfg.w, H = cfg.h, BASE = cfg.cell, DEPTH = cfg.depth;
      var TONES, FINE, LEVELS = cfg.tones.length;
      var RADIUS = 150;
      var dpr = Math.min(window.devicePixelRatio || 1, 2);
      var calm = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

      /* The tones of the current theme (site.yml: mosaic.tones and mosaic.tones_dark). */
      var pickTones = function () {
        var dark = document.documentElement.getAttribute("data-theme") === "dark";
        TONES = dark && cfg.tones_dark && cfg.tones_dark.length === LEVELS ? cfg.tones_dark : cfg.tones;
        var rgb = TONES.map(function (hex) {
          return [parseInt(hex.slice(1, 3), 16), parseInt(hex.slice(3, 5), 16), parseInt(hex.slice(5, 7), 16)];
        });
        /* Around the pointer the picture gets twice the tonal steps as well as smaller cells. */
        FINE = [];
        for (var i = 0; i < LEVELS * 2; i++) {
          var a = rgb[Math.floor(i / 2)], b = rgb[Math.min(LEVELS - 1, Math.floor(i / 2) + 1)], t = (i % 2) * 0.5;
          FINE.push("rgb(" + Math.round(a[0] + (b[0] - a[0]) * t) + "," + Math.round(a[1] + (b[1] - a[1]) * t) + "," + Math.round(a[2] + (b[2] - a[2]) * t) + ")");
        }
      };
      pickTones();

      var field = function (x, y) {
        var total = 0;
        for (var k = 0; k < cfg.blobs.length; k++) {
          var bl = cfg.blobs[k], dx = x - bl[0] * W, dy = y - bl[1] * H, s = bl[2] * W;
          total += bl[3] * Math.exp(-(dx * dx + dy * dy) / (2 * s * s));
        }
        return Math.min(total, 0.999);
      };
      var q = function (x, y) { return Math.floor(field(x, y) * LEVELS); };

      var focus = null;   // {x, y} in picture coordinates
      var strength = 0;   // 0..1, eased
      var target = 0;
      var raf = 0;

      var cell = function (x, y, s, depth) {
        var cx = x + s / 2, cy = y + s / 2, boost = 0;
        if (focus && strength > 0) {
          var d = Math.sqrt((cx - focus.x) * (cx - focus.x) + (cy - focus.y) * (cy - focus.y));
          var r = RADIUS * strength;
          if (d < r) boost = 1 - d / r;
        }
        var maxDepth = DEPTH + (boost > 0 ? 1 : 0);
        var forced = Math.ceil(boost * (DEPTH + 1));
        var c = q(cx, cy);
        var mixed = q(x, y) !== c || q(x + s, y) !== c || q(x, y + s) !== c || q(x + s, y + s) !== c;
        if (depth < forced || (depth < maxDepth && mixed)) {
          var h = s / 2;
          cell(x, y, h, depth + 1); cell(x + h, y, h, depth + 1);
          cell(x, y + h, h, depth + 1); cell(x + h, y + h, h, depth + 1);
          return;
        }
        ctx.fillStyle = boost > 0.12 ? FINE[Math.floor(field(cx, cy) * LEVELS * 2)] : TONES[c];
        ctx.fillRect(x + 0.5, y + 0.5, s - 1, s - 1);
      };

      var draw = function () {
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.fillStyle = TONES[0];
        ctx.fillRect(0, 0, W, H);
        for (var row = 0; row < H / BASE; row++) {
          for (var col = 0; col < W / BASE; col++) cell(col * BASE, row * BASE, BASE, 0);
        }
      };

      var tick = function () {
        raf = 0;
        if (calm) strength = target;
        else strength += (target - strength) * 0.22;
        if (Math.abs(target - strength) < 0.01) strength = target;
        draw();
        if (strength !== target) raf = window.requestAnimationFrame(tick);
      };
      var schedule = function () { if (!raf) raf = window.requestAnimationFrame(tick); };

      var locate = function (ev) {
        var box = canvas.getBoundingClientRect();
        var scale = Math.max(box.width / W, box.height / H);   // object-fit: cover
        focus = {
          x: (ev.clientX - box.left - (box.width - W * scale) / 2) / scale,
          y: (ev.clientY - box.top - (box.height - H * scale) / 2) / scale
        };
        target = 1;
        schedule();
      };

      canvas.width = W * dpr;
      canvas.height = H * dpr;
      canvas.setAttribute("aria-hidden", "true");
      canvas.addEventListener("pointermove", locate);
      canvas.addEventListener("pointerdown", locate);
      canvas.addEventListener("pointerleave", function () { target = 0; schedule(); });
      figure.insertBefore(canvas, figure.querySelector("figcaption"));
      draw();
      document.addEventListener("themechange", function () { pickTones(); draw(); });
      var hint = figure.querySelector("[data-mosaic-hint]");
      if (hint) hint.hidden = false;
    }
  }

  /* ---------------------------------------------------------------- 5. sections that moved */
  var movedHolder = document.querySelector("[data-moved]");
  if (movedHolder) {
    var moved = {};
    try { moved = JSON.parse(movedHolder.getAttribute("data-moved")) || {}; } catch (e) { moved = {}; }
    var follow = function () {
      var key = decodeURIComponent(location.hash.replace(/^#/, ""));
      if (key && Object.prototype.hasOwnProperty.call(moved, key) && !document.getElementById(key)) {
        location.replace(moved[key]);
      }
    };
    follow();
    window.addEventListener("hashchange", follow);
  }

  /* ---------------------------------------------------------------- 6. light and dark theme */
  var root = document.documentElement;
  var themeButtons = Array.prototype.slice.call(document.querySelectorAll("[data-theme-toggle]"));
  if (themeButtons.length && root.getAttribute("data-theme")) {
    var HOLD = 12 * 60 * 60 * 1000;   // a choice made by hand lasts twelve hours, then the clock decides again
    var label = function () {
      var next = root.getAttribute("data-theme") === "dark" ? "light theme" : "dark theme";
      themeButtons.forEach(function (button) {
        var text = button.querySelector("[data-theme-label]");
        if (text) text.textContent = next;
        button.title = "Switch to " + next;
        button.hidden = false;
      });
    };
    themeButtons.forEach(function (button) {
      button.addEventListener("click", function () {
        var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
        root.setAttribute("data-theme", next);
        try { window.localStorage.setItem("theme", JSON.stringify({ value: next, until: Date.now() + HOLD })); } catch (e) { /* private mode: the choice lasts for this page */ }
        label();
        var changed;
        try { changed = new Event("themechange"); } catch (e) { changed = document.createEvent("Event"); changed.initEvent("themechange", false, false); }
        document.dispatchEvent(changed);
      });
    });
    label();
  }

  /* ---------------------------------------------------------------- 7. the menu row on phones */
  // On a phone the menu is one row that scrolls sideways. If the link of the current page starts
  // out of sight, the row opens scrolled to it. (On wider screens the row does not scroll.)
  var menu = document.querySelector(".site-head .nav");
  if (menu) {
    // the left edge fades too once the row has been scrolled away from its start
    var edge = function () { menu.classList.toggle("is-scrolled", menu.scrollLeft > 4); };
    menu.addEventListener("scroll", edge, { passive: true });
    var here = menu.querySelector('[aria-current="page"]');
    if (here && menu.scrollWidth > menu.clientWidth + 1) {
      var start = here.getBoundingClientRect().left - menu.getBoundingClientRect().left + menu.scrollLeft;
      var margin = menu.clientWidth * 0.3;
      if (start + here.offsetWidth > menu.clientWidth - margin) menu.scrollLeft = Math.max(0, start - margin);
    }
    edge();
  }

  /* ---------------------------------------------------------------- 8. section shortcuts */
  // The link of the section that is on screen is marked, so the row also shows where you are.
  var jump = document.querySelector("[data-jump]");
  if (jump) {
    var jumpLinks = Array.prototype.slice.call(jump.querySelectorAll('a[href^="#"]'));
    var jumpTargets = jumpLinks.map(function (a) { return document.getElementById(a.getAttribute("href").slice(1)); });
    var jumpList = jump.querySelector("ul");
    var waiting = false;
    var markSection = function () {
      waiting = false;
      // a section counts once its top is within 48px of the row (a jump lands it about 30px below)
      var line = Math.max(0, jump.getBoundingClientRect().bottom) + 48, current = -1;
      jumpTargets.forEach(function (target, i) { if (target && target.getBoundingClientRect().top <= line) current = i; });
      jumpLinks.forEach(function (a, i) {
        if (i === current) {
          if (!a.hasAttribute("aria-current")) {
            a.setAttribute("aria-current", "location");
            // keep the marked link in view when the row itself scrolls sideways
            if (jumpList && jumpList.scrollWidth > jumpList.clientWidth + 1) {
              var x = a.offsetLeft - jumpList.offsetLeft;
              if (x < jumpList.scrollLeft || x + a.offsetWidth > jumpList.scrollLeft + jumpList.clientWidth) jumpList.scrollLeft = Math.max(0, x - 24);
            }
          }
        } else a.removeAttribute("aria-current");
      });
    };
    window.addEventListener("scroll", function () { if (!waiting) { waiting = true; window.requestAnimationFrame(markSection); } }, { passive: true });
    markSection();
  }
})();
