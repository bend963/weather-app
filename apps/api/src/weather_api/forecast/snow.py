"""Snowfall from the forecast's liquid precipitation.

The models forecast precipitation as liquid water: rain and melted snow
together. Turning that into inches of snow takes two steps for every hour of
every scenario:

1. How much of it falls as snow. This uses the wet-bulb temperature, the
   temperature air cools to as precipitation evaporates into it, which is a
   better rain/snow divider than air temperature: in dry air snow reaches the
   ground at 35-37 °F. Wet-bulb at or below 0 °C is all snow, at or above
   1.5 °C all rain, and in between a linear mix.
2. How deep that snow is. The snow-to-liquid ratio follows the Kuchera rule
   (12:1 at -2 °C, rising 1 per degree colder, falling 2 per degree warmer),
   applied to the 2 m air temperature because that's the temperature the
   source publishes. It is kept to 5:1 (wet, near freezing) through 25:1
   (very cold, fluffy). This is snowfall, not what stays on the ground: warm
   ground melts some and old snow settles.

Scenarios. With real members (GEFS) each member is one scenario and keeps its
own temperature and precipitation together. WeatherNext publishes only
separate percentiles for each variable, not how they move together, so the
spread paths for temperature (with dewpoint) and for precipitation are crossed
as if independent: every temperature path with every precipitation path,
41 x 41 = 1,681 equally likely scenarios. Each path still holds its percentile
all day, as everywhere else in the app. Pairing path k with path k (what the
member-style code does elsewhere) would make the warmest scenario also the
wettest, which would bias snow low.
"""

from dataclasses import dataclass

import numpy as np

# Rain/snow split on wet-bulb temperature, °C.
ALL_SNOW_WET_BULB_C = 0.0
ALL_RAIN_WET_BULB_C = 1.5

# Snow-to-liquid ratio bounds.
MIN_RATIO = 5.0
MAX_RATIO = 25.0
_KUCHERA_PIVOT_C = 271.16 - 273.15  # -1.99 °C, where the ratio is 12:1

MM_PER_INCH = 25.4
# A day's or hour's snow counts as measurable at 0.1 in of depth (NWS).
MEASURABLE_SNOW_MM = 0.1 * MM_PER_INCH
# Measurable rain: 0.01 in of liquid, the PoP threshold.
MEASURABLE_RAIN_MM = 0.01 * MM_PER_INCH

SNOW_PERCENTILES = (10, 25, 50, 75, 90)


def wet_bulb_c(temperature_c: np.ndarray, dewpoint_c: np.ndarray) -> np.ndarray:
    """2 m wet-bulb temperature (Stull 2011), from temperature and dewpoint."""
    t = np.asarray(temperature_c, dtype=float)
    td = np.minimum(np.asarray(dewpoint_c, dtype=float), t)
    a, b = 17.625, 243.04
    rh = 100 * np.exp(a * td / (b + td) - a * t / (b + t))
    rh = np.clip(rh, 5.0, 99.0)  # Stull's fit is valid for 5-99 %
    tw = (
        t * np.arctan(0.151977 * np.sqrt(rh + 8.313659))
        + np.arctan(t + rh)
        - np.arctan(rh - 1.676331)
        + 0.00391838 * rh**1.5 * np.arctan(0.023101 * rh)
        - 4.686035
    )
    return np.minimum(tw, t)


def snow_fraction(temperature_c: np.ndarray, dewpoint_c: np.ndarray) -> np.ndarray:
    """Share of precipitation falling as snow, 0..1."""
    tw = wet_bulb_c(temperature_c, dewpoint_c)
    span = ALL_RAIN_WET_BULB_C - ALL_SNOW_WET_BULB_C
    return np.clip((ALL_RAIN_WET_BULB_C - tw) / span, 0.0, 1.0)


