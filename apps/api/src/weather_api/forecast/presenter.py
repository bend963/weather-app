"""Shape SI forecast data into the API response, in the caller's units.

This is the only place units are converted and the only place forecast
uncertainty is put into words. The wording is deterministic and template
based, not generated.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from weather_api import schemas
from weather_api.forecast.conditions import (
    Condition,
    feels_like,
    is_daytime,
    precip_kind,
    relative_humidity,
    sky_condition,
)
from weather_api.forecast.confidence import level_for
from weather_api.forecast.current import CurrentConditionsProvider, NearestForecastHour
from weather_api.forecast.observations import Observation
from weather_api.forecast.read_model import DailyPoint, GridForecast, HourlyPoint, RunInfo
from weather_api.units import (
    cardinal_direction,
    convert_precipitation,
    convert_temperature,
    convert_wind,
)

# Rain outlook: a window opens at the first hour at or above LIKELY and stays
# open while hours remain at or above CONTINUE.
RAIN_LIKELY_PROBABILITY = 0.4
RAIN_CONTINUE_PROBABILITY = 0.25
RAIN_OUTLOOK_HOURS = 7 * 24

# A day's rain or showers icon needs a real chance of measurable rain, not just
# a trace: Florida-style damp days give 0.01 in chances almost every day at
# long range. The icon uses the chance of at least this much over the day.
DAILY_ICON_RAIN_MM = 0.05 * 25.4

# The day drawer's times of day (local hours). Each also owns the four-hour
# block around it for its rain total: 6-10 AM, 10 AM-2 PM, 2-6 PM, 6-10 PM.
DAY_PERIOD_HOURS = (8, 12, 16, 20)
DAY_PERIOD_BLOCK_HOURS = 4


def daily_icon_rain_chance(
    member_precip_mm: list[float] | None, fallback: float | None
) -> float | None:
    """Chance the day's total reaches DAILY_ICON_RAIN_MM, from the member totals."""
    if not member_precip_mm:
        return fallback
    hits = sum(1 for x in member_precip_mm if x >= DAILY_ICON_RAIN_MM - 1e-9)
    return hits / len(member_precip_mm)


@dataclass(frozen=True)
class Presentation:
    units: schemas.Units
    latitude: float
    longitude: float
    timezone: str


def model_run(run: RunInfo) -> schemas.ModelRun:
    return schemas.ModelRun(
        id=run.id,
        model=run.model,
        initialization_time=run.initialization_time,
        ingested_at=run.ingested_at,
        forecast_horizon_hours=run.forecast_horizon_hours,
        status=run.status,
    )


