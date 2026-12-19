#!/usr/bin/env python3
"""Build data/stocked_lakes.json: recently stocked waters within a 5 h drive of
Markham that have Crown land on their shore, with how close a road gets.

Fish data (stocking, species, grades, zone rules, eating advisories) comes from
the exports of https://github.com/katsuma0/on-fish-data. Land, water and road
masks are painted by the Land Information Ontario map service around each lake.

Usage: python3 scripts/build_stocked_lakes.py [iso_raw.json] [path-or-URL of on-fish-data/exports]
Needs numpy, scipy, Pillow.
"""
import csv, io, json, math, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image
from scipy import ndimage

LIO = "https://ws.lioservices.lrc.gov.on.ca/arcgis2/rest/services/LIO_OPEN_DATA/"
ISO = sys.argv[1] if len(sys.argv) > 1 else "iso_raw.json"
SRC = (sys.argv[2] if len(sys.argv) > 2 else "https://raw.githubusercontent.com/katsuma0/on-fish-data/main/exports").rstrip("/")
MAX_HOURS, PX = 5.0, 128


def table(name):
    if SRC.startswith("http"):
        text = urllib.request.urlopen(f"{SRC}/{name}.csv", timeout=120).read().decode("utf-8")
    else:
        text = open(f"{SRC}/{name}.csv", encoding="utf-8").read()
    return list(csv.DictReader(io.StringIO(text)))


raw = json.load(open(ISO))
glon, glat = np.array(raw["lons"]), np.array(raw["lats"])
Z = np.array([x if x is not None else 1e9 for x in raw["dur"]], float).reshape(len(glat), len(glon)) / 3600


def drive_hours(lon, lat):
    i = int(round((lat - glat[0]) / (glat[1] - glat[0]))); j = int(round((lon - glon[0]) / (glon[1] - glon[0])))
    return float(Z[i, j]) if 0 <= i < len(glat) and 0 <= j < len(glon) else 99


def sym(c, line=False):
    if line:
        return {"type": "simple", "symbol": {"type": "esriSLS", "style": "esriSLSSolid", "color": c, "width": 1.5}}
    return {"type": "simple", "symbol": {"type": "esriSFS", "style": "esriSFSSolid", "color": c,
            "outline": {"type": "esriSLS", "style": "esriSLSNull", "color": [0, 0, 0, 0], "width": 0}}}


def snapshot(svc, layers, lon, lat, half):
    """Have the map service paint a box around the point; layers = [(layerId, rgba, is_line)]."""
    R = 6378137.0
    x = math.radians(lon) * R; y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * R
    h = half / math.cos(math.radians(lat))
    dyn = [{"id": i + 1, "source": {"type": "mapLayer", "mapLayerId": lid}, "drawingInfo": {"renderer": sym(c, ln)}} for i, (lid, c, ln) in enumerate(layers)]
    q = urllib.parse.urlencode({"bbox": f"{x-h},{y-h},{x+h},{y+h}", "bboxSR": 3857, "imageSR": 3857, "size": f"{PX},{PX}",
                                "dynamicLayers": json.dumps(dyn), "format": "png32", "transparent": "true", "f": "image"})
    for a in range(5):
        try:
            data = urllib.request.urlopen(f"{LIO}{svc}/MapServer/export?{q}", timeout=120).read()
            return np.array(Image.open(io.BytesIO(data)).convert("RGBA"))
        except Exception as e:  # noqa
            err = e
            time.sleep(3 * (a + 1))
    raise err


