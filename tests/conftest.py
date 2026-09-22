from typing import cast

import kmake_test_common
import pytest
from _pytest.config import Config
from _pytest.config.argparsing import Parser
from _pytest.fixtures import FixtureRequest


def pytest_addoption(parser: Parser) -> None:
    parser.addoption("--kicad-version", action="store", default="10")


def pytest_configure(config: Config) -> None:
    kmake_test_common.KICAD_VERSION = cast(str, config.getoption("--kicad-version"))


@pytest.fixture
def kicad_version(request: FixtureRequest) -> str:
    # Cast version to string, due to default="10" there is never none
    return cast(str, request.config.getoption("--kicad-version"))
