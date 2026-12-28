"""
Comolokko AI — Akıllı Araçlar Modülü
1) İleri Zamanlı & Rutin Hatırlatıcı / Görev Motoru (Doğal Türkçe + UTC+3 + E-posta/Tarayıcı Bildirimi)
2) Ürün Fiyat Takip & Değişim Geçmişi Motoru
3) Akıllı Excel/CSV KPI + IQR Anomali Analisti
4) Kariyer & Günlük Hayat Araçları (CV ATS Puanlayıcı, Resmi Dilekçe/Mail, İngilizce Koç)
"""

from __future__ import annotations

import html
import json
import os
import re
import smtplib
import ssl
import uuid
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

from bulut_db import bulut_oku, bulut_yaz

TR_TZ = timezone(timedelta(hours=3))


def tr_simdi() -> datetime:
    """Bulut (UTC) veya yerel fark etmeksizin daima Türkiye saatini (UTC+3) döndürür."""
    return datetime.now(TR_TZ)


def _tr_kucuk(s: str) -> str:
    return str(s or "").replace("I", "ı").replace("İ", "i").lower()


def _misafir_mi(uid: str) -> bool:
    return str(uid or "").startswith("guest_")


def _secret_oku(ad: str) -> str:
    v = os.environ.get(ad, "").strip()
    if v:
        return v
    try:
        import streamlit as st
        sv = st.secrets.get(ad, "")
        if sv and str(sv).strip():
            return str(sv).strip()
    except Exception:
        pass
    return ""


# ==============================================================================
# 1. İLERİ ZAMANLI & RUTİN HATIRLATICI / GÖREV MOTORU
# ==============================================================================
_GUN_MAP = {
    "pazartesi": 0, "pzt": 0,
    "salı": 1, "sali": 1,
    "çarşamba": 2, "carsamba": 2, "çrş": 2,
    "perşembe": 3, "persembe": 3, "prş": 3,
    "cuma": 4,
    "cumartesi": 5, "cmt": 5,
    "pazar": 6, "paz": 6,
}

_TEKRAR_ETIKET = {
    "tek": "Tek Seferlik",
    "gunluk": "Her Gün",
    "hafta_ici": "Hafta İçi Her Gün",
    "haftalik": "Haftalık",
    "saatlik": "Periyodik (Saat)",
    "dakikalik": "Periyodik (Dakika)",
}


def hatirlatici_istegi_mi(metin: str) -> bool:
    """Kullanıcı mesajı bir hatırlatıcı, alarm veya rutin görev komutu mu?"""
    m = _tr_kucuk(metin or "").strip()
    if len(m) < 6 or len(m) > 360:
        return False
    # Soru / genel bilgi cümlelerini ele (örn. "hatırlatıcı uygulama öner", "rutin nedir")
    if any(k in m for k in ["uygulama öner", "nedir", "nasıl yapılır", "kod yaz", "html", "python"]):
        return False
    eylem_var = any(k in m for k in [
        "hatırlat", "hatirlat", "anımsat", "animsat", "unutturma",
        "alarm kur", "zamanlayıcı kur", "zamanlayici kur", "bildir",
        "rutin ekle", "rutin oluştur", "rutin olustur", "görev zamanla",
        "gorev zamanla", "haber ver", "uyar beni", "beni uyar",
    ])
    zaman_var = bool(
        re.search(
            r"\b(\d+\s*(?:sn|saniye|dk|dakika|saat|gün|gun|hafta)\s*sonra"
            r"|yarım\s+saat\s+sonra|yarim\s+saat\s+sonra"
            r"|her\s+(?:gün|gun|sabah|akşam|aksam|gece|hafta|pazartesi|salı|sali|çarşamba|carsamba|perşembe|persembe|cuma|cumartesi|pazar|\d+\s*(?:saat(?:te)?|dakika(?:da)?|dk))"
            r"|hafta\s+içi|hafta\s+ici"
            r"|yarın|yarin|bugün|bugun"
            r"|saat\s+\d{1,2}(?:[:.]\d{2})?|\b\d{1,2}[:.]\d{2}\b"
            r"|\d{1,2}[./]\d{1,2}[./]\d{4})\b",
            m,
        )
    )
    return eylem_var and zaman_var


