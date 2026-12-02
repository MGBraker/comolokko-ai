import html
import json
import requests
from medya_motoru import gizli_anahtar_al


SES_PROFILLERI = {
    "Aoede": "Aoede — Sıcak & Doğal (Önerilen)",
    "Puck": "Puck — Enerjik & Samimi",
    "Charon": "Charon — Derin & Karizmatik",
    "Kore": "Kore — Net & Profesyonel",
    "Fenrir": "Fenrir — Güçlü & Tok",
}

TERCUME_DILLERI = {
    "en": "🇬🇧 İngilizce (English)",
    "tr": "🇹🇷 Türkçe (Turkish)",
    "de": "🇩🇪 Almanca (Deutsch)",
    "fr": "🇫🇷 Fransızca (Français)",
    "es": "🇪🇸 İspanyolca (Español)",
    "ru": "🇷🇺 Rusça (Русский)",
    "ar": "🇸🇦 Arapça (العربية)",
    "ja": "🇯🇵 Japonca (日本語)",
}


def gemini_live_gecici_token_uret() -> tuple[str | None, str]:
    """
    Tarayıcının kalıcı GEMINI_API_KEY'i ASLA görmeden doğrudan Gemini Live WebSocket'ine
    bağlanabilmesi için kısa ömürlü Ephemeral Token (auth_tokens/...) üretir.
    """
    api_key = gizli_anahtar_al("GEMINI_API_KEY")
    if not api_key:
        return None, "GEMINI_API_KEY tanımlı değil."
    try:
        r = requests.post(
            "https://generativelanguage.googleapis.com/v1alpha/auth_tokens",
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json={"uses": 4},
            timeout=12,
        )
        if r.status_code == 200:
            tok = (r.json() or {}).get("name", "").strip()
            if tok:
                return tok, ""
        return None, f"Geçici ses oturumu başlatılamadı (HTTP {r.status_code})."
    except Exception:
        return None, "Canlı ses sunucusuna bağlanılamadı. İnternet bağlantını kontrol edip tekrar dene."


