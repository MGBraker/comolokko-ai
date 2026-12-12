"""
Comolokko AI — Süper Hub Modülü
1) YouTube Ders & Podcast Öğrenme Merkezi (Zaman damgalı özet + 10 kilit not + Quiz aktarımı)
2) Kişisel Ders / Çalışma Programı + Canlı Pomodoro Odak Odası (Rutin hatırlatıcıya 1 tık aktarım)
3) Akademik PDF / Makale / Web Çevirmeni (Yan yana çeviri + Terim sözlüğü + Yönetici özeti)
4) Fotoğraf Stüdyo Araçları (Akıllı Sosyal Medya / Kapak Kırpma & Netleştirme + AI Stil)
5) Canlı Kod Laboratuvarı (Güvenli Python Çalıştırıcı + AI Hata Düzeltici)
6) Forum Topluluğu Özelliği: Kişisel Slash (/) Prompt Kütüphanesi
"""

from __future__ import annotations

import io
import json
import re
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from PIL import Image, ImageEnhance, ImageOps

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
# 1. YOUTUBE DERS & PODCAST ÖĞRENME MERKEZİ
# ==============================================================================
def youtube_ders_paketi_uret(ham_icerik: str, url: str, llm_fn) -> dict | None:
    """YouTube videosundan elde edilen içerik/analizden zaman damgalı özet ve 10 kilit ders notu üretir."""
    if not ham_icerik or not ham_icerik.strip() or llm_fn is None:
        return None
    sistem = (
        "Sen uzman bir akademik ders notu ve video özet editörüsün. Verilen YouTube video içeriğinden YALNIZCA geçerli bir JSON nesnesi üret:\n"
        "{\n"
        '  "baslik": "Video / Ders Başlığı",\n'
        '  "kisa_ozet": "3-4 cümlelik net Türkçe genel özet",\n'
        '  "bolumler": [{"zaman": "00:00", "baslik": "Bölüm başlığı", "ozet": "Kısa açıklama"}],\n'
        '  "kilit_notlar": ["Sınavlık/kritik not 1", "Not 2", "... (8-10 madde)"],\n'
        '  "kavramlar": ["Önemli terim/kavram 1", "Kavram 2", "..."]\n'
        "}\n"
        "Tüm metinler kusursuz Türkçe olsun."
    )
    kullanici = f"YouTube URL: {url}\n\nVİDEO İÇERİĞİ / TRANSKRİPT:\n{ham_icerik[:18000]}"
    try:
        ham = llm_fn([{"role": "system", "content": sistem}, {"role": "user", "content": kullanici}], stream=False, max_tokens=2600)
        return _json_cikar(ham)
    except Exception:
        return None


# ==============================================================================
# 2. KİŞİSEL DERS PROGRAMI & POMODORO ODAK ODASI
# ==============================================================================
def ders_programi_uret(hedef: str, gunluk_saat: float, zayif_dersler: str, baslangic_saati: str, llm_fn) -> dict | None:
    """Hedefe ve zayıf derslere göre haftalık çalışma programı JSON'u üretir."""
    if not hedef or llm_fn is None:
        return None
    sistem = (
        "Sen uzman bir Türkiye sınav koçusun (YKS, KPSS, Üniversite). Kullanıcının hedefine göre gerçekçi, uygulanabilir "
        "7 günlük çalışma programı oluştur ve YALNIZCA geçerli JSON döndür:\n"
        "{\n"
        '  "program_adi": "Program Başlığı",\n'
        '  "strateji_notu": "2-3 cümlelik motivasyon ve çalışma taktiği",\n'
        '  "gunler": [\n'
        '    {"gun": "Pazartesi", "saat": "18:00", "ders": "TYT Matematik", "konu": "Fonksiyonlar + 30 Soru", "sure_dk": 90}\n'
        '  ]\n'
        "}\n"
        "7 günün her biri (Pazartesi..Pazar) için en az 1-2 odak oturumu yaz; `saat` alanını `HH:MM` formatında ver."
    )
    kullanici = (
        f"Hedef Sınav / Amaç: {hedef}\n"
        f"Günlük Ortalama Süre: {gunluk_saat} saat\n"
        f"Zayıf / Öncelikli Dersler: {zayif_dersler or 'Dengeli dağılım'}\n"
        f"Tercih Edilen Başlangıç Saati: {baslangic_saati or '18:00'}"
    )
    try:
        ham = llm_fn([{"role": "system", "content": sistem}, {"role": "user", "content": kullanici}], stream=False, max_tokens=2400)
        return _json_cikar(ham)
    except Exception:
        return None


