"""Start the Zen Glasses brain and open the laptop pairing page."""

from __future__ import annotations

import argparse
import os
import re
import signal
import socket
import subprocess
import sys
import time
import webbrowser
from ipaddress import IPv4Address
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from zen_glasses.config import BrainSettings

ROOT = Path(__file__).resolve().parents[1]


def mac_command(*command: str, timeout: float = 5) -> str:
    result = subprocess.run(  # noqa: S603
        list(command),
        capture_output=True,
        text=True,
        check=True,
        timeout=timeout,
        env=os.environ | {"LC_ALL": "C"},
    )
    return result.stdout


def mac_lan_addresses(*, timeout: float = 5) -> dict[str, str]:
    from zen_glasses.config import is_lan_address

    addresses = {}
    output = mac_command("/sbin/ifconfig", "-a", timeout=timeout)
    # Physical Wi-Fi and Ethernet interfaces are named enN. Ignore tunnels and self-assigned IPs.
    for interface in re.split(r"(?m)^(?=\S+: flags=)", output):
        device = interface.partition(":")[0]
        if not re.fullmatch(r"en[0-9]+", device) or "status: active" not in interface:
            continue
        for address in re.findall(r"(?m)^[ \t]+inet ([0-9.]+)\b", interface):
            if is_lan_address(address) and not IPv4Address(address).is_link_local:
                addresses[device] = address
                break
    return addresses


def join_mac_hotspot(ssid: str) -> str:
    hint = "Turn on Personal Hotspot on the iPhone, join it from the Mac’s Wi-Fi menu, then try again."
    try:
        ports = mac_command("/usr/sbin/networksetup", "-listallhardwareports")
        wifi = re.search(r"(?m)^Hardware Port: (?:Wi-Fi|AirPort)\nDevice: (en[0-9]+)$", ports)
        if wifi is None:
            raise ValueError("The Mac’s Wi-Fi interface was not found.")
        device = wifi[1]
        print(f'No local network address. Joining "{ssid}"…', flush=True)
        deadline = time.monotonic() + 30
        mac_command("/usr/sbin/networksetup", "-setairportnetwork", device, ssid, timeout=15)
        while (remaining := deadline - time.monotonic()) > 0:
            if address := mac_lan_addresses(timeout=min(5, remaining)).get(device):
                return address
            time.sleep(min(1, max(0, deadline - time.monotonic())))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise ValueError(f"Could not join the hotspot. {hint}\n{exc}") from exc
    raise ValueError(f"The hotspot did not give the Mac an address within 30 seconds. {hint}")


def prepare_mac_pairing(settings: BrainSettings) -> dict[str, str]:
    hotspot_config = ROOT / ".env.hotspot"
    if sys.platform != "darwin" or not hotspot_config.is_file():
        return {}

    from dotenv import dotenv_values

    from zen_glasses.config import is_local_hostname

    ssid = dotenv_values(hotspot_config, interpolate=False).get("ZEN_HOTSPOT_SSID")
    if not ssid:
        raise ValueError("Set ZEN_HOTSPOT_SSID to the saved hotspot name in .env.hotspot.")

    addresses = mac_lan_addresses()
    # en0 is Wi-Fi on the demo Mac. Prefer it when Ethernet is also connected.
    address = addresses.get("en0") or next(iter(addresses.values()), None)
    if address is None:
        address = join_mac_hotspot(ssid)

    if settings.connect_address or settings.connect_hostname:
        return {}

    certfile = ROOT / settings.ssl_certfile
    output = mac_command("/usr/bin/openssl", "x509", "-in", str(certfile), "-noout", "-text")
    san = re.search(r"(?m)^\s*X509v3 Subject Alternative Name:[^\n]*\n[ \t]+([^\n]+)", output)
    names = {name.strip().casefold() for name in san[1].split(",")} if san else set()
    if f"ip address:{address}" in names:
        return {"ZEN_CONNECT_ADDRESS": address}

    hostname = mac_command("/usr/sbin/scutil", "--get", "LocalHostName").strip() + ".local"
    if is_local_hostname(hostname) and f"dns:{hostname.casefold()}" in names:
        return {"ZEN_CONNECT_HOSTNAME": hostname}

    raise ValueError(
        f"The certificate does not cover {address} or {hostname}. "
        "See the certificate setup under Starting the brain in docs/README.md."
    )


def port_is_open(port: int, timeout: float = 1) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except (ConnectionRefusedError, TimeoutError):
        return False


