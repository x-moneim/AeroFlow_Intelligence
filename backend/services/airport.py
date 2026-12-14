from psycopg import Connection
from psycopg.rows import DictRow

from database import read_transaction
from errors import DataUnavailable
from models import AirportAlert, AirportOverviewResponse, AirportResponse, GateState, RadarResponse
from repositories import airport as repository


def airport_geometry(connection: Connection[DictRow]) -> AirportResponse:
    row = repository.layout(connection)
    if row is None or not row["paths"].get("paths"):
        raise DataUnavailable("Published airport layout or paths unavailable")
    return AirportResponse.model_validate(row)


def airport() -> AirportResponse:
    with read_transaction() as connection:
        return airport_geometry(connection)


def radar() -> RadarResponse:
    with read_transaction() as connection:
        metadata = repository.radar_metadata(connection) or {
            "simulation_id": None,
            "last_sequence": None,
            "updated_at": None,
        }
        aircraft = repository.radar_aircraft(connection)
        gates = repository.gates(connection)

    return RadarResponse(**metadata, aircraft=aircraft, gates=gates)


def overview() -> AirportOverviewResponse:
    with read_transaction() as connection:
        row = repository.overview(connection)
        if row is None:
            raise DataUnavailable("Published airport overview unavailable")
        gates = [GateState.model_validate(gate) for gate in repository.gates(connection)]

    alerts = [
        AirportAlert(type="GATE_CONFLICT", message=f"Gate {gate.gate_id} has conflicting assignments",
                     gate_id=gate.gate_id, flight_id=None)
        for gate in gates if gate.status == "CONFLICT"
    ]
    return AirportOverviewResponse(**row, gates=gates, alerts=alerts)
