# Ontario Crown Land Camping Map

Interactive map for finding Crown land in Ontario where you can camp, with 3 / 4 / 5 hour drive-time lines from Markham.

- **Green**: unpatented Crown land (free camping up to 21 days per site per year for Canadian residents)
- **Red**: private / patented land
- **Orange**: Crown land under lease, licence or land use permit
- **Purple / teal / grey**: provincial parks, conservation reserves, First Nation reserves

- **Blue dots**: road-access fishing launches with open Crown land around them, with the fish recorded in that lake
- **Gold dots**: recently stocked lakes with Crown land on the shore, with species, seasons and limits, eating advisories, and how close a road gets (fish data from [on-fish-data](https://github.com/katsuma0/on-fish-data)). Filter by species or drive-up access.

Tap anywhere on the map for a verdict on that spot and its land use policy area.

## Publish on GitHub Pages

Repo **Settings → Pages → Deploy from a branch → `main` / root**. The site is plain static files, no build step.

## How it works

- `index.html`: Leaflet map. From zoom 10 up, parcels are drawn live by the Land Information Ontario (LIO) map service, so they stay current.
- `tiles/crown/`: pre-rendered province-wide overview of Crown land for low zooms (`scripts/build_tiles.py`).
- `data/fishing_spots.geojson`: fishing access points with Crown land around them, joined to fish species and stocking records (`scripts/build_fishing_spots.py`).
- `data/stocked_lakes.json`: stocked lakes with Crown shoreline and road reach (`scripts/build_stocked_lakes.py`, reads the on-fish-data exports).
- `data/drive_time.geojson`: drive-time contours from Markham (`scripts/build_drive_time.py`, OSRM on OpenStreetMap data).

## Data and caveats

Land data: Land Information Ontario, Ontario Ministry of Natural Resources, under the Open Government Licence – Ontario. Layers used: Crown Land – MNR Unpatented Land, Patent Land, MNR Non-Freehold Dispositions, Provincial Park Regulated, Conservation Reserve Regulated, Indian Reserve, CLUPA Provincial.

This is a planning aid, not legal advice. Boundaries are approximate, the green layer includes lake beds, and local closures or restrictions are not shown. Check the [Crown Land Use Policy Atlas](https://www.ontario.ca/page/crown-land-use-policy-atlas) and the [Crown land camping rules](https://www.ontario.ca/page/camping-crown-land) before you go.
