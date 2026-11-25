/*
 * Dr. Chukwuebuka William Okafornta: CV site behaviour.
 * Plain ES2015, no dependencies, no network access, no innerHTML.
 * Every feature is optional: the page is complete without JavaScript.
 */
(function () {
  "use strict";

  var doc = document;
  var SVGNS = "http://www.w3.org/2000/svg";
  var reduceMQ = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;

  function prefersReduced() { return !!(reduceMQ && reduceMQ.matches); }
  function byId(id) { return doc.getElementById(id); }
  function each(list, fn) { Array.prototype.forEach.call(list, fn); }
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
  function onReducedMotion(fn) {
    if (!reduceMQ) return;
    var handler = function () { if (reduceMQ.matches) fn(); };
    if (reduceMQ.addEventListener) reduceMQ.addEventListener("change", handler);
    else if (reduceMQ.addListener) reduceMQ.addListener(handler);
  }
  function safe(fn) {
    try { fn(); } catch (err) { if (window.console) console.error(err); }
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
  }

  /* ---------- Mobile menu ---------- */
  function initMenu() {
    var btn = byId("menuBtn");
    var nav = byId("site-nav");
    var header = doc.querySelector(".side");
    if (!btn || !nav) return;
    var mq = window.matchMedia ? window.matchMedia("(max-width: 900px)") : null;

    function setOpen(open, returnFocus) {
      nav.classList.toggle("open", open);
      btn.setAttribute("aria-expanded", String(open));
      btn.textContent = open ? "Close" : "Menu";
      if (!open && returnFocus) btn.focus();
    }
    btn.addEventListener("click", function () { setOpen(!nav.classList.contains("open"), false); });
    nav.addEventListener("click", function (e) {
      var link = e.target.closest ? e.target.closest("a") : null;
      if (link && nav.classList.contains("open")) setOpen(false, false);
    });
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
    if (mq) {
      var onChange = function () { if (!mq.matches) setOpen(false, false); };
      if (mq.addEventListener) mq.addEventListener("change", onChange);
      else if (mq.addListener) mq.addListener(onChange);
    }
  }

  /* ---------- Scrollspy and back-to-top ---------- */
  function initScrollSpy() {
    var nav = byId("site-nav");
    var toTop = byId("toTop");
    if (!nav) return;
    var links = Array.prototype.slice.call(nav.querySelectorAll('a[href^="#"]'));
    var targets = links.map(function (a) { return byId(a.getAttribute("href").slice(1)); });
    var current = -1;
    var ticking = false;

    function update() {
      ticking = false;
      var marker = window.innerHeight * 0.3;
      var idx = 0;
      for (var i = 0; i < targets.length; i++) {
        if (targets[i] && targets[i].getBoundingClientRect().top <= marker) idx = i;
      }
      var scroller = doc.scrollingElement || doc.documentElement;
      if (window.innerHeight + window.pageYOffset >= scroller.scrollHeight - 4) idx = targets.length - 1;
      if (idx !== current) {
        current = idx;
        links.forEach(function (a, n) {
          if (n === idx) a.setAttribute("aria-current", "location");
          else a.removeAttribute("aria-current");
        });
      }
      if (toTop) toTop.classList.toggle("show", window.pageYOffset > 600);
    }
    function request() {
      if (!ticking) { ticking = true; window.requestAnimationFrame(update); }
    }
    window.addEventListener("scroll", request, { passive: true });
    window.addEventListener("resize", request);
    update();

    if (toTop) {
      toTop.addEventListener("click", function () {
        window.scrollTo({ top: 0, behavior: prefersReduced() ? "auto" : "smooth" });
        var main = byId("content");
        if (main) main.focus({ preventScroll: true });
      });
    }
  }

  /* ---------- Expandable roles ---------- */
  function initRoleToggles() {
    each(doc.querySelectorAll(".toggle"), function (btn) {
      var item = btn.closest(".t-item");
      if (!item) return;
      var more = btn.getAttribute("data-more") || btn.textContent;
      var less = btn.getAttribute("data-less") || "Show fewer details";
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
            ? "Showing all " + skills.length + " skill groups"
            : "Showing " + shown + " of " + skills.length + " skill groups";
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
    var pubs = Array.prototype.slice.call(doc.querySelectorAll(".pub"));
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
          ? "Showing all " + pubs.length + " peer-reviewed papers"
          : "Showing " + shown + " of " + pubs.length + " papers";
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
            function () { say("Email address copied"); },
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

  /* ---------- Hero: dividing-cell illustration ---------- */
  function initSpindle() {
    var svg = byId("spindle");
    var slider = byId("cellSize");
    var out = byId("sizeOut");
    var replay = byId("replay");
    if (!svg || !slider || !out || !replay) return;

    var C = { mem: "#B9B1E6", fill: "#F1EFFC", mt: "#8FC1B5", mtDark: "#3A7365", chr: "#E9A9A1", chrDark: "#C97F76", ast: "#CFE3DD" };
    var cx = 200, cy = 125, i;
    clear(svg);
    var membrane = svgEl("ellipse", { cx: cx, cy: cy, fill: C.fill, stroke: C.mem, "stroke-width": 2.5 }, svg);
    var astral = [], interpolar = [], kinetochore = [], chromosomes = [], centrosomes = [];
    for (i = 0; i < 14; i++) astral.push(svgEl("line", { stroke: C.ast, "stroke-width": 1.6, "stroke-linecap": "round" }, svg));
    for (i = 0; i < 10; i++) interpolar.push(svgEl("path", { fill: "none", stroke: C.mt, "stroke-width": 1.4, opacity: 0.75 }, svg));
    for (i = 0; i < 8; i++) kinetochore.push(svgEl("line", { stroke: C.mt, "stroke-width": 1.8, "stroke-linecap": "round" }, svg));
    for (i = 0; i < 8; i++) chromosomes.push(svgEl("rect", { width: 8, rx: 4, fill: C.chr, stroke: C.chrDark, "stroke-width": 1 }, svg));
    for (i = 0; i < 2; i++) {
      centrosomes.push([svgEl("circle", { cy: cy, fill: C.ast }, svg), svgEl("circle", { cy: cy, fill: C.mtDark }, svg)]);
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

    slider.addEventListener("input", function () {
      var v = toInt(slider.value, 55, 100, 100);
      size = v / 100;
      out.textContent = v === 100 ? "Cell at full size." : "Cell at " + v + "% of full size.";
      slider.setAttribute("aria-valuetext", v + "% of full size");
      draw();
    });
    replay.addEventListener("click", play);
    onReducedMotion(function () { clearTimeout(timer); window.cancelAnimationFrame(raf); phase = 1; draw(); });

    if (prefersReduced()) { phase = 1; draw(); }
    else { draw(); timer = setTimeout(play, 500); }
  }

  /* ---------- Cell-to-cloud pipeline ---------- */
  function initFlow() {
    var svg = byId("flow");
    var toggle = byId("flowToggle");
    var workersInput = byId("workers");
    var workersOut = byId("workersOut");
    var queueOut = byId("queueOut");
    var doneOut = byId("doneOut");
    if (!svg || !toggle || !workersInput) return;
    var steps = Array.prototype.slice.call(doc.querySelectorAll("#flowSteps li"));
    var host = svg.parentNode;

    // QUEUE_CAP packets wait in front of the workers; any further backlog stays in S3 (up to HOLD_CAP new arrivals).
    var MAX_PACKETS = 40, SPAWN_MS = 420, DWELL_MS = 1600, QUEUE_CAP = 7, HOLD_CAP = 6, GAP = 8, WIDE_MIN = 720;
    var SHAPES = {
      sample: { w: 9, h: 9, rx: 4.5, cls: "pk-sample" },
      pixel: { w: 8, h: 8, rx: 1.5, cls: "pk-pixel" },
      feature: { w: 13, h: 6, rx: 2, cls: "pk-feature" }
    };
    var LABELS = [
      ["1 · Acquire", "Microscope"],
      ["2 · Digitise", "Pixel arrays"],
      ["3 · Ingest", "Amazon S3"],
      ["4 · Validate", "AWS Lambda · SQL"],
      ["5 · Process", "Docker on EC2"],
      ["6 · Analyse", "Tables · dashboards"]
    ];

    var mode = "", L = null;
    var workers = toInt(workersInput.value, 1, 6, 3);
    var packets = [], queue = [], held = [], laneBusy = [], pool = [];
    var processed = 0, spawnClock = SPAWN_MS, pingUntil = 0;
    var playing = !prefersReduced(), visible = true, raf = 0, last = 0;
    var gStatic = svgEl("g", null, svg);
    var gPackets = svgEl("g", null, svg);
    var nodes = [], boxes = [];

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

    function layoutFor(m, k) {
      var o = { mode: m, k: k, lanes: [] };
      var i, off;
      if (m === "wide") {
        o.w = 880; o.h = 300; o.speed = 95;
        o.nodes = [{ x: 72, y: 136 }, { x: 182, y: 136 }, { x: 330, y: 136 }, { x: 452, y: 136 }, { x: 620, y: 136 }, { x: 792, y: 136 }];
        o.zones = [
          { cls: "zone", x: 12, y: 16, w: 228, h: 268, label: "LAB", lx: 28, ly: 38 },
          { cls: "zone zone-cloud", x: 256, y: 16, w: 612, h: 268, label: "AWS CLOUD", lx: 272, ly: 38 },
          { cls: "zone-vpc", x: 538, y: 42, w: 164, h: 178, label: "PRIVATE VPC", lx: 550, ly: 58, lav: true }
        ];
        o.cluster = { x: 586, y: 62, w: 68, h: 148 };
        o.fork = { x: 562, y: 136 }; o.join = { x: 678, y: 136 };
        var sp = k > 1 ? Math.min(28, 120 / (k - 1)) : 0;
        for (i = 0; i < k; i++) {
          off = (i - (k - 1) / 2) * sp;
          o.lanes.push({ inP: { x: 598, y: 136 + off }, mid: { x: 620, y: 136 + off }, outP: { x: 642, y: 136 + off }, box: { x: 598, y: 128 + off, w: 44, h: 16 } });
        }
        o.label = function (n) { return { x: n.x, y1: 246, y2: 265, anchor: "middle" }; };
      } else {
        o.w = 380; o.h = 620; o.speed = 80;
        o.nodes = [{ x: 60, y: 70 }, { x: 60, y: 140 }, { x: 60, y: 252 }, { x: 60, y: 318 }, { x: 60, y: 450 }, { x: 60, y: 566 }];
        o.zones = [
          { cls: "zone", x: 10, y: 10, w: 360, h: 168, label: "LAB", lx: 120, ly: 32 },
          { cls: "zone zone-cloud", x: 10, y: 192, w: 360, h: 418, label: "AWS CLOUD", lx: 120, ly: 214 },
          { cls: "zone-vpc", x: 16, y: 392, w: 348, h: 120, label: "PRIVATE VPC", lx: 352, ly: 408, lav: true, anchor: "end" }
        ];
        o.cluster = { x: 16, y: 420, w: 88, h: 60 };
        o.fork = { x: 60, y: 408 }; o.join = { x: 60, y: 496 };
        var spv = k > 1 ? Math.min(16, 70 / (k - 1)) : 0;
        for (i = 0; i < k; i++) {
          off = (i - (k - 1) / 2) * spv;
          o.lanes.push({ inP: { x: 60 + off, y: 432 }, mid: { x: 60 + off, y: 450 }, outP: { x: 60 + off, y: 468 }, box: { x: 54 + off, y: 432, w: 12, h: 36 } });
        }
        o.label = function (n) { return { x: 118, y1: n.y - 2, y2: n.y + 15, anchor: "start" }; };
      }
      var N = o.nodes;
      o.pre = buildPath([N[0], N[1], N[2], N[3], o.fork]);
      o.post = buildPath([o.join, N[5]]);
      o.lanes.forEach(function (lane) {
        var path = buildPath([o.fork, lane.inP, lane.mid, lane.outP, o.join]);
        lane.path = path;
        lane.dwellAt = path.cum[2];
      });
      return o;
    }

    function drawNodeIcon(g, idx, n) {
      var x = n.x, y = n.y;
      if (idx === 0) {
        svgEl("circle", { "class": "node-bg", cx: x, cy: y, r: 24 }, g);
        svgEl("ellipse", { cx: x, cy: y, rx: 14, ry: 9.5, fill: "#F1EFFC", stroke: "#B9B1E6", "stroke-width": 1.5 }, g);
        svgEl("line", { x1: x - 8, y1: y, x2: x + 8, y2: y, stroke: "#8FC1B5", "stroke-width": 1.5 }, g);
        svgEl("circle", { cx: x - 8, cy: y, r: 2.2, fill: "#3A7365" }, g);
        svgEl("circle", { cx: x + 8, cy: y, r: 2.2, fill: "#3A7365" }, g);
        svgEl("rect", { x: x - 3.4, y: y - 3.5, width: 2.4, height: 7, rx: 1.2, fill: "#E9A9A1" }, g);
        svgEl("rect", { x: x + 1, y: y - 3.5, width: 2.4, height: 7, rx: 1.2, fill: "#E9A9A1" }, g);
      } else if (idx === 1) {
        svgEl("rect", { "class": "node-bg", x: x - 24, y: y - 24, width: 48, height: 48, rx: 10 }, g);
        var shades = ["#F0EEFB", "#C7C1EB", "#B9B1E6", "#5B5296"];
        var grid = [[0, 1, 1, 0], [1, 2, 3, 1], [1, 3, 2, 1], [0, 1, 1, 0]];
        for (var r = 0; r < 4; r++) {
          for (var c = 0; c < 4; c++) {
            svgEl("rect", { x: x - 17 + c * 9, y: y - 17 + r * 9, width: 7, height: 7, rx: 1, fill: shades[grid[r][c]], "fill-opacity": grid[r][c] === 3 ? 0.8 : 1 }, g);
          }
        }
      } else if (idx === 2) {
        svgEl("rect", { "class": "node-bg", x: x - 24, y: y - 24, width: 48, height: 48, rx: 10 }, g);
        svgEl("ellipse", { "class": "glyph", cx: x, cy: y - 9, rx: 13, ry: 4 }, g);
        svgEl("path", { "class": "glyph", d: "M" + (x - 13) + " " + (y - 9) + " L" + (x - 10) + " " + (y + 12) + " Q" + x + " " + (y + 16) + " " + (x + 10) + " " + (y + 12) + " L" + (x + 13) + " " + (y - 9) }, g);
        svgEl("text", { "class": "glyph-text", x: x, y: y + 7, "text-anchor": "middle" }, g).textContent = "S3";
      } else if (idx === 3) {
        svgEl("rect", { "class": "node-bg", x: x - 24, y: y - 24, width: 48, height: 48, rx: 10 }, g);
        svgEl("path", { "class": "glyph", d: "M" + (x - 7) + " " + (y - 12) + " L" + (x + 8) + " " + (y + 11) + " M" + (x + 0.5) + " " + (y - 0.5) + " L" + (x - 8) + " " + (y + 11) }, g);
      } else if (idx === 4) {
        var cl = L.cluster;
        svgEl("rect", { "class": "node-bg", x: cl.x, y: cl.y, width: cl.w, height: cl.h, rx: 10 }, g);
      } else {
        svgEl("rect", { "class": "node-bg", x: x - 26, y: y - 24, width: 52, height: 48, rx: 10 }, g);
        svgEl("path", { "class": "glyph", d: "M" + (x - 16) + " " + (y - 14) + " V" + (y + 13) + " H" + (x + 17) }, g);
        [10, 17, 12, 21].forEach(function (h, b) {
          svgEl("rect", { x: x - 11 + b * 7, y: y + 11 - h, width: 5, height: h, rx: 1, fill: b % 2 ? "#3A7365" : "#8FC1B5" }, g);
        });
      }
    }

    function drawStatic() {
      clear(gStatic);
      nodes = []; boxes = [];
      L.zones.forEach(function (z) {
        svgEl("rect", { "class": z.cls, x: z.x, y: z.y, width: z.w, height: z.h, rx: 16 }, gStatic);
        svgEl("text", { "class": "zone-label" + (z.lav ? " lav" : ""), x: z.lx, y: z.ly, "text-anchor": z.anchor || "start" }, gStatic).textContent = z.label;
      });
      var wire = function (pts) {
        svgEl("polyline", { "class": "wire", points: pts.map(function (p) { return r1(p.x) + "," + r1(p.y); }).join(" ") }, gStatic);
      };
      wire(L.pre.pts);
      L.lanes.forEach(function (lane) { wire(lane.path.pts); });
      wire(L.post.pts);

      L.nodes.forEach(function (n, idx) {
        var g = svgEl("g", { "class": "node", "data-step": idx + 1 }, gStatic);
        drawNodeIcon(g, idx, n);
        if (idx === 4) {
          L.lanes.forEach(function (lane) {
            var b = lane.box;
            boxes.push(svgEl("rect", { "class": "box", x: r1(b.x), y: r1(b.y), width: b.w, height: b.h, rx: 3 }, g));
            if (L.mode === "wide") {
              svgEl("line", { "class": "slat", x1: r1(b.x + 6), y1: r1(b.y + 5), x2: r1(b.x + 12), y2: r1(b.y + 5) }, g);
              svgEl("line", { "class": "slat", x1: r1(b.x + b.w - 12), y1: r1(b.y + 11), x2: r1(b.x + b.w - 6), y2: r1(b.y + 11) }, g);
            }
          });
        }
        var lp = L.label(n, idx);
        svgEl("text", { "class": "label", x: lp.x, y: lp.y1, "text-anchor": lp.anchor }, g).textContent = LABELS[idx][0];
        svgEl("text", { "class": "sublabel", x: lp.x, y: lp.y2, "text-anchor": lp.anchor }, g).textContent = LABELS[idx][1];
        g.addEventListener("pointerenter", function () { highlight(idx, true); });
        g.addEventListener("pointerleave", function () { highlight(idx, false); });
        nodes.push(g);
      });
    }

    function highlight(idx, on) {
      if (nodes[idx]) nodes[idx].classList.toggle("is-active", on);
      if (steps[idx]) steps[idx].classList.toggle("is-active", on);
    }
    steps.forEach(function (li, idx) {
      li.addEventListener("pointerenter", function () { highlight(idx, true); });
      li.addEventListener("pointerleave", function () { highlight(idx, false); });
    });

    function recomputeLaneBusy() {
      laneBusy = [];
      for (var i = 0; i < workers; i++) laneBusy.push(false);
      packets.forEach(function (p) {
        if (p.stage === "lane" && !p.processed && p.lane < workers) laneBusy[p.lane] = true;
      });
    }
    function freeLane() {
      for (var i = 0; i < laneBusy.length; i++) if (!laneBusy[i]) return i;
      return -1;
    }
    function assign(p, lane) {
      p.stage = "lane";
      p.lane = lane;
      p.path = L.lanes[lane].path;
      p.dwellAt = L.lanes[lane].dwellAt;
      p.d = 0; p.dwell = 0; p.processed = false;
      laneBusy[lane] = true;
    }
    function spawn() {
      var el = pool.pop() || svgEl("rect", null, gPackets);
      el.removeAttribute("visibility");
      packets.push({ stage: "pre", d: 0, lane: -1, path: null, dwell: 0, dwellAt: 0, processed: false, kind: "", el: el });
    }
    function retire(p) {
      p.el.setAttribute("visibility", "hidden");
      pool.push(p.el);
    }

    function step(dt) {
      var v = L.speed, ms = dt * 1000, i, p;
      spawnClock += ms;
      if (spawnClock >= SPAWN_MS) {
        if (packets.length < MAX_PACKETS && held.length < HOLD_CAP) { spawn(); spawnClock -= SPAWN_MS; }
        else spawnClock = SPAWN_MS;
      }
      // Backpressure: S3 releases data only while the queue in front of the workers has room.
      var gate = L.pre.cum[2], transit = 0, nearGate = false;
      packets.forEach(function (pk) {
        if (pk.stage === "pre" && pk.d > gate) {
          transit++;
          if (pk.d < gate + 2 * GAP) nearGate = true;
        }
      });
      if (held.length && !nearGate && queue.length + transit < QUEUE_CAP) {
        p = held.shift();
        p.stage = "pre";
        p.d = gate + 0.01;
        transit++;
      }
      // Queue: slide forward and hand the head to a free worker.
      for (i = 0; i < queue.length; i++) {
        p = queue[i];
        p.d = Math.min(L.pre.len - i * GAP, p.d + v * dt);
      }
      while (queue.length && queue[0].d >= L.pre.len - 0.5) {
        var lane = freeLane();
        if (lane < 0) break;
        assign(queue.shift(), lane);
      }
      var finished = [];
      packets.forEach(function (pk) {
        if (pk.stage === "pre") {
          var before = pk.d;
          pk.d += v * dt;
          if (before <= gate && pk.d > gate) {
            if (queue.length + transit >= QUEUE_CAP) { pk.d = gate; pk.stage = "held"; held.push(pk); return; }
            transit++;
          }
          var stop = L.pre.len - queue.length * GAP;
          if (pk.d >= stop) {
            var free = queue.length === 0 ? freeLane() : -1;
            if (free >= 0) assign(pk, free);
            else { pk.d = stop; pk.stage = "queue"; queue.push(pk); }
          }
        } else if (pk.stage === "lane") {
          if (pk.dwell > 0) {
            pk.dwell -= ms;
            if (pk.dwell <= 0) {
              pk.dwell = 0; pk.processed = true;
              if (pk.lane < laneBusy.length) laneBusy[pk.lane] = false;
            }
          } else if (!pk.processed) {
            pk.d = Math.min(pk.dwellAt, pk.d + v * dt);
            if (pk.d >= pk.dwellAt) pk.dwell = DWELL_MS;
          } else {
            pk.d += v * dt;
            if (pk.d >= pk.path.len) { pk.stage = "post"; pk.d = 0; }
          }
        } else if (pk.stage === "post") {
          pk.d += v * dt;
          if (pk.d >= L.post.len) finished.push(pk);
        }
      });
      if (finished.length) {
        processed += finished.length;
        pingUntil = (window.performance ? performance.now() : Date.now()) + 220;
        packets = packets.filter(function (pk) { return finished.indexOf(pk) < 0; });
        finished.forEach(retire);
      }
    }

    function render() {
      var busy = {};
      packets.forEach(function (p) {
        var pos, kind;
        if (p.stage === "pre" || p.stage === "queue" || p.stage === "held") {
          pos = pointAt(L.pre, p.d);
          kind = p.d < L.pre.cum[1] ? "sample" : "pixel";
        } else if (p.stage === "lane") {
          pos = pointAt(p.path, p.d);
          kind = p.processed ? "feature" : "pixel";
          if (p.dwell > 0) busy[p.lane] = true;
        } else {
          pos = pointAt(L.post, p.d);
          kind = "feature";
        }
        var s = SHAPES[kind];
        if (p.kind !== kind) {
          p.kind = kind;
          setAttrs(p.el, { width: s.w, height: s.h, rx: s.rx, "class": s.cls });
        }
        setAttrs(p.el, { x: r1(pos.x - s.w / 2), y: r1(pos.y - s.h / 2) });
      });
      boxes.forEach(function (b, i) { b.classList.toggle("busy", !!busy[i]); });
      var now = window.performance ? performance.now() : Date.now();
      if (nodes[5]) nodes[5].classList.toggle("ping", now < pingUntil);
      if (queueOut) queueOut.textContent = String(queue.length + held.length);
      if (doneOut) doneOut.textContent = String(processed);
    }

    function prewarm(seconds) {
      var keep = processed;  // the warm-up only fills the scene; it must not count as work done
      for (var t = 0; t < seconds; t += 1 / 30) step(1 / 30);
      processed = keep;
      render();
    }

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

    function setMode(m) {
      if (m === mode) return;
      mode = m;
      halt();
      packets.forEach(retire);
      packets = []; queue = []; held = [];
      L = layoutFor(mode, workers);
      svg.setAttribute("viewBox", "0 0 " + L.w + " " + L.h);
      svg.classList.toggle("is-vertical", mode !== "wide");
      recomputeLaneBusy();
      drawStatic();
      prewarm(12);
      schedule();
    }
    function setWorkers(k) {
      workers = k;
      L = layoutFor(mode, workers);
      var requeue = [];
      packets.forEach(function (p) {
        if (p.stage !== "lane") return;
        if (p.lane < k) {
          // Same worker, new geometry: follow the redrawn lane.
          p.path = L.lanes[p.lane].path;
          p.dwellAt = L.lanes[p.lane].dwellAt;
          if (p.dwell > 0) p.d = p.dwellAt;
        } else if (!p.processed) {
          requeue.push(p);  // worker removed: its job goes back to the front of the queue
        } else {
          p.stage = "post"; p.d = 0;  // finished result carries on to the dashboard
        }
      });
      requeue.forEach(function (p) { p.stage = "queue"; p.lane = -1; p.path = null; p.dwell = 0; });
      queue = requeue.concat(queue);
      queue.forEach(function (p, i) { p.d = L.pre.len - i * GAP; });
      recomputeLaneBusy();
      drawStatic();
      render();
      if (workersOut) workersOut.textContent = k + (k === 1 ? " worker" : " workers");
      workersInput.setAttribute("aria-valuetext", k + (k === 1 ? " parallel worker" : " parallel workers"));
    }
    function measureMode() {
      var width = host.clientWidth || svg.getBoundingClientRect().width;
      setMode(width >= WIDE_MIN ? "wide" : "vertical");
    }

    workersInput.addEventListener("input", function () { setWorkers(toInt(workersInput.value, 1, 6, 3)); });
    toggle.addEventListener("click", function () {
      playing = !playing;
      toggle.textContent = playing ? "Pause animation" : "Play animation";
      if (playing) schedule(); else halt();
    });
    doc.addEventListener("visibilitychange", function () { if (doc.hidden) halt(); else schedule(); });
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(function (entries) {
        visible = entries[entries.length - 1].isIntersecting;
        if (visible) schedule(); else halt();
      }).observe(svg);
    }
    if ("ResizeObserver" in window) new ResizeObserver(measureMode).observe(host);
    else window.addEventListener("resize", measureMode);

    onReducedMotion(function () { playing = false; halt(); toggle.textContent = "Play animation"; });
    toggle.textContent = playing ? "Pause animation" : "Play animation";
    if (workersOut) workersOut.textContent = workers + (workers === 1 ? " worker" : " workers");
    workersInput.setAttribute("aria-valuetext", workers + (workers === 1 ? " parallel worker" : " parallel workers"));
    measureMode();
  }

  function init() {
    [initHeaderOffset, initMenu, initScrollSpy, initRoleToggles, initSkillFilters, initPublications, initContact, initSpindle, initFlow].forEach(safe);
  }
  if (doc.readyState === "loading") doc.addEventListener("DOMContentLoaded", init);
  else init();
})();
