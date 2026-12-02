import os
import re
import sys
import json
import time
import hmac
import hashlib
import secrets
from pathlib import Path
from datetime import datetime
import streamlit as st
from bulut_db import bulut_oku, bulut_yaz
from dil_destegi import DIL_SECENEKLERI, t

BASE_DIR = Path(__file__).resolve().parent
VERI_KLASORU = BASE_DIR / "veriler"
KULLANICILAR_DB = VERI_KLASORU / "kullanicilar_db.json"
HESAPLAR_KLASORU = VERI_KLASORU / "hesaplar"
YEREL_OTURUM_ANAHTAR_DOSYASI = VERI_KLASORU / ".oturum_gizli_anahtar"

# Bu e-postalar YALNIZCA doğrulanmış Google OAuth (veya localhost) ile giriş yapabilir; şifreli kayıtla taklit edilemez!
KORUMALI_ADMIN_EPOSTALAR = {
    "erayturhan.336@gmail.com",
    "erayturhan.117@gmail.com",
    "yerel@comolokko.local",
}
_UID_GUVENLI_RE = re.compile(r"^[a-zA-Z0-9_-]{4,32}$")
_EPOSTA_RE = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")
_GIRIS_DENEMELERI: dict[str, list[float]] = {}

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
    if not _EPOSTA_RE.match(eposta):
        return False, "Lütfen geçerli bir e-posta adresi girin.", None
    if eposta in KORUMALI_ADMIN_EPOSTALAR or eposta.endswith(".local"):
        return False, "Bu e-posta adresi korumalıdır; lütfen yalnızca Google Hesabıyla Giriş Yap seçeneğini kullanın.", None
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
    if not hmac.compare_digest(denenen_hash, kayit.get("hash", "")):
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


def _oturum_imzala(uid: str, gun: int = 7) -> str:
    """F5/sayfa yenilemede oturumun korunması için tam 256-bit HMAC-SHA256 token üretir."""
    if not _UID_GUVENLI_RE.match(str(uid or "")):
        return ""
    bitis = int(time.time()) + gun * 86400
    govde = f"{uid}.{bitis}"
    imza = hmac.new(_oturum_anahtari_al(), govde.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{govde}.{imza}"


def _oturum_dogrula(token: str) -> str | None:
    """Tam 256-bit HMAC-SHA256 imzalı oturum tokenını doğrular ve geçerliyse güvenli uid döndürür."""
    try:
        parcalar = str(token or "").strip().split(".")
        if len(parcalar) != 3:
            return None
        uid, bitis_s, gelen_imza = parcalar
        if not _UID_GUVENLI_RE.match(uid):
            return None
        if int(bitis_s) < int(time.time()):
            return None
        beklenen_tam = hmac.new(_oturum_anahtari_al(), f"{uid}.{bitis_s}".encode("utf-8"), hashlib.sha256).hexdigest()
        # Yeni 64-karakter tam imza doğrulaması (eski açık oturumlar için kısa süre uyumlu 24-karakter kontrolü sadece geçerli anahtarla)
        if len(gelen_imza) == 64 and hmac.compare_digest(gelen_imza, beklenen_tam):
            return uid
    except Exception:
        pass
    return None


def oturumu_kalici_yap(profil: dict):
    """Oturumu hem session_state hem de F5'e dayanıklı imzalı URL tokenına bağlar."""
    st.session_state["aktif_kullanici"] = profil
    uid = profil.get("uid", "")
    if uid and uid != "local_owner":
        try:
            bulut_yaz(f"profil_{uid}", {
                "uid": uid,
                "ad": profil.get("ad", "Kullanıcı"),
                "eposta": profil.get("eposta", ""),
                "saglayici": profil.get("saglayici", "eposta"),
                "foto": profil.get("foto", ""),
            })
        except Exception:
            pass
    try:
        if uid:
            st.query_params["sid"] = _oturum_imzala(uid)
    except Exception:
        pass


def aktif_kullaniciyi_al() -> dict | None:
    """
    1) Önce Streamlit native Google OIDC oturumunu (`st.user.is_logged_in`) kontrol eder.
    2) Yoksa session_state içindeki aktif oturumu döndürür.
    3) Sayfa yenilendiyse (F5) imzalı `sid` tokenını doğrulayıp kullanıcıyı sıfır kopmayla geri yükler!
    """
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
                oturumu_kalici_yap(profil)
            else:
                st.session_state["aktif_kullanici"] = profil
            return profil
    except Exception:
        pass

    if st.session_state.get("aktif_kullanici"):
        return st.session_state["aktif_kullanici"]

    # F5 / Yenileme kurtarma: İmzalı sid tokenı varsa doğrula ve hesabı geri yükle
    try:
        sid_token = st.query_params.get("sid")
        if sid_token:
            uid = _oturum_dogrula(str(sid_token))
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
                # Bulut profil önbelleğinden (Google veya E-posta) yükle
                bulut_p = bulut_oku(f"profil_{uid}")
                if isinstance(bulut_p, dict) and bulut_p.get("uid") == uid:
                    st.session_state["aktif_kullanici"] = bulut_p
                    return bulut_p
                # E-posta veritabanından uid eşleşmesi ara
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
    saglayici = (st.session_state.get("aktif_kullanici") or {}).get("saglayici")
    for k in [
        "aktif_kullanici", "sohbetler", "aktif_sohbet_id", "aktif_veri_uid",
        "aktif_ekran", "aktif_arac", "google_kurulum_uyarisi", "admin_acik_hata_sayisi",
        "bekleyen_sohbet_pc_plani", "son_paylasim_linki",
    ]:
        st.session_state.pop(k, None)
    try:
        if "sid" in st.query_params:
            del st.query_params["sid"]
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
                    g_ok = st.form_submit_button("Giriş Yap", use_container_width=True)
                if g_ok:
                    basarili, mesaj, profil = kullanici_giris_yap(g_eposta, g_sifre)
                    if basarili and profil:
                        oturumu_kalici_yap(profil)
                        st.toast(f"Hoş geldin {profil['ad']}!")
                        st.rerun()
                    else:
                        st.error(mesaj)

            with tab_kayit:
                with st.form("form_eposta_kayit", clear_on_submit=False):
                    k_ad = st.text_input("Adın / Kullanıcı Adın", placeholder="Örn: Eray")
                    k_eposta = st.text_input("E-posta", placeholder="ornek@gmail.com")
                    k_sifre = st.text_input("Şifre (en az 6 karakter)", type="password", placeholder="••••••")
                    k_ok = st.form_submit_button("Kayıt Ol ve Başla", use_container_width=True)
                if k_ok:
                    basarili, mesaj, profil = kullanici_kayit_ol(k_ad, k_eposta, k_sifre)
                    if basarili and profil:
                        oturumu_kalici_yap(profil)
                        st.toast(f"Hesabın hazır, hoş geldin {profil['ad']}!")
                        st.rerun()
                    else:
                        st.error(mesaj)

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
