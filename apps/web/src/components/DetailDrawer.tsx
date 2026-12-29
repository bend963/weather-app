"use client";

import type { DailyForecast, DayPeriod, HourlyForecast, ModelRun, Snowfall, Units } from "@weather/api-types";
import { useEffect } from "react";
import {
  confidenceLabel,
  formatCycle,
  formatDate,
  formatDayTime,
  formatHour,
  formatPercent,
  formatPrecip,
  formatSnow,
  formatSnowRange,
  formatTemp,
  showsSnow,
  formatWind,
} from "@/lib/format";
import { WeatherIcon } from "./WeatherIcon";

export type DrawerItem = { kind: "day"; day: DailyForecast } | { kind: "hour"; hour: HourlyForecast };

const THRESHOLD_LABELS: Record<string, { in: string; mm: string }> = {
  trace: { in: "Any measurable", mm: "Any measurable" },
  "0.01in": { in: "≥ 0.01″", mm: "≥ 0.25 mm" },
  "0.10in": { in: "≥ 0.10″", mm: "≥ 2.5 mm" },
  "0.25in": { in: "≥ 0.25″", mm: "≥ 6.4 mm" },
  "0.50in": { in: "≥ 0.50″", mm: "≥ 12.7 mm" },
  "1.00in": { in: "≥ 1.00″", mm: "≥ 25.4 mm" },
};

function Row({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-4 border-b border-line py-1.5 text-sm last:border-0">
      <dt className="text-muted">{label}</dt>
      <dd className="text-right">{value}</dd>
    </div>
  );
}

function SnowSection({ snow, day }: { snow: Snowfall; day: boolean }) {
  const u = snow.unit;
  const pct = (x: number | null | undefined) => formatPercent(x);
  return (
    <div>
      <h4 className="label">Snow</h4>
      <dl className="mt-1">
        <Row label={`Chance (≥ ${u === "in" ? "0.1″" : "0.25 cm"})`} value={pct(snow.chance)} />
        {day && <Row label={`Chance (≥ ${u === "in" ? "1″" : "2.5 cm"})`} value={pct(snow.chance_1in)} />}
        <Row label="Likely (middle half)" value={formatSnowRange(snow.p25, snow.p75, u)} />
        <Row label="Median" value={formatSnow(snow.p50, u)} />
        <Row label="Range (P10–P90)" value={formatSnowRange(snow.p10, snow.p90, u)} />
        <Row
          label="Scenarios: snow · rain · dry"
          value={`${pct(snow.chance)} · ${pct(snow.rain_chance)} · ${pct(snow.dry_chance)}`}
        />
      </dl>
      <p className="mt-1 text-xs text-faint">
        Snow depth from the melted-water forecast, with a ratio that rises as it gets colder (about 5:1 near
        freezing to 25:1 in deep cold). Snowfall, not what stays on the ground.
        {(snow.mix_chance ?? 0) >= 0.05 && ` ${pct(snow.mix_chance)} of scenarios have both rain and snow.`}
      </p>
    </div>
  );
}

function Percentiles({
  title,
  p10,
  p50,
  p90,
}: {
  title: string;
  p10?: number | null;
  p50?: number | null;
  p90?: number | null;
}) {
  return (
    <div>
      <h4 className="label">{title}</h4>
      <dl className="mt-1">
        <Row label="Median" value={formatTemp(p50)} />
        <Row label="10th percentile (P10)" value={formatTemp(p10)} />
        <Row label="90th percentile (P90)" value={formatTemp(p90)} />
      </dl>
    </div>
  );
}

function Exceedance({ probs, units }: { probs?: Record<string, number> | null; units: Units }) {
  if (!probs) return null;
  return (
    <div>
      <h4 className="label">Precipitation probabilities</h4>
      <dl className="mt-1">
        {Object.entries(THRESHOLD_LABELS).map(([key, label]) => (
          <Row key={key} label={label[units.precipitation]} value={formatPercent(probs[key])} />
        ))}
      </dl>
    </div>
  );
}