def _gorev_basligi_temizle(ham_metin: str) -> str:
    """Zaman ve emir kalıplarını soyup temiz görev metni çıkarır."""
    s = str(ham_metin or "").strip()
    kaliplar = [
        r"\b\d+\s*(?:saniye|sn|dakika|dk|saat|gün|gun|hafta)\s*sonra\b",
        r"\b(?:yarım|yarim)\s+saat\s+sonra\b",
        r"\bher\s+\d+\s*(?:saatte|saat|dakikada|dakika|dk)\s*(?:bir)?\b",
        r"\bhafta\s+(?:içi|ici)\s*(?:her\s+(?:gün|gun))?\b",
        r"\bher\s+(?:gün|gun|sabah|akşam|aksam|gece|hafta|pazartesi|salı|sali|çarşamba|carsamba|perşembe|persembe|cuma|cumartesi|pazar)\b",
        r"\b(?:yarın|yarin|bugün|bugun)\s*(?:sabah|akşam|aksam|öğlen|oglen|gece)?\b",
        r"\b\d{1,2}[./]\d{1,2}[./]\d{4}\b",
        r"\b(?:saat\s*)?\d{1,2}[:.]\d{2}(?:'?(?:da|de|ta|te))?\b",
        r"\bsaat\s+\d{1,2}(?:'?(?:da|de|ta|te))?\b",
        r"\b(?:bana|beni|lütfen|lutfen|kral|kanka|comolokko|ai)\b",
        r"\b(?:hatırlat(?:ır\s*mısın|ir\s*misin|sana|abilir\s*misin)?|hatirlat(?:ir\s*misin|sana)?|anımsat|animsat|unutturma|haber\s+ver|uyar|bildir|alarm\s+kur|rutin\s+ekle|rutin\s+oluştur|rutin\s+olustur|görev\s+ekle|gorev\s+ekle|zamanla)\b",
    ]
    for kp in kaliplar:
        s = re.sub(kp, " ", s, flags=re.IGNORECASE)
    s = re.sub(r"[\"'?!,;]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" -.:'")
    if not s:
        return "Zamanlanmış Hatırlatma"
    ilk_h = "İ" if s[0] == "i" else ("I" if s[0] == "ı" else s[0].upper())
    return ilk_h + s[1:]


def hatirlatici_istegi_coz(metin: str, simdi: datetime | None = None) -> dict | None:
    """
    Doğal Türkçe komutu yapılandırılmış hatırlatıcı/rutin sözlüğüne çevirir.
    Dönüş: {baslik, hedef_dt, hedef_ts, tekrar, tekrar_aralik_dk, gun_idx, etiket}
    """
    if not hatirlatici_istegi_mi(metin):
        return None
    now = simdi or tr_simdi()
    m = _tr_kucuk(metin)

    tekrar = "tek"
    tekrar_aralik_dk = 0
    gun_idx: int | None = None
    hedef_dt: datetime | None = None

    # 1) Periyodik "her X saatte/dakikada bir"
    m_per = re.search(r"her\s+(\d+)\s*(saat(?:te)?|dakika(?:da)?|dk)\s*(?:bir)?", m)
    if m_per:
        n = max(1, int(m_per.group(1)))
        birim = m_per.group(2)
        if birim.startswith("saat"):
            tekrar = "saatlik"
            tekrar_aralik_dk = n * 60
            hedef_dt = now + timedelta(hours=n)
        else:
            tekrar = "dakikalik"
            tekrar_aralik_dk = n
            hedef_dt = now + timedelta(minutes=n)

    # 2) Göreceli süre ("1 saat 30 dakika sonra", "20 dk sonra", "yarım saat sonra", "15 saniye sonra", "3 gün sonra")
    if hedef_dt is None:
        if re.search(r"(?:yarım|yarim)\s+saat\s+sonra", m):
            hedef_dt = now + timedelta(minutes=30)
        else:
            toplam_sn = 0
            for m_rel in re.finditer(r"(\d+)\s*(saniye|sn|dakika|dk|saat|gün|gun|hafta)", m):
                val = int(m_rel.group(1))
                u = m_rel.group(2)
                if "sonra" in m[m_rel.end() : m_rel.end() + 24] or "sonra" in m:
                    if u in ("saniye", "sn"):
                        toplam_sn += val
                    elif u in ("dakika", "dk"):
                        toplam_sn += val * 60
                    elif u == "saat":
                        toplam_sn += val * 3600
                    elif u in ("gün", "gun"):
                        toplam_sn += val * 86400
                    elif u == "hafta":
                        toplam_sn += val * 7 * 86400
            if toplam_sn > 0 and "sonra" in m:
                hedef_dt = now + timedelta(seconds=toplam_sn)

    # 3) Saat & tarih veya tekrarlı rutin ("her gün 21:00", "hafta içi 08:00", "her pazartesi 09:00", "yarın 08:30", "15.12.2026 10:00")
    if hedef_dt is None:
        saat, dakika = None, 0
        m_hm = re.search(r"\b(\d{1,2})[:.](\d{2})\b", m)
        if m_hm:
            saat = int(m_hm.group(1))
            dakika = int(m_hm.group(2))
        else:
            m_h = re.search(r"\bsaat\s+(\d{1,2})\b", m)
            if m_h:
                saat = int(m_h.group(1))
                dakika = 0

        if saat is None:
            if "sabah" in m:
                saat, dakika = 8, 30
            elif "öğlen" in m or "oglen" in m:
                saat, dakika = 12, 30
            elif "akşam" in m or "aksam" in m:
                saat, dakika = 20, 0
            elif "gece" in m:
                saat, dakika = 22, 30
            else:
                saat, dakika = 9, 0

        saat = max(0, min(23, saat))
        dakika = max(0, min(59, dakika))

        # Kesin tarih (GG.AA.YYYY)
        m_dt = re.search(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4})\b", m)
        if m_dt:
            try:
                hedef_dt = datetime(
                    int(m_dt.group(3)), int(m_dt.group(2)), int(m_dt.group(1)),
                    saat, dakika, 0, tzinfo=TR_TZ,
                )
            except ValueError:
                hedef_dt = None

        if hedef_dt is None:
            if "hafta içi" in m or "hafta ici" in m:
                tekrar = "hafta_ici"
                aday = now.replace(hour=saat, minute=dakika, second=0, microsecond=0)
                if aday <= now:
                    aday += timedelta(days=1)
                while aday.weekday() >= 5:
                    aday += timedelta(days=1)
                hedef_dt = aday
            elif re.search(r"her\s+(?:gün|gun|sabah|akşam|aksam|gece)", m):
                tekrar = "gunluk"
                aday = now.replace(hour=saat, minute=dakika, second=0, microsecond=0)
                if aday <= now:
                    aday += timedelta(days=1)
                hedef_dt = aday
            else:
                # Haftanın belirli günü ("her pazartesi" veya "pazartesi")
                for g_ad, g_no in _GUN_MAP.items():
                    if re.search(rf"\b{g_ad}\b", m):
                        gun_idx = g_no
                        if "her " in m:
                            tekrar = "haftalik"
                        gun_fark = (g_no - now.weekday()) % 7
                        aday = (now + timedelta(days=gun_fark)).replace(hour=saat, minute=dakika, second=0, microsecond=0)
                        if aday <= now:
                            aday += timedelta(days=7)
                        hedef_dt = aday
                        break

        if hedef_dt is None:
            if "yarın" in m or "yarin" in m:
                hedef_dt = (now + timedelta(days=1)).replace(hour=saat, minute=dakika, second=0, microsecond=0)
            else:
                aday = now.replace(hour=saat, minute=dakika, second=0, microsecond=0)
                if aday <= now:
                    aday += timedelta(days=1)
                hedef_dt = aday

    if hedef_dt is None:
        return None

    baslik = _gorev_basligi_temizle(metin)
    etiket = _TEKRAR_ETIKET.get(tekrar, "Tek Seferlik")
    if tekrar == "saatlik" and tekrar_aralik_dk:
        etiket = f"Her {tekrar_aralik_dk // 60} Saatte Bir"
    elif tekrar == "dakikalik" and tekrar_aralik_dk:
        etiket = f"Her {tekrar_aralik_dk} Dakikada Bir"

    return {
        "baslik": baslik,
        "hedef_dt": hedef_dt,
        "hedef_ts": int(hedef_dt.timestamp()),
        "hedef_str": hedef_dt.strftime("%d.%m.%Y %H:%M:%S" if (hedef_dt - now).total_seconds() < 120 else "%d.%m.%Y %H:%M"),
        "tekrar": tekrar,
        "tekrar_aralik_dk": tekrar_aralik_dk,
        "gun_idx": gun_idx,
        "etiket": etiket,
    }


