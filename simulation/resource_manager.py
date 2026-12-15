"""Atomic gate reservations and V2 path resource locks."""

from collections import deque


class ResourceManager:
    def __init__(self, gate_ids) -> None:
        self.gates: dict[str, str | None] = {gate_id: None for gate_id in gate_ids}
        self._gate_order = deque(self.gates)
        self.occupied: set[str] = set()
        self.locks: dict[str, str] = {}
        self._released_this_tick: dict[str, str] = {}

    def begin_tick(self) -> None:
        self._released_this_tick.clear()

    def available_gate(self) -> str | None:
        return next((gate_id for gate_id in self._gate_order if self.gates[gate_id] is None), None)

    def reserve_gate(self, aircraft_id: str) -> str | None:
        gate_id = self.available_gate()
        if gate_id is not None:
            self.gates[gate_id] = aircraft_id
            self._gate_order.remove(gate_id)
            self._gate_order.append(gate_id)
        return gate_id

    def occupy_gate(self, gate_id: str, aircraft_id: str) -> None:
        if self.gates[gate_id] != aircraft_id:
            raise ValueError("gate is not reserved by this aircraft")
        self.occupied.add(gate_id)

    def release_gate(self, gate_id: str, aircraft_id: str) -> None:
        if self.gates[gate_id] != aircraft_id:
            raise ValueError("gate is not owned by this aircraft")
        self.occupied.discard(gate_id)
        self.gates[gate_id] = None

    def can_transfer(self, aircraft_id: str, resources: tuple[str, ...]) -> bool:
        return all(self.locks.get(resource, self._released_this_tick.get(resource)) in (None, aircraft_id)
                   for resource in resources)

    def transfer(self, aircraft_id: str, resources: tuple[str, ...]) -> bool:
        if not self.can_transfer(aircraft_id, resources):
            return False
        for resource, owner in list(self.locks.items()):
            if owner == aircraft_id and resource not in resources:
                del self.locks[resource]
                # Reserve swept blocks through the tick. Oldest aircraft get
                # first access together on the next tick, even at a busy merge.
                self._released_this_tick[resource] = aircraft_id
        for resource in resources:
            self.locks[resource] = aircraft_id
        return True

    def release_movement(self, aircraft_id: str) -> None:
        self.transfer(aircraft_id, ())
