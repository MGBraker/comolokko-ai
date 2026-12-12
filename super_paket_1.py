"""
Comolokko AI — Süper Paket 1:
1) NotebookLM Tarzı 2 Sunuculu Türkçe Podcast Üretici (Senaryo + Çift Sesli WAV Sentezi)
2) AI Konseyi / Jüri Modu (3 Paralel Model + 4. Hakem Sentezi)
3) Proje Bilgi Bankası (Kişisel RAG — Çoklu Belge Arama & Sayfa/Kaynak Referansı)
4) İnteraktif Zihin Haritası & Akış Şeması (Mermaid.js Canlı Görüntüleyici + SVG İndirme)
5) Özel Mini-Bot Oluşturucu ("Kendi AI'ını Yap & Paylaş" — ?bot=<id>)
"""

from __future__ import annotations

import html
import io
import json
import re
import uuid
import wave
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from bulut_db import bulut_oku, bulut_yaz


def _json_cikar(ham: str) -> dict | None:
    temiz = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(ham or "").strip(), flags=re.IGNORECASE)
    i, j = temiz.find("{"), temiz.rfind("}")
    if i != -1 and j != -1 and j > i:
        try:
            return json.loads(temiz[i : j + 1])
        except Exception:
            return None
    return None


# ==============================================================================
# 1. NOTEBOOKLM TARZI 2 SUNUCULU TÜRKÇE PODCAST ÜRETİCİ
# ==============================================================================
def podcast_senaryo_uret(kaynak_metin: str, sure_hedef: str, llm_fn) -> dict | None:
    """Konu veya PDF metninden 2 sunuculu (Ece & Mert) akıcı Türkçe podcast diyaloğu üretir."""
    if not kaynak_metin or not kaynak_metin.strip() or llm_fn is None:
        return None
    tur_say = 6 if "Kısa" in sure_hedef else (10 if "Orta" in sure_hedef else 14)
    sistem = (
        "Sen ödüllü bir Türkçe podcast yapımcısısın (NotebookLM Audio Overview tarzı). "
        "Verilen içerikten iki sunucu (**Ece** - meraklı ve enerjik moderatör, **Mert** - konuyu örneklerle açıklayan uzman) "
        f"arasında geçen doğal, akıcı ve sürükleyici bir Türkçe podcast bölümü yaz ({tur_say} kısa konuşma turu). "
        "YALNIZCA geçerli bir JSON döndür:\n"
        "{\n"
        '  "baslik": "Bölüm Başlığı",\n'
        '  "ozet": "2 cümlelik bölüm açıklaması",\n'
        '  "diyalog": [{"konusmaci": "Ece", "metin": "Kısa ve doğal konuşma cümlesi..."}, {"konusmaci": "Mert", "metin": "..."}]\n'
        "}\n"
        "Her konuşma turu 1-3 akıcı cümle olsun; markdown/emoji kullanma çünkü doğrudan seslendirilecek."
    )
    try:
        ham = llm_fn(
            [{"role": "system", "content": sistem}, {"role": "user", "content": kaynak_metin.strip()[:14000]}],
            stream=False,
            max_tokens=2600,
        )
        return _json_cikar(ham)
    except Exception:
        return None


def podcast_ses_birlestir(diyalog: list[dict], tts_fn) -> bytes | None:
    """2 farklı Gemini TTS sesiyle (Ece=Aoede, Mert=Fenrir) konuşmaları birleştirip tek WAV podcast üretir."""
    if not diyalog or tts_fn is None:
        return None
    wav_parcalari = []
    params = None
    for satir in diyalog[:10]:
        metin = str(satir.get("metin") or "").strip()
        if len(metin) < 2:
            continue
        kon = str(satir.get("konusmaci") or "Ece").lower()
        ses = "Aoede" if ("ece" in kon or "a" == kon) else "Fenrir"
        w_bytes = tts_fn(metin[:380], ses_adi=ses, dil="tr")
        if w_bytes and w_bytes[:4] == b"RIFF":
            try:
                with wave.open(io.BytesIO(w_bytes), "rb") as wf:
                    if params is None:
                        params = wf.getparams()
                    if wf.getframerate() == params.framerate and wf.getnchannels() == params.nchannels:
                        wav_parcalari.append(wf.readframes(wf.getnframes()))
                        # İki konuşmacı arasına 0.35 sn doğal sessizlik ekle
                        sessiz_n = int(params.framerate * 0.35) * params.sampwidth * params.nchannels
                        wav_parcalari.append(b"\x00" * sessiz_n)
            except Exception:
                pass
    if not wav_parcalari or params is None:
        return None
    out = io.BytesIO()
    with wave.open(out, "wb") as wo:
        wo.setparams(params)
        for p in wav_parcalari:
            wo.writeframes(p)
    return out.getvalue()


