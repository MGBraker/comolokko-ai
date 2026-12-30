import io
import os
import math
import json
import time
import base64
import subprocess
import tempfile
import urllib.parse
from pathlib import Path
import numpy as np
import requests
from PIL import Image
import streamlit as st


def gizli_anahtar_al(ad: str) -> str:
    """Session state, ortam değişkeni veya Streamlit secrets içinden API anahtarını okur."""
    try:
        ss_val = st.session_state.get(f"kullanici_anahtar_{ad}", "")
        if ss_val and str(ss_val).strip():
            return str(ss_val).strip()
    except Exception:
        pass
    env_val = os.environ.get(ad, "").strip()
    if env_val:
        return env_val
    try:
        sec_val = st.secrets.get(ad, "")
        if sec_val and str(sec_val).strip():
            return str(sec_val).strip()
        # Kullanıcı TOML'da yanlışlıkla [auth] veya [auth.google] altına yazdıysa da bul
        auth_sec = st.secrets.get("auth", None)
        if auth_sec and hasattr(auth_sec, "get"):
            if auth_sec.get(ad):
                return str(auth_sec.get(ad)).strip()
            g_sec = auth_sec.get("google", None)
            if g_sec and hasattr(g_sec, "get") and g_sec.get(ad):
                return str(g_sec.get(ad)).strip()
    except Exception:
        pass
    return ""


def _gradio_dosya_yukle(base_url: str, pil_img: Image.Image, headers: dict) -> str | None:
    """PIL görüntüsünü bir Gradio 5 sunucusuna yükler ve sunucu dosya yolunu döndürür."""
    buf = io.BytesIO()
    pil_img.convert("RGB").save(buf, format="PNG")
    buf.seek(0)
    upload_headers = {k: v for k, v in headers.items() if k.lower() != "content-type"}
    r = requests.post(
        f"{base_url}/gradio_api/upload",
        files={"files": ("frame.png", buf, "image/png")},
        headers=upload_headers,
        timeout=20,
    )
    if r.status_code == 200:
        arr = r.json()
        if isinstance(arr, list) and arr:
            return arr[0]
    return None


def _gradio_cagri_yap(base_url: str, endpoint: str, data: list, headers: dict, timeout_s: int = 45):
    """
    Gradio 5 SSE uç noktasını çağırır.
    Dönüş: (sonuc_listesi | None, zerogpu_kota_doldu_mu: bool)
    """
    call_resp = requests.post(
        f"{base_url}/gradio_api/call{endpoint}",
        json={"data": data},
        headers=headers,
        timeout=14,
    )
    if call_resp.status_code != 200:
        return None, False
    js = call_resp.json()
    eid = js.get("event_id")
    if not eid:
        return None, False

    stream_r = requests.get(
        f"{base_url}/gradio_api/call{endpoint}/{eid}",
        headers=headers,
        stream=True,
        timeout=(10, min(max(timeout_s, 30), 125)),
    )
    last_ev = ""
    t0 = time.time()
    kota_doldu = False
    sonuc = None
    try:
        for line in stream_r.iter_lines(decode_unicode=True):
            if time.time() - t0 > timeout_s:
                break
            if not line:
                continue
            if line.startswith("event:"):
                last_ev = line.lower()
                continue
            if line.startswith("data:"):
                payload_txt = line[5:].strip()
                if "error" in last_ev:
                    if "zerogpu" in payload_txt.lower() or "quota" in payload_txt.lower():
                        kota_doldu = True
                    break
                if "complete" in last_ev:
                    try:
                        sonuc = json.loads(payload_txt)
                    except Exception:
                        sonuc = None
                    break
    finally:
        stream_r.close()
    return sonuc, kota_doldu


def _gradio_medya_url_bul(obj, base_url: str) -> str | None:
    """Gradio yanıt JSON'undan görsel veya video URL'sini özyinelemeli çıkarır."""
    if isinstance(obj, dict):
        if obj.get("url"):
            return obj["url"]
        if obj.get("video") and isinstance(obj["video"], dict):
            return _gradio_medya_url_bul(obj["video"], base_url)
        if obj.get("image") and isinstance(obj["image"], dict):
            return _gradio_medya_url_bul(obj["image"], base_url)
        if obj.get("path") and isinstance(obj["path"], str):
            return f"{base_url}/gradio_api/file={obj['path']}"
        for v in obj.values():
            found = _gradio_medya_url_bul(v, base_url)
            if found:
                return found
    elif isinstance(obj, list):
        for item in obj:
            found = _gradio_medya_url_bul(item, base_url)
            if found:
                return found
    return None


_GEMINI_MEDIA_429_UNTIL = {"image": 0.0, "video": 0.0}