_HATIRLATICI_CACHE: dict[str, tuple[float, list[dict]]] = {}
_HATIRLATICI_CACHE_TTL = 30.0


def _hatirlatici_dosya(kok_dizin: Path) -> Path:
    d = Path(kok_dizin)
    d.mkdir(parents=True, exist_ok=True)
    return d / "hatirlaticilar.json"


def hatirlaticilari_yukle(uid: str, kok_dizin: Path, zorla_yenile: bool = False) -> list[dict]:
    import time as _t
    simdi_ts = _t.monotonic()
    if not zorla_yenile and uid in _HATIRLATICI_CACHE:
        ts, cached = _HATIRLATICI_CACHE[uid]
        if (simdi_ts - ts) < _HATIRLATICI_CACHE_TTL:
            return [dict(x) for x in cached]
    sonuc = None
    if not _misafir_mi(uid):
        try:
            b = bulut_oku(f"hatirlatici_{uid}")
            if isinstance(b, list):
                sonuc = b
        except Exception:
            pass
    if sonuc is None:
        p = _hatirlatici_dosya(kok_dizin)
        if p.exists():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(d, list):
                    sonuc = d
            except Exception:
                pass
    if sonuc is None:
        sonuc = []
    _HATIRLATICI_CACHE[uid] = (simdi_ts, [dict(x) for x in sonuc])
    return sonuc


