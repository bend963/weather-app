"""Render a radar loop for each preview city as an animated GIF (base64 in JSON).

The shared preview page can't load images from radar.weather.gov, so the loop is
built here from the same NWS data: Level III super-resolution base reflectivity
(N0B) on the public unidata-nexrad-level3 S3 bucket, about one scan every 5 minutes.
County and state lines come from the basemap-data package.

  radar_frames.py OUT_DIR       writes OUT_DIR/radar.json  {SITE: {gif, latest_utc, frames}}

Needs metpy, matplotlib, pillow, shapely, pyshp and basemap-data (refresh.sh installs them).
"""
import base64, io, json, os, re, sys, urllib.request
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import shapefile
from metpy.io import Level3File
from metpy.plots import ctables
from PIL import Image
from shapely.geometry import shape
from shapely.ops import unary_union
import mpl_toolkits

OUT = sys.argv[1]
BUCKET = "https://unidata-nexrad-level3.s3.amazonaws.com"
# site -> (city label, lat, lon, time zone); site ids match lib/radar.ts's nearest pick.
CITIES = {
    "KMLB": ("Orlando", 28.5384, -81.3789, "America/New_York"),
    "KFSD": ("Kimball", 43.7461, -98.9579, "America/Chicago"),
    "KDIX": ("New York", 40.7128, -74.0060, "America/New_York"),
}
HALF_KM = 170  # half the map width, centered on the city
FRAMES = 12  # about an hour of scans
KM_LAT = 110.57

data_dir = next(os.path.join(p, "basemap_data") for p in mpl_toolkits.__path__ if os.path.isdir(os.path.join(p, "basemap_data")))
counties = shapefile.Reader(os.path.join(data_dir, "UScounties"), encoding="latin-1")
fields = [f[0] for f in counties.fields[1:]]
state_key = next(k for k in ("STATE_FIPS", "STATE", "STATE_NAME") if k in fields)
county_shapes = [(rec[state_key], shp) for rec, shp in zip(counties.records(), counties.shapes())]
norm, cmap = ctables.registry.get_with_steps("NWSReflectivity", 5, 5)


