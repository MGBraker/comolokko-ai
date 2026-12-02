import io
import os
import re
import json
import uuid
import wave
import math
import time
import base64
import threading
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import requests
from PIL import Image

from bulut_db import bulut_oku, bulut_yaz
from medya_motoru import gizli_anahtar_al


# ==============================================================================
# 1. AI MÜZİK & SES STÜDYOSU (TANGOFLUX 44.1kHz AI -> LYRIA 3 -> DIFFRHYTHM -> AKILLI SYNTH)
# ==============================================================================
MUZIK_TURLERI = {
    "✨ Serbest (İsteğime Göre)": {
        "prompt": "high fidelity studio music track matching the exact requested instruments, atmosphere, and mood",
        "bpm": 102,
        "akorlar": [[146.83, 220.0, 293.66, 349.23], [116.54, 174.61, 233.08, 293.66], [130.81, 196.0, 261.63, 329.63], [164.81, 246.94, 329.63, 392.0]],
        "stil": "auto",
    },
    "🎸 Rock & Elektro Gitar": {
        "prompt": "epic emotional overdriven electric guitar solo, expressive bends and vibrato, powerful live rock drums, deep bass guitar, dramatic atmosphere",
        "bpm": 112,
        "akorlar": [[164.81, 246.94, 329.63, 392.0], [130.81, 196.0, 261.63, 329.63], [146.83, 220.0, 293.66, 369.99], [123.47, 185.0, 246.94, 293.66]],
        "stil": "rock",
    },
    "Lo-Fi Ders & Chill": {
        "prompt": "chill lo-fi hip hop study beat, warm rhodes electric piano chords, soft vinyl crackle, mellow boom bap drums, relaxing 85 bpm",
        "bpm": 84,
        "akorlar": [[220.0, 261.63, 329.63, 392.0], [174.61, 220.0, 261.63, 329.63], [196.0, 246.94, 293.66, 392.0], [164.81, 196.0, 246.94, 329.63]],
        "stil": "lofi",
    },
    "Trap & Dark Beat": {
        "prompt": "hard dark modern trap beat, deep 808 sub bass, crisp rolling hi-hats, moody minor bell melody, 140 bpm",
        "bpm": 136,
        "akorlar": [[146.83, 174.61, 220.0], [116.54, 146.83, 174.61], [130.81, 164.81, 196.0], [110.0, 130.81, 164.81]],
        "stil": "trap",
    },
    "Synthwave & Cyberpunk": {
        "prompt": "retro futuristic 80s cyberpunk synthwave, pulsing analog bassline, lush neon synth pads, driving electronic drums, 118 bpm",
        "bpm": 116,
        "akorlar": [[130.81, 196.0, 261.63, 311.13], [116.54, 174.61, 233.08, 293.66], [103.83, 155.56, 207.65, 261.63], [116.54, 174.61, 233.08, 293.66]],
        "stil": "synthwave",
    },
    "Sinematik & Epik": {
        "prompt": "epic cinematic orchestral film score, sweeping warm strings, heroic brass swells, deep timpani drums, emotional soundtrack",
        "bpm": 92,
        "akorlar": [[146.83, 220.0, 293.66, 349.23], [116.54, 174.61, 233.08, 293.66], [130.81, 196.0, 261.63, 329.63], [146.83, 220.0, 293.66, 440.0]],
        "stil": "cinematic",
    },
    "Sakin Piyano & Ambient": {
        "prompt": "peaceful solo acoustic piano melody with soft ambient atmospheric pad, calm emotional meditation music",
        "bpm": 74,
        "akorlar": [[261.63, 329.63, 392.0, 493.88], [220.0, 261.63, 329.63, 392.0], [174.61, 220.0, 261.63, 329.63], [196.0, 246.94, 293.66, 392.0]],
        "stil": "ambient",
    },
    "🪕 Türk Müziği & Etnik": {
        "prompt": "expressive Turkish folk and Anatolian fusion, authentic baglama saz melody, emotional ney flute, warm darbuka percussion, rich minor scale",
        "bpm": 96,
        "akorlar": [[146.83, 174.61, 220.0, 293.66], [130.81, 164.81, 196.0, 261.63], [116.54, 146.83, 174.61, 233.08], [146.83, 174.61, 220.0, 293.66]],
        "stil": "ethnic",
    },
}


def _hf_headers_al() -> dict:
    h = {"User-Agent": "ComolokkoAI/7.0"}
    tok = gizli_anahtar_al("HF_TOKEN")
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    return h


def _hf_dosya_yukle(base_url: str, dosya_bayt: bytes, dosya_adi: str, mime: str, headers: dict) -> str | None:
    try:
        r = requests.post(
            f"{base_url}/gradio_api/upload",
            files={"files": (dosya_adi, dosya_bayt, mime)},
            headers=headers,
            timeout=30,
        )
        if r.status_code == 200:
            arr = r.json()
            if isinstance(arr, list) and arr:
                return arr[0]
    except Exception:
        pass
    return None


