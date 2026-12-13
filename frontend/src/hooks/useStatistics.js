import { useEffect, useState } from 'react'
import { fetchStatistics } from '../api/statistics.js'

const loading = { status: 'loading', data: null }

export function useStatistics(filters) {
  const [result, setResult] = useState(null)

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller

    fetchStatistics(filters, signal)
      .then((data) => {
        if (!signal.aborted) {
          setResult({ filters, status: data ? 'ready' : 'awaiting-publication', data })
        }
      })
      .catch(() => {
        if (!signal.aborted) {
          setResult({ filters, status: 'error', data: null })
        }
      })

    return () => controller.abort()
  }, [filters])

  return result?.filters === filters ? result : loading
}
