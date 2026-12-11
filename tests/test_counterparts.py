import unittest
from pathlib import Path

import yaml
from askiff import Schematic
from kmake_test_common import KicadProject, KmakeTestCase


class CounterpartsTest(KmakeTestCase, unittest.TestCase):
    def __init__(self, method_name: str = "runTest") -> None:
        KmakeTestCase.__init__(self, "counterparts")
        unittest.TestCase.__init__(self, method_name)

    def setUp(self) -> None:
        KmakeTestCase.setUp(self)
        self.reset_repo()

    def test_counterparts_generation(self) -> None:
        counterparts_dict_path = self.TEST_DIR / "share-dir" / "counterparts.yaml"
        args = ["-c", str(counterparts_dict_path.resolve())]
        self.run_test_command(args)
        ref = yaml.safe_load(Path(self.ref_dir / "hwproject.yaml").read_text())
        target = yaml.safe_load(Path(self.target_dir / "hwproject.yaml").read_text())
        self.assertDictEqual(ref, target)

    def reset_repo(self) -> None:
        """Reset repository to HEAD"""
        self.project_repo.git.reset("--hard", "HEAD")
        self.project_repo.git.clean("-fd")

        # Add MPN & manufacturer to some components
        sch = Schematic().from_file(self.target_dir / "receiver.kicad_sch")
        for s in sch.symbols:
            ref = s.properties.ref.value
            if ref == "R1" or ref == "R2":
                s.properties.set("MPN", "R-test-MPN")
                s.properties.set("Manufacturer", "R-test-Manufacturer")
            if ref == "U2":
                s.properties.set("MPN", "U2-test-MPN")
                s.properties.set("Manufacturer", "U2-test-Manufacturer")
        sch.to_file()
        self.project_repo.git.add(A=True)
        self.project_repo.index.commit("Prepare Testcase")

        self.kpro = KicadProject()
