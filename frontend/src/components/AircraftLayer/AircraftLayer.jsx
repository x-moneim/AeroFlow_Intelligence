import { useAircraftMovement } from '../../hooks/useAircraftMovement.js'
import styles from './AircraftLayer.module.css'

const silhouette = 'M 0 -40 5 -34 6 -11 35 6 35 13 6 5 5 24 16 31 16 36 0 31 -16 36 -16 31 -5 24 -6 5 -35 13 -35 6 -6 -11 -5 -34 Z'

export default function AircraftLayer({ aircraft, airportReference, selectedAircraftId, onSelect }) {
  const poses = useAircraftMovement(aircraft, airportReference)

  return (
    <g className={styles.layer} role="group" aria-label="Aircraft positions">
      {aircraft.map((target) => {
        const { aircraft_id, on_ground } = target
        const { x, y, heading_deg } = poses.get(aircraft_id) ?? target

        return (
          <g
            key={aircraft_id}
            className={styles.marker}
            transform={`translate(${x} ${y}) rotate(${heading_deg})`}
            role="button"
            tabIndex={0}
            aria-label={`Aircraft ${aircraft_id}, ${on_ground ? 'on ground' : 'airborne'}`}
            aria-pressed={aircraft_id === selectedAircraftId}
            onClick={() => onSelect(aircraft_id)}
            onKeyDown={(event) => {
              if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault()
                onSelect(aircraft_id)
              }
            }}
          >
            <circle className={styles.ring} r="50" vectorEffect="non-scaling-stroke" />
            <path
              className={on_ground ? styles.ground : styles.airborne}
              d={silhouette}
              vectorEffect="non-scaling-stroke"
            />
          </g>
        )
      })}
    </g>
  )
}