class ForecastPresenter:
    def __init__(
        self,
        p: Presentation,
        current_provider: CurrentConditionsProvider | None = None,
    ) -> None:
        self.p = p
        self.tz = ZoneInfo(p.timezone)
        self.current_provider = current_provider or NearestForecastHour()

    # --- unit helpers -------------------------------------------------------

    def t(self, c: float | None) -> float | None:
        return convert_temperature(c, self.p.units.temperature)

    def mm(self, v: float | None) -> float | None:
        return convert_precipitation(v, self.p.units.precipitation)

    def w(self, v: float | None) -> float | None:
        return convert_wind(v, self.p.units.wind)

    def local(self, dt: datetime) -> datetime:
        return dt.astimezone(self.tz)

    # --- sections ----------------------------------------------------------

    def hourly(self, h: HourlyPoint) -> schemas.HourlyForecast:
        return schemas.HourlyForecast(
            time=self.local(h.forecast_time),
            lead_time_hours=h.lead_time_hours,
            temperature=schemas.Range(
                p10=self.t(h.temperature_p10_c),
                p50=self.t(h.temperature_p50_c),
                p90=self.t(h.temperature_p90_c),
            ),
            feels_like=self.t(
                feels_like(h.temperature_p50_c, h.dewpoint_p50_c, h.wind_speed_p50_mps)
            ),
            dewpoint=self.t(h.dewpoint_p50_c),
            wind_speed=schemas.Spread(
                p50=self.w(h.wind_speed_p50_mps), p90=self.w(h.wind_speed_p90_mps)
            ),
            wind_direction_deg=h.wind_direction_deg,
            wind_direction=cardinal_direction(h.wind_direction_deg),
            precip_probability=h.precip_probability,
            precip_amount=schemas.Spread(
                p50=self.mm(h.precip_p50_mm), p90=self.mm(h.precip_p90_mm)
            ),
            precip_exceedance=h.raw_summary.get("precip_exceedance"),
            snowfall=self.snowfall(h.raw_summary.get("snow")),
            cloud_cover=h.cloud_cover_p50,
            condition=self._hour_condition(h),
            confidence=schemas.Confidence(
                score=_round(h.confidence_score), level=level_for(h.confidence_score)
            ),
        )

    def _hour_condition(self, h: HourlyPoint) -> schemas.Condition:
        c = sky_condition(
            cloud_cover=h.cloud_cover_p50,
            precip_probability=h.precip_probability,
            precip_amount_mm=h.raw_summary.get("precip_mean_mm", h.precip_p50_mm),
            temperature_c=h.temperature_p50_c,
            daytime=is_daytime(self.p.latitude, self.p.longitude, h.forecast_time),
            snow_share=_snow_share(h.raw_summary),
        )
        return schemas.Condition(code=c.code, label=c.label)

    def day_periods(self, forecast: GridForecast) -> dict[date, list[schemas.DayPeriod]]:
        """8 AM, noon, 4 PM and 8 PM snapshots for every local day the forecast covers."""
        by_time = {h.forecast_time: h for h in forecast.hourly}
        if not by_time:
            return {}
        first, last = min(by_time), max(by_time)
        days = sorted({self.local(t).date() for t in by_time})
        out: dict[date, list[schemas.DayPeriod]] = {}
        half = timedelta(hours=DAY_PERIOD_BLOCK_HOURS / 2)
        for day in days:
            periods = []
            for hour in DAY_PERIOD_HOURS:
                at = datetime.combine(day, datetime.min.time(), self.tz) + timedelta(hours=hour)
                h = by_time.get(at)  # aware datetimes hash by instant
                if h is None:
                    continue
                block_start, block_end = at - half, at + half
                if block_start < first - timedelta(hours=1) or block_end > last:
                    continue
                # Each hourly value is the hour ending at forecast_time.
                block = [p for t, p in by_time.items() if block_start < t <= block_end]
                periods.append(self._day_period(h, at, block_start, block_end, block))
            if periods:
                out[day] = periods
        return out

    def _day_period(
        self,
        h: HourlyPoint,
        at: datetime,
        block_start: datetime,
        block_end: datetime,
        block: list[HourlyPoint],
    ) -> schemas.DayPeriod:
        humidity = (
            round(relative_humidity(h.temperature_p50_c, h.dewpoint_p50_c))
            if h.dewpoint_p50_c is not None
            else None
        )
        # The median of the block's total. WeatherNext's spread paths move
        # through the same percentile every hour, so the median path's total
        # is the sum of the hourly medians.
        medians = [p.precip_p50_mm for p in block if p.precip_p50_mm is not None]
        pops = [p.precip_probability for p in block if p.precip_probability is not None]
        return schemas.DayPeriod(
            time=self.local(at),
            temperature=self.t(h.temperature_p50_c),
            dewpoint=self.t(h.dewpoint_p50_c),
            humidity=humidity,
            cloud_cover=h.cloud_cover_p50,
            precip_median=self.mm(sum(medians)) if medians else None,
            precip_probability=max(pops) if pops else None,
            rain_start=self.local(block_start),
            rain_end=self.local(block_end),
            condition=self._hour_condition(h),
        )

    def daily(
        self, d: DailyPoint, periods: list[schemas.DayPeriod] | None = None
    ) -> schemas.DailyForecast:
        raw = d.raw_summary
        c = sky_condition(
            cloud_cover=raw.get("daytime_cloud_cover_p50"),
            precip_probability=daily_icon_rain_chance(
                raw.get("member_precip_mm"), d.precip_probability
            ),
            precip_amount_mm=d.precip_p50_mm,
            # Runs ingested before snowfall was worked out fall back to the
            # day's median high.
            temperature_c=d.high_p50_c,
            hours=24,
            snow_share=_snow_share(raw),
        )
        dist = raw.get("high_distribution_c")
        return schemas.DailyForecast(
            date=d.local_date,
            high=schemas.Range(
                p10=self.t(d.high_p10_c), p50=self.t(d.high_p50_c), p90=self.t(d.high_p90_c)
            ),
            low=schemas.Range(
                p10=self.t(d.low_p10_c), p50=self.t(d.low_p50_c), p90=self.t(d.low_p90_c)
            ),
            precip_probability=d.precip_probability,
            precip_amount=schemas.Spread(
                p50=self.mm(d.precip_p50_mm), p90=self.mm(d.precip_p90_mm)
            ),
            precip_exceedance=raw.get("precip_exceedance"),
            snowfall=self.snowfall(raw.get("snow")),
            wind_max=schemas.Spread(p50=self.w(d.wind_max_p50_mps), p90=self.w(d.wind_max_p90_mps)),
            condition=schemas.Condition(code=c.code, label=c.label),
            confidence=self._day_confidence(d),
            high_distribution=(
                schemas.Distribution(
                    edges=[self.t(e) or 0.0 for e in dist["edges"]], counts=dist["counts"]
                )
                if dist
                else None
            ),
            member_highs=self._members(raw.get("member_highs_c")),
            member_lows=self._members(raw.get("member_lows_c")),
            member_precip=self._members_precip(raw.get("member_precip_mm")),
            member_dewpoints=self._members(raw.get("member_dewpoints_c")),
            member_feels_highs=self._members(raw.get("member_feels_highs_c")),
            member_feels_lows=self._members(raw.get("member_feels_lows_c")),
            hours_covered=raw.get("hours_covered"),
            members=raw.get("members"),
            from_percentiles=bool(raw.get("from_percentiles")),
            periods=periods or [],
        )

    def snowfall(self, s: dict | None) -> schemas.Snowfall | None:  # type: ignore[type-arg]
        if not s:
            return None
        metric = self.p.units.precipitation == "mm"
        pct = s.get("snow_mm") or {}

        def depth(mm: float | None) -> float | None:
            if mm is None:
                return None
            return round(mm / 10, 1) if metric else round(mm / 25.4, 1)

        return schemas.Snowfall(
            unit="cm" if metric else "in",
            p10=depth(pct.get("p10")),
            p25=depth(pct.get("p25")),
            p50=depth(pct.get("p50")),
            p75=depth(pct.get("p75")),
            p90=depth(pct.get("p90")),
            mean=depth(s.get("snow_mean_mm")),
            chance=s.get("snow_chance"),
            chance_1in=s.get("snow_chance_1in"),
            rain_chance=s.get("rain_chance"),
            mix_chance=s.get("mix_chance"),
            dry_chance=s.get("dry_chance"),
            snow_share=s.get("snow_share"),
        )

    def _members_precip(self, values_mm: list[float] | None) -> list[float] | None:
        if not values_mm:
            return None
        return [self.mm(v) or 0.0 for v in values_mm]

    def _members(self, values_c: list[float] | None) -> list[float] | None:
        if not values_c:
            return None
        # Tenths, not whole degrees: these are drawn as lines, not read as numbers.
        return [round(convert_temperature(v, self.p.units.temperature) or 0.0, 1) for v in values_c]

    def _day_confidence(self, d: DailyPoint) -> schemas.DayConfidence:
        unit = f"°{self.p.units.temperature}"
        t_level = level_for(d.temperature_agreement)
        p_level = level_for(d.precip_agreement)
        lo, mid, hi = (_whole(self.t(x)) for x in (d.high_p10_c, d.high_p50_c, d.high_p90_c))

        if lo is None or hi is None or lo == hi:
            temp_text = f"High near {mid}{unit}"
        elif t_level == "high":
            temp_text = f"{lo}–{hi}{unit} likely"
        elif t_level == "medium":
            temp_text = f"Most likely {mid}{unit}, could be {lo}–{hi}{unit}"
        else:
            temp_text = f"Members disagree: highs anywhere from {lo} to {hi}{unit}"

        pop = d.precip_probability or 0.0
        if p_level == "high":
            rain_text = "Rain likely; members agree" if pop >= 0.5 else "Members agree it stays dry"
        elif p_level == "medium":
            rain_text = "Rain more likely than not" if pop >= 0.5 else "Some members show rain"
        else:
            rain_text = "Ensemble members disagree"

        return schemas.DayConfidence(
            overall=schemas.Confidence(
                score=_round(d.confidence_score), level=level_for(d.confidence_score)
            ),
            temperature=schemas.Confidence(score=_round(d.temperature_agreement), level=t_level),
            precipitation=schemas.Confidence(score=_round(d.precip_agreement), level=p_level),
            temperature_summary=temp_text,
            precipitation_summary=rain_text,
        )

    def current(
        self, forecast: GridForecast, now: datetime, observation: Observation | None = None
    ) -> schemas.CurrentConditions | None:
        if observation is not None:
            return self.observed(observation, forecast, now)
        cur = self.current_provider.current(forecast.hourly, now)
        if cur is None:
            return None
        nearest = min(
            forecast.hourly, key=lambda h: abs((h.forecast_time - cur.time).total_seconds())
        )
        humidity = (
            round(relative_humidity(cur.temperature_c, cur.dewpoint_c))
            if cur.dewpoint_c is not None
            else None
        )
        return schemas.CurrentConditions(
            source=cur.source,
            time=self.local(cur.time),
            temperature=self.t(cur.temperature_c),
            feels_like=self.t(feels_like(cur.temperature_c, cur.dewpoint_c, cur.wind_speed_mps)),
            dewpoint=self.t(cur.dewpoint_c),
            humidity=humidity,
            wind_speed=self.w(cur.wind_speed_mps),
            wind_direction_deg=cur.wind_direction_deg,
            wind_direction=cardinal_direction(cur.wind_direction_deg),
            cloud_cover=cur.cloud_cover,
            precip_probability=cur.precip_probability,
            condition=self._hour_condition(nearest),
        )

    def observed(
        self, obs: Observation, forecast: GridForecast, now: datetime
    ) -> schemas.CurrentConditions:
        """Now, from a live station reading. The forecast hour fills what the station lacks."""
        nearest = (
            min(forecast.hourly, key=lambda h: abs((h.forecast_time - now).total_seconds()))
            if forecast.hourly
            else None
        )
        cloud = obs.cloud_cover
        if cloud is None and nearest is not None:
            cloud = nearest.cloud_cover_p50
        humidity = obs.humidity
        if humidity is None and obs.dewpoint_c is not None:
            humidity = relative_humidity(obs.temperature_c, obs.dewpoint_c)
        feels = obs.feels_like_c
        if feels is None:
            feels = feels_like(obs.temperature_c, obs.dewpoint_c, obs.wind_speed_mps)
        condition = observed_condition(
            obs, cloud, is_daytime(self.p.latitude, self.p.longitude, obs.time)
        )
        return schemas.CurrentConditions(
            source="observation",
            time=self.local(obs.time),
            station=schemas.ObservationStation(
                id=obs.station.id,
                name=obs.station.name,
                distance_km=round(obs.station.distance_km, 1),
            ),
            temperature=self.t(obs.temperature_c),
            feels_like=self.t(feels),
            dewpoint=self.t(obs.dewpoint_c),
            humidity=round(humidity) if humidity is not None else None,
            wind_speed=self.w(obs.wind_speed_mps),
            wind_direction_deg=obs.wind_direction_deg,
            wind_direction=cardinal_direction(obs.wind_direction_deg),
            wind_gust=self.w(obs.wind_gust_mps),
            cloud_cover=cloud,
            precip_probability=nearest.precip_probability if nearest is not None else None,
            condition=schemas.Condition(code=condition.code, label=condition.label),
        )

    def rain_outlook(self, forecast: GridForecast, now: datetime) -> schemas.RainOutlook:
        upcoming = [
            h
            for h in forecast.hourly
            if now - timedelta(hours=1)
            < h.forecast_time
            <= now + timedelta(hours=RAIN_OUTLOOK_HOURS)
        ]
        horizon = len(upcoming)
        days = max(1, round(horizon / 24))

        start_index = next(
            (
                i
                for i, h in enumerate(upcoming)
                if (h.precip_probability or 0) >= RAIN_LIKELY_PROBABILITY
            ),
            None,
        )
        if start_index is None:
            peak = max((h.precip_probability or 0 for h in upcoming), default=0.0)
            summary = (
                f"No rain likely in the next {days} days"
                if peak < 0.15
                else f"Low chance of rain in the next {days} days (at most {round(peak * 100)}%)"
            )
            return schemas.RainOutlook(next_rain=None, summary=summary, horizon_hours=horizon)

        end_index = start_index
        while (
            end_index + 1 < len(upcoming)
            and (upcoming[end_index + 1].precip_probability or 0) >= RAIN_CONTINUE_PROBABILITY
        ):
            end_index += 1
        window = upcoming[start_index : end_index + 1]
        peak = max(h.precip_probability or 0 for h in window)
        # Expected amount: the ensemble mean is additive across hours.
        expected = sum(h.raw_summary.get("precip_mean_mm", 0.0) for h in window)
        # High-end scenario: the wettest 10% of members' totals for the day(s)
        # the window falls on.
        window_dates = {self.local(h.forecast_time).date() for h in window}
        day_p90 = [d.precip_p90_mm or 0.0 for d in forecast.daily if d.local_date in window_dates]
        high_end = max([expected, *day_p90])

        # Each hourly value is the hour *ending* at forecast_time.
        start = self.local(window[0].forecast_time - timedelta(hours=1))
        end = self.local(window[-1].forecast_time)
        return schemas.RainOutlook(
            next_rain=schemas.RainWindow(
                start=start,
                end=end,
                peak_probability=round(peak, 2),
                expected_amount=self.mm(expected),
                high_end_amount=self.mm(high_end),
            ),
            summary=f"{_window_kind(window)} likely {_describe_window(start, end, self.local(now))}",
            horizon_hours=horizon,
        )

    def summary(self, forecast: GridForecast, now: datetime) -> schemas.Summary:
        next_day = [
            h for h in forecast.hourly if now < h.forecast_time <= now + timedelta(hours=24)
        ]
        if not next_day:
            return schemas.Summary(
                next_24h_high=None,
                next_24h_low=None,
                next_24h_max_precip_probability=None,
                next_24h_expected_precip=None,
                members=None,
            )
        return schemas.Summary(
            next_24h_high=self.t(max(h.temperature_p50_c for h in next_day)),
            next_24h_low=self.t(min(h.temperature_p50_c for h in next_day)),
            next_24h_max_precip_probability=max(h.precip_probability or 0 for h in next_day),
            next_24h_expected_precip=self.mm(
                sum(h.raw_summary.get("precip_mean_mm", 0.0) for h in next_day)
            ),
            members=next_day[0].raw_summary.get("members"),
            from_percentiles=bool(next_day[0].raw_summary.get("from_percentiles")),
        )


