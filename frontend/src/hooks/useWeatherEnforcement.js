import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchWeatherEnforcement, updateWeatherEnforcement } from '../api/settings.js'

const refreshIntervalMs = 10_000

export function useWeatherEnforcement() {
  const [setting, setSetting] = useState({ enabled: null, pending: true, error: null })
  const request = useRef(null)

  const confirm = useCallback(async (enabled) => {
    const writing = enabled !== undefined
    if (request.current) {
      if (!writing || request.current.writing) return
      request.current.controller.abort()
    }

    const controller = new AbortController()
    const { signal } = controller
    request.current = { controller, writing }

    try {
      const confirmed = writing
        ? await updateWeatherEnforcement(enabled, signal)
        : await fetchWeatherEnforcement(signal)
      if (!signal.aborted) {
        setSetting({ enabled: confirmed, pending: false, error: null })
      }
    } catch {
      if (!signal.aborted) {
        const error = writing ? 'write' : 'read'
        setSetting((current) => ({ ...current, pending: false, error }))
      }
    } finally {
      if (request.current?.controller === controller) request.current = null
    }
  }, [])

  useEffect(() => {
    const initial = window.setTimeout(() => confirm(), 0)
    const interval = window.setInterval(() => confirm(), refreshIntervalMs)
    return () => {
      window.clearTimeout(initial)
      window.clearInterval(interval)
      request.current?.controller.abort()
      request.current = null
    }
  }, [confirm])

  function toggle() {
    if (setting.pending || request.current?.writing) return
    setSetting((current) => ({ ...current, pending: true }))
    confirm(setting.enabled === null ? undefined : !setting.enabled)
  }

  return { ...setting, toggle }
}
