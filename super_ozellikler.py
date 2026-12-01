import io
import re
import html
import json
import uuid
import wave
import base64
import urllib.parse
from datetime import datetime
import requests
from PIL import Image
from medya_motoru import gizli_anahtar_al
from bulut_db import bulut_oku, bulut_yaz


# ==============================================================================
# 1. CANLI UYGULAMA & OYUN ÖNİZLEME (CLAUDE ARTIFACTS / CANVAS)
# ==============================================================================
def canli_html_bloklarini_bul(metin: str) -> list[str]:
    """Asistan yanıtındaki çalışabilir HTML/CSS/JS bloklarını çıkarır (hem ```html hem çıplak <!DOCTYPE html>)."""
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
                gecerli.append(temiz)
    # 2. Kod çiti olmadan doğrudan <!DOCTYPE html> ... </html> yazıldıysa
    if not gecerli:
        for m in re.findall(r"(<!DOCTYPE\s+html[\s\S]*?</html>)", metin, flags=re.IGNORECASE):
            if len(m.strip()) >= 80:
                gecerli.append(m.strip())
    return gecerli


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


def web_sayfasi_metin_cek(url: str) -> dict:
    """Herhangi bir web makalesinin temiz metnini çıkarır."""
    try:
        r = requests.get(
            url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ComolokkoAI/5.0"},
            timeout=10,
        )
        if r.status_code != 200:
            return {"url": url, "baslik": url, "icerik": ""}
        ham = r.text
        m_t = re.search(r"<title[^>]*>(.*?)</title>", ham, flags=re.IGNORECASE | re.DOTALL)
        baslik = html.unescape(m_t.group(1)).strip() if m_t else url
        temiz = re.sub(r"<(script|style|noscript|nav|footer|header|svg)[^>]*>.*?</\1>", " ", ham, flags=re.IGNORECASE | re.DOTALL)
        temiz = re.sub(r"<[^>]+>", " ", temiz)
        temiz = html.unescape(re.sub(r"\s+", " ", temiz)).strip()
        return {"url": url, "baslik": baslik[:120], "icerik": temiz[:9000]}
    except Exception:
        return {"url": url, "baslik": url, "icerik": ""}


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
# 3. GERÇEK DOĞAL TÜRKÇE SES (GEMINI 2.5 FLASH PREVIEW TTS)
# ==============================================================================
def gemini_dogal_ses_uret(metin: str, ses_adi: str = "Aoede") -> bytes | None:
    """
    Google Gemini 2.5 Flash Preview TTS ile doğal insan sesinde Türkçe WAV üretir.
    Dönüş: WAV bytes | None
    """
    api_key = gizli_anahtar_al("GEMINI_API_KEY")
    if not api_key:
        return None
    temiz = re.sub(r"```.*?```", " kod bloğu ", metin, flags=re.DOTALL)
    temiz = re.sub(r"[#*`_~>\[\]\(\)]", "", temiz)
    temiz = re.sub(r"\s+", " ", temiz).strip()[:750]
    if len(temiz) < 2:
        return None
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent?key={api_key}"
        body = {
            "contents": [{"parts": [{"text": f"Aşağıdaki metni doğal, akıcı ve sıcak bir Türkçe tonla seslendir:\n{temiz}"}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": ses_adi}}},
            },
        }
        r = requests.post(url, json=body, timeout=30)
        if r.status_code == 200:
            parts = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
            for p in parts:
                inl = p.get("inlineData") or p.get("inline_data")
                if inl and inl.get("data"):
                    raw_pcm = base64.b64decode(inl["data"])
                    mime = str(inl.get("mimeType") or "").lower()
                    if "wav" in mime:
                        return raw_pcm
                    # PCM 16-bit 24kHz mono -> WAV sarmalama
                    rate_m = re.search(r"rate=(\d+)", mime)
                    sample_rate = int(rate_m.group(1)) if rate_m else 24000
                    buf = io.BytesIO()
                    with wave.open(buf, "wb") as wf:
                        wf.setnchannels(1)
                        wf.setsampwidth(2)
                        wf.setframerate(sample_rate)
                        wf.writeframes(raw_pcm)
                    return buf.getvalue()
    except Exception:
        pass
    return None


# ==============================================================================
# 4. SINAV HAFTASI KATİLİ: DERS PDF -> OTOMATİK ÖZET, FLASHCARD & QUIZ
# ==============================================================================
def sinav_paketi_uret(ders_metni: str, soru_sayisi: int = 8, kart_sayisi: int = 8, llm_fn=None) -> dict | None:
    """Ders notu/PDF metninden JSON formatında özet, flashcard ve çoktan seçmeli sınav paketi üretir."""
    if not ders_metni or not ders_metni.strip() or llm_fn is None:
        return None
    kisaltilmis = ders_metni.strip()[:16000]
    sistem = (
        "Sen uzman bir üniversite sınav koçusun. Verilen ders notlarından YALNIZCA geçerli bir JSON nesnesi üret "
        "(başına/sonuna ```json veya açıklama koyma). Tam şema:\n"
        "{\n"
        '  "baslik": "Ders / Konu Başlığı",\n'
        '  "ozet_maddeler": ["Önemli madde 1", "Önemli madde 2", "... (6-8 madde)"],\n'
        '  "flashcardlar": [{"on": "Kavram / Soru", "arka": "Net, akılda kalıcı Türkçe cevap"}],\n'
        '  "sorular": [{"soru": "Sınav sorusu", "secenekler": ["A) ...", "B) ...", "C) ...", "D) ..."], "dogru_index": 0, "aciklama": "Doğru cevabın kısa açıklaması"}]\n'
        "}\n"
        f"Tam olarak {kart_sayisi} flashcard ve {soru_sayisi} kaliteli sınav sorusu üret. Tüm metinler kusursuz Türkçe olsun."
    )
    mesajlar = [
        {"role": "system", "content": sistem},
        {"role": "user", "content": f"DERS NOTLARI:\n{kisaltilmis}"},
    ]
    try:
        ham = llm_fn(mesajlar, stream=False, max_tokens=2800)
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
def sohbet_paylas(baslik: str, mesajlar: list, yazar_adi: str = "Comolokko Kullanıcısı") -> str | None:
    """Sohbetin metin özetini Firebase/Bulut DB'ye salt-okunur kaydeder ve paylaşım ID'si döndürür."""
    temiz_mesajlar = []
    for m in mesajlar[-40:]:
        rol = m.get("role", "user")
        icerik = m.get("content", "")
        if isinstance(icerik, list):
            metin = "\n".join(p.get("text", "") for p in icerik if p.get("type") == "text").strip()
        else:
            metin = str(icerik).strip()
        if metin:
            temiz_mesajlar.append({"role": rol, "text": metin[:6000]})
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
    if bulut_yaz(f"paylasilan_{share_id}", paket):
        return share_id
    return None


def paylasilan_sohbeti_yukle(share_id: str) -> dict | None:
    """Paylaşım ID'sinden salt-okunur sohbeti yükler."""
    if not share_id or not re.match(r"^[a-f0-9]{8,16}$", share_id):
        return None
    veri = bulut_oku(f"paylasilan_{share_id}")
    if isinstance(veri, dict) and veri.get("mesajlar"):
        return veri
    return None
