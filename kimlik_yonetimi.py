import os
import re
import sys
import json
import time
import hmac
import smtplib
import hashlib
import secrets
from email.message import EmailMessage
from pathlib import Path
from datetime import datetime
import requests
import streamlit as st
import streamlit.components.v1 as components
from bulut_db import bulut_oku, bulut_yaz
from dil_destegi import DIL_SECENEKLERI, t

BASE_DIR = Path(__file__).resolve().parent
VERI_KLASORU = BASE_DIR / "veriler"
KULLANICILAR_DB = VERI_KLASORU / "kullanicilar_db.json"
OTURUM_IPTAL_DB = VERI_KLASORU / "oturum_iptal.json"
HESAPLAR_KLASORU = VERI_KLASORU / "hesaplar"
YEREL_OTURUM_ANAHTAR_DOSYASI = VERI_KLASORU / ".oturum_gizli_anahtar"
OTURUM_CEREZ_ADI = "comolokko_sid"

# Bu e-postalar YALNIZCA doğrulanmış Google OAuth (veya localhost) ile giriş yapabilir; şifreli kayıtla taklit edilemez!
KORUMALI_ADMIN_EPOSTALAR = {
    "erayturhan.336@gmail.com",
    "erayturhan.117@gmail.com",
    "yerel@comolokko.local",
}
_UID_GUVENLI_RE = re.compile(r"^[a-zA-Z0-9_-]{4,32}$")
_EPOSTA_RE = re.compile(r"^[a-zA-Z0-9._%+-]{2,64}@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,24}$")
_GIRIS_DENEMELERI: dict[str, list[float]] = {}
_KOD_SON_GONDERIM: dict[str, float] = {}

_GECICI_SAHTE_DOMAINLER = {
    "example.com", "example.org", "example.net", "test.com", "test.org", "deneme.com",
    "fake.com", "asdf.com", "qwer.com", "invalid.com", "localhost", "local",
    "mailinator.com", "guerrillamail.com", "guerrillamail.net", "guerrillamail.org",
    "guerrillamail.biz", "sharklasers.com", "grr.la", "pokemail.net", "spam4.me",
    "10minutemail.com", "10minutemail.net", "10minutemail.org", "minutemail.com",
    "tempmail.com", "temp-mail.org", "temp-mail.io", "tempmail.net", "tempmailo.com",
    "tmpmail.org", "tmpmail.net", "tempail.com", "tempr.email", "mail-temp.com",
    "yopmail.com", "yopmail.fr", "yopmail.net", "cool.fr.nf", "jetable.fr.nf",
    "throwawaymail.com", "trashmail.com", "trashmail.net", "trashmail.org",
    "getnada.com", "nada.email", "dispostable.com", "maildrop.cc", "fakeinbox.com",
    "mintemail.com", "mohmal.com", "burnermail.io", "mailnesia.com", "inboxbear.com",
    "getairmail.com", "dropmail.me", "emailondeck.com", "mailcatch.com", "moakt.com",
    "crazymailing.com", "discard.email", "mailforspam.com", "mytemp.email",
    "harakirimail.com", "spamgourmet.com", "spambox.us", "mailnull.com",
    "anonymbox.com", "binkmail.com", "bobmail.info", "deadaddress.com",
    "e4ward.com", "gishpuppy.com", "incognitomail.com", "jetable.org",
    "mailexpire.com", "mailmoat.com", "mt2015.com", "nwldx.com", "pookmail.com",
    "tempinbox.com", "wegwerfmail.de", "wegwerfmail.net", "wegwerfmail.org",
}

_YAYGIN_DOMAIN_YAZIM_HATALARI = {
    "gmial.com": "gmail.com",
    "gamil.com": "gmail.com",
    "gmal.com": "gmail.com",
    "gnail.com": "gmail.com",
    "gmail.co": "gmail.com",
    "gmail.con": "gmail.com",
    "gmail.cm": "gmail.com",
    "hotmal.com": "hotmail.com",
    "hotmial.com": "hotmail.com",
    "hotmai.com": "hotmail.com",
    "outlok.com": "outlook.com",
    "outllok.com": "outlook.com",
    "yaho.com": "yahoo.com",
    "yahooo.com": "yahoo.com",
    "iclod.com": "icloud.com",
    "icoud.com": "icloud.com",
}


def _gizli_oku_kimlik(ad: str) -> str:
    try:
        v = st.secrets.get(ad, "")
        if v:
            return str(v).strip()
    except Exception:
        pass
    return str(os.environ.get(ad, "") or "").strip()


def eposta_gonderim_hazir_mi() -> bool:
    """Gerçek 6 haneli doğrulama e-postası göndermek için Resend API veya SMTP yapılandırılmış mı?"""
    if _gizli_oku_kimlik("RESEND_API_KEY"):
        return True
    if _gizli_oku_kimlik("SMTP_USER") and _gizli_oku_kimlik("SMTP_PASS"):
        return True
    return False


def _domain_mx_var_mi(domain: str) -> bool | None:
    """
    Google & Cloudflare DNS-over-HTTPS üzerinden alan adının gerçek MX (posta alıcı) kaydı olup olmadığını doğrular.
    True: Gerçek posta sunucusu var • False: Alan adı yok veya posta alamıyor • None: Ağ erişilemedi.
    """
    dom = (domain or "").strip().lower()
    if not dom or "." not in dom:
        return False
    # 1. Google DoH
    try:
        r = requests.get("https://dns.google/resolve", params={"name": dom, "type": "MX"}, timeout=4)
        if r.status_code == 200:
            data = r.json()
            if data.get("Status") == 3:  # NXDOMAIN (Alan adı hiç yok!)
                return False
            ans = data.get("Answer") or []
            return any(a.get("type") == 15 and str(a.get("data", "")).strip() not in ("", "0 .") for a in ans)
    except Exception:
        pass
    # 2. Cloudflare DoH yedeği
    try:
        r = requests.get(
            "https://cloudflare-dns.com/dns-query",
            params={"name": dom, "type": "MX"},
            headers={"Accept": "application/dns-json"},
            timeout=4,
        )
        if r.status_code == 200:
            data = r.json()
            if data.get("Status") == 3:
                return False
            ans = data.get("Answer") or []
            return any(a.get("type") == 15 and str(a.get("data", "")).strip() not in ("", "0 .") for a in ans)
    except Exception:
        pass
    return None


