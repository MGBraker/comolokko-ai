"""
Comolokko AI — Süper Paket 3 (Geliştirici Araçları, Günlük Yaşam Koçu & Günlük Trivia):
16) GitHub Repo Analizörü (Canlı GitHub API + Mimari & Kurulum Özeti)
17) Web Sitesi SEO & Sağlık Denetçisi (Gerçek Canlı HTTP Denetim + 100 Puanlık Rapor)
18) Geliştirici İsviçre Çakısı (SQL • Regex Canlı Test • JSON Doğrulayıcı • Cron Çözücü)
19) Ses Kaydından Toplantı / Ders Tutanağı & Aksiyon Listesi
20) Dolaptakilerle Akıllı Tarif + Canlı Market Fiyat Hesaplayıcı
21) Akıllı Seyahat & Tatil Planlayıcı
22) Kişisel Spor & Beslenme Koçu (Gerçek VKİ + Mifflin-St Jeor Kalori/Makro + Program)
23) Kan Tahlili Ön Bilgilendirme Yardımcısı (Tıbbi uyarı notuyla)
24) Günlük Bilgi Yarışması (Trivia) & Firebase Canlı Liderlik Tablosu
"""

from __future__ import annotations

import base64
import html
import ipaddress
import json
import re
import socket
import urllib.parse
from datetime import datetime
from pathlib import Path

import requests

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


