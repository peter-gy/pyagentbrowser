from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

chrome_executable = importlib.import_module("scripts.check_chrome").chrome_executable
firefox_executable = importlib.import_module("scripts.check_firefox").firefox_executable

# The engine otherwise fetches the Chrome release feed once per launched browser
# and reports an outdated build as a warning on the next response.
os.environ.setdefault("AGENT_BROWSER_NO_VERSION_CHECK", "1")

_skipped_integration: list[str] = []


@pytest.fixture
def chrome_path() -> Path:
    path = chrome_executable()
    if path is None:
        pytest.skip("Chrome executable not available. Set PYAGENTBROWSER_CHROME or install Chrome")
    return path


@pytest.fixture
def firefox_path() -> Path:
    path = firefox_executable()
    if path is None:
        pytest.skip("Firefox executable not available. Set PYAGENTBROWSER_FIREFOX")
    return path


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    if os.environ.get("PYAGENTBROWSER_FAIL_ON_SKIP") != "1":
        return
    if getattr(report, "wasxfail", None):
        return
    if "integration" not in report.keywords or not report.skipped:
        return
    reason = str(report.longrepr)
    _skipped_integration.append(f"{report.nodeid}: {reason}")


def pytest_sessionstart() -> None:
    _skipped_integration.clear()


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    if os.environ.get("PYAGENTBROWSER_FAIL_ON_SKIP") != "1" or not _skipped_integration:
        return
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.section("skipped integration coverage")
        for skipped in _skipped_integration:
            reporter.line(skipped)
    session.exitstatus = pytest.ExitCode.TESTS_FAILED
