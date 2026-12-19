#!/usr/bin/env python3
"""Build data/fishing_spots.geojson: public fishing access points with dry,
unleased Crown land around them (at least a quarter of the ground within 500 m), within
a 5 h drive of Markham, joined to the fish species recorded for the waterbody
and to recent provincial stocking.

Sources (Land Information Ontario / Ontario GeoHub, Open Government Licence - Ontario):
Fishing Access Point, Aquatic Resource Area polygons, Fish Stocking Data for
Recreational Purposes, plus the land layers used by the map.
Needs iso_raw.json from build_drive_time.py for drive times. Needs numpy and Pillow.
"""
import io, json, math, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image

LIO = "https://ws.lioservices.lrc.gov.on.ca/arcgis2/rest/services/LIO_OPEN_DATA/"
STOCK = "https://services1.arcgis.com/TJH5KDher0W13Kgo/arcgis/rest/services/FishStockingDataForRecreationalPurposes/FeatureServer/0"
BBOX = "-84.5,43.4,-74.3,47.6"
MAX_HOURS = 5.0
SPORT = ["Brook Trout", "Lake Trout", "Rainbow Trout", "Brown Trout", "Splake", "Walleye", "Northern Pike", "Muskellunge",
         "Smallmouth Bass", "Largemouth Bass", "Yellow Perch", "Black Crappie", "Lake Whitefish", "Rock Bass",
         "Pumpkinseed", "Bluegill", "Brown Bullhead", "Channel Catfish", "Chinook Salmon", "Coho Salmon", "Burbot"]


def get(url, params):
    q = urllib.parse.urlencode(dict(params, f="json"))
    for a in range(5):
        try:
            d = json.load(urllib.request.urlopen(f"{url}/query?{q}", timeout=90))
            if "error" in d:
                raise RuntimeError(d["error"])
            return d
        except Exception as e:  # noqa
            err = e
            time.sleep(3 * (a + 1))
    raise err


def page(url, params, size):
    out, off = [], 0
    while True:
        d = get(url, dict(params, resultOffset=off, resultRecordCount=size))
        out += d["features"]
        if len(d["features"]) < size:
            return out
        off += size


def at(svc, layer, lon, lat, fields, dist=None):
    p = {"geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
         "spatialRel": "esriSpatialRelIntersects", "outFields": fields, "returnGeometry": "false"}
    if dist:
        p.update(distance=dist, units="esriSRUnit_Meter")
    return [f["attributes"] for f in get(f"{LIO}{svc}/MapServer/{layer}", p)["features"]]


# drive-time lookup from the OSRM grid
raw = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "iso_raw.json"))
glon, glat = np.array(raw["lons"]), np.array(raw["lats"])
Z = np.array([x if x is not None else 1e9 for x in raw["dur"]], float).reshape(len(glat), len(glon)) / 3600


def drive_hours(lon, lat):
    i = int(round((lat - glat[0]) / (glat[1] - glat[0]))); j = int(round((lon - glon[0]) / (glon[1] - glon[0])))
    if not (0 <= i < len(glat) and 0 <= j < len(glon)):
        return 99
    return float(Z[i, j])


pts = page(f"{LIO}LIO_Open07/MapServer/15", {"where": "1=1", "geometry": BBOX, "geometryType": "esriGeometryEnvelope",
           "inSR": 4326, "spatialRel": "esriSpatialRelIntersects", "outFields": "*", "outSR": 4326}, 1000)
print(len(pts), "access points in box")
pts = [p for p in pts if drive_hours(p["geometry"]["x"], p["geometry"]["y"]) <= MAX_HOURS]
print(len(pts), "within", MAX_HOURS, "h")

stock = page(STOCK, {"where": "Stocking_Year>=2020", "outFields": "Stocking_Year,Species,Waterbody_Location_Identifier,Number_of_Fish_Stocked", "returnGeometry": "false"}, 2000)
stocked = {}
for s in stock:
    a = s["attributes"]
    k = (a["Waterbody_Location_Identifier"] or "").strip()
    e = stocked.setdefault(k, {}).setdefault(a["Species"], [0, 0])
    e[0] = max(e[0], a["Stocking_Year"]); e[1] += a["Number_of_Fish_Stocked"] or 0
print(len(stocked), "stocked waterbodies since 2020")


def fill(c):
    return {"type": "simple", "symbol": {"type": "esriSFS", "style": "esriSFSSolid", "color": c,
            "outline": {"type": "esriSLS", "style": "esriSLSNull", "color": [0, 0, 0, 0], "width": 0}}}


