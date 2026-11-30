# Toast UI Editor (vendored)

The Scripts page's editor: one formatted panel with a toolbar, or raw Markdown, and Markdown in and out.

- `@toast-ui/editor` 3.2.2 (2023-02-17), MIT, NHN Cloud: https://github.com/nhn/tui.editor
- Bundled with esbuild 0.24.0 into one ES module (`editor.js`, exports `Editor`); licence notices of every bundled package are at the end of the file.
- Bundled dependencies: prosemirror-model 1.25.12, -view 1.42.9, -transform 1.12.4, -state 1.4.4, -commands 1.7.2, -history 1.5.1, -inputrules 1.5.1, -keymap 1.2.3, orderedmap 2.1.1, rope-sequence 1.3.4, w3c-keyname 2.2.8 (all MIT); DOMPurify 2.3.3, carried inside the package itself (MPL-2.0 OR Apache-2.0, used under Apache-2.0).
- Versions pinned to releases from before 2026-11-01 (built 2026-11-23).
- `editor.css`, `editor-dark.css`: the package's own stylesheets, unchanged.

To rebuild: `npm install @toast-ui/editor@3.2.2 esbuild@0.24.0` with the same `overrides`, then
`echo 'export { default as Editor } from "@toast-ui/editor";' > entry.js && npx esbuild entry.js --bundle --format=esm --minify --legal-comments=eof --outfile=editor.js`.
