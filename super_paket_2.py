"""
Comolokko AI — Süper Paket 2 (Akademik, Dil, Hukuk, Finans & Kariyer):
7)  Matematik & Fizik Adım Adım Çözücü + Güvenli Fonksiyon Grafik Çizici (NumPy)
8)  Otomatik Kaynakça & Atıf Üretici (APA 7, IEEE, MLA, Chicago)
9)  Tez / Ödev Akademik Dil & Özgünleştirme Denetçisi
10) Dil Pratiği Rol Yapma Stüdyosu (İngilizce/Almanca/Fransızca senaryolar + anlık puan)
11) Sözleşme & Kira Kontratı Risk Analizörü (Kırmızı/Sarı/Yeşil risk maddeleri)
12) Kişisel Bütçe, Fiş Okuyucu & Kredi/Taksit Hesaplayıcı (Gerçek amortisman tablosu)
13) Gerçekçi İş Mülakatı Simülatörü (Soru + 10 üzerinden puanlama + ideal cevap)
14) Girişim & İş Planı Stüdyosu (SWOT, Gelir Modeli, Maliyet, Yatırımcı Özeti)
15) Sosyal Medya İçerik Fabrikası (YouTube + Reels/TikTok + Instagram Carousel + X Flood + SEO)
"""

from __future__ import annotations

import ast
import json
import math
import re
import numpy as np
import pandas as pd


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
# 7. MATEMATİK & FİZİK ÇÖZÜCÜ + GÜVENLİ FONKSİYON GRAFİK ÇİZİCİ
# ==============================================================================
_SAFE_MATH_FUNCS = {
    "sin": np.sin, "cos": np.cos, "tan": np.tan, "arcsin": np.arcsin, "arccos": np.arccos,
    "arctan": np.arctan, "sinh": np.sinh, "cosh": np.cosh, "tanh": np.tanh,
    "sqrt": np.sqrt, "abs": np.abs, "exp": np.exp, "log": np.log, "ln": np.log, "log10": np.log10,
    "pi": math.pi, "e": math.e,
}


def _safe_eval_expr(node, x_arr):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return np.full_like(x_arr, float(node.value), dtype=float)
    if isinstance(node, ast.Name):
        if node.id == "x":
            return x_arr
        if node.id in _SAFE_MATH_FUNCS and isinstance(_SAFE_MATH_FUNCS[node.id], float):
            return np.full_like(x_arr, _SAFE_MATH_FUNCS[node.id], dtype=float)
        raise ValueError(f"İzin verilmeyen değişken: {node.id}")
    if isinstance(node, ast.UnaryOp):
        v = _safe_eval_expr(node.operand, x_arr)
        if isinstance(node.op, ast.UAdd):
            return +v
        if isinstance(node.op, ast.USub):
            return -v
        raise ValueError("Geçersiz tekli işlem")
    if isinstance(node, ast.BinOp):
        l = _safe_eval_expr(node.left, x_arr)
        r = _safe_eval_expr(node.right, x_arr)
        if isinstance(node.op, ast.Add):
            return l + r
        if isinstance(node.op, ast.Sub):
            return l - r
        if isinstance(node.op, ast.Mult):
            return l * r
        if isinstance(node.op, ast.Div):
            return np.where(np.abs(r) < 1e-9, np.nan, l / r)
        if isinstance(node.op, ast.Pow):
            return np.power(l, r)
        raise ValueError("Geçersiz ikili işlem")
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        fn = _SAFE_MATH_FUNCS.get(node.func.id)
        if callable(fn) and len(node.args) == 1:
            return fn(_safe_eval_expr(node.args[0], x_arr))
        raise ValueError(f"İzin verilmeyen fonksiyon: {node.func.id}")
    raise ValueError("Desteklenmeyen ifade")


def fonksiyon_grafigi_hesapla(ifade: str, x_min: float = -10.0, x_max: float = 10.0, nokta: int = 300) -> tuple[pd.DataFrame | None, str]:
    """Güvenli AST tabanlı ifade değerlendirici ile y = f(x) DataFrame'i döndürür."""
    temiz = str(ifade or "").strip().lower()
    temiz = re.sub(r"^(?:y|f\(x\))\s*=\s*", "", temiz)
    temiz = temiz.replace("^", "**")
    if not temiz or len(temiz) > 160:
        return None, "Geçerli bir matematik ifadesi girin (örn. `sin(x) * x` veya `x^2 - 4*x + 3`)."
    try:
        tree = ast.parse(temiz, mode="eval")
        xs = np.linspace(float(x_min), float(x_max), int(nokta))
        ys = _safe_eval_expr(tree.body, xs)
        ys = np.where(np.isfinite(ys) & (np.abs(ys) < 1e6), ys, np.nan)
        df = pd.DataFrame({"x": np.round(xs, 3), "y = f(x)": ys}).set_index("x")
        return df, ""
    except Exception as e:
        return None, f"İfade çözümlenemedi: {e}"


