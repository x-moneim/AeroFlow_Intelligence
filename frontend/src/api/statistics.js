const series = [
  'daily_traffic',
  'hourly_traffic',
  'airline_performance',
  'delay_causes',
  'gate_performance',
]

export async function fetchStatistics({ startDate, endDate, airlineId }, signal) {
  const query = new URLSearchParams({ start_date: startDate, end_date: endDate })
  if (airlineId) {
    query.set('airline_id', airlineId)
  }

  const response = await fetch(`/api/statistics?${query}`, { signal, cache: 'no-store' })
  if (response.status === 503) {
    return null
  }

  if (!response.ok) {
    throw new Error(`Statistics request failed (${response.status})`)
  }

  const data = await response.json()
  if (!data?.period || !data.summary || !data.weather_impact || !series.every((field) => Array.isArray(data[field]))) {
    throw new TypeError('Invalid airport statistics response')
  }

  return data
}
