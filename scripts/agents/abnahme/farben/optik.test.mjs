// =============================================================================
// optik.test.mjs -- look check for every Projektwerkstatt web page (ADR-0175)
// -----------------------------------------------------------------------------
// The functional acceptance never checked the look, so results came out plain
// (subnetz, 2026-12-13). werkstatt.py copies this file next to a project's
// abnahme.test.mjs and imports it there, plus a last part "optik" (muster
// "^Optik:"). Fixed rules of the Mnemosyneum style, checked on the computed CSS in
// headless Chromium at desktop and phone width. Each rule fails with ONE line that
// says what to change. Node 18; playwright-core like the other acceptance tests.
// =============================================================================
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join, resolve, extname, sep } from "node:path";

const PROJEKT = resolve(process.env.WERKSTATT_PROJEKT || process.env.CSR_PROJEKT || process.cwd());
const PW_MODUL = process.env.WERKSTATT_PLAYWRIGHT || "/opt/mnemosyneum-node/node_modules/playwright-core/index.mjs";
const CHROMIUM = process.env.WERKSTATT_CHROMIUM ?? "/usr/bin/chromium";
const STIL = "Mnemosyneum-Stil (Teilauftrag optik): Hintergrund #060912, Karten rgba(16,24,44,.72) mit Linie " +
  "rgba(120,160,255,.18) und Radius ≥ 8px, Text #e6ecff, Akzent #48e0ff/#9b7bff";

let zusage = null, server = null;
async function seite() {
  zusage ??= (async () => {
    const http = await import("node:http");
    const typen = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml" };
    server = http.createServer((req, res) => {
      const pfad = decodeURIComponent(new URL(req.url, "http://x").pathname);
      const d = resolve(PROJEKT, "." + (pfad.endsWith("/") ? pfad + "index.html" : pfad));
      if (!d.startsWith(PROJEKT + sep) || !existsSync(d)) { res.writeHead(404); return res.end(); }
      try { res.writeHead(200, { "content-type": typen[extname(d)] || "application/octet-stream" }); res.end(readFileSync(d)); }
      catch { res.writeHead(404); res.end(); }
    });
    await new Promise((ok) => server.listen(0, "127.0.0.1", ok));
    let chromium;
    try { ({ chromium } = await import(PW_MODUL)); }
    catch (e) { throw new Error(`Playwright nicht ladbar (${PW_MODUL}): ${e.message.split("\n")[0]}`); }
    const b = await chromium.launch(CHROMIUM && existsSync(CHROMIUM) ? { executablePath: CHROMIUM } : {});
    return { b, url: `http://127.0.0.1:${server.address().port}/index.html` };
  })();
  return zusage;
}
test.after(async () => {
  if (zusage) { try { (await zusage).b.close(); } catch {} }
  if (server) server.close();
});