def get(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read()


def latest_keys(site, now):
    keys = []
    for day in (now - timedelta(days=1), now):
        prefix = f"{site[1:]}_N0B_{day:%Y_%m_%d}"
        xml = get(f"{BUCKET}/?list-type=2&prefix={prefix}").decode()
        keys += re.findall(r"<Key>([^<]+)</Key>", xml)
    # A few spares, in case a scan in the window is truncated or corrupt.
    return sorted(keys)[-(FRAMES + 6):]


def to_xy(lon, lat, lon0, lat0):
    return (np.asarray(lon) - lon0) * 111.32 * np.cos(np.radians(lat0)), (np.asarray(lat) - lat0) * KM_LAT


def outlines(lon0, lat0):
    """County and state lines near the city, as lists of (x, y) km arrays."""
    pad = (HALF_KM + 60) / KM_LAT
    near = [(st, s) for st, s in county_shapes
            if s.bbox[0] < lon0 + 2 * pad and s.bbox[2] > lon0 - 2 * pad and s.bbox[1] < lat0 + pad and s.bbox[3] > lat0 - pad]

    def lines(geom):
        polys = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
        for p in polys:
            for ring in [p.exterior, *p.interiors]:
                lon, lat = np.array(ring.coords).T
                yield to_xy(lon, lat, lon0, lat0)

    county_lines = [xy for _, s in near for xy in lines(shape(s.__geo_interface__).buffer(0))]
    by_state = {}
    for st, s in near:
        by_state.setdefault(st, []).append(shape(s.__geo_interface__).buffer(0))
    state_lines = [xy for geoms in by_state.values() for xy in lines(unary_union(geoms))]
    return county_lines, state_lines


def frame(raw, site, lines, city):
    name, clat, clon, tz = city
    f = Level3File(io.BytesIO(raw))
    block = f.sym_block[0][0]
    # Below 10 dBZ is mostly clutter, insects and haze; the NWS loop shows it, but it reads as noise at this size.
    dbz = np.ma.masked_less(f.map_data(block["data"]), 10)
    dbz = np.ma.masked_invalid(dbz)
    az = np.radians(np.array(block["start_az"] + [block["end_az"][-1]]))
    rng = np.linspace(0, f.max_range, dbz.shape[-1] + 1)
    # Radar-relative km, shifted so the city is at the origin.
    cx, cy = to_xy(clon, clat, f.lon, f.lat)
    x = rng * np.sin(az[:, None]) - cx
    y = rng * np.cos(az[:, None]) - cy

    fig = plt.figure(figsize=(6, 5.5), dpi=100, facecolor="#f3f4f6")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_facecolor("#f3f4f6")
    ax.pcolormesh(x, y, dbz, norm=norm, cmap=cmap, shading="flat", rasterized=True)
    county_lines, state_lines = lines
    for lx, ly in county_lines:
        ax.plot(lx, ly, color="#9aa3ad", lw=0.4)
    for lx, ly in state_lines:
        ax.plot(lx, ly, color="#4b5560", lw=1.1)
    ax.plot(0, 0, "o", ms=6, mfc="#111", mec="white", mew=1.5)
    ax.annotate(name, (0, 0), xytext=(7, 6), textcoords="offset points", fontsize=11, weight="bold", color="#111")
    when = f.metadata["vol_time"].replace(tzinfo=UTC).astimezone(ZoneInfo(tz))
    stamp = when.strftime("%-I:%M %p %Z")
    ax.text(0.03, 0.965, f"{site}  {stamp}", transform=ax.transAxes, va="top", fontsize=11, color="#111",
            bbox=dict(boxstyle="round,pad=0.35", fc="white", ec="#c9ced4", lw=0.6))
    # Light-to-heavy key, using the same colors as the map.
    key = fig.add_axes([0.66, 0.03, 0.31, 0.035])
    levels = np.arange(10, 66, 5)
    key.imshow(levels[None, :], cmap=cmap, norm=norm, aspect="auto")
    key.set_xticks([0, len(levels) - 1], ["Light", "Heavy"], fontsize=9)
    key.tick_params(length=0, pad=2)
    key.set_yticks([])
    for side in key.spines.values():
        side.set_edgecolor("#c9ced4")
    ax.set_xlim(-HALF_KM, HALF_KM)
    ax.set_ylim(-HALF_KM * 5.5 / 6, HALF_KM * 5.5 / 6)
    ax.set_axis_off()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=100)
    plt.close(fig)
    return Image.open(buf).convert("RGB"), f.metadata["vol_time"].replace(tzinfo=UTC)


def main():
    now = datetime.now(UTC)
    out = {}
    for site, city in CITIES.items():
        keys = latest_keys(site, now)
        if not keys:
            print("no scans for", site)
            continue
        lines = outlines(city[2], city[1])
        frames, times = [], []
        for k in keys:
            try:
                img, t = frame(get(f"{BUCKET}/{k}"), site, lines, city)
            except Exception as e:  # a corrupt scan shouldn't sink the whole loop
                print("skipping", k, type(e).__name__, e)
                continue
            frames.append(img.quantize(colors=96, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
            times.append(t)
        frames, times = frames[-FRAMES:], times[-FRAMES:]
        if not frames:
            print("no readable scans for", site)
            continue
        buf = io.BytesIO()
        durations = [450] * (len(frames) - 1) + [1800]
        frames[0].save(buf, format="GIF", save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
        out[site] = {"gif": base64.b64encode(buf.getvalue()).decode(), "latest_utc": times[-1].isoformat(),
                     "first_utc": times[0].isoformat(), "frames": len(frames), "tz": city[3]}
        print(site, len(frames), "frames", round(len(buf.getvalue()) / 1024), "KB", times[-1].isoformat())
    json.dump(out, open(os.path.join(OUT, "radar.json"), "w"))


main()
