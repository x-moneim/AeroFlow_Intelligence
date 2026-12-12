export const weatherFields = {
  temperature_c: { label: 'Temperature', unit: ' °C' },
  humidity_pct: { label: 'Humidity', unit: '%' },
  wind_speed_kmh: { label: 'Wind speed', unit: ' km/h' },
  wind_direction_deg: { label: 'Wind direction', unit: '°' },
  visibility_km: { label: 'Visibility', unit: ' km' },
  precipitation_mm: { label: 'Precipitation', unit: ' mm' },
  weather_condition: { label: 'Weather condition' },
}

const measurement = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 3 })
const utcDateTime = new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'medium',
  timeStyle: 'medium',
  timeZone: 'UTC',
})

export function formatWeatherValue(value, unit = '') {
  return Number.isFinite(value) ? `${measurement.format(value)}${unit}` : 'Unavailable'
}

export function formatWeatherTime(value) {
  const timestamp = typeof value === 'number' ? value : Date.parse(value)
  return Number.isFinite(timestamp) ? `${utcDateTime.format(timestamp)} UTC` : 'Unavailable'
}

export function formatWeatherLabel(value) {
  if (!value) {
    return 'Unknown'
  }

  const label = value.toLowerCase().replaceAll('_', ' ')
  return label[0].toUpperCase() + label.slice(1)
}