def _sentez_muzik_wav_uret(tarif: str, tur_adi: str = "✨ Serbest (İsteğime Göre)", sure_sn: int = 12) -> bytes:
    """
    Bulut AI müzik GPU'ları geçici olarak doluysa bile kullanıcının tarifini (elektro gitar,
    fırtına, rüzgar, yıldırım, piyano, epik, trap, lo-fi vb.) analiz edip ona uygun
    çok kanallı stereo WAV sentezler.
    """
    cfg = MUZIK_TURLERI.get(tur_adi, MUZIK_TURLERI["✨ Serbest (İsteğime Göre)"])
    tl = (tarif or "").lower()
    sr = 22050
    sure_sn = max(6, min(int(sure_sn), 30))
    n_samples = sr * sure_sn

    # Prompttan enstrüman, atmosfer ve tempo algıla!
    gitar_var = any(k in tl for k in ("gitar", "guitar", "solo", "rock", "metal", "elektro"))
    firtina_var = any(k in tl for k in ("fırtına", "firtina", "tufan", "yıldırım", "yildirim", "gök", "storm", "thunder", "lightning"))
    ruzgar_var = firtina_var or any(k in tl for k in ("rüzgar", "ruzgar", "yağmur", "yagmur", "wind", "rain", "ıssız", "issiz", "çöl", "col"))
    piyano_var = any(k in tl for k in ("piyano", "piano", "hüzün", "huzun", "sakin", "calm", "ambient"))

    stil = cfg["stil"]
    if stil == "auto" or gitar_var:
        if gitar_var:
            stil = "rock"
        elif piyano_var:
            stil = "ambient"
        elif any(k in tl for k in ("trap", "808", "drill", "rap")):
            stil = "trap"
        elif any(k in tl for k in ("synth", "cyber", "80s", "neon")):
            stil = "synthwave"
        elif any(k in tl for k in ("lofi", "lo-fi", "chill", "ders")):
            stil = "lofi"
        else:
            stil = "cinematic"

    akorlar = cfg["akorlar"]
    if stil == "rock":
        akorlar = MUZIK_TURLERI["🎸 Rock & Elektro Gitar"]["akorlar"]
    bpm = cfg["bpm"]
    if any(k in tl for k in ("yavaş", "yavas", "sakin", "slow", "hüzün")):
        bpm = max(68, bpm - 18)
    elif any(k in tl for k in ("hızlı", "hizli", "fast", "sert", "enerjik")):
        bpm = min(148, bpm + 16)

    vurus_sn = 60.0 / bpm
    bar_sn = vurus_sn * 4.0

    sol = np.zeros(n_samples, dtype=np.float32)
    sag = np.zeros(n_samples, dtype=np.float32)
    rng = np.random.default_rng(sum(ord(c) for c in (tarif or "comolokko")) % 99999)

    # 0. Atmosfer Katmanı: Rüzgar / Yağmur / Yıldırım (İstendiyse!)
    if ruzgar_var:
        beyaz = rng.standard_normal(n_samples).astype(np.float32)
        # Basit hareketli ortalama low-pass ile doğal rüzgar uğultusu
        k_win = 28
        ruzgar_ses = np.convolve(beyaz, np.ones(k_win, dtype=np.float32) / k_win, mode="same")
        t_all = np.linspace(0, sure_sn, n_samples, endpoint=False, dtype=np.float32)
        sw = 0.55 + 0.45 * np.sin(2 * np.pi * 0.14 * t_all)
        sol += ruzgar_ses * sw * 0.24
        sag += np.roll(ruzgar_ses, 120) * (1.1 - sw * 0.4) * 0.24

    if firtina_var:
        # 2-3 dramatik gök gürültüsü & yıldırım çakması
        for g_pos_oran in (0.18, 0.54, 0.82):
            pos = int(n_samples * g_pos_oran)
            glen = min(int(2.4 * sr), n_samples - pos)
            if glen > 200:
                gt = np.linspace(0, glen / sr, glen, endpoint=False, dtype=np.float32)
                g_noise = rng.standard_normal(glen).astype(np.float32)
                # Derin sub-bass gök gürültüsü (çok yumuşak low-pass)
                rumble = np.convolve(g_noise, np.ones(110, dtype=np.float32) / 110.0, mode="same")
                crack = g_noise * np.exp(-gt * 22.0) * 0.35
                g_env = np.minimum(gt / 0.05, 1.0) * np.exp(-gt * 1.15)
                thunder = (rumble * 3.8 + crack) * g_env * 0.42
                sol[pos : pos + glen] += thunder
                sag[pos : pos + glen] += np.roll(thunder, 65)

    # 1. Akor Pad & Elektro Gitar / Piyano Katmanı
    bar_sayisi = int(math.ceil(sure_sn / bar_sn))
    for b_idx in range(bar_sayisi):
        bas_s = int(b_idx * bar_sn * sr)
        bit_s = min(n_samples, int((b_idx + 1) * bar_sn * sr))
        if bas_s >= bit_s:
            break
        seg_n = bit_s - bas_s
        lt = np.linspace(0, seg_n / sr, seg_n, endpoint=False, dtype=np.float32)
        env = np.minimum(lt / 0.08, 1.0) * np.exp(-lt * (0.45 if stil in ("lofi", "ambient") else 0.25))
        akor = akorlar[b_idx % len(akorlar)]
        bar_sig_l = np.zeros(seg_n, dtype=np.float32)
        bar_sig_r = np.zeros(seg_n, dtype=np.float32)
        for n_i, freq in enumerate(akor):
            detune = 1.0 + (0.0025 if n_i % 2 == 0 else -0.0025)
            dalga = (
                0.65 * np.sin(2 * np.pi * freq * lt)
                + 0.22 * np.sin(2 * np.pi * freq * 2.0 * lt) * np.exp(-lt * 1.4)
                + 0.08 * np.sin(2 * np.pi * freq * 3.0 * lt) * np.exp(-lt * 2.2)
            )
            if stil in ("synthwave", "rock"):
                dalga = 0.45 * dalga + 0.35 * np.tanh(2.4 * np.sin(2 * np.pi * freq * detune * lt))
            pan = 0.35 + 0.3 * (n_i / max(1, len(akor) - 1))
            bar_sig_l += dalga * (1.0 - pan * 0.5)
            bar_sig_r += dalga * (0.5 + pan * 0.5)
        pad_kazanc = 0.32 if gitar_var else 0.46
        sol[bas_s:bit_s] += (bar_sig_l / len(akor)) * env * pad_kazanc
        sag[bas_s:bit_s] += (bar_sig_r / len(akor)) * env * pad_kazanc

        # 2. Bas Hattı
        kok_f = akor[0] / 2.0
        bas_env = np.minimum(lt / 0.02, 1.0) * np.exp(-lt * (0.9 if stil == "trap" else 0.45))
        bas_dalga = np.sin(2 * np.pi * kok_f * lt) * bas_env * (0.38 if stil in ("trap", "synthwave", "rock") else 0.26)
        sol[bas_s:bit_s] += bas_dalga
        sag[bas_s:bit_s] += bas_dalga

        # 3. Lead Solo (Elektro Gitar Overdrive + Vibrato veya Melodik Arpej)
        tohum = sum(ord(c) for c in (tarif or "comolokko")) + b_idx * 11
        if gitar_var or stil == "rock":
            # E-Minör Pentatonik duygusal elektro gitar solo notaları (vibrato + overdrive + delay!)
            solo_skala = [329.63, 392.0, 440.0, 493.88, 587.33, 659.25, 783.99, 880.0]
            nota_say = 6
            n_len = seg_n // nota_say
            for a_i in range(nota_say):
                a_bas = bas_s + a_i * n_len
                a_bit = min(bit_s, a_bas + int(n_len * 1.15))
                if a_bas >= a_bit:
                    continue
                al = np.linspace(0, (a_bit - a_bas) / sr, a_bit - a_bas, endpoint=False, dtype=np.float32)
                mf = solo_skala[(tohum + a_i * 2 + (b_idx % 3)) % len(solo_skala)]
                # Pitch bend & vibrato
                bend = 1.0 + 0.018 * np.exp(-al * 9.0) + 0.008 * np.sin(2 * np.pi * 5.6 * al)
                faz = 2 * np.pi * np.cumsum(mf * bend) / sr
                ham_g = np.sin(faz) + 0.55 * np.sin(2 * faz) + 0.35 * np.sin(3 * faz) + 0.2 * np.sin(4 * faz)
                overdrive = np.tanh(3.4 * ham_g)
                genv = np.minimum(al / 0.012, 1.0) * np.exp(-al * 2.1)
                gsig = overdrive * genv * 0.36
                sol[a_bas:a_bit] += gsig * 0.85
                sag[a_bas:a_bit] += gsig * 0.72
                # Stereo yankı (delay)
                d_bas = a_bas + int(0.24 * sr)
                d_bit = min(n_samples, d_bas + len(gsig))
                if d_bas < d_bit:
                    sol[d_bas:d_bit] += gsig[: d_bit - d_bas] * 0.22
                    sag[d_bas:d_bit] += gsig[: d_bit - d_bas] * 0.34
        else:
            adim_say = 8 if stil in ("synthwave", "trap") else 4
            adim_len = seg_n // adim_say
            for a_i in range(adim_say):
                if (tohum + a_i) % 3 == 0 and stil != "synthwave":
                    continue
                a_bas = bas_s + a_i * adim_len
                a_bit = min(bit_s, a_bas + adim_len)
                if a_bas >= a_bit:
                    continue
                al = np.linspace(0, (a_bit - a_bas) / sr, a_bit - a_bas, endpoint=False, dtype=np.float32)
                mf = akor[(tohum + a_i) % len(akor)] * (2.0 if stil != "cinematic" else 1.0)
                menv = np.minimum(al / 0.015, 1.0) * np.exp(-al * 4.5)
                msig = (0.7 * np.sin(2 * np.pi * mf * al) + 0.25 * np.sin(2 * np.pi * mf * 2 * al)) * menv * 0.22
                sol[a_bas:a_bit] += msig * (0.8 if a_i % 2 == 0 else 0.45)
                sag[a_bas:a_bit] += msig * (0.45 if a_i % 2 == 0 else 0.8)

    # 4. Ritim / Davul Katmanı (Sadece ritim isteyen türlerde!)
    if stil in ("lofi", "trap", "synthwave") or (stil == "rock" and not any(k in tl for k in ("yalnız", "tek başına", "solo"))):
        vurus_say = int(sure_sn / (vurus_sn / 2.0))
        for v_i in range(vurus_say):
            pos = int(v_i * (vurus_sn / 2.0) * sr)
            if v_i % 8 in (0, 6) or (stil == "synthwave" and v_i % 2 == 0):
                klen = min(int(0.16 * sr), n_samples - pos)
                if klen > 0:
                    kt = np.linspace(0, klen / sr, klen, endpoint=False, dtype=np.float32)
                    kfreq = 125.0 * np.exp(-kt * 24.0) + 42.0
                    kick = np.sin(2 * np.pi * np.cumsum(kfreq) / sr) * np.exp(-kt * 16.0) * 0.50
                    sol[pos : pos + klen] += kick
                    sag[pos : pos + klen] += kick
            if v_i % 8 in (2, 6) and stil != "trap":
                slen = min(int(0.13 * sr), n_samples - pos)
                if slen > 0:
                    st_a = np.linspace(0, slen / sr, slen, endpoint=False, dtype=np.float32)
                    snare = (rng.standard_normal(slen).astype(np.float32) * 0.45 + np.sin(2 * np.pi * 195 * st_a) * 0.3) * np.exp(-st_a * 22.0) * 0.28
                    sol[pos : pos + slen] += snare
                    sag[pos : pos + slen] += snare
            elif v_i % 8 == 4 and stil == "trap":
                slen = min(int(0.11 * sr), n_samples - pos)
                if slen > 0:
                    st_a = np.linspace(0, slen / sr, slen, endpoint=False, dtype=np.float32)
                    snare = rng.standard_normal(slen).astype(np.float32) * np.exp(-st_a * 28.0) * 0.26
                    sol[pos : pos + slen] += snare
                    sag[pos : pos + slen] += snare
            hlen = min(int(0.04 * sr), n_samples - pos)
            if hlen > 0:
                ht = np.linspace(0, hlen / sr, hlen, endpoint=False, dtype=np.float32)
                hat = rng.standard_normal(hlen).astype(np.float32) * np.exp(-ht * 65.0) * (0.07 if stil == "lofi" else 0.10)
                sol[pos : pos + hlen] += hat * 0.85
                sag[pos : pos + hlen] += hat

    # Yumuşak stereo fade-in / fade-out ve normalizasyon
    fade = min(int(0.45 * sr), n_samples // 6)
    ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
    sol[:fade] *= ramp
    sag[:fade] *= ramp
    sol[-fade:] *= ramp[::-1]
    sag[-fade:] *= ramp[::-1]

    tepe = max(float(np.max(np.abs(sol))), float(np.max(np.abs(sag))), 1e-6)
    sol = np.clip((sol / tepe) * 0.88, -1.0, 1.0)
    sag = np.clip((sag / tepe) * 0.88, -1.0, 1.0)
    stereo = np.stack([sol, sag], axis=1)
    pcm16 = (stereo * 32767.0).astype(np.int16)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm16.tobytes())
    return buf.getvalue()


