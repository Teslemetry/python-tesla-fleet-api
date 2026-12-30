from __future__ import annotations

from typing import TYPE_CHECKING, Generic, TypeVar

from tesla_fleet_api.exceptions import ReadOnlyError

if TYPE_CHECKING:
    from tesla_fleet_api.tesla.tesla import Tesla

ParentT = TypeVar("ParentT", bound="Tesla")

MODELS = {
    "S": "Model S",
    "X": "Model X",
    "3": "Model 3",
    "Y": "Model Y",
    "C": "Cybertruck",
    "R": "Roadster",
    "T": "Semi",
    "A": "Cybercab",
}


class Vehicle(Generic[ParentT]):
    """Base class describing a Tesla vehicle."""

    vin: str
    parent: ParentT

    def __init__(self, parent: ParentT, vin: str, *, read_only: bool = False) -> None:
        self.vin = vin
        self.parent = parent
        self._read_only = read_only

    @property
    def read_only(self) -> bool:
        """Whether this instance rejects vehicle commands and other writes."""
        return self._read_only

    def _require_writable(self) -> None:
        """Reject a mutation before contacting the vehicle."""
        if self.read_only:
            raise ReadOnlyError()

    @property
    def pre2021(self) -> bool:
        """Checks if a vehicle is a pre-2021 model S or X."""
        return self.vin[3] in ["S", "X"] and (
            self.vin[9] <= "L"
            or (self.vin[9] == "M" and self.vin[7] in ["1", "2", "3", "4"])
        )

    @property
    def model(self) -> str:
        """Returns the model of the vehicle."""
        return MODELS.get(self.vin[3], "Unknown")
