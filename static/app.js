/* RoadMesh — Trinode-AI Inspired Dashboard JS (100% offline capable) */
const state = {
  meta: null,
  trial: null,
  frameIdx: 0,
  playing: false,
  timer: null,
  percFrameIdx: 0,
  percHistory: [],
  percAutoTimer: null,
  datasetImages: [],
  datasetIdx: 0,
  uploadedImg: null,
  beepedForTrial: false,
  topoAnimId: null,
  topoPhase: 0,
  camYaw: -0.14,
  camPitch: 0.56,
  dragging: false,
  dragLastX: 0,
  dragLastY: 0,
};

const PAGE_TITLES = {
  sim: "Cooperative Road Safety Intelligence",
  perception: "Roadside AI Perception Lab",
  comms: "Cooperative LoRaMesh Monitor",
  eval: "Experimental Evaluation Lab",
  arch: "System Architecture & Roadmap",
};

const $ = (id) => document.getElementById(id);

function isDark() {
  return document.documentElement.getAttribute("data-theme") === "dark";
}

function getPalette() {
  return isDark()
    ? {
        bg: "#171f1b", grid: "rgba(243,239,230,0.04)", road: "#222d27", shoulder: "#1a241f",
        lane: "rgba(243,239,230,0.32)", text: "#f3efe6", muted: "#8b9a90",
        forest: "#52b788", emerald: "#40916c", amber: "#e9a84c", orange: "#e07a5f",
        burgundy: "#e56b7a", vis: "rgba(82,183,136,0.22)", blind: "rgba(233,168,76,0.10)",
      }
    : {
        bg: "#faf6ee", grid: "rgba(27,67,50,0.055)", road: "#e6dec8", shoulder: "#dfd5bc",
        lane: "rgba(28,33,30,0.28)", text: "#1c211e", muted: "#727d75",
        forest: "#1b4332", emerald: "#2d6a4f", amber: "#c67a15", orange: "#c85a32",
        burgundy: "#7f1d1d", vis: "rgba(45,106,79,0.18)", blind: "rgba(198,122,21,0.12)",
      };
}

function setupShell() {
  // Date label
  const now = new Date();
  $("todayLabel").textContent = now.toLocaleDateString("en-GB", { weekday: "short", day: "2-digit", month: "short", year: "numeric" });

  // Sidebar collapse
  $("btnToggleSidebar").addEventListener("click", () => {
    const sb = $("sidebar");
    sb.classList.toggle("collapsed");
    $("btnToggleSidebar").textContent = sb.classList.contains("collapsed") ? "»" : "«";
  });

  // Theme toggle
  $("btnTheme").addEventListener("click", () => {
    const next = isDark() ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    $("btnTheme").textContent = next === "dark" ? "☀" : "☾";
    renderSimFrame();
    renderTopology();
  });

  // Quick rerun button
  $("btnQuickRerun").addEventListener("click", runTrial);
  $("btnAlerts").addEventListener("click", () => {
    alert("RoadMesh Simulation Notice:\nWireless links and stopping-distance advisories are software simulations — not validated for real-world driving.");
  });

  // Global search jumps to matching scenario
  $("globalSearch").addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || !state.meta) return;
    const q = e.target.value.trim().toLowerCase();
    const match = state.meta.scenarios.find((s) => s.title.toLowerCase().includes(q) || s.key.includes(q));
    if (match) {
      $("selScenario").value = match.key;
      $("rngSpeed").value = Math.round(match.vehicle_speed_kmh);
      $("lblSpeed").textContent = `${$("rngSpeed").value} km/h`;
      switchTab("sim");
      runTrial();
      loadSemanticComparison();
    }
  });

  // Lightbox
  const lb = $("lightbox"), lbImg = $("lightboxImg");
  document.querySelectorAll("img[data-zoom='1']").forEach((img) => {
    img.addEventListener("click", () => { lbImg.src = img.src; lb.hidden = false; });
  });
  lb.addEventListener("click", () => { lb.hidden = true; lbImg.src = ""; });
}

function switchTab(name) {
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === "tab-" + name));
  $("pageTitle").textContent = PAGE_TITLES[name] || "RoadMesh";
  if (name === "comms") startTopoAnim();
  else stopTopoAnim();
}

function startTopoAnim() {
  stopTopoAnim();
  const tick = () => {
    state.topoPhase = (state.topoPhase + 0.0085) % 1;
    renderTopology();
    state.topoAnimId = requestAnimationFrame(tick);
  };
  state.topoAnimId = requestAnimationFrame(tick);
}

function stopTopoAnim() {
  if (state.topoAnimId) {
    cancelAnimationFrame(state.topoAnimId);
    state.topoAnimId = null;
  }
}

function setupTabs() {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
}

function playBeep() {
  if (!$("chkAudio").checked) return;
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator(), gain = ctx.createGain();
    osc.type = "triangle"; osc.frequency.value = 680; gain.gain.value = 0.08;
    osc.connect(gain); gain.connect(ctx.destination); osc.start();
    setTimeout(() => { osc.stop(); ctx.close(); }, 190);
  } catch (_) {}
}

async function init() {
  setupShell();
  setupTabs();
  state.meta = await (await fetch("/api/metadata")).json();
  const selSc = $("selScenario");
  state.meta.scenarios.forEach((sc) => {
    const opt = document.createElement("option"); opt.value = sc.key; opt.textContent = sc.title; selSc.appendChild(opt);
  });
  bindControls();
  await runTrial();
  await loadSemanticComparison();
  await calcAirtime();
  await loadBenchmarks();
  await stepPerception(true);
}

function bindControls() {
  $("rngSpeed").oninput = () => $("lblSpeed").textContent = `${$("rngSpeed").value} km/h`;
  $("rngDirectPdr").oninput = () => $("lblDirectPdr").textContent = `${$("rngDirectPdr").value}%`;
  $("rngRelayPdr").oninput = () => $("lblRelayPdr").textContent = `${$("rngRelayPdr").value}%`;
  $("rngReact").oninput = () => $("lblReact").textContent = `${$("rngReact").value} s`;

  $("selChannel").addEventListener("change", () => {
    const ch = state.meta.channels[$("selChannel").value];
    if (ch) {
      $("rngDirectPdr").value = Math.round(ch.direct_pdr * 100);
      $("rngRelayPdr").value = Math.round(ch.relay_hop_pdr * 100);
      $("lblDirectPdr").textContent = `${$("rngDirectPdr").value}%`;
      $("lblRelayPdr").textContent = `${$("rngRelayPdr").value}%`;
    }
  });

  $("selScenario").addEventListener("change", () => {
    const sc = state.meta.scenarios.find((s) => s.key === $("selScenario").value);
    if (sc) {
      $("rngSpeed").value = Math.round(sc.vehicle_speed_kmh);
      $("lblSpeed").textContent = `${$("rngSpeed").value} km/h`;
    }
    runTrial(); loadSemanticComparison();
  });

  $("btnRunTrial").addEventListener("click", runTrial);
  $("btnStart").addEventListener("click", startPlayback);
  $("btnPause").addEventListener("click", pausePlayback);
  $("btnReset").addEventListener("click", () => { pausePlayback(); state.frameIdx = 0; state.beepedForTrial = false; $("rngScrub").value = 0; renderSimFrame(); });
  $("rngScrub").addEventListener("input", () => {
    if (!state.trial) return;
    pausePlayback();
    state.frameIdx = Math.round(($("rngScrub").value / 100) * (state.trial.timeline.length - 1));
    renderSimFrame();
  });
  $("selPlaybackSpeed").addEventListener("change", () => { if (state.playing) { pausePlayback(); startPlayback(); } });
  $("btnPercAuto").addEventListener("click", togglePercAuto);
  $("btnPercStep").addEventListener("click", () => { stopPercAuto(); stepPerception(false); });
  $("btnPercReset").addEventListener("click", () => { stopPercAuto(); stepPerception(true); });
  $("inpImage").addEventListener("change", uploadPerceptionImage);
  $("btnCalcToa").addEventListener("click", calcAirtime);

  // Drag-to-orbit 3D road canvas
  const rcv = $("roadCanvas");
  rcv.style.cursor = "grab";
  rcv.addEventListener("pointerdown", (e) => {
    state.dragging = true; state.dragLastX = e.clientX; state.dragLastY = e.clientY;
    rcv.style.cursor = "grabbing";
  });
  window.addEventListener("pointermove", (e) => {
    if (!state.dragging) return;
    const dx = e.clientX - state.dragLastX, dy = e.clientY - state.dragLastY;
    state.dragLastX = e.clientX; state.dragLastY = e.clientY;
    state.camYaw = Math.max(-0.95, Math.min(0.95, state.camYaw + dx * 0.005));
    state.camPitch = Math.max(0.22, Math.min(0.72, state.camPitch + dy * 0.004));
    renderSimFrame();
  });
  window.addEventListener("pointerup", () => { state.dragging = false; rcv.style.cursor = "grab"; });
}