function Histogram({
  edges,
  counts,
  unit,
  fromPercentiles = false,
}: {
  edges: number[];
  counts: number[];
  unit: string;
  fromPercentiles?: boolean;
}) {
  const max = Math.max(...counts, 1);
  return (
    <div>
      <h4 className="label">{fromPercentiles ? "Spread of highs" : "Ensemble members\u2019 highs"}</h4>
      <div className="mt-2 flex h-20 items-end gap-1" aria-hidden="true">
        {counts.map((c, i) => (
          <div key={i} className="flex-1 rounded-t bg-warm/70" style={{ height: `${(c / max) * 100}%` }} />
        ))}
      </div>
      <div className="mt-1 flex justify-between text-xs text-muted">
        <span>{formatTemp(edges[0])}</span>
        <span>{formatTemp(edges[edges.length - 1])}</span>
      </div>
      <p className="sr-only">
        {fromPercentiles ? "Highs" : "Member highs"} range from {formatTemp(edges[0])} to{" "}
        {formatTemp(edges[edges.length - 1])} {unit}
      </p>
    </div>
  );
}

/** 8 AM, noon, 4 PM and 8 PM side by side, each with its own column. */
export function DayPeriods({ periods, units, timeZone }: { periods: DayPeriod[]; units: Units; timeZone: string }) {
  const first = periods[0];
  if (!first) return null;
  const wet = units.precipitation === "in" ? 0.01 : 0.25;
  const rows: { label: string; value: (p: DayPeriod) => string; rain?: boolean }[] = [
    { label: "Rain", value: (p) => formatPrecip(p.precip_median, units.precipitation), rain: true },
    { label: "Humidity", value: (p) => (p.humidity == null ? "–" : `${p.humidity}%`) },
    { label: "Dew pt", value: (p) => formatTemp(p.dewpoint) },
  ];
  const cols = { gridTemplateColumns: `4.25rem repeat(${periods.length}, minmax(0, 1fr))` };
  return (
    <div>
      <h4 className="label">Through the day</h4>
      <div className="mt-2 text-sm" role="table" aria-label="Forecast through the day">
        <div role="row" className="grid items-start border-b border-line pb-2" style={cols}>
          <span role="columnheader">
            <span className="sr-only">Time</span>
          </span>
          {periods.map((p) => (
            <div
              key={p.time}
              role="columnheader"
              className="flex flex-col items-center gap-1 text-center"
              title={p.condition.label}
            >
              <span className="text-xs text-muted">{formatHour(p.time, timeZone)}</span>
              <WeatherIcon code={p.condition.code} size={24} />
              <span className="text-[15px] font-medium">{formatTemp(p.temperature)}</span>
              <span className="text-[11px] leading-tight text-muted">{p.condition.label}</span>
            </div>
          ))}
        </div>
        {rows.map((r) => (
          <div key={r.label} role="row" className="grid border-b border-line py-1.5 last:border-0" style={cols}>
            <span role="rowheader" className="text-muted">
              {r.label}
            </span>
            {periods.map((p) => (
              <span
                key={p.time}
                role="cell"
                className={`text-center tabular-nums ${r.rain && (p.precip_median ?? 0) >= wet ? "text-rain" : ""}`}
              >
                {r.value(p)}
              </span>
            ))}
          </div>
        ))}
      </div>
      <p className="mt-1 text-xs text-faint">
        Rain is the median total for the 4 hours around each time ({formatHour(first.rain_start, timeZone)}–
        {formatHour(first.rain_end, timeZone)} for {formatHour(first.time, timeZone)}).
      </p>
    </div>
  );
}

