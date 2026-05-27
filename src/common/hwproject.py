from __future__ import annotations
from pathlib import Path
from serde import serde, field
from serde.yaml import from_yaml, to_yaml


@serde
class Counterpart:
    mfr: str
    mpn: str
    desc: str = ""
    hidden_desc: str = field(default="", rename="hidden-desc")
    auto: bool = False
    confirmed: bool = False
    rejected: bool = False


@serde
class Hwproject:
    meta: str | None
    variants: list[str] | None
    alternatives: dict[str, list[Counterpart]]

    @classmethod
    def from_file(cls, path: Path) -> Hwproject:
        return from_yaml(cls, path.read_text())

    def to_file(self, path: Path) -> None:
        path.write_text(to_yaml(obj=self, sort_keys=False))
