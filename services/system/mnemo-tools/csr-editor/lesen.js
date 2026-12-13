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
  
  if (spki.algorithm.algorithmId === "1.2.840.113549.1.1.1") { // RSA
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
  } else if (spki.algorithm.algorithmId === "1.2.840.10045.2.1") { // EC
    // Get curve information from algorithmParams
    const curveOid = spki.algorithm.algorithmParams.valueBlock.toString();
    
    let curve;
    switch(curveOid) {
      case "1.2.840.10045.3.1.7": curve = "P-256"; break; // secp256r1
      case "1.3.132.0.34": curve = "P-384"; break; // secp384r1
      default: curve = "unknown";
    }
    
    publicKey = { type: "EC", curve };
  } else {
    throw new Error("Unsupported public key algorithm");
  }

  // Check signature validity
  const signatureValid = await csr.verify();
  
  // Get signature algorithm - need to access it properly from the CSR structure
  let signatureAlgorithm = "";
  
  // Try to get algorithm from signature.algorithm
  if (csr.signatureAlgorithm && csr.signatureAlgorithm.algorithmId) {
    const algOid = csr.signatureAlgorithm.algorithmId;
    switch(algOid) {
      case "1.2.840.113549.1.1.1": signatureAlgorithm = "sha1WithRSAEncryption"; break; // SHA-1 with RSA
      case "1.2.840.113549.1.1.5": signatureAlgorithm = "sha1WithRSAEncryption"; break;
      case "1.2.840.113549.1.1.11": signatureAlgorithm = "sha256WithRSAEncryption"; break; // SHA-256 with RSA
      case "1.2.840.113549.1.1.12": signatureAlgorithm = "sha384WithRSAEncryption"; break; // SHA-384 with RSA
      case "1.2.840.113549.1.1.13": signatureAlgorithm = "sha512WithRSAEncryption"; break; // SHA-512 with RSA
      case "1.2.840.10045.4.1": signatureAlgorithm = "ecdsa-with-SHA1"; break; // ECDSA with SHA-1
      case "1.2.840.10045.4.3.2": signatureAlgorithm = "ecdsa-with-SHA256"; break; // ECDSA with SHA-256
      case "1.2.840.10045.4.3.3": signatureAlgorithm = "ecdsa-with-SHA384"; break; // ECDSA with SHA-384
      case "1.2.840.10045.4.3.4": signatureAlgorithm = "ecdsa-with-SHA512"; break; // ECDSA with SHA-512
      default: 
        // Try to get algorithm name from OID if not in switch
        if (algOid) {
          signatureAlgorithm = algOid;
        } else {
          signatureAlgorithm = "unknown";
        }
    }
  } else {
    signatureAlgorithm = "unknown";
  }
  
  // Extract extensions (excluding subjectAltName)
  const extensions = [];
  
  if (csr.attributes && Array.isArray(csr.attributes)) {
    for (const attr of csr.attributes) {
      if (attr.type === "1.2.840.113549.1.9.14") { // extensionRequest
        if (attr.values && Array.isArray(attr.values)) {
          for (const value of attr.values) {
            const extensionsObj = new pkijs.Extensions({ schema: value });
            
            if (extensionsObj.extensions && Array.isArray(extensionsObj.extensions)) {
              for (const ext of extensionsObj.extensions) {
                // Skip subjectAltName (2.5.29.17) as it's in sans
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