POMODORO_HTML = """
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  body { margin:0; font-family:Inter,Segoe UI,sans-serif; background:transparent; color:#ececec; }
  .box {
    background:rgba(255,255,255,0.03); border:1px solid rgba(255,255,255,0.1);
    border-radius:18px; padding:22px; text-align:center;
  }
  .modes { display:flex; gap:8px; justify-content:center; flex-wrap:wrap; margin-bottom:14px; }
  .modes button {
    background:rgba(255,255,255,0.06); border:1px solid rgba(255,255,255,0.12);
    color:#d4d2cc; padding:6px 14px; border-radius:99px; cursor:pointer; font-size:0.84rem;
  }
  .modes button.active { background:#d97757; color:#131312; font-weight:700; border-color:#d97757; }
  .timer { font-size:3.6rem; font-weight:800; letter-spacing:2px; margin:8px 0 14px; font-variant-numeric:tabular-nums; color:#f4efe8; }
  .ctrl { display:flex; gap:10px; justify-content:center; flex-wrap:wrap; }
  .ctrl button {
    padding:10px 22px; border-radius:10px; border:none; cursor:pointer; font-weight:700; font-size:0.92rem;
  }
  .start { background:#d97757; color:#131312; }
  .sec { background:rgba(255,255,255,0.08); color:#ececec; border:1px solid rgba(255,255,255,0.14)!important; }
  .stat { margin-top:12px; color:#9c9a94; font-size:0.82rem; }
</style>
</head>
<body>
<div class="box">
  <div class="modes">
    <button id="m25" class="active" onclick="setMode(25,'m25','Odak 25 dk')">🍅 Odak 25 dk</button>
    <button id="m50" onclick="setMode(50,'m50','Derin 50 dk')">🔥 Derin 50 dk</button>
    <button id="m5" onclick="setMode(5,'m5','Kısa Mola 5 dk')">☕ Mola 5 dk</button>
    <button id="m15" onclick="setMode(15,'m15','Uzun Mola 15 dk')">🌿 Mola 15 dk</button>
  </div>
  <div class="timer" id="disp">25:00</div>
  <div class="ctrl">
    <button class="start" id="btnStart" onclick="toggle()">▶ Başlat</button>
    <button class="sec" onclick="resetTimer()">↺ Sıfırla</button>
    <button class="sec" id="btnNoise" onclick="toggleNoise()">🎧 Odak Sesi: Kapalı</button>
  </div>
  <div class="stat" id="stat">Tamamlanan Pomodoro: 0 • Durum: Hazır</div>
</div>
<script>
  let total = 25 * 60, left = total, timer = null, done = 0, label = 'Odak 25 dk';
  let audioCtx = null, noiseNode = null, noiseOn = false;
  function fmt(s) {
    const m = String(Math.floor(s / 60)).padStart(2, '0');
    const sc = String(s % 60).padStart(2, '0');
    return m + ':' + sc;
  }
  function render() {
    document.getElementById('disp').textContent = fmt(left);
    document.getElementById('stat').textContent = 'Tamamlanan Pomodoro: ' + done + ' • Mod: ' + label;
  }
  function chime() {
    try {
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      [523.25, 659.25, 783.99].forEach((f, i) => {
        const o = ctx.createOscillator(), g = ctx.createGain();
        o.type = 'sine'; o.frequency.value = f;
        g.gain.setValueAtTime(0.001, ctx.currentTime + i * 0.2);
        g.gain.exponentialRampToValueAtTime(0.18, ctx.currentTime + i * 0.2 + 0.04);
        g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + i * 0.2 + 0.45);
        o.connect(g); g.connect(ctx.destination);
        o.start(ctx.currentTime + i * 0.2); o.stop(ctx.currentTime + i * 0.2 + 0.48);
      });
    } catch(e) {}
  }
  function setMode(mins, id, lbl) {
    if (timer) { clearInterval(timer); timer = null; document.getElementById('btnStart').textContent = '▶ Başlat'; }
    total = mins * 60; left = total; label = lbl;
    ['m25','m50','m5','m15'].forEach(k => document.getElementById(k).classList.remove('active'));
    document.getElementById(id).classList.add('active');
    render();
  }
  function toggle() {
    if (timer) {
      clearInterval(timer); timer = null;
      document.getElementById('btnStart').textContent = '▶ Devam Et';
    } else {
      document.getElementById('btnStart').textContent = '⏸ Duraklat';
      timer = setInterval(() => {
        left--;
        if (left <= 0) {
          clearInterval(timer); timer = null; left = 0; done++;
          document.getElementById('btnStart').textContent = '▶ Başlat';
          chime();
        }
        render();
      }, 1000);
    }
  }
  function resetTimer() {
    if (timer) { clearInterval(timer); timer = null; }
    left = total;
    document.getElementById('btnStart').textContent = '▶ Başlat';
    render();
  }
  function toggleNoise() {
    const btn = document.getElementById('btnNoise');
    if (!noiseOn) {
      try {
        audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
        const bufSize = 2 * audioCtx.sampleRate;
        const buf = audioCtx.createBuffer(1, bufSize, audioCtx.sampleRate);
        const out = buf.getChannelData(0);
        let b0=0,b1=0,b2=0;
        for (let i = 0; i < bufSize; i++) {
          const w = Math.random() * 2 - 1;
          b0 = 0.99765 * b0 + w * 0.099046;
          b1 = 0.96300 * b1 + w * 0.2965164;
          b2 = 0.57000 * b2 + w * 1.0526913;
          out[i] = (b0 + b1 + b2 + w * 0.1848) * 0.025;
        }
        noiseNode = audioCtx.createBufferSource();
        noiseNode.buffer = buf; noiseNode.loop = true;
        noiseNode.connect(audioCtx.destination); noiseNode.start();
        noiseOn = true; btn.textContent = '🎧 Odak Sesi: Açık';
      } catch(e) {}
    } else {
      try { if (noiseNode) noiseNode.stop(); } catch(e) {}
      noiseOn = false; btn.textContent = '🎧 Odak Sesi: Kapalı';
    }
  }
  render();
</script>
</body>
</html>
"""


