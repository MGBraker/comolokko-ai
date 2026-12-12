import io
import os
import re
import time
import html
import json
import uuid
import wave
import base64
import socket
import ipaddress
import urllib.parse
from datetime import datetime
from pathlib import Path
import requests
from PIL import Image
from medya_motoru import gizli_anahtar_al
from bulut_db import bulut_oku, bulut_yaz
from dil_destegi import dil_bilgisi

MAX_WEB_INDIRME_BAYT = 8 * 1024 * 1024  # 8 MB OOM/DoS üst sınırı
_HATA_SON_GONDERIM: dict[str, float] = {}


def _guvenli_dis_url_mi(url: str) -> bool:
    """
    SSRF Kalkanı: Yalnızca genel internete açık http/https adreslerine izin verir.
    localhost, 127.0.0.1, 169.254.169.254 (bulut metadata), 10.x / 192.168.x / 172.16.x ve IPv6 yerel ağları engeller.
    """
    try:
        parsed = urllib.parse.urlparse(str(url or "").strip())
        if parsed.scheme not in ("http", "https"):
            return False
        host = (parsed.hostname or "").strip().lower()
        if not host or host in ("localhost", "localhost.localdomain", "metadata.google.internal", "metadata"):
            return False
        if host.endswith((".local", ".internal", ".localhost")):
            return False
        # Doğrudan IP veya DNS çözümlemesi — dönen TÜM IP adresleri genel (is_global) olmak zorunda!
        try:
            ip_obj = ipaddress.ip_address(host)
            return ip_obj.is_global and not (ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved or ip_obj.is_multicast or ip_obj.is_unspecified)
        except ValueError:
            pass
        bilgiler = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
        if not bilgiler:
            return False
        for _, _, _, _, sockaddr in bilgiler:
            ip_obj = ipaddress.ip_address(sockaddr[0])
            if not ip_obj.is_global or ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved or ip_obj.is_multicast or ip_obj.is_unspecified:
                return False
        return True
    except Exception:
        return False


def _canvas_html_guvenli_temizle(kod: str) -> str:
    """
    Canvas önizleme HTML'inin yalnızca üst Streamlit penceresine (window.parent / window.top / top.location)
    veya çerezlere erişmesini engeller. CSS `top:`, `margin-top:`, `style.top` ve `rect.top` ASLA bozulmaz!
    """
    temiz = re.sub(
        r"\b(?:window|self|globalThis)\s*\.\s*(?:parent|top)\b",
        "window",
        kod,
        flags=re.IGNORECASE,
    )
    temiz = re.sub(
        r"(?<![.\-\w])(?:parent|top)\s*\.\s*(?:document|window|location|localStorage|sessionStorage|postMessage)\b",
        "window.undefined_blocked",
        temiz,
        flags=re.IGNORECASE,
    )
    temiz = re.sub(r"\bdocument\s*\.\s*cookie\b", "''", temiz, flags=re.IGNORECASE)
    return temiz


# ==============================================================================
# 1. CANLI UYGULAMA & OYUN ÖNİZLEME (CLAUDE ARTIFACTS / CANVAS)
# ==============================================================================
def canli_html_bloklarini_bul(metin: str) -> list[str]:
    """Asistan yanıtındaki çalışabilir HTML/CSS/JS bloklarını çıkarır ve üst pencere erişiminden arındırır."""
    if not metin:
        return []
    gecerli = []
    # 1. Standart ```html ... ``` veya HTML içeren herhangi bir ``` ... ``` bloğu
    for lang, icerik in re.findall(r"```([a-zA-Z0-9_-]*)\s*\n(.*?)```", metin, flags=re.DOTALL):
        temiz = icerik.strip()
        if len(temiz) < 80:
            continue
        low = temiz.lower()
        if lang.lower() in ("html", "htm") or "<!doctype html" in low or ("<html" in low and "</html>" in low):
            if any(tag in low for tag in ["<html", "<body", "<canvas", "<script", "<style", "<div", "<svg"]):
                gecerli.append(_canvas_html_guvenli_temizle(temiz))
    # 2. Kod çiti olmadan doğrudan <!DOCTYPE html> ... </html> yazıldıysa
    if not gecerli:
        for m in re.findall(r"(<!DOCTYPE\s+html[\s\S]*?</html>)", metin, flags=re.IGNORECASE):
            if len(m.strip()) >= 80:
                gecerli.append(_canvas_html_guvenli_temizle(m.strip()))
    return gecerli


def html_kod_bloklarini_metinden_gizle(metin: str) -> str:
    """
    Canlı Canvas HTML bloğu içeren yanıtlarda dev HTML kod duvarını sohbet balonundan gizler;
    yalnızca yapay zekanın kısa açıklamasını bırakır (kod Canvas içindeki 'Kodu Gör' ve 'HTML İndir'de saklıdır).
    """
    if not metin or not canli_html_bloklarini_bul(metin):
        return metin
    temiz = re.sub(
        r"```(?:html|htm)?\s*\n[\s\S]*?(?:<!doctype\s+html|<html|<canvas)[\s\S]*?```",
        "",
        metin,
        flags=re.IGNORECASE,
    )
    temiz = re.sub(r"<!DOCTYPE\s+html[\s\S]*?</html>", "", temiz, flags=re.IGNORECASE)
    temiz = re.sub(r"\n{3,}", "\n\n", temiz).strip()
    if len(temiz) < 4:
        return "⚡ **Canlı Canvas hazır!** Aşağıdaki pencereden doğrudan kullanabilir veya oynayabilirsin."
    return temiz


# ==============================================================================
# 2. YOUTUBE VİDEO & WEB LİNK ÖZETLEYİCİ
# ==============================================================================
def _youtube_video_id_bul(url: str) -> str | None:
    desenler = [
        r"(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/shorts/|youtube\.com/embed/)([A-Za-z0-9_-]{11})",
    ]
    for d in desenler:
        m = re.search(d, url)
        if m:
            return m.group(1)
    return None


def _zaman_bicimle(sn: float) -> str:
    sn_int = max(0, int(sn))
    dk, s = divmod(sn_int, 60)
    saat, dk = divmod(dk, 60)
    return f"{saat:02d}:{dk:02d}:{s:02d}" if saat > 0 else f"{dk:02d}:{s:02d}"


