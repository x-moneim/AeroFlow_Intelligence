const weatherEnforcementPath = '/api/settings/weather-enforcement'

async function readEnforcement(response) {
  if (!response.ok) {
    throw new Error(`Weather enforcement request failed (${response.status})`)
  }

  const setting = await response.json()
  if (typeof setting?.enabled !== 'boolean') {
    throw new TypeError('Invalid weather enforcement setting')
  }

  return setting.enabled
}

export async function fetchWeatherEnforcement(signal) {
  return readEnforcement(await fetch(weatherEnforcementPath, { signal, cache: 'no-store' }))
}

export async function updateWeatherEnforcement(enabled, signal) {
  return readEnforcement(await fetch(weatherEnforcementPath, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ enabled }),
    signal,
  }))
}
