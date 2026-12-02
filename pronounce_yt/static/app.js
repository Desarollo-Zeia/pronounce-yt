// Pronounce YT: práctica de pronunciación por frases sobre videos de YouTube.

// Margen al reproducir una frase, para no cortar el inicio ni el final de las palabras.
const START_PAD = 0.12; // segundos antes de la primera palabra
const END_PAD = 0.08; // segundos después de la última palabra
const TICK_MS = 30; // cada cuánto se consulta el tiempo del reproductor
const SEEK_GUARD_MS = 1000; // tras un salto, getCurrentTime() puede dar el tiempo viejo un momento
const PAUSE_GUARD_MS = 400;
const USER_SCROLL_PAUSE_MS = 4000; // no mover la transcripción si la acabas de desplazar tú

const $ = (selector) => document.querySelector(selector);
const els = {
  form: $("#load-form"),
  input: $("#url-input"),
  status: $("#status"),
  app: $("#app"),
  title: $("#video-title"),
  source: $("#source-note"),
  pos: $("#phrase-pos"),
  time: $("#phrase-time"),
  reps: $("#reps"),
  text: $("#current-text"),
  prev: $("#btn-prev"),
  replay: $("#btn-replay"),
  next: $("#btn-next"),
  loop: $("#btn-loop"),
  hide: $("#btn-hide"),
  speed: $("#speed"),
  dictation: $("#dictation"),
  list: $("#transcript"),
};

const state = {
  videoId: null,
  phrases: [],
  current: -1,
  // "follow": la frase actual sigue al video. "phrase": se está practicando una frase concreta.
  mode: "follow",
  loop: false,
  pausedAtEnd: false, // la app pausó sola al terminar la frase
  reps: 0,
  activeWord: -1,
  rate: 1,
  ready: false,
  guardUntil: 0,
  seekTarget: null,
  userScrollAt: 0,
};

let player = null;

// Para depurar desde la consola del navegador.
window.pronounceYT = { state, get player() { return player; } };

// ---------------------------------------------------------------- reproductor

let apiPromise = null;
function loadYouTubeApi() {
  apiPromise ??= new Promise((resolve, reject) => {
    window.onYouTubeIframeAPIReady = () => resolve(window.YT);
    const script = document.createElement("script");
    script.src = "https://www.youtube.com/iframe_api";
    script.onerror = () => {
      apiPromise = null;
      reject(new Error("No se pudo cargar el reproductor de YouTube. ¿Hay conexión a internet?"));
    };
    document.head.append(script);
  });
  return apiPromise;
}

let playerPromise = null;
function ensurePlayer(videoId) {
  if (playerPromise) {
    playerPromise.then((p) => p.cueVideoById(videoId));
    return;
  }
  playerPromise = loadYouTubeApi().then((YT) => new Promise((resolve) => {
    player = new YT.Player("player", {
      width: "100%",
      height: "100%",
      videoId,
      playerVars: { playsinline: 1, rel: 0, iv_load_policy: 3, origin: location.origin },
      events: {
        onReady: () => {
          state.ready = true;
          fillSpeeds();
          resolve(player);
        },
        onStateChange: onPlayerStateChange,
        onPlaybackRateChange: (e) => syncSpeed(e.data),
        onError: (e) => setStatus(playerErrorMessage(e.data), true),
      },
    });
  }));
  playerPromise.catch((err) => {
    playerPromise = null;
    setStatus(err.message, true);
  });
}

function onPlayerStateChange(e) {
  // Al cambiar de video YouTube puede volver a velocidad normal: se reaplica la elegida.
  if (e.data === YT.PlayerState.PLAYING && player.getPlaybackRate() !== state.rate) {
    player.setPlaybackRate(state.rate);
  }
}

function playerErrorMessage(code) {
  const messages = {
    2: "El ID del video no es válido.",
    5: "El reproductor de YouTube tuvo un error al reproducir este video.",
    100: "El video no existe o es privado.",
    101: "El dueño del video no permite reproducirlo fuera de YouTube.",
    150: "El dueño del video no permite reproducirlo fuera de YouTube.",
    153: "YouTube rechazó el reproductor embebido. Abre la app desde la dirección http://127.0.0.1:… que muestra el servidor, no como archivo.",
  };
  return messages[code] || `Error del reproductor de YouTube (código ${code}).`;
}

