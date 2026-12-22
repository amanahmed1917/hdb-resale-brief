// Prints slides.pdf and report.pdf from the built site with one headless Chrome.
// It waits until fonts, pictures and slides are ready, so a page can never print half-loaded.
// Run from the project folder, after `quarto render`:    quarto run print_pdfs.js
// Extra screenshots, for checking:  quarto run print_pdfs.js shot out.png 390 844 "dashboard.html" [more sets of four...]
const CHROME = Deno.env.get("CHROME") || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const TYPES = {html: "text/html", js: "text/javascript", css: "text/css", json: "application/json", svg: "image/svg+xml", woff: "font/woff", pdf: "application/pdf", png: "image/png"};
// a local-only web server, so no folder path on this computer can end up inside a PDF
const server = Deno.serve({hostname: "127.0.0.1", port: 0, onListen() {}}, async req => {
  const path = decodeURIComponent(new URL(req.url).pathname);
  if (path.includes("..")) return new Response("no", {status: 400});
  try { return new Response(await Deno.readFile("_site" + path), {headers: {"content-type": TYPES[path.split(".").pop()] || "application/octet-stream"}}); }
  catch { return new Response("not found", {status: 404}); }
});
const HOME = `http://127.0.0.1:${server.addr.port}/`;
const profile = await Deno.makeTempDir({prefix: "print-pdfs-"});
const chrome = new Deno.Command(CHROME, {args: ["--headless=new", "--disable-gpu", "--hide-scrollbars", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "about:blank"], stderr: "piped", stdout: "null"}).spawn();
let log = "", address;
const reader = chrome.stderr.pipeThrough(new TextDecoderStream()).getReader();
while (!(address = log.match(/ws:\/\/\S+/)?.[0])) { const {value, done} = await reader.read(); if (done) throw new Error("Chrome did not start"); log += value; }
reader.releaseLock();
const ws = new WebSocket(address), waiting = new Map(); let id = 0;
await new Promise(r => ws.onopen = r);
ws.onmessage = e => { const m = JSON.parse(e.data); if (waiting.has(m.id)) { const [ok, bad] = waiting.get(m.id); waiting.delete(m.id); m.error ? bad(new Error(m.error.message)) : ok(m.result); } };
const send = (method, params = {}, sessionId) => new Promise((ok, bad) => { waiting.set(++id, [ok, bad]); ws.send(JSON.stringify({id, method, params, sessionId})); });

async function open(url, width, height, scale = 1) {
  const {targetId} = await send("Target.createTarget", {url: "about:blank"});
  const {sessionId} = await send("Target.attachToTarget", {targetId, flatten: true});
  await send("Emulation.setDeviceMetricsOverride", {width, height, deviceScaleFactor: scale, mobile: width < 700}, sessionId);
  await send("Page.navigate", {url: HOME + url}, sessionId);
  const ready = `document.querySelectorAll("img[data-src]").forEach(i => { i.src = i.dataset.src; delete i.dataset.src; }), document.readyState === "complete" && document.fonts.status === "loaded" && [...document.images].every(i => i.complete && i.naturalWidth > 0)
    && (!document.querySelector(".reveal") || (window.Reveal?.isReady() && (!location.search.includes("print-pdf") || document.querySelectorAll(".pdf-page").length === document.querySelectorAll(".slides section").length)))
    && (!document.querySelector("[id^=ojs-cell]") || !!document.querySelector(".dash"))`;
  const end = Date.now() + 20000;
  while (true) {
    const {result} = await send("Runtime.evaluate", {expression: ready}, sessionId).catch(() => ({result: {}}));
    if (result.value === true) break;
    if (Date.now() > end) throw new Error(`${url} was not ready after 20 seconds`);
    await new Promise(r => setTimeout(r, 100));
  }
  await new Promise(r => setTimeout(r, 400));
  return sessionId;
}
const save = (file, data) => Deno.writeFile(file, Uint8Array.from(atob(data), c => c.charCodeAt(0)));
try {
  if (Deno.args[0] === "shot") {
    const sets = []; for (let i = 1; i + 3 < Deno.args.length; i += 4) sets.push(Deno.args.slice(i, i + 4));
    for (const [file, w, h, url] of sets) {                       // height 0 = the whole page
      const s = await open(url, +w, +h || 900, +w < 700 ? 2 : 1);
      const full = +h === 0;
      const size = full ? (await send("Page.getLayoutMetrics", {}, s)).cssContentSize : null;
      const {data} = await send("Page.captureScreenshot", {format: "png", captureBeyondViewport: full, ...(full ? {clip: {x: 0, y: 0, width: +w, height: size.height, scale: 1}} : {})}, s);
      await save(file, data);
    }
  } else if (Deno.args[0] === "page") {                            // one printed page on its own: page out.pdf 3 "report.html"
    const s = await open(Deno.args[3], 900, 1200);
    const {data} = await send("Page.printToPDF", {preferCSSPageSize: true, printBackground: true, pageRanges: Deno.args[2]}, s);
    await save(Deno.args[1], data);
  } else {
    for (const [file, url, w, h] of [["slides.pdf", "slides.html?print-pdf", 1280, 720], ["report.pdf", "report.html", 900, 1200]]) {
      const s = await open(url, w, h);
      // links between the pages would point at this computer: in the PDF they become plain text
      await send("Runtime.evaluate", {expression: `document.querySelectorAll("a[href]").forEach(a => { if (a.host === location.host) a.removeAttribute("href"); })`}, s);
      const {data} = await send("Page.printToPDF", {preferCSSPageSize: true, printBackground: true, generateTaggedPDF: true}, s);
      await save(file, data); await Deno.copyFile(file, "_site/" + file);
      console.log(`${file}: ${(data.length * 0.75 / 1e6).toFixed(1)} MB`);
    }
  }
} finally { await send("Browser.close").catch(() => {}); await chrome.status; await server.shutdown(); }
Deno.exit(0);
