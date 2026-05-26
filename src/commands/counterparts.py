import argparse

from common.kicad_project import KicadProject

def add_subparser(subparsers: argparse._SubParsersAction) -> None:
    """Create kmake counterparts subparser"""

    parser = subparsers.add_parser(
        "counterparts",
        help="Generate project specific counterparts list",
        description="Generate counterparts list for the components used in the project based on global counterparts list"
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("-p", "--path", action="store", help="Provide global list custom path")
    parser.set_defaults(func=run)

def run(pro: KicadProject, args: argparse.Namespace) -> None:
