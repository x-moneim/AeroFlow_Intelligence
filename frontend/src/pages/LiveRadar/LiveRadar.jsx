import { useEffect, useState } from 'react'
import { useOutletContext } from 'react-router'
import { fetchAirportReference } from '../../api/airport.js'
import AircraftLayer from '../../components/AircraftLayer/AircraftLayer.jsx'
import AirportMap from '../../components/AirportMap/AirportMap.jsx'
import FlightDetails from '../../components/FlightDetails/FlightDetails.jsx'
import FlightTrackLayer from '../../components/FlightTrackLayer/FlightTrackLayer.jsx'
import { GateStatusLayer, GateStatusSummary } from '../../components/GateStatus/GateStatus.jsx'
import RadarIndicators from '../../components/RadarIndicators/RadarIndicators.jsx'
import { useFlightDetails } from '../../hooks/useFlightDetails.js'
import { useLiveRadar } from '../../hooks/useLiveRadar.js'
import AircraftList from './AircraftList.jsx'
import RadarWeatherStatus from './RadarWeatherStatus.jsx'
import styles from './LiveRadar.module.css'

const messages = {
  loading: 'Loading airport map…',
  unavailable: 'Airport reference data is currently unavailable.',
  error: 'Could not load the airport map.',
}

const noAircraft = []
const socketLabels = {
  connecting: 'Connecting',
  connected: 'Connected',
  reconnecting: 'Reconnecting',
}

export default function LiveRadar() {
  const weatherEnforcement = useOutletContext()
  const [request, setRequest] = useState({ status: 'loading' })
  const [viewKey, setViewKey] = useState('airport_viewbox')
  const {
    snapshot, streamId, connection, initialRequestFailed, selectedAircraftId, selectAircraft,
  } = useLiveRadar()
  const aircraft = snapshot?.aircraft ?? noAircraft
  const selectedAircraft = aircraft.find(({ aircraft_id }) => aircraft_id === selectedAircraftId)
  const { flights, details, track } = useFlightDetails(aircraft, selectedAircraft, snapshot?.simulation_id)
  const layout = request.data?.layout
  const gateStates = new Map(snapshot?.gates.map(({ gate_id, status }) => [gate_id, status]))
  const gates = (layout?.gates ?? snapshot?.gates ?? []).map(({ gate_id, x, y }) => ({
    gate_id,
    x,
    y,
    status: gateStates.get(gate_id),
  }))
  const selectedGate = selectedAircraft?.gate_id ?? details.data?.flight.gate_id

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller

    fetchAirportReference(signal)
      .then((data) => {
        if (!signal.aborted) {
          setRequest(data ? { status: 'ready', data } : { status: 'unavailable' })
        }
      })
      .catch(() => {
        if (!signal.aborted) {
          setRequest({ status: 'error' })
        }
      })

    return () => controller.abort()
  }, [])

  function selectFromList(target) {
    selectAircraft(target.aircraft_id)
    if (layout && viewKey === 'airport_viewbox') {
      const [x, y, width, height] = layout.airport_viewbox
      if (target.x < x || target.x > x + width || target.y < y || target.y > y + height) {
        setViewKey('radar_viewbox')
      }
    }
  }

  return (
    <section className={styles.radar} aria-label="Live Radar">
      {request.status === 'ready' ? (
        <AirportMap layout={layout} viewKey={viewKey} onViewChange={setViewKey}>
          <GateStatusLayer gates={gates} />
          {selectedAircraft && track.data && <FlightTrackLayer track={track.data} />}
          {snapshot && (
            <AircraftLayer
              key={`${streamId}:${snapshot.simulation_id}`}
              aircraft={aircraft}
              airportReference={request.data}
              selectedAircraftId={selectedAircraftId}
              onSelect={selectAircraft}
            />
          )}
        </AirportMap>
      ) : (
        <p className={styles.message} role={request.status === 'error' ? 'alert' : 'status'}>
          {messages[request.status]}
        </p>
      )}

      <div className={styles.overlays}>
        <div className={styles.panels}>
          <AircraftList
            aircraft={aircraft}
            flights={flights}
            selectedId={selectedAircraftId}
            onSelect={selectFromList}
            emptyMessage={snapshot ? null : initialRequestFailed ? 'Radar data unavailable.' : 'Waiting for radar data…'}
          />

          {selectedAircraft && (
            <FlightDetails
              className={styles.detailsPanel}
              aircraft={selectedAircraft}
              details={details}
              track={track}
              gateStatus={gateStates.get(selectedGate)}
              onClose={() => selectAircraft(null)}
            />
          )}
        </div>

        <div className={styles.footer}>
          <details className={styles.operations}>
            <summary>
              Operations
              <span className={styles.connection} data-connection={connection}>{socketLabels[connection]}</span>
            </summary>
            <div className={styles.operationsBody}>
              <RadarIndicators snapshot={snapshot} connection={connection} initialRequestFailed={initialRequestFailed} />
              <GateStatusSummary gates={gates} />
            </div>
          </details>
          <RadarWeatherStatus setting={weatherEnforcement} />
        </div>
      </div>
    </section>
  )
}
