// =============================================================================
// abnahme.test.mjs -- acceptance tests for "farben" (from the planner, ADR-0141)
// -----------------------------------------------------------------------------
// Colour converter (HEX/RGB/HSL) and WCAG 2.x contrast checker, see VERTRAG.md next
// to this file. Python is the oracle: exact fractions (`fractions`) cross-checked
// against `colorsys` for the conversions, plain floats for WCAG luminance. Every
// expected value is computed for random inputs of this run, so fixed answers cannot
// pass. Inputs whose correct rounding is ambiguous (exact .5, ratio right on a
// WCAG threshold) are dropped, because float code may land on either side.
// Project modules are imported inside the tests, so a missing file fails each case
// with one short line.
// Run (cwd = project):
//   node --experimental-global-webcrypto --test abnahme/abnahme.test.mjs   -- Node 18
// Depends on: python3 (stdlib only); for "Oberfläche:" playwright-core under
// /opt/mnemosyneum-node and /usr/bin/chromium.
// =============================================================================
import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const PROJEKT = resolve(process.env.WERKSTATT_PROJEKT || process.cwd());

async function modul(name) {
  const p = join(PROJEKT, name);
  assert.ok(existsSync(p), `${name} fehlt im Projektordner`);
  return import(pathToFileURL(p).href);
}

// --- Oracle: python3 (fractions + colorsys) --------------------------------------------------
// Reads a JSON list of jobs on stdin, prints a JSON list of answers in the same order:
//   ["rgb", r, g, b] / ["hsl", h, s, l] -> {wert: <umrechnen result>, mehrdeutig}
//   ["lum", hex]                        -> number
//   ["kontrast", text, hintergrund]     -> {wert: <kontrast result>, q, mehrdeutig, rgbA, rgbB}
//   ["falle", t, seed]                  -> random pair with t-0.0049 < q < t (shows t, fails t)
const ORAKEL_PY = String.raw`
import colorsys, json, math, random, sys
from fractions import Fraction as F

HALB = F(1, 2)

def rund(x, mehr):
    g = math.floor(x)
    if x - g == HALB:
        mehr.append(True)
    return g + (1 if x - g >= HALB else 0)

def aus_rgb(r, g, b, mehr):
    R, G, B = F(r, 255), F(g, 255), F(b, 255)
    mx, mn = max(R, G, B), min(R, G, B)
    L, d = (mx + mn) / 2, mx - mn
    if d == 0:
        H = S = F(0)
    else:
        S = d / (1 - abs(2 * L - 1))
        if mx == R: H = 60 * (((G - B) / d) % 6)
        elif mx == G: H = 60 * ((B - R) / d + 2)
        else: H = 60 * ((R - G) / d + 4)
    hh, ll, ss = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    assert abs(ll - float(L)) < 1e-9 and abs(ss - float(S)) < 1e-9
    assert abs((hh * 360 - float(H) + 180) % 360 - 180) < 1e-6
    h, s, l = rund(H, mehr) % 360, rund(S * 100, mehr), rund(L * 100, mehr)
    return {"hex": "#%02x%02x%02x" % (r, g, b), "rgb": "rgb(%d, %d, %d)" % (r, g, b),
            "hsl": "hsl(%d, %d%%, %d%%)" % (h, s, l), "r": r, "g": g, "b": b, "h": h, "s": s, "l": l}

def aus_hsl(h, s, l, mehr):
    H, S, L = F(h % 360), F(s, 100), F(l, 100)
    C = (1 - abs(2 * L - 1)) * S
    X = C * (1 - abs((H / 60) % 2 - 1))
    m = L - C / 2
    teil = [(C, X, 0), (X, C, 0), (0, C, X), (0, X, C), (X, 0, C), (C, 0, X)][math.floor(H / 60)]
    exakt = [k + m for k in teil]
    soll = colorsys.hls_to_rgb((h % 360) / 360, l / 100, s / 100)
    assert all(abs(float(e) - v) < 1e-9 for e, v in zip(exakt, soll))
    r, g, b = (rund(e * 255, mehr) for e in exakt)
    return aus_rgb(r, g, b, mehr)

def kanaele(hx):
    hx = hx.strip().lstrip("#")
    if len(hx) == 3:
        hx = "".join(z * 2 for z in hx)
    return tuple(int(hx[i:i + 2], 16) for i in (0, 2, 4))

def kanal(c):
    c = c / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

def lum(hx):
    r, g, b = kanaele(hx)
    return 0.2126 * kanal(r) + 0.7152 * kanal(g) + 0.0722 * kanal(b)

def kontrast(a, b):
    la, lb = lum(a), lum(b)
    q = (max(la, lb) + 0.05) / (min(la, lb) + 0.05)
    n = math.floor(q * 100 + 0.5)
    mehr = abs(q * 100 - math.floor(q * 100) - 0.5) < 1e-6 or any(abs(q - t) < 1e-9 for t in (3, 4.5, 7))
    anzeige = ("%d.%02d" % (n // 100, n % 100)).rstrip("0").rstrip(".") + ":1"
    wert = {"verhaeltnis": n / 100, "anzeige": anzeige, "aaNormal": q >= 4.5, "aaGross": q >= 3,
            "aaaNormal": q >= 7, "aaaGross": q >= 4.5}
    return {"wert": wert, "q": q, "mehrdeutig": mehr,
            "rgbA": "rgb(%d, %d, %d)" % kanaele(a), "rgbB": "rgb(%d, %d, %d)" % kanaele(b)}

def falle(t, seed):
    rng = random.Random(seed)
    for _ in range(3000000):
        a, b = "#%06x" % rng.randrange(1 << 24), "#%06x" % rng.randrange(1 << 24)
        k = kontrast(a, b)
        if t - 0.0049 < k["q"] < t - 1e-6:
            k.update(a=a, b=b)
            return k
    raise SystemExit("orakel: kein Farbpaar knapp unter %s gefunden" % t)

aus = []
for job in json.load(sys.stdin):
    art = job[0]
    if art in ("rgb", "hsl"):
        mehr = []
        wert = (aus_rgb if art == "rgb" else aus_hsl)(job[1], job[2], job[3], mehr)
        aus.append({"wert": wert, "mehrdeutig": bool(mehr)})
    elif art == "lum":
        aus.append(lum(job[1]))
    elif art == "kontrast":
        aus.append(kontrast(job[1], job[2]))
    else:
        aus.append(falle(job[1], job[2]))
print(json.dumps(aus))
`;
function orakel(jobs) {
  return JSON.parse(execFileSync("python3", ["-I", "-c", ORAKEL_PY], { input: JSON.stringify(jobs) }).toString());
}