async function runTrial() {
  pausePlayback();
  const payload = {
    scenario: $("selScenario").value, mode: $("selMode").value, channel: $("selChannel").value,
    vehicle_profile: $("selProfile").value, vehicle_speed_kmh: Number($("rngSpeed").value),
    direct_pdr: Number($("rngDirectPdr").value) / 100, relay_pdr: Number($("rngRelayPdr").value) / 100,
    reaction_time_s: Number($("rngReact").value), seed: Number($("numSeed").value) || 42,
  };
  state.trial = await (await fetch("/api/simulate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) })).json();
  state.frameIdx = 0; state.beepedForTrial = false; $("rngScrub").value = 0;

  const m = state.trial.metrics;
  $("scenarioTitle").textContent = state.trial.scenario.title;
  $("routePill").textContent = m.delivered ? `Delivered · ${m.delivery_route.toUpperCase()}` : `Mode · ${state.trial.mode.toUpperCase()}`;
  $("trialSummary").innerHTML = `
    <strong>Delivery:</strong> ${m.delivered ? `YES (${m.delivery_route.toUpperCase()}, ${m.latency_ms} ms)` : "NO (local only)"}<br/>
    <strong>First warning:</strong> ${m.first_warning_distance_m} m (${m.first_warning_source})<br/>
    <strong>Local sightline:</strong> ${m.local_detection_distance_m} m<br/>
    <strong>Gain vs local:</strong> +${m.additional_warning_distance_m} m / +${m.additional_lead_time_s} s<br/>
    <strong>Tx count / bytes:</strong> ${m.transmissions} / ${m.bytes_transmitted} B
  `;
  $("commPktBytes").textContent = state.trial.packet.size_bytes;
  $("commHexBox").textContent = state.trial.packet.hex;
  $("packetLogBox").innerHTML = !state.trial.logs.length
    ? `<div class="log-item muted">No wireless transmissions in Local Perception mode.</div>`
    : state.trial.logs.map((l) => `<div class="log-item ${l.event_type === "receiver_rx" ? "rx" : l.event_type.includes("loss") || l.event_type === "expired" ? "loss" : l.event_type.includes("helper") ? "relay" : ""}">[t=${l.timestamp_s.toFixed(2)}s] <strong>${l.event_type}</strong> (${l.route}) — ${l.detail}</div>`).join("");

  renderSimFrame();
  renderTopology();
}

function startPlayback() {
  if (!state.trial || state.playing) return;
  if (state.frameIdx >= state.trial.timeline.length - 1) state.frameIdx = 0;
  state.playing = true;
  state.timer = setInterval(() => {
    state.frameIdx += 1;
    if (state.frameIdx >= state.trial.timeline.length) { state.frameIdx = state.trial.timeline.length - 1; pausePlayback(); }
    $("rngScrub").value = Math.round((state.frameIdx / Math.max(1, state.trial.timeline.length - 1)) * 100);
    renderSimFrame();
  }, Number($("selPlaybackSpeed").value) || 65);
}

function pausePlayback() { state.playing = false; if (state.timer) { clearInterval(state.timer); state.timer = null; } }

function drawRoundedRect(ctx, x, y, w, h, r) {
  ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r); ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
}

function setupCanvasHiDPI(cv, logicalW, logicalH) {
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  if (cv.width !== Math.round(logicalW * dpr) || cv.height !== Math.round(logicalH * dpr)) {
    cv.width = Math.round(logicalW * dpr);
    cv.height = Math.round(logicalH * dpr);
  }
  const ctx = cv.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, W: logicalW, H: logicalH };
}

function drawTree(ctx, x, y, r, color1, color2) {
  ctx.fillStyle = color1;
  ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
  ctx.fillStyle = color2;
  ctx.beginPath(); ctx.arc(x - r * 0.25, y - r * 0.2, r * 0.65, 0, Math.PI * 2); ctx.fill();
}

function drawAntennaTower(ctx, x, y, color, label, sub, pulsePhase, active) {
  // Subtle halo ring when active
  if (active) {
    const r = 13 + (pulsePhase % 1) * 18;
    const alpha = Math.max(0, 0.42 * (1 - (pulsePhase % 1)));
    ctx.strokeStyle = color; ctx.globalAlpha = alpha; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.arc(x, y - 28, r, 0, Math.PI * 2); ctx.stroke();
    ctx.globalAlpha = 1;
  }
  // Pole
  ctx.strokeStyle = color; ctx.lineWidth = 2.5;
  ctx.beginPath(); ctx.moveTo(x, y + 8); ctx.lineTo(x, y - 24); ctx.stroke();
  // Base pad
  ctx.fillStyle = color;
  drawRoundedRect(ctx, x - 9, y + 5, 18, 6, 3); ctx.fill();
  // Node head
  ctx.fillStyle = "#fffdf9";
  ctx.beginPath(); ctx.arc(x, y - 28, 9.5, 0, Math.PI * 2); ctx.fill();
  ctx.strokeStyle = color; ctx.lineWidth = 2.8; ctx.stroke();
  ctx.fillStyle = color;
  ctx.beginPath(); ctx.arc(x, y - 28, 3.8, 0, Math.PI * 2); ctx.fill();
  // Label pill above node
  ctx.font = "bold 10.5px Inter, Segoe UI";
  const tw = Math.max(ctx.measureText(label).width, sub ? ctx.measureText(sub).width - 6 : 0) + 14;
  ctx.fillStyle = isDark() ? "rgba(28,37,32,0.92)" : "rgba(255,253,249,0.94)";
  drawRoundedRect(ctx, x - tw / 2, y - 68, tw, sub ? 28 : 18, 6); ctx.fill();
  ctx.strokeStyle = color; ctx.lineWidth = 1; ctx.stroke();
  ctx.fillStyle = isDark() ? "#f3efe6" : "#1c211e";
  ctx.textAlign = "center";
  ctx.fillText(label, x, y - 55);
  if (sub) {
    ctx.font = "9.5px JetBrains Mono, Consolas";
    ctx.fillStyle = isDark() ? "#9fb0a5" : "#727d75";
    ctx.fillText(sub, x, y - 44);
  }
  ctx.textAlign = "left";
}

function drawPacketDotOnQuad(ctx, x0, y0, cx, cy, x1, y1, t, color) {
  const u = 1 - t;
  const px = u * u * x0 + 2 * u * t * cx + t * t * x1;
  const py = u * u * y0 + 2 * u * t * cy + t * t * y1;
  ctx.fillStyle = color;
  ctx.beginPath(); ctx.arc(px, py, 5, 0, Math.PI * 2); ctx.fill();
  ctx.fillStyle = "#fffdf9";
  ctx.beginPath(); ctx.arc(px, py, 2.2, 0, Math.PI * 2); ctx.fill();
}

function makeProjector(W, H) {
  const cosY = Math.cos(state.camYaw), sinY = Math.sin(state.camYaw);
  const cosP = Math.cos(state.camPitch), sinP = Math.sin(state.camPitch);
  const scale = 2.42; // uniform isotropic metres -> pixels with room for apex relay pill
  const originX = W * 0.5;
  const originY = H * 0.69;

  return function proj(wx, wy, wz = 0) {
    const x = wx * scale;
    const y = wy * scale;
    const z = wz * scale;
    const rx = x * cosY - y * sinY;
    const ry = x * sinY + y * cosY;
    const sy = ry * cosP - z * sinP;
    const sz = ry * sinP + z * cosP;
    const persp = 950 / (950 + sz * 0.55);
    return { x: originX + rx * persp, y: originY + sy * persp, s: persp, depth: sz };
  };
}

function roadPoint(st, sc) {
  const u = Math.max(0, Math.min(1, st / Math.max(1, sc.road_length_m)));
  if (sc.has_blind_curve) {
    // True wide U-shaped mountain ghat road in uniform world metres
    const armX = 86;
    const yBot = 68;
    const yApexBase = -8;
    const rx = armX;
    const ry = 52;
    let x, y, tx, ty;
    if (u <= 0.28) {
      const k = u / 0.28;
      x = -armX;
      y = yBot + (yApexBase - yBot) * k;
      tx = 0; ty = -1;
    } else if (u < 0.72) {
      const k = (u - 0.28) / 0.44;
      const ang = Math.PI - k * Math.PI;
      x = rx * Math.cos(ang);
      y = yApexBase - ry * Math.sin(ang);
      // Correct derivative d/d(k) with ang = PI - k*PI: d(cos)/dk = +sin*PI, d(-sin)/dk = +cos*PI
      tx = rx * Math.sin(ang);
      ty = ry * Math.cos(ang);
    } else {
      const k = (u - 0.72) / 0.28;
      x = armX;
      y = yApexBase + (yBot - yApexBase) * k;
      tx = 0; ty = 1;
    }
    const len = Math.hypot(tx, ty) || 1;
    tx /= len; ty /= len;
    return { x, y, tx, ty, nx: -ty, ny: tx };
  }
  // Gentle realistic rural arc for village & highway scenarios
  const x = -112 + u * 224;
  const y = 30 - Math.sin(u * Math.PI) * 46;
  const tx = 224;
  const ty = -Math.cos(u * Math.PI) * Math.PI * 46;
  const len = Math.hypot(tx, ty) || 1;
  return { x, y, tx: tx / len, ty: ty / len, nx: -ty / len, ny: tx / len };
}

function drawCurvedRibbon3D(ctx, proj, sc, s0, s1, latOff0, latOff1, zTop, thickness, cTop, cSide, steps = 40) {
  if (thickness > 0) {
    // Draw outer edge wall
    ctx.beginPath();
    for (let i = 0; i <= steps; i++) {
      const s = s0 + (s1 - s0) * (i / steps);
      const p = roadPoint(s, sc);
      const q = proj(p.x + p.nx * latOff1, p.y + p.ny * latOff1, zTop);
      if (i === 0) ctx.moveTo(q.x, q.y); else ctx.lineTo(q.x, q.y);
    }
    for (let i = steps; i >= 0; i--) {
      const s = s0 + (s1 - s0) * (i / steps);
      const p = roadPoint(s, sc);
      const q = proj(p.x + p.nx * latOff1, p.y + p.ny * latOff1, zTop - thickness);
      ctx.lineTo(q.x, q.y);
    }
    ctx.closePath(); ctx.fillStyle = cSide; ctx.fill();
  }
  // Top surface
  ctx.beginPath();
  for (let i = 0; i <= steps; i++) {
    const s = s0 + (s1 - s0) * (i / steps);
    const p = roadPoint(s, sc);
    const q = proj(p.x + p.nx * latOff0, p.y + p.ny * latOff0, zTop);
    if (i === 0) ctx.moveTo(q.x, q.y); else ctx.lineTo(q.x, q.y);
  }
  for (let i = steps; i >= 0; i--) {
    const s = s0 + (s1 - s0) * (i / steps);
    const p = roadPoint(s, sc);
    const q = proj(p.x + p.nx * latOff1, p.y + p.ny * latOff1, zTop);
    ctx.lineTo(q.x, q.y);
  }
  ctx.closePath(); ctx.fillStyle = cTop; ctx.fill();
}

function drawCurvedLine3D(ctx, proj, sc, s0, s1, latOff, z, color, w, dash = [], steps = 40) {
  ctx.beginPath();
  for (let i = 0; i <= steps; i++) {
    const s = s0 + (s1 - s0) * (i / steps);
    const p = roadPoint(s, sc);
    const q = proj(p.x + p.nx * latOff, p.y + p.ny * latOff, z);
    if (i === 0) ctx.moveTo(q.x, q.y); else ctx.lineTo(q.x, q.y);
  }
  ctx.strokeStyle = color; ctx.lineWidth = w; ctx.setLineDash(dash); ctx.stroke(); ctx.setLineDash([]);
}

function fillPoly3D(ctx, proj, pts, fill, stroke = null, lw = 1) {
  ctx.beginPath();
  pts.forEach((p, i) => {
    const q = proj(p[0], p[1], p[2]);
    if (i === 0) ctx.moveTo(q.x, q.y); else ctx.lineTo(q.x, q.y);
  });
  ctx.closePath();
  if (fill) { ctx.fillStyle = fill; ctx.fill(); }
  if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = lw; ctx.stroke(); }
}

function drawBox3D(ctx, proj, x0, y0, z0, x1, y1, z1, cTop, cSideA, cSideB, stroke = null) {
  fillPoly3D(ctx, proj, [[x0, y1, z0], [x1, y1, z0], [x1, y1, z1], [x0, y1, z1]], cSideA, stroke, 0.7);
  fillPoly3D(ctx, proj, [[x1, y0, z0], [x1, y1, z0], [x1, y1, z1], [x1, y0, z1]], cSideB, stroke, 0.7);
  fillPoly3D(ctx, proj, [[x0, y0, z0], [x0, y1, z0], [x0, y1, z1], [x0, y0, z1]], cSideB, stroke, 0.7);
  fillPoly3D(ctx, proj, [[x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], cTop, stroke, 0.7);
}

function draw3DArc(ctx, proj, p0, p1, archH, color, dashed, packetT) {
  ctx.beginPath();
  const steps = 32;
  for (let i = 0; i <= steps; i++) {
    const t = i / steps;
    const wx = p0[0] + (p1[0] - p0[0]) * t;
    const wy = p0[1] + (p1[1] - p0[1]) * t;
    const z = p0[2] + (p1[2] - p0[2]) * t + Math.sin(t * Math.PI) * archH;
    const q = proj(wx, wy, z);
    if (i === 0) ctx.moveTo(q.x, q.y); else ctx.lineTo(q.x, q.y);
  }
  ctx.strokeStyle = color; ctx.lineWidth = dashed ? 1.6 : 2.8;
  ctx.setLineDash(dashed ? [5, 5] : []); ctx.stroke(); ctx.setLineDash([]);
  if (packetT !== null) {
    const wx = p0[0] + (p1[0] - p0[0]) * packetT;
    const wy = p0[1] + (p1[1] - p0[1]) * packetT;
    const z = p0[2] + (p1[2] - p0[2]) * packetT + Math.sin(packetT * Math.PI) * archH;
    const q = proj(wx, wy, z);
    ctx.fillStyle = color; ctx.beginPath(); ctx.arc(q.x, q.y, 5.5, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = "#fffdf9"; ctx.beginPath(); ctx.arc(q.x, q.y, 2.2, 0, Math.PI * 2); ctx.fill();
  }
}

function drawOrientedBox3D(ctx, proj, p, halfL, halfW, z0, z1, cTop, cSideA, cSideB, stroke = null) {
  const lx = p.tx * halfL, ly = p.ty * halfL;
  const wx = p.nx * halfW, wy = p.ny * halfW;
  const c0 = [p.x - lx - wx, p.y - ly - wy];
  const c1 = [p.x + lx - wx, p.y + ly - wy];
  const c2 = [p.x + lx + wx, p.y + ly + wy];
  const c3 = [p.x - lx + wx, p.y - ly + wy];
  // Back/side faces sorted crudely by screen Y
  const faces = [
    { pts: [[c0[0], c0[1], z0], [c1[0], c1[1], z0], [c1[0], c1[1], z1], [c0[0], c0[1], z1]], c: cSideA },
    { pts: [[c3[0], c3[1], z0], [c2[0], c2[1], z0], [c2[0], c2[1], z1], [c3[0], c3[1], z1]], c: cSideA },
    { pts: [[c1[0], c1[1], z0], [c2[0], c2[1], z0], [c2[0], c2[1], z1], [c1[0], c1[1], z1]], c: cSideB },
    { pts: [[c0[0], c0[1], z0], [c3[0], c3[1], z0], [c3[0], c3[1], z1], [c0[0], c0[1], z1]], c: cSideB },
  ];
  faces.forEach((f) => {
    f.y = f.pts.reduce((acc, q) => acc + proj(q[0], q[1], q[2]).y, 0) / 4;
  });
  faces.sort((a, b) => a.y - b.y);
  faces.forEach((f) => fillPoly3D(ctx, proj, f.pts, f.c, stroke, 0.6));
  fillPoly3D(ctx, proj, [[c0[0], c0[1], z1], [c1[0], c1[1], z1], [c2[0], c2[1], z1], [c3[0], c3[1], z1]], cTop, stroke, 0.6);
}

function drawRealisticTree(ctx, proj, wx, wy, scaleR, dark) {
  const base = proj(wx, wy, 0);
  const top = proj(wx, wy, 13 * scaleR);
  // Soft directional cast shadow
  const sh = proj(wx + 5 * scaleR, wy + 5 * scaleR, 0);
  ctx.fillStyle = dark ? "rgba(0,0,0,0.34)" : "rgba(27,67,50,0.16)";
  ctx.beginPath(); ctx.ellipse(sh.x, sh.y, 11 * scaleR * sh.s, 5.5 * scaleR * sh.s, 0.25, 0, Math.PI * 2); ctx.fill();
  // Tapered bark trunk
  ctx.strokeStyle = dark ? "#4a382b" : "#5e4332";
  ctx.lineWidth = Math.max(2, 3.2 * scaleR * base.s);
  ctx.beginPath(); ctx.moveTo(base.x, base.y); ctx.lineTo(top.x, top.y); ctx.stroke();
  // Multi-cluster shaded canopy
  const cDark = dark ? "#1f3b2c" : "#3a5a40";
  const cMid = dark ? "#2d5540" : "#527955";
  const cHi = dark ? "#427a5b" : "#7ca078";
  const r = 9.5 * scaleR * top.s;
  ctx.fillStyle = cDark;
  ctx.beginPath(); ctx.arc(top.x + r * 0.28, top.y + r * 0.12, r * 0.85, 0, Math.PI * 2); ctx.fill();
  ctx.fillStyle = cMid;
  ctx.beginPath(); ctx.arc(top.x - r * 0.18, top.y - r * 0.08, r, 0, Math.PI * 2); ctx.fill();
  ctx.fillStyle = cHi;
  ctx.beginPath(); ctx.arc(top.x - r * 0.32, top.y - r * 0.35, r * 0.56, 0, Math.PI * 2); ctx.fill();
}

function drawRealisticHill(ctx, proj, cx, cy, dark) {
  // Multi-terrace sculpted hillside sitting cleanly inside the U-curve
  const tiers = [
    { rx: 56, ry: 42, z: 0, h: 14, c: dark ? "#24352b" : "#9aa88c", edge: dark ? "#1b2820" : "#7f8f72" },
    { rx: 41, ry: 30, z: 12, h: 14, c: dark ? "#2c4234" : "#aebc9e", edge: dark ? "#223328" : "#91a081" },
    { rx: 24, ry: 18, z: 24, h: 11, c: dark ? "#385442" : "#c5d2b5", edge: dark ? "#2a4032" : "#a7b597" },
  ];
  tiers.forEach((t) => {
    const b = proj(cx, cy, t.z);
    const tp = proj(cx, cy, t.z + t.h);
    ctx.fillStyle = t.edge;
    ctx.beginPath(); ctx.ellipse(b.x, b.y, t.rx * b.s, t.ry * b.s * 0.58, 0, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = t.c;
    ctx.beginPath(); ctx.ellipse(tp.x, tp.y, t.rx * tp.s * 0.92, t.ry * tp.s * 0.52, 0, 0, Math.PI * 2); ctx.fill();
  });
  // Rocky outcrop boulders on cliff edge
  [[cx - 26, cy + 16, 4], [cx + 22, cy + 14, 10], [cx - 10, cy - 12, 22]].forEach(([bx, by, bz]) => {
    const bq = proj(bx, by, bz);
    ctx.fillStyle = dark ? "#4b5550" : "#8c877d";
    ctx.beginPath(); ctx.ellipse(bq.x, bq.y, 7.5 * bq.s, 4.5 * bq.s, -0.2, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = dark ? "#68736d" : "#a9a396";
    ctx.beginPath(); ctx.ellipse(bq.x - 1.5, bq.y - 1.5, 4.5 * bq.s, 2.5 * bq.s, -0.2, 0, Math.PI * 2); ctx.fill();
  });
  // Trees perched naturally on hill
  drawRealisticTree(ctx, proj, cx - 18, cy + 6, 0.95, dark);
  drawRealisticTree(ctx, proj, cx + 14, cy - 2, 0.85, dark);
  drawRealisticTree(ctx, proj, cx - 2, cy + 18, 0.8, dark);
}

function drawSolarMast(ctx, proj, wx, wy, color, label, sub, pulse, active) {
  const base = proj(wx, wy, 0);
  const top = proj(wx, wy, 36);
  const sh = proj(wx + 8, wy + 7, 0);
  // Cast shadow
  ctx.strokeStyle = isDark() ? "rgba(0,0,0,0.3)" : "rgba(27,67,50,0.16)";
  ctx.lineWidth = 3;
  ctx.beginPath(); ctx.moveTo(base.x, base.y); ctx.lineTo(sh.x, sh.y); ctx.stroke();
  // Concrete plinth
  ctx.fillStyle = isDark() ? "#394a40" : "#b8b1a3";
  ctx.beginPath(); ctx.ellipse(base.x, base.y, 6 * base.s, 3 * base.s, 0, 0, Math.PI * 2); ctx.fill();
  // Steel mast pole
  ctx.strokeStyle = isDark() ? "#94a3b8" : "#4b5550"; ctx.lineWidth = 2.6;
  ctx.beginPath(); ctx.moveTo(base.x, base.y); ctx.lineTo(top.x, top.y); ctx.stroke();
  // Tilted mini solar panel mounted halfway up
  const sp = proj(wx, wy, 20);
  ctx.fillStyle = "#1e3a5f";
  drawRoundedRect(ctx, sp.x - 8, sp.y - 4, 16, 8, 1.5); ctx.fill();
  ctx.strokeStyle = "#cbd5e1"; ctx.lineWidth = 0.8; ctx.stroke();
  // Expanding active RF pulse ring
  if (active) {
    const r = (7 + pulse * 17) * top.s;
    ctx.strokeStyle = color; ctx.globalAlpha = Math.max(0, 0.55 * (1 - pulse)); ctx.lineWidth = 2;
    ctx.beginPath(); ctx.arc(top.x, top.y, r, 0, Math.PI * 2); ctx.stroke(); ctx.globalAlpha = 1;
  }
  // Transceiver beacon head
  ctx.fillStyle = "#fffdf9"; ctx.beginPath(); ctx.arc(top.x, top.y, 6.2 * top.s, 0, Math.PI * 2); ctx.fill();
  ctx.strokeStyle = color; ctx.lineWidth = 2.4; ctx.stroke();
  ctx.fillStyle = color; ctx.beginPath(); ctx.arc(top.x, top.y, 2.7 * top.s, 0, Math.PI * 2); ctx.fill();
  // Floating crisp label pill
  ctx.font = "bold 10px Inter, Segoe UI";
  const tw = Math.max(ctx.measureText(label).width, ctx.measureText(sub).width - 4) + 14;
  ctx.fillStyle = isDark() ? "rgba(22,30,26,0.92)" : "rgba(255,253,249,0.95)";
  drawRoundedRect(ctx, top.x - tw / 2, top.y - 40, tw, 27, 6); ctx.fill();
  ctx.strokeStyle = color; ctx.lineWidth = 1; ctx.stroke();
  ctx.fillStyle = isDark() ? "#f3efe6" : "#1c211e"; ctx.textAlign = "center";
  ctx.fillText(label, top.x, top.y - 27);
  ctx.font = "8.5px JetBrains Mono, Consolas"; ctx.fillStyle = isDark() ? "#9fb0a5" : "#727d75";
  ctx.fillText(sub, top.x, top.y - 17);
  ctx.textAlign = "left";
}

function drawRealisticVehicle(ctx, proj, vp, warned) {
  // Ground shadow under tires
  fillPoly3D(ctx, proj, [
    [vp.x - vp.tx * 9 - vp.nx * 5.2, vp.y - vp.ty * 9 - vp.ny * 5.2, 1.9],
    [vp.x + vp.tx * 9 - vp.nx * 5.2, vp.y + vp.ty * 9 - vp.ny * 5.2, 1.9],
    [vp.x + vp.tx * 9 + vp.nx * 5.2, vp.y + vp.ty * 9 + vp.ny * 5.2, 1.9],
    [vp.x - vp.tx * 9 + vp.nx * 5.2, vp.y - vp.ty * 9 + vp.ny * 5.2, 1.9],
  ], "rgba(0,0,0,0.34)");
  // Lower chassis
  const topC = warned ? "#e9a84c" : "#2d6a4f";
  const sideA = warned ? "#c67a15" : "#1b4332";
  const sideB = warned ? "#9a5d0e" : "#143527";
  drawOrientedBox3D(ctx, proj, vp, 8.5, 4.4, 2.5, 6.2, topC, sideA, sideB, "rgba(255,253,249,0.28)");
  // Slanted cabin + tinted glass
  drawOrientedBox3D(ctx, proj, { x: vp.x - vp.tx * 1.2, y: vp.y - vp.ty * 1.2, tx: vp.tx, ty: vp.ty, nx: vp.nx, ny: vp.ny }, 4.6, 3.6, 6.2, 9.6, "#f8fafc", "#475569", "#334155", "rgba(255,253,249,0.4)");
  // Headlight glow dots
  const hl1 = proj(vp.x + vp.tx * 8.6 - vp.nx * 2.6, vp.y + vp.ty * 8.6 - vp.ny * 2.6, 4.6);
  const hl2 = proj(vp.x + vp.tx * 8.6 + vp.nx * 2.6, vp.y + vp.ty * 8.6 + vp.ny * 2.6, 4.6);
  ctx.fillStyle = "#fef08a";
  ctx.beginPath(); ctx.arc(hl1.x, hl1.y, 2.2, 0, Math.PI * 2); ctx.fill();
  ctx.beginPath(); ctx.arc(hl2.x, hl2.y, 2.2, 0, Math.PI * 2); ctx.fill();
  // Red brake taillights
  if (warned) {
    const tl1 = proj(vp.x - vp.tx * 8.6 - vp.nx * 2.6, vp.y - vp.ty * 8.6 - vp.ny * 2.6, 4.6);
    const tl2 = proj(vp.x - vp.tx * 8.6 + vp.nx * 2.6, vp.y - vp.ty * 8.6 + vp.ny * 2.6, 4.6);
    ctx.fillStyle = "#ef4444";
    ctx.beginPath(); ctx.arc(tl1.x, tl1.y, 2.5, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath(); ctx.arc(tl2.x, tl2.y, 2.5, 0, Math.PI * 2); ctx.fill();
  }
}

function drawRealisticTruck(ctx, proj, hp, t) {
  // Ground shadow
  fillPoly3D(ctx, proj, [
    [hp.x - hp.tx * 13 - hp.nx * 6, hp.y - hp.ty * 13 - hp.ny * 6, 1.9],
    [hp.x + hp.tx * 13 - hp.nx * 6, hp.y + hp.ty * 13 - hp.ny * 6, 1.9],
    [hp.x + hp.tx * 13 + hp.nx * 6, hp.y + hp.ty * 13 + hp.ny * 6, 1.9],
    [hp.x - hp.tx * 13 + hp.nx * 6, hp.y - hp.ty * 13 + hp.ny * 6, 1.9],
  ], "rgba(0,0,0,0.38)");
  // Tarp-covered Indian cargo bed (deep burgundy/blue tarp top + timber slats)
  drawOrientedBox3D(ctx, proj, { x: hp.x - hp.tx * 4.5, y: hp.y - hp.ty * 4.5, tx: hp.tx, ty: hp.ty, nx: hp.nx, ny: hp.ny }, 9, 5.2, 3, 13.5, "#334e68", "#7f1d1d", "#631717", "rgba(255,253,249,0.22)");
  // Burnt-orange truck cab
  drawOrientedBox3D(ctx, proj, { x: hp.x + hp.tx * 7.8, y: hp.y + hp.ty * 7.8, tx: hp.tx, ty: hp.ty, nx: hp.nx, ny: hp.ny }, 3.8, 4.7, 3, 11.2, "#c85a32", "#a04423", "#82351a", "rgba(255,253,249,0.28)");
  // Small red warning triangle placed behind stalled truck
  const tri = proj(hp.x - hp.tx * 18, hp.y - hp.ty * 18, 2.5);
  ctx.fillStyle = "#ef4444";
  ctx.beginPath(); ctx.moveTo(tri.x, tri.y - 6); ctx.lineTo(tri.x + 5, tri.y + 3); ctx.lineTo(tri.x - 5, tri.y + 3); ctx.closePath(); ctx.fill();
  // Flashing amber roof beacon
  if (Math.sin(t * 7) > 0) {
    const bq = proj(hp.x + hp.tx * 7.8, hp.y + hp.ty * 7.8, 13);
    ctx.fillStyle = "rgba(253,224,71,0.55)"; ctx.beginPath(); ctx.arc(bq.x, bq.y, 7, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = "#fde047"; ctx.beginPath(); ctx.arc(bq.x, bq.y, 3, 0, Math.PI * 2); ctx.fill();
  }
}

function renderSimFrame() {
  if (!state.trial) return;
  const sc = state.trial.scenario, fr = state.trial.timeline[state.frameIdx], m = state.trial.metrics;
  const P = getPalette(), dark = isDark();

  $("simClock").textContent = `t = ${fr.t.toFixed(1)} s`;
  $("kpiSpeed").textContent = `${state.trial.vehicle_speed_kmh.toFixed(1)} km/h`;
  $("kpiAdvisory").textContent = fr.warning_active ? `${fr.advisory_speed_kmh.toFixed(1)} km/h` : `${sc.posted_speed_limit_kmh.toFixed(0)} km/h`;
  $("kpiStopDist").textContent = `${fr.stopping_distance_m.toFixed(1)} m`;
  $("kpiHazDist").textContent = fr.warning_active || fr.local_visible ? `${fr.hazard_distance_m.toFixed(1)} m` : "Beyond sight";
  $("kpiMargin").textContent = fr.remaining_margin_m !== null ? `${fr.remaining_margin_m.toFixed(1)} m` : "—";
  $("kpiLeadGain").textContent = `+${m.additional_lead_time_s.toFixed(2)} s`;

  const pill = $("riskPill"); pill.textContent = fr.risk_level; pill.className = "badge";
  if (fr.risk_level === "Caution") pill.classList.add("badge-elevated");
  else if (fr.risk_level === "High risk") pill.classList.add("badge-high");
  else if (fr.risk_level === "Critical") pill.classList.add("badge-critical");
  else pill.classList.add("badge-normal");

  if (fr.warning_active && !state.beepedForTrial && state.playing) { state.beepedForTrial = true; playBeep(); }

  const cv = $("roadCanvas");
  const { ctx, W, H } = setupCanvasHiDPI(cv, 900, 390);
  const proj = makeProjector(W, H);
  const pulse = (fr.t * 0.9) % 1;

  // Atmospheric soft daylight / twilight backdrop
  const bg = ctx.createLinearGradient(0, 0, 0, H);
  if (dark) {
    bg.addColorStop(0, "#0f1714"); bg.addColorStop(0.55, "#16201b"); bg.addColorStop(1, "#0c120f");
  } else {
    bg.addColorStop(0, "#f2ebdc"); bg.addColorStop(0.55, "#e7decb"); bg.addColorStop(1, "#dcd1b8");
  }
  ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);

  // Sculpted diorama ground slab (meadow top + warm limestone rock cutaway)
  drawOrientedBox3D(
    ctx, proj, { x: 0, y: 0, tx: 1, ty: 0, nx: 0, ny: 1 },
    126, 86, -12, 0,
    dark ? "#1b2820" : "#d3dcc7",
    dark ? "#141d18" : "#afa590",
    dark ? "#101713" : "#9c917c"
  );

  // Curved asphalt road (uniform wide 2-lane rural highway)
  const roadHalfW = 14;
  drawCurvedRibbon3D(
    ctx, proj, sc, 0, sc.road_length_m, -roadHalfW - 2.5, roadHalfW + 2.5, 1.2, 1.2,
    dark ? "#2a332e" : "#bfb7a6", dark ? "#19201c" : "#8c8475", 46
  );
  drawCurvedRibbon3D(
    ctx, proj, sc, 0, sc.road_length_m, -roadHalfW, roadHalfW, 1.8, 0.6,
    sc.key === "wet_obstruction" ? (dark ? "#1d282b" : "#2f3a3d") : (dark ? "#2c3430" : "#3a403e"),
    dark ? "#171d1a" : "#272c2a", 46
  );

  // Subtle asphalt grain specks for realism
  ctx.fillStyle = dark ? "rgba(255,255,255,0.035)" : "rgba(255,255,255,0.06)";
  for (let i = 0; i < 90; i++) {
    const p = roadPoint((i * 19) % sc.road_length_m, sc);
    const lat = ((i * 37) % 24) - 12;
    const gq = proj(p.x + p.nx * lat, p.y + p.ny * lat, 1.9);
    ctx.fillRect(gq.x, gq.y, 1.4, 1.4);
  }

  // Crisp road edge lines + amber dashed center divider
  drawCurvedLine3D(ctx, proj, sc, 0, sc.road_length_m, -roadHalfW + 1.4, 2.0, "rgba(255,253,249,0.78)", 1.5, [], 46);
  drawCurvedLine3D(ctx, proj, sc, 0, sc.road_length_m, roadHalfW - 1.4, 2.0, "rgba(255,253,249,0.78)", 1.5, [], 46);
  drawCurvedLine3D(ctx, proj, sc, 0, sc.road_length_m, 0, 2.0, "rgba(233,168,76,0.92)", 1.8, [9, 8], 46);

  // Outer-curve mountain W-beam guardrail posts + yellow/black chevron boards!
  if (sc.has_blind_curve) {
    for (let st = sc.road_length_m * 0.25; st <= sc.road_length_m * 0.75; st += 16) {
      const p = roadPoint(st, sc);
      const gx = p.x + p.nx * -(roadHalfW + 3), gy = p.y + p.ny * -(roadHalfW + 3);
      const gb = proj(gx, gy, 1.2), gt = proj(gx, gy, 5.5);
      ctx.strokeStyle = dark ? "#94a3b8" : "#64748b"; ctx.lineWidth = 1.6;
      ctx.beginPath(); ctx.moveTo(gb.x, gb.y); ctx.lineTo(gt.x, gt.y); ctx.stroke();
      // Yellow/black chevron warning marker on outer bend
      if (Math.round(st / 16) % 2 === 0) {
        ctx.fillStyle = "#e9a84c"; ctx.fillRect(gt.x - 4, gt.y - 4, 8, 5);
        ctx.fillStyle = "#1c211e"; ctx.fillRect(gt.x - 1, gt.y - 4, 2.5, 5);
      }
    }
    drawCurvedLine3D(ctx, proj, sc, sc.road_length_m * 0.25, sc.road_length_m * 0.75, -(roadHalfW + 3), 4.6, dark ? "#cbd5e1" : "#e2e8f0", 2.0, [], 26);
  }

  // Painted zebra crossing for village pedestrian scenario
  if (sc.key === "village_pedestrian") {
    const zp = roadPoint(sc.hazard_station_m, sc);
    for (let w = -roadHalfW + 3; w <= roadHalfW - 4; w += 4.6) {
      drawOrientedBox3D(ctx, proj, { x: zp.x + zp.nx * w, y: zp.y + zp.ny * w, tx: zp.tx, ty: zp.ty, nx: zp.nx, ny: zp.ny }, 4.5, 1.2, 1.9, 2.1, "rgba(255,253,249,0.88)", "rgba(255,253,249,0.88)", "rgba(255,253,249,0.88)");
    }
  }

  // Realistic sculpted hill INSIDE the U-curve blocking direct sightline!
  if (sc.has_blind_curve) {
    drawRealisticHill(ctx, proj, 0, 14, dark);
  } else {
    // Scenic rural trees along both sides of the gentle bend
    [[-95, -8], [-52, -40], [32, -42], [90, -10], [-70, 56], [64, 58]].forEach(([tx, ty]) => drawRealisticTree(ctx, proj, tx, ty, 0.9, dark));
  }

  // Local visibility headlight cone + Stopping distance ribbon
  const visEnd = Math.min(sc.road_length_m, fr.station_m + sc.local_visibility_m);
  drawCurvedRibbon3D(ctx, proj, sc, fr.station_m + 5, visEnd, 1.5, 11.5, 2.1, 0, "rgba(82,183,136,0.30)", "transparent", 16);
  const stopEnd = Math.min(sc.road_length_m, fr.station_m + fr.stopping_distance_m);
  const safeMargin = fr.remaining_margin_m === null || fr.remaining_margin_m >= 0;
  drawCurvedRibbon3D(ctx, proj, sc, fr.station_m + 4, stopEnd, 10.5, 13.2, 2.3, 0, safeMargin ? "rgba(233,168,76,0.92)" : "rgba(185,28,28,0.95)", "transparent", 18);

  // Hazard 3D models
  const hp = roadPoint(sc.hazard_station_m, sc);
  if (sc.key === "blind_curve_truck") {
    drawRealisticTruck(ctx, proj, { x: hp.x + hp.nx * 5, y: hp.y + hp.ny * 5, tx: hp.tx, ty: hp.ty, nx: hp.nx, ny: hp.ny }, fr.t);
  } else if (sc.key === "village_pedestrian") {
    const cross = Math.min(1, Math.max(0, (fr.t - 0.5) / 8.5));
    const lat = -roadHalfW + 1 + cross * (roadHalfW * 1.85);
    const px = hp.x + hp.nx * lat, py = hp.y + hp.ny * lat;
    const stride = Math.sin(fr.t * 9) * 1.8;
    const bob = Math.abs(Math.sin(fr.t * 9)) * 0.9;
    const ps = proj(px, py, 2.1);
    ctx.fillStyle = "rgba(0,0,0,0.36)"; ctx.beginPath(); ctx.ellipse(ps.x, ps.y, 4.5, 2.2, 0, 0, Math.PI * 2); ctx.fill();
    drawBox3D(ctx, proj, px - 1, py - 1.2 + stride * 0.3, 2, px + 1, py + 1.2 + stride * 0.3, 7, "#1f2937", "#111827", "#111827");
    drawBox3D(ctx, proj, px - 1.8, py - 1.8, 7 + bob, px + 1.8, py + 1.8, 13 + bob, "#c85a32", "#9a3412", "#7c2d12");
    const hq = proj(px, py, 16 + bob);
    ctx.fillStyle = "#f2c9a5"; ctx.beginPath(); ctx.arc(hq.x, hq.y, 3.6 * hq.s, 0, Math.PI * 2); ctx.fill();
  } else if (sc.key === "animal_highway") {
    const cross = Math.min(1, Math.max(0, (fr.t - 0.4) / 9.5));
    const lat = -roadHalfW - 2 + cross * (roadHalfW * 1.9);
    const cx = hp.x + hp.nx * lat, cy = hp.y + hp.ny * lat;
    const bob = Math.abs(Math.sin(fr.t * 6)) * 0.7;
    drawBox3D(ctx, proj, cx - 3.8, cy - 5.5, 4.5 + bob, cx + 3.8, cy + 5.5, 11 + bob, "#f5f0e6", "#d6cfc0", "#bdb5a5");
    drawBox3D(ctx, proj, cx - 2.4, cy - 2, 11 + bob, cx + 2.4, cy + 3, 11.6 + bob, "#3b352c", "#2d2821", "#2d2821");
    drawBox3D(ctx, proj, cx - 2.2, cy + 5.2, 7.5 + bob, cx + 2.2, cy + 9.2, 12.2 + bob, "#e6dec8", "#c5bba6", "#afa48e");
  } else if (sc.key === "wet_obstruction") {
    const pud = proj(hp.x + hp.nx * 5, hp.y + hp.ny * 5, 2.0);
    ctx.strokeStyle = "rgba(125,211,252,0.52)"; ctx.lineWidth = 1.6;
    ctx.beginPath(); ctx.ellipse(pud.x, pud.y, (12 + pulse * 14) * pud.s, (5 + pulse * 6) * pud.s, 0, 0, Math.PI * 2); ctx.stroke();
    drawBox3D(ctx, proj, hp.x - 4, hp.y - 3, 2, hp.x + 2, hp.y + 4, 8, "#78716c", "#57534e", "#44403c");
    drawBox3D(ctx, proj, hp.x + 1, hp.y + 2, 2, hp.x + 7, hp.y + 9, 10, "#a8a29e", "#78716c", "#57534e");
  }

  // Realistic 3D Approaching Vehicle
  const vp = roadPoint(fr.station_m, sc);
  drawRealisticVehicle(ctx, proj, { x: vp.x + vp.nx * 6, y: vp.y + vp.ny * 6, tx: vp.tx, ty: vp.ty, nx: vp.nx, ny: vp.ny }, fr.warning_active);

  // Roadside Phase-1 VMS Amber LED Board
  const sp = roadPoint(sc.has_blind_curve ? sc.road_length_m * 0.16 : sc.road_length_m * 0.25, sc);
  const sx = sp.x + sp.nx * -(roadHalfW + 8), sy = sp.y + sp.ny * -(roadHalfW + 8);
  drawBox3D(ctx, proj, sx - 1.2, sy - 1.2, 0, sx + 1.2, sy + 1.2, 18, "#4b5550", "#374151", "#1f2937");
  const sf = proj(sx, sy, 23);
  ctx.fillStyle = fr.warning_active ? "#e9a84c" : "#1f2937";
  drawRoundedRect(ctx, sf.x - 26, sf.y - 11, 52, 21, 3); ctx.fill();
  ctx.strokeStyle = fr.warning_active ? "#c67a15" : "#64748b"; ctx.lineWidth = 1.6; ctx.stroke();
  ctx.fillStyle = fr.warning_active ? "#1c211e" : "#fde68a"; ctx.font = "bold 8.5px JetBrains Mono, Consolas"; ctx.textAlign = "center";
  ctx.fillText(fr.warning_active ? `SLOW ${Math.round(fr.advisory_speed_kmh)}` : "VMS READY", sf.x, sf.y + 3);
  ctx.textAlign = "left";

  // Telecom Solar Masts & 3D Wireless Signal Arcs
  const srcPt = roadPoint(sc.source_station_m, sc);
  const srcX = srcPt.x + srcPt.nx * -(roadHalfW + 10), srcY = srcPt.y + srcPt.ny * -(roadHalfW + 10);
  const relPt = roadPoint(sc.road_length_m * 0.5, sc);
  const relX = relPt.x + relPt.nx * -(roadHalfW + 11), relY = relPt.y + relPt.ny * -(roadHalfW + 11);

  const commActive = state.trial.mode !== "local" && fr.t >= sc.hazard_detection_time_s;
  const srcPos = [srcX, srcY, 36];
  const relPos = [relX, relY, 36];
  const vehPos = [vp.x + vp.nx * 6, vp.y + vp.ny * 6, 12];

  if (commActive) {
    const directWin = m.delivery_route === "direct";
    const relayWin = m.delivery_route === "relay";
    draw3DArc(ctx, proj, srcPos, vehPos, 54, directWin ? P.emerald : "rgba(198,122,21,0.48)", !directWin, directWin ? pulse : null);
    if (state.trial.mode === "cooperative") {
      draw3DArc(ctx, proj, srcPos, relPos, 30, relayWin ? P.emerald : "rgba(200,90,50,0.48)", !relayWin, relayWin && pulse < 0.5 ? pulse * 2 : null);
      draw3DArc(ctx, proj, relPos, vehPos, 32, relayWin ? P.emerald : "rgba(200,90,50,0.48)", !relayWin, relayWin && pulse >= 0.5 ? (pulse - 0.5) * 2 : null);
    }
  }

  drawSolarMast(ctx, proj, srcX, srcY, P.emerald, "Source Node", "Cam + LoRa TX", pulse, commActive);
  drawSolarMast(ctx, proj, relX, relY, state.trial.mode === "cooperative" ? P.orange : P.muted, "Helper Relay", state.trial.mode === "cooperative" ? "Apex Mesh Node" : "Disabled", (pulse + 0.5) % 1, commActive && state.trial.mode === "cooperative");

  // Falling rain streaks for wet obstruction scenario
  if (sc.key === "wet_obstruction") {
    ctx.strokeStyle = dark ? "rgba(125,211,252,0.32)" : "rgba(56,110,145,0.28)";
    ctx.lineWidth = 1.2;
    for (let i = 0; i < 48; i++) {
      const rx = ((i * 73 + fr.t * 190) % W);
      const ry = ((i * 41 + fr.t * 420) % H);
      ctx.beginPath(); ctx.moveTo(rx, ry); ctx.lineTo(rx - 6, ry + 18); ctx.stroke();
    }
  }

  // Distance markers along road
  ctx.fillStyle = P.muted; ctx.font = "9.5px JetBrains Mono, Consolas"; ctx.textAlign = "center";
  [0, 80, 160, 240, sc.road_length_m].forEach((d) => {
    const dp = roadPoint(d, sc);
    const dq = proj(dp.x + dp.nx * (roadHalfW + 10), dp.y + dp.ny * (roadHalfW + 10), 0);
    ctx.fillText(`${Math.round(d)}m`, dq.x, dq.y + 4);
  });

  // Compact top-left status badge
  ctx.textAlign = "left";
  ctx.fillStyle = dark ? "rgba(22,30,26,0.88)" : "rgba(255,253,249,0.92)";
  drawRoundedRect(ctx, 14, 14, 240, 26, 7); ctx.fill();
  ctx.strokeStyle = dark ? "#394a40" : "#d3c7ac"; ctx.lineWidth = 1; ctx.stroke();
  ctx.fillStyle = P.text; ctx.font = "bold 10px JetBrains Mono, Consolas";
  ctx.fillText(`3D GHAT CORRIDOR · ${safeMargin ? "SAFE" : "BREACH"} (${fr.stopping_distance_m.toFixed(0)}m)`, 24, 30);
}

function renderTopology() {
  if (!state.trial) return;
  const P = getPalette(), dark = isDark();
  const cv = $("topologyCanvas");
  const { ctx, W, H } = setupCanvasHiDPI(cv, 960, 210);
  const m = state.trial.metrics, ch = state.trial.channel;
  const isCoop = state.trial.mode === "cooperative";
  const isLocal = state.trial.mode === "local";
  const directWin = m.delivery_route === "direct";
  const relayWin = m.delivery_route === "relay";
  const ph = state.topoPhase;

  $("topoRouteBadge").textContent = m.delivered ? `Active Route: ${m.delivery_route.toUpperCase()} · ${m.latency_ms} ms` : "Active Route: Local Only";

  // Crisp subtle background
  const bg = ctx.createLinearGradient(0, 0, 0, H);
  if (dark) { bg.addColorStop(0, "#141d19"); bg.addColorStop(1, "#19241e"); }
  else { bg.addColorStop(0, "#faf6ee"); bg.addColorStop(1, "#f2ece1"); }
  ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
  ctx.strokeStyle = P.grid; ctx.lineWidth = 1;
  for (let gx = 40; gx < W; gx += 48) { ctx.beginPath(); ctx.moveTo(gx, 0); ctx.lineTo(gx, H); ctx.stroke(); }

  const src = { x: 150, y: 128, label: "Source Node", sub: "YOLOv8 + 31B TX", color: P.emerald };
  const rel = { x: 480, y: 58, label: "Helper Relay", sub: isCoop ? `Hop PDR ${(ch.relay_hop_pdr * 100).toFixed(0)}%` : "Disabled", color: isCoop ? P.orange : P.muted };
  const dst = { x: 810, y: 128, label: "Receiver Vehicle", sub: "TTL Filter + Advisory", color: P.forest };

  // Helper to draw moving 31B packet capsule along a line
  const drawPacketCapsule = (x0, y0, x1, y1, t, tag, color, dropped = false) => {
    const px = x0 + (x1 - x0) * t;
    const py = y0 + (y1 - y0) * t;
    ctx.globalAlpha = dropped && t > 0.5 ? Math.max(0, 1 - (t - 0.5) * 2.5) : 1;
    ctx.fillStyle = dropped && t > 0.55 ? P.burgundy : color;
    drawRoundedRect(ctx, px - 22, py - 10, 44, 20, 10); ctx.fill();
    ctx.strokeStyle = "#fffdf9"; ctx.lineWidth = 1.4; ctx.stroke();
    ctx.fillStyle = "#fffdf9"; ctx.font = "bold 9.5px JetBrains Mono, Consolas"; ctx.textAlign = "center";
    ctx.fillText(dropped && t > 0.55 ? "LOST" : tag, px, py + 3.5);
    ctx.globalAlpha = 1; ctx.textAlign = "left";
  };

  // Direct link line
  ctx.strokeStyle = isLocal ? P.muted : (directWin ? P.emerald : "rgba(198,122,21,0.55)");
  ctx.lineWidth = directWin ? 3.5 : 2;
  ctx.setLineDash(directWin ? [] : [7, 6]);
  ctx.beginPath(); ctx.moveTo(src.x + 26, src.y); ctx.lineTo(dst.x - 26, dst.y); ctx.stroke(); ctx.setLineDash([]);

  // Direct link pill
  ctx.fillStyle = dark ? "#1c2520" : "#fffdf9";
  drawRoundedRect(ctx, 392, 146, 176, 22, 11); ctx.fill();
  ctx.strokeStyle = directWin ? P.emerald : (isLocal ? P.muted : P.amber); ctx.lineWidth = 1.1; ctx.stroke();
  ctx.fillStyle = directWin ? P.emerald : P.text; ctx.font = "bold 10px JetBrains Mono, Consolas"; ctx.textAlign = "center";
  ctx.fillText(isLocal ? "NO WIRELESS LINK" : `DIRECT · PDR ${(ch.direct_pdr * 100).toFixed(0)}%${directWin ? " ✓" : ""}`, 480, 160);
  ctx.textAlign = "left";

  // Relay links (curved)
  if (!isLocal) {
    ctx.strokeStyle = relayWin ? P.emerald : (isCoop ? "rgba(200,90,50,0.55)" : "rgba(148,163,184,0.35)");
    ctx.lineWidth = relayWin ? 3.5 : 2;
    ctx.setLineDash(relayWin ? [] : [6, 6]);
    ctx.beginPath(); ctx.moveTo(src.x + 20, src.y - 12); ctx.lineTo(rel.x - 26, rel.y + 6); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(rel.x + 26, rel.y + 6); ctx.lineTo(dst.x - 20, dst.y - 12); ctx.stroke();
    ctx.setLineDash([]);

    // Animated packets!
    drawPacketCapsule(src.x + 26, src.y, dst.x - 26, dst.y, ph, "31B H0", P.emerald, !directWin && ch.direct_pdr < 0.99);
    if (isCoop) {
      if (ph < 0.5) drawPacketCapsule(src.x + 20, src.y - 12, rel.x - 26, rel.y + 6, ph * 2, "31B H0", P.orange, false);
      else drawPacketCapsule(rel.x + 26, rel.y + 6, dst.x - 20, dst.y - 12, (ph - 0.5) * 2, "31B H1", relayWin ? P.emerald : P.orange, !relayWin);
    }
  }

  // Draw crisp nodes with subtle RF pulse halos
  [src, rel, dst].forEach((n, idx) => {
    const active = !isLocal && (idx !== 1 || isCoop);
    if (active) {
      const r = 24 + ((ph + idx * 0.33) % 1) * 18;
      ctx.strokeStyle = n.color; ctx.globalAlpha = Math.max(0, 0.38 * (1 - ((ph + idx * 0.33) % 1))); ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(n.x, n.y, r, 0, Math.PI * 2); ctx.stroke(); ctx.globalAlpha = 1;
    }
    ctx.fillStyle = dark ? "#1c2520" : "#fffdf9";
    ctx.beginPath(); ctx.arc(n.x, n.y, 22, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = n.color; ctx.lineWidth = 3.2; ctx.stroke();
    ctx.fillStyle = n.color; ctx.font = "bold 12px JetBrains Mono, Consolas"; ctx.textAlign = "center";
    ctx.fillText(idx === 0 ? "TX" : idx === 1 ? "RL" : "RX", n.x, n.y + 4);

    ctx.fillStyle = P.text; ctx.font = "bold 12.5px Inter, Segoe UI";
    ctx.fillText(n.label, n.x, n.y + 40);
    ctx.fillStyle = P.muted; ctx.font = "10.5px JetBrains Mono, Consolas";
    ctx.fillText(n.sub, n.x, n.y + 55);
  });
  ctx.textAlign = "left";
}

async function loadSemanticComparison() {
  const data = await (await fetch(`/api/semantic/compare?scenario=${encodeURIComponent($("selScenario").value || "blind_curve_truck")}`)).json();
  const rows = [
    ["Binary Semantic Packet", data.binary_semantic.bytes, "—", "1.0×"],
    ["JSON Hazard Message", data.json_semantic.bytes, `${data.json_semantic.reduction_pct.toFixed(1)}%`, `${data.json_semantic.compression_ratio}×`],
    [`JPEG Frame (${data.jpeg_source})`, data.jpeg_image.bytes, `${data.jpeg_image.reduction_pct.toFixed(2)}%`, `${data.jpeg_image.compression_ratio}×`],
    [`Raw RGB (${data.image_resolution})`, data.raw_rgb_image.bytes, `${data.raw_rgb_image.reduction_pct.toFixed(4)}%`, `${data.raw_rgb_image.compression_ratio.toLocaleString()}×`],
  ];
  $("payloadCompareBody").innerHTML = rows.map((r) => `<tr><td>${r[0]}</td><td class="num">${Number(r[1]).toLocaleString()} B</td><td class="num">${r[2]}</td><td class="num">${r[3]}</td></tr>`).join("");
}

async function calcAirtime() {
  const d = await (await fetch("/api/lora/airtime", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ payload_bytes: state.meta ? state.meta.packet_size_bytes : 31, spreading_factor: Number($("selSf").value), bandwidth_hz: Number($("selBw").value), coding_rate: Number($("selCr").value) }),
  })).json();
  $("toaResultGrid").innerHTML = `
    <div class="kpi-card accent-emerald"><div class="kpi-label">TIME ON AIR</div><div class="kpi-value">${d.time_on_air_ms} ms</div></div>
    <div class="kpi-card accent-forest"><div class="kpi-label">EFFECTIVE RATE</div><div class="kpi-value">${d.effective_bitrate_bps} bps</div></div>
    <div class="kpi-card accent-amber"><div class="kpi-label">SYMBOL DUR.</div><div class="kpi-value">${d.symbol_duration_ms} ms</div></div>`;
}

function stopPercAuto() {
  if (state.percAutoTimer) {
    clearInterval(state.percAutoTimer);
    state.percAutoTimer = null;
  }
  const btn = $("btnPercAuto");
  if (btn) btn.textContent = "▶ Auto-Run";
}

function togglePercAuto() {
  if (state.percAutoTimer) {
    stopPercAuto();
    return;
  }
  $("btnPercAuto").textContent = "⏸ Stop Auto";
  stepPerception(false);
  state.percAutoTimer = setInterval(() => {
    stepPerception(false);
  }, 1600);
}

async function ensureDatasetList() {
  if (state.datasetImages.length) return state.datasetImages;
  try {
    const res = await fetch("/api/perception/dataset");
    if (res.ok) {
      const data = await res.json();
      state.datasetImages = data.images || [];
    }
  } catch (_) {}
  return state.datasetImages;
}

async function stepPerception(reset) {
  if (reset) {
    state.percFrameIdx = 0;
    state.percHistory = [];
    state.datasetIdx = 0;
    state.uploadedImg = null;
  }
  const files = await ensureDatasetList();
  if (files.length > 0) {
    const fname = files[state.datasetIdx % files.length];
    const d = await (await fetch(`/api/perception/dataset/${encodeURIComponent(fname)}?frame_index=${state.percFrameIdx}`, { method: "POST" })).json();
    const imgUrl = d.image_url || `/api/perception/dataset/${encodeURIComponent(fname)}`;
    const img = new Image();
    const loadedPromise = new Promise((resolve) => { img.onload = resolve; img.onerror = resolve; });
    img.src = imgUrl;
    await loadedPromise;
    state.uploadedImg = img.naturalWidth > 0 ? img : null;
    state.datasetIdx = (state.datasetIdx + 1) % files.length;
    state.percFrameIdx += 1;
    const main = d.detections[0];
    if (main) { state.percHistory.push(main.confidence >= 0.55 ? "hit" : "low"); if (state.percHistory.length > 4) state.percHistory.shift(); }
    renderPerception(d);
    return;
  }
  // Fallback when datasets/ folder has no images
  const d = await (await fetch("/api/perception/step", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ scenario: $("selScenario").value || "blind_curve_truck", frame_index: state.percFrameIdx, reset }),
  })).json();
  state.percFrameIdx += 1;
  const main = d.detections[0];
  if (main) { state.percHistory.push(main.confidence >= 0.55 ? "hit" : "low"); if (state.percHistory.length > 4) state.percHistory.shift(); }
  renderPerception(d);
}

