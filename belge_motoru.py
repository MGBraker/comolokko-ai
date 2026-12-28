import io
import os
import re
import json
from pathlib import Path
from datetime import datetime


_DOSYA_DOLGU_KELIMELER = {
    "bana", "lutfen", "bir", "tane", "guzel", "harika", "super", "en", "iyi",
    "yap", "yapar", "yaparmisin", "olustur", "uret", "ciz", "hazirla", "ver",
    "yaz", "indir", "dosyasi", "dosya", "belge", "belgesi", "olarak", "icin",
    "hakkinda", "ile", "ve", "veya", "olan", "bu", "su", "o", "mi", "mu",
    "misin", "musun", "istiyorum", "isterim", "edermisin", "et", "cikart",
    "cikar", "donustur", "kaydet", "html", "pdf", "word", "docx", "excel",
    "xlsx", "pptx", "powerpoint", "gorsel", "gorseli", "resim", "resmi",
    "fotograf", "fotografi", "video", "videosu", "muzik", "muzigi", "sarki",
    "please", "make", "create", "generate", "draw", "build", "write", "give",
    "me", "a", "an", "the", "for", "with", "about", "of", "in", "to",
}
_WINDOWS_REZERVE = {
    "con", "prn", "aux", "nul",
    "com1", "com2", "com3", "com4", "com5", "com6", "com7", "com8", "com9",
    "lpt1", "lpt2", "lpt3", "lpt4", "lpt5", "lpt6", "lpt7", "lpt8", "lpt9",
}


def akilli_dosya_adi(metin: str, uzanti: str, varsayilan: str = "comolokko", ek: str = "", maks_uzunluk: int = 44) -> str:
    """
    Kullanıcı isteği, başlık veya prompttan Windows/macOS/Linux/Mobil uyumlu,
    anlamlı ve temiz dosya adı üretir (örn. 'bana neon yılan oyunu yap' -> 'neon_yilan_oyunu.html').
    """
    ext = re.sub(r"[^a-z0-9]", "", str(uzanti or "").lower().lstrip(".")) or "txt"
    ham = str(metin or "").strip()
    ham = re.sub(r"^(?:y[uü]klenen|d[uü]zenlenen|g[oö]rsel|video)\s*:\s*", "", ham, flags=re.IGNORECASE)
    ham = ham.splitlines()[0] if ham else ""
    cev = str.maketrans("çğıİöşüÇĞÖŞÜ", "cgiiosuCGOSU")
    temiz = ham.translate(cev).lower()
    temiz = re.sub(r"[^a-z0-9\s_-]+", " ", temiz)
    kelimeler = [w for w in re.split(r"[\s_-]+", temiz) if w]

    # Dolgu/komut kelimelerini ayıkla (en az 1 anlamlı kelime kalıyorsa)
    anlamli = [w for w in kelimeler if w not in _DOSYA_DOLGU_KELIMELER and len(w) > 1 or w.isdigit()]
    secilen = anlamli[:6] if anlamli else kelimeler[:5]
    slug = "_".join(secilen).strip("_")
    slug = re.sub(r"_+", "_", slug)[:maks_uzunluk].strip("_")

    if not slug or slug in _WINDOWS_REZERVE or len(slug) < 2:
        slug = re.sub(r"[^a-z0-9_-]", "", varsayilan.lower()) or "comolokko"

    temiz_ek = re.sub(r"[^a-zA-Z0-9_-]", "", str(ek or "").strip())
    if temiz_ek:
        return f"{slug}_{temiz_ek}.{ext}"
    return f"{slug}.{ext}"


def html_baslik_cikar(html_kodu: str, yedek_metin: str = "") -> str:
    """HTML içindeki <title> veya ilk <h1> başlığını çıkarır; jenerikse kullanıcı isteğine düşer."""
    kod = str(html_kodu or "")
    for pat in (r"<title[^>]*>(.*?)</title>", r"<h1[^>]*>(.*?)</h1>"):
        m = re.search(pat, kod, flags=re.IGNORECASE | re.DOTALL)
        if m:
            b = re.sub(r"<[^>]+>", "", m.group(1)).strip()
            b_low = b.lower()
            if b and len(b) >= 2 and b_low not in ("document", "index", "untitled", "game", "app", "canvas", "page", "comolokko"):
                return b[:70]
    return yedek_metin or "canli_canvas"