/** Opens index.html at the given width and returns the computed style facts the rules need. */
async function messen(breite) {
  assert.ok(existsSync(join(PROJEKT, "index.html")), "index.html fehlt im Projektordner");
  const { b, url } = await seite();
  const ctx = await b.newContext({ viewport: { width: breite, height: 900 } });
  const p = await ctx.newPage();
  await p.goto(url);
  await p.waitForTimeout(400);
  const fakten = await p.evaluate(() => {
    const cs = (e) => getComputedStyle(e);
    const sichtbar = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && cs(e).visibility !== "hidden"; };
    const flaeche = (e) => { const r = e.getBoundingClientRect(); return r.width * r.height; };
    const html = cs(document.documentElement), body = cs(document.body);
    const alle = [...document.querySelectorAll("body *")].filter(sichtbar);
    const knoepfe = [...document.querySelectorAll("button, input[type=button], input[type=submit]")].filter(sichtbar);
    const felder = [...document.querySelectorAll("input:not([type=button]):not([type=submit]):not([type=radio]):not([type=checkbox]), textarea, select")].filter(sichtbar);
    return {
      htmlBg: html.backgroundColor, bodyBg: body.backgroundColor, bodyBgBild: body.backgroundImage + " " + html.backgroundImage,
      textFarbe: body.color, schrift: body.fontFamily,
      viewport: !!document.querySelector('meta[name=viewport]'),
      breite: document.documentElement.scrollWidth,
      farben: alle.slice(0, 400).map((e) => { const s = cs(e); return [s.color, s.backgroundColor, s.borderTopColor, s.backgroundImage].join(" "); }).join(" "),
      karten: alle.filter((e) => { const s = cs(e); return parseFloat(s.borderTopLeftRadius) >= 8 && e.getBoundingClientRect().height >= 60 && flaeche(e) > 30000 &&
        (s.borderTopStyle !== "none" && parseFloat(s.borderTopWidth) > 0 || s.backgroundColor !== "rgba(0, 0, 0, 0)"); }).length,
      hell: alle.filter((e) => { const m = cs(e).backgroundColor.match(/[\d.]+/g); if (!m) return false;
        const [r, g, bl, a = 1] = m.map(Number); return a > 0.5 && (r + g + bl) / 3 > 200 && flaeche(e) > 20000; }).map((e) => e.tagName.toLowerCase() + (e.id ? "#" + e.id : "")).slice(0, 3),
      knoepfe: knoepfe.map((e) => ({ name: e.id || e.textContent.trim().slice(0, 20), bg: cs(e).backgroundColor, bild: cs(e).backgroundImage, radius: parseFloat(cs(e).borderTopLeftRadius), rand: cs(e).borderTopColor })),
      felder: felder.map((e) => ({ name: e.id || e.name || e.tagName.toLowerCase(), bg: cs(e).backgroundColor })),
    };
  });
  await ctx.close();
  return fakten;
}
const rgb = (t) => (t.match(/[\d.]+/g) || []).map(Number);
const hellig = (t) => { const [r, g, b, a = 1] = rgb(t); return a === 0 ? null : (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255; };
let DESKTOP = null;
const desktop = async () => (DESKTOP ??= await messen(1200));

test("Optik: dunkler Hintergrund und heller Text", async () => {
  const f = await desktop();
  const bg = hellig(f.bodyBg) ?? hellig(f.htmlBg);
  assert.ok(bg !== null || /gradient/.test(f.bodyBgBild), `Optik: body hat keinen Hintergrund (Browser-Weiß) -- ${STIL}`);
  if (bg !== null) assert.ok(bg < 0.15, `Optik: Hintergrund ist hell (${f.bodyBg}) -- dunkel #060912 verwenden`);
  assert.ok(hellig(f.textFarbe) > 0.6, `Optik: Text ist dunkel (${f.textFarbe}) -- hell #e6ecff verwenden`);
  assert.deepEqual(f.hell, [], `Optik: große helle Flächen (${f.hell.join(", ")}) -- dunkle Karten statt Weiß`);
});

test("Optik: Akzentfarben Cyan/Violett", async () => {
  const f = await desktop();
  assert.match(f.farben, /72, 224, 255|155, 123, 255/, "Optik: weder Cyan #48e0ff noch Violett #9b7bff kommt vor -- für Überschrift, Knöpfe, Fokus verwenden");
});

test("Optik: Karten mit Rand und Rundung", async () => {
  const f = await desktop();
  assert.ok(f.karten >= 1, `Optik: keine Karte (Abschnitt mit Radius ≥ 8px und Rand/Fläche) -- Abschnitte als Karten: ${STIL}`);
});

test("Optik: gestaltete Knöpfe und dunkle Eingabefelder", async () => {
  const f = await desktop();
  for (const k of f.knoepfe) {
    const standard = /239, 239, 239|240, 240, 240|rgba\(0, 0, 0, 0\)/.test(k.bg) && !/gradient/.test(k.bild) && !/72, 224, 255|155, 123, 255/.test(k.rand);
    assert.ok(!standard, `Optik: Knopf „${k.name}“ hat das Browser-Aussehen -- Hintergrund/Rand in Akzentfarbe`);
    assert.ok(k.radius >= 4, `Optik: Knopf „${k.name}“ ohne Rundung -- border-radius ≥ 4px`);
  }
  for (const e of f.felder) {
    const h = hellig(e.bg);
    assert.ok(h !== null && h < 0.3, `Optik: Eingabefeld „${e.name}“ ist hell (${e.bg}) -- dunkel z. B. #0b1222`);
  }
});

test("Optik: Schrift und Mobilansicht ohne seitliches Scrollen", async () => {
  const f = await desktop();
  assert.doesNotMatch(f.schrift, /^"?(Times|serif)/i, `Optik: Standard-Serifenschrift (${f.schrift}) -- system-ui/sans-serif verwenden`);
  assert.ok(f.viewport, 'Optik: <meta name="viewport" content="width=device-width, initial-scale=1"> fehlt');
  const handy = await messen(375);
  assert.ok(handy.breite <= 376, `Optik: auf 375px Breite ist die Seite ${handy.breite}px breit -- nichts darf seitlich überstehen`);
});
