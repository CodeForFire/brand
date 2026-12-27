# CodeForFire brand

Colours, type, logo and icons for [FwAssist](https://github.com/CodeForFire/FwAssist),
[Lagebuch](https://github.com/CodeForFire/lagebuch),
[Freizeichen](https://github.com/CodeForFire/freizeichen) and
[the website](https://codeforfire.github.io/), and the files generated from them.

![Logo, app icons, both palettes and the three fonts](docs/overview.png)

The tools should be recognisable as one family and still feel at home on each platform. So colours,
fonts, logo and icons are shared; control sizes, navigation and behaviour follow the platform.

## Logo and icons

The helmet is the logo of CodeForFire, the organisation. It is never the icon of an app.

| Where | What | File |
|---|---|---|
| GitHub organisation, stickers, large uses | badge with ring | `dist/logo/helmet-badge.svg` |
| Website header, About screens | helmet without the disc | `dist/logo/helmet-on-dark.svg`, `dist/logo/helmet-on-light.svg` |
| Under about 48 px | simplified helmet | `dist/logo/helmet-small.svg` |
| Browser tab | favicon | `dist/logo/favicon.ico`, `dist/logo/favicon-180.png` |

| An app's icon on | What | File, for Lagebuch |
|---|---|---|
| Windows, Linux | freestanding shape | `dist/icons/lagebuch/icon.ico`, `dist/icons/lagebuch/icon.svg` |
| macOS | white symbol on the red rounded tile | `dist/icons/lagebuch/macos-1024.png` |
| Android | the same symbol as adaptive and themed icon | `dist/icons/lagebuch/android/` |
| Google Play, iOS | full-bleed tile; the store rounds it | `dist/icons/lagebuch/tile-512.png`, `dist/icons/lagebuch/tile-1024.png` |

FwAssist has no freestanding shape, because it runs on phones only.

An app's About screen shows its own icon, and a small helmet with "Ein Projekt von CodeForFire".

**Icons inside an app** are filled, in one colour, on a 24-unit grid, and drawn as paths. Never use a
character of a font as an icon: whether it shows depends on the device.

## Colour

`tokens/palette.json` holds every colour for the dark and the light theme.

- **Red** is `#C71E12` in icons and on light backgrounds, and `#FF3D2E` on dark ones. In the apps red
  means alarm or the one main action. Do not use it for decoration.
- **Amber** is for warnings. It is not a brand colour and never appears in a logo or an icon.
- **Focus** is for keyboard focus and nothing else.
- Text needs a contrast of 4.5:1, icons and the edges of controls 3:1. The tests hold both palettes to
  that on `AppBg`, `Surface` and `SurfaceRaised`. Two colours reach only 3:1 there: `Signal` on
  `SurfaceRaised` in the dark theme, and `Amber` in the light one. Use them for icons and lines, not for
  small text.
- `SurfaceTop` and `Hover` are not covered: `BorderStrong` and `TextMuted` can be too faint on them,
  most of all in the dark theme. Put `TextPrimary` or `TextSecondary` there.
- Meaning never rests on colour alone.

Avalonia writes the alpha first (`#AARRGGBB`), CSS writes it last. The source uses Avalonia's order; the
generated CSS is converted.

## Type

| Font | For |
|---|---|
| Oswald | headings, button labels |
| Barlow | running text |
| JetBrains Mono | times, call signs, numbers |

`tokens/scale.json` holds the sizes. Nothing is smaller than 11, no label or section title smaller than 12.
Button labels in the apps are upper case: `SPEICHERN`, `ABBRECHEN`.

## By platform

**Android** follows [Material 3](https://m3.material.io/) as far as Avalonia allows: touch targets of
48 dp, its components, states and motion. Deliberately different: our fonts, our palette instead of
dynamic colour, upper-case buttons. A phone layout never depends on hover, right click or long press.
The details are in FwAssist's
[`AGENTS.md`](https://github.com/CodeForFire/FwAssist/blob/main/AGENTS.md#material-design).

**Windows, Linux and macOS** use controls 36 high, with hover, keyboard shortcuts, a visible keyboard
focus and the system's own title bar.

**iOS** has no app yet; these rules are for FwAssist, should it get one. Follow Apple's navigation, safe
areas and Dynamic Type, with touch targets of 44 pt. Glass belongs to bars and floating controls, never
to content, results or warnings, and turns solid when someone reduces transparency. Fonts, colours and
icon stay ours. Avalonia draws its own controls, so try out first whether glass is feasible.

**The website** keeps Starlight's layout and navigation, and takes fonts, colours and logo from
`dist/web/brand.css`. Its buttons are in sentence case.

## Use it in a project

1. Copy `scripts/sync.py` into the scripts folder of the project, as `brand-sync.py`.
2. Add a `brand.json` at the root. `version` is the tag of the release to fetch, and `commit` the full
   hash of its commit. The script refuses a commit that is not that release, such as one from a fork.

   ```json
   {
     "version": "v1.0.0",
     "commit": "<40 hex digits>",
     "files": [
       { "from": "scripts/sync.py", "to": "scripts/brand-sync.py" },
       { "from": "dist/avalonia/Palette.Dark.axaml", "to": "src/App/Theme/Palette.Dark.axaml" },
       { "from": "dist/avalonia/Palette.Light.axaml", "to": "src/App/Theme/Palette.Light.axaml" },
       { "from": "dist/avalonia/Scale.axaml", "to": "src/App/Theme/Scale.axaml" }
     ]
   }
   ```

3. Run `python3 scripts/brand-sync.py` and commit the result.
4. Run `python3 scripts/brand-sync.py --check` in CI. It fails when someone has edited a copy.

To update, change `version` and `commit` together, run the script again and open a pull request with
screenshots from before and after.

An Avalonia app keeps for itself: the font families (`DisplayFont`, `BodyFont`, `MonoFont`), because
their address holds the app's name; `ControlHeight`, which is `ControlHeightTouch` on a phone and
`ControlHeightDesktop` on a desktop; and any colour that only this app needs.

## Change the brand

Edit `tokens/`, `logo/`, `icons/` or `fonts/`, never `dist/`. Then:

```bash
python3 scripts/build.py                    # writes dist/, needs rsvg-convert (librsvg2-bin)
python3 scripts/overview.py                 # redraws the picture above
python3 -m unittest discover -s tests
```

Commit `dist/` with the change, so that a review shows what it does. An app's `glyph.svg` has to be white
only, with real holes: Android's themed icons keep nothing but the shape.

## Licence

MIT. The fonts are under the SIL Open Font License, see [`fonts/OFL.txt`](fonts/OFL.txt).