export function DetailDrawer({
  item,
  onClose,
  units,
  run,
  timeZone,
}: {
  item: DrawerItem | null;
  onClose: () => void;
  units: Units;
  run: ModelRun | null | undefined;
  timeZone: string;
}) {
  useEffect(() => {
    if (!item) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [item, onClose]);

  if (!item) return null;

  const title = item.kind === "day" ? formatDate(item.day.date) : formatDayTime(item.hour.time, timeZone);
  const lead =
    item.kind === "hour"
      ? `${item.hour.lead_time_hours} h`
      : run
        ? `${Math.max(0, Math.round((Date.parse(`${item.day.date}T12:00:00Z`) - Date.parse(run.initialization_time)) / 3_600_000))} h (to midday)`
        : "–";

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-black/30" onClick={onClose}>
      <aside
        role="dialog"
        aria-modal="true"
        aria-label={`Forecast details for ${title}`}
        onClick={(e) => e.stopPropagation()}
        className="mt-auto max-h-[85dvh] w-full overflow-y-auto rounded-t-2xl border border-line bg-surface p-5 shadow-xl sm:mt-0 sm:h-full sm:max-h-none sm:max-w-sm sm:rounded-none"
      >
        <div className="flex items-baseline justify-between">
          <h3 className="text-base font-semibold">{title}</h3>
          <button onClick={onClose} className="text-sm text-muted hover:text-ink">
            Close
          </button>
        </div>

        <div className="mt-4 space-y-6">
          {item.kind === "day" ? (
            <>
              <p className="text-sm">
                {item.day.condition.label}. {item.day.confidence.temperature_summary}.{" "}
                {item.day.confidence.precipitation_summary}.
              </p>
              <DayPeriods periods={item.day.periods ?? []} units={units} timeZone={timeZone} />
              <Percentiles title="High" {...item.day.high} />
              <Percentiles title="Low" {...item.day.low} />
              {item.day.high_distribution && (
                <Histogram
                  {...item.day.high_distribution}
                  unit={`°${units.temperature}`}
                  fromPercentiles={item.day.from_percentiles}
                />
              )}
              <div>
                <h4 className="label">{showsSnow(item.day.snowfall) ? "Precipitation (melted)" : "Rain"}</h4>
                <dl className="mt-1">
                  <Row label="Chance (≥ 0.01″)" value={formatPercent(item.day.precip_probability)} />
                  <Row label="Median total" value={formatPrecip(item.day.precip_amount.p50, units.precipitation)} />
                  <Row label="High-end (P90)" value={formatPrecip(item.day.precip_amount.p90, units.precipitation)} />
                </dl>
              </div>
              {showsSnow(item.day.snowfall) && item.day.snowfall && <SnowSection snow={item.day.snowfall} day />}
              <Exceedance probs={item.day.precip_exceedance} units={units} />
              <div>
                <h4 className="label">Peak wind</h4>
                <dl className="mt-1">
                  <Row label="Median" value={formatWind(item.day.wind_max.p50, units.wind)} />
                  <Row label="P90" value={formatWind(item.day.wind_max.p90, units.wind)} />
                </dl>
              </div>
              <dl>
                <Row
                  label="Overall confidence"
                  value={`${confidenceLabel(item.day.confidence.overall.level)} (${item.day.confidence.overall.score ?? "–"}/100)`}
                />
              </dl>
            </>
          ) : (
            <>
              <p className="text-sm">{item.hour.condition.label}</p>
              <Percentiles title="Temperature" {...item.hour.temperature} />
              <div>
                <h4 className="label">{showsSnow(item.hour.snowfall) ? "Precipitation (melted)" : "Rain"}</h4>
                <dl className="mt-1">
                  <Row label="Chance (≥ 0.01″)" value={formatPercent(item.hour.precip_probability)} />
                  <Row label="Median" value={formatPrecip(item.hour.precip_amount.p50, units.precipitation)} />
                  <Row label="High-end (P90)" value={formatPrecip(item.hour.precip_amount.p90, units.precipitation)} />
                </dl>
              </div>
              {showsSnow(item.hour.snowfall) && item.hour.snowfall && (
                <SnowSection snow={item.hour.snowfall} day={false} />
              )}
              <Exceedance probs={item.hour.precip_exceedance} units={units} />
              <div>
                <h4 className="label">Wind</h4>
                <dl className="mt-1">
                  <Row
                    label="Median"
                    value={formatWind(item.hour.wind_speed.p50, units.wind, item.hour.wind_direction)}
                  />
                  <Row label="P90" value={formatWind(item.hour.wind_speed.p90, units.wind)} />
                </dl>
              </div>
              <dl>
                <Row label="Feels like" value={formatTemp(item.hour.feels_like)} />
                <Row label="Dewpoint" value={formatTemp(item.hour.dewpoint)} />
                <Row label="Cloud cover" value={formatPercent(item.hour.cloud_cover)} />
                <Row
                  label="Confidence"
                  value={`${confidenceLabel(item.hour.confidence.level)} (${item.hour.confidence.score ?? "–"}/100)`}
                />
              </dl>
            </>
          )}
          <div>
            <h4 className="label">Model</h4>
            <dl className="mt-1">
              <Row label="Model" value={run?.model ?? "–"} />
              <Row label="Initialized" value={run ? formatCycle(run.initialization_time) : "–"} />
              <Row label="Lead time" value={lead} />
              {item.kind === "day" && <Row label="Ensemble members" value={item.day.members ?? "–"} />}
            </dl>
          </div>
        </div>
      </aside>
    </div>
  );
}