def wait_for_port(child: subprocess.Popen, port: int) -> bool:
    started = time.monotonic()
    deadline = started + 180
    next_update = started + 15
    while child.poll() is None:
        now = time.monotonic()
        remaining = deadline - now
        if remaining <= 0:
            break
        if now >= next_update:
            print("Still loading the models…", flush=True)
            next_update = now + 15
        if port_is_open(port, timeout=min(1, remaining)):
            return child.poll() is None
        time.sleep(min(1, max(0, deadline - time.monotonic())))
    return False


def stop_child(child: subprocess.Popen) -> None:
    child.terminate()
    try:
        child.wait(timeout=10)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait()


def interrupt(_signum, _frame) -> None:
    raise KeyboardInterrupt


def run_brain(port: int, address: str, *, fake: bool, no_browser: bool, pairing_env: dict[str, str]) -> int:
    env = os.environ | pairing_env
    if fake:
        env["ZEN_DETECTIONS"] = "fake"

    previous_handler = signal.signal(signal.SIGTERM, interrupt)
    child = None
    try:
        print("Starting Zen Glasses…", flush=True)
        child = subprocess.Popen(  # noqa: S603
            [sys.executable, "-m", "zen_glasses.api"], cwd=ROOT, env=env, start_new_session=True
        )
        if not wait_for_port(child, port):
            if child.poll() is None:
                print("Zen Glasses did not start within 3 minutes. Check the messages above and try again.")
            else:
                print("The brain stopped before it was ready. Check the messages above.")
            return 1

        if not no_browser:
            webbrowser.open(address)
        print(f"\nLaptop address: {address}")
        print("On the iPhone (same Wi-Fi): point the camera at the QR code on the laptop and tap the link")
        pairing_host = pairing_env.get("ZEN_CONNECT_HOSTNAME") or pairing_env.get("ZEN_CONNECT_ADDRESS")
        if pairing_host:
            print(f"Or open https://{pairing_host}:{port}/pair on the iPhone and type the code.")
        print("Press Ctrl+C here to stop", flush=True)
        return child.wait()
    finally:
        try:
            if child is not None and child.poll() is None:
                stop_child(child)
        finally:
            signal.signal(signal.SIGTERM, previous_handler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fake", action="store_true", help="Use example detections without loading models.")
    parser.add_argument("--check", action="store_true", help="Run make check instead of starting the brain.")
    parser.add_argument(
        "--no-browser", action="store_true", help="Print the address without opening a browser."
    )
    parser.add_argument(
        "--prepare-mac-network", action="store_true", help="Use the Mac hotspot settings for phone pairing."
    )
    args = parser.parse_args(argv)

    if not (ROOT / ".venv").is_dir():
        print("The Python environment is missing. From the project folder, run make setup.")
        return 1

    if args.check:
        env = os.environ | {"UV_OFFLINE": "1", "UV_NO_SYNC": "1"}
        try:
            return subprocess.run(["make", "check"], cwd=ROOT, env=env, check=False).returncode  # noqa: S603, S607
        except FileNotFoundError:
            print("The make command is missing. Install make and run this script with --check again.")
            return 1

    try:
        from zen_glasses.config import load_settings
    except ImportError:
        print("The Python environment is incomplete. Run make setup, then start again with uv run.")
        return 1

    try:
        settings = load_settings()
    except ValueError as exc:
        print(
            "Could not read the brain settings. Fix configs/app.yaml or your ZEN_ settings and try again.",
            exc,
            sep="\n",
        )
        return 1

    missing = []
    for name in (settings.ssl_certfile, settings.ssl_keyfile):
        path = (ROOT / name).resolve()
        if not path.is_file():
            missing.append(str(path))
    if missing:
        print("Missing certificate files: " + ", ".join(missing))
        print('Follow the mkcert step under "Starting the brain" in docs/README.md and try again.')
        return 1

    address = f"https://localhost:{settings.port}"
    try:
        busy = port_is_open(settings.port)
    except OSError as exc:
        print(
            f"Could not check port {settings.port}. Allow local connections to 127.0.0.1 and try again.",
            exc,
            sep="\n",
        )
        return 1
    if busy:
        print(f"Port {settings.port} is already in use. Zen Glasses may already be running.")
        print(f"Laptop address: {address}")
        return 1

    try:
        pairing_env = prepare_mac_pairing(settings) if args.prepare_mac_network else {}
        return run_brain(
            settings.port, address, fake=args.fake, no_browser=args.no_browser, pairing_env=pairing_env
        )
    except KeyboardInterrupt:
        print("\nZen Glasses stopped.")
        return 0
    except (ValueError, subprocess.SubprocessError) as exc:
        print(f"Could not prepare phone pairing.\n{exc}")
        return 1
    except OSError as exc:
        print(f"Could not start Zen Glasses. Check the message below, then try again.\n{exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
