// =============================================================================
// befehl.js - Parse openssl req command lines
// =============================================================================

export function woerter(text) {
  const lines = text.split(/\r?\n/);
  let processedLines = [];
  
  for (let i = 0; i < lines.length; i++) {
    if (lines[i].trimEnd().endsWith('\\')) {
      processedLines.push(lines[i].slice(0, -1).trimEnd());
    } else {
      processedLines.push(lines[i]);
    }
  }
  
  const joinedText = processedLines.join(' ');
  const words = [];
  let currentWord = '';
  let inSingleQuote = false;
  let inDoubleQuote = false;
  let escaped = false;
  
  for (let i = 0; i < joinedText.length; i++) {
    const char = joinedText[i];
    
    if (escaped) {
      currentWord += char;
      escaped = false;
      continue;
    }
    
    if (char === '\\') {
      escaped = true;
      continue;
    }
    
    if (char === "'") {
      if (!inDoubleQuote) {
        inSingleQuote = !inSingleQuote;
      } else {
        currentWord += char;
      }
      continue;
    }
    
    if (char === '"') {
      if (!inSingleQuote) {
        inDoubleQuote = !inDoubleQuote;
      } else {
        currentWord += char;
      }
      continue;
    }
    
    if (char === ' ' && !inSingleQuote && !inDoubleQuote) {
      if (currentWord !== '') {
        words.push(currentWord);
        currentWord = '';
      }
      continue;
    }
    
    currentWord += char;
  }
  
  if (currentWord !== '') {
    words.push(currentWord);
  }
  
  return words;
}