function isPlaying() {
  const s = player.getPlayerState();
  return s === YT.PlayerState.PLAYING || s === YT.PlayerState.BUFFERING;
}

function seekTo(t) {
  state.seekTarget = t;
  state.guardUntil = performance.now() + SEEK_GUARD_MS;
  player.seekTo(t, true);
}

// Tras un salto o una pausa, el tiempo y el estado del reproductor llegan con
// retraso. Mientras dure la guarda no se toman decisiones con datos viejos.
function guardActive(t) {
  if (performance.now() >= state.guardUntil) return false;
  if (state.seekTarget !== null && Math.abs(t - state.seekTarget) < 0.15) {
    state.guardUntil = 0;
    return false;
  }
  return true;
}

// ------------------------------------------------------------- bucle principal

function tick() {
  if (!state.ready || !state.phrases.length) return;
  const t = player.getCurrentTime();
  const playing = player.getPlayerState() === YT.PlayerState.PLAYING;
  const guarded = guardActive(t);

  if (!guarded && playing && state.pausedAtEnd) {
    // Reanudaste (Espacio o el botón de YouTube) después de la pausa automática: sigue el video.
    state.pausedAtEnd = false;
    state.mode = "follow";
  }

  if (!guarded && state.mode === "phrase") {
    const p = state.phrases[state.current];
    if (t < p.start - 1 || t > p.end + 1) {
      // Saltaste a otra parte del video con la barra de YouTube.
      if (state.loop) setCurrent(phraseAt(t));
      else state.mode = "follow";
    } else if (playing && t >= p.end + END_PAD) {
      if (state.loop) {
        seekTo(Math.max(0, p.start - START_PAD));
        setReps(state.reps + 1);
      } else {
        player.pauseVideo();
        state.pausedAtEnd = true;
        state.seekTarget = null;
        state.guardUntil = performance.now() + PAUSE_GUARD_MS;
      }
    }
  }

  if (state.mode === "follow") {
    const i = phraseAt(t);
    if (i !== state.current) setCurrent(i);
  }
  highlightWord(t);
}

// Índice de la última frase que empieza antes de t (búsqueda binaria).
function phraseAt(t) {
  const ps = state.phrases;
  let lo = 0;
  let hi = ps.length - 1;
  let found = 0;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (ps[mid].start <= t) {
      found = mid;
      lo = mid + 1;
    } else {
      hi = mid - 1;
    }
  }
  return found;
}

// ------------------------------------------------------------------- acciones

function playPhrase(i) {
  if (!state.ready || !state.phrases.length) return;
  i = Math.min(Math.max(i, 0), state.phrases.length - 1);
  if (i !== state.current) setCurrent(i);
  state.mode = "phrase";
  state.pausedAtEnd = false;
  seekTo(Math.max(0, state.phrases[i].start - START_PAD));
  player.playVideo();
  setReps(state.reps + 1);
}

function replay() {
  playPhrase(Math.max(state.current, 0));
}

function togglePlay() {
  if (!state.ready) return;
  if (isPlaying()) player.pauseVideo();
  else player.playVideo();
}

function toggleLoop() {
  state.loop = !state.loop;
  els.loop.setAttribute("aria-pressed", String(state.loop));
  if (state.loop) {
    state.mode = "phrase";
    state.pausedAtEnd = false;
  } else if (state.mode === "phrase") {
    state.mode = "follow";
  }
}

function toggleHide() {
  const hidden = document.body.classList.toggle("hide-text");
  els.hide.setAttribute("aria-pressed", String(hidden));
  els.hide.textContent = hidden ? "Mostrar texto" : "Ocultar texto";
}

function setReps(n) {
  state.reps = n;
  els.reps.textContent = n ? `Escuchada ${n} ${n === 1 ? "vez" : "veces"}` : "";
}

// ------------------------------------------------------------------ pantalla

function setCurrent(i) {
  const previous = els.list.children[state.current];
  previous?.classList.remove("current");
  state.current = i;
  state.activeWord = -1;
  setReps(0);
  const li = els.list.children[i];
  li?.classList.add("current");
  scrollListTo(li);
  renderPhrase(i);
  loadDictation();
}