def belge_istegi_mi(metin: str) -> str | None:
    """
    Kullanıcı mesajında gerçek indirilebilir belge üretim isteği varsa türünü döndürür:
    'pdf' | 'docx' | 'pptx' | 'xlsx' | None
    Yüklenen mevcut bir belgeyi okuma/özetleme isteklerini ('bu pdf'i özetle', 'yüklediğim dosyayı oku') üretim sanmaz;
    ancak 'ÇOMÜ ders planını PDF olarak ayarla/getir/at/hazırla' gibi istekleri %100 yakalar!
    """
    m = metin.lower().strip()
    # Yalnızca mevcut/yüklenen bir dosyayı okuma/inceleme isteğiyse belge üretme
    if any(k in m for k in ["bu pdf", "yüklediğim", "eklediğim", "dosyada ne yazıyor", "pdf'te ne yazıyor", "pdf te ne yazıyor"]):
        return None
    if any(k in m for k in ["oku", "incele", "ne yazıyor", "analiz et", "çöz"]) and not any(
        k in m for k in ["pdf olarak", "pdf şeklinde", "pdf halinde", "word olarak", "excel olarak", "oluştur", "hazırla", "ayarla", "dönüştür", "at", "gönder", "ver"]
    ):
        return None

    eylem_var = any(k in m for k in [
        "oluştur", "üret", "yap", "hazırla", "ver", "çıkar", "dönüştür", "kaydet", "indir", "yaz",
        "ayarla", "getir", "at", "gönder", "bul", "derle", "topla", "düzenle", "lazım", "istiyorum",
        "olarak", "şeklinde", "halinde", "formatında",
    ])
    if not eylem_var:
        return None
    if any(k in m for k in [".pptx", "powerpoint", "sunum", "slayt"]):
        return "pptx"
    if any(k in m for k in [".xlsx", "excel", "tablo dosyası", "e-tablo", "çizelge"]):
        return "xlsx"
    if any(k in m for k in [".docx", "word dosyası", "word belgesi", "word olarak", "word şeklinde", "word halinde", "doc dosyası"]):
        return "docx"
    if any(k in m for k in [
        ".pdf", "pdf ", " pdf", "pdf'i", "pdfi", "pdf'ini", "pdfini",
        "pdf olarak", "pdf şeklinde", "pdf halinde", "pdf formatında",
        "özgeçmiş", "cv oluştur", "cv yap", "cv hazırla", "cv ayarla",
    ]):
        return "pdf"
    return None


def docx_metin_cikar(raw_bytes: bytes) -> str:
    """Word (.docx) dosyasındaki tüm paragraf ve tabloları temiz Türkçe metin olarak çıkarır."""
    try:
        from docx import Document
        doc = Document(io.BytesIO(raw_bytes))
        parcalar = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
        for tbl in doc.tables:
            for row in tbl.rows:
                hucreler = [c.text.strip().replace("\n", " ") for c in row.cells]
                if any(hucreler):
                    parcalar.append(" | ".join(hucreler))
        return "\n".join(parcalar)[:36000]
    except Exception as e:
        return f"[Word dosyası okunurken hata oluştu: {e}]"


def pptx_metin_cikar(raw_bytes: bytes) -> str:
    """PowerPoint (.pptx) sunumundaki tüm slaytları sırayla okur."""
    try:
        from pptx import Presentation
        prs = Presentation(io.BytesIO(raw_bytes))
        slayt_metinleri = []
        for idx, slide in enumerate(prs.slides, 1):
            satirlar = []
            for shape in slide.shapes:
                if shape.has_text_frame:
                    t = shape.text_frame.text.strip()
                    if t:
                        satirlar.append(t)
                if shape.has_table:
                    for row in shape.table.rows:
                        hucreler = [c.text.strip() for c in row.cells]
                        if any(hucreler):
                            satirlar.append(" | ".join(hucreler))
            if satirlar:
                slayt_metinleri.append(f"--- Slayt {idx} ---\n" + "\n".join(satirlar))
        return "\n\n".join(slayt_metinleri)[:36000]
    except Exception as e:
        return f"[PowerPoint sunumu okunurken hata oluştu: {e}]"


