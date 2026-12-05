"""Start the Zen Glasses brain and open the laptop pairing page."""

import argparse
import os
import signal
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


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


def run_brain(port: int, address: str, *, fake: bool, no_browser: bool) -> int:
    env = os.environ.copy()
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
        return run_brain(settings.port, address, fake=args.fake, no_browser=args.no_browser)
    except KeyboardInterrupt:
        print("\nZen Glasses stopped.")
        return 0
    except OSError as exc:
        print(f"Could not start Zen Glasses. Check the message below, then try again.\n{exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
