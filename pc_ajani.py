import os
import re
import json
import subprocess
from pathlib import Path
from datetime import datetime


# Kesinlikle engellenecek yıkıcı sistem komutları (LLM halüsinasyonuna karşı sert güvenlik kalkanı)
YASAKLI_DESENLER = [
    r"\bformat\s+[a-z]:",
    r"\bdiskpart\b",
    r"\brm\s+-rf\s+/",
    r"\bdel\s+/[sqf]+\s+[a-z]:[\\/]",
    r"\bremove-item\b.*-recurse.*\b[a-z]:[\\/](\s|$|windows|users[\\/]?\s*$)",
    r"\breg\s+delete\s+hklm",
    r"\bbcdedit\b",
    r"\bcipher\s+/w",
    r"\bshutdown\s+/s",
    r"\bstop-computer\b",
    r"\brestart-computer\b",
    r"\bmkfs\b",
    r"\bnet\s+user\b",
    r"\btakeown\b",
    r"\bicacls\b.*:f",
]


def pc_komutu_guvenli_mi(komut: str) -> tuple[bool, str]:
    """Komutu sert güvenlik kara listesine göre denetler."""
    k_low = (komut or "").strip().lower()
    if not k_low:
        return False, "Boş komut çalıştırılamaz."
    for desen in YASAKLI_DESENLER:
        if re.search(desen, k_low, flags=re.IGNORECASE):
            return False, f"Güvenlik Kalkanı: Sistem bütünlüğünü tehlikeye atabilecek yıkıcı komut engellendi."
    return True, "Onay için hazır"


def pc_istegi_mi(metin: str) -> bool:
    """Sohbet mesajının kullanıcının yerel Windows bilgisayarına yönelik bir eylem isteği olup olmadığını algılar."""
    if os.name != "nt":
        return False
    m = metin.lower()
    if any(k in m for k in [
        "bilgisayarımda", "bilgisayardan", "masaüstümde", "masaüstündeki", "masaüstüne",
        "klasör oluştur", "klasör aç", "dosyaları listele", "not defterini aç",
        "hesap makinesini aç", "spotify'ı aç", "spotify aç", "chrome'u aç", "edge'i aç",
        "discord'u aç", "görev yöneticisini aç", "ekran kartı sıcaklığı", "ram kullanımı",
        "cpu kullanımı", "disk alanı", "powershell çalıştır", "komut çalıştır",
        "uygulamasını aç", "uygulamayı aç", "sesi kıs", "sesi aç", "sesi kapat"
    ]):
        return True
    return False


def pc_eylem_planla(kullanici_istegi: str, llm_fn=None) -> dict | None:
    """
    Kullanıcının Türkçe bilgisayar isteğini Windows 11 PowerShell eylem planına dönüştürür.
    ASLA kendiliğinden çalıştırmaz — sadece kullanıcının onayına sunulacak plan JSON'u üretir!
    """
    if os.name != "nt":
        return None

    masaustu = str(Path.home() / "OneDrive" / "Desktop")
    if not Path(masaustu).exists():
        masaustu = str(Path.home() / "Desktop")

    sistem = (
        "Sen Windows 11 için güvenli bir Bilgisayar Kontrol Planlayıcısısın (Comolokko PC Ajanı). "
        "Kullanıcının Türkçe isteğini yerine getirecek TEK bir temiz, kısa ve güvenli PowerShell komutu planla.\n"
        f"Kullanıcının Masaüstü yolu: {masaustu}\n"
        f"Kullanıcı ev klasörü: {Path.home()}\n"
        "YALNIZCA geçerli bir JSON nesnesi döndür (başka metin veya markdown koyma):\n"
        "{\n"
        '  "baslik": "Kısa eylem başlığı (örn: Masaüstü Dosyalarını Listele)",\n'
        '  "aciklama": "Bu işlem onaylandığında bilgisayarda tam olarak ne olacağının net Türkçe açıklaması",\n'
        '  "risk": "dusuk" | "orta" | "yuksek",\n'
        '  "komut": "Çalıştırılacak tek satırlık temiz PowerShell komutu"\n'
        "}\n"
        "KURALLAR:\n"
        "- Yıkıcı silme, format, sistem kapatma, kayıt defteri silme ASLA önerme.\n"
        "- Uygulama açmak için Start-Process kullan (ör. Start-Process calc, Start-Process notepad, Start-Process msedge 'https://youtube.com', Start-Process spotify).\n"
        "- Sistem/GPU bilgisi için Get-CimInstance / nvidia-smi kullan.\n"
        "- Dosya oluşturma/listeleme için UTF-8 güvenli PowerShell komutları yaz."
    )
    mesajlar = [
        {"role": "system", "content": sistem},
        {"role": "user", "content": f"Kullanıcı isteği: {kullanici_istegi}"},
    ]

    if llm_fn is not None:
        try:
            ham = llm_fn(mesajlar, stream=False, max_tokens=600)
            ham = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(ham).strip(), flags=re.IGNORECASE)
            ilk, son = ham.find("{"), ham.rfind("}")
            if ilk != -1 and son != -1:
                plan = json.loads(ham[ilk : son + 1])
                komut = str(plan.get("komut", "")).strip()
                guvenli, neden = pc_komutu_guvenli_mi(komut)
                plan["guvenli"] = guvenli
                plan["guvenlik_notu"] = neden
                plan["istek"] = kullanici_istegi
                plan["tarih"] = datetime.now().strftime("%H:%M:%S")
                return plan
        except Exception:
            pass
    return None


def pc_eylemi_calistir(komut: str, timeout_sn: int = 25) -> dict:
    """Kullanıcı açıkça 'Onayla ve Çalıştır' butonuna bastıktan sonra komutu Windows PowerShell'de çalıştırır."""
    if os.name != "nt":
        return {"basarili": False, "cikti": "", "hata": "PC Ajanı sadece yerel Windows bilgisayarda çalışır."}

    guvenli, neden = pc_komutu_guvenli_mi(komut)
    if not guvenli:
        return {"basarili": False, "cikti": "", "hata": neden}

    try:
        tam_komut = f"[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; {komut}"
        res = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", tam_komut],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sn,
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
