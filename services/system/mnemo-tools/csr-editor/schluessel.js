// =============================================================================
// schluessel.js - Functions to import private keys and check if they match CSRs
// -----------------------------------------------------------------------------
// Implements importPrivateKey and keyMatchesCsr as required for Modus B
// =============================================================================

import { pkijs, asn1js } from "./vendor/pkijs-asn1js.bundle.mjs";

/**
 * Import a private key from PKCS#8 PEM format
 * @param {string} pem - Private key in PKCS#8 PEM format
 * @returns {Promise<CryptoKeyPair>}
 */
export async function importPrivateKey(pem) {
  // Convert PEM to DER (ArrayBuffer)
  const pemLines = pem.trim().split('\n');
  if (pemLines.length < 3) {
    throw new Error("Invalid private key PEM");
  }
  
  // Extract base64 content
  const base64Content = pemLines.slice(1, -1).join('');
  const der = Uint8Array.from(atob(base64Content), c => c.charCodeAt(0)).buffer;
  
  // Parse the PrivateKeyInfo using PKI.js to get algorithm information
  const privateKeyInfo = new pkijs.PrivateKeyInfo({ schema: asn1js.fromBER(der).result });
  const algOid = privateKeyInfo.privateKeyAlgorithm.algorithmId;
  
  let alg;
  if (algOid === "1.2.840.113549.1.1.1") {
    // RSA
    alg = { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" };
  } else if (algOid === "1.2.840.10045.2.1") {
    // EC
    const kurve = privateKeyInfo.privateKeyAlgorithm.algorithmParams.valueBlock.toString();
    const kurven = { 
      "1.2.840.10045.3.1.7": "P-256", 
      "1.3.132.0.34": "P-384" 
    };
    if (!kurven[kurve]) {
      throw new Error(`EC curve ${kurve} is not supported`);
    }
    alg = { name: "ECDSA", namedCurve: kurven[kurve] };
  } else {
    throw new Error(`Key type ${algOid} is not supported`);
  }
  
  // Import the private key
  const subtle = globalThis.crypto.subtle;
  const privateKey = await subtle.importKey("pkcs8", der, alg, true, ["sign"]);
  
  // Derive the public key from the private key
  const jwk = await subtle.exportKey("jwk", privateKey);
  for (const k of ["d", "p", "q", "dp", "dq", "qi"]) delete jwk[k];
  jwk.key_ops = ["verify"];
  const publicKey = await subtle.importKey("jwk", jwk, alg, true, ["verify"]);
  
  return { privateKey, publicKey };
}

/**
 * Check if a key pair matches the public key in a CSR
 * @param {CryptoKeyPair} keyPair - The key pair to check
 * @param {string} csrPem - CSR in PEM format
 * @returns {Promise<boolean>}
 */
export async function keyMatchesCsr(keyPair, csrPem) {
  // Convert PEM to DER (ArrayBuffer)
  const pemLines = csrPem.trim().split('\n');
  if (pemLines.length < 3) {
    throw new Error("Invalid CSR PEM");
  }
  
  // Extract base64 content
  const base64Content = pemLines.slice(1, -1).join('');
  const der = Uint8Array.from(atob(base64Content), c => c.charCodeAt(0)).buffer;
  
  // Parse the CSR using PKI.js
  const asn1 = asn1js.fromBER(der);
  if (asn1.offset === -1) {
    throw new Error("Invalid DER data");
  }
  
  const csr = new pkijs.CertificationRequest({ schema: asn1.result });
  if (!csr) {
    throw new Error("Failed to parse CSR");
  }
  
  // Get the public key from the CSR
  const csrPublicKeyInfo = csr.subjectPublicKeyInfo;
  
  // Export both keys as SPKI (Subject Public Key Info)
  const csrPublicKeyDer = new Uint8Array(csrPublicKeyInfo.toSchema().toBER(false));
  const importedPublicKeyDer = new Uint8Array(await globalThis.crypto.subtle.exportKey("spki", keyPair.publicKey));
  
  // Compare the DER representations
  if (csrPublicKeyDer.length !== importedPublicKeyDer.length) {
    return false;
  }
  
  for (let i = 0; i < csrPublicKeyDer.length; i++) {
    if (csrPublicKeyDer[i] !== importedPublicKeyDer[i]) {
      return false;
    }
  }
  
  return true;
}
