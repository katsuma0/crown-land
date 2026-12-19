#!/usr/bin/env python3
"""Pre-render low-zoom overview tiles of Ontario Crown (unpatented) land.

The live Land Information Ontario (LIO) map service is too slow to draw the
whole province at once, so zooms 4-8 (512px tiles) are baked into tiles/crown/.
Higher zooms are drawn live in the browser from the same service.

Usage: python3 scripts/build_tiles.py
"""
import json, math, os, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

SVC = "https://ws.lioservices.lrc.gov.on.ca/arcgis2/rest/services/LIO_OPEN_DATA/LIO_Open08/MapServer/export"
OUT = os.path.join(os.path.dirname(__file__), "..", "tiles", "crown")
BBOX = (-95.3, 41.6, -74.2, 56.95)  # Ontario lon/lat
ZOOMS = range(4, 9)
R = 20037508.342789244
DYN = json.dumps([{
    "id": 1, "source": {"type": "mapLayer", "mapLayerId": 34},
    "drawingInfo": {"renderer": {"type": "simple", "symbol": {
        "type": "esriSFS", "style": "esriSFSSolid", "color": [34, 139, 60, 255],
        "outline": {"type": "esriSLS", "style": "esriSLSNull", "color": [0, 0, 0, 0], "width": 0}}}}}])


def tile_xy(lon, lat, z):
    n = 2 ** z
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return x, y


def fetch(t):
    z, x, y = t
    path = os.path.join(OUT, str(z), str(x), f"{y}.png")
    if os.path.exists(path):
        return "skip"
    s = 2 * R / 2 ** z
    bbox = f"{-R + x * s},{R - (y + 1) * s},{-R + (x + 1) * s},{R - y * s}"
    q = urllib.parse.urlencode({"bbox": bbox, "bboxSR": 3857, "imageSR": 3857, "size": "512,512",
                                "dynamicLayers": DYN, "format": "png8", "transparent": "true", "f": "image"})
    for attempt in range(4):
        try:
            data = urllib.request.urlopen(f"{SVC}?{q}", timeout=180).read()
            if data[:4] != b"\x89PNG":
                raise RuntimeError(data[:200])
            break
        except Exception as e:  # noqa
            err = e
            time.sleep(5 * (attempt + 1))
    else:
        return f"FAIL {t} {err}"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return "ok"


tiles = []
for z in ZOOMS:
    x0, y1 = tile_xy(BBOX[0], BBOX[1], z)
    x1, y0 = tile_xy(BBOX[2], BBOX[3], z)
    tiles += [(z, x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
print(len(tiles), "tiles")
with ThreadPoolExecutor(4) as ex:
    for i, r in enumerate(ex.map(fetch, tiles)):
        if r.startswith("FAIL") or i % 25 == 0:
            print(i, r, flush=True)
