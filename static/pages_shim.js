/* Client-side static API adapter for GitHub Pages (zero backend required) */
(function () {
  const realFetch = window.fetch.bind(window);
  let metaCache = null;
  let semCache = null;
  let percCache = null;

  function makeRng(seed) {
    let s = (Math.abs(Number(seed) || 42) + 1) >>> 0;
    return () => {
      s = (1664525 * s + 1013904223) >>> 0;
      return s / 4294967296;
    };
  }

  function calcToa(pl, sf, bw, cr) {
    const tSym = (Math.pow(2, sf) / bw) * 1000.0;
    const de = tSym >= 16.0 ? 1 : 0;
    const tPre = (8 + 4.25) * tSym;
    const num = 8 * pl - 4 * sf + 28 + 16;
    const den = 4 * (sf - 2 * de);
    const symNb = 8 + Math.max(Math.ceil(num / den) * (cr + 4), 0);
    const tPay = symNb * tSym;
    const toa = tPre + tPay;
    return {
      payload_bytes: pl,
      spreading_factor: sf,
      bandwidth_hz: bw,
      coding_rate_denom: cr + 4,
      symbol_duration_ms: Number(tSym.toFixed(3)),
      time_on_air_ms: Number(toa.toFixed(3)),
      effective_bitrate_bps: Number(((pl * 8) / (toa / 1000)).toFixed(2)),
    };
  }

  function stopDist(vMps, tR, mu) {
    const dR = vMps * tR;
    const dB = (vMps * vMps) / (2 * Math.max(0.05, mu) * 9.81);
    return { dR, dB, total: dR + dB };
  }

  function advSpeed(dAvail, tR, mu, maxMps) {
    if (dAvail <= 0) return 0;
    const a = 1 / (2 * Math.max(0.05, mu) * 9.81);
    const disc = tR * tR + 4 * a * dAvail;
    return Math.max(0, Math.min((-tR + Math.sqrt(Math.max(0, disc))) / (2 * a), maxMps));
  }

  function evalAdvisory(speedKmh, hazDist, hasWarn, mu, tR, limitKmh, profileKey) {
    const prof = (metaCache && metaCache.vehicle_profiles && metaCache.vehicle_profiles[profileKey]) || { reaction_time_s: 1.5, friction_multiplier: 1.0, buffer_m: 8.0 };
    const effTr = tR || prof.reaction_time_s;
    const effMu = Math.max(0.12, mu * prof.friction_multiplier);
    const buf = prof.buffer_m;
    const vMps = Math.max(0, speedKmh / 3.6);
    const sd = stopDist(vMps, effTr, effMu).total;
    if (!hasWarn || hazDist === null) {
      return { advisory_speed_kmh: Math.min(speedKmh, limitKmh), stopping_distance_m: Number(sd.toFixed(2)), remaining_margin_m: null, risk_level: "No valid warning" };
    }
    const advKmh = advSpeed(Math.max(0, hazDist - buf), effTr, effMu, limitKmh / 3.6) * 3.6;
    const margin = hazDist - sd - buf;
    const risk = margin < 0 ? "Critical" : (margin < 20 || speedKmh > advKmh + 10 ? "High risk" : "Caution");
    return { advisory_speed_kmh: Number(advKmh.toFixed(2)), stopping_distance_m: Number(sd.toFixed(2)), remaining_margin_m: Number(margin.toFixed(2)), risk_level: risk };
  }

  function runSim(req) {
    const sc = metaCache.scenarios.find((s) => s.key === req.scenario) || metaCache.scenarios[0];
    const baseCh = metaCache.channels[req.channel] || metaCache.channels.obstructed;
    const ch = {
      name: req.channel || "obstructed",
      direct_pdr: req.direct_pdr ?? baseCh.direct_pdr,
      relay_hop_pdr: req.relay_pdr ?? baseCh.relay_hop_pdr,
      base_latency_ms: baseCh.base_latency_ms || 140,
    };
    const speedKmh = req.vehicle_speed_kmh ?? sc.vehicle_speed_kmh;
    const vMps = Math.max(0.5, speedKmh / 3.6);
    const localDist = sc.local_visibility_m;
    const localTime = Math.max(0, (sc.hazard_station_m - localDist) / vMps);
    const reachTime = Math.max(0, sc.hazard_station_m / vMps);
    const rng = makeRng(req.seed || 42);
    const toaMs = calcToa(31, 9, 125000, 1).time_on_air_ms;
    const hex = (semCache && semCache[sc.key] && semCache[sc.key].binary_semantic.hex) || "01 00 00 00 01 01 00 01 01 43 70 00 00 03 02 24 B8 3F F4 00 00 00 00 00 00 36 B0 00 00 3F 09";

    const logs = [];
    let delivered = false, route = null, firstRx = null, txCount = 0;
    const t0 = sc.hazard_detection_time_s;
    if (req.mode !== "local") {
      logs.push({ timestamp_s: t0, event_type: "packet_generated", route: "local", detail: `Source encoded 31B semantic packet (ToA=${toaMs.toFixed(1)}ms)` });
      for (let r = 0; r < 5; r++) {
        const txT = t0 + r * 0.8;
        if (txT > reachTime) break;
        txCount++;
        const dLat = (ch.base_latency_ms + toaMs + (rng() - 0.5) * 60) / 1000;
        logs.push({ timestamp_s: Number(txT.toFixed(2)), event_type: "direct_tx", route: "source->receiver", detail: `Round ${r + 1}: Direct broadcast (31B)` });
        if (rng() < ch.direct_pdr) {
          const rx = txT + dLat;
          if (!delivered) { delivered = true; route = "direct"; firstRx = rx; }
          logs.push({ timestamp_s: Number(rx.toFixed(2)), event_type: "receiver_rx", route: "source->receiver", detail: `Decoded via DIRECT (${Math.round((rx - t0) * 1000)} ms)` });
        } else {
          logs.push({ timestamp_s: Number((txT + dLat).toFixed(2)), event_type: "direct_loss", route: "source->receiver", detail: `Direct packet lost (PDR=${ch.direct_pdr.toFixed(2)})` });
        }
        if (req.mode === "cooperative") {
          const h1 = (ch.base_latency_ms + toaMs + (rng() - 0.5) * 60) / 1000;
          if (rng() < ch.relay_hop_pdr) {
            const hRx = txT + h1;
            txCount++;
            logs.push({ timestamp_s: Number(hRx.toFixed(2)), event_type: "helper_rx", route: "source->helper", detail: "Helper relay received packet; forwarding (hop=1)" });
            const h2 = (ch.base_latency_ms + toaMs + (rng() - 0.5) * 60) / 1000;
            if (rng() < ch.relay_hop_pdr) {
              const rx = hRx + 0.045 + h2;
              if (!delivered || rx < firstRx) { delivered = true; route = "relay"; firstRx = rx; }
              logs.push({ timestamp_s: Number(rx.toFixed(2)), event_type: "receiver_rx", route: "helper->receiver", detail: `Decoded via RELAY (${Math.round((rx - t0) * 1000)} ms)` });
            } else {
              logs.push({ timestamp_s: Number((hRx + h2).toFixed(2)), event_type: "helper_loss", route: "helper->receiver", detail: "Relay->Receiver link dropped" });
            }
          } else {
            logs.push({ timestamp_s: Number((txT + h1).toFixed(2)), event_type: "helper_loss", route: "source->helper", detail: "Source->Relay link dropped" });
          }
        }
        if (delivered) break;
      }
    }

    const warnBefore = delivered && firstRx < localTime;
    const firstWarnT = warnBefore ? firstRx : localTime;
    const firstWarnDist = Math.max(0, sc.hazard_station_m - vMps * firstWarnT);
    const timeline = [];
    for (let t = 0; t <= reachTime + 1.5; t += 0.1) {
      const st = Math.min(sc.road_length_m, vMps * t);
      const dHaz = Math.max(0, sc.hazard_station_m - st);
      const passed = st > sc.hazard_station_m;
      const hasWarn = !passed && t >= firstWarnT;
      const adv = evalAdvisory(speedKmh, hasWarn ? dHaz : null, hasWarn, sc.road_friction_mu, req.reaction_time_s, sc.posted_speed_limit_kmh, req.vehicle_profile || "car");
      timeline.push({ t: Number(t.toFixed(2)), station_m: Number(st.toFixed(2)), hazard_distance_m: passed ? 0 : Number(dHaz.toFixed(2)), warning_active: hasWarn, warning_source: hasWarn ? (warnBefore ? route : "local") : "none", local_visible: !passed && dHaz <= localDist, ...adv });
    }
    return {
      scenario: sc, mode: req.mode, channel: ch, seed: req.seed || 42,
      vehicle_speed_kmh: speedKmh, packet: { size_bytes: 31, hex, airtime_ms_per_tx: toaMs },
      metrics: {
        delivered, delivery_route: route, latency_ms: delivered ? Math.round((firstRx - t0) * 1000) : null,
        transmissions: txCount, bytes_transmitted: txCount * 31,
        first_warning_distance_m: Number(firstWarnDist.toFixed(2)),
        first_warning_source: warnBefore ? route : "local",
        local_detection_distance_m: localDist,
        additional_warning_distance_m: Number(Math.max(0, firstWarnDist - localDist).toFixed(2)),
        additional_lead_time_s: Number(Math.max(0, localTime - firstWarnT).toFixed(3)),
      },
      logs, timeline,
    };
  }

  function jsonResp(obj) {
    return new Response(JSON.stringify(obj), { status: 200, headers: { "Content-Type": "application/json" } });
  }

  window.fetch = async function (input, init) {
    const url = typeof input === "string" ? input : input.url;
    if (url.startsWith("/api/metadata")) {
      metaCache = metaCache || await (await realFetch("data/metadata.json")).json();
      semCache = semCache || await (await realFetch("data/semantic_compare.json")).json();
      return jsonResp(metaCache);
    }
    if (url.startsWith("/api/simulate")) {
      metaCache = metaCache || await (await realFetch("data/metadata.json")).json();
      semCache = semCache || await (await realFetch("data/semantic_compare.json")).json();
      return jsonResp(runSim(JSON.parse((init && init.body) || "{}")));
    }
    if (url.startsWith("/api/semantic/compare")) {
      semCache = semCache || await (await realFetch("data/semantic_compare.json")).json();
      const sc = new URLSearchParams(url.split("?")[1] || "").get("scenario") || "blind_curve_truck";
      return jsonResp(semCache[sc] || semCache.blind_curve_truck);
    }
    if (url.startsWith("/api/lora/airtime")) {
      const req = JSON.parse((init && init.body) || "{}");
      return jsonResp(calcToa(req.payload_bytes || 31, req.spreading_factor || 9, req.bandwidth_hz || 125000, req.coding_rate || 1));
    }
    if (url.startsWith("/api/benchmarks/summary")) {
      return realFetch("results/benchmark_summary.json");
    }
    if (url === "/api/perception/dataset") {
      percCache = percCache || await (await realFetch("data/perception_data.json")).json();
      return jsonResp({ images: percCache.map((p) => p.dataset_file), count: percCache.length });
    }
    if (url.startsWith("/api/perception/dataset/")) {
      percCache = percCache || await (await realFetch("data/perception_data.json")).json();
      const name = decodeURIComponent(url.split("/api/perception/dataset/")[1].split("?")[0]);
      const rec = percCache.find((p) => p.dataset_file === name) || percCache[0];
      if (!init || (init.method || "GET").toUpperCase() === "GET") {
        return realFetch(`datasets/${name}`);
      }
      return jsonResp({ ...rec, note: "Precomputed real YOLOv8n output (static GitHub Pages demo — run locally for live uploads)." });
    }
    if (url.startsWith("/api/perception/upload")) {
      return jsonResp({ source_mode: "synthetic_fallback", detections: [], note: "Live image upload requires the local Python FastAPI server (python main.py). Use Auto-Run to inspect precomputed real YOLOv8 results!" });
    }
    if (url.startsWith("/api/results/")) {
      return realFetch("results/" + url.split("/api/results/")[1]);
    }
    return realFetch(input, init);
  };
})();
