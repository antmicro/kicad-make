from __future__ import annotations

import argparse
import json
import logging
import re
from pathlib import Path

from askiff.board import LayerDef, Via, Board
from askiff.common_pcb import Layer, LayerCopper

from common.kicad_project import KicadProject
from common.kmake_helper import run_kicad_cli

log = logging.getLogger(__name__)


def add_subparser(subparsers: argparse._SubParsersAction) -> None:
    impedance_parser = subparsers.add_parser("impedance", help="Generate impedance maps in Gerber format.")
    impedance_parser.set_defaults(func=run)


def run(pro: KicadProject, args: argparse._SubParsersAction) -> None:
    log.info("Loading net classes from project file")

    with open(pro.kicad_pro_path) as file:
        pro_content = json.load(file)

    if not pro.pcb_root:
        raise RuntimeError("PCB file not found in project!")

    log.info("Loading PCB")
    net_classes = NetClass.load_net_classes(pro_content)

    log.info("Processing board items")
    impedance_layers = generate_impedance_layers(net_classes, pro.pcb_root)

    layer_keys = impedance_layers.values()
    pro.pcb_root.traces = [i for i in pro.pcb_root.traces if not isinstance(i, Via) and i.layer in layer_keys]
    pro.pcb_root.footprints = []
    pro.pcb_root.zones = []
    pro.pcb_root.graphic_items = [item for item in pro.pcb_root.graphic_items if item.layer == Layer.EDGE_CUTS]

    log.info("Saving the generated impedance map")
    pro.fab_dir.mkdir(exist_ok=True, parents=True)
    pcb_file = pro.fab_dir / "impedance_map.kicad_pcb"
    pro.pcb_root.to_file(pcb_file)

    log.info("Plotting gerbers")
    output_folder = pro.fab_dir / "impedance_maps"

    export_impedance_gerbers(pcb_file, output_folder)
    log.info(f"Impedance maps have been generated, gerbers are located at {output_folder}")


def generate_impedance_layers(
    net_classes: list[NetClass],
    pcb_root: Board,
) -> dict[str, Layer]:
    last_layer_id = int(
        max([(layer.layer.order_id() - 2) / 2 for layer in pcb_root.layer_map if isinstance(layer.layer, LayerCopper)])
    )

    impedance_layers = {}

    for net_class in net_classes:
        if not net_class.impedance:
            continue

        if net_class.impedance not in impedance_layers:
            last_layer_id += 1
            target_layer = Layer.CU_IN(last_layer_id)
            impedance_layers[net_class.impedance] = target_layer
            pcb_root.layer_map.append(LayerDef(target_layer, user_name=net_class.impedance))
        else:
            target_layer = impedance_layers[net_class.impedance]

        for trace in pcb_root.traces:
            if isinstance(trace, Via):
                continue
            if not net_class.contains(trace.net.name):
                continue

            trace.layer = target_layer

    return impedance_layers


def export_impedance_gerbers(pcb_file: Path, output_folder: Path) -> None:
    output_folder.mkdir(exist_ok=True)
    gerber_export_cli_command = [
        "pcb",
        "export",
        "gerbers",
        pcb_file,
        "-o",
        output_folder,
        "--no-protel-ext",
        "--precision",
        "6",
    ]
    run_kicad_cli(gerber_export_cli_command, True)

    for file in output_folder.iterdir():
        if file.suffix != ".gbr" or "ohm" not in file.stem.lower():
            file.unlink()


class NetClass:
    def __init__(self, name: str) -> None:
        self.name = name
        self.patterns: list[str] = []
        self.impedance: str | None = self.name.split("_")[0] if "ohm" in self.name.lower() else None
        self.nets: set[str] = set()
        self.nets_not_matching: set[str] = set()

        logging.debug(f"Patterns in class {self.name}: {self.patterns}")

    def add_pattern(self, pattern: str) -> None:
        normalized = (
            pattern.replace(r"{", r"\{")
            .replace(r"}", r"\}")
            .replace(r".", r"\.")
            .replace(r"*", r".*")
            .replace(r"?", r".?")
            .replace(r"+", r"\+")
        )

        self.patterns.append(normalized)

    def __repr__(self) -> str:
        return self.name

    @staticmethod
    def load_net_classes(project_json: dict) -> list[NetClass]:
        classes_json = project_json["net_settings"]["classes"]
        classes_patterns = project_json["net_settings"].get("netclass_patterns", [])
        assignments = project_json["net_settings"].get("netclass_assignments") or {}

        net_classes: dict[str, NetClass] = {}

        for class_json in classes_json:
            name = class_json["name"]
            net_classes[name] = NetClass(name)

        # add patterns
        for pattern in classes_patterns:
            cname = pattern["netclass"]
            net_classes.setdefault(cname, NetClass(cname)).add_pattern(pattern["pattern"])

        # convert assignments into patterns
        for net_name, classes in assignments.items():
            for class_name in classes:
                net_classes.setdefault(class_name, NetClass(class_name)).add_pattern(net_name)

        return list(net_classes.values())

    def contains(self, net: str) -> bool:
        if net in self.nets:
            return True

        if net in self.nets_not_matching:
            return False

        if any([re.fullmatch(pattern, net) for pattern in self.patterns]):
            self.nets.add(net)
            return True

        self.nets_not_matching.add(net)
        return False
