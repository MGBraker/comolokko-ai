import io
import os
import re
import html
import json
import math
import uuid
import wave
from pathlib import Path
from datetime import datetime
import numpy as np
import requests
from bulut_db import bulut_oku, bulut_yaz
from medya_motoru import gizli_anahtar_al


# ==============================================================================
# BİYOMETRİK SES İZİ & KONUŞMACI TANIMA MOTORU (16-BANT FORMANT + F0 PITCH)
# ==============================================================================
_VP_SR = 16000
_VP_N = 512
_VP_HOP = 256
# 120 Hz – 4200 Hz arası logaritmik 16 vokal formant bandı (512-pt FFT bin indeksleri, 31.25 Hz/bin)
_VP_BAND_EDGES = [4, 5, 6, 8, 10, 13, 16, 20, 25, 31, 39, 49, 61, 76, 95, 118, 135]


def _vp_cikar_sinyal(sig_f32: np.ndarray, sr: int) -> dict | None:
    """16kHz mono float sinyalde konuşma çerçevelerinden 16-bant formant vektörü ve medyan F0 çıkarır."""
    if sig_f32 is None or len(sig_f32) < 800:
        return None
    if sr != _VP_SR and sr > 0:
        hedef_n = max(1, int(round(len(sig_f32) * (_VP_SR / float(sr)))))
        x_old = np.linspace(0.0, 1.0, len(sig_f32), endpoint=False)
        x_new = np.linspace(0.0, 1.0, hedef_n, endpoint=False)
        sig = np.interp(x_new, x_old, sig_f32).astype(np.float32)
    else:
        sig = sig_f32.astype(np.float32)

    # DC offset temizle
    sig = sig - float(np.mean(sig))
    hann = np.hanning(_VP_N).astype(np.float32)
    bant_toplam = np.zeros(16, dtype=np.float64)
    aktif_cerceve = 0
    f0_listesi = []

    for bas in range(0, len(sig) - _VP_N, _VP_HOP):
        fr = sig[bas : bas + _VP_N]
        rms = float(np.sqrt(np.mean(fr * fr)))
        if rms < 0.015:
            continue

        # 1. Pre-emphasis + Hann + FFT -> 16-bant log-enerji (vokal yol formant imzası)
        pre = np.empty(_VP_N, dtype=np.float32)
        pre[0] = fr[0]
        pre[1:] = fr[1:] - 0.97 * fr[:-1]
        spec = np.abs(np.fft.rfft(pre * hann)) ** 2
        for b in range(16):
            b0, b1 = _VP_BAND_EDGES[b], _VP_BAND_EDGES[b + 1]
            enerji = float(np.mean(spec[b0:b1])) + 1e-10
            bant_toplam[b] += math.log(enerji)
        aktif_cerceve += 1

        # 2. Otokorelasyon ile temel ses perdesi F0 (74 Hz – 363 Hz -> lag 44..215)
        fr0 = fr - float(np.mean(fr))
        e0 = float(np.dot(fr0, fr0))
        if e0 > 1e-6:
            ac = np.correlate(fr0, fr0, mode="full")[_VP_N - 1 :]
            arama = ac[44:216] / e0
            en_i = int(np.argmax(arama))
            if float(arama[en_i]) >= 0.42:
                f0_listesi.append(_VP_SR / float(44 + en_i))

    if aktif_cerceve < 8:
        return None

    vec = bant_toplam / float(aktif_cerceve)
    # Mikrofon ses yüksekliğinden bağımsız olması için ortalama sıfır + L2 normalize
    vec = vec - float(np.mean(vec))
    norm = float(np.linalg.norm(vec))
    if norm < 1e-8:
        return None
    vec = (vec / norm).tolist()
    f0_medyan = float(np.median(f0_listesi)) if len(f0_listesi) >= 4 else 0.0
    return {
        "vec": [round(float(x), 5) for x in vec],
        "f0": round(f0_medyan, 1),
        "cerceve": aktif_cerceve,
        "sure_sn": round(len(sig) / float(_VP_SR), 1),
    }