def select_hours(forecast: GridForecast, now: datetime, hours: int) -> list[HourlyPoint]:
    """Hours from the current hour onward."""
    start = now.replace(minute=0, second=0, microsecond=0)
    return [h for h in forecast.hourly if h.forecast_time >= start][:hours]


def select_days(forecast: GridForecast, today: date) -> list[DailyPoint]:
    return [d for d in forecast.daily if d.local_date >= today]


def _describe_window(start: datetime, end: datetime, now: datetime) -> str:
    def day_name(dt: datetime) -> str:
        delta = (dt.date() - now.date()).days
        if delta == 0:
            return "today"
        if delta == 1:
            return "tomorrow"
        return dt.strftime("%A")

    def hour(dt: datetime) -> str:
        return dt.strftime("%I %p").lstrip("0")

    if start <= now:
        return f"now through {hour(end)}" + (
            "" if end.date() == now.date() else f" {day_name(end)}"
        )
    if start.date() == end.date():
        return f"{day_name(start)}, {hour(start)}–{hour(end)}"
    return f"{day_name(start)} {hour(start)} to {day_name(end)} {hour(end)}"


def _window_kind(window: list[HourlyPoint]) -> str:
    """ "Rain", "Snow" or "Rain and snow" for a wet window, by expected amounts."""
    liquid = snow_liquid = 0.0
    for h in window:
        share = _snow_share(h.raw_summary)
        amount = h.raw_summary.get("precip_mean_mm", 0.0) or 0.0
        if share is None:
            share = 1.0 if precip_kind(None, h.temperature_p50_c) == "snow" else 0.0
        liquid += amount
        snow_liquid += amount * share
    kind = precip_kind(snow_liquid / liquid if liquid > 0 else None, None)
    return {"snow": "Snow", "mix": "Rain and snow"}.get(kind, "Rain")