// --- Random inputs (new per run) -------------------------------------------------------------
const zz = (n) => Math.floor(Math.random() * n);
const hex2 = (n) => n.toString(16).padStart(2, "0");
const hex6 = () => "#" + [zz(256), zz(256), zz(256)].map(hex2).join("");

// n random colours (job "rgb" or "hsl") whose rounding is unambiguous; each keeps its job.
function zufallsFarben(art, n) {
  const jobs = Array.from({ length: n * 3 }, () =>
    art === "rgb" ? ["rgb", zz(256), zz(256), zz(256)] : ["hsl", zz(361), zz(101), zz(101)]);
  const gut = orakel(jobs).map((o, i) => ({ ...o, job: jobs[i] })).filter((o) => !o.mehrdeutig);
  assert.ok(gut.length >= n, "zu wenige eindeutige Zufallsfarben");
  return gut.slice(0, n);
}
function zufallsPaare(n) {
  const jobs = Array.from({ length: n * 3 }, () => ["kontrast", hex6(), hex6()]);
  const gut = orakel(jobs).map((o, i) => ({ ...o, job: jobs[i] })).filter((o) => !o.mehrdeutig);
  assert.ok(gut.length >= n, "zu wenige eindeutige Zufallspaare");
  return gut.slice(0, n);
}

// Spellings the contract allows (spacing, case, surrounding blanks).
const rgbText = ([, r, g, b], i) => [`rgb(${r}, ${g}, ${b})`, `rgb(${r},${g},${b})`, `  RGB( ${r} ,${g} , ${b} )  `][i % 3];
const hslText = ([, h, s, l], i) => [`hsl(${h}, ${s}%, ${l}%)`, `hsl(${h},${s}%,${l}%)`, ` HSL( ${h} , ${s}% , ${l}% ) `][i % 3];

