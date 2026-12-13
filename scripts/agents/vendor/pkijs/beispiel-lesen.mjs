// =============================================================================
// beispiel-lesen.mjs -- every reading snippet of KURZBLATT.md, runnable
// -----------------------------------------------------------------------------
// Library documentation for the bundle next to it, not project code. Run:
//   node --experimental-global-webcrypto beispiel-lesen.mjs <file.csr>
// Checked 2026-12-12 on Node 18.20 against an openssl EC CSR with SANs.
// =============================================================================
import { readFileSync } from "node:fs";
import { pkijs, asn1js } from "./pkijs-asn1js.bundle.mjs";

// 1. Engine (once, at the top of the module)
pkijs.setEngine("app", new pkijs.CryptoEngine({ name: "app", crypto: globalThis.crypto }));

// 2. PEM -> DER (ArrayBuffer) -> object
function pemZuDer(pem) {
  const b64 = pem.replace(/-----[^-]+-----/g, "").replace(/\s+/g, "");
  return Uint8Array.from(atob(b64), (c) => c.charCodeAt(0)).buffer;
}
const asn1 = asn1js.fromBER(pemZuDer(readFileSync(process.argv[2], "utf8")));
if (asn1.offset === -1) throw new Error("kein DER");
const req = new pkijs.CertificationRequest({ schema: asn1.result });

// 3. Name fields: one entry per field, .type is the OID string, the text in .value.valueBlock.value
for (const tv of req.subject.typesAndValues) console.log("Feld", tv.type, JSON.stringify(tv.value.valueBlock.value));

// 4. Extensions live in the attribute 1.2.840.113549.1.9.14 (extensionRequest)
for (const at of req.attributes || []) {
  if (at.type !== "1.2.840.113549.1.9.14") continue;
  const exts = new pkijs.Extensions({ schema: at.values[0] }).extensions;
  for (const e of exts) {
    console.log("Erweiterung", e.extnID);
    if (e.extnID === "2.5.29.17") {             // subjectAltName
      for (const n of e.parsedValue.altNames) {   // type 1 email, 2 DNS, 7 IP (bytes)
        const wert = n.type === 7 ? Array.from(new Uint8Array(n.value.valueBlock.valueHexView)).join(".") : n.value;
        console.log("  Name", n.type, wert);
      }
    }
  }
}

// 5. Public key: algorithm OID, for EC the curve OID in algorithmParams
const spki = req.subjectPublicKeyInfo;
console.log("Algorithmus", spki.algorithm.algorithmId);         // 1.2.840.113549.1.1.1 RSA, 1.2.840.10045.2.1 EC
if (spki.algorithm.algorithmId === "1.2.840.10045.2.1")
  console.log("Kurve", spki.algorithm.algorithmParams.valueBlock.toString()); // 1.2.840.10045.3.1.7 P-256, 1.3.132.0.34 P-384

// 6. Signature check (needs the engine from 1.)
console.log("Signatur gültig", await req.verify());
