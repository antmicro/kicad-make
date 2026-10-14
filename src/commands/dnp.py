import argparse
import itertools
import logging
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass

from askiff import Board, Project, Schematic
from askiff.symbol import SymbolSchematic

log = logging.getLogger(__name__)


@dataclass
class PropSet:
    dnp: bool
    in_bom: bool
    variant: list[str]


def get_sch_prop(schematics: list[Schematic]) -> dict[str, PropSet]:
    sheet_prop = {}
    for sch in schematics:
        for sheet in sch.sheets:
            sheet_prop[sheet.uuid] = PropSet(
                sheet.dnp or False,
                sheet.in_bom or False,
                list(
                    itertools.chain.from_iterable(
                        [re.split(r"[,;\s]", p.value) for p in sheet.properties if p.name == "Variant"]
                    )
                ),
            )
    return sheet_prop


def add_subparser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "dnp",
        help="Fix discrepancies in DNP between schematic symbols and footprints.",
    )
    parser.add_argument(
        "-l",
        "--list-broken",
        dest="list_broken",
        action="store_true",
        help="list malformed DNP schematic components. list discrepancies between PCB and SCH. Do not modify.",
    )
    parser.add_argument(
        "-f",
        "--fix-legacy",
        dest="fix_legacy",
        action="store_true",
        help="Fix symbols and footprints with legacy DNP property fields.",
    )
    parser.set_defaults(func=run)


def run(pro: Project, args: argparse.Namespace) -> None:
    # Read in all schematic files
    if args.list_broken and args.fix_legacy:
        raise RuntimeError("Only one of [`--list-broken`, `--fix-legacy`] can be specified")

    broken_logs: list[str] = []

    handle_legacy_dnp(pro, args, broken_logs)

    # Get symbol references from schematics
    sym_dnp = find_components_by_attr(
        pro,
        component_filter=is_dnp,
        sheet_filter=lambda prop: prop.dnp,
        label="DNP",
    )
    sym_not_in_bom = find_components_by_attr(
        pro,
        component_filter=is_not_in_bom,
        sheet_filter=lambda prop: not prop.in_bom,
        label="Exclude from BOM",
    )

    pcb = pro.pcb_root
    if not pcb:
        log.warning("No PCB file in project!")
        sys.exit(0)
    fp_dnp = find_footprints_by_attr(pcb, "dnp")
    fp_not_in_bom = find_footprints_by_attr(pcb, "exclude_from_bom")

    if args.list_broken:
        for sym in sym_dnp:
            if sym not in fp_dnp:
                broken_logs.append(f"Component {sym} marked as DNP only in schematics")
        for fp_ref in fp_dnp:
            if fp_ref not in sym_dnp:
                broken_logs.append(f"Component {fp_ref} marked as DNP only in PCB")

        for sym in sym_not_in_bom:
            if sym not in fp_not_in_bom:
                broken_logs.append(f"Component {sym} marked as Exclude from bill of materials only in schematics")
        for fp_ref in fp_not_in_bom:
            if fp_ref not in sym_not_in_bom:
                broken_logs.append(f"Component {fp_ref} marked as Exclude from bill of materials only in PCB")

        ref_values = pro.get_all_ref()

        for fp in pcb.footprints:
            value_prop = fp.properties.get("Value")
            short_name = f"{fp.properties.ref.value}: {value_prop.value if value_prop else ''}"

            # Display warnings for components only on PCB
            if fp.properties.ref.value not in ref_values:
                warnings = []

                if not fp.attributes.board_only:
                    warnings.append("not marked as 'Not in schematic'")
                if fp.properties.get("DNP"):
                    warnings.append("has the 'DNP' property set")
                if fp.attributes.exclude_from_bom:
                    warnings.append("is excluded from BOM")
                if fp.attributes.exclude_from_pos_files:
                    warnings.append("is excluded from position files")

                if warnings:
                    broken_logs.append(f"Footprint {short_name} is only on PCB ({', '.join(warnings)})")
                else:
                    broken_logs.append(f"Footprint {short_name} is only on PCB")

        for text in broken_logs:
            log.warning(text)
        if broken_logs:
            sys.exit(1)
        sys.exit(0)

    # Update PCB footprints
    log.debug("Updating PCB")
    if args.fix_legacy:
        cleanup_pcb_legacy_dnp(pcb)
        cleanup_sch_not_in_bom(pro)
        sym_not_in_bom = [s for s in sym_not_in_bom if s not in sym_dnp]

    update_footprints_state(sym_dnp, pcb, "dnp")
    update_footprints_state(sym_not_in_bom, pcb, "exclude_from_bom")
    pro.save()