def xlsx_metin_cikar(raw_bytes: bytes) -> str:
    """Excel (.xlsx) çalışma kitabındaki tüm sayfaları ve tabloları okur."""
    try:
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(raw_bytes), data_only=True, read_only=True)
        sayfalar = []
        for s_ad in wb.sheetnames[:10]:
            ws = wb[s_ad]
            satirlar = []
            for r_i, row in enumerate(ws.iter_rows(values_only=True)):
                if r_i >= 250:
                    satirlar.append("... (devamı kısaltıldı)")
                    break
                vals = [str(v).strip() if v is not None else "" for v in row]
                if any(vals):
                    satirlar.append(" | ".join(vals))
            if satirlar:
                sayfalar.append(f"--- Excel Sayfası: {s_ad} ---\n" + "\n".join(satirlar))
        return "\n\n".join(sayfalar)[:36000]
    except Exception as e:
        return f"[Excel dosyası okunurken hata oluştu: {e}]"


def _turkce_font_bul() -> tuple[str | None, str | None]:
    """Windows, macOS ve Linux (Streamlit Cloud) üzerinde tam Türkçe (çğıİöşü) destekli TrueType font yolunu bulur."""
    adaylar = [
        # Linux / Streamlit Cloud
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
        # macOS (Apple Silicon & Intel)
        ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
        ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf"),
        ("/System/Library/Fonts/Supplemental/Verdana.ttf", "/System/Library/Fonts/Supplemental/Verdana Bold.ttf"),
        ("/System/Library/Fonts/Supplemental/DejaVuSans.ttf", "/System/Library/Fonts/Supplemental/DejaVuSans-Bold.ttf"),
        # Windows
        ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
        ("C:/Windows/Fonts/calibri.ttf", "C:/Windows/Fonts/calibrib.ttf"),
    ]
    for reg, bold in adaylar:
        if os.path.exists(reg):
            return reg, (bold if os.path.exists(bold) else reg)
    return None, None


def _tr_ascii_yedek(metin: str) -> str:
    cev = str.maketrans("çğıİöşüÇĞÖŞÜ", "cgiIosuCGOSU")
    return metin.translate(cev).encode("latin-1", "replace").decode("latin-1")


# ==============================================================================
# 1. MODERN TÜRKÇE PDF ÜRETİCİ (CV, Rapor, Ders Notu, Herhangi Bir Sohbet Yanıtı)
# ==============================================================================
from functools import lru_cache as _lru_cache

