const title = document.querySelector("#title");
const statusText = document.querySelector("#status-text");
const code = document.querySelector("#code");
const qr = document.querySelector("#qr");
const addressLine = document.querySelector("#address-line");
const checks = document.querySelector("#checks");

const messages = {
  waiting: "Waiting for the phone…",
  connected: "Phone · helmet view live",
  disconnected: "The phone disconnected. Waiting for it again…",
  locked: "Too many wrong codes. Wait a minute.",
  "no-address": "Can't find this laptop's Wi-Fi address. Type the code on the phone.",
  lost: "Lost the brain. Is it still running?",
};

let wasConnected = false;
let lastCodeNumber;
qr.alt = "QR code that pairs the phone";

function showState(state) {
  document.body.dataset.state = state;
  const message = messages[state];
  const heading = state === "connected" ? "Phone connected" : "Scan to connect your phone";
  if (statusText.textContent !== message) statusText.textContent = message;
  if (title.textContent !== heading) title.textContent = heading;
}

function connectionState(status) {
  if (status.phone_connected) {
    wasConnected = true;
    return "connected";
  }
  if (status.locked) return "locked";
  if (status.address === null) return "no-address";
  if (wasConnected) return "disconnected";
  return "waiting";
}

function showStatus(status) {
  code.textContent = status.code.slice(0, 3) + " " + status.code.slice(3);
  if (status.address !== null && status.code_number !== lastCodeNumber) {
    qr.src = "/api/connect/qr.png?n=" + status.code_number;
    lastCodeNumber = status.code_number;
  }
  addressLine.textContent = status.address === null
    ? "Not connecting? Check the laptop's Wi-Fi."
    : `Not connecting? Laptop address ${status.address}:${status.port}`;
  const rows = status.checks.map(({ name, ready }) => {
    const row = document.createElement("li");
    row.textContent = name + (ready ? " ready" : " not ready");
    row.dataset.ready = String(ready);
    return row;
  });
  checks.replaceChildren(...rows);
  showState(connectionState(status));
}

async function pollStatus() {
  try {
    const response = await fetch("/api/connect/status", { cache: "no-store" });
    if (response.status !== 200) {
      showState("lost");
    } else {
      showStatus(await response.json());
    }
  } catch {
    showState("lost");
  } finally {
    setTimeout(pollStatus, 1000);
  }
}

pollStatus();
