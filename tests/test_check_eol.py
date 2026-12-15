import logging
import unittest
from unittest.mock import MagicMock

from kmake_test_common import KmakeTestCase


def _make_symbol_mock(lib_name: str, lifecycle: str | None = None, mpn: str | None = None) -> MagicMock:
    """Build a mock symbol definition that behaves like a real one for the eol command."""
    symbol = MagicMock()
    symbol.lib_id.name = lib_name

    props = MagicMock()
    props.get_value.side_effect = lambda name, default=None: {"Lifecycle": lifecycle, "MPN": mpn}.get(name, default)
    props.ref.value = lib_name
    symbol.properties = props
    return symbol


def _mock_project(symbols: list[MagicMock], schematic_symbols: list[MagicMock]) -> MagicMock:
    """Create a KicadProject-like mock exposing the structure the eol command touches."""
    lib = MagicMock()
    lib.symbols.side_effect = lambda: iter(symbols)

    schematic = MagicMock()
    schematic.symbols = schematic_symbols

    project = MagicMock()
    project.lib.sym = [("my_lib", lib)]
    project.sch = [schematic]
    return project


class EolTest(KmakeTestCase, unittest.TestCase):
    # Make sure to pass design_dir & tested_cmd to super class constructor
    def __init__(self, method_name: str = "runTest") -> None:
        KmakeTestCase.__init__(self, "check-eol")
        unittest.TestCase.__init__(self, method_name)

    def test_eol_command_runs(self) -> None:
        with self.assertLogs(level=logging.INFO) as log:
            self.run_test_command([])
        # command should complete without error
        output = "\n".join(log.output)
        self.assertIn("No End-Of-Life components found", output)

    def test_flags_nrnd_component(self) -> None:
        symbols = [_make_symbol_mock("part_nrnd", lifecycle="NRND", mpn="MPN-NRND")]
        sch_symbols = [_make_symbol_mock("part_nrnd", lifecycle=None, mpn="MPN-NRND")]
        project = _mock_project(symbols, sch_symbols)

        with self.assertRaises(SystemExit):
            with self.assertLogs(level=logging.INFO) as log:
                self.run_test_command([], project)

        output = "\n".join(log.output)
        self.assertIn("1 component(s) with Lifecycle issues", output)
        self.assertIn("part_nrnd", output)
        self.assertIn("Lifecycle=NRND", output)

    def test_flags_obsolete_component(self) -> None:
        symbols = [_make_symbol_mock("part_obs", lifecycle="OBSOLETE", mpn="MPN-OBS")]
        sch_symbols = [_make_symbol_mock("part_obs", lifecycle=None, mpn="MPN-OBS")]
        project = _mock_project(symbols, sch_symbols)

        with self.assertRaises(SystemExit):
            with self.assertLogs(level=logging.INFO) as log:
                self.run_test_command([], project)

        output = "\n".join(log.output)
        self.assertIn("Lifecycle=OBSOLETE", output)
        self.assertIn("part_obs", output)

    def test_flags_mpn_mismatch(self) -> None:
        # symbol in the library: ACTIVE + MPN-LIB
        # symbol placed on schematic with a different MPN -> must be flagged
        symbols = [_make_symbol_mock("part_mpn", lifecycle="ACTIVE", mpn="MPN-LIB")]
        sch_symbols = [_make_symbol_mock("part_mpn", lifecycle="ACTIVE", mpn="MPN-PLACED")]
        project = _mock_project(symbols, sch_symbols)

        with self.assertRaises(SystemExit):
            with self.assertLogs(level=logging.INFO) as log:
                self.run_test_command([], project)

        output = "\n".join(log.output)
        self.assertIn("MPN differs from lib", output)
        self.assertIn("MPN=MPN-PLACED", output)
        self.assertIn("LIB_MPN=MPN-LIB", output)

    def test_no_flag_when_all_ok(self) -> None:
        symbols = [
            _make_symbol_mock("part_ok1", lifecycle="ACTIVE", mpn="MPN-1"),
            _make_symbol_mock("part_ok2", lifecycle=None, mpn=None),
        ]
        sch_symbols = [_make_symbol_mock("part_ok1", lifecycle="ACTIVE", mpn="MPN-1")]
        project = _mock_project(symbols, sch_symbols)

        with self.assertLogs(level=logging.INFO) as log:
            self.run_test_command([], project)

        self.assertIn("No End-Of-Life components found", "\n".join(log.output))

    def test_skips_unknown_symbol(self) -> None:
        # schematic references a symbol that is not present in any library -> must be skipped
        sch_symbols = [_make_symbol_mock("not_in_lib", lifecycle="NRND", mpn="MPN-X")]
        project = _mock_project([], sch_symbols)

        with self.assertLogs(level=logging.INFO) as log:
            self.run_test_command([], project)

        self.assertIn("No End-Of-Life components found", "\n".join(log.output))

    def test_flags_mixed_schematic(self) -> None:
        symbols = [
            _make_symbol_mock("good_part", lifecycle="ACTIVE", mpn="MPN-GOOD"),
            _make_symbol_mock("bad_part", lifecycle="NRND", mpn="MPN-BAD"),
        ]
        sch_symbols = [
            _make_symbol_mock("good_part", lifecycle="ACTIVE", mpn="MPN-GOOD"),
            _make_symbol_mock("bad_part", lifecycle="ACTIVE", mpn="MPN-PLACED"),
        ]
        project = _mock_project(symbols, sch_symbols)

        with self.assertRaises(SystemExit):
            with self.assertLogs(level=logging.INFO) as log:
                self.run_test_command([], project)

        output = "\n".join(log.output)
        # NRND + MPN mismatch -> two flagged components
        self.assertIn("Lifecycle=NRND", output)
        self.assertIn("1 component(s)", output)


if __name__ == "__main__":
    unittest.main()
