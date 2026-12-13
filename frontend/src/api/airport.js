function isViewBox(value) {
  return Array.isArray(value) && value.length === 4 && value.every(Number.isFinite)
    && value[2] > 0 && value[3] > 0
}

export async function fetchAirportReference(signal) {
  const response = await fetch('/api/airport', { signal })

  if (response.status === 503 || response.status === 204) {
    return null
  }

  if (!response.ok) {
    throw new Error(`Airport reference request failed (${response.status})`)
  }

  const data = await response.json()
  const layout = data?.layout
  const coordinates = layout?.coordinate_system
  const radarZone = layout?.radar_zone
  const paths = data?.paths?.paths

  // The artwork and all coordinates use the layout's 6000 × 3600 LOCAL_XY space.
  if (coordinates?.type !== 'LOCAL_XY' || coordinates.width !== 6000 || coordinates.height !== 3600
    || !isViewBox(layout.airport_viewbox) || !isViewBox(layout.radar_viewbox)
    || radarZone?.shape !== 'ellipse'
    || ![radarZone.cx, radarZone.cy, radarZone.rx, radarZone.ry].every(Number.isFinite)
    || radarZone.rx <= 0 || radarZone.ry <= 0 || !Array.isArray(paths) || paths.length === 0) {
    return null
  }

  return data
}

export async function fetchAirportOverview(signal) {
  const response = await fetch('/api/airport/overview', { signal, cache: 'no-store' })
  if (response.status === 503) {
    return null
  }

  if (!response.ok) {
    throw new Error(`Airport overview request failed (${response.status})`)
  }

  const overview = await response.json()
  if (typeof overview?.date !== 'string' || !Array.isArray(overview.gates) || !Array.isArray(overview.alerts)) {
    throw new TypeError('Invalid airport overview response')
  }

  return overview
}
