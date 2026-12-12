"""
Comolokko AI — Süper Ekranlar UI Modülü (25 Yeni Özelliğin Temiz Arayüzleri)
1) ekran_ai_studyo_pro: Podcast, AI Konseyi, Proje RAG, Zihin Haritası, Özel Mini-Bot
2) ekran_akademik_pro: Matematik & Grafik, Kaynakça, Akademik Denetçi, Dil Rol Yapma
3) ekran_is_hukuk: Sözleşme Risk, Kredi/Fiş/Bütçe, Mülakat, İş Planı, Sosyal Medya
4) ekran_dev_araclar: GitHub Repo, Web SEO Denetçisi, SQL/Regex/JSON/Cron, Ses->Tutanak
5) ekran_yasam_arena: Dolap Tarifi+Fiyat, Seyahat, Spor/Kalori, Tahlil, Günlük Trivia & Liderlik
"""

from __future__ import annotations

import base64
import html
import io
import json
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from PIL import Image

from super_paket_1 import (
    podcast_senaryo_uret,
    podcast_ses_birlestir,
    ai_konseyi_calistir,
    rag_projeleri_yukle,
    rag_projeleri_kaydet,
    rag_belge_ekle,
    zihin_haritasi_uret,
    mermaid_canli_html,
    ozel_botlari_yukle,
    ozel_bot_kaydet,
    ozel_bot_sil,
)
from super_paket_2 import (
    fonksiyon_grafigi_hesapla,
    matematik_adim_adim_coz,
    kaynakca_uret,
    akademik_metin_denetle,
    ROL_YAPMA_SENARYOLARI,
    dil_rol_yapma_turu,
    sozlesme_risk_analiz,
    kredi_taksit_hesapla,
    butce_ve_fis_analiz,
    mulakat_sorusu_uret,
    mulakat_cevabi_degerlendir,
    is_plani_uret,
    sosyal_medya_paketi_uret,
)
from super_paket_3 import (
    github_repo_analiz,
    web_seo_denetle,
    regex_canli_test,
    json_dogrula_ve_guzellestir,
    cron_turkce_coz,
    toplanti_tutanagi_uret,
    dolap_tarifi_uret,
    seyahat_plani_uret,
    spor_kalori_hesapla,
    tahlil_on_bilgilendirme,
    trivia_sorulari_uret,
    trivia_liderlik_yukle,
    trivia_puan_kaydet,
)


def _img_to_b64(raw_bytes: bytes) -> str:
    im = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
    im.thumbnail((1280, 1280))
    b = io.BytesIO()
    im.save(b, format="JPEG", quality=85)
    return base64.b64encode(b.getvalue()).decode("utf-8")


def _dosyadan_metin(up_file, pdf_fn) -> str:
    if up_file is None:
        return ""
    raw = up_file.getvalue()
    nm = up_file.name.lower()
    if nm.endswith(".pdf"):
        return pdf_fn(raw)
    if nm.endswith(".docx"):
        try:
            import docx
            return "\n".join(p.text for p in docx.Document(io.BytesIO(raw)).paragraphs if p.text.strip())
        except Exception:
            return ""
    return raw.decode("utf-8", errors="ignore")


