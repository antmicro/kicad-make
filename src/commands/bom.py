import argparse
import csv
import dataclasses
import logging
from typing import Self, TextIO, Any
import yaml
from pathlib import Path

from .metadata import get_sha
from common.kicad_project import KicadProject
from common.kmake_helper import run_kicad_cli
from common.hwproject import Hwproject, Counterpart

log = logging.getLogger(__name__)


@dataclasses.dataclass
class ComponentGroup:
    """
    Data class for storing components group

    Attributes:
        refs: list of reference designators
        value: content of the `value` field
        mpn: content of `mpn` field (manufacturer part number)
        description: content of component description
        footprint: footprint assigned to component
        dnp: is component marked as dnp (do not populate)
    """

    refs: list[str]
    value: str
    mpn: str
    manufacturer: str
    description: str
    footprint: str
    datasheet: str
    dnp: bool

    def quantity(self) -> int:
        """
        Return quantity of components in group
        """
        return len(self.refs)

    @classmethod
    def from_csv_line(cls, line: list[str]) -> Self:
        refs, mfr, mpn, val, dnp, desc, footprint, datasheet = line

        return cls(
            refs=refs.split(","),
            manufacturer=mfr,
            mpn=mpn,
            value=val,
            dnp=(dnp == "DNP"),
            description=desc,
            datasheet=datasheet,
            # Remove library name if format is library_name:footprint_name
            footprint=footprint if ":" not in footprint else footprint.split(":")[1],
        )

    def has_same_fields(self, other: Self) -> bool:
        """
        Check if fields of components are the same as other component

        Tested fields:
            - value
            - mpn
            - manufacturer
            - description
        """

        if self.value != other.value:
            logging.debug("Compared components have different value: %s and %s", self.value, other.value)
            return False
        if self.mpn != other.mpn:
            logging.debug("Compared components have different mpn: %s and %s", self.mpn, other.mpn)
            return False
        if self.manufacturer != other.manufacturer:
            logging.debug(
                "Compared components have different manufacturer: %s and %s", self.manufacturer, other.manufacturer
            )
            return False
        if self.description != other.description:
            logging.debug(
                "Compared components have different description: %s and %s", self.description, other.description
            )
            return False
        if self.footprint != other.footprint:
            logging.debug("Compared components have different footprint: %s and %s", self.footprint, other.footprint)
            return False
        return True

    def is_blacklisted(self) -> bool:
        """
        Check if component is blacklisted

        Blacklisted components:
            - components with `TP` designator (testpoints)
            - components with `MP` designator (mounting pads)
            - components without designator
        """
        if self.mpn:
            # Components with MPN present should not be blacklisted
            return False
        if any("TP" in ref for ref in self.refs):
            return True
        if any("MP" in ref for ref in self.refs):
            return True
        if any(ref is None for ref in self.refs):
            return True

        return False


@dataclasses.dataclass
class ValidHeaders:
    """
    Data class with valid headers

    Attributes:
        reference: valid headers for reference designators column
        quantity: valid headers for quantity column
        value: valid headers for value column
        footprint: valid headers for footprint column
        mpn: valid header for manufacturer part number  column
        dnp: valid header for do not populate column
        description: valid header for description column
    """

    reference = ["Reference Designators", "Reference"]
    quantity = ["Quantity"]
    value = ["Value"]
    footprint = ["Footprint"]
    manufacturer = ["Manufacturer"]
    mpn = ["Manufacturer Part Number", "MPN"]
    dnp = ["DNP"]
    description = ["Description"]

    default_fields = ["Reference", "Quantity", "Value", "Footprint", "Manufacturer", "MPN"]

    def get_all_headers(self) -> list[str]:
        """
        Return all valid headers
        """
        return (
            self.reference
            + self.quantity
            + self.value
            + self.footprint
            + self.manufacturer
            + self.mpn
            + self.dnp
            + self.description
        )