# ==============================================================================
# 1. ÇOK KATMANLI AMİRAL GEMİSİ GÖRSEL ÜRETİM MOTORU
# ==============================================================================
def _gemini_gorsel_uret(ingilizce_prompt: str, oran: str = "1:1") -> tuple[Image.Image | None, str]:
    """GEMINI_API_KEY ücretli görsel kotasına sahipse Google Gemini Image motorlarıyla görsel üretir."""
    api_key = gizli_anahtar_al("GEMINI_API_KEY")
    if not api_key or time.time() < _GEMINI_MEDIA_429_UNTIL["image"]:
        return None, ""

    # En yeni Google Native Image modelleri (Free Tier 429 dönerse 15 dk anında atlanır)
    g_headers = {"x-goog-api-key": api_key}
    for model_ad in ["gemini-3.1-flash-image", "gemini-3-pro-image", "gemini-nano-banana-3"]:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_ad}:generateContent"
            body = {
                "contents": [{"parts": [{"text": f"Generate a high-resolution photorealistic image ({oran} aspect ratio): {ingilizce_prompt}"}]}],
                "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]},
            }
            r = requests.post(url, json=body, headers=g_headers, timeout=35)
            if r.status_code == 200:
                cands = r.json().get("candidates", [])
                for c in cands:
                    for p in c.get("content", {}).get("parts", []):
                        inline = p.get("inlineData") or p.get("inline_data")
                        if inline and inline.get("data"):
                            raw = base64.b64decode(inline["data"])
                            return Image.open(io.BytesIO(raw)).convert("RGB"), f"Google {model_ad}"
            elif r.status_code == 429:
                # Ücretsiz katmanda kota=0 ise sonraki çağrılarda beklemeden direkt HF/FLUX'a geç
                _GEMINI_MEDIA_429_UNTIL["image"] = time.time() + 900.0
                break
        except Exception:
            pass
    return None, ""