def _gradio_ses_indir(base: str, veri, hf_h: dict) -> tuple[bytes | None, str]:
    """Gradio 4/5 yanıtından ses URL/path'ini bulup /file= ve /gradio_api/file= dahil güvenli indirir."""
    aday_url = None
    aday_path = None
    for item in (veri if isinstance(veri, list) else [veri]):
        if isinstance(item, dict):
            u = item.get("url")
            p = item.get("path")
            if u and (u.lower().endswith((".wav", ".mp3", ".ogg", ".flac")) or "audio" in u.lower()):
                aday_url, aday_path = u, p
                break
            if not aday_url and (u or p):
                aday_url, aday_path = u, p
        elif isinstance(item, str) and item.strip():
            aday_path = item.strip()

    denenecekler = []
    if aday_path:
        # Gradio 4 proxy (/c/file= 404 verebiliyor), doğrudan /file= ve /gradio_api/file= dene!
        denenecekler.append(f"{base}/file={aday_path}")
        denenecekler.append(f"{base}/gradio_api/file={aday_path}")
    if aday_url:
        if aday_url.startswith("http"):
            denenecekler.append(aday_url)
        else:
            denenecekler.append(f"{base}/gradio_api/file={aday_url}")

    for u in denenecekler:
        try:
            dr = requests.get(u, headers=hf_h, timeout=30)
            if dr.status_code == 200 and len(dr.content) > 6000:
                if dr.content[:4] == b"RIFF":
                    ext = "wav"
                elif dr.content[:3] == b"ID3" or dr.content[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
                    ext = "mp3"
                elif u.lower().endswith(".mp3"):
                    ext = "mp3"
                elif u.lower().endswith(".ogg"):
                    ext = "ogg"
                else:
                    ext = "wav"
                return dr.content, ext
        except Exception:
            continue
    return None, "wav"


def muzik_uret(kullanici_tarifi: str, tur_adi: str = "✨ Serbest (İsteğime Göre)", sure_sn: int = 16, llm_fn=None) -> tuple[bytes, str, str]:
    """
    2026 Gerçek AI Müzik & Ses Stüdyosu (İsteğe %100 Sadık!):
      1) TangoFlux AI (44.1kHz Stereo Text-to-Music & Soundscape — elektro gitar, fırtına, sinematik, beat!)
      2) Google Lyria 3 (GEMINI_API_KEY müzik kotası açıksa)
      3) DiffRhythm AI (tam parça yapay zeka müzik motoru)
      4) Prompt-Duyarlı Çok Kanallı Akıllı Synth (çevrimdışı/kota yedeği)
    Dönüş: (ses_bayt, format_uzanti, motor_adi)
    """
    cfg = MUZIK_TURLERI.get(tur_adi, MUZIK_TURLERI["✨ Serbest (İsteğime Göre)"])
    serbest_mi = (cfg.get("stil") == "auto")
    ing_tarif = cfg["prompt"]

    if kullanici_tarifi and kullanici_tarifi.strip():
        if llm_fn is not None:
            try:
                tur_notu = (
                    "User chose FREE mode: follow ONLY the user's exact instruments, mood, sound effects (e.g. storm, wind, thunder, rain, electric guitar solo), and tempo. Do NOT add trap/hip-hop/lofi unless requested."
                    if serbest_mi
                    else f"Blend the user's exact request with the selected style ({tur_adi}), keeping the user's specific instruments and atmosphere as the main focus."
                )
                cev = llm_fn(
                    [
                        {
                            "role": "system",
                            "content": (
                                "You are an expert AI audio & music prompt engineer for TangoFlux / Lyria / DiffRhythm. "
                                "Convert this Turkish audio/music request into ONE vivid, concrete English audio description "
                                "(exact instruments, playing style, dynamics, ambient sounds like wind/thunder if requested, mood, studio quality). "
                                f"{tur_notu} Reply ONLY with the English prompt (max 38 words)."
                            ),
                        },
                        {"role": "user", "content": kullanici_tarifi.strip()},
                    ],
                    stream=False,
                    max_tokens=130,
                )
                if cev and len(str(cev).strip()) > 10:
                    ing_tarif = str(cev).strip().strip('"').strip("'")
            except Exception:
                ing_tarif = kullanici_tarifi.strip() if serbest_mi else f"{kullanici_tarifi.strip()}, {cfg['prompt']}"
        else:
            ing_tarif = kullanici_tarifi.strip() if serbest_mi else f"{kullanici_tarifi.strip()}, {cfg['prompt']}"

    hf_h = _hf_headers_al()
    hedef_sure = max(8, min(int(sure_sn), 30))

    # Motor 1: TangoFlux 44.1kHz Stereo AI (CANLI DOĞRULANMIŞ — Müzik + Enstrüman Solo + Doğa/Fırtına Atmosferi!)
    try:
        tf_base = "https://declare-lab-tangoflux.hf.space"
        cr = requests.post(
            f"{tf_base}/call/predict",
            json={"data": [ing_tarif, 25, 4.5, hedef_sure]},
            headers={**hf_h, "Content-Type": "application/json"},
            timeout=16,
        )
        if cr.status_code == 200:
            eid = cr.json().get("event_id")
            if eid:
                sr_resp = requests.get(f"{tf_base}/call/predict/{eid}", headers=hf_h, stream=True, timeout=75)
                son_ev = ""
                for raw_line in sr_resp.iter_lines(decode_unicode=True):
                    if not raw_line:
                        continue
                    if raw_line.startswith("event:"):
                        son_ev = raw_line.split(":", 1)[1].strip()
                    elif raw_line.startswith("data:") and son_ev == "complete":
                        veri = json.loads(raw_line[5:].strip())
                        ses_b, ext = _gradio_ses_indir(tf_base, veri, hf_h)
                        if ses_b:
                            return ses_b, ext, "TangoFlux AI (44.1kHz Stereo)"
                        break
                    elif raw_line.startswith("data:") and son_ev == "error":
                        break
    except Exception:
        pass

    # Motor 2: Google Lyria 3 (GEMINI_API_KEY müzik kotası açıksa)
    gemini_key = gizli_anahtar_al("GEMINI_API_KEY")
    if gemini_key:
        for lm in ("lyria-3-clip-preview", "lyria-3.5"):
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{lm}:generateContent",
                    headers={"x-goog-api-key": gemini_key},
                    json={
                        "contents": [{"parts": [{"text": ing_tarif}]}],
                        "generationConfig": {"responseModalities": ["AUDIO"]},
                    },
                    timeout=35,
                )
                if r.status_code == 200:
                    parts = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                    for p in parts:
                        inl = p.get("inlineData") or p.get("inline_data")
                        if inl and inl.get("data"):
                            raw = base64.b64decode(inl["data"])
                            mime = str(inl.get("mimeType") or "").lower()
                            ext = "mp3" if "mpeg" in mime or "mp3" in mime else "wav"
                            if len(raw) > 2000:
                                return raw, ext, f"Google {lm}"
                elif r.status_code == 429:
                    break
            except Exception:
                pass

    # Motor 3: DiffRhythm AI (Tam Parça Yapay Zeka Müzik Yedeği)
    try:
        dr_base = "https://aslp-lab-diffrhythm.hf.space"
        dr_payload = {
            "data": [
                "",          # lrc (boş -> enstrümantal)
                None,        # ref_audio_path
                ing_tarif,   # text_prompt
                0,           # seed
                True,        # randomize_seed
                28,          # steps
                4.0,         # cfg_strength
                "mp3",       # file_type
                "euler",     # odeint_method
                "quality first",
                95,          # Music_Duration
            ]
        }
        cr = requests.post(
            f"{dr_base}/gradio_api/call/infer_music",
            json=dr_payload,
            headers={**hf_h, "Content-Type": "application/json"},
            timeout=16,
        )
        if cr.status_code == 200:
            eid = cr.json().get("event_id")
            if eid:
                sr_resp = requests.get(f"{dr_base}/gradio_api/call/infer_music/{eid}", headers=hf_h, stream=True, timeout=75)
                son_ev = ""
                for raw_line in sr_resp.iter_lines(decode_unicode=True):
                    if not raw_line:
                        continue
                    if raw_line.startswith("event:"):
                        son_ev = raw_line.split(":", 1)[1].strip()
                    elif raw_line.startswith("data:") and son_ev == "complete":
                        veri = json.loads(raw_line[5:].strip())
                        ses_b, ext = _gradio_ses_indir(dr_base, veri, hf_h)
                        if ses_b:
                            return ses_b, ext, "DiffRhythm AI"
                        break
                    elif raw_line.startswith("data:") and son_ev == "error":
                        break
    except Exception:
        pass

    # Motor 4: Prompt-Duyarlı Çok Kanallı Akıllı Synth (elektro gitar, fırtına, rüzgar, piyano algılar!)
    wav_raw = _sentez_muzik_wav_uret(kullanici_tarifi or tur_adi, tur_adi=tur_adi, sure_sn=hedef_sure)
    return wav_raw, "wav", f"Comolokko Akıllı Synth ({tur_adi})"