def eposta_gerceklik_kontrolu(eposta: str) -> tuple[bool, str]:
    """
    Katman 1 Doğrulama:
    1) Sıkı biçim ve yazım hatası kontrolü (gmial.com -> gmail.com uyarısı)
    2) Tek kullanımlık / geçici / sahte e-posta servisleri engelleyici
    3) Canlı DNS MX kaydı kontrolü (olmayan alan adlarını anında reddeder!)
    """
    ep = (eposta or "").strip().lower()
    if not _EPOSTA_RE.match(ep) or ".." in ep:
        return False, "Lütfen geçerli bir e-posta adresi girin."
    yerel, domain = ep.rsplit("@", 1)
    if yerel.startswith(".") or yerel.endswith(".") or len(yerel) < 2:
        return False, "E-posta kullanıcı adı geçersiz görünüyor."
    if ep in KORUMALI_ADMIN_EPOSTALAR or domain.endswith(".local") or domain.endswith(".invalid"):
        return False, "Bu e-posta adresi korumalıdır; lütfen Google Hesabıyla Giriş Yap seçeneğini kullanın."
    if domain in _YAYGIN_DOMAIN_YAZIM_HATALARI:
        dogru = _YAYGIN_DOMAIN_YAZIM_HATALARI[domain]
        return False, f"E-posta adresinde yazım hatası görünüyor — `@{dogru}` demek mi istediniz?"
    if domain in _GECICI_SAHTE_DOMAINLER:
        return False, "Tek kullanımlık veya sahte e-posta adresleriyle kayıt olunamaz. Lütfen gerçek e-posta adresinizi girin."
    mx_var = _domain_mx_var_mi(domain)
    if mx_var is False:
        return False, f"`@{domain}` alan adına ait geçerli bir e-posta sunucusu bulunamadı. Lütfen gerçek bir e-posta adresi girin."
    return True, ""


def _dogrulama_e_postasi_gonder(hedef_eposta: str, kod: str, ad: str = "") -> tuple[bool, str]:
    """6 haneli doğrulama kodunu Resend API veya Gmail/SMTP üzerinden gerçek e-posta olarak yollar."""
    konu = f"Comolokko AI — E-posta Doğrulama Kodun: {kod}"
    hitap = f"Merhaba {ad}," if ad else "Merhaba,"
    metin_govde = (
        f"{hitap}\n\n"
        f"Comolokko AI hesabını oluşturmak için 6 haneli doğrulama kodun:\n\n"
        f"    {kod}\n\n"
        f"Bu kod 10 dakika boyunca geçerlidir. Eğer bu işlemi sen başlatmadıysan bu e-postayı görmezden gelebilirsin.\n\n"
        f"— Comolokko AI (https://comolokko-ai.streamlit.app)"
    )
    html_govde = f"""
    <div style="font-family:Inter,-apple-system,Segoe UI,sans-serif;max-width:480px;margin:0 auto;padding:24px;background:#131312;color:#f3f2ef;border-radius:14px;border:1px solid #2a2a28;">
      <div style="font-size:18px;font-weight:700;margin-bottom:8px;">✦ Comolokko AI</div>
      <p style="color:#c8c5bd;font-size:14px;line-height:1.6;">{hitap}<br/>Yeni hesabını doğrulamak için aşağıdaki 6 haneli kodu giriş ekranına gir:</p>
      <div style="text-align:center;margin:22px 0;padding:16px;background:#1d1d1b;border-radius:12px;border:1px solid #3a3a36;font-size:30px;font-weight:700;letter-spacing:8px;color:#d97757;">
        {kod}
      </div>
      <p style="color:#8e8c85;font-size:12px;">Kod 10 dakika geçerlidir. Bu isteği sen yapmadıysan bu e-postayı silebilirsin.</p>
    </div>
    """

    # 1. Resend API (RESEND_API_KEY varsa)
    resend_key = _gizli_oku_kimlik("RESEND_API_KEY")
    if resend_key:
        try:
            gonderen = _gizli_oku_kimlik("SMTP_FROM") or "Comolokko AI <onboarding@resend.dev>"
            r = requests.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {resend_key}", "Content-Type": "application/json"},
                json={"from": gonderen, "to": [hedef_eposta], "subject": konu, "html": html_govde, "text": metin_govde},
                timeout=12,
            )
            if r.status_code in (200, 201):
                return True, "Doğrulama kodu e-postana gönderildi!"
            return False, f"E-posta servisi yanıt vermedi (HTTP {r.status_code})."
        except Exception as e:
            return False, f"E-posta gönderilemedi: {str(e)[:80]}"

    # 2. SMTP (Gmail App Password / Özel SMTP)
    smtp_user = _gizli_oku_kimlik("SMTP_USER")
    smtp_pass = _gizli_oku_kimlik("SMTP_PASS")
    if smtp_user and smtp_pass:
        smtp_host = _gizli_oku_kimlik("SMTP_HOST") or "smtp.gmail.com"
        try:
            smtp_port = int(_gizli_oku_kimlik("SMTP_PORT") or "587")
        except ValueError:
            smtp_port = 587
        gonderen = _gizli_oku_kimlik("SMTP_FROM") or f"Comolokko AI <{smtp_user}>"
        try:
            msg = EmailMessage()
            msg["Subject"] = konu
            msg["From"] = gonderen
            msg["To"] = hedef_eposta
            msg.set_content(metin_govde)
            msg.add_alternative(html_govde, subtype="html")
            if smtp_port == 465:
                with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=12) as srv:
                    srv.login(smtp_user, smtp_pass)
                    srv.send_message(msg)
            else:
                with smtplib.SMTP(smtp_host, smtp_port, timeout=12) as srv:
                    srv.ehlo()
                    srv.starttls()
                    srv.ehlo()
                    srv.login(smtp_user, smtp_pass)
                    srv.send_message(msg)
            return True, "Doğrulama kodu e-postana gönderildi!"
        except Exception as e:
            return False, f"SMTP e-posta gönderimi başarısız: {str(e)[:90]}"

    return False, "E-posta doğrulama servisi (SMTP / Resend) henüz yapılandırılmamış."


def _otp_anahtari(eposta: str) -> str:
    return "eposta_otp_" + hashlib.sha256(eposta.strip().lower().encode("utf-8")).hexdigest()[:16]