# ==============================================================================
# 1. AI STÜDYO PRO: PODCAST • KONSEY • PROJE RAG • ZİHİN HARİTASI • MİNİ-BOT
# ==============================================================================
def ekran_ai_studyo_pro(ctx: dict):
    st.markdown(
        "<div class='comolokko-page-eyebrow'>STÜDYO PRO • 5 MODÜL</div>"
        "<h2 style=\"font-family:'Newsreader',serif;font-weight:400;font-size:2rem;margin:0 0 4px 0;\">🧠 AI Stüdyo Pro</h2>"
        "<p style='color:#8e8c85;font-size:0.9rem;margin-bottom:14px;'>"
        "2 sunuculu Türkçe Podcast, 3+1 AI Konseyi, Kişisel Proje Bilgi Bankası (RAG), Zihin Haritası ve Paylaşılabilir Mini-Botlar.</p>",
        unsafe_allow_html=True,
    )
    t_pod, t_kon, t_rag, t_map, t_bot = st.tabs([
        "🎙️ Podcast",
        "⚖️ AI Konseyi",
        "📂 Proje RAG",
        "🗺️ Zihin Haritası",
        "🤖 Mini-Botlar",
    ])
    llm = ctx["bulut_chat"]
    uid, kok = ctx["uid"], ctx["kok"]

    with t_pod:
        with st.container(border=True):
            p_up = st.file_uploader("Kaynak Belge (PDF / DOCX / TXT)", type=["pdf", "docx", "txt"], key="up_pod_doc")
            p_txt = st.text_area("Veya podcast konusunu / ders notunu yaz:", height=100, placeholder="Örn: Kuantum bilgisayarlar günlük hayatımızı nasıl değiştirecek?", key="ta_pod_in")
            pc1, pc2 = st.columns([1.6, 2.4])
            with pc1:
                p_sur = st.selectbox("Bölüm Uzunluğu", ["Kısa (~1 dk)", "Orta (~2 dk)", "Uzun (~3 dk)"], key="sel_pod_sur")
            with pc2:
                st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                p_go = st.button("🎙️ 2 Sunuculu Podcast Senaryosu & Sesi Üret", type="primary", use_container_width=True, key="btn_pod_go")
            if p_go:
                kaynak = (_dosyadan_metin(p_up, ctx["pdf_oku"]) + "\n" + p_txt.strip()).strip()
                if len(kaynak) < 10:
                    st.warning("Lütfen bir konu yaz veya belge yükle.")
                else:
                    with st.spinner("Ece & Mert podcast senaryosu yazılıyor..."):
                        sen = podcast_senaryo_uret(kaynak, p_sur, llm)
                    if sen and sen.get("diyalog"):
                        st.session_state["son_pod_sen"] = sen
                        with st.spinner("Gemini 3.8 TTS ile çift sesli podcast kaydediliyor..."):
                            wav_b = podcast_ses_birlestir(sen["diyalog"], ctx["tts_fn"])
                        st.session_state["son_pod_wav"] = wav_b
                    else:
                        st.error("Podcast senaryosu oluşturulamadı, tekrar dene.")
        pod_s = st.session_state.get("son_pod_sen")
        if isinstance(pod_s, dict):
            st.markdown(f"#### 🎧 {pod_s.get('baslik', 'Comolokko Podcast')}")
            st.caption(pod_s.get("ozet", ""))
            if st.session_state.get("son_pod_wav"):
                st.audio(st.session_state["son_pod_wav"], format="audio/wav")
                st.download_button("📥 Podcast'i İndir (.wav)", data=st.session_state["son_pod_wav"], file_name="comolokko_podcast.wav", mime="audio/wav", use_container_width=True)
            with st.expander("📝 Podcast Diyalog Metni", expanded=True):
                for d in pod_s.get("diyalog", []):
                    st.markdown(f"**{d.get('konusmaci', 'Sunucu')}:** {d.get('metin', '')}")

    with t_kon:
        with st.container(border=True):
            st.caption("Aynı soruyu 3 farklı modele paralel sor → 4. Baş Hakem model çelişkileri eleyip en doğru ortak kararı çıkarsın!")
            bulut_list = [e for e, _ in ctx["bulut_modeller"] if "Otomatik" not in e]
            kc1, kc2, kc3 = st.columns(3)
            with kc1:
                km1 = st.selectbox("Üye 1", bulut_list, index=0, key="sel_kon_1")
            with kc2:
                km2 = st.selectbox("Üye 2", bulut_list, index=min(1, len(bulut_list) - 1), key="sel_kon_2")
            with kc3:
                km3 = st.selectbox("Üye 3", bulut_list, index=min(6, len(bulut_list) - 1), key="sel_kon_3")
            k_soru = st.text_area("Konseye sorulacak kritik soru:", height=85, placeholder="Örn: 2026'da yeni başlayan bir yazılım mühendisi hangi alana yönelmeli?", key="ta_kon_soru")
            if st.button("⚖️ AI Konseyini Topla", type="primary", use_container_width=True, key="btn_kon_go"):
                if len(k_soru.strip()) < 4:
                    st.warning("Önce soruyu yaz.")
                else:
                    with st.spinner("3 model paralel düşünüyor ve Baş Hakem sentezliyor..."):
                        st.session_state["son_konsey"] = ai_konseyi_calistir(k_soru.strip(), [km1, km2, km3], llm)
        ks = st.session_state.get("son_konsey")
        if isinstance(ks, dict):
            st.success("🏛️ **BAŞ HAKEM ORTAK KARARI**")
            st.markdown(ks.get("hakem", ""))
            cols = st.columns(3)
            for col, u in zip(cols, ks.get("uyeler", [])):
                with col:
                    with st.container(border=True):
                        st.markdown(f"**{u['model'].split(' (')[0]}**")
                        st.markdown(u["yanit"][:1200])

    with t_rag:
        st.caption("Kendi PDF/Word/TXT belgelerini bir proje klasörüne yükle — Sohbet ekranında bu projeyi aktif ettiğinde Comolokko doğrudan belgelerinden kaynak göstererek cevap verir!")
        projeler = rag_projeleri_yukle(uid, kok)
        with st.container(border=True):
            rc1, rc2 = st.columns([1.8, 2.2])
            with rc1:
                r_proje = st.text_input("Proje / Ders Adı", value=st.session_state.get("aktif_rag_proje") or "Ders Notlarım", key="inp_rag_proj")
            with rc2:
                r_dosyalar = st.file_uploader("Belge Ekle (PDF / DOCX / TXT)", type=["pdf", "docx", "txt"], accept_multiple_files=True, key="up_rag_docs")
            if st.button("📥 Belgeleri Bilgi Bankasına İndeksle", type="primary", use_container_width=True, key="btn_rag_add"):
                if not r_dosyalar:
                    st.warning("En az bir belge seç.")
                else:
                    top_p = 0
                    for df in r_dosyalar:
                        mt = _dosyadan_metin(df, ctx["pdf_oku"])
                        top_p += rag_belge_ekle(uid, kok, r_proje, df.name, mt)
                    st.session_state["aktif_rag_proje"] = r_proje.strip()
                    st.success(f"✅ **{r_proje}** bilgi bankasına {top_p} metin bölümü indekslendi ve sohbette aktif edildi!")
                    st.rerun()
        if projeler:
            st.markdown("##### 📂 Kayıtlı Bilgi Bankaların")
            for p_ad, p_val in list(projeler.items()):
                aktif_mi = st.session_state.get("aktif_rag_proje") == p_ad
                with st.container(border=True):
                    ra, rb, rc = st.columns([3.2, 1.4, 0.8])
                    with ra:
                        st.markdown(f"**{'🟢 ' if aktif_mi else '📁 '}{html.escape(p_ad)}** ({len(p_val.get('dosyalar', []))} dosya • {len(p_val.get('parcalar', []))} parça)")
                        st.caption(", ".join(p_val.get("dosyalar", [])[:6]))
                    with rb:
                        if st.button("✅ Sohbette Kapat" if aktif_mi else "⚡ Sohbette Kullan", key=f"rag_use_{p_ad}", use_container_width=True):
                            st.session_state["aktif_rag_proje"] = "" if aktif_mi else p_ad
                            st.rerun()
                    with rc:
                        if st.button("🗑️", key=f"rag_del_{p_ad}", use_container_width=True):
                            projeler.pop(p_ad, None)
                            if aktif_mi:
                                st.session_state["aktif_rag_proje"] = ""
                            rag_projeleri_kaydet(uid, kok, projeler)
                            st.rerun()

    with t_map:
        with st.container(border=True):
            zm_in = st.text_area("Zihin haritası veya akış şeması çıkarılacak konu / ders notu:", height=100, placeholder="Örn: Hücre bölünmesi (Mitoz ve Mayoz) aşamaları veya bir e-ticaret sipariş akışı...", key="ta_zm_in")
            zc1, zc2 = st.columns([1.6, 2.4])
            with zc1:
                zm_tip = st.selectbox("Diyagram Türü", ["Zihin Haritası (Mindmap)", "Akış Şeması (Flowchart)"], key="sel_zm_tip")
            with zc2:
                st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                zm_go = st.button("🗺️ İnteraktif Haritayı Çiz", type="primary", use_container_width=True, key="btn_zm_go")
            if zm_go and zm_in.strip():
                with st.spinner("Mermaid diyagramı üretiliyor..."):
                    st.session_state["son_mermaid"] = zihin_haritasi_uret(zm_in, zm_tip, llm)
        if st.session_state.get("son_mermaid"):
            components.html(mermaid_canli_html(st.session_state["son_mermaid"]), height=460, scrolling=True)
            with st.expander("</> Mermaid Kaynak Kodu", expanded=False):
                st.code(st.session_state["son_mermaid"], language="text")

    with t_bot:
        st.caption("Kendi özel uzman yapay zeka botunu oluştur, sohbette kullan veya tek tık linkle arkadaşlarınla paylaş!")
        with st.container(border=True):
            with st.form("form_yeni_ozel_bot", clear_on_submit=True):
                bc1, bc2 = st.columns([0.8, 3.2])
                with bc1:
                    b_ikon = st.text_input("İkon", value="🤖")
                with bc2:
                    b_ad = st.text_input("Bot Adı *", placeholder="Örn: KPSS Tarih Hocam, LoL Strateji Koçum...")
                b_ack = st.text_input("Kısa Açıklama", placeholder="Ne iş yapar?")
                b_tal = st.text_area("Sistem Talimatı (Botun kişiliği ve kuralları) *", height=100, placeholder="Sen sert ama esprili bir KPSS Tarih hocasısın. Her soruda kronoloji ve şifre ver...")
                b_orn = st.text_input("Örnek Başlangıç Sorusu", placeholder="Örn: Kurtuluş Savaşı kronolojisini şifrelerle anlat")
                if st.form_submit_button("🚀 Botu Oluştur & Paylaşım Linki Üret", type="primary", use_container_width=True):
                    if b_ad.strip() and b_tal.strip():
                        nb = ozel_bot_kaydet(uid, kok, b_ad, b_ikon, b_ack, b_tal, b_orn, ctx["kullanici_ad"])
                        kok_u = "http://localhost:8501" if ctx["yerel"] else "https://comolokko-ai.streamlit.app"
                        st.success(f"✅ **{nb['ikon']} {nb['ad']}** hazır! Paylaşım linkin: `{kok_u}/?bot={nb['id']}`")
                        st.rerun()
        botlar = ozel_botlari_yukle(uid, kok)
        for bt in botlar:
            with st.container(border=True):
                ba, bb, bc = st.columns([3.0, 1.4, 0.8])
                kok_u = "http://localhost:8501" if ctx["yerel"] else "https://comolokko-ai.streamlit.app"
                with ba:
                    st.markdown(f"**{bt.get('ikon', '🤖')} {html.escape(bt.get('ad', ''))}** — _{html.escape(bt.get('aciklama', ''))}_")
                    st.caption(f"🔗 Paylaş: `{kok_u}/?bot={bt['id']}`")
                with bb:
                    if st.button("💬 Botla Sohbet Et", key=f"use_bot_{bt['id']}", type="primary", use_container_width=True):
                        st.session_state["ozel_sistem_talimati"] = f"[AKTİF MİNİ-BOT: {bt['ad']}]\n{bt['talimat']}"
                        if bt.get("ornek_soru"):
                            st.session_state["hizli_girdi"] = bt["ornek_soru"]
                        st.session_state.aktif_ekran = "Sohbet"
                        st.toast(f"{bt.get('ikon', '🤖')} {bt['ad']} aktif edildi!")
                        st.rerun()
                with bc:
                    if st.button("🗑️", key=f"del_bot_{bt['id']}", use_container_width=True):
                        ozel_bot_sil(uid, kok, bt["id"])
                        st.rerun()


