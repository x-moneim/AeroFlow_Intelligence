function readSnapshot(payload) {
  if (!Array.isArray(payload?.aircraft) || !Array.isArray(payload.gates)) {
    throw new TypeError('Invalid radar snapshot')
  }

  return payload
}

export async function fetchRadarSnapshot(signal) {
  const response = await fetch('/api/radar/aircraft', { signal, cache: 'no-store' })

  if (!response.ok) {
    throw new Error(`Radar snapshot request failed (${response.status})`)
  }

  return readSnapshot(await response.json())
}

export function openRadarSocket() {
  const url = new URL('/ws/live', window.location.origin)
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'

  return new WebSocket(url)
}

export function readRadarMessage(data) {
  return readSnapshot(JSON.parse(data))
}