# ==============================================================================
# 2. AI KONSEYİ (JÜRİ MODU: 3 PARALEL MODEL + 4. HAKEM SENTEZİ)
# ==============================================================================
def ai_konseyi_calistir(soru: str, modeller: list[str], bulut_fn) -> dict:
    """Soruyu 3 farklı modele paralel sorar, ardından 4. hakem modelle en doğru ortak kararı sentezler."""
    secili = [m for m in modeller if m][:3]
    if not secili:
        secili = [
            "Gemini 3.8 Flash (En Yeni Amiral Gemisi)",
            "OpenAI GPT-6 Luna (Ücretsiz • Anahtarsız)",
            "Gemma 4 26B A4B (Ultra Hızlı MoE)",
        ]

    def _sor(mdl_etk: str) -> dict:
        try:
            yanit = bulut_fn(
                [
                    {"role": "system", "content": "Net, doğru, doğrudan ve akıcı Türkçe yanıt ver. Lafı dolandırma."},
                    {"role": "user", "content": soru},
                ],
                None,
                stream=False,
                max_tokens=1100,
                tercih_model=mdl_etk,
                derin_dusunme=False,
            )
            return {"model": mdl_etk, "yanit": str(yanit or "").strip(), "ok": True}
        except Exception as e:
            return {"model": mdl_etk, "yanit": f"(Yanıt alınamadı: {e})", "ok": False}

    uyeler = []
    with ThreadPoolExecutor(max_workers=len(secili)) as ex:
        futs = [ex.submit(_sor, m) for m in secili]
        for f in futs:
            uyeler.append(f.result())

    # 4. Hakem Model Sentezi
    konsey_ozeti = "\n\n".join(
        f"### Üye {i+1} ({u['model'].split(' (')[0]}):\n{u['yanit'][:2500]}"
        for i, u in enumerate(uyeler) if u["ok"]
    )
    hakem_yanit = ""
    if konsey_ozeti:
        try:
            hakem_yanit = str(bulut_fn(
                [
                    {
                        "role": "system",
                        "content": (
                            "Sen AI Konseyi Baş Hakemisin. 3 farklı yapay zeka modelinin aynı soruya verdiği yanıtları incele: "
                            "(1) Ortak doğru noktaları birleştir, (2) Çelişen veya hatalı kısımları ayıkla, "
                            "(3) Kullanıcıya en eksiksiz, net ve kesin **Konsey Ortak Kararı**nı akıcı Türkçe ile sun."
                        ),
                    },
                    {"role": "user", "content": f"KULLANICI SORUSU: {soru}\n\nKONSEY YANITLARI:\n{konsey_ozeti}"},
                ],
                None,
                stream=False,
                max_tokens=1600,
                tercih_model="auto",
                derin_dusunme=True,
            ) or "").strip()
        except Exception:
            hakem_yanit = uyeler[0]["yanit"] if uyeler else ""

    return {"soru": soru, "uyeler": uyeler, "hakem": hakem_yanit}


# ==============================================================================
# 3. PROJE BİLGİ BANKASI (KİŞİSEL RAG — BELGE PARÇALAMA & ANLAMSAL EŞLEŞTİRME)
# ==============================================================================
def _rag_dosya(kok_dizin: Path) -> Path:
    d = Path(kok_dizin)
    d.mkdir(parents=True, exist_ok=True)
    return d / "proje_rag.json"


def rag_projeleri_yukle(uid: str, kok_dizin: Path) -> dict:
    if not str(uid or "").startswith("guest_"):
        try:
            b = bulut_oku(f"rag_proj_{uid}")
            if isinstance(b, dict):
                return b
        except Exception:
            pass
    p = _rag_dosya(kok_dizin)
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return {}


