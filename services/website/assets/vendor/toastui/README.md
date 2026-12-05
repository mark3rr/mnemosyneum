# TOAST UI Editor 3.2.2 (vendored, ADR-0145)

WYSIWYG editor of the CMS admin area (`app/templates/admin/bearbeiten.php`,
`assets/admin.js`). Stored locally, so the admin area loads nothing from third
parties and works under the strict Content-Security-Policy (`script-src 'self'`).

- Licence: MIT (`LICENSE.txt`), © NHN Cloud Corp.
- `toastui-editor-all.min.js`: one self-contained bundle (editor + ProseMirror +
  German texts), built with esbuild from `bundle-entry.js`:

      npm install @toast-ui/editor@3.2.2 esbuild@0.24.2
      npx esbuild bundle-entry.js --bundle --minify --format=iife --target=es2018 \
        --legal-comments=eof --outfile=toastui-editor-all.min.js

  (The npm package itself expects ProseMirror as separate modules, hence the bundle.)
- `toastui-editor.css`: unchanged from the npm package.

Update: change the version above, rebuild, test the editor (WYSIWYG <-> Markdown,
building blocks like `[[karte]]` survive), commit.
