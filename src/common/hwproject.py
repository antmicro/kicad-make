from __future__ import annotations
from pathlib import Path
from serde import serde, field, to_dict
from serde.yaml import from_yaml, to_yaml
from typing import Any


@serde
class Counterpart:
    desc: str = field(default="", skip_if_default=True)
    auto: bool = field(default=False, skip_serializing=True)
    rejected: str | None = field(default=None, skip_if_default=True)

    @staticmethod
    def get_component_id(mfr: str, mpn: str) -> str | None:
        if not (mpn and mfr):
            return None
        return mfr + ("|") + mpn


@serde
class Hwproject:
    counterparts: dict[str, dict[str, Counterpart | None]] = field(default_factory=dict)
    extra: dict[str, Any] = field(flatten=True, default_factory=dict)

    def __post_init__(self) -> None:
        for counterpart in self.counterparts.values():
            for counterpart_id, counterpart_properties in counterpart.items():
                if counterpart_properties is None:
                    counterpart[counterpart_id] = Counterpart()

    @classmethod
    def from_file(cls, path: Path) -> Hwproject:
        return from_yaml(cls, path.read_text())

    def to_file(self, path: Path) -> None:
        path.write_text(to_yaml(obj=self, sort_keys=False))

    def get_counterparts_dicts(self, component_id: str) -> dict:
        counterparts = {}
        for counterpart_id, counterpart_properties in self.counterparts[component_id].items():
            if counterpart_properties and not counterpart_properties.rejected:
                counterparts[counterpart_id] = to_dict(counterpart_properties)
        return counterparts
