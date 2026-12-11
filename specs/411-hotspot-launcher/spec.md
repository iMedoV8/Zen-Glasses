# Feature Specification: Start Zen Glasses on the hotspot

> **In short.** The Mac launcher uses the current network when it has a local address. Otherwise it tries the saved iPhone hotspot. The phone can scan one QR code on either network.

This follows [Start in one click](../410-start-script/spec.md) and covers [screen-connect-page](../../docs/requirements.md#screen-connect-page) and [security-pairing-code](../../docs/requirements.md#security-pairing-code).

## Acceptance

- On the usual Wi-Fi, double-clicking the launcher opens the laptop page on port 8443 and the QR code uses the local IP address when the certificate covers it.
- On the iPhone hotspot, the QR code can use the Mac's certificate-covered local name when its IP address has changed. The phone pairs and opens the headset view.
- With no usable local IPv4 address, the launcher on the configured Mac tries the saved hotspot without passing a password, waits for an address, and then starts the brain. If no address arrives, the terminal explains how to join and retry.
- The launcher reports a certificate name mismatch before starting. The laptop-only QR and pairing checks still apply.
