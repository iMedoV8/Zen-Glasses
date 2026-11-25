# Decision 12: Phone browser in a VR box instead of a native app

- Status: Accepted
- Date: 2026-11-23
- Deciders: Team lead

## Context
The team owns an openable VR box and wants an Apple-Vision-style experience without building native iOS/Android apps.

## Decision
The phone runs the `/headset` web page in its browser, inside the VR box with its rear camera uncovered. The page draws the camera feed twice side by side (one per eye) with glass cards on top, sends frames to the brain and speaks replies with the browser's speech synthesis. HTTPS on the local network is required for camera access; the Wake Lock API keeps the screen on.

## Consequences
- No app store, no native code; any teammate's phone works.
- No true depth or eye tracking; cards are drawn at the same position in both eyes.
- Phone heat and battery limit sessions; power bank and short sessions.

## Alternatives considered
- **Native app with ARKit/ARCore:** better tracking, far more work.
- **WebXR:** richer, but uneven browser support for camera passthrough.