function wirftMit(fn, text, wo) {
  assert.throws(fn, (e) => e instanceof Error && e.message.includes(text), `${wo} soll einen Fehler mit „${text}“ werfen`);
}

// verhaeltnis is a float: compare with a tolerance, everything else exactly.
function pruefeKontrast(ist, o, wo) {
  assert.ok(ist && typeof ist.verhaeltnis === "number", `${wo}: verhaeltnis fehlt`);
  assert.ok(Math.abs(ist.verhaeltnis - o.wert.verhaeltnis) < 1e-9, `${wo}: verhaeltnis ${ist.verhaeltnis} statt ${o.wert.verhaeltnis}`);
  const { verhaeltnis: _a, ...rest } = ist;
  const { verhaeltnis: _b, ...soll } = o.wert;
  assert.deepEqual(rest, soll, wo);
}

// --- 1. Umrechnen (farbe.js) -------------------------------------------------------------
test("Umrechnen: HEX #rrggbb (klein und groß) ergibt alle drei Schreibweisen", async () => {
  const { umrechnen } = await modul("farbe.js");
  for (const [i, o] of zufallsFarben("rgb", 6).entries()) {
    const e = i % 2 ? o.wert.hex.toUpperCase() : o.wert.hex;
    assert.deepEqual(umrechnen(e), o.wert, `umrechnen("${e}")`);
  }
});

test("Umrechnen: HEX kurz #rgb verdoppelt jede Ziffer", async () => {
  const { umrechnen } = await modul("farbe.js");
  assert.equal(umrechnen("#1e9").hex, "#11ee99", `umrechnen("#1e9").hex`);
  const jobs = Array.from({ length: 6 }, () => ["rgb", zz(16) * 17, zz(16) * 17, zz(16) * 17]);
  for (const [i, o] of orakel(jobs).entries()) {
    if (o.mehrdeutig) continue;
    const kurz = "#" + jobs[i].slice(1).map((k) => (k / 17).toString(16)).join("");
    const e = i % 2 ? kurz.toUpperCase() : kurz;
    assert.deepEqual(umrechnen(e), o.wert, `umrechnen("${e}")`);
  }
});

test("Umrechnen: rgb(…) mit beliebigen Leerzeichen", async () => {
  const { umrechnen } = await modul("farbe.js");
  for (const [i, o] of zufallsFarben("rgb", 6).entries()) {
    const e = rgbText(o.job, i);
    assert.deepEqual(umrechnen(e), o.wert, `umrechnen("${e}")`);
  }
});

test("Umrechnen: hsl(…) – RGB gerundet, HSL aus dem gerundeten RGB", async () => {
  const { umrechnen } = await modul("farbe.js");
  for (const [i, o] of zufallsFarben("hsl", 6).entries()) {
    const e = hslText(o.job, i);
    assert.deepEqual(umrechnen(e), o.wert, `umrechnen("${e}")`);
  }
});

test("Umrechnen: Beispiel #1e90ff, Grau, Farbton 360 → 0, Schwarz/Weiß", async () => {
  const { umrechnen } = await modul("farbe.js");
  assert.equal(umrechnen("#1e90ff").hsl, "hsl(210, 100%, 56%)", `umrechnen("#1e90ff").hsl`);
  const faelle = [["#1e90ff", ["rgb", 30, 144, 255]], ["rgb(30, 144, 255)", ["rgb", 30, 144, 255]],
    ["#808080", ["rgb", 128, 128, 128]], ["rgb(255, 0, 2)", ["rgb", 255, 0, 2]],
    ["hsl(360, 100%, 50%)", ["hsl", 360, 100, 50]], ["#000", ["rgb", 0, 0, 0]], ["#FFF", ["rgb", 255, 255, 255]]];
  const soll = orakel(faelle.map(([, job]) => job));
  for (const [i, [e]] of faelle.entries()) assert.deepEqual(umrechnen(e), soll[i].wert, `umrechnen("${e}")`);
});

