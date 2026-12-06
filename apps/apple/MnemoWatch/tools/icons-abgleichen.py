#!/usr/bin/env python3
# =============================================================================
# Mnemosyneum -- Dienst-Icons der Apps mit der Server-Quelle abgleichen
# -----------------------------------------------------------------------------
# Kanonische Quelle: services/system/mnemo-tools/dashboard/mnemo-icons.js
# (ausgeliefert vom Dashboard-Server als /mnemo-icons.js).
# Das Skript
#   1. schreibt jede Zeichnung aus ICONS als Vektor-Asset "svc-<name>" in
#      BEIDE Asset-Kataloge (iPhone + Watch), Stil: viewBox 24, nur Striche,
#   2. ersetzt die Namensregeln in Shared/MnemoDienste.swift (zwischen den
#      Markierungen ICON-REGELN-ANFANG/-ENDE) in derselben Reihenfolge wie
#      iconFor() -- die Reihenfolge entscheidet (Spezifisches zuerst).
# Aufruf: python3 tools/icons-abgleichen.py <pfad-oder-url zu mnemo-icons.js>
#         URL: die Server-CA ist privat, daher ohne Zertifikatspruefung.
# Danach neu bauen (xcodegen ist nicht noetig, Asset-Kataloge sind Ordner).
# =============================================================================
import json, re, ssl, sys, urllib.request
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
KATALOGE = [WURZEL / "Mnemo iOS App/Assets.xcassets", WURZEL / "MnemoWatch Watch App/Assets.xcassets"]
SWIFT = WURZEL / "Shared/MnemoDienste.swift"
HUELLE = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24" fill="none" '
          'stroke="#000" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">{}</svg>\n')


def lesen(quelle: str) -> str:
    if quelle.startswith("http"):
        ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
        return urllib.request.urlopen(quelle, context=ctx, timeout=10).read().decode()
    return Path(quelle).read_text()


def main() -> None:
    js = lesen(sys.argv[1])
    icons = dict(re.findall(r"^\s*(\w+):\s*'([^']*)'", js.split("var ICONS", 1)[1].split("};", 1)[0], re.M))
    regeln = re.findall(r'/(.+?)/\.test\(n\)\s*\?\s*"(\w+)"', js.split("function iconFor", 1)[1])
    if not icons or not regeln:
        sys.exit("ICONS oder iconFor() nicht gefunden -- Format der Quelle geaendert?")
    fehlend = {k for _, k in regeln} - icons.keys()
    if fehlend:
        sys.exit(f"Regeln verweisen auf unbekannte Icons: {fehlend}")

    for kat in KATALOGE:
        for name, pfade in icons.items():
            d = kat / f"svc-{name}.imageset"; d.mkdir(exist_ok=True)
            (d / f"svc-{name}.svg").write_text(HUELLE.format(pfade))
            (d / "Contents.json").write_text(json.dumps({
                "images": [{"filename": f"svc-{name}.svg", "idiom": "universal"}],
                "info": {"author": "xcode", "version": 1},
                "properties": {"preserves-vector-representation": True, "template-rendering-intent": "template"}}))

    zeilen = "".join(f'        ({json.dumps(r, ensure_ascii=False)}, "{k}"),\n' for r, k in regeln)
    s = SWIFT.read_text()
    neu, n = re.subn(r"(// ICON-REGELN-ANFANG[^\n]*\n).*?([ \t]*// ICON-REGELN-ENDE)",
                     lambda m: m.group(1) + zeilen + m.group(2), s, flags=re.S)
    if n != 1:
        sys.exit("Markierungen ICON-REGELN-ANFANG/-ENDE in MnemoDienste.swift nicht gefunden")
    SWIFT.write_text(neu)
    print(f"{len(icons)} Icons in {len(KATALOGE)} Katalogen, {len(regeln)} Regeln uebernommen.")


if __name__ == "__main__":
    main()