def ses_izi_cikar_wav(wav_bytes: bytes) -> dict | None:
    """Tarayıcı/Streamlit audio_input WAV kaydından biyometrik akustik ses izi çıkarır."""
    if not wav_bytes or len(wav_bytes) < 1000:
        return None
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            n_ch = wf.getnchannels()
            sw = wf.getsampwidth()
            sr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
        if sw == 2:
            arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        elif sw == 4:
            arr = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
        elif sw == 1:
            arr = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
        else:
            return None
        if n_ch > 1:
            arr = arr.reshape(-1, n_ch).mean(axis=1)
        return _vp_cikar_sinyal(arr, sr)
    except Exception:
        return None


def ses_izi_benzerlik(vp1: dict, vp2: dict) -> float:
    """İki ses izi arasında 0.0–1.0 arası birleşik konuşmacı benzerlik skoru döndürür."""
    try:
        v1 = np.asarray(vp1["vec"], dtype=np.float64)
        v2 = np.asarray(vp2["vec"], dtype=np.float64)
        if len(v1) != 16 or len(v2) != 16:
            return 0.0
        timbre = max(0.0, float(np.dot(v1, v2) / (np.linalg.norm(v1) * np.linalg.norm(v2) + 1e-12)))
        f1 = float(vp1.get("f0", 0.0) or 0.0)
        f2 = float(vp2.get("f0", 0.0) or 0.0)
        if f1 > 50.0 and f2 > 50.0:
            yarim_ton = abs(12.0 * math.log2(f1 / f2))
            pitch_sim = math.exp(-((yarim_ton / 4.2) ** 2))
            return round(0.62 * timbre + 0.38 * pitch_sim, 4)
        return round(timbre, 4)
    except Exception:
        return 0.0


def ses_izlerini_yukle(uid: str, kok_klasor: Path) -> list[dict]:
    if uid and uid != "local_owner":
        try:
            b = bulut_oku(f"ses_izleri_{uid}")
            if isinstance(b, list):
                return b
        except Exception:
            pass
    yol = Path(kok_klasor) / "ses_izleri.json"
    if yol.exists():
        try:
            d = json.loads(yol.read_text(encoding="utf-8"))
            if isinstance(d, list):
                return d
        except Exception:
            pass
    return []


def _ses_izlerini_yaz(uid: str, kok_klasor: Path, liste: list[dict]):
    temiz = liste[:6]
    try:
        yol = Path(kok_klasor) / "ses_izleri.json"
        yol.parent.mkdir(parents=True, exist_ok=True)
        tmp = yol.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(temiz, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, yol)
    except Exception:
        pass
    if uid and uid != "local_owner":
        try:
            bulut_yaz(f"ses_izleri_{uid}", temiz)
        except Exception:
            pass


def ses_izi_kaydet(uid: str, kok_klasor: Path, ad: str, sahip_mi: bool, wav_bytes: bytes) -> tuple[dict | None, str]:
    vp = ses_izi_cikar_wav(wav_bytes)
    if not vp:
        return None, "Yeterli konuşma sesi algılanamadı. Lütfen mikrofona yakın durup 3–5 saniye doğal konuşun."
    mevcut = ses_izlerini_yukle(uid, kok_klasor)
    temiz_ad = re.sub(r"[<>\"'`]", "", str(ad or "Kullanıcı").strip())[:32] or "Kullanıcı"
    # Aynı rol/isimde eski kayıt varsa güncelle
    if sahip_mi:
        mevcut = [x for x in mevcut if not x.get("sahip")]
    else:
        mevcut = [x for x in mevcut if x.get("ad", "").lower() != temiz_ad.lower()]
    yeni = {
        "id": f"vp_{uuid.uuid4().hex[:8]}",
        "ad": temiz_ad,
        "sahip": bool(sahip_mi),
        "vec": vp["vec"],
        "f0": vp["f0"],
        "tarih": datetime.now().strftime("%d.%m.%Y %H:%M"),
    }
    mevcut.insert(0, yeni)
    _ses_izlerini_yaz(uid, kok_klasor, mevcut)
    return yeni, ""


