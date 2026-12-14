import { useId } from 'react'
import { useMapZoom } from '../../hooks/useMapZoom.js'
import styles from './AirportMap.module.css'

const views = [
  { key: 'airport_viewbox', label: 'Airport View' },
  { key: 'radar_viewbox', label: 'Radar View' },
]

const artwork = `${import.meta.env.BASE_URL}assets/airport.svg`

export default function AirportMap({ layout, viewKey, onViewChange, children }) {
  const { width, height } = layout.coordinate_system
  const viewBox = layout[viewKey]
  const [x, y, viewWidth, viewHeight] = viewBox
  const { cx, cy, rx, ry } = layout.radar_zone
  const { viewportRef, sceneRef, resetZoom } = useMapZoom(viewBox, width, height)
  const clipId = useId()
  const hintId = useId()

  return (
    <section className={styles.panel} aria-label="Airport and radar map">
      <div className={styles.toolbar}>
        <div className={styles.controls} role="group" aria-label="Map view">
          {views.map((option) => (
            <button
              key={option.key}
              type="button"
              className={styles.button}
              aria-pressed={viewKey === option.key}
              onClick={() => onViewChange(option.key)}
            >
              {option.label}
            </button>
          ))}
          <button type="button" className={styles.button} onClick={resetZoom}>
            Reset View
          </button>
        </div>
        <p id={hintId} className={styles.hint}>Scroll to zoom. Drag to pan.</p>
      </div>

      <svg
        ref={viewportRef}
        className={styles.viewport}
        viewBox={viewBox.join(' ')}
        preserveAspectRatio="xMidYMid meet"
        role="group"
        aria-label={views.find(({ key }) => key === viewKey)?.label}
        aria-describedby={hintId}
      >
        <defs>
          <clipPath id={clipId}>
            <rect x={x} y={y} width={viewWidth} height={viewHeight} />
          </clipPath>
        </defs>
        <g clipPath={`url(#${clipId})`}>
          <g ref={sceneRef}>
            <image href={artwork} width={width} height={height} aria-hidden="true" />
            {viewKey === 'radar_viewbox' && (
              <ellipse
                className={styles.radarZone}
                cx={cx}
                cy={cy}
                rx={rx}
                ry={ry}
                vectorEffect="non-scaling-stroke"
                aria-hidden="true"
              />
            )}
            {children}
          </g>
        </g>
      </svg>
    </section>
  )
}
