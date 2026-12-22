"""Build the dashboard and standalone Forma CAD from the same sources."""
import base64
import json
from pathlib import Path
import re
import shutil
import subprocess
import zipfile


SCRIPTS = ("dashboard", "sketch", "blends", "drawing", "design", "features", "app")
SOURCES = [name + ".js" for name in (*SCRIPTS, "panes", "kernel", "exchange", "dwg-entry")]
SOURCES += ["build.py", "package.json", "package-lock.json", "shell.html", "theme.css",
            "README.md", "LICENSE", "Lizenzen.txt", "surface-test.mjs", "constraint-test.cjs"]
WASM = ("replicad-opencascadejs/dist/replicad_single.wasm", "rhino3dm/rhino3dm.wasm",
        "@mlightcad/libredwg-web/wasm/libredwg-web.wasm")
OUTPUT = Path("dist")
ESBUILD = "node_modules/.bin/esbuild"


def bundle():
    # Keep only referenced icons. Preserve the CAD document's stable action IDs.
    source = "\n".join(Path(name + ".js").read_text() for name in SCRIPTS)
    source = source.replace("// PANES", Path("panes.js").read_text())
    names = set(re.findall(r"'([A-Z][a-zA-Z0-9]+)'", source))
    keys = json.loads(subprocess.check_output(
        ["node", "-e", "console.log(JSON.stringify(Object.keys(require('lucide'))))"]))
    icons = ",".join(sorted(names.intersection(keys)))
    source = source.replace("import {icons,createElement} from 'lucide'",
                            "import {createElement," + icons + "} from 'lucide';const icons={" + icons + "}")
    return subprocess.check_output(
        [ESBUILD, "--bundle", "--minify", "--supported:template-literal=false",
         "--loader=js", "--external:./exchange.js", "--format=esm"],
        input=source.encode()).decode()


def inline_modules():
    assets = {name: base64.b64encode((OUTPUT / name).read_bytes()).decode("ascii")
              for name in ["replicad_single.wasm", "rhino3dm.wasm", "libredwg-web.wasm",
                           "rhino.js", "exchange.js", "dwg.js", "kernel.js"]}
    prelude="""<script>
    (() => {
    const assets="""+json.dumps(assets,separators=(',',':'))+""";
    const binary=name=>{const s=atob(assets[name]),a=new Uint8Array(s.length);for(let i=0;i<s.length;i++)a[i]=s.charCodeAt(i);return a};
    const url=(content,type)=>URL.createObjectURL(new Blob(Array.isArray(content)?content:[content],{type}));
    const wasm=name=>url(binary(name),'application/wasm');
    const js=name=>url(binary(name),'text/javascript');
    const kernel=url(['self.localKernel='+JSON.stringify(wasm('replicad_single.wasm'))+';\\n',binary('kernel.js')],'text/javascript');
    globalThis.formaAssets={kernel,exchange:js('exchange.js'),rhino:js('rhino.js'),dwg:js('dwg.js'),rhinoWasm:wasm('rhino3dm.wasm'),dwgWasm:wasm('libredwg-web.wasm')};
    })();
    </script>"""
    return prelude


def offline(page, bundle_js):
    # Package an explicit file list only. Never include a developer's working folder.
    page = page.replace("Forma CAD · Mnemosyneum", "Forma CAD · Offline")
    page = page.replace("<script type=module>", inline_modules() + "<script type=module>")
    page = page.replace("BUNDLE", bundle_js.replace("</script", "<\\/script"))
    with zipfile.ZipFile(OUTPUT / "Forma-Offline.zip", "w") as archive:
        def add(name, data):
            info = zipfile.ZipInfo("Forma CAD/" + name, date_time=(2026, 1, 1, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
        add("Start.html", page)
        for name in ("Lizenzen.txt", "Anleitung.txt", "LICENSE"):
            add(name, (OUTPUT / name).read_bytes())
        for name in SOURCES:
            add("Quellcode/" + name, Path(name).read_bytes())


def build():
    OUTPUT.mkdir(exist_ok=True)
    for entry, name in [("kernel", "kernel"), ("exchange", "exchange"), ("dwg-entry", "dwg")]:
        subprocess.run([ESBUILD, entry + ".js", "--bundle", "--format=esm", "--external:node:*",
                        "--supported:template-literal=false",
                        "--external:./rhino.js", "--external:./dwg.js", "--minify",
                        "--outfile=dist/" + name + ".js"], check=True)
    for asset in WASM:
        shutil.copyfile(Path("node_modules") / asset, OUTPUT / Path(asset).name)
    shutil.copyfile("node_modules/rhino3dm/rhino3dm.module.min.js", OUTPUT / "rhino.js")
    for name in ("Lizenzen.txt", "LICENSE", "README.md"):
        shutil.copyfile(name, OUTPUT / ("Anleitung.txt" if name == "README.md" else name))
    script = bundle()
    page = Path("shell.html").read_text().replace("</style>", Path("theme.css").read_text() + "</style>")
    offline(page, script)
    # Served separately so the dashboard version does not require inline scripts.
    policy = ("default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; "
              "connect-src 'self'; style-src 'unsafe-inline'; img-src data: blob:; "
              "base-uri 'none'; form-action 'none'; object-src 'none'")
    page = page.replace("<title>", '<meta http-equiv="Content-Security-Policy" content="' + policy + '"><title>')
    page = page.replace("<script type=module>\nBUNDLE\n</script>", '<script type="module" src="./forma.js"></script>')
    assert "BUNDLE" not in page
    (OUTPUT / "index.html").write_text(page)
    (OUTPUT / "forma.js").write_text(script)


if __name__ == "__main__":
    build()