test("Umrechnen: ungültige Eingaben werfen Fehler mit der Eingabe im Text", async () => {
  const { umrechnen } = await modul("farbe.js");
  for (const e of ["", "blau", "#12345", "#1e90", "#1e90ff0", "#ggg", "1e90ff", "rgb(256, 0, 0)", "rgb(-1, 0, 0)",
    "rgb(1.5, 2, 3)", "rgb(1, 2)", "rgb(1, 2, 3, 4)", "hsl(361, 50%, 50%)", "hsl(200, 50, 50%)", "hsl(200, 101%, 50%)",
    "hsl(200, 50%)"])
    wirftMit(() => umrechnen(e), e, `umrechnen("${e}")`);
});

// --- 2. Kontrast (kontrast.js) -----------------------------------------------------------
test("Kontrast: Luminanz nach WCAG 2.x", async () => {
  const { luminanz } = await modul("kontrast.js");
  const farben = [...Array.from({ length: 6 }, hex6), "#fff", "#000", "#0A0A0A", "#0b0b0b"];
  const soll = orakel(farben.map((f) => ["lum", f]));
  for (const [i, f] of farben.entries()) {
    const ist = luminanz(f);
    assert.ok(typeof ist === "number" && Math.abs(ist - soll[i]) < 1e-9, `luminanz("${f}") = ${ist} statt ${soll[i]}`);
  }
});

test("Kontrast: Zufallspaare – Verhältnis, Anzeige, AA/AAA", async () => {
  const { kontrast } = await modul("kontrast.js");
  for (const o of zufallsPaare(8)) {
    const [, a, b] = o.job;
    pruefeKontrast(kontrast(a, b), o, `kontrast("${a}", "${b}")`);
  }
});

test("Kontrast: Beispiel 21:1, Reihenfolge egal, kurze HEX", async () => {
  const { kontrast } = await modul("kontrast.js");
  const k = kontrast("#ffffff", "#000000");
  assert.equal(k.anzeige, "21:1", "#ffffff auf #000000 = 21:1");
  assert.ok(Math.abs(k.verhaeltnis - 21) < 1e-9, "verhaeltnis 21");
  assert.deepEqual([k.aaNormal, k.aaGross, k.aaaNormal, k.aaaGross], [true, true, true, true], "21:1 erfüllt alles");
  assert.deepEqual(kontrast("#000", "#FFF"), k, "kurze HEX und umgekehrte Reihenfolge");
  const [o] = zufallsPaare(1);
  const [, a, b] = o.job;
  pruefeKontrast(kontrast(b, a), o, `kontrast("${b}", "${a}") (vertauscht)`);
  pruefeKontrast(kontrast(` ${a.toUpperCase()} `, b), o, `kontrast(" ${a.toUpperCase()} ", "${b}")`);
});

test("Kontrast: AA/AAA mit dem ungerundeten Verhältnis (knapp unter 3, 4.5, 7)", async () => {
  const { kontrast } = await modul("kontrast.js");
  for (const o of orakel([3, 4.5, 7].map((t) => ["falle", t, zz(1e9)])))
    pruefeKontrast(kontrast(o.a, o.b), o, `kontrast("${o.a}", "${o.b}") (q = ${o.q.toFixed(4)})`);
});

test("Kontrast: ungültige Farben werfen Fehler mit der Eingabe im Text", async () => {
  const { kontrast, luminanz } = await modul("kontrast.js");
  wirftMit(() => kontrast("#12345", "#000000"), "#12345", `kontrast("#12345", "#000000")`);
  wirftMit(() => kontrast("#ffffff", "blau"), "blau", `kontrast("#ffffff", "blau")`);
  wirftMit(() => kontrast("rgb(0, 0, 0)", "#fff"), "rgb(0, 0, 0)", `kontrast("rgb(0, 0, 0)", "#fff")`);
  wirftMit(() => kontrast("#fff", "#ggg"), "#ggg", `kontrast("#fff", "#ggg")`);
  wirftMit(() => luminanz("xyz"), "xyz", `luminanz("xyz")`);
});

