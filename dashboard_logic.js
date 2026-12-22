// The dashboard's arithmetic and wording. No page code here, so it can be tested on its own
// (check_dashboard.js marks it against key_numbers.json).

export const AGE_TARGET = 95;          // CPF and HDB: lease should last to the youngest buyer's age 95
export const LIMITS = {budget: [300000, 1500000, 10000], age: [21, 75, 1]};
export const START = {budget: 600000, type: "4 ROOM", age: 30, period: "now", town: null};   // the worked example
const DESIGN_FACTOR = 3;               // from check_tie_rule.py: allows for sales in one block being alike

export const leaseNeeded = age => AGE_TARGET - age;
export const money = x => "S$" + Math.round(x).toLocaleString("en-SG");
export const count = x => x.toLocaleString("en-SG");
export const townName = t => t.toLowerCase().replace(/(^|[ /])\w/g, c => c.toUpperCase());
export const typeName = t => ({"EXECUTIVE": "Executive"}[t] || t.toLowerCase().replace(" ", "-"));
export const percent = (part, whole) => {
  if (part === 0) return "None";
  const p = 100 * part / whole;
  return p < 1 ? "<1%" : p > 99 && part < whole ? ">99%" : Math.round(p) + "%";
};

export function clamp(name, value) {
  const [lo, hi, step] = LIMITS[name];
  return Math.min(hi, Math.max(lo, Math.round(value / step) * step));
}
// "650k", "650,000", "S$0.65m" and "650000" all mean the same budget
export function readBudget(text) {
  const m = String(text).toLowerCase().replace(/[s$,\s]/g, "").match(/^(\d*\.?\d+)(k|m)?$/);
  if (!m) return null;
  const n = +m[1] * (m[2] === "m" ? 1e6 : m[2] === "k" || +m[1] < 10000 ? 1e3 : 1);
  return clamp("budget", n);
}
export function readAge(text) {
  const m = String(text).trim().match(/^\d{1,3}$/);
  return m ? clamp("age", +m[0]) : null;
}

// Every sale falls into exactly one group. Lease is compared in whole months.
export function townRows(D, {budget, type, age, period}) {
  const months = leaseNeeded(age) * 12, cells = (D.sales[period] || {})[type] || {};
  const rows = D.towns.map(town => {
    const cell = cells[town];
    let fits = 0, short = 0, n = cell ? cell[0].length : 0, price = 0;
    for (let i = 0; i < n; i++) {
      price = Math.round((price + cell[0][i]) * 100) / 100;      // prices are stored as steps up
      if (price > budget) break;                                 // sorted, so the rest are over too
      if (cell[2][i] >= months) fits++; else short++;
    }
    return {town, sales: n, fits, short, over: n - fits - short, enough: n >= D.min_sales};
  });
  const share = r => r.fits / r.sales, within = r => (r.fits + r.short) / r.sales;
  const shown = rows.filter(r => r.enough).sort((a, b) =>
    share(b) - share(a) || within(b) - within(a) || a.town.localeCompare(b.town));
  const few = rows.filter(r => !r.enough).sort((a, b) => b.sales - a.sales || a.town.localeCompare(b.town));
  return {shown, few};
}

export function clearlyMore(a, b) {
  const v = r => { const p = (r.fits + 2) / (r.sales + 4); return p * (1 - p) / (r.sales + 4); };
  return a.fits / a.sales - b.fits / b.sales > 1.96 * Math.sqrt(DESIGN_FACTOR * (v(a) + v(b)));
}

export function answer(D, you) {
  const {shown, few} = townRows(D, you), all = shown.concat(few);
  const sum = k => all.reduce((a, r) => a + r[k], 0);
  const total = {sales: sum("sales"), fits: sum("fits"), short: sum("short"), over: sum("over")};
  const hits = shown.filter(r => r.fits > 0);
  const leaders = hits.length ? [hits[0], ...hits.slice(1).filter(r => !clearlyMore(hits[0], r))] : [];
  return {shown, few, total, leaders: leaders.map(r => r.town), hits: hits.length};
}

const list = xs => xs.length < 2 ? xs.join("") : xs.slice(0, -1).join(", ") + " and " + xs[xs.length - 1];

// The answer as [text, strong?] pieces: a headline sentence and a "where" sentence.
export function sentences(D, you) {
  const a = answer(D, you), t = a.total, flat = typeName(you.type);
  const when = you.period === "now" ? "in the past 12 months" : "in 2017";
  const names = a.leaders.map(townName), head = [], where = [];
  if (t.fits === 0) {
    head.push(["None", true], [` of the ${count(t.sales)} ${flat} sales ${when} fit your budget and last long enough.`]);
    where.push([t.short === 0 ? "Every sale was over your budget."
      : `${count(t.short)} ${t.short === 1 ? "was" : "were"} in budget, but on a shorter lease than you need.`]);
    return {head, where, ...a};
  }
  const p = 100 * t.fits / t.sales;
  const part = p === 100 ? "All" : p > 99 ? "Almost all" : p < 1 ? "Fewer than 1%" : percent(t.fits, t.sales);
  head.push([part, true], [`${p > 99 ? "" : " of"} ${flat} sales ${when} fit your budget and last long enough: ${count(t.fits)} of ${count(t.sales)}.`]);
  if (names.length === 0) where.push([`Those sales were in towns with too few sales to compare.`]);
  else if (a.hits === 1) where.push(["Among towns with enough sales to compare, they were all in "], [names[0], true], ["."]);
  else if (names.length === 1) where.push(["They fit most often in "], [names[0], true], ["."]);
  else if (names.length <= 3) where.push(["They fit most often in "], [list(names), true],
                                          [names.length === 2 ? ", too close to call between the two." : ", too close to call between them."]);
  else where.push(["No clear leader: "], [`${names.length} towns`, true],
                  [` are too close to call, including ${list(names.slice(0, 3))}.`]);
  return {head, where, ...a};
}

