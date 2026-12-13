// =============================================================================
// beispiel-schreiben.mjs -- writing a CSR with the bundle, runnable
// -----------------------------------------------------------------------------
// Library documentation for the bundle next to it, not project code. Run:
//   node --experimental-global-webcrypto beispiel-schreiben.mjs > neu.csr 2> neu.key
//   openssl req -in neu.csr -noout -verify -text
// Writes a CSR for CN=beispiel.test, O=Bäckerei, C=DE with DNS and IP SANs and
// an EC P-256 key; the key goes to stderr. Checked 2026-12-13 on Node 18.20.
// =============================================================================
import { pkijs, asn1js } from "./pkijs-asn1js.bundle.mjs";

// 1. Engine (as in beispiel-lesen.mjs)
pkijs.setEngine("app", new pkijs.CryptoEngine({ name: "app", crypto: globalThis.crypto }));
const subtle = globalThis.crypto.subtle;

// 2. Key pair -- extractable, so it can be exported later.
//    RSA: { name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" }
const paar = await subtle.generateKey({ name: "ECDSA", namedCurve: "P-256" }, true, ["sign", "verify"]);

const req = new pkijs.CertificationRequest();

// 3. Subject: EACH field in its own SET. Assigning typesAndValues directly makes
//    ONE multi-valued RDN ("CN=a+O=b"); the BER round trip keeps the structure.
//    C = PrintableString, emailAddress = IA5String, everything else Utf8String.
const feld = (oid, Typ, text) => new asn1js.Set({ value: [
  new pkijs.AttributeTypeAndValue({ type: oid, value: new Typ({ value: text }) }).toSchema()] });
const rdns = [
  feld("2.5.4.6", asn1js.PrintableString, "DE"),
  feld("2.5.4.10", asn1js.Utf8String, "Bäckerei"),
  feld("2.5.4.3", asn1js.Utf8String, "beispiel.test"),
];
const ber = new asn1js.Sequence({ value: rdns }).toBER(false);
req.subject = new pkijs.RelativeDistinguishedNames({ schema: asn1js.fromBER(ber).result });

// 4. Public key into the request
await req.subjectPublicKeyInfo.importKey(paar.publicKey);

// 5. subjectAltName as extensionRequest attribute (leave it out when there are no SANs)
const namen = [
  new pkijs.GeneralName({ type: 2, value: "beispiel.test" }),                       // DNS
  new pkijs.GeneralName({ type: 7, value: new asn1js.OctetString({                  // IP: 4 bytes
    valueHex: Uint8Array.from("192.0.2.1".split(".").map(Number)).buffer }) }),
  // E-Mail: new pkijs.GeneralName({ type: 1, value: "a@beispiel.test" })
];
const san = new pkijs.Extension({ extnID: "2.5.29.17", critical: false,
  extnValue: new pkijs.GeneralNames({ names: namen }).toSchema().toBER(false) });
req.attributes = [new pkijs.Attribute({ type: "1.2.840.113549.1.9.14",
  values: [new pkijs.Extensions({ extensions: [san] }).toSchema()] })];

// 6. Sign with SHA-256 and encode
await req.sign(paar.privateKey, "SHA-256");
const der = req.toSchema().toBER(false);

// 7. DER -> PEM (CSR and private key as PKCS#8)
function pem(buf, label) {
  let s = ""; new Uint8Array(buf).forEach((b) => (s += String.fromCharCode(b)));
  return `-----BEGIN ${label}-----\n${btoa(s).match(/.{1,64}/g).join("\n")}\n-----END ${label}-----\n`;
}
process.stdout.write(pem(der, "CERTIFICATE REQUEST"));
process.stderr.write(pem(await subtle.exportKey("pkcs8", paar.privateKey), "PRIVATE KEY"));
