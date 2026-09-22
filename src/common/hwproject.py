from __future__ import annotations

from pathlib import Path
from typing import Any

from serde import field, serde, to_dict
from serde.yaml import from_yaml, to_yaml


@serde
class Counterpart:
    desc: str = field(default="", skip_if_default=True)
    auto: bool = field(default=False, skip_serializing=True)
    rejected: str | None = field(default=None, skip_if_default=True)

    @staticmethod
    def get_component_id(mfr: str | None, mpn: str | None) -> str | None:
        if not mpn or not mfr:
            return None
        return mfr + ("|") + mpn


@serde
class Hwproject:
    extra: dict[str, Any] = field(flatten=True, default_factory=dict)
    counterparts: dict[str, dict[str, Counterpart | None]] = field(default_factory=dict)

    @classmethod
    def from_file(cls, path: Path) -> Hwproject:
        return from_yaml(cls, path.read_text())

    def to_file(self, path: Path) -> None:
        path.write_text(to_yaml(obj=self, sort_keys=False))

    def get_counterparts_dicts(self, component_id: str) -> dict[str, dict[str, str]] | None:
        counterparts = {}
        for counterpart_id, counterpart_properties in self.counterparts[component_id].items():
            if counterpart_properties and not counterpart_properties.rejected:
                counterparts[counterpart_id] = to_dict(counterpart_properties)
            if not counterpart_properties:
                counterparts[counterpart_id] = {}
        return counterparts
