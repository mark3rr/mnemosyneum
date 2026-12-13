// =============================================================================
// beispiel-schluessel.mjs -- an existing private key: import, match, re-sign
// -----------------------------------------------------------------------------
// Library documentation for the bundle next to it, not project code. Run:
//   node --experimental-global-webcrypto beispiel-schluessel.mjs schluessel.pem antrag.csr > neu.csr
//   openssl req -in neu.csr -noout -verify
// Reads a PKCS#8 private key (BEGIN PRIVATE KEY, RSA or EC P-256/P-384), derives
// the public key, says on stderr whether it is the one in the CSR, and if so
// writes the CSR newly signed with SHA-256 to stdout. Checked 2026-12-13 on Node 18.20.
// =============================================================================
import { readFileSync } from "node:fs";   // only to read the files in this example
import { pkijs, asn1js } from "./pkijs-asn1js.bundle.mjs";

// 1. Engine (as in beispiel-lesen.mjs)
pkijs.setEngine("app", new pkijs.CryptoEngine({ name: "app", crypto: globalThis.crypto }));
const subtle = globalThis.crypto.subtle;

// 2. PEM -> DER (works for any label)
function der(pemText) {
  const b64 = pemText.replace(/-----(BEGIN|END) [A-Z ]+-----/g, "").replace(/\s+/g, "");
  return Uint8Array.from(atob(b64), (c) => c.charCodeAt(0)).buffer;
}
const [schluesselPfad, csrPfad] = process.argv.slice(2);
const schluesselDer = der(readFileSync(schluesselPfad, "utf8"));

// 3. Which algorithm? WebCrypto needs it for importKey, so read it from the PKCS#8 itself.
//    RSA: 1.2.840.113549.1.1.1; EC: 1.2.840.10045.2.1, the curve OID is in the parameters.
const info = new pkijs.PrivateKeyInfo({ schema: asn1js.fromBER(schluesselDer).result });
const algOid = info.privateKeyAlgorithm.algorithmId;
let alg;
if (algOid === "1.2.840.113549.1.1.1") {
  alg = { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" };
} else if (algOid === "1.2.840.10045.2.1") {
  const kurve = info.privateKeyAlgorithm.algorithmParams.valueBlock.toString();
  const kurven = { "1.2.840.10045.3.1.7": "P-256", "1.3.132.0.34": "P-384" };
  if (!kurven[kurve]) throw new Error(`Kurve ${kurve} wird nicht unterstützt`);
  alg = { name: "ECDSA", namedCurve: kurven[kurve] };
} else {
  throw new Error(`Schlüsseltyp ${algOid} wird nicht unterstützt`);
}

// 4. Import the private key (extractable, so it can be exported again).
const privateKey = await subtle.importKey("pkcs8", schluesselDer, alg, true, ["sign"]);

// 5. Derive the public key: export as JWK, drop the private parts, import as public.
//    (WebCrypto has no "public key from private key" call.)
const jwk = await subtle.exportKey("jwk", privateKey);
for (const k of ["d", "p", "q", "dp", "dq", "qi"]) delete jwk[k];
jwk.key_ops = ["verify"];
const publicKey = await subtle.importKey("jwk", jwk, alg, true, ["verify"]);
const keyPair = { privateKey, publicKey };

// 6. Does it match the CSR? Compare the DER of both SubjectPublicKeyInfo structures.
const csr = new pkijs.CertificationRequest({ schema: asn1js.fromBER(der(readFileSync(csrPfad, "utf8"))).result });
const ausCsr = new Uint8Array(csr.subjectPublicKeyInfo.toSchema().toBER(false));
const ausSchluessel = new Uint8Array(await subtle.exportKey("spki", keyPair.publicKey));
const passt = ausCsr.length === ausSchluessel.length && ausCsr.every((b, i) => b === ausSchluessel[i]);
process.stderr.write(`Schlüssel ${alg.name} ${alg.namedCurve || ""} passt zum CSR: ${passt}\n`);
if (!passt) process.exit(1);

// 7. Sign again with this key (SHA-256). Subject and attributes stay as they were;
//    for changed fields build the request as in beispiel-schreiben.mjs and use
//    keyPair.publicKey / keyPair.privateKey from here.
await csr.sign(keyPair.privateKey, "SHA-256");
let s = ""; new Uint8Array(csr.toSchema().toBER(false)).forEach((b) => (s += String.fromCharCode(b)));
process.stdout.write(`-----BEGIN CERTIFICATE REQUEST-----\n${btoa(s).match(/.{1,64}/g).join("\n")}\n-----END CERTIFICATE REQUEST-----\n`);
