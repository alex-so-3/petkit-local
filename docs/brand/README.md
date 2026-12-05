# Brand assets

Status: **adopted** (2026-12-05). The mark below replaced the previous logo, a dog's head, together with the
rename to LocalPaw. The names, the frozen identifiers and the staged plan are in
[MIGRATION.md](../MIGRATION.md).

## The mark

A white paw print, turned about 40° clockwise, inside a house, on the project's accent blue `#03A9F4`
(from [DESIGN.md](../../DESIGN.md)). The paw says the pet, the house says home and local. It has no text, so
it does not depend on the name, and it stays legible down to 24 px, so it works as a favicon.

The house is a generic shape. The Home Assistant name and logo belong to the Open Home Foundation, and this
mark is meant to sit beside Home Assistant, not to look like its own logo. Read their brand guidelines before
making it resemble theirs more closely.

| File | Use |
|---|---|
| `mark.svg` | Blue house, white paw. The default, on light, neutral and most dark backgrounds. |
| `mark-white.svg` | White house with the paw **cut out** (an SVG mask), so the background shows through. For dark or blue backgrounds where the blue house would not stand out. Not used anywhere yet. |

Keep the mask when editing `mark-white.svg`, and export it with a transparent background. Very old SVG
renderers ignore masks; PNG exports are unaffected.

## Where it is used

| Copy | Size |
|---|---|
| `addon/icon.png` | 256×256, transparent corners |
| `addon/logo.png` | 512×512, transparent corners |
| `addon/petkit_local/web/static/logo.svg` | the panel header and favicon |
| `website/assets/logo.svg` | the website header, footer and favicon |

`tests/test_brand_assets.py` fails if the SVG copies differ from `mark.svg` or if the PNGs lose their size or
transparency.

## Regenerating the PNGs

Any renderer that keeps the alpha channel works. The PNGs were made by loading `mark.svg` at the target size in
headless Chromium with a transparent background:

```sh
"/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge" --headless=new --hide-scrollbars \
  --force-device-scale-factor=1 --default-background-color=00000000 \
  --window-size=256,256 --screenshot=icon.png file:///path/to/page-with-the-svg-at-256px.html
```

(a page whose only content is `<img src="mark.svg" style="width:256px;height:256px;display:block">` with a
zero margin). Check the result with the test above; a renderer that flattens onto white fails it.

## Open design questions

- A single-ink version for print and embossing (the white version covers dark backgrounds).
- Whether the house outline should be the full shape or only a roof line.
- Whether the paw should stay a plain print or gain a detail; the plain one is the safest at small sizes.