async function uploadPerceptionImage(ev) {
  const file = ev.target.files[0]; if (!file) return;
  const objUrl = URL.createObjectURL(file);
  const img = new Image();
  img.onload = () => { state.uploadedImg = img; };
  img.src = objUrl;
  const d = await (await fetch("/api/perception/upload", { method: "POST", headers: { "Content-Type": file.type || "application/octet-stream" }, body: await file.arrayBuffer() })).json();
  renderPerception(d);
}

function renderPerception(d) {
  const P = getPalette();
  $("perceptionModeBadge").textContent = d.source_mode === "yolo_local" ? "Live YOLO Inference" : "Synthetic Fallback";
  $("perceptionNote").textContent = `${d.note} (Frame #${d.frame_index}, device: ${d.device})`;
  $("windowDots").innerHTML = [0, 1, 2, 3].map((i) => {
    const val = state.percHistory[i];
    return `<span class="${val === "hit" ? "wdot wdot-hit" : val === "low" ? "wdot wdot-warn" : "wdot"}">${val === "hit" ? "✓" : val === "low" ? "!" : "·"}</span>`;
  }).join("");
  $("percTableBody").innerHTML = d.detections.length
    ? d.detections.map((item) => {
        const bCls = item.verification_state === "confirmed" ? "badge-critical" : item.verification_state === "uncertain" ? "badge-elevated" : "badge-neutral";
        return `<tr><td class="mono">#${item.track_id}</td><td>${item.label}</td><td class="num">${(item.confidence * 100).toFixed(1)}%</td><td>${item.in_roi ? "In ROI" : "Outside"}</td><td><span class="badge ${bCls}">${item.verification_state}</span></td></tr>`;
      }).join("")
    : `<tr><td colspan="5" class="muted">No relevant road hazards detected in this frame.</td></tr>`;
  $("percHexBox").textContent = d.encoded_packet ? `${d.encoded_packet.size_bytes} bytes:\n${d.encoded_packet.hex}` : "Awaiting 3-of-4 temporal confirmation (or precautionary trigger)…";

  const cv = $("perceptionCanvas"), ctx = cv.getContext("2d");
  ctx.fillStyle = P.bg; ctx.fillRect(0, 0, cv.width, cv.height);
  let sx = 1, sy = 1;
  if (d.source_mode === "yolo_local" && state.uploadedImg && state.uploadedImg.complete && state.uploadedImg.naturalWidth > 0) {
    ctx.drawImage(state.uploadedImg, 0, 0, cv.width, cv.height);
    sx = cv.width / (d.image_width || cv.width);
    sy = cv.height / (d.image_height || cv.height);
  } else {
    ctx.fillStyle = P.road; ctx.beginPath(); ctx.moveTo(310, 180); ctx.lineTo(570, 180); ctx.lineTo(860, 500); ctx.lineTo(20, 500); ctx.closePath(); ctx.fill();
    ctx.setLineDash([12, 12]); ctx.strokeStyle = P.lane; ctx.lineWidth = 3; ctx.beginPath(); ctx.moveTo(440, 185); ctx.lineTo(440, 500); ctx.stroke(); ctx.setLineDash([]);
  }
  ctx.strokeStyle = P.emerald; ctx.setLineDash([8, 6]); ctx.lineWidth = 2; ctx.strokeRect(cv.width * 0.12, cv.height * 0.35, cv.width * 0.76, cv.height * 0.61); ctx.setLineDash([]);
  ctx.fillStyle = P.emerald; ctx.font = "bold 12px Inter, Segoe UI"; ctx.fillText("CONFIGURED ROAD ROI", cv.width * 0.13, cv.height * 0.33);
  d.detections.forEach((item) => {
    const [rawX1, rawY1, rawX2, rawY2] = item.bbox;
    const x1 = rawX1 * sx, y1 = rawY1 * sy, x2 = rawX2 * sx, y2 = rawY2 * sy;
    const c = item.verification_state === "confirmed" ? P.burgundy : item.verification_state === "uncertain" ? P.amber : P.muted;
    ctx.strokeStyle = c; ctx.lineWidth = 3; ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
    ctx.fillStyle = c; ctx.fillRect(x1, Math.max(0, y1 - 24), Math.min(300, Math.max(150, x2 - x1 + 40)), 22);
    ctx.fillStyle = "#fffdf9"; ctx.font = "bold 11.5px Inter, Segoe UI";
    ctx.fillText(`#${item.track_id} ${item.label} ${(item.confidence * 100).toFixed(0)}% [${item.verification_state}]`, x1 + 6, Math.max(15, y1 - 9));
  });
}

