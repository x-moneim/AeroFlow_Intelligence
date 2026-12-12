async function fetchFlightResource(path, signal, allowUnavailable = false) {
  const response = await fetch(path, { signal, cache: 'no-store' })
  if (allowUnavailable && response.status === 503) {
    return null
  }

  if (!response.ok) {
    throw new Error(`Flight request failed (${response.status})`)
  }

  return response.json()
}

export async function fetchFlights({ date, direction, status, airlineId }, signal) {
  const query = new URLSearchParams({ direction })
  if (date) query.set('date', date)
  if (status) query.set('status', status)
  if (airlineId) query.set('airline_id', airlineId)

  const result = await fetchFlightResource(`/api/flights?${query}`, signal, true)
  if (result === null) {
    return null
  }

  if (!Array.isArray(result?.flights) || !Number.isInteger(result.total)) {
    throw new TypeError('Invalid flight list response')
  }

  return result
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