// --- 3. The page in a real browser -----------------------------------------------------
const PW_MODUL = process.env.WERKSTATT_PLAYWRIGHT || "/opt/mnemosyneum-node/node_modules/playwright-core/index.mjs";
const CHROMIUM = process.env.WERKSTATT_CHROMIUM ?? "/usr/bin/chromium";
const KURZ = 10000;
let browserZusage = null, httpServer = null;

async function seiteStarten() {
  const http = await import("node:http");
  const { extname, sep } = await import("node:path");
  const typen = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css" };
  httpServer = http.createServer((req, res) => {
    const pfad = decodeURIComponent(new URL(req.url, "http://x").pathname);
    const d = resolve(PROJEKT, "." + (pfad.endsWith("/") ? pfad + "index.html" : pfad));
    if (!d.startsWith(PROJEKT + sep) || !existsSync(d)) { res.writeHead(404); return res.end(); }
    try { res.writeHead(200, { "content-type": typen[extname(d)] || "application/octet-stream" }); res.end(readFileSync(d)); }
    catch { res.writeHead(404); res.end(); }
  });
  await new Promise((ok) => httpServer.listen(0, "127.0.0.1", ok));
  return `http://127.0.0.1:${httpServer.address().port}/`;
}
function browser() {
  browserZusage ??= (async () => {
    let chromium;
    try { ({ chromium } = await import(PW_MODUL)); }
    catch (e) { throw new Error(`Playwright nicht ladbar (${PW_MODUL}): ${e.message.split("\n")[0]}`); }
    const b = await chromium.launch(CHROMIUM && existsSync(CHROMIUM) ? { executablePath: CHROMIUM } : {});
    return { b, url: await seiteStarten() };
  })();
  return browserZusage;
}
test.after(async () => {
  if (browserZusage) { try { (await browserZusage).b.close(); } catch {} }
  if (httpServer) httpServer.close();
});

// Waits until `#<feld>` shows `soll` or `#<fehlerFeld>` shows any text (soll = null: only the error).
async function warte(page, feld, soll, fehlerFeld, wasFehlt) {
  try {
    await page.waitForFunction(([f, s, ff]) => (s !== null && document.querySelector(f)?.textContent.trim() === s)
      || document.querySelector(ff)?.textContent.trim(), [feld, soll, fehlerFeld], { timeout: KURZ });
  } catch { assert.fail(wasFehlt); }
}

async function neueSeite() {
  assert.ok(existsSync(join(PROJEKT, "index.html")), "index.html fehlt im Projektordner");
  const { b, url } = await browser();
  const ctx = await b.newContext();
  const page = await ctx.newPage();
  const fehler = [];
  page.on("pageerror", (e) => fehler.push(e.message));
  page.on("dialog", (d) => { fehler.push(`Dialog „${d.message()}“ -- Meldungen gehören in #fehler-…`); d.dismiss().catch(() => {}); });
  await page.goto(url + "index.html");
  const el = async (sel) => {
    const l = page.locator(sel);
    assert.ok(await l.count() > 0, `Element ${sel} fehlt (VERTRAG.md, Abschnitt Oberfläche)`);
    return l.first();
  };
  return {
    page,
    async text(sel) { return ((await (await el(sel)).textContent()) || "").trim(); },
    async stil(sel, eigenschaft) { return (await el(sel)).evaluate((x, p) => getComputedStyle(x)[p], eigenschaft); },
    async umrechnen(eingabe, sollHex) {
      await (await el("#farbe")).fill(eingabe); await (await el("#umrechnen")).click();
      await warte(page, "#hex", sollHex, "#fehler-farbe", `nach „Umrechnen“ von ${eingabe} zeigt #hex nicht ${sollHex} und #fehler-farbe nichts`);
    },
    async pruefen(textFarbe, hintergrund, sollAnzeige) {
      await (await el("#text-farbe")).fill(textFarbe); await (await el("#hintergrund-farbe")).fill(hintergrund);
      await (await el("#pruefen")).click();
      await warte(page, "#verhaeltnis", sollAnzeige, "#fehler-kontrast", `nach „Prüfen“ zeigt #verhaeltnis nicht ${sollAnzeige} und #fehler-kontrast nichts`);
    },
    async fertig() { assert.deepEqual(fehler, [], "JavaScript-Fehler oder Dialoge auf der Seite"); await ctx.close(); },
  };
}

