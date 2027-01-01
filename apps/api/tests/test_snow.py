from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from weather_api import schemas
from weather_api.forecast import snow
from weather_api.forecast.conditions import sky_condition
from weather_api.forecast.ensemble import daily_statistics, hourly_statistics
from weather_api.forecast.presenter import ForecastPresenter, Presentation
from weather_api.forecast.providers.base import EnsembleForecast
from weather_api.forecast.read_model import DailyPoint
from weather_api.forecast.spread_paths import precipitation_paths, spread_paths


def f_to_c(f: float) -> float:
    return (f - 32) * 5 / 9


def test_snow_ratio_follows_kuchera_and_is_bounded():
    ratio = snow.snow_ratio(np.array([5.0, 0.0, -2.0, -10.0, -30.0]))
    assert ratio[0] == snow.MIN_RATIO  # wet, above freezing
    assert ratio[1] == pytest.approx(8, abs=0.1)
    assert ratio[2] == pytest.approx(12, abs=0.1)
    assert ratio[3] == pytest.approx(20, abs=0.1)
    assert ratio[4] == snow.MAX_RATIO


def test_snow_fraction_uses_wet_bulb():
    # Saturated at 35 °F: rain. Dry air at 35 °F: snow can reach the ground.
    assert snow.snow_fraction(np.array(f_to_c(35)), np.array(f_to_c(34.5))) < 0.2
    assert snow.snow_fraction(np.array(f_to_c(35)), np.array(f_to_c(20))) == 1.0
    assert snow.snow_fraction(np.array(-5.0), np.array(-6.0)) == 1.0
    assert snow.snow_fraction(np.array(8.0), np.array(7.0)) == 0.0


def test_scenarios_count_dry_rain_and_snow():
    # Two temperature scenarios (frozen, warm) x two precipitation (dry, 1 mm/h).
    temps = np.array([[-5.0] * 6, [6.0] * 6])
    f = snow.factors(temps, temps - 1)
    precip = np.array([[0.0] * 6, [1.0] * 6])
    s = snow.scenario_totals(precip, f, crossed=True).summary()
    assert s["dry_chance"] == 0.5
    assert s["snow_chance"] == 0.25
    assert s["rain_chance"] == 0.25
    assert s["snow_share"] == 0.5
    # 6 mm of liquid at 15:1 is 90 mm of snow, in the one snowy scenario of four.
    assert s["snow_mean_mm"] == pytest.approx(90 / 4, abs=0.1)

    # Paired (real members): member 0 is frozen and dry, member 1 warm and wet.
    paired = snow.scenario_totals(precip, f, crossed=False).summary()
    assert paired["snow_chance"] == 0
    assert paired["rain_chance"] == 0.5


def test_crossing_percentile_paths_removes_the_warm_wet_bias():
    hours = 24
    t = spread_paths(np.tile(np.array([[-3.0], [-1.5], [0.0], [1.5], [3.0]]), (1, hours)))
    p = precipitation_paths(
        np.tile(np.array([[0.0], [0.0], [0.3], [1.0], [2.0]]), (1, hours)), np.full(hours, 0.6)
    )
    f = snow.factors(t, t - 0.5)
    crossed = snow.scenario_totals(p, f, crossed=True).summary()
    paired = snow.scenario_totals(p, f, crossed=False).summary()
    # Paired paths make the warmest scenario the wettest, so less of it is snow.
    assert crossed["snow_share"] > paired["snow_share"] + 0.2


def _forecast(temps: np.ndarray, precip: np.ndarray, *, from_percentiles: bool) -> EnsembleForecast:
    members, hours = temps.shape
    start = datetime(2026, 12, 29, 5, tzinfo=UTC)  # local midnight in New York
    zeros = np.zeros_like(temps)
    return EnsembleForecast(
        valid_times=[start + timedelta(hours=h) for h in range(hours)],
        lead_time_hours=np.arange(hours),
        temperature_c=temps,
        dewpoint_c=temps - 1,
        wind_u_mps=zeros + 3,
        wind_v_mps=zeros,
        precip_mm=precip,
        cloud_cover=zeros + 0.9,
        from_percentiles=from_percentiles,
    )


def _snowy_night_mild_afternoon(members: int = 5) -> EnsembleForecast:
    # Snow from midnight to 6 AM at 28 °F, then dry and 38-40 °F in the afternoon.
    hours = 24
    temp = np.where(np.arange(hours) < 8, f_to_c(28), f_to_c(39))
    wet = np.where(np.arange(hours) < 6, 1.5, 0.0)
    return _forecast(
        np.tile(temp, (members, 1)), np.tile(wet, (members, 1)), from_percentiles=False
    )


def test_snowy_night_before_a_mild_afternoon_is_labelled_snow():
    fc = _snowy_night_mild_afternoon()
    [day] = daily_statistics(fc, "America/New_York")
    assert day.high_p50_c > 3  # the old rule (median high <= 0.5 °C) said rain
    assert day.raw_summary["snow"]["snow_share"] == 1.0

    presenter = ForecastPresenter(
        Presentation(
            units=schemas.Units(temperature="F", precipitation="in", wind="mph"),
            latitude=40.7,
            longitude=-74.0,
            timezone="America/New_York",
        )
    )
    point = DailyPoint(**{k: getattr(day, k) for k in DailyPoint.__dataclass_fields__})
    out = presenter.daily(point)
    assert out.condition.code == "snow"
    assert out.snowfall is not None
    # 9 mm of liquid at about 12:1 (28 °F) is about 4.3 in.
    assert out.snowfall.p50 == pytest.approx(4.3, abs=0.2)
    assert out.snowfall.unit == "in"


def test_hourly_snow_is_stored():
    fc = _snowy_night_mild_afternoon()
    hours = hourly_statistics(fc)
    assert hours[0].raw_summary["snow"]["snow_chance"] == 1.0
    assert hours[12].raw_summary["snow"]["snow_share"] is None  # dry


def test_mixed_day_is_labelled_rain_and_snow():
    assert (
        sky_condition(
            cloud_cover=0.9,
            precip_probability=0.8,
            precip_amount_mm=5,
            temperature_c=2,
            hours=24,
            snow_share=0.5,
        ).code
        == "mix"
    )
    assert (
        sky_condition(
            cloud_cover=0.9,
            precip_probability=0.35,
            precip_amount_mm=1,
            temperature_c=2,
            snow_share=0.5,
        ).code
        == "chance-mix"
    )


def test_old_rows_fall_back_to_temperature():
    assert (
        sky_condition(
            cloud_cover=0.9, precip_probability=0.8, precip_amount_mm=2, temperature_c=-3
        ).code
        == "snow"
    )
