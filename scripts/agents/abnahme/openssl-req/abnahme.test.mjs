// =============================================================================
// abnahme.test.mjs -- acceptance tests for "openssl-req" (from the client)
// -----------------------------------------------------------------------------
// The owner's wish (2026-12-13): paste an `openssl req ...` command line, get the
// fields, edit them, get the CSR as PEM and optionally the private key.
// Written outside the agent; lokal.sh runs a root-owned copy:
//   node --experimental-global-webcrypto --test <this file>    (cwd = project)
// openssl is the oracle: every command line in these tests is first run by the
// real openssl, and every CSR the project produces is checked by openssl again.
// Values are random per run, so fixed answers cannot pass. Project modules are
// imported inside the tests, so a missing file fails each case with one line.
// Contract: VERTRAG.md next to this file. Node 18 compatible.
// =============================================================================
import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, writeFileSync, readFileSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const PROJEKT = resolve(process.env.CSR_PROJEKT || process.cwd());
const TMP = mkdtempSync(join(tmpdir(), "req-abnahme-"));

assert.ok(globalThis.crypto && globalThis.crypto.subtle,
  "globalThis.crypto fehlt -- mit node --experimental-global-webcrypto starten");

/** Imports a project module; a missing one fails the case with one short line. */
async function modul(name) {
  const p = join(PROJEKT, name);
  assert.ok(existsSync(p), `${name} fehlt im Projektordner`);
  return import(pathToFileURL(p).href);
}

// --- openssl as the oracle ---------------------------------------------------------------
function ossl(args, input) {
  return execFileSync("openssl", args, { input, cwd: TMP, stdio: ["pipe", "pipe", "pipe"] }).toString();
}
/** Runs a command line exactly as a user would type it (sh does the quoting). */
function shell(befehl) {
  return execFileSync("sh", ["-c", befehl], { cwd: TMP, stdio: ["pipe", "pipe", "pipe"] }).toString();
}
function datei(name, inhalt) { const p = join(TMP, name); writeFileSync(p, inhalt); return p; }
/** Subject as an order-independent list "K=V" (RFC 2253, UTF-8) -- field order may differ. */
function subjektListe(rfc2253) {
  return rfc2253.split(/(?<!\\),/).map((t) => t.trim()).filter(Boolean)
    .map((t) => t.replace(/^E=|^emailAddress=/, "emailAddress=")).sort();
}
/** openssl's own view of a CSR: verify, subject, SAN text, key text, public key. */
function opensslSieht(pem) {
  const p = datei("pruef-" + Math.random().toString(36).slice(2) + ".csr", pem);
  ossl(["req", "-in", p, "-noout", "-verify"]);              // throws on a bad signature
  const subject = ossl(["req", "-in", p, "-noout", "-subject", "-nameopt", "RFC2253,-esc_msb,utf8"]).trim().replace(/^subject=\s*/, "");
  const text = ossl(["req", "-in", p, "-noout", "-text"]);
  const san = (text.match(/Subject Alternative Name:[^\n]*\n\s*([^\n]+)/) || [, ""])[1].trim();
  const pub = ossl(["req", "-in", p, "-noout", "-pubkey"]).trim();
  return { subject: subjektListe(subject), san, text, pub };
}
/** The subject object of the contract as the same order-independent list. */
function alsListe(s) {
  const out = [];
  for (const k of ["C", "ST", "L", "O", "CN", "emailAddress"]) if (s[k]) out.push(`${k}=${s[k]}`);
  for (const ou of s.OU || []) out.push(`OU=${ou}`);
  return out.sort();
}

// --- Random test data (new per run) --------------------------------------------------------
const Z = "r" + Math.random().toString(36).slice(2, 8);
const IP = 1 + Math.floor(Math.random() * 250);
const LEER = { C: "", ST: "", L: "", O: "", OU: [], CN: "", emailAddress: "" };

