import os
import io
import re
import json
import base64
import subprocess
from pathlib import Path
from datetime import datetime


# Kesinlikle engellenecek yıkıcı, gizlenmiş veya kalıcılık kuran sistem komutları (sert güvenlik kalkanı)
YASAKLI_DESENLER = [
    r"\bformat\s+[a-z]:",
    r"\bdiskpart\b",
    r"\brm\s+-rf\s+/",
    r"\bdel\s+/[sqf]+\s+[a-z]:[\\/]",
    r"\bremove-item\b.*-recurse.*\b[a-z]:[\\/](\s|$|windows|users[\\/]?\s*$)",
    r"\breg\s+(delete|add)\s+hklm",
    r"\breg\s+add\b.*\\run\b",
    r"\bbcdedit\b",
    r"\bcipher\s+/w",
    r"\bshutdown\s+/s",
    r"\bstop-computer\b",
    r"\brestart-computer\b",
    r"\bmkfs\b",
    r"\bnet\s+user\b",
    r"\bnew-localuser\b",
    r"\btakeown\b",
    r"\bicacls\b.*:f",
    r"(?:^|\s)-(?:e|ec|enc|encodedcommand)\s+[a-z0-9+/=]{12,}",
    r"\b(?:iex|invoke-expression)\b",
    r"\b(?:downloadstring|downloadfile|net\.webclient)\b",
    r"\b(?:certutil|bitsadmin)\b.*(?:-urlcache|/transfer)",
    r"\b(?:set-mppreference|add-mppreference)\b",
    r"\bschtasks\s+/create\b",
    r"secrets\.toml",
    r"\b(?:cmdkey|mimikatz|procdump|lsass)\b",
    r"\b(?:curl|wget)\b.*\|\s*(?:sh|bash|zsh|powershell|iex)\b",
    r"\bsudo\s+",
    r"\brm\s+-rf\s+(?:~|\$home|\*|/etc|/usr|/system)(?:\s|/|$)",
]


def _dosya_yazma_guvenli_mi(yol_s: str) -> tuple[bool, str]:
    """Sistem klasörlerine, Windows/macOS başlangıç veya gizli kimlik klasörlerine yazmayı engeller."""
    try:
        cozulen = str(Path(yol_s).resolve()).lower().replace("\\", "/")
    except Exception:
        return False, "Geçersiz dosya yolu."
    yasakli_yollar = [
        "/windows/", "system32", "syswow64",
        "/program files", "/programdata/",
        "/start menu/programs/startup", "/.streamlit/", "secrets.toml",
        "/.ssh/", "/.aws/", "/.gnupg/", "/.env",
        "/system/", "/library/launch", "/etc/", "/usr/",
    ]
    if any(y in cozulen for y in yasakli_yollar):
        return False, "Güvenlik Kalkanı: Sistem, başlangıç veya gizli yapılandırma klasörüne yazma engellendi."
    return True, "Uygun"


def pc_komutu_guvenli_mi(komut: str) -> tuple[bool, str]:
    """Komutu sert güvenlik kara listesine göre denetler."""
    k_low = (komut or "").strip().lower()
    if not k_low:
        return False, "Boş komut çalıştırılamaz."
    for desen in YASAKLI_DESENLER:
        if re.search(desen, k_low, flags=re.IGNORECASE):
            return False, "Güvenlik Kalkanı: Sistem bütünlüğünü tehlikeye atabilecek yıkıcı komut engellendi."
    return True, "Onay için hazır"


def pc_istegi_mi(metin: str) -> bool:
    """Sohbet mesajının kullanıcının yerel Windows bilgisayarına yönelik bir eylem isteği olup olmadığını algılar."""
    if os.name != "nt":
        return False
    m = metin.lower()
    if any(k in m for k in [
        "bilgisayarımda", "bilgisayardan", "masaüstümde", "masaüstündeki", "masaüstüne",
        "klasör oluştur", "klasör aç", "dosyaları listele", "dosyaları düzenle", "dosyaları ayır",
        "not defterini aç", "hesap makinesini aç", "spotify'ı aç", "spotify aç", "chrome'u aç",
        "edge'i aç", "discord'u aç", "vs code", "vscode", "görev yöneticisini aç",
        "ekran kartı sıcaklığı", "ram kullanımı", "cpu kullanımı", "disk alanı",
        "powershell çalıştır", "komut çalıştır", "uygulamasını aç", "uygulamayı aç",
        "sesi kıs", "sesi aç", "sesi kapat", "ekran görüntüsü al", "ekranıma bak",
        "ekranımdaki", "panodaki", "panoya kopyala", "wifi", "açık portlar"
    ]):
        return True
    return False