def add_subparser(subparsers: argparse._SubParsersAction) -> None:
    """Create kmake bom subparser"""

    parser = subparsers.add_parser(
        "bom",
        help="Generate Bill-of-Materials (BOM)",
        description="Generate Bill-of-Materials (BOM). Include ONLY populated components by default."
        "Default format is `csv` ."
        "None of the options include blacklisted components unless `--no-ignore` flag is passed.",
    )

    group = parser.add_mutually_exclusive_group()
    group.add_argument("-d", "--dnp", action="store_true", help="Include ONLY DNP components.")
    group.add_argument("-a", "--all", action="store_true", help="Include populated and DNP components.")
    parser.add_argument("-y", "--yaml", action="store_true", help="Generate BOM in YAML format.")
    parser.add_argument("--no-ignore", action="store_true", help="Don't ignore blacklisted components.")
    parser.add_argument(
        "--fields",
        nargs="+",
        help=f"""
        Change BoM field. Available fields: {" ".join(ValidHeaders().get_all_headers())}.
        When not provided default setup is selected ({" ".join(ValidHeaders().default_fields)})""",
    )
    parser.add_argument(
        "-g", "--no-group-references", action="store_true", help="Don't group references of components into single line"
    )
    parser.add_argument("-o", "--output", help="Output file name")
    parser.set_defaults(func=run)


def run(pro: KicadProject, args: argparse.Namespace) -> None:
    """Main kmake bom method"""
    log.info("Exporting BOM from project")
    create_csv_bom(pro)
    log.info("Parsing BOM")
    groups = parse_csv_bom(pro)
    check_legacy_dnp(pro)
    if not args.no_ignore:
        groups = [group for group in groups if not group.is_blacklisted()]
    kind = "ALL"
    if not args.all:
        if not args.dnp:
            groups = [group for group in groups if not group.dnp]
            kind = "populated"
        else:
            groups = [group for group in groups if group.dnp]
            kind = "DNP"

    if args.output:
        filename = pro.fs_path / args.output
    else:
        if args.no_group_references:
            log.info("Using ungrouped references")
            filename = pro.doc_dir / f"{pro.project_name}-BOM-{kind}-ReferenceNotGrouped"
        else:
            filename = pro.doc_dir / f"{pro.project_name}-BOM-{kind}"

    log.info(f"BoM file {filename}")

    if args.fields is None:
        log.info("Using default BoM preset")
        headers = ValidHeaders().default_fields
    else:
        headers = args.fields
    Path.mkdir(pro.fs_path / "doc", exist_ok=True)
    if args.yaml:
        yaml_path = filename.with_suffix(".yaml")
        log.info(f"Saving BoM to {yaml_path}")
        with open(yaml_path, "w", encoding="utf-8") as f:
            save_yaml(f, groups, pro, args.no_group_references)
    else:
        csv_path = filename.with_suffix(".csv")
        log.info(f"Saving BoM to file {csv_path}")
        with open(csv_path, "w", encoding="utf-8") as f:
            save_csv(f, groups, headers, args.no_group_references)
    log.info("Saved BOM")

    if not ok:
        sys.exit(1)


def make_items(component: ComponentGroup) -> dict[str, Any]:
    return {
        "qty_single": len(component.refs),
        "type": "PCBComponent",
        "manufacturer": component.manufacturer,
        "mpn": component.mpn,
        "designators": component.refs,
        "datasheet": component.datasheet,
        "footprint": component.footprint,
        **({"dnp": True} if component.dnp else {}),
    }


def save_yaml(output_file: TextIO, groups: list[ComponentGroup], pro: KicadProject, no_group_references: bool) -> None:
    if no_group_references:
        groups = [dataclasses.replace(component, refs=[ref]) for component in groups for ref in component.refs]

    group_no_dnp = [group for group in groups if not group.dnp]
    group_dnp = [group for group in groups if group.dnp]

    items: list[dict[str, Any]] = [make_items(component) for component in group_no_dnp]
    items_dnp: list[dict[str, Any]] = [make_items(component) for component in group_dnp]

    hw_project_path = pro.fs_path / "hwproject.yaml"
    if hw_project_path.exists():
        hw_project = Hwproject.from_file(hw_project_path)
        for item in items:
            component_id = Counterpart.get_component_id(item.get("manufacturer"), item.get("mpn"))
            if component_id and component_id in list(hw_project.counterparts.keys()):
                counterparts_dicts = hw_project.get_counterparts_dicts(component_id)
                if counterparts_dicts:
                    item.setdefault("counterparts", counterparts_dicts)
    content = {
        **({"items": items} if items else {}),
        **({"items_dnp": items_dnp} if items_dnp else {}),
        "target": {
            "name": pro.project_name,
            "revision": pro.sch_root.title_block.rev,
            "sha": get_sha(pro),
        },
    }
    yaml.dump(content, output_file, indent=4)