// RSA, double quotes, line continuation, all fields, three SAN types.
const B_RSA = `openssl req -new -newkey rsa:2048 -nodes -keyout ${Z}.key -out ${Z}.csr \\
  -subj "/C=DE/ST=Sachsen/L=Dresden/O=Firma ${Z} GmbH/OU=IT/CN=www.${Z}.test/emailAddress=admin@${Z}.test" \\
  -addext "subjectAltName=DNS:www.${Z}.test,DNS:${Z}.test,IP:192.0.2.${IP},email:hostmaster@${Z}.test"`;
const S_RSA = { C: "DE", ST: "Sachsen", L: "Dresden", O: `Firma ${Z} GmbH`, OU: ["IT"], CN: `www.${Z}.test`, emailAddress: `admin@${Z}.test` };
const SAN_RSA = [{ type: "dns", value: `www.${Z}.test` }, { type: "dns", value: `${Z}.test` },
  { type: "ip", value: `192.0.2.${IP}` }, { type: "email", value: `hostmaster@${Z}.test` }];

// EC P-256 by its OpenSSL name, single quotes, -noenc, -sha384, spaces in the SAN list.
const B_EC = `openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -noenc -sha384 ` +
  `-keyout ec-${Z}.key -out ec-${Z}.csr -subj '/C=AT/O=Müller & Söhne ${Z}/CN=mail.${Z}.test' -utf8 ` +
  `-addext 'subjectAltName = DNS:mail.${Z}.test, DNS:smtp.${Z}.test' -addext 'keyUsage=digitalSignature'`;
const S_EC = { ...LEER, C: "AT", O: `Müller & Söhne ${Z}`, CN: `mail.${Z}.test` };

// EC P-384, several OU, no SAN, lines continued.
const B_P384 = `openssl req -new \\
    -newkey ec -pkeyopt ec_paramgen_curve:P-384 \\
    -nodes -keyout p384.key -out p384.csr \\
    -subj "/O=Labor ${Z}/OU=Entwicklung/OU=Prüfung/CN=p384.${Z}.test" -utf8`;
const S_P384 = { ...LEER, O: `Labor ${Z}`, OU: ["Entwicklung", "Prüfung"], CN: `p384.${Z}.test` };

// Existing key (-key): the key file is made first, as a user would have it.
ossl(["genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", "bestand.key"]);
const B_KEY = `openssl req -new -key bestand.key -out bestand-${Z}.csr -subj "/CN=bestand.${Z}.test/O=Alt ${Z}"`;
const S_KEY = { ...LEER, CN: `bestand.${Z}.test`, O: `Alt ${Z}` };

const B_NUR_CN = `openssl req -new -newkey rsa:3072 -nodes -keyout cn.key -out cn.csr -subj "/CN=nur.${Z}.test"`;

// The oracle first: every command above must be a valid openssl command line.
for (const b of [B_RSA, B_EC, B_P384, B_KEY, B_NUR_CN]) shell(b);
const ORAKEL = {
  rsa: opensslSieht(readFileSync(join(TMP, `${Z}.csr`), "utf8")),
  ec: opensslSieht(readFileSync(join(TMP, `ec-${Z}.csr`), "utf8")),
  p384: opensslSieht(readFileSync(join(TMP, "p384.csr"), "utf8")),
};

// --- 1. Splitting the command line --------------------------------------------------------
test("Befehl: RSA mit allen Feldern, doppelten Anführungszeichen und Zeilenfortsetzung", async () => {
  const { zerlegeBefehl } = await modul("befehl.js");
  const r = zerlegeBefehl(B_RSA);
  assert.deepEqual(r.subject, S_RSA, "subject");
  assert.deepEqual(r.sans, SAN_RSA, "sans (Reihenfolge wie im Befehl)");
  assert.deepEqual(r.schluessel, { art: "neu", type: "RSA", bits: 2048 }, "schluessel");
  assert.equal(r.hash, "sha256", "hash ohne Angabe = sha256");
  assert.equal(r.ohnePasswort, true, "ohnePasswort bei -nodes");
  assert.equal(r.keyout, `${Z}.key`, "keyout");
  assert.equal(r.out, `${Z}.csr`, "out");
  assert.deepEqual(r.weitere, [], "weitere");
  assert.deepEqual(alsListe(r.subject), ORAKEL.rsa.subject, "Subjekt wie bei openssl selbst");
});

