import styles from './FlightTrackLayer.module.css'

function Track({ points, className }) {
  const first = points[0]
  if (!first) {
    return null
  }

  if (points.every(({ x, y }) => x === first.x && y === first.y)) {
    return (
      <circle
        className={className}
        cx={first.x}
        cy={first.y}
        r="3"
        vectorEffect="non-scaling-stroke"
      />
    )
  }

  return (
    <polyline
      className={className}
      points={points.map(({ x, y }) => `${x},${y}`).join(' ')}
      vectorEffect="non-scaling-stroke"
    />
  )
}

export default function FlightTrackLayer({ track }) {
  return (
    <g className={styles.layer} aria-hidden="true">
      <Track points={track.planned_route} className={styles.planned} />
      <Track points={track.actual_track} className={styles.recorded} />
    </g>
  )
}