def youtube_transkript_cek(video_id: str) -> dict:
    """YouTube videosunun başlığını ve zaman damgalı altyazısını çeker."""
    baslik = ""
    try:
        oembed = requests.get(
            f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={video_id}&format=json",
            timeout=6,
        )
        if oembed.status_code == 200:
            baslik = oembed.json().get("title", "")
    except Exception:
        pass

    satirlar = []
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        api = YouTubeTranscriptApi()
        if hasattr(api, "fetch"):
            try:
                transcript = api.fetch(video_id, languages=["tr", "en"])
            except Exception:
                t_list = api.list(video_id)
                ilk = next(iter(t_list), None)
                transcript = ilk.fetch() if ilk else []
            for item in transcript:
                z = _zaman_bicimle(getattr(item, "start", 0))
                t = getattr(item, "text", "").strip()
                if t:
                    satirlar.append(f"[{z}] {t}")
        elif hasattr(YouTubeTranscriptApi, "get_transcript"):
            raw_list = YouTubeTranscriptApi.get_transcript(video_id, languages=["tr", "en"])
            for item in raw_list:
                z = _zaman_bicimle(item.get("start", 0))
                t = item.get("text", "").strip()
                if t:
                    satirlar.append(f"[{z}] {t}")
    except Exception:
        pass

    # Yedek: Video sayfasından meta açıklama & başlık çek
    aciklama = ""
    if not satirlar:
        try:
            r = requests.get(
                f"https://www.youtube.com/watch?v={video_id}",
                headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8"},
                timeout=8,
            )
            if r.status_code == 200:
                m_desc = re.search(r'"shortDescription":"(.*?)"', r.text)
                if m_desc:
                    aciklama = m_desc.group(1).encode("utf-8").decode("unicode_escape", errors="ignore")[:2500]
                if not baslik:
                    m_t = re.search(r"<title>(.*?)</title>", r.text, flags=re.IGNORECASE | re.DOTALL)
                    if m_t:
                        baslik = html.unescape(m_t.group(1)).replace("- YouTube", "").strip()
        except Exception:
            pass

    metin = "\n".join(satirlar)[:11000] if satirlar else aciklama
    return {"video_id": video_id, "baslik": baslik or f"YouTube ({video_id})", "icerik": metin, "transkript_var": bool(satirlar)}


def gemini_youtube_video_analiz(youtube_url: str, kullanici_sorusu: str = "") -> str | None:
    """
    Google Gemini'nin yerleşik çok-modlu video anlama motoruyla (file_data.file_uri)
    herhangi bir YouTube videosunu ALTYAZISI OLMASA BİLE doğrudan izleyip (görüntü + ses) Türkçe anlatır!
    """
    api_key = gizli_anahtar_al("GEMINI_API_KEY")
    if not api_key:
        return None
    soru_metni = kullanici_sorusu.strip() or "Bu YouTube videosunu detaylı, akıcı ve anlaşılır Türkçe maddeler halinde anlat ve özetle."
    istem = (
        "Sen Comolokko AI'sın. Verilen YouTube videosunu hem görüntüsü hem sesiyle analiz ederek "
        "kusursuz, akıcı ve maddeli Türkçe ile açıkla (önemli anları mümkünse [dk:sn] şeklinde belirt).\n\n"
        f"Kullanıcının isteği: {soru_metni}"
    )
    g_headers = {"x-goog-api-key": api_key}
    for g_model in [
        "gemini-3.1-flash-lite",
        "gemini-3.5-flash-lite",
        "gemini-3-flash-preview",
        "gemini-3.8-flash",
        "gemini-flash-latest",
    ]:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{g_model}:generateContent"
            body = {
                "contents": [{
                    "parts": [
                        {"file_data": {"file_uri": youtube_url}},
                        {"text": istem},
                    ]
                }],
                "generationConfig": {"temperature": 0.35, "maxOutputTokens": 8192},
            }
            r = requests.post(url, json=body, headers=g_headers, timeout=65)
            if r.status_code == 200:
                parts = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                metin = "\n".join(p.get("text", "") for p in parts if p.get("text")).strip()
                if metin:
                    return metin
        except Exception:
            pass
    return None


def web_sayfasi_metin_cek(url: str) -> dict:
    """SSRF ve bellek taşması korumalı web makalesi / .pdf link okuyucu (yalnızca genel internete açık URL'ler, maks 8 MB)."""
    try:
        mevcut_url = str(url or "").strip()
        r = None
        for _ in range(4):
            if not _guvenli_dis_url_mi(mevcut_url):
                return {"url": url, "baslik": url, "icerik": ""}
            r = requests.get(
                mevcut_url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ComolokkoAI/6.0"},
                timeout=12,
                allow_redirects=False,
                stream=True,
            )
            if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("Location"):
                yeni_hedef = urllib.parse.urljoin(mevcut_url, r.headers["Location"])
                r.close()
                mevcut_url = yeni_hedef
                continue
            break
        if r is None or r.status_code != 200:
            if r is not None:
                r.close()
            return {"url": url, "baslik": url, "icerik": ""}

        # Akıştan maksimum 8 MB oku (dev dosya / OOM DoS koruması)
        tampon = bytearray()
        try:
            for parca in r.iter_content(chunk_size=65536):
                if not parca:
                    continue
                tampon.extend(parca)
                if len(tampon) > MAX_WEB_INDIRME_BAYT:
                    break
        finally:
            ct = (r.headers.get("content-type") or "").lower()
            r.close()
        ham_bayt = bytes(tampon)

        if "application/pdf" in ct or mevcut_url.lower().split("?")[0].endswith(".pdf"):
            try:
                import pypdf
                rd = pypdf.PdfReader(io.BytesIO(ham_bayt))
                sayfalar = [p.extract_text() or "" for p in rd.pages[:50]]
                pdf_txt = "\n".join(sayfalar).strip()
                return {"url": mevcut_url, "baslik": f"PDF Belgesi ({len(rd.pages)} sayfa)", "icerik": pdf_txt[:32000]}
            except Exception:
                return {"url": mevcut_url, "baslik": mevcut_url, "icerik": ""}
        ham = ham_bayt.decode("utf-8", errors="replace")
        m_t = re.search(r"<title[^>]*>(.*?)</title>", ham, flags=re.IGNORECASE | re.DOTALL)
        baslik = html.unescape(m_t.group(1)).strip() if m_t else mevcut_url
        temiz = re.sub(r"<(script|style|noscript|nav|footer|header|svg)[^>]*>.*?</\1>", " ", ham, flags=re.IGNORECASE | re.DOTALL)
        temiz = re.sub(r"<[^>]+>", " ", temiz)
        temiz = html.unescape(re.sub(r"\s+", " ", temiz)).strip()
        return {"url": mevcut_url, "baslik": baslik[:120], "icerik": temiz[:18000]}
    except Exception:
        return {"url": url, "baslik": url, "icerik": ""}


