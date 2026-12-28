import os
import re
import json
import time
import urllib.parse
import requests
from requests.adapters import HTTPAdapter
import streamlit as st

_DB_SESSION: requests.Session | None = None
_DB_CACHE: dict[str, tuple[float, object]] = {}
_DB_CACHE_TTL = 45.0
# Gerçek zamanlı / anlık değişen anahtarlar önbelleğe alınmaz (oda, OTP, hata raporları, oturum iptali, trivia)
_CANLI_ON_EKLER = ("oda_", "otp_", "oturum_iptal_", "hata_raporlari", "comolokko_trivia_", "paylasilan_", "paylas_bot_")


def _db_session() -> requests.Session:
    global _DB_SESSION
    if _DB_SESSION is None:
        s = requests.Session()
        ad = HTTPAdapter(pool_connections=12, pool_maxsize=24)
        s.mount("https://", ad)
        s.mount("http://", ad)
        _DB_SESSION = s
    return _DB_SESSION


def _onbelleklenebilir_mi(anahtar: str) -> bool:
    a = str(anahtar or "")
    return not a.startswith(_CANLI_ON_EKLER)


def _secret_al(ad: str) -> str:
    val = os.environ.get(ad, "").strip()
    if val:
        return val
    try:
        v = st.secrets.get(ad, "")
        if v and str(v).strip():
            return str(v).strip()
        auth_sec = st.secrets.get("auth", None)
        if auth_sec and hasattr(auth_sec, "get"):
            if auth_sec.get(ad):
                return str(auth_sec.get(ad)).strip()
            g_sec = auth_sec.get("google", None)
            if g_sec and hasattr(g_sec, "get") and g_sec.get(ad):
                return str(g_sec.get(ad)).strip()
    except Exception:
        pass
    return ""


def bulut_db_durumu() -> tuple[bool, str]:
    """Aktif kalıcı bulut veritabanı sağlayıcısını döndürür."""
    if _secret_al("SUPABASE_URL") and _secret_al("SUPABASE_KEY"):
        return True, "Supabase Postgres"
    if _secret_al("FIREBASE_DB_URL"):
        return True, "Firebase Realtime DB"
    return False, "Yerel Disk"


def _firebase_url(anahtar: str) -> str:
    base = _secret_al("FIREBASE_DB_URL").rstrip("/")
    # Firebase Realtime DB anahtar güvenliği: yol kaçışı (.. / . $ # [ ]) tamamen engellenir
    temiz_k = re.sub(r"[^a-zA-Z0-9_-]", "_", str(anahtar or "bos"))[:96] or "bos"
    guvenli_k = urllib.parse.quote(temiz_k, safe="_-")
    auth = _secret_al("FIREBASE_DB_SECRET")
    url = f"{base}/comolokko_kv/{guvenli_k}.json"
    if auth:
        url += f"?auth={urllib.parse.quote(auth)}"
    return url


def bulut_oku(anahtar: str, onbellek: bool = True):
    """
    Bulut veritabanından (Supabase veya Firebase) JSON veri okur.
    Bağlantı yoksa veya kayıt bulunamazsa None döndürür.
    Statik kullanıcı verilerinde Keep-Alive + 45 sn akıllı önbellek kullanır.
    """
    cache_ok = bool(onbellek and _onbelleklenebilir_mi(anahtar))
    simdi = time.monotonic()
    if cache_ok and anahtar in _DB_CACHE:
        ts, val = _DB_CACHE[anahtar]
        if (simdi - ts) < _DB_CACHE_TTL:
            return val

    sess = _db_session()
    sonuc = None
    supa_url = _secret_al("SUPABASE_URL").rstrip("/")
    supa_key = _secret_al("SUPABASE_KEY")
    if supa_url and supa_key:
        try:
            headers = {
                "apikey": supa_key,
                "Authorization": f"Bearer {supa_key}",
                "Accept": "application/json",
            }
            r = sess.get(
                f"{supa_url}/rest/v1/comolokko_kv?anahtar=eq.{urllib.parse.quote(anahtar)}&select=deger",
                headers=headers,
                timeout=6,
            )
            if r.status_code == 200:
                rows = r.json()
                if isinstance(rows, list) and rows:
                    sonuc = rows[0].get("deger")
        except Exception:
            pass
        if cache_ok:
            _DB_CACHE[anahtar] = (simdi, sonuc)
        return sonuc

    fb_url = _secret_al("FIREBASE_DB_URL")
    if fb_url:
        try:
            r = sess.get(_firebase_url(anahtar), timeout=6)
            if r.status_code == 200:
                val = r.json()
                if val is not None:
                    sonuc = val
        except Exception:
            pass
        if cache_ok:
            _DB_CACHE[anahtar] = (simdi, sonuc)
    return sonuc


def bulut_yaz(anahtar: str, deger) -> bool:
    """
    JSON veriyi kalıcı bulut veritabanına (Supabase veya Firebase) kaydeder.
    """
    if _onbelleklenebilir_mi(anahtar):
        _DB_CACHE[anahtar] = (time.monotonic(), deger)

    sess = _db_session()
    supa_url = _secret_al("SUPABASE_URL").rstrip("/")
    supa_key = _secret_al("SUPABASE_KEY")
    if supa_url and supa_key:
        try:
            headers = {
                "apikey": supa_key,
                "Authorization": f"Bearer {supa_key}",
                "Content-Type": "application/json",
                "Prefer": "resolution=merge-duplicates",
            }
            payload = {"anahtar": anahtar, "deger": deger}
            r = sess.post(
                f"{supa_url}/rest/v1/comolokko_kv",
                json=payload,
                headers=headers,
                timeout=6,
            )
            return r.status_code in (200, 201, 204)
        except Exception:
            return False

    fb_url = _secret_al("FIREBASE_DB_URL")
    if fb_url:
        try:
            r = sess.put(_firebase_url(anahtar), json=deger, timeout=6)
            return r.status_code in (200, 204)
        except Exception:
            return False

    return False