function renderPhrase(i) {
  const p = state.phrases[i];
  els.pos.textContent = `Frase ${i + 1} de ${state.phrases.length}`;
  els.time.textContent = formatTime(p.start);
  const frag = document.createDocumentFragment();
  p.words.forEach((w, k) => {
    if (k) frag.append(" ");
    const span = document.createElement("span");
    span.className = isNonSpeech(w.text) ? "w ns" : "w";
    span.textContent = w.text;
    frag.append(span);
  });
  els.text.replaceChildren(frag);
}

// Resalta la palabra que suena ahora dentro de la frase actual.
function highlightWord(t) {
  const p = state.phrases[state.current];
  if (!p) return;
  let k = -1;
  if (t >= p.start - 0.05 && t < p.end + END_PAD) {
    for (let j = p.words.length - 1; j >= 0; j--) {
      if (p.words[j].start <= t) {
        k = j;
        break;
      }
    }
  }
  if (k === state.activeWord) return;
  const spans = els.text.querySelectorAll(".w");
  spans[state.activeWord]?.classList.remove("active");
  spans[k]?.classList.add("active");
  state.activeWord = k;
}

function renderList() {
  const frag = document.createDocumentFragment();
  state.phrases.forEach((p, i) => {
    const li = document.createElement("li");
    li.dataset.i = String(i);
    if (p.speakerChange) li.classList.add("turn");
    const ts = document.createElement("span");
    ts.className = "ts";
    ts.textContent = formatTime(p.start);
    const tx = document.createElement("span");
    tx.className = "tx";
    tx.textContent = p.words.map((w) => w.text).join(" ");
    li.append(ts, tx);
    frag.append(li);
  });
  els.list.replaceChildren(frag);
}

function scrollListTo(li) {
  if (!li || performance.now() - state.userScrollAt < USER_SCROLL_PAUSE_MS) return;
  const box = els.list;
  const top = li.offsetTop - box.clientHeight / 3;
  box.scrollTo({ top: Math.max(0, top), behavior: "smooth" });
}

function setStatus(message, isError = false) {
  els.status.textContent = message;
  els.status.classList.toggle("error", isError);
}