def cleanup_sch_not_in_bom(pro: Project) -> None:
    """Cleanup redundant not-in-bom settings on sch (if dnp is set too)"""
    for sch in pro.sch:
        for sym in sch.symbols:
            if sym.dnp:
                sym.in_bom = True


def handle_legacy_dnp(pro: Project, args: argparse.Namespace, broken_logs: list[str]) -> None:
    """Count components that have legacy dnp propety set"""
    cleanup_list = list(filter(is_legacy_dnp, pro.get_all_sym()))
    cleanup_count = len(cleanup_list)

    if cleanup_count:
        log_text = (
            f"Malformed DNP propert{'ies' if cleanup_count != 1 else 'y'} found in "
            f"{cleanup_count} schematic component{'s' if cleanup_count != 1 else ''}: "
            f"{' '.join([comp.properties.ref.value for comp in cleanup_list])}."
        )

        if args.list_broken:
            broken_logs.append(log_text)
        else:
            log.warning(log_text)

        if args.fix_legacy:
            cleanup_sch_legacy_dnp(cleanup_list)
        else:
            if args.list_broken:
                broken_logs.append("Use `kmake dnp --fix-legacy` to fix schematics.")
            else:
                log.warning("Use `kmake dnp --fix-legacy` to fix schematics.")


def cleanup_sch_legacy_dnp(malformed_components: list[SymbolSchematic]) -> None:
    """Cleanup legacy properties"""
    log.info(f"Fixing legacy schematic component{'s' if len(malformed_components) != 1 else ''}")
    for component in malformed_components:
        clean_up_component(component)


def cleanup_pcb_legacy_dnp(pcb: Board) -> None:
    """Remove from PCB footprints additional properties doubling checkboxes functionality"""
    log.info("Fixing legacy PCB components")
    for fp in pcb.footprints:
        for prop in ["DNP", "dnp"]:
            fp.properties.pop(prop)


def clean_up_component(component: SymbolSchematic) -> None:
    """Set DNP attribute and remove legacy DNP property"""
    dnp_field = component.properties.pop("DNP")
    if dnp_field is None:
        return
    if dnp_field.value not in [None, "", "~"]:
        component.dnp = True


def is_legacy_dnp(component: SymbolSchematic) -> bool:
    if component.properties.get("DNP") is not None:
        return True
    return False


def find_components_by_attr(
    pro: Project,
    component_filter: Callable[[SymbolSchematic], bool],
    sheet_filter: Callable,
    label: str,
) -> list[str]:
    filtered_components = list(filter(component_filter, pro.get_all_sym()))
    log.debug(
        f"Found {len(filtered_components)} component{'s' if len(filtered_components) != 1 else ''} marked {label}"
    )

    references: list[str] = []

    for sym in filtered_components:
        references.append(sym.properties.ref.value)

        for project_instances in sym.instances:
            if project_instances.project_name != pro.project_name:
                continue
            for instance in project_instances.instances:
                if instance.reference not in references:
                    references.append(instance.reference)

    sheet_prop = get_sch_prop(pro.sch)
    sch_components = pro.get_all_sym()
    for sym in sch_components:
        for project_instances in sym.instances:
            if project_instances.project_name != pro.project_name:
                continue
            for instance in project_instances.instances:
                if instance.reference.startswith("#"):
                    continue
                if instance.reference not in references and any(
                    [uid in instance.path.segments and sheet_filter(prop) for uid, prop in sheet_prop.items()]
                ):
                    references.append(instance.reference)

    log.debug(f"{label} references from schematic: {' '.join(sorted(references))}")
    return references


def is_dnp(component: SymbolSchematic) -> bool:
    """Check whether component is DNP based on DNP property and attribute"""
    return component.dnp or component.properties.get_value("DNP") not in [None, "", "~"]


def is_not_in_bom(component: SymbolSchematic) -> bool:
    """Check whether component is Excluded from BOM based on attribute"""
    return not component.in_bom


def find_footprints_by_attr(board: Board, attribute: str) -> list[str]:
    footprints = []
    for fp in board.footprints:
        if getattr(fp.attributes, attribute) and not fp.attributes.board_only:
            footprints.append(fp.properties.ref.value)
    return footprints


def update_footprints_state(references: list[str], board: Board, attr: str) -> None:
    for footprint in board.footprints:
        if footprint.attributes.board_only:
            continue

        ref = footprint.properties.ref.value
        state = ref in references

        if getattr(footprint.attributes, attr) != state:
            setattr(footprint.attributes, attr, state)
            log.debug(f"Setting {ref} `{attr}` to: {state}")
