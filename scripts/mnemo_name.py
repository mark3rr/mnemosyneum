#!/usr/bin/env python3
"""The freely chosen name of this installation (ADR-0226).

  sudo python3 scripts/mnemo_name.py                 # show it
  sudo python3 scripts/mnemo_name.py "Hugin"         # change it (also: installer --name, dashboard menu)
  sudo python3 scripts/mnemo_name.py Mnemosyneum     # back to the original

Pages, notifications and spoken answers use the chosen name. Next to it stands "basiert auf
Mnemosyneum" with a link to the project. Folders, services, addresses and the names of
the building blocks stay as they are: they are technical, and every guide refers to them.

State: config/mnemo/name.json (belongs to the installation, not in Git). Used by job_api.py (/v1/name,
manifest), push_notify.py, rag/core.py; in the browser by dashboard/mnemo-name.js.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ORIGINAL = "Mnemosyneum"
PROJEKT = "https://github.com/Mark3rr/mnemosyneum"
DATEI = Path(__file__).resolve().parents[1] / "config" / "mnemo" / "name.json"
_ERLAUBT = re.compile(r"^[^\W_][\w .&'’-]{0,28}[\w!.]$|^[^\W_]$")
# The word on its own, also "Mnemosyneums" and "Mnemosyneum-Wissensbasis"; not in a path or address.
_WORT = re.compile(r"(?<![\w/.-])Mnemosyneum(s?)(?![\w/])")


def anzeige() -> str:
    try:
        name = json.loads(DATEI.read_text())["name"]
    except (OSError, ValueError, KeyError, TypeError):
        return ORIGINAL
    return name if isinstance(name, str) and _ERLAUBT.match(name) else ORIGINAL


def ersetzen(text: str) -> str:
    """Put the chosen name into a finished text."""
    name = anzeige()
    if name == ORIGINAL or not text:
        return text
    return _WORT.sub(lambda m: name + (("’" if name[-1] in "sßxz" else "s") if m.group(1) else ""), text)


def angaben() -> dict:
    """For the browser."""
    name = anzeige()
    return {"name": name, "eigener": name != ORIGINAL, "original": ORIGINAL, "projekt": PROJEKT}


def setzen(name: str) -> dict:
    name = " ".join(str(name or "").split())
    if not _ERLAUBT.match(name):
        raise ValueError("1 bis 30 Zeichen: Buchstaben, Ziffern, Leerzeichen und . & ' -")
    DATEI.parent.mkdir(parents=True, exist_ok=True)
    tmp = DATEI.with_suffix(".tmp")
    tmp.write_text(json.dumps({"name": name}, ensure_ascii=False) + "\n")
    tmp.replace(DATEI)
    return angaben()


if __name__ == "__main__":
    try:
        a = setzen(sys.argv[1]) if len(sys.argv) > 1 else angaben()
    except (ValueError, OSError) as fehler:
        sys.exit(f"Das geht nicht: {fehler}")
    print(a["name"] + (f" (basiert auf {ORIGINAL}, {PROJEKT})" if a["eigener"] else ""))