def _masaustu_yolu() -> str:
    od = Path.home() / "OneDrive" / "Desktop"
    return str(od) if od.exists() else str(Path.home() / "Desktop")


def pc_eylem_planla(kullanici_istegi: str, llm_fn=None) -> dict | None:
    """
    Kullanıcının Türkçe bilgisayar isteğini ÇOK ADIMLI güvenli Windows 11 eylem planına dönüştürür.
    Desteklenen adım tipleri:
      - 'powershell'            : PowerShell komutu çalıştır (dosya, klasör, uygulama, ses, ağ, sistem, zip, proje vb.)
      - 'dosya_yaz'             : Belirtilen dosya yoluna doğrudan UTF-8 metin/kod dosyası yaz
      - 'ekran_goruntusu_analiz': Ekran görüntüsü al ve Gemini Vision ile analiz et
    ASLA kendiliğinden çalıştırmaz — sadece kullanıcının onayına sunulacak plan JSON'u üretir!
    """
    if os.name != "nt":
        return None

    masaustu = _masaustu_yolu()
    ev = str(Path.home())

    sistem = (
        "Sen Windows 11 için gelişmiş, çok adımlı bir Bilgisayar Kontrol Ajanı Planlayıcısısın (Comolokko PC Ajanı v2). "
        "Kullanıcının Türkçe isteğini eksiksiz gerçekleştirecek 1 ile 5 arası mantıklı adım planla.\n"
        f"Masaüstü yolu: {masaustu}\n"
        f"Ev klasörü: {ev}\n"
        "YALNIZCA geçerli bir JSON nesnesi döndür (başka metin veya markdown çiti koyma):\n"
        "{\n"
        '  "baslik": "Kısa genel görev başlığı",\n'
        '  "aciklama": "Bu görev onaylandığında bilgisayarda tam olarak neler yapılacağının net Türkçe özeti",\n'
        '  "risk": "dusuk" | "orta" | "yuksek",\n'
        '  "adimlar": [\n'
        '    {"tip": "powershell", "adim_baslik": "Adım adı", "komut": "PowerShell komutu"},\n'
        '    {"tip": "dosya_yaz", "adim_baslik": "Dosya oluştur", "yol": "tam_dosya_yolu", "icerik": "dosya içeriği"},\n'
        '    {"tip": "ekran_goruntusu_analiz", "adim_baslik": "Ekranı gör ve analiz et", "soru": "Ekranda neye bakılacak"}\n'
        "  ]\n"
        "}\n"
        "YETENEK İPUÇLARI:\n"
        "- Ekranına bak / ekran görüntüsü al / ekrandaki hatayı çöz istenirse tip='ekran_goruntusu_analiz' kullan.\n"
        "- Kod/not/proje dosyası oluşturma istenirse tip='dosya_yaz' ile gerçek dosya yaz, gerekirse sonraki adımda 'Start-Process code ...' veya python ile çalıştır.\n"
        "- Masaüstü düzenleme / klasörleme / ZIP / uygulama açma-kapama / pano (Get-Clipboard / Set-Clipboard) / tarayıcıda YouTube veya Google açma (Start-Process 'https://...') / ses kontrolü / ağ-port-süreç-GPU analizi için temiz PowerShell yaz.\n"
        "- Yıkıcı silme, format, sistem kapatma, kayıt defteri silme ASLA önerme."
    )
    mesajlar = [
        {"role": "system", "content": sistem},
        {"role": "user", "content": f"Kullanıcı isteği: {kullanici_istegi}"},
    ]

    if llm_fn is not None:
        try:
            ham = llm_fn(mesajlar, stream=False, max_tokens=2048)
            ham = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(ham).strip(), flags=re.IGNORECASE)
            ilk, son = ham.find("{"), ham.rfind("}")
            if ilk != -1 and son != -1:
                plan = json.loads(ham[ilk : son + 1])
                adimlar = plan.get("adimlar")
                if not isinstance(adimlar, list) or not adimlar:
                    tek_k = str(plan.get("komut", "")).strip()
                    if tek_k:
                        adimlar = [{"tip": "powershell", "adim_baslik": plan.get("baslik", "Komut"), "komut": tek_k}]
                    else:
                        return None

                hepsi_guvenli = True
                guvenlik_notu = "Onay için hazır"
                komut_ozetleri = []
                for ad in adimlar:
                    tip = ad.get("tip", "powershell")
                    if tip == "powershell":
                        k = str(ad.get("komut", "")).strip()
                        ok, neden = pc_komutu_guvenli_mi(k)
                        if not ok:
                            hepsi_guvenli = False
                            guvenlik_notu = neden
                        komut_ozetleri.append(k)
                    elif tip == "dosya_yaz":
                        yol = str(ad.get("yol", "")).strip()
                        d_ok, d_neden = _dosya_yazma_guvenli_mi(yol)
                        if not d_ok:
                            hepsi_guvenli = False
                            guvenlik_notu = d_neden
                        komut_ozetleri.append(f"# Dosya Yaz: {yol}")
                    elif tip == "ekran_goruntusu_analiz":
                        komut_ozetleri.append(f"# Ekran Görüntüsü Al ve Vision Analiz Et: {ad.get('soru', kullanici_istegi)}")

                plan["adimlar"] = adimlar
                plan["komut"] = "\n".join(komut_ozetleri)
                plan["guvenli"] = hepsi_guvenli
                plan["guvenlik_notu"] = guvenlik_notu
                plan["istek"] = kullanici_istegi
                plan["tarih"] = datetime.now().strftime("%H:%M:%S")
                return plan
        except Exception:
            pass
    return None


def pc_eylemi_calistir(komut: str, timeout_sn: int = 30) -> dict:
    """Tek bir onaylı PowerShell komutunu Windows'ta çalıştırır."""
    if os.name != "nt":
        return {"basarili": False, "kod": -1, "cikti": "", "hata": "PC Ajanı sadece yerel Windows bilgisayarda çalışır."}

    guvenli, neden = pc_komutu_guvenli_mi(komut)
    if not guvenli:
        return {"basarili": False, "kod": -1, "cikti": "", "hata": neden}

    try:
        tam_komut = f"[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; {komut}"
        cf = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        res = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", tam_komut],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sn,
            creationflags=cf,
        )
        return {
            "basarili": res.returncode == 0,
            "kod": res.returncode,
            "cikti": (res.stdout or "").strip()[:6000],
            "hata": (res.stderr or "").strip()[:2000],
        }
    except subprocess.TimeoutExpired:
        return {"basarili": False, "kod": -1, "cikti": "", "hata": f"İşlem {timeout_sn} saniye zaman aşımına uğradı."}
    except Exception as e:
        return {"basarili": False, "kod": -1, "cikti": "", "hata": str(e)}


def pc_plani_calistir(plan: dict, llm_fn=None) -> dict:
    """
    Kullanıcı tarafından ONAYLANAN çok adımlı PC Ajanı planını sırayla yürütür.
    Ekran görüntüsü analizi, dosya yazma ve PowerShell adımlarının tamamını destekler.
    """
    if os.name != "nt":
        return {"basarili": False, "adim_sonuclari": [], "ozet": "Sadece yerel Windows'ta çalışır.", "ekran_img": None}

    adimlar = plan.get("adimlar") or [{"tip": "powershell", "adim_baslik": plan.get("baslik", "Komut"), "komut": plan.get("komut", "")}]
    sonuclar = []
    tum_basarili = True
    ekran_img = None
    vision_yorumu = ""

    for idx, ad in enumerate(adimlar, 1):
        tip = ad.get("tip", "powershell")
        ad_baslik = ad.get("adim_baslik", f"Adım {idx}")

        if tip == "dosya_yaz":
            yol_s = str(ad.get("yol", "")).strip()
            icerik = str(ad.get("icerik", ""))
            d_ok, d_neden = _dosya_yazma_guvenli_mi(yol_s)
            if not d_ok:
                sonuclar.append({"baslik": ad_baslik, "basarili": False, "cikti": "", "hata": d_neden})
                tum_basarili = False
                continue
            try:
                p = Path(yol_s)
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(icerik, encoding="utf-8")
                sonuclar.append({"baslik": ad_baslik, "basarili": True, "cikti": f"Dosya kaydedildi: {p} ({len(icerik)} karakter)", "hata": ""})
            except Exception as e:
                sonuclar.append({"baslik": ad_baslik, "basarili": False, "cikti": "", "hata": str(e)})
                tum_basarili = False

        elif tip == "ekran_goruntusu_analiz":
            try:
                from PIL import ImageGrab
                img = ImageGrab.grab().convert("RGB")
                ekran_img = img.copy()
                opt = img.copy()
                opt.thumbnail((1400, 1400))
                buf = io.BytesIO()
                opt.save(buf, format="JPEG", quality=85)
                b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
                soru = ad.get("soru") or plan.get("istek") or "Bu ekran görüntüsünü analiz et."
                if llm_fn is not None:
                    vision_yorumu = llm_fn(
                        [
                            {"role": "system", "content": "Sen Windows ekranını analiz eden zeki bir Türkçe asistansın. Ekrandaki her şeyi net ve adım adım açıkla, hata varsa çöz."},
                            {"role": "user", "content": soru},
                        ],
                        gorseller_b64=[b64],
                        stream=False,
                        max_tokens=2048,
                    )
                sonuclar.append({"baslik": ad_baslik, "basarili": True, "cikti": vision_yorumu or "Ekran görüntüsü alındı.", "hata": ""})
            except Exception as e:
                sonuclar.append({"baslik": ad_baslik, "basarili": False, "cikti": "", "hata": str(e)})
                tum_basarili = False

        else:
            komut = str(ad.get("komut", "")).strip()
            res = pc_eylemi_calistir(komut)
            if not res["basarili"]:
                tum_basarili = False
            sonuclar.append({"baslik": ad_baslik, "komut": komut, "basarili": res["basarili"], "cikti": res["cikti"], "hata": res["hata"]})

    birlestirilmis_cikti = "\n\n".join(
        f"[{s['baslik']}]\n{s['cikti'] or s['hata'] or 'Tamamlandı.'}" for s in sonuclar
    )
    return {
        "basarili": tum_basarili,
        "adim_sonuclari": sonuclar,
        "cikti": birlestirilmis_cikti,
        "hata": "\n".join(s["hata"] for s in sonuclar if s["hata"]),
        "ekran_img": ekran_img,
        "vision_yorumu": vision_yorumu,
    }


