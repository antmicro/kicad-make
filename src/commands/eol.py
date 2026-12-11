"""kmake EOL (End-Of-Life) component validation command."""

import argparse
import logging

from common.kicad_project import KicadProject

log = logging.getLogger(__name__)

EOL_STATUSES: tuple[str, ...] = ("NRND", "OBSOLETE")


def add_subparser(subparsers: argparse._SubParsersAction) -> None:
    """Create kmake eol subparser"""

    parser = subparsers.add_parser(
        "eol",
        help="Check components on schematics for End-Of-Life lifecycle statuses (NRND, OBSOLETE)",
        description="Validate components on schematics against the Lifecycle field of the "
        "corresponding symbol in the project library and print those marked as NRND or OBSOLETE.",
    )
    parser.set_defaults(func=run)


def _build_lifecycle_lookup(pro: KicadProject) -> dict[str, str]:
    """Build a map of symbol name -> Lifecycle value from every project symbol library."""
    lifecycle_by_symbol: dict[str, str] = {}
    for _lib_name, symbol_lib in pro.lib.sym:
        for symbol in symbol_lib.symbols():
            lifecycle = symbol.properties.get_value("Lifecycle")
            if lifecycle:
                lifecycle_by_symbol[symbol.lib_id.name] = lifecycle
    return lifecycle_by_symbol


def run(pro: KicadProject, args: argparse.Namespace) -> None:
    """Scan schematics and print components whose symbol lifecycle is NRND or OBSOLETE."""
    lifecycle_lookup = _build_lifecycle_lookup(pro)

    flagged: list[str] = []
    for schematic in pro.sch:
        for symbol in schematic.symbols:
            lifecycle = lifecycle_lookup.get(symbol.lib_id.name)
            if lifecycle is None or lifecycle not in EOL_STATUSES:
                continue
            ref = symbol.properties.ref.value
            mpn = symbol.properties.get_value("MPN")
            flagged.append(f"{ref}: {symbol.lib_id.name} (Lifecycle={lifecycle}, MPN={mpn})")

    if flagged:
        log.warning(f"Found {len(flagged)} End-Of-Life component(s):")
        print("\n".join(flagged))
    else:
        log.info("No End-Of-Life components found.")
