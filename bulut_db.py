import os
import re
import json
import urllib.parse
import requests
import streamlit as st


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


def bulut_oku(anahtar: str):
    """
    Bulut veritabanından (Supabase veya Firebase) JSON veri okur.
    Bağlantı yoksa veya kayıt bulunamazsa None döndürür.
    """
    supa_url = _secret_al("SUPABASE_URL").rstrip("/")
    supa_key = _secret_al("SUPABASE_KEY")
    if supa_url and supa_key:
        try:
            headers = {
                "apikey": supa_key,
                "Authorization": f"Bearer {supa_key}",
                "Accept": "application/json",
            }
            r = requests.get(
                f"{supa_url}/rest/v1/comolokko_kv?anahtar=eq.{urllib.parse.quote(anahtar)}&select=deger",
                headers=headers,
                timeout=8,
            )
            if r.status_code == 200:
                rows = r.json()
                if isinstance(rows, list) and rows:
                    return rows[0].get("deger")
        except Exception:
            pass
        return None

    fb_url = _secret_al("FIREBASE_DB_URL")
    if fb_url:
        try:
            r = requests.get(_firebase_url(anahtar), timeout=8)
            if r.status_code == 200:
                val = r.json()
                if val is not None:
                    return val
        except Exception:
            pass
    return None


def bulut_yaz(anahtar: str, deger) -> bool:
    """
    JSON veriyi kalıcı bulut veritabanına (Supabase veya Firebase) kaydeder.
    """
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
            r = requests.post(
                f"{supa_url}/rest/v1/comolokko_kv",
                json=payload,
                headers=headers,
                timeout=8,
            )
            return r.status_code in (200, 201, 204)
        except Exception:
            return False

    fb_url = _secret_al("FIREBASE_DB_URL")
    if fb_url:
        try:
            r = requests.put(_firebase_url(anahtar), json=deger, timeout=8)
            return r.status_code in (200, 204)
        except Exception:
            return False

    return False
