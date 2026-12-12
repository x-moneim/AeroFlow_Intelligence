import { useEffect, useMemo, useState } from 'react'
import { fetchFlightDetails, fetchFlightTrack } from '../api/flights.js'

const refreshIntervalMs = 5000
const pending = { data: null, error: false }

export function useFlightDetails(aircraftId, flightId) {
  const request = useMemo(() => ({ aircraftId, flightId }), [aircraftId, flightId])
  const [details, setDetails] = useState(null)
  const [track, setTrack] = useState(null)

  useEffect(() => {
    if (!request.flightId) {
      return
    }

    const controller = new AbortController()
    const { signal } = controller

    function pollResource(fetchResource, setResult) {
      let timer

      async function refresh() {
        try {
          const data = await fetchResource(request.flightId, signal)
          if (!signal.aborted) {
            setResult({ request, data, error: false })
          }
        } catch {
          if (!signal.aborted) {
            setResult((previous) => ({
              request,
              data: previous?.request === request ? previous.data : null,
              error: true,
            }))
          }
        }

        if (!signal.aborted) {
          timer = window.setTimeout(refresh, refreshIntervalMs)
        }
      }

      refresh()
      return () => window.clearTimeout(timer)
    }

    const stopDetails = pollResource(fetchFlightDetails, setDetails)
    const stopTrack = pollResource(fetchFlightTrack, setTrack)

    return () => {
      controller.abort()
      stopDetails()
      stopTrack()
    }
  }, [request])

  return {
    details: details?.request === request ? details : pending,
    track: track?.request === request ? track : pending,
  }
}
