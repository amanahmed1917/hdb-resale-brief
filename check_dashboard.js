// Marks the dashboard's arithmetic against key_numbers.json and tries the extremes.
// Run from the project folder:    quarto run check_dashboard.js
import * as L from "./dashboard_logic.js";
const read = f => JSON.parse(Deno.readTextFileSync(f));
const D = read("data/processed/dashboard_data.json"), K = read("data/processed/key_numbers.json");
const V = Object.fromEntries(Object.entries(K).map(([k, d]) => [k, d.value]));
let bad = 0, n = 0;
const check = (what, got, want) => { n++; if (JSON.stringify(got) !== JSON.stringify(want)) { bad++; console.log(`FAIL ${what}: got ${JSON.stringify(got)}, want ${JSON.stringify(want)}`); } };
const say = y => { const s = L.sentences(D, y); return [...s.head, ...s.where.map((w, i) => i ? w : [" " + w[0]])].map(x => x[0]).join(""); };

for (const p of ["now", "2017"]) {                               // the worked example, both periods
  const a = L.answer(D, {...L.START, period: p});
  check(`${p} sales`, a.total.sales, V[`sales_${p}`]);
  check(`${p} fits`, a.total.fits, V[`fits_n_${p}`]);
  check(`${p} short lease`, a.total.short, V[`short_n_${p}`]);
  check(`${p} within budget`, a.total.fits + a.total.short, V[`within_n_${p}`]);
}
for (const r of V.sensitivity) {                                 // all 32 sensitivity settings
  const t = L.answer(D, {budget: r.budget, type: "4 ROOM", age: 95 - r.lease_needed, period: r.period}).total;
  check(`${r.period} ${r.budget}/${r.lease_needed}`, [t.sales, t.fits, t.short, t.over], [r.sales, r.fits, r.short_lease, r.over_budget]);
}
const csv = Deno.readTextFileSync("data/processed/town_groups_4room.csv").trim().split("\n").map(l => l.split(","));
const col = Object.fromEntries(csv[0].map((c, i) => [c, i]));    // every town, both periods
for (const c of csv.slice(1)) {
  const a = L.answer(D, {...L.START, period: c[col.period]}), r = [...a.shown, ...a.few].find(x => x.town === c[col.town]);
  check(`${c[col.period]} ${c[col.town]}`, [r.sales, r.fits, r.short, r.over], ["sales", "fits", "short_lease", "over_budget"].map(k => +c[col[k]]));
}
for (const [k, b] of [["A", V.buyer_A], ["B", V.buyer_B], ["C", V.buyer_C]]) {   // same shortlists as the block test?
  const a = L.answer(D, {budget: b.budget, type: "4 ROOM", age: b.age, period: "now"});
  console.log(`buyer ${k}: page says ${a.leaders.map(L.townName).join(", ")} | block test says ${b.shortlist.map(L.townName).join(", ")}`);
  check(`buyer ${k} includes every town on the shortlist`, b.shortlist.every(t => a.leaders.includes(t)), true);
}
for (const [k, a] of [["A", V.budget_alone_A], ["B", V.budget_alone_B]]) {     // slide 8, "on budget alone": at age 75 only 20 years are needed, so the lease rules nothing out
  const s = L.answer(D, {budget: V[`buyer_${k}`].budget, type: "4 ROOM", age: 75, period: "now"});
  check(`buyer ${k} on budget alone`, [...s.leaders].sort(), a.towns.map(t => t.town).sort());
}
check("worked example leaders", L.answer(D, L.START).leaders, V.buyer_A.shortlist);
const near = (what, got, want) => check(what, got == null ? got : Math.abs(got - want) < 0.01, true);
for (const c of csv.slice(1)) {                                  // the town panel, every town and both periods
  const d = L.townDetail(D, {...L.START, period: c[col.period]}, c[col.town]);
  if (+c[col.fits] > 0 && d.enough) { near(`panel price ${c[col.town]}`, d.price, +c[col.fit_price]); near(`panel size ${c[col.town]}`, d.area, +c[col.fit_area]); near(`panel lease ${c[col.town]}`, d.lease, +c[col.fit_lease]); }
}
const flats = Deno.readTextFileSync("data/processed/town_same_flat.csv").trim().split("\n").map(l => l.split(",")), fc = flats[0].indexOf("typical_price");
for (const c of flats.slice(1)) near(`trend ends at the typical price, ${c[0]}`, D.trend.typical["4 ROOM"][c[0]].at(-1), Math.round(+c[fc]));
const b = L.townDetail(D, L.START, "BEDOK");
near("Bedok amber lease", b.shortLease, V.bedok_in_budget_typical_lease); near("Bedok cheapest long lease", b.cheapestLong, V.bedok_long_lease_cheapest);
const tn = L.thenAndNow(D, L.START).at;                          // both 2017 comparisons
for (const p of ["2017", "now"]) { near(`${p} same dollars`, tn[p].same, V[`fits_pct_${p}`]); near(`${p} fairer`, tn[p].fair, V[`typical_budget_fits_pct_${p}`]); near(`${p} typical price`, tn[p].typical, V[`typical_price_${p}`]); }
for (const [k, y] of [["B", V.buyer_B], ["C", V.buyer_C]]) {     // page's ties = shortlist + "close behind"
  const extra = V.buyer_close_behind.filter(x => x.buyer === k).map(x => x.town);
  check(`buyer ${k} ties`, L.answer(D, {budget: y.budget, type: "4 ROOM", age: y.age, period: "now"}).leaders.toSorted(), [...y.shortlist, ...extra].toSorted());
}
let settings = 0;                                                // nothing breaks anywhere
for (const period of ["now", "2017"]) for (const type of D.types) for (let budget = 300000; budget <= 1500000; budget += 100000) for (const age of [21, 30, 45, 60, 75]) {
  const you = {budget, type, age, period, town: D.towns[settings % 26]}, a = L.answer(D, you), text = say(you); settings++;
  const rows = [...a.shown, ...a.few];
  if (rows.length !== 26 || rows.some(r => r.fits + r.short + r.over !== r.sales || r.over < 0) || /NaN|undefined|Infinity/.test(text)) check(`setting ${JSON.stringify(you)}`, text, "sound");
  for (const t of [D.towns[settings % 26], D.towns[(settings * 7) % 26]]) { const w = L.townWords(D, you, t); if (/NaN|undefined|Infinity|null/.test(w.sub + w.fits + w.short + w.facts)) check(`panel ${t} ${JSON.stringify(you)}`, w, "sound"); }
  if (/NaN|undefined|null/.test(L.thenAndNow(D, you).text)) check("then and now", you, "sound");
  const back = L.fromAddress(L.toAddress(you), D);
  if (Object.keys(you).some(k => back[k] !== you[k])) check("address round trip", back, you);
}
check("reads 650k", [L.readBudget("650k"), L.readBudget("S$655,000"), L.readBudget("0.65m"), L.readBudget("650"), L.readBudget("99"), L.readBudget("abc"), L.readAge("12"), L.readAge("x")],
  [650000, 660000, 650000, 650000, 300000, null, 21, null]);
check("bad address falls back", Object.entries(L.fromAddress("?budget=x&type=castle&age=-4", D)).sort(), Object.entries(L.START).sort());
console.log(`${n - bad} of ${n} checks pass; ${settings} settings tried\n`);
for (const y of [L.START, {budget: 300000, type: "4 ROOM", age: 21}, {budget: 300000, type: "EXECUTIVE", age: 21}, {budget: 300000, type: "2 ROOM", age: 21},
  {budget: 1500000, type: "4 ROOM", age: 75}, {budget: 1500000, type: "2 ROOM", age: 75}, {budget: 500000, type: "4 ROOM", age: 21}, {budget: 450000, type: "3 ROOM", age: 30}, {budget: 700000, type: "EXECUTIVE", age: 45}])
  console.log(`${L.money(y.budget)}, ${L.typeName(y.type)}, ${y.age}: ${say({period: "now", ...y})}`);
if (bad) Deno.exit(1);
