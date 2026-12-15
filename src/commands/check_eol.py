"""kmake EOL (End-Of-Life) component validation command."""

import argparse
import logging
import sys

from askiff import Project

log = logging.getLogger(__name__)

EOL_STATUSES: tuple[str, ...] = ("NRND", "OBSOLETE")


def add_subparser(subparsers: argparse._SubParsersAction) -> None:
    """Create kmake eol subparser"""

    parser = subparsers.add_parser(
        "check-eol",
        help="Check components on schematics for End-Of-Life lifecycle statuses (NRND, OBSOLETE)",
        description="Validate components on schematics against the Lifecycle field of the "
        "corresponding symbol in the project library and print those marked as NRND or OBSOLETE.",
    )
    parser.set_defaults(func=run)


def _build_lookup(pro: Project) -> dict[str, tuple[str, str]]:
    """Build a map of symbol name -> (Lifecycle, MPN) value from every project symbol library."""
    lifecycle_by_symbol: dict[str, tuple[str, str]] = {}
    for _lib_name, symbol_lib in pro.lib.sym:
        for symbol in symbol_lib.symbols():
            lifecycle = symbol.properties.get_value("Lifecycle")
            mpn = symbol.properties.get_value("MPN")
            lifecycle_by_symbol[symbol.lib_id.name] = lifecycle, mpn
    return lifecycle_by_symbol


def run(pro: Project, args: argparse.Namespace) -> None:
    """Scan schematics and print components whose symbol lifecycle is NRND or OBSOLETE."""
    symbol_lookup = _build_lookup(pro)

    flagged: list[str] = []
    for schematic in pro.sch:
        for symbol in schematic.symbols:
            lkp = symbol_lookup.get(symbol.lib_id.name)
            if not lkp:
                # Symbol not in library
                continue
            lib_lifecycle, lib_mpn = lkp
            ref = symbol.properties.ref.value
            mpn = symbol.properties.get_value("MPN")
            if lib_lifecycle in EOL_STATUSES:
                flagged.append(f"{ref}: {symbol.lib_id.name} (Lifecycle={lib_lifecycle}, MPN={mpn})")
            elif lib_mpn != mpn:
                flagged.append(f"{ref}: {symbol.lib_id.name} (MPN differs from lib, MPN={mpn}, LIB_MPN={lib_mpn})")

    if flagged:
        log.warning(f"Found {len(flagged)} component(s) with Lifecycle issues:")
        for f in flagged:
            log.warning(f)
        sys.exit(1)
    else:
        log.info("No End-Of-Life components found.")
