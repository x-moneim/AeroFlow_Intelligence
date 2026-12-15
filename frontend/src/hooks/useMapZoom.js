import { select } from 'd3-selection'
import { zoom, zoomIdentity } from 'd3-zoom'
import { useLayoutEffect, useRef } from 'react'

function getVisibleExtent(viewport) {
  const { x, y, width, height } = viewport.viewBox.baseVal
  const bounds = viewport.getBoundingClientRect()
  // Match the SVG's centered slice and express the visible area in airport coordinates.
  const scale = Math.max(bounds.width / width, bounds.height / height)
  if (scale === 0) {
    return [[x, y], [x + width, y + height]]
  }

  const insetX = (width - bounds.width / scale) / 2
  const insetY = (height - bounds.height / scale) / 2
  return [[x + insetX, y + insetY], [x + width - insetX, y + height - insetY]]
}

export function useMapZoom(viewBox, width, height) {
  const viewportRef = useRef(null)
  const sceneRef = useRef(null)
  const resetRef = useRef(null)

  useLayoutEffect(() => {
    const node = viewportRef.current
    const viewport = select(node)
    const scene = select(sceneRef.current)

    const behavior = zoom()
      .extent(() => getVisibleExtent(node))
      .scaleExtent([1, 8])
      .translateExtent([[0, 0], [width, height]])
      .on('zoom', ({ transform }) => scene.attr('transform', transform.toString()))

    viewport.call(behavior).on('dblclick.zoom', null)

    resetRef.current = () => viewport.call(behavior.transform, zoomIdentity)

    // A resize can expose more of the scene near the edge of a panned view.
    const observer = new ResizeObserver(() => viewport.call(behavior.translateBy, 0, 0))
    observer.observe(node)

    return () => {
      observer.disconnect()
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