test("Befehl: EC prime256v1, einfache Anführungszeichen, -noenc, -sha384, weitere -addext", async () => {
  const { zerlegeBefehl } = await modul("befehl.js");
  const r = zerlegeBefehl(B_EC);
  assert.deepEqual(r.subject, S_EC, "subject (Umlaute und & unverändert)");
  assert.deepEqual(r.sans, [{ type: "dns", value: `mail.${Z}.test` }, { type: "dns", value: `smtp.${Z}.test` }],
    "sans (Leerzeichen nach = und Kommas)");
  assert.deepEqual(r.schluessel, { art: "neu", type: "EC", curve: "P-256" }, "prime256v1 = P-256");
  assert.equal(r.hash, "sha384", "hash");
  assert.equal(r.ohnePasswort, true, "ohnePasswort bei -noenc");
  assert.deepEqual(r.weitere, ["keyUsage=digitalSignature"], "weitere: andere -addext-Werte");
  assert.deepEqual(alsListe(r.subject), ORAKEL.ec.subject, "Subjekt wie bei openssl selbst");
});

test("Befehl: EC P-384, mehrere OU, ohne SAN, mehrzeilig", async () => {
  const { zerlegeBefehl } = await modul("befehl.js");
  const r = zerlegeBefehl(B_P384);
  assert.deepEqual(r.subject, S_P384, "subject mit zwei OU");
  assert.deepEqual(r.sans, [], "keine SANs");
  assert.deepEqual(r.schluessel, { art: "neu", type: "EC", curve: "P-384" }, "schluessel");
  assert.deepEqual(alsListe(r.subject), ORAKEL.p384.subject, "Subjekt wie bei openssl selbst");
});

test("Befehl: vorhandener Schlüssel mit -key", async () => {
  const { zerlegeBefehl } = await modul("befehl.js");
  const r = zerlegeBefehl(B_KEY);
  assert.deepEqual(r.schluessel, { art: "vorhanden", datei: "bestand.key" }, "schluessel bei -key");
  assert.deepEqual(r.subject, S_KEY, "subject");
  assert.equal(r.ohnePasswort, false, "ohne -nodes");
  assert.equal(r.keyout, "", "kein -keyout");
});

test("Befehl: nur CN, RSA 3072", async () => {
  const { zerlegeBefehl } = await modul("befehl.js");
  const r = zerlegeBefehl(B_NUR_CN);
  assert.deepEqual(r.subject, { ...LEER, CN: `nur.${Z}.test` }, "leere Felder sind leer, OU ist []");
  assert.deepEqual(r.schluessel, { art: "neu", type: "RSA", bits: 3072 }, "schluessel");
});

test("Befehl: Fehler mit verständlicher Meldung", async () => {
  const { zerlegeBefehl } = await modul("befehl.js");
  const faelle = [
    ["openssl x509 -in a.crt -noout -text", /openssl req/, "kein openssl req"],
    [`openssl req -new -config x.cnf -newkey rsa:2048 -subj "/CN=a"`, /-config/, "unbekannte Option"],
    [`openssl req -new -newkey rsa:1024 -nodes -subj "/CN=a"`, /1024/, "RSA-Länge"],
    [`openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:brainpoolP256r1 -subj "/CN=a"`, /brainpoolP256r1/, "Kurve"],
    [`openssl req -new -nodes -subj "/CN=a"`, /-newkey/, "weder -newkey noch -key"],
    ["openssl req -new -newkey rsa:2048 -nodes", /-subj/, "kein -subj"],
  ];
  for (const [befehl, muster, was] of faelle) {
    assert.throws(() => zerlegeBefehl(befehl), muster, `${was}: Error mit ${muster} erwartet`);
  }
});

