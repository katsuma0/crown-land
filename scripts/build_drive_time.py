#!/usr/bin/env python3
"""Build data/drive_time.geojson: 3/4/5 h drive-time contours from Markham.
Samples a grid with the public OSRM table API, then contours it. Needs numpy + matplotlib."""
import json,urllib.request,time,numpy as np
SRC=(-79.337,43.856)
lons=np.arange(-85.5,-73.9,0.125); lats=np.arange(41.8,49.6,0.09)
pts=[(float(x),float(y)) for y in lats for x in lons]
dur=[];snap=[]
for i in range(0,len(pts),150):
    ch=pts[i:i+150]
    c=";".join(f"{x:.4f},{y:.4f}" for x,y in [SRC]+ch)
    u=f"https://router.project-osrm.org/table/v1/driving/{c}?sources=0&annotations=duration"
    for a in range(5):
        try:
            d=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"isochrone-script"}),timeout=120));break
        except Exception as e: print(e);time.sleep(5)
    dur+=d["durations"][0][1:]; snap+=[w["distance"] for w in d["destinations"][1:]]
    time.sleep(1)
json.dump({"lons":lons.tolist(),"lats":lats.tolist(),"dur":dur,"snap":snap},open("iso_raw.json","w"))
print(len(dur))
import matplotlib;matplotlib.use("Agg")
import matplotlib.pyplot as plt
d=json.load(open("iso_raw.json"));lons=np.array(d["lons"]);lats=np.array(d["lats"])
Z=np.array([x if x is not None else 1e6 for x in d["dur"]],float).reshape(len(lats),len(lons))/3600
S=np.array(d["snap"]).reshape(Z.shape)
Z[S>12000]=99  # grid point far from any road (open water / roadless)
feats=[]
for h in (3,4,5):
    cs=plt.contour(lons,lats,Z,levels=[h])
    for seg in cs.allsegs[0]:
        if len(seg)<25: continue
        feats.append({"type":"Feature","properties":{"hours":h},"geometry":{"type":"LineString","coordinates":[[round(float(x),3),round(float(y),3)] for x,y in seg]}})
json.dump({"type":"FeatureCollection","features":feats},open("data/drive_time.geojson","w"),separators=(",",":"))
print(len(feats))
