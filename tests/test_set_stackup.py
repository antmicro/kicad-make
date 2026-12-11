import logging
import unittest
from pathlib import Path

from askiff import Project
from askiff.board import LayerDef
from askiff.common_pcb import Layer, LayerFunction
from kmake_test_common import KmakeTestCase


class SetStackupTest(KmakeTestCase, unittest.TestCase):
    assert_project_unmodified: bool = False

    def __init__(self, method_name: str = "runTest") -> None:
        KmakeTestCase.__init__(
            self,
            "set-stackup",
            kmake_config_dir=str(self.TEST_DIR / "kmake-config-dir"),
        )
        unittest.TestCase.__init__(self, method_name)

    def test_set_stackup_not_existing_template_argument(self) -> None:
        # we should exit with error
        with self.assertRaises(SystemExit) as cm:
            # error message is logged
            with self.assertLogs(level=logging.ERROR) as log:
                self.run_test_command(["doesnt_exist"])
            self.assertIn("Stackup template doesnt_exist not found", log.output[0])

        self.assertEqual(cm.exception.code, -1)

    def test_set_stackup_correct_template_argument(self) -> None:
        template_dir = Path(self.TEST_DIR / "kmake-config-dir" / "templates" / "stackup" / "8L")
        with self.assertLogs(level=logging.INFO) as log:
            self.run_test_command(["8L"])
        self.assertIn("Stackup updated successfully", log.output[2])

        stackup_template = Project(template_dir).load().pcb_root
        stackup_target = Project(self.kpro.pcb_file.parent).load().pcb_root

        assert stackup_template and stackup_target
        assert stackup_target.setup.stackup == stackup_template.setup.stackup

        imported_list = list()

        for template_layer in stackup_template.layer_map:
            for layer in stackup_target.layer_map:
                # Compare only imported layers
                if layer.layer == template_layer.layer:
                    imported_list.append(template_layer)

        assert len(imported_list) == 30
        in4 = [layer for layer in stackup_target.layer_map if layer.layer == Layer.CU_IN(4)]
        assert in4 == [LayerDef(Layer.CU_IN(4), LayerFunction.JUMPER, None)]

        assert imported_list == stackup_template.layer_map

    def test_set_stackup_force_template_argument(self) -> None:
        template_dir = Path(self.TEST_DIR / "kmake-config-dir" / "templates" / "stackup" / "8L")
        with self.assertLogs(level=logging.INFO) as log:
            self.run_test_command(["8L", "-f"])
        self.assertIn("Stackup updated successfully", log.output[2])

        stackup_template = Project(template_dir).load().pcb_root
        stackup_target = Project(self.kpro.pcb_file.parent).load().pcb_root

        assert stackup_template and stackup_target
        assert stackup_target.setup.stackup == stackup_template.setup.stackup
        assert stackup_target.layer_map == stackup_template.layer_map

    def test_list_stackups(self) -> None:
        with self.assertLogs(level=logging.INFO) as log:
            self.run_test_command(["-l"])
        self.assertIn(" - 8L", log.output[1])


if __name__ == "__main__":
    unittest.main()
