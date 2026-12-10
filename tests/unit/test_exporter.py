# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

"""lustrefs-exporter management unit tests."""

import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import exporter
import pytest
from charmlibs.apt import PackageNotFoundError
from charmlibs.systemd import SystemdError
from constants import APT_GET_EXECUTABLE, LUSTREFS_EXPORTER_DEB, LUSTREFS_EXPORTER_SERVICE
from errors import LustreExporterError
from pytest_mock import MockerFixture

CHARM_DIR = Path("/var/lib/juju/agents/unit-lustre-0/charm")


class TestEnsureInstalled:
    """Exporter install tests."""

    @pytest.fixture(scope="function", autouse=True)
    def mock_from_installed_package(self, mocker: MockerFixture) -> MagicMock:
        """Mock the dpkg lookup to report the exporter package as not installed."""
        mocked = mocker.patch("exporter.apt.DebianPackage.from_installed_package", autospec=True)
        mocked.side_effect = PackageNotFoundError("not installed")
        return mocked

    @pytest.fixture(scope="function", autouse=True)
    def mock_run(self, mocker: MockerFixture) -> MagicMock:
        """Mock subprocess.run."""
        return mocker.patch("exporter.subprocess.run", autospec=True)

    @pytest.fixture(scope="function", autouse=True)
    def mock_service_enable(self, mocker: MockerFixture) -> MagicMock:
        """Mock systemd service enable."""
        return mocker.patch("exporter.service_enable", autospec=True)

    @pytest.fixture(scope="function", autouse=True)
    def mock_service_start(self, mocker: MockerFixture) -> MagicMock:
        """Mock systemd service start."""
        return mocker.patch("exporter.service_start", autospec=True)

    def test_success(
        self, mock_run: MagicMock, mock_service_enable: MagicMock, mock_service_start: MagicMock
    ) -> None:
        """The bundled deb is installed with apt-get and the service is enabled and started."""
        exporter.ensure_installed(CHARM_DIR)

        mock_run.assert_called_once()
        args, kwargs = mock_run.call_args
        assert args[0] == [
            APT_GET_EXECUTABLE,
            "install",
            "-y",
            str(CHARM_DIR / LUSTREFS_EXPORTER_DEB),
        ]
        assert kwargs["check"] is True
        assert kwargs["env"]["DEBIAN_FRONTEND"] == "noninteractive"
        mock_service_enable.assert_called_once_with(LUSTREFS_EXPORTER_SERVICE)
        mock_service_start.assert_called_once_with(LUSTREFS_EXPORTER_SERVICE)

    def test_skips_install_if_already_installed(
        self, mock_from_installed_package: MagicMock, mock_run: MagicMock
    ) -> None:
        """An already installed exporter is not installed again."""
        mock_from_installed_package.side_effect = None

        exporter.ensure_installed(CHARM_DIR)

        mock_run.assert_not_called()

    def test_query_fails(
        self, mock_from_installed_package: MagicMock, mock_run: MagicMock
    ) -> None:
        """A failure querying dpkg raises LustreExporterError without attempting an install."""
        mock_from_installed_package.side_effect = subprocess.CalledProcessError(2, "dpkg")

        with pytest.raises(LustreExporterError):
            exporter.ensure_installed(CHARM_DIR)
        mock_run.assert_not_called()

    @pytest.mark.parametrize(
        "error",
        [
            subprocess.CalledProcessError(100, "apt-get", stderr="E: unable to locate"),
            FileNotFoundError(APT_GET_EXECUTABLE),
        ],
    )
    def test_apt_get_fails(
        self,
        mock_run: MagicMock,
        mock_service_enable: MagicMock,
        mock_service_start: MagicMock,
        error: Exception,
    ) -> None:
        """A failed or missing apt-get raises LustreExporterError without starting the service."""
        mock_run.side_effect = error

        with pytest.raises(LustreExporterError):
            exporter.ensure_installed(CHARM_DIR)
        mock_service_enable.assert_not_called()
        mock_service_start.assert_not_called()

    def test_service_start_fails(self, mock_service_start: MagicMock) -> None:
        """A systemd failure starting the service raises LustreExporterError."""
        mock_service_start.side_effect = SystemdError("start failed")

        with pytest.raises(LustreExporterError):
            exporter.ensure_installed(CHARM_DIR)


class TestIsRunning:
    """Exporter service state tests."""

    def test_is_running(self, mocker: MockerFixture) -> None:
        """The exporter's systemd service state is reported."""
        mock_running = mocker.patch("exporter.service_running", return_value=True)

        assert exporter.is_running() is True
        mock_running.assert_called_once_with(LUSTREFS_EXPORTER_SERVICE)
