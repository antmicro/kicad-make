import pytest


def pytest_addoption(parser):
    parser.addoption("--kicad-version", action="store", default="10")


@pytest.fixture
def kicad_version(request):
    return request.config.getoption("--kicad-version")
