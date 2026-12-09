// Every string a visitor can read, in Spanish and English. Spanish is the product's language;
// English is used when the browser does not ask for Spanish.

import type { StationState } from './types';

export type Lang = 'es' | 'en';

export function pickLang(browserLanguage: string | undefined): Lang {
  return browserLanguage?.toLowerCase().startsWith('es') === false ? 'en' : 'es';
}

export interface Strings {
  locale: string;
  tagline: (system: string) => string;
  preview: string;
  roadmap: string;
  sourceCode: string;
  legendTitle: string;
  states: Record<StationState, string>;
  searchLabel: string;
  searchPlaceholder: string;
  loading: string;
  fatal: string;
  refreshFailed: string;
  feedTime: (clock: string, city: string) => string;
  stationsCount: (count: number) => string;
  close: string;
  stationCode: (code: string) => string;
  bikesAvailable: (count: number) => string;
  freeDocks: string;
  disabledBikes: string;
  disabledDocks: string;
  capacity: string;
  lastReport: string;
  neverReported: string;
  noLiveData: string;
  chartTitle: string;
  weekday: string;
  weekend: string;
  dayTypeLabel: string;
  departures: string;
  arrivals: string;
  chartSubtitle: (months: string, weekdays: number, weekendDays: number) => string;
  chartDescription: string;
  now: string;
  showTable: string;
  hour: string;
  noProfile: string;
  profilesFailed: string;
  profilesLoading: string;
  dataCredit: string;
}

export const STRINGS: Record<Lang, Strings> = {
  es: {
    locale: 'es-MX',
    tagline: (system) => `Bicis y anclajes de ${system} en vivo, y el día típico de cada estación.`,
    preview: 'Vista previa: disponibilidad en vivo e historial de viajes. Los pronósticos llegan en M2.',
    roadmap: 'Ver el plan',
    sourceCode: 'Código',
    legendTitle: 'Cada punto es una estación',
    states: {
      ok: 'Hay bicis y anclajes',
      'few-bikes': 'Pocas bicis (1 o 2)',
      'no-bikes': 'Sin bicis',
      'no-docks': 'Sin anclajes libres',
      unavailable: 'Fuera de servicio o sin reporte',
    },
    searchLabel: 'Buscar estación',
    searchPlaceholder: 'Buscar por nombre o número',
    loading: 'Cargando estaciones…',
    fatal: 'No se pudo cargar el sitio. Intenta de nuevo en unos minutos.',
    refreshFailed: 'No se pudo actualizar; se reintenta en 1 min.',
    feedTime: (clock, city) => `Datos del operador a las ${clock} (hora de ${city})`,
    stationsCount: (count) => `${count} estaciones`,
    close: 'Cerrar',
    stationCode: (code) => `Estación ${code}`,
    bikesAvailable: (count) => (count === 1 ? 'bici disponible' : 'bicis disponibles'),
    freeDocks: 'Anclajes libres',
    disabledBikes: 'Bicis fuera de servicio',
    disabledDocks: 'Anclajes fuera de servicio',
    capacity: 'Capacidad',
    lastReport: 'Último reporte de la estación',
    neverReported: 'nunca',
    noLiveData: 'El operador no publica el estado de esta estación.',
    chartTitle: 'Actividad típica',
    weekday: 'Entre semana',
    weekend: 'Fin de semana',
    dayTypeLabel: 'Tipo de día',
    departures: 'Salidas',
    arrivals: 'Llegadas',
    chartSubtitle: (months, weekdays, weekendDays) =>
      `Promedio de viajes por hora, ${months} (${weekdays} días entre semana, ${weekendDays} de fin de semana). Es historia, no un pronóstico.`,
    chartDescription: 'Gráfica de líneas: salidas y llegadas promedio por hora del día.',
    now: 'ahora',
    showTable: 'Ver tabla',
    hour: 'Hora',
    noProfile: 'Esta estación no tiene viajes registrados en esos meses.',
    profilesFailed: 'No se pudo cargar el historial.',
    profilesLoading: 'Cargando historial…',
    dataCredit: 'Datos: ECOBICI, Gobierno de la Ciudad de México',
  },
  en: {
    locale: 'en',
    tagline: (system) => `Live bikes and docks for ${system}, and each station's typical day.`,
    preview: 'Preview: live availability and trip history. Forecasts arrive in M2.',
    roadmap: 'See the roadmap',
    sourceCode: 'Source code',
    legendTitle: 'Each dot is a station',
    states: {
      ok: 'Bikes and docks available',
      'few-bikes': 'Few bikes (1 or 2)',
      'no-bikes': 'No bikes',
      'no-docks': 'No free docks',
      unavailable: 'Out of service or not reporting',
    },
    searchLabel: 'Find a station',
    searchPlaceholder: 'Search by name or number',
    loading: 'Loading stations…',
    fatal: 'The site could not load. Try again in a few minutes.',
    refreshFailed: 'Could not refresh; retrying in 1 min.',
    feedTime: (clock, city) => `Operator data as of ${clock} (${city} time)`,
    stationsCount: (count) => `${count} stations`,
    close: 'Close',
    stationCode: (code) => `Station ${code}`,
    bikesAvailable: (count) => (count === 1 ? 'bike available' : 'bikes available'),
    freeDocks: 'Free docks',
    disabledBikes: 'Bikes out of service',
    disabledDocks: 'Docks out of service',
    capacity: 'Capacity',
    lastReport: 'Last report from the station',
    neverReported: 'never',
    noLiveData: 'The operator publishes no status for this station.',
    chartTitle: 'Typical activity',
    weekday: 'Weekdays',
    weekend: 'Weekends',
    dayTypeLabel: 'Day type',
    departures: 'Departures',
    arrivals: 'Arrivals',
    chartSubtitle: (months, weekdays, weekendDays) =>
      `Mean trips per hour, ${months} (${weekdays} weekdays, ${weekendDays} weekend days). This is history, not a forecast.`,
    chartDescription: 'Line chart: mean departures and arrivals by hour of day.',
    now: 'now',
    showTable: 'Show table',
    hour: 'Hour',
    noProfile: 'This station has no recorded trips in those months.',
    profilesFailed: 'The history could not be loaded.',
    profilesLoading: 'Loading history…',
    dataCredit: 'Data: ECOBICI, Mexico City Government',
  },
};
