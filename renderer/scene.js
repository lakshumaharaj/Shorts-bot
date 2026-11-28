// Timeline + per-frame renderer. window.setup(spec); window.renderAt(t)
(function () {
  const W = 1080, H = 1920, FEET = 1560;
  const SLOTS = {
    back_left: [210, 1300, 0.55], back_center: [540, 1300, 0.55], back_right: [870, 1300, 0.55],
    front_left: [190, FEET, 0.95], front_right: [890, FEET, 0.95], center: [540, FEET, 1.05],
    sky_left: [220, 860, 0.8], sky_center: [540, 760, 0.85], sky_right: [860, 860, 0.8],
  };
  const CHAR_POS = { center: [540, 1], left: [330, 1], right: [750, 1], corner: [860, 0.62], corner_left: [220, 0.62], hidden: null };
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
      fitText(tt, 880, 120, 92, 56);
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
    $("bg").innerHTML = drawBackground(s.background, s.mood, hash(s.background + i) + 3);
    buildCard(s);
    curScene = i;
  }

  function propSvg(p, i, local, sceneDur, charX) {
    let [x, y, sc] = SLOTS[p.slot] || SLOTS.back_right;
    const bigBuilding = p.label && p.name === "building";
    sc *= (p.scale || 1) * (bigBuilding ? 2.0 : 1);
    if (bigBuilding && charX != null && Math.abs(x - charX) < 300) x = charX <= 540 ? Math.max(x, charX + 330) : Math.min(x, charX - 330);
    // keep front props from sitting on top of the character
    if ((p.slot === "front_left" || p.slot === "front_right") && charX != null && Math.abs(x - charX) < 260) x = charX < 540 ? x + 120 : x - 120;
    const count = Math.max(1, Math.min(14, p.count || 1));
    const anim = p.anim || "pop";
    const delay = (p.delay ?? 0.15 + i * 0.25);
    const lt = local - delay;
    if (lt < 0 && anim !== "none" && anim !== "float") return "";
    let out = "";
    const spread = count > 1 ? Math.min(150, 760 / count) * (sc / 0.6) : 0;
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
      }
      if (s <= 0.01) continue;
      let sign = "";
      if (p.label && k === 0) {
        const L = esc(String(p.label).toUpperCase().slice(0, 26)), w = Math.max(160, L.length * 24 + 50);
        sign = `<g transform="translate(0,${p.label_y ?? (p.name === "building" ? -330 : -250)})"><rect x="${-w / 2}" y="-34" width="${w}" height="56" rx="8" fill="#2B2420" opacity=".92"/><text x="0" y="5" text-anchor="middle" font-family="Inter" font-weight="800" font-size="34" fill="#FFCD3C">${L}</text></g>`;
      }
      out += `<g transform="translate(${px.toFixed(1)},${py.toFixed(1)}) rotate(${rot.toFixed(1)}) scale(${s.toFixed(3)})" opacity="${op}">${drawProp(p.name)}${sign}</g>`;
    }
    return out;
  }

  function effects(s, local, dur, front) {
    const e = s.effect;
    if (!e) return "";
    const type = typeof e === "string" ? e : e.type;
    const color = (typeof e === "object" && e.color) || "#5B3A1E";
    let out = "";
    if (!front) return "";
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

  window.setup = function (s) {
    spec = s;
    words = s.words || [];
    buildChunks();
    computeRuns();
    curScene = -1;
    document.fonts && document.fonts.load('900 40px Inter');
  };

  window.renderAt = function (t) {
    const i = sceneAt(t);
    if (i !== curScene) enterScene(i);
    const s = spec.scenes[i];
    const r0 = spec.scenes[runStart[i]];
    let rEnd = i; while (rEnd + 1 < spec.scenes.length && runStart[rEnd + 1] === runStart[i]) rEnd++;
    const local = t - r0.start, dur = spec.scenes[rEnd].end - r0.start;   // visual run time
    const lineLocal = t - s.start;                                        // this line's time
    const ch = s.character || {};
    let cpos = ch.position || "center";
    if (["stat", "quote", "big_text"].includes(s.card?.type) && cpos !== "hidden" && !cpos.startsWith("corner")) cpos = cpos === "left" ? "corner_left" : "corner";
    const pos = CHAR_POS[cpos] || CHAR_POS.center;
    const charX = pos ? pos[0] : null;

    // camera: slow push-in per scene + optional shake
    let cam = 1 + 0.035 * clamp(local / Math.max(1, dur));
    let sx = 0, sy = 0;
    if (s.effect === "shake" || s.effect?.type === "shake" || s.effect === "explosion") { const k = clamp(1 - local / 0.8); sx = Math.sin(local * 60) * 14 * k; sy = Math.cos(local * 50) * 10 * k; }
    $("world").setAttribute("transform", `translate(${540 + sx},${1300 + sy}) scale(${cam.toFixed(4)}) translate(-540,-1300)`);

    const props = s.props || [];
    let back = "", front = "";
    props.forEach((p, k) => {
      const svg = propSvg(p, k, local, dur, charX);
      if (String(p.slot || "").startsWith("front") || p.slot === "center") front += svg; else back += svg;
    });
    $("propsBack").innerHTML = back;
    $("propsFront").innerHTML = front;
    $("fxFront").innerHTML = effects(s, local, dur, true);

    let walk = 0, cx = charX;
    if (pos && i === 0 && t < 1.0) { const k = easeOut(clamp(t / 1.0)); cx = -160 + (charX + 160) * k; walk = (1 - k) > 0.02 ? Math.sin(t * 16) * 11 : 0; }
    if (pos) {
      const blink = ((t + 0.7) % 3.7) < 0.12 ? 1 : 0;
      const enter = clamp(lineLocal / 0.25);
      const hop = i > 0 && (spec.scenes[i - 1].character?.position || "center") !== (ch.position || "center") ? (1 - easeOut(enter)) * 40 : 0;
      $("char").innerHTML = `<g transform="translate(${cx},${FEET - hop}) scale(${pos[1]})">${drawSynaptic({ pose: walk ? "idle" : (ch.pose || "idle"), expr: ch.expression || "neutral", costume: spec.costume, talk: talkAt(t), blink, t, walk })}</g>`;
    } else $("char").innerHTML = "";

    // overlays
    const cardIn = easeOutBack(clamp(local / 0.35));
    const card = $("card");
    card.style.transform = `translateX(-50%) scale(${(0.6 + 0.4 * cardIn).toFixed(3)})`;
    card.style.opacity = clamp(local / 0.2).toFixed(2);
    $("label").style.opacity = clamp(local / 0.2).toFixed(2);

    const pop = $("popup");
    if (s.popup && s.popup.text && lineLocal > (s.popup.delay ?? 0.5)) {
      const pl = lineLocal - (s.popup.delay ?? 0.5);
      pop.style.display = "block";
      pop.textContent = s.popup.text.toUpperCase();
      pop.className = "popup " + (s.popup.color || "red");
      const side = s.popup.position || (charX != null && charX > 540 ? "left" : charX != null && charX < 540 ? "right" : "center");
      pop.style.left = side === "left" ? "30%" : side === "right" ? "70%" : "50%";
      pop.style.top = (side === "center" ? 640 : 1020) + "px";
      pop.style.transform = `translate(-50%,-50%) rotate(${s.popup.rotate ?? -7}deg) scale(${(pl < 0.3 ? easeOutBack(pl / 0.3) * 1.1 : 1).toFixed(3)})`;
    } else pop.style.display = "none";

    // captions
    let ci = -1;
    for (let k = 0; k < chunks.length; k++) {
      const st = words[chunks[k][0]].start;
      const en = k + 1 < chunks.length ? words[chunks[k + 1][0]].start : words[chunks[k].at(-1)].end + 0.5;
      if (t >= st - 0.02 && t < en) { ci = k; break; }
    }
    const cap = $("caption");
    if (ci >= 0) {
      cap.innerHTML = chunks[ci].map((j) => {
        const w = words[j];
        return `<span class="${isHighlight(w.word, s) ? "hl" : ""}">${esc(w.word)}</span>`;
      }).join(" ");
      const ct = t - words[chunks[ci][0]].start;
      cap.style.transform = `translateX(-50%) scale(${(ct < 0.12 ? 0.9 + ct / 1.2 : 1).toFixed(3)})`;
    } else cap.innerHTML = "";

    $("progress").style.width = (clamp(t / spec.duration) * 100).toFixed(2) + "%";
  };
})();