const STUFEN = [["aa-normal", "aaNormal"], ["aa-gross", "aaGross"], ["aaa-normal", "aaaNormal"], ["aaa-gross", "aaaGross"]];

test("Oberfläche: Farbe umrechnen zeigt HEX, RGB, HSL und die Vorschau", async () => {
  const s = await neueSeite();
  const [a, b] = zufallsFarben("rgb", 2);
  const [c] = zufallsFarben("hsl", 1);
  for (const [e, o] of [[a.wert.hex.toUpperCase(), a], [rgbText(b.job, 0), b], [hslText(c.job, 0), c]]) {
    await s.umrechnen(e, o.wert.hex);
    assert.equal(await s.text("#fehler-farbe"), "", "#fehler-farbe bleibt bei gültiger Eingabe leer");
    for (const f of ["hex", "rgb", "hsl"]) assert.equal(await s.text(`#${f}`), o.wert[f], `#${f} für ${e}`);
    assert.equal(await s.stil("#vorschau", "backgroundColor"), o.wert.rgb, `#vorschau-Hintergrund für ${e}`);
  }
  await s.fertig();
});

test("Oberfläche: ungültige Farbe zeigt eine Meldung und leert die Werte", async () => {
  const s = await neueSeite();
  const [a] = zufallsFarben("rgb", 1);
  await s.umrechnen(a.wert.hex, a.wert.hex);
  await s.umrechnen("#12345", null);
  assert.ok((await s.text("#fehler-farbe")).includes("#12345"), "#fehler-farbe nennt die Eingabe #12345");
  for (const f of ["hex", "rgb", "hsl"]) assert.equal(await s.text(`#${f}`), "", `#${f} ist nach einem Fehler leer`);
  assert.equal(await s.text("#fehler-kontrast"), "", "#fehler-kontrast bleibt leer");
  await s.fertig();
});

test("Oberfläche: Kontrast prüfen zeigt Verhältnis, Stufen und Vorschau", async () => {
  const s = await neueSeite();
  const [o] = zufallsPaare(1);
  const [, a, b] = o.job;
  await s.pruefen(a, b, o.wert.anzeige);
  assert.equal(await s.text("#fehler-kontrast"), "", "#fehler-kontrast bleibt bei gültiger Eingabe leer");
  assert.equal(await s.text("#verhaeltnis"), o.wert.anzeige, `#verhaeltnis für ${a} auf ${b}`);
  for (const [id, k] of STUFEN) assert.equal(await s.text(`#${id}`), o.wert[k] ? "ja" : "nein", `#${id} für ${a} auf ${b}`);
  assert.equal(await s.stil("#kontrast-vorschau", "color"), o.rgbA, "#kontrast-vorschau: Textfarbe");
  assert.equal(await s.stil("#kontrast-vorschau", "backgroundColor"), o.rgbB, "#kontrast-vorschau: Hintergrund");
  await s.pruefen("#ffffff", "#000000", "21:1");
  for (const [id] of STUFEN) assert.equal(await s.text(`#${id}`), "ja", `#${id} bei 21:1`);
  await s.fertig();
});

test("Oberfläche: ungültige Kontrast-Farbe zeigt eine Meldung und leert die Werte", async () => {
  const s = await neueSeite();
  await s.pruefen("#ffffff", "#000000", "21:1");
  await s.pruefen("#ffffff", "blau", null);
  assert.ok((await s.text("#fehler-kontrast")).includes("blau"), "#fehler-kontrast nennt die Eingabe blau");
  assert.equal(await s.text("#verhaeltnis"), "", "#verhaeltnis ist nach einem Fehler leer");
  for (const [id] of STUFEN) assert.equal(await s.text(`#${id}`), "", `#${id} ist nach einem Fehler leer`);
  assert.equal(await s.text("#fehler-farbe"), "", "#fehler-farbe bleibt leer");
  await s.fertig();
});

// Look check of the Projektwerkstatt (ADR-0175), added by werkstatt.py
import "./optik.test.mjs";
