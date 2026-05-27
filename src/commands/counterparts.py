from __future__ import annotations
import argparse
from pathlib import Path
from dataclasses import dataclass
import yaml

from serde import serde, from_dict

from common.kicad_project import KicadProject


def add_subparser(subparsers: argparse._SubParsersAction) -> None:
    """Create kmake counterparts subparser"""

    parser = subparsers.add_parser(
        "counterparts",
        help="Generate project specific counterparts list",
        description="Generate counterparts list for the components used in the project based on global counterparts list",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("-a", "--alternatives", action="store", help="Provide custom alternatives file")
    parser.set_defaults(func=run)


@serde
class Counterpart:
    mfr: str
    mpn: str
    desc: str = ""
    hidden_desc: str = ""
    auto: bool = False

    @classmethod
    def from_alternatives(cls, counterpart: dict[str, str])->Counterpart:
        return(from_dict(cls, counterpart))

@dataclass
class Component:
    manufacturer: str
    mpn: str
    counterparts: list[Counterpart]

    @classmethod
    def from_alternatives(cls, component: str, counterparts_raw: list[dict[str, str]])->Component:
        manufacturer = component.split("|")[0]
        mpn = component.split("|")[1]
        counterparts:list[Counterpart] = []
        for counterpart in counterparts_raw:
            counterparts.append(Counterpart.from_alternatives(counterpart))
        return cls(manufacturer, mpn, counterparts)


def run(pro: KicadProject, args: argparse.Namespace) -> None:
    alternatives_path = Path(args.alternatives)
    with open(alternatives_path) as f:
        alternatives = yaml.safe_load(f)
    components: list[Component] = []
    for component, counterparts in alternatives["alternatives"].items():
        components.append(Component.from_alternatives(component, counterparts))

    print(components)
