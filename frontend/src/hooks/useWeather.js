import { useEffect, useState } from 'react'
import { fetchCurrentWeather, fetchWeatherHistory } from '../api/weather.js'

const refreshIntervalMs = 60_000
const loading = { status: 'loading', data: null }
const unavailable = { status: 'error', data: null }

function useWeatherResource(request) {
  const [result, setResult] = useState(loading)

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller

    let timer

    async function refresh() {
      try {
        const response = await request(signal)
        if (!signal.aborted) {
          setResult({ status: 'ready', ...response })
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
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [request])

  return result
}

export function useCurrentWeather() {
  return useWeatherResource(fetchCurrentWeather)
}

export function useWeather() {
  return { current: useCurrentWeather(), history: useWeatherResource(fetchWeatherHistory) }
}