def matematik_adim_adim_coz(soru: str, llm_fn, gorsel_b64: list | None = None) -> str:
    if not soru and not gorsel_b64:
        return ""
    sistem = (
        "Sen uzman bir Matematik & Fizik profesörüsün. Soruyu adım adım, her formülü net LaTeX ($...$ / $$...$$) ile yazarak çöz "
        "ve en sonunda **Kesin Sonuç:** satırında cevabı kalın olarak belirt. Kusursuz Türkçe kullan."
    )
    try:
        return str(llm_fn(
            [{"role": "system", "content": sistem}, {"role": "user", "content": soru or "Görseldeki matematik/fizik sorusunu adım adım çöz."}],
            gorseller_b64=gorsel_b64,
            stream=False,
            max_tokens=2000,
            derin_dusunme=True,
        ) or "").strip()
    except Exception:
        return ""


# ==============================================================================
# 8. OTOMATİK KAYNAKÇA & ATIF ÜRETİCİ (APA 7, IEEE, MLA, CHICAGO)
# ==============================================================================
def kaynakca_uret(bilgi: str, llm_fn) -> dict | None:
    if not bilgi or llm_fn is None:
        return None
    sistem = (
        "Sen akademik yayıncılık ve bibliyografya uzmanısın. Verilen kitap/makale/web bilgisi için APA 7, IEEE, MLA 9 ve Chicago "
        "formatlarında kusursuz atıf ve metin içi alıntı üret. YALNIZCA geçerli JSON döndür:\n"
        "{\n"
        '  "apa7": "...", "apa7_metin_ici": "(Yazar, Yıl)",\n'
        '  "ieee": "...", "mla9": "...", "chicago": "..."\n'
        "}"
    )
    try:
        ham = llm_fn([{"role": "system", "content": sistem}, {"role": "user", "content": bilgi.strip()[:3000]}], stream=False, max_tokens=1200)
        return _json_cikar(ham)
    except Exception:
        return None


# ==============================================================================
# 9. TEZ / ÖDEV AKADEMİK DİL & ÖZGÜNLEŞTİRME DENETÇİSİ
# ==============================================================================
def akademik_metin_denetle(metin: str, llm_fn) -> dict | None:
    if not metin or llm_fn is None:
        return None
    sistem = (
        "Sen üniversite tez danışmanı ve akademik editörsün. Verilen Türkçe/İngilizce ödev/tez metnini akademik üslup, özgünlük, "
        "akıcılık ve tekrar açısından değerlendir. YALNIZCA geçerli JSON döndür:\n"
        "{\n"
        '  "akademik_skor": 82,\n'
        '  "ozgunluk_skoru": 88,\n'
        '  "tespitler": ["Tespit 1", "Tespit 2", "Tespit 3"],\n'
        '  "gelistirilmis_metin": "Akademik, akıcı ve özgünleştirilmiş yeni metin"\n'
        "}"
    )
    try:
        ham = llm_fn([{"role": "system", "content": sistem}, {"role": "user", "content": metin.strip()[:10000]}], stream=False, max_tokens=2200)
        return _json_cikar(ham)
    except Exception:
        return None


# ==============================================================================
# 10. DİL PRATİĞİ ROL YAPMA STÜDYOSU
# ==============================================================================
ROL_YAPMA_SENARYOLARI = {
    "İş Mülakatı (Job Interview)": "You are a friendly HR interviewer at a tech company conducting a realistic job interview.",
    "Havaalanı & Pasaport Kontrolü": "You are an airport check-in and customs officer helping a traveler.",
    "Kafe / Restoran Siparişi": "You are a polite barista/waiter at a cozy cafe.",
    "Otel Resepsiyonu": "You are a helpful hotel receptionist handling check-in and room requests.",
    "Doktor Muayenesi": "You are a kind family doctor asking about symptoms and giving advice.",
}


