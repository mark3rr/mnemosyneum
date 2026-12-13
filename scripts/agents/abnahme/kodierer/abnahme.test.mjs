// =============================================================================
// abnahme.test.mjs -- acceptance tests for "kodierer" (from the planner, ADR-0141)
// -----------------------------------------------------------------------------
// Text encoder/decoder page (Base64, Base64URL, Hex, URL encoding; UTF-8), see
// VERTRAG.md next to this file. Python's standard library is the oracle: base64,
// bytes.hex() and urllib.parse.quote compute every expected value for random texts
// (umlauts, emojis, punctuation) of THIS run, so fixed answers cannot pass. Project
// modules are imported inside the tests, so a missing file fails each case with one
// short line instead of crashing the whole file.
// Run (cwd = project):
//   node --experimental-global-webcrypto --test abnahme/abnahme.test.mjs   -- Node 18
// Browser part: playwright-core under /opt/mnemosyneum-node, Chromium /usr/bin/chromium.
// =============================================================================
import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const PROJEKT = resolve(process.env.WERKSTATT_PROJEKT || process.cwd());
const MODUL = "kodierer.js";

// Loads kodierer.js lazily; a missing file becomes one short assertion per case.
async function modul() {
  const p = join(PROJEKT, MODUL);
  assert.ok(existsSync(p), `${MODUL} fehlt im Projektordner`);
  return import(pathToFileURL(p).href);
}

const VERFAHREN = ["base64", "base64url", "hex", "url"];
const NAMEN = { base64: "Base64", base64url: "Base64URL", hex: "Hex", url: "URL-Kodierung" };

// --- Oracle: python3 standard library ------------------------------------------------------
// Texts travel as JSON over stdin (not argv), so emojis survive any locale; the answer is
// ASCII-only JSON. quote(safe="!*'()") plus Python's always-safe "-_.~" and alphanumerics
// is exactly the unreserved set of encodeURIComponent.
const ORAKEL_PY = String.raw`
import base64, json, sys, urllib.parse
aus = []
for t in json.loads(sys.stdin.buffer.read()):
    b = t.encode("utf-8")
    aus.append(dict(base64=base64.b64encode(b).decode("ascii"),
                    base64url=base64.urlsafe_b64encode(b).decode("ascii").rstrip("="),
                    hex=b.hex(),
                    url=urllib.parse.quote(t, safe="!*'()")))
print(json.dumps(aus))
`;
function orakel(texte) {
  return JSON.parse(execFileSync("python3", ["-c", ORAKEL_PY], { input: JSON.stringify(texte) }).toString());
}

// --- Random texts (new per run) ------------------------------------------------------------
const zz = (n) => Math.floor(Math.random() * n);
// Building blocks are whole characters (emoji sequences stay intact), never lone surrogates.
const BAUSTEINE = [
  ..."abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
  " ", " ", "\n", "\t", ..."-_.!~*'()/?#&=+%;:,@$[]\"<>\\",
  ..."äöüÄÖÜß€ñé中文", "😀", "🚀", "👍🏽", "❤️", "🇩🇪",
];
function zufallstext(min, max) {
  let s = "";
  for (let n = min + zz(max - min + 1); n > 0; n--) s += BAUSTEINE[zz(BAUSTEINE.length)];
  return s;
}
// "a", "ab", "abc", "ü" cover all three Base64 padding cases (1, 2, 3 bytes).
const TEXTE = ["Grüße", "a", "ab", "abc", "ü", ...Array.from({ length: 8 }, () => zufallstext(1, 24)), `${zufallstext(1, 5)}😀`];
let sollCache = null;
const soll = () => (sollCache ??= orakel(TEXTE));
const ein = () => 5 + zz(TEXTE.length - 5);   // index of a random (not fixed) text

// Expects fn to throw an Error whose message matches every given pattern.
function wirftFehler(fn, wo, ...muster) {
  assert.throws(fn, (e) => {
    assert.ok(e instanceof Error, `${wo}: kein Error-Objekt geworfen`);
    for (const m of muster) assert.match(String(e.message), m, `${wo}: Meldung „${e.message}“ passt nicht zu ${m}`);
    return true;
  }, `${wo} soll einen Fehler werfen`);
}

// --- 1. Kodieren -----------------------------------------------------------------------------
test("Kodieren: Beispiel „Grüße“ aus dem Wunsch", async () => {
  const { kodiere } = await modul();
  assert.equal(kodiere("base64", "Grüße"), "R3LDvMOfZQ==", "Base64");
  assert.equal(kodiere("base64url", "Grüße"), "R3LDvMOfZQ", "Base64URL ohne =");
  assert.equal(kodiere("hex", "Grüße"), "4772c3bcc39f65", "Hex");
  assert.equal(kodiere("url", "Grüße"), "Gr%C3%BC%C3%9Fe", "URL-Kodierung");
});

for (const v of VERFAHREN) {
  test(`Kodieren: Zufallstexte mit Umlauten und Emojis -- ${NAMEN[v]}`, async () => {
    const { kodiere } = await modul();
    const s = soll();
    TEXTE.forEach((t, i) => assert.equal(kodiere(v, t), s[i][v], `kodiere("${v}", ${JSON.stringify(t)})`));
  });
}

