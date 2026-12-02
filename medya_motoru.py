import io
import os
import json
import time
import base64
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
        timeout=min(timeout_s, 60),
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


# ==============================================================================
# 1. ÇOK KATMANLI AMİRAL GEMİSİ GÖRSEL ÜRETİM MOTORU
# ==============================================================================
def _gemini_gorsel_uret(ingilizce_prompt: str, oran: str = "1:1") -> tuple[Image.Image | None, str]:
    """GEMINI_API_KEY varsa Google'ın amiral gemisi Gemini Image / Imagen motoruyla görsel üretir."""
    api_key = gizli_anahtar_al("GEMINI_API_KEY")
    if not api_key:
        return None, ""

    # A) Gemini 3.1 Flash Image / 3 Pro Image (Native Multimodal Generation)
    g_headers = {"x-goog-api-key": api_key}
    for model_ad in ["gemini-3.1-flash-image", "gemini-3.1-flash-lite-image", "gemini-3-pro-image"]:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_ad}:generateContent"
            body = {
                "contents": [{"parts": [{"text": f"Generate a high-resolution photorealistic image ({oran} aspect ratio): {ingilizce_prompt}"}]}],
                "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]},
            }
            r = requests.post(url, json=body, headers=g_headers, timeout=45)
            if r.status_code == 200:
                cands = r.json().get("candidates", [])
                for c in cands:
                    for p in c.get("content", {}).get("parts", []):
                        inline = p.get("inlineData") or p.get("inline_data")
                        if inline and inline.get("data"):
                            raw = base64.b64decode(inline["data"])
                            return Image.open(io.BytesIO(raw)).convert("RGB"), f"Google {model_ad}"
        except Exception:
            pass

    # B) Imagen 3 (REST predict)
    try:
        url = "https://generativelanguage.googleapis.com/v1beta/models/imagen-3.0-generate-002:predict"
        body = {
            "instances": [{"prompt": ingilizce_prompt}],
            "parameters": {"sampleCount": 1, "aspectRatio": oran},
        }
        r = requests.post(url, json=body, headers=g_headers, timeout=45)
        if r.status_code == 200:
            preds = r.json().get("predictions", [])
            if preds and preds[0].get("bytesBase64Encoded"):
                raw = base64.b64decode(preds[0]["bytesBase64Encoded"])
                return Image.open(io.BytesIO(raw)).convert("RGB"), "Google Imagen 3"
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
            "Z-Image-Turbo (Alibaba)",
            "https://tongyi-mai-z-image-turbo.hf.space",
            "/generate",
            lambda s: [ingilizce_prompt, z_res_str, s, 8, 3.0, True, []],
        ),
        (
            "Qwen-Image-2512",
            "https://qwen-qwen-image-2512.hf.space",
            "/infer",
            lambda s: [ingilizce_prompt, s, True, oran, 4.0, 32, True],
        ),
        (
            "Z-Image-Turbo (Mirror)",
            "https://mrfakename-z-image-turbo.hf.space",
            "/generate_image",
            lambda s: [ingilizce_prompt, yukseklik, genislik, 9, s, True],
        ),
        (
            "FLUX.1-Krea-dev",
            "https://black-forest-labs-flux-1-krea-dev.hf.space",
            "/infer",
            lambda s: [ingilizce_prompt, s, True, genislik, yukseklik, 4.5, 24],
        ),
        (
            "FLUX.1-Schnell",
            "https://black-forest-labs-flux-1-schnell.hf.space",
            "/infer",
            lambda s: [ingilizce_prompt, s, True, genislik, yukseklik, 4],
        ),
        (
            "SD 3.5 Large Turbo",
            "https://stabilityai-stable-diffusion-3-5-large-turbo.hf.space",
            "/infer",
            lambda s: [ingilizce_prompt, neg_prompt, s, True, genislik, yukseklik, 0.0, 4],
        ),
    ]

    ardisik_kota_hatasi = 0
    for idx_s, (motor_ad, base_url, ep, payload_fn) in enumerate(hf_havuz):
        try:
            each_seed = (seed + idx_s * 7919) % 2147483647
            sonuc, kota_doldu = _gradio_cagri_yap(base_url, ep, payload_fn(each_seed), hf_headers, timeout_s=40)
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

    # 3. Son Yedek Motor (Pollinations FLUX)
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
                w, h = img.size
                if h >= 512:
                    img = img.crop((0, 0, w, h - 44)).resize((w, h), Image.Resampling.LANCZOS)
                anahtar_var = bool(hf_token or gizli_anahtar_al("GEMINI_API_KEY"))
                etiket = (
                    f"Pollinations {pol_model.upper()} (GPU kotası nedeniyle yedek)"
                    if anahtar_var
                    else f"Pollinations {pol_model.upper()} (Yedek Motor)"
                )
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
    if not api_key:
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
            timeout=25,
        )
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