def gorsel_uret_gelismis(
    ingilizce_prompt: str,
    genislik: int = 1024,
    yukseklik: int = 1024,
    oran: str = "1:1",
) -> tuple[Image.Image | None, str]:
    """
    Sırasıyla en kaliteli görsel motorlarını dener:
      0) Google Gemini 2.5 Flash Image / Imagen 3 (GEMINI_API_KEY varsa)
      1) HuggingFace 2026 Amiral Gemisi Havuzu:
         - Tongyi-MAI Z-Image-Turbo (1024px, 8 adım)
         - Qwen-Image-2512 (prompt_enhance=True)
         - FLUX.1-Krea-dev (ultra gerçekçi fotoğraf)
         - FLUX.1-schnell & SD 3.5 Large Turbo
         (ZeroGPU kotası dolduysa 1. denemede algılayıp vakit kaybetmeden bir sonraki katmana geçer!)
      2) AI Horde (Doğru parametreli FLUX.1-Schnell fp8 + AlbedoBase/Juggernaut SDXL)
      3) Pollinations (Son çare yedek motor)
    Dönüş: (PIL.Image | None, motor_etiketi: str)
    """
    seed = int(time.time() * 1000) % 2147483647
    neg_prompt = (
        "blurry, dark silhouette, shadow figure, low quality, deformed, mutated, "
        "bad anatomy, fused bodies, extra limbs, watermark, signature, text, cropped"
    )

    # 0. Google Gemini Native Image / Imagen 3
    g_img, g_motor = _gemini_gorsel_uret(ingilizce_prompt, oran=oran)
    if g_img is not None:
        return g_img, g_motor

    # 1. HuggingFace 2026 Amiral Gemisi Havuzu (Z-Image-Turbo, Qwen-Image-2512, FLUX.1-Krea-dev, FLUX.1-Schnell)
    hf_token = gizli_anahtar_al("HF_TOKEN")
    hf_headers = {"Content-Type": "application/json"}
    if hf_token:
        hf_headers["Authorization"] = f"Bearer {hf_token}"

    z_res_str = {
        "1:1": "1024x1024 ( 1:1 )",
        "16:9": "1280x720 ( 16:9 )",
        "9:16": "720x1280 ( 9:16 )",
    }.get(oran, "1024x1024 ( 1:1 )")

    hf_havuz = [
        (
            "FLUX.1-Schnell (Black Forest Labs)",
            "https://black-forest-labs-flux-1-schnell.hf.space",
            "/infer",
            lambda s: [ingilizce_prompt, s, True, genislik, yukseklik, 4],
            25,
        ),
        (
            "Z-Image-Turbo (Alibaba)",
            "https://tongyi-mai-z-image-turbo.hf.space",
            "/generate",
            lambda s: [ingilizce_prompt, z_res_str, s, 8, 3.0, True, []],
            38,
        ),
        (
            "Qwen-Image-2512",
            "https://qwen-qwen-image-2512.hf.space",
            "/infer",
            lambda s: [ingilizce_prompt, s, True, oran, 4.0, 28, True],
            40,
        ),
        (
            "Z-Image-Turbo (Mirror)",
            "https://mrfakename-z-image-turbo.hf.space",
            "/generate_image",
            lambda s: [ingilizce_prompt, yukseklik, genislik, 8, s, True],
            32,
        ),
        (
            "FLUX.2-klein-9B (Black Forest Labs)",
            "https://black-forest-labs-flux-2-klein-9b.hf.space",
            "/generate",
            lambda s: [ingilizce_prompt, [], "Distilled (4 steps)", s, True, genislik, yukseklik, 4, 1.0, False],
            22,
        ),
    ]

    ardisik_kota_hatasi = 0
    for idx_s, (motor_ad, base_url, ep, payload_fn, t_limit) in enumerate(hf_havuz):
        try:
            each_seed = (seed + idx_s * 7919) % 2147483647
            sonuc, kota_doldu = _gradio_cagri_yap(base_url, ep, payload_fn(each_seed), hf_headers, timeout_s=t_limit)
            if sonuc:
                img_url = _gradio_medya_url_bul(sonuc, base_url)
                if img_url:
                    img_resp = requests.get(img_url, headers=hf_headers, timeout=20)
                    if img_resp.status_code == 200 and len(img_resp.content) > 5000:
                        return Image.open(io.BytesIO(img_resp.content)).convert("RGB"), motor_ad
            if kota_doldu:
                ardisik_kota_hatasi += 1
                # Anonim ZeroGPU IP kotası dolduysa 6 sunucuda birden bekleyip zaman kaybetme!
                if ardisik_kota_hatasi >= 2:
                    break
        except Exception:
            pass

    # 2. AI Horde (Doğru parametreli FLUX.1-Schnell fp8 & SDXL Juggernaut/AlbedoBase)
    horde_key = gizli_anahtar_al("HORDE_API_KEY") or "0000000000"
    horde_headers = {"apikey": horde_key, "Client-Agent": "ComolokkoAI:5.0:cloud"}
    horde_denemeler = [
        (
            "AI Horde • AlbedoBase/Juggernaut SDXL",
            {
                "prompt": f"{ingilizce_prompt} ### {neg_prompt}",
                "params": {
                    "width": 1024 if oran == "1:1" else (1152 if oran == "16:9" else 768),
                    "height": 1024 if oran == "1:1" else (640 if oran == "16:9" else 1152),
                    "steps": 24,
                    "cfg_scale": 6.5,
                    "karras": True,
                    "sampler_name": "k_dpmpp_2m",
                    "n": 1,
                },
                "models": ["AlbedoBase XL (SDXL)", "Juggernaut XL", "AlbedoBase XL 3.1"],
                "r2": True,
                "nsfw": False,
            },
        ),
        (
            "AI Horde • FLUX.1-Schnell",
            {
                "prompt": ingilizce_prompt,
                "params": {"width": 1024, "height": 1024, "steps": 4, "cfg_scale": 1, "karras": False, "n": 1},
                "models": ["Flux.1-Schnell fp8 (Compact)"],
                "r2": True,
                "nsfw": False,
            },
        ),
    ]
    for motor_ad, h_payload in horde_denemeler:
        try:
            hr = requests.post("https://stablehorde.net/api/v2/generate/async", json=h_payload, headers=horde_headers, timeout=10)
            if hr.status_code == 202 and hr.json().get("id"):
                hid = hr.json()["id"]
                for _ in range(15):
                    time.sleep(2)
                    chk = requests.get(f"https://stablehorde.net/api/v2/generate/check/{hid}", timeout=8).json()
                    if chk.get("done"):
                        st_res = requests.get(f"https://stablehorde.net/api/v2/generate/status/{hid}", timeout=10).json()
                        gens = st_res.get("generations", [])
                        if gens and gens[0].get("img"):
                            img_r = requests.get(gens[0]["img"], timeout=20)
                            if img_r.status_code == 200 and len(img_r.content) > 5000:
                                return Image.open(io.BytesIO(img_r.content)).convert("RGB"), motor_ad
                        break
                    # Anonim kuyruk çok uzunsa 30sn beklemeden geç
                    if chk.get("wait_time", 0) > 45:
                        break
        except Exception:
            pass

    # 3. Hızlı & Anahtarsız Yedek Motor (Pollinations FLUX — canlı HTTP 200)
    encoded = urllib.parse.quote(ingilizce_prompt)
    for pol_model in ("flux", "turbo"):
        url = (
            f"https://image.pollinations.ai/prompt/{encoded}"
            f"?model={pol_model}&width={genislik}&height={yukseklik}&seed={seed % 1000000}&nologo=true&private=true"
        )
        try:
            resp = requests.get(url, timeout=28)
            if resp.status_code == 200 and len(resp.content) > 5000:
                img = Image.open(io.BytesIO(resp.content)).convert("RGB")
                etiket = f"Pollinations {pol_model.upper()} (Hızlı Yedek)"
                return img, etiket
        except Exception:
            pass
    return None, ""