// --- 2. From the command to a CSR (befehl.js + the finished csr.js) -----------------------
async function erzeugeAusBefehl(befehl) {
  const { zerlegeBefehl } = await modul("befehl.js");
  const csr = await modul("csr.js");
  const r = zerlegeBefehl(befehl);
  const { art, ...spec } = r.schluessel;
  const paar = await csr.generateKeyPair(spec);
  const pem = await csr.createCsr({ subject: r.subject, sans: r.sans }, paar);
  return { pem, key: await csr.exportPrivateKeyPem(paar.privateKey) };
}

test("Erzeugen: RSA-Befehl ergibt denselben Inhalt wie openssl, Schlüssel passt", async () => {
  const { pem, key } = await erzeugeAusBefehl(B_RSA);
  const o = opensslSieht(pem);
  assert.deepEqual(o.subject, ORAKEL.rsa.subject, "Subjekt wie beim openssl-Befehl");
  assert.equal(o.san, ORAKEL.rsa.san, "SANs wie beim openssl-Befehl");
  assert.match(o.text, /Public-Key: \(2048 bit\)/, "RSA 2048");
  assert.equal(ossl(["pkey", "-in", datei("e-rsa.key", key), "-pubout"]).trim(), o.pub, "Schlüssel gehört zum CSR");
});

test("Erzeugen: EC-Befehle (P-256 und P-384) wie bei openssl", async () => {
  for (const [befehl, orakel, kurve] of [[B_EC, ORAKEL.ec, /prime256v1|P-256/], [B_P384, ORAKEL.p384, /secp384r1|P-384/]]) {
    const o = opensslSieht((await erzeugeAusBefehl(befehl)).pem);
    assert.deepEqual(o.subject, orakel.subject, "Subjekt wie beim openssl-Befehl");
    assert.equal(o.san, orakel.san, "SANs wie beim openssl-Befehl");
    assert.match(o.text, kurve, `Kurve ${kurve}`);
  }
});

// --- 3. The page in a real browser (VERTRAG.md, section Oberfläche) ------------------------
const PW_MODUL = process.env.CSR_PLAYWRIGHT || "/opt/mnemosyneum-node/node_modules/playwright-core/index.mjs";
const CHROMIUM = process.env.CSR_CHROMIUM ?? "/usr/bin/chromium";
const KURZ = 15000;
let browserZusage = null;
let httpServer = null;

/** Static server for the project folder (files inside it only). */
async function seiteStarten() {
  const http = await import("node:http");
  const { extname, sep } = await import("node:path");
  const typen = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript",
    ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml" };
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

/** A fresh page with short-message helpers; page errors and dialogs count as failures. */
async function neueSeite() {
  assert.ok(existsSync(join(PROJEKT, "index.html")), "index.html fehlt im Projektordner");
  const { b, url } = await browser();
  const ctx = await b.newContext({ acceptDownloads: true });
  const page = await ctx.newPage();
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
    page, el,
    async wert(sel) { return (await el(sel)).inputValue(); },
    async text(sel) { return ((await (await el(sel)).textContent()) || "").trim(); },
    async setze(sel, v) { await (await el(sel)).fill(v); },
    async klick(sel) { await (await el(sel)).click(); },
    async zerlegen(befehl) {
      await s.setze("#befehl-eingabe", befehl); await s.klick("#zerlegen");
      try { await page.waitForFunction(() => document.querySelector("#feld-CN")?.value || document.querySelector("#fehler")?.textContent.trim(), null, { timeout: KURZ }); }
      catch { assert.fail("nach „Zerlegen“ ist #feld-CN leer und #fehler zeigt nichts"); }
    },
    async modusGewaehlt() { return page.$eval("input[name=modus]:checked", (r) => r.value).catch(() => ""); },
    async erzeugen() {
      await page.evaluate(() => { const e = document.querySelector("#ergebnis"); if (e) { if ("value" in e) e.value = ""; else e.textContent = ""; } });
      await s.klick("#erzeugen");
      try {
        await page.waitForFunction(() => {
          const e = document.querySelector("#ergebnis"), f = document.querySelector("#fehler");
          return /BEGIN CERTIFICATE REQUEST/.test(e ? (e.value ?? "") + e.textContent : "") || (f && f.textContent.trim());
        }, null, { timeout: KURZ });
      } catch { assert.fail("nach „Erzeugen“ steht kein CSR in #ergebnis und kein Text in #fehler"); }
      const f = await s.text("#fehler");
      assert.equal(f, "", `„Erzeugen“ meldet einen Fehler: ${f}`);
    },
    async download(sel) {
      const l = await el(sel);
      let d;
      try { [d] = await Promise.all([page.waitForEvent("download", { timeout: KURZ }), l.click()]); }
      catch { assert.fail(`Klick auf ${sel} startet keinen Download`); }
      return { name: d.suggestedFilename(), text: readFileSync(await d.path(), "utf8") };
    },
    async sanZeilen() {
      return page.$$eval(".san", (zs) => zs.map((z) => ({ type: z.querySelector(".san-typ")?.value, value: z.querySelector(".san-wert")?.value })));
    },
    async fertig() {
      assert.deepEqual(fehler, [], "JavaScript-Fehler oder Dialoge auf der Seite");
      await ctx.close();
    },
  };
  return s;
}

