/* Andaaz Se — front-end. Vanilla JS + GSAP/ScrollTrigger + Lenis. Every visual is fed by real data from the API. */
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (t) => { t = Math.max(0, Math.round(t || 0)); return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`; };
  const dur = (m) => !m ? "" : m < 90 ? `~${Math.round(m)} min` : m < 1440 ? `~${Math.round(m / 60)} hrs` : `~${Math.round(m / 1440)} days`;
  const icon = (id, cls = "ic") => `<svg class="${cls}"><use href="#i-${id}"/></svg>`;
  const api = async (u, o) => { const r = await fetch(u, o); if (!r.ok) { const e = new Error((await r.json().catch(() => ({}))).detail || r.statusText); e.status = r.status; throw e; } return r; };
  const hasGsap = !!window.gsap;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const DEMO = "ab8b2a735af4"; // gajar ka halwa — used for the "how it works" panels

  // ------------------------------------------------------------------ smooth scroll + nav
  let lenis = null;
  if (window.Lenis && !reduce) {
    lenis = new Lenis({ lerp: 0.085, smoothWheel: true });
    if (hasGsap) { lenis.on("scroll", ScrollTrigger.update); gsap.ticker.add((t) => lenis.raf(t * 1000)); gsap.ticker.lagSmoothing(0); }
    else { const raf = (t) => { lenis.raf(t); requestAnimationFrame(raf); }; requestAnimationFrame(raf); }
  }
  $$('a[href^="#"]').forEach((a) => a.addEventListener("click", (e) => {
    const id = a.getAttribute("href"); if (id.length < 2) return;
    const el = $(id); if (!el) return; e.preventDefault();
    lenis ? lenis.scrollTo(el, { offset: id === "#top" ? 0 : -20, duration: 1.5 }) : el.scrollIntoView({ behavior: "smooth" });
  }));
  // Serving-suggestion photos (Unsplash) matched to each dish by name; step photos always come from the cook's video.
  const U = (id, w = 640) => `https://images.unsplash.com/photo-${id}?w=${w}&q=75&auto=format&fit=crop`;
  const FOOD = [[/gajar|carrot/i, "1517244683847-7456b63c5969"], [/chai|tea/i, "1761483281417-778013dc0177"], [/chhole|chole|chana/i, "1788602564560-9bcbf0f9acb6"],
    [/karachi|bombay|halwa|barfi|mithai/i, "1758910536889-43ce7b3199fd"], [/amla|candy/i, "1685265186439-9f1f2f566eda"]];
  const foodFor = (title, w) => U((FOOD.find(([rx]) => rx.test(title)) || [0, "1742281257687-092746ad6021"])[1], w);

  // the page turns dark for the architecture chapter; nav highlights the section in view
  const themeIO = new IntersectionObserver((es) => es.forEach((e) => {
    if (!e.isIntersecting) return;
    document.body.classList.toggle("dark", e.target.dataset.theme === "dark");
    $$("#navLinks a").forEach((a) => a.classList.toggle("on", a.getAttribute("href") === "#" + e.target.id));
  }), { rootMargin: "-50% 0px -49% 0px" });
  $$("main section[data-theme]").forEach((s) => themeIO.observe(s));

  if (hasGsap && !reduce) {
    document.documentElement.classList.add("js");
    gsap.registerPlugin(ScrollTrigger);
    gsap.to(".banner .reveal, .tiles .reveal", { opacity: 1, y: 0, duration: 1.3, ease: "expo.out", stagger: 0.09, delay: 0.15 });
    ScrollTrigger.batch(".reveal:not(.banner .reveal):not(.tiles .reveal)", { start: "top 88%",
      onEnter: (els) => gsap.to(els, { opacity: 1, y: 0, duration: 1.1, ease: "expo.out", stagger: 0.08, overwrite: true }) });
  }

  // ------------------------------------------------------------------ manifesto: words light up as you read
  (() => {
    const m = $("#manifesto"); if (!m) return;
    const wrap = (node) => {
      [...node.childNodes].forEach((n) => {
        if (n.nodeType === 3) {
          const frag = document.createDocumentFragment();
          n.textContent.split(/(\s+)/).forEach((w) => { if (!w) return; if (/^\s+$/.test(w)) frag.append(w); else { const s = document.createElement("span"); s.className = "w"; s.textContent = w; frag.append(s); } });
          n.replaceWith(frag);
        } else wrap(n);
      });
    };
    wrap(m);
    const words = $$(".w", m);
    if (reduce) { words.forEach((w) => w.classList.add("on")); return; }
    const upd = () => {
      const r = m.getBoundingClientRect(), vh = innerHeight;
      const p = Math.min(1, Math.max(0, (vh * 0.82 - r.top) / (r.height + vh * 0.25)));
      const k = Math.round(p * words.length);
      words.forEach((w, i) => w.classList.toggle("on", i < k));
    };
    addEventListener("scroll", upd, { passive: true }); upd();
  })();

  // ------------------------------------------------------------------ hero: cycle real decoded moments
  // Every value shown here comes from a real decoded recipe: the agent's vague_moments, the
  // Transcribe segment playing at that second, and the vision note for the nearest frame.
  const MOMENTS = [];
  const BOXES = [[30, 40, 40, 40], [44, 30, 34, 46], [24, 44, 44, 38], [34, 36, 36, 44]];
  const near = (arr, t, k = "t") => arr.reduce((a, b) => (Math.abs(b[k] - t) < Math.abs(a[k] - t) ? b : a), arr[0] || {});
  const CONF_W = { high: "sure", medium: "likely", low: "check" };
  async function loadMoments() {
    const items = await (await api("/api/recipes")).json();
    await Promise.all(items.slice(0, 5).map(async (it) => {
      try {
        const [R, ev] = await Promise.all([api(`/api/recipe/${it.id}`).then((r) => r.json()), api(`/api/evidence/${it.id}`).then((r) => r.json())]);
        const v = (R.vague_moments || [])[0]; if (!v) return;
        const seg = (ev.transcript || []).find((s) => v.t >= s.start - 1 && v.t <= s.end + 1) || near(ev.transcript || [], v.t, "start");
        const parts = (seg.text || "").split("।").map((x) => x.trim()).filter(Boolean);
        const said = parts.length ? parts[Math.min(parts.length - 1, Math.floor(((v.t - seg.start) / Math.max(1, seg.end - seg.start)) * parts.length))] : "";
        const f = near(ev.frames || [], v.t);
        MOMENTS.push({ id: it.id, file: R.title, t: Math.round(v.t), phrase: v.phrase, said: said.slice(0, 48),
          means: v.meaning.length > 34 ? v.meaning.slice(0, 32).trim() + "…" : v.meaning, conf: CONF_W[v.confidence] || v.confidence,
          seen: [f.utensil && f.utensil !== "none" ? f.utensil : null, f.gesture || f.action].filter(Boolean).join(" · ").slice(0, 46) });
      } catch { /* skip a recipe that fails to load */ }
    }));
    MOMENTS.sort((a, b) => (a.id === DEMO ? -1 : b.id === DEMO ? 1 : 0));
  }
  let mi = 0, typeT = null;
  function showMoment(i) {
    if (!MOMENTS.length) return;
    const m = MOMENTS[i % MOMENTS.length], img = $("#shotImg");
    img.classList.add("fade");
    const next = new Image(); next.src = `/api/frame/${m.id}/${m.t}`;
    next.onload = () => { img.src = next.src; img.classList.remove("fade"); };
    $("#shotTitle").textContent = m.file;
    $("#shotTime").textContent = fmt(m.t);
    $("#shotBoxLabel").textContent = m.seen || "hands · gesturing";
    const [l, t, w, h] = BOXES[i % BOXES.length]; Object.assign($("#shotBox").style, { left: l + "%", top: t + "%", width: w + "%", height: h + "%" });
    clearInterval(typeT); const said = $("#shotSaid"); said.textContent = ""; let k = 0;
    typeT = setInterval(() => { said.textContent = m.said.slice(0, ++k); if (k >= m.said.length) clearInterval(typeT); }, 55);
    const out = [$("#shotPhrase"), $("#shotMeans"), $("#shotConf")];
    if (hasGsap && !reduce) gsap.fromTo(out, { y: 10, opacity: 0 }, { y: 0, opacity: 1, duration: 0.7, ease: "expo.out", stagger: 0.08, delay: 0.5 });
    $("#shotPhrase").textContent = m.phrase; $("#shotMeans").textContent = m.means;
    const c = $("#shotConf"); c.textContent = m.conf; c.className = `conf ${m.conf}`;
  }
  loadMoments().then(() => { showMoment(0); setInterval(() => !document.hidden && showMoment(++mi), 5200); }).catch(() => {});

  // ------------------------------------------------------------------ how it works: four panels from one real run
  const TITLES = ["transcript.json · Amazon Transcribe", "frames.json · vision model", "agent trace · Strands", "recipe card · Translate · Polly · S3"];
  let howI = -1, traceTimer = null;
  function setHow(i) {
    if (i === howI) return; howI = i;
    $$("#howSteps li").forEach((li) => li.classList.toggle("on", +li.dataset.i === i));
    $$(".pv").forEach((p) => p.classList.toggle("on", +p.dataset.i === i));
    $("#panelTitle").textContent = TITLES[i];
    if (i === 2) playTrace();
  }
  // click a step, or let it auto-advance every 6 s while the section is on screen
  let howAuto = null, howVisible = false;
  function howCycle() {
    clearTimeout(howAuto); const bar = $("#howBar");
    if (bar && hasGsap) gsap.fromTo(bar, { width: "0%" }, { width: "100%", duration: 6, ease: "none" });
    howAuto = setTimeout(() => { if (howVisible) setHow((howI + 1) % 4); howCycle(); }, 6000);
  }
  $$("#howSteps li").forEach((li) => li.addEventListener("click", () => { setHow(+li.dataset.i); howCycle(); }));
  new IntersectionObserver(([e]) => { howVisible = e.isIntersecting; if (howVisible) howCycle(); }, { threshold: 0.35 }).observe($("#how"));
  setHow(0);

  function playTrace() {
    const lines = $$("#pvReason .trace div"); clearTimeout(traceTimer);
    lines.forEach((l) => l.classList.remove("in"));
    lines.forEach((l, k) => (traceTimer = setTimeout(() => l.classList.add("in"), 140 + k * 260)));
  }

  Promise.all([api(`/api/evidence/${DEMO}`).then((r) => r.json()), api(`/api/recipe/${DEMO}`).then((r) => r.json())]).then(([ev, R]) => {
    // 01 Listen — split Transcribe segments into sentences, highlight the vague phrases
    const lines = [];
    (ev.transcript || []).forEach((s) => {
      const parts = s.text.split("।").map((x) => x.trim()).filter(Boolean), total = parts.reduce((a, p) => a + p.length, 0) || 1;
      let t = s.start; parts.forEach((p) => { lines.push({ t, p }); t += ((s.end - s.start) * p.length) / total; });
    });
    const vagueRx = /(थोड़ा घी|थोड़ी जरूरत पड़ती चीनी|थोड़ी|थोड़ा|बराबर)/g;
    $("#pvListen").innerHTML = lines.slice(0, 8).map((l) => `<div class="tline${/थोड़ा घी/.test(l.p) ? " hot" : ""}"><time>${fmt(l.t)}</time><p>${esc(l.p).replace(vagueRx, "<mark>$1</mark>")}</p></div>`).join("")
      + `<div class="pv-foot"><span class="chip o">IdentifyMultipleLanguages</span><span class="chip">hi-IN + en-IN</span><span class="chip">${lines.length} phrases · ${fmt((ev.transcript.at(-1) || {}).end)}</span></div>`;

    // 02 Watch — real frames around the "thoda ghee" moment + the vision note for 0:18
    const F = ev.frames || [], pick = [6, 10, 14, 18, 22, 30].map((t) => F.reduce((a, b) => (Math.abs(b.t - t) < Math.abs(a.t - t) ? b : a), F[0] || { t }));
    const hot = pick[3] || {};
    const lab = ev.labels && Object.keys(ev.labels).length ? Object.values(ev.labels).flat().filter((v, i, a) => a.indexOf(v) === i).slice(0, 6) : null;
    $("#pvWatch").innerHTML = `<div class="fgrid">${pick.map((f) => `<div class="fcell${f === hot ? " hot" : ""}"><img src="/api/frame/${DEMO}/${f.t}" alt="" loading="lazy"><time>${fmt(f.t)}</time></div>`).join("")}</div>
      <div class="fnote"><b>Frame ${fmt(hot.t)}</b> — what the vision model wrote down
        <dl><dt>action</dt><dd>${esc(hot.action || "—")}</dd><dt>gesture</dt><dd>${esc(hot.gesture || "—")}</dd><dt>utensil</dt><dd>${esc(hot.utensil || "—")}</dd><dt>ingredient</dt><dd>${esc(hot.ingredient || "—")}</dd></dl></div>
      <div class="pv-foot">${lab ? `<span class="chip o">Amazon Rekognition</span>${lab.map((l) => `<span class="chip">${esc(l)}</span>`).join("")}` : `<span class="chip">${F.length} frames · one every 2 s</span><span class="chip">gesture · utensil · heat · food state</span>`}</div>`;

    // 03 Reason — the agent's decisions, straight from the recipe it produced
    const V = R.vague_moments || [];
    const tl = [
      `<span class="c"># Strands agent · structured_output=Recipe</span>`,
      `<span class="k">read</span>   transcript   <span class="r">${(ev.transcript || []).length} segments</span> <span class="c">hi-IN</span>`,
      `<span class="k">read</span>   frames       <span class="r">${F.length} notes</span> <span class="c">every 2 s</span>`,
      ...V.flatMap((v) => [
        `<span class="k">match</span>  <span class="s">"${esc(v.phrase)}"</span> @${fmt(v.t)}`,
        `       <span class="c">${esc(v.evidence)}</span>`,
        `<span class="k">decide</span> <span class="r">${esc(v.meaning)}</span>  <span class="c">confidence=${esc(v.confidence)}</span>`,
      ]),
      `<span class="k">output</span> <span class="r">Recipe("${esc(R.title)}", ${R.ingredients.length} ingredients, ${R.steps.length} steps)</span>`,
    ];
    $("#pvReason").innerHTML = `<div class="trace">${tl.map((l) => `<div>${l}</div>`).join("")}</div>`;
    if (howI === 2) playTrace();

    // 04 Deliver — the card and what AWS adds on top
    const st = R.steps[1] || R.steps[0];
    $("#pvDeliver").innerHTML = `<div class="mini">
      <div class="mini-card"><h4>${esc(R.title)}</h4><span class="dev">${esc(R.title_hi || "")}</span>
        <ul class="mini-ing">${R.ingredients.slice(0, 5).map((i) => `<li><span>${esc(i.name)}</span><b>${esc(i.display)}</b></li>`).join("")}</ul>
        <div class="mini-step" style="margin-top:12px"><img src="/api/frame/${DEMO}/${st.t_start}" alt=""><span>${st.n}. ${esc(st.instruction)}</span></div></div>
      <div class="mini-actions">
        <div class="mini-act">${icon("spark")}<div><b>हिंदी recipe card</b><small>Amazon Translate</small></div></div>
        <div class="mini-act">${icon("volume")}<div><b>Every step read aloud</b><small>Amazon Polly · neural hi-IN voice</small></div></div>
        <div class="mini-act">${icon("share")}<div><b>Private share link</b><small>Amazon S3 · expires in 7 days</small></div></div>
        <div class="mini-act">${icon("scan")}<div><b>Step photos double-checked</b><small>Amazon Rekognition</small></div></div>
        <div class="mini-act">${icon("download")}<div><b>Scales to any servings</b><small>PDF with photos from her video</small></div></div>
      </div></div>`;
  }).catch((e) => console.warn("demo panels", e));

  // ------------------------------------------------------------------ architecture diagram (live status)
  const NODES = {
    browser: { x: 30, y: 231, t: "Browser", s: "upload · live status" },
    api: { x: 215, y: 231, t: "API server", s: "FastAPI · job runner" },
    s3: { x: 405, y: 120, t: "Amazon S3", s: "private media bucket", aws: "s3" },
    ffmpeg: { x: 405, y: 342, t: "ffmpeg", s: "audio + frames / 2 s" },
    transcribe: { x: 605, y: 120, t: "Amazon Transcribe", s: "hi-IN + en-IN, timestamps", aws: "transcribe" },
    vision: { x: 605, y: 342, t: "Vision model", s: "gestures · utensils · heat", llm: true },
    agent: { x: 805, y: 231, t: "Strands agent", s: "look_closer · typed Recipe", llm: true },
    rekognition: { x: 1010, y: 24, t: "Amazon Rekognition", s: "step-photo labels", aws: "rekognition" },
    translate: { x: 1010, y: 124, t: "Amazon Translate", s: "Hindi recipe card", aws: "translate" },
    polly: { x: 1010, y: 224, t: "Amazon Polly", s: "neural hi-IN voice", aws: "polly" },
    pdf: { x: 1010, y: 324, t: "Recipe card", s: "PDF · scales servings" },
    share: { x: 1010, y: 424, t: "S3 pre-signed link", s: "expires in 7 days", aws: "s3" },
  };
  const W = 170, H = 60;
  const EDGES = [["browser", "api"], ["api", "s3"], ["api", "ffmpeg"], ["s3", "transcribe"], ["ffmpeg", "vision"], ["transcribe", "agent"], ["vision", "agent"],
    ["agent", "rekognition"], ["agent", "translate"], ["agent", "polly"], ["agent", "pdf"], ["pdf", "share", "v"]];
  function drawArch(status = {}, provider = "") {
    const svg = $("#archSvg"), ns = "http://www.w3.org/2000/svg";
    const groups = [[15, 205, "client"], [390, 195, "ingest"], [590, 395, "understand"], [995, 190, "deliver"]];
    let html = groups.map(([x, w, l]) => `<rect class="grp" x="${x}" y="8" width="${w}" height="504" rx="18"/><text class="grp-l" x="${x + 16}" y="32">${l}</text>`).join("");
    EDGES.forEach(([a, b, v], k) => {
      const A = NODES[a], B = NODES[b];
      const d = v ? `M${A.x + W / 2} ${A.y + H} L${B.x + W / 2} ${B.y}`
        : (() => { const x1 = A.x + W, y1 = A.y + H / 2, x2 = B.x, y2 = B.y + H / 2, m = (x1 + x2) / 2; return `M${x1} ${y1} C${m} ${y1}, ${m} ${y2}, ${x2} ${y2}`; })();
      html += `<path id="e${k}" class="edge${B.aws || A.aws ? " hot" : ""}" d="${d}"/>`;
      html += `<circle class="pkt" r="3.2"><animateMotion dur="${2.2 + (k % 3) * 0.4}s" begin="${(k * 0.37) % 2.4}s" repeatCount="indefinite" keyPoints="0;1" keyTimes="0;1" calcMode="spline" keySplines=".5 0 .5 1"><mpath href="#e${k}"/></animateMotion></circle>`;
    });
    Object.entries(NODES).forEach(([k, n]) => {
      const sub = n.llm ? (provider === "bedrock" ? "Amazon Bedrock" : "Bedrock-ready · Gemini now") : n.s;
      const st = n.aws ? (status[n.aws] ? "ok" : "off") : "";
      html += `<g class="node${n.aws ? " aws" : ""}" data-k="${k}"><rect x="${n.x}" y="${n.y}" width="${W}" height="${H}" rx="12"/>
        <text class="t1" x="${n.x + 14}" y="${n.y + 26}">${esc(n.t)}</text><text class="t2" x="${n.x + 14}" y="${n.y + 44}">${esc(sub)}</text>
        ${st ? `<circle class="stat ${st}" cx="${n.x + W - 14}" cy="${n.y + 14}" r="4"><title>${st === "ok" ? "live" : "needs IAM permission"}</title></circle>` : ""}</g>`;
    });
    svg.innerHTML = html;
    if (!$(".legend")) $("#diagram").insertAdjacentHTML("afterend", `<div class="legend"><span><i style="background:#22c55e"></i>live on this server</span><span><i style="background:#6b7280"></i>wired up · waiting on IAM permission</span><span><i style="background:#ff9900"></i>data flow</span></div>`);
  }
  drawArch();
  api("/api/meta").then((r) => r.json()).then((m) => drawArch(m.aws || {}, m.provider)).catch(() => {});

  // ------------------------------------------------------------------ toast
  const toast = (msg, ms = 3600) => { const t = $("#toast"); t.textContent = msg; t.hidden = false; clearTimeout(toast._t); toast._t = setTimeout(() => (t.hidden = true), ms); };

  // ------------------------------------------------------------------ library
  async function loadLibrary() {
    const grid = $("#libGrid");
    try {
      const items = await (await api("/api/recipes")).json();
      if (!items.length) { grid.innerHTML = `<div class="lib-empty">No recipes yet — decode the first one below.</div>`; return; }
      grid.innerHTML = items.map((r, k) => `
        <button class="rcard" data-id="${r.id}">
          <div class="rcard-img"><div class="food" style="background-image:url('${foodFor(r.title)}')"></div>
            ${k === 0 ? `<span class="rcard-badge">Just decoded</span>` : ""}
            <span class="rcard-frame" title="From the cook's video"><img src="${r.thumb}" alt="" loading="lazy"></span></div>
          <div class="rcard-body"><h3>${esc(r.title)}</h3>${r.title_hi ? `<span class="dev">${esc(r.title_hi)}</span>` : ""}
            <span class="rcard-conf"><span class="dots">${[0, 1, 2, 3, 4].map((i) => `<i class="${i < r.decoded ? "on" : ""}"></i>`).join("")}</span>${r.decoded} andaaz decoded</span>
            ${r.minutes ? `<span class="rcard-time">${dur(r.minutes).replace("~", "")}<small>total time</small></span>` : ""}
            <span class="rcard-meta">${r.ingredients} ingredients · ${r.steps} steps</span>
            <span class="btn btn-yellow btn-sm">Cook this</span></div>
        </button>`).join("");
      $("#quad").innerHTML = items.slice(0, 4).map((r) => `<a href="#/r/${r.id}" data-id="${r.id}"><div class="qimg" style="background-image:url('${foodFor(r.title, 360)}')"></div><span>${esc(r.title)}</span></a>`).join("");
      $$("#quad a").forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); openRecipe(a.dataset.id, e); }));
      $$(".rcard", grid).forEach((c) => c.addEventListener("click", (e) => openRecipe(c.dataset.id, e)));
      if (hasGsap && !reduce) gsap.from(".rcard", { y: 40, opacity: 0, duration: 1, ease: "expo.out", stagger: 0.07, scrollTrigger: { trigger: grid, start: "top 88%" } });
    } catch { grid.innerHTML = `<div class="lib-empty">Couldn’t reach the server.</div>`; }
  }
  loadLibrary();

  // ------------------------------------------------------------------ upload + tracker
  const drop = $("#drop"), file = $("#file");
  ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", (e) => { const f = e.dataTransfer.files[0]; if (f) upload(f); });
  file.addEventListener("change", () => file.files[0] && upload(file.files[0]));

  function upload(f) {
    if (!/^video\//.test(f.type) && !/\.(mp4|mov|m4v|webm|mkv)$/i.test(f.name)) return toast("Please choose a video file");
    const prog = $(".drop-progress", drop), bar = $(".bar i", prog), label = $(".label", prog);
    prog.hidden = false; bar.style.width = "0%"; label.textContent = `Uploading ${f.name}…`;
    const fd = new FormData(); fd.append("file", f);
    const xhr = new XMLHttpRequest(); xhr.open("POST", "/api/upload");
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) bar.style.width = `${(e.loaded / e.total) * 100}%`; };
    xhr.onload = () => {
      prog.hidden = true; file.value = "";
      if (xhr.status !== 200) return toast(JSON.parse(xhr.responseText || "{}").detail || "Upload failed");
      const res = JSON.parse(xhr.responseText);
      res.ready ? openRecipe(res.id) : track(res.id, f.name);
    };
    xhr.onerror = () => { prog.hidden = true; toast("Upload failed — is the server running?"); };
    xhr.send(fd);
  }

  function setStage(s) {
    $$("#trackStops li").forEach((li) => { const k = +li.dataset.s; li.classList.toggle("done", k < s || s >= 5); li.classList.toggle("now", k === s && s < 5); });
    $("#trackStops").style.setProperty("--p", `${Math.min(80, Math.max(0, (s - 1) * 20))}%`);
    $("#trackEta").textContent = s >= 5 ? "Delivered" : ["Uploading…", "Listening to every word…", "Reading her hands, frame by frame…", "Working out the andaaz…", "Translating, checking photos, packing the PDF…"][s] || "";
  }
  async function track(id, name) {
    const ov = $("#tracker");
    $("#trackTitle").textContent = name.replace(/^[0-9a-f]{8}_/, "").replace(/\.\w+$/, "");
    $("#trackLog").innerHTML = ""; $("#trackClose").hidden = true; ov.hidden = false; setStage(1);
    try { await api(`/api/process/${id}`, { method: "POST" }); } catch { return fail("Couldn’t start processing"); }
    let seen = 0;
    const poll = async () => {
      let s; try { s = await (await api(`/api/status/${id}`)).json(); } catch { return setTimeout(poll, 2000); }
      setStage(Math.min(5, s.stage || 1));
      (s.log || []).slice(seen).forEach((l) => { const li = document.createElement("li"); li.innerHTML = `<time>${l.t.toFixed(0).padStart(3, " ")}s</time>${esc(l.msg)}`; $("#trackLog").append(li); $("#trackLog").scrollTop = 1e6; });
      seen = (s.log || []).length;
      if (s.error) return fail(s.error);
      if (s.done) { setStage(5); setTimeout(() => { ov.hidden = true; loadLibrary(); openRecipe(id); }, 1000); return; }
      setTimeout(poll, 1200);
    };
    poll();
    function fail(msg) { const li = document.createElement("li"); li.className = "track-err"; li.textContent = `Something went wrong: ${msg}`; $("#trackLog").append(li); $("#trackClose").hidden = false; }
  }
  $("#trackClose").addEventListener("click", () => ($("#tracker").hidden = true));

  // ------------------------------------------------------------------ recipe view
  const rv = $("#recipeView"), video = $("#rvVideo");
  let R = null, RID = null, serves = 2, lang = "en", pdfTimer = null, audio = null, labels = {};
  const CONF = { high: "sure", medium: "likely", low: "check" };
  const pill = (c) => `<span class="conf ${CONF[c] || c}">${CONF[c] || c}</span>`;

  function amount(ing, k) {
    if (!ing.qty || k === 1) return ing.display;
    const q = ing.qty * k, unit = (ing.unit || "").trim(), u = unit.toLowerCase(); let a;
    if (["cup", "cups", "tsp", "tbsp", "katori", "glass"].includes(u)) { let w = Math.floor(q), f = Math.round((q - w) * 4) / 4; if (f === 1) { w++; f = 0; } a = `${w || ""}${{ 0: "", 0.25: "¼", 0.5: "½", 0.75: "¾" }[f]}` || "a pinch of"; }
    else if (u === "g" || u === "ml") a = `${Math.round(q / 5) * 5}`;
    else if (["pieces", "piece", "pcs", ""].includes(u)) a = `${Math.max(1, Math.round(q))}`;
    else if (u === "kg" || u === "l") a = `${Math.round(q * 10) / 10}`;
    else a = `${Math.round(q * 10) / 10}`;
    return `${a} ${unit}`.trim();
  }
  function seek(t, label) {
    if (t == null) return;
    video.currentTime = Math.max(0, t - 0.5); video.play().catch(() => {});
    const now = $("#rvNow"); now.textContent = `${fmt(t)} · ${label}`; now.classList.add("show");
    clearTimeout(seek._t); seek._t = setTimeout(() => now.classList.remove("show"), 2600);
    $("#rvScroll").scrollTo({ top: 0, behavior: "smooth" });
  }

  function renderIngredients() {
    const k = serves / (R.serves || 2);
    if (!R.ingredients.length) { $("#ingList").innerHTML = `<li class="ing-none">We couldn’t hear a recipe in this clip — try a video where the cook names the ingredients.</li>`; return; }
    $("#ingList").innerHTML = R.ingredients.map((i, n) => `
      <li data-n="${n}"><span class="tick">${icon("check")}</span>
        <span class="ing-amt">${esc(amount(i, k))}</span>
        <span class="ing-name"><b>${esc(i.name)}</b>${i.name_hi && lang === "en" ? `<span class="dev">${esc(i.name_hi)}</span>` : ""}${i.original_phrase ? `<small>“${esc(i.original_phrase)}”</small>` : ""}</span>
        <span class="row-end">${pill(i.confidence)}${i.t != null ? `<button class="go" data-t="${i.t}">${icon("play")}${fmt(i.t)}</button>` : ""}</span></li>`).join("");
    $$("#ingList li[data-n]").forEach((li) => li.addEventListener("click", (e) => {
      const go = e.target.closest(".go"); if (go) { e.stopPropagation(); return seek(+go.dataset.t, R.ingredients[li.dataset.n].name); }
      li.classList.toggle("got");
    }));
  }
  function renderMethod() {
    $("#methodList").innerHTML = R.steps.map((s) => {
      const seenL = labels[`${s.t_start}`] || labels[`${+s.t_start}`];
      return `<li>
        <div class="num">${s.n}</div>
        <button class="shot-btn" data-t="${s.t_start}"><img src="/api/frame/${RID}/${s.t_start}" alt="Step ${s.n} in the video" loading="lazy"><span class="play">${icon("play")}</span></button>
        <div>
          <h4>${esc(s.instruction)}</h4>
          <div class="meta">${s.heat ? `<span>${icon("flame")}${esc(s.heat)}</span>` : ""}${s.approx_minutes ? `<span>${icon("clock")}~${s.approx_minutes} min</span>` : ""}<span>${icon("play")}${fmt(s.t_start)}</span>
            <button class="go say" data-n="${s.n}">${icon("volume")}${lang === "hi" ? "सुनें" : "Listen"}</button></div>
          ${s.done_when ? `<div class="done-when">${icon("check")}<span><b>${lang === "hi" ? "कब तैयार:" : "Done when"}</b> ${esc(s.done_when)}</span></div>` : ""}
          ${s.original_quote ? `<div class="quote">“${esc(s.original_quote)}”</div>` : ""}
          ${seenL && seenL.length ? `<div class="seen">${icon("scan")}Rekognition sees ${seenL.map((x) => `<span class="chip">${esc(x)}</span>`).join("")}</div>` : ""}
        </div></li>`;
    }).join("");
    $$("#methodList .shot-btn").forEach((b) => b.addEventListener("click", () => seek(+b.dataset.t, "step")));
    $$("#methodList .say").forEach((b) => b.addEventListener("click", () => say(b)));
  }
  async function say(btn) {
    if (audio) { audio.pause(); $$(".say.playing").forEach((x) => x.classList.remove("playing")); if (audio._btn === btn) { audio = null; return; } }
    btn.classList.add("playing");
    try {
      const r = await api(`/api/speak/${RID}/${btn.dataset.n}?lang=${lang === "hi" ? "hi" : "en"}`);
      const url = URL.createObjectURL(await r.blob());
      audio = new Audio(url); audio._btn = btn; video.pause();
      audio.onended = () => { btn.classList.remove("playing"); audio = null; };
      audio.play();
    } catch (e) { btn.classList.remove("playing"); toast(e.status === 503 ? e.message : "Couldn’t play that step."); }
  }

  function render() {
    $("#rvTitle").textContent = R.title;
    $("#rvHi").textContent = lang === "en" ? R.title_hi || "" : "";
    $("#rvSum").textContent = R.summary || "";
    $("#rvTags").innerHTML = [R.category && `<span class="o">${esc(R.category)}</span>`, R.difficulty && `<span>${esc(R.difficulty)}</span>`, `<span>${R.vague_moments?.length || 0} andaaz decoded</span>`].filter(Boolean).join("");
    const mins = R.total_minutes || Math.round(R.steps.reduce((a, s) => a + (s.approx_minutes || 0), 0));
    const big = mins ? dur(mins).split(" ") : ["–", "minutes"];
    $("#bbTime").innerHTML = mins ? `${dur(mins).replace("~", "")}<small>to cook</small>` : "";
    $("#rvFacts").innerHTML = `<div><b>${big[0]}</b><span>${big[1] || "minutes"}</span></div><div><b>${R.ingredients.length}</b><span>ingredients</span></div><div><b>${R.steps.length}</b><span>steps</span></div>`;
    $("#svOut").textContent = serves;
    renderIngredients(); renderMethod();
    const side = [];
    if (R.equipment?.length) side.push(`<div class="side-box"><h4>${lang === "hi" ? "आपको चाहिए" : "You’ll need"}</h4><div class="equip">${R.equipment.map((x) => `<span>${esc(x)}</span>`).join("")}</div></div>`);
    if (R.tips?.length) side.push(`<div class="side-box"><h4>${lang === "hi" ? "रसोई की सीख" : "From the cook’s kitchen"}</h4><ul class="tips">${R.tips.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>`);
    $("#sideBox").innerHTML = side.join("");
    $("#decodedList").innerHTML = (R.vague_moments || []).map((v) => `
      <div class="dcard"><div class="from">“${esc(v.phrase)}”</div><div class="to">${esc(v.meaning)} ${pill(v.confidence)}</div>
        <p>${esc(v.evidence)}</p><button class="go" data-t="${v.t}">${icon("play")}Watch at ${fmt(v.t)}</button></div>`).join("") || `<p class="muted">No vague amounts in this one — the cook was precise.</p>`;
    $$("#decodedList .go").forEach((b) => b.addEventListener("click", () => seek(+b.dataset.t, "andaaz moment")));
    updatePdf(true);
  }
  function pdfUrl() { return `/api/pdf/${RID}?serves=${serves}${lang === "hi" ? "&lang=hi" : ""}`; }
  function updatePdf(now) {
    $("#rvDownload").href = `${pdfUrl()}&download=1`;
    clearTimeout(pdfTimer);
    pdfTimer = setTimeout(() => { const f = $("#pdfFrame"); if ($('[data-pane="pdf"]').classList.contains("on")) f.src = pdfUrl(); else f.dataset.src = pdfUrl(); }, now ? 0 : 500);
  }
  $("#svMinus").addEventListener("click", () => { if (serves > 1) { serves--; $("#svOut").textContent = serves; renderIngredients(); updatePdf(); } });
  $("#svPlus").addEventListener("click", () => { if (serves < 30) { serves++; $("#svOut").textContent = serves; renderIngredients(); updatePdf(); } });

  function setTab(name) {
    $$("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === name));
    $$(".pane").forEach((p) => p.classList.toggle("on", p.dataset.pane === name));
    const b = $(`#tabs button[data-tab="${name}"]`), ink = $(".tab-ink");
    ink.style.left = `${b.offsetLeft}px`; ink.style.width = `${b.offsetWidth}px`;
    if (name === "pdf") { const f = $("#pdfFrame"); const want = pdfUrl(); if (!f.src.endsWith(want)) f.src = want; }
    if (hasGsap && !reduce && name === "method") gsap.from("#methodList li", { y: 20, opacity: 0, duration: 0.7, ease: "expo.out", stagger: 0.06 });
  }
  $$("#tabs button").forEach((b) => b.addEventListener("click", () => setTab(b.dataset.tab)));

  // language segmented control (Amazon Translate)
  function moveSeg() { const on = $("#langSeg button.on"), i = $("#langSeg i"); i.style.left = `${on.offsetLeft}px`; i.style.width = `${on.offsetWidth}px`; }
  $$("#langSeg button").forEach((b) => b.addEventListener("click", async () => {
    if (b.dataset.lang === lang) return;
    const prev = lang; lang = b.dataset.lang;
    $$("#langSeg button").forEach((x) => x.classList.toggle("on", x === b)); moveSeg();
    try {
      if (lang === "hi") toast("Amazon Translate is writing the Hindi card…", 2500);
      R = Object.assign(await (await api(`/api/recipe/${RID}?lang=${lang}`)).json(), { video: R.video });
      render(); setTab($("#tabs button.on").dataset.tab);
    } catch (e) {
      lang = prev; $$("#langSeg button").forEach((x) => x.classList.toggle("on", x.dataset.lang === prev)); moveSeg();
      toast(e.status === 503 ? e.message : "Couldn’t translate right now.");
    }
  }));

  // share (Amazon S3 pre-signed link)
  $("#rvShare").addEventListener("click", async () => {
    const btn = $("#rvShare"); btn.disabled = true; const label = btn.innerHTML; btn.innerHTML = "Creating private link…";
    try {
      const { url, expires_days } = await (await api(`/api/share/${RID}?serves=${serves}${lang === "hi" ? "&lang=hi" : ""}`, { method: "POST" })).json();
      $("#shareUrl").value = url;
      $("#shareWa").href = `https://wa.me/?text=${encodeURIComponent(`${R.title} — the recipe card from Andaaz Se (link works for ${expires_days} days): ${url}`)}`;
      $("#shareSheet").hidden = false;
    } catch (e) { toast(e.message || "Couldn’t create a share link."); }
    btn.disabled = false; btn.innerHTML = label;
  });
  $("#shareCopy").addEventListener("click", async () => { await navigator.clipboard.writeText($("#shareUrl").value).catch(() => {}); toast("Link copied"); });
  $("#shareClose").addEventListener("click", () => ($("#shareSheet").hidden = true));

  async function openRecipe(id, ev, at) {
    try { R = await (await api(`/api/recipe/${id}`)).json(); } catch { return toast("Couldn’t open that recipe"); }
    RID = id; lang = "en"; serves = R.serves || 2; labels = {};
    $$("#langSeg button").forEach((x) => x.classList.toggle("on", x.dataset.lang === "en"));
    if (location.hash !== `#/r/${id}`) history.pushState(null, "", `#/r/${id}`);
    video.poster = `/api/frame/${id}/${(R.vague_moments?.[0]?.t ?? R.steps?.[0]?.t_start ?? 1)}`; video.src = R.video;
    if (at != null) video.addEventListener("loadedmetadata", () => setTimeout(() => seek(at, "the andaaz moment"), 700), { once: true });
    rv.hidden = false; lenis?.stop(); document.body.style.overflow = "hidden"; $("#rvScroll").scrollTop = 0;
    render(); setTab("ing"); requestAnimationFrame(moveSeg);
    api(`/api/labels/${id}`).then((r) => r.json()).then((l) => { labels = l || {}; if (RID === id) renderMethod(); }).catch(() => {});
    if (hasGsap && !reduce) {
      const r = ev?.currentTarget?.getBoundingClientRect?.() || ev?.target?.closest?.(".rcard")?.getBoundingClientRect();
      const from = r ? `inset(${r.top}px ${innerWidth - r.right}px ${innerHeight - r.bottom}px ${r.left}px round 20px)` : "inset(8% 8% 8% 8% round 28px)";
      gsap.fromTo(rv, { clipPath: from, opacity: r ? 1 : 0 }, { clipPath: "inset(0px 0px 0px 0px round 0px)", opacity: 1, duration: 0.9, ease: "expo.inOut" });
      gsap.from([".rv-media", ".rv-head > *"], { y: 30, opacity: 0, duration: 1, ease: "expo.out", stagger: 0.05, delay: 0.35 });
    } else rv.style.clipPath = "none";
  }
  function closeRecipe() {
    video.pause(); audio?.pause();
    const done = () => { rv.hidden = true; lenis?.start(); document.body.style.overflow = ""; };
    if (hasGsap && !reduce) gsap.to(rv, { opacity: 0, y: 30, duration: 0.45, ease: "power2.in", onComplete: () => { gsap.set(rv, { opacity: 1, y: 0 }); done(); } }); else done();
    if (location.hash.startsWith("#/r/")) history.pushState(null, "", "#library");
  }
  $("#rvBack").addEventListener("click", closeRecipe);
  addEventListener("keydown", (e) => { if (e.key === "Escape") { if (!$("#shareSheet").hidden) $("#shareSheet").hidden = true; else if (!rv.hidden) closeRecipe(); } });
  addEventListener("popstate", () => { const m = location.hash.match(/^#\/r\/([0-9a-f]{12})$/); m ? openRecipe(m[1]) : !rv.hidden && closeRecipe(); });
  const m0 = location.hash.match(/^#\/r\/([0-9a-f]{12})$/); if (m0) openRecipe(m0[1]);
})();
