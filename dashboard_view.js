// Draws the dashboard. All counting and wording comes from dashboard_logic.js.
import * as L from "./dashboard_logic.js";

const SVG = "http://www.w3.org/2000/svg";
function el(tag, attrs = {}, ...kids) {
  const n = ["svg", "path", "g", "text", "pattern", "rect", "defs", "line", "circle"].includes(tag)
    ? document.createElementNS(SVG, tag) : document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) k.startsWith("on") ? n.addEventListener(k.slice(2), v) : v != null && n.setAttribute(k, v);
  n.append(...kids.filter(k => k != null));
  return n;
}
const pieces = xs => xs.map(([t, strong]) => strong ? el("strong", {}, t) : t);

export function dashboard(D) {
  let you = L.fromAddress(location.search, D), picked = you.town, opened = "bar";   // opened: what was tapped, a bar or the map

  // ---- 1. the sentence that is the control panel
  const budget = el("input", {type: "text", inputmode: "numeric", id: "budget", class: "field", autocomplete: "off", "aria-label": "Your budget, in Singapore dollars"});
  const age = el("input", {type: "text", inputmode: "numeric", id: "age", class: "field", autocomplete: "off", "aria-label": "Age of the youngest buyer"});
  const type = el("select", {id: "type", class: "field", "aria-label": "Flat type"},
    ...D.types.map(t => el("option", {value: t}, L.typeName(t))));
  const slider = (name, label, ends) => {
    const [min, max, step] = L.LIMITS[name];
    const s = el("input", {type: "range", min, max, step, id: name + "-slider", "aria-label": label, oninput: () => set({[name]: +s.value})});
    return [s, el("div", {class: "slide"}, el("label", {for: name + "-slider"}, label), s,
      el("div", {class: "ends", "aria-hidden": "true"}, el("span", {}, ends[0]), el("span", {}, ends[1])))];
  };
  const [bs, budgetSlider] = slider("budget", "Budget", ["S$300,000", "S$1.5 million"]);
  const [as, ageSlider] = slider("age", "Youngest buyer's age", ["21", "75"]);
  for (const [f, name, read] of [[budget, "budget", L.readBudget], [age, "age", L.readAge]]) {
    f.addEventListener("focus", () => f.select());
    f.addEventListener("change", () => set({[name]: read(f.value) ?? you[name]}));
    f.addEventListener("keydown", e => {
      const step = {ArrowUp: 1, ArrowDown: -1}[e.key];
      if (step) { e.preventDefault(); set({[name]: L.clamp(name, you[name] + step * L.LIMITS[name][2])}); f.select(); }
      if (e.key === "Enter") f.blur();
    });
  }
  type.addEventListener("change", () => set({type: type.value}));
  // "Then and now": which sales are counted
  const period = [["now", "Past 12 months"], ["2017", "2017"]].map(([value, text]) => {
    const input = el("input", {type: "radio", name: "period", value, id: "period-" + value, onchange: () => set({period: value})});
    return {value, input, label: el("label", {for: "period-" + value}, text)};
  });
  const then = el("fieldset", {class: "slide switch"}, el("legend", {}, "Then and now"), el("div", {class: "options"}, ...period.flatMap(p => [p.input, p.label])));
  const need = el("span"), article = el("span");
  const why = el("details", {class: "why"}, el("summary", {}, "Why?"),
    el("p", {}, "If the lease does not cover the youngest buyer to age 95, the CPF savings and HDB loan you can use may be reduced. You can still buy such a flat. See ",
      el("a", {href: "https://www.cpf.gov.sg/member/infohub/educational-resources/how-much-cpf-oa-can-you-use-for-your-next-home"}, "CPF"), " and ",
      el("a", {href: "https://www.hdb.gov.sg/buying-a-flat/flat-grant-and-loan-eligibility/housing-loan/housing-loan-from-hdb"}, "HDB"), " for the rules."));
  const controls = el("section", {class: "controls", "aria-label": "Your details"},
    el("p", {class: "ask"}, "I have ", budget, " for ", article, " ", type, " flat, and the youngest buyer is ", el("span", {class: "keep"}, age, ".")),
    el("div", {class: "needs"}, el("p", {}, need), why),
    el("div", {class: "sliders"}, budgetSlider, ageSlider, then));

  // ---- 2. the answer
  const head = el("p", {class: "answer"}), where = el("p", {class: "where"}), fair = el("p", {class: "fair"});
  const result = el("section", {class: "result", "aria-live": "polite", "aria-label": "Answer"}, head, where, fair);

  // ---- 3. map and signature chart, linked
  const note = el("p", {class: "readout"});
  const W = D.map.width, H = D.map.height, towns = {}, stripe = {};
  const map = el("svg", {viewBox: `-6 -6 ${W + 12} ${H + 12}`, class: "map", role: "img", "aria-label": "Approximate map of HDB towns, coloured by the share of sales that fit. The same figures are in the bars."},
    el("defs", {}, ...D.towns.map(t => stripe[t] = el("pattern", {id: "stripe-" + L.slug(t), patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)"},
      el("rect", {class: "stripe-back"}), el("rect", {class: "stripe-line"})))),
    el("path", {d: D.map.other, class: "land"}));
  for (const t of D.towns) {
    const g = el("g", {class: "town", onpointerenter: e => e.pointerType === "mouse" && look(t), onpointerleave: e => e.pointerType === "mouse" && look(null), onclick: () => pick(t, "map")},
      el("path", {d: D.map.towns[t].fill, class: "fill"}));
    towns[t] = {g}; map.append(g);
  }
  const outline = el("path", {class: "outline", d: ""}), names = el("g", {class: "names", "aria-hidden": "true"});
  map.append(outline, names);
  const ramp = (...cs) => el("span", {class: "ramp", "aria-hidden": "true"}, ...cs.map(c => el("span", {class: "swatch " + c})));
  const mapKey = el("ul", {class: "key map-key"});
  // Where nothing fits, amber covers exactly the share that was in budget but short on lease: half of Bedok, a hairline in Queenstown.
  function stripes() {
    const px = (W + 12) / (map.clientWidth || W + 12), period = 6 * px;       // 6 screen pixels, at any map size
    for (const [t, p] of Object.entries(stripe)) {
      const r = rows[t], share = r && r.enough && !r.fits ? r.short / r.sales : 0;
      for (const n of [p, ...p.children]) { n.setAttribute("width", period); n.setAttribute("height", period); }
      p.lastChild.setAttribute("width", period * share);
    }
  }
  function drawKey(shown, few) {
    const none = shown.filter(r => !r.fits), li = (sw, text) => el("li", {}, sw, el("span", {}, text));
    mapKey.replaceChildren(...[
      shown.some(r => r.fits) && li(ramp("fits-1", "fits-2", "fits-3", "fits-4"), "Darker teal: more sales fit"),
      none.some(r => r.short) && li(ramp("none-1", "none-2", "none-3"), "None fit. Stronger stripes: more were in budget, but short on lease"),
      none.length && none.every(r => !r.short) && li(ramp("over"), "None fit: all over budget"),
      li(ramp("blank"), "White: no HDB town in this data" + (few.length ? ", or too few sales" : ""))].filter(x => x));
  }

  // Arrow keys move along the towns; Enter or Space opens the panel; Escape closes it.
  const body = el("div", {class: "rows", role: "group", "aria-label": "Towns, highest share that fits first. Choose one for its details.", onkeydown: e => {
    const order = [...body.querySelectorAll(".row")], i = order.indexOf(e.target.closest(".row"));
    const to = {ArrowDown: Math.min(order.length - 1, i + 1), ArrowUp: Math.max(0, i - 1), Home: 0, End: order.length - 1}[e.key];
    if (i < 0) return;
    if (to != null) { e.preventDefault(); order.forEach((r, k) => r.tabIndex = k === to ? 0 : -1); order[to].focus(); }
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(order[i].dataset.town, "bar"); }
    if (e.key === "Escape" && picked) pick(picked, "bar");
  }});
  for (const t of D.towns) {
    const part = c => el("span", {class: "part " + c});
    const r = towns[t], bar = [part("fits"), part("short"), part("over")];
    r.bar = bar; r.share = el("span", {class: "share"}); r.n = el("span", {class: "n"}); r.track = el("span", {class: "bar"}, ...bar);
    r.row = el("div", {class: "row", role: "button", tabindex: "-1", "data-town": t, "aria-expanded": "false",
      onpointerenter: e => e.pointerType === "mouse" && look(t), onpointerleave: e => e.pointerType === "mouse" && look(null), onclick: () => pick(t, "bar")},
      el("span", {class: "name"}, L.townName(t)), r.share, r.track, r.n);
  }
  const barKey = el("div", {class: "row head", "aria-hidden": "true"}, el("span", {class: "name"}), el("span", {class: "share"}, "Fits"),
    el("span", {class: "keys"}, el("span", {class: "swatch fits-4"}), "Fits", el("span", {class: "swatch short"}), "Short lease", el("span", {class: "swatch over"}), "Over budget"),
    el("span", {class: "n"}, "Sales"));
  const mapTitle = el("h2"), barTitle = el("h2"), sub = el("p", {class: "sub"});
  const panel = el("section", {class: "panel", "aria-live": "polite", "aria-label": "Town details"});
  const place = el("figure", {class: "place"}, el("figcaption", {}, mapTitle, note), map, mapKey);
  const both = el("section", {class: "both"},
    el("figure", {class: "bars"}, el("figcaption", {}, barTitle, sub), barKey, body), place);
  const limits = el("section", {class: "limits"}, el("h2", {}, "What this can't tell you"),
    el("p", {}, "These are past sales, not flats for sale now, and a share of sales is not your chance of finding one. The data says nothing about commute, condition or amenities. Budget means the sale price only: no stamp duty, grants or renovation. The map is approximate."));
  const SOURCE = "Source: HDB resale flat prices and URA planning areas, data.gov.sg. The past 12 months are December 2025 to November 2026. Prices are not adjusted for inflation. Not financial advice.";
  const source = el("p", {class: "source"});

  // ---- 4. the town panel. Wide screens: under the map. Phones: right below what was tapped.
  const narrow = matchMedia("(max-width: 900px)");
  function drawPanel() {
    const town = picked || (narrow.matches ? null : [...body.querySelectorAll(".row")][0].dataset.town);
    if (!town) return panel.remove();
    const w = L.townWords(D, you, town), kind = L.typeName(you.type), pts = w.d.trend.map((p, i) => ({...p, i})).filter(p => p.price != null);
    const X = i => 4 + i * 24, lo = Math.min(...pts.map(p => p.price)), hi = Math.max(...pts.map(p => p.price)), Y = v => hi === lo ? 28 : 50 - 44 * (v - lo) / (hi - lo);
    const line = pts.map((p, k) => (k && pts[k - 1].i === p.i - 1 ? "L" : "M") + X(p.i) + "," + Y(p.price)).join("");
    const label = p => p.window === "now" ? "Past 12 months" : p.window, first = pts[0], last = pts[pts.length - 1];
    const trend = pts.length < 2 ? el("p", {class: "small"}, "Too few sales for a price trend.") : el("div", {class: "trend"},
      el("p", {}, el("span", {}, label(first)), el("b", {}, L.money(first.price))),
      el("svg", {viewBox: "0 0 224 56", role: "img", "aria-label": `Typical ${kind} price in ${L.townName(town)}: ${L.money(first.price)} in ${first.window}, ${L.money(last.price)} in the ${last.window === "now" ? "past 12 months" : last.window}.`},
        el("path", {d: line, class: "trend-line"}), ...pts.map(p => el("circle", {cx: X(p.i), cy: Y(p.price), r: p === first || p === last ? 4 : 2, class: "trend-dot"}))),
      el("p", {}, el("span", {}, label(last)), el("b", {}, L.money(last.price))));
    panel.replaceChildren(...[el("h2", {}, L.townName(town)), el("p", {class: "small"}, w.sub),
      picked && narrow.matches ? el("button", {class: "close", type: "button", "aria-label": "Close town details", onclick: () => pick(picked, opened)}, "Close") : null,
      el("p", {class: "said"}, w.d.enough ? el("span", {class: "swatch " + (w.d.fits ? "fits-4" : "hollow"), "aria-hidden": "true"}) : null, el("span", {}, w.fits)),
      w.facts.length ? el("dl", {}, ...w.facts.map(([k, v]) => el("div", {}, el("dt", {}, k), el("dd", {}, v)))) : null,
      w.short ? el("p", {class: "said"}, el("span", {class: "swatch short", "aria-hidden": "true"}), el("span", {}, w.short)) : null,
      el("p", {class: "small trend-title"}, `Typical ${kind} price here each year, all sales`), trend,
      el("p", {class: "small"}, picked || narrow.matches ? "Typical means the middle sale: half cost more, half cost less." : "Choose any town to see its details here. Typical means the middle sale: half cost more, half cost less.")].filter(x => x));
    if (!narrow.matches) mapKey.after(panel); else if (opened === "map") mapKey.after(panel); else towns[town].row.after(panel);
  }
  narrow.addEventListener("change", drawPanel);

  let hover = null, rows = {};
  function mark() {
    const t = hover || picked;
    for (const [k, r] of Object.entries(towns)) {
      r.row.classList.toggle("on", k === t); r.g.classList.toggle("on", k === t);
      r.row.setAttribute("aria-expanded", String(k === picked));
    }
    outline.setAttribute("d", t ? D.map.towns[t].line : "");
    note.textContent = t ? L.describe(rows[t]) : "Choose a town to find it in both and see its details.";
    label(t);
  }
  const look = t => { hover = t; mark(); };
  function pick(t, from) {
    const tapped = from === "bar" ? towns[t].row : map, before = tapped.getBoundingClientRect().top;
    picked = picked === t ? null : t; opened = from;
    you = {...you, town: picked}; history.replaceState(null, "", L.toAddress(you) + location.hash);
    for (const [k, r] of Object.entries(towns)) if (picked) r.row.tabIndex = k === picked ? 0 : -1;
    drawPanel(); mark();
    if (narrow.matches) scrollBy(0, tapped.getBoundingClientRect().top - before);       // what was tapped stays under the finger
  }
  let leaders = [];
  function label(t) {
    const show = [...new Set([...(t ? [t] : []), ...(leaders.length <= 3 ? leaders : [])])];
    // western towns are small: put the name beside the town, over empty land
    names.replaceChildren(...show.map(k => {
      const [x, y] = D.map.centre[k], box = towns[k].g.getBBox(), west = x < W * 0.45 && box.x > 150;
      return el("text", {x: west ? box.x - 6 : Math.min(W - 80, Math.max(80, x)), y, "text-anchor": west ? "end" : "middle"}, L.townName(k));
    }));
  }

  function draw() {
    const s = L.sentences(D, you), kind = L.typeName(you.type);
    budget.value = L.money(you.budget); age.value = you.age; type.value = you.type; bs.value = you.budget; as.value = you.age;
    bs.setAttribute("aria-valuetext", L.money(you.budget));
    article.textContent = you.type === "EXECUTIVE" ? "an" : "a";
    budget.style.width = budget.value.length + 0.6 + "ch"; age.style.width = "2.6ch"; type.style.width = kind.length + 3 + "ch";
    need.textContent = `So you'd want at least ${L.leaseNeeded(you.age)} years of lease left.`;
    head.replaceChildren(...pieces(s.head)); head.classList.toggle("none", s.total.fits === 0); where.replaceChildren(...pieces(s.where));
    fair.textContent = you.period === "now" ? "" : L.thenAndNow(D, you).text;
    for (const p of period) p.input.checked = p.value === you.period;
    leaders = s.leaders; rows = {};
    barTitle.textContent = "How sales split in each town";
    mapTitle.textContent = "Where they fit";
    sub.textContent = `Share of ${kind} sales that fit, ${you.period === "now" ? "past 12 months" : "2017"}`;
    for (const r of [...s.shown, ...s.few]) {
      const u = towns[r.town]; rows[r.town] = r;
      u.g.setAttribute("class", "town " + L.mapClass(r));
      u.row.className = "row" + (r.enough ? "" : " few") + (leaders.length <= 3 && leaders.includes(r.town) ? " lead" : "");
      u.share.textContent = r.enough ? L.percent(r.fits, r.sales) : "";
      u.n.textContent = L.count(r.sales);
      u.track.dataset.note = r.sales === 0 ? "None sold" : "Too few sales";
      [r.fits, r.short, r.over].forEach((v, i) => { u.bar[i].style.flexGrow = r.enough ? v : 0; u.bar[i].hidden = !r.enough || v === 0; });
      u.row.setAttribute("aria-label", L.describe(r));
      body.append(u.row);
    }
    [...body.querySelectorAll(".row")].forEach((r, i) => r.tabIndex = (picked ? r.dataset.town === picked : i === 0) ? 0 : -1);
    for (const r of s.shown) towns[r.town].g.firstChild.style.fill = r.fits ? "" : `url(#stripe-${L.slug(r.town)})`;
    for (const r of s.few) towns[r.town].g.firstChild.style.fill = "";
    stripes(); drawKey(s.shown, s.few);
    source.textContent = SOURCE + (you.period === "now" ? "" : " The age-95 rule began in May 2019, so 2017 is our yardstick applied backwards.");
    drawPanel(); mark();
  }
  function set(change) {
    you = {...you, ...change};
    history.replaceState(null, "", L.toAddress(you) + location.hash);
    draw();
  }
  draw();
  new ResizeObserver(stripes).observe(map);
  requestAnimationFrame(() => label(picked));      // once on the page, shapes can be measured
  return el("div", {class: "dash"}, controls, result, both, limits, source);
}