def video_uret_gelismis(
    ingilizce_prompt: str,
    kaynak_gorsel: Image.Image | None = None,
    sure_sn: int = 4,
) -> tuple[bytes | None, str]:
    """
    2026 Amiral Gemisi Gerçek AI Video Üretim Motoru:
      0) Google Gemini Omni 1.2 Flash (Sesli 720p Gerçek AI Video) & Veo 2
      1) Lightricks LTX-2.3 (Text-to-Video & Image-to-Video + Sesli AI Video)
      2) AlexNasa LTX-2 Turbo (Ultra Hızlı Gerçek AI Video)
      3) Alibaba Wan 2.2 Fast 14B (zerogpu-aoti + r3gm ayna sunucu — 16:9 anahtar kareden canlandırma)
      4) Lightricks LTX-Video-Distilled & MultimodalArt Wan 2.1 Fast
      5) Garantili 3 Sahneli HD Sinematik Storyboard MP4 (Bulut GPU kotası doluysa)
    Dönüş: (mp4_bytes | None, motor_etiketi: str)
    """
    seed = int(time.time() * 1000) % 2147483647
    neg_v = "static, frozen, worst quality, inconsistent motion, blurry, jittery, distorted, watermark, text, dark creepy glowing eyes"

    # 0. Google Gemini Omni 1.2 Flash (T2V & I2V + Doğal Ses) & Veo 2
    omni_bytes, omni_motor = _gemini_omni_video_uret(ingilizce_prompt, kaynak_gorsel=kaynak_gorsel, sure_sn=sure_sn)
    if omni_bytes:
        return omni_bytes, omni_motor
    if kaynak_gorsel is None:
        veo_bytes, veo_motor = _veo_video_uret(ingilizce_prompt)
        if veo_bytes:
            return veo_bytes, veo_motor

    hf_headers = {"Content-Type": "application/json"}
    hf_token = gizli_anahtar_al("HF_TOKEN")
    if hf_token:
        hf_headers["Authorization"] = f"Bearer {hf_token}"

    zerogpu_kota_doldu = False
    hareket_prompt = f"{ingilizce_prompt}, lively realistic character expressions and smooth cinematic camera motion"

    # 1. Lightricks LTX-2.3 (2026 Amiral Gemisi — Doğrudan T2V veya I2V + Ses!)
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
            float(min(max(3.0, sure_sn), 5.0)),
            False,
            seed % 100000,
            True,
            512,
            768,
        ]
        sonuc, kota = _gradio_cagri_yap(ltx23_base, "/generate_video", ltx23_data, hf_headers, timeout_s=95)
        if kota:
            zerogpu_kota_doldu = True
        if sonuc:
            v_url = _gradio_medya_url_bul(sonuc, ltx23_base)
            if v_url:
                vr = requests.get(v_url, headers=hf_headers, timeout=45)
                if vr.status_code == 200 and len(vr.content) > 20000:
                    return vr.content, "Lightricks LTX-2.3 (Gerçek AI Video)"
    except Exception:
        pass

    # 2. AlexNasa LTX-2 Turbo (Hızlı T2V & I2V — ZeroGPU kotası dolmadıysa)
    if not zerogpu_kota_doldu:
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
            sonuc, kota = _gradio_cagri_yap(ltx2_base, "/generate_video", ltx2_data, hf_headers, timeout_s=85)
            if kota:
                zerogpu_kota_doldu = True
            if sonuc:
                v_url = _gradio_medya_url_bul(sonuc, ltx2_base)
                if v_url:
                    vr = requests.get(v_url, headers=hf_headers, timeout=45)
                    if vr.status_code == 200 and len(vr.content) > 20000:
                        return vr.content, "LTX-2 Turbo (Gerçek AI Video)"
        except Exception:
            pass

    # 3. Metinden video isteniyorsa %100 sahneye sadık 16:9 anahtar kareyi çiz
    hazir_kare_1 = kaynak_gorsel
    hazir_kare_motor = ""
    if hazir_kare_1 is None:
        hazir_kare_1, hazir_kare_motor = gorsel_uret_gelismis(ingilizce_prompt, 1280, 720, oran="16:9")

    # 4. Alibaba Wan 2.2 Fast (14B AOTI — Anahtar kareyi gerçekçi hareketle canlandırır)
    if hazir_kare_1 is not None and not zerogpu_kota_doldu:
        try:
            wan22_base = "https://zerogpu-aoti-wan2-2-fp8da-aoti-faster.hf.space"
            up_path = _gradio_dosya_yukle(wan22_base, hazir_kare_1, hf_headers)
            if up_path:
                f_obj = _gradio_filedata(wan22_base, up_path)
                wan22_data = [
                    f_obj, hareket_prompt, 6, neg_v,
                    float(min(max(2.5, sure_sn), 5.0)), 1, 1, seed % 100000, True,
                ]
                sonuc, kota = _gradio_cagri_yap(wan22_base, "/generate_video", wan22_data, hf_headers, timeout_s=95)
                if kota:
                    zerogpu_kota_doldu = True
                if sonuc:
                    v_url = _gradio_medya_url_bul(sonuc, wan22_base)
                    if v_url:
                        vr = requests.get(v_url, headers=hf_headers, timeout=45)
                        if vr.status_code == 200 and len(vr.content) > 20000:
                            etiket = "Wan 2.2 Fast 14B (Gerçek AI Video)" if kaynak_gorsel is not None else "Z-Image + Wan 2.2 Fast 14B (Gerçek AI Video)"
                            return vr.content, etiket
        except Exception:
            pass

    # 5. Lightricks LTX-Video-Distilled Image-to-Video
    if hazir_kare_1 is not None and not zerogpu_kota_doldu:
        try:
            ltx_base = "https://lightricks-ltx-video-distilled.hf.space"
            up_path = _gradio_dosya_yukle(ltx_base, hazir_kare_1, hf_headers)
            if up_path:
                f_obj = _gradio_filedata(ltx_base, up_path)
                data = [
                    hareket_prompt, neg_v, f_obj, None,
                    512, 704, "image-to-video", min(max(2, sure_sn), 5), 9, seed % 100000, True, 3, True
                ]
                sonuc, kota = _gradio_cagri_yap(ltx_base, "/image_to_video", data, hf_headers, timeout_s=75)
                if kota:
                    zerogpu_kota_doldu = True
                if sonuc:
                    v_url = _gradio_medya_url_bul(sonuc, ltx_base)
                    if v_url:
                        vr = requests.get(v_url, headers=hf_headers, timeout=45)
                        if vr.status_code == 200 and len(vr.content) > 20000:
                            return vr.content, "LTX-Video I2V (Gerçek AI Video)"
        except Exception:
            pass

    # 6. MultimodalArt Wan 2.1 Fast
    if hazir_kare_1 is not None and not zerogpu_kota_doldu:
        try:
            wan_base = "https://multimodalart-wan2-1-fast.hf.space"
            up_path = _gradio_dosya_yukle(wan_base, hazir_kare_1, hf_headers)
            if up_path:
                f_obj = _gradio_filedata(wan_base, up_path)
                wan_data = [
                    f_obj, hareket_prompt, 512, 896, neg_v, min(max(2, sure_sn), 4), 1.0, 4, seed % 100000, True
                ]
                sonuc, kota = _gradio_cagri_yap(wan_base, "/generate_video", wan_data, hf_headers, timeout_s=85)
                if sonuc:
                    v_url = _gradio_medya_url_bul(sonuc, wan_base)
                    if v_url:
                        vr = requests.get(v_url, headers=hf_headers, timeout=45)
                        if vr.status_code == 200 and len(vr.content) > 20000:
                            return vr.content, "Wan 2.1 Fast (Gerçek AI Video)"
        except Exception:
            pass

    # 7. Garantili 3 Sahneli HD Sinematik Storyboard MP4 (Bulut GPU kotası doluysa bile akıcı çok-açılı MP4!)
    kareler = []
    if hazir_kare_1 is not None:
        kareler.append(hazir_kare_1)
    if kaynak_gorsel is None and kareler:
        ek_acilar = [
            f"{ingilizce_prompt}, medium shot from a slightly different camera angle, lively expressive moment, crisp bright lighting",
            f"{ingilizce_prompt}, joyful close-up cinematic shot, sharp focus, vivid natural colors",
        ]
        for aci_p in ek_acilar:
            k_ek, _ = gorsel_uret_gelismis(aci_p, 1280, 720, oran="16:9")
            if k_ek is not None:
                kareler.append(k_ek)

    if kareler:
        mp4_bytes = _sinematik_mp4_sentezle(kareler, sure_sn=max(5, sure_sn), fps=24)
        if mp4_bytes:
            if zerogpu_kota_doldu:
                return mp4_bytes, f"HD Storyboard ({len(kareler)} Sahne • Günlük ücretsiz ZeroGPU video kotası dolu)"
            return mp4_bytes, f"HD Storyboard ({len(kareler)} Sahne • {hazir_kare_motor or 'AI Kareler'})"

    return None, ""
