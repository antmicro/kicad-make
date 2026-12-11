import logging
import shutil
import unittest
from pathlib import Path

import yaml
from askiff import Schematic
from kmake_test_common import KicadProject, KmakeTestCase


class BomTest(KmakeTestCase, unittest.TestCase):
    def __init__(self, method_name: str = "runTest") -> None:
        KmakeTestCase.__init__(self, "bom")
        unittest.TestCase.__init__(self, method_name)

    def template_test(self, args: list[str], reference: Path, out_path: Path, fails: bool) -> None:
        if fails:
            with self.assertLogs(level=logging.WARNING), self.assertRaises(SystemExit):
                self.run_test_command(args)
        else:
            self.run_test_command(args)

            def norm(file: Path) -> list[str]:
                return sorted([",".join([cell.replace(' "', '"') for cell in line.split(",")]) for line in open(file)])

            self.assertListEqual(norm(reference), norm(out_path))

    def test_output_file(self) -> None:
        self.template_test(
            ["--output", "bom.csv"],
            self.ref_dir / "BOM-populated.csv",
            self.target_dir / "bom.csv",
            False,
        )

    def test_default_fields(self) -> None:
        self.template_test(
            [],
            self.ref_dir / "BOM-populated.csv",
            self.target_dir / "doc" / "test_project-BOM-populated.csv",
            False,
        )

    def test_populated(self) -> None:
        self.template_test(
            ["--fields", "Reference", "Quantity", "Value", "Footprint", "Manufacturer", "MPN"],
            self.ref_dir / "BOM-populated.csv",
            self.target_dir / "doc" / "test_project-BOM-populated.csv",
            False,
        )

    def test_all(self) -> None:
        self.template_test(
            ["--all", "--fields", "Reference", "Quantity", "Value", "Footprint", "Manufacturer", "MPN", "DNP"],
            self.ref_dir / "BOM-ALL.csv",
            self.target_dir / "doc" / "test_project-BOM-ALL.csv",
            False,
        )

    def test_dnp(self) -> None:
        self.template_test(
            ["--dnp", "--fields", "Reference", "Quantity", "Value", "Footprint", "Manufacturer", "MPN"],
            self.ref_dir / "BOM-DNP.csv",
            self.target_dir / "doc" / "test_project-BOM-DNP.csv",
            False,
        )

    def test_no_ignore(self) -> None:
        self.template_test(
            [
                "--all",
                "--no-ignore",
                "--fields",
                "Reference",
                "Quantity",
                "Value",
                "Footprint",
                "Manufacturer",
                "MPN",
                "DNP",
            ],
            self.ref_dir / "BOM-ALL-no-ignore.csv",
            self.target_dir / "doc" / "test_project-BOM-ALL.csv",
            False,
        )

    def test_reference_not_grouped(self) -> None:
        self.template_test(
            [
                "--all",
                "--no-group-references",
                "--fields",
                "Reference Designators",
                "Manufacturer",
                "Manufacturer Part Number",
                "DNP",
                "Description",
            ],
            self.ref_dir / "BOM-ALL-ReferenceNotGrouped.csv",
            self.target_dir / "doc" / "test_project-BOM-ALL-ReferenceNotGrouped.csv",
            False,
        )

    def test_invalid_field(self) -> None:
        self.template_test(
            ["--fields", "wrongField"],
            self.ref_dir / "BOM-ALL-no-ignore.csv",
            self.target_dir / "doc" / "test_project-BOM-ALL.csv",
            True,
        )

    def test_yaml(self) -> None:
        # Add MPN & manufacturer to U2
        sch = Schematic().from_file(self.target_dir / "receiver.kicad_sch")
        for s in sch.symbols:
            ref = s.properties.ref.value
            if ref == "U2":
                s.properties.set("MPN", "U2-test-MPN")
                s.properties.set("Manufacturer", "U2-test-Manufacturer")
        sch.to_file()
        self.project_repo.git.add(A=True)
        self.project_repo.index.commit("Prepare Testcase")

        self.kpro = KicadProject()
        hw_pro_path = self.TEST_DIR / "share-dir" / "hwproject.yaml"
        hw_pro_target = self.target_dir / "hwproject.yaml"
        shutil.copy(hw_pro_path, hw_pro_target)
        args = ["--yaml"]
        self.run_test_command(args)
        ref = yaml.safe_load(Path(self.ref_dir / "test_project-BOM-populated.yaml").read_text())
        target = yaml.safe_load(Path(self.target_dir / "doc" / "test_project-BOM-populated.yaml").read_text())
        target["target"].pop("sha")  # Remove sha as it is subject to change
        target.pop("bom_creation_date")  # Remove date as it is subject to change
        self.assertDictEqual(ref, target)


if __name__ == "__main__":
    unittest.main()