def rag_projeleri_kaydet(uid: str, kok_dizin: Path, projeler: dict):
    try:
        _rag_dosya(kok_dizin).write_text(json.dumps(projeler, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    if not str(uid or "").startswith("guest_"):
        try:
            bulut_yaz(f"rag_proj_{uid}", projeler)
        except Exception:
            pass


def rag_belge_ekle(uid: str, kok_dizin: Path, proje_adi: str, dosya_adi: str, metin: str) -> int:
    """Belgeyi ~750 karakterlik örtüşen parçalara (chunk) bölüp proje bilgi bankasına ekler."""
    p_ad = (proje_adi or "Genel Proje").strip()[:50]
    temiz = re.sub(r"\s+", " ", str(metin or "")).strip()
    if len(temiz) < 20:
        return 0
    parcalar = []
    adim, boyut = 650, 800
    for i in range(0, min(len(temiz), 60000), adim):
        ch = temiz[i : i + boyut].strip()
        if len(ch) >= 25:
            parcalar.append({"dosya": dosya_adi[:80], "parca_no": len(parcalar) + 1, "metin": ch})
    projeler = rag_projeleri_yukle(uid, kok_dizin)
    proj = projeler.setdefault(p_ad, {"dosyalar": [], "parcalar": [], "tarih": datetime.now().strftime("%d.%m.%Y")})
    if dosya_adi not in proj["dosyalar"]:
        proj["dosyalar"].append(dosya_adi[:80])
    # Aynı dosyayı yeniliyorsa eskileri temizle
    proj["parcalar"] = [x for x in proj["parcalar"] if x.get("dosya") != dosya_adi[:80]] + parcalar
    proj["parcalar"] = proj["parcalar"][-120:]
    rag_projeleri_kaydet(uid, kok_dizin, projeler)
    return len(parcalar)


def rag_baglam_bul(uid: str, kok_dizin: Path, proje_adi: str, sorgu: str, top_k: int = 5) -> str:
    """Aktif proje bilgi bankasından soruya en alakalı belge parçalarını kaynak adıyla döndürür."""
    projeler = rag_projeleri_yukle(uid, kok_dizin)
    proj = projeler.get(proje_adi)
    if not proj or not proj.get("parcalar"):
        return ""
    s_kel = [k for k in re.findall(r"[a-zçğıöşü0-9]{3,}", str(sorgu or "").lower())]
    skorlu = []
    for p in proj["parcalar"]:
        ml = str(p.get("metin", "")).lower()
        sk = sum(3 if k in ml else (1 if len(k) >= 5 and k[:5] in ml else 0) for k in s_kel)
        skorlu.append((sk, p))
    skorlu.sort(key=lambda x: x[0], reverse=True)
    sec = [p for sk, p in skorlu[:top_k] if sk > 0] or [p for _, p in skorlu[:3]]
    satirlar = [f"- [Kaynak: {p['dosya']} • Bölüm #{p['parca_no']}]: {p['metin']}" for p in sec]
    return (
        f"\n\n[PROJE BİLGİ BANKASI ({proje_adi}) — ÖNCELİKLE AŞAĞIDAKİ KULLANICI BELGELERİNDEKİ BİLGİLERİ KAYNAK/BÖLÜM BELİRTEREK KULLAN]:\n"
        + "\n".join(satirlar)
    )


# ==============================================================================
# 4. İNTERAKTİF ZİHİN HARİTASI & AKIŞ ŞEMASI (MERMAID.JS)
# ==============================================================================
def zihin_haritasi_uret(konu_veya_not: str, diyagram_tipi: str, llm_fn) -> str:
    """Konudan geçerli Mermaid.js kodu (mindmap veya flowchart TD) üretir."""
    if not konu_veya_not or llm_fn is None:
        return ""
    tip_talimat = (
        "Mermaid `mindmap` sözdizimi kullan (ilk satır `mindmap`, ikinci satır girintili `  root((Ana Konu))` ve alt dallar girintili; tırnak/parantez çakışması yapma)."
        if "Zihin" in diyagram_tipi
        else "Mermaid `flowchart TD` sözdizimi kullan (düğüm etiketlerini daima çift tırnak içinde yaz: `A[\"Başlık\"] --> B[\"Alt Adım\"]`)."
    )
    sistem = (
        "Sen uzman bir görsel bilgi mimarısın. Verilen konu veya ders notundan temiz, okunaklı ve hatasız Türkçe Mermaid diyagram kodu üret. "
        + tip_talimat
        + " YALNIZCA saf Mermaid kodunu ver; ```mermaid çiti veya açıklama yazma."
    )
    try:
        ham = str(llm_fn([{"role": "system", "content": sistem}, {"role": "user", "content": konu_veya_not.strip()[:10000]}], stream=False, max_tokens=1500) or "").strip()
        ham = re.sub(r"^```(?:mermaid)?\s*|\s*```$", "", ham, flags=re.IGNORECASE).strip()
        return ham
    except Exception:
        return ""


def mermaid_canli_html(mermaid_kod: str) -> str:
    """Mermaid kodunu koyu temada canlı render eden ve tek tık SVG indirme sağlayan HTML."""
    guvenli_js = json.dumps(mermaid_kod)
    return f"""
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"></script>
<style>
  body {{ margin:0; background:#141413; color:#ececec; font-family:Inter,sans-serif; padding:12px; }}
  .bar {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:10px; }}
  .btn {{ background:#d97757; color:#131312; border:none; padding:6px 14px; border-radius:8px; font-weight:700; cursor:pointer; font-size:0.84rem; }}
  #wrap {{ background:rgba(255,255,255,0.025); border:1px solid rgba(255,255,255,0.08); border-radius:14px; padding:16px; overflow:auto; min-height:360px; display:flex; justify-content:center; align-items:center; }}
  svg {{ max-width:100%; height:auto; }}
</style>
</head>
<body>
<div class="bar">
  <span style="color:#a7a59e;font-size:0.85rem;">🗺️ Canlı Zihin Haritası / Diyagram</span>
  <button class="btn" onclick="indirSvg()">📥 SVG Olarak İndir</button>
</div>
<div id="wrap"><div id="out">Yükleniyor...</div></div>
<script>
  mermaid.initialize({{ startOnLoad: false, theme: 'dark', securityLevel: 'loose' }});
  const code = {guvenli_js};
  mermaid.render('comolokkoMapSvg', code).then(res => {{
    document.getElementById('out').innerHTML = res.svg;
  }}).catch(err => {{
    document.getElementById('out').innerHTML = '<pre style="color:#fca5a5;">Diyagram sözdizimi hatası: ' + err + '</pre>';
  }});
  function indirSvg() {{
    const svg = document.querySelector('#out svg');
    if (!svg) return;
    const blob = new Blob([svg.outerHTML], {{type:'image/svg+xml'}});
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'comolokko_zihin_haritasi.svg';
    a.click();
  }}
</script>
</body>
</html>
"""


# ==============================================================================
# 5. ÖZEL MİNİ-BOT OLUŞTURUCU ("KENDİ AI'INI YAP & PAYLAŞ" — ?bot=<id>)
# ==============================================================================
def _bot_klasoru() -> Path:
    d = Path(__file__).resolve().parent / "paylasilan_botlar"
    d.mkdir(parents=True, exist_ok=True)
    return d


def ozel_botlari_yukle(uid: str, kok_dizin: Path) -> list[dict]:
    if not str(uid or "").startswith("guest_"):
        try:
            b = bulut_oku(f"ozel_botlar_{uid}")
            if isinstance(b, list):
                return b
        except Exception:
            pass
    p = Path(kok_dizin) / "ozel_botlar.json"
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, list):
                return d
        except Exception:
            pass
    return []


def ozel_bot_kaydet(uid: str, kok_dizin: Path, ad: str, ikon: str, aciklama: str, talimat: str, ornek_soru: str, yazar: str) -> dict:
    bot = {
        "id": uuid.uuid4().hex[:10],
        "ad": ad.strip()[:50],
        "ikon": ikon.strip()[:4] or "🤖",
        "aciklama": aciklama.strip()[:160],
        "talimat": talimat.strip()[:2500],
        "ornek_soru": ornek_soru.strip()[:180],
        "yazar": yazar or "Comolokko Kullanıcısı",
        "tarih": datetime.now().strftime("%d.%m.%Y"),
    }
    liste = ozel_botlari_yukle(uid, kok_dizin)
    liste.insert(0, bot)
    liste = liste[:40]
    p = Path(kok_dizin) / "ozel_botlar.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(liste, ensure_ascii=False, indent=2), encoding="utf-8")
    if not str(uid or "").startswith("guest_"):
        try:
            bulut_yaz(f"ozel_botlar_{uid}", liste)
        except Exception:
            pass
    # Paylaşılabilir kopyayı hem bulut hem yerel klasöre kaydet
    try:
        bulut_yaz(f"paylas_bot_{bot['id']}", bot)
    except Exception:
        pass
    try:
        (_bot_klasoru() / f"{bot['id']}.json").write_text(json.dumps(bot, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    return bot


def paylasilan_bot_yukle(bot_id: str) -> dict | None:
    if not bot_id or not re.match(r"^[a-f0-9]{8,16}$", str(bot_id)):
        return None
    try:
        b = bulut_oku(f"paylas_bot_{bot_id}")
        if isinstance(b, dict) and b.get("talimat"):
            return b
    except Exception:
        pass
    p = _bot_klasoru() / f"{bot_id}.json"
    if p.exists():
        try:
            b = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(b, dict) and b.get("talimat"):
                return b
        except Exception:
            pass
    return None


def ozel_bot_sil(uid: str, kok_dizin: Path, bot_id: str):
    liste = [b for b in ozel_botlari_yukle(uid, kok_dizin) if b.get("id") != bot_id]
    p = Path(kok_dizin) / "ozel_botlar.json"
    p.write_text(json.dumps(liste, ensure_ascii=False, indent=2), encoding="utf-8")
    if not str(uid or "").startswith("guest_"):
        try:
            bulut_yaz(f"ozel_botlar_{uid}", liste)
        except Exception:
            pass