test("Kodieren: leerer Text ergibt \"\", Leerraum am Rand bleibt erhalten", async () => {
  const { kodiere } = await modul();
  for (const v of VERFAHREN) assert.equal(kodiere(v, ""), "", `kodiere("${v}", "")`);
  const t = `  ${zufallstext(1, 6)}\n`;
  const [o] = orakel([t]);
  for (const v of VERFAHREN) assert.equal(kodiere(v, t), o[v], `kodiere("${v}", ${JSON.stringify(t)}) -- nicht trimmen`);
});

test("Kodieren: unbekanntes Verfahren wirft einen Fehler mit dessen Namen", async () => {
  const { kodiere } = await modul();
  wirftFehler(() => kodiere("rot13", "x"), `kodiere("rot13", "x")`, /rot13/);
});

test("Kodieren: kodierer.js nutzt nur Browser-Bordmittel (kein Buffer, kein require)", () => {
  const p = join(PROJEKT, MODUL);
  assert.ok(existsSync(p), `${MODUL} fehlt im Projektordner`);
  const quelle = readFileSync(p, "utf8");
  assert.doesNotMatch(quelle, /\bBuffer\b/, "das Wort Buffer kommt vor -- im Browser gibt es kein Buffer");
  assert.doesNotMatch(quelle, /\brequire\s*\(|["']node:/, "require/node:-Module laufen nicht im Browser");
});

// --- 2. Dekodieren ---------------------------------------------------------------------------
for (const v of VERFAHREN) {
  test(`Dekodieren: Rückweg mit Zufallstexten -- ${NAMEN[v]}`, async () => {
    const { dekodiere } = await modul();
    const s = soll();
    TEXTE.forEach((t, i) => assert.equal(dekodiere(v, s[i][v]), t, `dekodiere("${v}", "${s[i][v]}")`));
  });
}

test("Dekodieren: Hex in Großbuchstaben, URL mit + und unkodierten Zeichen, leere Eingabe", async () => {
  const { dekodiere } = await modul();
  const i = ein();
  const s = soll();
  assert.equal(dekodiere("hex", s[i].hex.toUpperCase()), TEXTE[i], `dekodiere("hex", "${s[i].hex.toUpperCase()}")`);
  assert.equal(dekodiere("url", "a+b%20c"), "a+b c", "+ bleibt + (wie decodeURIComponent)");
  assert.equal(dekodiere("url", "Grüße%21"), "Grüße!", "unkodierte Zeichen bleiben stehen");
  for (const v of VERFAHREN) assert.equal(dekodiere(v, ""), "", `dekodiere("${v}", "")`);
});

test("Dekodieren: Leerraum und Zeilenumbrüche am Rand werden ignoriert", async () => {
  const { dekodiere } = await modul();
  const i = ein();
  const s = soll();
  for (const v of VERFAHREN) {
    const e = ` \n${s[i][v]}\n\t `;
    assert.equal(dekodiere(v, e), TEXTE[i], `dekodiere("${v}", ${JSON.stringify(e)})`);
  }
});

test("Dekodieren: kaputtes Base64 ergibt eine verständliche Fehlermeldung", async () => {
  const { dekodiere } = await modul();
  for (const e of ["R3LDvMOfZQ=", "R3L*vMOfZQ==", "R3LD-MOfZQ==", "R3LD_MOfZQ==", "QQ==QQ==", "Q===", "R3LD vMOfZQ=="])
    wirftFehler(() => dekodiere("base64", e), `dekodiere("base64", "${e}")`, /ungültig/i, /Base64/);
});

test("Dekodieren: kaputtes Base64URL ergibt eine verständliche Fehlermeldung", async () => {
  const { dekodiere } = await modul();
  for (const e of ["R3LDvMOfZQ==", "R3LD+MOfZQ", "R3LD/MOfZQ", "R3LDv", "R3 LD"])
    wirftFehler(() => dekodiere("base64url", e), `dekodiere("base64url", "${e}")`, /ungültig/i, /Base64URL/);
});

test("Dekodieren: Hex mit ungerader Länge oder fremden Zeichen", async () => {
  const { dekodiere } = await modul();
  for (const e of ["abc", "4772c3bcc39f6"])
    wirftFehler(() => dekodiere("hex", e), `dekodiere("hex", "${e}")`, /ungültig/i, /Hex/, /ungerade/i);
  for (const e of ["zz", "47 72", "0x47", "4g"])
    wirftFehler(() => dekodiere("hex", e), `dekodiere("hex", "${e}")`, /ungültig/i, /Hex/);
});

test("Dekodieren: kaputte URL-Kodierung ergibt eine verständliche Fehlermeldung", async () => {
  const { dekodiere } = await modul();
  for (const e of ["%", "%4", "%ZZ", "100%", "%E0%A4%A", "%FF"])
    wirftFehler(() => dekodiere("url", e), `dekodiere("url", "${e}")`, /ungültig/i, /URL-Kodierung/);
});

test("Dekodieren: Bytes, die kein gültiges UTF-8 sind, ergeben einen Fehler", async () => {
  const { dekodiere } = await modul();
  for (const [v, e] of [["base64", "/w=="], ["base64url", "_w"], ["hex", "ff"], ["hex", "c3"], ["hex", "eda080"]])
    wirftFehler(() => dekodiere(v, e), `dekodiere("${v}", "${e}")`, /ungültig/i, /UTF-8/);
});

test("Dekodieren: unbekanntes Verfahren wirft einen Fehler mit dessen Namen", async () => {
  const { dekodiere } = await modul();
  wirftFehler(() => dekodiere("rot13", "x"), `dekodiere("rot13", "x")`, /rot13/);
});

// --- 3. The page in a real browser -----------------------------------------------------------
const PW_MODUL = process.env.WERKSTATT_PLAYWRIGHT || "/opt/mnemosyneum-node/node_modules/playwright-core/index.mjs";
const CHROMIUM = process.env.WERKSTATT_CHROMIUM ?? "/usr/bin/chromium";
const KURZ = 10000;   // ms; a working page answers within milliseconds
let browserZusage = null, httpServer = null;

// Minimal static file server for the project folder (no path escapes).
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

async function neueSeite() {
  assert.ok(existsSync(join(PROJEKT, "index.html")), "index.html fehlt im Projektordner");
  const { b, url } = await browser();
  const ctx = await b.newContext();
  const page = await ctx.newPage();
  page.setDefaultTimeout(KURZ);
  const fehler = [];
  page.on("pageerror", (e) => fehler.push(e.message));
  page.on("dialog", (d) => { fehler.push(`Dialog „${d.message()}“ -- Meldungen gehören in #fehler`); d.dismiss().catch(() => {}); });
  await page.goto(url + "index.html");
  const el = async (sel) => {
    const l = page.locator(sel);
    assert.ok(await l.count() > 0, `Element ${sel} fehlt (VERTRAG.md, Abschnitt Oberfläche)`);
    return l.first();
  };
  const s = {
    page,
    async text(sel) { return ((await (await el(sel)).textContent()) || "").trim(); },
    async ausgabe() { return (await el("#ausgabe")).evaluate((e) => ("value" in e ? e.value : e.textContent) ?? ""); },
    // Fills #eingabe, picks the method, clicks the button; waits for #ausgabe or #fehler.
    async klick(knopf, verfahren, eingabe) {
      await (await el("#eingabe")).fill(eingabe);
      try { await (await el("#verfahren")).selectOption(verfahren); }
      catch { assert.fail(`#verfahren hat keine <option value="${verfahren}">`); }
      await (await el(`#${knopf}`)).click();
    },
    async erwarte(knopf, verfahren, eingabe, sollwert) {
      await this.klick(knopf, verfahren, eingabe);
      try {
        await page.waitForFunction((w) => {
          const a = document.querySelector("#ausgabe");
          return (a && ("value" in a ? a.value : a.textContent)) === w || document.querySelector("#fehler")?.textContent.trim();
        }, sollwert, { timeout: KURZ });
      } catch {}   // the asserts below report what is actually shown
      assert.equal(await this.text("#fehler"), "", `#fehler nach „${knopf}“ (${verfahren}) soll leer sein`);
      assert.equal(await this.ausgabe(), sollwert, `#ausgabe nach „${knopf}“ (${verfahren})`);
    },
    async fertig() { assert.deepEqual(fehler, [], "JavaScript-Fehler oder Dialoge auf der Seite"); await ctx.close(); },
  };
  return s;
}

test("Oberfläche: Beispiel „Grüße“ in Base64 hin und zurück", async () => {
  const s = await neueSeite();
  await s.erwarte("kodieren", "base64", "Grüße", "R3LDvMOfZQ==");
  await s.erwarte("dekodieren", "base64", "R3LDvMOfZQ==", "Grüße");
  await s.fertig();
});

test("Oberfläche: alle Verfahren hin und zurück mit Zufallstext und Emojis", async () => {
  const s = await neueSeite();
  const t = `${zufallstext(3, 12)} 🚀 Grüße`;
  const [o] = orakel([t]);
  for (const v of VERFAHREN) {
    await s.erwarte("kodieren", v, t, o[v]);
    await s.erwarte("dekodieren", v, o[v], t);
  }
  await s.fertig();
});

test("Oberfläche: kaputte Eingabe zeigt eine Meldung in #fehler und leert #ausgabe", async () => {
  const s = await neueSeite();
  await s.erwarte("kodieren", "hex", "abc", "616263");
  await s.klick("dekodieren", "hex", "abc");
  try { await s.page.waitForFunction(() => /Hex/.test(document.querySelector("#fehler")?.textContent || ""), null, { timeout: KURZ }); }
  catch { assert.fail("#fehler nennt bei ungerader Hex-Länge nicht „Hex“"); }
  assert.equal(await s.ausgabe(), "", "#ausgabe ist nach einem Fehler leer");
  await s.erwarte("kodieren", "base64", "ab", "YWI=");   // success clears #fehler again
  await s.fertig();
});