def hatirlaticilari_kaydet(uid: str, kok_dizin: Path, liste: list[dict]):
    import threading as _th
    import time as _t
    temiz = [dict(x) for x in liste[:100]]
    _HATIRLATICI_CACHE[uid] = (_t.monotonic(), temiz)
    try:
        _hatirlatici_dosya(kok_dizin).write_text(json.dumps(temiz, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    if not _misafir_mi(uid):
        def _bg_yaz(u=uid, data=temiz):
            try:
                bulut_yaz(f"hatirlatici_{u}", data)
            except Exception:
                pass
        _th.Thread(target=_bg_yaz, daemon=True).start()


def hatirlatici_ekle(
    uid: str,
    kok_dizin: Path,
    baslik: str,
    hedef_ts: int,
    tekrar: str = "tek",
    tekrar_aralik_dk: int = 0,
    gun_idx: int | None = None,
    eposta_bildir: bool = False,
    notlar: str = "",
) -> dict:
    liste = hatirlaticilari_yukle(uid, kok_dizin)
    hedef_dt = datetime.fromtimestamp(int(hedef_ts), tz=TR_TZ)
    etiket = _TEKRAR_ETIKET.get(tekrar, "Tek Seferlik")
    if tekrar == "saatlik" and tekrar_aralik_dk:
        etiket = f"Her {max(1, tekrar_aralik_dk // 60)} Saatte Bir"
    elif tekrar == "dakikalik" and tekrar_aralik_dk:
        etiket = f"Her {max(1, tekrar_aralik_dk)} Dakikada Bir"

    yeni = {
        "id": uuid.uuid4().hex[:8],
        "baslik": str(baslik or "Hatırlatma").strip()[:160],
        "notlar": str(notlar or "").strip()[:300],
        "hedef_ts": int(hedef_ts),
        "hedef_str": hedef_dt.strftime("%d.%m.%Y %H:%M"),
        "tekrar": tekrar,
        "tekrar_aralik_dk": int(tekrar_aralik_dk or 0),
        "gun_idx": gun_idx,
        "etiket": etiket,
        "durum": "aktif",  # aktif | tetiklendi | tamamlandi | duraklatildi
        "eposta_bildir": bool(eposta_bildir),
        "olusturma": tr_simdi().strftime("%d.%m.%Y %H:%M"),
        "son_tetikleme": "",
    }
    liste.insert(0, yeni)
    hatirlaticilari_kaydet(uid, kok_dizin, liste)
    return yeni


def _sonraki_tekrar_ts(gorev: dict, ref_ts: int) -> int | None:
    tekrar = gorev.get("tekrar", "tek")
    if tekrar == "tek":
        return None
    eski = datetime.fromtimestamp(int(gorev.get("hedef_ts", ref_ts)), tz=TR_TZ)
    now = datetime.fromtimestamp(ref_ts, tz=TR_TZ)
    if tekrar == "gunluk":
        nxt = eski + timedelta(days=1)
        while nxt <= now:
            nxt += timedelta(days=1)
        return int(nxt.timestamp())
    if tekrar == "hafta_ici":
        nxt = eski + timedelta(days=1)
        while nxt <= now or nxt.weekday() >= 5:
            nxt += timedelta(days=1)
        return int(nxt.timestamp())
    if tekrar == "haftalik":
        nxt = eski + timedelta(days=7)
        while nxt <= now:
            nxt += timedelta(days=7)
        return int(nxt.timestamp())
    if tekrar in ("saatlik", "dakikalik"):
        aralik = max(1, int(gorev.get("tekrar_aralik_dk") or (60 if tekrar == "saatlik" else 15)))
        nxt = eski + timedelta(minutes=aralik)
        while nxt <= now:
            nxt += timedelta(minutes=aralik)
        return int(nxt.timestamp())
    return None


def _hatirlatici_eposta_gonder(hedef_eposta: str, gorev: dict) -> bool:
    """SMTP yapılandırılmışsa vadesi gelen hatırlatıcıyı e-posta ile de bildirir."""
    if not hedef_eposta or "@" not in hedef_eposta or hedef_eposta.endswith(".local"):
        return False
    smtp_user = _secret_oku("SMTP_USER")
    smtp_pass = _secret_oku("SMTP_PASS")
    if not (smtp_user and smtp_pass):
        return False
    smtp_host = _secret_oku("SMTP_HOST") or "smtp.gmail.com"
    smtp_port = int(_secret_oku("SMTP_PORT") or "465")
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"⏰ Comolokko AI Hatırlatma: {gorev.get('baslik', '')[:70]}"
        msg["From"] = f"Comolokko AI <{smtp_user}>"
        msg["To"] = hedef_eposta
        baslik_e = html.escape(gorev.get("baslik", ""))
        etiket_e = html.escape(gorev.get("etiket", "Tek Seferlik"))
        html_body = (
            f"<div style='font-family:Segoe UI,Arial,sans-serif;background:#131312;color:#ececec;padding:24px;border-radius:14px;'>"
            f"<div style='color:#d97757;font-size:13px;font-weight:700;'>✦ COMOLOKKO AI HATIRLATICI</div>"
            f"<h2 style='margin:10px 0 8px 0;color:#ffffff;'>⏰ {baslik_e}</h2>"
            f"<p style='color:#b5b3ac;'>Planlanan zaman geldi! ({etiket_e})</p>"
            f"<a href='https://comolokko-ai.streamlit.app/' style='display:inline-block;margin-top:12px;background:#d97757;color:#131312;padding:10px 18px;border-radius:10px;text-decoration:none;font-weight:700;'>Comolokko AI'ı Aç →</a>"
            f"</div>"
        )
        msg.attach(MIMEText(f"Comolokko AI Hatırlatma: {gorev.get('baslik', '')}", "plain", "utf-8"))
        msg.attach(MIMEText(html_body, "html", "utf-8"))
        ctx = ssl.create_default_context()
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, context=ctx, timeout=8) as s:
                s.login(smtp_user, smtp_pass)
                s.sendmail(smtp_user, [hedef_eposta], msg.as_string())
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=8) as s:
                s.starttls(context=ctx)
                s.login(smtp_user, smtp_pass)
                s.sendmail(smtp_user, [hedef_eposta], msg.as_string())
        return True
    except Exception:
        return False