def snow_ratio(temperature_c: np.ndarray) -> np.ndarray:
    """Snow depth per unit of liquid (Kuchera rule on air temperature)."""
    t = np.asarray(temperature_c, dtype=float)
    below = _KUCHERA_PIVOT_C - t
    ratio = np.where(below >= 0, 12.0 + below, 12.0 + 2.0 * below)
    return np.clip(ratio, MIN_RATIO, MAX_RATIO)


@dataclass(frozen=True)
class Factors:
    """Per scenario-temperature and hour: snow share and depth per mm of liquid."""

    fraction: np.ndarray  # (S_t, T)
    depth_per_mm: np.ndarray  # (S_t, T): fraction * ratio


def factors(temperature_c: np.ndarray, dewpoint_c: np.ndarray) -> Factors:
    frac = snow_fraction(temperature_c, dewpoint_c)
    return Factors(fraction=frac, depth_per_mm=frac * snow_ratio(temperature_c))


@dataclass(frozen=True)
class Totals:
    """Per scenario: snow depth, snow liquid, rain liquid. Flat arrays, equal weights."""

    snow_mm: np.ndarray
    snow_liquid_mm: np.ndarray
    rain_mm: np.ndarray

    def summary(self) -> dict[str, object]:
        liquid = self.snow_liquid_mm + self.rain_mm
        total_liquid = float(liquid.sum())
        pct = np.percentile(self.snow_mm, SNOW_PERCENTILES)
        snow = self.snow_mm >= MEASURABLE_SNOW_MM - 1e-9
        rain = self.rain_mm >= MEASURABLE_RAIN_MM - 1e-9
        dry = liquid < MEASURABLE_RAIN_MM - 1e-9
        return {
            "snow_mm": {f"p{p}": _r(v) for p, v in zip(SNOW_PERCENTILES, pct, strict=True)},
            "snow_mean_mm": _r(self.snow_mm.mean()),
            # Share of the expected liquid that falls as snow; None with no precipitation.
            "snow_share": _r(float(self.snow_liquid_mm.sum()) / total_liquid)
            if total_liquid > 1e-6
            else None,
            "snow_chance": _r(snow.mean()),
            # At least 1 in, for heavier-snow wording.
            "snow_chance_1in": _r((self.snow_mm >= MM_PER_INCH - 1e-9).mean()),
            "rain_chance": _r(rain.mean()),
            "mix_chance": _r((snow & rain).mean()),
            "dry_chance": _r(dry.mean()),
        }


def scenario_totals(precip_mm: np.ndarray, f: Factors, *, crossed: bool) -> Totals:
    """Totals over the given hours (the last axis) for every scenario.

    precip_mm is (S_p, T); f is per temperature scenario (S_t, T). crossed
    pairs every temperature scenario with every precipitation scenario;
    otherwise scenario k uses row k of both (real members, S_t == S_p).
    """
    p = np.asarray(precip_mm, dtype=float)
    if crossed:
        snow = f.depth_per_mm @ p.T  # (S_t, S_p)
        snow_liquid = f.fraction @ p.T
        total = np.broadcast_to(p.sum(axis=1), snow_liquid.shape)
    else:
        snow = (f.depth_per_mm * p).sum(axis=1)
        snow_liquid = (f.fraction * p).sum(axis=1)
        total = p.sum(axis=1)
    rain = np.maximum(total - snow_liquid, 0.0)
    return Totals(snow.ravel(), snow_liquid.ravel(), np.asarray(rain).ravel())


def hourly_summaries(
    precip_mm: np.ndarray, f: Factors, *, crossed: bool
) -> list[dict[str, object]]:
    """Per-hour snow summaries, one dict per time step."""
    return [
        scenario_totals(precip_mm[:, i : i + 1], _hour(f, i), crossed=crossed).summary()
        for i in range(np.asarray(precip_mm).shape[1])
    ]


def _hour(f: Factors, i: int) -> Factors:
    return Factors(fraction=f.fraction[:, i : i + 1], depth_per_mm=f.depth_per_mm[:, i : i + 1])


def _r(x: float | np.floating) -> float:
    return round(float(x), 3)