// ---- the town panel: every figure is worked out from that town's own sales
export function median(xs) {
  if (!xs.length) return null;
  const s = [...xs].sort((a, b) => a - b), m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}
function salesIn(D, {type, period}, town) {
  const cell = ((D.sales[period] || {})[type] || {})[town];
  let price = 0;
  return cell ? cell[0].map((step, i) => ({price: price = Math.round((price + step) * 100) / 100, area: cell[1][i] / 10, lease: cell[2][i]})) : [];
}
export function townDetail(D, you, town) {
  const all = salesIn(D, you, town), months = leaseNeeded(you.age) * 12;
  const fit = all.filter(s => s.price <= you.budget && s.lease >= months), short = all.filter(s => s.price <= you.budget && s.lease < months);
  const long = all.filter(s => s.lease >= months);
  return {sales: all.length, fits: fit.length, short: short.length, over: all.length - fit.length - short.length, enough: all.length >= D.min_sales,
    price: median(fit.map(s => s.price)), area: median(fit.map(s => s.area)), lease: fit.length ? median(fit.map(s => s.lease)) / 12 : null,
    shortLease: short.length ? median(short.map(s => s.lease)) / 12 : null, cheapestLong: long.length ? long[0].price : null,
    trend: D.trend.windows.map((w, i) => ({window: w, price: D.trend.typical[you.type][town][i]}))};
}
export const years = x => `${Math.round(x)} ${Math.round(x) === 1 ? "year" : "years"}`;
export function townWords(D, you, town) {
  const d = townDetail(D, you, town), flat = typeName(you.type), when = you.period === "now" ? "past 12 months" : "2017";
  const sub = `${count(d.sales)} ${flat} ${d.sales === 1 ? "sale" : "sales"}, ${when}`;
  if (!d.enough) return {d, sub, fits: d.sales ? `Too few sales to compare: we need at least ${D.min_sales}.` : "None sold.", short: "", facts: []};
  const need = leaseNeeded(you.age), facts = d.fits ? [["Typical price", money(d.price)], ["Typical size", `${Math.round(d.area)} sqm`], ["Typical lease left", years(d.lease)]] : [];
  const fits = d.fits ? `${count(d.fits)} fit your budget and last long enough.` + (d.fits < D.min_sales ? " That is few, so treat these figures as rough." : "")
    : "None sold within your budget with enough lease. " + (d.cheapestLong == null ? "No sale here had enough lease at any price." : `The cheapest with enough lease went for ${money(d.cheapestLong)}.`);
  const gap = need - Math.round(d.shortLease);
  const short = d.short ? `${count(d.short)} ${d.short === 1 ? "was" : "were"} in budget but short on lease: typically ${years(d.shortLease)} left, `
    + (gap < 1 ? "just under what you need." : `${gap} fewer than you need.`) : "No sale in budget was short on lease.";
  return {d, sub, fits, short, facts};
}

// ---- 2017 against now. The same dollars bought more in 2017, so the fairer version sits beside it.
export function thenAndNow(D, you) {
  const at = {};
  for (const period of ["2017", "now"]) {
    const all = D.towns.flatMap(t => salesIn(D, {...you, period}, t)), months = leaseNeeded(you.age) * 12;
    const typical = median(all.map(s => s.price)), share = b => 100 * all.filter(s => s.price <= b && s.lease >= months).length / all.length;
    at[period] = {typical, same: share(you.budget), fair: share(typical)};
  }
  const pc = x => x === 0 ? "none" : x < 1 ? "under 1%" : Math.round(x) + "%";
  const text = `${money(you.budget)} is the same dollar amount in both years, while prices rose. `
    + `With the budget at each period's typical price instead, the share that fits went from ${pc(at["2017"].fair)} to ${pc(at.now.fair)}.`;
  return {at, text};
}

// How a town is coloured on the map
export function mapClass(r) {
  if (!r.enough) return "few";
  if (r.fits > 0) return "fits-" + (1 + Math.min(3, Math.floor(5 * r.fits / r.sales)));      // steps at 20%, 40% and 60%, as on the slides and in the report
  return r.short > 0 ? "none" : "over";
}
export const describe = r => !r.enough
  ? `${townName(r.town)}: ${r.sales === 0 ? "none sold" : `too few sales to compare (${r.sales})`}`
  : `${townName(r.town)}: ${count(r.sales)} sales. ${r.fits ? count(r.fits) : "None"} fit, ${count(r.short)} short lease, ${count(r.over)} over budget.`;

export const slug = t => t.toLowerCase().replace(/\W/g, "-");
// Inputs live in the address, so a view can be shared
export function fromAddress(search, D) {
  const q = new URLSearchParams(search), type = (q.get("type") || "").replace("-", " ").toUpperCase();
  return {budget: readBudget(q.get("budget") || "") ?? START.budget, age: readAge(q.get("age") || "") ?? START.age,
          type: D.types.includes(type) ? type : START.type, period: q.get("period") === "2017" ? "2017" : START.period,
          town: D.towns.find(t => slug(t) === q.get("town")) ?? null};
}
export const toAddress = y => "?" + new URLSearchParams({budget: y.budget, type: y.type.toLowerCase().replace(" ", "-"), age: y.age,
  ...(y.period === "now" ? {} : {period: y.period}), ...(y.town ? {town: slug(y.town)} : {})});
