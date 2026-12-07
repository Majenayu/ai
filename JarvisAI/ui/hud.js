(() => {
  "use strict";

  const $ = (selector) => document.querySelector(selector);
  const demoParams = new URLSearchParams(location.search);
  const demoMode = demoParams.get("demo") === "1";
  const allowedStates = new Set([
    "idle", "listening", "recognizing", "thinking", "processing",
    "speaking", "confirmation", "error", "offline",
  ]);
  const stateNames = {
    idle: ["READY", "AWAITING INPUT"],
    listening: ["LISTENING", "VOICE INPUT ACTIVE"],
    recognizing: ["RECOGNIZING", "ANALYZING SPEECH"],
    thinking: ["THINKING", "PROCESSING REQUEST"],
    processing: ["THINKING", "PROCESSING REQUEST"],
    speaking: ["SPEAKING", "VOICE OUTPUT ACTIVE"],
    confirmation: ["CONFIRM", "AWAITING SPOKEN YES"],
    error: ["ERROR", "ATTENTION REQUIRED"],
    offline: ["OFFLINE", "SYSTEM NOT CONNECTED"],
  };
  const stateColors = {
    idle: "#00ff88",
    listening: "#ff0040",
    recognizing: "#ffd166",
    thinking: "#ffd166",
    processing: "#ffd166",
    speaking: "#4080ff",
    confirmation: "#ffd700",
    error: "#ffd700",
    offline: "#ffd700",
  };
  const messages = [];
  const seenMessages = new Set();
  const timing = { recognized: null, aiReply: null, speechStart: null };
  let api = null;
  let settings = {
    wake_word_threshold: 0.5,
    voice_speed: 160,
    chime_enabled: true,
    always_on_top: false,
    start_minimized: false,
    reduced_motion: false,
    mic_device: null,
  };
  let status = {
    action: "offline",
    mode: null,
    mic_level: null,
    mic_muted: null,
    provider: null,
    model: null,
    response_ms: null,
    confirmation: null,
    error: null,
  };
  let telemetry = {
    cpu_percent: null,
    memory_percent: null,
    assistant_uptime_seconds: null,
  };
  let autoScroll = true;
  let smoothedMic = 0;
  let targetMic = 0;
  let lastFrameTime = 0;
  let stateSince = performance.now();
  let canvasFrame = 0;
  let animationRequest = 0;
  let animationStarted = false;
  let ringScale = 1;
  let booted = false;
  let resizeObserver = null;
  let demoStage = -1;
  let toastTimer = 0;
  const canvas = $("#coreCanvas");
  const context = canvas.getContext("2d", { alpha: true, desynchronized: true });

  function formatTime(value) {
    if (typeof value === "number" && Number.isFinite(value)) {
      return new Date(value * 1000).toLocaleTimeString([], {
        hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
      });
    }
    if (typeof value === "string" && /^\d{2}:\d{2}:\d{2}$/.test(value)) {
      return value;
    }
    return new Date().toLocaleTimeString([], {
      hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
    });
  }

  function durationLabel(seconds) {
    if (!Number.isFinite(seconds) || seconds < 0) return "—";
    if (seconds < 10) return `+${seconds.toFixed(2)} s`;
    return `+${seconds.toFixed(1)} s`;
  }

  function setTiming() {
    $("#recognizedTime").textContent = timing.recognized
      ? formatTime(timing.recognized)
      : "—";
    $("#aiReplyTime").textContent =
      timing.recognized && timing.aiReply
        ? durationLabel(timing.aiReply - timing.recognized)
        : "—";
    $("#speechStartTime").textContent =
      timing.recognized && timing.speechStart
        ? durationLabel(timing.speechStart - timing.recognized)
        : "—";
  }

  function timestampSeconds(value) {
    if (typeof value === "number") return value;
    if (typeof value === "string") {
      const match = value.match(/^(\d{2}):(\d{2}):(\d{2})$/);
      if (match) {
        const now = new Date();
        now.setHours(Number(match[1]), Number(match[2]), Number(match[3]), 0);
        return now.getTime() / 1000;
      }
    }
    return null;
  }

  function showToast(message) {
    const toast = $("#toast");
    toast.textContent = message;
    toast.classList.remove("hidden");
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => toast.classList.add("hidden"), 3200);
  }

  function addMessage(role, text, timestamp, typing = false, turnId = null) {
    if (typeof text !== "string" || !text.trim()) return;
    const cleanText = text.trim();
    const key = turnId
      ? `${role}|turn:${turnId}`
      : `${role}|${cleanText}|${timestamp || ""}`;
    if (seenMessages.has(key)) return;
    seenMessages.add(key);
    messages.push({ role, text: cleanText, timestamp });
    renderMessage(role, cleanText, timestamp, typing);
    $("#messageCount").textContent = `${messages.length} MESSAGE${messages.length === 1 ? "" : "S"}`;
  }

  function renderMessage(role, text, timestamp, typing) {
    const empty = $(".empty-chat");
    if (empty) empty.remove();
    const card = document.createElement("article");
    card.className = `message ${role}`;
    const meta = document.createElement("div");
    meta.className = "message-meta";
    const speaker = document.createElement("span");
    speaker.textContent = role === "user" ? "YOU" : role === "warning" ? "SUNDAY · NOTICE" : "SUNDAY";
    const time = document.createElement("time");
    time.textContent = formatTime(timestamp);
    meta.append(speaker, time);
    const bubble = document.createElement("div");
    bubble.className = "message-bubble";
    const content = document.createElement("span");
    bubble.append(content);
    card.append(meta, bubble);
    $("#conversationList").append(card);

    if (typing && !settings.reduced_motion) {
      let index = 0;
      const step = Math.max(12, Math.min(28, 1800 / Math.max(1, text.length)));
      const typeNext = () => {
        content.textContent = text.slice(0, index);
        index += 2;
        if (index <= text.length) {
          window.setTimeout(typeNext, step);
        } else {
          content.textContent = text;
        }
        if (autoScroll) $("#conversationScroll").scrollTop = $("#conversationScroll").scrollHeight;
      };
      typeNext();
    } else {
      content.textContent = text;
    }
    if (autoScroll) {
      requestAnimationFrame(() => {
        $("#conversationScroll").scrollTop = $("#conversationScroll").scrollHeight;
      });
    }
  }

  function renderHistory(entries) {
    if (!Array.isArray(entries)) return;
    for (const [index, entry] of entries.entries()) {
      if (!entry || typeof entry !== "object") continue;
      const timestamp = entry.timestamp;
      if (typeof entry.user_command === "string") {
        addMessage("user", entry.user_command, timestamp || index, false, entry.turn_id);
      }
      if (typeof entry.ai_response === "string") {
        const warning = entry.type === "error" ||
          entry.ai_response.startsWith("Sorry, I didn't get a reply");
        addMessage(
          warning ? "warning" : "assistant",
          entry.ai_response,
          timestamp || index,
          false,
          entry.turn_id,
        );
      }
    }
  }

  function applyEvent(event) {
    if (!event || typeof event !== "object") return;
    const eventTime = timestampSeconds(event.timestamp);
    if (typeof event.user_command === "string" && event.user_command.trim()) {
      timing.recognized = eventTime;
      addMessage("user", event.user_command, event.timestamp, false, event.turn_id);
    }
    if (event.action === "thinking" && typeof event.ai_response === "string") {
      timing.aiReply = eventTime;
      if (event.provider) status.provider = event.provider;
      if (event.model) status.model = event.model;
      if (Number.isFinite(event.response_ms)) status.response_ms = event.response_ms;
    }
    if (event.action === "speaking" && typeof event.ai_response === "string") {
      timing.speechStart = eventTime;
      const fallback = event.ai_response.startsWith("Sorry, I didn't get a reply");
      addMessage(
        fallback ? "warning" : "assistant",
        event.ai_response,
        event.timestamp,
        true,
        event.turn_id,
      );
    } else if (event.action === "error" && typeof event.ai_response === "string") {
      addMessage("warning", event.ai_response, event.timestamp);
    }
    if (event.action && allowedStates.has(event.action)) {
      const changed = status.action !== event.action;
      status = { ...status, ...event };
      if (changed) {
        const lag = eventTime === null ? 0 : Math.max(0, Date.now() / 1000 - eventTime) * 1000;
        stateSince = performance.now() - lag;
      }
    } else {
      status = { ...status, ...event };
    }
    setTiming();
  }

  function setNumber(id, value, suffix = "") {
    $(id).textContent = Number.isFinite(value) ? `${Math.round(value)}${suffix}` : "—";
  }

  function formatUptime(seconds) {
    if (!Number.isFinite(seconds)) return "—";
    const total = Math.floor(seconds);
    const hours = Math.floor(total / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    const secs = total % 60;
    return hours ? `${hours}h ${minutes}m` : `${minutes}m ${secs}s`;
  }

  function renderStatus(nextStatus, nextTelemetry) {
    const nextAction = nextStatus && allowedStates.has(nextStatus.action)
      ? nextStatus.action
      : "offline";
    if (status.action !== nextAction) {
      const eventTime = timestampSeconds(nextStatus?.timestamp);
      const lag = eventTime === null ? 0 : Math.max(0, Date.now() / 1000 - eventTime) * 1000;
      stateSince = performance.now() - lag;
    }
    const previous = status;
    status = {
      ...status,
      ...(nextStatus || {}),
      action: nextAction,
      provider: nextStatus?.provider || previous.provider,
      model: nextStatus?.model || previous.model,
      response_ms: Number.isFinite(nextStatus?.response_ms)
        ? nextStatus.response_ms
        : previous.response_ms,
    };
    telemetry = { ...telemetry, ...(nextTelemetry || {}) };
    document.body.dataset.state = nextAction;
    const [stateTitle, caption] = stateNames[nextAction] || stateNames.offline;
    $("#coreState").textContent = stateTitle;
    $("#coreCaption").textContent = caption;
    $("#thinkingBudget").classList.toggle(
      "hidden",
      nextAction !== "thinking" && nextAction !== "processing",
    );
    const connected = !["offline", "error"].includes(nextAction);
    $("#connectionLabel").textContent = nextAction === "error"
      ? "ATTENTION"
      : connected ? "SYSTEM ONLINE" : "OFFLINE";
    $("#connectionDetail").textContent = connected ? "EVENT STREAM" : "NO BACKEND";
    $("#modeLabel").textContent = status.mode === "text"
      ? "TEXT MODE"
      : status.mode === "speak"
        ? "VOICE MODE"
        : status.mode ? `${String(status.mode).toUpperCase()} MODE` : "MODE UNKNOWN";
    $("#modeValue").textContent = status.mode === "speak"
      ? "VOICE"
      : status.mode === "text" ? "TEXT" : "—";
    $("#connectionDot").style.opacity = connected ? "1" : "0.6";

    $("#providerName").textContent = status.provider || "—";
    $("#modelName").textContent = status.model || "MODEL UNAVAILABLE";
    $("#responseTime").textContent = Number.isFinite(status.response_ms)
      ? status.response_ms >= 1000
        ? `${(status.response_ms / 1000).toFixed(2)} s`
        : `${Math.round(status.response_ms)} ms`
      : "—";

    const micLevel = Number.isFinite(status.mic_level)
      ? Math.max(0, Math.min(1, status.mic_level))
      : null;
    targetMic = micLevel === null ? 0 : micLevel;
    $("#signalFill").style.width = `${targetMic * 100}%`;
    $("#signalValue").textContent = micLevel === null ? "—" : `${Math.round(micLevel * 100)}%`;
    $("#micMeter").style.width = `${targetMic * 100}%`;
    $("#micLevelText").textContent = micLevel === null ? "—" : `${Math.round(micLevel * 100)}%`;
    $("#micDevice").textContent = status.mic_device || "—";
    const micMuted = status.mic_muted === true;
    const micActive = nextAction === "listening" && !micMuted;
    $("#micStatus").textContent = micMuted ? "MUTED" : micActive ? "ACTIVE" : "STANDBY";
    $("#micStatus").style.color = micMuted ? "#8296a7" : micActive ? "#ff607f" : "#8296a7";
    $("#muteButton").classList.toggle("active", micMuted);
    $("#muteButton").innerHTML = `<span class="button-glyph">◌</span> ${micMuted ? "UNMUTE MIC" : "MUTE MIC"}`;
    $("#stopButton").disabled = nextAction !== "speaking";

    setNumber("#cpuValue", telemetry.cpu_percent, "%");
    setNumber("#ramValue", telemetry.memory_percent, "%");
    $("#cpuBar").style.width = `${clampPercent(telemetry.cpu_percent)}%`;
    $("#ramBar").style.width = `${clampPercent(telemetry.memory_percent)}%`;
    $("#uptimeValue").textContent = formatUptime(telemetry.assistant_uptime_seconds);

    const confirmation = status.confirmation;
    if (confirmation && Number.isFinite(confirmation.expires_at) && confirmation.expires_at > Date.now() / 1000) {
      $("#confirmationCard").classList.remove("hidden");
      $("#confirmationText").textContent = `Say “yes” aloud to ${confirmation.action || "confirm this action"}.`;
      $("#confirmationCountdown").textContent = `${Math.ceil(confirmation.expires_at - Date.now() / 1000)}s`;
    } else {
      $("#confirmationCard").classList.add("hidden");
    }

    const errorText = status.error || (nextAction === "offline" ? "Sunday is offline." : "");
    if (errorText && (nextAction === "error" || nextAction === "offline")) {
      $("#errorCard").classList.remove("hidden");
      $("#errorText").textContent = errorText;
    } else {
      $("#errorCard").classList.add("hidden");
    }
  }

  function clampPercent(value) {
    return Number.isFinite(value) ? Math.max(0, Math.min(100, value)) : 0;
  }

  function updateClock() {
    const now = new Date();
    $("#clockText").textContent = now.toLocaleTimeString([], {
      hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
    });
    $("#dateText").textContent = now.toLocaleDateString([], {
      weekday: "short", month: "short", day: "2-digit", year: "numeric",
    }).toUpperCase();
  }

  function resizeCanvas() {
    const rect = canvas.getBoundingClientRect();
    const ratio = Math.min(window.devicePixelRatio || 1, 1.25);
    canvas.width = Math.max(1, Math.round(rect.width * ratio));
    canvas.height = Math.max(1, Math.round(rect.height * ratio));
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    drawCore(performance.now(), 0);
  }

  function drawCore(now, delta) {
    const rect = canvas.getBoundingClientRect();
    if (rect.width < 2 || rect.height < 2) return;
    const width = rect.width;
    const height = rect.height;
    const cx = width / 2;
    const cy = height / 2;
    const base = Math.min(width, height) * 0.37;
    const action = status.action || "offline";
    const color = stateColors[action] || stateColors.offline;
    const elapsed = now / 1000;
    const stateElapsed = Math.max(0, (now - stateSince) / 1000);
    const reduced = settings.reduced_motion || matchMedia("(prefers-reduced-motion: reduce)").matches;
    const breathing = reduced ? 0 : (1 + Math.sin(elapsed * Math.PI / 2) * 0.035);
    const tightness = action === "listening" ? 0.91
      : action === "thinking" || action === "processing" ? 0.94
        : 1;
    ringScale += (tightness - ringScale) * Math.min(1, delta / 300);
    const radius = base * ringScale * breathing;
    smoothedMic += (targetMic - smoothedMic) * (targetMic > smoothedMic ? Math.min(1, delta / 50) : Math.min(1, delta / 250));
    if (action === "thinking" || action === "processing") {
      const turnElapsed = Math.max(0, (now - stateSince) / 1000);
      $("#thinkingElapsed").textContent = `${turnElapsed.toFixed(1)} / 12 s`;
      $("#thinkingProgress").style.width = `${Math.min(100, turnElapsed / 12 * 100)}%`;
    }

    context.clearRect(0, 0, width, height);
    context.save();
    context.translate(cx, cy);

    const halo = context.createRadialGradient(0, 0, radius * 0.26, 0, 0, radius * 1.65);
    halo.addColorStop(0, `${color}12`);
    halo.addColorStop(0.65, `${color}06`);
    halo.addColorStop(1, "transparent");
    context.fillStyle = halo;
    context.beginPath();
    context.arc(0, 0, radius * 1.65, 0, Math.PI * 2);
    context.fill();

    const ringRadii = [];
    context.beginPath();
    for (let ring = 0; ring < 4; ring += 1) {
      const ringRadius = radius * (0.62 + ring * 0.13);
      ringRadii.push(ringRadius);
      context.arc(0, 0, ringRadius, 0, Math.PI * 2);
    }
    context.strokeStyle = "rgba(90, 177, 201, 0.25)";
    context.lineWidth = 0.7;
    context.stroke();
    context.beginPath();
    context.arc(0, 0, ringRadii[1], 0, Math.PI * 2);
    context.setLineDash([1, 5]);
    context.strokeStyle = "rgba(90, 177, 201, 0.4)";
    context.stroke();
    context.setLineDash([]);
    context.beginPath();
    context.arc(0, 0, ringRadii[2], 0, Math.PI * 2);
    context.strokeStyle = `${color}77`;
    context.lineWidth = 1.2;
    context.stroke();
    context.beginPath();
    for (let ring = 0; ring < ringRadii.length; ring += 1) {
      const speed = reduced
        ? 0
        : elapsed * Math.PI * 2 / (20 + ring * 9) * (ring % 2 ? -1 : 1);
      const start = speed;
      context.moveTo(
        Math.cos(start) * ringRadii[ring],
        Math.sin(start) * ringRadii[ring],
      );
      context.arc(
        0,
        0,
        ringRadii[ring],
        start,
        start + Math.PI * (ring % 2 ? 0.28 : 0.42),
      );
    }
    context.strokeStyle = `${color}aa`;
    context.lineWidth = 1.3;
    context.stroke();

    const tickRadius = radius * 0.96;
    const tickCount = 72;
    const rotation = reduced ? 0 : elapsed * Math.PI * 2 / 45;
    context.beginPath();
    for (let i = 0; i < tickCount; i += 1) {
      const angle = (i / tickCount) * Math.PI * 2 + rotation;
      const major = i % 6 === 0;
      const start = tickRadius + (major ? 0 : 4);
      const end = tickRadius + (major ? 11 : 7);
      context.moveTo(Math.cos(angle) * start, Math.sin(angle) * start);
      context.lineTo(Math.cos(angle) * end, Math.sin(angle) * end);
    }
    context.strokeStyle = "rgba(101, 155, 176, 0.56)";
    context.lineWidth = 0.8;
    context.stroke();
    if (action === "thinking" || action === "processing") {
      const litCount = Math.floor((stateElapsed * 22) % tickCount);
      context.beginPath();
      for (let i = 0; i <= litCount; i += 1) {
        const angle = (i / tickCount) * Math.PI * 2 + rotation;
        const major = i % 6 === 0;
        const start = tickRadius + (major ? 0 : 4);
        const end = tickRadius + (major ? 11 : 7);
        context.moveTo(Math.cos(angle) * start, Math.sin(angle) * start);
        context.lineTo(Math.cos(angle) * end, Math.sin(angle) * end);
      }
      context.strokeStyle = color;
      context.lineWidth = 1.1;
      context.stroke();
    }

    if (action === "listening") {
      const bars = 56;
      context.beginPath();
      for (let i = 0; i < bars; i += 1) {
        const angle = (i / bars) * Math.PI * 2;
        const wobble = 0.5 + 0.5 * Math.sin(i * 1.7 + elapsed * 7);
        const length = 2 + smoothedMic * (8 + 18 * wobble);
        context.moveTo(Math.cos(angle) * (radius * 0.56), Math.sin(angle) * (radius * 0.56));
        context.lineTo(Math.cos(angle) * (radius * 0.56 + length), Math.sin(angle) * (radius * 0.56 + length));
      }
      context.strokeStyle = `rgba(255, 0, 64, ${0.38 + smoothedMic * 0.55})`;
      context.lineWidth = 1.2;
      context.stroke();
    } else if (action === "recognizing") {
      context.beginPath();
      context.arc(0, 0, radius * 0.73, elapsed * 2.8, elapsed * 2.8 + Math.PI * 0.52);
      context.strokeStyle = color;
      context.lineWidth = 2.1;
      context.shadowColor = color;
      context.shadowBlur = 10;
      context.stroke();
      context.shadowBlur = 0;
    } else if (action === "thinking" || action === "processing") {
      for (let i = 0; i < 3; i += 1) {
        const start = elapsed * (1.3 + i * 0.22) * (i % 2 ? -1 : 1) + i * 1.7;
        context.beginPath();
        context.arc(0, 0, radius * (0.53 + i * 0.095), start, start + Math.PI * (0.3 + i * 0.03));
        context.strokeStyle = `${color}${i === 0 ? "dd" : "80"}`;
        context.lineWidth = i === 0 ? 2 : 1.1;
        context.stroke();
      }
    } else if (action === "speaking") {
      for (let i = 0; i < 3; i += 1) {
        const phase = reduced ? i / 3 : (stateElapsed / 2.2 + i / 3) % 1;
        const ripple = radius * (0.5 + phase * 0.42);
        context.beginPath();
        context.arc(0, 0, ripple, 0, Math.PI * 2);
        context.strokeStyle = `rgba(64, 128, 255, ${(1 - phase) * 0.45})`;
        context.lineWidth = 1.4;
        context.stroke();
      }
    } else if (action === "confirmation") {
      const confirmation = status.confirmation;
      const remaining = confirmation
        ? Math.max(0, confirmation.expires_at - Date.now() / 1000)
        : 0;
      const fraction = Math.max(0, Math.min(1, remaining / 30));
      context.beginPath();
      context.arc(0, 0, radius * 0.72, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * fraction);
      context.strokeStyle = color;
      context.lineWidth = 3;
      context.shadowColor = color;
      context.shadowBlur = 12;
      context.stroke();
      context.shadowBlur = 0;
    } else {
      context.beginPath();
      context.arc(0, 0, radius * 0.74, 0, Math.PI * 2);
      context.strokeStyle = action === "idle" ? "rgba(0, 255, 136, 0.52)" : "rgba(255, 215, 0, 0.34)";
      context.lineWidth = 1;
      context.stroke();
    }

    const centerFill = context.createRadialGradient(-radius * 0.13, -radius * 0.16, 2, 0, 0, radius * 0.52);
    centerFill.addColorStop(0, "rgba(19, 51, 66, 0.55)");
    centerFill.addColorStop(1, "rgba(5, 10, 19, 0.78)");
    context.beginPath();
    context.arc(0, 0, radius * 0.52, 0, Math.PI * 2);
    context.fillStyle = centerFill;
    context.fill();
    context.strokeStyle = `${color}88`;
    context.lineWidth = 1;
    context.stroke();

    context.beginPath();
    context.arc(0, 0, radius * 0.39, 0, Math.PI * 2);
    context.strokeStyle = "rgba(123, 194, 214, 0.19)";
    context.lineWidth = 0.7;
    context.stroke();
    context.restore();
  }

  function animationLoop(now) {
    if (document.hidden) {
      canvasFrame = 0;
      animationRequest = 0;
      return;
    }
    const delta = lastFrameTime ? now - lastFrameTime : 16;
    lastFrameTime = now;
    const reduced = settings.reduced_motion || matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced) {
      if (!canvasFrame || now - canvasFrame >= 1000) {
        drawCore(now, delta);
        canvasFrame = now;
      }
      animationRequest = window.setTimeout(() => {
        animationRequest = requestAnimationFrame(animationLoop);
      }, 900);
      return;
    }
    drawCore(now, delta);
    animationRequest = requestAnimationFrame(animationLoop);
  }

  function startAnimation() {
    if (resizeObserver) resizeObserver.disconnect();
    resizeObserver = new ResizeObserver(resizeCanvas);
    resizeObserver.observe(canvas);
    lastFrameTime = 0;
    canvasFrame = 0;
    if (!animationStarted) {
      animationStarted = true;
      animationRequest = requestAnimationFrame(animationLoop);
    }
  }

  function updateSettingsForm() {
    $("#thresholdSetting").value = settings.wake_word_threshold;
    $("#thresholdValue").textContent = Number(settings.wake_word_threshold).toFixed(2);
    $("#speedSetting").value = settings.voice_speed;
    $("#speedValue").textContent = settings.voice_speed;
    $("#micDeviceSetting").value = settings.mic_device || "";
    $("#chimeSetting").checked = Boolean(settings.chime_enabled);
    $("#topSetting").checked = Boolean(settings.always_on_top);
    $("#miniSetting").checked = Boolean(settings.start_minimized);
    $("#motionSetting").checked = Boolean(settings.reduced_motion);
    document.body.classList.toggle("reduced-motion", Boolean(settings.reduced_motion));
  }

  async function invoke(name, ...args) {
    if (demoMode) {
      showToast("Demo mode does not send commands.");
      return null;
    }
    if (!api || typeof api[name] !== "function") {
      showToast("The local desktop bridge is unavailable.");
      return null;
    }
    try {
      return await api[name](...args);
    } catch (error) {
      showToast(`Command failed: ${error.message || error}`);
      return null;
    }
  }

  async function pollBridge() {
    if (!api) return;
    try {
      const snapshot = await api.poll();
      if (!snapshot || typeof snapshot !== "object") return;
      if (Array.isArray(snapshot.events)) {
        snapshot.events.forEach(applyEvent);
      }
      renderStatus(snapshot.status || {}, snapshot.telemetry || {});
      if (snapshot.demo) $("#demoRibbon").classList.remove("hidden");
    } catch (error) {
      showToast(`Status update failed: ${error.message || error}`);
    }
  }

  function localDemoEvent(action, timestamp) {
    const event = { action, timestamp, mode: "speak", mic_muted: false };
    if (action === "listening") event.mic_level = 0.38;
    if (action === "thinking") event.user_command = "What is the current system status?";
    if (action === "speaking") {
      event.ai_response = "All systems are responding normally.";
      event.provider = "DEMO";
      event.model = "synthetic";
      event.response_ms = 642;
    }
    if (action === "confirmation") {
      event.confirmation = { action: "restart this computer", expires_at: Date.now() / 1000 + 30 };
    }
    if (action === "error") event.error = "Demo-only error state.";
    applyEvent(event);
    renderStatus({
      ...event,
      ...(action === "speaking" ? { provider: null, model: null, response_ms: 642 } : {}),
    }, {});
  }

  function startLocalDemo() {
    $("#demoRibbon").classList.remove("hidden");
    const requestedState = demoParams.get("state");
    if (allowedStates.has(requestedState)) {
      const timestamp = Date.now() / 1000;
      const prelude = [];
      if (requestedState === "speaking") {
        prelude.push(
          { action: "thinking", timestamp, user_command: "What is the current system status?" },
          {
            action: "thinking",
            timestamp: timestamp + 0.12,
            ai_response: "All systems are responding normally.",
            provider: "DEMO",
            model: "synthetic",
            response_ms: 642,
          },
        );
      }
      if (requestedState === "confirmation") {
        prelude.push({ action: "thinking", timestamp, user_command: "Restart the computer." });
      }
      prelude.forEach(applyEvent);
      localDemoEvent(requestedState, timestamp + 0.18);
      return;
    }
    const sequence = [
      "idle", "listening", "recognizing", "thinking",
      "speaking", "confirmation", "error", "offline",
    ];
    const stage = () => {
      const action = sequence[demoStage % sequence.length];
      demoStage += 1;
      localDemoEvent(action, Date.now() / 1000);
    };
    stage();
    window.setInterval(stage, 1800);
    window.setInterval(() => {
      if (status.action !== "listening") return;
      status.mic_level = 0.22 + 0.17 * (0.5 + 0.5 * Math.sin(performance.now() / 190));
      renderStatus(status, telemetry);
    }, 100);
  }

  async function boot() {
    if (booted) return;
    booted = true;
    updateClock();
    window.setInterval(updateClock, 1000);
    $("#conversationScroll").addEventListener("scroll", () => {
      const scroller = $("#conversationScroll");
      autoScroll = scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 28;
    });

    $("#sendButton").addEventListener("click", sendText);
    $("#commandInput").addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        sendText();
      }
    });
    $("#activateButton").addEventListener("click", () => invoke("activate_once"));
    $("#muteButton").addEventListener("click", () => invoke("set_mic_muted", status.mic_muted !== true));
    $("#stopButton").addEventListener("click", () => invoke("stop_speech"));
    $("#clearButton").addEventListener("click", async () => {
      messages.length = 0;
      seenMessages.clear();
      $("#conversationList").replaceChildren();
      const empty = document.createElement("div");
      empty.className = "empty-chat";
      const mark = document.createElement("div");
      mark.className = "empty-chat-mark";
      mark.textContent = "S";
      const title = document.createElement("div");
      title.className = "empty-chat-title";
      title.textContent = "SESSION READY";
      const subtitle = document.createElement("div");
      subtitle.className = "empty-chat-subtitle";
      subtitle.textContent = "Speak after the wake phrase or type a message below.";
      empty.append(mark, title, subtitle);
      $("#conversationList").append(empty);
      $("#messageCount").textContent = "0 MESSAGES";
      await invoke("clear_history");
    });
    $("#miniButton").addEventListener("click", () => invoke("show_mini"));
    $("#closeButton").addEventListener("click", () => invoke("close_app"));
    $("#restartButton").addEventListener("click", () => invoke("restart_assistant"));
    $("#settingsButton").addEventListener("click", async () => {
      if (!demoMode && api) {
        const loaded = await invoke("get_settings");
        if (loaded) settings = { ...settings, ...loaded };
      }
      updateSettingsForm();
      $("#settingsDialog").showModal();
    });
    $("#thresholdSetting").addEventListener("input", (event) => {
      $("#thresholdValue").textContent = Number(event.target.value).toFixed(2);
    });
    $("#speedSetting").addEventListener("input", (event) => {
      $("#speedValue").textContent = event.target.value;
    });
    $("#settingsForm").addEventListener("submit", async (event) => {
      if (event.submitter && event.submitter.value === "save") {
        event.preventDefault();
        settings = {
          ...settings,
          wake_word_threshold: Number($("#thresholdSetting").value),
          voice_speed: Number($("#speedSetting").value),
          mic_device: $("#micDeviceSetting").value.trim() || null,
          chime_enabled: $("#chimeSetting").checked,
          always_on_top: $("#topSetting").checked,
          start_minimized: $("#miniSetting").checked,
          reduced_motion: $("#motionSetting").checked,
        };
        updateSettingsForm();
        const saved = await invoke("set_settings", settings);
        if (saved || demoMode) showToast("Settings saved locally.");
        $("#settingsDialog").close();
        startAnimation();
      }
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !$("#settingsDialog").open) invoke("stop_speech");
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "m") {
        event.preventDefault();
        invoke("show_mini");
      }
    });
    window.addEventListener("beforeunload", () => {
      if (resizeObserver) resizeObserver.disconnect();
      if (animationRequest) {
        cancelAnimationFrame(animationRequest);
        window.clearTimeout(animationRequest);
      }
    });
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden && animationStarted && !animationRequest) {
        lastFrameTime = 0;
        animationRequest = requestAnimationFrame(animationLoop);
      }
    });

    renderStatus(status, telemetry);
    startAnimation();
    if (demoMode) $("#demoRibbon").classList.remove("hidden");

    if (demoMode && !window.pywebview) {
      startLocalDemo();
      return;
    }
    if (!window.pywebview || !window.pywebview.api) {
      if (!demoMode) {
        renderStatus({ action: "offline", error: "Local desktop bridge is unavailable." }, {});
        showToast("HUD is running without a backend bridge.");
      }
      return;
    }
    api = window.pywebview.api;
    try {
      settings = { ...settings, ...(await api.get_settings()) };
      renderHistory(await api.get_history());
      await pollBridge();
      window.setInterval(pollBridge, 160);
    } catch (error) {
      renderStatus({ action: "error", error: `Could not connect to Sunday: ${error.message || error}` }, {});
    }
  }

  function sendText() {
    const input = $("#commandInput");
    const text = input.value.trim();
    if (!text) return;
    input.value = "";
    if (demoMode) {
      showToast("Demo mode does not send commands.");
      return;
    }
    invoke("send_text", text);
  }

  window.addEventListener("pywebviewready", boot, { once: true });
  if (new URLSearchParams(location.search).has("demo")) {
    window.addEventListener("DOMContentLoaded", () => {
      if (!window.pywebview) boot();
    }, { once: true });
  }
})();