# ==============================================================================
# 3. AKADEMİK PDF / MAKALE / WEB ÇEVİRMENİ
# ==============================================================================
def belge_cevir_ve_sozluk_uret(kaynak_metin: str, hedef_dil: str, llm_fn) -> dict | None:
    """Akademik/teknik metni hedef dile akıcı çevirir, özet ve terim sözlüğü çıkarır."""
    if not kaynak_metin or not kaynak_metin.strip() or llm_fn is None:
        return None
    sistem = (
        f"Sen uzman bir akademik ve teknik çevirmensin. Verilen metni **{hedef_dil}** diline anlam bütünlüğünü ve akademik üslubu koruyarak "
        "kusursuz çevir. YALNIZCA geçerli bir JSON nesnesi döndür:\n"
        "{\n"
        '  "yonetici_ozeti": "Hedef dilde 2-3 cümlelik net özet",\n'
        '  "ceviri": "Tam, doğal ve akıcı çeviri metni",\n'
        '  "terim_sozlugu": [{"orijinal": "Term", "karsilik": "Karşılığı", "aciklama": "Kısa açıklama"}]\n'
        "}"
    )
    try:
        ham = llm_fn(
            [{"role": "system", "content": sistem}, {"role": "user", "content": kaynak_metin.strip()[:14000]}],
            stream=False,
            max_tokens=3600,
        )
        return _json_cikar(ham)
    except Exception:
        return None


# ==============================================================================
# 4. FOTOĞRAF STÜDYO ARAÇLARI (AKILLI KIRPMA, BOYUTLANDIRMA & NETLEŞTİRME)
# ==============================================================================
SOSYAL_PRESETLER = {
    "YouTube Kapak (16:9 • 1280×720)": (1280, 720),
    "Instagram Kare (1:1 • 1080×1080)": (1080, 1080),
    "Reels / TikTok / Shorts (9:16 • 1080×1920)": (1080, 1920),
    "LinkedIn / Profil Portre (1:1 • 800×800)": (800, 800),
    "X / Twitter Banner (3:1 • 1500×500)": (1500, 500),
}