def _otp_kod_hashle(eposta: str, kod: str) -> str:
    return hmac.new(
        _oturum_anahtari_al(),
        f"{eposta.strip().lower()}:{kod.strip()}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def kayit_dogrulama_kodu_gonder(ad: str, eposta: str, sifre: str) -> tuple[bool, str]:
    """
    1) İsim, şifre, e-posta biçimi, tek kullanımlık domain ve canlı MX kontrolü yapar.
    2) 6 haneli tek kullanımlık OTP kodu üretip gerçek e-postaya yollar (10 dk geçerli, 60 sn anti-spam).
    """
    eposta = (eposta or "").strip().lower()
    ad = re.sub(r"[<>\"'`]", "", (ad or "").strip())[:40]
    if len(ad) < 2:
        return False, "Lütfen en az 2 karakterlik bir isim girin."
    if len(sifre or "") < 6:
        return False, "Güvenliğiniz için şifreniz en az 6 karakter olmalıdır."

    gercek_ok, gercek_hata = eposta_gerceklik_kontrolu(eposta)
    if not gercek_ok:
        return False, gercek_hata

    db = _kullanicilari_oku()
    if eposta in db:
        return False, "Bu e-posta adresiyle zaten bir hesap kayıtlı."

    if not eposta_gonderim_hazir_mi():
        return False, (
            "Sahte hesap koruması aktif: E-posta doğrulama kodu servisi (SMTP) henüz tanımlanmadığı için "
            "yeni hesaplar şu an yalnızca yukarıdaki **Google ile Giriş Yap** butonuyla açılabilir."
        )

    simdi = time.time()
    son = _KOD_SON_GONDERIM.get(eposta, 0.0)
    if simdi - son < 60:
        kalan = int(60 - (simdi - son))
        return False, f"Yeni kod istemek için lütfen {kalan} saniye bekleyin."

    kod = f"{secrets.randbelow(900000) + 100000:06d}"
    ok, msg = _dogrulama_e_postasi_gonder(eposta, kod, ad=ad)
    if not ok:
        return False, msg

    _KOD_SON_GONDERIM[eposta] = simdi
    salt, sifre_hash = _sifre_hashle(sifre)
    paket = {
        "ad": ad,
        "eposta": eposta,
        "salt": salt,
        "sifre_hash": sifre_hash,
        "kod_hash": _otp_kod_hashle(eposta, kod),
        "bitis": int(simdi) + 600,
        "deneme": 0,
    }
    st.session_state["_bekleyen_eposta_kayit"] = paket
    try:
        bulut_yaz(_otp_anahtari(eposta), paket)
    except Exception:
        pass
    return True, f"6 haneli doğrulama kodu **{eposta}** adresine gönderildi (Spam/Gereksiz klasörünü de kontrol et)."


def kayit_dogrulama_kodunu_onayla(eposta: str, girilen_kod: str) -> tuple[bool, str, dict | None]:
    """Kullanıcının girdiği 6 haneli kodu doğrular ve ancak eşleşirse doğrulanmış hesabı oluşturur."""
    eposta = (eposta or "").strip().lower()
    kod = re.sub(r"\s+", "", str(girilen_kod or ""))
    if not re.match(r"^\d{6}$", kod):
        return False, "Lütfen e-postana gelen 6 haneli sayısal kodu girin.", None

    paket = st.session_state.get("_bekleyen_eposta_kayit")
    if not isinstance(paket, dict) or paket.get("eposta") != eposta:
        bulut_p = bulut_oku(_otp_anahtari(eposta))
        paket = bulut_p if isinstance(bulut_p, dict) else None
    if not paket:
        return False, "Doğrulama oturumu bulunamadı veya süresi doldu. Lütfen tekrar kod isteyin.", None

    if int(paket.get("bitis", 0)) < int(time.time()):
        st.session_state.pop("_bekleyen_eposta_kayit", None)
        return False, "Doğrulama kodunun süresi doldu (10 dk). Lütfen yeni kod gönderin.", None

    deneme = int(paket.get("deneme", 0))
    if deneme >= 5:
        st.session_state.pop("_bekleyen_eposta_kayit", None)
        return False, "Çok fazla hatalı kod denemesi yapıldı. Lütfen yeni doğrulama kodu isteyin.", None

    beklenen_hash = str(paket.get("kod_hash", ""))
    gelen_hash = _otp_kod_hashle(eposta, kod)
    if not beklenen_hash or not hmac.compare_digest(gelen_hash, beklenen_hash):
        paket["deneme"] = deneme + 1
        st.session_state["_bekleyen_eposta_kayit"] = paket
        try:
            bulut_yaz(_otp_anahtari(eposta), paket)
        except Exception:
            pass
        kalan_hak = max(0, 5 - paket["deneme"])
        return False, f"Doğrulama kodu hatalı! (Kalan deneme: {kalan_hak})", None

    db = _kullanicilari_oku()
    if eposta in db:
        st.session_state.pop("_bekleyen_eposta_kayit", None)
        return False, "Bu e-posta adresiyle zaten bir hesap kayıtlı.", None

    uid = hashlib.sha256(eposta.encode("utf-8")).hexdigest()[:14]
    profil = {
        "uid": uid,
        "ad": paket.get("ad", "Kullanıcı"),
        "eposta": eposta,
        "saglayici": "eposta",
        "foto": "",
        "eposta_dogrulandi": True,
        "olusturma": datetime.now().strftime("%d.%m.%Y %H:%M"),
    }
    db[eposta] = {**profil, "salt": paket["salt"], "hash": paket["sifre_hash"], "sifre_hash": paket["sifre_hash"]}
    _kullanicilari_kaydet(db)
    st.session_state.pop("_bekleyen_eposta_kayit", None)
    try:
        bulut_yaz(_otp_anahtari(eposta), {"kullanildi": True})
    except Exception:
        pass
    return True, "E-postan doğrulandı ve hesabın oluşturuldu!", profil

VERI_KLASORU.mkdir(exist_ok=True)
HESAPLAR_KLASORU.mkdir(exist_ok=True)


def google_oauth_hazir_mi() -> bool:
    """Streamlit secrets.toml içinde Google OIDC/OAuth ayarlarının yapılandırılıp yapılandırılmadığını kontrol eder."""
    try:
        auth_cfg = st.secrets.get("auth", None)
        if not auth_cfg or not hasattr(auth_cfg, "get"):
            return False
        g_cfg = auth_cfg.get("google", None)
        if not g_cfg or not hasattr(g_cfg, "get"):
            return False
        cid = str(g_cfg.get("client_id", "") or "").strip()
        csec = str(g_cfg.get("client_secret", "") or "").strip()
        if not cid or not csec:
            return False
        if any(p in cid or p in csec for p in ("BURAYA_", "YOUR_")):
            return False
        return True
    except Exception:
        return False


def _atomik_json_yaz(yol: Path, veri):
    """JSON dosyasını geçici dosyaya yazıp atomik olarak değiştirir (Windows/macOS/Linux çökme koruması)."""
    try:
        yol.parent.mkdir(parents=True, exist_ok=True)
        tmp = yol.with_suffix(yol.suffix + ".tmp")
        tmp.write_text(json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, yol)
    except Exception:
        pass


def _kullanicilari_oku() -> dict:
    bulut_veri = bulut_oku("kullanicilar_db")
    if isinstance(bulut_veri, dict) and bulut_veri:
        _atomik_json_yaz(KULLANICILAR_DB, bulut_veri)
        return bulut_veri
    if KULLANICILAR_DB.exists():
        try:
            return json.loads(KULLANICILAR_DB.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _kullanicilari_kaydet(veri: dict):
    _atomik_json_yaz(KULLANICILAR_DB, veri)
    try:
        bulut_yaz("kullanicilar_db", veri)
    except Exception:
        pass


def _sifre_hashle(sifre: str, salt: str = None) -> tuple[str, str]:
    if not salt:
        salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", sifre.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return salt, h


def kullanici_kayit_ol(ad: str, eposta: str, sifre: str) -> tuple[bool, str, dict | None]:
    eposta = eposta.strip().lower()
    ad = re.sub(r"[<>\"'`]", "", ad.strip())[:40]
    if len(ad) < 2:
        return False, "Lütfen en az 2 karakterlik bir isim girin.", None
    gercek_ok, gercek_hata = eposta_gerceklik_kontrolu(eposta)
    if not gercek_ok:
        return False, gercek_hata, None
    if len(sifre) < 6:
        return False, "Güvenliğiniz için şifreniz en az 6 karakter olmalıdır.", None

    db = _kullanicilari_oku()
    if eposta in db:
        return False, "Bu e-posta adresiyle zaten bir hesap kayıtlı.", None

    salt, sifre_hash = _sifre_hashle(sifre)
    uid = hashlib.sha256(eposta.encode("utf-8")).hexdigest()[:14]
    profil = {
        "uid": uid,
        "ad": ad,
        "eposta": eposta,
        "saglayici": "eposta",
        "foto": "",
        "salt": salt,
        "hash": sifre_hash,
        "kayit_tarihi": datetime.now().strftime("%d.%m.%Y %H:%M"),
    }
    db[eposta] = profil
    _kullanicilari_kaydet(db)
    return True, "Hesabın oluşturuldu!", {
        "uid": uid,
        "ad": ad,
        "eposta": eposta,
        "saglayici": "eposta",
        "foto": "",
    }


def kullanici_giris_yap(eposta: str, sifre: str) -> tuple[bool, str, dict | None]:
    eposta = eposta.strip().lower()
    simdi = time.time()
    # Brute-force koruması: 60 saniyede en fazla 5 başarısız deneme
    gecmis = [t for t in _GIRIS_DENEMELERI.get(eposta, []) if simdi - t < 60]
    if len(gecmis) >= 5:
        kalan = max(1, int(60 - (simdi - gecmis[0])))
        return False, f"Çok fazla hatalı deneme yapıldı. Lütfen {kalan} saniye sonra tekrar deneyin.", None

    db = _kullanicilari_oku()
    if eposta not in db:
        gecmis.append(simdi)
        _GIRIS_DENEMELERI[eposta] = gecmis
        return False, "E-posta adresi veya şifre hatalı.", None
    kayit = db[eposta]
    _, denenen_hash = _sifre_hashle(sifre, kayit.get("salt", ""))
    kayitli_hash = kayit.get("hash") or kayit.get("sifre_hash") or ""
    if not kayitli_hash or not hmac.compare_digest(denenen_hash, kayitli_hash):
        gecmis.append(simdi)
        _GIRIS_DENEMELERI[eposta] = gecmis
        return False, "E-posta adresi veya şifre hatalı.", None

    _GIRIS_DENEMELERI.pop(eposta, None)
    return True, "Giriş başarılı!", {
        "uid": kayit["uid"],
        "ad": kayit["ad"],
        "eposta": kayit["eposta"],
        "saglayici": "eposta",
        "foto": kayit.get("foto", ""),
    }


def _oturum_anahtari_al() -> bytes:
    """HMAC oturum imzası için gizli anahtarı okur (asla kaynak kodda sabit şifre kullanmaz)."""
    try:
        auth_cfg = st.secrets.get("auth", None)
        if auth_cfg and hasattr(auth_cfg, "get") and auth_cfg.get("cookie_secret"):
            return str(auth_cfg.get("cookie_secret")).encode("utf-8")
        # Bulut secrets içindeki özel anahtarlardan kriptografik türetim
        g_key = str(st.secrets.get("GEMINI_API_KEY", "") or "").strip()
        fb_url = str(st.secrets.get("FIREBASE_DB_URL", "") or "").strip()
        if g_key or fb_url:
            return hashlib.sha256(f"comolokko-hmac|{g_key}|{fb_url}".encode("utf-8")).digest()
    except Exception:
        pass
    # Yerel cihazda gitignored rastgele 256-bit gizli anahtar
    try:
        if YEREL_OTURUM_ANAHTAR_DOSYASI.exists():
            mevcut = YEREL_OTURUM_ANAHTAR_DOSYASI.read_bytes().strip()
            if len(mevcut) >= 32:
                return mevcut
        yeni = secrets.token_hex(32).encode("utf-8")
        YEREL_OTURUM_ANAHTAR_DOSYASI.write_bytes(yeni)
        if os.name != "nt":
            try:
                os.chmod(YEREL_OTURUM_ANAHTAR_DOSYASI, 0o600)
            except Exception:
                pass
        return yeni
    except Exception:
        return secrets.token_bytes(32)


def _oturum_iptal_zamani_al(uid: str) -> int:
    """Kullanıcının son çıkış yaptığı zamanı (ms) bulut + yerel diskten okur; öncesi tüm tokenlar geçersizdir."""
    if not _UID_GUVENLI_RE.match(str(uid or "")):
        return int(time.time() * 1000) + 10_000
    yerel_ms = 0
    try:
        if OTURUM_IPTAL_DB.exists():
            d = json.loads(OTURUM_IPTAL_DB.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                yerel_ms = int(d.get(uid, 0) or 0)
    except Exception:
        pass
    bulut_ms = 0
    if uid != "local_owner":
        try:
            b = bulut_oku(f"oturum_iptal_{uid}")
            if isinstance(b, dict):
                bulut_ms = int(b.get("iptal_ms", 0) or 0)
            elif isinstance(b, (int, float)):
                bulut_ms = int(b)
        except Exception:
            pass
    return max(yerel_ms, bulut_ms)


def _oturumu_sunucuda_iptal_et(uid: str):
    """Çıkış yapıldığında o kullanıcının önceki TÜM oturum tokenlarını sunucu/bulut tarafında anında iptal eder."""
    if not _UID_GUVENLI_RE.match(str(uid or "")):
        return
    simdi_ms = int(time.time() * 1000)
    try:
        d = {}
        if OTURUM_IPTAL_DB.exists():
            mevcut = json.loads(OTURUM_IPTAL_DB.read_text(encoding="utf-8"))
            if isinstance(mevcut, dict):
                d = mevcut
        d[uid] = simdi_ms
        _atomik_json_yaz(OTURUM_IPTAL_DB, d)
    except Exception:
        pass
    if uid != "local_owner":
        try:
            bulut_yaz(f"oturum_iptal_{uid}", {"iptal_ms": simdi_ms})
        except Exception:
            pass


_CEREZ_V2_JS = """
export default function(component) {
    const d = component.data || {};
    if (!d.name) return;
    try {
        const isHttps = window.location.protocol === 'https:';
        const sec = isHttps ? '; Secure' : '';
        if (d.action === 'delete') {
            document.cookie = d.name + '=; Path=/; Max-Age=0; SameSite=Lax' + sec;
        } else if (d.action === 'set' && d.value) {
            const maxAgePart = (typeof d.maxAge === 'number' && d.maxAge > 0) ? ('; Max-Age=' + Math.floor(d.maxAge)) : '';
            document.cookie = d.name + '=' + d.value + '; Path=/' + maxAgePart + '; SameSite=Lax' + sec;
        }
    } catch (e) {}
}
"""
_CEREZ_V2_BILESEN = None
try:
    if hasattr(st, "components") and hasattr(st.components, "v2") and hasattr(st.components.v2, "component"):
        _CEREZ_V2_BILESEN = st.components.v2.component("comolokko_auth_cookie_v2", js=_CEREZ_V2_JS)
except Exception:
    _CEREZ_V2_BILESEN = None


def _tarayici_cerez_ayarla(token: str, max_age_sn: int | None = 2592000):
    """
    Oturum tokenını URL'ye ASLA koymadan gerçek ana sayfa çerezine (SameSite=Lax; Secure) yazar.
    Streamlit 1.67+ st.components.v2 kullanarak cross-origin iframe kısıtını sıfırlar!
    max_age_sn=None veya 0 ise tarayıcı kapanana kadar geçerli oturum çerezi yazar.
    """
    guvenli_tok = re.sub(r"[^a-zA-Z0-9._-]", "", str(token or ""))
    if _CEREZ_V2_BILESEN is not None:
        try:
            _CEREZ_V2_BILESEN(
                data={
                    "name": OTURUM_CEREZ_ADI,
                    "action": "delete" if not guvenli_tok else "set",
                    "value": guvenli_tok,
                    "maxAge": int(max_age_sn) if (max_age_sn and max_age_sn > 0) else 0,
                },
                key=f"ck_v2_{'del' if not guvenli_tok else 'set'}_{int(time.time() * 1000) % 100000}",
            )
            return
        except Exception:
            pass
    # Eski Streamlit sürümleri için yedek
    max_part = f"; Max-Age={int(max_age_sn)}" if (max_age_sn and max_age_sn > 0) else ("; Max-Age=0" if not guvenli_tok else "")
    components.html(
        f"""
        <script>
        (function() {{
            try {{
                const doc = window.parent.document;
                const isHttps = window.parent.location.protocol === 'https:';
                const sec = isHttps ? '; Secure' : '';
                doc.cookie = "{OTURUM_CEREZ_ADI}={guvenli_tok}; Path=/{max_part}; SameSite=Lax" + sec;
            }} catch (e) {{}}
        }})();
        </script>
        """,
        height=0,
    )


def _tarayici_cerez_sil():
    """Tarayıcıdaki oturum çerezini anında sıfırlar."""
    _tarayici_cerez_ayarla("", max_age_sn=0)


def _oturum_imzala(uid: str, gun: int = 30) -> str:
    """
    Sayfa yenileme ve tekrar girişlerde çerez tabanlı kalıcı oturum için tam 256-bit HMAC-SHA256 imzalı,
    üretim zamanı (iat_ms) ve rastgele kimlik (jti) içeren iptal edilebilir token üretir.
    """
    if not _UID_GUVENLI_RE.match(str(uid or "")):
        return ""
    simdi_ms = int(time.time() * 1000)
    bitis_s = int(time.time()) + gun * 86400
    jti = secrets.token_hex(8)
    govde = f"{uid}.{simdi_ms}.{bitis_s}.{jti}"
    imza = hmac.new(_oturum_anahtari_al(), govde.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{govde}.{imza}"


def _oturum_dogrula(token: str) -> str | None:
    """
    Tam 256-bit HMAC-SHA256 imzalı oturum tokenını doğrular ve sunucu çıkış (iptal)
    zaman damgasına göre iptal edilip edilmediğini kontrol eder.
    """
    try:
        parcalar = str(token or "").strip().split(".")
        if len(parcalar) != 5:
            return None
        uid, iat_ms_s, bitis_s, jti, gelen_imza = parcalar
        if not _UID_GUVENLI_RE.match(uid):
            return None
        if not re.match(r"^[a-f0-9]{16}$", jti):
            return None
        iat_ms = int(iat_ms_s)
        bitis = int(bitis_s)
        if bitis < int(time.time()):
            return None
        govde = f"{uid}.{iat_ms}.{bitis}.{jti}"
        beklenen_tam = hmac.new(_oturum_anahtari_al(), govde.encode("utf-8"), hashlib.sha256).hexdigest()
        if len(gelen_imza) != 64 or not hmac.compare_digest(gelen_imza, beklenen_tam):
            return None
        # Çıkış sonrası iptal kontrolü: çıkıştan önce üretilmiş TÜM tokenlar ölüdür!
        if iat_ms <= _oturum_iptal_zamani_al(uid):
            return None
        return uid
    except Exception:
        pass
    return None


def oturumu_kalici_yap(profil: dict, beni_hatirla: bool = True):
    """
    Oturumu güvenli biçimde kaydeder. URL adres çubuğuna ASLA `sid` tokenı yazmaz!
    - `beni_hatirla=True`: 30 günlük kalıcı imzalı tarayıcı çerezi (çıkış yapmadıkça tekrar siteye girince doğrudan sohbete açılır).
    - `beni_hatirla=False`: Tarayıcı kapanana kadar geçerli oturum çerezi.
    - Misafir hesapları (`guest_...`) Firebase'i kirletmez, yalnızca oturum süresince izole çalışır.
    """
    st.session_state["aktif_kullanici"] = profil
    st.session_state.pop("_cerez_sil_bekliyor", None)
    uid = profil.get("uid", "")
    saglayici = profil.get("saglayici", "eposta")
    misafir_mi = (saglayici == "guest" or str(uid).startswith("guest_"))

    if uid and uid != "local_owner" and not misafir_mi:
        try:
            bulut_yaz(f"profil_{uid}", {
                "uid": uid,
                "ad": profil.get("ad", "Kullanıcı"),
                "eposta": profil.get("eposta", ""),
                "saglayici": saglayici,
                "foto": profil.get("foto", ""),
            })
        except Exception:
            pass
    # URL'de eski/sızmış `sid` parametresi varsa derhal temizle
    try:
        if "sid" in st.query_params:
            del st.query_params["sid"]
    except Exception:
        pass
    if uid:
        sure_gun = 1 if (misafir_mi or not beni_hatirla) else 30
        max_age = 0 if (misafir_mi or not beni_hatirla) else (30 * 86400)
        tok = _oturum_imzala(uid, gun=sure_gun)
        if tok:
            st.session_state["_cerez_yaz_bekliyor"] = {"token": tok, "max_age": max_age}


def aktif_kullaniciyi_al() -> dict | None:
    """
    1) URL'de eski `?sid=` parametresi geldiyse ANINDA siler ve ASLA kabul etmez.
    2) Önce Streamlit native Google OIDC oturumunu (`st.user.is_logged_in`) kontrol eder.
    3) Yoksa session_state içindeki aktif oturumu döndürür.
    4) Site kapatılıp tekrar açıldıysa (veya F5 yapıldıysa) tarayıcı çerezindeki (`comolokko_sid`)
       çıkışta iptal edilmemiş 256-bit HMAC imzalı tokenla kullanıcıyı doğrudan sohbete alır!
    """
    try:
        if "sid" in st.query_params:
            del st.query_params["sid"]
    except Exception:
        pass

    # Bekleyen çerez yazma/silme işlemini ana sayfa DOM'una (CCv2) uygula
    bekleyen_cerez = st.session_state.pop("_cerez_yaz_bekliyor", None)
    if isinstance(bekleyen_cerez, dict) and bekleyen_cerez.get("token"):
        _tarayici_cerez_ayarla(bekleyen_cerez["token"], max_age_sn=bekleyen_cerez.get("max_age", 2592000))
    elif isinstance(bekleyen_cerez, str) and bekleyen_cerez:
        _tarayici_cerez_ayarla(bekleyen_cerez)
    if st.session_state.pop("_cerez_sil_bekliyor", False):
        _tarayici_cerez_sil()

    try:
        if hasattr(st, "user") and getattr(st.user, "is_logged_in", False):
            eposta = (getattr(st.user, "email", None) or "google_user@gmail.com").lower()
            ad = getattr(st.user, "name", None) or eposta.split("@")[0]
            foto = getattr(st.user, "picture", None) or ""
            uid = "g_" + hashlib.sha256(eposta.encode("utf-8")).hexdigest()[:14]
            profil = {
                "uid": uid,
                "ad": ad,
                "eposta": eposta,
                "saglayici": "google",
                "foto": foto,
            }
            if st.session_state.get("aktif_kullanici", {}).get("uid") != uid:
                oturumu_kalici_yap(profil, beni_hatirla=True)
            else:
                st.session_state["aktif_kullanici"] = profil
            return profil
    except Exception:
        pass

    if st.session_state.get("aktif_kullanici"):
        return st.session_state["aktif_kullanici"]

    # Tekrar giriş / F5 kurtarma: Çıkış yapılmamış imzalı çerez varsa giriş ekranını ATLA!
    try:
        cerezler = getattr(st.context, "cookies", None) or {}
        cerez_tok = cerezler.get(OTURUM_CEREZ_ADI)
        if cerez_tok:
            uid = _oturum_dogrula(str(cerez_tok))
            if uid:
                if uid == "local_owner" and yerel_ortamda_mi():
                    profil = {
                        "uid": "local_owner",
                        "ad": "Eray (Local)",
                        "eposta": "yerel@comolokko.local",
                        "saglayici": "local",
                        "foto": "",
                    }
                    st.session_state["aktif_kullanici"] = profil
                    return profil
                if uid.startswith("guest_"):
                    profil = {
                        "uid": uid,
                        "ad": "Misafir",
                        "eposta": "",
                        "saglayici": "guest",
                        "foto": "",
                    }
                    st.session_state["aktif_kullanici"] = profil
                    return profil
                bulut_p = bulut_oku(f"profil_{uid}")
                if isinstance(bulut_p, dict) and bulut_p.get("uid") == uid:
                    st.session_state["aktif_kullanici"] = bulut_p
                    return bulut_p
                db = _kullanicilari_oku()
                for kayit in db.values():
                    if kayit.get("uid") == uid:
                        profil = {
                            "uid": kayit["uid"],
                            "ad": kayit["ad"],
                            "eposta": kayit["eposta"],
                            "saglayici": "eposta",
                            "foto": kayit.get("foto", ""),
                        }
                        st.session_state["aktif_kullanici"] = profil
                        return profil
            else:
                _tarayici_cerez_sil()
    except Exception:
        pass
    return None


def kullanici_veri_yollarini_al(kullanici: dict | None) -> dict:
    """
    Her kullanıcı için izole sohbet, görsel, ses ve kitaplık klasör yollarını döndürür.
    Path traversal (../) saldırılarına karşı uid sıkı biçimde doğrulanır.
    """
    if not kullanici or kullanici.get("uid") == "local_owner":
        kok = VERI_KLASORU
    else:
        ham_uid = str(kullanici.get("uid", "")).strip()
        if not _UID_GUVENLI_RE.match(ham_uid):
            ham_uid = hashlib.sha256(ham_uid.encode("utf-8")).hexdigest()[:14]
        kok = (HESAPLAR_KLASORU / ham_uid).resolve()
        if not str(kok).startswith(str(HESAPLAR_KLASORU.resolve())):
            kok = HESAPLAR_KLASORU / "misafir"

    gorsel_dir = kok / "gorseller"
    video_dir = kok / "videolar"
    ses_dir = kok / "sesler"
    kok.mkdir(parents=True, exist_ok=True)
    gorsel_dir.mkdir(parents=True, exist_ok=True)
    video_dir.mkdir(parents=True, exist_ok=True)
    ses_dir.mkdir(parents=True, exist_ok=True)

    return {
        "kok": kok,
        "gorsel_klasoru": gorsel_dir,
        "video_klasoru": video_dir,
        "ses_klasoru": ses_dir,
        "sohbet_dosyasi": kok / "sohbetler.json",
        "kitaplik_dosyasi": kok / "kitaplik.json",
    }


def cikis_yap():
    google_oturumu = False
    try:
        google_oturumu = bool(hasattr(st, "user") and getattr(st.user, "is_logged_in", False))
    except Exception:
        pass
    aktif_k = st.session_state.get("aktif_kullanici") or {}
    saglayici = aktif_k.get("saglayici")
    aktif_uid = aktif_k.get("uid", "")

    # 1. Sunucu/Bulut tarafında önceki TÜM oturum tokenlarını anında geçersiz kıl (kopyalanmış link/çerez tamamen ölür!)
    if aktif_uid:
        _oturumu_sunucuda_iptal_et(aktif_uid)

    # 2. Tüm kullanıcıya özel oturum, API anahtarı ve geçici verileri bellekten tamamen temizle
    for k in [
        "aktif_kullanici", "sohbetler", "aktif_sohbet_id", "aktif_veri_uid",
        "ayarlar_yuklendi_uid", "aktif_ekran", "aktif_arac", "aktif_karakter_id",
        "aktif_klasor_filtre", "aktif_oda_id", "yuklenen_oda_param",
        "google_kurulum_uyarisi", "admin_acik_hata_sayisi",
        "bekleyen_pc_plani", "bekleyen_sohbet_pc_plani", "son_paylasim_linki",
        "son_derin_rapor", "canli_ses_token", "canli_ses_hata",
        "kullanici_anahtar_GEMINI_API_KEY", "kullanici_anahtar_HF_TOKEN",
        "ozel_sistem_talimati", "hizli_girdi", "rapor_on_soru",
        "rapor_on_yanit", "secili_sablon_id", "_cerez_yaz_bekliyor",
    ]:
        st.session_state.pop(k, None)

    # 3. Tarayıcı çerezini silmek üzere işaretle ve adres çubuğundaki hassas parametreleri temizle
    st.session_state["_cerez_sil_bekliyor"] = True
    try:
        for qp_k in ("sid", "oda"):
            if qp_k in st.query_params:
                del st.query_params[qp_k]
    except Exception:
        pass

    if (google_oturumu or saglayici == "google") and hasattr(st, "logout"):
        # st.logout() tarayıcıyı /auth/logout adresine yönlendirip OAuth çerezini siler.
        # Arkasından st.stop() çağrılmalıdır ki silinen session_state yüzünden sayfanın devamı KeyError/AttributeError vermesin!
        st.logout()
        st.stop()
    st.rerun()


def yerel_ortamda_mi() -> bool:
    """Sadece kullanıcının kendi bilgisayarından (localhost / 127.0.0.1) doğrudan erişildiğinde True döner."""
    try:
        headers = getattr(st, "context", None)
        headers = getattr(headers, "headers", None) if headers else None
        if headers:
            host = str(headers.get("Host", "") or headers.get("host", "")).lower().split(":")[0]
            xf_host = str(headers.get("X-Forwarded-Host", "") or headers.get("x-forwarded-host", "")).lower()
            cf_ray = headers.get("Cf-Ray") or headers.get("cf-ray")
            if cf_ray or ("streamlit.app" in xf_host) or ("trycloudflare.com" in xf_host):
                return False
            if host in ("localhost", "127.0.0.1") and not xf_host:
                return True
            if host and host not in ("localhost", "127.0.0.1"):
                return False
    except Exception:
        pass
    return (os.name == "nt" or sys.platform == "darwin") and not os.environ.get("STREAMLIT_SHARING_MODE")


def giris_ekranini_goster():
    """Modern Antigravity × Claude karanlık tasarımlı Çoklu Dil + Google OAuth + E-posta + Yerel Giriş kapısı."""
    if "arayuz_dili" not in st.session_state:
        st.session_state.arayuz_dili = "tr"
    aktif_dil = st.session_state.arayuz_dili
    st.markdown(
        f"""
        <style>
            section[data-testid="stSidebar"] {{ display: none !important; }}
            .login-hero-box {{
                max-width: 460px;
                margin: 28px auto 18px auto;
                text-align: center;
            }}
            .login-orb {{
                width: 54px;
                height: 54px;
                border-radius: 16px;
                background: linear-gradient(135deg, #d97757, #a855f7);
                display: inline-flex;
                align-items: center;
                justify-content: center;
                font-size: 1.7rem;
                color: #ffffff;
                box-shadow: 0 8px 28px rgba(217, 119, 87, 0.45);
                margin-bottom: 14px;
            }}
            .login-title {{
                font-family: 'Newsreader', Georgia, serif !important;
                font-size: 2.15rem !important;
                font-weight: 400 !important;
                color: #f4f3ef !important;
                margin: 0 0 6px 0 !important;
            }}
            .login-sub {{
                color: #9b9992;
                font-size: 0.9rem;
                margin: 0;
            }}
            .login-divider {{
                display: flex;
                align-items: center;
                text-align: center;
                color: #787670;
                font-size: 0.76rem;
                margin: 14px 0;
            }}
            .login-divider::before, .login-divider::after {{
                content: '';
                flex: 1;
                border-bottom: 1px solid rgba(255, 255, 255, 0.08);
            }}
            @media (max-width: 768px) {{
                .login-hero-box {{ margin: 12px auto 12px auto !important; }}
                .login-title {{ font-size: 1.65rem !important; }}
                .login-sub {{ font-size: 0.82rem !important; }}
            }}
            .login-divider:not(:empty)::before {{ margin-right: 10px; }}
            .login-divider:not(:empty)::after {{ margin-left: 10px; }}
        </style>
        <div class="login-hero-box">
            <div class="login-orb">✦</div>
            <h1 class="login-title">{t('giris_baslik', aktif_dil)}</h1>
            <p class="login-sub">{t('giris_alt', aktif_dil)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    _, orta, _ = st.columns([1.15, 1.5, 1.15])
    with orta:
        with st.container(border=True):
            _dil_kodlar = list(DIL_SECENEKLERI.keys())
            sec_dil = st.selectbox(
                "🌐 Language / Dil",
                options=_dil_kodlar,
                index=_dil_kodlar.index(aktif_dil) if aktif_dil in _dil_kodlar else 0,
                format_func=lambda k: DIL_SECENEKLERI[k]["etiket"],
                key="login_dil_secici",
                label_visibility="collapsed",
            )
            if sec_dil != aktif_dil:
                st.session_state.arayuz_dili = sec_dil
                st.rerun()

            # 1. GOOGLE İLE GİRİŞ BUTONU (Gerçek OAuth 2.0 / OIDC)
            google_hazir = google_oauth_hazir_mi()
            if st.button(
                t("google_giris", aktif_dil),
                icon=":material/account_circle:",
                type="primary",
                use_container_width=True,
                key="btn_google_login",
            ):
                if google_hazir and hasattr(st, "login"):
                    st.login("google")
                else:
                    st.session_state["google_kurulum_uyarisi"] = True

            if st.session_state.get("google_kurulum_uyarisi"):
                st.info(
                    "**Google OAuth2 Kurulumu (2 Dakika):**\n\n"
                    "1. [Google Cloud Console](https://console.cloud.google.com/apis/credentials) üzerinden **OAuth 2.0 Client ID (Web App)** oluştur.\n"
                    "2. Authorized Redirect URI olarak `http://localhost:8501/oauth2callback` (ve internet adresini) ekle.\n"
                    "3. Proje klasöründeki `.streamlit/secrets.toml` dosyasına `client_id` ve `client_secret` bilgilerini yapıştır — anında gerçek Google girişi açılır!"
                )

            st.markdown(f'<div class="login-divider">{t("veya_eposta", aktif_dil)}</div>', unsafe_allow_html=True)

            tab_giris, tab_kayit = st.tabs([t("tab_giris", aktif_dil), t("tab_kayit", aktif_dil)])
            with tab_giris:
                with st.form("form_eposta_giris", clear_on_submit=False):
                    g_eposta = st.text_input("E-posta", placeholder="ornek@gmail.com")
                    g_sifre = st.text_input("Şifre", type="password", placeholder="••••••")
                    g_beni_hatirla = st.checkbox(
                        "Beni hatırla (Çıkış yapmadıkça tekrar giriş ekranına dönme)",
                        value=True,
                        key="chk_eposta_beni_hatirla",
                    )
                    g_ok = st.form_submit_button("Giriş Yap", type="primary", use_container_width=True)
                if g_ok:
                    basarili, mesaj, profil = kullanici_giris_yap(g_eposta, g_sifre)
                    if basarili and profil:
                        oturumu_kalici_yap(profil, beni_hatirla=bool(g_beni_hatirla))
                        st.toast(f"Hoş geldin {profil['ad']}!")
                        st.rerun()
                    else:
                        st.error(mesaj)

            with tab_kayit:
                bekleyen_k = st.session_state.get("_bekleyen_eposta_kayit")
                mail_hazir = eposta_gonderim_hazir_mi()

                if not mail_hazir:
                    st.info(
                        "🔒 **E-posta Doğrulama Koruması Aktif**\n\n"
                        "Olmayan veya sahte e-postalarla kayıt olunmasını engellemek için yeni hesaplar yalnızca "
                        "**doğrulanmış e-posta** ile açılır.\n\n"
                        "Hemen başlamak için yukarıdaki **Google ile Giriş Yap** butonunu kullanabilirsin."
                    )
                elif isinstance(bekleyen_k, dict) and bekleyen_k.get("eposta"):
                    hedef_ep = bekleyen_k["eposta"]
                    st.success(f"📧 **{hedef_ep}** adresine 6 haneli doğrulama kodu gönderildi.")
                    st.caption("Kodu gelen kutunda göremezsen Spam / Gereksiz klasörünü kontrol et.")
                    with st.form("form_eposta_otp_onay", clear_on_submit=False):
                        otp_in = st.text_input("6 Haneli Doğrulama Kodu", placeholder="Örn: 482915", max_chars=6)
                        otp_ok = st.form_submit_button("✅ Doğrula ve Hesabı Oluştur", type="primary", use_container_width=True)
                    if otp_ok:
                        basarili, mesaj, profil = kayit_dogrulama_kodunu_onayla(hedef_ep, otp_in)
                        if basarili and profil:
                            oturumu_kalici_yap(profil)
                            st.toast(f"E-postan doğrulandı, hoş geldin {profil['ad']}!")
                            st.rerun()
                        else:
                            st.error(mesaj)
                    if st.button("← Farklı E-posta Gir / İptal", use_container_width=True, key="btn_otp_iptal"):
                        st.session_state.pop("_bekleyen_eposta_kayit", None)
                        st.rerun()
                else:
                    with st.form("form_eposta_kayit", clear_on_submit=False):
                        k_ad = st.text_input("Adın / Kullanıcı Adın", placeholder="Örn: Eray")
                        k_eposta = st.text_input("Gerçek E-posta Adresin", placeholder="ornek@gmail.com")
                        k_sifre = st.text_input("Şifre (en az 6 karakter)", type="password", placeholder="••••••")
                        k_ok = st.form_submit_button("📧 Doğrulama Kodu Gönder", type="primary", use_container_width=True)
                    if k_ok:
                        basarili, mesaj = kayit_dogrulama_kodu_gonder(k_ad, k_eposta, k_sifre)
                        if basarili:
                            st.toast("📧 Doğrulama kodu gönderildi!")
                            st.rerun()
                        else:
                            st.error(mesaj)

            st.markdown('<div class="login-divider">hesapsız hızlı deneme</div>', unsafe_allow_html=True)
            if st.button(
                "👤 Misafir Olarak Devam Et",
                use_container_width=True,
                key="btn_misafir_giris",
                help="Kayıt olmadan hemen dene — sohbetlerin yalnızca bu tarayıcı oturumu boyunca izole tutulur.",
            ):
                oturumu_kalici_yap(
                    {
                        "uid": f"guest_{secrets.token_hex(6)}",
                        "ad": "Misafir",
                        "eposta": "",
                        "saglayici": "guest",
                        "foto": "",
                    },
                    beni_hatirla=False,
                )
                st.toast("👋 Misafir oturumu başlatıldı!")
                st.rerun()

            if yerel_ortamda_mi():
                st.markdown('<div class="login-divider">bilgisayarında hızlı erişim</div>', unsafe_allow_html=True)

                if st.button(
                    "Yerel (Local) Profille Devam Et — Eray",
                    icon=":material/computer:",
                    use_container_width=True,
                    key="btn_local_owner",
                    help="Bilgisayarındaki mevcut sohbetlerin, görsellerin ve kitaplığınla şifresiz devam et.",
                ):
                    oturumu_kalici_yap({
                        "uid": "local_owner",
                        "ad": "Eray (Local)",
                        "eposta": "yerel@comolokko.local",
                        "saglayici": "local",
                        "foto": "",
                    })
                    st.rerun()

        st.markdown(
            """
            <footer style="text-align:center; margin-top:18px; padding:12px 8px; color:#8f8c86; font-size:0.78rem; line-height:1.55;">
                <strong style="color:#d4d0c8;">Comolokko AI</strong> — Ücretsiz Türkçe Yapay Zeka Asistanı<br/>
                Canlı Ses &amp; Kamera Görüşmesi • Görsel, Video &amp; Müzik Stüdyosu • Canlı Web Araştırması • PDF / Word / PPTX / Excel Belge Üretimi • Kişiye Özel Kalıcı Hafıza
            </footer>
            """,
            unsafe_allow_html=True,
        )
