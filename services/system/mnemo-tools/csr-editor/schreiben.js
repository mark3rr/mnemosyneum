// csr.js - CSR parsing and creation functions
// Uses PKI.js and WebCrypto only (no node:crypto, no window)

import { pkijs, asn1js } from "./vendor/pkijs-asn1js.bundle.mjs";

// Set up PKI.js to use WebCrypto
pkijs.setEngine("csr", new pkijs.CryptoEngine({ name: "csr", crypto: globalThis.crypto }));

/**
 * Parse a CSR PEM and return its information
 * @param {string} pem - CSR in PEM format
 * @returns {Promise<CsrInfo>}
 */
export async function parseCsr(pem) {
  // Convert PEM to DER (ArrayBuffer)
  const pemLines = pem.trim().split('\n');
  if (pemLines.length < 3) {
    throw new Error("Invalid CSR");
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

  // Extract subject information
  const subject = {
    C: "",
    ST: "",
    L: "",
    O: "",
    OU: [],
    CN: "",
    emailAddress: ""
  };

  // Process subject RDNs (Relative Distinguished Names)
  if (csr.subject && csr.subject.typesAndValues) {
    for (const tv of csr.subject.typesAndValues) {
      const oid = tv.type;
      let value = "";
      
      // Handle different string types appropriately
      if (tv.value instanceof asn1js.PrintableString) {
        value = tv.value.valueBlock.value;
      } else if (tv.value instanceof asn1js.Utf8String) {
        value = tv.value.valueBlock.value;
      } else if (tv.value instanceof asn1js.IA5String) {
        value = tv.value.valueBlock.value;
      } else if (tv.value instanceof asn1js.OctetString) {
        // For IP addresses, we need to decode the octet string
        const ipBytes = new Uint8Array(tv.value.valueBlock.valueHexView);
        if (ipBytes.length === 4) {
          value = `${ipBytes[0]}.${ipBytes[1]}.${ipBytes[2]}.${ipBytes[3]}`;
        }
      } else {
        // Fallback for other types
        if (tv.value.valueBlock && tv.value.valueBlock.value !== undefined) {
          value = tv.value.valueBlock.value;
        }
      }
      
      switch(oid) {
        case "2.5.4.6": subject.C = value; break;         // Country Name
        case "2.5.4.7": subject.L = value; break;        // Locality Name
        case "2.5.4.8": subject.ST = value; break;       // State or Province Name
        case "2.5.4.10": subject.O = value; break;      // Organization Name
        case "2.5.4.11":                                 // Organizational Unit Name
          if (!subject.OU) subject.OU = [];
          subject.OU.push(value);
          break;
        case "2.5.4.3": subject.CN = value; break;       // Common Name
        case "1.2.840.113549.1.9.1": subject.emailAddress = value; break;  // Email Address
      }
    }
  }

  // Ensure OU is always an array (even if empty)
  if (!Array.isArray(subject.OU)) {
    subject.OU = [];
  }

  // Extract SANs from extension request (attribute with OID 1.2.840.113549.1.9.14)
  const sans = [];
  
  if (csr.attributes && Array.isArray(csr.attributes)) {
    for (const attr of csr.attributes) {
      if (attr.type === "1.2.840.113549.1.9.14") { // extensionRequest
        // The value should be a sequence containing extensions
        if (attr.values && Array.isArray(attr.values)) {
          for (const value of attr.values) {
            // Parse the extensions
            const extensions = new pkijs.Extensions({ schema: value });
            
            if (extensions.extensions && Array.isArray(extensions.extensions)) {
              for (const ext of extensions.extensions) {
                if (ext.extnID === "2.5.29.17") { // subjectAltName
                  // Extract altNames from the extension
                  if (ext.parsedValue && ext.parsedValue.altNames) {
                    for (const name of ext.parsedValue.altNames) {
                      if (name.type === 1) { // email address
                        sans.push({ type: "email", value: name.value });
                      } else if (name.type === 2) { // DNS name
                        sans.push({ type: "dns", value: name.value });
                      } else if (name.type === 7) { // IP address
                        // Convert octet string to IP address
                        const ipBytes = new Uint8Array(name.value.valueBlock.valueHexView);
                        const ip = Array.from(ipBytes).join(".");
                        sans.push({ type: "ip", value: ip });
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    }
  }

  // Extract public key information
  const spki = csr.subjectPublicKeyInfo;
  let publicKey;
  
  if (spki.algorithm && spki.algorithm.algorithmId === "1.2.840.113549.1.1.1") { // RSA
    // Get RSA key size in bits
    const modulus = spki.parsedKey.modulus;
    const modulusBytes = new Uint8Array(modulus.valueBlock.valueHexView);
    // Remove leading zero bytes if present
    let start = 0;
    while (start < modulusBytes.length && modulusBytes[start] === 0) {
      start++;
    }
    const actualBytes = modulusBytes.slice(start);
    const bits = actualBytes.length * 8;
    
    publicKey = { type: "RSA", bits: bits };
  } else if (spki.algorithm && spki.algorithm.algorithmId === "1.2.840.10045.2.1") { // EC
    // Get EC curve from parameters
    const params = spki.algorithm.algorithmParams;
    let curve = "";
    
    if (params && params.valueBlock && params.valueBlock.toString) {
      const paramStr = params.valueBlock.toString();
      
      switch(paramStr) {
        case "1.2.840.10045.3.1.7": curve = "P-256"; break; // P-256
        case "1.3.132.0.34": curve = "P-384"; break; // P-384
        default: curve = paramStr;
      }
    }
    
    publicKey = { type: "EC", curve: curve };
  }

  // Check signature validity - use the correct method to verify
  const signatureValid = await csr.verify();

  // Extract signature algorithm
  let signatureAlgorithm = "";
  if (csr.signature && csr.signature.algorithm) {
    signatureAlgorithm = csr.signature.algorithm.algorithmId;
  }

  // Extract extensions (excluding subjectAltName)
  const extensions = [];
  
  if (csr.attributes && Array.isArray(csr.attributes)) {
    for (const attr of csr.attributes) {
      if (attr.type === "1.2.840.113549.1.9.14") { // extensionRequest
        if (attr.values && Array.isArray(attr.values)) {
          for (const value of attr.values) {
            const extensionsSchema = new pkijs.Extensions({ schema: value });
            
            if (extensionsSchema.extensions && Array.isArray(extensionsSchema.extensions)) {
              for (const ext of extensionsSchema.extensions) {
                // Skip subjectAltName (2.5.29.17)
                if (ext.extnID !== "2.5.29.17") {
                  extensions.push(ext.extnID);
                }
              }
            }
          }
        }
      }
    }
  }

  return {
    subject,
    sans,
    publicKey,
    signatureValid,
    signatureAlgorithm,
    extensions
  };
}

/**
 * Generate a key pair according to the specification
 * @param {Object} spec - Key generation specification
 * @returns {Promise<CryptoKeyPair>}
 */
export async function generateKeyPair(spec) {
  const subtle = globalThis.crypto.subtle;
  
  if (spec.type === "RSA") {
    // RSA key generation
    const rsaParams = {
      name: "RSASSA-PKCS1-v1_5",
      modulusLength: spec.bits,
      publicExponent: new Uint8Array([1, 0, 1]), // 65537
      hash: "SHA-256"
    };
    
    return await subtle.generateKey(rsaParams, true, ["sign", "verify"]);
  } else if (spec.type === "EC") {
    // EC key generation
    const ecParams = {
      name: "ECDSA",
      namedCurve: spec.curve
    };
    
    return await subtle.generateKey(ecParams, true, ["sign", "verify"]);
  }
  
  throw new Error("Unsupported key type");
}

/**
 * Create a CSR with the given data and key pair
 * @param {Object} daten - CSR data including subject and sans
 * @param {CryptoKeyPair} keyPair - Key pair to use for signing
 * @returns {Promise<string>} - CSR as PEM string
 */
export async function createCsr(daten, keyPair) {
  const req = new pkijs.CertificationRequest();
  
  // Build subject with each field in its own RDN set
  const rdns = [];
  
  // Helper to create a field with proper ASN.1 type
  const feld = (oid, Typ, text) => new asn1js.Set({ value: [
    new pkijs.AttributeTypeAndValue({ type: oid, value: new Typ({ value: text }) }).toSchema()] });
  
  // Add subject fields that are not empty
  if (daten.subject.C) {
    rdns.push(feld("2.5.4.6", asn1js.PrintableString, daten.subject.C));
  }
  if (daten.subject.ST) {
    rdns.push(feld("2.5.4.8", asn1js.Utf8String, daten.subject.ST));
  }
  if (daten.subject.L) {
    rdns.push(feld("2.5.4.7", asn1js.Utf8String, daten.subject.L));
  }
  if (daten.subject.O) {
    rdns.push(feld("2.5.4.10", asn1js.Utf8String, daten.subject.O));
  }
  
  // Add OU fields
  if (daten.subject.OU && Array.isArray(daten.subject.OU)) {
    for (const ou of daten.subject.OU) {
      if (ou) {
        rdns.push(feld("2.5.4.11", asn1js.Utf8String, ou));
      }
    }
  }
  
  if (daten.subject.CN) {
    rdns.push(feld("2.5.4.3", asn1js.Utf8String, daten.subject.CN));
  }
  
  if (daten.subject.emailAddress) {
    rdns.push(feld("1.2.840.113549.1.9.1", asn1js.IA5String, daten.subject.emailAddress));
  }
  
  // Convert to BER and assign to subject
  const ber = new asn1js.Sequence({ value: rdns }).toBER(false);
  req.subject = new pkijs.RelativeDistinguishedNames({ schema: asn1js.fromBER(ber).result });
  
  // Add public key
  await req.subjectPublicKeyInfo.importKey(keyPair.publicKey);
  
  // Add SANs if any exist
  if (daten.sans && daten.sans.length > 0) {
    const namen = [];
    
    for (const san of daten.sans) {
      if (san.type === "dns") {
        namen.push(new pkijs.GeneralName({ type: 2, value: san.value }));
      } else if (san.type === "ip") {
        // Convert IP address to octet string
        const ipBytes = Uint8Array.from(san.value.split(".").map(Number));
        namen.push(new pkijs.GeneralName({
          type: 7,
          value: new asn1js.OctetString({
            valueHex: ipBytes.buffer
          })
        }));
      } else if (san.type === "email") {
        namen.push(new pkijs.GeneralName({ type: 1, value: san.value }));
      }
    }
    
    const san = new pkijs.Extension({
      extnID: "2.5.29.17",
      critical: false,
      extnValue: new pkijs.GeneralNames({ names: namen }).toSchema().toBER(false)
    });
    
    req.attributes = [
      new pkijs.Attribute({
        type: "1.2.840.113549.1.9.14", // extensionRequest
        values: [new pkijs.Extensions({ extensions: [san] }).toSchema()]
      })
    ];
  }
  
  // Sign the CSR
  await req.sign(keyPair.privateKey, "SHA-256");
  
  // Convert to PEM
  const der = req.toSchema().toBER(false);
  return pem(der, "CERTIFICATE REQUEST");
}

/**
 * Export a private key as PKCS#8 PEM
 * @param {CryptoKey} privateKey - Private key to export
 * @returns {Promise<string>} - Private key as PEM string
 */
export async function exportPrivateKeyPem(privateKey) {
  const subtle = globalThis.crypto.subtle;
  const pkcs8Der = await subtle.exportKey("pkcs8", privateKey);
  return pem(pkcs8Der, "PRIVATE KEY");
}

// Helper function to convert DER to PEM
function pem(buf, label) {
  // Convert to Uint8Array if needed
  let uint8Array;
  if (buf instanceof ArrayBuffer) {
    uint8Array = new Uint8Array(buf);
  } else if (buf instanceof Uint8Array) {
    uint8Array = buf;
  } else {
    throw new Error("Invalid buffer type for pem function");
  }
  
  let s = "";
  uint8Array.forEach((b) => (s += String.fromCharCode(b)));
  return `-----BEGIN ${label}-----\n${btoa(s).match(/.{1,64}/g).join("\n")}\n-----END ${label}-----\n`;
}
