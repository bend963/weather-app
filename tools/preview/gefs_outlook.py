"""Per-day ensemble spread of highs/lows for the 'how far out can you trust it' view."""
import json, sys
from zoneinfo import ZoneInfo
import numpy as np
sys.argv = [sys.argv[0], "/tmp/claude-0/gefs/raw.json"]
import importlib.util
spec = importlib.util.spec_from_file_location("gs", "/tmp/claude-0/gefs_serve.py"); gs = importlib.util.module_from_spec(spec); spec.loader.exec_module(gs)
TZ = {"orlando": "America/New_York", "kimball": "America/Chicago", "nyc": "America/New_York"}
f = lambda c: c * 9 / 5 + 32
out = {}
for city, fc in gs.SERIES.items():
    tz = ZoneInfo(TZ[city])
    dates = np.array([t.astimezone(tz).date() for t in fc.valid_times])
    days = []
    for d in sorted(set(dates)):
        m = dates == d
        if m.sum() < 18: continue
        hi = f(fc.temperature_c[:, m].max(1)); lo = f(fc.temperature_c[:, m].min(1))
        pop = float((fc.precip_mm[:, m].sum(1) > 0.25).mean())
        hp = np.percentile(hi, [10, 50, 90]); lp = np.percentile(lo, [10, 50, 90])
        spread_c = (hp[2] - hp[0]) * 5 / 9
        days.append({"date": d.isoformat(), "highs": [round(x, 1) for x in hi], "lows": [round(x, 1) for x in lo],
                     "hi": [round(x, 1) for x in hp], "lo": [round(x, 1) for x in lp], "pop": round(pop, 2),
                     "spread": round(hp[2] - hp[0], 1),
                     "agree": round(float(100 * np.exp(-max(spread_c - 1, 0) / 4)), 1)})
    out[city] = days
    print(city, [(x["date"][5:], x["spread"], x["agree"]) for x in days])
json.dump(out, open("/tmp/claude-0/gefs/outlook.json", "w"))