def vadesi_gelenleri_kontrol_et(uid: str, kok_dizin: Path, kullanici_eposta: str = "") -> list[dict]:
    """Vadesi gelmiş aktif hatırlatıcıları yakalar, rutinleri bir sonraki zamana ilerletir."""
    liste = hatirlaticilari_yukle(uid, kok_dizin)
    now_ts = int(tr_simdi().timestamp())
    tetiklenenler = []
    degisti = False

    for g in liste:
        if g.get("durum") != "aktif":
            continue
        if int(g.get("hedef_ts", 0)) <= now_ts:
            tetiklenenler.append(dict(g))
            g["son_tetikleme"] = tr_simdi().strftime("%d.%m.%Y %H:%M")
            if g.get("eposta_bildir") and kullanici_eposta:
                _hatirlatici_eposta_gonder(kullanici_eposta, g)
            sonraki = _sonraki_tekrar_ts(g, now_ts)
            if sonraki:
                g["hedef_ts"] = sonraki
                g["hedef_str"] = datetime.fromtimestamp(sonraki, tz=TR_TZ).strftime("%d.%m.%Y %H:%M")
            else:
                g["durum"] = "tetiklendi"
            degisti = True

    if degisti:
        hatirlaticilari_kaydet(uid, kok_dizin, liste)
    return tetiklenenler


def hatirlatici_sil(uid: str, kok_dizin: Path, gorev_id: str):
    liste = [g for g in hatirlaticilari_yukle(uid, kok_dizin) if g.get("id") != gorev_id]
    hatirlaticilari_kaydet(uid, kok_dizin, liste)


def hatirlatici_durum_guncelle(uid: str, kok_dizin: Path, gorev_id: str, yeni_durum: str):
    liste = hatirlaticilari_yukle(uid, kok_dizin)
    for g in liste:
        if g.get("id") == gorev_id:
            g["durum"] = yeni_durum
            break
    hatirlaticilari_kaydet(uid, kok_dizin, liste)