@_lru_cache(maxsize=64)
def markdown_to_pdf_bytes(baslik: str, icerik_md: str, alt_bilgi: str = "Comolokko AI") -> bytes:
    """Markdown veya düz Türkçe metni şık, profesyonel ve tam Türkçe Unicode PDF'e dönüştürür."""
    from fpdf import FPDF

    reg_font, bold_font = _turkce_font_bul()
    unicode_ok = bool(reg_font)

    class ComolokkoPDF(FPDF):
        def footer(self):
            self.set_y(-13)
            if unicode_ok:
                self.set_font("TRFont", "", 8)
            else:
                self.set_font("Helvetica", "", 8)
            self.set_text_color(130, 130, 130)
            yazi = f"{alt_bilgi}  •  {datetime.now().strftime('%d.%m.%Y')}  •  Sayfa {self.page_no()}"
            self.cell(0, 8, yazi if unicode_ok else _tr_ascii_yedek(yazi), align="C")

    pdf = ComolokkoPDF()
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()

    if unicode_ok:
        pdf.add_font("TRFont", "", reg_font)
        pdf.add_font("TRFont", "B", bold_font)
        f_ad = "TRFont"
    else:
        f_ad = "Helvetica"

    def _temiz(s: str) -> str:
        s = re.sub(r"\*\*(.*?)\*\*", r"\1", s)
        s = re.sub(r"`([^`]*)`", r"\1", s)
        s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
        # Emoji/4-byte karakterleri ve kontrol karakterlerini temizle
        s = "".join(ch for ch in s if 32 <= ord(ch) < 0x10000 or ch in "\t")
        # FPDF2'nin çok uzun boşluksuz URL/tokenlarda satır sığmama çökmesini önle
        s = re.sub(r"(\S{58})(?=\S)", r"\1 ", s)
        return s if unicode_ok else _tr_ascii_yedek(s)

    def _guvenli_satir(w: float, h: float, metin_s: str, fill: bool = False):
        try:
            pdf.multi_cell(w, h, _temiz(metin_s), fill=fill)
        except Exception:
            try:
                pdf.set_x(14)
                pdf.multi_cell(182, h, _tr_ascii_yedek(str(metin_s))[:400], fill=fill)
            except Exception:
                pass

    # Üst Şık Şerit Başlık
    pdf.set_fill_color(24, 24, 27)
    pdf.rect(0, 0, 210, 28, style="F")
    pdf.set_xy(14, 7)
    pdf.set_font(f_ad, "B", 16)
    pdf.set_text_color(245, 244, 240)
    pdf.multi_cell(182, 8, _temiz(baslik or "Comolokko AI Belgesi"))
    pdf.set_xy(14, 19)
    pdf.set_font(f_ad, "", 8.5)
    pdf.set_text_color(217, 119, 87)
    pdf.cell(0, 5, _temiz(f"Comolokko AI Belge Motoru  •  {datetime.now().strftime('%d.%m.%Y %H:%M')}"))
    pdf.set_y(34)

    # İçerik satırlarını düzenli işle
    satirlar = icerik_md.replace("\r\n", "\n").split("\n")
    kod_blogunda = False
    for satir in satirlar:
        s = satir.strip()
        if s.startswith("```"):
            kod_blogunda = not kod_blogunda
            pdf.ln(2)
            continue
        if not s:
            pdf.ln(3)
            continue
        if s in ("---", "***", "___"):
            pdf.set_draw_color(210, 210, 215)
            pdf.line(14, pdf.get_y() + 1, 196, pdf.get_y() + 1)
            pdf.ln(4)
            continue

        pdf.set_x(14)
        if kod_blogunda:
            pdf.set_font(f_ad, "", 8.5)
            pdf.set_fill_color(244, 244, 246)
            pdf.set_text_color(35, 35, 40)
            _guvenli_satir(182, 5.2, satir, fill=True)
        elif s.startswith("### "):
            pdf.ln(2)
            pdf.set_font(f_ad, "B", 11.5)
            pdf.set_text_color(217, 119, 87)
            _guvenli_satir(182, 6.5, s[4:])
        elif s.startswith("## "):
            pdf.ln(3)
            pdf.set_font(f_ad, "B", 13)
            pdf.set_text_color(30, 30, 36)
            _guvenli_satir(182, 7.5, s[3:])
            pdf.set_draw_color(217, 119, 87)
            pdf.line(14, pdf.get_y(), 65, pdf.get_y())
            pdf.ln(2)
        elif s.startswith("# "):
            pdf.ln(3)
            pdf.set_font(f_ad, "B", 14.5)
            pdf.set_text_color(20, 20, 25)
            _guvenli_satir(182, 8, s[2:])
        elif s.startswith(("- ", "* ", "• ")):
            pdf.set_font(f_ad, "", 10)
            pdf.set_text_color(45, 45, 50)
            pdf.set_x(18)
            _guvenli_satir(178, 5.8, "•  " + s[2:])
        else:
            pdf.set_font(f_ad, "", 10)
            pdf.set_text_color(40, 40, 45)
            _guvenli_satir(182, 6, s)

    return bytes(pdf.output())