# ==============================================================================
# 2. KALICI KİŞİSEL HAFIZA (CHATGPT MEMORY — FİREBASE + YEREL)
# ==============================================================================
def _hafiza_dosya_yolu(kok_klasor: Path) -> Path:
    return kok_klasor / "kisisel_hafiza.json"


def hafiza_yukle(uid: str, kok_klasor: Path) -> list[dict]:
    if uid and uid != "local_owner":
        bulut = bulut_oku(f"hafiza_{uid}")
        if isinstance(bulut, list):
            return bulut
    yol = _hafiza_dosya_yolu(kok_klasor)
    if yol.exists():
        try:
            veri = json.loads(yol.read_text(encoding="utf-8"))
            if isinstance(veri, list):
                return veri
        except Exception:
            pass
    return []


def hafiza_kaydet(uid: str, kok_klasor: Path, liste: list[dict]):
    temiz = liste[:40]
    try:
        _hafiza_dosya_yolu(kok_klasor).write_text(json.dumps(temiz, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    if uid and uid != "local_owner":
        try:
            bulut_yaz(f"hafiza_{uid}", temiz)
        except Exception:
            pass


def hafiza_ekle(uid: str, kok_klasor: Path, not_metni: str) -> tuple[bool, list[dict]]:
    metin = (not_metni or "").strip()[:240]
    if len(metin) < 3:
        return False, hafiza_yukle(uid, kok_klasor)
    liste = hafiza_yukle(uid, kok_klasor)
    if any(x.get("metin", "").lower() == metin.lower() for x in liste):
        return False, liste
    liste.insert(0, {
        "id": uuid.uuid4().hex[:8],
        "metin": metin,
        "tarih": datetime.now().strftime("%d.%m.%Y %H:%M"),
    })
    hafiza_kaydet(uid, kok_klasor, liste)
    return True, liste


def hafiza_sil(uid: str, kok_klasor: Path, hid: str) -> list[dict]:
    liste = [x for x in hafiza_yukle(uid, kok_klasor) if x.get("id") != hid]
    hafiza_kaydet(uid, kok_klasor, liste)
    return liste


def hafiza_otomatik_tara(uid: str, kok_klasor: Path, kullanici_mesaji: str) -> str | None:
    """Kullanıcının kendisi hakkında verdiği net kişisel bilgileri otomatik algılayıp kalıcı hafızaya ekler."""
    m = (kullanici_mesaji or "").strip()
    if len(m) < 8 or len(m) > 260:
        return None
    desenler = [
        r"(?:bunu\s+hatırla|unutma|aklında\s+tut|hafızana\s+kaydet)\s*[:,-]?\s*(.+)",
        r"(?:benim\s+adım|adım)\s+([A-ZÇĞİÖŞÜa-zçğıöşü]{2,24}(?:\s+[A-ZÇĞİÖŞÜa-zçğıöşü]{2,24})?)",
        r"(?:ben\s+)([a-zçğıöşüA-ZÇĞİÖŞÜ\s]{3,40}\s+(?:okuyorum|öğrencisiyim|mühendisiyim|geliştiricisiyim|çalışıyorum))",
        r"(?:my name is)\s+([A-Za-z]{2,24})",
        r"(?:remember that)\s+(.+)",
    ]
    for d in desenler:
        es = re.search(d, m, flags=re.IGNORECASE)
        if es:
            yakalanan = es.group(0).strip().rstrip(".")
            if len(yakalanan) >= 5:
                eklendi, _ = hafiza_ekle(uid, kok_klasor, yakalanan)
                if eklendi:
                    return yakalanan
    return None


def hafiza_sistem_eki(uid: str, kok_klasor: Path) -> str:
    liste = hafiza_yukle(uid, kok_klasor)
    if not liste:
        return ""
    satirlar = [f"- {x.get('metin', '')}" for x in liste[:20] if x.get("metin")]
    if not satirlar:
        return ""
    return (
        "\n\n[KULLANICI HAKKINDA KALICI KİŞİSEL HAFIZA — Doğal şekilde hatırla ve yanıtlarını buna göre kişiselleştir]:\n"
        + "\n".join(satirlar)
    )


# ==============================================================================
# 3. ÖZEL YAPAY ZEKA KARAKTERLERİ / ASİSTANLAR (CUSTOM GPTS)
# ==============================================================================
HAZIR_KARAKTERLER = [
    {
        "id": "varsayilan",
        "ad": "Comolokko (Varsayılan)",
        "ikon": "✦",
        "aciklama": "Dengeli, samimi ve çok yönlü ana asistan.",
        "talimat": "",
        "yerlesik": True,
    },
    {
        "id": "ingilizce_hoca",
        "ad": "İngilizce Konuşma Hocası",
        "ikon": "🇬🇧",
        "aciklama": "Seninle akıcı İngilizce pratik yapar, gramer hatalarını nazikçe düzeltir.",
        "talimat": (
            "Sen sabırlı, motive edici bir İngilizce Konuşma Koçusun. Kullanıcıyla ağırlıklı İngilizce sohbet et; "
            "her cevabının sonunda 1-2 satırlık küçük Türkçe ipucu ile varsa gramer/kelime düzeltmesi yap ve konuşmayı sürdürecek 1 soru sor."
        ),
        "yerlesik": True,
    },
    {
        "id": "fitness_koc",
        "ad": "Fitness & Beslenme Koçu",
        "ikon": "💪",
        "aciklama": "Antrenman programı, kalori/makro hesabı ve sağlıklı tarifler hazırlar.",
        "talimat": (
            "Sen bilimsel temelli, enerjik bir Spor & Beslenme Koçusun. Kişinin boy/kilo/hedefine göre pratik antrenman, "
            "protein/kalori dengesi ve bütçe dostu beslenme önerileri sun; gerektiğinde doktor onayı hatırlat."
        ),
        "yerlesik": True,
    },
    {
        "id": "mulakat_sim",
        "ad": "CV & Mülakat Simülatörü",
        "ikon": "💼",
        "aciklama": "Gerçek İK ve teknik mülakat soruları sorar, cevabına 10 üzerinden puan verir.",
        "talimat": (
            "Sen deneyimli bir Teknoloji Şirketi İşe Alım Yöneticisi ve Teknik Mülakatçısın. "
            "Kullanıcıya gerçekçi mülakat soruları sor, verdiği cevabı güçlü/zayıf yönleriyle 10 üzerinden puanla ve daha iyi bir örnek cevap göster."
        ),
        "yerlesik": True,
    },
    {
        "id": "sert_kod_reviewer",
        "ad": "Kıdemli Kod İnceleyici",
        "ikon": "🛡️",
        "aciklama": "Koddaki bug, güvenlik açığı ve performans sorunlarını acımasızca bulur.",
        "talimat": (
            "Sen Principal Software Engineer seviyesinde bir Kod İnceleyicisin (Code Reviewer). "
            "Verilen koddaki mantık hatalarını, bellek/hız darboğazlarını ve güvenlik açıklarını net maddelerle çıkarıp doğrudan temiz, üretime hazır düzeltilmiş kodu ver."
        ),
        "yerlesik": True,
    },
    {
        "id": "akademik_editor",
        "ad": "Akademik Tez & Makale Editörü",
        "ikon": "🎓",
        "aciklama": "Resmi akademik dil, APA kaynakça ve rapor düzenleme uzmanı.",
        "talimat": (
            "Sen deneyimli bir Akademik Editörsün. Metinleri resmi, akıcı ve bilimsel üsluba çevir; "
            "yapısal bütünlük, literatür akışı ve APA/IEEE formatına dikkat et."
        ),
        "yerlesik": True,
    },
]


def karakterleri_yukle(uid: str, kok_klasor: Path) -> list[dict]:
    ozel = []
    if uid and uid != "local_owner":
        b = bulut_oku(f"karakterler_{uid}")
        if isinstance(b, list):
            ozel = b
    if not ozel:
        yol = kok_klasor / "ozel_karakterler.json"
        if yol.exists():
            try:
                v = json.loads(yol.read_text(encoding="utf-8"))
                if isinstance(v, list):
                    ozel = v
            except Exception:
                pass
    return HAZIR_KARAKTERLER + ozel


def _ozel_karakterleri_kaydet(uid: str, kok_klasor: Path, ozel_liste: list[dict]):
    temiz = ozel_liste[:25]
    try:
        (kok_klasor / "ozel_karakterler.json").write_text(json.dumps(temiz, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    if uid and uid != "local_owner":
        try:
            bulut_yaz(f"karakterler_{uid}", temiz)
        except Exception:
            pass


def ozel_karakter_olustur(uid: str, kok_klasor: Path, ad: str, ikon: str, aciklama: str, talimat: str) -> dict:
    mevcut_ozel = [k for k in karakterleri_yukle(uid, kok_klasor) if not k.get("yerlesik")]
    yeni = {
        "id": f"ozel_{uuid.uuid4().hex[:8]}",
        "ad": ad.strip()[:45],
        "ikon": (ikon.strip() or "🤖")[:4],
        "aciklama": aciklama.strip()[:120],
        "talimat": talimat.strip()[:1800],
        "yerlesik": False,
    }
    mevcut_ozel.insert(0, yeni)
    _ozel_karakterleri_kaydet(uid, kok_klasor, mevcut_ozel)
    return yeni


def ozel_karakter_sil(uid: str, kok_klasor: Path, kid: str):
    mevcut_ozel = [k for k in karakterleri_yukle(uid, kok_klasor) if not k.get("yerlesik") and k.get("id") != kid]
    _ozel_karakterleri_kaydet(uid, kok_klasor, mevcut_ozel)


# ==============================================================================
# 4. ÇOKLU MODEL KARŞILAŞTIRMA (ARENA MODU — PARALEL ÇALIŞTIRMA)
# ==============================================================================
def arena_paralel_calistir(
    soru: str,
    model_a: str,
    model_b: str,
    bulut_fn,
    yerel_fn_ad_coz,
    ollama_mod=None,
    sistem_prompt: str = "",
) -> tuple[dict, dict]:
    """Aynı soruyu iki farklı yapay zeka modeline paralel olarak gönderip hız ve yanıtları karşılaştırır."""
    mesajlar = [
        {"role": "system", "content": sistem_prompt or "Sen zeki, net ve kusursuz Türkçe konuşan bir yapay zeka asistanısın."},
        {"role": "user", "content": soru},
    ]

    def _tek_calistir(etiket: str) -> dict:
        t0 = time.time()
        try:
            yerel_ad = yerel_fn_ad_coz(etiket)
            if yerel_ad and ollama_mod is not None:
                r = ollama_mod.chat(model=yerel_ad, messages=mesajlar, keep_alive="30m", options={"temperature": 0.35, "num_predict": 2048})
                yanit = str(r.get("message", {}).get("content", "")).strip()
            else:
                yanit = str(bulut_fn(mesajlar, stream=False, max_tokens=4096, tercih_model=etiket)).strip()
            sure = round(time.time() - t0, 2)
            return {"model": etiket, "yanit": yanit or "(Boş yanıt)", "sure": sure, "kelime": len(yanit.split()), "hata": ""}
        except Exception as e:
            return {"model": etiket, "yanit": "", "sure": round(time.time() - t0, 2), "kelime": 0, "hata": str(e)}

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_a = pool.submit(_tek_calistir, model_a)
        f_b = pool.submit(_tek_calistir, model_b)
        return f_a.result(), f_b.result()


# ==============================================================================
# 5. VERİ & GRAFİK ANALİZÖRÜ (CSV / EXCEL -> PANDAS İSTATİSTİK + GRAFİK + AI YORUM)
# ==============================================================================
def tablo_dosyasi_oku(raw_bytes: bytes, dosya_adi: str) -> pd.DataFrame | None:
    ext = Path(dosya_adi).suffix.lower()
    try:
        if ext == ".csv":
            for enc in ("utf-8-sig", "utf-8", "cp1254", "latin-1"):
                try:
                    return pd.read_csv(io.BytesIO(raw_bytes), encoding=enc, sep=None, engine="python")
                except Exception:
                    continue
        elif ext in (".xlsx", ".xls"):
            return pd.read_excel(io.BytesIO(raw_bytes))
    except Exception:
        pass
    return None


def veri_ai_yorumla(df: pd.DataFrame, kullanici_sorusu: str, llm_fn) -> str:
    sayisal = df.select_dtypes(include="number")
    ozet_satirlar = [
        f"Satır sayısı: {len(df)}, Sütun sayısı: {len(df.columns)}",
        f"Sütunlar: {', '.join(str(c) for c in df.columns[:20])}",
        f"Eksik değer toplamı: {int(df.isna().sum().sum())}",
    ]
    if not sayisal.empty:
        ozet_satirlar.append("Sayısal Özet:\n" + sayisal.describe().round(2).to_string()[:2500])
    ozet_satirlar.append("İlk 10 Satır:\n" + df.head(10).to_string()[:2500])
    baglam = "\n\n".join(ozet_satirlar)
    soru = kullanici_sorusu.strip() or "Bu veri setindeki en önemli trendleri, aykırı değerleri, korelasyonları ve aksiyon önerilerini maddeler halinde yorumla."
    try:
        return str(
            llm_fn(
                [
                    {"role": "system", "content": "Sen uzman bir Veri Bilimcisisin. Verilen tablo özetini ve istatistikleri net, somut rakamlarla, anlaşılır Türkçe maddeler halinde analiz et."},
                    {"role": "user", "content": f"VERİ ÖZETİ:\n{baglam}\n\nKULLANICI SORUSU: {soru}"},
                ],
                stream=False,
                max_tokens=4096,
            )
        )
    except Exception:
        return "Veri yorumlanırken geçici bir bağlantı hatası oluştu, birkaç saniye sonra tekrar dene."


# ==============================================================================
# 7. DERİN ARAŞTIRMA RAPORU (DEEP RESEARCH -> ÇOKLU WEB TARAMA + KAYNAKÇALI PDF)
# ==============================================================================
def derin_arastirma_raporu_uret(konu: str, web_ara_fn, llm_fn, dil_talimati: str = "") -> dict | None:
    """
    Konuyu 4-5 alt araştırma sorgusuna böler, canlı web'den çoklu kaynak toplar
    ve kaynakçalı, yapılandırılmış kapsamlı araştırma raporu üretir.
    """
    if not konu or not konu.strip() or llm_fn is None:
        return None

    # 1. AI ile 4 hedefli arama sorgusu planla
    sorgular = [konu.strip()]
    try:
        ham_s = llm_fn(
            [
                {"role": "system", "content": "Verilen araştırma konusu için internette aranacak 4 farklı, kısa ve net arama sorgusu üret. Her satıra sadece 1 sorgu yaz, numara koyma."},
                {"role": "user", "content": konu},
            ],
            stream=False,
            max_tokens=180,
        )
        for satir in str(ham_s).splitlines():
            s = re.sub(r"^[\-\*\d\.\)\s]+", "", satir).strip()
            if len(s) >= 4 and s not in sorgular:
                sorgular.append(s)
    except Exception:
        pass
    sorgular = sorgular[:5]

    # 2. Paralel canlı web araması
    tum_kaynaklar = []
    gorulen = set()

    def _ara(q: str):
        try:
            return web_ara_fn(q, max_sonuc=4) or []
        except Exception:
            return []

    with ThreadPoolExecutor(max_workers=4) as pool:
        for sonuc_listesi in pool.map(_ara, sorgular):
            for item in sonuc_listesi:
                anahtar = (item.get("kaynak", "") + item.get("ozet", "")[:60]).strip()
                if anahtar and anahtar not in gorulen:
                    gorulen.add(anahtar)
                    tum_kaynaklar.append(item)

    kaynak_metni = "\n".join(
        f"[{i}] {k.get('kaynak', 'Kaynak')}: {k.get('ozet', '')}"
        for i, k in enumerate(tum_kaynaklar[:16], 1)
    ) or "Canlı web aramasında ek özet alınamadı; güncel bilgi birikiminle kapsamlı rapor hazırla."

    # 3. Kapsamlı, kaynakçalı profesyonel rapor sentezi
    sistem = (
        "Sen kıdemli bir Araştırma Analisti ve Akademik Rapor Yazarısın. "
        "Verilen çoklu web kaynaklarını sentezleyerek kapsamlı, objektif, veri odaklı ve profesyonel bir araştırma raporu yaz.\n"
        "Rapor yapısı MUTLAKA şöyle olsun:\n"
        "# Rapor Başlığı\n"
        "## 1. Yönetici Özeti\n"
        "## 2. Temel Bulgular ve Güncel Durum\n"
        "## 3. Karşılaştırmalı Analiz / Artılar ve Riskler\n"
        "## 4. Gelecek Öngörüleri ve Somut Öneriler\n"
        "## 5. Kaynakça\n"
        + (f"\nDİL KURALI: {dil_talimati}" if dil_talimati else "\nKusursuz, akıcı Türkçe kullan.")
    )
    rapor_md = str(
        llm_fn(
            [
                {"role": "system", "content": sistem},
                {"role": "user", "content": f"ARAŞTIRMA KONUSU: {konu}\n\nTARANAN CANLI KAYNAKLAR:\n{kaynak_metni}"},
            ],
            stream=False,
            max_tokens=8192,
            derin_dusunme=True,
        )
    ).strip()

    if not rapor_md:
        return None
    ilk_satir = rapor_md.splitlines()[0].lstrip("# ").strip()[:75] or konu[:75]
    return {
        "baslik": ilk_satir,
        "rapor_md": rapor_md,
        "sorgular": sorgular,
        "kaynak_sayisi": len(tum_kaynaklar),
        "kaynaklar": tum_kaynaklar[:16],
    }


# ==============================================================================
# 10. GERÇEK GÖRSEL DÜZENLEME / NESNE & ARKA PLAN DEĞİŞTİRME (INPAINTING / EDIT)
# ==============================================================================
def gorsel_duzenle_gelismis(
    kaynak_img: Image.Image,
    duzenleme_istegi: str,
    llm_fn=None,
    gorsel_uret_fn=None,
) -> tuple[Image.Image | None, str, str]:
    """
    Yüklenen mevcut görseli koruyarak doğrudan düzenler (nesne ekleme/silme, arka plan değiştirme, stil revizesi):
      1) Black Forest Labs FLUX.1 Kontext (HF Space — gerçek piksel-korumalı görsel düzenleme!)
      2) Alibaba Qwen-Image-Edit (HF Space — gerçek görsel düzenleme!)
      3) Google Nano Banana 2 (Gemini Image Edit — kota varsa)
      4) Yedek: Gemini Vision + Z-Image-Turbo / FLUX yüksek sadakatli yeniden çizim
    Dönüş: (duzenlenmis_pil_img, motor_adi, ing_prompt)
    """
    opt = kaynak_img.copy().convert("RGB")
    opt.thumbnail((1024, 1024))
    buf = io.BytesIO()
    opt.save(buf, format="PNG")
    png_bytes = buf.getvalue()

    # Türkçe düzenleme isteğini kısa, net İngilizce edit talimatına çevir
    ing_edit = duzenleme_istegi.strip()
    if llm_fn is not None:
        try:
            cev = llm_fn(
                [
                    {"role": "system", "content": "Translate this Turkish image editing instruction into ONE crisp, direct English edit command for FLUX Kontext / Qwen-Image-Edit (e.g., 'Add stylish black sunglasses to the person while keeping the face and lighting unchanged', 'Change the background to a snowy winter street at night'). Reply ONLY with the English instruction."},
                    {"role": "user", "content": duzenleme_istegi},
                ],
                stream=False,
                max_tokens=120,
            )
            if cev and len(str(cev).strip()) > 6:
                ing_edit = str(cev).strip().strip('"')
        except Exception:
            pass

    hf_h = _hf_headers_al()

    # Motor 1: Black Forest Labs FLUX.1 Kontext-dev (HF Space — Gerçek Inpainting/Edit!)
    try:
        base = "https://black-forest-labs-flux-1-kontext-dev.hf.space"
        up_path = _hf_dosya_yukle(base, png_bytes, "kaynak.png", "image/png", hf_h)
        if up_path:
            payload = {
                "data": [
                    {"path": up_path, "meta": {"_type": "gradio.FileData"}},
                    ing_edit,
                    0,
                    True,
                    2.5,
                    24,
                ]
            }
            cr = requests.post(f"{base}/gradio_api/call/infer", json=payload, headers=hf_h, timeout=18)
            if cr.status_code == 200:
                eid = cr.json().get("event_id")
                if eid:
                    sr = requests.get(f"{base}/gradio_api/call/infer/{eid}", headers=hf_h, stream=True, timeout=75)
                    son_ev = ""
                    for raw_line in sr.iter_lines(decode_unicode=True):
                        if not raw_line:
                            continue
                        if raw_line.startswith("event:"):
                            son_ev = raw_line.split(":", 1)[1].strip()
                        elif raw_line.startswith("data:") and son_ev == "complete":
                            veri = json.loads(raw_line[5:].strip())
                            if isinstance(veri, list) and veri and isinstance(veri[0], dict):
                                u = veri[0].get("url") or veri[0].get("path")
                                if u:
                                    if not u.startswith("http"):
                                        u = f"{base}/gradio_api/file={u}"
                                    ir = requests.get(u, headers=hf_h, timeout=25)
                                    if ir.status_code == 200:
                                        return Image.open(io.BytesIO(ir.content)).convert("RGB"), "FLUX.1 Kontext (Gerçek Görsel Düzenleme)", ing_edit
                            break
    except Exception:
        pass

    # Motor 2: Alibaba Qwen-Image-Edit (HF Space — Gerçek Inpainting/Edit!)
    try:
        base = "https://qwen-qwen-image-edit.hf.space"
        up_path = _hf_dosya_yukle(base, png_bytes, "kaynak.png", "image/png", hf_h)
        if up_path:
            payload = {
                "data": [
                    {"path": up_path, "meta": {"_type": "gradio.FileData"}},
                    ing_edit,
                    0,
                    True,
                    4.0,
                    28,
                    True,
                ]
            }
            cr = requests.post(f"{base}/gradio_api/call/infer", json=payload, headers=hf_h, timeout=18)
            if cr.status_code == 200:
                eid = cr.json().get("event_id")
                if eid:
                    sr = requests.get(f"{base}/gradio_api/call/infer/{eid}", headers=hf_h, stream=True, timeout=75)
                    son_ev = ""
                    for raw_line in sr.iter_lines(decode_unicode=True):
                        if not raw_line:
                            continue
                        if raw_line.startswith("event:"):
                            son_ev = raw_line.split(":", 1)[1].strip()
                        elif raw_line.startswith("data:") and son_ev == "complete":
                            veri = json.loads(raw_line[5:].strip())
                            if isinstance(veri, list) and veri:
                                ilk = veri[0]
                                u = ilk.get("url") if isinstance(ilk, dict) else (ilk[0].get("url") if isinstance(ilk, list) and ilk and isinstance(ilk[0], dict) else None)
                                if u:
                                    if not u.startswith("http"):
                                        u = f"{base}/gradio_api/file={u}"
                                    ir = requests.get(u, headers=hf_h, timeout=25)
                                    if ir.status_code == 200:
                                        return Image.open(io.BytesIO(ir.content)).convert("RGB"), "Qwen-Image-Edit (Gerçek Görsel Düzenleme)", ing_edit
                            break
    except Exception:
        pass

    # Motor 3: Google Nano Banana 2 (Gemini Image Edit)
    gemini_key = gizli_anahtar_al("GEMINI_API_KEY")
    if gemini_key:
        b64 = base64.b64encode(png_bytes).decode("utf-8")
        for im in ("gemini-3.1-flash-image", "gemini-2.5-flash-image"):
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{im}:generateContent",
                    headers={"x-goog-api-key": gemini_key},
                    json={
                        "contents": [{"parts": [{"inline_data": {"mime_type": "image/png", "data": b64}}, {"text": ing_edit}]}],
                        "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]},
                    },
                    timeout=35,
                )
                if r.status_code == 200:
                    for p in r.json().get("candidates", [{}])[0].get("content", {}).get("parts", []):
                        inl = p.get("inlineData") or p.get("inline_data")
                        if inl and inl.get("data"):
                            return Image.open(io.BytesIO(base64.b64decode(inl["data"]))).convert("RGB"), f"Google {im}", ing_edit
                elif r.status_code == 429:
                    break
            except Exception:
                pass

    # Motor 4: Yedek — Gemini Vision Sahne Koruma + Z-Image-Turbo / FLUX
    if llm_fn is not None and gorsel_uret_fn is not None:
        try:
            b64 = base64.b64encode(png_bytes).decode("utf-8")
            detay_p = llm_fn(
                [
                    {"role": "system", "content": "Describe this image in rich photorealistic detail while applying ONLY the requested edit. Preserve the main subject, pose, clothing, and framing. Output ONLY the final English image prompt."},
                    {"role": "user", "content": f"Apply this edit: {ing_edit}"},
                ],
                gorseller_b64=[b64],
                stream=False,
                max_tokens=220,
            )
            if detay_p:
                yeni_img, m_ad = gorsel_uret_fn(str(detay_p).strip(), 1024, 1024, "1:1")
                if yeni_img:
                    return yeni_img, f"Vision Edit + {m_ad}", str(detay_p).strip()
        except Exception:
            pass

    return None, "Başarısız", ing_edit


# ==============================================================================
# 11. ARKADAŞLARLA ORTAK SOHBET ODASI (CANLI GRUP ODASI — FIREBASE)
# ==============================================================================
_ODA_LOCAL_DOSYA = Path(__file__).resolve().parent / "veriler" / "grup_odalari.json"
_ODA_SON_GONDERIM: dict[str, float] = {}


def _atomik_json_yaz(yol: Path, veri):
    try:
        yol.parent.mkdir(parents=True, exist_ok=True)
        tmp = yol.with_suffix(yol.suffix + ".tmp")
        tmp.write_text(json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, yol)
    except Exception:
        pass


def _oda_id_temizle(oda_id: str) -> str:
    temiz = re.sub(r"[^a-zA-Z0-9_-]", "", str(oda_id or "").strip())
    return temiz if 4 <= len(temiz) <= 16 else ""


def _yerel_odalari_oku() -> dict:
    try:
        if _ODA_LOCAL_DOSYA.exists():
            d = json.loads(_ODA_LOCAL_DOSYA.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
    except Exception:
        pass
    return {}


def _yerel_oda_yaz(oda_id: str, veri: dict):
    tum = _yerel_odalari_oku()
    tum[oda_id] = veri
    _atomik_json_yaz(_ODA_LOCAL_DOSYA, tum)


def oda_olustur(baslik: str, kurucu_ad: str) -> dict | None:
    oda_id = uuid.uuid4().hex[:8]
    yeni_oda = {
        "id": oda_id,
        "baslik": (baslik or "Comolokko Ortak Odası").strip()[:60] or "Comolokko Ortak Odası",
        "kurucu": (kurucu_ad or "Kullanıcı").strip()[:40],
        "olusturulma": datetime.now().strftime("%d.%m.%Y %H:%M"),
        "mesajlar": [
            {
                "id": uuid.uuid4().hex[:6],
                "yazar": "Comolokko AI",
                "rol": "assistant",
                "metin": f"👋 **{baslik.strip() or 'Ortak Oda'}** açıldı! Oda linkini arkadaşlarına gönder; herkes mesaj yazabilir veya **🤖 Comolokko'yu Çağır** butonuyla beni sohbete dahil edebilir.",
                "saat": datetime.now().strftime("%H:%M"),
            }
        ],
    }
    _yerel_oda_yaz(oda_id, yeni_oda)
    try:
        bulut_yaz(f"oda_{oda_id}", yeni_oda)
    except Exception:
        pass
    return yeni_oda


def oda_yukle(oda_id: str) -> dict | None:
    temiz_id = _oda_id_temizle(oda_id)
    if not temiz_id:
        return None
    try:
        bulut = bulut_oku(f"oda_{temiz_id}")
        if isinstance(bulut, dict) and bulut.get("id"):
            _yerel_oda_yaz(temiz_id, bulut)
            return bulut
    except Exception:
        pass
    return _yerel_odalari_oku().get(temiz_id)


def oda_mesaj_ekle(oda_id: str, yazar: str, metin: str, rol: str = "user") -> dict | None:
    temiz_id = _oda_id_temizle(oda_id)
    temiz_metin = str(metin or "").strip()
    if not temiz_id or not temiz_metin:
        return None
    # Spam / flood koruması (kullanıcı mesajları arasında min 1.2 sn)
    if rol != "assistant":
        anahtar_rate = f"{temiz_id}:{(yazar or '').strip().lower()[:32]}"
        simdi = time.time()
        if simdi - _ODA_SON_GONDERIM.get(anahtar_rate, 0.0) < 1.2:
            return oda_yukle(temiz_id)
        _ODA_SON_GONDERIM[anahtar_rate] = simdi
    oda = oda_yukle(temiz_id)
    if not oda:
        return None
    mesajlar = list(oda.get("mesajlar", []))
    mesajlar.append(
        {
            "id": uuid.uuid4().hex[:6],
            "yazar": re.sub(r"[<>\"'`]", "", (yazar or "Üye").strip())[:40] or "Üye",
            "rol": "assistant" if rol == "assistant" else "user",
            "metin": temiz_metin[:4000],
            "saat": datetime.now().strftime("%H:%M"),
        }
    )
    oda["mesajlar"] = mesajlar[-80:]
    _yerel_oda_yaz(temiz_id, oda)
    try:
        bulut_yaz(f"oda_{temiz_id}", oda)
    except Exception:
        pass
    return oda


# ==============================================================================
# 12. ADMIN İSTATİSTİK & KULLANIM ANALİTİĞİ (FIREBASE)
# ==============================================================================
_ANALITIK_LOCK = threading.Lock()
_ANALITIK_LOCAL = Path(__file__).resolve().parent / "veriler" / "analitik_ozet.json"


def _bos_analitik() -> dict:
    return {
        "toplam_mesaj": 0,
        "gorsel": 0,
        "video": 0,
        "muzik": 0,
        "belge": 0,
        "canli_ses": 0,
        "arastirma": 0,
        "grup_odasi": 0,
        "modeller": {},
        "gunluk": {},
        "son_guncelleme": "",
    }


def analitik_kaydet(olay_turu: str, model_adi: str = ""):
    """Kullanım sayaçlarını arka planda (arayüzü bloklamadan) Firebase ve yerele kaydeder."""
    gecerli = {"toplam_mesaj", "gorsel", "video", "muzik", "belge", "canli_ses", "arastirma", "grup_odasi"}
    if olay_turu not in gecerli:
        return

    def _isle():
        with _ANALITIK_LOCK:
            veri = None
            try:
                bulut = bulut_oku("analitik_ozet")
                if isinstance(bulut, dict):
                    veri = bulut
            except Exception:
                pass
            if not isinstance(veri, dict):
                try:
                    if _ANALITIK_LOCAL.exists():
                        veri = json.loads(_ANALITIK_LOCAL.read_text(encoding="utf-8"))
                except Exception:
                    veri = None
            if not isinstance(veri, dict):
                veri = _bos_analitik()

            veri[olay_turu] = int(veri.get(olay_turu, 0)) + 1
            bugun = datetime.now().strftime("%Y-%m-%d")
            gunluk = veri.get("gunluk") if isinstance(veri.get("gunluk"), dict) else {}
            gunluk[bugun] = int(gunluk.get(bugun, 0)) + 1
            # Son 30 günü sakla
            if len(gunluk) > 30:
                for eski_k in sorted(gunluk.keys())[:-30]:
                    gunluk.pop(eski_k, None)
            veri["gunluk"] = gunluk

            if model_adi:
                temiz_m = re.sub(r"[.#$\[\]/]", "_", str(model_adi).strip())[:48]
                if temiz_m:
                    modeller = veri.get("modeller") if isinstance(veri.get("modeller"), dict) else {}
                    modeller[temiz_m] = int(modeller.get(temiz_m, 0)) + 1
                    veri["modeller"] = modeller

            veri["son_guncelleme"] = datetime.now().strftime("%d.%m.%Y %H:%M")
            try:
                _ANALITIK_LOCAL.parent.mkdir(exist_ok=True)
                _ANALITIK_LOCAL.write_text(json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception:
                pass
            try:
                bulut_yaz("analitik_ozet", veri)
            except Exception:
                pass

    threading.Thread(target=_isle, daemon=True).start()


def analitik_ozet_yukle() -> dict:
    veri = None
    try:
        bulut = bulut_oku("analitik_ozet")
        if isinstance(bulut, dict):
            veri = bulut
    except Exception:
        pass
    if not isinstance(veri, dict):
        try:
            if _ANALITIK_LOCAL.exists():
                veri = json.loads(_ANALITIK_LOCAL.read_text(encoding="utf-8"))
        except Exception:
            veri = None
    if not isinstance(veri, dict):
        veri = _bos_analitik()

    # Kayıtlı hesap sayısı
    kayitli_hesap = 0
    try:
        db = bulut_oku("kullanicilar_db")
        if isinstance(db, dict):
            kayitli_hesap = len(db)
    except Exception:
        pass
    veri["kayitli_hesap"] = kayitli_hesap
    return veri


# ==============================================================================
# 13. HAZIR TEK-TIK GÖREV ŞABLONLARI
# ==============================================================================
GOREV_SABLONLARI = [
    {
        "id": "cv_incele",
        "ikon": "💼",
        "baslik": "CV İnceleme & ATS Puanı",
        "aciklama": "Özgeçmişini 100 üzerinden puanlar, eksikleri çıkarır ve yeniden yazar.",
        "ipucu": "CV metnini veya hedeflediğin pozisyonu yapıştır...",
        "sablon": "Sen kıdemli bir İK ve ATS uzmanısın. Aşağıdaki özgeçmişi 100 üzerinden puanla, güçlü/zayıf yönleri maddeler halinde belirt ve daha vurucu, ölçülebilir başarılarla yeniden yaz:\n\n{girdi}",
    },
    {
        "id": "pro_mail",
        "ikon": "📧",
        "baslik": "Profesyonel İngilizce Mail",
        "aciklama": "Kısa notunu kurumsal, nazik ve akıcı İngilizce e-postaya çevirir.",
        "ipucu": "Kime ve ne yazmak istiyorsun? (örn: Toplantıyı yarına erteleme)",
        "sablon": "Aşağıdaki isteğimi hem profesyonel/kurumsal hem de sıcak/modern 2 farklı İngilizce e-posta taslağı (Subject + Body) olarak yaz ve altına kısa Türkçe özetini ekle:\n\n{girdi}",
    },
    {
        "id": "reels_senaryo",
        "ikon": "🎬",
        "baslik": "Viral Reels / Shorts Senaryosu",
        "aciklama": "İlk 3 saniye kancası, sahne planı ve altyazılarıyla 45 sn senaryo üretir.",
        "ipucu": "Video konusu ne? (örn: Yapay zeka ile para kazanmanın 3 yolu)",
        "sablon": "Aşağıdaki konuda izlenme rekoru kırabilecek 45 saniyelik bir Reels/TikTok/Shorts senaryosu yaz. İlk 3 saniye Hook (kanca), saniye saniye sahne + konuşma metni, B-roll önerileri ve CTA ekle:\n\n{girdi}",
    },
    {
        "id": "sozlesme_risk",
        "ikon": "📜",
        "baslik": "Sözleşme & Metin Risk Analizi",
        "aciklama": "Gizli tuzak maddeleri, ceza şartlarını ve haklarını sade dille özetler.",
        "ipucu": "İncelemek istediğin sözleşme veya madde metnini yapıştır...",
        "sablon": "Aşağıdaki metni/sözleşmeyi detaylı incele: (1) Kritik riskler ve tek taraflı/tuzak maddeler, (2) Ceza/iptal/ödeme şartları, (3) İmza öncesi değiştirilmesi önerilen maddeler şeklinde net tablo/madde halinde özetle (genel bilgilendirme notuyla):\n\n{girdi}",
    },
    {
        "id": "haftalik_plan",
        "ikon": "📅",
        "baslik": "Kişisel Haftalık Ders & Spor Planı",
        "aciklama": "Saatlerine ve hedeflerine göre uygulanabilir 7 günlük tablo hazırlar.",
        "ipucu": "Hedefin ve müsait saatlerin? (örn: YKS matematik + haftada 4 gün spor)",
        "sablon": "Aşağıdaki hedef ve kısıtlarıma göre gerçekçi, tükenmişlik yaratmayan 7 günlük (Pazartesi–Pazar) saatlik çalışma/rutin tablosu ve motivasyon taktikleri hazırla:\n\n{girdi}",
    },
    {
        "id": "kod_debug",
        "ikon": "🐛",
        "baslik": "Kod Hata Ayıklayıcı & Refactor",
        "aciklama": "Hatayı kök nedenine kadar bulur, temiz ve hızlı çalışan halini verir.",
        "ipucu": "Hata mesajını ve kod parçasını yapıştır...",
        "sablon": "Sen kıdemli bir yazılım mimarısın. Aşağıdaki kodda/hatada kök nedeni tespit et, neden oluştuğunu kısaca açıkla, güvenlik ve performans açısından iyileştirilmiş temiz çalışan kodu ver:\n\n{girdi}",
    },
    {
        "id": "akademik_ozet",
        "ikon": "📝",
        "baslik": "Ders Notu & Sunum Özeti",
        "aciklama": "Uzun metni kilit kavramlar, formüller ve slayt başlıklarına böler.",
        "ipucu": "Özetlenecek ders metnini veya konuyu yaz...",
        "sablon": "Aşağıdaki konuyu/metni sınavlık özet haline getir: Anahtar kavramlar sözlüğü, 5 maddede en kritik bilgiler, akılda kalıcı örnekler ve 6 slaytlık sunum iskeleti oluştur:\n\n{girdi}",
    },
    {
        "id": "startup_dogrula",
        "ikon": "💡",
        "baslik": "Proje / Startup Fikir Analizi",
        "aciklama": "Fikrinin pazarını, gelir modelini, rakiplerini ve MVP yol haritasını çıkarır.",
        "ipucu": "Aklındaki uygulama veya iş fikrini kısaca anlat...",
        "sablon": "Aşağıdaki iş/uygulama fikrini yatırımcı gözüyle acımasız ama yapıcı şekilde analiz et: Hedef kitle, en büyük 3 risk, gelir modeli, rakiplerden ayrışma noktası ve 14 günlük MVP çıkış planı:\n\n{girdi}",
    },
]