def survey(r):
    lon, lat = float(r["longitude"]), float(r["latitude"])
    area = float(r["surface_area_ha"] or 0) * 1e4
    half = min(max(1.8 * math.sqrt(area / math.pi) + 450, 700), 3200)   # metres from the lake point to the box edge
    m = 2 * half / PX                                                   # metres per pixel
    water = snapshot("LIO_Open01", [(25, [0, 0, 255, 255], False)], lon, lat, half)[..., 3] > 128
    if not water.any():
        return None
    # the lake itself: the water body under (or nearest to) the lake point
    lab, _ = ndimage.label(water)
    d, idx = ndimage.distance_transform_edt(lab == 0, return_indices=True)
    c = PX // 2
    lake = lab == lab[idx[0][c, c], idx[1][c, c]]
    if d[c, c] * m > 400:
        return None
    dist = ndimage.distance_transform_edt(~lake) * m                    # metres from this lake's shore
    shore = (dist > 0) & (dist <= max(250, 2 * m)) & ~water
    if shore.sum() < 8:
        return None
    land = snapshot("LIO_Open08", [(34, [0, 255, 0, 255], False), (35, [255, 0, 0, 255], False), (33, [255, 0, 0, 255], False)], lon, lat, half)
    crown = (land[..., 1] > 200) & (land[..., 0] < 60) & (land[..., 3] > 200)
    park = snapshot("LIO_Open03", [(4, [0, 0, 255, 255], False), (12, [0, 0, 255, 255], False)], lon, lat, half)[..., 3] > 128
    dry = crown & ~water & ~park
    pct = round(100 * (dry & shore).sum() / shore.sum())
    if pct < 25 or (park & shore).sum() > 0.5 * shore.sum():
        return None
    road = snapshot("LIO_Open09", [(0, [0, 0, 0, 255], True), (18, [0, 0, 0, 255], True)], lon, lat, half)[..., 3] > 100
    road_m = int(round(dist[road].min() / 10) * 10) if road.any() else None
    # closest a road gets to the lake while touching dry Crown land
    on_crown = road & ndimage.binary_dilation(dry, iterations=1)
    crown_road_m = int(round(dist[on_crown].min() / 10) * 10) if on_crown.any() else None
    return pct, road_m, crown_road_m, int(round(m))


lakes = [r for r in table("lake_report_card") if r["latitude"] and int(r["stocking_events_recent"] or 0) > 0]
lakes = [r for r in lakes if drive_hours(float(r["longitude"]), float(r["latitude"])) <= MAX_HOURS]
print(len(lakes), "recently stocked waters within", MAX_HOURS, "h")

regs = {}
for r in table("zone_regulations"):
    regs.setdefault(r["fmz_id"], {})[r["species_name"]] = [r["season_text"], r["sport_limit"], r["conservation_limit"]]
last = {}   # (lid, species) -> [last year, fish in the last 10 years of data]
ev = table("stocking_events")
newest = max(int(e["stocking_year"]) for e in ev)
for e in ev:
    if e["waterbody_lid"] and int(e["stocking_year"]) > newest - 10:
        v = last.setdefault((e["waterbody_lid"], e["species_name"]), [0, 0])
        v[0] = max(v[0], int(e["stocking_year"])); v[1] += int(float(e["fish_count"] or 0))
access = {}
for a in table("access_points"):
    v = access.setdefault(a["waterbody_lid"], [0, 0])
    v[0] += 1; v[1] |= a["has_parking"] == "Yes"

with ThreadPoolExecutor(8) as ex:
    res = list(ex.map(survey, lakes))

out, used = [], {}
for r, s in zip(lakes, res):
    if not s:
        continue
    lid, fmz = r["waterbody_lid"], r["fmz_id"]
    stocked = [[sp, *last[(lid, sp)]] for sp in (x.strip() for x in r["species_stocked_recent"].split(",")) if (lid, sp) in last]
    for sp, *_ in stocked:
        if sp in regs.get(fmz, {}):
            used.setdefault(fmz, {})[sp] = regs[fmz][sp]
    acc = access.get(lid, [0, 0])
    out.append({"lid": lid, "name": r["waterbody_name"], "lat": float(r["latitude"]), "lon": float(r["longitude"]), "fmz": fmz,
                "township": r["township"], "area": float(r["surface_area_ha"]) if r["surface_area_ha"] else None,
                "depth": float(r["max_depth_m"]) if r["max_depth_m"] else None, "grade": r["grade"], "score": int(r["fishing_score"] or 0),
                "sport": r["sport_species"], "stocked": stocked, "launches": acc[0], "parking": bool(acc[1]),
                "exceptions": int(r["exception_rules"] or 0), "sanctuary": r["has_sanctuary"] == "t",
                "meals": float(r["avg_meals_general"]) if r["avg_meals_general"] else None,
                "crown": s[0], "road": s[1], "crownRoad": s[2], "res": s[3],
                "hours": round(drive_hours(float(r["longitude"]), float(r["latitude"])), 1)})
print(len(out), "with Crown shoreline")
json.dump({"stockingThrough": newest, "regs": used, "lakes": out}, open("data/stocked_lakes.json", "w"), separators=(",", ":"))