# ==============================================================================
# 2. GERÇEK WORD (.DOCX) BELGE ÜRETİCİ
# ==============================================================================
def markdown_to_docx_bytes(baslik: str, icerik_md: str) -> bytes:
    """Türkçe Markdown içeriğini şık Word (.docx) belgesine dönüştürür."""
    from docx import Document
    from docx.shared import Pt, RGBColor

    doc = Document()
    h = doc.add_heading(baslik or "Comolokko AI Belgesi", level=0)
    for run in h.runs:
        run.font.color.rgb = RGBColor(217, 119, 87)

    meta = doc.add_paragraph(f"Comolokko AI tarafından oluşturuldu • {datetime.now().strftime('%d.%m.%Y %H:%M')}")
    if meta.runs:
        meta.runs[0].font.size = Pt(9)
        meta.runs[0].font.color.rgb = RGBColor(120, 120, 120)

    for satir in icerik_md.replace("\r\n", "\n").split("\n"):
        s = satir.strip()
        if not s or s.startswith("```") or s in ("---", "***"):
            continue
        temiz = re.sub(r"\*\*(.*?)\*\*", r"\1", s)
        temiz = re.sub(r"`([^`]*)`", r"\1", temiz)
        if s.startswith("### "):
            doc.add_heading(temiz[4:], level=3)
        elif s.startswith("## "):
            doc.add_heading(temiz[3:], level=2)
        elif s.startswith("# "):
            doc.add_heading(temiz[2:], level=1)
        elif s.startswith(("- ", "* ", "• ")):
            doc.add_paragraph(temiz[2:], style="List Bullet")
        else:
            doc.add_paragraph(temiz)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ==============================================================================
# 3. GERÇEK POWERPOINT (.PPTX) SUNUM ÜRETİCİ
# ==============================================================================
def json_to_pptx_bytes(sunum_verisi: dict) -> bytes:
    """Yapılandırılmış slayt JSON'undan modern koyu temalı PowerPoint (.pptx) sunumu üretir."""
    from pptx import Presentation
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    bos_layout = prs.slide_layouts[6]

    def _koyu_arka(slide):
        bg = slide.background
        fill = bg.fill
        fill.solid()
        fill.fore_color.rgb = RGBColor(19, 19, 18)

    # Kapak Slaytı
    kapak = prs.slides.add_slide(bos_layout)
    _koyu_arka(kapak)
    tb = kapak.shapes.add_textbox(Inches(1.0), Inches(2.2), Inches(11.3), Inches(2.0))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = sunum_verisi.get("baslik", "Comolokko AI Sunumu")
    p.font.size = Pt(44)
    p.font.bold = True
    p.font.color.rgb = RGBColor(244, 243, 239)

    p2 = tf.add_paragraph()
    p2.text = sunum_verisi.get("alt_baslik", f"Comolokko AI Sunum Stüdyosu • {datetime.now().strftime('%d.%m.%Y')}")
    p2.font.size = Pt(20)
    p2.font.color.rgb = RGBColor(217, 119, 87)

    # İçerik Slaytları
    for idx, sl in enumerate(sunum_verisi.get("slaytlar", []), 1):
        slide = prs.slides.add_slide(bos_layout)
        _koyu_arka(slide)

        tbox = slide.shapes.add_textbox(Inches(0.9), Inches(0.6), Inches(11.5), Inches(1.1))
        ttf = tbox.text_frame
        ttf.word_wrap = True
        tp = ttf.paragraphs[0]
        tp.text = f"{idx}. {sl.get('baslik', 'Slayt')}"
        tp.font.size = Pt(32)
        tp.font.bold = True
        tp.font.color.rgb = RGBColor(217, 119, 87)

        bbox = slide.shapes.add_textbox(Inches(1.0), Inches(1.9), Inches(11.3), Inches(4.8))
        btf = bbox.text_frame
        btf.word_wrap = True
        for m_i, madde in enumerate(sl.get("maddeler", [])):
            bp = btf.paragraphs[0] if m_i == 0 else btf.add_paragraph()
            bp.text = f"•  {madde}"
            bp.font.size = Pt(21)
            bp.font.color.rgb = RGBColor(236, 236, 232)
            bp.space_after = Pt(14)

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


