"""Run the real WeatherNext API, but with forecasts from real NOAA GEFS members."""
import json, sys
from datetime import UTC, datetime, timedelta
import numpy as np
import uvicorn
from weather_api.forecast.providers import base
from weather_api.forecast.providers.mock import MockForecastProvider

RAW = json.load(open(sys.argv[1]))
INIT = datetime.strptime(RAW["date"] + RAW["cycle"], "%Y%m%d%H").replace(tzinfo=UTC)
H = 360
STEPS = RAW["steps"]; MEMBERS = RAW["members"]; CITIES = RAW["cities"]

def series(city):
    M, T = len(MEMBERS), H + 1
    hours = np.arange(T, dtype=float)
    out = {k: np.zeros((M, T)) for k in ("t", "td", "u", "v", "p", "c")}
    for m, mem in enumerate(MEMBERS):
        inst = {k: [] for k in ("t", "rh", "u", "v")}
        p_hourly = np.zeros(T); c_hourly = np.zeros(T)
        last = {}  # bucket start -> (end, value) for accumulations/averages
        for s in STEPS:
            rec = RAW["data"][f"{mem}|{s}"]
            def pt(key): return rec[key]["pts"][city]
            inst["t"].append(pt("2t|heightAboveGround") - 273.15)
            inst["rh"].append(pt("2r|heightAboveGround"))
            inst["u"].append(pt("10u|heightAboveGround")); inst["v"].append(pt("10v|heightAboveGround"))
            if "tp|surface" not in rec: continue
            a, b = map(int, rec["tp|surface"]["step"].split("-"))
            tp = pt("tp|surface"); tc = pt("tcc|atmosphere") / 100.0
            if a in last:  # same bucket as an earlier step: take the difference
                pe, ptp, ptc = last[a]
                inc_p = tp - ptp; avg_c = (tc * (b - a) - ptc * (pe - a)) / (b - pe); lo = pe
            else:
                inc_p = tp; avg_c = tc; lo = a
            last[a] = (b, tp, tc)
            n = b - lo
            p_hourly[lo + 1:b + 1] = max(inc_p, 0.0) / n  # hour ending at valid time
            c_hourly[lo + 1:b + 1] = min(max(avg_c, 0.0), 1.0)
        c_hourly[0] = c_hourly[1]
        st = np.array(STEPS, dtype=float)
        t = np.interp(hours, st, inst["t"]); rh = np.clip(np.interp(hours, st, inst["rh"]), 1, 100)
        a_, b_ = 17.625, 243.04
        al = np.log(rh / 100) + a_ * t / (b_ + t)
        out["t"][m] = t; out["td"][m] = b_ * al / (a_ - al)
        out["u"][m] = np.interp(hours, st, inst["u"]); out["v"][m] = np.interp(hours, st, inst["v"])
        out["p"][m] = p_hourly; out["c"][m] = c_hourly
    return base.EnsembleForecast(
        valid_times=[INIT + timedelta(hours=int(h)) for h in hours], lead_time_hours=hours,
        temperature_c=out["t"], dewpoint_c=out["td"], wind_u_mps=out["u"], wind_v_mps=out["v"],
        precip_mm=out["p"], cloud_cover=out["c"])

SERIES = {c: series(c) for c in CITIES}

def nearest(gp):
    return min(CITIES, key=lambda c: (CITIES[c][0] - gp.latitude) ** 2 + (CITIES[c][1] - gp.longitude) ** 2)

MockForecastProvider.model_name = "NOAA GEFS"
MockForecastProvider.latest_initializations = lambda self, count=1, now=None: [INIT]
MockForecastProvider.get_forecast = lambda self, gps, initialization_time=None: {gp.id: SERIES[nearest(gp)] for gp in gps}
MockForecastProvider.describe = lambda self: {"provider": "GEFS replay", "model": "NOAA GEFS", "members": len(MEMBERS)}

if __name__ == "__main__":
    for c, s in SERIES.items():
        print(c, "T now", np.round(s.temperature_c[:, 8].mean(), 1), "C; members", s.member_count, "tot precip mean", np.round(s.precip_mm.sum(1).mean(), 1))
    from weather_api.app import app
    uvicorn.run(app, host="127.0.0.1", port=8000)