export function zerlegeBefehl(text) {
  const w = woerter(text);
  
  if (w.length < 2 || !w[0].toLowerCase().startsWith('openssl') || w[1] !== 'req') {
    throw new Error("openssl req");
  }
  
  const result = {
    subject: { C: "", ST: "", L: "", O: "", OU: [], CN: "", emailAddress: "" },
    sans: [],
    schluessel: null,
    hash: "sha256",
    ohnePasswort: false,
    keyout: "",
    out: "",
    weitere: []
  };
  
  let i = 2;
  while (i < w.length) {
    const option = w[i];
    
    switch (option) {
      case "-new":
        break;
        
      case "-utf8":
      case "-batch":
        // ignore
        break;
        
      case "-nodes":
      case "-noenc":
        result.ohnePasswort = true;
        break;
        
      case "-sha256":
        result.hash = "sha256";
        break;
        
      case "-sha384":
        result.hash = "sha384";
        break;
        
      case "-sha512":
        result.hash = "sha512";
        break;
        
      case "-newkey":
        if (i + 1 >= w.length) {
          throw new Error("-newkey");
        }
        const arg = w[i + 1];
        i++;
        
        if (arg.startsWith("rsa:")) {
          const bitsStr = arg.substring(4);
          let bits;
          if (bitsStr === "") {
            bits = 2048;
          } else {
            bits = parseInt(bitsStr, 10);
            if (bits !== 2048 && bits !== 3072 && bits !== 4096) {
              // Keep the offending length in the text so the user sees what failed.
              throw new Error("Ungültige RSA-Länge: " + bitsStr + " (erlaubt: 2048, 3072, 4096).");
            }
          }
          result.schluessel = { art: "neu", type: "RSA", bits };
        } else if (arg === "rsa") {
          result.schluessel = { art: "neu", type: "RSA", bits: 2048 };
        } else if (arg === "ec") {
          result.schluessel = { art: "neu", type: "EC", curve: "P-256" };
        } else {
          throw new Error("-newkey");
        }
        break;
        
      case "-pkeyopt":
        if (i + 1 >= w.length) {
          throw new Error("-pkeyopt");
        }
        const pkeyoptArg = w[i + 1];
        i++;
        
        if (pkeyoptArg.startsWith("ec_paramgen_curve:")) {
          const curveName = pkeyoptArg.substring(18);
          let curve;
          switch (curveName) {
            case "P-256":
            case "secp256r1":
            case "prime256v1":
              curve = "P-256";
              break;
            case "P-384":
            case "secp384r1":
              curve = "P-384";
              break;
            default:
              // Keep the curve name in the text for a clear message.
              throw new Error("Nicht unterstützte Kurve: " + curveName + " (erlaubt: P-256, P-384).");
          }
          if (result.schluessel.type === "EC") {
            result.schluessel.curve = curve;
          }
        }
        break;
        
      case "-key":
        if (i + 1 >= w.length) {
          throw new Error("-key");
        }
        const keyFile = w[i + 1];
        i++;
        
        result.schluessel = { art: "vorhanden", datei: keyFile };
        break;
        
      case "-keyout":
        if (i + 1 >= w.length) {
          throw new Error("-keyout");
        }
        result.keyout = w[i + 1];
        i++;
        break;
        
      case "-out":
        if (i + 1 >= w.length) {
          throw new Error("-out");
        }
        result.out = w[i + 1];
        i++;
        break;
        
      case "-subj":
        if (i + 1 >= w.length) {
          throw new Error("-subj");
        }
        const subjArg = w[i + 1];
        i++;
        
        if (!subjArg.startsWith("/")) {
          throw new Error("-subj");
        }
        
        const parts = subjArg.substring(1).split(/(?<!\\)\//);
        
        for (const part of parts) {
          if (!part.includes("=")) continue;
          
          const [key, value] = part.split("=", 2);
          switch (key.toLowerCase()) {
            case "c":
              result.subject.C = value.replace(/\\=/g, "=").replace(/\\\//g, "/");
              break;
            case "st":
              result.subject.ST = value.replace(/\\=/g, "=").split("\\/").join("/");
              break;
            case "l":
              result.subject.L = value.replace(/\\=/g, "=").split("\\/").join("/");
              break;
            case "o":
              result.subject.O = value.replace(/\\=/g, "=").split("\\/").join("/");
              break;
            case "ou":
              if (!Array.isArray(result.subject.OU)) {
                result.subject.OU = [];
              }
              result.subject.OU.push(value.replace(/\\=/g, "=").split("\\/").join("/"));
              break;
            case "cn":
              result.subject.CN = value.replace(/\\=/g, "=").split("\\/").join("/");
              break;
            case "emailaddress":
              result.subject.emailAddress = value.replace(/\\=/g, "=").split("\\/").join("/");
              break;
          }
        }
        break;
        
      case "-addext":
        if (i + 1 >= w.length) {
          throw new Error("-addext");
        }
        const addextArg = w[i + 1];
        i++;
        
        const m = addextArg.match(/^\s*subjectAltName\s*=\s*(.*)$/i);
        if (m) {
          const sanPart = m[1];
          
          const sanItems = sanPart.split(/(?<!\\),/);
          
          for (const item of sanItems) {
            const trimmedItem = item.trim();
            if (!trimmedItem.includes(":")) continue;
            
            const [type, value] = trimmedItem.split(":", 2);
            const sanType = type.toLowerCase().trim();
            
            if (sanType !== "dns" && sanType !== "ip" && sanType !== "email") {
              continue;
            }
            
            result.sans.push({
              type: sanType,
              value: value.trim().replace(/\\=/g, "=").replace(/\//g, "/").replace(/\\:/g, ":").replace(/\\,/g, ",")
            });
          }
        } else {
          result.weitere.push(addextArg);
        }
        break;
        
      default:
        // Keep the unknown token in the text so the user sees which option is meant.
        throw new Error("Unbekannte Option: " + option);
    }
    
    i++;
  }
  
  if (!result.subject.C && !result.subject.ST && !result.subject.L && 
      !result.subject.O && !result.subject.CN && !result.subject.emailAddress &&
      result.subject.OU.length === 0 && result.sans.length === 0) {
    // No identity at all: neither a subject field nor a SAN. A SAN-only request
    // (only -addext subjectAltName=..., no -subj) is valid, so we reach this only
    // when BOTH are missing. The message names -subj (the usual fix) and the SAN
    // alternative. (Contract: the message must contain "-subj".)
    throw new Error('Es fehlt eine Identität: -subj (z. B. /CN=example.de) ' +
      'oder ein -addext "subjectAltName=DNS:example.de".');
  }
  
  if (!result.schluessel) {
    throw new Error("Es fehlt -newkey oder -key");
  }
  
  return result;
}
