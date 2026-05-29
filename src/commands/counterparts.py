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
    parser.add_argument("-c", "--counterparts", action="store", help="Provide custom alternatives file")
    parser.set_defaults(func=run)


def run(pro: KicadProject, args: argparse.Namespace) -> None:
    global_counterparts_path = Path(args.counterparts)
    global_counterparts = Hwproject.from_file(global_counterparts_path)
    project_ids = get_project_components(pro)

    hw_project_path = pro.fs_path / "hwproject.yaml"
    hw_project = Hwproject.from_file(hw_project_path) if hw_project_path.exists() else Hwproject()
    for part_id, counterparts in global_counterparts.counterparts.items():
        if part_id not in project_ids:
            continue
        hw_project.counterparts.setdefault(part_id, {})
        for counterpart_id, counterpart_properties in counterparts.items():
            if counterpart_properties is None:
                counterpart_properties = Counterpart()
            if not counterpart_properties.auto:
                counterpart_properties.rejected = "Unverified"
            hw_project.counterparts[part_id].setdefault(counterpart_id, counterpart_properties)
    hw_project.to_file(hw_project_path)
    log.info(f"Updated {hw_project_path} with counterparts")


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
