import { useEffect, useMemo, useState } from 'react'
import { fetchFlightDetails, fetchFlightTrack } from '../api/flights.js'

const refreshIntervalMs = 5000
const pending = { data: null, error: false }
const noFlights = new Map()

function poll(refresh) {
  const controller = new AbortController()
  const { signal } = controller
  let timer

  async function tick() {
    await refresh(signal)
    if (!signal.aborted) {
      timer = window.setTimeout(tick, refreshIntervalMs)
    }
  }

  tick()
  return () => {
    controller.abort()
    window.clearTimeout(timer)
  }
}

export function useFlightDetails(aircraft, selectedAircraft, simulationId) {
  // Position updates do not change this key. Fetch only the flights currently tracked.
  const flightIds = JSON.stringify([...new Set(aircraft.map(({ flight_id }) => flight_id))].sort())
  const selectedId = selectedAircraft?.flight_id
  const request = useMemo(() => ({ selectedId, simulationId }), [selectedId, simulationId])
  const [flightDetails, setFlightDetails] = useState(null)
  const [track, setTrack] = useState(null)

  useEffect(() => {
    const ids = JSON.parse(flightIds)
    if (ids.length === 0) {
      return
    }

    return poll(async (signal) => {
      const responses = await Promise.allSettled(ids.map((id) => fetchFlightDetails(id, signal)))
      if (!signal.aborted) {
        setFlightDetails((previous) => {
          const cached = previous && previous.simulationId === simulationId ? previous.flights : noFlights
          const flights = new Map(ids.map((id, index) => {
            const result = responses[index]
            return [id, result.status === 'fulfilled'
              ? { data: result.value, error: false }
              : { data: cached.get(id)?.data ?? null, error: true }]
          }))
          return { simulationId, flights }
        })
      }
    })
  }, [flightIds, simulationId])

  useEffect(() => {
    if (!request.selectedId) {
      return
    }

    return poll(async (signal) => {
      try {
        const data = await fetchFlightTrack(request.selectedId, signal)
        if (!signal.aborted) {
          setTrack({ request, data, error: false })
        }
      } catch {
        if (!signal.aborted) {
          setTrack((previous) => ({
            request,
            data: previous?.request === request ? previous.data : null,
            error: true,
          }))
        }
      }
    })
  }, [request])

  const flights = flightDetails && flightDetails.simulationId === simulationId ? flightDetails.flights : noFlights
  return {
    flights,
    details: flights.get(selectedId) ?? pending,
    track: track?.request === request ? track : pending,
  }
}