# ==============================================================================
# 4. GERÇEK EXCEL (.XLSX) TABLO ÜRETİCİ
# ==============================================================================
def json_to_xlsx_bytes(tablo_verisi: dict) -> bytes:
    """Yapılandırılmış tablo JSON'undan biçimlendirilmiş Excel (.xlsx) dosyası üretir."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment

    wb = Workbook()
    ws = wb.active
    temiz_sayfa = re.sub(r"[\[\]:*?/\\]", "", str(tablo_verisi.get("sayfa_adi", "Comolokko Tablo"))).strip()[:30]
    ws.title = temiz_sayfa or "Comolokko Tablo"

    basliklar = tablo_verisi.get("sutunlar", ["Sütun 1", "Sütun 2"])
    satirlar = tablo_verisi.get("satirlar", [])

    header_fill = PatternFill("solid", fgColor="D97757")
    header_font = Font(bold=True, color="FFFFFF", size=11)

    def _excel_hucre_guvenli(deger):
        if isinstance(deger, (dict, list, tuple, set)):
            deger = json.dumps(deger, ensure_ascii=False)
        if isinstance(deger, str) and deger and deger[0] in ("=", "+", "-", "@", "\t", "\r"):
            return "'" + deger
        return deger

    for c_i, col_name in enumerate(basliklar, 1):
        cell = ws.cell(row=1, column=c_i, value=_excel_hucre_guvenli(str(col_name)))
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for r_i, row in enumerate(satirlar, 2):
        for c_i, val in enumerate(row, 1):
            ws.cell(row=r_i, column=c_i, value=_excel_hucre_guvenli(val))

    for col in ws.columns:
        max_len = max((len(str(c.value or "")) for c in col), default=12)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 5, 45)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ==============================================================================
# 5. YAPAY ZEKA İLE OTOMATİK BELGE ÜRETİM ORKESTRATÖRÜ
# ==============================================================================
def yapay_zeka_belge_uret(kullanici_istegi: str, belge_turu: str, llm_fn, web_ara_fn=None) -> dict | None:
    """
    Kullanıcının Türkçe isteğine göre (gerekirse canlı web aramasıyla güncel bilgileri toplayarak)
    Gemini ile zengin içerik oluşturur ve gerçek indirilebilir (.pdf / .docx / .pptx / .xlsx) döndürür.
    """
    web_baglam = ""
    if web_ara_fn is not None:
        try:
            temiz_sorgu = re.sub(
                r"\b(pdf|word|docx|pptx|xlsx|excel|olarak|şeklinde|halinde|hazırla|oluştur|ayarla|getir|at|gönder|ver|yap|lütfen|bana)\b",
                " ",
                kullanici_istegi,
                flags=re.IGNORECASE,
            )
            temiz_sorgu = re.sub(r"\s+", " ", temiz_sorgu).strip()
            if len(temiz_sorgu) >= 4:
                sonuclar = web_ara_fn(temiz_sorgu, max_sonuc=5) or []
                if sonuclar:
                    satirlar = [f"- [{s.get('kaynak', 'Kaynak')}]: {s.get('ozet', '')}" for s in sonuclar[:5]]
                    web_baglam = "\n\nGÜNCEL CANLI WEB KAYNAKLARI (Belgeyi bu gerçek verilerle zenginleştir):\n" + "\n".join(satirlar)
        except Exception:
            pass

    istek_tam = f"{kullanici_istegi}{web_baglam}"
    if belge_turu in ("pdf", "docx"):
        sistem = (
            "Sen profesyonel bir Türkçe belge, akademik müfredat/ders planı, CV ve rapor yazarısın. "
            "Kullanıcının istediği belgeyi eksiksiz, kullanıma hazır, detaylı ve kusursuz Türkçe Markdown formatında yaz. "
            "İlk satır mutlaka '# Belge Başlığı' olsun, alt bölümler '## Bölüm Adı' ve maddeler '- ...' şeklinde düzenlensin. "
            "Üniversite ders planı, mevzuat veya kurum bilgisi istendiyse verilen canlı web kaynaklarını ve bilgi birikimini kullanarak "
            "dönem dönem / bölüm bölüm eksiksiz içerik derle. "
            "ASLA 'ben PDF oluşturamam', 'şu linkten indirebilirsin' veya 'web sitesine gidip bakabilirsin' diyerek geçiştirme — doğrudan gerçek belge içeriğini yaz!"
        )
        icerik = llm_fn(
            [{"role": "system", "content": sistem}, {"role": "user", "content": istek_tam}],
            stream=False,
            max_tokens=8192,
        )
        if not icerik or len(icerik.strip()) < 20:
            return None
        ilk_satir = icerik.strip().split("\n")[0].lstrip("# ").strip()
        baslik = ilk_satir[:70] if ilk_satir else "Comolokko Belgesi"
        kaynak_ad = baslik if baslik and baslik != "Comolokko Belgesi" else kullanici_istegi
        if belge_turu == "pdf":
            raw = markdown_to_pdf_bytes(baslik, icerik)
            return {
                "tur": "pdf",
                "dosya_adi": akilli_dosya_adi(kaynak_ad, "pdf", varsayilan="belge"),
                "mime": "application/pdf",
                "baslik": baslik,
                "ozet_md": icerik,
                "bytes": raw,
            }
        else:
            raw = markdown_to_docx_bytes(baslik, icerik)
            return {
                "tur": "docx",
                "dosya_adi": akilli_dosya_adi(kaynak_ad, "docx", varsayilan="belge"),
                "mime": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "baslik": baslik,
                "ozet_md": icerik,
                "bytes": raw,
            }

    if belge_turu == "pptx":
        sistem = (
            "Sen profesyonel bir sunum tasarımcısısın. YALNIZCA geçerli bir JSON döndür (markdown/açıklama yok):\n"
            '{"baslik":"Sunum Başlığı","alt_baslik":"Alt başlık","slaytlar":[{"baslik":"Slayt Başlığı","maddeler":["Madde 1","Madde 2","Madde 3","Madde 4"]}]}\n'
            "En az 6, en fazla 10 doyurucu Türkçe slayt üret."
        )
        ham = llm_fn(
            [{"role": "system", "content": sistem}, {"role": "user", "content": istek_tam}],
            stream=False,
            max_tokens=4096,
        )
        ham = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(ham).strip(), flags=re.IGNORECASE)
        i1, i2 = ham.find("{"), ham.rfind("}")
        if i1 != -1 and i2 != -1:
            try:
                veri = json.loads(ham[i1 : i2 + 1])
                raw = json_to_pptx_bytes(veri)
                ozet_md = f"### {veri.get('baslik', 'Sunum')}\n" + "\n".join(
                    f"- **Slayt {i+1}:** {s.get('baslik', '')}" for i, s in enumerate(veri.get("slaytlar", []))
                )
                return {
                    "tur": "pptx",
                    "dosya_adi": akilli_dosya_adi(veri.get("baslik") or kullanici_istegi, "pptx", varsayilan="sunum"),
                    "mime": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                    "baslik": veri.get("baslik", "Sunum"),
                    "ozet_md": ozet_md,
                    "bytes": raw,
                }
            except Exception:
                return None

    if belge_turu == "xlsx":
        sistem = (
            "Sen uzman bir veri ve Excel tablo tasarımcısısın. YALNIZCA geçerli bir JSON döndür:\n"
            '{"sayfa_adi":"Tablo","baslik":"Tablo Başlığı","sutunlar":["Sütun 1","Sütun 2"],"satirlar":[["değer1","değer2"]]}\n'
            "En az 8 satırlık gerçekçi ve düzenli Türkçe tablo üret."
        )
        ham = llm_fn(
            [{"role": "system", "content": sistem}, {"role": "user", "content": istek_tam}],
            stream=False,
            max_tokens=4096,
        )
        ham = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(ham).strip(), flags=re.IGNORECASE)
        i1, i2 = ham.find("{"), ham.rfind("}")
        if i1 != -1 and i2 != -1:
            try:
                veri = json.loads(ham[i1 : i2 + 1])
                raw = json_to_xlsx_bytes(veri)
                ozet_md = f"### {veri.get('baslik', 'Excel Tablosu')}\n**Sütunlar:** {', '.join(str(x) for x in veri.get('sutunlar', []))} ({len(veri.get('satirlar', []))} satır)"
                return {
                    "tur": "xlsx",
                    "dosya_adi": akilli_dosya_adi(veri.get("baslik") or kullanici_istegi, "xlsx", varsayilan="tablo"),
                    "mime": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    "baslik": veri.get("baslik", "Excel Tablosu"),
                    "ozet_md": ozet_md,
                    "bytes": raw,
                }
            except Exception:
                return None
    return None
