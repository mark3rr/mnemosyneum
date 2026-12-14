#!/usr/bin/env python3
# =============================================================================
# build-standalone.py -- eine Einzeldatei-Version des CSR-Editors bauen
# -----------------------------------------------------------------------------
# Was: erzeugt `csr-editor-standalone.html` -- eine einzige HTML-Datei, die den
#   kompletten Editor (Oberfläche, Logik, Krypto-Bibliothek) enthält und per
#   Doppelklick aus dem Dateisystem (file://) läuft. Kein Webserver, kein Python,
#   keine Netzverbindung nötig.
# Warum nicht einfach die Seite entpacken und öffnen: Browser verweigern aus
#   Sicherheitsgründen das Laden von ES-Modulen über file:// (CORS). Lösung hier:
#   jede Moduldatei wird zur Laufzeit als Blob-URL geladen -- Blob-URLs lassen
#   sich auch unter file:// als Modul importieren. Die echten Quelldateien
#   (befehl.js, csr.js, lesen.js, schreiben.js, schluessel.js, ui.js und das
#   Vendor-Bundle) bleiben unverändert die eine Quelle der Wahrheit; dieses
#   Skript fügt sie nur zusammen.
# Wie aufgerufen: `python3 build-standalone.py` im Editor-Ordner (vom Build und
#   von build-zip.sh). Abhängigkeiten: nur die Python-Standardbibliothek.
# Zugehörig: ADR-0141 (Nachtrag 2026-12-14), LIESMICH.md.
# =============================================================================
from __future__ import annotations

import base64
import re
from pathlib import Path

HIER = Path(__file__).resolve().parent
AUSGABE = HIER / "csr-editor-standalone.html"

# Moduldateien in Abhängigkeitsreihenfolge (vendor zuerst). Der Schlüssel ist der
# Name, unter dem der Bootstrap die Blob-URL ablegt; der Pfad zeigt auf die Quelle.
MODULE = {
    "vendor": "vendor/pkijs-asn1js.bundle.mjs",
    "befehl": "befehl.js",
    "lesen": "lesen.js",
    "schreiben": "schreiben.js",
    "schluessel": "schluessel.js",
    "csr": "csr.js",
    "ui": "ui.js",
}

# Welche Import-Spezifizierer in welcher Datei auf welche andere Blob-URL
# umgebogen werden. So bleiben die Moduldateien im Original; nur der Pfadstring
# wird zur Laufzeit ersetzt. (Reihenfolge egal, Ziele existieren vor dem Import.)
ERSETZUNGEN = {
    "lesen": {"./vendor/pkijs-asn1js.bundle.mjs": "vendor"},
    "schreiben": {"./vendor/pkijs-asn1js.bundle.mjs": "vendor"},
    "schluessel": {"./vendor/pkijs-asn1js.bundle.mjs": "vendor"},
    "csr": {"./lesen.js": "lesen", "./schreiben.js": "schreiben", "./schluessel.js": "schluessel"},
    "ui": {"./befehl.js": "befehl", "./csr.js": "csr"},
}


def b64(text: str) -> str:
    """UTF-8 -> Base64. Base64 statt eingebettetem Klartext, weil minifizierter
    JS-Code die Zeichenfolge </script> enthalten kann und sonst das Script-Tag
    vorzeitig schlösse; Base64 enthält keine HTML-empfindlichen Zeichen."""
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def bootstrap(mod_b64: dict[str, str]) -> str:
    """Der klassische (Nicht-Modul-)Bootstrap: dekodiert die Quellen, baut je
    Modul eine Blob-URL, biegt die Import-Pfade auf diese URLs um und importiert
    zum Schluss die Oberfläche (ui)."""
    quellen = ",\n".join(f'    "{name}": "{mod_b64[name]}"' for name in MODULE)
    ersetz = ",\n".join(
        f'    "{mod}": {{ {", ".join(chr(34)+p+chr(34)+": "+chr(34)+z+chr(34) for p, z in repl.items())} }}'
        for mod, repl in ERSETZUNGEN.items()
    )
    return f"""<script>
// ---------------------------------------------------------------------------
// Standalone-Bootstrap: macht die Seite per file:// (Doppelklick) lauffähig.
// Browser blockieren file://-Modulimporte; Blob-URLs dagegen laden als Modul.
// Wir dekodieren jede eingebettete Quelle, erzeugen eine Blob-URL und biegen
// die Import-Pfade der abhängigen Module auf diese URLs um.
// ---------------------------------------------------------------------------
(function () {{
  // Base64 (UTF-8-sicher) -> Text.
  function text(b64) {{
    const roh = atob(b64);
    const bytes = new Uint8Array(roh.length);
    for (let i = 0; i < roh.length; i++) bytes[i] = roh.charCodeAt(i);
    return new TextDecoder("utf-8").decode(bytes);
  }}
  const quelle = {{
{quellen}
  }};
  const ersetze = {{
{ersetz}
  }};
  function blob(code) {{
    return URL.createObjectURL(new Blob([code], {{ type: "text/javascript" }}));
  }}
  const url = {{}};
  // Reihenfolge wie eingebettet (vendor zuerst), damit Ziel-URLs vor dem
  // umbiegenden Modul existieren.
  for (const name of Object.keys(quelle)) {{
    let code = text(quelle[name]);
    const repl = ersetze[name] || {{}};
    for (const pfad of Object.keys(repl)) {{
      code = code.split(pfad).join(url[repl[pfad]]);
    }}
    url[name] = blob(code);
  }}
  // Oberfläche starten; Fehler sichtbar machen statt still zu scheitern.
  import(url.ui).catch(function (e) {{
    document.body.insertAdjacentHTML("afterbegin",
      '<p style="color:#c00">Fehler beim Laden: ' + (e && e.message) + '</p>');
  }});
}})();
</script>"""


def main() -> int:
    index = (HIER / "index.html").read_text(encoding="utf-8")
    style = (HIER / "style.css").read_text(encoding="utf-8")

    # Stylesheet-Verweis durch eingebetteten Stil ersetzen.
    html = index.replace('<link rel="stylesheet" href="style.css">',
                         f"<style>\n{style}\n</style>")

    # Den Modul-Verweis auf ui.js entfernen (ersetzt durch den Bootstrap unten).
    html = html.replace('<script type="module" src="./ui.js"></script>', "")

    # Die Fußzeile mit dem ZIP-Download ist in der Einzeldatei sinnlos -> durch
    # einen kurzen Offline-Hinweis ersetzen.
    html = re.sub(
        r"<footer[^>]*>.*?</footer>",
        '<footer style="margin-top:24px;font-size:.85rem;opacity:.75">'
        "Einzeldatei-Version &ndash; l&auml;uft per Doppelklick, komplett offline, "
        "ohne Server und ohne Verbindung nach au&szlig;en. Der private Schl&uuml;ssel "
        "verl&auml;sst den Browser nie.</footer>",
        html, flags=re.DOTALL)

    # Base64-Quellen einsammeln und Bootstrap vor </body> einsetzen.
    mod_b64 = {name: b64((HIER / pfad).read_text(encoding="utf-8"))
               for name, pfad in MODULE.items()}
    html = html.replace("</body>", bootstrap(mod_b64) + "\n</body>")

    AUSGABE.write_text(html, encoding="utf-8")
    print(f"gebaut: {AUSGABE.name} ({AUSGABE.stat().st_size // 1024} KiB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