def save_csv(output_file: TextIO, groups: list[ComponentGroup], headers: list[str], no_group_references: bool) -> None:
    """Save header and components to BoM file"""

    writer = csv.writer(output_file, lineterminator="\n", delimiter=",", quotechar='"', quoting=csv.QUOTE_ALL)

    writer.writerow(headers)

    if no_group_references:
        for group in groups:
            for ref in group.refs:
                writer.writerow(prepare_csv_row(group, headers, ref, "1"))

        return

    # group_dict = { [group params] : references in group }
    group_dict: dict[tuple, list[str]] = {}
    for group in groups:
        group_params = tuple(prepare_csv_row(group, headers, "$$REF", "$$QTY"))
        group_entry = group_dict.setdefault(group_params, [])
        group_entry.extend(group.refs)

    for params, refs in group_dict.items():
        qty = str(len(refs))
        row = [" ".join(refs) if p == "$$REF" else qty if p == "$$QTY" else p for p in params]
        writer.writerow(row)


def prepare_csv_row(
    components: ComponentGroup, headers: list[str], references: str = "", quantity: str = "1"
) -> list[str]:
    """Generate single row for csv file"""

    line = []

    valid_headers = ValidHeaders()

    for header in headers:
        if header in valid_headers.reference:
            line.append(references)
        elif header in valid_headers.quantity:
            line.append(quantity)
        elif header in valid_headers.value:
            line.append(components.value)
        elif header in valid_headers.footprint:
            line.append(components.footprint)
        elif header in valid_headers.manufacturer:
            line.append(components.manufacturer)
        elif header in valid_headers.mpn:
            line.append(components.mpn)
        elif header in valid_headers.dnp:
            if components.dnp:
                line.append("DNP")
            else:
                line.append("")
        elif header in valid_headers.description:
            line.append(components.description)
        else:
            log.error(f"Invalid header {header}")
            exit(-1)
    return line


def parse_csv_bom(pro: KicadProject) -> list[ComponentGroup]:
    bom_csv_path = Path(pro.sch_root.fs_path.stem + ".csv")
    groups: list[ComponentGroup] = []
    with open(bom_csv_path, mode="r") as f:
        reader = csv.reader(f)
        for idx, row in enumerate(reader):
            # Omit csv header
            if idx == 0:
                continue
            temp = ComponentGroup.from_csv_line(row)
            groups.append(temp)
    bom_csv_path.unlink()
    if not len(groups):
        raise ValueError("No components detected.")
    return groups


def create_csv_bom(pro: KicadProject) -> None:
    args = [
        "sch",
        "export",
        "bom",
        "--fields",
        r"Reference,Manufacturer,MPN,Value,DNP,Description,Footprint,Datasheet,",
        "--group-by",
        r"MPN,DNP,Footprint,Value,Manufacturer",
        pro.sch_root.fs_path,
        "--ref-range-delimiter",
        "",
    ]
    run_kicad_cli(args, False)
    if not Path(pro.sch_root.fs_path.stem + ".csv").exists():
        raise FileNotFoundError("kicad-cli bom generation failed.")


def check_legacy_dnp(pro: KicadProject) -> None:
    dnp_refs: list[str] = []
    for sch in pro.sch:
        for symbol in sch.symbols:
            for prop in symbol.properties:
                dnp = False
                if prop.name.lower() == "reference":
                    ref = prop.value
                if prop.name.lower() == "dnp":
                    dnp = True
                if dnp:
                    dnp_refs.append(ref)

    if len(dnp_refs):
        log.warning(f"{len(dnp_refs)} components use legacy DNP property:")
        log.warning(dnp_refs)
        log.warning("Use `kmake dnp` to update them.")
