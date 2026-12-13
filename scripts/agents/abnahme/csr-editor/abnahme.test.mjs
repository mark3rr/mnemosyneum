// =============================================================================
// abnahme.test.mjs -- acceptance tests for the CSR editor (from the client)
// -----------------------------------------------------------------------------
// Written outside the agent; the agent may read it but never change it.
// lokal.sh and the agent's finish check run this copy from a root-owned folder:
//   node --experimental-global-webcrypto --test <this file>    (cwd = project)
// Contract: VERTRAG.md next to this file. Fixtures are made with openssl at
// test time, and everything csr.js produces is checked with openssl again --
// the test never trusts csr.js to judge its own output.
// Node 18 compatible (no import.meta.dirname, no test.mock). The "Oberfläche" tests
// need playwright-core and Chromium (paths in section 5; CSR_PLAYWRIGHT/CSR_CHROMIUM override).
// =============================================================================
import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, writeFileSync, readFileSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const PROJEKT = resolve(process.env.CSR_PROJEKT || process.cwd());
const TMP = mkdtempSync(join(tmpdir(), "csr-abnahme-"));

assert.ok(globalThis.crypto && globalThis.crypto.subtle,
  "globalThis.crypto fehlt -- mit node --experimental-global-webcrypto starten");

const csr = await import(pathToFileURL(join(PROJEKT, "csr.js")).href);

// --- openssl helpers ----------------------------------------------------------
function ossl(args, input) {
  return execFileSync("openssl", args, { input, cwd: TMP, stdio: ["pipe", "pipe", "pipe"] }).toString();
}
function datei(name, inhalt) { const p = join(TMP, name); writeFileSync(p, inhalt); return p; }
function machCsr(name, keyArgs, subj, exts = []) {
  const args = ["req", "-new", "-nodes", ...keyArgs, "-keyout", `${name}.key`, "-out", `${name}.csr`,
    "-subj", subj, "-utf8"];
  for (const e of exts) args.push("-addext", e);
  ossl(args);
  return { csr: readFileSync(join(TMP, `${name}.csr`), "utf8"), key: readFileSync(join(TMP, `${name}.key`), "utf8") };
}
/** openssl's own view of a CSR: verify, subject (RFC 2253, UTF-8), SAN text, public key PEM. */
function opensslSieht(pem) {
  const p = datei("pruef-" + Math.random().toString(36).slice(2) + ".csr", pem);
  ossl(["req", "-in", p, "-noout", "-verify"]);            // throws if the signature is bad
  const subject = ossl(["req", "-in", p, "-noout", "-subject", "-nameopt", "RFC2253,-esc_msb,utf8"]).trim().replace(/^subject=/, "");
  const text = ossl(["req", "-in", p, "-noout", "-text"]);
  const san = (text.match(/Subject Alternative Name:[^\n]*\n\s*([^\n]+)/) || [, ""])[1].trim();
  const pub = ossl(["req", "-in", p, "-noout", "-pubkey"]).trim();
  return { subject, san, pub, text };
}

// Random per run, so fixed answers cannot pass (run 6 returned hard-coded sample data).
const Z = "t" + Math.random().toString(36).slice(2, 8);
const IP = 1 + Math.floor(Math.random() * 250);

const RSA = machCsr("rsa", ["-newkey", "rsa:2048"],
  `/C=DE/ST=Sachsen/L=Dresden/O=Testfirma ${Z} GmbH/OU=IT/OU=Web/CN=www.${Z}.test/emailAddress=admin@${Z}.test`,
  [`subjectAltName=DNS:www.${Z}.test,DNS:${Z}.test,IP:192.0.2.${IP},email:hostmaster@${Z}.test`]);
const EC = machCsr("ec", ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256"],
  `/C=DE/O=Müller & Söhne ${Z}/CN=mail.${Z}.test`,
  [`subjectAltName=DNS:mail.${Z}.test`, "keyUsage=digitalSignature"]);