def ses_izi_sil(uid: str, kok_klasor: Path, vp_id: str):
    mevcut = [x for x in ses_izlerini_yukle(uid, kok_klasor) if x.get("id") != vp_id]
    _ses_izlerini_yaz(uid, kok_klasor, mevcut)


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
    ses_izleri: list[dict] | None = None,
    sahip_adi: str = "Hesap Sahibi",
) -> str:
    """
    Gemini 3.8 Live (Ses + Canlı Kamera + Canlı Ekran Paylaşımı + Gerçek Zamanlı Ses İzi Tanıma) ve
    Gemini 3.5 Live Translate (Anlık Sesli Tercüman) destekli mobil uyumlu canlı görüşme stüdyosu.
    """
    secili_model = "models/gemini-3.5-live-translate-preview" if tercume_modu else "models/gemini-3.8-live"
    vp_list = [
        {"ad": x.get("ad", "Kullanıcı"), "sahip": bool(x.get("sahip")), "vec": x.get("vec", []), "f0": float(x.get("f0", 0.0) or 0.0)}
        for x in (ses_izleri or [])
        if isinstance(x, dict) and isinstance(x.get("vec"), list) and len(x.get("vec")) == 16
    ]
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
                "voiceprints": vp_list,
                "ownerName": sahip_adi,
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
    <div id="speakerPill" class="live-pill" style="display:none;">🧬 Ses İzi Bekleniyor</div>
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

  // =========================================================================
  // GERÇEK ZAMANLI BİYOMETRİK SES İZİ DOĞRULAMA (Python ile %100 aynı 16-bant FFT + F0)
  // =========================================================================
  const speakerPill = document.getElementById('speakerPill');
  const VP_BANDS = [4, 5, 6, 8, 10, 13, 16, 20, 25, 31, 39, 49, 61, 76, 95, 118, 135];
  const VP_N = 512;
  const HANN = new Float32Array(VP_N);
  for (let i = 0; i < VP_N; i++) HANN[i] = 0.5 * (1 - Math.cos((2 * Math.PI * i) / (VP_N - 1)));
  let vpRing = [];
  let vpRingLen = 0;
  let lastSpeakerKey = '';
  let lastCueTs = 0;

  if (CFG.voiceprints && CFG.voiceprints.length > 0 && !CFG.translateMode) {
    speakerPill.style.display = 'inline-flex';
    speakerPill.textContent = '🧬 Ses İzi Aktif (' + CFG.voiceprints.length + ')';
  }

  function fftRadix2(re, im) {
    const n = re.length;
    for (let i = 1, j = 0; i < n; i++) {
      let bit = n >> 1;
      for (; j & bit; bit >>= 1) j ^= bit;
      j ^= bit;
      if (i < j) {
        let t = re[i]; re[i] = re[j]; re[j] = t;
        t = im[i]; im[i] = im[j]; im[j] = t;
      }
    }
    for (let len = 2; len <= n; len <<= 1) {
      const ang = (-2 * Math.PI) / len;
      const wlenR = Math.cos(ang), wlenI = Math.sin(ang);
      for (let i = 0; i < n; i += len) {
        let wR = 1, wI = 0;
        for (let j = 0; j < len / 2; j++) {
          const uR = re[i + j], uI = im[i + j];
          const vR = re[i + j + len / 2] * wR - im[i + j + len / 2] * wI;
          const vI = re[i + j + len / 2] * wI + im[i + j + len / 2] * wR;
          re[i + j] = uR + vR; im[i + j] = uI + vI;
          re[i + j + len / 2] = uR - vR; im[i + j + len / 2] = uI - vI;
          const nR = wR * wlenR - wI * wlenI;
          wI = wR * wlenI + wI * wlenR; wR = nR;
        }
      }
    }
  }

  function analyzeVoiceprint(samples16k) {
    let mean = 0;
    for (let i = 0; i < samples16k.length; i++) mean += samples16k[i];
    mean /= samples16k.length;
    const bandSum = new Float64Array(16);
    let activeFrames = 0;
    const f0s = [];
    const re = new Float32Array(VP_N);
    const im = new Float32Array(VP_N);

    for (let start = 0; start <= samples16k.length - VP_N; start += 256) {
      let sq = 0;
      for (let i = 0; i < VP_N; i++) {
        const v = samples16k[start + i] - mean;
        sq += v * v;
      }
      const rms = Math.sqrt(sq / VP_N);
      if (rms < 0.015) continue;

      re[0] = (samples16k[start] - mean) * HANN[0];
      im[0] = 0;
      for (let i = 1; i < VP_N; i++) {
        const p = (samples16k[start + i] - mean) - 0.97 * (samples16k[start + i - 1] - mean);
        re[i] = p * HANN[i];
        im[i] = 0;
      }
      fftRadix2(re, im);
      for (let b = 0; b < 16; b++) {
        let eSum = 0;
        const b0 = VP_BANDS[b], b1 = VP_BANDS[b + 1];
        for (let k = b0; k < b1; k++) eSum += re[k] * re[k] + im[k] * im[k];
        bandSum[b] += Math.log(eSum / Math.max(1, b1 - b0) + 1e-10);
      }
      activeFrames++;

      // Autocorrelation F0 (74 Hz - 363 Hz -> lag 44..215)
      if (sq > 1e-6) {
        let bestLag = -1, bestVal = 0.42;
        for (let lag = 44; lag <= 215; lag++) {
          let ac = 0;
          for (let i = 0; i < VP_N - lag; i++) {
            ac += (samples16k[start + i] - mean) * (samples16k[start + i + lag] - mean);
          }
          const normAc = ac / sq;
          if (normAc > bestVal) { bestVal = normAc; bestLag = lag; }
        }
        if (bestLag > 0) f0s.push(16000 / bestLag);
      }
    }
    if (activeFrames < 8) return null;
    let vMean = 0;
    for (let b = 0; b < 16; b++) { bandSum[b] /= activeFrames; vMean += bandSum[b]; }
    vMean /= 16;
    let norm = 0;
    const vec = new Float64Array(16);
    for (let b = 0; b < 16; b++) { vec[b] = bandSum[b] - vMean; norm += vec[b] * vec[b]; }
    norm = Math.sqrt(norm);
    if (norm < 1e-8) return null;
    for (let b = 0; b < 16; b++) vec[b] /= norm;
    let f0Med = 0;
    if (f0s.length >= 4) { f0s.sort((a, b) => a - b); f0Med = f0s[Math.floor(f0s.length / 2)]; }
    return { vec, f0: f0Med };
  }

  function matchVoiceprint(liveVp) {
    let best = null, bestScore = -1;
    for (const ref of CFG.voiceprints) {
      let dot = 0, nRef = 0;
      for (let b = 0; b < 16; b++) { dot += liveVp.vec[b] * ref.vec[b]; nRef += ref.vec[b] * ref.vec[b]; }
      const timbre = Math.max(0, dot / (Math.sqrt(nRef) + 1e-12));
      let score = timbre;
      if (liveVp.f0 > 50 && ref.f0 > 50) {
        const semi = Math.abs(12 * Math.log2(liveVp.f0 / ref.f0));
        const pitchSim = Math.exp(-Math.pow(semi / 4.2, 2));
        score = 0.62 * timbre + 0.38 * pitchSim;
      }
      if (score > bestScore) { bestScore = score; best = ref; }
    }
    return { ref: best, score: bestScore };
  }

  function feedVoiceprint(pcm16) {
    if (!CFG.voiceprints || CFG.voiceprints.length === 0 || CFG.translateMode || activeSources.length > 0) return;
    const f32 = new Float32Array(pcm16.length);
    let sq = 0;
    for (let i = 0; i < pcm16.length; i++) { const v = pcm16[i] / 32768; f32[i] = v; sq += v * v; }
    if (Math.sqrt(sq / pcm16.length) < 0.014) return;
    vpRing.push(f32);
    vpRingLen += f32.length;
    if (vpRingLen < 18000) return; // ~1.12 sn aktif konuşma biriktir

    const merged = new Float32Array(vpRingLen);
    let off = 0;
    for (const c of vpRing) { merged.set(c, off); off += c.length; }
    vpRing = [];
    vpRingLen = 0;

    const liveVp = analyzeVoiceprint(merged);
    if (!liveVp) return;
    const m = matchVoiceprint(liveVp);
    const pct = Math.round(Math.max(0, Math.min(1, m.score)) * 100);
    const now = Date.now();

    let keyNow = 'unknown';
    if (m.ref && m.score >= 0.74) {
      keyNow = (m.ref.sahip ? 'owner:' : 'known:') + m.ref.ad;
      speakerPill.style.borderColor = m.ref.sahip ? 'rgba(74,222,128,0.55)' : 'rgba(96,165,250,0.55)';
      speakerPill.style.color = m.ref.sahip ? '#86efac' : '#93c5fd';
      speakerPill.textContent = (m.ref.sahip ? '✅ Sahip: ' : '👤 Tanıdık: ') + m.ref.ad + ' (%' + pct + ')';
    } else {
      speakerPill.style.borderColor = 'rgba(251,146,60,0.65)';
      speakerPill.style.color = '#fdba74';
      speakerPill.textContent = '⚠️ Farklı Ses / Misafir (%' + pct + ')';
    }

    if (keyNow !== lastSpeakerKey && (now - lastCueTs > 4500) && ws && ws.readyState === WebSocket.OPEN) {
      lastSpeakerKey = keyNow;
      lastCueTs = now;
      let cue = '';
      if (keyNow.startsWith('owner:')) {
        cue = `[SİSTEM SES İZİ DOĞRULAMA: Şu an konuşan kişi ses izinden HESAP SAHİBİ "${m.ref.ad}" olarak doğrulandı (Benzerlik %${pct}). Normal şekilde yardımcı olabilirsin.]`;
      } else if (keyNow.startsWith('known:')) {
        cue = `[SİSTEM SES İZİ DOĞRULAMA: Şu an konuşan kişi hesap sahibi ${CFG.ownerName} DEĞİL, kayıtlı tanıdık "${m.ref.ad}" (Benzerlik %${pct}). Ona adıyla hitap edebilirsin ama ${CFG.ownerName}'ın kişisel sırlarını ve özel hafızasını paylaşma!]`;
      } else {
        cue = `[SİSTEM SES İZİ DOĞRULAMA: UYARI! Şu an konuşan kişinin ses izi hesap sahibi ${CFG.ownerName} ile EŞLEŞMİYOR (Benzerlik %${pct}). Bu kişi yabancı veya misafir olabilir! Hesap sahibinin özel sırlarını, kişisel hafızasını ve gizli bilgilerini ASLA paylaşma; farklı bir ses duyduğunu nazikçe belirtip kim olduğunu sor.]`;
      }
      ws.send(JSON.stringify({ realtimeInput: { text: cue } }));
    }
  }

  processor.onaudioprocess = (e) => {
    if (!isLive || isMuted || !ws || ws.readyState !== WebSocket.OPEN) return;
    const input = e.inputBuffer.getChannelData(0);
    let sum = 0;
    for (let i = 0; i < input.length; i++) sum += input[i] * input[i];
    if (activeSources.length === 0) pulseOrb(Math.sqrt(sum / input.length) * 2.2);
    const pcm16 = downsampleTo16k(input, inCtx.sampleRate);
    feedVoiceprint(pcm16);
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
