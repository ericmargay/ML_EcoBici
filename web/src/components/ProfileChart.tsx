import { useId, useMemo, useState, type KeyboardEvent, type PointerEvent } from 'react';

import type { Strings } from '../lib/i18n';
import { linear, niceTicks } from '../lib/scale';
import { hourLabel, type LocalMoment } from '../lib/time';
import { HOURS, SERIES, type DayType, type SeriesName, type StationProfile } from '../lib/types';

// A station's typical day: mean departures and arrivals per local hour, as two lines on one
// axis that starts at zero. The numbers are also in the table under the chart, and in the
// tooltip that follows the pointer or the arrow keys.

const WIDTH = 340;
const HEIGHT = 196;
const PLOT = { left: 34, right: WIDTH - 12, top: 18, bottom: HEIGHT - 24 };
const LAST_HOUR = HOURS - 1;

interface Props {
  profile: StationProfile;
  /** The local day type and hour right now, in the system's time zone. */
  now: LocalMoment;
  subtitle: string;
  strings: Strings;
}

const xOf = (hour: number): number => linear(hour, LAST_HOUR, PLOT.left, PLOT.right);

function path(values: readonly number[], yOf: (value: number) => number): string {
  return values.map((value, hour) => `${hour === 0 ? 'M' : 'L'}${xOf(hour).toFixed(1)},${yOf(value).toFixed(1)}`).join('');
}

export function ProfileChart({ profile, now, subtitle, strings }: Props) {
  const [dayType, setDayType] = useState<DayType>(now.dayType);
  const [activeHour, setActiveHour] = useState<number | null>(null);
  const titleId = useId();

  const series = useMemo(
    () => ({ departures: profile.departures[dayType], arrivals: profile.arrivals[dayType] }),
    [profile, dayType],
  );
  const ticks = useMemo(() => niceTicks(Math.max(...series.departures, ...series.arrivals)), [series]);
  const top = ticks[ticks.length - 1] ?? 1;
  const yOf = (value: number): number => linear(value, top, PLOT.bottom, PLOT.top);
  const names: Record<SeriesName, string> = { departures: strings.departures, arrivals: strings.arrivals };
  const oneDecimal = new Intl.NumberFormat(strings.locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const twoDecimals = new Intl.NumberFormat(strings.locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  function hourAt(event: PointerEvent<SVGRectElement>): number {
    const box = event.currentTarget.getBoundingClientRect();
    const share = (event.clientX - box.left) / box.width;
    return Math.min(LAST_HOUR, Math.max(0, Math.round(share * LAST_HOUR)));
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>): void {
    const from = activeHour ?? now.hour;
    const to: Record<string, number | null> = {
      ArrowLeft: Math.max(0, from - 1),
      ArrowRight: Math.min(LAST_HOUR, from + 1),
      Home: 0,
      End: LAST_HOUR,
      Escape: null,
    };
    if (!(event.key in to)) return;
    // Escape first puts the crosshair away; only a second Escape reaches the panel and closes it.
    if (event.key === 'Escape' && activeHour === null) return;
    event.preventDefault();
    event.stopPropagation();
    setActiveHour(to[event.key] ?? null);
  }

  const showNow = dayType === now.dayType;
  const tooltipSide = activeHour !== null && activeHour > 14 ? 'left' : 'right';

  return (
    <section className="viz-root" aria-labelledby={titleId}>
      <h3 id={titleId}>{strings.chartTitle}</h3>

      <div className="segmented" role="group" aria-label={strings.dayTypeLabel}>
        {(['weekday', 'weekend'] as const).map((option) => (
          <button key={option} type="button" aria-pressed={dayType === option} onClick={() => setDayType(option)}>
            {strings[option]}
          </button>
        ))}
      </div>

      <ul className="chart-legend">
        {SERIES.map((name) => (
          <li key={name}>
            <span className={`line-key ${name}`} aria-hidden="true" />
            {names[name]}
          </li>
        ))}
      </ul>

      <div
        className="chart"
        tabIndex={0}
        role="group"
        aria-label={strings.chartDescription}
        onKeyDown={onKeyDown}
        onBlur={() => setActiveHour(null)}
      >
        <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label={strings.chartDescription}>
          {ticks.map((tick) => (
            <g key={tick}>
              <line className={tick === 0 ? 'baseline' : 'grid'} x1={PLOT.left} x2={PLOT.right} y1={yOf(tick)} y2={yOf(tick)} />
              <text className="tick" x={PLOT.left - 6} y={yOf(tick)} textAnchor="end" dominantBaseline="middle">
                {tick}
              </text>
            </g>
          ))}
          {Array.from({ length: HOURS / 3 }, (_, index) => index * 3).map((hour) => (
            <text key={hour} className="tick" x={xOf(hour)} y={PLOT.bottom + 15} textAnchor="middle">
              {hourLabel(hour)}
            </text>
          ))}

          {showNow && (
            <g>
              <line className="now" x1={xOf(now.hour)} x2={xOf(now.hour)} y1={PLOT.top} y2={PLOT.bottom} />
              <text className="tick" x={xOf(now.hour)} y={PLOT.top - 6} textAnchor={now.hour > 20 ? 'end' : now.hour < 3 ? 'start' : 'middle'}>
                {strings.now}
              </text>
            </g>
          )}

          {SERIES.map((name) => (
            <path key={name} className={`series ${name}`} d={path(series[name], yOf)} />
          ))}

          {activeHour !== null && (
            <g>
              <line className="crosshair" x1={xOf(activeHour)} x2={xOf(activeHour)} y1={PLOT.top} y2={PLOT.bottom} />
              {SERIES.map((name) => (
                <circle key={name} className={`dot ${name}`} cx={xOf(activeHour)} cy={yOf(series[name][activeHour] ?? 0)} r={4} />
              ))}
            </g>
          )}

          <rect
            className="hit"
            x={PLOT.left}
            y={PLOT.top}
            width={PLOT.right - PLOT.left}
            height={PLOT.bottom - PLOT.top}
            onPointerMove={(event) => setActiveHour(hourAt(event))}
            onPointerDown={(event) => setActiveHour(hourAt(event))}
            onPointerLeave={() => setActiveHour(null)}
          />
        </svg>

        {activeHour !== null && (
          <div
            className={`tooltip ${tooltipSide}`}
            style={{ left: `${(xOf(activeHour) / WIDTH) * 100}%` }}
            role="status"
          >
            <div className="tooltip-title">
              {hourLabel(activeHour)}:00–{hourLabel((activeHour + 1) % HOURS)}:00
            </div>
            {SERIES.map((name) => (
              <div key={name} className="tooltip-row">
                <span className={`line-key ${name}`} aria-hidden="true" />
                <strong>{oneDecimal.format(series[name][activeHour] ?? 0)}</strong>
                <span>{names[name]}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      <p className="chart-subtitle">{subtitle}</p>

      <details>
        <summary>{strings.showTable}</summary>
        <table>
          <thead>
            <tr>
              <th scope="col">{strings.hour}</th>
              <th scope="col">{strings.departures}</th>
              <th scope="col">{strings.arrivals}</th>
            </tr>
          </thead>
          <tbody>
            {series.departures.map((departures, hour) => (
              <tr key={hour}>
                <th scope="row">{hourLabel(hour)}:00</th>
                <td>{twoDecimals.format(departures)}</td>
                <td>{twoDecimals.format(series.arrivals[hour] ?? 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  );
}