test("Oberfläche: Zerlegen füllt Felder, SAN-Zeilen, Schlüsseltyp und Modus", async () => {
  const s = await neueSeite();
  await s.zerlegen(B_RSA);
  assert.equal(await s.text("#fehler"), "", "#fehler bleibt bei gültigem Befehl leer");
  for (const f of ["C", "ST", "L", "O", "CN", "emailAddress"]) assert.equal(await s.wert(`#feld-${f}`), S_RSA[f], `#feld-${f}`);
  assert.equal(await s.wert("#feld-OU"), "IT", "#feld-OU");
  assert.deepEqual(await s.sanZeilen(), SAN_RSA, "SAN-Zeilen (.san)");
  assert.equal(await s.wert("#schluessel-typ"), "RSA-2048", "#schluessel-typ");
  assert.equal(await s.modusGewaehlt(), "neu", "input[name=modus] neu ausgewählt");
  await s.zerlegen(B_P384);
  assert.equal(await s.wert("#feld-ST"), "", "Felder des vorigen Befehls werden geleert");
  assert.equal(await s.wert("#feld-OU"), "Entwicklung, Prüfung", "#feld-OU mit zwei OU");
  assert.equal((await s.sanZeilen()).length, 0, "SAN-Liste wird ersetzt");
  assert.equal(await s.wert("#schluessel-typ"), "EC-P-384", "#schluessel-typ bei EC P-384");
  await s.fertig();
});

