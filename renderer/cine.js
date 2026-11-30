// Cinematic style: dark moody scenes, glow, minimal round-head characters, close-up reaction shots.
(function () {
  const W = 1080, H = 1920, G = 1340;
  function rng(seed) { let s = seed >>> 0 || 1; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }
  const rect = (x, y, w, h, f, e = "") => `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${f}" ${e}/>`;
  const grad = (id, stops, x2 = 0, y2 = 1) => `<linearGradient id="${id}" x1="0" y1="0" x2="${x2}" y2="${y2}">${stops.map(([o, c]) => `<stop offset="${o}" stop-color="${c}"/>`).join("")}</linearGradient>`;
  const DEFS = `<defs>
    <filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="8" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
    <filter id="softglow" x="-80%" y="-80%" width="260%" height="260%"><feGaussianBlur stdDeviation="22"/></filter>
    <filter id="cublur"><feGaussianBlur stdDeviation="18"/></filter>
    <clipPath id="winclip"><rect x="90" y="280" width="900" height="1000"/></clipPath>
    <radialGradient id="vig" cx=".5" cy=".5" r=".75"><stop offset=".55" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".75"/></radialGradient>
  </defs>`;

  function stars(r, n, maxY = H, glowEvery = 25) {
    let s = "";
    for (let i = 0; i < n; i++) {
      const x = r() * W, y = r() * maxY, rr = 0.8 + r() * 2.2;
      s += `<circle cx="${x.toFixed(0)}" cy="${y.toFixed(0)}" r="${rr.toFixed(1)}" fill="#fff" opacity="${(0.3 + r() * 0.7).toFixed(2)}"/>`;
      if (i % glowEvery === 0) s += `<circle cx="${x.toFixed(0)}" cy="${y.toFixed(0)}" r="14" fill="#BFD8FF" opacity=".25" filter="url(#softglow)"/>`;
    }
    return s;
  }
  function skyline(r, base, minH, varH, color, litColors, litP, wmin = 90, wvar = 110) {
    let s = "", x = -20;
    while (x < W + 20) {
      const w = wmin + r() * wvar, h = minH + r() * varH;
      s += rect(x, base - h, w, h + 2, color);
      const cols = Math.max(2, Math.floor(w / 26)), rows = Math.floor(h / 34);
      for (let i = 0; i < cols; i++) for (let j = 0; j < rows; j++) if (r() < litP) {
        const c = litColors[Math.floor(r() * litColors.length)];
        s += rect((x + 8 + i * (w - 14) / cols).toFixed(0), (base - h + 12 + j * 34).toFixed(0), 10, 16, c, `opacity="${(0.55 + r() * 0.45).toFixed(2)}"`);
      }
      x += w + 4 + r() * 10;
    }
    return s;
  }
  const street = (c1, c2) => rect(0, G, W, H - G, `url(#st)`) + `<defs>${grad("st", [[0, c1], [1, c2]])}</defs>`;
  const haze = (y, c, o = 0.35) => `<rect x="0" y="${y - 160}" width="${W}" height="320" fill="${c}" opacity="${o}" filter="url(#softglow)"/>`;

  const BG = {
    night_city(r) {
      return `<defs>${grad("sk", [[0, "#070B1E"], [1, "#1C2752"]])}</defs>${rect(0, 0, W, H, "url(#sk)")}${stars(r, 60, 700)}` +
        skyline(r, G, 420, 520, "#141C3D", ["#3D5BA8", "#5F7FD6", "#E8C46A"], 0.25, 110, 140) +
        skyline(r, G, 240, 360, "#0E1430", ["#7FA2FF", "#FFD27A", "#9AE0FF"], 0.35) + haze(G - 40, "#3B57A8", 0.3) +
        street("#121935", "#060914") + Array.from({ length: 18 }, () => `<rect x="${(r() * W).toFixed(0)}" y="${(G + 30 + r() * 500).toFixed(0)}" width="${(4 + r() * 6).toFixed(0)}" height="${(40 + r() * 120).toFixed(0)}" fill="${["#E8C46A", "#7FA2FF"][Math.floor(r() * 2)]}" opacity=".18"/>`).join("");
    },
    rain_city(r) { return BG.night_city(r) + `<rect width="${W}" height="${H}" fill="#2A3A6A" opacity=".18"/>`; },
    space_warp(r) {
      return `<defs><radialGradient id="sw" cx=".5" cy=".45" r=".8"><stop offset="0" stop-color="#2B3A7A"/><stop offset=".5" stop-color="#121A42"/><stop offset="1" stop-color="#05071A"/></radialGradient></defs>${rect(0, 0, W, H, "url(#sw)")}${stars(r, 240)}` +
        `<circle cx="760" cy="300" r="10" fill="#fff"/><circle cx="760" cy="300" r="70" fill="#CFE0FF" opacity=".35" filter="url(#softglow)"/>`;
    },
    planet_view(r) {
      return BG.space_warp(r) + `<circle cx="540" cy="2350" r="1050" fill="#1E3F7A"/><circle cx="540" cy="2350" r="1050" fill="none" stroke="#7FC8FF" stroke-width="26" opacity=".55" filter="url(#glow)"/>` +
        `<path d="M-60,1500 q300,-90 560,-40 q250,60 620,-50 L1200,1920 L-60,1920Z" fill="#2F6B4A" opacity=".55"/>`;
    },
    launch_dusk(r) {
      return `<defs>${grad("ld", [[0, "#1B1636"], [0.55, "#5B3A6E"], [0.8, "#D98A6A"], [1, "#F2B27A"]])}</defs>${rect(0, 0, W, H, "url(#ld)")}${stars(r, 40, 600)}` +
        `<g fill="#1A1426" opacity=".9"><rect x="620" y="620" width="40" height="${G - 620}"/><rect x="720" y="620" width="40" height="${G - 620}"/>${Array.from({ length: 14 }, (_, i) => `<path d="M620,${640 + i * 50} L760,${690 + i * 50} M760,${640 + i * 50} L620,${690 + i * 50}" stroke="#1A1426" stroke-width="8"/>`).join("")}</g>` +
        haze(G - 60, "#F2B27A", 0.45) + street("#2A1F3A", "#0E0A18");
    },
    interior_window(r) {
      let s = `<defs>${grad("iw", [[0, "#0B1028"], [1, "#151B3A"]])}</defs>${rect(0, 0, W, H, "url(#iw)")}`;
      s += `<g clip-path="url(#winclip)"><rect x="90" y="280" width="900" height="1000" fill="#0A0F26"/>` + skyline(r, 1280, 200, 520, "#101838", ["#E8C46A", "#7FA2FF", "#9AE0FF"], 0.35) + `</g>`;
      s += `<rect x="90" y="280" width="900" height="1000" fill="none" stroke="#1E2547" stroke-width="30"/><rect x="525" y="280" width="30" height="1000" fill="#1E2547"/>`;
      s += rect(0, 1300, W, H - 1300, "#0D1124") + `<rect x="120" y="1320" width="840" height="120" fill="#7FA2FF" opacity=".06" filter="url(#softglow)"/>`;
      return s;
    },
    lab_dark(r) {
      let s = `<defs>${grad("lb", [[0, "#07161C"], [1, "#0E2A33"]])}</defs>${rect(0, 0, W, H, "url(#lb)")}`;
      for (let i = 0; i < 3; i++) s += `<rect x="${80 + i * 330}" y="420" width="260" height="380" rx="10" fill="#0F3A45" opacity=".6" stroke="#5FE3E8" stroke-width="3"/>` +
        Array.from({ length: 5 }, (_, j) => `<rect x="${110 + i * 330}" y="${470 + j * 60}" width="${80 + r() * 140}" height="10" fill="#5FE3E8" opacity=".5"/>`).join("");
      return s + haze(G, "#2FA7B0", 0.25) + street("#0A2228", "#03090B");
    },
    alien_lights(r) {
      let s = `<defs>${grad("al", [[0, "#140A2A"], [1, "#3A1E5A"]])}</defs>${rect(0, 0, W, H, "url(#al)")}${stars(r, 80, 900)}`;
      s += `<circle cx="760" cy="380" r="120" fill="#C9A7E8" opacity=".85"/><ellipse cx="760" cy="380" rx="230" ry="36" fill="none" stroke="#E8D4FF" stroke-width="10" opacity=".7" transform="rotate(-12 760 380)"/>`;
      for (let i = 0; i < 9; i++) { const x = 60 + i * 120 + r() * 40, y = 1060 + r() * 160, c = ["#FF7FD0", "#7FD3FF", "#FFE07F"][i % 3]; s += `<line x1="${x}" y1="${y}" x2="${x}" y2="${G}" stroke="#1A0F2A" stroke-width="6"/><circle cx="${x}" cy="${y}" r="20" fill="${c}"/><circle cx="${x}" cy="${y}" r="60" fill="${c}" opacity=".35" filter="url(#softglow)"/>`; }
      return s + street("#24123A", "#0A0514");
    },
    rooftop(r) { return BG.night_city(r).replace(`url(#st)`, "#0A0E22") + rect(0, G - 40, W, 50, "#05070F") + `<rect x="0" y="${G - 60}" width="${W}" height="10" fill="#7FA2FF" opacity=".25"/>`; },
    glow_dark(r) {
      return `<defs><radialGradient id="gd" cx=".5" cy=".4" r=".8"><stop offset="0" stop-color="#1D2650"/><stop offset="1" stop-color="#05071A"/></radialGradient></defs>${rect(0, 0, W, H, "url(#gd)")}${stars(r, 50)}`;
    },
    earth_orbit(r) {
      return BG.space_warp(r) + `<g transform="translate(540,1100)"><circle r="420" fill="#1F5FA8"/><path d="M-300,-150 q80,-140 220,-90 q60,70 -30,150 q-100,30 -130,120 q-100,-30 -60,-180z M80,-300 q160,-30 230,100 q-80,60 -160,0 q-80,30 -70,-100z M30,100 q140,-60 230,60 q30,130 -100,180 q-110,-30 -130,-240z" fill="#3E8A4E"/><circle r="420" fill="none" stroke="#9FD8FF" stroke-width="22" opacity=".6" filter="url(#glow)"/></g>`;
    },
  };
  const MAP_OLD = { city: "night_city", night: "night_city", space: "space_warp", deep_space: "space_warp", lab: "lab_dark", room: "interior_window", classroom: "interior_window", dark: "glow_dark", paper: "glow_dark", sky: "space_warp" };

  // ---------- minimal round-head figures ----------
  const INK = "#0B0D16", FACE = "#F2EEE3";
  function face(R, expr, glasses) {
    const ex = R * 0.32, ey = -R * 0.05, erx = R * 0.13, ery = R * 0.16;
    let eyes = "", brows = "", mouth = "";
    const shock = ["shocked", "scared", "surprised"].includes(expr);
    const sad = ["sad", "worried"].includes(expr);
    const happy = ["happy", "laugh", "excited", "smug"].includes(expr);
    for (const s of [-1, 1]) {
      const cx = s * ex;
      if (expr === "laugh") eyes += `<path d="M${cx - erx},${ey} q${erx},${-ery * 1.4} ${erx * 2},0" stroke="${FACE}" stroke-width="${R * 0.06}" fill="none" stroke-linecap="round"/>`;
      else eyes += `<ellipse cx="${cx}" cy="${ey}" rx="${erx * (shock ? 1.1 : 1)}" ry="${ery * (shock ? 1.2 : expr === "smug" || expr === "bored" ? 0.55 : 1)}" fill="${FACE}"/>`;
      if (shock || sad || expr === "angry" || expr === "thinking" || expr === "confused") {
        let y1 = ey - ery * 1.9, y2 = y1;
        if (sad) { y1 = ey - ery * (s < 0 ? 1.5 : 2.1); y2 = ey - ery * (s < 0 ? 2.1 : 1.5); }
        if (expr === "angry") { y1 = ey - ery * (s < 0 ? 2.1 : 1.4); y2 = ey - ery * (s < 0 ? 1.4 : 2.1); }
        if (shock) { y1 = y2 = ey - ery * 2.3; }
        if ((expr === "thinking" || expr === "confused") && s > 0) { y1 = y2 = ey - ery * 2.4; }
        brows += `<path d="M${cx - erx * 1.2},${y1} L${cx + erx * 1.2},${y2}" stroke="${FACE}" stroke-width="${R * 0.06}" stroke-linecap="round"/>`;
      }
    }
    const my = R * 0.42;
    if (shock) mouth = `<ellipse cx="0" cy="${my}" rx="${R * 0.09}" ry="${R * 0.12}" fill="${FACE}"/>`;
    else if (sad) mouth = `<path d="M${-R * 0.16},${my + R * 0.06} q${R * 0.16},${-R * 0.14} ${R * 0.32},0" stroke="${FACE}" stroke-width="${R * 0.055}" fill="none" stroke-linecap="round"/>`;
    else if (expr === "laugh") mouth = `<path d="M${-R * 0.2},${my - R * 0.05} q${R * 0.2},${R * 0.3} ${R * 0.4},0 Z" fill="${FACE}"/>`;
    else if (happy) mouth = `<path d="M${-R * 0.18},${my - R * 0.04} q${R * 0.18},${R * 0.16} ${R * 0.36},0" stroke="${FACE}" stroke-width="${R * 0.055}" fill="none" stroke-linecap="round"/>`;
    else if (expr === "confused" || expr === "worried") mouth = `<path d="M${-R * 0.16},${my} q${R * 0.08},${-R * 0.08} ${R * 0.16},0 t${R * 0.16},0" stroke="${FACE}" stroke-width="${R * 0.05}" fill="none" stroke-linecap="round"/>`;
    else mouth = `<path d="M${-R * 0.12},${my} h${R * 0.24}" stroke="${FACE}" stroke-width="${R * 0.05}" stroke-linecap="round"/>`;
    const gl = glasses ? [-1, 1].map((s) => `<circle cx="${s * ex}" cy="${ey}" r="${R * 0.22}" fill="none" stroke="${FACE}" stroke-width="${R * 0.025}" opacity=".85"/>`).join("") + `<path d="M${-ex + R * 0.22},${ey} h${2 * ex - R * 0.44}" stroke="${FACE}" stroke-width="${R * 0.025}" opacity=".85"/>` : "";
    return eyes + gl + brows + mouth;
  }
  function hair(R, kind) {
    switch (kind) {
      case "tuft": return `<path d="M${-R * 0.35},${-R * 0.88} q${R * 0.2},${-R * 0.35} ${R * 0.45},${-R * 0.1} q${R * 0.15},${-R * 0.3} ${R * 0.35},${R * 0.05} q${-R * 0.3},${R * 0.1} ${-R * 0.8},${R * 0.05}Z" fill="${INK}"/>`;
      case "ponytail": return `<path d="M${-R * 0.9},${-R * 0.3} q${-R * 0.6},${R * 0.2} ${-R * 0.45},${R * 0.9} q${R * 0.2},${-R * 0.5} ${R * 0.35},${-R * 0.55}Z" fill="${INK}"/><rect x="${-R * 0.62}" y="${-R * 0.95}" width="${R * 0.16}" height="${R * 0.42}" rx="${R * 0.08}" fill="#F4C542" transform="rotate(-25 ${-R * 0.54} ${-R * 0.74})"/>`;
      case "curly": return Array.from({ length: 9 }, (_, i) => { const a = Math.PI * (1.05 + i * 0.11); return `<circle cx="${Math.cos(a) * R * 0.95}" cy="${Math.sin(a) * R * 0.95}" r="${R * 0.28}" fill="#E9E6F0"/>`; }).join("");
      case "bun": return `<circle cx="0" cy="${-R * 1.05}" r="${R * 0.32}" fill="${INK}"/>`;
      default: return "";
    }
  }
  // figure for wide shots; feet at (0,0), ~430px tall
  const ARMS = {
    idle: [[-30, 70], [-16, 140], [30, 70], [16, 140]], point: [[-30, 70], [-16, 140], [70, -10], [150, -40]],
    point_left: [[-70, -10], [-150, -40], [30, 70], [16, 140]], point_up: [[-30, 70], [-16, 140], [40, -60], [60, -140]],
    arms_up: [[-60, -50], [-80, -130], [60, -50], [80, -130]], wave: [[-30, 70], [-16, 140], [60, -40], [90, -120]],
    think: [[-30, 70], [-16, 140], [55, 40], [10, -40]], facepalm: [[-30, 70], [-16, 140], [50, 20], [8, -70]],
    shrug: [[-70, 40], [-110, -10], [70, 40], [110, -10]], present: [[-80, 30], [-150, 10], [80, 30], [150, 10]],
    scared: [[-50, 20], [-30, -70], [50, 20], [30, -70]], hips: [[-60, 50], [-24, 100], [60, 50], [24, 100]],
    cheer: [[-30, 70], [-16, 140], [50, -50], [70, -140]], notepad: [[-40, 60], [-10, 40], [40, 60], [10, 40]], hold_up: [[-30, 70], [-16, 140], [60, -40], [80, -120]],
  };
  function figure(o) {
    const R = 52, c = o.color || "#F4B731", t = o.t || 0;
    const sh = -300, hx = 0, hy = -360;
    const a = ARMS[o.pose] || ARMS.idle;
    const arm = (s, e, h) => `<path d="M${s * 24},${sh + 10} l${e[0]},${e[1]} l${h[0] - e[0]},${h[1] - e[1]}" stroke="${INK}" stroke-width="11" fill="none" stroke-linecap="round" stroke-linejoin="round"/>`;
    const bob = Math.sin(t * 2.2) * 3;
    const coat = o.coat === "lab";
    const body = coat
      ? `<path d="M-34,${sh} L34,${sh} L44,-130 L-44,-130Z" fill="#EDEDF2"/>`
      : `<path d="M-34,${sh} Q0,${sh - 12} 34,${sh} L38,-170 L-38,-170Z" fill="${c}"/>`;
    const legs = o.walk
      ? `<path d="M-12,-170 L${-14 + o.walk},0 M12,-170 L${14 - o.walk},0" stroke="${INK}" stroke-width="13" stroke-linecap="round"/>`
      : `<path d="M-12,-170 L-16,0 M12,-170 L16,0" stroke="${INK}" stroke-width="13" stroke-linecap="round"/>`;
    const rim = `<circle cx="${hx}" cy="${hy}" r="${R + 2}" fill="none" stroke="${o.rim || "#9EC8FF"}" stroke-width="3" opacity=".55"/>`;
    return `<g><ellipse cx="0" cy="2" rx="60" ry="9" fill="#000" opacity=".35"/>${legs}<g transform="translate(0,${bob.toFixed(1)})">${body}${arm(-1, a[0], a[1])}${arm(1, a[2], a[3])}` +
      `<g transform="translate(${hx},${hy})">${hair(R, o.hair)}<circle r="${R}" fill="${INK}"/>${o.hair === "curly" ? "" : ""}${face(R, o.expr || "neutral", o.glasses)}</g>${rim}` +
      (o.pose === "notepad" ? `<rect x="-26" y="${sh + 60}" width="52" height="64" rx="6" fill="#9AE0FF" opacity=".9"/>` : "") + `</g></g>`;
  }
  // big close-up reaction shot (head + shoulders), centred
  function closeup(o) {
    const R = 300, c = o.color || "#F4B731", t = o.t || 0;
    const ring = o.ring || "#F6C96B";
    const breathe = Math.sin(t * 1.6) * 6;
    return `<g transform="translate(540,${1180 + breathe})"><path d="M-420,560 Q-420,250 -180,230 L180,230 Q420,250 420,560Z" fill="${c}"/>` +
      `<g transform="translate(0,-40)">${hair(R, o.hair)}<circle r="${R + 26}" fill="${ring}" opacity=".22" filter="url(#softglow)"/><circle r="${R}" fill="${INK}"/><circle r="${R + 6}" fill="none" stroke="${ring}" stroke-width="7" opacity=".85"/>` +
      `<circle r="${R + 40}" fill="none" stroke="${ring}" stroke-width="2" opacity=".25"/><circle r="${R + 80}" fill="none" stroke="${ring}" stroke-width="1.5" opacity=".15"/>${face(R, o.expr || "neutral", o.glasses)}</g></g>`;
  }

  const SYNAPTIC = { color: "#F4B731", hair: "tuft", glasses: true };
  const PEOPLE = {
    person: { color: "#E0643C" }, man: { color: "#E0643C" }, woman: { color: "#9B6AD8", hair: "ponytail" },
    child: { color: "#E87AB0", scale: 0.72 }, scientist: { coat: "lab", glasses: true }, elder: { color: "#5FA8E8", hair: "curly" },
    worker: { color: "#C98A4A" }, soldier: { color: "#6B7A4A" }, farmer: { color: "#8A6A3E" }, king: { color: "#8E2B2B", hair: "bun" },
  };

  window.CINE = {
    DEFS,
    BACKGROUNDS: Object.keys(BG),
    background(name, seed) {
      const r = rng(seed || 7);
      if (BG[name]) return DEFS + BG[name](r);
      if (BG[MAP_OLD[name]]) return DEFS + BG[MAP_OLD[name]](r);
      // any other flat background: darkened, blurred, moody
      return DEFS + `<g filter="url(#bgblur)">${window.drawBackground(name, "night", seed)}</g><rect width="${W}" height="${H}" fill="#0A0F2A" opacity=".55"/>` +
        `<defs><filter id="bgblur"><feGaussianBlur stdDeviation="3"/></filter></defs>`;
    },
    figure, closeup, SYNAPTIC, PEOPLE,
    synaptic(o) { return figure({ ...SYNAPTIC, ...o }); },
    synapticCloseup(o) { return closeup({ ...SYNAPTIC, ...o }); },
    personProp(name) { const p = PEOPLE[name]; if (!p) return null; const sc = p.scale || 0.8; return `<g transform="scale(${sc})">${figure({ ...p, expr: "neutral" })}</g>`; },
    vignette: `<rect width="${W}" height="${H}" fill="url(#vig)"/>`,
    effects(type, local) {
      let out = "";
      if (type === "speed_lines") {
        for (let i = 0; i < 70; i++) { const a = (i * 137.5) % 360 * Math.PI / 180, d = ((i * 53 + local * 900) % 1100) + 80, l = 40 + (i % 5) * 30; out += `<line x1="${540 + Math.cos(a) * d}" y1="${760 + Math.sin(a) * d}" x2="${540 + Math.cos(a) * (d + l)}" y2="${760 + Math.sin(a) * (d + l)}" stroke="#DCE8FF" stroke-width="2.5" opacity="${(0.3 + (i % 3) * 0.2).toFixed(2)}"/>`; }
      } else if (type === "dust") {
        for (let i = 0; i < 40; i++) { const x = (i * 173 + Math.sin(local + i) * 30) % 1080, y = (i * 311 - local * 30 + 4000) % 1920; out += `<circle cx="${x.toFixed(0)}" cy="${y.toFixed(0)}" r="${2 + (i % 3)}" fill="#FFE7B0" opacity=".35"/>`; }
      } else if (type === "light_rays") {
        for (let i = 0; i < 5; i++) out += `<path d="M${380 + i * 80},0 L${180 + i * 170},1920 L${300 + i * 170},1920 Z" fill="#CFE6FF" opacity="${(0.05 + 0.02 * Math.sin(local * 1.5 + i)).toFixed(3)}"/>`;
      } else if (type === "stars") {
        for (let i = 0; i < 40; i++) { const x = (i * 211) % 1080, y = (i * 389) % 1500, k = (Math.sin(local * 3 + i) + 1) / 2; out += `<circle cx="${x}" cy="${y}" r="${(1 + k * 2.5).toFixed(1)}" fill="#fff" opacity="${(0.3 + k * 0.6).toFixed(2)}"/>`; }
      }
      return out;
    },
  };
})();