def snapshot(svc, layers, lon, lat):
    """Have the map service paint a 1 km box around the point (80x80 px); layers = [(layerId, rgba)], drawn in order."""
    R = 6378137.0
    x = math.radians(lon) * R; y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * R
    h = HALF / math.cos(math.radians(lat))
    dyn = [{"id": i + 1, "source": {"type": "mapLayer", "mapLayerId": lid}, "drawingInfo": {"renderer": fill(c)}} for i, (lid, c) in enumerate(layers)]
    q = urllib.parse.urlencode({"bbox": f"{x-h},{y-h},{x+h},{y+h}", "bboxSR": 3857, "imageSR": 3857, "size": f"{PX},{PX}",
                                "dynamicLayers": json.dumps(dyn), "format": "png32", "transparent": "true", "f": "image"})
    for a in range(5):
        try:
            data = urllib.request.urlopen(f"{LIO}{svc}/MapServer/export?{q}", timeout=90).read()
            return np.array(Image.open(io.BytesIO(data)).convert("RGBA"))
        except Exception as e:  # noqa
            err = e
            time.sleep(3 * (a + 1))
    raise err


HALF, PX = 500, 80
yy, xx = np.mgrid[0:PX, 0:PX]
CIRCLE = (xx - PX / 2 + .5) ** 2 + (yy - PX / 2 + .5) ** 2 <= (PX / 2) ** 2


def check(p):
    lon, lat = p["geometry"]["x"], p["geometry"]["y"]
    a = p["attributes"]
    # Crown land painted green, then patented and leased land painted red on top
    land = snapshot("LIO_Open08", [(34, [0, 255, 0, 255]), (35, [255, 0, 0, 255]), (33, [255, 0, 0, 255])], lon, lat)
    crown = (land[..., 1] > 200) & (land[..., 0] < 60) & (land[..., 3] > 200)
    if (crown & CIRCLE).sum() < 0.1 * CIRCLE.sum():
        return None
    water = snapshot("LIO_Open01", [(25, [0, 0, 255, 255])], lon, lat)[..., 3] > 128
    park = snapshot("LIO_Open03", [(4, [0, 0, 255, 255]), (12, [0, 0, 255, 255])], lon, lat)[..., 3] > 128
    if park[PX // 2, PX // 2]:
        return None
    dry = (crown & ~water & ~park & CIRCLE).sum()
    ground = max((CIRCLE & ~water).sum(), 1)
    pct = round(100 * dry / ground)
    if dry < 0.1 * CIRCLE.sum() or pct < 25:
        return None
    cr = at("LIO_Open03", 2, lon, lat, "PROTECTED_AREA_NAME_ENG")
    wb = at("LIO_Open07", 2, lon, lat, "OFFICIAL_WATERBODY_NAME,CORPORATE_WATERBODY_NAME,WATERBODY_LID,WATERBODY_TYPE,FISH_SPECIES_SUMMARY,THERMAL_REGIME", 150)
    wb.sort(key=lambda w: (w["WATERBODY_TYPE"] != "Lake or Pond", not w["FISH_SPECIES_SUMMARY"]))
    w = wb[0] if wb else {}
    species = [s.strip() for s in (w.get("FISH_SPECIES_SUMMARY") or "").split(",")]
    sport = [s for s in SPORT if s in species]
    st = stocked.get((w.get("WATERBODY_LID") or "").strip(), {})
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(lon, 5), round(lat, 5)]}, "properties": {
        "name": a["SITE_NAME"], "type": a["FISHING_ACCESS_POINT_TYPE"], "parking": a["PARKING_PRESENCE_FLG"],
        "fee": a["USER_FEE_FLG"], "ownership": a["SITE_OWNERSHIP_TYPE"], "surface": a["MATERIAL_TYPE"],
        "water": w.get("OFFICIAL_WATERBODY_NAME") or w.get("CORPORATE_WATERBODY_NAME"), "thermal": w.get("THERMAL_REGIME"),
        "fish": sport, "stocked": {k: v for k, v in st.items()},
        "crown_pct": pct, "reserve": cr[0]["PROTECTED_AREA_NAME_ENG"] if cr else None, "hours": round(drive_hours(lon, lat), 1)}}


with ThreadPoolExecutor(8) as ex:
    feats = [f for f in ex.map(check, pts) if f]
print(len(feats), "on Crown land")
json.dump({"type": "FeatureCollection", "features": feats}, open("data/fishing_spots.geojson", "w"), separators=(",", ":"))
