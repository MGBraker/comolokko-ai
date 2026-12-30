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
    varsayilan_goruntulu: bool = False,
) -> str:
    """
    Gemini 4 Live (Ses + Canlı Kamera + Canlı Ekran Paylaşımı + Dudak Senkronlu Mimikli AI Avatar +
    Gerçek Zamanlı Ses İzi Tanıma) ve Gemini 4 Live Translate (Anlık Sesli Tercüman) destekli
    karşılıklı sesli & görüntülü görüşme stüdyosu.
    """
    secili_model = "models/gemini-4-live-translate" if tercume_modu else "models/gemini-4-live"
    yedek_model = "models/gemini-3.5-live-translate-preview" if tercume_modu else "models/gemini-3.8-live"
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
                "fallbackModel": yedek_model,
                "voice": ses_adi if ses_adi in SES_PROFILLERI else "Aoede",
                "system": sistem_talimati,
                "langLabel": dil_etiketi,
                "translateMode": bool(tercume_modu),
                "targetLang": hedef_dil_kodu,
                "voiceprints": vp_list,
                "ownerName": sahip_adi,
                "defaultVideo": bool(varsayilan_goruntulu and not tercume_modu),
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
        else "Karşılıklı Sesli & Görüntülü Görüşmeye Hazır"
    )
    hazir_alt = (
        "Başlat'a bas ve kendi dilinde konuş — seçtiğin hedef dile anında sesli çevrilsin."
        if tercume_modu
        else "📹 Görüntülü Başlat ile yüz yüze görüşmeye geç veya 📞 Sesli Başlat ile konuş — ekran paylaşımı da açık!"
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
    height: 688px;
    border-radius: 22px;
    background: radial-gradient(ellipse 90% 65% at 50% 15%, rgba(217,119,87,0.16), rgba(99,102,241,0.08) 45%, #0e0f14 88%);
    border: 1px solid rgba(255,255,255,0.11);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: space-between;
    padding: 14px 16px 12px 16px;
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
  .top-left, .top-right { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
  .live-pill {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    padding: 5px 11px;
    border-radius: 999px;
    background: rgba(255,255,255,0.055);
    border: 1px solid rgba(255,255,255,0.10);
    font-size: 0.74rem;
    color: #d6d4cd;
  }
  .live-pill.timer { font-variant-numeric: tabular-nums; color: #fbbf24; border-color: rgba(251,191,36,0.28); display: none; }
  .live-pill.timer.on { display: inline-flex; }
  .dot { width: 8px; height: 8px; border-radius: 50%; background: #787670; transition: all 0.25s ease; }
  .dot.listening  { background: #22c55e; box-shadow: 0 0 12px #22c55e; }
  .dot.speaking   { background: #d97757; box-shadow: 0 0 14px #d97757; }
  .dot.connecting { background: #f59e0b; box-shadow: 0 0 12px #f59e0b; }
  .dot.muted      { background: #ef4444; box-shadow: 0 0 10px #ef4444; }

  .avatar-mode-btn {
    background: rgba(255,255,255,0.06);
    border: 1px solid rgba(255,255,255,0.12);
    color: #d6d4cd;
    border-radius: 999px;
    padding: 4px 10px;
    font-size: 0.72rem;
    cursor: pointer;
    transition: all 0.15s ease;
  }
  .avatar-mode-btn:hover { background: rgba(255,255,255,0.13); }

  /* Face-to-Face Video Call Stage */
  .call-stage {
    position: relative;
    width: 100%;
    height: 274px;
    margin-top: 8px;
    border-radius: 18px;
    overflow: hidden;
    background: radial-gradient(circle at 50% 42%, rgba(36,41,66,0.92) 0%, rgba(16,18,28,0.98) 68%, #090a0f 100%);
    border: 1px solid rgba(255,255,255,0.09);
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: inset 0 0 60px rgba(0,0,0,0.55);
  }
  .ai-canvas-wrap {
    position: relative;
    width: 100%;
    height: 100%;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  #avatarCanvas {
    width: 100%;
    height: 100%;
    display: block;
    cursor: pointer;
  }
  .ai-name-tag {
    position: absolute;
    bottom: 10px;
    left: 12px;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: rgba(10,12,18,0.72);
    backdrop-filter: blur(8px);
    border: 1px solid rgba(255,255,255,0.12);
    color: #f4f3ef;
    font-size: 0.74rem;
    font-weight: 600;
    padding: 4px 10px;
    border-radius: 999px;
  }
  .ai-wave {
    position: absolute;
    bottom: 10px;
    left: 50%;
    transform: translateX(-50%);
    display: flex;
    align-items: flex-end;
    gap: 3px;
    height: 22px;
    pointer-events: none;
  }
  .ai-wave span {
    width: 3px;
    height: 4px;
    border-radius: 3px;
    background: linear-gradient(180deg, #fbbf24, #d97757);
    transition: height 0.06s ease-out, background 0.25s ease;
    opacity: 0.85;
  }
  .ai-wave.listening span { background: linear-gradient(180deg, #86efac, #10b981); }

  /* User PiP Video Feed (FaceTime / Meet style) */
  .video-wrap {
    display: none;
    position: absolute;
    right: 12px;
    bottom: 12px;
    width: 196px;
    height: 124px;
    border-radius: 14px;
    overflow: hidden;
    border: 2px solid rgba(217,119,87,0.65);
    background: #000;
    box-shadow: 0 12px 32px rgba(0,0,0,0.68);
    z-index: 6;
  }
  .video-wrap.on { display: block; }
  .video-wrap video { width: 100%; height: 100%; object-fit: cover; }
  .video-wrap.mirror video { transform: scaleX(-1); }
  .video-tag {
    position: absolute; top: 6px; left: 7px;
    background: rgba(0,0,0,0.72); color: #ffd0be;
    font-size: 0.64rem; font-weight: 700; padding: 2px 7px; border-radius: 999px;
  }

  .status-block { width: 100%; margin-top: 6px; }
  .status-title { font-size: 0.96rem; font-weight: 600; color: #f4f3ef; text-align: center; min-height: 20px; }
  .status-sub { font-size: 0.74rem; color: #929089; text-align: center; margin-top: 2px; }

  .transcript-box {
    width: 100%;
    height: 132px;
    overflow-y: auto;
    border-radius: 14px;
    background: rgba(0,0,0,0.36);
    border: 1px solid rgba(255,255,255,0.08);
    padding: 8px 11px;
    display: flex;
    flex-direction: column;
    gap: 6px;
    margin: 7px 0;
  }
  .msg { max-width: 88%; padding: 6px 10px; border-radius: 11px; font-size: 0.81rem; line-height: 1.42; word-wrap: break-word; }
  .msg.user { align-self: flex-end; background: rgba(217,119,87,0.22); border: 1px solid rgba(217,119,87,0.38); color: #ffdfd3; }
  .msg.ai   { align-self: flex-start; background: rgba(255,255,255,0.065); border: 1px solid rgba(255,255,255,0.11); color: #f4f3ef; }
  .msg.sys  { align-self: center; background: transparent; color: #8c8a84; font-size: 0.73rem; padding: 2px 6px; text-align: center; }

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
    padding: 9px 15px;
    font-size: 0.81rem;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.16s ease;
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }
  .btn-video-start { background: linear-gradient(135deg, #d97757, #9333ea); color: #fff; border-color: rgba(255,255,255,0.24); box-shadow: 0 6px 22px rgba(217,119,87,0.38); }
  .btn-video-start:hover { transform: translateY(-1px); filter: brightness(1.08); }
  .btn-start { background: linear-gradient(135deg, #10b981, #059669); color: #fff; border-color: rgba(255,255,255,0.2); box-shadow: 0 5px 18px rgba(16,185,129,0.30); }
  .btn-start:hover { transform: translateY(-1px); filter: brightness(1.08); }
  .btn-stop { background: rgba(239,68,68,0.22); color: #fecaca; border-color: rgba(239,68,68,0.55); }
  .btn-sec { background: rgba(255,255,255,0.065); color: #e5e4e0; }
  .btn-sec:hover { background: rgba(255,255,255,0.13); }
  .btn-active { background: rgba(217,119,87,0.26); color: #ffd0be; border-color: rgba(217,119,87,0.58); }
  .btn:disabled { opacity: 0.40; cursor: not-allowed; transform: none; }

  .text-row { width: 100%; display: flex; gap: 6px; margin-top: 6px; }
  .text-row input {
    flex: 1; background: rgba(255,255,255,0.055); border: 1px solid rgba(255,255,255,0.10);
    border-radius: 10px; padding: 7px 11px; color: #f4f3ef; font-size: 0.80rem; outline: none;
  }
  .text-row input:focus { border-color: rgba(217,119,87,0.55); }

  @media (max-width: 600px) {
    .studio { height: 650px; padding: 11px; }
    .call-stage { height: 232px; }
    .video-wrap { width: 124px; height: 90px; right: 8px; bottom: 8px; }
    .btn { padding: 8px 11px; font-size: 0.75rem; }
  }
</style>
</head>
<body>
<div class="studio">
  <div class="top-bar">
    <div class="top-left">
      <div class="live-pill">
        <span id="dot" class="dot"></span>
        <span id="badgeText">Gemini 4 Live • Hazır</span>
      </div>
      <div id="callTimer" class="live-pill timer">⏱ 00:00</div>
      <div id="speakerPill" class="live-pill" style="display:none;">🧬 Ses İzi</div>
    </div>
    <div class="top-right">
      <button id="btnAvatarMode" class="avatar-mode-btn" title="Avatar görünümünü değiştir">🤖 Canlı Yüz</button>
      <div class="live-pill">__META_BADGE__</div>
    </div>
  </div>

  <div class="call-stage">
    <div class="ai-canvas-wrap">
      <canvas id="avatarCanvas" width="760" height="320" title="Görüşmeyi Başlat / Bitir"></canvas>
      <div class="ai-name-tag">✦ Comolokko AI <span id="aiModelPill" style="color:#fbbf24;font-weight:700;">LIVE 4</span></div>
      <div id="aiWave" class="ai-wave"></div>
    </div>
    <div id="videoWrap" class="video-wrap mirror">
      <video id="liveVideo" autoplay playsinline webkit-playsinline muted></video>
      <span id="videoTag" class="video-tag">📷 SEN</span>
    </div>
  </div>

  <div class="status-block">
    <div id="statusTitle" class="status-title">__HAZIR_BASLIK__</div>
    <div id="statusSub" class="status-sub">__HAZIR_ALT__</div>
  </div>

  <div id="transcript" class="transcript-box">
    <div class="msg sys">🎧 Kulaklık kullanırsan yankı olmaz; Comolokko konuşurken istediğin an sözünü kesip karşılıklı konuşabilirsin.</div>
  </div>

  <div class="controls">
    <button id="btnVideoStart" class="btn btn-video-start">📹 Görüntülü Başlat</button>
    <button id="btnToggle" class="btn btn-start">📞 Sesli Başlat</button>
    <button id="btnMute" class="btn btn-sec" disabled>🔇 Sustur</button>
    <button id="btnCam" class="btn btn-sec" disabled>📷 Kamera</button>
    <button id="btnFlip" class="btn btn-sec" style="display:none;" disabled>🔄 Çevir</button>
    <button id="btnScreen" class="btn btn-sec" disabled>🖥️ Ekran Paylaş</button>
  </div>

  <div class="text-row">
    <input id="liveTextInput" type="text" placeholder="Görüşme sırasında yazılı not/link de gönderebilirsin (Enter)..." disabled />
    <button id="btnSendText" class="btn btn-sec" style="padding:7px 14px;border-radius:10px;" disabled>Gönder</button>
  </div>
</div>

<canvas id="frameCanvas" width="640" height="360" style="display:none;"></canvas>

<script>
const CFG = __CFG_JSON__;

const avatarCanvas = document.getElementById('avatarCanvas');
const avCtx = avatarCanvas.getContext('2d');
const aiWave = document.getElementById('aiWave');
const aiModelPill = document.getElementById('aiModelPill');
const btnAvatarMode = document.getElementById('btnAvatarMode');
const callTimerEl = document.getElementById('callTimer');
const dot = document.getElementById('dot');
const badgeText = document.getElementById('badgeText');
const statusTitle = document.getElementById('statusTitle');
const statusSub = document.getElementById('statusSub');
const transcript = document.getElementById('transcript');
const btnVideoStart = document.getElementById('btnVideoStart');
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

// 18-bar audio spectrum visualizer
const WAVE_BARS = [];
for (let i = 0; i < 18; i++) {
  const sp = document.createElement('span');
  aiWave.appendChild(sp);
  WAVE_BARS.push(sp);
}

const hasDisplayMedia = !!(
  (navigator.mediaDevices && navigator.mediaDevices.getDisplayMedia) ||
  (window.parent && window.parent.navigator && window.parent.navigator.mediaDevices && window.parent.navigator.mediaDevices.getDisplayMedia)
);
const isMobileUA = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent || '');

if (CFG.translateMode) {
  btnVideoStart.style.display = 'none';
  btnCam.style.display = 'none';
  btnScreen.style.display = 'none';
  btnToggle.textContent = '📞 Tercümanı Başlat';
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
let outAnalyser = null;
let outFreqData = null;
let processor = null;
let sourceNode = null;
let isLive = false;
let isMuted = false;
let nextPlayTime = 0;
let activeSources = [];
let currentUserBubble = null;
let currentAiBubble = null;
let speakingResetTimer = null;
let callStartTs = 0;
let timerInterval = null;
let activeModelName = CFG.model;
let fallbackTried = false;
let startWithCamPending = false;

// =========================================================================
// 60FPS DUDAK SENKRONLU & MİMİKLİ CANLI AI AVATAR MOTORU
// =========================================================================
let avatarStyle = 'face'; // 'face' | 'orb'
let avatarModeState = 'idle'; // 'idle' | 'connecting' | 'listening' | 'speaking' | 'muted'
let userAudioLevel = 0;
let aiAudioLevel = 0;
let mouthOpen = 0;
let mouthWidth = 0;
let blinkVal = 0;
let nextBlinkAt = performance.now() + 2600;
let gazeX = 0, gazeY = 0, targetGazeX = 0, targetGazeY = 0;
let nextGazeAt = performance.now() + 1800;

btnAvatarMode.onclick = () => {
  avatarStyle = (avatarStyle === 'face') ? 'orb' : 'face';
  btnAvatarMode.textContent = (avatarStyle === 'face') ? '🤖 Canlı Yüz' : '✦ Enerji Küresi';
};

function drawAvatarLoop(now) {
  const w = avatarCanvas.width;
  const h = avatarCanvas.height;
  const cx = w * 0.5;
  const cy = h * 0.49;

  // Live FFT read from AI speech output for true syllable-level lip-sync!
  let liveAiAmp = 0;
  let liveHiFreq = 0;
  if (outAnalyser && outFreqData && activeSources.length > 0) {
    outAnalyser.getByteFrequencyData(outFreqData);
    let lowSum = 0, hiSum = 0;
    for (let i = 1; i < 16; i++) lowSum += outFreqData[i];
    for (let i = 16; i < 42; i++) hiSum += outFreqData[i];
    liveAiAmp = Math.min(1, (lowSum / (15 * 145)));
    liveHiFreq = Math.min(1, (hiSum / (26 * 120)));
  }
  aiAudioLevel = aiAudioLevel * 0.62 + liveAiAmp * 0.38;
  userAudioLevel = userAudioLevel * 0.78;

  // Update bottom 18-bar audio wave
  const waveLvl = avatarModeState === 'speaking' ? aiAudioLevel : (avatarModeState === 'listening' ? userAudioLevel : 0);
  aiWave.className = 'ai-wave' + (avatarModeState === 'listening' ? ' listening' : '');
  for (let i = 0; i < WAVE_BARS.length; i++) {
    const dist = 1 - Math.abs(i - 8.5) / 9.5;
    let barH = 3;
    if (waveLvl > 0.02) {
      const wobble = 0.65 + 0.35 * Math.sin(now * 0.015 + i * 0.85);
      barH = Math.max(4, Math.min(22, 4 + waveLvl * 20 * dist * wobble));
    }
    WAVE_BARS[i].style.height = barH.toFixed(1) + 'px';
  }

  // Smooth blink & natural gaze micro-movements
  if (now > nextBlinkAt) {
    blinkVal = 1.0;
    nextBlinkAt = now + 2400 + Math.random() * 3400;
  } else {
    blinkVal = Math.max(0, blinkVal - 0.14);
  }
  if (now > nextGazeAt) {
    const span = videoMode === 'cam' ? 5.5 : 3.2;
    targetGazeX = (Math.random() - 0.5) * span;
    targetGazeY = (Math.random() - 0.5) * (span * 0.65);
    nextGazeAt = now + 1600 + Math.random() * 2400;
  }
  gazeX += (targetGazeX - gazeX) * 0.06;
  gazeY += (targetGazeY - gazeY) * 0.06;

  // Smooth lip-sync mouth dynamics
  const targetOpen = avatarModeState === 'speaking' ? Math.min(1, aiAudioLevel * 1.45 + 0.06) : 0;
  const targetW = avatarModeState === 'speaking' ? (liveHiFreq - 0.3) * 0.55 : 0;
  mouthOpen += (targetOpen - mouthOpen) * 0.38;
  mouthWidth += (targetW - mouthWidth) * 0.25;

  avCtx.clearRect(0, 0, w, h);

  // Ambient aura glow behind avatar
  const glowR = 115 + (avatarModeState === 'speaking' ? aiAudioLevel * 55 : userAudioLevel * 45);
  const auraColor =
    avatarModeState === 'speaking'   ? 'rgba(217,119,87,0.42)' :
    avatarModeState === 'listening'  ? 'rgba(16,185,129,0.36)' :
    avatarModeState === 'connecting' ? 'rgba(245,158,11,0.32)' :
    avatarModeState === 'muted'      ? 'rgba(239,68,68,0.22)' :
                                       'rgba(124,58,237,0.28)';
  const gBg = avCtx.createRadialGradient(cx, cy, 18, cx, cy, glowR);
  gBg.addColorStop(0, auraColor);
  gBg.addColorStop(1, 'rgba(0,0,0,0)');
  avCtx.fillStyle = gBg;
  avCtx.beginPath();
  avCtx.arc(cx, cy, glowR, 0, Math.PI * 2);
  avCtx.fill();

  // Floating breath bob
  const bobY = Math.sin(now * 0.0022) * 3.5;

  if (avatarStyle === 'orb') {
    const r = 64 + waveLvl * 18;
    const og = avCtx.createRadialGradient(cx - 18, cy - 20 + bobY, 8, cx, cy + bobY, r);
    if (avatarModeState === 'speaking') {
      og.addColorStop(0, '#fde68a'); og.addColorStop(0.45, '#d97757'); og.addColorStop(0.85, '#ec4899'); og.addColorStop(1, '#3b0764');
    } else if (avatarModeState === 'listening') {
      og.addColorStop(0, '#86efac'); og.addColorStop(0.45, '#10b981'); og.addColorStop(0.85, '#0284c7'); og.addColorStop(1, '#0f172a');
    } else {
      og.addColorStop(0, '#ffb499'); og.addColorStop(0.45, '#d97757'); og.addColorStop(0.85, '#7c3aed'); og.addColorStop(1, '#1e1b2e');
    }
    avCtx.fillStyle = og;
    avCtx.beginPath();
    avCtx.arc(cx, cy + bobY, r, 0, Math.PI * 2);
    avCtx.fill();
    avCtx.strokeStyle = 'rgba(255,255,255,0.22)';
    avCtx.lineWidth = 1.6;
    avCtx.beginPath();
    avCtx.arc(cx, cy + bobY, r + 14 + waveLvl * 10, 0, Math.PI * 2);
    avCtx.stroke();
  } else {
    // Expressive Holographic Humanoid AI Face (Sleek, Friendly, Lip-Synced)
    const fy = cy + bobY;
    const headTilt = avatarModeState === 'listening' ? Math.sin(now * 0.002) * 0.035 : Math.sin(now * 0.0014) * 0.015;
    avCtx.save();
    avCtx.translate(cx, fy);
    avCtx.rotate(headTilt);

    // Subtle neck & shoulders silhouette
    const shGrad = avCtx.createLinearGradient(0, 68, 0, 145);
    shGrad.addColorStop(0, 'rgba(99,102,241,0.38)');
    shGrad.addColorStop(1, 'rgba(15,17,28,0.0)');
    avCtx.fillStyle = shGrad;
    avCtx.beginPath();
    avCtx.ellipse(0, 126, 98, 44, 0, Math.PI, 0);
    avCtx.fill();

    // Outer holo ring
    avCtx.strokeStyle = avatarModeState === 'speaking' ? 'rgba(251,191,36,0.38)' : (avatarModeState === 'listening' ? 'rgba(52,211,153,0.42)' : 'rgba(255,255,255,0.14)');
    avCtx.lineWidth = 2;
    avCtx.beginPath();
    avCtx.arc(0, -4, 92 + waveLvl * 12, 0, Math.PI * 2);
    avCtx.stroke();

    // Head base (warm futuristic glass-sculpted face)
    const headGrad = avCtx.createRadialGradient(-22, -36, 12, 0, -4, 86);
    headGrad.addColorStop(0, '#3a3f63');
    headGrad.addColorStop(0.55, '#1f2338');
    headGrad.addColorStop(1, '#121524');
    avCtx.fillStyle = headGrad;
    avCtx.beginPath();
    avCtx.ellipse(0, -6, 70, 82, 0, 0, Math.PI * 2);
    avCtx.fill();
    avCtx.strokeStyle = 'rgba(255,255,255,0.22)';
    avCtx.lineWidth = 1.6;
    avCtx.stroke();

    // Inner luminous visor mask
    const maskGrad = avCtx.createLinearGradient(0, -56, 0, 58);
    maskGrad.addColorStop(0, 'rgba(12,15,28,0.92)');
    maskGrad.addColorStop(1, 'rgba(22,26,46,0.88)');
    avCtx.fillStyle = maskGrad;
    avCtx.beginPath();
    avCtx.roundRect(-52, -46, 104, 90, 34);
    avCtx.fill();
    avCtx.strokeStyle = avatarModeState === 'speaking' ? 'rgba(217,119,87,0.55)' : (avatarModeState === 'listening' ? 'rgba(16,185,129,0.55)' : 'rgba(148,163,184,0.22)');
    avCtx.lineWidth = 1.4;
    avCtx.stroke();

    // Eyebrows (expressive lift when speaking/listening)
    const browLift = avatarModeState === 'speaking' ? -3.5 - aiAudioLevel * 4.5 : (avatarModeState === 'listening' ? -2.5 - userAudioLevel * 3 : 0);
    avCtx.strokeStyle = avatarModeState === 'speaking' ? '#ffd0be' : (avatarModeState === 'listening' ? '#a7f3d0' : '#cbd5e1');
    avCtx.lineWidth = 3;
    avCtx.lineCap = 'round';
    // Left brow
    avCtx.beginPath();
    avCtx.moveTo(-34, -24 + browLift);
    avCtx.quadraticCurveTo(-22, -30 + browLift, -11, -24 + browLift);
    avCtx.stroke();
    // Right brow
    avCtx.beginPath();
    avCtx.moveTo(11, -24 + browLift);
    avCtx.quadraticCurveTo(22, -30 + browLift, 34, -24 + browLift);
    avCtx.stroke();

    // Eyes (expressive luminous irises + blink + gaze)
    const eyeH = Math.max(1.8, 12.5 * (1 - blinkVal));
    const eyeGlow = avatarModeState === 'speaking' ? '#ffb499' : (avatarModeState === 'listening' ? '#6ee7b7' : '#93c5fd');
    for (const ex of [-22, 22]) {
      avCtx.save();
      avCtx.translate(ex + gazeX, -8 + gazeY);
      avCtx.shadowColor = eyeGlow;
      avCtx.shadowBlur = 12;
      avCtx.fillStyle = eyeGlow;
      avCtx.beginPath();
      avCtx.ellipse(0, 0, 9.5, eyeH, 0, 0, Math.PI * 2);
      avCtx.fill();
      if (eyeH > 4) {
        avCtx.shadowBlur = 0;
        avCtx.fillStyle = '#ffffff';
        avCtx.beginPath();
        avCtx.arc(-3, -3, 2.6, 0, Math.PI * 2);
        avCtx.fill();
      }
      avCtx.restore();
    }

    // Cheek subtle glow when smiling/speaking
    if (avatarModeState === 'speaking' || avatarModeState === 'listening') {
      avCtx.fillStyle = avatarModeState === 'speaking' ? 'rgba(217,119,87,0.22)' : 'rgba(16,185,129,0.18)';
      avCtx.beginPath(); avCtx.ellipse(-34, 12, 9, 5, 0, 0, Math.PI * 2); avCtx.fill();
      avCtx.beginPath(); avCtx.ellipse(34, 12, 9, 5, 0, 0, Math.PI * 2); avCtx.fill();
    }

    // Real-time Lip-Synced Mouth (Multi-Viseme)
    const mW = 19 + mouthWidth * 10 + (avatarModeState === 'listening' ? 3 : 0);
    const mH = 2.5 + mouthOpen * 16;
    const smileCurve = avatarModeState === 'muted' ? -2 : 5;
    avCtx.save();
    avCtx.translate(0, 22);
    if (mouthOpen > 0.08) {
      // Open speaking mouth with inner warm resonance glow
      avCtx.shadowColor = '#fbbf24';
      avCtx.shadowBlur = 10;
      avCtx.fillStyle = '#ffb499';
      avCtx.beginPath();
      avCtx.moveTo(-mW, 0);
      avCtx.quadraticCurveTo(0, -mH * 0.45, mW, 0);
      avCtx.quadraticCurveTo(0, mH * 1.15, -mW, 0);
      avCtx.closePath();
      avCtx.fill();
      // Inner cavity
      avCtx.shadowBlur = 0;
      avCtx.fillStyle = 'rgba(24,14,32,0.72)';
      avCtx.beginPath();
      avCtx.ellipse(0, mH * 0.22, mW * 0.68, Math.max(1.5, mH * 0.42), 0, 0, Math.PI * 2);
      avCtx.fill();
    } else {
      // Natural calm smile curve
      avCtx.strokeStyle = eyeGlow;
      avCtx.shadowColor = eyeGlow;
      avCtx.shadowBlur = 8;
      avCtx.lineWidth = 3.2;
      avCtx.lineCap = 'round';
      avCtx.beginPath();
      avCtx.moveTo(-mW * 0.85, 0);
      avCtx.quadraticCurveTo(0, smileCurve, mW * 0.85, 0);
      avCtx.stroke();
    }
    avCtx.restore();

    avCtx.restore();
  }

  requestAnimationFrame(drawAvatarLoop);
}
requestAnimationFrame(drawAvatarLoop);

function updateCallTimer() {
  if (!isLive || !callStartTs) return;
  const s = Math.max(0, Math.floor((Date.now() - callStartTs) / 1000));
  const mm = String(Math.floor(s / 60)).padStart(2, '0');
  const ss = String(s % 60).padStart(2, '0');
  callTimerEl.textContent = `⏱ ${mm}:${ss}`;
}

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
  avatarModeState = mode || 'idle';
  dot.className = 'dot ' + mode;
  if (title) statusTitle.textContent = title;
  if (sub !== undefined) statusSub.textContent = sub;
  const labels = {
    connecting: 'Bağlanıyor...',
    listening: 'Canlı • Dinliyor',
    speaking: CFG.translateMode ? 'Canlı • Çeviriyor' : 'Canlı • Konuşuyor',
    muted: 'Canlı • Mikrofon Kapalı',
    '': 'Gemini 4 Live • Hazır'
  };
  badgeText.textContent = labels[mode] || 'Gemini 4 Live';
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
  for (let i = 0; i < int16.length; i++) {
    float32[i] = int16[i] / 32768.0;
  }

  const audioBuf = outCtx.createBuffer(1, float32.length, 24000);
  audioBuf.getChannelData(0).set(float32);
  const src = outCtx.createBufferSource();
  src.buffer = audioBuf;
  if (outAnalyser) {
    src.connect(outAnalyser);
  } else {
    src.connect(outCtx.destination);
  }
  const startAt = Math.max(outCtx.currentTime + 0.015, nextPlayTime);
  src.start(startAt);
  nextPlayTime = startAt + audioBuf.duration;
  activeSources.push(src);
  src.onended = () => { activeSources = activeSources.filter(s => s !== src); };

  setState('speaking', CFG.translateMode ? 'Anlık çeviri konuşuluyor…' : 'Comolokko konuşuyor…', 'Sözünü kesmek için konuşmaya başlaman yeterli.');
  clearTimeout(speakingResetTimer);
  speakingResetTimer = setTimeout(() => {
    if (isLive && activeSources.length === 0) {
      setState(isMuted ? 'muted' : 'listening', isMuted ? 'Mikrofon susturuldu' : 'Dinliyorum, konuşabilirsin…', videoMode === 'cam' ? 'Kameran açık — gördüklerim hakkında istediğini sorabilirsin.' : '');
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
      videoTag.textContent = camFacing === 'environment' ? '📷 ARKA KAMERA' : '📷 SEN';
      videoWrap.classList.toggle('mirror', camFacing === 'user');
      btnCam.className = 'btn btn-active';
      btnCam.textContent = '📷 Kamerayı Kapat';
      btnFlip.style.display = 'inline-flex';
      btnFlip.disabled = false;
    } else {
      videoStream = await getMediaDevice('getDisplayMedia', { video: { frameRate: 5 }, audio: false });
      videoTag.textContent = '🖥️ EKRANIN';
      videoWrap.classList.remove('mirror');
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

    addSys(targetMode === 'cam' ? '📷 Canlı kamera açıldı — Comolokko seni ve gösterdiklerini gerçek zamanlı görüyor!' : '🖥️ Ekran paylaşımı açıldı — ekranındaki kodu/soruyu konuşarak sorabilirsin!');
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

function connectLiveWs(modelToUse) {
  activeModelName = modelToUse;
  aiModelPill.textContent = modelToUse.includes('gemini-4') ? 'LIVE 4' : 'LIVE 3.8';
  const uri = `wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContentConstrained?access_token=${encodeURIComponent(CFG.token)}`;
  ws = new WebSocket(uri);

  ws.onopen = () => {
    let setupObj;
    if (CFG.translateMode) {
      setupObj = {
        setup: {
          model: modelToUse,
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
          model: modelToUse,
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
        callStartTs = Date.now();
        callTimerEl.classList.add('on');
        callTimerEl.textContent = '⏱ 00:00';
        clearInterval(timerInterval);
        timerInterval = setInterval(updateCallTimer, 1000);

        btnVideoStart.style.display = 'none';
        btnToggle.disabled = false;
        btnToggle.className = 'btn btn-stop';
        btnToggle.textContent = '🔴 Görüşmeyi Bitir';
        btnMute.disabled = false;
        btnCam.disabled = false;
        btnScreen.disabled = false;
        liveTextInput.disabled = false;
        btnSendText.disabled = false;
        setState('listening', 'Bağlandı! Karşılıklı konuşabilirsin…', CFG.translateMode ? 'Konuştuğun anında hedef dile çevrilecek.' : 'Konuşmaya başla — kamera veya ekran paylaşımıyla her şeyi gösterebilirsin.');
        addSys(`✅ Canlı bağlantı kuruldu (${modelToUse.replace('models/', '')})!`);
        startMicStreaming();
        if (startWithCamPending && !CFG.translateMode) {
          startWithCamPending = false;
          await toggleVideoMode('cam');
        }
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

  ws.onerror = () => {
    if (!isLive && !fallbackTried && CFG.fallbackModel && modelToUse !== CFG.fallbackModel) {
      fallbackTried = true;
      addSys('⚡ Yedek canlı kanala geçiliyor (Gemini 3.8 Live)...');
      try { ws.close(); } catch (e) {}
      connectLiveWs(CFG.fallbackModel);
      return;
    }
    addSys('⚠️ Canlı ses bağlantısında geçici hata oluştu. Yukarıdan "Yeni Oturum"a basıp tekrar dene.');
  };
  ws.onclose = () => {
    if (!isLive && !fallbackTried && CFG.fallbackModel && modelToUse !== CFG.fallbackModel) {
      fallbackTried = true;
      connectLiveWs(CFG.fallbackModel);
      return;
    }
    const wasLive = isLive;
    stopLive(false);
    if (wasLive) addSys('📞 Görüşme sona erdi.');
  };
}

async function startLive(withCamera = false) {
  if (isLive) return;
  if (!CFG.token) {
    addSys('⚠️ Geçici oturum anahtarı alınamadı — lütfen "Yeni Oturum"a bas.');
    return;
  }
  fallbackTried = false;
  startWithCamPending = !!withCamera;
  setState('connecting', withCamera ? 'Kamera ve mikrofon bağlanıyor…' : 'Mikrofon bağlanıyor…', 'Gemini 4 Live bağlantısı kuruluyor');
  btnToggle.disabled = true;
  btnVideoStart.disabled = true;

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
    outAnalyser = outCtx.createAnalyser();
    outAnalyser.fftSize = 128;
    outAnalyser.smoothingTimeConstant = 0.65;
    outAnalyser.connect(outCtx.destination);
    outFreqData = new Uint8Array(outAnalyser.frequencyBinCount);
    nextPlayTime = outCtx.currentTime;

    connectLiveWs(CFG.model);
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
    if (vpRingLen < 18000) return;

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
    if (activeSources.length === 0) {
      userAudioLevel = Math.min(1, Math.sqrt(sum / input.length) * 3.8);
    }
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
  startWithCamPending = false;
  clearTimeout(speakingResetTimer);
  clearInterval(timerInterval);
  callStartTs = 0;
  callTimerEl.classList.remove('on');
  stopPlaybackQueue();
  stopVideoShare();
  try { if (processor) { processor.disconnect(); processor = null; } } catch (e) {}
  try { if (sourceNode) { sourceNode.disconnect(); sourceNode = null; } } catch (e) {}
  try { if (micStream) { micStream.getTracks().forEach(t => t.stop()); micStream = null; } } catch (e) {}
  try { if (inCtx) { inCtx.close(); inCtx = null; } } catch (e) {}
  try { if (outCtx) { outCtx.close(); outCtx = null; } } catch (e) {}
  outAnalyser = null;
  outFreqData = null;
  try { if (closeWs && ws && ws.readyState <= 1) ws.close(); } catch (e) {}
  ws = null;
  userAudioLevel = 0;
  aiAudioLevel = 0;
  setState('', 'Görüşme Sonlandırıldı', 'Tekrar görüşmek için Görüntülü/Sesli Başlat veya "Yeni Oturum"a bas.');
  if (!CFG.translateMode) {
    btnVideoStart.style.display = 'inline-flex';
    btnVideoStart.disabled = false;
  }
  btnToggle.disabled = false;
  btnToggle.className = 'btn btn-start';
  btnToggle.textContent = CFG.translateMode ? '📞 Tercümanı Başlat' : '📞 Sesli Başlat';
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

btnVideoStart.onclick = () => startLive(true);
btnToggle.onclick = () => { if (isLive) stopLive(true); else startLive(false); };
avatarCanvas.onclick = () => { if (isLive) stopLive(true); else startLive(CFG.defaultVideo); };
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