function formatTime(seconds) {
  const s = Math.floor(seconds);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = String(s % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${sec}` : `${m}:${sec}`;
}

function isNonSpeech(text) {
  return text.startsWith("[") || text.endsWith("]");
}

// ---------------------------------------------------------------- velocidad

function fillSpeeds() {
  let rates = [0.5, 0.75, 1];
  try {
    const available = player.getAvailablePlaybackRates().filter((r) => r >= 0.5 && r <= 1);
    if (available.length) rates = available;
  } catch {
    // Se queda con las velocidades por defecto.
  }
  els.speed.replaceChildren(...rates.map((r) => new Option(`${r}x`, String(r), r === 1, r === state.rate)));
}

function syncSpeed(rate) {
  state.rate = rate;
  if (![...els.speed.options].some((o) => Number(o.value) === rate)) {
    els.speed.append(new Option(`${rate}x`, String(rate)));
  }
  els.speed.value = String(rate);
}

// ------------------------------------------------------------------ dictado

const storage = {
  get(key) {
    try { return localStorage.getItem(key) ?? ""; } catch { return ""; }
  },
  set(key, value) {
    try {
      if (value) localStorage.setItem(key, value);
      else localStorage.removeItem(key);
    } catch {
      // Sin localStorage (modo privado o lleno): el texto no se guarda.
    }
  },
};

function dictationKey() {
  const p = state.phrases[state.current];
  return p ? `pyt:dict:${state.videoId}:${Math.round(p.start * 1000)}` : null;
}

function loadDictation() {
  const key = dictationKey();
  els.dictation.value = key ? storage.get(key) : "";
}

// ------------------------------------------------------------------- carga

async function loadVideo(raw) {
  const submit = els.form.querySelector("button");
  submit.disabled = true;
  setStatus("Cargando subtítulos…");
  try {
    let res;
    try {
      res = await fetch(`/api/transcript?url=${encodeURIComponent(raw)}`);
    } catch {
      throw new Error("No se pudo conectar con el servidor local. ¿Sigue corriendo python -m pronounce_yt?");
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(typeof data.detail === "string" ? data.detail : `Error ${res.status} al cargar el video.`);
    }
    startVideo(data);
  } catch (err) {
    setStatus(err.message, true);
  } finally {
    submit.disabled = false;
  }
}

function startVideo(data) {
  Object.assign(state, { videoId: data.videoId, phrases: data.phrases, current: -1, mode: "follow", pausedAtEnd: false });
  els.app.hidden = false;
  els.title.textContent = data.title;
  els.source.textContent = data.source === "auto"
    ? "· subtítulos automáticos de YouTube (pueden tener errores)"
    : "· subtítulos manuales (el tiempo de cada palabra es aproximado)";
  document.title = `${data.title} · Pronounce YT`;
  els.input.value = `https://www.youtube.com/watch?v=${data.videoId}`;
  const url = new URL(location.href);
  url.searchParams.set("v", data.videoId);
  history.replaceState(null, "", url);

  renderList();
  els.list.scrollTop = 0;
  setCurrent(0);
  if (data.embeddable === false) {
    setStatus("Aviso: el dueño de este video no permite reproducirlo fuera de YouTube.", true);
  } else {
    setStatus(`${data.phrases.length} frases listas. Haz clic en una frase o pulsa R para escuchar la primera.`);
  }
  ensurePlayer(data.videoId);
}

// ----------------------------------------------------------------- eventos

els.form.addEventListener("submit", (e) => {
  e.preventDefault();
  const raw = els.input.value.trim();
  if (raw) loadVideo(raw);
});

els.prev.addEventListener("click", () => playPhrase(state.current - 1));
els.next.addEventListener("click", () => playPhrase(state.current + 1));
els.replay.addEventListener("click", replay);
els.loop.addEventListener("click", toggleLoop);
els.hide.addEventListener("click", toggleHide);

els.speed.addEventListener("change", () => {
  state.rate = Number(els.speed.value);
  if (state.ready) player.setPlaybackRate(state.rate);
  els.speed.blur(); // para que las flechas vuelvan a cambiar de frase
});

els.dictation.addEventListener("input", () => {
  const key = dictationKey();
  if (key) storage.set(key, els.dictation.value);
});

els.list.addEventListener("click", (e) => {
  const li = e.target.closest("li");
  // Si estás seleccionando texto (por ejemplo, para copiar una palabra), no salta.
  if (!li || window.getSelection().toString()) return;
  playPhrase(Number(li.dataset.i));
});
for (const type of ["wheel", "touchmove", "pointerdown"]) {
  els.list.addEventListener(type, () => { state.userScrollAt = performance.now(); }, { passive: true });
}

// Tras un clic con el ratón se quita el foco del botón, así Espacio no lo vuelve a pulsar.
document.addEventListener("click", (e) => {
  const button = e.target.closest("button");
  if (button && e.detail > 0) button.blur();
});

document.addEventListener("keydown", (e) => {
  if (!state.ready || !state.phrases.length) return;
  const target = e.target;
  if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && target !== els.input) {
    e.preventDefault();
    replay();
    return;
  }
  if (target.closest?.("input, textarea, select")) {
    if (e.key === "Escape" && target === els.dictation) els.dictation.blur();
    return;
  }
  if (target.closest?.("button") && (e.key === " " || e.key === "Enter")) return;
  if (e.ctrlKey || e.metaKey || e.altKey) return;

  switch (e.key) {
    case " ":
      e.preventDefault();
      togglePlay();
      break;
    case "r":
    case "R":
      replay();
      break;
    case "ArrowLeft":
      e.preventDefault();
      playPhrase(state.current - 1);
      break;
    case "ArrowRight":
      e.preventDefault();
      playPhrase(state.current + 1);
      break;
    case "b":
    case "B":
      toggleLoop();
      break;
    case "o":
    case "O":
      toggleHide();
      break;
    default:
      break;
  }
});

setInterval(tick, TICK_MS);

const initial = new URLSearchParams(location.search).get("v");
if (initial) {
  els.input.value = initial;
  loadVideo(initial);
} else {
  els.input.focus();
}
