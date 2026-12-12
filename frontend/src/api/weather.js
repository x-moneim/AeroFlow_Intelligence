async function fetchWeather(path, signal) {
  const response = await fetch(`/api/weather/${path}`, { signal, cache: 'no-store' })
  if (!response.ok) {
    throw new Error(`Weather request failed (${response.status})`)
  }

  const responseTime = Date.parse(response.headers.get('date'))
  const data = await response.json()
  return { data, asOf: Number.isFinite(responseTime) ? responseTime : Date.now() }
}

export async function fetchCurrentWeather(signal) {
  const result = await fetchWeather('current', signal)
  const { data } = result
  if (!data?.operations || !Array.isArray(data.triggered_rules) || !Array.isArray(data.affected_flights)) {
    throw new TypeError('Invalid current weather response')
  }

  return result
}

export async function fetchWeatherHistory(signal) {
  const result = await fetchWeather('history', signal)
  if (!Array.isArray(result.data?.observations) || !result.data.impact_summary) {
    throw new TypeError('Invalid weather history response')
  }

  return result
}