const NUR_CN = machCsr("cn", ["-newkey", "rsa:2048"], `/CN=nur-cn.${Z}.test`);
const EC384 = machCsr("ec384", ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-384"], `/CN=p384.${Z}.test`);

/** The same PEM with one byte of the signature changed (the last byte of the DER). */
function manipuliert(pem) {
  const b64 = pem.replace(/-----[^-]+-----/g, "").replace(/\s+/g, "");
  const der = Buffer.from(b64, "base64");
  der[der.length - 1] ^= 0x01;
  return "-----BEGIN CERTIFICATE REQUEST-----\n" + der.toString("base64").match(/.{1,64}/g).join("\n") +
    "\n-----END CERTIFICATE REQUEST-----\n";
}

// --- 1. Reading ---------------------------------------------------------------------
test("parseCsr: RSA mit allen Feldern und SANs", async () => {
  const i = await csr.parseCsr(RSA.csr);
  assert.deepEqual(i.subject, { C: "DE", ST: "Sachsen", L: "Dresden", O: `Testfirma ${Z} GmbH`, OU: ["IT", "Web"],
    CN: `www.${Z}.test`, emailAddress: `admin@${Z}.test` });
  assert.deepEqual(i.sans, [
    { type: "dns", value: `www.${Z}.test` }, { type: "dns", value: `${Z}.test` },
    { type: "ip", value: `192.0.2.${IP}` }, { type: "email", value: `hostmaster@${Z}.test` }]);
  assert.deepEqual(i.publicKey, { type: "RSA", bits: 2048 });
  assert.equal(i.signatureValid, true);
  assert.match(i.signatureAlgorithm, /sha-?256|1\.2\.840\.113549\.1\.1\.11/i,
    `signatureAlgorithm „${i.signatureAlgorithm}“: Name oder OID aus req.signatureAlgorithm.algorithmId, nie "unknown"`);
  assert.ok(!i.extensions.includes("2.5.29.17"), "subjectAltName gehört in sans, nicht in extensions");
});

test("parseCsr: EC P-256 mit Umlauten und keyUsage", async () => {
  const i = await csr.parseCsr(EC.csr);
  assert.equal(i.subject.O, `Müller & Söhne ${Z}`);
  assert.equal(i.subject.CN, `mail.${Z}.test`);
  assert.equal(i.subject.C, "DE");
  assert.deepEqual(i.subject.OU, []);
  assert.deepEqual(i.publicKey, { type: "EC", curve: "P-256" });
  assert.deepEqual(i.sans, [{ type: "dns", value: `mail.${Z}.test` }]);
  assert.ok(i.extensions.includes("2.5.29.15"), "keyUsage (2.5.29.15) fehlt in extensions");
  assert.equal(i.signatureValid, true);
  assert.match(i.signatureAlgorithm, /sha-?256|1\.2\.840\.10045\.4\.3\.2/i,
    `signatureAlgorithm „${i.signatureAlgorithm}“ bei EC (ecdsa-with-SHA256 = 1.2.840.10045.4.3.2)`);
});

test("parseCsr: EC P-384", async () => {
  const i = await csr.parseCsr(EC384.csr);
  assert.deepEqual(i.publicKey, { type: "EC", curve: "P-384" });
  assert.equal(i.signatureValid, true);
});

test("parseCsr: nur CN -- leere Felder sind leer, keine SANs", async () => {
  const i = await csr.parseCsr(NUR_CN.csr);
  assert.deepEqual(i.subject, { C: "", ST: "", L: "", O: "", OU: [], CN: `nur-cn.${Z}.test`, emailAddress: "" });
  assert.deepEqual(i.sans, []);
  assert.deepEqual(i.extensions, []);
});

test("parseCsr: manipulierte Signatur wird erkannt", async () => {
  const i = await csr.parseCsr(manipuliert(RSA.csr));
  assert.equal(i.signatureValid, false);
  assert.equal(i.subject.CN, `www.${Z}.test`, "die Felder werden trotzdem gelesen");
});

test("parseCsr: kaputtes PEM und falscher Typ werfen einen Fehler", async () => {
  await assert.rejects(() => csr.parseCsr("kein pem"));
  await assert.rejects(() => csr.parseCsr("-----BEGIN CERTIFICATE REQUEST-----\nAAAA\n-----END CERTIFICATE REQUEST-----\n"));
  await assert.rejects(() => csr.parseCsr(RSA.key), "ein privater Schlüssel ist kein CSR");
});

// --- 2. Creating with a new key (mode A) ---------------------------------------------
const NEU = {
  subject: { C: "DE", ST: "", L: "Leipzig", O: "Neue Firma & Co", OU: [], CN: "neu.example.test", emailAddress: "" },
  sans: [{ type: "dns", value: "neu.example.test" }, { type: "ip", value: "198.51.100.7" },
    { type: "email", value: "pki@example.test" }],
};

for (const spec of [{ type: "RSA", bits: 2048 }, { type: "EC", curve: "P-256" }, { type: "EC", curve: "P-384" }]) {
  test(`Modus A: neuer Schlüssel ${spec.type} ${spec.bits || spec.curve} -- openssl prüft CSR und Schlüssel`, async () => {
    const paar = await csr.generateKeyPair(spec);
    const pem = await csr.createCsr(NEU, paar);
    assert.match(pem, /^-----BEGIN CERTIFICATE REQUEST-----/);
    const o = opensslSieht(pem);
    assert.equal(o.subject, "CN=neu.example.test,O=Neue Firma & Co,L=Leipzig,C=DE", "leeres ST darf nicht im CSR stehen");
    assert.equal(o.san, "DNS:neu.example.test, IP Address:198.51.100.7, email:pki@example.test");
    assert.match(o.text, /sha256/i, "Signatur mit SHA-256");
    const key = await csr.exportPrivateKeyPem(paar.privateKey);
    assert.match(key, /^-----BEGIN PRIVATE KEY-----/);
    const kp = datei("neu.key", key);
    ossl(["pkey", "-in", kp, "-noout", "-check"].filter((a) => spec.type === "RSA" || a !== "-check"));
    const pubAusKey = ossl(["pkey", "-in", kp, "-pubout"]).trim();
    assert.equal(pubAusKey, o.pub, "der exportierte Schlüssel gehört zum CSR");
    const wieder = await csr.parseCsr(pem);
    assert.equal(wieder.signatureValid, true);
    assert.deepEqual(wieder.publicKey, spec);
  });
}

test("Modus A: Rundreise -- lesen, unverändert neu erzeugen, wieder lesen", async () => {
  const i = await csr.parseCsr(RSA.csr);
  const pem = await csr.createCsr({ subject: i.subject, sans: i.sans }, await csr.generateKeyPair({ type: "RSA", bits: 2048 }));
  const j = await csr.parseCsr(pem);
  assert.deepEqual(j.subject, i.subject);
  assert.deepEqual(j.sans, i.sans);
});

test("Modus A: Umlaute bleiben erhalten (openssl liest sie)", async () => {
  const daten = { subject: { ...NEU.subject, O: "Bäckerei Größe", L: "Görlitz" }, sans: [] };
  const pem = await csr.createCsr(daten, await csr.generateKeyPair({ type: "EC", curve: "P-256" }));
  const o = opensslSieht(pem);
  assert.equal(o.subject, "CN=neu.example.test,O=Bäckerei Größe,L=Görlitz,C=DE");
  assert.equal(o.san, "", "ohne SANs keine subjectAltName-Erweiterung");
});

// --- 3. Existing key (mode B) -----------------------------------------------------
test("Modus B: vorhandener RSA-Schlüssel passt, CSR damit neu signiert", async () => {
  const paar = await csr.importPrivateKey(RSA.key);
  assert.equal(await csr.keyMatchesCsr(paar, RSA.csr), true);
  const daten = { subject: { ...NEU.subject, CN: "geaendert.example.test" }, sans: [{ type: "dns", value: "geaendert.example.test" }] };
  const pem = await csr.createCsr(daten, paar);
  const o = opensslSieht(pem);
  assert.equal(o.pub, opensslSieht(RSA.csr).pub, "derselbe öffentliche Schlüssel wie im Original");
  assert.match(o.subject, /^CN=geaendert\.example\.test,/);
});

test("Modus B: vorhandener EC-Schlüssel passt", async () => {
  const paar = await csr.importPrivateKey(EC.key);
  assert.equal(await csr.keyMatchesCsr(paar, EC.csr), true);
  const o = opensslSieht(await csr.createCsr({ subject: NEU.subject, sans: [] }, paar));
  assert.equal(o.pub, opensslSieht(EC.csr).pub);
});

test("Modus B: falscher Schlüssel wird erkannt", async () => {
  assert.equal(await csr.keyMatchesCsr(await csr.importPrivateKey(EC.key), RSA.csr), false);
  assert.equal(await csr.keyMatchesCsr(await csr.importPrivateKey(NUR_CN.key), RSA.csr), false);
  await assert.rejects(() => csr.importPrivateKey(RSA.csr), "ein CSR ist kein Schlüssel");
});

// --- 4. The page (only the basics) ---------------------------------------------------
test("Webseite: index.html, ui.js, relative Skripte, kein CDN", () => {
  for (const f of ["index.html", "ui.js", "csr.js"]) assert.ok(existsSync(join(PROJEKT, f)), `${f} fehlt`);
  const html = readFileSync(join(PROJEKT, "index.html"), "utf8");
  assert.match(html, /<textarea/i, "Textfeld für den CSR fehlt");
  assert.match(html, /<script[^>]+type=["']module["'][^>]*src=["']\.?\/?ui\.js["']/i, "ui.js als Modul mit relativem Pfad");
  assert.doesNotMatch(html, /(src|href)=["']https?:/i, "keine externen Skripte oder Styles");
  const ui = readFileSync(join(PROJEKT, "ui.js"), "utf8");
  assert.match(ui, /from\s+["']\.\/csr\.js["']/, "ui.js importiert ./csr.js");
});

// --- 5. The page in a real browser (VERTRAG.md, section "Oberfläche") ------------------
// Run 9 (2026-12-13) passed everything above with a 27-line page that only read CSRs.
// These tests click through index.html in headless Chromium, served from the project
// folder on 127.0.0.1, and check every downloaded file with openssl.
// Server: playwright-core 1.61 (last release for Node 18) at the path below, root-owned.
const PW_MODUL = process.env.CSR_PLAYWRIGHT || "/opt/mnemosyneum-node/node_modules/playwright-core/index.mjs";
const CHROMIUM = process.env.CSR_CHROMIUM ?? "/usr/bin/chromium";
let browserZusage = null;
let httpServer = null;

/** Static server for the project folder (only files inside it, no listing). */
async function seiteStarten() {
  const http = await import("node:http");
  const { extname, sep } = await import("node:path");
  const typen = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript",
    ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png" };
  httpServer = http.createServer((req, res) => {
    const pfad = decodeURIComponent(new URL(req.url, "http://x").pathname);
    const datei = resolve(PROJEKT, "." + (pfad.endsWith("/") ? pfad + "index.html" : pfad));
    if (!datei.startsWith(PROJEKT + sep) || !existsSync(datei)) { res.writeHead(404); return res.end(); }
    try { res.writeHead(200, { "content-type": typen[extname(datei)] || "application/octet-stream" }); res.end(readFileSync(datei)); }
    catch { res.writeHead(404); res.end(); }
  });
  await new Promise((ok) => httpServer.listen(0, "127.0.0.1", ok));
  return `http://127.0.0.1:${httpServer.address().port}/`;
}

/** Browser and server once for all page tests; a missing Playwright fails, never skips. */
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

const KURZ = 15000;   // ms per wait: RSA 4096 is not used, RSA 2048 takes well under a second

/** A fresh page; page errors and dialogs are collected, the element helpers give short messages. */
async function neueSeite() {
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
    page, fehler, el,
    async wert(sel) { return (await el(sel)).inputValue(); },
    async text(sel) { return ((await (await el(sel)).textContent()) || "").trim(); },
    async setze(sel, v) { await (await el(sel)).fill(v); },
    async klick(sel) { await (await el(sel)).click(); },
    async aufteilen(pem) {
      await s.setze("#csr-eingabe", pem); await s.klick("#aufteilen");
      try { await page.waitForFunction(() => document.querySelector("#feld-CN")?.value || document.querySelector("#fehler")?.textContent.trim(), null, { timeout: KURZ }); }
      catch { assert.fail("nach „Aufteilen“ ist #feld-CN leer und #fehler zeigt nichts"); }
    },
    async modus(wert) {
      const r = page.locator(`input[name=modus][value=${wert}]`);
      assert.ok(await r.count() > 0, `Auswahl input[name=modus][value=${wert}] fehlt`);
      await r.first().check();
    },
    async erzeugen() {
      await s.page.evaluate(() => { const e = document.querySelector("#ergebnis"); if (e) { if ("value" in e) e.value = ""; else e.textContent = ""; } });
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
    /** Clicks a download element and returns the downloaded text. */
    async download(sel) {
      const l = await el(sel);
      let d;
      try { [d] = await Promise.all([page.waitForEvent("download", { timeout: KURZ }), l.click()]); }
      catch { assert.fail(`Klick auf ${sel} startet keinen Download`); }
      return readFileSync(await d.path(), "utf8");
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

test("Oberfläche: Aufteilen füllt alle Felder, die SAN-Liste und die Infos", async () => {
  const s = await neueSeite();
  await s.aufteilen(RSA.csr);
  assert.equal(await s.text("#fehler"), "", "bei einem gültigen CSR bleibt #fehler leer");
  const soll = { C: "DE", ST: "Sachsen", L: "Dresden", O: `Testfirma ${Z} GmbH`, CN: `www.${Z}.test`, emailAddress: `admin@${Z}.test` };
  for (const [f, v] of Object.entries(soll)) assert.equal(await s.wert(`#feld-${f}`), v, `#feld-${f}`);
  assert.equal(await s.wert("#feld-OU"), "IT, Web", "#feld-OU: mehrere OU mit Komma und Leerzeichen");
  assert.deepEqual(await s.sanZeilen(), [
    { type: "dns", value: `www.${Z}.test` }, { type: "dns", value: `${Z}.test` },
    { type: "ip", value: `192.0.2.${IP}` }, { type: "email", value: `hostmaster@${Z}.test` }], "SAN-Zeilen (.san)");
  assert.match(await s.text("#info-signatur"), /^gültig/i, "#info-signatur");
  assert.match(await s.text("#info-schluessel"), /RSA.*2048/, "#info-schluessel");
  const alg = await s.text("#info-algorithmus");
  assert.match(alg, /sha-?256|1\.2\.840\.113549\.1\.1\.11/i, `#info-algorithmus zeigt „${alg}“`);
  await s.aufteilen(manipuliert(RSA.csr));
  assert.match(await s.text("#info-signatur"), /ungültig/i, "#info-signatur bei manipulierter Signatur");
  await s.aufteilen(EC.csr);
  assert.match(await s.text("#info-schluessel"), /EC.*P-256/, "#info-schluessel bei EC");
  assert.equal(await s.wert("#feld-ST"), "", "Felder des vorigen CSR werden geleert");
  assert.equal((await s.sanZeilen()).length, 1, "SAN-Liste wird ersetzt, nicht angehängt");
  await s.fertig();
});

test("Oberfläche: kaputtes PEM zeigt eine Meldung in #fehler", async () => {
  const s = await neueSeite();
  await s.setze("#csr-eingabe", "kein CSR"); await s.klick("#aufteilen");
  try { await s.page.waitForFunction(() => document.querySelector("#fehler")?.textContent.trim(), null, { timeout: KURZ }); }
  catch { assert.fail("#fehler bleibt bei kaputtem PEM leer"); }
  await s.fertig();
});

test("Oberfläche: bearbeiten, SAN hinzufügen/entfernen, Modus A EC P-256 -- Downloads mit openssl geprüft", async () => {
  const s = await neueSeite();
  await s.aufteilen(RSA.csr);
  await s.setze("#feld-CN", `neu.${Z}.test`);
  await s.setze("#feld-ST", "");
  await s.setze("#feld-OU", "Web");
  await (await s.el(".san:nth-child(2) .san-entfernen")).click();          // drops ${Z}.test
  await s.klick("#san-hinzufuegen");
  const zeilen = s.page.locator(".san");
  assert.equal(await zeilen.count(), 4, "nach Entfernen und Hinzufügen 4 SAN-Zeilen");
  await zeilen.nth(3).locator(".san-typ").selectOption("dns");
  await zeilen.nth(3).locator(".san-wert").fill(`api.${Z}.test`);
  await s.modus("neu");
  await (await s.el("#schluessel-typ")).selectOption("EC-P-256");
  await s.erzeugen();
  const pem = await s.download("#download-csr");
  const key = await s.download("#download-key");
  const o = opensslSieht(pem);
  assert.equal(o.subject, `emailAddress=admin@${Z}.test,CN=neu.${Z}.test,OU=Web,O=Testfirma ${Z} GmbH,L=Dresden,C=DE`);
  assert.equal(o.san, `DNS:www.${Z}.test, IP Address:192.0.2.${IP}, email:hostmaster@${Z}.test, DNS:api.${Z}.test`);
  assert.match(o.text, /prime256v1|P-256/, "EC P-256");
  assert.match(key, /^-----BEGIN PRIVATE KEY-----/, "Schlüssel-Download als PKCS#8");
  assert.equal(ossl(["pkey", "-in", datei("ui-a.key", key), "-pubout"]).trim(), o.pub, "der Schlüssel-Download gehört zum CSR-Download");
  await s.fertig();
});

test("Oberfläche: Modus A RSA 2048 -- Downloads mit openssl geprüft", async () => {
  const s = await neueSeite();
  await s.aufteilen(EC.csr);
  await s.modus("neu");
  await (await s.el("#schluessel-typ")).selectOption("RSA-2048");
  await s.erzeugen();
  const o = opensslSieht(await s.download("#download-csr"));
  assert.match(o.text, /Public-Key: \(2048 bit\)/, "RSA 2048");
  assert.equal(o.subject, `CN=mail.${Z}.test,O=Müller & Söhne ${Z},C=DE`);
  const key = await s.download("#download-key");
  assert.equal(ossl(["pkey", "-in", datei("ui-rsa.key", key), "-pubout"]).trim(), o.pub);
  await s.fertig();
});

test("Oberfläche: Modus B mit passendem Schlüssel -- neu signiert, derselbe öffentliche Schlüssel", async () => {
  const s = await neueSeite();
  await s.aufteilen(EC.csr);
  await s.setze("#feld-O", `Neu ${Z}`);
  await s.modus("vorhanden");
  await s.setze("#schluessel-eingabe", EC.key);
  await s.erzeugen();
  const st = await s.text("#schluessel-status");
  assert.match(st, /passt/i, "#schluessel-status meldet, ob der Schlüssel passt");
  assert.doesNotMatch(st, /nicht/i, `#schluessel-status: „${st}“ bei passendem Schlüssel`);
  const o = opensslSieht(await s.download("#download-csr"));
  assert.equal(o.pub, opensslSieht(EC.csr).pub, "derselbe öffentliche Schlüssel wie im Original");
  assert.equal(o.subject, `CN=mail.${Z}.test,O=Neu ${Z},C=DE`);
  await s.fertig();
});

test("Oberfläche: Modus B mit falschem Schlüssel -- #schluessel-status sagt „passt nicht“", async () => {
  const s = await neueSeite();
  await s.aufteilen(RSA.csr);
  await s.modus("vorhanden");
  await s.setze("#schluessel-eingabe", EC.key);
  await s.klick("#erzeugen");
  try { await s.page.waitForFunction(() => /passt nicht/i.test(document.querySelector("#schluessel-status")?.textContent || ""), null, { timeout: KURZ }); }
  catch { assert.fail(`#schluessel-status zeigt „${await s.text("#schluessel-status")}“ statt „passt nicht“`); }
  await s.fertig();
});