async function loadBenchmarks() {
  const res = await fetch("/api/benchmarks/summary");
  if (!res.ok) { $("evalTrialsBadge").textContent = "Run benchmarks script first"; return; }
  const b = await res.json();
  $("evalTrialsBadge").textContent = `n = ${b.config.total_trials.toLocaleString()} Trials`;
  $("evalNote").textContent = b.note;
  const sevCoop = b.by_channel_mode.find((r) => r.channel === "severe" && r.mode === "cooperative");
  const sevDir = b.by_channel_mode.find((r) => r.channel === "severe" && r.mode === "direct");
  const obsCoop = b.by_channel_mode.find((r) => r.channel === "obstructed" && r.mode === "cooperative");
  $("evalHeadlineKpis").innerHTML = `
    <div class="kpi-card accent-forest"><div class="kpi-label">TOTAL TRIALS</div><div class="kpi-value">${b.config.total_trials.toLocaleString()}</div><div class="kpi-note">Deterministic Monte Carlo</div></div>
    <div class="kpi-card accent-emerald"><div class="kpi-label">SEVERE (COOP)</div><div class="kpi-value">${(sevCoop.pdr * 100).toFixed(1)}%</div><div class="kpi-note">Helper-assisted delivery</div></div>
    <div class="kpi-card accent-orange"><div class="kpi-label">SEVERE (DIRECT)</div><div class="kpi-value">${(sevDir.pdr * 100).toFixed(1)}%</div><div class="kpi-note">Direct-link baseline</div></div>
    <div class="kpi-card accent-amber"><div class="kpi-label">LEAD-TIME GAIN</div><div class="kpi-value">+${obsCoop.mean_additional_lead_time_s.toFixed(2)} s</div><div class="kpi-note">Obstructed channel avg.</div></div>
  `;
  $("evalTableBody").innerHTML = b.by_channel_mode.map((r) => `
    <tr>
      <td>${r.channel}</td><td><strong>${r.mode}</strong></td>
      <td class="num">${r.mode === "local" ? "—" : (r.pdr * 100).toFixed(1) + "%"}</td>
      <td class="num">${(r.warned_before_local_rate * 100).toFixed(1)}%</td>
      <td class="num">${r.mean_warning_distance_m.toFixed(1)}</td>
      <td class="num">+${r.mean_additional_lead_time_s.toFixed(2)}</td>
      <td class="num">${r.mean_latency_ms !== null ? r.mean_latency_ms.toFixed(0) : "—"}</td>
      <td class="num">${r.mean_transmissions.toFixed(2)}</td>
    </tr>
  `).join("");
}

init();
