const WS_URL = "ws://localhost:8765";
const ENV_STEP = 0.04; // seconds of audio per lip-sync loudness sample

const statusLabels = {
  idle: 'Say "Hey iNovaTIC"',
  listening: "Ask me anything",
  thinking: "Thinking...",
  speaking: "Speaking...",
};

const statusEl = document.getElementById("status");
const subtitleEl = document.getElementById("subtitle");

let currentAudio = null;

function applyState(state, text) {
  // classList (not className) so the "has-face" class set by face.js survives.
  document.body.classList.remove("listening", "thinking", "speaking");
  if (state !== "idle") document.body.classList.add(state);
  statusEl.textContent = statusLabels[state] || state;
  if (window.NovaFace) window.NovaFace.setState(state);

  if (text && state === "thinking") {
    subtitleEl.textContent = text;
    subtitleEl.classList.add("show");
  } else {
    subtitleEl.classList.remove("show");
  }
}

// Works out how loud the voice clip is over time, so the robot's mouth can
// move with the real speech. This decodes a COPY of the audio offline
// (OfflineAudioContext never touches the speakers), so it cannot affect
// playback. Returns null if decoding fails, and the face then falls back
// to a generic talking motion.
async function buildEnvelope(base64Audio) {
  try {
    const bin = atob(base64Audio);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    const ctx = new OfflineAudioContext(1, 1, 44100);
    const buf = await ctx.decodeAudioData(bytes.buffer);
    const data = buf.getChannelData(0);
    const step = Math.max(1, Math.floor(buf.sampleRate * ENV_STEP));
    const env = new Float32Array(Math.ceil(data.length / step));
    let max = 0;
    for (let i = 0; i < env.length; i++) {
      let sum = 0;
      const end = Math.min((i + 1) * step, data.length);
      for (let j = i * step; j < end; j++) sum += data[j] * data[j];
      env[i] = Math.sqrt(sum / Math.max(1, end - i * step));
      if (env[i] > max) max = env[i];
    }
    if (max > 0) for (let i = 0; i < env.length; i++) env[i] = Math.min(1, env[i] / (max * 0.8));
    return env;
  } catch (e) {
    console.warn("Lip-sync analysis failed, using generic motion:", e);
    return null;
  }
}

function startLipSync(audio, envPromise) {
  if (!window.NovaFace) return;
  let env = null;
  envPromise.then((e) => { env = e; });
  const tick = () => {
    if (currentAudio !== audio) { window.NovaFace.setLevel(0); return; }
    if (env) {
      const i = Math.floor(audio.currentTime / ENV_STEP);
      window.NovaFace.setLevel(i < env.length ? env[i] : 0);
    } else {
      window.NovaFace.setLevel(null); // generic motion until the analysis is ready
    }
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

// Plays a base64 audio clip using the browser's own audio engine (the same
// one Chrome uses) instead of anything on the Python side, and reports
// back over the websocket when it's finished so the backend knows it's
// safe to start listening again.
function playAudio(ws, base64Audio, audioFormat = "mpeg", lipSync = false) {
  if (currentAudio) {
    currentAudio.pause();
    currentAudio = null;
  }

  const audio = new Audio("data:audio/" + audioFormat + ";base64," + base64Audio);
  currentAudio = audio;

  const reportDone = () => {
    if (currentAudio === audio) currentAudio = null; // also stops the lip-sync loop
    if (ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "playback_done" }));
    }
  };

  audio.addEventListener("ended", reportDone);
  audio.addEventListener("error", (e) => {
    console.error("Playback error:", e);
    reportDone(); // don't leave the backend waiting forever on a bad clip
  });

  audio.play().catch((err) => {
    console.error("Failed to start playback:", err);
    reportDone();
  });

  if (lipSync) startLipSync(audio, buildEnvelope(base64Audio));
}

function connect() {
  const ws = new WebSocket(WS_URL);

  ws.onmessage = (event) => {
    try {
      const { state, text, audio, audio_format } = JSON.parse(event.data);
      applyState(state, text);
      if (audio) {
        playAudio(ws, audio, audio_format || "mpeg", state === "speaking");
      }
    } catch (e) {
      console.error("Bad message from backend:", event.data);
    }
  };

  ws.onclose = () => {
    // Backend not running yet, or restarted: keep retrying quietly.
    setTimeout(connect, 1500);
  };

  ws.onerror = () => ws.close();
}

connect();
