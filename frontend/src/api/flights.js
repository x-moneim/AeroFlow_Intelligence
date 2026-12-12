async function fetchFlightResource(path, signal) {
  const response = await fetch(path, { signal, cache: 'no-store' })
  if (!response.ok) {
    throw new Error(`Flight request failed (${response.status})`)
  }

  return response.json()
}

export async function fetchFlightDetails(flightId, signal) {
  const details = await fetchFlightResource(`/api/flights/${encodeURIComponent(flightId)}`, signal)
  if (details?.flight?.flight_id !== flightId || !details.aircraft || !details.airline) {
    throw new TypeError('Invalid flight details response')
  }

  return details
}

export async function fetchFlightTrack(flightId, signal) {
  const track = await fetchFlightResource(`/api/flights/${encodeURIComponent(flightId)}/track`, signal)
  if (track?.flight_id !== flightId || !Array.isArray(track.planned_route) || !Array.isArray(track.actual_track)) {
    throw new TypeError('Invalid flight track response')
  }

  return track
}
