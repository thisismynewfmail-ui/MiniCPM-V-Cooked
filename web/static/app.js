/* Whisplay AI Chatbot – Web Display (Socket.IO client) */

const statusText = document.getElementById("statusText");
const emojiText = document.getElementById("emojiText");
const textContent = document.getElementById("textContent");
const batteryFill = document.getElementById("batteryFill");
const batteryText = document.getElementById("batteryText");
const netIcon = document.getElementById("netIcon");
const imageIcon = document.getElementById("imageIcon");
const ragIcon = document.getElementById("ragIcon");
const led = document.getElementById("led");
const ledText = document.getElementById("ledText");
const btn = document.getElementById("btn");
const btnText = document.getElementById("btnText");
const dim = document.getElementById("dim");

let scrollTop = 0;
let scrollSpeed = 0;
let scrollTarget = null;
let scrollSyncStart = null;
let scrollSyncDuration = 0;
let scrollSyncFrom = 0;
let lastFrameTime = 0;
let maxScroll = 0;
let lastText = "";
let isPressed = false;
let activePointerId = null;

/* ── Helpers ────────────────────────────────────────────────────────────── */

function setIconVisible(iconEl, visible) {
  iconEl.style.display = visible ? "block" : "none";
}

function normalizeColor(value) {
  if (typeof value === "number") {
    const r = (value >> 11) & 0x1f;
    const g = (value >> 5) & 0x3f;
    const b = value & 0x1f;
    return `rgb(${Math.round((r * 255) / 31)}, ${Math.round((g * 255) / 63)}, ${Math.round((b * 255) / 31)})`;
  }
  if (typeof value === "string" && value.length > 0) {
    return value.startsWith("#") ? value : `#${value}`;
  }
  return "#44f28a";
}

/* ── Text scrolling ─────────────────────────────────────────────────────── */

function updateText(text, speed) {
  const viewportHeight = document.querySelector(".text-viewport").offsetHeight;
  const nextText = text || "";

  if (nextText !== lastText) {
    const isContinuation = nextText.startsWith(lastText);
    textContent.textContent = nextText;
    if (!isContinuation) {
      scrollTop = 0;
      scrollTarget = null;
      scrollSyncStart = null;
    }
    lastText = nextText;
  }

  scrollSpeed = Math.max(0, parseInt(speed || 0, 10));
  maxScroll = Math.max(0, textContent.offsetHeight - viewportHeight);
}

function animateScroll(timestamp) {
  if (!lastFrameTime) lastFrameTime = timestamp;
  const deltaMs = timestamp - lastFrameTime;
  lastFrameTime = timestamp;

  if (scrollTarget !== null && scrollSyncStart !== null) {
    const elapsed = timestamp - scrollSyncStart;
    const progress = Math.min(1, elapsed / scrollSyncDuration);
    scrollTop = scrollSyncFrom + (scrollTarget - scrollSyncFrom) * progress;
    if (progress >= 1) {
      scrollTarget = null;
      scrollSyncStart = null;
    }
  } else if (scrollSpeed > 0 && scrollTop < maxScroll) {
    const speedPerSec = scrollSpeed * 5;
    scrollTop = Math.min(maxScroll, scrollTop + (speedPerSec * deltaMs) / 1000);
  }

  textContent.style.transform = `translateY(${-scrollTop}px)`;
  requestAnimationFrame(animateScroll);
}

/* ── Apply state update from server ─────────────────────────────────────── */

function applyState(data) {
  if (!data || !data.ready) return;

  statusText.textContent = data.status || "";
  emojiText.textContent = data.emoji || "";
  updateText(data.text || "", data.scroll_speed);
  updateTextInputState(data.status);

  const ledColor = normalizeColor(data.RGB);
  led.style.background = ledColor;
  led.style.boxShadow = `0 0 24px ${ledColor}`;
  ledText.textContent = ledColor;

  const batteryLevel = typeof data.battery_level === "number" ? data.battery_level : null;
  if (batteryLevel === null) {
    batteryText.textContent = "--%";
    batteryFill.style.width = "0%";
  } else {
    batteryText.textContent = `${batteryLevel}%`;
    batteryFill.style.width = `${Math.min(100, Math.max(0, batteryLevel))}%`;
  }
  batteryFill.style.background = normalizeColor(data.battery_color);

  setIconVisible(netIcon, Boolean(data.network_connected));
  setIconVisible(imageIcon, Boolean(data.image_icon_visible));
  setIconVisible(ragIcon, Boolean(data.rag_icon_visible));

  const dimOpacity = Math.max(0, Math.min(1, (100 - (data.brightness ?? 100)) / 100));
  dim.style.opacity = dimOpacity.toFixed(2);
}

/* ── Socket.IO connection ───────────────────────────────────────────────── */

const socket = io({ transports: ["websocket", "polling"] });

socket.on("connect", () => {
  console.log("[WS] Connected");
});

socket.on("state", (data) => {
  applyState(data);
});

socket.on("disconnect", () => {
  console.log("[WS] Disconnected");
});

/* ── Button handling ────────────────────────────────────────────────────── */

function setPressed(value) {
  isPressed = value;
  btnText.textContent = isPressed ? "pressed" : "released";
}

const press = () => {
  if (isPressed) return;
  setPressed(true);
  socket.emit("button", { action: "press" });
};

const release = () => {
  if (!isPressed) return;
  setPressed(false);
  socket.emit("button", { action: "release" });
};

btn.addEventListener("pointerdown", (event) => {
  event.preventDefault();
  activePointerId = event.pointerId;
  try { btn.setPointerCapture(event.pointerId); } catch {}
  press();
});

btn.addEventListener("pointerup", (event) => {
  if (activePointerId !== null && event.pointerId !== activePointerId) return;
  release();
  activePointerId = null;
});

btn.addEventListener("pointercancel", (event) => {
  if (activePointerId !== null && event.pointerId !== activePointerId) return;
  release();
  activePointerId = null;
});

btn.addEventListener("lostpointercapture", () => {
  release();
  activePointerId = null;
});

window.addEventListener("pointerup", (event) => {
  if (activePointerId !== null && event.pointerId !== activePointerId) return;
  release();
  activePointerId = null;
});

/* ── Text Input ─────────────────────────────────────────────────────────── */

const textInput = document.getElementById("textInput");
const textSendBtn = document.getElementById("textSendBtn");
let currentDeviceStatus = "";

function updateTextInputState(status) {
  currentDeviceStatus = status || "";
  const isIdle = currentDeviceStatus === "idle" || currentDeviceStatus === "starting";
  textInput.disabled = !isIdle;
  textSendBtn.disabled = !isIdle;
}

function sendTextInput() {
  const text = (textInput.value || "").trim();
  if (!text) return;
  socket.emit("text_input", { text });
  textInput.value = "";
}

textSendBtn.addEventListener("click", sendTextInput);
textInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && !e.isComposing) {
    e.preventDefault();
    sendTextInput();
  }
});

/* ── Kick off ───────────────────────────────────────────────────────────── */

requestAnimationFrame(animateScroll);
