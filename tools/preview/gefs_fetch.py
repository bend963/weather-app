"""Fetch NOAA GEFS 0.5deg ensemble members for a few points via byte ranges."""
import sys, json, concurrent.futures as cf, urllib.request, io, time
import numpy as np, eccodes
DATE, CYC = sys.argv[1], sys.argv[2]
OUT = sys.argv[3]
CITIES = {"orlando": (28.5384, -81.3789), "kimball": (43.7461, -98.9579), "nyc": (40.7128, -74.0060)}
WANT = {("TMP", "2 m above ground"), ("RH", "2 m above ground"), ("UGRD", "10 m above ground"),
        ("VGRD", "10 m above ground"), ("APCP", "surface"), ("TCDC", "entire atmosphere")}
MEMBERS = ["gec00"] + [f"gep{i:02d}" for i in range(1, 31)]
STEPS = list(range(0, 73, 3)) + list(range(78, 361, 6))
BASE = f"https://noaa-gefs-pds.s3.amazonaws.com/gefs.{DATE}/{CYC}/atmos/pgrb2ap5"

def get(url, rng=None, tries=7):
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"Range": f"bytes={rng[0]}-{rng[1]}"} if rng else {})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception:
            if k == tries - 1: raise
            time.sleep(2 ** k)

def weights(lat, lon):
    lon = lon % 360
    i = (90 - lat) / 0.5; j = lon / 0.5
    i0, j0 = int(np.floor(i)), int(np.floor(j)); di, dj = i - i0, j - j0
    return [(i0, j0, (1-di)*(1-dj)), (i0+1, j0, di*(1-dj)), (i0, (j0+1) % 720, (1-di)*dj), (i0+1, (j0+1) % 720, di*dj)]
W = {c: weights(*ll) for c, ll in CITIES.items()}

def job(mem, step):
    name = f"{mem}.t{CYC}z.pgrb2a.0p50.f{step:03d}"
    idx = get(f"{BASE}/{name}.idx").decode().strip().splitlines()
    rows = [l.split(":") for l in idx]
    starts = [int(r[1]) for r in rows]
    out = []
    for n, r in enumerate(rows):
        if (r[3], r[4]) in WANT:
            end = starts[n+1] - 1 if n + 1 < len(starts) else ""
            out.append((r[3], starts[n], end))
    # one request spanning all wanted messages
    lo = min(o[1] for o in out); hi = max(o[2] for o in out if o[2] != "")
    blob = get(f"{BASE}/{name}", (lo, hi))
    res = {}
    for _, st, en in out:
        g = eccodes.codes_new_from_message(blob[st - lo: en - lo + 1])
        key = (eccodes.codes_get(g, "shortName"), eccodes.codes_get(g, "typeOfLevel"))
        sr = eccodes.codes_get(g, "stepRange")
        vals = eccodes.codes_get_values(g).reshape(361, 720)
        eccodes.codes_release(g)
        res[f"{key[0]}|{key[1]}"] = {"step": sr, "pts": {c: float(sum(vals[i, j] * w for i, j, w in W[c])) for c in CITIES}}
    return mem, step, res

data = {}
t0 = time.time()
with cf.ThreadPoolExecutor(24) as ex:
    futs = [ex.submit(job, m, s) for m in MEMBERS for s in STEPS]
    for k, fu in enumerate(cf.as_completed(futs)):
        m, s, res = fu.result()
        data[f"{m}|{s}"] = res
        if k % 200 == 0: print(k, len(futs), round(time.time() - t0), flush=True)
json.dump({"date": DATE, "cycle": CYC, "cities": CITIES, "members": MEMBERS, "steps": STEPS, "data": data}, open(OUT, "w"))
print("done", round(time.time() - t0))
