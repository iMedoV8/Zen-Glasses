import importlib.util
import os
import signal
import socket
import subprocess
import sys
import webbrowser
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "start.py"
ADDRESS = "https://localhost:8472"


@pytest.fixture
def launcher(monkeypatch, tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    (root / ".venv").mkdir()
    (root / "certs").mkdir()
    for path in ("certs/test-cert.pem", "certs/test-key.pem"):
        (root / path).touch()
    monkeypatch.chdir(tmp_path)
    for name in os.environ:
        if name.startswith("ZEN_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("ZEN_PORT", "8472")
    monkeypatch.setenv("ZEN_SSL_CERTFILE", "certs/test-cert.pem")
    monkeypatch.setenv("ZEN_SSL_KEYFILE", "certs/test-key.pem")

    connect = Mock(side_effect=ConnectionRefusedError)
    child = Mock(spec=subprocess.Popen)
    child.poll.return_value = None

    def finish(*, timeout=None):
        child.poll.return_value = 0
        return 0

    child.wait.side_effect = finish
    popen = Mock(return_value=child)
    run = Mock(return_value=subprocess.CompletedProcess(["make", "check"], 7))
    browser = Mock()
    set_signal = Mock(return_value=signal.SIG_DFL)
    monkeypatch.setattr(socket, "create_connection", connect)
    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(webbrowser, "open", browser)
    monkeypatch.setattr(signal, "signal", set_signal)

    clock = SimpleNamespace(now=0.0)
    system = SimpleNamespace(platform=sys.platform, executable=sys.executable)

    def sleep(seconds):
        clock.now += seconds

    def start(*args):
        assert SCRIPT.is_file(), "scripts/start.py has not been implemented yet"
        spec = importlib.util.spec_from_file_location("start_script", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        monkeypatch.setattr(module, "ROOT", root)
        monkeypatch.setattr(module, "sys", system)
        monkeypatch.setattr(module, "time", SimpleNamespace(monotonic=lambda: clock.now, sleep=sleep))
        return module.main(list(args))

    return SimpleNamespace(
        start=start,
        root=root,
        connect=connect,
        child=child,
        popen=popen,
        run=run,
        browser=browser,
        clock=clock,
        system=system,
        set_signal=set_signal,
    )


def test_start_script_stops_when_environment_missing(launcher, capsys):
    (launcher.root / ".venv").rmdir()

    assert launcher.start() == 1

    assert "make setup" in capsys.readouterr().out
    launcher.connect.assert_not_called()
    launcher.popen.assert_not_called()


@pytest.mark.parametrize("missing", ["test-cert.pem", "test-key.pem"])
def test_start_script_stops_when_certificate_missing(launcher, capsys, missing):
    (launcher.root / "certs" / missing).unlink()

    assert launcher.start() == 1

    output = capsys.readouterr().out
    assert missing in output
    assert "mkcert" in output and "docs/README.md" in output
    launcher.connect.assert_not_called()
    launcher.popen.assert_not_called()


def test_start_script_stops_when_port_busy(launcher, capsys):
    launcher.connect.side_effect = None
    launcher.connect.return_value = nullcontext()

    assert launcher.start() == 1

    output = capsys.readouterr().out
    assert "may already be running" in output and ADDRESS in output
    assert launcher.connect.call_args.args == (("127.0.0.1", 8472),)
    launcher.popen.assert_not_called()
    launcher.browser.assert_not_called()


def test_start_script_opens_start_page_when_port_ready(launcher, capsys):
    def connect(address, *, timeout):
        assert address == ("127.0.0.1", 8472)
        if launcher.clock.now < 2:
            launcher.browser.assert_not_called()
            raise ConnectionRefusedError
        return nullcontext()

    launcher.connect.side_effect = connect

    assert launcher.start() == 0

    assert 2 <= launcher.clock.now < 15
    launcher.browser.assert_called_once_with(ADDRESS)
    assert launcher.popen.call_args.args == ([sys.executable, "-m", "zen_glasses.api"],)
    assert launcher.popen.call_args.kwargs["cwd"] == launcher.root
    for stream in ("stdout", "stderr"):
        assert launcher.popen.call_args.kwargs.get(stream) is None
    output = capsys.readouterr().out
    assert ADDRESS in output
    assert (
        "On the iPhone (same Wi-Fi): point the camera at the QR code on the laptop and tap the link" in output
    )
    assert "Press Ctrl+C here to stop" in output


def test_start_script_stops_waiting_when_child_exits(launcher, capsys):
    def poll():
        return 7 if launcher.clock.now >= 1 else None

    launcher.child.poll.side_effect = poll

    assert launcher.start() != 0

    assert 1 <= launcher.clock.now < 15
    assert "stopped" in capsys.readouterr().out
    launcher.browser.assert_not_called()
    launcher.child.terminate.assert_not_called()


def test_start_script_times_out_and_stops_the_child(launcher, capsys):
    assert launcher.start() == 1

    assert launcher.clock.now == 180
    output = capsys.readouterr().out
    assert output.count("Still loading the models…") == 11
    assert "3 minutes" in output
    launcher.browser.assert_not_called()
    launcher.child.terminate.assert_called_once_with()
    launcher.child.wait.assert_called_once_with(timeout=10)


def test_start_script_stops_child_on_ctrl_c(launcher, capsys):
    launcher.connect.side_effect = [ConnectionRefusedError, nullcontext()]
    launcher.child.wait.side_effect = [KeyboardInterrupt, 0]

    assert launcher.start() == 0

    launcher.child.terminate.assert_called_once_with()
    assert launcher.child.wait.call_args.kwargs == {"timeout": 10}
    launcher.child.kill.assert_not_called()
    assert "Zen Glasses stopped." in capsys.readouterr().out


def test_start_script_kills_unresponsive_child_on_sigterm(launcher, capsys):
    def wait(*, timeout=None):
        if timeout == 10:
            raise subprocess.TimeoutExpired("zen_glasses.api", timeout)
        if launcher.child.kill.called:
            return -9
        signum, handler = launcher.set_signal.call_args.args
        assert signum == signal.SIGTERM
        handler(signum, None)

    launcher.connect.side_effect = [ConnectionRefusedError, nullcontext()]
    launcher.child.wait.side_effect = wait

    assert launcher.start() == 0

    assert [call[0] for call in launcher.child.method_calls][-4:] == ["terminate", "wait", "kill", "wait"]
    assert "Zen Glasses stopped." in capsys.readouterr().out


def test_start_script_fake_mode_sets_child_environment(launcher, monkeypatch):
    monkeypatch.setenv("ZEN_DETECTIONS", "real")
    launcher.connect.side_effect = [ConnectionRefusedError, nullcontext()]

    assert launcher.start("--fake") == 0

    assert launcher.popen.call_args.kwargs["env"]["ZEN_DETECTIONS"] == "fake"
    assert launcher.popen.call_args.kwargs["env"]["ZEN_PORT"] == "8472"
    assert os.environ["ZEN_DETECTIONS"] == "real"


def test_start_script_no_browser_prints_address(launcher, capsys):
    launcher.connect.side_effect = [ConnectionRefusedError, nullcontext()]

    assert launcher.start("--no-browser") == 0

    launcher.browser.assert_not_called()
    assert ADDRESS in capsys.readouterr().out


def test_start_script_check_runs_make_check(launcher):
    (launcher.root / "certs" / "test-cert.pem").unlink()

    assert launcher.start("--check") == 7

    assert launcher.run.call_args.args == (["make", "check"],)
    assert launcher.run.call_args.kwargs["cwd"] == launcher.root
    assert launcher.run.call_args.kwargs["env"]["UV_OFFLINE"] == "1"
    assert launcher.run.call_args.kwargs["env"]["UV_NO_SYNC"] == "1"
    launcher.connect.assert_not_called()
    launcher.popen.assert_not_called()
    launcher.browser.assert_not_called()


def test_start_script_help_lists_all_flags(launcher, capsys):
    with pytest.raises(SystemExit) as exc:
        launcher.start("--help")

    assert exc.value.code == 0
    output = capsys.readouterr().out
    assert all(flag in output for flag in ("--fake", "--check", "--no-browser", "--help"))
    launcher.popen.assert_not_called()


def mac_interface(device, address, *, status="active"):
    return (
        f"{device}: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST> mtu 1500\n"
        f"\tinet {address} netmask 0xffffff00\n"
        f"\tstatus: {status}\n"
    )


@pytest.fixture
def mac_launcher(launcher):
    launcher.system.platform = "darwin"
    (launcher.root / ".env.hotspot").write_text('ZEN_HOTSPOT_SSID="Test Hotspot"\n')
    launcher.connect.side_effect = [ConnectionRefusedError, nullcontext()]
    launcher.interfaces = lambda: mac_interface("en0", "192.168.100.27")
    launcher.certificate_names = "DNS:localhost, IP Address:192.168.100.27, DNS:Demo-Mac.local"

    def run(command, **_kwargs):
        match command:
            case ["/sbin/ifconfig", "-a"]:
                output = launcher.interfaces()
            case ["/usr/sbin/networksetup", "-listallhardwareports"]:
                output = "Hardware Port: Ethernet\nDevice: en0\n\nHardware Port: Wi-Fi\nDevice: en2\n"
            case ["/usr/sbin/networksetup", "-setairportnetwork", "en2", "Test Hotspot"]:
                output = ""
            case ["/usr/sbin/scutil", "--get", "LocalHostName"]:
                output = "demo-mac\n"
            case ["/usr/bin/openssl", "x509", "-in", _, "-noout", "-text"]:
                output = "            X509v3 Subject Alternative Name:\n"
                output += f"                {launcher.certificate_names}\n"
            case _:
                pytest.fail(f"Unexpected launcher command {command}")
        return subprocess.CompletedProcess(command, 0, stdout=output)

    launcher.run.side_effect = run
    return launcher


def test_screen_connect_page_keeps_certificate_covered_wifi_address(mac_launcher):
    assert mac_launcher.start("--prepare-mac-network") == 0

    assert mac_launcher.popen.call_args.kwargs["env"]["ZEN_CONNECT_ADDRESS"] == "192.168.100.27"
    assert not any("networksetup" in call.args[0][0] for call in mac_launcher.run.call_args_list)


def test_screen_connect_page_uses_certificate_hostname_on_existing_hotspot(mac_launcher, capsys):
    mac_launcher.interfaces = lambda: mac_interface("en0", "172.20.10.4")

    assert mac_launcher.start("--prepare-mac-network") == 0

    assert mac_launcher.popen.call_args.kwargs["env"]["ZEN_CONNECT_HOSTNAME"] == "demo-mac.local"
    assert not any("networksetup" in call.args[0][0] for call in mac_launcher.run.call_args_list)
    assert "https://demo-mac.local:8472/pair" in capsys.readouterr().out


def test_screen_connect_page_joins_saved_hotspot_and_waits_for_its_address(mac_launcher):
    def interfaces():
        if mac_launcher.clock.now < 2:
            return (
                mac_interface("lo0", "127.0.0.1")
                + mac_interface("en0", "192.168.100.27", status="inactive")
                + mac_interface("utun4", "10.10.0.25")
                + mac_interface("en2", "169.254.1.20")
            )
        mac_launcher.popen.assert_not_called()
        return mac_interface("en2", "172.20.10.4")

    mac_launcher.interfaces = interfaces

    assert mac_launcher.start("--prepare-mac-network") == 0

    assert mac_launcher.clock.now == 2
    joins = [call.args[0] for call in mac_launcher.run.call_args_list if "-setairportnetwork" in call.args[0]]
    assert joins == [["/usr/sbin/networksetup", "-setairportnetwork", "en2", "Test Hotspot"]]
    assert mac_launcher.popen.call_args.kwargs["env"]["ZEN_CONNECT_HOSTNAME"] == "demo-mac.local"


def test_screen_connect_page_reports_hotspot_timeout_before_starting(mac_launcher, capsys):
    mac_launcher.interfaces = lambda: mac_interface("en2", "169.254.10.25")

    assert mac_launcher.start("--prepare-mac-network") == 1

    assert mac_launcher.clock.now == 30
    assert "join it from the Mac’s Wi-Fi menu" in capsys.readouterr().out
    mac_launcher.popen.assert_not_called()


def test_screen_connect_page_reports_certificate_mismatch_before_starting(mac_launcher, capsys):
    mac_launcher.interfaces = lambda: mac_interface("en0", "172.20.10.4")
    mac_launcher.certificate_names = "DNS:localhost, DNS:other-mac.local"

    assert mac_launcher.start("--prepare-mac-network") == 1

    assert "certificate does not cover" in capsys.readouterr().out
    mac_launcher.popen.assert_not_called()


def test_start_script_without_hotspot_config_keeps_normal_start(launcher):
    launcher.connect.side_effect = [ConnectionRefusedError, nullcontext()]

    assert launcher.start("--prepare-mac-network") == 0

    launcher.run.assert_not_called()
    launcher.browser.assert_called_once_with(ADDRESS)