def dil_rol_yapma_turu(dil: str, senaryo: str, gecmis: list[dict], kullanici_cevabi: str, llm_fn) -> dict | None:
    if not kullanici_cevabi or llm_fn is None:
        return None
    rol_t = ROL_YAPMA_SENARYOLARI.get(senaryo, "You are a helpful native language partner.")
    gec_str = "\n".join(f"{m['role']}: {m['text']}" for m in gecmis[-6:])
    sistem = (
        f"{rol_t} Target practice language: **{dil}**. "
        "Reply naturally in character (1-3 sentences) to keep the conversation going, AND evaluate the learner's last message in Turkish. "
        "Return ONLY valid JSON:\n"
        "{\n"
        '  "karakter_yaniti": "Doğal hedef dilde yanıt + devam sorusu",\n'
        '  "puan_10": 8,\n'
        '  "duzeltme": "Kullanıcının cümlesinin daha doğru/doğal hali",\n'
        '  "turkce_not": "1-2 cümlelik kısa Türkçe geri bildirim"\n'
        "}"
    )
    usr = f"Önceki diyalog:\n{gec_str}\n\nÖğrencinin son cümlesi:\n{kullanici_cevabi}"
    try:
        ham = llm_fn([{"role": "system", "content": sistem}, {"role": "user", "content": usr}], stream=False, max_tokens=900)
        return _json_cikar(ham)
    except Exception:
        return None


# ==============================================================================
# 11. SÖZLEŞME & KİRA KONTRATI RİSK ANALİZÖRÜ
# ==============================================================================
def sozlesme_risk_analiz(metin: str, sozlesme_turu: str, llm_fn) -> dict | None:
    if not metin or llm_fn is None:
        return None
    sistem = (
        "Sen Türkiye Borçlar Kanunu (TBK), İş Kanunu ve Tüketici Kanunu konusunda bilgili bir sözleşme inceleme asistanısın "
        "(resmi avukatlık hizmeti değildir, ön bilgilendirmedir). Verilen sözleşmeyi incele ve YALNIZCA geçerli JSON döndür:\n"
        "{\n"
        '  "risk_skoru": 65,\n'
        '  "ozet": "2-3 cümlelik genel değerlendirme",\n'
        '  "yuksek_riskler": [{"madde": "Riskli madde/konu", "neden": "Neden tehlikeli?", "oneri": "Nasıl değiştirilmeli?"}],\n'
        '  "dikkat_edilecekler": ["Sarı uyarı 1", "Sarı uyarı 2"],\n'
        '  "guvenli_noktalar": ["Olumlu madde 1", "Olumlu madde 2"]\n'
        "}"
    )
    try:
        ham = llm_fn(
            [{"role": "system", "content": sistem}, {"role": "user", "content": f"Tür: {sozlesme_turu}\n\nSÖZLEŞME METNİ:\n{metin.strip()[:14000]}"}],
            stream=False,
            max_tokens=2200,
        )
        return _json_cikar(ham)
    except Exception:
        return None


# ==============================================================================
# 12. KREDİ / TAKSİT HESAPLAYICI & FİŞ / BÜTÇE ANALİZİ
# ==============================================================================
def kredi_taksit_hesapla(anapara: float, aylik_faiz_yuzde: float, vade_ay: int) -> dict:
    """Türkiye tüketici/konut/taşıt kredisi için kesin aylık taksit ve ödeme planı hesaplar."""
    p = max(1.0, float(anapara))
    n = max(1, int(vade_ay))
    r = max(0.0, float(aylik_faiz_yuzde)) / 100.0
    if r == 0:
        taksit = p / n
    else:
        taksit = p * (r * (1 + r) ** n) / ((1 + r) ** n - 1)
    toplam = taksit * n
    toplam_faiz = toplam - p
    tablo = []
    kalan = p
    for ay in range(1, min(n, 60) + 1):
        faiz_k = kalan * r
        ana_k = taksit - faiz_k
        kalan = max(0.0, kalan - ana_k)
        tablo.append({"Ay": ay, "Taksit (TL)": round(taksit, 2), "Anapara (TL)": round(ana_k, 2), "Faiz (TL)": round(faiz_k, 2), "Kalan (TL)": round(kalan, 2)})
    return {
        "aylik_taksit": round(taksit, 2),
        "toplam_odeme": round(toplam, 2),
        "toplam_faiz": round(toplam_faiz, 2),
        "tablo": tablo,
    }


def butce_ve_fis_analiz(metin: str, llm_fn, gorsel_b64: list | None = None) -> str:
    sistem = (
        "Sen kişisel finans ve bütçe uzmanısın. Verilen harcama listesini veya market fişi fotoğrafını analiz et: "
        "(1) Kategori bazlı toplam TL harcamalarını Markdown tablosunda çıkar, (2) Gereksiz/yüksek kalemleri belirt, "
        "(3) 3 somut aylık tasarruf önerisi ver. Net Türkçe kullan."
    )
    try:
        return str(llm_fn(
            [{"role": "system", "content": sistem}, {"role": "user", "content": metin or "Fiş/ekstre görselindeki tüm kalemleri okuyup bütçe analizi çıkar."}],
            gorseller_b64=gorsel_b64,
            stream=False,
            max_tokens=1600,
        ) or "").strip()
    except Exception:
        return ""


