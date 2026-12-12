import { select } from 'd3-selection'
import { zoom, zoomIdentity } from 'd3-zoom'
import { useLayoutEffect, useRef } from 'react'

export function useMapZoom(viewBox, width, height) {
  const viewportRef = useRef(null)
  const sceneRef = useRef(null)
  const resetRef = useRef(null)

  useLayoutEffect(() => {
    const viewport = select(viewportRef.current)
    const scene = select(sceneRef.current)

    // D3 reads the SVG viewBox for each new gesture. Keep the same behavior when the view changes.
    const behavior = zoom()
      .scaleExtent([1, 8])
      .translateExtent([[0, 0], [width, height]])
      .on('zoom', ({ transform }) => scene.attr('transform', transform.toString()))

    viewport.call(behavior).on('dblclick.zoom', null)

    resetRef.current = () => viewport.call(behavior.transform, zoomIdentity)

    return () => {
      resetRef.current = null
      behavior.on('zoom', null)
      viewport.on('.zoom', null)
    }
  }, [width, height])

  useLayoutEffect(() => {
    resetRef.current?.()
  }, [viewBox, width, height])

  return { viewportRef, sceneRef, resetZoom: () => resetRef.current?.() }
}