def youtube_linki_bul(metin: str) -> str | None:
    """Metindeki ilk geçerli YouTube linkini temiz watch URL olarak döndürür."""
    for url in re.findall(r"https?://[^\s<>\"'\)\]]+", metin or ""):
        vid = _youtube_video_id_bul(url)
        if vid:
            return f"https://www.youtube.com/watch?v={vid}"
    return None


def youtube_ve_link_baglami_cek(metin: str) -> tuple[str, list[str]]:
    """Kullanıcı mesajındaki YouTube veya web linklerini algılayıp tam bağlam metni döndürür."""
    urller = re.findall(r"https?://[^\s<>\"'\)\]]+", metin)
    if not urller:
        return "", []
    parcalar = []
    bilgiler = []
    for url in urller[:2]:
        vid = _youtube_video_id_bul(url)
        if vid:
            yt = youtube_transkript_cek(vid)
            if yt["icerik"]:
                tur = "Zaman Damgalı Altyazı" if yt["transkript_var"] else "Video Açıklaması"
                bilgiler.append(f"YouTube: {yt['baslik']} ({tur})")
                parcalar.append(
                    f"[YOUTUBE VİDEO İÇERİĞİ — Başlık: {yt['baslik']} ({url})]:\n{yt['icerik']}\n"
                    "(Lütfen bu videoyu anlaşılır Türkçe maddeler halinde özetle, varsa önemli zaman damgalarını [dk:sn] şeklinde belirt.)"
                )
        else:
            if any(x in url.lower() for x in ["localhost", "127.0.0.1"]):
                continue
            sayfa = web_sayfasi_metin_cek(url)
            if len(sayfa["icerik"]) > 120:
                bilgiler.append(f"Web Sayfası: {sayfa['baslik'][:50]}")
                parcalar.append(
                    f"[WEB SAYFASI İÇERİĞİ — Başlık: {sayfa['baslik']} ({url})]:\n{sayfa['icerik']}"
                )
    return "\n\n".join(parcalar), bilgiler


# ==============================================================================
# 3. GERÇEK DOĞAL TÜRKÇE SES (GEMINI 3.8 FLASH TTS — SAF VERBATIM OKUMA)
# ==============================================================================
def _pcm_to_wav_bytes(raw_bytes: bytes, mime: str = "") -> bytes:
    """Ham PCM verisini WAV başlığıyla sarmalar; zaten WAV ise olduğu gibi döndürür."""
    if raw_bytes[:4] == b"RIFF" or "wav" in (mime or "").lower():
        return raw_bytes
    rate_m = re.search(r"rate=(\d+)", mime or "", flags=re.IGNORECASE)
    sample_rate = int(rate_m.group(1)) if rate_m else 24000
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(raw_bytes)
    return buf.getvalue()


