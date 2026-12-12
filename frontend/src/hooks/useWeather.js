import { useEffect, useState } from 'react'
import { fetchCurrentWeather, fetchWeatherHistory } from '../api/weather.js'

const refreshIntervalMs = 60_000
const loading = { status: 'loading', data: null }
const unavailable = { status: 'error', data: null }

export function useWeather() {
  const [current, setCurrent] = useState(loading)
  const [history, setHistory] = useState(loading)

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller

    function startPolling(request, setResult) {
      let timer

      async function refresh() {
        try {
          const result = await request(signal)
          if (!signal.aborted) {
            setResult({ status: 'ready', ...result })
          }
        } catch {
          if (!signal.aborted) {
            setResult(unavailable)
          }
        }

        if (!signal.aborted) {
          timer = window.setTimeout(refresh, refreshIntervalMs)
        }
      }

      refresh()
      return () => window.clearTimeout(timer)
    }

    const stopCurrent = startPolling(fetchCurrentWeather, setCurrent)
    const stopHistory = startPolling(fetchWeatherHistory, setHistory)

    return () => {
      controller.abort()
      stopCurrent()
      stopHistory()
    }
  }, [])

  return { current, history }
}