# ==============================================================================
# 2. AKADEMİK & DİL PRO: MATEMATİK/GRAFİK • KAYNAKÇA • DENETÇİ • ROL YAPMA
# ==============================================================================
def ekran_akademik_pro(ctx: dict):
    st.markdown(
        "<div class='comolokko-page-eyebrow'>AKADEMİK & DİL • 4 MODÜL</div>"
        "<h2 style=\"font-family:'Newsreader',serif;font-weight:400;font-size:2rem;margin:0 0 4px 0;\">🎓 Akademik, Matematik & Dil Stüdyosu</h2>"
        "<p style='color:#8e8c85;font-size:0.9rem;margin-bottom:14px;'>"
        "Adım adım Matematik/Fizik çözücü + canlı fonksiyon grafiği, APA/IEEE/MLA kaynakça, tez dil denetçisi ve rol yapma dil pratiği.</p>",
        unsafe_allow_html=True,
    )
    t_mat, t_kay, t_tez, t_rol = st.tabs([
        "🧮 Matematik & Grafik",
        "📚 Kaynakça",
        "📝 Tez Denetçisi",
        "🗣️ Dil Pratiği",
    ])
    llm = ctx["bulut_chat"]

    with t_mat:
        mc1, mc2 = st.columns(2)
        with mc1:
            with st.container(border=True):
                st.markdown("##### 📈 Canlı Fonksiyon Grafik Çizici")
                f_in = st.text_input("Fonksiyon y = f(x)", value="sin(x) * x", placeholder="Örn: x^2 - 4*x + 3, cos(x)/x, exp(-x^2)", key="inp_math_fx")
                r1, r2 = st.columns(2)
                with r1:
                    x_mn = st.number_input("x min", value=-10.0, key="num_x_min")
                with r2:
                    x_mx = st.number_input("x max", value=10.0, key="num_x_max")
                df_g, err_g = fonksiyon_grafigi_hesapla(f_in, x_mn, x_mx)
                if df_g is not None:
                    st.line_chart(df_g, height=260)
                else:
                    st.warning(err_g)
        with mc2:
            with st.container(border=True):
                st.markdown("##### 🧮 Adım Adım Matematik / Fizik Çözücü")
                m_up = st.file_uploader("Soru Fotoğrafı (isteğe bağlı)", type=["png", "jpg", "jpeg"], key="up_math_img")
                m_sor = st.text_area("Veya soruyu yaz:", height=110, placeholder="Örn: 2x^2 - 5x + 2 = 0 denkleminin köklerini ve türevini bul...", key="ta_math_q")
                if st.button("✨ Adım Adım Çöz", type="primary", use_container_width=True, key="btn_math_solve"):
                    b64s = [_img_to_b64(m_up.getvalue())] if m_up is not None else None
                    with st.spinner("Formüllerle adım adım çözülüyor..."):
                        st.session_state["son_math_cozum"] = matematik_adim_adim_coz(m_sor, llm, gorsel_b64=b64s)
                if st.session_state.get("son_math_cozum"):
                    st.markdown(st.session_state["son_math_cozum"])

    with t_kay:
        with st.container(border=True):
            k_in = st.text_area("Kitap, makale, yazar/yıl veya web URL bilgisi:", height=95, placeholder="Örn: Vaswani et al., 2017, Attention Is All You Need, NeurIPS...", key="ta_kaynakca_in")
            if st.button("📚 APA 7 / IEEE / MLA 9 / Chicago Üret", type="primary", use_container_width=True, key="btn_kay_go"):
                if k_in.strip():
                    with st.spinner("Atıf formatları hazırlanıyor..."):
                        st.session_state["son_kaynakca"] = kaynakca_uret(k_in, llm)
        kr = st.session_state.get("son_kaynakca")
        if isinstance(kr, dict):
            for bas, ana in [("APA 7", "apa7"), ("APA 7 Metin İçi", "apa7_metin_ici"), ("IEEE", "ieee"), ("MLA 9", "mla9"), ("Chicago", "chicago")]:
                if kr.get(ana):
                    st.markdown(f"**{bas}:**")
                    st.code(kr[ana], language=None)

    with t_tez:
        with st.container(border=True):
            tz_in = st.text_area("Ödev / tez paragrafını yapıştır:", height=130, key="ta_tez_in")
            if st.button("📝 Akademik Dil & Özgünlük Denetle", type="primary", use_container_width=True, key="btn_tez_go"):
                if len(tz_in.strip()) >= 20:
                    with st.spinner("Akademik editör analiz ediyor..."):
                        st.session_state["son_tez"] = akademik_metin_denetle(tz_in, llm)
        tz = st.session_state.get("son_tez")
        if isinstance(tz, dict):
            tc1, tc2 = st.columns(2)
            tc1.metric("🎓 Akademik Üslup", f"{tz.get('akademik_skor', 0)} / 100")
            tc2.metric("✨ Özgünlük & Akıcılık", f"{tz.get('ozgunluk_skoru', 0)} / 100")
            for t_m in tz.get("tespitler", []):
                st.markdown(f"- {t_m}")
            if tz.get("gelistirilmis_metin"):
                st.success(f"**Geliştirilmiş Akademik Metin:**\n\n{tz['gelistirilmis_metin']}")

    with t_rol:
        with st.container(border=True):
            rc1, rc2, rc3 = st.columns([1.2, 2.0, 1.0])
            with rc1:
                r_dil = st.selectbox("Dil", ["İngilizce", "Almanca", "Fransızca", "İspanyolca"], key="sel_rp_dil")
            with rc2:
                r_sen = st.selectbox("Senaryo", list(ROL_YAPMA_SENARYOLARI.keys()), key="sel_rp_sen")
            with rc3:
                st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                if st.button("↺ Sıfırla", use_container_width=True, key="btn_rp_rst"):
                    st.session_state["rp_gecmis"] = []
                    st.rerun()
            gec = st.session_state.setdefault("rp_gecmis", [])
            for gm in gec:
                with st.chat_message("assistant" if gm["role"] == "AI" else "user"):
                    st.markdown(gm["text"])
                    if gm.get("not"):
                        st.caption(gm["not"])
            rp_in = st.text_input("Cevabını hedef dilde yaz:", placeholder="Örn: Hello! I would like to apply for the software engineer position...", key="inp_rp_msg")
            if st.button("💬 Gönder & Puanla", type="primary", use_container_width=True, key="btn_rp_send") and rp_in.strip():
                with st.spinner("Konuşma ortağın yanıtlıyor..."):
                    res_rp = dil_rol_yapma_turu(r_dil, r_sen, gec, rp_in.strip(), llm)
                if isinstance(res_rp, dict):
                    gec.append({"role": "Sen", "text": rp_in.strip(), "not": f"⭐ {res_rp.get('puan_10', 8)}/10 • Doğrusu: {res_rp.get('duzeltme', '')} — {res_rp.get('turkce_not', '')}"})
                    gec.append({"role": "AI", "text": res_rp.get("karakter_yaniti", "")})
                    st.rerun()