test("Oberfläche: bearbeiten, SAN hinzufügen/entfernen, CSR und Schlüssel herunterladen -- openssl prüft", async () => {
  const s = await neueSeite();
  await s.zerlegen(B_RSA);
  await s.setze("#feld-CN", `neu.${Z}.test`);
  await s.setze("#feld-ST", "");
  await s.setze("#feld-OU", "IT, Web");
  await (await s.el(".san:nth-child(2) .san-entfernen")).click();            // drops ${Z}.test
  await s.klick("#san-hinzufuegen");
  const zeilen = s.page.locator(".san");
  assert.equal(await zeilen.count(), 4, "nach Entfernen und Hinzufügen 4 SAN-Zeilen");
  await zeilen.nth(3).locator(".san-typ").selectOption("dns");
  await zeilen.nth(3).locator(".san-wert").fill(`api.${Z}.test`);
  await s.erzeugen();
  const csr = await s.download("#download-csr");
  const key = await s.download("#download-key");
  assert.equal(csr.name, `${Z}.csr`, "Dateiname des CSR aus -out");
  assert.equal(key.name, `${Z}.key`, "Dateiname des Schlüssels aus -keyout");
  const o = opensslSieht(csr.text);
  assert.deepEqual(o.subject, alsListe({ ...S_RSA, ST: "", OU: ["IT", "Web"], CN: `neu.${Z}.test` }), "Subjekt nach dem Bearbeiten");
  assert.equal(o.san, `DNS:www.${Z}.test, IP Address:192.0.2.${IP}, email:hostmaster@${Z}.test, DNS:api.${Z}.test`, "SANs nach dem Bearbeiten");
  assert.match(o.text, /Public-Key: \(2048 bit\)/, "RSA 2048 wie im Befehl");
  assert.match(key.text, /^-----BEGIN PRIVATE KEY-----/, "Schlüssel als PKCS#8");
  assert.equal(ossl(["pkey", "-in", datei("ui-rsa.key", key.text), "-pubout"]).trim(), o.pub, "Schlüssel gehört zum CSR");
  const ergebnis = await s.page.$eval("#ergebnis", (e) => (e.value || e.textContent).trim());
  assert.equal(ergebnis.replace(/\s+/g, ""), csr.text.trim().replace(/\s+/g, ""), "#ergebnis zeigt denselben CSR wie der Download");
  await s.fertig();
});

test("Oberfläche: EC-Befehl mehrzeilig -- CSR mit P-384, Typ änderbar", async () => {
  const s = await neueSeite();
  await s.zerlegen(B_EC);
  assert.equal(await s.wert("#schluessel-typ"), "EC-P-256", "#schluessel-typ bei prime256v1");
  await (await s.el("#schluessel-typ")).selectOption("EC-P-384");
  await s.erzeugen();
  const o = opensslSieht((await s.download("#download-csr")).text);
  assert.match(o.text, /secp384r1|P-384/, "geänderter Typ EC P-384 wird verwendet");
  assert.deepEqual(o.subject, ORAKEL.ec.subject, "Subjekt mit Umlauten wie beim openssl-Befehl");
  await s.fertig();
});

test("Oberfläche: Befehl mit -key -- vorhandenen Schlüssel einfügen, CSR damit signiert", async () => {
  const s = await neueSeite();
  await s.zerlegen(B_KEY);
  assert.equal(await s.modusGewaehlt(), "vorhanden", "input[name=modus] vorhanden bei -key");
  const bestand = readFileSync(join(TMP, "bestand.key"), "utf8");
  await s.setze("#schluessel-eingabe", bestand);
  await s.erzeugen();
  assert.match(await s.text("#schluessel-status"), /RSA.*2048/i, "#schluessel-status nennt den geladenen Schlüssel");
  const o = opensslSieht((await s.download("#download-csr")).text);
  assert.equal(o.pub, ossl(["pkey", "-in", join(TMP, "bestand.key"), "-pubout"]).trim(), "CSR trägt den öffentlichen Teil des eingefügten Schlüssels");
  assert.deepEqual(o.subject, alsListe(S_KEY), "Subjekt");
  await s.setze("#schluessel-eingabe", "kein schlüssel");
  await s.klick("#erzeugen");
  try {
    await s.page.waitForFunction(() => /ungültig/i.test((document.querySelector("#schluessel-status")?.textContent || "") + (document.querySelector("#fehler")?.textContent || "")), null, { timeout: KURZ });
  } catch { assert.fail("bei unlesbarem Schlüssel steht kein Text mit „ungültig“ in #schluessel-status oder #fehler"); }
  await s.fertig();
});

test("Oberfläche: kaputter Befehl zeigt eine Meldung in #fehler", async () => {
  const s = await neueSeite();
  await s.setze("#befehl-eingabe", `openssl req -new -config x.cnf -subj "/CN=a"`);
  await s.klick("#zerlegen");
  try { await s.page.waitForFunction(() => /-config/.test(document.querySelector("#fehler")?.textContent || ""), null, { timeout: KURZ }); }
  catch { assert.fail("#fehler nennt die unbekannte Option -config nicht"); }
  await s.fertig();
});
