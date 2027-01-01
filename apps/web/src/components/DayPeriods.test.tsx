import type { DayPeriod } from "@weather/api-types";
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { DayPeriods } from "./DetailDrawer";

function period(hour: number, over: Partial<DayPeriod> = {}): DayPeriod {
  const hh = String(hour).padStart(2, "0");
  return {
    time: `2026-10-09T${hh}:00:00-04:00`,
    temperature: 70 + hour / 4,
    dewpoint: 64,
    humidity: 80,
    cloud_cover: 0.3,
    precip_median: 0,
    precip_probability: 0.1,
    rain_start: `2026-10-09T${String(hour - 2).padStart(2, "0")}:00:00-04:00`,
    rain_end: `2026-10-09T${String(hour + 2).padStart(2, "0")}:00:00-04:00`,
    condition: { code: "partly-cloudy-day", label: "Partly cloudy" },
    ...over,
  };
}

describe("DayPeriods", () => {
  it("shows temperature, rain, humidity and dewpoint at four times of day", () => {
    const periods = [period(8), period(12), period(16, { precip_median: 0.18 }), period(20, { humidity: 91 })];
    render(
      <DayPeriods
        periods={periods}
        units={{ temperature: "F", precipitation: "in", wind: "mph" }}
        timeZone="America/New_York"
      />,
    );
    const table = screen.getByRole("table", { name: "Forecast through the day" });
    for (const label of ["8 AM", "12 PM", "4 PM", "8 PM"]) {
      expect(within(table).getByText(label)).toBeInTheDocument();
    }
    expect(within(table).getByText("0.18″")).toHaveClass("text-rain");
    expect(within(table).getByText("91%")).toBeInTheDocument();
    expect(within(table).getAllByText("64°")).toHaveLength(4);
    expect(screen.getByText(/6 AM–\s*10 AM for 8 AM/)).toBeInTheDocument();
  });

  it("renders nothing without periods", () => {
    const { container } = render(
      <DayPeriods periods={[]} units={{ temperature: "F", precipitation: "in", wind: "mph" }} timeZone="UTC" />,
    );
    expect(container).toBeEmptyDOMElement();
  });
});