# ==============================================================================
# 3. İŞ, HUKUK & FİNANS PRO: SÖZLEŞME • KREDİ/FİŞ • MÜLAKAT • İŞ PLANI • SOSYAL
# ==============================================================================
def ekran_is_hukuk(ctx: dict):
    st.markdown(
        "<div class='comolokko-page-eyebrow'>İŞ, HUKUK & FİNANS • 5 MODÜL</div>"
        "<h2 style=\"font-family:'Newsreader',serif;font-weight:400;font-size:2rem;margin:0 0 4px 0;\">💼 İş, Hukuk, Finans & İçerik Merkezi</h2>"
        "<p style='color:#8e8c85;font-size:0.9rem;margin-bottom:14px;'>"
        "Sözleşme/kira risk tarayıcı, kredi taksit & fiş okuyucu, mülakat simülatörü, girişim iş planı ve sosyal medya içerik fabrikası.</p>",
        unsafe_allow_html=True,
    )
    t_soz, t_fin, t_mul, t_isp, t_sos = st.tabs([
        "⚖️ Sözleşme Risk",
        "💸 Kredi & Fiş",
        "🎤 Mülakat",
        "🚀 İş Planı",
        "📱 Sosyal Medya",
    ])
    llm = ctx["bulut_chat"]

    with t_soz:
        st.caption("⚠️ Ön bilgilendirme amaçlıdır; kesin hukuki bağlayıcılık için avukata danışın.")
        with st.container(border=True):
            s_tur = st.selectbox("Sözleşme Türü", ["Kira Sözleşmesi", "İş Sözleşmesi", "Hizmet / Freelance Sözleşmesi", "Abonelik / Tüketici Sözleşmesi"], key="sel_soz_tur")
            s_up = st.file_uploader("Sözleşme Yükle (PDF / DOCX / TXT)", type=["pdf", "docx", "txt"], key="up_soz_doc")
            s_txt = st.text_area("Veya sözleşme maddelerini buraya yapıştır:", height=110, key="ta_soz_in")
            if st.button("⚖️ Riskli Maddeleri Tara", type="primary", use_container_width=True, key="btn_soz_go"):
                ham_s = (_dosyadan_metin(s_up, ctx["pdf_oku"]) + "\n" + s_txt.strip()).strip()
                if len(ham_s) >= 25:
                    with st.spinner("Sözleşme maddeleri risk açısından inceleniyor..."):
                        st.session_state["son_sozlesme"] = sozlesme_risk_analiz(ham_s, s_tur, llm)
        sr = st.session_state.get("son_sozlesme")
        if isinstance(sr, dict):
            st.metric("🚨 Genel Risk Skoru (100 = Çok Riskli)", f"{sr.get('risk_skoru', 50)} / 100")
            st.info(sr.get("ozet", ""))
            for r_m in sr.get("yuksek_riskler", []):
                st.error(f"🔴 **{r_m.get('madde', '')}** — {r_m.get('neden', '')}\n\n💡 **Öneri:** {r_m.get('oneri', '')}")
            for s_m in sr.get("dikkat_edilecekler", []):
                st.warning(f"🟡 {s_m}")
            for g_m in sr.get("guvenli_noktalar", []):
                st.success(f"🟢 {g_m}")

    with t_fin:
        fc1, fc2 = st.columns(2)
        with fc1:
            with st.container(border=True):
                st.markdown("##### 🏦 Kredi & Taksit Hesaplayıcı")
                k_ana = st.number_input("Kredi Tutarı (TL)", min_value=1000.0, max_value=50000000.0, value=100000.0, step=5000.0, key="num_kr_ana")
                k_faiz = st.number_input("Aylık Faiz Oranı (%)", min_value=0.0, max_value=15.0, value=3.49, step=0.1, key="num_kr_faiz")
                k_vade = st.slider("Vade (Ay)", 3, 120, 12, key="sl_kr_vade")
                kr_s = kredi_taksit_hesapla(k_ana, k_faiz, k_vade)
                m1, m2 = st.columns(2)
                m1.metric("Aylık Taksit", f"{kr_s['aylik_taksit']:,.2f} TL".replace(",", "."))
                m2.metric("Toplam Geri Ödeme", f"{kr_s['toplam_odeme']:,.2f} TL".replace(",", "."))
                st.caption(f"Toplam Faiz Maliyeti: **{kr_s['toplam_faiz']:,.2f} TL**".replace(",", "."))
                with st.expander("📋 Ödeme Planı Tablosu"):
                    st.dataframe(pd.DataFrame(kr_s["tablo"]), use_container_width=True)
        with fc2:
            with st.container(border=True):
                st.markdown("##### 🧾 Fiş Okuyucu & Bütçe Analizi")
                f_up = st.file_uploader("Market / Harcama Fişi Fotoğrafı", type=["png", "jpg", "jpeg"], key="up_fis_img")
                f_txt = st.text_area("Veya aylık harcamalarını yaz:", height=110, placeholder="Kira 18000, Market 9500, Ulaşım 2000, Kahve/Dışarı 4500...", key="ta_butce_in")
                if st.button("💸 Bütçemi Analiz Et & Tasarruf Planı Çıkar", type="primary", use_container_width=True, key="btn_fis_go"):
                    b64s = [_img_to_b64(f_up.getvalue())] if f_up is not None else None
                    with st.spinner("Harcamalar analiz ediliyor..."):
                        st.session_state["son_butce"] = butce_ve_fis_analiz(f_txt, llm, gorsel_b64=b64s)
                if st.session_state.get("son_butce"):
                    st.markdown(st.session_state["son_butce"])

    with t_mul:
        with st.container(border=True):
            mc1, mc2, mc3 = st.columns([2.0, 1.2, 1.4])
            with mc1:
                m_poz = st.text_input("Başvurulan Pozisyon", value="Junior Yazılım Geliştirici", key="inp_mul_poz")
            with mc2:
                m_sev = st.selectbox("Seviye", ["Stajyer / Junior", "Mid-Level", "Senior / Lider"], key="sel_mul_sev")
            with mc3:
                st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                if st.button("🎤 Mülakatı Başlat", type="primary", use_container_width=True, key="btn_mul_start"):
                    with st.spinner("Pozisyona özel mülakat soruları hazırlanıyor..."):
                        st.session_state["mul_sorular"] = mulakat_sorusu_uret(m_poz, m_sev, llm)
                        st.session_state["mul_idx"] = 0
                        st.session_state["mul_sonuc"] = None
        m_list = st.session_state.get("mul_sorular") or []
        if m_list:
            mi = st.session_state.get("mul_idx", 0) % len(m_list)
            st.info(f"**Soru {mi + 1}/{len(m_list)}:** {m_list[mi]}")
            m_cev = st.text_area("Cevabını yaz:", height=100, key=f"ta_mul_ans_{mi}")
            mb1, mb2 = st.columns([2.2, 1.0])
            with mb1:
                if st.button("✅ Cevabımı Puanla", type="primary", use_container_width=True, key="btn_mul_eval") and m_cev.strip():
                    with st.spinner("İK değerlendiriyor..."):
                        st.session_state["mul_sonuc"] = mulakat_cevabi_degerlendir(m_poz, m_list[mi], m_cev, llm)
            with mb2:
                if st.button("Sonraki Soru ▶", use_container_width=True, key="btn_mul_next"):
                    st.session_state["mul_idx"] = (mi + 1) % len(m_list)
                    st.session_state["mul_sonuc"] = None
                    st.rerun()
            ms = st.session_state.get("mul_sonuc")
            if isinstance(ms, dict):
                st.metric("🎯 Cevap Puanın", f"{ms.get('puan_10', 0)} / 10")
                st.success(f"**✅ Güçlü Taraf:** {ms.get('guclu_taraf', '')}")
                st.warning(f"**🛠️ Geliştirilecek:** {ms.get('gelistirme', '')}")
                st.info(f"**🌟 İdeal STAR Cevabı:** {ms.get('ideal_cevap', '')}")

    with t_isp:
        with st.container(border=True):
            i_fik = st.text_area("Girişim / İş Fikrin:", height=95, placeholder="Örn: Üniversite kampüslerinde yapay zeka destekli ikinci el kitap & not pazaryeri...", key="ta_isp_fik")
            i_but = st.text_input("Başlangıç Bütçesi", placeholder="Örn: 50.000 TL / Sıfır sermaye", key="inp_isp_but")
            if st.button("🚀 Profesyonel İş Planı & SWOT Oluştur", type="primary", use_container_width=True, key="btn_isp_go") and i_fik.strip():
                with st.spinner("İş planı ve SWOT hazırlanıyor..."):
                    st.session_state["son_is_plani"] = is_plani_uret(i_fik, i_but, llm)
        if st.session_state.get("son_is_plani"):
            st.markdown(st.session_state["son_is_plani"])
            st.download_button("📄 İş Planını PDF İndir", data=ctx["pdf_yaz"]("Girişim İş Planı", st.session_state["son_is_plani"]), file_name="comolokko_is_plani.pdf", mime="application/pdf", use_container_width=True)

    with t_sos:
        with st.container(border=True):
            so_k = st.text_input("İçerik Konusu / Ürün:", placeholder="Örn: Yapay zeka ile günde 2 saat kazanmanın 5 yolu", key="inp_sos_konu")
            so_t = st.selectbox("Ton / Üslup", ["Enerjik & Viral", "Eğitici & Profesyonel", "Samimi & Mizahi", "Satış Odaklı"], key="sel_sos_ton")
            if st.button("📱 Tüm Platformlar İçin İçerik Üret", type="primary", use_container_width=True, key="btn_sos_go") and so_k.strip():
                with st.spinner("Reels, YouTube, Instagram Carousel ve X Flood hazırlanıyor..."):
                    st.session_state["son_sosyal"] = sosyal_medya_paketi_uret(so_k, so_t, llm)
        sp = st.session_state.get("son_sosyal")
        if isinstance(sp, dict):
            st.markdown("#### 🎬 Reels / TikTok (3 sn Kanca + Senaryo)")
            st.info(sp.get("reels_tiktok", ""))
            st.markdown("#### 📺 YouTube Video İskeleti")
            st.markdown(sp.get("youtube_senaryo", ""))
            st.markdown("#### 🖼️ Instagram Carousel Slaytları")
            for sl in sp.get("instagram_carousel", []):
                st.markdown(f"- {sl}")
            st.markdown("#### 🐦 X / Twitter Flood")
            for tw in sp.get("x_flood", []):
                st.code(tw, language=None)
            st.caption("🏷️ " + " ".join(sp.get("etiketler", [])))


