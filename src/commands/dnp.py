import argparse
import itertools
import logging
import re
import sys
from dataclasses import dataclass
from collections.abc import Callable

from askiff import Board, Project, Schematic
from askiff.footprint import Footprint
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

    check_cleanup(pro, args, broken_logs)

    # Get all components that are marked DNP
    dnp_components = find_components_by_attr(pro, is_dnp)
    log.debug(f"Found {len(dnp_components)} schematic component{'s' if len(dnp_components) != 1 else ''} marked DNP")

    # Get all components that are marked Exclude from bill of materials
    exclude_from_bom_components = find_components_by_attr(pro, not_in_bom)
    log.debug(
        f"Found {len(exclude_from_bom_components)} schematic component"
        "{'s' if len(exclude_from_bom_components) != 1 else ''} marked Exclude from BOM"
    )

    # Get symbol references from schematics
    sym_dnp = []
    sym_exclude_from_bom_components = []

    log.debug("Collecting all symbol references in schematics.")
    for sym in dnp_components:
        sym_dnp.append(sym.properties.ref.value)

        for project_instances in sym.instances:
            if project_instances.project_name != pro.project_name:
                continue
            for instance in project_instances.instances:
                if instance.reference not in sym_dnp:
                    sym_dnp.append(instance.reference)

    sheet_prop = get_sch_prop(pro.sch)
    # resolve sheet level dnp
    for schematic in pro.sch:
        for symbol in schematic.symbols:
            for project_instances in symbol.instances:
                if project_instances.project_name != pro.project_name:
                    continue
                for instance in project_instances.instances:
                    if instance.reference.startswith("#"):
                        continue
                    if instance.reference not in sym_dnp and any(
                        [uid in instance.path.segments and prop.dnp for uid, prop in sheet_prop.items()]
                    ):
                        sym_dnp.append(instance.reference)
    log.debug(f"DNP references from schematic: {' '.join(sorted(sym_dnp))}")

    for sym in exclude_from_bom_components:
        sym_exclude_from_bom_components.append(sym.properties.ref.value)
        for project_instances in sym.instances:
            if project_instances.project_name != pro.project_name:
                continue
            for instance in project_instances.instances:
                if instance.reference not in sym_exclude_from_bom_components:
                    sym_exclude_from_bom_components.append(instance.reference)

    # resolve sheet level exclude from BOM components
    for schematic in pro.sch:
        for symbol in schematic.symbols:
            for project_instances in symbol.instances:
                if project_instances.project_name != pro.project_name:
                    continue
                for instance in project_instances.instances:
                    if instance.reference.startswith("#"):
                        continue
                    if instance.reference not in sym_exclude_from_bom_components and any(
                        [uid in instance.path.segments and not prop.in_bom for uid, prop in sheet_prop.items()]
                    ):
                        sym_exclude_from_bom_components.append(instance.reference)
    log.debug(f"Exclude from bom references from schematic: {' '.join(sorted(sym_exclude_from_bom_components))}")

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

        for sym in sym_exclude_from_bom_components:
            if sym not in fp_not_in_bom:
                broken_logs.append(f"Component {sym} marked as Exclude from bill of materials only in schematics")
        for fp_ref in fp_not_in_bom:
            if fp_ref not in sym_exclude_from_bom_components:
                broken_logs.append(f"Component {fp_ref} marked as Exclude from bill of materials only in PCB")

        sch_components = find_components_by_attr(pro, lambda _: True)
        ref_values = [comp.properties.ref.value for comp in sch_components]

        for fp in pcb.footprints:
            value_prop = fp.properties.get("Value")
            short_name = f"{fp.properties.ref.value}: {value_prop.value if value_prop else ''}"

            # Display warnings for components only on PCB
            if fp.properties.ref.value not in ref_values:
                warnings = []

                if fp.attributes.board_only:
                    warnings.append("marked as 'Only on PCB'")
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

    update_footprint_state(sym_dnp, pcb, set_fp_dnp_state)
    update_footprint_state(sym_exclude_from_bom_components, pcb, set_fp_not_in_bom_state)
    pro.save()


def check_cleanup(pro: Project, args: argparse.Namespace, broken_logs: list[str]) -> None:
    """Count components that have legacy dnp propety set"""
    cleanup_list = find_components_by_attr(pro, is_legacy_dnp)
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


def is_dnp(component: SymbolSchematic) -> bool:
    """Check whether component is DNP based on DNP property and attribute"""
    if component.dnp or component.properties.get_value("DNP") not in [None, "", "~"]:
        return True
    return False


def not_in_bom(component: SymbolSchematic) -> bool:
    """Check whether component is Excluded from BOM based on attribute"""
    if not component.in_bom:
        return True
    return False


def find_components_by_attr(pro: Project, condition: Callable) -> list[SymbolSchematic]:
    symbols = []
    for schematic in pro.sch:
        symbols.extend([symbol for symbol in schematic.symbols if condition(symbol)])
    return symbols


def find_footprints_by_attr(board: Board, attribute: str) -> list[str]:
    footprints = []
    for fp in board.footprints:
        if getattr(fp.attributes, attribute) and not fp.attributes.board_only:
            footprints.append(fp.properties.ref.value)
    return footprints


def update_footprint_state(references: list[str], board: Board, set_state: Callable) -> None:
    for footprint in board.footprints:
        set_state(footprint, footprint.properties.ref.value in references)


def set_fp_dnp_state(footprint: Footprint, state: bool) -> None:
    if not footprint.attributes.board_only and footprint.attributes.dnp != state:
        footprint.attributes.dnp = state
        log.debug(f"Setting {footprint.properties.ref.value} DNP to: {state}")


def set_fp_not_in_bom_state(footprint: Footprint, state: bool) -> None:
    if not footprint.attributes.board_only and footprint.attributes.exclude_from_bom != state:
        footprint.attributes.exclude_from_bom = state
        log.debug(f"Setting {footprint.properties.ref.value} Exclude from BOM to: {state}")