# ==============================================================================
# 13. GERÇEKÇİ İŞ MÜLAKATI SİMÜLATÖRÜ
# ==============================================================================
def mulakat_sorusu_uret(pozisyon: str, seviye: str, llm_fn) -> list[str]:
    sistem = (
        "Sen kıdemli bir teknik/İK mülakatçısın. Belirtilen pozisyon için 5 adet gerçekçi, ayırt edici Türkçe mülakat sorusu üret. "
        "YALNIZCA JSON döndür: {\"sorular\": [\"Soru 1\", \"Soru 2\", \"Soru 3\", \"Soru 4\", \"Soru 5\"]}"
    )
    try:
        ham = llm_fn([{"role": "system", "content": sistem}, {"role": "user", "content": f"Pozisyon: {pozisyon} ({seviye})"}], stream=False, max_tokens=900)
        d = _json_cikar(ham)
        if isinstance(d, dict) and isinstance(d.get("sorular"), list):
            return [str(s) for s in d["sorular"][:6]]
    except Exception:
        pass
    return [f"{pozisyon} rolünde en gurur duyduğun projeni anlatır mısın?"]


def mulakat_cevabi_degerlendir(pozisyon: str, soru: str, cevap: str, llm_fn) -> dict | None:
    sistem = (
        "Sen kıdemli bir mülakat değerlendiricisisin. Adayın cevabını 10 üzerinden puanla ve YALNIZCA geçerli JSON döndür:\n"
        "{\n"
        '  "puan_10": 8,\n'
        '  "guclu_taraf": "Ne iyiydi?",\n'
        '  "gelistirme": "Ne eksik kaldı?",\n'
        '  "ideal_cevap": "STAR tekniğiyle çok daha güçlü 3-4 cümlelik örnek cevap"\n'
        "}"
    )
    try:
        ham = llm_fn(
            [{"role": "system", "content": sistem}, {"role": "user", "content": f"Pozisyon: {pozisyon}\nSoru: {soru}\nAday Cevabı: {cevap}"}],
            stream=False,
            max_tokens=1100,
        )
        return _json_cikar(ham)
    except Exception:
        return None


# ==============================================================================
# 14. GİRİŞİM & İŞ PLANI STÜDYOSU
# ==============================================================================
def is_plani_uret(fikir: str, butce: str, llm_fn) -> str:
    sistem = (
        "Sen deneyimli bir startup mentoru ve iş geliştirme direktörüsün. Verilen iş fikri için Türkiye pazarına uygun, "
        "net ve uygulanabilir bir İş Planı yaz: (1) Değer Önerisi & Hedef Kitle, (2) SWOT Analizi Tablosu, "
        "(3) Gelir Modeli & Fiyatlandırma, (4) İlk 90 Gün Yol Haritası, (5) Tahmini Başlangıç Maliyetleri & Riskler."
    )
    try:
        return str(llm_fn(
            [{"role": "system", "content": sistem}, {"role": "user", "content": f"İş Fikri: {fikir}\nTahmini Bütçe: {butce or 'Belirtilmedi'}"}],
            stream=False,
            max_tokens=2600,
        ) or "").strip()
    except Exception:
        return ""


# ==============================================================================
# 15. SOSYAL MEDYA İÇERİK FABRİKASI
# ==============================================================================
def sosyal_medya_paketi_uret(konu: str, ton: str, llm_fn) -> dict | None:
    if not konu or llm_fn is None:
        return None
    sistem = (
        "Sen viral sosyal medya içerik stratejistisin. Tek bir konudan tüm platformlar için aynı anda Türkçe içerik paketi üret. "
        "YALNIZCA geçerli JSON döndür:\n"
        "{\n"
        '  "reels_tiktok": "İlk 3 saniye kanca + 30 saniyelik akıcı konuşma metni",\n'
        '  "youtube_senaryo": "Başlık önerileri + Giriş/Gelişme/Kapanış video iskeleti",\n'
        '  "instagram_carousel": ["Slayt 1 (Kapak)", "Slayt 2", "Slayt 3", "Slayt 4", "Slayt 5 (CTA)"],\n'
        '  "x_flood": ["1/4 ...", "2/4 ...", "3/4 ...", "4/4 ..."],\n'
        '  "etiketler": ["#etiket1", "#etiket2", "#etiket3", "#etiket4", "#etiket5"]\n'
        "}"
    )
    try:
        ham = llm_fn(
            [{"role": "system", "content": sistem}, {"role": "user", "content": f"Konu: {konu}\nÜslup/Ton: {ton}"}],
            stream=False,
            max_tokens=2200,
        )
        return _json_cikar(ham)
    except Exception:
        return None
