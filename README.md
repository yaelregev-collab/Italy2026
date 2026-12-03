# Trip apps (Android)

One project, one app per trip. Each app is an offline list of every stop from a Google My Maps map, grouped by layer.
Each place shows its map icon, address, **Waze** (navigates to the exact pin), **Copy** (copies the address) and **i** (the place's description from the map, with a Back button).

| App | Flavor | Map + addresses |
|---|---|---|
| Italy 2026 | `italy` | `trips/italy/` |
| Bocharest Trip 2026 | `bucharest` | `trips/bucharest/` |

## Update a trip's places
1. In My Maps: ⋮ → Export to KML/KMZ → Entire map → Download (KMZ).
2. Save it as `trips/<trip>/map.kmz` (optional: `trips/<trip>/addresses.json`, place name → address line).
3. Bucharest: `sh trips/bucharest/build.sh`. Italy: `python3 tools/build_page.py trips/italy/map.kmz trips/italy/addresses.json > app/src/italy/assets/index.html`
4. Push to `main`. GitHub Actions builds every trip's APK and publishes them under **Releases**.

## Install
Open the APK on the phone and allow "Install unknown apps". All builds share one signing key, so updates install over the previous version.

## iPhone (web version)
`python3 tools/web_page.py app/src/<trip>/assets/index.html > web/<trip>.html` makes the same screen as a web page
(Waze buttons use Waze's https links, Copy uses the browser clipboard). It is published as a claude.ai page;
in Safari: Share → Add to Home Screen.
