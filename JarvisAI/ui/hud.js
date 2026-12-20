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
  const agentProfiles = new Map();
  let activePage = "home";
  let selectedAgentFilter = "";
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
  let catalogItems = [];
  let catalogOffset = 0;
  let catalogSections = [];
  let catalogQueryTimer = 0;
  let workspaceTimers = [];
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

  function clearWorkspaceTimers() {
    for (const id of workspaceTimers) {
      clearInterval(id);
    }
    workspaceTimers = [];
  }

  function setPage(page) {
    if (page !== "workspace") {
      clearWorkspaceTimers();
    }
    activePage = page;
    document.body.dataset.page = page;
    $("#powersDialog").classList.toggle(
      "hidden", page !== "powers",
    );
    $("#agentsView").classList.toggle("hidden", page !== "agents");
    $("#activityView").classList.toggle("hidden", page !== "activity");
    $("#workspaceView").classList.toggle("hidden", page !== "workspace");
    for (const button of document.querySelectorAll(".main-nav-button")) {
      button.classList.toggle(
        "active",
        button.dataset.page === page ||
          (page === "activity" && button.dataset.page === "activity"),
      );
    }
  }

  function addMessage(
    role, text, timestamp, typing = false, turnId = null, agentId = "sunday",
  ) {
    if (typeof text !== "string" || !text.trim()) return;
    const cleanText = text.trim();
    const key = turnId
      ? `${role}|turn:${turnId}|${agentId}`
      : `${role}|${cleanText}|${timestamp || ""}|${agentId}`;
    if (seenMessages.has(key)) return;
    seenMessages.add(key);
    messages.push({ role, text: cleanText, timestamp, agentId });
    renderMessage(role, cleanText, timestamp, typing, agentId);
    $("#messageCount").textContent = `${messages.length} MESSAGE${messages.length === 1 ? "" : "S"}`;
  }

  function renderMessage(role, text, timestamp, typing, agentId = "sunday") {
    const empty = $(".empty-chat");
    if (empty) empty.remove();
    const card = document.createElement("article");
    card.className = `message ${role}`;
    const meta = document.createElement("div");
    meta.className = "message-meta";
    const speaker = document.createElement("span");
    const agent = agentProfiles.get(agentId);
    const speakerName = agent?.name || "Sunday";
    speaker.textContent = role === "user" ? "YOU" :
      role === "warning" ? `${speakerName.toUpperCase()} · NOTICE` :
        speakerName.toUpperCase();
    if (role !== "user" && agent?.color) {
      card.style.setProperty("--speaker-color", agent.color);
    }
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
        addMessage(
          "user", entry.user_command, timestamp || index, false,
          entry.turn_id, entry.agent_id || "sunday",
        );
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
          entry.agent_id || "sunday",
        );
      }
    }
  }

  function applyEvent(event) {
    if (!event || typeof event !== "object") return;
    if (event.agent_id) {
      const agent = agentProfiles.get(event.agent_id);
      const badge = $("#activeAgentBadge");
      badge.textContent = `${(agent?.name || event.agent_id).toUpperCase()} ACTIVE`;
      badge.style.color = agent?.color || "#00e5ff";
      document.documentElement.style.setProperty(
        "--active-agent-color",
        agent?.color || "#00e5ff",
      );
    }
    const eventTime = timestampSeconds(event.timestamp);
    if (typeof event.user_command === "string" && event.user_command.trim()) {
      timing.recognized = eventTime;
      addMessage(
        "user", event.user_command, event.timestamp, false,
        event.turn_id, event.agent_id || "sunday",
      );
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
        event.agent_id || "sunday",
      );
    } else if (event.action === "notification" && typeof event.ai_response === "string") {
      addMessage("warning", event.ai_response, event.timestamp, false, null, event.agent_id || "sunday");
      showToast(event.ai_response);
    } else if (event.action === "error" && typeof event.ai_response === "string") {
      addMessage("warning", event.ai_response, event.timestamp, false, null, event.agent_id || "sunday");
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
      $("#confirmationText").textContent = `Say “yes” aloud, or press Approve, to ${confirmation.action || "confirm this action"}.`;
      // The buttons act only on this exact approval id.
      $("#confirmationCard").dataset.approvalId = confirmation.approval_id || "";
      $("#approveButton").disabled = !confirmation.approval_id;
      $("#denyButton").disabled = !confirmation.approval_id;
      $("#confirmationCountdown").textContent = `${Math.ceil(confirmation.expires_at - Date.now() / 1000)}s`;
    } else {
      $("#confirmationCard").classList.add("hidden");
    }

    const selfTestFailures = Array.isArray(status.self_test?.failed)
      ? status.self_test.failed
      : [];
    const selfTestError = selfTestFailures.length
      ? `Audio self-test failed: ${status.self_test.message || selfTestFailures.join(", ")}`
      : "";
    const errorText = status.error || selfTestError || (nextAction === "offline" ? "Sunday is offline." : "");
    if (errorText && (nextAction === "error" || nextAction === "offline" || selfTestError)) {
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
    const speaker = agentProfiles.get(status.agent_id);
    const color = action === "speaking" && speaker?.color
      ? speaker.color
      : stateColors[action] || stateColors.offline;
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

  function clampWakeThreshold(value) {
    const numeric = Number(value);
    if (!Number.isFinite(numeric)) {
      return { value: 0.5, clamped: true, warning: "Invalid wake-word threshold; reset to 0.50." };
    }
    const clamped = Math.round(Math.max(0.1, Math.min(0.8, numeric)) * 100) / 100;
    if (numeric < 0.1) {
      return {
        value: clamped,
        clamped: true,
        warning: `Threshold ${numeric.toFixed(2)} is too low and causes false triggers; clamped to ${clamped.toFixed(2)}.`,
      };
    }
    if (numeric > 0.8) {
      return {
        value: clamped,
        clamped: true,
        warning: `Threshold ${numeric.toFixed(2)} is too high for Hey Jarvis to trigger; clamped to ${clamped.toFixed(2)}.`,
      };
    }
    return { value: clamped, clamped: false, warning: "" };
  }

  function showThresholdWarning(warningText) {
    const node = $("#thresholdWarning");
    if (!node) return;
    if (warningText) {
      node.textContent = warningText;
      node.classList.remove("hidden");
    } else {
      node.textContent = "";
      node.classList.add("hidden");
    }
  }

  function updateSettingsForm() {
    const check = clampWakeThreshold(settings.wake_word_threshold);
    settings.wake_word_threshold = check.value;
    $("#thresholdSetting").value = check.value;
    $("#thresholdValue").textContent = Number(check.value).toFixed(2);
    showThresholdWarning(
      check.clamped
        ? check.warning
        : check.value >= 0.75
          ? "High threshold (> 0.75) may miss softer 'Hey Jarvis' wake phrases."
          : "",
    );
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
      if (snapshot.powers && ["powers", "activity"].includes(activePage)) {
        renderPowerCards(snapshot.powers);
        renderPowerActivity(snapshot.powers.activity || []);
        $("#killSwitch").checked = Boolean(snapshot.powers.kill_switch);
        const catalog = await invoke(
          "get_catalog", "", "", "", selectedAgentFilter,
        );
        if (catalog) updatePowerCoverage(catalog.coverage);
      }
      if (Array.isArray(snapshot.powers_activity) && ["powers", "activity"].includes(activePage)) {
        renderPowerActivity(snapshot.powers_activity);
      }
      renderTask(snapshot.task);
      if (snapshot.demo) $("#demoRibbon").classList.remove("hidden");
    } catch (error) {
      showToast(`Status update failed: ${error.message || error}`);
    }
  }

  // Plan/progress panel: step states exactly as the engine stored them.
  const TASK_ACTIVE = ["planned", "running", "awaiting_approval", "awaiting_input", "replanning"];
  const STEP_ICON = {
    pending: "○", running: "◐", awaiting_approval: "?", succeeded: "✓",
    failed: "✗", skipped: "–", denied: "✗", cancelled: "■", unknown: "!",
  };
  let lastTaskKey = "";
  function renderTask(task) {
    const card = $("#taskCard");
    if (!card) return;
    if (!task || !task.task_id) {
      card.classList.add("hidden");
      return;
    }
    const key = JSON.stringify([task.task_id, task.state, task.steps]);
    if (key === lastTaskKey) return;
    lastTaskKey = key;
    card.classList.remove("hidden");
    card.dataset.taskId = task.task_id;
    $("#taskGoal").textContent = task.goal || "Task";
    $("#taskState").textContent = String(task.state || "").replace(/_/g, " ").toUpperCase();
    const list = $("#taskSteps");
    list.replaceChildren();
    (task.steps || []).forEach((step) => {
      const row = element("li", `task-step state-${step.state}`);
      row.append(
        element("span", "task-step-icon", STEP_ICON[step.state] || "•"),
        element("span", "task-step-name", String(step.tool || "").replace(/_/g, " ")),
        element("span", "task-step-state", String(step.state || "").replace(/_/g, " ")),
      );
      list.append(row);
    });
    $("#taskCancel").classList.toggle("hidden", !TASK_ACTIVE.includes(task.state));
  }

  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function demoPowers() {
    return {
      kill_switch: false,
      plugins: [
        {
          manifest: {
            id: "core", name: "Everyday Assistant", version: "1.0.0",
            category: "PERSONAL ASSISTANT & ORGANIZER", list_ids: ["0001", "0072", "0201"],
            agent: "chrono",
            icon: "◈", permissions: [], examples: ["What time is it?"],
            tools: [{ name: "get_time", description: "Tell the local time." }],
            settings: [],
            panels: [
              { id: "clock", title: "Local clock", type: "stat", size: "s", actions: [] },
              { id: "date", title: "Today's date", type: "stat", size: "s", actions: [] },
            ],
          },
          enabled: true, health: { status: "ok", message: "Ready" }, setting_values: {},
        },
        {
          manifest: {
            id: "mail", name: "Gmail", version: "1.0.0",
            category: "COMMUNICATION & SOCIAL", list_ids: ["0101", "0103"],
            agent: "echo",
            icon: "✉", permissions: ["email", "network"],
            examples: ["Summarize my latest email"],
            tools: [{ name: "list_emails", description: "Read recent inbox messages." }],
            settings: [],
            panels: [
              { id: "inbox", title: "Inbox", type: "list", size: "l", actions: [] },
              { id: "draft", title: "Draft reply", type: "form", size: "m", actions: [{ label: "Create draft", tool: "create_email_draft", risk: "safe" }] },
            ],
          },
          enabled: true, health: { status: "missing_key", message: "OAuth credentials are not configured." },
          setting_values: {},
        },
        {
          manifest: {
            id: "apps", name: "Desktop Controls", version: "1.0.0",
            category: "COMPUTER & SYSTEM CONTROL", list_ids: ["0301", "0303"],
            agent: "pilot",
            icon: "P", permissions: ["system"],
            examples: ["Open Chrome"], tools: [{ name: "launch_app", description: "Open an app." }],
            settings: [],
            panels: [
              { id: "apps", title: "Apps and windows", type: "list", size: "l", actions: [{ label: "Open Chrome", tool: "launch_app", risk: "safe" }] },
              { id: "volume", title: "Volume", type: "stat", size: "s", actions: [{ label: "Mute", tool: "control_volume", risk: "safe" }] },
              { id: "screenshots", title: "Screenshots", type: "gallery", size: "m", actions: [] },
            ],
          },
          enabled: true, health: { status: "ok", message: "Ready" }, setting_values: {},
        },
        {
          manifest: {
            id: "maps", name: "Maps & Places", version: "1.0.0",
            category: "RESEARCH, SEARCH & KNOWLEDGE", list_ids: ["0236", "0923"],
            agent: "atlas",
            icon: "⌖", permissions: ["location", "network"],
            examples: ["Find a pharmacy nearby"],
            tools: [{ name: "find_nearby", description: "Find amenities near a place." }],
            settings: [],
            panels: [
              { id: "map", title: "Map", type: "map", size: "l", actions: [] },
              { id: "nearby", title: "Nearby places", type: "list", size: "m", actions: [] },
            ],
          },
          enabled: true, health: { status: "ok", message: "Ready" }, setting_values: {},
        },
      ],
      activity: [
        { timestamp: new Date().toISOString(), agent_id: "chrono", plugin_id: "core", tool: "get_time", result: "success", ok: true },
        { timestamp: new Date(Date.now() - 60000).toISOString(), agent_id: "atlas", plugin_id: "maps", tool: "find_nearby", result: "failed", ok: false },
      ],
    };
  }

  function updatePowerCoverage(coverage) {
    const covered = Number(coverage?.covered ?? coverage?.enabled ?? 0);
    const total = Number(coverage?.total || 1000);
    $("#powersCoverage").textContent = `${covered} / ${total}`;
    $("#powersCoverageBar").style.width = `${total ? Math.min(100, covered * 100 / total) : 0}%`;
  }

  function renderPowerCards(snapshot) {
    lastPowerSnapshot = snapshot;
    const container = $("#powerCardList");
    container.replaceChildren();
    for (const plugin of snapshot.plugins || []) {
      const manifest = plugin.manifest || {};
      if (selectedAgentFilter && manifest.agent !== selectedAgentFilter) continue;
      const card = element("article", "power-card");
      card.id = `power-card-${manifest.id}`;
      const heading = element("div", "power-card-heading");
      const name = element("div", "power-name");
      name.append(
        element("span", "power-icon", manifest.icon || "◈"),
      );
      const titleWrap = element("div");
      const owner = agentProfiles.get(manifest.agent || "sunday");
      titleWrap.append(
        element("h3", "", manifest.name || manifest.id || "Plugin"),
        element("small", "", `${manifest.id || "—"} · v${manifest.version || "—"}`),
      );
      titleWrap.append(element(
        "span", "agent-badge", `${owner?.name || "Sunday"} · ${manifest.agent || "sunday"}`,
      ));
      titleWrap.lastElementChild.style.setProperty(
        "--agent-color", owner?.color || "#00e5ff",
      );
      name.append(titleWrap);
      const toggleLabel = element("label", "power-toggle-label");
      const toggle = element("input", "power-toggle");
      toggle.type = "checkbox";
      toggle.checked = Boolean(plugin.enabled);
      toggle.setAttribute("aria-label", `Enable ${manifest.name || manifest.id}`);
      toggle.addEventListener("change", async () => {
        const updated = await invoke("set_plugin_enabled", manifest.id, toggle.checked);
        if (updated) {
          renderPowerCards(updated);
          const ownerName = owner?.name || "Sunday";
          showToast(`${ownerName}: ${manifest.name} power ${toggle.checked ? "enabled" : "disabled"}`);
          updatePowerCoverage((await invoke(
            "get_catalog", "", "", "", selectedAgentFilter,
          ))?.coverage);
        }
      });
      toggleLabel.append(toggle);
      heading.append(name, toggleLabel);
      card.append(heading);

      const health = element("div", "power-health", plugin.health?.message || "Health unknown");
      health.dataset.health = plugin.health?.status || "error";
      card.append(health);
      card.append(element(
        "div", "power-meta",
        `${manifest.category || "Uncategorized"} · Lists ${manifest.list_ids?.join(", ") || "none"}`,
      ));
      card.append(element(
        "div", "power-permissions",
        `PERMISSIONS  ${manifest.permissions?.join(" · ") || "none"}`,
      ));
      card.append(element(
        "div", "power-examples",
        `EXAMPLES  ${manifest.examples?.slice(0, 3).join(" / ") || "No phrases listed"}`,
      ));
      const panel = element("div", "power-settings hidden");
      const toolList = element("div", "power-tool-list");
      for (const tool of manifest.tools || []) {
        const row = element("div", "power-tool");
        row.append(
          element("span", "", `${tool.name} · ${(tool.permissions || []).join(", ") || "no permissions"}`),
          element("span", "power-risk", tool.risk || "safe"),
        );
        toolList.append(row);
      }
      panel.append(toolList);

      const footer = element("div", "power-card-footer");
      const detailsButton = element("button", "button button-quiet", "DETAILS");
      const settingsButton = element("button", "button button-quiet", "SETTINGS");
      const testButton = element("button", "button button-quiet", "TEST");
      settingsButton.disabled = !(manifest.settings || []).length;
      settingsButton.title = settingsButton.disabled ? "This plugin has no settings." : "Edit plugin settings";
      detailsButton.addEventListener("click", () => {
        panel.classList.toggle("hidden");
      });
      settingsButton.addEventListener("click", () => {
        panel.classList.remove("hidden");
      });
      testButton.addEventListener("click", async () => {
        const result = await invoke("test_plugin", manifest.id);
        if (result) {
          showToast(`${manifest.name}: ${result.status} — ${result.message}`);
          const updated = await invoke("get_powers");
          if (updated) renderPowerCards(updated);
        }
      });
      footer.append(detailsButton, settingsButton, testButton);
      card.append(footer, panel);

      for (const setting of manifest.settings || []) {
        const row = element("label", "power-setting");
        row.append(element("span", "", setting.label || setting.key));
        const input = element("input");
        input.dataset.settingKey = setting.key;
        input.type = setting.type === "boolean" ? "checkbox" :
          setting.type === "integer" || setting.type === "number" ? "number" : "text";
        const value = plugin.setting_values?.[setting.key] ?? setting.default;
        if (input.type === "checkbox") input.checked = Boolean(value);
        else input.value = String(value ?? "");
        if (setting.type === "integer") input.step = "1";
        if (setting.type === "number") input.step = "any";
        row.append(input);
        panel.append(row);
      }
      if ((manifest.settings || []).length) {
        const save = element("button", "button button-primary", "SAVE SETTINGS");
        save.addEventListener("click", async () => {
          const values = {};
          for (const input of panel.querySelectorAll("[data-setting-key]")) {
            const setting = manifest.settings.find((item) => item.key === input.dataset.settingKey);
            values[setting.key] = input.type === "checkbox" ? input.checked :
              input.type === "number" ? Number(input.value) : input.value;
          }
          const result = await invoke("set_plugin_settings", manifest.id, values);
          if (result) {
            showToast(`${manifest.name} settings saved.`);
            const updated = await invoke("get_powers");
            if (updated) renderPowerCards(updated);
          }
        });
        panel.append(save);
      }
      container.append(card);
    }
    if (!container.childElementCount) {
      container.append(element("div", "empty-chat-subtitle", "No plugins are installed."));
    }
  }

  function renderCatalogItems(append = false) {
    const container = $("#catalogList");
    if (!append) container.replaceChildren();
    const batch = catalogItems.slice(catalogOffset, catalogOffset + 100);
    for (const item of batch) {
      const row = element("article", "catalog-item");
      row.dataset.status = item.status;
      row.append(element("strong", "catalog-id", item.id));
      const copy = element("div", "catalog-copy");
      copy.append(element("strong", "", item.title), element("span", "", `${item.section} · ${item.description}`));
      row.append(copy, element("span", "catalog-status", item.status));
      if (item.plugin_id) {
        const link = element("button", "catalog-plugin-link", item.plugin_id);
        link.title = `Show ${item.plugin_id} plugin`;
        link.addEventListener("click", () => {
          selectedAgentFilter = item.agent_id || "";
          $("#powerAgentFilter").value = selectedAgentFilter;
          renderPowerCards(lastPowerSnapshot || {});
          document.querySelectorAll(".power-tab").forEach((tab) => {
            tab.classList.toggle("active", tab.dataset.tab === "installed");
          });
          $("#installedPane").classList.remove("hidden");
          $("#catalogPane").classList.add("hidden");
          $("#activityPane").classList.add("hidden");
          const card = $(`#power-card-${CSS.escape(item.plugin_id)}`);
          card?.scrollIntoView({ behavior: "smooth", block: "start" });
        });
        row.append(link);
      }
      container.append(row);
    }
    catalogOffset += batch.length;
    $("#catalogMoreButton").classList.toggle("hidden", catalogOffset >= catalogItems.length);
    if (!catalogItems.length && !append) {
      container.append(element("div", "empty-chat-subtitle", "No catalog entries match these filters."));
    }
  }

  async function loadCatalog(reset = true) {
    if (demoMode) {
      const query = $("#catalogSearch").value.trim().toLowerCase();
      catalogSections = ["PERSONAL ASSISTANT & ORGANIZER", "COMMUNICATION & SOCIAL", "RESEARCH, SEARCH & KNOWLEDGE"];
      const samples = [
        { id: "0001", title: "Personal Assistant", description: "Answer common questions.", section: catalogSections[0], status: "enabled" },
        { id: "0101", title: "Read Email", description: "Read recent inbox messages.", section: catalogSections[1], status: "error" },
        { id: "0236", title: "Find Places", description: "Search nearby places.", section: catalogSections[2], status: "enabled" },
        { id: "0500", title: "Schedule a Reminder", description: "Create a timed reminder.", section: catalogSections[0], status: "planned" },
      ];
      catalogItems = samples.filter((item) =>
        (!query || `${item.id} ${item.title} ${item.description}`.toLowerCase().includes(query)) &&
        (!$("#catalogSection").value || item.section === $("#catalogSection").value) &&
        (!$("#catalogStatus").value || item.status === $("#catalogStatus").value));
      updatePowerCoverage({ total: 1000, enabled: 18 });
    } else {
      const result = await invoke(
        "get_catalog",
        $("#catalogSearch").value.trim(),
        $("#catalogSection").value,
        $("#catalogStatus").value,
        $("#catalogAgent").value,
      );
      if (!result) return;
      catalogItems = result.items || [];
      catalogSections = result.sections || [];
      updatePowerCoverage(result.coverage);
    }
    const section = $("#catalogSection");
    const selected = section.value;
    section.replaceChildren(element("option", "", "All sections"));
    section.firstElementChild.value = "";
    for (const name of catalogSections) {
      const option = element("option", "", name);
      option.value = name;
      section.append(option);
    }
    section.value = selected;
    const agentSelect = $("#catalogAgent");
    const selectedAgent = agentSelect.value;
    agentSelect.replaceChildren(element("option", "", "All agents"));
    agentSelect.firstElementChild.value = "";
    for (const [agentId, profile] of agentProfiles) {
      const option = element("option", "", profile.name);
      option.value = agentId;
      agentSelect.append(option);
    }
    agentSelect.value = selectedAgent || selectedAgentFilter;
    if (reset) catalogOffset = 0;
    renderCatalogItems(!reset);
  }

  function renderPowerActivity(activity) {
    for (const container of [$("#powerActivityList"), $("#activityList")]) {
      container.replaceChildren();
      for (const item of [...(activity || [])].reverse().slice(0, 100)) {
        const row = element("article", "activity-row");
        const main = element("div", "activity-main");
        const owner = agentProfiles.get(item.agent_id || "sunday");
        main.append(
          element(
            "strong", "",
            `${owner?.name || "Sunday"} · ${item.plugin_id || "plugin"} / ${item.tool || "tool"}`,
          ),
          element(
            "span", "",
            `${formatTime(item.timestamp)} · confirmation ${item.confirmation_used ? "used" : "not used"}`,
          ),
        );
        const result = element(
          "span",
          `activity-result${item.ok === false || item.result === "failed" ? " failed" : ""}`,
          item.result || (item.ok ? "success" : "failed"),
        );
        row.append(main, result);
        container.append(row);
      }
      if (!container.childElementCount) {
        container.append(element("div", "empty-chat-subtitle", "No power activity recorded."));
      }
    }
  }

  function demoAgents() {
    const roles = [
      ["sunday", "Sunday", "Main assistant, conversation, and task routing", "#00e5ff"],
      ["echo", "Echo", "Mail, messages, calls, and social communication", "#b388ff"],
      ["chrono", "Chrono", "Calendar, reminders, alarms, timers, and to-do planning", "#00ff88"],
      ["scout", "Scout", "Web search, research, facts, and news", "#ffb300"],
      ["pilot", "Pilot", "PC control, apps, windows, volume, files, and power", "#4080ff"],
      ["forge", "Forge", "Code, Git, builds, and debugging", "#ff7a1a"],
      ["aegis", "Aegis", "Defensive cybersecurity for the user's own systems", "#ff3355"],
      ["guardian", "Guardian", "Lawful emergency and first-aid support", "#ffd700"],
      ["radar", "Radar", "Tracking the user's parcels, devices, prices, and statistics", "#1de9b6"],
      ["ledger", "Ledger", "Personal finance, budgets, business, and career", "#2ecc71"],
      ["atlas", "Atlas", "Maps, directions, travel, and weather", "#40c4ff"],
      ["nova", "Nova", "Home, health, media, creative work, learning, and fun", "#ff4fa3"],
    ];
    return {
      agents: roles.map(([id, name, role, color]) => ({
        id, name, role, color, icon: name[0], persona: `${name} is ready to help.`,
        greeting: `${name} here.`, enabled: true, sections: [], plugins: [],
        voice: { provider: "sapi", id: "", speed: 160 },
        model_preference: [], settings: {}, counts: { enabled: id === "echo" ? 0 : 4, installed: id === "echo" ? 2 : 4, planned: 80, total: 84 },
      })),
    };
  }

  function renderAgents(snapshot, voiceOptions, modelOptions) {
    const container = $("#agentCardGrid");
    container.replaceChildren();
    const agents = snapshot?.agents || [];
    for (const agent of agents) {
      agentProfiles.set(agent.id, agent);
      const card = element("article", "agent-card");
      card.style.setProperty("--agent-color", agent.color || "#00e5ff");
      const head = element("div", "agent-card-head");
      const title = element("div", "agent-card-title");
      title.append(
        element("span", "agent-avatar", agent.icon || agent.name?.[0] || "A"),
      );
      const titleCopy = element("div");
      titleCopy.append(
        element("h3", "", agent.name || agent.id),
        element("div", "agent-role", agent.role || "Specialist"),
      );
      title.append(titleCopy);
      const toggle = element("input", "power-toggle");
      toggle.type = "checkbox";
      toggle.checked = Boolean(agent.enabled);
      toggle.setAttribute("aria-label", `Enable ${agent.name}`);
      toggle.addEventListener("change", async () => {
        const result = await invoke("set_agent_enabled", agent.id, toggle.checked);
        if (result) {
          renderAgents(result, voiceOptions, modelOptions);
          showToast(`${agent.name} agent ${toggle.checked ? "enabled" : "disabled"}`);
        } else {
          toggle.checked = !toggle.checked;
        }
      });
      head.append(title, toggle);
      card.append(head);
      card.append(element("div", "agent-persona", agent.persona || agent.role));
      const counts = agent.counts || {};
      const countRow = element("div", "agent-counts");
      countRow.append(
        document.createTextNode("POWERS "),
        element("strong", "", `${counts.enabled || 0} enabled`),
        document.createTextNode(" / "),
        element("strong", "", `${counts.installed || 0} installed`),
        document.createTextNode(" / "),
        element("strong", "", `${counts.planned || 0} planned`),
      );
      card.append(countRow);
      card.append(element(
        "div", "agent-plugin-list",
        `PLUGINS  ${(agent.plugins || []).join(" · ") || "No plugin integrations yet"}`,
      ));
      const controls = element("div", "agent-settings");
      const voiceLabel = element("label");
      voiceLabel.append(element("span", "", "VOICE"));
      const voiceSelect = element("select");
      voiceSelect.setAttribute("aria-label", `${agent.name} voice`);
      const defaultVoice = element("option", "", "System default");
      defaultVoice.value = "";
      voiceSelect.append(defaultVoice);
      for (const voice of voiceOptions || []) {
        const option = element("option", "", voice.name);
        option.value = voice.id;
        option.dataset.provider = voice.provider || "sapi";
        voiceSelect.append(option);
      }
      voiceSelect.value = agent.settings?.voice_id ?? agent.voice?.id ?? "";
      voiceLabel.append(voiceSelect);
      controls.append(voiceLabel);

      const modelLabel = element("label");
      modelLabel.append(element("span", "", "MODEL"));
      const modelSelect = element("select");
      modelSelect.setAttribute("aria-label", `${agent.name} model preference`);
      const defaultModel = element("option", "", "Default fallback chain");
      defaultModel.value = "";
      modelSelect.append(defaultModel);
      for (const model of modelOptions || []) {
        const option = element("option", "", model);
        option.value = model;
        modelSelect.append(option);
      }
      const currentModels = agent.settings?.model_preference || agent.model_preference || [];
      modelSelect.value = currentModels[0] || "";
      modelLabel.append(modelSelect);
      controls.append(modelLabel);

      const actions = element("div", "agent-card-actions");
      const workspaceButton = element("button", "button button-primary", "WORKSPACE");
      workspaceButton.addEventListener("click", () => openWorkspace(agent.id));
      const powersButton = element("button", "button button-quiet", "POWERS");
      powersButton.addEventListener("click", () => {
        selectedAgentFilter = agent.id;
        $("#powerAgentFilter").value = agent.id;
        $("#catalogAgent").value = agent.id;
        openPowers("installed");
      });
      const talkButton = element("button", "button button-quiet", `TALK TO ${agent.name.toUpperCase()}`);
      talkButton.addEventListener("click", () => {
        setPage("home");
        $("#commandInput").value = `${agent.name}, `;
        $("#commandInput").focus();
      });
      const previewButton = element("button", "button button-quiet", "PREVIEW");
      previewButton.addEventListener("click", async () => {
        const selected = voiceSelect.selectedOptions[0];
        const voiceProvider = voiceSelect.value
          ? (selected?.dataset.provider || "piper")
          : (agent.voice?.provider || "piper");
        const voiceId = voiceSelect.value || agent.voice?.id || "";
        const saved = await invoke("set_agent_settings", agent.id, {
          voice_provider: voiceProvider,
          voice_id: voiceId,
        });
        if (saved) {
          const started = await invoke("preview_agent_voice", agent.id);
          if (started) showToast(`Previewing ${agent.name}'s voice.`);
        }
      });
      const saveButton = element("button", "button button-primary", "SAVE");
      saveButton.addEventListener("click", async () => {
        const preference = modelSelect.value ? [modelSelect.value] : [];
        const selected = voiceSelect.selectedOptions[0];
        const voiceProvider = voiceSelect.value
          ? (selected?.dataset.provider || "piper")
          : (agent.voice?.provider || "piper");
        const voiceId = voiceSelect.value || agent.voice?.id || "";
        const result = await invoke("set_agent_settings", agent.id, {
          voice_provider: voiceProvider,
          voice_id: voiceId,
          model_preference: preference,
        });
        if (result) {
          showToast(`${agent.name} voice and model preferences saved.`);
          const updated = await invoke("get_agents");
          if (updated) renderAgents(updated, voiceOptions, modelOptions);
        }
      });
      actions.append(workspaceButton, powersButton, talkButton, previewButton, saveButton);
      controls.append(actions);
      card.append(controls);
      container.append(card);
    }
    const select = $("#powerAgentFilter");
    const selected = select.value || selectedAgentFilter;
    select.replaceChildren(element("option", "", "All agents"));
    select.firstElementChild.value = "";
    for (const agent of agents) {
      const option = element("option", "", agent.name);
      option.value = agent.id;
      select.append(option);
    }
    select.value = selected;
    if (!container.childElementCount) {
      container.append(element("div", "empty-chat-subtitle", "No agent profiles loaded."));
    }
  }

  function renderPanelPayload(body, panel, payload) {
    if (!payload) return;
    if (typeof payload === "string") {
      body.textContent = payload;
      return;
    }
    const text = payload.display || payload.speech || "";
    const data = payload.data && typeof payload.data === "object" ? payload.data : {};
    const listEntry = Object.values(data).find((value) => Array.isArray(value));
    if (panel.type === "editor") {
      const editor = body.querySelector("textarea");
      if (editor && text && !editor.value) editor.value = text;
      return;
    }
    if (Array.isArray(listEntry)) {
      body.replaceChildren();
      if (!listEntry.length) {
        body.textContent = text || "Nothing saved yet.";
        return;
      }
      const list = element("ul", "workspace-list");
      for (const item of listEntry.slice(0, 20)) {
        const line = typeof item === "string"
          ? item
          : Object.entries(item)
            .filter(([k]) => k !== "id")
            .map(([k, v]) => `${k}: ${v}`)
            .join(" · ");
        list.append(element("li", "", line));
      }
      body.append(list);
      return;
    }
    body.textContent = text || JSON.stringify(data) || "Ready.";
  }

  async function openWorkspace(agentId) {
    clearWorkspaceTimers();
    const profile = agentProfiles.get(agentId) || demoAgents().agents.find((item) => item.id === agentId);
    if (!profile) return;
    setPage("workspace");
    const color = profile.color || "#00e5ff";
    $("#workspaceView").style.setProperty("--workspace-color", color);
    $("#workspaceAgentIcon").textContent = profile.icon || profile.name?.[0] || "A";
    $("#workspaceAgentIcon").style.color = color;
    $("#workspaceAgentIcon").style.borderColor = color;
    $("#workspaceAgentName").textContent = profile.name;
    $("#workspaceStatus").textContent = profile.enabled ? "ACTIVE" : "DISABLED";
    $("#workspaceLastReply").textContent = profile.greeting || "Ready.";

    let plugins = [];
    if (demoMode) {
      plugins = demoPowers().plugins.filter((item) =>
        (item.manifest.agent || "sunday") === agentId
      );
      if (agentId === "forge") {
        plugins = [{ manifest: { id: "notes", name: "Forge Notes", agent: "forge", icon: "N",
          panels: [{ id: "notepad", title: "Notepad", type: "editor", size: "l", data_tool: "list_notes", actions: [{ label: "Save", tool: "save_note", risk: "safe" }] }] } }];
      }
    } else {
      const snapshot = await invoke("get_powers");
      plugins = (snapshot?.plugins || []).filter((item) =>
        (item.manifest?.agent || "sunday") === agentId
      );
    }

    const grid = $("#workspaceGrid");
    grid.replaceChildren();
    let panelCount = 0;
    if (agentId === "sunday") {
      panelCount = 1;
      const shortcuts = element("article", "workspace-panel size-l");
      shortcuts.append(element("h3", "", "AGENT SHORTCUTS"));
      const body = element("div", "workspace-panel-body");
      for (const [id, name] of [...agentProfiles].map(([id, item]) => [id, item.name])) {
        if (id === "sunday") continue;
        const button = element("button", "button button-quiet", name);
        button.style.borderColor = agentProfiles.get(id)?.color || "#00e5ff";
        button.addEventListener("click", () => openWorkspace(id));
        body.append(button);
      }
      shortcuts.append(body);
      grid.append(shortcuts);
    }
    for (const plugin of plugins) {
      for (const panel of plugin.manifest.panels || []) {
        panelCount += 1;
        const card = element("article", `workspace-panel size-${panel.size || "m"}`);
        card.dataset.panelType = panel.type;
        card.append(element("h3", "", panel.title || panel.id));
        const body = element("div", "workspace-panel-body");
        if (panel.type === "editor") {
          const editor = element("textarea");
          editor.placeholder = "Write a note or code...";
          body.append(editor);
        } else if (panel.type === "form") {
          for (const field of ["To", "Subject", "Body"]) {
            const input = field === "Body" ? element("textarea") : element("input");
            input.placeholder = field;
            body.append(input);
          }
        } else if (panel.type === "map") {
          body.append(element("div", "", "OpenStreetMap map · search and route tools"));
        } else if (panel.type === "gallery") {
          body.append(element("div", "", "No local screenshots yet."));
        } else {
          body.textContent = panel.data_tool ? "Loading..." : "Ready.";
        }
        card.append(body);
        const refreshPanel = async () => {
          if (demoMode || !panel.data_tool || activePage !== "workspace") return;
          const payload = await invoke("get_panel_data", plugin.manifest.id, panel.id, {});
          if (payload) renderPanelPayload(body, panel, payload);
        };
        if (panel.data_tool && !demoMode) {
          refreshPanel();
          if (panel.refresh_seconds && panel.refresh_seconds > 0) {
            const intervalMs = Math.max(2000, panel.refresh_seconds * 1000);
            workspaceTimers.push(window.setInterval(refreshPanel, intervalMs));
          }
        }
        if (panel.actions?.length) {
          const actions = element("div", "workspace-panel-actions");
          for (const action of panel.actions) {
            const button = element("button", "button button-quiet", action.label);
            button.addEventListener("click", async () => {
              if (demoMode) {
                showToast(`${profile.name}: ${action.label} (demo)`);
                return;
              }
              const result = await invoke(
                "run_panel_action",
                plugin.manifest.id,
                panel.id,
                action.tool,
                action.arguments || {},
              );
              if (result?.data?.confirmation_required) {
                showToast("Voice confirmation is required.");
              } else if (result) {
                const msg = result.speech || result.display || `${action.label} completed.`;
                $("#workspaceLastReply").textContent = msg;
                showToast(`${profile.name}: ${msg}`);
                refreshPanel();
              }
            });
            actions.append(button);
          }
          card.append(actions);
        }
        grid.append(card);
      }
    }
    if (!panelCount) {
      grid.append(element("div", "workspace-panel size-l"));
      grid.lastElementChild.append(
        element("h3", "", "COMING SOON"),
        element("div", "workspace-panel-body", "Planned capabilities from list.txt will appear here as plugins are installed."),
      );
    }
  }

  async function openAgents() {
    setPage("agents");
    $("#agentsNotice").textContent = "";
    let snapshot;
    let voiceOptions = [];
    let modelOptions = [];
    if (demoMode) {
      snapshot = demoAgents();
    } else {
      snapshot = await invoke("get_agents");
      if (!snapshot) return;
      const [voiceResult, models] = await Promise.all([
        invoke("get_agent_voices"),
        invoke("get_agent_models"),
      ]);
      voiceOptions = voiceResult?.voices || [];
      modelOptions = Array.isArray(models) ? models : [];
      const notices = [];
      if (voiceResult?.error) notices.push(voiceResult.error);
      if (snapshot.errors && Object.keys(snapshot.errors).length) {
        notices.push(
          "Agent manifest errors: " +
            Object.entries(snapshot.errors).map(([id, error]) => `${id}: ${error}`).join(" · "),
        );
      }
      $("#agentsNotice").textContent = notices.join(" · ");
    }
    agentProfiles.clear();
    renderAgents(snapshot, voiceOptions, modelOptions);
  }

  let lastPowerSnapshot = null;
  async function openPowers(tab = "installed") {
    setPage("powers");
    $("#powersNotice").textContent = "";
    $("#powersDemoLabel").classList.toggle("hidden", !demoMode);
    let snapshot;
    if (demoMode) {
      snapshot = demoPowers();
      for (const agent of demoAgents().agents) agentProfiles.set(agent.id, agent);
      updatePowerCoverage({ total: 1000, enabled: 18 });
    } else {
      snapshot = await invoke("get_powers");
      if (!snapshot) return;
      const profileSnapshot = await invoke("get_agents");
      agentProfiles.clear();
      for (const agent of profileSnapshot?.agents || []) agentProfiles.set(agent.id, agent);
      const agentSelect = $("#powerAgentFilter");
      const currentAgent = agentSelect.value || selectedAgentFilter;
      agentSelect.replaceChildren(element("option", "", "All agents"));
      agentSelect.firstElementChild.value = "";
      for (const agent of agentProfiles.values()) {
        const option = element("option", "", agent.name);
        option.value = agent.id;
        agentSelect.append(option);
      }
      agentSelect.value = currentAgent;
      const catalog = await invoke("get_catalog");
      if (catalog) updatePowerCoverage(catalog.coverage);
    }
    lastPowerSnapshot = snapshot;
    $("#killSwitch").checked = Boolean(snapshot.kill_switch);
    $("#killSwitch").disabled = demoMode;
    $("#reloadPowersButton").disabled = demoMode;
    renderPowerCards(snapshot);
    renderPowerActivity(snapshot.activity || []);
    document.querySelectorAll(".power-tab").forEach((item) => {
      item.classList.toggle("active", item.dataset.tab === tab);
    });
    for (const name of ["installed", "catalog", "activity"]) {
      $(`#${name}Pane`).classList.toggle("hidden", name !== tab);
    }
    await loadCatalog();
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
    setPage("home");
    if (demoMode) {
      for (const agent of demoAgents().agents) agentProfiles.set(agent.id, agent);
    }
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
    $("#activateButton").addEventListener("click", () => {
      const button = $("#activateButton");
      if (button.disabled) return;
      button.disabled = true;
      window.setTimeout(() => { button.disabled = false; }, 700);
      invoke("activate_once");
    });
    $("#muteButton").addEventListener("click", () => invoke("set_mic_muted", status.mic_muted !== true));
    $("#stopButton").addEventListener("click", () => invoke("stop_speech"));
  const decide = (decision) => {
    const approvalId = $("#confirmationCard").dataset.approvalId || "";
    if (!approvalId) return;
    $("#approveButton").disabled = true;
    $("#denyButton").disabled = true;
    invoke("decide_approval", approvalId, decision);
  };
  $("#approveButton").addEventListener("click", () => decide("approve"));
  $("#taskCancel").addEventListener("click", () => {
    invoke("cancel_task", $("#taskCard").dataset.taskId || "");
  });
  $("#taskClose").addEventListener("click", () => $("#taskCard").classList.add("hidden"));
  $("#denyButton").addEventListener("click", () => decide("deny"));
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
    $("#powersButton").addEventListener("click", () => openPowers("installed"));
    $("#closePowersButton").addEventListener("click", () => setPage("home"));
    $("#workspaceSundayButton").addEventListener("click", () => openWorkspace("sunday"));
    $("#workspaceMicButton").addEventListener("click", () => invoke("activate_once"));
    $("#workspaceInputForm").addEventListener("submit", (event) => {
      event.preventDefault();
      const input = $("#workspaceInput");
      const text = input.value.trim();
      if (!text) return;
      input.value = "";
      if (demoMode) showToast("Demo mode does not send commands.");
      else invoke("send_text", text);
    });
    $("#reloadAgentsButton").addEventListener("click", openAgents);
    for (const button of document.querySelectorAll(".main-nav-button")) {
      button.addEventListener("click", async () => {
        switch (button.dataset.page) {
          case "home":
            setPage("home");
            break;
          case "agents":
            await openAgents();
            break;
          case "powers":
            await openPowers("installed");
            break;
          case "activity":
            await openPowers("activity");
            setPage("activity");
            break;
          case "settings":
            setPage("settings");
            $("#settingsButton").click();
            break;
          default:
            break;
        }
      });
    }
    $("#powerAgentFilter").addEventListener("change", async (event) => {
      selectedAgentFilter = event.target.value;
      $("#catalogAgent").value = selectedAgentFilter;
      renderPowerCards(lastPowerSnapshot || {});
      await loadCatalog();
    });
    $("#reloadPowersButton").addEventListener("click", async () => {
      const snapshot = await invoke("reload_plugins");
      if (snapshot) {
        renderPowerCards(snapshot);
        renderPowerActivity(snapshot.activity || []);
        await loadCatalog();
        $("#powersNotice").textContent = "Plugin discovery completed.";
      }
    });
    $("#killSwitch").addEventListener("change", async (event) => {
      const result = await invoke("set_plugins_killed", event.target.checked);
      if (result !== null) {
        const snapshot = await invoke("get_powers");
        if (snapshot) {
          renderPowerCards(snapshot);
          $("#killSwitch").checked = Boolean(snapshot.kill_switch);
          await loadCatalog();
        }
      } else {
        event.target.checked = !event.target.checked;
      }
    });
    for (const tab of document.querySelectorAll(".power-tab")) {
      tab.addEventListener("click", () => {
        setPage("powers");
        document.querySelectorAll(".power-tab").forEach((item) => item.classList.remove("active"));
        tab.classList.add("active");
        for (const name of ["installed", "catalog", "activity"]) {
          $(`#${name}Pane`).classList.toggle("hidden", tab.dataset.tab !== name);
        }
      });
    }
    $("#catalogSearch").addEventListener("input", () => {
      window.clearTimeout(catalogQueryTimer);
      catalogQueryTimer = window.setTimeout(() => loadCatalog(), 180);
    });
    $("#catalogSection").addEventListener("change", () => loadCatalog());
    $("#catalogAgent").addEventListener("change", () => {
      selectedAgentFilter = $("#catalogAgent").value;
      $("#powerAgentFilter").value = selectedAgentFilter;
      renderPowerCards(lastPowerSnapshot || {});
      loadCatalog();
    });
    $("#catalogStatus").addEventListener("change", () => loadCatalog());
    $("#catalogMoreButton").addEventListener("click", () => loadCatalog(false));
    $("#settingsButton").addEventListener("click", async () => {
      if (!demoMode && api) {
        const loaded = await invoke("get_settings");
        if (loaded) settings = { ...settings, ...loaded };
      }
      updateSettingsForm();
      $("#settingsDialog").showModal();
    });
    $("#thresholdSetting").addEventListener("input", (event) => {
      const check = clampWakeThreshold(event.target.value);
      $("#thresholdValue").textContent = Number(check.value).toFixed(2);
      showThresholdWarning(
        check.clamped
          ? check.warning
          : check.value >= 0.75
            ? "High threshold (> 0.75) may miss softer 'Hey Jarvis' wake phrases."
            : "",
      );
    });
    $("#speedSetting").addEventListener("input", (event) => {
      $("#speedValue").textContent = event.target.value;
    });
    $("#settingsForm").addEventListener("submit", async (event) => {
      if (event.submitter && event.submitter.value === "save") {
        event.preventDefault();
        const rawThreshold = Number($("#thresholdSetting").value);
        const check = clampWakeThreshold(rawThreshold);
        settings = {
          ...settings,
          wake_word_threshold: check.value,
          voice_speed: Number($("#speedSetting").value),
          mic_device: $("#micDeviceSetting").value.trim() || null,
          chime_enabled: $("#chimeSetting").checked,
          always_on_top: $("#topSetting").checked,
          start_minimized: $("#miniSetting").checked,
          reduced_motion: $("#motionSetting").checked,
        };
        updateSettingsForm();
        const saved = await invoke("set_settings", settings);
        if (check.clamped || (saved && Math.abs(saved.wake_word_threshold - rawThreshold) > 1e-6)) {
          const msg = check.warning || `Wake-word threshold clamped to ${Number(saved.wake_word_threshold).toFixed(2)}.`;
          showThresholdWarning(msg);
          showToast(msg);
        } else if (saved || demoMode) {
          showToast("Settings saved locally.");
        }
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
      const demoPage = demoParams.get("page");
      if (demoPage === "agents") {
        await openAgents();
      } else if (demoPage === "workspace") {
        for (const agent of demoAgents().agents) agentProfiles.set(agent.id, agent);
        await openWorkspace(demoParams.get("agent") || "sunday");
      } else if (demoPage === "activity") {
        await openPowers("activity");
        setPage("activity");
      } else if (demoPage === "powers") {
        await openPowers(demoParams.get("tab") || "installed");
      }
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
      const agentSnapshot = await api.get_agents();
      for (const agent of agentSnapshot?.agents || []) {
        agentProfiles.set(agent.id, agent);
      }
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