def gemini_dogal_ses_uret(metin: str, ses_adi: str = "Aoede", dil: str = "tr") -> bytes | None:
    """
    Google Gemini 3.8 Flash TTS (ve Lite TTS) ile SADECE verilen metni (başına/sonuna
    hiçbir talimat veya ek söz eklemeden, birebir verbatim) doğal insan sesinde WAV üretir.
    Dönüş: WAV bytes | None
    """
    api_key = gizli_anahtar_al("GEMINI_API_KEY")
    if not api_key:
        return None
    temiz = re.sub(r"```.*?```", " ", str(metin or ""), flags=re.DOTALL)
    temiz = re.sub(r"https?://\S+", " ", temiz)
    temiz = re.sub(r"\[\d+\]", "", temiz)
    temiz = re.sub(r"[#*`_~>]", "", temiz)
    temiz = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", temiz)
    temiz = re.sub(r"\s+", " ", temiz).strip()[:1500]
    if len(temiz) < 2:
        return None

    # 1) Resmi Gemini 3.8 TTS Interactions API:
    #    Metin input içinde SAF verbatim gider, konuşma tonu ayrı speech_metadata annotation'da tutulur!
    #    Böylece model asla talimatı sesli okumaz veya başına "Tabii, işte metin" eklemez.
    inter_headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
    for tts_mdl in ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"):
        try:
            inter_body = {
                "model": tts_mdl,
                "input": [{
                    "type": "user_input",
                    "content": [{
                        "type": "text",
                        "text": temiz,
                        "annotations": [{
                            "type": "speech_metadata",
                            "style": "natural, clear, warm, fluent",
                        }],
                    }],
                }],
                "response_format": {"type": "audio"},
                "generation_config": {
                    "speech_config": [{"voice": ses_adi}],
                },
            }
            r = requests.post(
                "https://generativelanguage.googleapis.com/v1beta/interactions",
                json=inter_body,
                headers=inter_headers,
                timeout=30,
            )
            if r.status_code == 200:
                j = r.json()
                # steps[].content[] veya outputs[] içinden son audio bloğunu al
                bloklar = []
                for stp in (j.get("steps") or []):
                    if isinstance(stp, dict) and stp.get("type") == "model_output":
                        for c in (stp.get("content") or []):
                            if isinstance(c, dict) and c.get("type") == "audio" and c.get("data"):
                                bloklar.append(c)
                for out_c in (j.get("outputs") or []):
                    if isinstance(out_c, dict) and out_c.get("type") == "audio" and out_c.get("data"):
                        bloklar.append(out_c)
                if bloklar:
                    son_ses = bloklar[-1]
                    raw_b = base64.b64decode(son_ses["data"])
                    return _pcm_to_wav_bytes(raw_b, str(son_ses.get("mime_type") or son_ses.get("mimeType") or ""))
        except Exception:
            pass

    # 2) Yedek generateContent yolu: Metnin başına KESİNLİKLE hiçbir talimat ekleme —
    #    sadece saf metni gönder ki model sadece mesajı birebir okusun!
    gc_body = {
        "contents": [{"parts": [{"text": temiz}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": ses_adi}}},
        },
    }
    for tts_mdl in ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview"):
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{tts_mdl}:generateContent"
            r = requests.post(url, json=gc_body, headers={"x-goog-api-key": api_key}, timeout=25)
            if r.status_code == 200:
                parts = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                for p in parts:
                    inl = p.get("inlineData") or p.get("inline_data")
                    if inl and inl.get("data"):
                        raw_pcm = base64.b64decode(inl["data"])
                        mime = str(inl.get("mimeType") or "").lower()
                        return _pcm_to_wav_bytes(raw_pcm, mime)
        except Exception:
            pass
    return None


# ==============================================================================
# 4. SINAV HAFTASI KATİLİ: DERS PDF -> OTOMATİK ÖZET, FLASHCARD & QUIZ
# ==============================================================================
def sinav_paketi_uret(ders_metni: str, soru_sayisi: int = 8, kart_sayisi: int = 8, llm_fn=None, sinav_turu: str = "Genel Ders") -> dict | None:
    """Ders notu/PDF veya doğrudan konu adından YKS/KPSS/Üniversite tarzı özet, flashcard ve quiz üretir."""
    if not ders_metni or not ders_metni.strip() or llm_fn is None:
        return None
    kisaltilmis = ders_metni.strip()[:16000]
    konu_modu = len(kisaltilmis) < 180
    tarz_talimat = (
        f"Hedef sınav formatı: **{sinav_turu}** (YKS/KPSS/YDS ise ÖSYM tarzı çeldiricili, net ve öğretici sorular hazırla). "
        + ("Kullanıcı kısa bir konu başlığı verdi — bu konunun müfredatına hakim bir uzman olarak kapsamlı 1 dakikalık özet, flashcardlar ve özgün deneme soruları üret." if konu_modu else "Verilen ders notlarına sadık kalarak sınav odaklı özet, flashcardlar ve çoktan seçmeli sorular üret.")
    )
    sistem = (
        "Sen uzman bir Türk sınav koçusun (YKS, KPSS, LGS, Üniversite). "
        + tarz_talimat
        + " YALNIZCA geçerli bir JSON nesnesi üret (başına/sonuna ```json veya açıklama koyma). Tam şema:\n"
        "{\n"
        '  "baslik": "Ders / Konu Başlığı",\n'
        '  "ozet_maddeler": ["Önemli madde 1", "Önemli madde 2", "... (6-8 madde)"],\n'
        '  "flashcardlar": [{"on": "Kavram / Soru", "arka": "Net, akılda kalıcı Türkçe cevap"}],\n'
        '  "sorular": [{"soru": "Sınav sorusu", "secenekler": ["A) ...", "B) ...", "C) ...", "D) ..."], "dogru_index": 0, "aciklama": "Doğru cevabın detaylı ama anlaşılır Türkçe çözümü"}]\n'
        "}\n"
        f"Tam olarak {kart_sayisi} flashcard ve {soru_sayisi} kaliteli sınav sorusu üret. Tüm metinler kusursuz Türkçe olsun."
    )
    mesajlar = [
        {"role": "system", "content": sistem},
        {"role": "user", "content": f"KONU / DERS NOTLARI:\n{kisaltilmis}"},
    ]
    try:
        ham = llm_fn(mesajlar, stream=False, max_tokens=3200)
        ham = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(ham).strip(), flags=re.IGNORECASE)
        ilk = ham.find("{")
        son = ham.rfind("}")
        if ilk != -1 and son != -1:
            veri = json.loads(ham[ilk : son + 1])
            if isinstance(veri, dict) and veri.get("sorular"):
                return veri
    except Exception:
        pass
    return None


# ==============================================================================
# 5. FOTOĞRAF DÖNÜŞTÜRÜCÜ (VISION -> STİL / ARKA PLAN DÖNÜŞÜMÜ)
# ==============================================================================
def fotograf_donustur_promptu_uret(pil_img: Image.Image, donusum_istegi: str, stil: str, llm_fn=None) -> str:
    """Yüklenen fotoğrafı Gemini Vision ile analiz edip istenen stile/arka plana dönüştüren İngilizce prompt üretir."""
    opt = pil_img.copy().convert("RGB")
    opt.thumbnail((1024, 1024))
    buf = io.BytesIO()
    opt.save(buf, format="JPEG", quality=85)
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")

    mesajlar = [
        {
            "role": "system",
            "content": (
                "You are an expert AI image-to-image art director. Carefully inspect the uploaded image (preserve the subject's gender, age, hair, glasses/beard, pose, facial expression, and main composition) "
                "and write ONE vivid, detailed English image generation prompt (2-3 sentences max) that transforms the photo according to the user's Turkish instruction and target style. "
                "Reply ONLY with the English prompt, no quotes."
            ),
        },
        {
            "role": "user",
            "content": f"Transform this photo according to: '{donusum_istegi}'. Target artistic style: {stil}.",
        },
    ]
    try:
        if llm_fn is not None:
            sonuc = llm_fn(mesajlar, gorseller_b64=[b64], stream=False, max_tokens=220)
            sonuc = str(sonuc).strip().strip('"').strip("'")
            if len(sonuc) > 15:
                return sonuc
    except Exception:
        pass
    return f"Artistic transformation of portrait photo: {donusum_istegi}, {stil} style, ultra detailed, 8k masterpiece"


# ==============================================================================
# 6. FİREBASE SOHBET PAYLAŞMA LİNKİ (?paylas=<id>)
# ==============================================================================
def _yerel_paylasim_klasoru() -> Path:
    d = Path(__file__).resolve().parent / "paylasimlar"
    d.mkdir(parents=True, exist_ok=True)
    return d


def sohbet_paylas(baslik: str, mesajlar: list, yazar_adi: str = "Comolokko Kullanıcısı") -> str | None:
    """Sohbeti veya tek yanıt/oyun kartını Firebase + yerel disk yedeğine kaydedip paylaşım ID'si döndürür."""
    temiz_mesajlar = []
    for m in mesajlar[-40:]:
        rol = m.get("role", "user")
        icerik = m.get("content", "")
        if isinstance(icerik, list):
            metin = "\n".join(p.get("text", "") for p in icerik if p.get("type") == "text").strip()
        else:
            metin = str(icerik).strip()
        if metin:
            temiz_mesajlar.append({"role": rol, "text": metin[:18000]})
    if not temiz_mesajlar:
        return None
    share_id = uuid.uuid4().hex[:10]
    paket = {
        "id": share_id,
        "baslik": baslik or "Paylaşılan Sohbet",
        "yazar": yazar_adi,
        "tarih": datetime.now().strftime("%d.%m.%Y %H:%M"),
        "mesajlar": temiz_mesajlar,
    }
    bulut_ok = False
    try:
        bulut_ok = bool(bulut_yaz(f"paylasilan_{share_id}", paket))
    except Exception:
        bulut_ok = False
    yerel_ok = False
    try:
        (_yerel_paylasim_klasoru() / f"{share_id}.json").write_text(
            json.dumps(paket, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        yerel_ok = True
    except Exception:
        pass
    return share_id if (bulut_ok or yerel_ok) else None


def paylasilan_sohbeti_yukle(share_id: str) -> dict | None:
    """Paylaşım ID'sinden salt-okunur sohbeti (önce Bulut DB, yoksa yerel disk) yükler."""
    if not share_id or not re.match(r"^[a-f0-9]{8,16}$", share_id):
        return None
    try:
        veri = bulut_oku(f"paylasilan_{share_id}")
        if isinstance(veri, dict) and veri.get("mesajlar"):
            return veri
    except Exception:
        pass
    try:
        yp = _yerel_paylasim_klasoru() / f"{share_id}.json"
        if yp.exists():
            veri = json.loads(yp.read_text(encoding="utf-8"))
            if isinstance(veri, dict) and veri.get("mesajlar"):
                return veri
    except Exception:
        pass
    return None


# ==============================================================================
# 7. KİŞİSELLEŞTİRİLMİŞ İLGİ ALANI ANALİZİ & DİNAMİK SAYFA ÖNERİLERİ
# ==============================================================================
ILGI_HAVUZU = {
    "oyun": {
        "anahtarlar": ["oyun", "html", "candy", "yılan", "tetris", "flappy", "satranç", "canvas", "oyna", "fps", "minecraft", "valorant", "lol", "gta", "cs2"],
        "sohbet": [
            ("Canlı Canvas: Neon uzay nişancı oyunu yap", "Bana tek dosyada oynanabilir, skor tablolu ve ses efektli neon uzay nişancı HTML oyunu yap", ":material/sports_esports:"),
            ("Canlı Canvas: Refleks & hız testi oyunu tasarla", "Bana karanlık temalı interaktif refleks hız testi HTML oyunu yap", ":material/videogame_asset:"),
            ("Canlı Canvas: 2048 bulmaca oyunu oluştur", "Bana şık animasyonlu ve yüksek skorlu 2048 HTML oyunu yap", ":material/extension:"),
            ("Oyun Fikri: Arkadaşlarla oynanacak mini web oyunu", "Arkadaşlarla tarayıcıda oynanabilecek 5 bağımlılık yapan mini oyun mekaniği öner", ":material/casino:"),
        ],
        "gorsel": [
            "Neon ışıklı e-spor odasında oyun oynayan cyberpunk kedi, ultra detaylı 8k",
            "Gece yarısı parlayan piksel sanat tarzı retro arcade salonu",
            "Fantastik açık dünya oyunundan epik kale ve uçan ejderha manzarası",
        ],
        "video": [
            "Neon ışıklı siberpunk sokakta hızla süzülen fütüristik yarış arabası, sinematik takip çekimi",
            "Epik bir fantastik kalede şövalyenin alevli kılıcını kaldırması, yavaş çekim",
        ],
        "sinav": "Örn: Oyun geliştirme algoritmaları, A* yol bulma, çarpışma tespiti (AABB) notları...",
    },
    "yazilim": {
        "anahtarlar": ["python", "kod", "c++", "java", "pointer", "veri yapıları", "algoritma", "heap", "stack", "queue", "tree", "script", "github", "api", "sql", "linux", "debug"],
        "sohbet": [
            ("Kodlayıcı: Canlı bağlı liste / sıralama animasyonu", "Bana Bubble Sort ve Quick Sort'u canlı animasyonla karşılaştıran interaktif bir HTML görselleştirici yap", ":material/terminal:"),
            ("Kodlayıcı: Temiz bir Python CLI otomasyon aracı yaz", "Python ile klasördeki büyük dosyaları bulup raporlayan modern bir script yaz", ":material/code:"),
            ("Algoritma: Big-O ve bellek optimizasyonu ipuçları", "C ve Python'da en sık yapılan 5 performans hatasını örneklerle anlat", ":material/memory:"),
            ("Mimari: Kendi SaaS API'mi nasıl ölçeklendiririm?", "FastAPI + veritabanı + önbellekleme ile ölçeklenebilir bir backend mimarisi tasarla", ":material/hub:"),
        ],
        "gorsel": [
            "Karanlık odada üç monitör karşısında hologram kodlar yazan yazılımcı masası, sinematik ışık",
            "Dev bir kuantum bilgisayar çekirdeği, parlak fiber optik kablolar, 3D octane render",
        ],
        "video": [
            "Holografik veri akışlarının ve parlayan kod satırlarının içinden süzülen kamera hareketi",
            "Gece masasında kahve buharı yükselirken ekranda akıp giden neon kodlar",
        ],
        "sinav": "Örn: Veri Yapıları (Pointer, Linked List, Binary Tree, Heap, Graph) vize/final notları...",
    },
    "ogrenci": {
        "anahtarlar": ["sınav", "vize", "final", "ders", "ödev", "pdf", "slayt", "matematik", "fizik", "türev", "integral", "kyk", "üniversite", "soru", "çöz"],
        "sohbet": [
            ("Öğrenci: Zor konuyu 5 dakikada sıfırdan anlat", "Dinamik Programlama (Dynamic Programming) mantığını hiç bilmeyen birine günlük örneklerle anlat", ":material/school:"),
            ("Sınav Stratejisi: Son gece çalışma planı çıkar", "Sınavdan 2 gün önce 100 sayfalık dersi en verimli nasıl bitiririm? Saatlik plan yap", ":material/event_note:"),
            ("Matematik: Türev ve integralin gerçek hayat mantığı", "Türev ve integral gerçek hayatta ne işe yarar? Sezgisel ve net örneklerle açıkla", ":material/functions:"),
            ("Canlı Canvas: Pomodoro ders çalışma sayacı yap", "Bana lo-fi karanlık temalı, molalı ve istatistikli interaktif bir Pomodoro HTML sayacı yap", ":material/timer:"),
        ],
        "gorsel": [
            "Yağmurlu gecede masa lambası altında sıcak çay eşliğinde ders çalışan öğrenci masası, Studio Ghibli",
            "Üniversite kütüphanesinde havada süzülen ışıklı kitaplar, sinematik fantastik sahne",
        ],
        "video": [
            "Yağmurlu akşamda pencere kenarında kahve buharı tüterken defter sayfalarının çevrilmesi",
            "Güneş doğarken üniversite kampüsü üzerinde yumuşak dron geçişi",
        ],
        "sinav": "Örn: Vize veya final slayt özetlerini, formülleri ve önemli tanımları buraya yapıştır...",
    },
    "gorsel_mizah": {
        "anahtarlar": ["çiz", "görsel", "resim", "video", "maymun", "eşek", "kedi", "köpek", "ejderha", "saz", "bağlama", "break", "komik", "anime", "cyberpunk"],
        "sohbet": [
            ("Görsel Stüdyosu: Sürreal komik bir sahne çiz", "Bana İstanbul Boğazı'nda güneş gözlüklü tekir kedinin vapur kaptanlığı yaptığı görseli üret", ":material/palette:"),
            ("Video Stüdyosu: 4 saniyelik sinematik klip üret", "Bana gün batımında Kapadokya balonlarının arasından süzülen sinematik bir video üret", ":material/movie:"),
            ("Yaratıcı: Efsane komedi skeç / reels senaryosu yaz", "Üniversite yurt hayatı üzerine 30 saniyelik viral olacak komik bir Reels senaryosu yaz", ":material/theater_comedy:"),
            ("Görsel Stüdyosu: Türk kültüründen epik sahne çiz", "Bana antik taş handa elinde uzun saplı Türk bağlamasıyla konser veren sevimli kediler çiz", ":material/auto_awesome:"),
        ],
        "gorsel": [
            "Güneş gözlüklü tekir kedi İstanbul vapurunda çay içerken Boğaz manzarası, fotogerçekçi 8k",
            "Geceleri neon ışıklarıyla parlayan fütüristik Galata Kulesi ve uçan arabalar",
            "Ay yüzeyinde elinde bakır cezveyle Türk kahvesi pişiren astronot, sinematik",
        ],
        "video": [
            "Güneş gözlüklü kedinin kaykayla neon ışıklı sokakta havalı şekilde kayması, canlı hareket",
            "Galata Kulesi etrafında gün batımında dönen sinematik dron çekimi",
        ],
        "sinav": "Örn: Sinema, tasarım teorisi, renk bilgisi veya dijital medya ders notları...",
    },
    "teknoloji_ai": {
        "anahtarlar": ["yapay zeka", "ai", "gemini", "ollama", "gpu", "rtx", "model", "lora", "saas", "startup", "girişim", "uygulama", "site", "bulut"],
        "sohbet": [
            ("Spark: Tek kişilik 5 kârlı yapay zeka fikri", "Üniversite öğrencisinin tek başına 1 haftada kurabileceği 5 yaratıcı mikro-SaaS fikri ver", ":material/bolt:"),
            ("Web Araştırması: Bu haftanın en sıcak AI haberleri", "2026 yılında yapay zeka ve açık kaynak modellerdeki en güncel gelişmeleri internette ara ve özetle", ":material/travel_explore:"),
            ("AI Rehberi: Kendi LoRA modelimi nasıl eğitirim?", "8 GB VRAM ekran kartıyla kendi Türkçe LoRA modelimi eğitmek için en iyi veri seti taktiklerini anlat", ":material/psychology:"),
            ("Canlı Canvas: Modern SaaS açılış sayfası tasarla", "Bana koyu cam efektli, fiyatlandırma kartlı modern bir AI girişimi HTML açılış sayfası yap", ":material/web:"),
        ],
        "gorsel": [
            "Geleceğin cam ofisinde yapay zeka hologram asistanıyla çalışan genç girişimci, sinematik",
            "Parlayan sinir ağı ışıklarından oluşan kristal beyin heykeli, 3D render",
        ],
        "video": [
            "Fütüristik laboratuvarda parlayan yapay zeka çekirdeğinin yavaşça dönmesi, sinematik ışık",
            "Gökdelenler arasında süzülen otonom uçan taksi, gece neon yansımaları",
        ],
        "sinav": "Örn: Yapay Zeka, Makine Öğrenmesi, Derin Öğrenme ve Transformer mimarisi notları...",
    },
    "genel_kultur": {
        "anahtarlar": ["tarih", "müzik", "şarkı", "film", "dizi", "kitap", "yemek", "tarif", "spor", "futbol", "uzay", "bilim", "felsefe", "gezi", "psikoloji"],
        "sohbet": [
            ("Bilim & Uzay: Evrenin en gizemli 5 fenomeni", "Kara delikler, karanlık madde ve zaman genişlemesini akıcı ve sürükleyici bir dille anlat", ":material/public:"),
            ("Kültür: Az bilinen şaşırtıcı tarih olayları", "Osmanlı ve dünya tarihinden film gibi 5 az bilinen gerçek olayı anlat", ":material/history_edu:"),
            ("Pratik Şef: 15 dakikada efsane akşam yemeği", "Evdeki basit malzemelerle 15 dakikada yapabileceğim restoran kalitesinde 3 pratik tarif ver", ":material/restaurant:"),
            ("Film & Dizi: Zihnimi yakacak 5 başyapıt öner", "Ters köşesi efsane olan, bilim kurgu ve gerilim türünde 5 unutulmaz film öner", ":material/theaters:"),
        ],
        "gorsel": [
            "Kapadokya üzerinde gün doğumunda yükselen yüzlerce renkli sıcak hava balonu, sinematik 8k",
            "Yıldızlı samanyolu altında antik Anadolu kervansarayı, uzun pozlama fotoğraf",
        ],
        "video": [
            "Gün doğumunda Kapadokya vadisinde yavaşça yükselen sıcak hava balonları, sinematik kamera",
            "Fırtınalı denizde tarihi fenerin dalgalara karşı parlayan ışığı",
        ],
        "sinav": "Örn: Tarih, ekonomi, hukuk, psikoloji veya genel kültür ders notlarını buraya ekle...",
    },
}


def kullanici_ilgi_profili_cikar(sohbetler: dict, gorsel_klasoru=None) -> list[str]:
    """Kullanıcının kendi geçmiş sohbetlerinden ve görsellerinden baskın ilgi alanlarını puanlar."""
    skorlar = {k: 0 for k in ILGI_HAVUZU}
    birlesik_metin_parcalari = []

    if isinstance(sohbetler, dict):
        for sdata in list(sohbetler.values())[-15:]:
            birlesik_metin_parcalari.append(str(sdata.get("baslik", "")))
            for m in sdata.get("mesajlar", [])[-10:]:
                if m.get("role") == "user":
                    icerik = m.get("content", "")
                    if isinstance(icerik, list):
                        for p in icerik:
                            if p.get("type") == "text":
                                birlesik_metin_parcalari.append(str(p.get("text", "")))
                    else:
                        birlesik_metin_parcalari.append(str(icerik))

    if gorsel_klasoru is not None:
        try:
            for meta_f in list(gorsel_klasoru.glob("*.json"))[-8:]:
                m = json.loads(meta_f.read_text(encoding="utf-8"))
                birlesik_metin_parcalari.append(str(m.get("prompt", "")))
        except Exception:
            pass

    metin = " ".join(birlesik_metin_parcalari).lower()
    if metin.strip():
        for kategori, bilgi in ILGI_HAVUZU.items():
            for kw in bilgi["anahtarlar"]:
                if kw in metin:
                    skorlar[kategori] += metin.count(kw)

    sirali = sorted(skorlar.keys(), key=lambda k: skorlar[k], reverse=True)
    # Hiç geçmişi olmayan yeni kullanıcı için dengeli başlangıç sırası
    if all(v == 0 for v in skorlar.values()):
        return ["gorsel_mizah", "oyun", "ogrenci", "teknoloji_ai", "genel_kultur", "yazilim"]
    return sirali


def kisisel_sayfa_onerileri(
    sohbetler: dict,
    kullanici_adi: str = "",
    sohbet_modu: str = "Sohbet",
    gorsel_klasoru=None,
    tur_tohum: int = 0,
) -> dict:
    """
    Kullanıcının ilgi alanlarına, adına, günün saatine ve aktif moda göre
    her sayfaya özel dinamik karşılama yazısı, 4 sohbet kartı ve stüdyo örnekleri üretir.
    """
    ilgiler = kullanici_ilgi_profili_cikar(sohbetler, gorsel_klasoru)
    mod_oncelik = {
        "Kodlayıcı": "yazilim",
        "Öğrenci": "ogrenci",
        "Spark": "teknoloji_ai",
    }
    if sohbet_modu in mod_oncelik:
        hedef = mod_oncelik[sohbet_modu]
        if hedef in ilgiler:
            ilgiler.remove(hedef)
        ilgiler.insert(0, hedef)

    saat = datetime.now().hour
    kisa_ad = (kullanici_adi or "").split()[0] if kullanici_adi else ""
    if not kisa_ad or kisa_ad.lower() in ("kullanıcı", "local", "user", "misafir"):
        kisa_ad = ""
    ad_ek = f" {kisa_ad}" if kisa_ad else ""

    if 5 <= saat < 12:
        selam = f"Günaydın{ad_ek}, bugün ne üretiyoruz?"
    elif 12 <= saat < 18:
        selam = f"Merhaba{ad_ek}, bugün ne üzerine çalışıyoruz?"
    elif 18 <= saat < 23:
        selam = f"İyi akşamlar{ad_ek}, aklında ne var?"
    else:
        selam = f"İyi geceler{ad_ek}, nasıl yardımcı olabilirim?"

    etiket_haritasi = {
        "oyun": "Oyun & Canlı Canvas",
        "yazilim": "Yazılım & Algoritma",
        "ogrenci": "Ders & Sınav Koçu",
        "gorsel_mizah": "Görsel & Yaratıcı Stüdyo",
        "teknoloji_ai": "Yapay Zeka & Girişim",
        "genel_kultur": "Bilim, Kültür & Keşif",
    }
    baskin_etiketler = [etiket_haritasi[k] for k in ilgiler[:2] if k in etiket_haritasi]
    alt_yazi = (
        f"İlgi alanlarına ({' • '.join(baskin_etiketler)}) göre sana özel öneriler hazırladım — "
        "istersen sohbet et, canlı oyun yaptır, görsel/video üret ya da YouTube linki yapıştır."
    )

    # Kullanıcının en güçlü 4 ilgi kategorisinden dinamik 4 sohbet öneri kartı seç (tohuma göre döner!)
    sohbet_kartlari = []
    secilen_basliklar = set()
    for idx_k in range(4):
        kat = ilgiler[idx_k % len(ilgiler)]
        liste = ILGI_HAVUZU[kat]["sohbet"]
        secim = liste[(tur_tohum + idx_k) % len(liste)]
        if secim[0] not in secilen_basliklar:
            secilen_basliklar.add(secim[0])
            sohbet_kartlari.append({"baslik": secim[0], "prompt": secim[1], "ikon": secim[2]})

    # Görsel Stüdyosu için kişiselleştirilmiş placeholder & 3 hızlı ilham çipi
    gorsel_havuz = []
    for kat in ilgiler[:3]:
        gorsel_havuz.extend(ILGI_HAVUZU[kat]["gorsel"])
    gorsel_ph = f"Örn: {gorsel_havuz[tur_tohum % len(gorsel_havuz)]}..."
    gorsel_ilhamlar = [gorsel_havuz[(tur_tohum + i) % len(gorsel_havuz)] for i in range(3)]

    # Video Stüdyosu için kişiselleştirilmiş placeholder & 2 hızlı klip fikri
    video_havuz = []
    for kat in ilgiler[:3]:
        video_havuz.extend(ILGI_HAVUZU[kat]["video"])
    video_ph = f"Örn: {video_havuz[tur_tohum % len(video_havuz)]}..."
    video_ilhamlar = [video_havuz[(tur_tohum + i) % len(video_havuz)] for i in range(2)]

    # Sınav Koçu için kişiselleştirilmiş placeholder
    sinav_ph = ILGI_HAVUZU[ilgiler[0]]["sinav"]

    return {
        "hero_baslik": selam,
        "hero_alt": alt_yazi,
        "baskin_ilgiler": baskin_etiketler,
        "sohbet_kartlari": sohbet_kartlari,
        "gorsel_placeholder": gorsel_ph,
        "gorsel_ilhamlar": gorsel_ilhamlar,
        "video_placeholder": video_ph,
        "video_ilhamlar": video_ilhamlar,
        "sinav_placeholder": sinav_ph,
    }


# ==============================================================================
# 8. KULLANICI HATA BİLDİRİMİ & GELİŞTİRİCİ FİX PANELİ (FİREBASE REALTIME DB)
# ==============================================================================
ADMIN_EPOSTALAR = {
    "erayturhan.336@gmail.com",
    "erayturhan.117@gmail.com",
    "yerel@comolokko.local",
}


def admin_mi(kullanici: dict | None) -> bool:
    """
    Admin yetkisini YALNIZCA doğrulanmış Google OAuth oturumuna veya yerel Windows sahibi profiline verir.
    Doğrulanmamış şifreli e-posta kayıtları asla admin yetkisi alamaz!
    """
    if not kullanici:
        return False
    ep = str(kullanici.get("eposta", "")).strip().lower()
    saglayici = str(kullanici.get("saglayici", "")).strip().lower()
    uid = str(kullanici.get("uid", "")).strip()
    if saglayici == "google" and ep in {"erayturhan.336@gmail.com", "erayturhan.117@gmail.com"}:
        return True
    if saglayici == "local" and uid == "local_owner" and os.name == "nt":
        return True
    return False


def hata_raporlarini_yukle() -> list[dict]:
    """Firebase (veya yerel yedek) üzerinden tüm kullanıcı hata raporlarını yükler."""
    veri = bulut_oku("hata_raporlari")
    if isinstance(veri, list):
        return veri
    return []


def _hata_raporlarini_kaydet(liste: list[dict]) -> bool:
    return bulut_yaz("hata_raporlari", liste[:100])


def hata_raporu_gonder(
    kullanici_ad: str,
    kullanici_eposta: str,
    kategori: str,
    aciklama: str,
    sorulan_soru: str = "",
    ai_yaniti: str = "",
    ekran: str = "Sohbet",
    kullanici_uid: str = "",
) -> dict | None:
    """Kullanıcının bildirdiği hatayı anti-spam hız sınırlamasıyla Firebase'e kaydeder."""
    kimlik_k = (kullanici_eposta or kullanici_uid or kullanici_ad or "anonim").strip().lower()
    simdi = time.time()
    son = _HATA_SON_GONDERIM.get(kimlik_k, 0.0)
    if simdi - son < 15:
        return None
    _HATA_SON_GONDERIM[kimlik_k] = simdi

    liste = hata_raporlarini_yukle()
    rapor = {
        "id": uuid.uuid4().hex[:8],
        "tarih": datetime.now().strftime("%d.%m.%Y %H:%M"),
        "durum": "acik",
        "uid": (kullanici_uid or "").strip()[:80],
        "kullanici": (kullanici_ad or "Anonim")[:50],
        "eposta": (kullanici_eposta or "")[:100],
        "kategori": (kategori or "Genel Hata")[:60],
        "ekran": (ekran or "Sohbet")[:40],
        "aciklama": (aciklama or "").strip()[:1500],
        "sorulan_soru": (sorulan_soru or "").strip()[:1200],
        "ai_yaniti": (ai_yaniti or "").strip()[:2000],
        "cozum_notu": "",
        "cozum_tarihi": "",
        "kullanici_gordu": False,
    }
    liste.insert(0, rapor)
    _hata_raporlarini_kaydet(liste)
    return rapor


def hata_raporu_durum_guncelle(rapor_id: str, yeni_durum: str, cozum_notu: str = "") -> bool:
    liste = hata_raporlarini_yukle()
    degisti = False
    for r in liste:
        if r.get("id") == rapor_id:
            r["durum"] = yeni_durum
            if yeni_durum == "cozuldu":
                if cozum_notu is not None:
                    r["cozum_notu"] = str(cozum_notu).strip()[:500]
                r["cozum_tarihi"] = datetime.now().strftime("%d.%m.%Y %H:%M")
                r["kullanici_gordu"] = False
            else:
                r["kullanici_gordu"] = False
            degisti = True
    return _hata_raporlarini_kaydet(liste) if degisti else False


def _rapor_kullaniciya_ait_mi(rapor: dict, kullanici: dict | None) -> bool:
    """Bir hata raporunun yalnızca ilgili kullanıcıya ait olup olmadığını güvenle doğrular."""
    if not rapor or not kullanici:
        return False
    u_uid = str(kullanici.get("uid", "")).strip()
    u_ep = str(kullanici.get("eposta", "")).strip().lower()
    r_uid = str(rapor.get("uid", "")).strip()
    r_ep = str(rapor.get("eposta", "")).strip().lower()
    if u_uid and r_uid and u_uid == r_uid:
        return True
    if u_ep and r_ep and u_ep == r_ep:
        return True
    return False


def kullanicinin_raporlarini_getir(kullanici: dict | None) -> list[dict]:
    """Oturum açmış kullanıcının sadece kendi gönderdiği hata/öneri raporlarını döndürür."""
    if not kullanici:
        return []
    return [r for r in hata_raporlarini_yukle() if _rapor_kullaniciya_ait_mi(r, kullanici)]


def kullanici_cozum_bildirimlerini_al(kullanici: dict | None) -> list[dict]:
    """Kullanıcının 'Çözüldü' olarak işaretlenmiş ve henüz görmediği geri bildirimlerini döndürür."""
    if not kullanici:
        return []
    return [
        r for r in kullanicinin_raporlarini_getir(kullanici)
        if r.get("durum") == "cozuldu" and not bool(r.get("kullanici_gordu", False))
    ]


def kullanici_bildirimlerini_okundu_yap(kullanici: dict | None, rapor_id: str | None = None) -> bool:
    """Kullanıcının gördüğü çözüm bildirimlerini Firebase üzerinde okundu olarak işaretler."""
    if not kullanici:
        return False
    liste = hata_raporlarini_yukle()
    degisti = False
    for r in liste:
        if r.get("durum") == "cozuldu" and _rapor_kullaniciya_ait_mi(r, kullanici):
            if rapor_id is None or r.get("id") == rapor_id:
                if not r.get("kullanici_gordu", False):
                    r["kullanici_gordu"] = True
                    degisti = True
    return _hata_raporlarini_kaydet(liste) if degisti else True


def hata_raporu_sil(rapor_id: str) -> bool:
    liste = [r for r in hata_raporlarini_yukle() if r.get("id") != rapor_id]
    return _hata_raporlarini_kaydet(liste)


def antigravity_fix_promptu_olustur(raporlar: list[dict]) -> str:
    """Açık kullanıcı hata raporlarını tek tıkla kopyalanıp çözülebilecek yapılandırılmış geliştirici raporuna çevirir."""
    aciklar = [r for r in raporlar if r.get("durum", "acik") != "cozuldu"]
    if not aciklar:
        return "Şu an açık hata raporu bulunmuyor!"
    satirlar = ["Comolokko AI kullanıcılarından gelen şu açık hata raporlarını sırayla analiz edip düzelt:"]
    for i, r in enumerate(aciklar[:10], 1):
        satirlar.append(
            f"\n--- HATA #{i} [{r.get('kategori')}] ({r.get('tarih')} • {r.get('kullanici')}) ---\n"
            f"Ekran: {r.get('ekran')}\n"
            f"Kullanıcı Açıklaması: {r.get('aciklama')}\n"
            + (f"Sorulan Soru: {r.get('sorulan_soru')}\n" if r.get("sorulan_soru") else "")
            + (f"Hatalı AI Yanıtı: {r.get('ai_yaniti')[:500]}\n" if r.get("ai_yaniti") else "")
        )
    return "\n".join(satirlar)