def canli_ses_studyo_html(
    ephemeral_token: str,
    sistem_talimati: str,
    ses_adi: str = "Aoede",
    dil_etiketi: str = "🇹🇷 Türkçe",
    tercume_modu: bool = False,
    hedef_dil_kodu: str = "en",
) -> str:
    """
    Gemini 3.8 Live (Ses + Canlı Kamera + Canlı Ekran Paylaşımı) ve
    Gemini 3.5 Live Translate (Anlık Sesli Tercüman) destekli mobil uyumlu canlı görüşme stüdyosu.
    """
    secili_model = "models/gemini-3.5-live-translate-preview" if tercume_modu else "models/gemini-3.8-live"
    cfg_json = (
        json.dumps(
            {
                "token": ephemeral_token,
                "model": secili_model,
                "voice": ses_adi if ses_adi in SES_PROFILLERI else "Aoede",
                "system": sistem_talimati,
                "langLabel": dil_etiketi,
                "translateMode": bool(tercume_modu),
                "targetLang": hedef_dil_kodu,
            },
            ensure_ascii=False,
        )
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    baslik_badge = (
        f"🌍 Tercüman → {TERCUME_DILLERI.get(hedef_dil_kodu, hedef_dil_kodu)}"
        if tercume_modu
        else f"🎙️ {ses_adi} • {dil_etiketi}"
    )
    hazir_baslik = (
        "Canlı Anlık Sesli Tercümana Hazır"
        if tercume_modu
        else "Anlık Sesli & Görüntülü Sohbete Hazır"
    )
    hazir_alt = (
        "Başlat'a bas ve kendi dilinde konuş — seçtiğin hedef dile anında sesli çevrilsin."
        if tercume_modu
        else "Konuş, istersen 📷 Kamera veya 🖥️ Ekran Paylaş aç — Comolokko gördüklerini canlı yorumlasın!"
    )

    return """<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }
  html, body { background: transparent; color: #f4f3ef; overflow: hidden; }
  .studio {
    width: 100%;
    height: 620px;
    border-radius: 22px;
    background: radial-gradient(ellipse 85% 60% at 50% 18%, rgba(217,119,87,0.14), rgba(168,85,247,0.06) 45%, #111110 85%);
    border: 1px solid rgba(255,255,255,0.10);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: space-between;
    padding: 16px 18px 14px 18px;
    position: relative;
  }
  .top-bar {
    width: 100%;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    flex-wrap: wrap;
  }
  .live-pill {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    padding: 5px 12px;
    border-radius: 999px;
    background: rgba(255,255,255,0.05);
    border: 1px solid rgba(255,255,255,0.10);
    font-size: 0.76rem;
    color: #d6d4cd;
  }
  .dot { width: 8px; height: 8px; border-radius: 50%; background: #787670; transition: all 0.25s ease; }
  .dot.listening  { background: #22c55e; box-shadow: 0 0 12px #22c55e; }
  .dot.speaking   { background: #d97757; box-shadow: 0 0 14px #d97757; }
  .dot.connecting { background: #f59e0b; box-shadow: 0 0 12px #f59e0b; }
  .dot.muted      { background: #ef4444; box-shadow: 0 0 10px #ef4444; }

  .center-stage {
    width: 100%;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 18px;
    min-height: 188px;
  }
  .orb-stage {
    position: relative;
    width: 184px;
    height: 184px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }
  .halo {
    position: absolute;
    border-radius: 50%;
    border: 1px solid rgba(217,119,87,0.22);
    width: 162px; height: 162px;
    transition: transform 0.08s ease-out;
    pointer-events: none;
  }
  .halo2 {
    position: absolute;
    border-radius: 50%;
    border: 1px dashed rgba(168,85,247,0.22);
    width: 184px; height: 184px;
    animation: spinSlow 18s linear infinite;
    pointer-events: none;
  }
  @keyframes spinSlow { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
  .orb {
    width: 124px;
    height: 124px;
    border-radius: 50%;
    background: radial-gradient(circle at 32% 28%, #ffb499 0%, #d97757 38%, #7c3aed 78%, #1e1b2e 100%);
    box-shadow: 0 0 36px rgba(217,119,87,0.35), inset 0 0 22px rgba(255,255,255,0.25);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 2rem;
    color: rgba(255,255,255,0.92);
    cursor: pointer;
    transition: transform 0.07s ease-out, box-shadow 0.2s ease, background 0.35s ease;
    user-select: none;
  }
  .orb.speaking {
    background: radial-gradient(circle at 30% 30%, #fde68a 0%, #d97757 42%, #ec4899 78%, #3b0764 100%);
    box-shadow: 0 0 56px rgba(217,119,87,0.68), 0 0 90px rgba(168,85,247,0.38), inset 0 0 26px rgba(255,255,255,0.35);
  }
  .orb.listening {
    background: radial-gradient(circle at 32% 28%, #86efac 0%, #10b981 36%, #0284c7 76%, #0f172a 100%);
    box-shadow: 0 0 48px rgba(16,185,129,0.52), 0 0 80px rgba(2,132,199,0.28), inset 0 0 24px rgba(255,255,255,0.28);
  }

  .video-wrap {
    display: none;
    position: relative;
    width: 248px;
    height: 152px;
    border-radius: 14px;
    overflow: hidden;
    border: 1px solid rgba(217,119,87,0.45);
    background: #000;
    box-shadow: 0 10px 30px rgba(0,0,0,0.55);
  }
  .video-wrap.on { display: block; }
  .video-wrap video { width: 100%; height: 100%; object-fit: cover; }
  .video-tag {
    position: absolute; top: 7px; left: 8px;
    background: rgba(0,0,0,0.68); color: #ffb499;
    font-size: 0.68rem; font-weight: 700; padding: 2px 7px; border-radius: 999px;
  }

  .status-title { font-size: 0.98rem; font-weight: 600; color: #f4f3ef; text-align: center; min-height: 22px; }
  .status-sub { font-size: 0.76rem; color: #8f8d86; text-align: center; margin-top: 2px; }

  .transcript-box {
    width: 100%;
    height: 148px;
    overflow-y: auto;
    border-radius: 14px;
    background: rgba(0,0,0,0.34);
    border: 1px solid rgba(255,255,255,0.07);
    padding: 9px 12px;
    display: flex;
    flex-direction: column;
    gap: 6px;
    margin: 8px 0;
  }
  .msg { max-width: 88%; padding: 6px 10px; border-radius: 11px; font-size: 0.82rem; line-height: 1.42; word-wrap: break-word; }
  .msg.user { align-self: flex-end; background: rgba(217,119,87,0.20); border: 1px solid rgba(217,119,87,0.35); color: #ffdfd3; }
  .msg.ai   { align-self: flex-start; background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.10); color: #f4f3ef; }
  .msg.sys  { align-self: center; background: transparent; color: #8c8a84; font-size: 0.74rem; padding: 2px 6px; }

  .controls {
    width: 100%;
    display: flex;
    align-items: center;
    gap: 7px;
    flex-wrap: wrap;
    justify-content: center;
  }
  .btn {
    border: 1px solid rgba(255,255,255,0.14);
    border-radius: 999px;
    padding: 9px 16px;
    font-size: 0.82rem;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.16s ease;
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }
  .btn-start { background: linear-gradient(135deg, #d97757, #b85d3f); color: #fff; border-color: rgba(255,255,255,0.2); box-shadow: 0 6px 20px rgba(217,119,87,0.35); }
  .btn-start:hover { transform: translateY(-1px); filter: brightness(1.08); }
  .btn-stop { background: rgba(239,68,68,0.18); color: #fca5a5; border-color: rgba(239,68,68,0.45); }
  .btn-sec { background: rgba(255,255,255,0.06); color: #e5e4e0; }
  .btn-sec:hover { background: rgba(255,255,255,0.12); }
  .btn-active { background: rgba(217,119,87,0.24); color: #ffd0be; border-color: rgba(217,119,87,0.55); }
  .btn:disabled { opacity: 0.42; cursor: not-allowed; }

  .text-row { width: 100%; display: flex; gap: 6px; margin-top: 6px; }
  .text-row input {
    flex: 1; background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.10);
    border-radius: 10px; padding: 7px 11px; color: #f4f3ef; font-size: 0.80rem; outline: none;
  }
  .text-row input:focus { border-color: rgba(217,119,87,0.55); }

  @media (max-width: 600px) {
    .studio { height: 590px; padding: 12px; }
    .orb-stage { width: 140px; height: 140px; }
    .orb { width: 98px; height: 98px; font-size: 1.6rem; }
    .halo { width: 124px; height: 124px; }
    .halo2 { width: 140px; height: 140px; }
    .video-wrap { width: 150px; height: 112px; }
    .btn { padding: 8px 12px; font-size: 0.76rem; }
  }
</style>
</head>
<body>
<div class="studio">
  <div class="top-bar">
    <div class="live-pill">
      <span id="dot" class="dot"></span>
      <span id="badgeText">Gemini Live • Hazır</span>
    </div>
    <div class="live-pill">__META_BADGE__</div>
  </div>

  <div class="center-stage">
    <div class="orb-stage">
      <div class="halo2"></div>
      <div id="halo" class="halo"></div>
      <div id="orb" class="orb" title="Konuşmayı Başlat / Bitir">✦</div>
    </div>
    <div id="videoWrap" class="video-wrap">
      <video id="liveVideo" autoplay playsinline webkit-playsinline muted></video>
      <span id="videoTag" class="video-tag">CANLI GÖRÜNTÜ</span>
    </div>
  </div>

  <div>
    <div id="statusTitle" class="status-title">__HAZIR_BASLIK__</div>
    <div id="statusSub" class="status-sub">__HAZIR_ALT__</div>
  </div>

  <div id="transcript" class="transcript-box">
    <div class="msg sys">🎧 Kulaklık kullanırsan yankı olmaz ve konuşurken sözünü anında kesebilirsin.</div>
  </div>

  <div class="controls">
    <button id="btnToggle" class="btn btn-start">📞 Başlat</button>
    <button id="btnMute" class="btn btn-sec" disabled>🔇 Sustur</button>
    <button id="btnCam" class="btn btn-sec" disabled>📷 Kamera</button>
    <button id="btnFlip" class="btn btn-sec" style="display:none;" disabled>🔄 Çevir</button>
    <button id="btnScreen" class="btn btn-sec" disabled>🖥️ Ekran Paylaş</button>
  </div>

  <div class="text-row">
    <input id="liveTextInput" type="text" placeholder="Görüşme sırasında metin de gönderebilirsin (Enter)..." disabled />
    <button id="btnSendText" class="btn btn-sec" style="padding:7px 14px;border-radius:10px;" disabled>Gönder</button>
  </div>
</div>

<canvas id="frameCanvas" width="640" height="360" style="display:none;"></canvas>

<script>
const CFG = __CFG_JSON__;

const orb = document.getElementById('orb');
const halo = document.getElementById('halo');
const dot = document.getElementById('dot');
const badgeText = document.getElementById('badgeText');
const statusTitle = document.getElementById('statusTitle');
const statusSub = document.getElementById('statusSub');
const transcript = document.getElementById('transcript');
const btnToggle = document.getElementById('btnToggle');
const btnMute = document.getElementById('btnMute');
const btnCam = document.getElementById('btnCam');
const btnFlip = document.getElementById('btnFlip');
const btnScreen = document.getElementById('btnScreen');
const liveTextInput = document.getElementById('liveTextInput');
const btnSendText = document.getElementById('btnSendText');
const videoWrap = document.getElementById('videoWrap');
const liveVideo = document.getElementById('liveVideo');
const videoTag = document.getElementById('videoTag');
const frameCanvas = document.getElementById('frameCanvas');
const frameCtx = frameCanvas.getContext('2d');

const hasDisplayMedia = !!(
  (navigator.mediaDevices && navigator.mediaDevices.getDisplayMedia) ||
  (window.parent && window.parent.navigator && window.parent.navigator.mediaDevices && window.parent.navigator.mediaDevices.getDisplayMedia)
);
const isMobileUA = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent || '');

if (CFG.translateMode) {
  btnCam.style.display = 'none';
  btnScreen.style.display = 'none';
} else if (!hasDisplayMedia || isMobileUA) {
  btnScreen.style.display = 'none';
}

let ws = null;
let micStream = null;
let videoStream = null;
let videoMode = ''; // '' | 'cam' | 'screen'
let camFacing = 'user'; // 'user' | 'environment'
let videoTimer = null;
let inCtx = null;
let outCtx = null;
let processor = null;
let sourceNode = null;
let isLive = false;
let isMuted = false;
let nextPlayTime = 0;
let activeSources = [];
let currentUserBubble = null;
let currentAiBubble = null;
let speakingResetTimer = null;

function addSys(text) {
  const d = document.createElement('div');
  d.className = 'msg sys';
  d.textContent = text;
  transcript.appendChild(d);
  transcript.scrollTop = transcript.scrollHeight;
}

function appendBubble(who, chunk) {
  if (!chunk) return;
  if (who === 'user') {
    currentAiBubble = null;
    if (!currentUserBubble) {
      currentUserBubble = document.createElement('div');
      currentUserBubble.className = 'msg user';
      currentUserBubble.textContent = 'Sen: ';
      transcript.appendChild(currentUserBubble);
    }
    currentUserBubble.textContent += chunk;
  } else {
    currentUserBubble = null;
    if (!currentAiBubble) {
      currentAiBubble = document.createElement('div');
      currentAiBubble.className = 'msg ai';
      currentAiBubble.textContent = CFG.translateMode ? 'Çeviri: ' : 'Comolokko: ';
      transcript.appendChild(currentAiBubble);
    }
    currentAiBubble.textContent += chunk;
  }
  transcript.scrollTop = transcript.scrollHeight;
}

function setState(mode, title, sub) {
  dot.className = 'dot ' + mode;
  orb.className = 'orb ' + (mode === 'speaking' ? 'speaking' : (mode === 'listening' ? 'listening' : ''));
  if (title) statusTitle.textContent = title;
  if (sub !== undefined) statusSub.textContent = sub;
  const labels = {
    connecting: 'Bağlanıyor...',
    listening: 'Canlı • Dinliyor',
    speaking: CFG.translateMode ? 'Canlı • Çeviriyor' : 'Canlı • Konuşuyor',
    muted: 'Canlı • Mikrofon Kapalı',
    '': 'Gemini Live • Hazır'
  };
  badgeText.textContent = labels[mode] || 'Gemini Live';
}

function pulseOrb(level) {
  const s = 1 + Math.min(0.24, level * 1.4);
  orb.style.transform = `scale(${s.toFixed(3)})`;
  halo.style.transform = `scale(${(1 + Math.min(0.35, level * 2.0)).toFixed(3)})`;
}

function downsampleTo16k(float32Buf, inputRate) {
  if (inputRate === 16000) {
    const out = new Int16Array(float32Buf.length);
    for (let i = 0; i < float32Buf.length; i++) {
      const s = Math.max(-1, Math.min(1, float32Buf[i]));
      out[i] = s < 0 ? s * 0x8000 : s * 0x7FFF;
    }
    return out;
  }
  const ratio = inputRate / 16000;
  const newLen = Math.round(float32Buf.length / ratio);
  const out = new Int16Array(newLen);
  let offsetResult = 0, offsetBuffer = 0;
  while (offsetResult < newLen) {
    const nextOffsetBuffer = Math.round((offsetResult + 1) * ratio);
    let accum = 0, count = 0;
    for (let i = offsetBuffer; i < nextOffsetBuffer && i < float32Buf.length; i++) {
      accum += float32Buf[i];
      count++;
    }
    const sample = count > 0 ? Math.max(-1, Math.min(1, accum / count)) : 0;
    out[offsetResult] = sample < 0 ? sample * 0x8000 : sample * 0x7FFF;
    offsetResult++;
    offsetBuffer = nextOffsetBuffer;
  }
  return out;
}

function int16ToBase64(int16Arr) {
  const bytes = new Uint8Array(int16Arr.buffer);
  let bin = '';
  const step = 0x8000;
  for (let i = 0; i < bytes.length; i += step) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, i + step));
  }
  return btoa(bin);
}

function stopPlaybackQueue() {
  for (const src of activeSources) { try { src.stop(); } catch (e) {} }
  activeSources = [];
  if (outCtx) nextPlayTime = outCtx.currentTime;
}

function playPcm24k(base64Data) {
  if (!outCtx) return;
  if (outCtx.state === 'suspended') outCtx.resume();
  const bin = atob(base64Data);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const int16 = new Int16Array(bytes.buffer);
  const float32 = new Float32Array(int16.length);
  let sumSq = 0;
  for (let i = 0; i < int16.length; i++) {
    const v = int16[i] / 32768.0;
    float32[i] = v;
    sumSq += v * v;
  }
  pulseOrb(Math.sqrt(sumSq / Math.max(1, float32.length)) * 1.3);

  const audioBuf = outCtx.createBuffer(1, float32.length, 24000);
  audioBuf.getChannelData(0).set(float32);
  const src = outCtx.createBufferSource();
  src.buffer = audioBuf;
  src.connect(outCtx.destination);
  const startAt = Math.max(outCtx.currentTime + 0.015, nextPlayTime);
  src.start(startAt);
  nextPlayTime = startAt + audioBuf.duration;
  activeSources.push(src);
  src.onended = () => { activeSources = activeSources.filter(s => s !== src); };

  setState('speaking', CFG.translateMode ? 'Anlık çeviri konuşuluyor…' : 'Comolokko konuşuyor…', 'Sözünü kesmek için konuşmaya başlaman yeterli.');
  clearTimeout(speakingResetTimer);
  speakingResetTimer = setTimeout(() => {
    if (isLive && activeSources.length === 0) {
      setState(isMuted ? 'muted' : 'listening', isMuted ? 'Mikrofon susturuldu' : 'Dinliyorum, konuşabilirsin…', '');
      pulseOrb(0);
    }
  }, Math.max(250, (nextPlayTime - outCtx.currentTime) * 1000 + 180));
}

async function getMediaDevice(fnName, constraints) {
  try {
    if (navigator.mediaDevices && navigator.mediaDevices[fnName]) {
      return await navigator.mediaDevices[fnName](constraints);
    }
  } catch (e1) {
    try {
      if (window.parent && window.parent.navigator && window.parent.navigator.mediaDevices && window.parent.navigator.mediaDevices[fnName]) {
        return await window.parent.navigator.mediaDevices[fnName](constraints);
      }
    } catch (e2) {}
    throw e1;
  }
  throw new Error('Tarayıcı bu medya özelliğini desteklemiyor.');
}

function stopVideoShare() {
  if (videoTimer) { clearInterval(videoTimer); videoTimer = null; }
  if (videoStream) {
    try { videoStream.getTracks().forEach(t => t.stop()); } catch (e) {}
    videoStream = null;
  }
  videoMode = '';
  liveVideo.srcObject = null;
  videoWrap.classList.remove('on');
  btnCam.className = 'btn btn-sec';
  btnScreen.className = 'btn btn-sec';
  btnCam.textContent = '📷 Kamera';
  btnScreen.textContent = '🖥️ Ekran Paylaş';
  btnFlip.style.display = 'none';
  btnFlip.disabled = true;
}

async function toggleVideoMode(targetMode) {
  if (!isLive) return;
  if (videoMode === targetMode) {
    stopVideoShare();
    addSys('Görüntü paylaşımı kapatıldı.');
    return;
  }
  stopVideoShare();
  try {
    if (targetMode === 'cam') {
      videoStream = await getMediaDevice('getUserMedia', { video: { width: { ideal: 640 }, height: { ideal: 360 }, facingMode: camFacing }, audio: false });
      videoTag.textContent = camFacing === 'environment' ? '📷 ARKA KAMERA' : '📷 ÖN KAMERA';
      btnCam.className = 'btn btn-active';
      btnCam.textContent = '📷 Kamerayı Kapat';
      btnFlip.style.display = 'inline-flex';
      btnFlip.disabled = false;
    } else {
      videoStream = await getMediaDevice('getDisplayMedia', { video: { frameRate: 5 }, audio: false });
      videoTag.textContent = '🖥️ CANLI EKRAN';
      btnScreen.className = 'btn btn-active';
      btnScreen.textContent = '🖥️ Paylaşımı Durdur';
      btnFlip.style.display = 'none';
    }
    videoMode = targetMode;
    liveVideo.srcObject = videoStream;
    try { await liveVideo.play(); } catch (ep) {}
    videoWrap.classList.add('on');
    const vTrack = videoStream.getVideoTracks()[0];
    if (vTrack) vTrack.onended = () => stopVideoShare();

    addSys(targetMode === 'cam' ? '📷 Canlı kamera açıldı — gösterdiğin her şeyi Comolokko anında görüyor!' : '🖥️ Ekran paylaşımı açıldı — ekranındaki kodu/soruyu konuşarak sorabilirsin!');
    videoTimer = setInterval(() => {
      if (!isLive || !ws || ws.readyState !== WebSocket.OPEN || !liveVideo.videoWidth) return;
      frameCtx.drawImage(liveVideo, 0, 0, frameCanvas.width, frameCanvas.height);
      const dataUrl = frameCanvas.toDataURL('image/jpeg', 0.65);
      const b64 = dataUrl.split(',')[1];
      if (b64) {
        ws.send(JSON.stringify({
          realtimeInput: { video: { data: b64, mimeType: 'image/jpeg' } }
        }));
      }
    }, 1000);
  } catch (err) {
    addSys('⚠️ Görüntü izni verilmedi: ' + (err.message || err));
    stopVideoShare();
  }
}

async function startLive() {
  if (isLive) return;
  if (!CFG.token) {
    addSys('⚠️ Geçici oturum anahtarı alınamadı — lütfen "Yeni Oturum"a bas.');
    return;
  }
  setState('connecting', 'Mikrofon bağlanıyor…', 'Gemini Live bağlantısı kuruluyor');
  btnToggle.disabled = true;

  try {
    micStream = await getMediaDevice('getUserMedia', {
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 }
    });
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    inCtx = new AudioCtx();
    if (inCtx.state === 'suspended') await inCtx.resume();
    try {
      outCtx = new AudioCtx({ sampleRate: 24000 });
    } catch (eCtx) {
      outCtx = new AudioCtx();
    }
    if (outCtx.state === 'suspended') await outCtx.resume();
    nextPlayTime = outCtx.currentTime;

    const uri = `wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContentConstrained?access_token=${encodeURIComponent(CFG.token)}`;
    ws = new WebSocket(uri);

    ws.onopen = () => {
      let setupObj;
      if (CFG.translateMode) {
        setupObj = {
          setup: {
            model: CFG.model,
            generationConfig: {
              responseModalities: ['AUDIO'],
              translationConfig: {
                targetLanguageCode: CFG.targetLang,
                echoTargetLanguage: true
              }
            },
            inputAudioTranscription: {},
            outputAudioTranscription: {}
          }
        };
      } else {
        setupObj = {
          setup: {
            model: CFG.model,
            generationConfig: {
              responseModalities: ['AUDIO'],
              speechConfig: { voiceConfig: { prebuiltVoiceConfig: { voiceName: CFG.voice } } }
            },
            systemInstruction: { parts: [{ text: CFG.system }] },
            inputAudioTranscription: {},
            outputAudioTranscription: {}
          }
        };
      }
      ws.send(JSON.stringify(setupObj));
    };

    ws.onmessage = async (evt) => {
      try {
        const txt = (evt.data instanceof Blob) ? await evt.data.text() : evt.data;
        const msg = JSON.parse(txt);

        if (msg.setupComplete) {
          isLive = true;
          isMuted = false;
          btnToggle.disabled = false;
          btnToggle.className = 'btn btn-stop';
          btnToggle.textContent = '🔴 Bitir';
          btnMute.disabled = false;
          btnCam.disabled = false;
          btnScreen.disabled = false;
          liveTextInput.disabled = false;
          btnSendText.disabled = false;
          setState('listening', 'Bağlandı! Konuşabilirsin…', CFG.translateMode ? 'Konuştuğun anında hedef dile çevrilecek.' : 'İstersen 📷 Kamera veya 🖥️ Ekran Paylaş da açabilirsin.');
          addSys('✅ Canlı bağlantı kuruldu!');
          startMicStreaming();
          return;
        }

        const sc = msg.serverContent;
        if (!sc) return;

        if (sc.interrupted) {
          stopPlaybackQueue();
          currentAiBubble = null;
          setState(isMuted ? 'muted' : 'listening', 'Seni dinliyorum…', '');
        }
        if (sc.inputTranscription && sc.inputTranscription.text) appendBubble('user', sc.inputTranscription.text);
        if (sc.outputTranscription && sc.outputTranscription.text) appendBubble('ai', sc.outputTranscription.text);
        if (sc.modelTurn && Array.isArray(sc.modelTurn.parts)) {
          for (const p of sc.modelTurn.parts) {
            if (p.inlineData && p.inlineData.data) playPcm24k(p.inlineData.data);
          }
        }
        if (sc.turnComplete) { currentAiBubble = null; currentUserBubble = null; }
      } catch (err) {}
    };

    ws.onerror = () => addSys('⚠️ Canlı ses bağlantısında geçici hata oluştu. Yukarıdan "Yeni Oturum"a basıp tekrar dene.');
    ws.onclose = () => {
      const wasLive = isLive;
      stopLive(false);
      if (wasLive) addSys('📞 Görüşme sona erdi.');
    };
  } catch (err) {
    addSys('⚠️ Mikrofon izni verilmedi: ' + (err.message || err));
    stopLive(false);
  }
}

function startMicStreaming() {
  if (!inCtx || !micStream) return;
  sourceNode = inCtx.createMediaStreamSource(micStream);
  processor = inCtx.createScriptProcessor(4096, 1, 1);
  processor.onaudioprocess = (e) => {
    if (!isLive || isMuted || !ws || ws.readyState !== WebSocket.OPEN) return;
    const input = e.inputBuffer.getChannelData(0);
    let sum = 0;
    for (let i = 0; i < input.length; i++) sum += input[i] * input[i];
    if (activeSources.length === 0) pulseOrb(Math.sqrt(sum / input.length) * 2.2);
    const pcm16 = downsampleTo16k(input, inCtx.sampleRate);
    ws.send(JSON.stringify({ realtimeInput: { audio: { data: int16ToBase64(pcm16), mimeType: 'audio/pcm;rate=16000' } } }));
  };
  sourceNode.connect(processor);
  processor.connect(inCtx.destination);
}

function stopLive(closeWs = true) {
  isLive = false;
  isMuted = false;
  clearTimeout(speakingResetTimer);
  stopPlaybackQueue();
  stopVideoShare();
  try { if (processor) { processor.disconnect(); processor = null; } } catch (e) {}
  try { if (sourceNode) { sourceNode.disconnect(); sourceNode = null; } } catch (e) {}
  try { if (micStream) { micStream.getTracks().forEach(t => t.stop()); micStream = null; } } catch (e) {}
  try { if (inCtx) { inCtx.close(); inCtx = null; } } catch (e) {}
  try { if (outCtx) { outCtx.close(); outCtx = null; } } catch (e) {}
  try { if (closeWs && ws && ws.readyState <= 1) ws.close(); } catch (e) {}
  ws = null;
  pulseOrb(0);
  setState('', 'Görüşme Sonlandırıldı', 'Tekrar konuşmak için Başlat veya "Yeni Oturum"a bas.');
  btnToggle.disabled = false;
  btnToggle.className = 'btn btn-start';
  btnToggle.textContent = '📞 Başlat';
  btnMute.disabled = true;
  btnMute.textContent = '🔇 Sustur';
  btnCam.disabled = true;
  btnScreen.disabled = true;
  liveTextInput.disabled = true;
  btnSendText.disabled = true;
}

function sendLiveText() {
  const val = (liveTextInput.value || '').trim();
  if (!val || !isLive || !ws || ws.readyState !== WebSocket.OPEN) return;
  ws.send(JSON.stringify({ realtimeInput: { text: val } }));
  appendBubble('user', val);
  currentUserBubble = null;
  liveTextInput.value = '';
}

btnToggle.onclick = () => { if (isLive) stopLive(true); else startLive(); };
orb.onclick = () => { if (isLive) stopLive(true); else startLive(); };
btnCam.onclick = () => toggleVideoMode('cam');
btnFlip.onclick = async () => {
  if (!isLive || videoMode !== 'cam') return;
  camFacing = (camFacing === 'user') ? 'environment' : 'user';
  stopVideoShare();
  await toggleVideoMode('cam');
};
btnScreen.onclick = () => toggleVideoMode('screen');
btnMute.onclick = () => {
  if (!isLive) return;
  isMuted = !isMuted;
  btnMute.textContent = isMuted ? '🎙️ Sesi Aç' : '🔇 Sustur';
  if (isMuted && ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ realtimeInput: { audioStreamEnd: true } }));
  }
  setState(isMuted ? 'muted' : 'listening', isMuted ? 'Mikrofon susturuldu' : 'Dinliyorum, konuşabilirsin…', '');
};
btnSendText.onclick = sendLiveText;
liveTextInput.onkeydown = (e) => { if (e.key === 'Enter') sendLiveText(); };
window.addEventListener('beforeunload', () => stopLive(true));
window.addEventListener('pagehide', () => stopLive(true));
</script>
</body>
</html>""" \
        .replace("__CFG_JSON__", cfg_json) \
        .replace("__META_BADGE__", html.escape(baslik_badge)) \
        .replace("__HAZIR_BASLIK__", html.escape(hazir_baslik)) \
        .replace("__HAZIR_ALT__", html.escape(hazir_alt))