def hizli_sistem_ozeti() -> dict:
    """Salt-okunur canlı CPU, RAM, Disk ve GPU (NVIDIA) özeti döndürür."""
    ozet = {"gpu": "Bilinmiyor", "ram": "Bilinmiyor", "disk": "Bilinmiyor"}
    if os.name != "nt":
        return ozet
    try:
        r_gpu = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=4
        )
        if r_gpu.returncode == 0 and r_gpu.stdout.strip():
            parcalar = [p.strip() for p in r_gpu.stdout.strip().split(",")]
            if len(parcalar) >= 5:
                ozet["gpu"] = f"{parcalar[0]} • %{parcalar[2]} • {parcalar[1]}°C • {parcalar[3]}/{parcalar[4]} MB"
    except Exception:
        pass
    try:
        ps = (
            "$os = Get-CimInstance Win32_OperatingSystem; "
            "$used = [math]::Round(($os.TotalVisibleMemorySize - $os.FreePhysicalMemory)/1MB, 1); "
            "$tot = [math]::Round($os.TotalVisibleMemorySize/1MB, 1); "
            "$d = Get-PSDrive C; "
            "$dfree = [math]::Round($d.Free/1GB, 1); "
            "$dtot = [math]::Round(($d.Used+$d.Free)/1GB, 1); "
            "Write-Output \"$used / $tot GB|$dfree GB boş / $dtot GB\""
        )
        r_sys = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=6)
        if r_sys.returncode == 0 and "|" in r_sys.stdout:
            ram_s, disk_s = r_sys.stdout.strip().split("|", 1)
            ozet["ram"] = ram_s
            ozet["disk"] = disk_s
    except Exception:
        pass
    return ozet