def fotograf_sosyal_hazirla(pil_img: Image.Image, preset_ad: str, netlik: float = 1.15, kontrast: float = 1.05, parlaklik: float = 1.0) -> bytes:
    """Fotoğrafı seçilen sosyal medya oranına ortadan akıllı kırpar, netleştirir ve PNG bytes döndürür."""
    w, h = SOSYAL_PRESETLER.get(preset_ad, (1080, 1080))
    img = ImageOps.fit(pil_img.convert("RGB"), (w, h), method=Image.Resampling.LANCZOS)
    if abs(netlik - 1.0) > 0.01:
        img = ImageEnhance.Sharpness(img).enhance(float(netlik))
    if abs(kontrast - 1.0) > 0.01:
        img = ImageEnhance.Contrast(img).enhance(float(kontrast))
    if abs(parlaklik - 1.0) > 0.01:
        img = ImageEnhance.Brightness(img).enhance(float(parlaklik))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# ==============================================================================
# 5. CANLI KOD LABORATUVARI (GÜVENLİ PYTHON ÇALIŞTIRICI + AI HATA DÜZELTİCİ)
# ==============================================================================
_YASAK_PY_KALIPLARI = (
    r"\bimport\s+(?:os|sys|subprocess|shutil|socket|urllib|requests|http|ftplib|ctypes|pathlib|pty|signal)\b",
    r"\bfrom\s+(?:os|sys|subprocess|shutil|socket|urllib|requests|http|ctypes|pathlib)\b",
    r"\b(?:__import__|eval|exec|open|compile|globals|locals|getattr|setattr|delattr|breakpoint)\s*\(",
)


def guvenli_python_calistir(kod: str, timeout_sn: int = 6) -> dict:
    """Kullanıcı Python kodunu tehlikeli sistem/ağ çağrılarını engelleyerek izole alt süreçte çalıştırır."""
    temiz = str(kod or "").strip()
    if not temiz:
        return {"ok": False, "stdout": "", "stderr": "Çalıştırılacak kod boş."}
    if len(temiz) > 12000:
        return {"ok": False, "stdout": "", "stderr": "Kod 12.000 karakter güvenlik sınırını aşıyor."}
    for pat in _YASAK_PY_KALIPLARI:
        if re.search(pat, temiz):
            return {
                "ok": False,
                "stdout": "",
                "stderr": "🛡️ Güvenlik kalkanı: Sistem, dosya veya ağ erişimi içeren modüller (os, subprocess, open, socket vb.) kum havuzunda engellendi. Algoritma, matematik, veri işleme ve Python standart mantık kodlarını güvenle çalıştırabilirsin!",
            }
    with tempfile.NamedTemporaryFile("w", suffix=".py", encoding="utf-8", delete=False) as tf:
        tf.write(temiz)
        tmp_py = tf.name
    try:
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", "-I", tmp_py],
            capture_output=True,
            text=True,
            timeout=timeout_sn,
            encoding="utf-8",
            errors="replace",
        )
        return {
            "ok": proc.returncode == 0,
            "stdout": (proc.stdout or "")[:8000],
            "stderr": (proc.stderr or "")[:4000],
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "stdout": "", "stderr": f"⏱️ Zaman aşımı ({timeout_sn} sn): Sonsuz döngü olabilir."}
    except Exception as e:
        return {"ok": False, "stdout": "", "stderr": str(e)}
    finally:
        try:
            Path(tmp_py).unlink(missing_ok=True)
        except Exception:
            pass


def kod_ai_duzelt_veya_acikla(kod: str, hata_metni: str, dil: str, islem: str, llm_fn) -> str:
    if not kod or llm_fn is None:
        return ""
    sistem = (
        f"Sen kıdemli bir {dil} yazılım mühendisisin. Türkçe, net ve doğrudan yanıt ver. "
        "Hata düzeltme istendiyse önce hatanın kök nedenini 1-2 cümlede açıkla, hemen ardından eksiksiz çalışan düzeltilmiş kodu tek kod bloğunda ver."
    )
    usr = f"İşlem: {islem}\nDil: {dil}\n\nKOD:\n```{dil.lower()}\n{kod[:9000]}\n```"
    if hata_metni:
        usr += f"\n\nALINAN HATA ÇIKTISI:\n```\n{hata_metni[:2000]}\n```"
    try:
        return str(llm_fn([{"role": "system", "content": sistem}, {"role": "user", "content": usr}], stream=False, max_tokens=2200) or "").strip()
    except Exception:
        return ""


