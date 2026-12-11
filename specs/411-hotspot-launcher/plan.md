# Implementation Plan: Start Zen Glasses on the hotspot

> **In short.** Prepare the Mac's connection before starting the brain from the Finder launcher. Pass the certificate-covered pairing address to the brain.

- The Finder file opts in to preparation on macOS when the ignored `.env.hotspot` file provides `ZEN_HOTSPOT_SSID`. The usual launcher checks and check-only mode run first.
- Use `ifconfig` to find a usable IPv4 address on a physical interface. If none is present, use `networksetup` to identify the Wi-Fi interface and try the saved hotspot. Wait up to 30 seconds for its IPv4 address.
- Use the configured certificate's alternative names to select the current IP or the Mac's Bonjour name. The brain accepts a separate local hostname setting. The status and QR responses use the same pairing address.
- Keep port 8443 and align the setup guide and default-port test. The documented manual pairing flow uses the address and port shown on the laptop.

## Constitution check

Privacy and security touch [security-pairing-code](../../docs/requirements.md#security-pairing-code). The hotspot name lives in an ignored local file, macOS handles the password, and the pairing code stays on the laptop and in the QR link fragment. Cloud use follows the existing rules. There are no training, experiment, or live frame processing changes.
