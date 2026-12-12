import { useEffect, useMemo, useState } from 'react'
import { fetchAirportOverview } from '../api/airport.js'
import { fetchFlights } from '../api/flights.js'

const refreshIntervalMs = 15_000
const idle = { status: 'idle', data: null }
const loading = { status: 'loading', data: null }

function useOverviewResource(request) {
  const [result, setResult] = useState(null)

  useEffect(() => {
    if (!request) {
      return
    }

    const controller = new AbortController()
    const { signal } = controller
    let timer

    function reportUnavailable(status) {
      if (!signal.aborted) {
        setResult((previous) => ({
          request,
          status,
          data: previous?.request === request ? previous.data : null,
        }))
      }
    }

    async function refresh() {
      try {
        const data = await request(signal)
        if (data === null) {
          reportUnavailable('unavailable')
        } else if (!signal.aborted) {
          setResult({ request, status: 'ready', data })
        }
      } catch {
        reportUnavailable('error')
      }

      if (!signal.aborted) {
        timer = window.setTimeout(refresh, refreshIntervalMs)
      }
    }

    refresh()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [request])

  if (!request) {
    return idle
  }

  return result?.request === request ? result : loading
}

export function useAirportOverview() {
  return useOverviewResource(fetchAirportOverview)
}

export function useOverviewFlights({ date, direction, status, airlineId, enabled }) {
  const request = useMemo(() => {
    return enabled ? (signal) => fetchFlights({ date, direction, status, airlineId }, signal) : null
  }, [date, direction, status, airlineId, enabled])

  return useOverviewResource(request)
}