# ==============================================================================
# 6. FORUM TOPLULUĞU ÖZELLİĞİ: KİŞİSEL SLASH (/) PROMPT KÜTÜPHANESİ
# ==============================================================================
VARSAYILAN_SLASH_KOMUTLARI = {
    "/ozet": "Aşağıdaki metni en önemli noktaları kaçırmadan 5-7 net Türkçe maddede özetle:\n\n{girdi}",
    "/kod": "Aşağıdaki isteği temiz, açıklamalı, hatasız ve en iyi pratiklere uygun kod olarak yaz:\n\n{girdi}",
    "/cevir": "Aşağıdaki metni doğal, akıcı ve anlam kaybı olmadan Türkçeye (Türkçeyse İngilizceye) çevir:\n\n{girdi}",
    "/duzelt": "Aşağıdaki metindeki yazım, noktalama ve anlatım bozukluklarını düzeltip daha akıcı ve profesyonel halini ver:\n\n{girdi}",
    "/sinav": "Aşağıdaki konu hakkında 5 adet ÖSYM/üniversite düzeyinde çoktan seçmeli soru ve sonunda cevap anahtarı + kısa çözümleri hazırla:\n\n{girdi}",
    "/karsilastir": "Aşağıdaki seçenekleri artıları, eksileri ve net bir kazanan önerisiyle Markdown tablosunda karşılaştır:\n\n{girdi}",
}


def _slash_dosya(kok_dizin: Path) -> Path:
    d = Path(kok_dizin)
    d.mkdir(parents=True, exist_ok=True)
    return d / "slash_promptlar.json"


def slash_promptlari_yukle(uid: str, kok_dizin: Path) -> list[dict]:
    if not str(uid or "").startswith("guest_"):
        try:
            b = bulut_oku(f"slash_prompt_{uid}")
            if isinstance(b, list):
                return b
        except Exception:
            pass
    p = _slash_dosya(kok_dizin)
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, list):
                return d
        except Exception:
            pass
    return []


def slash_promptlari_kaydet(uid: str, kok_dizin: Path, liste: list[dict]):
    temiz = liste[:50]
    try:
        _slash_dosya(kok_dizin).write_text(json.dumps(temiz, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    if not str(uid or "").startswith("guest_"):
        try:
            bulut_yaz(f"slash_prompt_{uid}", temiz)
        except Exception:
            pass


def slash_prompt_ekle(uid: str, kok_dizin: Path, komut: str, sablon: str, aciklama: str = "") -> dict:
    k = komut.strip().lower()
    if not k.startswith("/"):
        k = "/" + k
    k = re.sub(r"[^/a-z0-9_-]", "", k)[:24] or "/ozel"
    liste = [x for x in slash_promptlari_yukle(uid, kok_dizin) if x.get("komut") != k]
    yeni = {"id": uuid.uuid4().hex[:8], "komut": k, "sablon": sablon.strip()[:1500], "aciklama": aciklama.strip()[:120]}
    liste.insert(0, yeni)
    slash_promptlari_kaydet(uid, kok_dizin, liste)
    return yeni


def slash_prompt_sil(uid: str, kok_dizin: Path, pid: str):
    liste = [x for x in slash_promptlari_yukle(uid, kok_dizin) if x.get("id") != pid]
    slash_promptlari_kaydet(uid, kok_dizin, liste)


def slash_komutu_genislet(kullanici_girdisi: str, uid: str, kok_dizin: Path) -> tuple[str, str | None]:
    """Mesaj '/ozet ...' gibi bir slash komutuyla başlıyorsa ilgili şablona açar."""
    s = str(kullanici_girdisi or "").strip()
    if not s.startswith("/"):
        return s, None
    parcalar = s.split(None, 1)
    komut = parcalar[0].lower()
    arg = parcalar[1].strip() if len(parcalar) > 1 else ""

    # Önce kullanıcının kendi özel slash komutlarına bak
    for ozel in slash_promptlari_yukle(uid, kok_dizin):
        if ozel.get("komut") == komut:
            sab = ozel.get("sablon", "")
            genis = sab.replace("{girdi}", arg) if "{girdi}" in sab else (f"{sab}\n\n{arg}" if arg else sab)
            return genis, komut

    # Yerleşik slash komutları
    if komut in VARSAYILAN_SLASH_KOMUTLARI and arg:
        return VARSAYILAN_SLASH_KOMUTLARI[komut].format(girdi=arg), komut
    return s, None
