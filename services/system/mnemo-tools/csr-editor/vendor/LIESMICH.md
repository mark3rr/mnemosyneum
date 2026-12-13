# vendor/ – mitgelieferte Bibliotheken (vorbereitet, nicht vom Agenten gebaut)

`pkijs-asn1js.bundle.mjs` ist ein ES-Modul mit PKI.js 3.2.4 und asn1js 3.0.5 samt
Abhängigkeiten (pvtsutils, pvutils, bytestreamjs, tslib, @noble/hashes), gebündelt mit
esbuild 0.24.0 (`--bundle --format=esm --platform=neutral`). Kein CDN nötig.

    import { pkijs, asn1js } from "./vendor/pkijs-asn1js.bundle.mjs";

- Browser: `pkijs.getCrypto(true)` nutzt `window.crypto` (WebCrypto) automatisch.
- Node 18: WebCrypto ist dort nicht global. Vor dem ersten Aufruf setzen:

      import { webcrypto } from "node:crypto";
      pkijs.setEngine("node", new pkijs.CryptoEngine({ name: "node", crypto: webcrypto }));

Lizenzen: `LICENSES/` (BSD-3-Clause bzw. MIT bzw. 0BSD).
