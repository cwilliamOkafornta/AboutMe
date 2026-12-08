/*
 * Dr. Chukwuebuka William Okafornta: CV site behaviour.
 * Plain ES2015, no dependencies, no network access, no innerHTML.
 * Every feature is optional: each page is complete without JavaScript.
 * Interface text comes from the page's <script type="application/json" id="ui-strings">
 * block, so the same code serves the English and the German pages.
 */
(function () {
  "use strict";

  var doc = document;
  var SVGNS = "http://www.w3.org/2000/svg";
  var reduceMQ = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;

  function prefersReduced() { return !!(reduceMQ && reduceMQ.matches); }
  function byId(id) { return doc.getElementById(id); }
  function each(list, fn) { Array.prototype.forEach.call(list, fn); }
  function toArray(list) { return Array.prototype.slice.call(list); }
  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  function r1(v) { return Math.round(v * 10) / 10; }
  function toInt(value, lo, hi, fallback) {
    var n = parseInt(value, 10);
    return isFinite(n) ? clamp(n, lo, hi) : fallback;
  }
  function setAttrs(node, attrs) {
    for (var k in attrs) {
      if (Object.prototype.hasOwnProperty.call(attrs, k)) node.setAttribute(k, attrs[k]);
    }
    return node;
  }
  function svgEl(tag, attrs, parent) {
    var node = doc.createElementNS(SVGNS, tag);
    if (attrs) setAttrs(node, attrs);
    if (parent) parent.appendChild(node);
    return node;
  }
  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); }
  function onMedia(mq, fn) {
    if (!mq) return;
    if (mq.addEventListener) mq.addEventListener("change", fn);
    else if (mq.addListener) mq.addListener(fn);
  }
  function onReducedMotion(fn) { onMedia(reduceMQ, function () { if (reduceMQ.matches) fn(); }); }
  function safe(fn) {
    try { fn(); } catch (err) { if (window.console) console.error(err); }
  }
  function now() { return window.performance ? performance.now() : Date.now(); }

  /* ---------- Interface text (English defaults, overridden by the page) ---------- */
  var T = {
    locale: "en-GB", menu: "Menu", close: "Close", copied: "Email address copied",
    toDark: "Switch to dark mode", toLight: "Switch to light mode",
    skillsAll: "Showing all {n} skill groups", skillsSome: "Showing {shown} of {n} skill groups",
    pubsAll: "Showing all {n} peer-reviewed papers", pubsSome: "Showing {shown} of {n} papers",
    cellFull: "Cell at full size.", cellPct: "Cell at {v}% of full size.", cellValue: "{v}% of full size",
    flow: null
  };
  (function loadStrings() {
    var el = byId("ui-strings");
    if (!el) return;
    try {
      var data = JSON.parse(el.textContent);
      if (data && typeof data === "object") {
        for (var k in data) if (Object.prototype.hasOwnProperty.call(data, k)) T[k] = data[k];
      }
    } catch (err) { /* keep the English defaults */ }
  })();
  function fmt(template, values) {
    return String(template).replace(/\{(\w+)\}/g, function (all, key) {
      return Object.prototype.hasOwnProperty.call(values, key) ? values[key] : all;
    });
  }
  function num(value, digits) {
    try {
      return value.toLocaleString(T.locale, { minimumFractionDigits: digits || 0, maximumFractionDigits: digits || 0 });
    } catch (err) { return value.toFixed(digits || 0); }
  }

  /* ---------- Toast ---------- */
  var toastTimer = 0;
  function say(message) {
    var toast = byId("toast");
    if (!toast) return;
    toast.textContent = message;
    toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toast.classList.remove("show"); }, 2400);
  }

  /* ---------- Mobile header height (keeps anchored headings clear of the sticky bar) ---------- */
  function initHeaderOffset() {
    var side = doc.querySelector(".side");
    var nav = byId("site-nav");
    if (!side || !window.matchMedia) return;
    var mq = window.matchMedia("(max-width: 900px)");
    function measure() {
      if (mq.matches && !(nav && nav.classList.contains("open"))) {
        doc.documentElement.style.setProperty("--header-h", side.offsetHeight + "px");
      } else if (!mq.matches) {
        doc.documentElement.style.removeProperty("--header-h");
      }
    }
    measure();
    window.addEventListener("resize", measure);
    // The bar's height changes when the web fonts arrive and when its text wraps differently.
    if (doc.fonts && doc.fonts.ready) doc.fonts.ready.then(measure);
    if ("ResizeObserver" in window) new ResizeObserver(measure).observe(side);
  }

  /* ---------- Colour theme ---------- */
  // theme.js has already applied the saved or system theme; this wires up the header button.
  // The only thing ever stored is the visitor's own choice, "light" or "dark", under "theme".
  function initTheme() {
    var root = doc.documentElement;
    var btn = byId("themeBtn");
    var label = btn && btn.querySelector(".theme-label");
    var systemDark = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
    var bar = doc.querySelector('meta[name="theme-color"]');
    function saved() {
      try {
        var value = window.localStorage.getItem("theme");
        return value === "light" || value === "dark" ? value : null;
      } catch (e) { return null; }
    }
    function current() { return saved() || (systemDark && systemDark.matches ? "dark" : "light"); }
    function apply(theme) {
      root.setAttribute("data-theme", theme);
      if (bar) bar.setAttribute("content", theme === "dark" ? "#20292C" : "#EAF2EF");
      if (!btn) return;
      var text = theme === "dark" ? T.toLight : T.toDark;
      if (label) label.textContent = text;
      btn.setAttribute("title", text);
    }
    apply(current());
    // Follow the system setting until the visitor makes a choice.
    onMedia(systemDark, function () { if (!saved()) apply(current()); });
    // A choice made in another tab, or a page restored by the Back button, shows the current choice.
    window.addEventListener("storage", function (e) { if (e.key === "theme" || e.key === null) apply(current()); });
    window.addEventListener("pageshow", function (e) { if (e.persisted) apply(current()); });
    if (!btn) return;
    btn.addEventListener("click", function () {
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      apply(next);
      try { window.localStorage.setItem("theme", next); } catch (e) { /* not saved: still applies to this page */ }
    });
  }

  /* ---------- Mobile menu ---------- */
  function initMenu() {
    var btn = byId("menuBtn");
    var nav = byId("site-nav");
    var header = doc.querySelector(".side");
    if (!btn || !nav) return;
    var label = btn.querySelector(".menu-label") || btn;
    var mq = window.matchMedia ? window.matchMedia("(max-width: 900px)") : null;

    function setOpen(open, returnFocus) {
      nav.classList.toggle("open", open);
      btn.setAttribute("aria-expanded", String(open));
      label.textContent = open ? T.close : T.menu;
      if (!open && returnFocus) btn.focus();
    }
    btn.addEventListener("click", function () { setOpen(!nav.classList.contains("open"), false); });
    doc.addEventListener("keydown", function (e) {
      if ((e.key === "Escape" || e.key === "Esc") && nav.classList.contains("open")) setOpen(false, true);
    });
    doc.addEventListener("click", function (e) {
      if (nav.classList.contains("open") && header && !header.contains(e.target)) setOpen(false, false);
    });
    if (header) {
      // Keep keyboard focus from moving to content hidden under the open menu (WCAG 2.4.11).
      header.addEventListener("focusout", function (e) {
        if (nav.classList.contains("open") && e.relatedTarget && !header.contains(e.relatedTarget)) setOpen(false, false);
      });
    }
    onMedia(mq, function () { if (!mq.matches) setOpen(false, false); });
  }

  /* ---------- Back to top ---------- */
  function initToTop() {
    var toTop = byId("toTop");
    if (!toTop) return;
    var ticking = false;
    // The floating button must never hide the element that has keyboard focus (WCAG 2.4.11).
    function coversFocus() {
      var el = doc.activeElement;
      // Only real controls count; large programmatic focus targets such as <main tabindex="-1"> do not.
      if (!el || el === toTop || el === doc.body || el === doc.documentElement || el.tabIndex < 0) return false;
      var r = el.getBoundingClientRect(), b = toTop.getBoundingClientRect();
      return r.right > b.left && r.left < b.right && r.bottom > b.top && r.top < b.bottom;
    }
    function update() {
      ticking = false;
      toTop.classList.toggle("show", window.pageYOffset > 600);
      toTop.classList.toggle("covering", coversFocus());
    }
    function request() {
      if (!ticking) { ticking = true; window.requestAnimationFrame(update); }
    }
    window.addEventListener("scroll", request, { passive: true });
    doc.addEventListener("focusin", update);
    update();
    toTop.addEventListener("click", function () {
      window.scrollTo({ top: 0, behavior: prefersReduced() ? "auto" : "smooth" });
      var main = byId("content");
      if (main) main.focus({ preventScroll: true });
    });
  }

  /* ---------- Expandable roles ---------- */
  function initRoleToggles() {
    each(doc.querySelectorAll(".toggle"), function (btn) {
      var item = btn.closest(".t-item");
      if (!item) return;
      var more = btn.getAttribute("data-more") || btn.textContent;
      var less = btn.getAttribute("data-less") || more;
      btn.addEventListener("click", function () {
        var open = !item.classList.contains("open");
        item.classList.toggle("open", open);
        btn.setAttribute("aria-expanded", String(open));
        btn.textContent = open ? less : more;
      });
    });
  }

  /* ---------- Skill filters ---------- */
  function initSkillFilters() {
    var chips = doc.querySelectorAll(".chip[data-filter]");
    var skills = doc.querySelectorAll(".skill[data-cat]");
    var count = byId("skillCount");
    if (!chips.length || !skills.length) return;
    each(chips, function (chip) {
      chip.addEventListener("click", function () {
        var filter = chip.getAttribute("data-filter");
        var shown = 0;
        each(chips, function (c) { c.setAttribute("aria-pressed", String(c === chip)); });
        each(skills, function (s) {
          var ok = filter === "all" || s.getAttribute("data-cat") === filter;
          s.hidden = !ok;
          if (ok) shown++;
        });
        if (count) {
          count.textContent = shown === skills.length
            ? fmt(T.skillsAll, { n: skills.length })
            : fmt(T.skillsSome, { shown: shown, n: skills.length });
        }
      });
    });
  }

  /* ---------- Publication search ---------- */
  function normalise(text) {
    var s = String(text || "").toLowerCase();
    if (s.normalize) s = s.normalize("NFD").replace(/[̀-ͯ]/g, "");
    return s.replace(/[‐-―]/g, "-").replace(/\s+/g, " ").trim();
  }
  function initPublications() {
    var search = byId("pubSearch");
    var firstOnly = byId("firstOnly");
    var count = byId("pubCount");
    var empty = byId("pubEmpty");
    var pubs = toArray(doc.querySelectorAll(".pub"));
    if (!search || !firstOnly || !pubs.length) return;
    // Search only bibliographic text, never link labels such as "doi" or "preprint".
    var index = pubs.map(function (p) {
      var parts = [".pub-title", ".pub-meta", ".pub-year"].map(function (sel) {
        var el = p.querySelector(sel);
        return el ? el.textContent : "";
      });
      return normalise(parts.join(" "));
    });
    function apply() {
      var terms = normalise(search.value).split(" ").filter(Boolean);
      var shown = 0;
      pubs.forEach(function (p, i) {
        var ok = terms.every(function (t) { return index[i].indexOf(t) > -1; }) &&
          (!firstOnly.checked || p.getAttribute("data-first") === "1");
        p.hidden = !ok;
        if (ok) shown++;
      });
      if (count) {
        count.textContent = shown === pubs.length
          ? fmt(T.pubsAll, { n: pubs.length })
          : fmt(T.pubsSome, { shown: shown, n: pubs.length });
      }
      if (empty) empty.hidden = shown !== 0;
    }
    search.addEventListener("input", apply);
    search.addEventListener("search", apply);
    firstOnly.addEventListener("change", apply);
  }

  /* ---------- Copy email, print, year ---------- */
  function initContact() {
    var copy = byId("copyEmail");
    if (copy) {
      copy.addEventListener("click", function () {
        var email = copy.getAttribute("data-email") || "";
        if (!email) return;
        if (navigator.clipboard && window.isSecureContext) {
          navigator.clipboard.writeText(email).then(
            function () { say(T.copied); },
            function () { say(email); }
          );
        } else {
          say(email);
        }
      });
    }
    var printBtn = byId("printBtn");
    if (printBtn) printBtn.addEventListener("click", function () { window.print(); });
    var year = byId("year");
    if (year) year.textContent = String(new Date().getFullYear());
  }

  /* ---------- Home: dividing-cell illustration ---------- */
  function initSpindle() {
    var svg = byId("spindle");
    var slider = byId("cellSize");
    var out = byId("sizeOut");
    var replay = byId("replay");
    if (!svg || !slider || !out || !replay) return;

    var cx = 200, cy = 125, i;
    clear(svg);
    var membrane = svgEl("ellipse", { "class": "sp-cell", cx: cx, cy: cy, "stroke-width": 2.5 }, svg);
    var astral = [], interpolar = [], kinetochore = [], chromosomes = [], centrosomes = [];
    for (i = 0; i < 14; i++) astral.push(svgEl("line", { "class": "sp-aster", "stroke-width": 1.6, "stroke-linecap": "round" }, svg));
    for (i = 0; i < 10; i++) interpolar.push(svgEl("path", { "class": "sp-mt", fill: "none", "stroke-width": 1.4, opacity: 0.75 }, svg));
    for (i = 0; i < 8; i++) kinetochore.push(svgEl("line", { "class": "sp-mt", "stroke-width": 1.8, "stroke-linecap": "round" }, svg));
    for (i = 0; i < 8; i++) chromosomes.push(svgEl("rect", { "class": "sp-chr", width: 8, rx: 4, "stroke-width": 1 }, svg));
    for (i = 0; i < 2; i++) {
      centrosomes.push([svgEl("circle", { "class": "sp-aster-dot", cy: cy }, svg), svgEl("circle", { "class": "sp-pole", cy: cy }, svg)]);
    }

    var phase = 0, size = 1, raf = 0, timer = 0;
    function ease(t) { return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2; }

    function draw() {
      var rx = 168 * size, ry = 100 * size;
      var e = ease(clamp(phase, 0, 1));
      // Metaphase spindle ~36% of cell length, elongating less in smaller cells.
      var start = 0.36, end = 0.68 - (1 - size) * 0.3;
      var half = rx * (start + (end - start) * e);
      var poles = [cx - half, cx + half];
      setAttrs(membrane, { rx: r1(rx), ry: r1(ry) });

      var n = 0;
      poles.forEach(function (px, side) {
        var base = side === 0 ? Math.PI : 0;
        var len = Math.max(6, Math.min(40 * size, rx - half - 8));
        for (var k = -3; k <= 3; k++) {
          var a = k * 0.32 + base;
          setAttrs(astral[n++], { x1: r1(px), y1: cy, x2: r1(px + Math.cos(a) * len), y2: r1(cy + Math.sin(a) * len) });
        }
      });

      n = 0;
      for (var m = -2; m <= 2; m++) {
        var yo = m * 5 * size;
        interpolar[n++].setAttribute("d", "M" + r1(poles[0]) + " " + cy + " Q " + cx + " " + r1(cy + yo * 2.2) + " " + r1(cx + half * 0.35) + " " + r1(cy + yo));
        interpolar[n++].setAttribute("d", "M" + r1(poles[1]) + " " + cy + " Q " + cx + " " + r1(cy + yo * 2.2) + " " + r1(cx - half * 0.35) + " " + r1(cy + yo));
      }

      var spread = ry * 0.9, gap = 5 + e * (half - 30 * size), pts = [];
      for (var j = 0; j < 4; j++) {
        var y = cy - spread / 2 + spread * (j / 3);
        var yy = cy + (y - cy) * (1 - e * 0.35);
        pts.push([cx - gap, yy], [cx + gap, yy]);
      }
      pts.forEach(function (c, q) {
        var px = q % 2 === 0 ? poles[0] : poles[1];
        setAttrs(kinetochore[q], { x1: r1(px), y1: cy, x2: r1(c[0]), y2: r1(c[1]) });
        setAttrs(chromosomes[q], { x: r1(c[0] - 4), y: r1(c[1] - 7 * size), height: r1(14 * size) });
      });
      poles.forEach(function (px, side) {
        setAttrs(centrosomes[side][0], { cx: r1(px), r: r1(8 * size + 2) });
        setAttrs(centrosomes[side][1], { cx: r1(px), r: r1(4.5 * size + 1) });
      });
    }

    function play() {
      clearTimeout(timer);
      window.cancelAnimationFrame(raf);
      if (prefersReduced()) { phase = 1; draw(); return; }
      var t0 = null, dur = 3600;
      phase = 0;
      draw();
      function step(t) {
        if (t0 === null) t0 = t;
        phase = Math.min(1, (t - t0) / dur);
        draw();
        if (phase < 1) raf = window.requestAnimationFrame(step);
      }
      raf = window.requestAnimationFrame(step);
    }

    function showSize() {
      var v = toInt(slider.value, 55, 100, 100);
      size = v / 100;
      out.textContent = v === 100 ? T.cellFull : fmt(T.cellPct, { v: v });
      slider.setAttribute("aria-valuetext", fmt(T.cellValue, { v: v }));
    }
    slider.addEventListener("input", function () { showSize(); draw(); });
    showSize();
    replay.addEventListener("click", play);
    onReducedMotion(function () { clearTimeout(timer); window.cancelAnimationFrame(raf); phase = 1; draw(); });

    if (prefersReduced()) { phase = 1; draw(); }
    else { draw(); timer = setTimeout(play, 500); }
  }

  /* ---------- Cell to cloud: a proposed AWS pipeline, simulated ---------- */
  function initFlow() {
    var svg = byId("flow");
    var toggle = byId("flowToggle");
    var slider = byId("workers");
    var autoBox = byId("autoScale");
    if (!svg || !toggle || !slider || !autoBox || !T.flow) return;
    var F = T.flow;
    var out = {
      workers: byId("workersOut"), queue: byId("queueOut"), done: byId("doneOut"),
      stored: byId("storedOut"), pred: byId("predOut"), alert: byId("alertOut")
    };
    var tbody = byId("featureRows");
    var workloadBtns = toArray(doc.querySelectorAll("[data-workload]"));
    var steps = toArray(doc.querySelectorAll("#flowSteps li"));
    var host = svg.parentNode;

    var MAXW = 8;              // worker slots (instances) the cluster may run
    var WIDE_MIN = 840;        // the wide layout needs this much room to keep its text readable
    var SPLIT_MIN = 600;       // below WIDE_MIN but at least this wide: vertical diagram beside the controls
    var DWELL_MS = 1700;       // processing time per image
    var TABLE_ROWS = 5;
    var MAX_PACKETS = 110;     // drawn packets; beyond this, work is still counted but not drawn
    var BURST = 48, BURST_GAP = 110, BURST_PAUSE = 7000;
    var STEP_OF = { mic: 1, zarr: 2, s3: 3, lambda: 4, sqs: 4, cluster: 5, table: 6, db: 7, dash: 8, ml: 8, auto: 8, render: 8 };
    var CONSUMERS = ["dash", "ml", "auto", "render"];
    var SHAPES = {
      sample: { w: 9, h: 9, rx: 4.5, cls: "pk-sample" },
      pixel: { w: 8, h: 8, rx: 1.5, cls: "pk-pixel" },
      row: { w: 14, h: 6, rx: 2, cls: "pk-row" },
      dash: { w: 8, h: 8, rx: 4, cls: "pk-dash" },
      ml: { w: 9, h: 9, rx: 2, cls: "pk-ml" },
      auto: { w: 9, h: 9, rx: 4.5, cls: "pk-alert" },
      render: { w: 9, h: 9, rx: 1, cls: "pk-render" }
    };
    // C. elegans cells with their size relative to the one-cell embryo: smaller cells, shorter spindles.
    var CELLS = [["P0", 1], ["AB", 0.8], ["P1", 0.62], ["ABa", 0.62], ["ABp", 0.6], ["EMS", 0.5], ["P2", 0.4],
      ["ABal", 0.48], ["ABar", 0.48], ["MS", 0.38], ["E", 0.36], ["C", 0.3]];

    // Seeded random numbers: every visit shows the same believable run.
    var seed = 20260601;
    function rand() {
      seed = (seed + 0x6D2B79F5) | 0;
      var t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    }

    var mode = "", L = null;
    var simT = 0;
    var packets = [], pool = [];
    var slots = [];
    for (var s0 = 0; s0 < MAXW; s0++) slots.push({ state: "off", readyAt: 0, idleSince: 0, drain: false });
    var queue = 0, processed = 0, stored = 0, predictions = 0, alerts = 0, model = 0, imageNo = 0;
    var phaseCounts = [0, 0, 0, 0];
    var pings = {};
    var workload = "daily", autoScale = autoBox.checked, target = toInt(slider.value, 1, MAXW, 3);
    var arrivalClock = 0, nextArrival = 600, burstLeft = 0, nextBurstAt = 0, runOpen = false, scaleClock = 0;
    var playing = !prefersReduced(), visible = true, raf = 0, last = 0;
    var gStatic = svgEl("g", null, svg);
    var gPackets = svgEl("g", null, svg);
    var nodeGroups = [], slotRects = [], sqsFill = null, dashBars = [];
    var shown = {};

    /* --- geometry --- */
    function buildPath(points) {
      var cum = [0];
      for (var i = 1; i < points.length; i++) {
        cum.push(cum[i - 1] + Math.hypot(points[i].x - points[i - 1].x, points[i].y - points[i - 1].y));
      }
      return { pts: points, cum: cum, len: cum[cum.length - 1] };
    }
    function pointAt(path, d) {
      var c = path.cum, p = path.pts;
      d = clamp(d, 0, path.len);
      for (var i = 1; i < c.length; i++) {
        if (d <= c[i]) {
          var seg = c[i] - c[i - 1] || 1, t = (d - c[i - 1]) / seg;
          return { x: p[i - 1].x + (p[i].x - p[i - 1].x) * t, y: p[i - 1].y + (p[i].y - p[i - 1].y) * t };
        }
      }
      return p[p.length - 1];
    }
    function P(x, y) { return { x: x, y: y }; }

    function layoutFor(m) {
      var o = { mode: m, n: {}, slots: [], consumers: {} };
      var i, y;
      if (m === "wide") {
        var Y = 152;
        o.w = 1074; o.h = 330; o.speed = 105; o.size = 48; o.csize = 40;
        o.zones = [
          { cls: "zone", x: 10, y: 14, w: 196, h: 306, label: F.zones.lab, lx: 26, ly: 36 },
          { cls: "zone zone-cloud", x: 220, y: 14, w: 844, h: 306, label: F.zones.cloud, lx: 236, ly: 36 },
          { cls: "zone-vpc", x: 514, y: 48, w: 140, h: 212, label: F.zones.vpc, lx: 526, ly: 66, lav: true }
        ];
        // Labels sit below or above their node, alternating, so neighbours never collide.
        var below = function (x) { return { x: x, y1: Y + 48, y2: Y + 66, anchor: "middle" }; };
        var above = function (x) { return { x: x, y1: Y - 50, y2: Y - 32, anchor: "middle" }; };
        o.n.mic = { x: 62, y: Y, lab: below(62) };
        o.n.zarr = { x: 150, y: Y, lab: above(150) };
        o.n.s3 = { x: 284, y: Y, lab: below(284) };
        o.n.lambda = { x: 370, y: Y, lab: above(370) };
        o.n.sqs = { x: 456, y: Y, lab: below(456) };
        o.n.cluster = { x: 580, y: Y, box: { x: 534, y: 74, w: 92, h: 156 }, lab: { x: 584, y1: 284, y2: 302, anchor: "middle" } };
        o.n.table = { x: 718, y: Y, lab: below(718) };
        o.n.db = { x: 806, y: Y, lab: above(806) };
        o.fork = P(524, Y); o.join = P(644, Y);
        for (i = 0; i < MAXW; i++) {
          y = Y - 63 + i * 18;
          o.slots.push({ inP: P(548, y), mid: P(580, y), outP: P(612, y), box: { x: 548, y: y - 7, w: 64, h: 14 } });
        }
        o.useLabel = { x: 882, y: 42, anchor: "start" };
        [74, 128, 182, 236].forEach(function (cy, k) {
          o.consumers[CONSUMERS[k]] = { x: 902, y: cy, lab: { x: 930, y1: cy - 3, y2: cy + 15, anchor: "start" } };
        });
        o.consumerPath = function (c) { return buildPath([P(806, Y), P(850, Y), P(872, c.y), P(902, c.y)]); };
        o.fan = function (c) { return [P(832, Y), P(850, Y), P(872, c.y), P(882, c.y)]; };
      } else {
        var X = 80;
        o.w = 340; o.h = 872; o.speed = 95; o.size = 44; o.csize = 40;
        o.zones = [
          { cls: "zone", x: 8, y: 8, w: 324, h: 148, label: F.zones.lab, lx: 322, ly: 28, anchor: "end" },
          { cls: "zone zone-cloud", x: 8, y: 166, w: 324, h: 698, label: F.zones.cloud, lx: 322, ly: 186, anchor: "end" },
          { cls: "zone-vpc", x: 12, y: 380, w: 316, h: 104, label: F.zones.vpc, lx: 320, ly: 398, lav: true, anchor: "end" }
        ];
        var side = function (yy) { return { x: 124, y1: yy - 3, y2: yy + 15, anchor: "start" }; };
        o.n.mic = { x: X, y: 50, lab: side(50) };
        o.n.zarr = { x: X, y: 116, lab: side(116) };
        o.n.s3 = { x: X, y: 214, lab: side(214) };
        o.n.lambda = { x: X, y: 278, lab: side(278) };
        o.n.sqs = { x: X, y: 342, lab: side(342) };
        o.n.cluster = { x: X, y: 430, box: { x: 14, y: 402, w: 132, h: 56 }, lab: { x: 160, y1: 427, y2: 445, anchor: "start" } };
        o.n.table = { x: X, y: 520, lab: side(520) };
        o.n.db = { x: X, y: 584, lab: side(584) };
        o.fork = P(X, 392); o.join = P(X, 470);
        for (i = 0; i < MAXW; i++) {
          var sx = X + (i - 3.5) * 16;
          o.slots.push({ inP: P(sx, 410), mid: P(sx, 430), outP: P(sx, 450), box: { x: sx - 5, y: 410, w: 10, h: 40 } });
        }
        o.useLabel = { x: 148, y: 636, anchor: "start" };
        [662, 718, 774, 830].forEach(function (cy, k) {
          o.consumers[CONSUMERS[k]] = { x: 112, y: cy, lab: { x: 148, y1: cy - 3, y2: cy + 15, anchor: "start" } };
        });
        o.consumerPath = function (c) { return buildPath([P(X, 584), P(X, c.y), P(112, c.y)]); };
        o.fan = function (c) { return [P(X, 606), P(X, c.y), P(92, c.y)]; };
      }
      var n = o.n;
      o.ingest = buildPath([n.mic, n.zarr, n.s3, n.lambda, n.sqs]);
      o.lanes = o.slots.map(function (sl) {
        var path = buildPath([n.sqs, o.fork, sl.inP, sl.mid, sl.outP, o.join, n.table, n.db]);
        path.dwellAt = path.cum[3];
        return path;
      });
      o.cpaths = {};
      CONSUMERS.forEach(function (key) { o.cpaths[key] = o.consumerPath(o.consumers[key]); });
      return o;
    }

    /* --- drawing --- */
    function iconGroup(g, x, y, size) {
      return svgEl("g", { transform: "translate(" + x + " " + y + ") scale(" + r1(size / 48 * 100) / 100 + ")" }, g);
    }
    function square(g) { svgEl("rect", { "class": "node-bg", x: -24, y: -24, width: 48, height: 48, rx: 10 }, g); }
    function drawIcon(g, key, x, y, size) {
      var ig = iconGroup(g, x, y, size), r, c;
      if (key === "mic") {
        svgEl("circle", { "class": "node-bg", cx: 0, cy: 0, r: 24 }, ig);
        svgEl("ellipse", { "class": "ic-cell", cx: 0, cy: 0, rx: 14, ry: 9.5, "stroke-width": 1.5 }, ig);
        svgEl("line", { "class": "ic-mt", x1: -8, y1: 0, x2: 8, y2: 0, "stroke-width": 1.5 }, ig);
        svgEl("circle", { "class": "ic-pole", cx: -8, cy: 0, r: 2.2 }, ig);
        svgEl("circle", { "class": "ic-pole", cx: 8, cy: 0, r: 2.2 }, ig);
        svgEl("rect", { "class": "ic-chr", x: -3.4, y: -3.5, width: 2.4, height: 7, rx: 1.2 }, ig);
        svgEl("rect", { "class": "ic-chr", x: 1, y: -3.5, width: 2.4, height: 7, rx: 1.2 }, ig);
      } else if (key === "zarr") {
        square(ig);
        var grid = [[0, 1, 1, 0], [1, 2, 3, 1], [1, 3, 2, 1], [0, 1, 1, 0]];
        for (r = 0; r < 4; r++) {
          for (c = 0; c < 4; c++) {
            svgEl("rect", { "class": "ic-z" + grid[r][c], x: -17 + c * 9, y: -17 + r * 9, width: 7, height: 7, rx: 1, "fill-opacity": grid[r][c] === 3 ? 0.8 : 1 }, ig);
          }
        }
      } else if (key === "s3") {
        square(ig);
        svgEl("ellipse", { "class": "glyph", cx: 0, cy: -9, rx: 13, ry: 4 }, ig);
        svgEl("path", { "class": "glyph", d: "M-13 -9 L-10 12 Q0 16 10 12 L13 -9" }, ig);
        svgEl("text", { "class": "glyph-text", x: 0, y: 7, "text-anchor": "middle" }, ig).textContent = "S3";
      } else if (key === "lambda") {
        square(ig);
        svgEl("path", { "class": "glyph", d: "M-7 -12 L8 11 M0.5 -0.5 L-8 11" }, ig);
      } else if (key === "sqs") {
        square(ig);
        [-11, -3, 5].forEach(function (yy) { svgEl("rect", { "class": "glyph", x: -15, y: yy, width: 18, height: 6, rx: 2 }, ig); });
        svgEl("rect", { "class": "meter", x: 8, y: -15, width: 7, height: 30, rx: 2 }, ig);
        sqsFill = svgEl("rect", { "class": "meter-fill", x: 8, y: 15, width: 7, height: 0, rx: 2 }, ig);
      } else if (key === "table") {
        svgEl("rect", { "class": "node-bg", x: -26, y: -22, width: 52, height: 44, rx: 9 }, ig);
        svgEl("rect", { "class": "ic-head", x: -17, y: -13, width: 34, height: 7, rx: 1.5 }, ig);
        [-3, 4, 11].forEach(function (yy) { svgEl("line", { "class": "grid-line", x1: -17, y1: yy, x2: 17, y2: yy }, ig); });
        [-6, 5].forEach(function (xx) { svgEl("line", { "class": "grid-line", x1: xx, y1: -6, x2: xx, y2: 14 }, ig); });
      } else if (key === "db") {
        square(ig);
        svgEl("ellipse", { "class": "glyph", cx: -2, cy: -11, rx: 12, ry: 4 }, ig);
        svgEl("path", { "class": "glyph", d: "M-14 -11 V11 Q-2 17 10 11 V-11 M-14 0 Q-2 6 10 0" }, ig);
        svgEl("rect", { "class": "lock", x: 6, y: 5, width: 11, height: 9, rx: 2 }, ig);
        svgEl("path", { "class": "lock-shackle", d: "M8.5 5 V2.5 a3 3 0 0 1 6 0 V5" }, ig);
      } else if (key === "dash") {
        square(ig);
        svgEl("path", { "class": "glyph", d: "M-15 -14 V13 H16" }, ig);
        dashBars = [0, 1, 2, 3].map(function (b) {
          return svgEl("rect", { "class": b % 2 ? "ic-bar alt" : "ic-bar", x: -10 + b * 7, y: 11, width: 5, height: 0, rx: 1 }, ig);
        });
      } else if (key === "ml") {
        square(ig);
        var left = [-11, 0, 11], right = [-6, 6];
        left.forEach(function (a) { right.forEach(function (b) { svgEl("line", { "class": "net", x1: -10, y1: a, x2: 10, y2: b }, ig); }); });
        left.forEach(function (a) { svgEl("circle", { "class": "net-node", cx: -10, cy: a, r: 3.2 }, ig); });
        right.forEach(function (b) { svgEl("circle", { "class": "net-node lav", cx: 10, cy: b, r: 3.6 }, ig); });
      } else if (key === "auto") {
        square(ig);
        svgEl("path", { "class": "glyph", d: "M-10 8 H10 L7 4 V-3 a7 7 0 0 0 -14 0 V4 Z M-3 11.5 a3 3 0 0 0 6 0" }, ig);
      } else if (key === "render") {
        square(ig);
        svgEl("path", { "class": "glyph", d: "M0 -14 L13 -7 V8 L0 15 L-13 8 V-7 Z M0 -14 V1 M-13 -7 L0 1 L13 -7" }, ig);
        svgEl("path", { "class": "cube-face", d: "M0 1 L13 -7 V8 L0 15 Z" }, ig);
      }
    }

    function label(g, lab, texts) {
      svgEl("text", { "class": "label", x: lab.x, y: lab.y1, "text-anchor": lab.anchor }, g).textContent = texts[0];
      svgEl("text", { "class": "sublabel", x: lab.x, y: lab.y2, "text-anchor": lab.anchor }, g).textContent = texts[1];
    }
    function nodeGroup(key) {
      var g = svgEl("g", { "class": "node", "data-step": STEP_OF[key], "data-key": key }, gStatic);
      g.addEventListener("pointerenter", function () { highlight(STEP_OF[key], true); });
      g.addEventListener("pointerleave", function () { highlight(STEP_OF[key], false); });
      nodeGroups.push(g);
      return g;
    }
    function wire(pts, cls) {
      svgEl("polyline", { "class": cls || "wire", points: pts.map(function (p) { return r1(p.x) + "," + r1(p.y); }).join(" ") }, gStatic);
    }

    function drawStatic() {
      clear(gStatic);
      nodeGroups = []; slotRects = []; dashBars = []; sqsFill = null;
      L.zones.forEach(function (z) {
        svgEl("rect", { "class": z.cls, x: z.x, y: z.y, width: z.w, height: z.h, rx: 16 }, gStatic);
        svgEl("text", { "class": "zone-label" + (z.lav ? " lav" : ""), x: z.lx, y: z.ly, "text-anchor": z.anchor || "start" }, gStatic).textContent = z.label;
      });
      wire(L.ingest.pts);
      L.lanes.forEach(function (lane) { wire(lane.pts.slice(1, 6)); });
      wire([L.n.sqs, L.fork]);
      wire([L.join, L.n.table, L.n.db]);
      CONSUMERS.forEach(function (key) { wire(L.fan(L.consumers[key])); });

      ["mic", "zarr", "s3", "lambda", "sqs", "table", "db"].forEach(function (key) {
        var n = L.n[key], g = nodeGroup(key);
        drawIcon(g, key, n.x, n.y, L.size);
        label(g, n.lab, F.nodes[key]);
      });
      var cl = L.n.cluster, gc = nodeGroup("cluster");
      svgEl("rect", { "class": "node-bg", x: cl.box.x, y: cl.box.y, width: cl.box.w, height: cl.box.h, rx: 10 }, gc);
      L.slots.forEach(function (sl) {
        var b = sl.box;
        slotRects.push(svgEl("rect", { "class": "box", x: r1(b.x), y: r1(b.y), width: b.w, height: b.h, rx: 3 }, gc));
      });
      label(gc, cl.lab, F.nodes.cluster);
      svgEl("text", { "class": "zone-label use", x: L.useLabel.x, y: L.useLabel.y, "text-anchor": L.useLabel.anchor }, gStatic).textContent = F.use;
      CONSUMERS.forEach(function (key) {
        var c = L.consumers[key], g = nodeGroup(key);
        drawIcon(g, key, c.x, c.y, L.csize);
        label(g, c.lab, F.nodes[key]);
      });
      updateDash();
      shown = {};
    }

    function highlight(step, on) {
      nodeGroups.forEach(function (g) { if (+g.getAttribute("data-step") === step) g.classList.toggle("is-active", on); });
      if (steps[step - 1]) steps[step - 1].classList.toggle("is-active", on);
    }
    steps.forEach(function (li) {
      var step = toInt(li.getAttribute("data-step"), 1, 8, 1);
      li.addEventListener("pointerenter", function () { highlight(step, true); });
      li.addEventListener("pointerleave", function () { highlight(step, false); });
    });

    /* --- simulation --- */
    function ping(key, ms) { pings[key] = simT + (ms || 260); }
    function launch(type, path, extra) {
      if (type !== "job" && packets.length >= MAX_PACKETS) return null;
      var el = pool.pop() || svgEl("rect", null, gPackets);
      el.removeAttribute("visibility");
      var p = { type: type, path: path, d: 0, dwell: 0, processed: false, kind: "", el: el, slot: -1, key: "", train: false, done: false };
      if (extra) for (var k in extra) if (Object.prototype.hasOwnProperty.call(extra, k)) p[k] = extra[k];
      packets.push(p);
      return p;
    }
    function retire(p) {
      p.el.setAttribute("visibility", "hidden");
      pool.push(p.el);
    }
    function pathFor(p) {
      if (p.type === "ingest") return L.ingest;
      if (p.type === "job") return L.lanes[p.slot];
      return L.cpaths[p.key];
    }
    function newImage() {
      if (!launch("ingest", L.ingest)) { queue++; }
    }
    // Running workers. Draining ones (finishing a last image before shutdown) are still
    // running, but no longer count towards the capacity the scaler aims for.
    function activeCount(includeDraining) {
      var n = 0;
      slots.forEach(function (s) { if (s.state !== "off" && (includeDraining || !s.drain)) n++; });
      return n;
    }

    function arrivals(ms) {
      arrivalClock += ms;
      if (workload === "daily") {
        if (arrivalClock >= nextArrival) {
          arrivalClock = 0;
          nextArrival = 1100 + rand() * 900;
          newImage();
        }
      } else if (burstLeft > 0) {
        if (arrivalClock >= BURST_GAP) {
          arrivalClock = 0;
          burstLeft--;
          newImage();
          if (!burstLeft) runOpen = true;
        }
      } else if (!runOpen && simT >= nextBurstAt) {
        burstLeft = BURST;
      }
    }

    function makeRow() {
      var cell = CELLS[Math.floor(rand() * CELLS.length)];
      var f = cell[1];
      var phase = Math.floor(rand() * 4);
      var row = {
        image: "img_" + String(1000 + imageNo++),
        cell: cell[0],
        phase: phase,
        spindle: 6 + 12 * f + (rand() - 0.5) * 1.6,
        area: 900 * f * f + (rand() - 0.5) * 60,
        flag: rand() < 0.08
      };
      phaseCounts[phase]++;
      if (tbody) {
        var tr = doc.createElement("tr");
        [row.image, row.cell, F.phases[phase], num(row.spindle, 1), num(Math.max(20, row.area), 0)].forEach(function (text) {
          var td = doc.createElement("td");
          td.textContent = text;
          tr.appendChild(td);
        });
        var qc = doc.createElement("td");
        var badge = doc.createElement("span");
        badge.className = "qc " + (row.flag ? "flag" : "pass");
        badge.textContent = row.flag ? F.flag : F.pass;
        qc.appendChild(badge);
        tr.appendChild(qc);
        tbody.insertBefore(tr, tbody.firstChild);
        while (tbody.children.length > TABLE_ROWS) tbody.removeChild(tbody.lastChild);
      }
      return row;
    }

    function consume(key, extra) {
      if (!launch("consumer", L.cpaths[key], extra ? Object.assign({ key: key }, extra) : { key: key })) {
        deliver({ key: key, train: !!(extra && extra.train) });
      }
    }
    function updateDash() {
      var top = Math.max.apply(null, phaseCounts) || 1;
      dashBars.forEach(function (bar, i) {
        var h = phaseCounts[i] ? 4 + 20 * phaseCounts[i] / top : 0;
        setAttrs(bar, { y: r1(11 - h), height: r1(h) });
      });
    }
    function deliver(p) {
      ping(p.key);
      if (p.key === "dash") {
        updateDash();
      } else if (p.key === "ml") {
        if (p.train) model++;
        else predictions++;
      } else if (p.key === "auto") {
        alerts++;
      }
    }

    function arrive(p) {
      if (p.type === "ingest") {
        queue++;
        ping("sqs");
      } else if (p.type === "job") {
        stored++;
        ping("db");
        var row = makeRow();
        consume("dash");
        if (stored % 10 === 0) consume("ml", { train: true });
        else if (model > 0) consume("ml");
        if (row.flag) consume("auto");
        if (row.phase === 1 || row.phase === 2) consume("render");
      } else {
        deliver(p);
      }
    }

    function finishJob(p) {
      var slot = slots[p.slot];
      processed++;
      p.processed = true;
      if (slot.drain) { slot.state = "off"; slot.drain = false; }
      else { slot.state = "idle"; slot.idleSince = simT; }
    }

    function dispatch() {
      for (var i = 0; i < MAXW && queue > 0; i++) {
        var slot = slots[i];
        if (slot.state === "idle" && !slot.drain) {
          queue--;
          slot.state = "busy";
          ping("lambda", 160);
          launch("job", L.lanes[i], { slot: i });
        }
      }
    }

    function startSlot(delay) {
      for (var i = 0; i < MAXW; i++) {
        if (slots[i].state === "off") { slots[i].state = "starting"; slots[i].readyAt = simT + delay; return true; }
      }
      return false;
    }
    function keepDraining() {
      for (var i = 0; i < MAXW; i++) {
        if (slots[i].drain) { slots[i].drain = false; return true; }
      }
      return false;
    }
    function stopSlot(minIdle) {
      for (var i = MAXW - 1; i >= 0; i--) {
        var s = slots[i];
        if (s.state === "starting" || (s.state === "idle" && simT - s.idleSince >= minIdle)) { s.state = "off"; s.drain = false; return true; }
      }
      return false;
    }

    function scale(ms) {
      slots.forEach(function (s) {
        if (s.state === "starting" && simT >= s.readyAt) { s.state = "idle"; s.idleSince = simT; }
      });
      var active = activeCount(false);
      if (autoScale) {
        var busy = 0;
        slots.forEach(function (s) { if (s.state === "busy") busy++; });
        var desired = clamp(busy + Math.ceil(queue / 3), 0, MAXW);
        scaleClock += ms;
        if (desired > active && scaleClock >= 600) {
          if (startSlot(900)) scaleClock = 0;
        } else if (desired < active && scaleClock >= 500) {
          if (stopSlot(2000)) scaleClock = 0;
        }
      } else {
        while (active < target && (keepDraining() || startSlot(400))) active++;
        while (active > target) {
          if (stopSlot(0)) { active--; continue; }
          // Only busy workers are left: let them finish their image, then shut down.
          var drained = false;
          for (var i = MAXW - 1; i >= 0 && !drained; i--) {
            if (slots[i].state === "busy" && !slots[i].drain) { slots[i].drain = true; drained = true; }
          }
          if (!drained) break;
          active--;
        }
      }
      if (runOpen && burstLeft === 0 && queue === 0 && !packets.some(function (p) { return p.type !== "consumer"; })) {
        runOpen = false;
        nextBurstAt = simT + BURST_PAUSE;
        consume("auto");  // "run complete" notification
      }
    }

    function step(dt) {
      var ms = dt * 1000;
      simT += ms;
      arrivals(ms);
      var v = L.speed * dt;
      packets.forEach(function (p) {
        if (p.dwell > 0) {
          p.dwell -= ms;
          if (p.dwell <= 0) { p.dwell = 0; finishJob(p); }
          return;
        }
        p.d += v;
        if (p.type === "job" && !p.processed && p.d >= p.path.dwellAt) {
          p.d = p.path.dwellAt;
          p.dwell = DWELL_MS * (0.75 + rand() * 0.5);
          return;
        }
        if (p.d >= p.path.len) { p.done = true; arrive(p); }
      });
      if (packets.some(function (p) { return p.done; })) {
        packets = packets.filter(function (p) {
          if (p.done) { retire(p); return false; }
          return true;
        });
      }
      // Scale first, so a worker that has just booted takes an image in the same step.
      scale(ms);
      dispatch();
    }

    /* --- rendering --- */
    function text(el, value) {
      if (el && shown[el.id] !== value) { el.textContent = value; shown[el.id] = value; }
    }
    function render() {
      packets.forEach(function (p) {
        var kind;
        if (p.type === "ingest") kind = p.d < p.path.cum[1] ? "sample" : "pixel";
        else if (p.type === "job") kind = p.processed ? "row" : "pixel";
        else kind = p.key;
        var s = SHAPES[kind];
        if (p.kind !== kind) {
          p.kind = kind;
          setAttrs(p.el, { width: s.w, height: s.h, rx: s.rx, "class": s.cls });
        }
        var pos = pointAt(p.path, p.d);
        setAttrs(p.el, { x: r1(pos.x - s.w / 2), y: r1(pos.y - s.h / 2) });
      });
      slotRects.forEach(function (rect, i) {
        var st = slots[i].state;
        var cls = "box " + st + (slots[i].drain ? " draining" : "");
        if (rect.getAttribute("class") !== cls) rect.setAttribute("class", cls);
      });
      if (sqsFill) {
        var h = 30 * Math.min(1, queue / 24);
        setAttrs(sqsFill, { y: r1(15 - h), height: r1(h) });
      }
      nodeGroups.forEach(function (g) {
        var key = g.getAttribute("data-key");
        g.classList.toggle("ping", (pings[key] || 0) > simT);
      });
      var active = activeCount(false);
      text(out.workers, workersText(active));
      if (autoScale) {
        var value = String(clamp(active, 1, MAXW));
        if (slider.value !== value) slider.value = value;
        if (slider.getAttribute("aria-valuetext") !== workersText(active)) slider.setAttribute("aria-valuetext", workersText(active));
      }
      text(out.queue, num(queue));
      text(out.done, num(processed));
      text(out.stored, num(stored));
      text(out.pred, num(predictions));
      text(out.alert, num(alerts));
    }

    function advance(seconds) {
      for (var t = 0; t < seconds; t += 1 / 30) step(1 / 30);
      render();
    }

    /* --- animation loop --- */
    function frame(t) {
      raf = 0;
      if (!last) last = t;
      var dt = Math.min(0.05, (t - last) / 1000);
      last = t;
      step(dt);
      render();
      schedule();
    }
    function schedule() {
      if (playing && visible && !doc.hidden && !raf) raf = window.requestAnimationFrame(frame);
    }
    function halt() {
      if (raf) { window.cancelAnimationFrame(raf); raf = 0; }
      last = 0;
    }
    function setPlaying(on) {
      playing = on;
      toggle.textContent = playing ? F.pause : F.play;
      if (playing) schedule(); else halt();
    }

    function setMode(m) {
      if (m === mode) return;
      var first = !mode;
      mode = m;
      halt();
      // Keep every packet's progress when the layout changes, so nothing is lost or counted twice.
      var progress = packets.map(function (p) { return p.path ? p.d / p.path.len : 0; });
      L = layoutFor(mode);
      svg.setAttribute("viewBox", "0 0 " + L.w + " " + L.h);
      svg.classList.toggle("is-vertical", mode !== "wide");
      drawStatic();
      packets.forEach(function (p, i) {
        p.path = pathFor(p);
        p.d = progress[i] * p.path.len;
        if (p.type === "job") {
          if (p.dwell > 0 || (!p.processed && p.d > p.path.dwellAt)) p.d = p.path.dwellAt;
          if (p.processed && p.d < p.path.dwellAt) p.d = p.path.dwellAt;
        }
        p.kind = "";
      });
      if (first) advance(24); else render();  // warm up once so the scene and table start filled
      schedule();
    }
    var measuredWidth = -1;
    function measureMode() {
      var width = host.clientWidth || svg.getBoundingClientRect().width;
      if (width === measuredWidth) return;  // only the width decides the layout
      measuredWidth = width;
      host.classList.toggle("split", width < WIDE_MIN && width >= SPLIT_MIN);
      setMode(width >= WIDE_MIN ? "wide" : "vertical");
    }

    function workersText(n) {
      return fmt(n === 1 ? F.worker1 : F.workerN, { n: n });
    }
    function sliderText() {
      slider.setAttribute("aria-valuetext", workersText(target));
    }
    function nudge(seconds) {
      // While paused (or with reduced motion) show the effect of a control as a new still frame.
      if (!playing) advance(seconds); else render();
    }

    slider.addEventListener("input", function () {
      target = toInt(slider.value, 1, MAXW, 3);
      sliderText();
      if (!autoScale) { scale(0); render(); }
    });
    // "change" fires when a drag ends (and on every key press): long enough for
    // new workers to boot and for workers that were told to stop to finish.
    slider.addEventListener("change", function () {
      if (!autoScale) nudge(2.5);
    });
    autoBox.addEventListener("change", function () {
      autoScale = autoBox.checked;
      slider.disabled = autoScale;
      slots.forEach(function (s) { s.drain = false; });
      if (!autoScale) {
        // Keep the workers that are running now; the slider already shows how many.
        target = clamp(activeCount(false), 1, MAXW);
        slider.value = String(target);
        sliderText();
        scale(0);
      }
      nudge(2);
    });
    workloadBtns.forEach(function (btn) {
      btn.addEventListener("click", function () {
        var next = btn.getAttribute("data-workload") === "screen" ? "screen" : "daily";
        workloadBtns.forEach(function (b) { b.setAttribute("aria-pressed", String(b === btn)); });
        if (next === workload) return;
        workload = next;
        arrivalClock = 0;
        if (workload === "screen") { burstLeft = BURST; runOpen = false; }
        else { burstLeft = 0; runOpen = false; nextArrival = 400; }
        nudge(6);
      });
    });
    toggle.addEventListener("click", function () { setPlaying(!playing); });
    doc.addEventListener("visibilitychange", function () { if (doc.hidden) halt(); else schedule(); });
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(function (entries) {
        visible = entries[entries.length - 1].isIntersecting;
        if (visible) schedule(); else halt();
      }).observe(host);
    }
    if ("ResizeObserver" in window) new ResizeObserver(measureMode).observe(host);
    else window.addEventListener("resize", measureMode);
    onReducedMotion(function () { setPlaying(false); });

    slider.disabled = autoScale;
    sliderText();
    toggle.textContent = playing ? F.pause : F.play;
    measureMode();
  }

  function init() {
    [initTheme, initHeaderOffset, initMenu, initToTop, initRoleToggles, initSkillFilters, initPublications, initContact, initSpindle, initFlow].forEach(safe);
  }
  if (doc.readyState === "loading") doc.addEventListener("DOMContentLoaded", init);
  else init();
})();
