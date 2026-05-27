import argparse
from pathlib import Path
import logging

from common.hwproject import Hwproject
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
    hwproject = Hwproject.from_file(counterparts_path)
    project_ids = get_project_components(pro)
    keys_to_remove = []
    for key in hwproject.counterparts.keys():
        if key not in project_ids:
            keys_to_remove.append(key)
    for key in keys_to_remove:
        hwproject.counterparts.pop(key)
    hwproject_path = pro.fs_path / "hwproject.yaml"
    hwproject.to_file(hwproject_path)
    log.info(f"Updated {hwproject_path} with counterparts")


def get_project_components(pro: KicadProject) -> list[str]:
    components: list[str] = []
    for sch in pro.sch:
        for symbol in sch.symbols:
            mpn = symbol.properties.get_value("MPN")
            mfr = symbol.properties.get_value("Manufacturer")
            if not (mpn and mfr):
                continue
            component_id = mfr + ("|") + mpn
            if component_id not in components:
                components.append(component_id)
    return components
