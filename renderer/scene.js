// Timeline + per-frame renderer. window.setup(spec); window.renderAt(t)
(function () {
  const W = 1080, H = 1920, FEET = 1560;
  const SLOTS = {
    back_left: [220, 1310, 0.85], back_center: [540, 1310, 0.85], back_right: [860, 1310, 0.85],
    front_left: [200, FEET, 1.25], front_right: [880, FEET, 1.25], center: [540, FEET, 1.45],
    sky_left: [230, 880, 1.1], sky_center: [540, 780, 1.15], sky_right: [850, 880, 1.1],
  };
  const CHAR_POS = { center: [540, 1], left: [330, 1], right: [750, 1], corner: [830, 0.8], corner_left: [250, 0.8], hidden: null };
  const YELLOW = "#FFCD3C";
  let spec, words = [], chunks = [], curScene = -1;
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
  const easeOutBack = (x) => { const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2); };
  const easeOut = (x) => 1 - Math.pow(1 - x, 3);
  function hash(str) { let h = 2166136261; for (const ch of String(str)) h = Math.imul(h ^ ch.charCodeAt(0), 16777619); return h >>> 0; }

  function buildChunks() {
    chunks = [];
    let cur = [];
    const flush = () => { if (cur.length) chunks.push(cur); cur = []; };
    words.forEach((w, i) => {
      cur.push(i);
      const txt = cur.map((j) => words[j].word).join(" ");
      if (cur.length >= 3 || txt.length > 15 || /[.,!?;:]$/.test(w.word)) flush();
    });
    flush();
  }

  function isHighlight(word, scene) {
    const clean = word.toLowerCase().replace(/[^a-z0-9%,.]/g, "").replace(/[.,]+$/, "");
    if (/\d/.test(clean)) return true;
    return (scene?.highlight || []).some((h) => String(h).toLowerCase().split(/\s+/).includes(clean));
  }

  const visKey = (sc) => JSON.stringify([sc.background, sc.mood, sc.label, sc.card, sc.props, sc.effect]);
  let runStart = [];
  function computeRuns() {
    runStart = spec.scenes.map(() => 0);
    for (let i = 1; i < spec.scenes.length; i++)
      runStart[i] = visKey(spec.scenes[i]) === visKey(spec.scenes[i - 1]) ? runStart[i - 1] : i;
  }

  function sceneAt(t) {
    const sc = spec.scenes;
    for (let i = 0; i < sc.length; i++) if (t < sc[i].end || i === sc.length - 1) return i;
    return sc.length - 1;
  }

  function fitText(el, maxW, maxH, start, min) {
    el.style.display = "inline-block";
    el.style.maxWidth = maxW + "px";
    let size = start;
    el.style.fontSize = size + "px";
    const over = () => el.scrollWidth > el.clientWidth + 1 || el.offsetHeight > maxH;
    while (size > min && over()) { size -= 3; el.style.fontSize = size + "px"; }
  }

  function buildCard(s) {
    const card = $("card");
    const c = s.card || {};
    card.className = "";
    card.innerHTML = "";
    $("label").style.display = s.label ? "block" : "none";
    $("label").textContent = (s.label || "").toUpperCase();
    const type = c.type || (c.title ? "headline" : "none");
    card.dataset.type = type;
    if (type === "headline") {
      card.className = "headline";
      card.innerHTML = `<div class="title">${esc(c.title)}</div>${c.subtitle ? `<div class="sub">${esc(c.subtitle)}</div>` : ""}`;
      const tt = card.querySelector(".title");
      fitText(tt, 900, CINE_ON ? 170 : 120, CINE_ON ? 140 : 92, 56);
      if (tt.scrollWidth > tt.clientWidth + 1) { tt.classList.add("wrap"); fitText(tt, 880, 200, 80, 44); }
    } else if (type === "stat") {
      card.className = "stat";
      card.innerHTML = (c.title ? `<div class="stitle">${esc(c.title)}</div>` : "") +
        (c.items || []).slice(0, 3).map((it) => `<div class="item"><div class="ilabel">${esc(it.label)}</div><div class="ivalue" style="color:${it.color === "orange" ? "#FF8A3D" : it.color === "red" ? "#FF5A4E" : YELLOW}">${esc(it.value)}</div></div>`).join("");
      card.querySelectorAll(".ivalue").forEach((e) => fitText(e, 640, 170, 150, 60));
    } else if (type === "quote") {
      card.className = "quote";
      card.innerHTML = `<div class="qmark">“</div><div class="qtext">${esc(c.text || c.title)}</div>${c.author ? `<div class="qauthor">— ${esc(c.author)}</div>` : ""}`;
      fitText(card.querySelector(".qtext"), 720, 420, 62, 34);
    } else if (type === "big_text") {
      card.className = "bigtext";
      card.innerHTML = `<div class="btitle">${esc(c.title)}</div>` + (c.lines || []).slice(0, 4).map((l) => `<div class="bline">${esc(l)}</div>`).join("");
      fitText(card.querySelector(".btitle"), 940, 220, 104, 50);
    } else if (type === "list") {
      card.className = "infocard listcard";
      card.innerHTML = (c.title ? `<div class="itag">${esc(c.title)}</div>` : "") +
        (c.items || []).map((it, k) => `<div class="litem" id="li${k}"><span>${esc(it.label)}</span><i class="strike" id="ls${k}"></i></div>`).join("");
    } else if (type === "gauge") {
      card.className = "infocard gauge";
      const v = Math.max(0, Math.min(100, parseFloat(c.value) || 0)), a0 = Math.PI * 0.8, a1 = Math.PI * 2.2, a = a0 + (a1 - a0) * v / 100;
      const pt = (ang, r) => `${(260 + r * Math.cos(ang)).toFixed(1)},${(260 + r * Math.sin(ang)).toFixed(1)}`;
      card.innerHTML = `<svg width="520" height="440" viewBox="0 0 520 440"><path d="M${pt(a0, 220)} A220,220 0 1,1 ${pt(a1, 220)}" stroke="#2A3360" stroke-width="22" fill="none" stroke-linecap="round"/>` +
        `<path id="gArc" d="M${pt(a0, 220)} A220,220 0 ${v > 62.5 ? 1 : 0},1 ${pt(a, 220)}" stroke="#F6C96B" stroke-width="22" fill="none" stroke-linecap="round"/>` +
        `<line id="gNeedle" x1="260" y1="260" x2="${pt(a, 170).split(",")[0]}" y2="${pt(a, 170).split(",")[1]}" stroke="#F2EEE3" stroke-width="8" stroke-linecap="round"/><circle cx="260" cy="260" r="14" fill="#F2EEE3"/>` +
        `<text x="260" y="330" text-anchor="middle" font-family="Inter" font-weight="800" font-size="30" letter-spacing="4" fill="#CFE0FF">${esc((c.label || "").toUpperCase())}</text></svg>` +
        `<div class="glowbig" id="gNum">${esc(c.display || v + "%")}</div>`;
    } else if (type === "clock") {
      card.className = "infocard clockcard";
      card.innerHTML = `<svg width="440" height="440" viewBox="-220 -220 440 440"><circle r="200" fill="#F2EEE3" stroke="#1E2547" stroke-width="22"/>` +
        Array.from({ length: 12 }, (_, i) => `<line x1="0" y1="-170" x2="0" y2="-150" stroke="#0B0D16" stroke-width="8" transform="rotate(${i * 30})"/>`).join("") +
        `<line id="hh" x1="0" y1="0" x2="0" y2="-95" stroke="#0B0D16" stroke-width="12" stroke-linecap="round"/><line id="mh" x1="0" y1="0" x2="0" y2="-150" stroke="#0B0D16" stroke-width="8" stroke-linecap="round"/><line id="sh" x1="0" y1="20" x2="0" y2="-165" stroke="#E0483C" stroke-width="4"/><circle r="10" fill="#0B0D16"/></svg>` +
        (c.title ? `<div class="glowmid">${esc(c.title)}</div>` : "");
    } else if (type === "thermometer") {
      card.className = "infocard thermo";
      const v = Math.max(0, Math.min(100, parseFloat(c.value) || 0));
      card.innerHTML = `<svg width="200" height="760" viewBox="0 0 200 760"><rect x="70" y="20" width="60" height="620" rx="30" fill="#1E2547" stroke="#9EC8FF" stroke-width="4"/>` +
        Array.from({ length: 10 }, (_, i) => `<line x1="136" y1="${60 + i * 56}" x2="160" y2="${60 + i * 56}" stroke="#9EC8FF" stroke-width="3"/>`).join("") +
        `<rect id="tfill" x="84" y="${620 - 560 * v / 100}" width="32" height="${560 * v / 100 + 40}" rx="16" fill="#E8483C"/><circle cx="100" cy="680" r="62" fill="#E8483C" filter="drop-shadow(0 0 16px #E8483C)"/></svg>` +
        (c.title ? `<div class="glowmid">${esc(c.title)}</div>` : "");
    } else if (type === "equation") {
      card.className = "infocard equation";
      const pic = (n) => `<svg class="eqpic" data-n="${esc(n)}" viewBox="-230 -440 460 460" width="380" height="380">${drawProp(n)}</svg>`;
      card.innerHTML = (c.title ? `<div class="itag">${esc(c.title)}</div>` : "") +
        `<div class="eqrow"><div class="eqcell">${pic(c.left)}<div class="eqlab">${esc(c.left_label || "")}</div></div>` +
        `<div class="eqop">${esc(c.op || "=")}</div>` +
        `<div class="eqcell">${pic(c.right)}<div class="eqlab">${esc(c.right_label || "")}</div></div></div>`;
    } else if (type === "pie") {
      card.className = "infocard";
      const v = Math.max(0.5, Math.min(100, parseFloat(c.value) || 1));
      const a = (v / 100) * Math.PI * 2, x = 160 + 150 * Math.sin(a), y = 160 - 150 * Math.cos(a);
      card.innerHTML = `<svg width="320" height="320" viewBox="0 0 320 320"><circle cx="160" cy="160" r="150" fill="#5BB55A" stroke="#1E1B1A" stroke-width="8"/>` +
        `<path d="M160,160 L160,10 A150,150 0 ${v > 50 ? 1 : 0},1 ${x.toFixed(1)},${y.toFixed(1)} Z" fill="#E5463B" stroke="#1E1B1A" stroke-width="6"/></svg>` +
        `<div class="ibig">${esc(c.title || v + "%")}</div>${c.subtitle ? `<div class="isub">${esc(c.subtitle)}</div>` : ""}`;
    } else if (type === "calendar") {
      card.className = "infocard";
      card.innerHTML = (c.title ? `<div class="itag">${esc(c.title)}</div>` : "") +
        `<div class="cal"><div class="calhead"><i></i><i></i></div><div class="calval">${esc(c.value)}</div><div class="calunit">${esc(c.unit || "")}</div></div>`;
      fitText(card.querySelector(".calval"), 360, 170, 150, 50);
    } else if (type === "timeline") {
      card.className = "infocard timeline";
      const items = (c.items || []).slice(0, 5);
      card.innerHTML = (c.title ? `<div class="itag">${esc(c.title)}</div>` : "") + `<div class="tl">` +
        items.map((it) => `<div class="tli"><div class="tly">${esc(it.year)}</div><div class="tld"></div><div class="tll">${esc(it.label)}</div></div>`).join("") + `</div>`;
    } else if (type === "bars") {
      card.className = "infocard bars";
      const items = (c.items || []).slice(0, 4);
      const max = Math.max(...items.map((it) => parseFloat(String(it.value).replace(/[^0-9.]/g, "")) || 0), 1);
      card.innerHTML = (c.title ? `<div class="itag">${esc(c.title)}</div>` : "") + items.map((it, i) => {
        const n = parseFloat(String(it.value).replace(/[^0-9.]/g, "")) || 0;
        return `<div class="bar"><div class="blab">${esc(it.label)}</div><div class="btrack"><div class="bfill" style="width:${Math.max(4, (n / max) * 100).toFixed(1)}%;background:${["#FFCD3C", "#FF8A3D", "#5BB5E8", "#7BD389"][i % 4]}"></div></div><div class="bval">${esc(it.display || it.value)}</div></div>`;
      }).join("");
    } else if (type === "icon_grid") {
      card.className = "infocard";
      const total = Math.max(4, Math.min(100, parseInt(c.total) || 10)), hi = Math.max(0, Math.min(total, parseInt(c.highlight) || 1));
      const iconSvg = `<svg viewBox="-130 -400 260 410" width="72" height="112">${(CINE_ON && CINE.personProp(c.icon || "person", 0)) || drawProp(c.icon || "person")}</svg>`;
      const cols = total > 50 ? 10 : total > 20 ? 8 : 5;
      card.innerHTML = (c.title ? `<div class="itag">${esc(c.title)}</div>` : "") +
        `<div class="grid" style="grid-template-columns:repeat(${cols},1fr)">` +
        Array.from({ length: total }, (_, i) => `<span class="${i < hi ? "on" : ""}">${iconSvg}</span>`).join("") + `</div>` +
        (c.subtitle ? `<div class="isub">${esc(c.subtitle)}</div>` : "");
    } else if (type === "pair") {
      card.className = "pair";
      card.innerHTML = `<div class="ptitle">${esc(c.title || "")}</div><div class="prow"><div class="pcell">${esc(c.left)}</div><div class="pvs">VS</div><div class="pcell">${esc(c.right)}</div></div>`;
      card.querySelectorAll(".pcell").forEach((e) => fitText(e, 360, 200, 60, 28));
      if (!c.title) card.querySelector(".ptitle").remove();
    }
  }

  function enterScene(i) {
    const s = spec.scenes[i];
    if (curScene >= 0 && runStart[i] === runStart[curScene]) { curScene = i; return; }
    $("bg").innerHTML = CINE_ON ? CINE.background(s.background, hash(s.background + i) + 3)
                                : drawBackground(s.background, s.mood, hash(s.background + i) + 3);
    buildCard(s);
    curScene = i;
  }

  function propSvg(p, i, local, sceneDur, charX) {
    let [x, y, sc] = SLOTS[p.slot] || SLOTS.back_right;
    if (charX == null) {  // host off screen: give the visual the whole frame
      if (String(p.slot).startsWith("back")) { sc *= 1.5; y = 1340; x = 540 + (x - 540) * 0.8; }
      else if (String(p.slot).startsWith("front") || p.slot === "center") { sc *= 1.2; }
      else if (String(p.slot).startsWith("sky")) { sc *= 1.15; }
    }
    const bigBuilding = p.label && p.name === "building";
    sc *= (p.scale || 1) * (p.size || 1) * (bigBuilding ? 2.0 : 1);
    if (bigBuilding && charX != null && Math.abs(x - charX) < 300) x = charX <= 540 ? Math.max(x, charX + 330) : Math.min(x, charX - 330);
    // keep front props from sitting on top of the character
    if ((p.slot === "front_left" || p.slot === "front_right") && charX != null && Math.abs(x - charX) < 260) x = charX < 540 ? x + 120 : x - 120;
    if (p.slot === "center" && charX != null) { x = charX <= 540 ? 860 : 220; sc *= 0.8; }  // never cover the host
    const count = Math.max(1, Math.min(14, p.count || 1));
    const anim = HOOK_RUN && ["pop", "rise", "fall", "fly_in", "zoom_in"].includes(p.anim || "pop") ? "none" : (p.anim || "pop");
    let delay = HOOK_RUN ? 0 : (p.delay ?? 0.15 + i * 0.25);   // the opening shot is complete on frame 1
    if (p.appear_t != null) {   // appears exactly when its word is spoken
      if (CUR_T < p.appear_t) return "";
      delay = local - (CUR_T - p.appear_t);
    }
    const lt = local - delay;
    if (lt < 0 && anim !== "none" && anim !== "float") return "";
    let out = "";
    const spread = count > 1 ? Math.min(230, 860 / count) * Math.min(1.4, sc / 0.85) : 0;
    if (count > 3) sc *= Math.max(0.55, 3.5 / count);
    for (let k = 0; k < count; k++) {
      let px = x + (k - (count - 1) / 2) * spread, py = y, s = sc * (count > 1 ? 0.85 + ((k * 37) % 10) / 40 : 1), rot = 0, op = 1;
      const kt = lt - k * 0.05;
      switch (anim) {
        case "pop": s *= kt < 0 ? 0 : kt < 0.4 ? easeOutBack(kt / 0.4) : 1; break;
        case "rise": py += kt < 0 ? 500 : (1 - easeOut(clamp(kt / 0.7))) * 500; break;
        case "fall": py -= kt < 0 ? 1400 : (1 - easeOut(clamp(kt / 0.6))) * 1400; break;
        case "float": py += Math.sin(local * 2 + k) * 18; break;
        case "shake": px += Math.sin(local * 40 + k) * 8; rot = Math.sin(local * 30) * 3; break;
        case "spin": rot = local * 90; break;
        case "grow": s *= 0.25 + 0.75 * clamp(lt / Math.max(0.5, sceneDur - delay)); break;
        case "pulse": s *= 1 + Math.sin(local * 6) * 0.06; break;
        case "march": px += -260 + (local / Math.max(1, sceneDur)) * 520; py += Math.abs(Math.sin(local * 8 + k)) * -10; break;
        case "flash": op = Math.sin(local * 12) > 0 ? 1 : 0.25; break;
        case "fly_in": { const q = easeOut(clamp(kt / 1.2)); px += (1 - q) * -700; py += (1 - q) * -900; if (kt < 0) s = 0; break; }
        case "orbit": { const a = local * 1.4 + k * 2; px += Math.cos(a) * 230; py += Math.sin(a) * 120; break; }
        case "zoom_in": s *= 0.4 + 0.6 * easeOut(clamp(kt / 1.0)); break;
      }
      if (s <= 0.01) continue;
      let sign = "";
      if (p.label && k === 0) {
        const L = esc(String(p.label).toUpperCase().slice(0, 26)), w = Math.max(160, L.length * 24 + 50);
        sign = `<g transform="translate(0,${p.label_y ?? (p.name === "building" ? -330 : -250)})"><rect x="${-w / 2}" y="-34" width="${w}" height="56" rx="8" fill="#2B2420" opacity=".92"/><text x="0" y="5" text-anchor="middle" font-family="Inter" font-weight="800" font-size="34" fill="#FFCD3C">${L}</text></g>`;
      }
      out += `<g transform="translate(${px.toFixed(1)},${py.toFixed(1)}) rotate(${rot.toFixed(1)}) scale(${s.toFixed(3)})" opacity="${op}">${rimmed(stated((CINE_ON && CINE.personProp(p.name, local + k, { action: p.action, state: p.state, hold: p.hold, st: local - delay, expr: p.expression, expression: p.expression, cover: p.cover })) || drawProp(p.name), p), p)}${sign}</g>`;
    }
    return out;
  }

  // Related icons that fill empty space (e.g. ⚙️ 📐 🔬 around "physics and engineering")
  function symbolsSvg(s, local, charX) {
    const sym = (s.symbols || []).slice(0, 5);
    if (!sym.length || CINE_ON) return "";
    const busyCard = ["stat", "quote", "big_text", "pie", "calendar", "timeline", "bars", "icon_grid", "equation", "gauge", "clock", "thermometer"].includes(s.card?.type);
    if (busyCard) return "";
    const n = sym.length, hidden = charX == null;
    const y0 = hidden ? 760 : 620, size = hidden ? 1.25 : 1.0;
    let out = "";
    sym.forEach((name, i) => {
      const lt = local - 0.25 - i * 0.18;
      if (lt < 0) return;
      let x = 140 + (800 * (i + 0.5)) / n;
      if (!hidden && Math.abs(x - charX) < 150 && n > 1) x += x < charX ? -60 : 60;
      const y = y0 + (i % 2 ? 70 : -20) + Math.sin(local * 2 + i) * 12;
      const sc = size * (lt < 0.35 ? easeOutBack(lt / 0.35) : 1);
      out += `<g transform="translate(${x.toFixed(1)},${y.toFixed(1)}) scale(${(sc * 0.85).toFixed(3)})">${drawProp(name)}</g>`;
    });
    return out;
  }

  function effects(s, local, dur, front) {
    const e = s.effect;
    if (!e) return "";
    const type = typeof e === "string" ? e : e.type;
    const color = (typeof e === "object" && e.color) || "#5B3A1E";
    let out = "";
    if (!front) return "";
    if (type === "sound_waves") {   // sound: arcs that travel outwards and fade (from the first prop, or the centre)
      const p0 = (s.props || [])[0], sl = p0 ? (SLOTS[p0.slot] || SLOTS.back_right) : [540, 1150];
      const ox = sl[0], oy = sl[1] - 180;
      for (let k = 0; k < 5; k++) {
        const ph = (local * 0.9 + k / 5) % 1, r = 60 + ph * 420;
        out += `<path d="M${ox + r * Math.cos(-0.7)},${oy + r * Math.sin(-0.7)} A${r},${r} 0 0,1 ${ox + r * Math.cos(0.7)},${oy + r * Math.sin(0.7)}" stroke="#FFE08A" stroke-width="10" fill="none" stroke-linecap="round" opacity="${(0.85 * (1 - ph)).toFixed(2)}"/>`;
        out += `<path d="M${ox - r * Math.cos(-0.7)},${oy + r * Math.sin(-0.7)} A${r},${r} 0 0,0 ${ox - r * Math.cos(0.7)},${oy + r * Math.sin(0.7)}" stroke="#FFE08A" stroke-width="10" fill="none" stroke-linecap="round" opacity="${(0.85 * (1 - ph)).toFixed(2)}"/>`;
      }
      return out;
    }
    if (type === "smell" || type === "steam") {   // smell: wavy green-yellow stink lines rising; steam: soft white wisps
      const col = type === "smell" ? ["#9ACD32", "#C8D84A", "#7FB03A"] : ["#F2F4F8", "#DDE3EC", "#FFFFFF"];
      for (let k = 0; k < 9; k++) {
        const x0 = 200 + k * 85 + Math.sin(k * 2.1) * 30, rise = ((local * 90 + k * 140) % 700);
        const y0 = 1350 - rise, a = 1 - rise / 700;
        let d = `M${x0},${y0}`;
        for (let j = 1; j <= 6; j++) d += ` Q${(x0 + (j % 2 ? 1 : -1) * 28 + Math.sin(local * 3 + k) * 8).toFixed(0)},${y0 - j * 38 + 19} ${x0},${y0 - j * 38}`;
        out += `<path d="${d}" stroke="${col[k % 3]}" stroke-width="${type === "smell" ? 9 : 14}" stroke-linecap="round" fill="none" opacity="${(a * (type === "smell" ? 0.75 : 0.35)).toFixed(2)}"/>`;
      }
      if (type === "smell") out += `<circle cx="540" cy="1300" r="330" fill="#8FBF2A" opacity="${(0.06 + 0.03 * Math.sin(local * 2)).toFixed(3)}"/>`;
      return out;
    }
    switch (type) {
      case "flood": {
        const level = 1920 - easeOut(clamp(local / Math.max(1, dur * 0.7))) * 560;
        const wave = Array.from({ length: 13 }, (_, i) => `${i * 90},${(level + Math.sin(local * 3 + i) * 14).toFixed(1)}`).join(" L");
        out += `<path d="M0,1920 L${wave} L1080,1920 Z" fill="${color}" opacity=".95"/>`;
        out += `<path d="M0,${level} ${Array.from({ length: 13 }, (_, i) => `L${i * 90},${(level + Math.sin(local * 3 + i) * 14).toFixed(1)}`).join(" ")}" stroke="#F3E3C0" stroke-width="10" fill="none" opacity=".7"/>`;
        break;
      }
      case "rain":
        for (let i = 0; i < 70; i++) { const x = (i * 137) % 1080, y = ((i * 263 + local * 1400) % 2000) - 80; out += `<line x1="${x}" y1="${y}" x2="${x - 10}" y2="${y + 50}" stroke="#BFE3F5" stroke-width="4" opacity=".6"/>`; }
        break;
      case "snow":
        for (let i = 0; i < 60; i++) { const x = ((i * 151) % 1080) + Math.sin(local + i) * 20, y = ((i * 211 + local * 160) % 1980) - 40; out += `<circle cx="${x}" cy="${y}" r="${4 + (i % 4)}" fill="#fff" opacity=".9"/>`; }
        break;
      case "explosion": {
        const f = clamp(1 - local / 0.5);
        out += `<rect width="1080" height="1920" fill="#FFF3C4" opacity="${(f * 0.85).toFixed(2)}"/>`;
        break;
      }
      case "fire_glow":
        out += `<rect width="1080" height="1920" fill="#FF6A2B" opacity="${(0.12 + Math.sin(local * 8) * 0.05).toFixed(2)}"/>`;
        break;
      case "spotlight":
        out += `<defs><radialGradient id="spot" cx=".5" cy=".62" r=".6"><stop offset=".35" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".75"/></radialGradient></defs><rect width="1080" height="1920" fill="url(#spot)"/>`;
        break;
      case "shockwave": {
        for (let r = 0; r < 4; r++) {
          const ph = ((local * 0.9 + r * 0.25) % 1);
          out += `<circle cx="540" cy="760" r="${(60 + ph * 700).toFixed(0)}" fill="none" stroke="#fff" stroke-width="${(14 * (1 - ph)).toFixed(1)}" opacity="${(0.85 * (1 - ph)).toFixed(2)}"/>`;
        }
        break;
      }
      case "impact": {
        const f = clamp(1 - local / 0.7);
        out += `<circle cx="540" cy="760" r="${(120 + (1 - f) * 900).toFixed(0)}" fill="#FFF3C4" opacity="${(f * 0.9).toFixed(2)}"/>`;
        break;
      }
      case "sparkles":
        for (let i = 0; i < 18; i++) { const x = (i * 197) % 1000 + 40, y = (i * 313) % 1100 + 300, k = (Math.sin(local * 5 + i) + 1) / 2; out += `<path d="M${x},${y - 18 * k} L${x + 6 * k},${y} L${x},${y + 18 * k} L${x - 6 * k},${y} Z" fill="#FFF3B0"/>`; }
        break;
    }
    return out;
  }

  function talkAt(t) {
    for (const w of words) if (t >= w.start && t <= w.end) {
      const ph = (t - w.start) / Math.max(0.05, w.end - w.start);
      return 0.35 + 0.65 * Math.abs(Math.sin(ph * Math.PI * Math.max(1, Math.round(w.word.length / 3))));
    }
    return 0;
  }

  let CINE_ON = false, HOOK_RUN = false;

  // object states that follow the narration: glowing, switched off, dying, wilted, broken apart, frozen, burning
  let stateUid = 0;
  function withState(svg, state, st) {
    if (!state || !svg) return svg;
    const k = clamp(st / 1.6), ek = easeOut(k);
    switch (state) {
      case "glow": {   // a pulsing light halo behind it (one shared gradient defined in the page: fast to render)
        const q = 0.75 + 0.25 * Math.sin(st * 3);
        return [340, 260, 190, 140].map((r, i) => `<circle cx="0" cy="-200" r="${(r * (0.95 + 0.05 * q)).toFixed(0)}" fill="${["#FF9A2A", "#FFB43C", "#FFC94A", "#FFE08A"][i]}" opacity="${(0.07 + i * 0.05).toFixed(2)}"/>`).join("") + `<g class="pbody">${svg}</g>`;
      }
      case "off": return `<g style="filter: grayscale(.55) brightness(.55) sepia(.5) hue-rotate(-12deg)">${svg}</g>`;   // a dead sun: dull red-brown, still readable
      case "dying": return `<g style="filter: grayscale(${(0.85 * ek).toFixed(2)}) brightness(${(1 - 0.5 * ek).toFixed(2)})">${svg}</g>`;
      case "wilted": return `<g transform="skewX(${(10 * ek).toFixed(1)}) scale(1,${(1 - 0.28 * ek).toFixed(3)})" style="filter: sepia(${(0.8 * ek).toFixed(2)}) saturate(${(1 - 0.5 * ek).toFixed(2)}) hue-rotate(${(-25 * ek).toFixed(0)}deg) brightness(${(1 - 0.3 * ek).toFixed(2)})">${svg}</g>`;
      case "frozen": return `<g style="filter: saturate(${(1 - 0.75 * ek).toFixed(2)}) brightness(${(1 + 0.25 * ek).toFixed(2)}) hue-rotate(${(170 * ek).toFixed(0)}deg) sepia(${(0.15 * ek).toFixed(2)})">${svg}</g>` +
        (ek > 0.3 ? `<g opacity="${(ek * 0.8).toFixed(2)}">${[-120, -40, 60, 130].map((x, i) => `<path d="M${x},${-60 - i * 70} l12,-26 l12,26 z" fill="#E8F6FF"/>`).join("")}</g>` : "");
      case "burning": {
        let fl = "";
        for (let i = 0; i < 14; i++) { const y = -((st * 160 + i * 47) % 420), x = -150 + ((i * 53) % 300) + Math.sin(st * 4 + i) * 12; fl += `<circle cx="${x.toFixed(0)}" cy="${(y - 60).toFixed(0)}" r="${(10 + (i % 4) * 5) * (1 + y / 500)}" fill="${i % 2 ? "#FF8A2A" : "#FFC24A"}" opacity="${(0.85 + y / 500).toFixed(2)}"/>`; }
        return `<g style="filter: sepia(.6) saturate(1.8) hue-rotate(-15deg) brightness(.85)">${svg}</g>${fl}`;
      }
      case "grow": return `<g transform="scale(${(1 + 0.25 * ek).toFixed(3)})">${svg}</g>`;   // modest: big props must stay in frame
      case "shrink": return `<g transform="scale(${(1 - 0.55 * ek).toFixed(3)})">${svg}</g>`;
      case "stretch": return `<g transform="translate(0,${(-60 * ek).toFixed(1)}) scale(${(1 - 0.45 * ek).toFixed(3)},${(1 + 0.9 * ek).toFixed(3)})">${svg}</g>`;
      case "shake": return `<g transform="translate(${(Math.sin(st * 47) * 10).toFixed(1)},${(Math.cos(st * 39) * 6).toFixed(1)}) rotate(${(Math.sin(st * 31) * 2.5).toFixed(2)})">${svg}</g>`;
      case "spin": return `<g transform="rotate(${((st * 70) % 360).toFixed(1)},0,-200)">${svg}</g>`;
      case "muted": case "checked": {   // a red X (muted, stopped, banned) or a green tick slams on, with a little punch
        const p = easeOutBack(clamp(st / 0.3)), sz = 110 * p, col = state === "muted" ? "#E8483C" : "#3FC46B";
        const mark = state === "muted" ? `<path d="M${-sz},${-sz} L${sz},${sz} M${sz},${-sz} L${-sz},${sz}" stroke="${col}" stroke-width="30" stroke-linecap="round"/>`
                                       : `<path d="M${-sz},0 L${-sz * 0.3},${sz * 0.7} L${sz},${-sz * 0.8}" stroke="${col}" stroke-width="30" stroke-linecap="round" stroke-linejoin="round" fill="none"/>`;
        return `<g style="filter: ${state === "muted" ? "grayscale(.5) brightness(.8)" : "none"}">${svg}</g><g transform="translate(120,-300)" opacity="${clamp(st / 0.1).toFixed(2)}">${mark}</g>`;
      }
      case "flip": {   // a full mid-air flip, then a landing, every 2 s (twisting, rotating, landing on its feet)
        const c = st % 2.0, p = clamp(c / 1.1), e = p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
        const lift = Math.sin(Math.PI * p) * 140, squash = c > 1.1 && c < 1.3 ? 1 - 0.12 * Math.sin(Math.PI * (c - 1.1) / 0.2) : 1;
        return `<g transform="translate(0,${(-lift).toFixed(1)}) rotate(${(360 * e).toFixed(1)},0,-130) scale(${(2 - squash).toFixed(3)},${squash.toFixed(3)})">${svg}</g>`;
      }
      case "broken": {   // the object cracks, then splits into pieces that fall apart
        const id = "brk" + (stateUid++), a = clamp((st - 0.25) / 1.4), ea = easeOut(a);
        const crack = st < 0.5 ? `<path d="M0,-420 L-18,-320 L14,-240 L-12,-150 L10,-60 L0,0" stroke="#FFF4C0" stroke-width="${(8 * (1 - a)).toFixed(1)}" fill="none" opacity="${(1 - a).toFixed(2)}"/>` : "";
        const piece = (clipD, dx, dy, rot) => `<g transform="translate(${(dx * ea).toFixed(1)},${(dy * ea).toFixed(1)}) rotate(${(rot * ea).toFixed(1)})"><g clip-path="url(#${id}${clipD})">${svg}</g></g>`;
        let dust = "";
        if (a > 0 && a < 1) for (let i = 0; i < 10; i++) dust += `<circle cx="${(-120 + i * 26 + Math.sin(i) * 20).toFixed(0)}" cy="${(-30 - a * 60 * (i % 3)).toFixed(0)}" r="${4 + (i % 3) * 3}" fill="#9A8F80" opacity="${(0.6 * (1 - a)).toFixed(2)}"/>`;
        return `<defs><clipPath id="${id}L"><path d="M-900,-1400 L0,-1400 L-18,-320 L14,-240 L-12,-150 L10,-60 L0,200 L-900,200 Z"/></clipPath>` +
          `<clipPath id="${id}R"><path d="M900,-1400 L0,-1400 L-18,-320 L14,-240 L-12,-150 L10,-60 L0,200 L900,200 Z"/></clipPath></defs>` +
          `<g style="filter: brightness(${(1 - 0.25 * ea).toFixed(2)}) saturate(${(1 - 0.3 * ea).toFixed(2)})">` +
          piece("L", -70, 50, -16) + piece("R", 80, 70, 19) + `</g>` + crack + dust;
      }
    }
    return svg;
  }

  // the light of the scene follows the story: golden sunlight, normal, dimming, dead dark
  function lightGrade(light) {
    return { sunny: "saturate(1.3) brightness(1.12) sepia(.18)", dim: "saturate(.6) brightness(.8)",
             dark: "saturate(.35) brightness(.66) contrast(1.08)" }[light] || "";   // dark is dull, never invisible
  }
  function lightOverlay(light, t) {
    if (light === "sunny") {
      let r = "";
      for (let k = 0; k < 7; k++) r += `<path d="M${-200 + k * 120},-100 L${200 + k * 170},2000 L${290 + k * 170},2000 Z" fill="#FFE08A" opacity="${(0.07 + 0.03 * Math.sin(t * 1.3 + k)).toFixed(3)}"/>`;
      return `<rect width="1080" height="1920" fill="#FFC94A" opacity=".14"/>${r}`;
    }
    if (light === "dark") return `<rect width="1080" height="1920" fill="#8A8A8A" style="mix-blend-mode:saturation" opacity=".75"/><rect width="1080" height="1920" fill="#0A0F2A" opacity=".38"/>`;
    if (light === "dim") return `<rect width="1080" height="1920" fill="#8A8A8A" style="mix-blend-mode:saturation" opacity=".4"/><rect width="1080" height="1920" fill="#2A2F45" opacity=".25"/>`;
    return "";
  }

  const OBJ_STATES = ["glow", "off", "dying", "wilted", "broken", "frozen", "burning", "grow", "shrink", "stretch", "shake", "spin", "flip", "muted", "checked"];
  let CUR_T = 0;
  function rimmed(svg, p) {   // a soft rim of light behind the video's star, so it separates from the background
    return CINE_ON && spec.star && p.name === spec.star ? `<circle cx="0" cy="-200" r="320" fill="url(#halo)" opacity="${(0.45 + 0.1 * Math.sin(CUR_T * 2)).toFixed(2)}"/><g class="pbody">${svg}</g>` : svg;
  }
  function stated(svg, p) {   // state time counts from when the state first appeared (so a broken boat stays broken)
    return OBJ_STATES.includes(p.state) ? withState(svg, p.state, CUR_T - (p.state_t0 ?? CUR_T)) : svg;
  }

  // living background: big soft coloured lights that drift and breathe, out-of-focus bokeh, slow parallax.
  // All gradients (no blur filters), so it costs almost nothing to render.
  const SPACE_BG = ["space_warp", "planet_view", "earth_orbit", "glow_dark", "alien_lights", "launch_dusk"];
  function ambient(s, t) {
    const eff = typeof s.effect === "string" ? s.effect : s.effect?.type;
    const burning = (s.props || []).some((p) => p.state === "burning") || ["fire_glow", "explosion"].includes(eff);
    const pal = burning ? ["aRed", "aGold", "aRed", "aPurple"]
      : s.light === "sunny" ? ["aGold", "aGold", "aTeal", "aGold"]
      : SPACE_BG.includes(s.background) ? ["aBlue", "aPurple", "aTeal", "aBlue"]
      : s.light === "dark" ? ["aBlue", "aPurple", "aBlue", "aBlue"]
      : ["aTeal", "aBlue", "aGold", "aPurple"];
    const dimK = s.light === "dark" ? 0.55 : s.light === "dim" ? 0.75 : 1;
    let out = "";
    const spots = [[260, 520, 620], [860, 760, 560], [420, 1300, 680], [820, 1600, 520]];
    spots.forEach(([x, y, r], k) => {
      const dx = Math.sin(t * 0.23 + k * 1.7) * 140, dy = Math.cos(t * 0.19 + k * 2.3) * 110;
      const br = (0.65 + 0.35 * Math.sin(t * 0.9 + k * 1.3)) * dimK;
      out += `<circle cx="${(x + dx).toFixed(0)}" cy="${(y + dy).toFixed(0)}" r="${(r * (0.92 + 0.08 * Math.sin(t * 0.6 + k))).toFixed(0)}" fill="url(#${pal[k]})" opacity="${br.toFixed(2)}"/>`;
    });
    for (let k = 0; k < 18; k++) {   // bokeh: soft discs at different depths, slower when further away
      const depth = 0.4 + (k % 3) * 0.3, r = 18 + ((k * 37) % 46) * depth;
      const x = ((k * 211 + t * 14 * depth) % 1240) - 80, y = ((k * 397 - t * 22 * depth) % 2080 + 2080) % 2080 - 80;
      out += `<circle cx="${x.toFixed(0)}" cy="${y.toFixed(0)}" r="${r.toFixed(0)}" fill="url(#bokeh)" opacity="${((0.25 + 0.35 * ((Math.sin(t * 1.3 + k) + 1) / 2)) * dimK).toFixed(2)}"/>`;
    }
    return out;
  }

  // never let a title card sit on top of the picture: if the subject reaches up into it, lift the card, then shrink it
  function dodgeCard() {
    const card = $("card");
    card.style.top = ""; card.style.transformOrigin = "";
    if (!card.textContent.trim() || parseFloat(card.style.opacity || "1") < 0.05) return;
    const c = card.getBoundingClientRect();
    let top = Infinity;
    document.querySelectorAll("#propsBack > g, #propsFront > g, #char > g").forEach((el) => {
      const r = (el.querySelector(".pbody") || el).getBoundingClientRect();   // the object itself, not its glow
      if (r.width > 1000 || r.height < 20) return;                 // full-screen overlays aren't subjects
      if (r.right < c.left + 20 || r.left > c.right - 20) return;  // not under the card
      top = Math.min(top, r.top);
    });
    if (top >= c.bottom + 16) return;
    // lift the card, but never above the section label; if there still isn't room, shrink it to fit
    const lab = $("label"), lb = lab.style.display !== "none" && lab.textContent.trim() ? lab.getBoundingClientRect().bottom + 10 : 70;
    const lifted = Math.max(lb, top - c.height - 16);
    card.style.top = lifted + "px";
    if (lifted === lb && top < lb + c.height + 16) {   // shrink from its top edge so it stays below the label
      card.style.transformOrigin = "50% 0";
      card.style.transform += ` scale(${Math.max(0.5, (top - lb - 16) / c.height).toFixed(3)})`;
    }
  }
  function dodgePopup() {   // a popup never covers the title card
    const pop = $("popup"), card = $("card");
    if (pop.style.display === "none" || !card.textContent.trim() || parseFloat(card.style.opacity || "1") < 0.05) return;
    const a = pop.getBoundingClientRect(), b = card.getBoundingClientRect();
    if (a.bottom < b.top || a.top > b.bottom || a.right < b.left || a.left > b.right) return;
    pop.style.top = (b.bottom + a.height / 2 + 24) + "px";
  }

  function shotAt(t) {
    const sh = spec.shots || [];
    for (let k = sh.length - 1; k >= 0; k--) if (t >= sh[k].start) return [k, sh[k]];
    return [-1, null];
  }

  // the scene's main subject, huge and glowing in the middle of the frame (no host): the "hero" shot
  function heroSvg(s, sl, sd) {
    const p = (s.props || [])[0] || ((s.symbols || [])[0] ? { name: s.symbols[0] } : null) || (spec.star ? { name: spec.star } : null);
    if (!p) return "";
    const grow = 1 + 0.07 * clamp(sl / Math.max(1, sd));
    const sway = Math.sin(sl * 1.6) * 2.5, bob = Math.sin(sl * 2.2) * 10;
    const body = stated((CINE_ON && CINE.personProp(p.name, sl, { action: p.action, state: p.state, st: sl, expr: p.expression, expression: p.expression, cover: p.cover })) || drawProp(p.name), p);
    const isPerson = CINE_ON && CINE.lookup && CINE.lookup(p.name);
    const sc = (isPerson ? 2.1 : 2.5) * grow;
    let rays = "";
    for (let k = 0; k < 14; k++) {
      const a = (k / 14) * 360 + sl * 12;
      rays += `<path d="M0,0 L-70,-1300 L70,-1300 Z" fill="#FFE2A0" opacity="${(0.05 + 0.03 * Math.sin(sl * 2 + k)).toFixed(3)}" transform="rotate(${a.toFixed(1)})"/>`;
    }
    let dots = "";
    for (let k = 0; k < 34; k++) {
      const x = (k * 151) % 1080, y = 1500 - ((sl * (40 + (k % 5) * 18) + k * 97) % 1300), r = 2 + (k % 4);
      dots += `<circle cx="${x}" cy="${y.toFixed(0)}" r="${r}" fill="#FFE7B0" opacity="${(0.25 + 0.35 * ((Math.sin(sl * 3 + k) + 1) / 2)).toFixed(2)}"/>`;
    }
    const sweepX = -600 + ((sl * 700) % 2400);
    const pulse = 0.55 + 0.2 * Math.sin(sl * 3.2);
    return `<defs><radialGradient id="heroglow" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#FFD98A" stop-opacity="${pulse.toFixed(2)}"/><stop offset=".45" stop-color="#F6A94A" stop-opacity=".18"/><stop offset="1" stop-color="#F6A94A" stop-opacity="0"/></radialGradient></defs>` +
      `<rect width="1080" height="1920" fill="#04050C" opacity=".32"/>` +
      `<g transform="translate(540,1000)">${rays}</g>` +
      `<circle cx="540" cy="1050" r="620" fill="url(#heroglow)"/>` + dots +
      `<ellipse cx="540" cy="1440" rx="${(300 * grow).toFixed(0)}" ry="40" fill="#000" opacity=".45"/>` +
      `<g transform="translate(540,${(1440 + bob).toFixed(1)}) rotate(${sway.toFixed(2)})"><g id="heroBody" data-grow="${grow.toFixed(4)}" data-sc="${sc.toFixed(3)}" transform="scale(${sc.toFixed(3)})" filter="url(#tex)">${body}</g></g>` +
      `<rect x="${sweepX.toFixed(0)}" y="-200" width="160" height="2400" fill="#FFFFFF" opacity=".06" transform="rotate(18,540,960)"/>`;
  }

  // bring drawn objects' layers to life (liquid sloshes, bubbles rise, the key part glows, parts move/spin/throb)
  function animateParts(t) {
    const root = document.getElementById("world");
    root.querySelectorAll(".part-liquid").forEach((g, k) => {
      for (const c of g.children) {
        const base = c.getAttribute("transform") || "";
        c.setAttribute("transform", `translate(${(Math.sin(t * 2.1 + k) * 14).toFixed(1)},${(Math.cos(t * 1.7 + k) * 5).toFixed(1)}) skewX(${(Math.sin(t * 2.1 + k) * 6).toFixed(2)}) ${base}`);
      }
    });
    root.querySelectorAll(".part-bubbles").forEach((g, k) => {
      [...g.children].forEach((c, j) => {
        const rise = (t * 55 + j * 37 + k * 11) % 140;
        c.setAttribute("transform", `translate(${(Math.sin(t * 3 + j) * 6).toFixed(1)},${(-rise).toFixed(1)}) ${c.getAttribute("transform") || ""}`);
        c.setAttribute("opacity", (1 - rise / 140).toFixed(2));
      });
    });
    root.querySelectorAll(".part-glow").forEach((g, k) => {
      const q = (Math.sin(t * 3.4 + k) + 1) / 2;
      g.style.filter = `brightness(${(1 + 0.35 * q).toFixed(2)}) saturate(${(1 + 0.3 * q).toFixed(2)})`;   // no blur filters: they make frames ~25x slower
      g.setAttribute("opacity", (0.8 + 0.2 * q).toFixed(2));
    });
    const around = (g, f) => { try { const b = g.getBBox(); const cx = b.x + b.width / 2, cy = b.y + b.height / 2; g.setAttribute("transform", `${f(cx, cy)} ${g.getAttribute("transform") || ""}`); } catch (e) { /* not rendered */ } };
    root.querySelectorAll(".part-spin").forEach((g, k) => around(g, (cx, cy) => `rotate(${((t * 120 + k * 40) % 360).toFixed(1)},${cx.toFixed(1)},${cy.toFixed(1)})`));
    root.querySelectorAll(".part-move").forEach((g, k) => g.setAttribute("transform", `translate(${(Math.sin(t * 2.6 + k) * 6).toFixed(1)},${(Math.sin(t * 3.3 + k) * 9).toFixed(1)}) ${g.getAttribute("transform") || ""}`));
    root.querySelectorAll(".part-pulse").forEach((g, k) => around(g, (cx, cy) => { const z = 1 + 0.07 * Math.max(0, Math.sin(t * 5 + k)); return `translate(${cx},${cy}) scale(${z.toFixed(3)}) translate(${-cx},${-cy})`; }));
  }
  window.setup = function (s) {
    spec = s;
    CINE_ON = s.style === "cinematic" && !!window.CINE;
    if (window.CINE) CINE.setCast(s.cast || {});
    window.CUSTOM_OBJ = s.objects || {};
    document.body.classList.toggle("cine", CINE_ON);
    words = s.words || [];
    buildChunks();
    computeRuns();
    curScene = -1;
    document.fonts && document.fonts.load('900 40px Inter');
  };

  window.renderAt = function (t) {
    CUR_T = t; stateUid = 0; window.__t = t;
    const i = sceneAt(t);
    if (i !== curScene) enterScene(i);
    const s = spec.scenes[i];
    const r0 = spec.scenes[runStart[i]];
    window.__blink = ((t + (runStart[i] * 0.37)) % 4.1) < 0.13;
    let rEnd = i; while (rEnd + 1 < spec.scenes.length && runStart[rEnd + 1] === runStart[i]) rEnd++;
    const local = t - r0.start, dur = spec.scenes[rEnd].end - r0.start;   // visual run time
    const lineLocal = t - s.start;                                        // this line's time
    const ch = s.character || {};
    let cpos = ch.position || "center";
    if (["stat", "quote", "big_text", "pie", "calendar", "timeline", "bars", "icon_grid", "equation", "gauge", "clock", "thermometer"].includes(s.card?.type) && cpos !== "hidden" && !cpos.startsWith("corner")) cpos = cpos === "left" ? "corner_left" : "corner";
    const pos = cpos === "hidden" ? null : (CHAR_POS[cpos] || CHAR_POS.center);
    const charX = pos ? pos[0] : null;

    // camera: a new framing about every 2.2 s (like a new shot), with a slow drift inside each shot, so the screen
    // never sits still. Wide shots cycle wide / medium / tight / pan framings; close-ups alternate push-in and pull-back.
    const [shotIdx, shotObj] = shotAt(t);
    const kind = shotObj ? shotObj.kind : "base";
    const shotLocal = shotObj ? t - shotObj.start : local, shotDur = shotObj ? shotObj.end - shotObj.start : dur;
    const isClose = CINE_ON && ((s.shot === "closeup" && kind !== "hero") || kind === "react" || kind === "tight");
    const SHOT = 2.2, seg = shotObj ? (shotIdx === 0 ? 0 : 1) : Math.floor(local / SHOT);
    const segT = shotObj ? shotLocal : local - seg * SHOT, sp = clamp(segT / (shotObj ? shotDur : SHOT));
    const hseed = hash((shotObj ? shotIdx : runStart[i]) * 7919 + 13 + seg);
    let k, fx, fy;
    if (kind === "tight") {
      k = 1.42 + 0.06 * sp; fx = 540; fy = 820;           // eyes fill the screen
    } else if (kind === "detail") {
      // extreme close-up on the front/top of the star (animals face right: their head and front paws)
      const animal = !!(window.ANIMALS_LIB && window.ANIMALS_LIB.ANIMALS[((s.props || [])[0] || {}).name || spec.star]);
      k = 2.0 + 0.14 * sp; fx = animal ? 720 : 540; fy = 860 + 30 * Math.sin(sp * Math.PI);
    } else if (kind === "hero") {
      // dramatic moves on the star: dive deep into it, or start inside it and pull out to reveal it
      const e = sp < 0.5 ? 2 * sp * sp : 1 - Math.pow(-2 * sp + 2, 2) / 2;
      k = hseed % 2 ? 1.0 + 0.55 * e : 1.6 - 0.6 * e; fx = 540; fy = 1000;
    } else if (isClose) {
      k = hseed % 2 ? 1.12 - 0.07 * sp : 1.0 + 0.09 * sp; fx = 540; fy = 960;
    } else {
      const frames = [[1.0, 540, 1100], [1.14, charX ?? 540, 1150], [1.26, charX ?? 540, 1080], [1.1, 420, 1150], [1.1, 660, 1150], [1.2, 540, 900]];
      const f = seg === 0 ? frames[0] : frames[1 + (hseed % (frames.length - 1))];
      k = f[0] * (1 + 0.035 * sp); fx = f[1] + ((hseed >> 4) % 2 ? 1 : -1) * 30 * (sp - 0.5); fy = f[2];
    }
    if (seg > 0 && segT < 0.18) k *= 1 + 0.04 * (1 - segT / 0.18);   // small punch on each new shot
    const whip = CINE_ON && seg > 0 && segT < 0.14 ? 1 - segT / 0.14 : 0;   // whip-pan into each new shot
    if (!CINE_ON) { k = 1 + 0.035 * clamp(local / Math.max(1, dur)); fx = 540; fy = 1300; }
    fx = clamp(fx, 540 / k, W - 540 / k); fy = clamp(fy, 960 / k, H - 960 / k);
    let sx = whip ? (hseed % 2 ? 1 : -1) * 140 * whip * whip : 0, sy = 0;
    if (s.effect === "shake" || s.effect?.type === "shake" || s.effect === "explosion") { const q = clamp(1 - local / 0.8); sx = Math.sin(local * 60) * 14 * q; sy = Math.cos(local * 50) * 10 * q; }
    $("world").setAttribute("transform", `translate(${(540 + sx).toFixed(1)},${(960 + sy).toFixed(1)}) scale(${k.toFixed(4)}) translate(${(-fx).toFixed(1)},${(-fy).toFixed(1)})`);

    HOOK_RUN = runStart[i] === 0;
    if (CINE_ON) {
      $("amb").innerHTML = ambient(s, t);
      // slow parallax: the backdrop drifts against the foreground, so the frame is never still
      $("bg").setAttribute("transform", `translate(${(Math.sin(t * 0.31) * 26).toFixed(1)},${(Math.cos(t * 0.27) * 16).toFixed(1)}) scale(1.05) translate(-27,-48)`);
    }
    const props = s.props || [];
    let back = "", front = "";
    props.forEach((p, k) => {
      const svg = propSvg(p, k, local, dur, charX);
      if (String(p.slot || "").startsWith("front") || p.slot === "center") front += svg; else back += svg;
    });
    $("propsBack").innerHTML = symbolsSvg(s, local, charX) + back;
    $("propsFront").innerHTML = front;
    const effType = typeof s.effect === "string" ? s.effect : s.effect?.type;
    $("propsBack").insertAdjacentHTML("beforeend", lightOverlay(s.light, t));   // under the host: the world is graded, Synaptic keeps his colour
    let streaks = "";
    if (whip > 0) for (let q = 0; q < 26; q++) streaks += `<rect x="${((q * 173) % 1300) - 110}" y="${(q * 79) % 1920}" width="${(260 + (q % 4) * 120) * whip}" height="${3 + (q % 3) * 2}" fill="#FFFFFF" opacity="${(0.35 * whip).toFixed(2)}"/>`;
    $("fxFront").innerHTML = streaks + effects(s, local, dur, true) + (CINE_ON ? CINE.effects(effType, local) + CINE.vignette : "");
    // (light is graded with overlays, not a full-frame CSS filter: filters make every frame ~10x slower)

    let walk = 0, cx = charX;
    // (no walk-in: the host is on screen and reacting from the very first frame)
    if (pos) {
      const blink = ((t + 0.7) % 3.7) < 0.12 ? 1 : 0;
      const enter = clamp(lineLocal / 0.25);
      const hop = i > 0 && (spec.scenes[i - 1].character?.position || "center") !== (ch.position || "center") ? (1 - easeOut(enter)) * 40 : 0;
      if (CINE_ON) {
        $("char").innerHTML = `<g transform="translate(${cx},${FEET - hop}) scale(${(pos[1] * 1.15).toFixed(3)})">${CINE.synaptic({ pose: ch.pose || "idle", expr: ch.expression || "neutral", t, walk, action: ch.action, state: ch.state, hold: ch.hold, st: lineLocal })}</g>`;
      } else {
        $("char").innerHTML = `<g transform="translate(${cx},${FEET - hop}) scale(${pos[1]})">${drawSynaptic({ pose: walk ? "idle" : (ch.pose || "idle"), expr: ch.expression || "neutral", costume: spec.costume, talk: talkAt(t), blink, t, walk })}</g>`;
      }
    } else $("char").innerHTML = "";

    if (s.card?.type === "clock") {
      const spd = parseFloat(s.card.speed) || 1;
      const sec = local * 6 * spd, min = local * 0.6 * spd * 20, hr = min / 12;
      const set = (id, a) => { const e = document.getElementById(id); if (e) e.setAttribute("transform", `rotate(${a.toFixed(1)})`); };
      set("sh", sec * 6); set("mh", min * 6 + 30); set("hh", hr * 6 + 300);
    }

    // cinematic close-up reaction shot (a close-up line, or a "react" cut inside any line)
    if (isClose) {
      $("bg").setAttribute("filter", "url(#cublur)");
      $("propsBack").innerHTML = ""; $("propsFront").innerHTML = "";
      const act = { expr: ch.expression || "neutral", t, action: ch.action, state: ch.state, hold: ch.hold, st: lineLocal };
      $("char").innerHTML = ch.who && ch.who !== "synaptic" ? CINE.closeupOf(ch.who, act) : CINE.synapticCloseup(act);
    } else if (CINE_ON && (kind === "hero" || kind === "detail")) {
      $("bg").setAttribute("filter", "url(#cublur)");
      $("propsBack").innerHTML = heroSvg(s, shotLocal, shotDur);
      $("propsFront").innerHTML = ""; $("char").innerHTML = "";
    } else if (CINE_ON && kind === "base" && segT < 0.7 && shotIdx > 0) {
      // rack focus: the backdrop starts soft and pulls into focus over 0.7 s
      $("bg").setAttribute("filter", `url(#${segT < 0.25 ? "rf1" : segT < 0.48 ? "rf2" : "rf3"})`);
    } else $("bg").removeAttribute("filter");
    const hideCard = CINE_ON && ["react", "tight"].includes(kind) && shotIdx !== 0;   // close-ups of the subject keep the headline
    const hb = document.getElementById("heroBody");
    if (hb) {   // fit the star to the frame whatever its drawn size, and keep it clear of a visible title card
      try {
        const b = hb.getBBox(), g = parseFloat(hb.dataset.grow) || 1;
        const cardOn = !hideCard && $("card").textContent.trim();
        const room = cardOn ? Math.min(800, 1440 - ($("card").getBoundingClientRect().bottom || 460) - 40) : 800;
        const fit = Math.min(Math.max(380, room) / Math.max(1, b.height), 860 / Math.max(1, b.width), 3.2) * g;
        hb.setAttribute("transform", `scale(${fit.toFixed(3)})`);
      } catch (e) { /* keep the default scale */ }
    }
    animateParts(t);

    // overlays
    const first = runStart[i] === 0;   // the hook: everything on screen from frame 1 (no fade-in, no blank start)
    const cardIn = first ? 1 : easeOutBack(clamp(local / 0.35));
    const card = $("card");
    card.style.transform = `translateX(-50%) scale(${((first ? 1 + 0.04 * Math.sin(t * 3) : 0.6 + 0.4 * cardIn)).toFixed(3)})`;
    card.style.opacity = hideCard ? "0" : first ? "1" : clamp(local / 0.2).toFixed(2);
    const cAt = s.card && s.card.at;
    if (cAt != null && !first) {   // the card slams in exactly on its word
      const ct = t - cAt;
      card.style.opacity = hideCard || ct < 0 ? "0" : clamp(ct / 0.12).toFixed(2);
      card.style.transform = `translateX(-50%) scale(${(ct < 0 ? 0.6 : 0.6 + 0.4 * easeOutBack(clamp(ct / 0.3))).toFixed(3)})`;
    }
    const cStart = cAt != null ? cAt : r0.start;
    if (s.card?.type === "gauge") {   // the gauge rolls up to its value, the number counts with it
      const v = Math.max(0, Math.min(100, parseFloat(s.card.value) || 0)), k = easeOut(clamp((t - cStart - 0.15) / 1.3));
      const vv = v * k, a0 = Math.PI * 0.8, a1 = Math.PI * 2.2, a = a0 + (a1 - a0) * vv / 100;
      const pt = (ang, r) => [(260 + r * Math.cos(ang)).toFixed(1), (260 + r * Math.sin(ang)).toFixed(1)];
      const arc = document.getElementById("gArc"), nd = document.getElementById("gNeedle"), num = document.getElementById("gNum");
      if (arc) arc.setAttribute("d", `M${pt(a0, 220).join(",")} A220,220 0 ${vv > 62.5 ? 1 : 0},1 ${pt(a, 220).join(",")}`);
      if (nd) { const q = pt(a, 170); nd.setAttribute("x2", q[0]); nd.setAttribute("y2", q[1]); }
      if (num && /^\d/.test(String(s.card.display || ""))) { const m = String(s.card.display).match(/^([\d.]+)(.*)$/); if (m) num.textContent = (k < 1 ? Math.round(parseFloat(m[1]) * k) : m[1]) + m[2]; }
    }
    if (s.card?.type === "equation") {   // the two compared things keep moving (bubbles rise, waves pulse)
      document.querySelectorAll("#card .eqpic").forEach((el) => { el.innerHTML = drawProp(el.dataset.n); });
    }
    if (s.card?.type === "list") {   // each word appears as it is spoken and is struck through on its word
      (s.card.items || []).forEach((it, k) => {
        const el = document.getElementById("li" + k), st = document.getElementById("ls" + k);
        if (!el) return;
        const at = it.at != null ? it.at : cStart + 0.2 + k * 0.35;
        el.style.opacity = t < at ? "0" : clamp((t - at) / 0.15).toFixed(2);
        el.style.transform = `translateX(${t < at ? -30 : (-30 * (1 - easeOut(clamp((t - at) / 0.25)))).toFixed(1)}px)`;
        if (st) st.style.width = it.strike_at != null && t >= it.strike_at ? (100 * easeOut(clamp((t - it.strike_at) / 0.3))).toFixed(0) + "%" : "0%";
        el.classList.toggle("struck", it.strike_at != null && t >= it.strike_at + 0.3);
      });
    }
    $("label").style.opacity = first ? "1" : clamp(local / 0.2).toFixed(2);

    const pop = $("popup");
    if (s.popup && s.popup.text && lineLocal > (s.popup.delay ?? 0.5)) {
      const pl = lineLocal - (s.popup.delay ?? 0.5);
      pop.style.display = "block";
      pop.textContent = s.popup.text.toUpperCase();
      pop.className = CINE_ON ? "popup cineglow" : "popup " + (s.popup.color || "red");
      const side = s.popup.position || (charX != null && charX > 540 ? "left" : charX != null && charX < 540 ? "right" : "center");
      pop.style.left = side === "left" ? "30%" : side === "right" ? "70%" : "50%";
      pop.style.top = (CINE_ON ? (s.shot === "closeup" ? 560 : 640) : side === "center" ? 640 : 1020) + "px";
      const pw = pop.offsetWidth || 400, want = side === "left" ? 324 : side === "right" ? 756 : 540;
      pop.style.left = Math.max(pw / 2 + 24, Math.min(1080 - pw / 2 - 24, want)) + "px";
      pop.style.transform = `translate(-50%,-50%) rotate(${CINE_ON ? 0 : (s.popup.rotate ?? -7)}deg) scale(${(pl < 0.3 ? easeOutBack(pl / 0.3) * 1.1 : 1).toFixed(3)})`;
    } else pop.style.display = "none";

    // captions
    let ci = -1;
    for (let k = 0; k < chunks.length; k++) {
      const st = words[chunks[k][0]].start;
      const en = k + 1 < chunks.length ? words[chunks[k + 1][0]].start : words[chunks[k].at(-1)].end + 0.5;
      if (t >= st - 0.02 && t < en) { ci = k; break; }
    }
    const cap = $("caption");
    if (CINE_ON && spec.captions !== true) ci = -1;
    if (ci >= 0) {
      cap.innerHTML = chunks[ci].map((j) => {
        const w = words[j], now = t >= w.start - 0.03 && t < (words[j + 1]?.start ?? w.end + 0.3);
        return `<span class="${now ? "now" : isHighlight(w.word, s) ? "hl" : ""}">${esc(w.word)}</span>`;
      }).join("");
      const ct = t - words[chunks[ci][0]].start;
      cap.style.transform = `translateX(-50%) scale(${(ct < 0.12 ? 0.9 + ct / 1.2 : 1).toFixed(3)})`;
      // middle of the screen normally; below the host when a tall data card fills the top half
      if (CINE_ON) cap.style.top = "1515px";   // always low, below everything, clear of cards
    } else cap.innerHTML = "";

    if (CINE_ON) { dodgeCard(); dodgePopup(); }
    $("progress").style.width = (clamp(t / spec.duration) * 100).toFixed(2) + "%";

    // soft dip between visuals (cinematic)
    if (CINE_ON) {
      const runEnd = spec.scenes[rEnd].end, last = rEnd === spec.scenes.length - 1;
      const dIn = 1 - clamp(local / 0.22), dOut = last ? 0 : clamp((t - (runEnd - 0.12)) / 0.12);
      $("dip").style.opacity = (i === 0 ? 0 : Math.max(dIn, dOut) * 0.85).toFixed(2);
      const wm = 0;   // no end card: the last line flows straight back into the hook when the Short replays
      $("wordmark").style.opacity = wm.toFixed(2);
      if (wm > 0) { card.style.opacity = (parseFloat(card.style.opacity || 1) * (1 - wm)).toFixed(2); $("label").style.opacity = (1 - wm).toFixed(2); }
      const tt = document.querySelector("#card.headline .title");
      if (tt) tt.style.textShadow = `0 0 ${(22 + 8 * Math.sin(t * 2.4)).toFixed(1)}px rgba(246,201,107,.85), 0 0 60px rgba(246,201,107,.4)`;
    }
  };
})();