def _snow_share(raw: dict) -> float | None:  # type: ignore[type-arg]
    """The stored snow share, or None (temperature decides) for older runs."""
    s = raw.get("snow")
    return s.get("snow_share") if s else None


def _round(x: float | None) -> float | None:
    return None if x is None else round(x)


def _whole(x: float | None) -> int | None:
    return None if x is None else round(x)


def observed_condition(obs: Observation, cloud_cover: float | None, daytime: bool) -> Condition:
    """An icon code for a station reading, labeled with the station's own words."""
    kinds = {w for w, _ in obs.weather}
    heavy = any(i == "heavy" for _, i in obs.weather)
    if kinds & {"snow", "snow_grains", "ice_pellets", "snow_pellets", "ice_crystals"}:
        code = "snow"
    elif kinds & {
        "rain",
        "drizzle",
        "rain_showers",
        "thunderstorms",
        "freezing_rain",
        "freezing_drizzle",
    }:
        code = "heavy-rain" if heavy or "thunderstorms" in kinds else "rain"
    else:
        sky = sky_condition(
            cloud_cover=cloud_cover,
            precip_probability=0,
            precip_amount_mm=0,
            temperature_c=obs.temperature_c,
            daytime=daytime,
        )
        code = sky.code
        if obs.description is None:
            return sky
    if obs.description:
        return Condition(code, obs.description)
    return Condition(code, code.replace("-", " ").capitalize())
