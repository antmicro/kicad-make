import argparse
from pathlib import Path
import logging

from common.hwproject import Hwproject, Counterpart
from common.kicad_project import KicadProject

log = logging.getLogger(__name__)


def add_subparser(subparsers: argparse._SubParsersAction) -> None:
    """Create kmake counterparts subparser"""

    parser = subparsers.add_parser(
        "counterparts",
        help="Generate project specific counterparts list",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("-c", "--counterparts", action="store", help="Provide custom alternatives file")
    parser.set_defaults(func=run)


def run(pro: KicadProject, args: argparse.Namespace) -> None:
    counterparts_path = Path(args.counterparts)
    counterparts = Hwproject.from_file(counterparts_path)
    project_ids = get_project_components(pro)
    keys_to_remove = []

    for counterpart_hwid, counterpart in counterparts.counterparts.items():
        for counterpart_properties in counterpart.values():
            if not counterpart_properties.auto:
                counterpart_properties.rejected = "Unverified"
        if counterpart_hwid not in project_ids:
            keys_to_remove.append(counterpart_hwid)
    for key in keys_to_remove:
        counterparts.counterparts.pop(key)

    hw_project_path = pro.fs_path / "hwproject.yaml"
    if hw_project_path.exists():
        hw_project = Hwproject.from_file(hw_project_path)
        new_counterparts = counterparts.counterparts | hw_project.counterparts
        hw_project.counterparts = new_counterparts
        hw_project.to_file(hw_project_path)
        log.info(f"Updated {hw_project_path} with counterparts")
    else:
        counterparts.to_file(hw_project_path)
        log.info(f"Generated new {hw_project_path} with counterparts")


def get_project_components(pro: KicadProject) -> list[str]:
    components: list[str] = []
    for sch in pro.sch:
        for symbol in sch.symbols:
            mpn = symbol.properties.get_value("MPN")
            mfr = symbol.properties.get_value("Manufacturer")
            if mfr is None or mpn is None:
                continue
            component_id = Counterpart.get_component_id(mfr, mpn)
            if component_id and component_id not in components:
                components.append(component_id)
    return components