# ==============================================================================
# 2. AMİRAL GEMİSİ YAPAY ZEKA VİDEO ÜRETİM MOTORU (TEXT-TO-VIDEO & IMAGE-TO-VIDEO)
# ==============================================================================
def _gemini_omni_video_uret(
    ingilizce_prompt: str,
    kaynak_gorsel: Image.Image | None = None,
    sure_sn: int = 5,
) -> tuple[bytes | None, str]:
    """Google Gemini Omni 1.2 Flash (Interactions API) ile gerçek 720p + doğal sesli AI video üretir."""
    api_key = gizli_anahtar_al("GEMINI_API_KEY")
    if not api_key or time.time() < _GEMINI_MEDIA_429_UNTIL["video"]:
        return None, ""
    try:
        headers = {
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
            "Api-Revision": "2026-05-20",
        }
        sec = min(max(3, int(sure_sn)), 10)
        prompt_tam = f"Create a vivid, smooth {sec}-second cinematic video with matching natural audio: {ingilizce_prompt}"
        if kaynak_gorsel is not None:
            buf = io.BytesIO()
            kaynak_gorsel.convert("RGB").save(buf, format="PNG")
            b64_img = base64.b64encode(buf.getvalue()).decode("ascii")
            inp_payload = [
                {"type": "text", "text": prompt_tam},
                {"type": "image", "mime_type": "image/png", "data": b64_img},
            ]
        else:
            inp_payload = prompt_tam

        r = requests.post(
            "https://generativelanguage.googleapis.com/v1beta/interactions",
            headers=headers,
            json={
                "model": "gemini-omni-1.2-flash",
                "input": inp_payload,
                "background": True,
            },
            timeout=15,
        )
        if r.status_code == 429:
            _GEMINI_MEDIA_429_UNTIL["video"] = time.time() + 900.0
            return None, ""
        if r.status_code != 200:
            return None, ""
        iid = r.json().get("id")
        if not iid:
            return None, ""
        for _ in range(36):
            time.sleep(3)
            pr = requests.get(
                f"https://generativelanguage.googleapis.com/v1beta/interactions/{iid}",
                headers=headers,
                timeout=20,
            )
            if pr.status_code != 200:
                break
            pd_json = pr.json()
            durum = pd_json.get("status")
            if durum == "completed":
                for step in pd_json.get("steps", []):
                    for c in (step.get("content") or []):
                        if isinstance(c, dict) and c.get("type") == "video" and c.get("data"):
                            raw = base64.b64decode(c["data"])
                            if len(raw) > 20000:
                                return raw, "Google Gemini Omni 1.2 Flash (Sesli AI Video)"
                break
            if durum in ("failed", "cancelled"):
                break
    except Exception:
        pass
    return None, ""


def _veo_video_uret(ingilizce_prompt: str) -> tuple[bytes | None, str]:
    """GEMINI_API_KEY Veo erişimine sahipse Google Veo 2 ile gerçek AI video üretir."""
    api_key = gizli_anahtar_al("GEMINI_API_KEY")
    if not api_key:
        return None, ""
    try:
        g_headers = {"x-goog-api-key": api_key}
        url = "https://generativelanguage.googleapis.com/v1beta/models/veo-2.0-generate-001:predictLongRunning"
        body = {
            "instances": [{"prompt": ingilizce_prompt}],
            "parameters": {"aspectRatio": "16:9", "durationSeconds": 5},
        }
        r = requests.post(url, json=body, headers=g_headers, timeout=20)
        if r.status_code != 200:
            return None, ""
        op_name = r.json().get("name")
        if not op_name or ".." in str(op_name):
            return None, ""
        for _ in range(30):
            time.sleep(3)
            poll = requests.get(f"https://generativelanguage.googleapis.com/v1beta/{op_name}", headers=g_headers, timeout=15)
            if poll.status_code != 200:
                break
            pj = poll.json()
            if pj.get("done"):
                samples = (
                    pj.get("response", {})
                    .get("generateVideoResponse", {})
                    .get("generatedSamples", [])
                )
                if samples:
                    v_uri = samples[0].get("video", {}).get("uri")
                    if v_uri and str(v_uri).startswith("https://"):
                        vr = requests.get(v_uri, headers=g_headers, timeout=45)
                        if vr.status_code == 200 and len(vr.content) > 20000:
                            return vr.content, "Google Veo 2"
                break
    except Exception:
        pass
    return None, ""