def _guvenli_genel_url(url: str) -> bool:
    """SSRF koruması: yalnızca herkese açık HTTP/HTTPS alan adlarına izin verir."""
    try:
        p = urllib.parse.urlparse(url.strip())
        if p.scheme not in ("http", "https") or not p.hostname:
            return False
        host = p.hostname.lower()
        if host in ("localhost", "127.0.0.1", "0.0.0.0") or host.endswith((".local", ".internal")):
            return False
        for info in socket.getaddrinfo(host, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False
        return True
    except Exception:
        return False


# ==============================================================================
# 16. GİTHUB REPO ANALİZÖRÜ
# ==============================================================================
def github_repo_analiz(repo_url: str, llm_fn) -> dict | None:
    m = re.search(r"github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)", str(repo_url or ""))
    if not m:
        return None
    owner, repo = m.group(1), m.group(2).removesuffix(".git")
    hdr = {"Accept": "application/vnd.github+json", "User-Agent": "ComolokkoAI/6.0"}
    try:
        r_info = requests.get(f"https://api.github.com/repos/{owner}/{repo}", headers=hdr, timeout=10)
        if r_info.status_code != 200:
            return {"hata": f"Repo alınamadı (HTTP {r_info.status_code}) — gizli veya geçersiz olabilir."}
        info = r_info.json()
        r_tree = requests.get(f"https://api.github.com/repos/{owner}/{repo}/contents", headers=hdr, timeout=10)
        dosyalar = [f"{x.get('type')}: {x.get('name')}" for x in (r_tree.json() if r_tree.status_code == 200 else []) if isinstance(x, dict)][:40]
        readme_txt = ""
        r_rd = requests.get(f"https://api.github.com/repos/{owner}/{repo}/readme", headers=hdr, timeout=10)
        if r_rd.status_code == 200 and r_rd.json().get("content"):
            readme_txt = base64.b64decode(r_rd.json()["content"]).decode("utf-8", errors="ignore")[:8000]

        ozet_prompt = (
            f"Repo: {owner}/{repo}\nAçıklama: {info.get('description')}\nDil: {info.get('language')} • Yıldız: {info.get('stargazers_count')} • Fork: {info.get('forks_count')}\n"
            f"Kök Dosyalar: {', '.join(dosyalar)}\n\nREADME:\n{readme_txt}"
        )
        rapor = str(llm_fn([
            {"role": "system", "content": "Sen kıdemli bir yazılım mimarısın. Bu GitHub reposunu Türkçe analiz et: (1) Ne İşe Yarar?, (2) Teknoloji Yığını & Mimari Harita, (3) Hızlı Kurulum Adımları, (4) Güçlü Yönler & İyileştirme Önerileri."},
            {"role": "user", "content": ozet_prompt},
        ], stream=False, max_tokens=1800) or "").strip() if llm_fn else ""
        return {
            "ad": f"{owner}/{repo}",
            "yildiz": info.get("stargazers_count", 0),
            "fork": info.get("forks_count", 0),
            "dil": info.get("language") or "-",
            "aciklama": info.get("description") or "",
            "dosyalar": dosyalar,
            "rapor": rapor,
        }
    except Exception as e:
        return {"hata": str(e)}


# ==============================================================================
# 17. WEB SİTESİ SEO & SAĞLIK DENETÇİSİ (CANLI HTTP + 100 PUANLIK SKOR)
# ==============================================================================
def web_seo_denetle(url: str, llm_fn=None) -> dict:
    hedef = str(url or "").strip()
    if hedef and not hedef.startswith(("http://", "https://")):
        hedef = "https://" + hedef
    if not _guvenli_genel_url(hedef):
        return {"hata": "Lütfen geçerli ve herkese açık bir web sitesi URL'si girin (örn. https://mgbraker.github.io/comolokko-ai/)."}
    try:
        r = requests.get(hedef, headers={"User-Agent": "Mozilla/5.0 ComolokkoSEO/1.0"}, timeout=10, allow_redirects=True)
        r.encoding = r.encoding or "utf-8"
        txt = r.text
        kontroller = []
        puan = 0

        def _ekle(ad: str, ok: bool, ag: int, detay: str):
            nonlocal puan
            if ok:
                puan += ag
            kontroller.append({"Kriter": ad, "Durum": "✅ Başarılı" if ok else "❌ Eksik / Zayıf", "Puan": f"{ag if ok else 0}/{ag}", "Detay": detay})

        _ekle("HTTPS Güvenliği", r.url.startswith("https://"), 10, r.url[:60])
        m_t = re.search(r"<title[^>]*>(.*?)</title>", txt, re.S | re.I)
        title = html.unescape(m_t.group(1)).strip() if m_t else ""
        _ekle("Title Etiketi (20–70 kr)", 15 <= len(title) <= 75, 15, f"{len(title)} kr: {title[:55]}")
        m_d = re.search(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)', txt, re.I) or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']description["\']', txt, re.I)
        desc = html.unescape(m_d.group(1)).strip() if m_d else ""
        _ekle("Meta Description (50–170 kr)", 45 <= len(desc) <= 180, 15, f"{len(desc)} kr: {desc[:60]}" if desc else "Yok")
        h1_cnt = len(re.findall(r"<h1\b", txt, re.I))
        _ekle("H1 Ana Başlık (1 adet)", h1_cnt == 1, 10, f"{h1_cnt} adet H1")
        has_canon = bool(re.search(r'rel=["\']canonical["\']', txt, re.I))
        _ekle("Canonical URL", has_canon, 10, "Tanımlı" if has_canon else "Eksik")
        has_og = bool(re.search(r'property=["\']og:title["\']', txt, re.I))
        _ekle("Open Graph (Sosyal Paylaşım)", has_og, 10, "Tanımlı" if has_og else "Eksik")
        has_ld = "application/ld+json" in txt.lower()
        _ekle("Yapısal Veri (JSON-LD Schema)", has_ld, 15, "Var" if has_ld else "Yok")
        has_vp = bool(re.search(r'name=["\']viewport["\']', txt, re.I))
        _ekle("Mobil Uyumluluk (Viewport)", has_vp, 10, "Tanımlı" if has_vp else "Eksik")
        has_lang = bool(re.search(r'<html[^>]+lang=["\'][a-z]{2}', txt, re.I))
        _ekle("HTML Dil Etiketi (lang)", has_lang, 5, "Var" if has_lang else "Yok")

        ai_oneri = ""
        if llm_fn:
            ozet_k = "\n".join(f"- {k['Kriter']}: {k['Durum']} ({k['Detay']})" for k in kontroller)
            ai_oneri = str(llm_fn([
                {"role": "system", "content": "Sen kıdemli bir teknik SEO uzmanısın. Bu denetim sonucuna göre sitenin Google'da daha üst sıraya çıkması için 4 somut, kısa Türkçe aksiyon öner."},
                {"role": "user", "content": f"URL: {r.url}\nSkor: {puan}/100\n{ozet_k}"},
            ], stream=False, max_tokens=700) or "").strip()
        return {"url": r.url, "http": r.status_code, "puan": puan, "kontroller": kontroller, "ai_oneri": ai_oneri}
    except Exception as e:
        return {"hata": str(e)}


# ==============================================================================
# 18. GELİŞTİRİCİ İSVİÇRE ÇAKISI (REGEX • JSON • CRON • SQL)
# ==============================================================================
def regex_canli_test(desen: str, metin: str) -> dict:
    try:
        eslesmeler = [m.group(0) for m in re.finditer(desen, metin, flags=re.MULTILINE)]
        return {"ok": True, "sayi": len(eslesmeler), "eslesmeler": eslesmeler[:50]}
    except re.error as e:
        return {"ok": False, "hata": str(e)}


def json_dogrula_ve_guzellestir(ham: str) -> dict:
    try:
        obj = json.loads(ham)
        return {"ok": True, "guzel": json.dumps(obj, ensure_ascii=False, indent=2), "tip": type(obj).__name__}
    except Exception as e:
        return {"ok": False, "hata": str(e)}


def cron_turkce_coz(ifade: str) -> str:
    p = str(ifade or "").strip().split()
    if len(p) != 5:
        return "Geçersiz Cron: 5 alan olmalı (`dakika saat gün ay haftanın_günü`, örn. `0 */6 * * *`)."
    dk, sa, gn, ay, hg = p
    gun_ad = {"0": "Pazar", "1": "Pazartesi", "2": "Salı", "3": "Çarşamba", "4": "Perşembe", "5": "Cuma", "6": "Cumartesi", "7": "Pazar", "1-5": "Hafta içi (Pzt-Cum)"}
    parcalar = []
    if dk.startswith("*/"):
        parcalar.append(f"Her {dk[2:]} dakikada bir")
    elif sa.startswith("*/"):
        parcalar.append(f"Her {sa[2:]} saatte bir (dakika: {dk.zfill(2)})")
    elif dk.isdigit() and sa.isdigit():
        parcalar.append(f"Saat {sa.zfill(2)}:{dk.zfill(2)}'de")
    else:
        parcalar.append(f"Dakika=`{dk}`, Saat=`{sa}`")
    if hg != "*":
        parcalar.append(f"Gün: {gun_ad.get(hg, hg)}")
    elif gn != "*":
        parcalar.append(f"Ayın {gn}. günü")
    else:
        parcalar.append("Her gün")
    if ay != "*":
        parcalar.append(f"Ay: {ay}")
    return " • ".join(parcalar)


# ==============================================================================
# 19. TOPLANTI / DERS SES KAYDI -> TUTANAK & AKSİYON LİSTESİ
# ==============================================================================
def toplanti_tutanagi_uret(transkript: str, llm_fn) -> dict | None:
    if not transkript or llm_fn is None:
        return None
    sistem = (
        "Sen profesyonel bir toplantı ve ders tutanak asistanısın. Verilen konuşma metninden YALNIZCA geçerli JSON döndür:\n"
        "{\n"
        '  "baslik": "Toplantı / Ders Konusu",\n'
        '  "ozet": "3 cümlelik özet",\n'
        '  "kararlar": ["Alınan karar / ana çıkarım 1", "..."],\n'
        '  "aksiyonlar": [{"gorev": "Yapılacak somut görev", "sorumlu": "Kişi veya Genel", "zaman": "Örn: Yarın / Bu hafta"}]\n'
        "}"
    )
    try:
        ham = llm_fn([{"role": "system", "content": sistem}, {"role": "user", "content": transkript.strip()[:14000]}], stream=False, max_tokens=1800)
        return _json_cikar(ham)
    except Exception:
        return None


# ==============================================================================
# 20–23. GÜNLÜK YAŞAM KOÇU (DOLAP TARİFİ, SEYAHAT, SPOR/KALORİ, TAHLİL)
# ==============================================================================
def dolap_tarifi_uret(malzemeler: str, hedef: str, llm_fn, fiyat_ara_fn=None) -> dict | None:
    if not malzemeler or llm_fn is None:
        return None
    sistem = (
        "Sen uzman bir Türk şef ve beslenme uzmanısın. Kullanıcının evdeki malzemeleriyle en lezzetli, pratik tarifi üret ve YALNIZCA geçerli JSON döndür:\n"
        "{\n"
        '  "tarif_adi": "Yemek Adı",\n'
        '  "sure_dk": 25, "porsiyon": 2, "kalori_porsiyon": 420, "protein_g": 28,\n'
        '  "eksik_malzemeler": ["Varsa alınacak 1-3 malzeme (hepsi varsa boş liste)"],\n'
        '  "adimlar": ["1. Adım...", "2. Adım...", "3. Adım..."]\n'
        "}"
    )
    try:
        ham = llm_fn([{"role": "system", "content": sistem}, {"role": "user", "content": f"Evdeki malzemeler: {malzemeler}\nTercih/Hedef: {hedef}"}], stream=False, max_tokens=1500)
        veri = _json_cikar(ham)
        if isinstance(veri, dict) and fiyat_ara_fn and veri.get("eksik_malzemeler"):
            fiyat_notlari = []
            for eks in veri["eksik_malzemeler"][:3]:
                res = fiyat_ara_fn(f"{eks} fiyat")
                if res and res[0].get("ozet"):
                    m_mn = re.search(r"En düşük\s+([0-9.,]+\s*TL)", res[0]["ozet"])
                    if m_mn:
                        fiyat_notlari.append(f"{eks}: ~{m_mn.group(1)}")
            veri["canli_eksik_fiyatlar"] = fiyat_notlari
        return veri
    except Exception:
        return None


def seyahat_plani_uret(sehir: str, gun: int, butce: str, ilgi: str, llm_fn) -> str:
    sistem = (
        "Sen deneyimli bir gezi ve rota uzmanısın. Belirtilen şehir, gün sayısı ve bütçeye göre gün gün saatli gezi rotası, "
        "yöresel yemek durakları, ulaşım tüyoları ve tahmini TL maliyet tablosu hazırla."
    )
    try:
        return str(llm_fn(
            [{"role": "system", "content": sistem}, {"role": "user", "content": f"Şehir/Ülke: {sehir}\nGün: {gun}\nBütçe: {butce}\nİlgi Alanları: {ilgi}"}],
            stream=False,
            max_tokens=2200,
        ) or "").strip()
    except Exception:
        return ""


def spor_kalori_hesapla(cinsiyet: str, yas: int, boy_cm: float, kilo_kg: float, aktivite: str, hedef: str) -> dict:
    """Mifflin-St Jeor formülü ile gerçek VKİ, BMR, günlük kalori ve protein/karbonhidrat/yağ makroları."""
    boy_m = max(1.0, boy_cm / 100.0)
    vki = round(kilo_kg / (boy_m ** 2), 1)
    bmr = (10 * kilo_kg) + (6.25 * boy_cm) - (5 * yas) + (5 if cinsiyet == "Erkek" else -161)
    carpan = {"Hareketsiz": 1.2, "Hafif Aktif (1-3 gün)": 1.375, "Orta Aktif (3-5 gün)": 1.55, "Çok Aktif (6-7 gün)": 1.725}.get(aktivite, 1.375)
    tdee = bmr * carpan
    if "Kilo Ver" in hedef:
        hedef_kal = max(1300, tdee - 450)
    elif "Kas" in hedef or "Kilo Al" in hedef:
        hedef_kal = tdee + 320
    else:
        hedef_kal = tdee
    prot_g = round(kilo_kg * (2.0 if "Kas" in hedef else 1.6))
    yag_g = round((hedef_kal * 0.25) / 9)
    karb_g = max(50, round((hedef_kal - (prot_g * 4) - (yag_g * 9)) / 4))
    durum = "Zayıf" if vki < 18.5 else ("Normal" if vki < 25 else ("Fazla Kilolu" if vki < 30 else "Obez"))
    return {"vki": vki, "durum": durum, "bmr": round(bmr), "hedef_kalori": round(hedef_kal), "protein_g": prot_g, "karb_g": karb_g, "yag_g": yag_g}


def tahlil_on_bilgilendirme(metin: str, llm_fn, gorsel_b64: list | None = None) -> str:
    sistem = (
        "Sen sağlık okuryazarlığı asistanısın. KESİNLİKLE tıbbi teşhis koyma veya ilaç önerme! "
        "Verilen kan tahlili sonuçlarını anlaşılır Türkçe ile özetle: (1) Referans aralığı dışındaki değerleri tablo halinde işaretle, "
        "(2) Bu değerlerin genel olarak neyi ifade ettiğini sade dille açıkla, (3) Kullanıcının doktoruna sorması için 4 faydalı soru listele, "
        "(4) En üstte ve altta bunun tıbbi teşhis olmadığını, mutlaka hekim görüşü alınması gerektiğini belirt."
    )
    try:
        return str(llm_fn(
            [{"role": "system", "content": sistem}, {"role": "user", "content": metin or "Görseldeki tahlil sonuçlarını anlaşılır şekilde özetle."}],
            gorseller_b64=gorsel_b64,
            stream=False,
            max_tokens=1800,
        ) or "").strip()
    except Exception:
        return ""


# ==============================================================================
# 24. GÜNLÜK BİLGİ YARIŞMASI (TRIVIA) & FİREBASE CANLI LİDERLİK TABLOSU
# ==============================================================================
def trivia_sorulari_uret(kategori: str, zorluk: str, llm_fn) -> list[dict]:
    sistem = (
        f"Sen eğlenceli bir Türkiye bilgi yarışması hazırlayıcısısın. '{kategori}' kategorisinde '{zorluk}' zorlukta 5 adet "
        "ilgi çekici, kesin doğru ve güncel Türkçe çoktan seçmeli soru üret. YALNIZCA geçerli JSON döndür:\n"
        '{"sorular": [{"soru": "...", "secenekler": ["A) ...", "B) ...", "C) ...", "D) ..."], "dogru_index": 0, "bilgi": "1 cümlelik ilginç bilgi"}]}'
    )
    try:
        ham = llm_fn([{"role": "system", "content": sistem}, {"role": "user", "content": f"Kategori: {kategori} | Zorluk: {zorluk}"}], stream=False, max_tokens=1800)
        d = _json_cikar(ham)
        if isinstance(d, dict) and isinstance(d.get("sorular"), list):
            return d["sorular"][:5]
    except Exception:
        pass
    return []


def _liderlik_yerel_dosya() -> Path:
    d = Path(__file__).resolve().parent / "veriler"
    d.mkdir(parents=True, exist_ok=True)
    return d / "trivia_liderlik.json"


def trivia_liderlik_yukle() -> list[dict]:
    try:
        b = bulut_oku("comolokko_trivia_liderlik")
        if isinstance(b, list):
            return sorted(b, key=lambda x: int(x.get("puan", 0)), reverse=True)[:25]
    except Exception:
        pass
    p = _liderlik_yerel_dosya()
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, list):
                return sorted(d, key=lambda x: int(x.get("puan", 0)), reverse=True)[:25]
        except Exception:
            pass
    return []


def trivia_puan_kaydet(uid: str, ad: str, kazanilan_puan: int):
    if kazanilan_puan <= 0:
        return
    liste = trivia_liderlik_yukle()
    bulundu = False
    for row in liste:
        if row.get("uid") == uid:
            row["puan"] = int(row.get("puan", 0)) + int(kazanilan_puan)
            row["oyun"] = int(row.get("oyun", 0)) + 1
            row["ad"] = ad[:32]
            row["son"] = datetime.now().strftime("%d.%m.%Y")
            bulundu = True
            break
    if not bulundu:
        liste.append({"uid": uid, "ad": ad[:32], "puan": int(kazanilan_puan), "oyun": 1, "son": datetime.now().strftime("%d.%m.%Y")})
    liste = sorted(liste, key=lambda x: int(x.get("puan", 0)), reverse=True)[:25]
    try:
        _liderlik_yerel_dosya().write_text(json.dumps(liste, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    try:
        bulut_yaz("comolokko_trivia_liderlik", liste)
    except Exception:
        pass