# ==============================================================================
# 2. ÜRÜN FİYAT TAKİP & DEĞİŞİM GEÇMİŞİ MOTORU
# ==============================================================================
def _fiyat_takip_dosya(kok_dizin: Path) -> Path:
    d = Path(kok_dizin)
    d.mkdir(parents=True, exist_ok=True)
    return d / "fiyat_takip.json"


def fiyat_takip_yukle(uid: str, kok_dizin: Path) -> list[dict]:
    if not _misafir_mi(uid):
        try:
            b = bulut_oku(f"fiyat_takip_{uid}")
            if isinstance(b, list):
                return b
        except Exception:
            pass
    p = _fiyat_takip_dosya(kok_dizin)
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, list):
                return d
        except Exception:
            pass
    return []


def fiyat_takip_kaydet(uid: str, kok_dizin: Path, liste: list[dict]):
    temiz = liste[:60]
    try:
        _fiyat_takip_dosya(kok_dizin).write_text(json.dumps(temiz, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    if not _misafir_mi(uid):
        try:
            bulut_yaz(f"fiyat_takip_{uid}", temiz)
        except Exception:
            pass


def _tl_cevir(s: str) -> float | None:
    c = re.sub(r"[^0-9.,]", "", str(s or "")).strip(".,")
    if not c:
        return None
    try:
        if "." in c and "," in c:
            c = c.replace(".", "").replace(",", ".")
        elif "," in c:
            c = c.replace(",", ".")
        elif c.count(".") == 1 and len(c.split(".")[1]) == 3:
            c = c.replace(".", "")
        v = float(c)
        return v if v > 0 else None
    except Exception:
        return None


def yanittan_en_ucuz_urun_cikar(yanit_metni: str, sorgu: str = "") -> dict | None:
    """Sohbetteki fiyat tablosundan veya metinden takip edilecek ürün + en düşük TL fiyatını çıkarır."""
    fiyatlar = []
    for m in re.finditer(r"(\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?)\s*(?:TL|₺)", str(yanit_metni or "")):
        v = _tl_cevir(m.group(1))
        if v and v >= 5:
            fiyatlar.append(v)
    if not fiyatlar:
        return None
    en_ucuz = min(fiyatlar)
    temiz_ad = re.sub(
        r"\b(fiyatı|fiyati|fiyatları|fiyatlari|fiyat|ne kadar|kaç tl|kac tl|kaç para|kac para|kaç lira|kac lira|kaça|kaca|satılıyor|en ucuz|en uygun)\b",
        " ",
        str(sorgu or ""),
        flags=re.IGNORECASE,
    )
    temiz_ad = re.sub(r"[?!.,]+", " ", temiz_ad)
    temiz_ad = re.sub(r"\s+", " ", temiz_ad).strip()
    if len(temiz_ad) < 2:
        temiz_ad = "Takip Edilen Ürün"
    return {
        "urun_adi": temiz_ad[:90],
        "fiyat": round(en_ucuz, 2),
        "sorgu": f"{temiz_ad} fiyat",
    }


def fiyat_takip_ekle(uid: str, kok_dizin: Path, urun_adi: str, fiyat_tl: float, satici: str = "Canlı Tarama", sorgu: str = "") -> dict:
    liste = fiyat_takip_yukle(uid, kok_dizin)
    bugun = tr_simdi().strftime("%d.%m.%Y %H:%M")
    ad_k = _tr_kucuk(urun_adi.strip())
    for item in liste:
        if _tr_kucuk(item.get("urun_adi", "")) == ad_k:
            item["guncel_fiyat"] = round(float(fiyat_tl), 2)
            item["en_dusuk_fiyat"] = round(min(float(item.get("en_dusuk_fiyat", fiyat_tl)), float(fiyat_tl)), 2)
            item["satici"] = satici or item.get("satici", "")
            item["son_kontrol"] = bugun
            item.setdefault("gecmis", []).append({"tarih": bugun, "fiyat": round(float(fiyat_tl), 2)})
            item["gecmis"] = item["gecmis"][-20:]
            fiyat_takip_kaydet(uid, kok_dizin, liste)
            return item

    yeni = {
        "id": uuid.uuid4().hex[:8],
        "urun_adi": urun_adi.strip()[:100],
        "sorgu": (sorgu or f"{urun_adi.strip()} fiyat")[:120],
        "ilk_fiyat": round(float(fiyat_tl), 2),
        "guncel_fiyat": round(float(fiyat_tl), 2),
        "en_dusuk_fiyat": round(float(fiyat_tl), 2),
        "satici": satici or "Canlı Tarama",
        "eklenme": bugun,
        "son_kontrol": bugun,
        "gecmis": [{"tarih": bugun, "fiyat": round(float(fiyat_tl), 2)}],
    }
    liste.insert(0, yeni)
    fiyat_takip_kaydet(uid, kok_dizin, liste)
    return yeni


def fiyat_takip_sil(uid: str, kok_dizin: Path, item_id: str):
    liste = [it for it in fiyat_takip_yukle(uid, kok_dizin) if it.get("id") != item_id]
    fiyat_takip_kaydet(uid, kok_dizin, liste)


def fiyat_takip_guncelle_tumu(uid: str, kok_dizin: Path, ara_fn) -> tuple[list[dict], int]:
    """Kayıtlı tüm ürünlerin güncel fiyatını 5 kaynaklı canlı motorla yeniler."""
    liste = fiyat_takip_yukle(uid, kok_dizin)
    bugun = tr_simdi().strftime("%d.%m.%Y %H:%M")
    guncellenen = 0
    for it in liste:
        try:
            sonuc = ara_fn(it.get("sorgu") or f"{it.get('urun_adi', '')} fiyat")
            if sonuc and sonuc[0].get("ozet"):
                oz = sonuc[0]["ozet"]
                m_min = re.search(r"En düşük\s+([0-9.,]+)\s*TL", oz)
                yeni_f = _tl_cevir(m_min.group(1)) if m_min else None
                if yeni_f:
                    it["guncel_fiyat"] = round(yeni_f, 2)
                    it["en_dusuk_fiyat"] = round(min(float(it.get("en_dusuk_fiyat", yeni_f)), yeni_f), 2)
                    it["son_kontrol"] = bugun
                    it.setdefault("gecmis", []).append({"tarih": bugun, "fiyat": round(yeni_f, 2)})
                    it["gecmis"] = it["gecmis"][-20:]
                    guncellenen += 1
        except Exception:
            pass
    if guncellenen > 0:
        fiyat_takip_kaydet(uid, kok_dizin, liste)
    return liste, guncellenen


# ==============================================================================
# 3. AKILLI EXCEL / CSV KPI + IQR ANOMALİ ANALİSTİ
# ==============================================================================
def veri_seti_derin_analiz(df) -> dict:
    """DataFrame için KPI, IQR aykırı değer (anomali) tespiti ve AI rapor özeti çıkarır."""
    sayisal = list(df.select_dtypes(include="number").columns)
    kategorik = [c for c in df.columns if c not in sayisal]
    kpi_list = []
    toplam_anomali = 0

    for col in sayisal[:10]:
        s = df[col].dropna()
        if len(s) == 0:
            continue
        q1 = float(s.quantile(0.25))
        q3 = float(s.quantile(0.75))
        iqr = q3 - q1
        alt = q1 - 1.5 * iqr
        ust = q3 + 1.5 * iqr
        anom = int(((s < alt) | (s > ust)).sum()) if iqr > 0 else 0
        toplam_anomali += anom
        kpi_list.append({
            "sutun": str(col),
            "toplam": round(float(s.sum()), 2),
            "ortalama": round(float(s.mean()), 2),
            "medyan": round(float(s.median()), 2),
            "min": round(float(s.min()), 2),
            "max": round(float(s.max()), 2),
            "anomali": anom,
        })

    en_guclu_kor = ""
    if len(sayisal) >= 2:
        try:
            corr = df[sayisal].corr()
            en_v, c1_b, c2_b = 0.0, "", ""
            for i in range(len(sayisal)):
                for j in range(i + 1, len(sayisal)):
                    v = corr.iloc[i, j]
                    if v == v and abs(v) > abs(en_v):
                        en_v, c1_b, c2_b = float(v), str(sayisal[i]), str(sayisal[j])
            if c1_b:
                en_guclu_kor = f"{c1_b} ↔ {c2_b} (r = {en_v:.2f})"
        except Exception:
            pass

    return {
        "satir": int(len(df)),
        "sutun": int(len(df.columns)),
        "eksik": int(df.isna().sum().sum()),
        "sayisal_sutunlar": sayisal,
        "kategorik_sutunlar": kategorik,
        "kpi_list": kpi_list,
        "toplam_anomali": toplam_anomali,
        "en_guclu_korelasyon": en_guclu_kor,
    }


# ==============================================================================
# 4. KARİYER & GÜNLÜK HAYAT HAZIR ARAÇLARI (CV ATS, DİLEKÇE/MAİL, İNGİLİZCE KOÇ)
# ==============================================================================
def _json_cikar(ham: str) -> dict | None:
    temiz = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(ham or "").strip(), flags=re.IGNORECASE)
    i, j = temiz.find("{"), temiz.rfind("}")
    if i != -1 and j != -1 and j > i:
        try:
            return json.loads(temiz[i : j + 1])
        except Exception:
            return None
    return None


def cv_ats_analiz_et(cv_metni: str, hedef_pozisyon: str, llm_fn) -> dict | None:
    if not cv_metni or not cv_metni.strip() or llm_fn is None:
        return None
    sistem = (
        "Sen kıdemli bir İK direktörü ve ATS (Applicant Tracking System) uzmanısın. "
        "Verilen CV'yi değerlendir ve YALNIZCA geçerli bir JSON nesnesi döndür:\n"
        "{\n"
        '  "ats_skoru": 78,\n'
        '  "genel_degerlendirme": "2 cümlelik net Türkçe özet",\n'
        '  "guclu_yonler": ["Madde 1", "Madde 2", "Madde 3"],\n'
        '  "eksik_anahtar_kelimeler": ["Kelime 1", "Kelime 2", "Kelime 3", "Kelime 4"],\n'
        '  "iyilestirme_onerileri": ["Somut aksiyon 1", "Somut aksiyon 2", "Somut aksiyon 3", "Somut aksiyon 4"],\n'
        '  "yeniden_yazilmis_ozet": "Profesyonel, güçlü ve ATS uyumlu 3-4 cümlelik yeni CV özet metni"\n'
        "}"
    )
    kullanici = f"Hedef Pozisyon: {hedef_pozisyon or 'Genel'}\n\nCV METNİ:\n{cv_metni[:12000]}"
    try:
        ham = llm_fn([{"role": "system", "content": sistem}, {"role": "user", "content": kullanici}], stream=False, max_tokens=1800)
        return _json_cikar(ham)
    except Exception:
        return None


def dilekce_ve_mail_uret(tur: str, detaylar: str, gonderen_ad: str, llm_fn) -> str:
    if not detaylar or not detaylar.strip() or llm_fn is None:
        return ""
    bugun = tr_simdi().strftime("%d.%m.%Y")
    sistem = (
        "Sen Türkiye resmi yazışma kurallarına (Resmî Yazışmalarda Uygulanacak Usul ve Esaslar) ve kurumsal e-posta diline hakim uzman bir yazarsın. "
        f"Bugünün tarihi: {bugun}. İstenen türde kusursuz, doğrudan gönderilmeye/çıktı alınmaya hazır, imla hatasız Türkçe metin üret. "
        "Gereksiz sohbet giriş-çıkış cümlesi yazma; doğrudan belgeyi/e-postayı ver."
    )
    kullanici = f"Belge Türü: {tur}\nGönderen / Ad Soyad: {gonderen_ad or '[Ad Soyad]'}\nKonu ve Detaylar: {detaylar.strip()}"
    try:
        return str(llm_fn([{"role": "system", "content": sistem}, {"role": "user", "content": kullanici}], stream=False, max_tokens=1600) or "").strip()
    except Exception:
        return ""


def ingilizce_koc_analiz(metin: str, seviye_hedef: str, llm_fn) -> dict | None:
    if not metin or not metin.strip() or llm_fn is None:
        return None
    sistem = (
        "Sen uzman bir İngilizce konuşma ve gramer koçusun. Kullanıcının yazdığı İngilizce metni incele ve YALNIZCA geçerli bir JSON döndür:\n"
        "{\n"
        '  "cefr_seviye": "B1",\n'
        '  "duzeltilmis": "Gramer hataları giderilmiş doğru İngilizce cümle/paragraf",\n'
        '  "dogal_native": "Ana dili İngilizce olan birinin söyleyeceği daha akıcı/doğal versiyon",\n'
        '  "hatalar": ["Hata 1 -> Doğrusu ve kısa Türkçe nedeni", "Hata 2 -> ..."],\n'
        '  "pratik_ipucu": "Türkçe kısa öğrenme ve telaffuz ipucu"\n'
        "}"
    )
    kullanici = f"Hedef Seviye: {seviye_hedef}\nKullanıcı İngilizce Metni:\n{metin.strip()[:4000]}"
    try:
        ham = llm_fn([{"role": "system", "content": sistem}, {"role": "user", "content": kullanici}], stream=False, max_tokens=1400)
        return _json_cikar(ham)
    except Exception:
        return None