def _sinematik_mp4_sentezle(kareler: list[Image.Image], sure_sn: int = 5, fps: int = 24) -> bytes | None:
    """
    Üretilen yüksek kaliteli AI karelerinden akıcı Ken Burns sinematik kamera hareketi
    (yakınlaşma, yumuşak pan ve sahne geçişi/crossfade) ile oynatılabilir H.264 MP4 üretir.
    """
    import imageio.v2 as imageio

    if not kareler:
        return None

    hedef_w, hedef_h = 960, 544  # 16'nın katı (H.264 uyumlu HD 16:9)
    hazir_kareler = []
    for k in kareler:
        rgb = k.convert("RGB")
        # 16:9 oranına ortadan temiz kırp + yüksek çözünürlüğe ölçekle (zoom payı için 1.22x)
        src_w, src_h = rgb.size
        target_ratio = hedef_w / hedef_h
        cur_ratio = src_w / src_h
        if cur_ratio > target_ratio:
            new_w = int(src_h * target_ratio)
            left = (src_w - new_w) // 2
            rgb = rgb.crop((left, 0, left + new_w, src_h))
        else:
            new_h = int(src_w / target_ratio)
            top = (src_h - new_h) // 2
            rgb = rgb.crop((0, top, src_w, top + new_h))
        hazir_kareler.append(rgb.resize((int(hedef_w * 1.22), int(hedef_h * 1.22)), Image.Resampling.LANCZOS))

    toplam_kare = max(48, sure_sn * fps)
    sahne_sayisi = len(hazir_kareler)
    sahne_kare = toplam_kare // sahne_sayisi
    gecis_kare = min(14, sahne_kare // 4) if sahne_sayisi > 1 else 0

    def _kamera_karesi(img_big: Image.Image, t: float, yon: int) -> np.ndarray:
        bw, bh = img_big.size
        # Yumuşak ease-in-out
        e = 0.5 - 0.5 * np.cos(np.pi * t)
        if yon % 2 == 0:
            # Yavaş sinematik zoom-in + hafif sağa pan
            scale = 1.0 - 0.14 * e
            cw, ch = int(bw * scale), int(bh * scale)
            x0 = int((bw - cw) * (0.30 + 0.40 * e))
            y0 = int((bh - ch) * (0.45 + 0.10 * e))
        else:
            # Yavaş sinematik zoom-out + hafif sola pan
            scale = 0.86 + 0.14 * e
            cw, ch = int(bw * scale), int(bh * scale)
            x0 = int((bw - cw) * (0.70 - 0.40 * e))
            y0 = int((bh - ch) * (0.52 - 0.08 * e))
        crop = img_big.crop((x0, y0, x0 + cw, y0 + ch)).resize((hedef_w, hedef_h), Image.Resampling.BILINEAR)
        return np.asarray(crop, dtype=np.uint8)

    video_kareleri = []
    for s_idx, img_big in enumerate(hazir_kareler):
        for f in range(sahne_kare):
            t = f / max(1, sahne_kare - 1)
            frame = _kamera_karesi(img_big, t, s_idx)
            # İki sahne arasında yumuşak crossfade dissolve
            if s_idx > 0 and f < gecis_kare:
                alpha = f / max(1, gecis_kare)
                prev_frame = _kamera_karesi(hazir_kareler[s_idx - 1], 1.0, s_idx - 1)
                frame = (prev_frame.astype(np.float32) * (1.0 - alpha) + frame.astype(np.float32) * alpha).astype(np.uint8)
            video_kareleri.append(frame)

    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tf:
        tmp_path = tf.name
    try:
        writer = imageio.get_writer(tmp_path, fps=fps, codec="libx264", quality=7, macro_block_size=16)
        for fr in video_kareleri:
            writer.append_data(fr)
        writer.close()
        return Path(tmp_path).read_bytes()
    finally:
        try:
            os.remove(tmp_path)
        except Exception:
            pass


def _gradio_filedata(base_url: str, up_path: str) -> dict:
    return {
        "path": up_path,
        "url": f"{base_url}/gradio_api/file={up_path}",
        "orig_name": "frame.png",
        "mime_type": "image/png",
        "meta": {"_type": "gradio.FileData"},
    }


def _mp4_son_kareyi_al(mp4_bytes: bytes) -> tuple[Image.Image | None, float]:
    """Bir MP4 bayt akışının son karesini (PIL.Image) ve toplam süresini (saniye) çıkarır."""
    import imageio.v2 as imageio

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tf:
            tf.write(mp4_bytes)
            tmp_path = tf.name
        reader = imageio.get_reader(tmp_path, "ffmpeg")
        meta = reader.get_meta_data() or {}
        fps = float(meta.get("fps") or 24.0)
        sure = float(meta.get("duration") or 0.0)
        son_kare = None
        kare_say = 0
        for fr in reader:
            son_kare = fr
            kare_say += 1
        reader.close()
        if sure <= 0.0 and kare_say > 0:
            sure = kare_say / max(1.0, fps)
        if son_kare is not None:
            return Image.fromarray(son_kare).convert("RGB"), max(1.0, sure)
    except Exception:
        pass
    finally:
        if tmp_path:
            try:
                os.remove(tmp_path)
            except Exception:
                pass
    return None, 5.0


def _mp4_klipleri_birlestir(klipler: list[bytes], hedef_sure: int | None = None) -> bytes | None:
    """
    Birden fazla AI video klibini ffmpeg ile tek akıcı H.264 MP4 dosyasında birleştirir
    ve istenirse hedef_sure saniyeye tam kırpar (farklı çözünürlük/fps klipleri otomatik eşitler).
    """
    if not klipler:
        return None
    try:
        import imageio_ffmpeg
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return klipler[0]

    tmp_files = []
    out_path = None
    try:
        for k_bytes in klipler:
            tf = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
            tf.write(k_bytes)
            tf.close()
            tmp_files.append(tf.name)

        out_tf = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
        out_path = out_tf.name
        out_tf.close()

        if len(tmp_files) == 1:
            cmd = [ffmpeg_exe, "-y", "-i", tmp_files[0]]
            if hedef_sure and hedef_sure > 0:
                cmd += ["-t", str(int(hedef_sure))]
            cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-c:a", "aac", out_path]
        else:
            cmd = [ffmpeg_exe, "-y"]
            for p in tmp_files:
                cmd += ["-i", p]
            n = len(tmp_files)
            v_scales = "".join(
                f"[{i}:v]scale=768:512:force_original_aspect_ratio=decrease,pad=768:512:(ow-iw)/2:(oh-ih)/2,fps=24,setsar=1[v{i}];"
                for i in range(n)
            )
            v_concat = "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[vout]"
            cmd += [
                "-filter_complex", v_scales + v_concat,
                "-map", "[vout]",
            ]
            if hedef_sure and hedef_sure > 0:
                cmd += ["-t", str(int(hedef_sure))]
            cmd += ["-c:v", "libx264", "-preset", "fast", "-crf", "21", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_path]

        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
        if proc.returncode == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 2000:
            return Path(out_path).read_bytes()
    except Exception:
        pass
    finally:
        for p in tmp_files:
            try:
                os.remove(p)
            except Exception:
                pass
        if out_path:
            try:
                os.remove(out_path)
            except Exception:
                pass
    return klipler[0]


def _tek_klip_video_uret(
    ingilizce_prompt: str,
    kaynak_gorsel: Image.Image | None,
    klip_sure: float,
    hf_headers: dict,
    seed: int,
) -> tuple[bytes | None, str, bool]:
    """Tek bir gerçek AI difüzyon video klibi (3-5 sn) üretir. Dönüş: (mp4_bytes, motor_adi, zerogpu_kota_doldu)."""
    neg_v = "static, frozen, worst quality, inconsistent motion, blurry, jittery, distorted, watermark, text, dark creepy glowing eyes"
    hareket_prompt = f"{ingilizce_prompt}, lively realistic character expressions and smooth cinematic camera motion"
    zerogpu_kota_doldu = False

    # 1. AlexNasa LTX-2 Turbo (En Hızlı Gerçek AI Video — T2V & I2V!)
    try:
        ltx2_base = "https://alexnasa-ltx-2-turbo.hf.space"
        f_obj_2 = None
        gen_mode = "Text-to-Video"
        if kaynak_gorsel is not None:
            up_2 = _gradio_dosya_yukle(ltx2_base, kaynak_gorsel, hf_headers)
            if up_2:
                f_obj_2 = _gradio_filedata(ltx2_base, up_2)
                gen_mode = "Image-to-Video"
        ltx2_data = [
            f_obj_2, None, hareket_prompt, None, gen_mode, False,
            seed % 100000, True, 512, 768, "No LoRA", None,
        ]
        sonuc, kota = _gradio_cagri_yap(ltx2_base, "/generate_video", ltx2_data, hf_headers, timeout_s=115)
        if kota:
            zerogpu_kota_doldu = True
        if sonuc:
            v_url = _gradio_medya_url_bul(sonuc, ltx2_base)
            if v_url:
                vr = requests.get(v_url, headers=hf_headers, timeout=45)
                if vr.status_code == 200 and len(vr.content) > 20000:
                    return vr.content, "LTX-2 Turbo (Gerçek AI Video)", False
    except Exception:
        pass

    # 2. Lightricks LTX-2.3 (Sesli Gerçek AI Video — T2V & I2V + Doğal Ses!)
    if not zerogpu_kota_doldu:
        try:
            ltx23_base = "https://lightricks-ltx-2-3.hf.space"
            f_obj_23 = None
            if kaynak_gorsel is not None:
                up_23 = _gradio_dosya_yukle(ltx23_base, kaynak_gorsel, hf_headers)
                if up_23:
                    f_obj_23 = _gradio_filedata(ltx23_base, up_23)
            ltx23_data = [
                f_obj_23,
                hareket_prompt,
                float(min(max(3.0, klip_sure), 5.0)),
                False,
                seed % 100000,
                True,
                512,
                768,
            ]
            sonuc, kota = _gradio_cagri_yap(ltx23_base, "/generate_video", ltx23_data, hf_headers, timeout_s=120)
            if kota:
                zerogpu_kota_doldu = True
            if sonuc:
                v_url = _gradio_medya_url_bul(sonuc, ltx23_base)
                if v_url:
                    vr = requests.get(v_url, headers=hf_headers, timeout=45)
                    if vr.status_code == 200 and len(vr.content) > 20000:
                        return vr.content, "Lightricks LTX-2.3 (Sesli Gerçek AI Video)", False
        except Exception:
            pass

    # 3. Alibaba Wan 2.2 Fast (14B AOTI — Anahtar kareyi gerçekçi hareketle canlandırır)
    if not zerogpu_kota_doldu:
        hazir_kare = kaynak_gorsel
        if hazir_kare is None:
            hazir_kare, _ = gorsel_uret_gelismis(ingilizce_prompt, 1280, 720, oran="16:9")
        if hazir_kare is not None:
            try:
                wan22_base = "https://zerogpu-aoti-wan2-2-fp8da-aoti-faster.hf.space"
                up_path = _gradio_dosya_yukle(wan22_base, hazir_kare, hf_headers)
                if up_path:
                    f_obj = _gradio_filedata(wan22_base, up_path)
                    wan22_data = [
                        f_obj, hareket_prompt, 6, neg_v,
                        float(min(max(2.5, klip_sure), 5.0)), 1, 1, seed % 100000, True,
                    ]
                    sonuc, kota = _gradio_cagri_yap(wan22_base, "/generate_video", wan22_data, hf_headers, timeout_s=95)
                    if kota:
                        zerogpu_kota_doldu = True
                    if sonuc:
                        v_url = _gradio_medya_url_bul(sonuc, wan22_base)
                        if v_url:
                            vr = requests.get(v_url, headers=hf_headers, timeout=45)
                            if vr.status_code == 200 and len(vr.content) > 20000:
                                etiket = "Wan 2.2 Fast 14B (Gerçek AI Video)" if kaynak_gorsel is not None else "FLUX + Wan 2.2 Fast 14B (Gerçek AI Video)"
                                return vr.content, etiket, False
            except Exception:
                pass

    return None, "", zerogpu_kota_doldu


def video_uret_gelismis(
    ingilizce_prompt: str,
    kaynak_gorsel: Image.Image | None = None,
    sure_sn: int = 5,
) -> tuple[bytes | None, str]:
    """
    2026 Amiral Gemisi Gerçek AI Video Üretim Motoru (6 sn sınırı olmadan — uzun videolarda son-kareden kesintisiz zincirleme!):
      0) Google Gemini Omni 1.2 Flash (ücretli anahtar varsa)
      1) AlexNasa LTX-2 Turbo (Hızlı T2V & I2V Gerçek AI Video)
      2) Lightricks LTX-2.3 (Sesli T2V & I2V Gerçek AI Video)
      3) Alibaba Wan 2.2 Fast 14B (I2V Gerçek AI Video)
      4) 5 sn üzeri isteklerde (8 sn, 10 sn, 15 sn, 30 sn, 60 sn'ye kadar): önceki klibin son karesinden
         Image-to-Video zinciriyle devam edip ffmpeg ile tek kesintisiz MP4 oluşturur!
      5) Garantili HD Sinematik Storyboard MP4 (yalnızca tüm bulut GPU motorları kota/hata verirse)
    Dönüş: (mp4_bytes | None, motor_etiketi: str)
    """
    hedef_sure = max(3, min(int(sure_sn or 5), 60))
    seed = int(time.time() * 1000) % 2147483647

    # 0. Google Gemini Omni 1.2 Flash (ücretli anahtar varsa, 10 sn'ye kadar tek çekimde)
    if hedef_sure <= 10:
        omni_bytes, omni_motor = _gemini_omni_video_uret(ingilizce_prompt, kaynak_gorsel=kaynak_gorsel, sure_sn=hedef_sure)
        if omni_bytes:
            return omni_bytes, omni_motor

    hf_headers = {"Content-Type": "application/json"}
    hf_token = gizli_anahtar_al("HF_TOKEN")
    if hf_token:
        hf_headers["Authorization"] = f"Bearer {hf_token}"

    # 1. Tek klip (<= 5 sn) veya Çoklu Son-Kare Zinciri (> 5 sn, 60 sn'ye kadar limitsiz uzunluk!)
    max_klip = 1 if hedef_sure <= 5 else min(12, max(2, math.ceil(hedef_sure / 4.8)))
    klipler: list[bytes] = []
    motor_adlari: list[str] = []
    toplam_sn = 0.0
    aktif_kare = kaynak_gorsel
    zerogpu_kota_doldu = False

    for k_idx in range(max_klip):
        kalan = max(3.0, float(hedef_sure) - toplam_sn)
        klip_prompt = (
            ingilizce_prompt
            if k_idx == 0
            else f"{ingilizce_prompt}, seamless continuous motion continuing directly from the previous moment, smooth natural camera flow"
        )
        klip_bytes, klip_motor, kota = _tek_klip_video_uret(
            klip_prompt,
            kaynak_gorsel=aktif_kare,
            klip_sure=min(5.0, kalan),
            hf_headers=hf_headers,
            seed=(seed + k_idx * 4099) % 2147483647,
        )
        if kota:
            zerogpu_kota_doldu = True
        if not klip_bytes:
            break

        klipler.append(klip_bytes)
        if klip_motor and klip_motor not in motor_adlari:
            motor_adlari.append(klip_motor)

        son_kare, gercek_sn = _mp4_son_kareyi_al(klip_bytes)
        toplam_sn += gercek_sn
        if toplam_sn >= float(hedef_sure) - 0.35 or son_kare is None:
            break
        aktif_kare = son_kare

    if klipler:
        if len(klipler) == 1:
            final_mp4 = _mp4_klipleri_birlestir(klipler, hedef_sure=hedef_sure) if (toplam_sn > hedef_sure + 0.8) else klipler[0]
            return final_mp4, f"{motor_adlari[0]} • ~{min(hedef_sure, int(round(toplam_sn)))} sn"
        final_mp4 = _mp4_klipleri_birlestir(klipler, hedef_sure=hedef_sure)
        if final_mp4:
            ana_motor = motor_adlari[0].split(" (")[0] if motor_adlari else "AI Video"
            gercek_toplam = min(hedef_sure, int(round(toplam_sn)))
            return final_mp4, f"{ana_motor} (Gerçek AI Video • {gercek_toplam} sn • {len(klipler)} Kesintisiz Klip)"

    # 2. Garantili Çok Sahneli HD Sinematik Storyboard MP4 (Bulut GPU kotası doluysa)
    kareler = []
    hazir_kare_1 = kaynak_gorsel
    hazir_kare_motor = ""
    if hazir_kare_1 is None:
        hazir_kare_1, hazir_kare_motor = gorsel_uret_gelismis(ingilizce_prompt, 1280, 720, oran="16:9")
    if hazir_kare_1 is not None:
        kareler.append(hazir_kare_1)
    if kaynak_gorsel is None and kareler:
        hedef_sahne = min(6, max(3, math.ceil(hedef_sure / 4.0)))
        ek_acilar = [
            f"{ingilizce_prompt}, medium shot from a slightly different camera angle, lively expressive moment, crisp bright lighting",
            f"{ingilizce_prompt}, joyful close-up cinematic shot, sharp focus, vivid natural colors",
            f"{ingilizce_prompt}, sweeping wide establishing shot, golden atmosphere, ultra sharp detail",
            f"{ingilizce_prompt}, dynamic low-angle tracking shot, vivid natural motion",
            f"{ingilizce_prompt}, final atmospheric scenic shot, rich lighting and depth",
        ]
        for aci_p in ek_acilar[: max(0, hedef_sahne - 1)]:
            k_ek, _ = gorsel_uret_gelismis(aci_p, 1280, 720, oran="16:9")
            if k_ek is not None:
                kareler.append(k_ek)

    if kareler:
        mp4_bytes = _sinematik_mp4_sentezle(kareler, sure_sn=hedef_sure, fps=24)
        if mp4_bytes:
            if zerogpu_kota_doldu:
                return mp4_bytes, f"HD Storyboard ({hedef_sure} sn • {len(kareler)} Sahne • Günlük ücretsiz ZeroGPU video kotası dolu)"
            return mp4_bytes, f"HD Storyboard ({hedef_sure} sn • {len(kareler)} Sahne • {hazir_kare_motor or 'AI Kareler'})"

    return None, ""