# ==============================================================================
# 4. DEV ARAÇLAR: GİTHUB • WEB SEO DENETÇİSİ • SQL/REGEX/JSON/CRON • SES->TUTANAK
# ==============================================================================
def ekran_dev_araclar(ctx: dict):
    st.markdown(
        "<div class='comolokko-page-eyebrow'>DEV & WEB • 4 MODÜL</div>"
        "<h2 style=\"font-family:'Newsreader',serif;font-weight:400;font-size:2rem;margin:0 0 4px 0;\">🛠️ Geliştirici & Web İsviçre Çakısı</h2>"
        "<p style='color:#8e8c85;font-size:0.9rem;margin-bottom:14px;'>"
        "GitHub repo analizi, canlı 100 puanlık Web SEO denetçisi, SQL/Regex/JSON/Cron araçları ve ses kaydından toplantı tutanağı.</p>",
        unsafe_allow_html=True,
    )
    t_gh, t_seo, t_sw, t_ses = st.tabs([
        "🐙 GitHub Repo",
        "🌐 SEO Denetçi",
        "🔧 Regex • JSON • SQL",
        "📋 Toplantı Özeti",
    ])
    llm = ctx["bulut_chat"]

    with t_gh:
        with st.container(border=True):
            gh_u = st.text_input("Herkese Açık GitHub Repo Linki", placeholder="https://github.com/MGBraker/comolokko-ai", key="inp_gh_url")
            if st.button("🐙 Repoyu Analiz Et", type="primary", use_container_width=True, key="btn_gh_go") and gh_u.strip():
                with st.spinner("GitHub API'den dosya ağacı ve README çekilip analiz ediliyor..."):
                    st.session_state["son_gh"] = github_repo_analiz(gh_u, llm)
        gr = st.session_state.get("son_gh")
        if isinstance(gr, dict):
            if gr.get("hata"):
                st.error(gr["hata"])
            else:
                g1, g2, g3 = st.columns(3)
                g1.metric("⭐ Yıldız", gr.get("yildiz", 0))
                g2.metric("🍴 Fork", gr.get("fork", 0))
                g3.metric("💻 Ana Dil", gr.get("dil", "-"))
                st.markdown(gr.get("rapor", ""))

    with t_seo:
        with st.container(border=True):
            seo_u = st.text_input("Denetlenecek Web Sitesi URL", value="https://mgbraker.github.io/comolokko-ai/", key="inp_seo_url")
            if st.button("🌐 Canlı SEO Denetimi Yap (100 Puan)", type="primary", use_container_width=True, key="btn_seo_go") and seo_u.strip():
                with st.spinner("Site canlı taranıyor ve teknik SEO skoru hesaplanıyor..."):
                    st.session_state["son_seo"] = web_seo_denetle(seo_u, llm)
        sr = st.session_state.get("son_seo")
        if isinstance(sr, dict):
            if sr.get("hata"):
                st.error(sr["hata"])
            else:
                st.metric("🎯 Teknik SEO Skoru", f"{sr.get('puan', 0)} / 100", delta=f"HTTP {sr.get('http', 200)}")
                st.progress(min(100, max(0, int(sr.get("puan", 0)))) / 100.0)
                st.dataframe(pd.DataFrame(sr.get("kontroller", [])), use_container_width=True)
                if sr.get("ai_oneri"):
                    st.info(sr["ai_oneri"])

    with t_sw:
        sc1, sc2 = st.columns(2)
        with sc1:
            with st.container(border=True):
                st.markdown("##### 🔍 Canlı Regex Test")
                rx_p = st.text_input("Regex Deseni", value=r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", key="inp_rx_pat")
                rx_m = st.text_area("Test Metni", value="İletişim: eray@comolokko.ai ve destek@ornek.com", height=80, key="ta_rx_txt")
                r_res = regex_canli_test(rx_p, rx_m)
                if r_res["ok"]:
                    st.success(f"✅ {r_res['sayi']} eşleşme bulundu: `{r_res['eslesmeler']}`")
                else:
                    st.error(r_res["hata"])
            with st.container(border=True):
                st.markdown("##### ⏱️ Cron İfadesi Çözücü")
                cr_in = st.text_input("5 Alanlı Cron İfadesi", value="0 */6 * * *", key="inp_cron_in")
                st.info(f"📅 {cron_turkce_coz(cr_in)}")
        with sc2:
            with st.container(border=True):
                st.markdown("##### {} JSON Doğrulayıcı & Güzelleştirici")
                js_in = st.text_area("Ham JSON", value='{"uygulama":"Comolokko AI","surum":6,"aktif":true}', height=110, key="ta_json_in")
                jr = json_dogrula_ve_guzellestir(js_in)
                if jr["ok"]:
                    st.code(jr["guzel"], language="json")
                else:
                    st.error(f"❌ Geçersiz JSON: {jr['hata']}")
            with st.container(border=True):
                st.markdown("##### 🗄️ Doğal Türkçe → SQL / Regex Üretici")
                sq_in = st.text_input("Ne sorgusu istiyorsun?", placeholder="Örn: Son 30 günde 1000 TL üzeri harcayan ilk 10 müşteriyi getir", key="inp_sql_ai")
                if st.button("⚡ SQL Üret", type="primary", use_container_width=True, key="btn_sql_go") and sq_in.strip():
                    st.session_state["son_sql_out"] = str(llm([{"role": "system", "content": "Sadece temiz SQL sorgusu ve 1 cümle Türkçe açıklama ver."}, {"role": "user", "content": sq_in}], stream=False, max_tokens=500) or "")
                if st.session_state.get("son_sql_out"):
                    st.markdown(st.session_state["son_sql_out"])

    with t_ses:
        with st.container(border=True):
            st.caption("Toplantı veya ders ses kaydını yükle ya da mikrofondan kaydet — otomatik tutanak, kararlar ve yapılacakları çıkarıp tek tıkla ⏰ Görevlere aktar!")
            s_mic = st.audio_input("🎙️ Mikrofondan Kısa Toplantı/Ders Kaydet", key="aud_meet_rec")
            s_txt_m = st.text_area("Veya toplantı/ders konuşma metnini yapıştır:", height=100, key="ta_meet_txt")
            if st.button("📋 Tutanak & Aksiyon Listesi Çıkar", type="primary", use_container_width=True, key="btn_meet_go"):
                tr_m = s_txt_m.strip()
                if s_mic is not None:
                    tr_ses = ctx["stt_fn"](s_mic.getvalue(), dil_kodu="tr-TR")
                    tr_m = (tr_ses + "\n" + tr_m).strip()
                if len(tr_m) < 10:
                    st.warning("Ses kaydet veya toplantı metni yapıştır.")
                else:
                    with st.spinner("Tutanak ve görevler çıkarılıyor..."):
                        st.session_state["son_tutanak"] = toplanti_tutanagi_uret(tr_m, llm)
        tut = st.session_state.get("son_tutanak")
        if isinstance(tut, dict):
            st.markdown(f"#### 📌 {tut.get('baslik', 'Toplantı Tutanağı')}")
            st.info(tut.get("ozet", ""))
            for kr_m in tut.get("kararlar", []):
                st.markdown(f"- ✅ **Karar:** {kr_m}")
            aks = tut.get("aksiyonlar", [])
            if aks:
                st.markdown("##### 🎯 Aksiyon Maddeleri")
                for ak in aks:
                    st.markdown(f"- ⏰ **{ak.get('gorev', '')}** *(Sorumlu: {ak.get('sorumlu', '-')} • {ak.get('zaman', '-')})*")
                if st.button("⏰ Tüm Aksiyonları Hatırlatıcılara Ekle (+24 saat)", type="primary", use_container_width=True, key="btn_tut_to_rem"):
                    hedef_ts = int((ctx["tr_simdi"]() + timedelta(hours=24)).timestamp())
                    for ak in aks[:8]:
                        ctx["hatirlatici_ekle"](ctx["uid"], ctx["kok"], f"📋 {ak.get('gorev', '')}", hedef_ts, tekrar="tek")
                    st.success(f"✅ {len(aks[:8])} aksiyon maddesi **Keşfet → ⏰ Görevler** ekranına eklendi!")


# ==============================================================================
# 5. YAŞAM KOÇU & GÜNLÜK TRİVİA LİDERLİK TABLOSU
# ==============================================================================
def ekran_yasam_arena(ctx: dict):
    st.markdown(
        "<div class='comolokko-page-eyebrow'>YAŞAM KOÇU & ARENA • 5 MODÜL</div>"
        "<h2 style=\"font-family:'Newsreader',serif;font-weight:400;font-size:2rem;margin:0 0 4px 0;\">🏠 Yaşam Koçu & 🏆 Günlük Trivia</h2>"
        "<p style='color:#8e8c85;font-size:0.9rem;margin-bottom:14px;'>"
        "Dolap tarifi + canlı market fiyatı, seyahat planlayıcı, spor & kalori koçu, tahlil ön bilgilendirme ve canlı liderlik tablolu günlük bilgi yarışması!</p>",
        unsafe_allow_html=True,
    )
    t_trf, t_sey, t_spr, t_tah, t_trv = st.tabs([
        "🍳 Dolap Tarifi",
        "✈️ Seyahat",
        "🏋️ Spor & Kalori",
        "🩺 Tahlil",
        "🏆 Günlük Trivia",
    ])
    llm = ctx["bulut_chat"]

    with t_trf:
        with st.container(border=True):
            malz = st.text_input("Dolapta hangi malzemeler var?", placeholder="Örn: yumurta, tavuk göğsü, yoğurt, domates, makarna...", key="inp_dolap_m")
            hef_t = st.selectbox("Tercih", ["Pratik & Lezzetli", "Yüksek Protein / Fit", "Ekonomik Öğrenci", "Vejetaryen"], key="sel_dolap_h")
            if st.button("🍳 Tarif Üret & Eksik Market Fiyatlarını Hesapla", type="primary", use_container_width=True, key="btn_dolap_go") and malz.strip():
                with st.spinner("Tarif hazırlanıyor ve eksik malzeme market fiyatları taranıyor..."):
                    st.session_state["son_tarif"] = dolap_tarifi_uret(malz, hef_t, llm, fiyat_ara_fn=ctx["fiyat_ara"])
        tf = st.session_state.get("son_tarif")
        if isinstance(tf, dict):
            st.markdown(f"#### 🍽️ {tf.get('tarif_adi', 'Tarif')}")
            c1, c2, c3 = st.columns(3)
            c1.metric("⏱️ Süre", f"{tf.get('sure_dk', 20)} dk")
            c2.metric("🔥 Kalori", f"{tf.get('kalori_porsiyon', 0)} kcal")
            c3.metric("💪 Protein", f"{tf.get('protein_g', 0)} g")
            if tf.get("canli_eksik_fiyatlar"):
                st.info("🏷️ **Eksik Malzeme Canlı Market Fiyatları:** " + " • ".join(tf["canli_eksik_fiyatlar"]))
            for ad in tf.get("adimlar", []):
                st.markdown(f"- {ad}")

    with t_sey:
        with st.container(border=True):
            s1, s2, s3 = st.columns([2.0, 1.0, 1.5])
            with s1:
                sy_seh = st.text_input("Gidilecek Şehir / Bölge", placeholder="Örn: Kapadokya, İzmir, Roma...", key="inp_sey_seh")
            with s2:
                sy_gun = st.number_input("Gün", min_value=1, max_value=14, value=3, key="num_sey_gun")
            with s3:
                sy_but = st.selectbox("Bütçe", ["Ekonomik / Öğrenci", "Orta Seviye", "Konforlu / Lüks"], key="sel_sey_but")
            sy_ilg = st.text_input("İlgi Alanları", placeholder="Tarih, yerel yemek, doğa, fotoğraf...", key="inp_sey_ilg")
            if st.button("✈️ Gün Gün Seyahat Planı Oluştur", type="primary", use_container_width=True, key="btn_sey_go") and sy_seh.strip():
                with st.spinner("Rota ve bütçe tablosu hazırlanıyor..."):
                    st.session_state["son_seyahat"] = seyahat_plani_uret(sy_seh, int(sy_gun), sy_but, sy_ilg, llm)
        if st.session_state.get("son_seyahat"):
            st.markdown(st.session_state["son_seyahat"])

    with t_spr:
        with st.container(border=True):
            sp1, sp2, sp3, sp4 = st.columns(4)
            with sp1:
                s_cin = st.selectbox("Cinsiyet", ["Erkek", "Kadın"], key="sel_sp_cin")
            with sp2:
                s_yas = st.number_input("Yaş", 14, 85, 22, key="num_sp_yas")
            with sp3:
                s_boy = st.number_input("Boy (cm)", 130, 220, 178, key="num_sp_boy")
            with sp4:
                s_kil = st.number_input("Kilo (kg)", 35, 180, 74, key="num_sp_kil")
            sp5, sp6 = st.columns(2)
            with sp5:
                s_akt = st.selectbox("Aktivite", ["Hareketsiz", "Hafif Aktif (1-3 gün)", "Orta Aktif (3-5 gün)", "Çok Aktif (6-7 gün)"], index=1, key="sel_sp_akt")
            with sp6:
                s_hef = st.selectbox("Hedef", ["Kilo Ver / Yağ Yak", "Formu Koru", "Kas Kazan / Kilo Al"], key="sel_sp_hef")
            kal = spor_kalori_hesapla(s_cin, int(s_yas), float(s_boy), float(s_kil), s_akt, s_hef)
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("VKİ (BMI)", f"{kal['vki']} ({kal['durum']})")
            k2.metric("Günlük Hedef", f"{kal['hedef_kalori']} kcal")
            k3.metric("Protein / Yağ", f"{kal['protein_g']}g / {kal['yag_g']}g")
            k4.metric("Karbonhidrat", f"{kal['karb_g']} g")
            if st.button("🏋️ Kişisel Haftalık Antrenman & Beslenme Planı Üret", type="primary", use_container_width=True, key="btn_sp_plan"):
                with st.spinner("Antrenman ve beslenme programı hazırlanıyor..."):
                    st.session_state["son_spor_plan"] = str(llm([
                        {"role": "system", "content": "Sen sertifikalı spor ve beslenme koçusun. Net, uygulanabilir Türkçe haftalık antrenman + günlük örnek menü hazırla."},
                        {"role": "user", "content": f"Cinsiyet: {s_cin}, Yaş: {s_yas}, Boy: {s_boy}cm, Kilo: {s_kil}kg, Hedef: {s_hef}, Günlük Kalori: {kal['hedef_kalori']} kcal, Protein: {kal['protein_g']}g."},
                    ], stream=False, max_tokens=1800) or "")
        if st.session_state.get("son_spor_plan"):
            st.markdown(st.session_state["son_spor_plan"])

    with t_tah:
        st.warning("⚕️ **Önemli Uyarı:** Bu araç yalnızca sağlık okuryazarlığı ve ön bilgilendirme içindir; tıbbi teşhis veya tedavi yerine geçmez. Sonuçlarınızı mutlaka doktorunuzla değerlendirin.")
        with st.container(border=True):
            th_up = st.file_uploader("Tahlil Fotoğrafı veya PDF", type=["png", "jpg", "jpeg", "pdf"], key="up_tahlil")
            th_txt = st.text_area("Veya değerleri yaz:", height=100, placeholder="Örn: Ferritin: 11 ng/mL, B12: 185 pg/mL, D Vitamini: 14 ng/mL, TSH: 2.1...", key="ta_tahlil")
            if st.button("🩺 Sade Türkçe ile Açıkla & Doktora Sorular Üret", type="primary", use_container_width=True, key="btn_tahlil_go"):
                b64s = None
                met = th_txt.strip()
                if th_up is not None:
                    if th_up.name.lower().endswith(".pdf"):
                        met = ctx["pdf_oku"](th_up.getvalue()) + ("\n" + met if met else "")
                    else:
                        b64s = [_img_to_b64(th_up.getvalue())]
                if met or b64s:
                    with st.spinner("Tahlil değerleri özetleniyor..."):
                        st.session_state["son_tahlil"] = tahlil_on_bilgilendirme(met, llm, gorsel_b64=b64s)
        if st.session_state.get("son_tahlil"):
            st.markdown(st.session_state["son_tahlil"])

    with t_trv:
        tc1, tc2 = st.columns([2.2, 1.3])
        with tc1:
            with st.container(border=True):
                tk1, tk2, tk3 = st.columns([1.6, 1.2, 1.4])
                with tk1:
                    tr_kat = st.selectbox("Kategori", ["Genel Kültür", "Bilim & Teknoloji", "Tarih", "Yazılım & AI", "Spor & Sinema"], key="sel_trv_kat")
                with tk2:
                    tr_zor = st.selectbox("Zorluk", ["Kolay", "Orta", "Zor"], index=1, key="sel_trv_zor")
                with tk3:
                    st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                    if st.button("🎲 Yeni Yarışma Başlat", type="primary", use_container_width=True, key="btn_trv_start"):
                        with st.spinner("5 taze soru hazırlanıyor..."):
                            st.session_state["trv_sorular"] = trivia_sorulari_uret(tr_kat, tr_zor, llm)
                            st.session_state["trv_bitti"] = False
            tsor = st.session_state.get("trv_sorular") or []
            if tsor:
                with st.form("form_trivia_yarisma"):
                    t_sec = {}
                    for qi, q in enumerate(tsor):
                        st.markdown(f"**{qi + 1}. {q.get('soru', '')}**")
                        opts = q.get("secenekler", [])
                        t_sec[qi] = st.radio(f"S{qi}", options=list(range(len(opts))), format_func=lambda idx_o, o=opts: o[idx_o], index=None, label_visibility="collapsed", key=f"trv_q_{qi}")
                    if st.form_submit_button("🏆 Cevapları Gönder & Puan Topla", type="primary", use_container_width=True):
                        dog = sum(1 for qi, q in enumerate(tsor) if t_sec.get(qi) == int(q.get("dogru_index", 0)))
                        puan_k = dog * (20 if tr_zor == "Kolay" else (30 if tr_zor == "Orta" else 50))
                        trivia_puan_kaydet(ctx["uid"], ctx["kullanici_ad"], puan_k)
                        st.session_state["trv_bitti"] = True
                        st.session_state["trv_son_ozet"] = (dog, len(tsor), puan_k, t_sec)
                if st.session_state.get("trv_bitti") and st.session_state.get("trv_son_ozet"):
                    dog, top, pk, t_sec = st.session_state["trv_son_ozet"]
                    st.success(f"🎉 **{dog}/{top} Doğru — +{pk} Puan Liderlik Tablosuna Eklendi!**")
                    for qi, q in enumerate(tsor):
                        di = int(q.get("dogru_index", 0))
                        opts = q.get("secenekler", [])
                        dm = opts[di] if 0 <= di < len(opts) else ""
                        if t_sec.get(qi) == di:
                            st.markdown(f"✅ **Soru {qi+1}:** {dm} — _{q.get('bilgi', '')}_")
                        else:
                            st.error(f"❌ **Soru {qi+1}:** Doğrusu **{dm}** — _{q.get('bilgi', '')}_")
        with tc2:
            with st.container(border=True):
                st.markdown("#### 🏆 Canlı Liderlik Tablosu")
                lid = trivia_liderlik_yukle()
                if not lid:
                    st.caption("İlk puanı sen topla ve liderlik koltuğuna otur!")
                else:
                    for rank, row in enumerate(lid[:10], 1):
                        mad = "🥇" if rank == 1 else ("🥈" if rank == 2 else ("🥉" if rank == 3 else f"#{rank}"))
                        st.markdown(f"{mad} **{html.escape(str(row.get('ad', '')))}** — `{row.get('puan', 0)} puan`")
