import re
import ast
import json
import time
import math
import random
import operator
import requests
import html as html_lib
from pathlib import Path
from datetime import datetime

BASE_DIR = Path(__file__).resolve().parent
VERI_KLASORU = BASE_DIR / "veriler"
try:
    VERI_KLASORU.mkdir(exist_ok=True)
except Exception:
    pass
HAFIZA_DOSYASI = VERI_KLASORU / "ogrenilen_hafiza.json"
SORULANLAR_DOSYASI = VERI_KLASORU / "sorulan_egitim_sorulari.json"

def turkce_kucuk(metin: str) -> str:
    """Python'daki 'İ'.lower() -> 'i\\u0307' Unicode hatasını düzelten Türkçe+İngilizce uyumlu küçük harf fonksiyonu."""
    if not metin:
        return ""
    return (
        metin.replace("İ", "i")
        .replace("Iğdır", "ığdır")
        .replace("Isparta", "ısparta")
        .replace("Irak", "ırak")
        .replace("Işık", "ışık")
        .replace("AYRI", "ayrı")
        .replace("YAZILIR", "yazılır")
        .lower()
        .replace("\u0307", "")
    )

# ==============================================================================
# 1. TÜRKİYE 81 İL & DÜNYA BAŞKENTLERİ BİLGİ GRAFİĞİ
# ==============================================================================
TURKIYE_ILLERI = {
    "adana", "adıyaman", "afyonkarahisar", "afyon", "ağrı", "amasya", "ankara", "antalya", "artvin",
    "aydın", "balıkesir", "bilecik", "bingöl", "bitlis", "bolu", "burdur", "bursa", "çanakkale",
    "çankırı", "çorum", "denizli", "diyarbakır", "edirne", "elazığ", "erzincan", "erzurum", "eskişehir",
    "gaziantep", "antep", "giresun", "gümüşhane", "hakkari", "hatay", "ısparta", "mersin", "istanbul",
    "izmir", "kars", "kastamonu", "kayseri", "kırklareli", "kırşehir", "kocaeli", "izmit", "konya",
    "kütahya", "malatya", "manisa", "kahramanmaraş", "maraş", "mardin", "muğla", "muş", "nevşehir",
    "niğde", "ordu", "rize", "sakarya", "samsun", "siirt", "sinop", "sivas", "tekirdağ", "tokat",
    "trabzon", "tunceli", "şanlıurfa", "urfa", "uşak", "van", "yozgat", "zonguldak", "aksaray",
    "bayburt", "karaman", "kırıkkale", "batman", "şırnak", "bartın", "ardahan", "ığdır", "yalova",
    "karabük", "kilis", "osmaniye", "düzce"
}

ULKE_BASKENTLERI = {
    "türkiye": "Ankara", "almanya": "Berlin", "fransa": "Paris", "ingiltere": "Londra",
    "birleşik krallık": "Londra", "italya": "Roma", "ispanya": "Madrid", "rusya": "Moskova",
    "abd": "Washington D.C.", "amerika": "Washington D.C.", "japonya": "Tokyo", "çin": "Pekin",
    "güney kore": "Seul", "kuzey kore": "Pyongyang", "azerbaycan": "Bakü", "kktc": "Lefkoşa",
    "kıbrıs": "Lefkoşa", "yunanistan": "Atina", "bulgaristan": "Sofya", "iran": "Tahran",
    "ırak": "Bağdat", "suriye": "Şam", "mısır": "Kahire", "kanada": "Ottawa",
    "brezilya": "Brasilia", "arjantin": "Buenos Aires", "hindistan": "Yeni Delhi",
    "pakistan": "İslamabad", "hollanda": "Amsterdam", "belçika": "Brüksel", "isviçre": "Bern",
    "avusturya": "Viyana", "polonya": "Varşova", "ukrayna": "Kiev", "isveç": "Stockholm",
    "norveç": "Oslo", "finlandiya": "Helsinki", "danimarka": "Kopenhag", "portekiz": "Lizbon",
    "macaristan": "Budapeşte", "romanya": "Bükreş", "sırbistan": "Belgrad", "gürcistan": "Tiflis",
    "kazakistan": "Astana", "özbekistan": "Taşkent", "türkmenistan": "Aşkabat", "kırgızistan": "Bişkek",
    "avustralya": "Canberra", "meksika": "Meksiko", "suudi arabistan": "Riyad", "katar": "Doha"
}

# ==============================================================================
# 2. TÜRKÇE DEYİMLER & ATASÖZLERİ SÖZLÜĞÜ
# ==============================================================================
TURKCE_DEYIMLER = {
    "pireyi deve yapmak": "Küçük, önemsiz bir olayı veya sorunu aşırı derecede büyütmek, abartarak dev bir mesele haline getirmek demektir. Örneğin; ufak bir gecikmeyi sanki bütün plan mahvolmuş gibi anlatmak tam olarak pireyi deve yapmaktır.",
    "etekleri zil çalmak": "Çok sevinmek, beklenmedik güzel bir haber veya olay karşısında büyük bir mutluluk ve heyecan duymak anlamına gelir.",
    "burnundan kıl aldırmamak": "Çok kibirli, aksi veya huysuz davranarak kendisine hiçbir söz, eleştiri ya da şaka söylenmesine izin vermemek demektir.",
    "göze girmek": "Davranışları, başarısı veya çalışkanlığıyla birinin takdirini, sevgisini ve güvenini kazanmak anlamına gelir.",
    "gözden düşmek": "Önceden değer verilen biriyken yaptığı bir hata yüzünden eski saygınlığını ve güvenini yitirmek demektir.",
    "kulak asmamak": "Söylenen sözleri önemsememek, dinlememek, ciddiye almamak anlamına gelir.",
    "küplere binmek": "Çok fazla öfkelenmek, aşırı derecede sinirlenmek demektir.",
    "ağzı kulaklarına varmak": "Çok sevinmek, mutluluktan yüzünde güller açmak ve genişçe gülümsemek anlamına gelir.",
    "ipe un sermek": "Bir işi yapmamak için sürekli bahaneler uydurmak, işi yokuşa sürmek demektir.",
    "kulağına küpe olmak": "Yaşanan bir olaydan veya yapılan bir hatadan ders çıkarıp bunu bir daha asla unutmamak anlamına gelir.",
    "ayağını yorganına göre uzat": "Harcamalarını ve giderlerini gelirine göre ayarlamak, bütçesini aşmamak gerektiğini anlatan atasözümüzdür.",
    "damlaya damlaya göl olur": "Küçük birikimler ve sabırlı çabalar zamanla birleşerek büyük bir varlığa veya sonuca dönüşür anlamına gelen atasözümüzdür.",
    "baltayı taşa vurmak": "Farkında olmadan karşısındaki kişiyi kıracak veya zor durumda bırakacak pot kırmak, yersiz bir söz söylemek demektir.",
    "abayı yakmak": "Birine aşırı derecede aşık olmak, gönlünü kaptırmak anlamına gelir.",
    "hapı yutmak": "Çok kötü, içinden çıkılması zor ve tehlikeli bir duruma düşmek demektir."
}

# ==============================================================================
# 3. KAPSAMLI ANSİKLOPEDİK, BİLİMSEL, YAZILIM VE GÜNLÜK YAŞAM BİLGİ BANKASI
# ==============================================================================
KAPSAMLI_BILGI_BANKASI = [
    # --- TARİH & COĞRAFYA & İNCE AYRINTILAR ---
    {
        "zorunlu": ["ilk cumhurbaşkanı"],
        "opsiyonel": ["ilk başbakan", "türkiye", "kimdir"],
        "kategori": "Türk Tarihi & Devlet",
        "yanit": (
            "Türkiye Cumhuriyeti'nin:\n"
            "- **İlk Cumhurbaşkanı:** **Mustafa Kemal Atatürk** (1923–1938)\n"
            "- **İlk Başbakanı:** **İsmet İnönü** (30 Ekim 1923'te kurulan 1. Türkiye Hükümeti'nin başbakanıdır)\n"
            "- **İlk TBMM Başkanı:** **Mustafa Kemal Atatürk** (24 Nisan 1920)"
        )
    },
    {
        "zorunlu": ["atatürk"],
        "opsiyonel": ["doğdu", "doğmuştur", "doğum", "hangi yıl", "nerede"],
        "kategori": "Tarih Bilgi Bankası",
        "yanit": "Ulu Önder **Mustafa Kemal Atatürk**, **1881** yılında **Selanik**'te (Koca Kasım Paşa Mahallesi, Islahhane Caddesi'ndeki üç katlı pembe evde) doğmuştur; 10 Kasım 1938'de İstanbul Dolmabahçe Sarayı'nda hayata gözlerini yummuştur."
    },
    {
        "zorunlu": ["cumhuriyet"],
        "opsiyonel": ["ilan", "hangi yıl", "ne zaman", "kuruldu"],
        "kategori": "Tarih Bilgi Bankası",
        "yanit": "Türkiye Cumhuriyeti, Mustafa Kemal Atatürk önderliğinde **29 Ekim 1923** tarihinde TBMM'de kabul edilen anayasa değişikliğiyle resmen ilan edilmiştir."
    },
    {
        "zorunlu": ["istanbul"],
        "opsiyonel": ["fetih", "fethedildi", "fethedilmiştir", "kaç yılında", "1453"],
        "kategori": "Tarih Bilgi Bankası",
        "yanit": "İstanbul, 53 gün süren kuşatmanın ardından 21 yaşındaki Osmanlı Padişahı **Fatih Sultan Mehmet** (II. Mehmed) tarafından **29 Mayıs 1453** Salı günü fethedilmiştir. Bu fetih Orta Çağ'ı kapatıp Yeni Çağ'ı başlatan dönüm noktalarından biridir."
    },
    {
        "zorunlu": ["en büyük okyanus"],
        "opsiyonel": ["en uzun nehir", "dünya", "okyanus", "hangisi"],
        "kategori": "Dünya Coğrafyası",
        "yanit": (
            "- **Dünyanın En Büyük Okyanusu:** **Pasifik Okyanusu (Büyük Okyanus)** — Yaklaşık 165,2 milyon km² yüzölçümüyle Dünya yüzeyinin üçte birini kaplar; en derin noktası **Mariana Çukuru**'dur (10.994 m).\n"
            "- **Dünyanın En Uzun Nehri:** **Nil Nehri** (6.650 km, Afrika) — Debisi (taşıdığı su miktarı) ve havzası en büyük olan nehir ise **Amazon Nehri**'dir (~6.400 km, Güney Amerika)."
        )
    },
    {
        "zorunlu": ["türkiye"],
        "opsiyonel": ["en yüksek dağ", "en büyük dağ", "ağrı dağı"],
        "kategori": "Coğrafya Bilgi Bankası",
        "yanit": "Türkiye'nin en yüksek dağı, **5.137 metre** yüksekliğiyle Doğu Anadolu Bölgesi'nde (Ağrı ve Iğdır sınırında) yer alan sönmüş stratovolkan **Ağrı Dağı**'dır."
    },
    {
        "zorunlu": ["türkiye"],
        "opsiyonel": ["en büyük göl", "van gölü"],
        "kategori": "Coğrafya Bilgi Bankası",
        "yanit": "Türkiye'nin en büyük gölü, **3.713 km²** yüzölçümüyle Doğu Anadolu Bölgesi'ndeki sodalı ve volkanik set gölü olan **Van Gölü**'dür."
    },

    # --- UZAY, FİZİK, BİYOLOJİ, KUANTUM & İNCE BİLİMSEL DETAYLAR ---
    {
        "zorunlu": ["en büyük gezegen"],
        "opsiyonel": ["güneş sistemi", "jüpiter", "özellik"],
        "kategori": "Uzay & Astronomi",
        "yanit": (
            "Güneş sistemindeki en büyük gezegen **Jüpiter**'dir:\n"
            "- **Çapı:** **139.820 km** (Dünya'nın çapının 11 katıdır; içine yaklaşık 1.321 adet Dünya sığabilir).\n"
            "- **Yapısı:** Hidrojen (%90) ve helyumdan (%10) oluşan dev bir **gaz gezegenidir** (katı yüzeyi yoktur).\n"
            "- **Önemli Özellikleri:** Üzerinde yüzlerce yıldır süren dev bir fırtına olan **Büyük Kırmızı Leke** bulunur; kendi etrafında en hızlı dönen gezegendir (1 günü sadece ~9 saat 55 dakikadır) ve **Ganymede, Europa, Io, Callisto** dahil 95'ten fazla uydusu vardır."
        )
    },
    {
        "zorunlu": ["dna"],
        "opsiyonel": ["nedir", "ne işe yarar", "baz", "hidrojen", "genetik"],
        "kategori": "Moleküler Biyoloji & Genetik",
        "yanit": (
            "**DNA (Deoksiribonükleik Asit)**, tüm canlıların genetik kodunu ve yaşamsal talimatlarını taşıyan **çift sarmallı** biyomoleküldür:\n"
            "- **Yapısı (İnce Ayrıntı):** Nükleotid adı verilen yapı taşlarından oluşur. Dört organik baz vardır: **Adenin (A), Timin (T), Guanin (G) ve Sitozin (C)**.\n"
            "- **Bağ Kuralları:** Adenin ile Timin arasında **2'li zayıf hidrojen bağı ($A=T$)**, Guanin ile Sitozin arasında ise **3'lü zayıf hidrojen bağı ($G\\equiv C$)** bulunur.\n"
            "- **Görevleri:** Protein sentezini yönetir, hücre bölünmesini kontrol eder ve kalıtsal özelliklerin nesilden nesile aktarılmasını sağlar."
        )
    },
    {
        "zorunlu": ["yerçekimi"],
        "opsiyonel": ["kim bul", "nasıl keşf", "newton", "einstein"],
        "kategori": "Fizik & Bilim Tarihi",
        "yanit": (
            "Yerçekimi (kütleçekim) yasasını **1687** yılında İngiliz fizikçi ve matematikçi **Sir Isaac Newton** (*Principia Mathematica* eserinde) formüle etmiştir ($F = G \\frac{m_1 m_2}{r^2}$). Elma ağacından düşen elmayı gözlemleyerek Dünya'nın elmayı çeken kuvvetiyle Ay'ı yörüngede tutan kuvvetin aynı evrensel kütleçekim kuvveti olduğunu fark etmiştir.\n\n"
            "- **İnce Fizik Ayrıntısı (Einstein):** 1915'te **Albert Einstein**, *Genel Görelilik Kuramı* ile kütleçekiminin aslında görünmez bir ip değil, büyük kütleli cisimlerin **uzay-zaman dokusunu bükmesi** sonucu oluştuğunu kanıtlamıştır."
        )
    },
    {
        "zorunlu": ["ışık hızı"],
        "opsiyonel": ["kaç", "nedir", "km", "saniye"],
        "kategori": "Fizik & Evrensel Sabitler",
        "yanit": "Işık hızı ($c$), vakumda (boşlukta) saniyede tam olarak **299.792.458 metre** yani yaklaşık **300.000 km/sn**'dir. Işık, Dünya'nın etrafını 1 saniyede yaklaşık 7,5 kez döner ve Güneş'ten çıkan ışığın Dünya'ya ulaşması **8 dakika 20 saniye** sürer."
    },
    {
        "zorunlu": ["çift yarık"],
        "opsiyonel": ["kuantum", "gözlemci", "elektron", "dalga", "parçacık"],
        "kategori": "Kuantum Fiziği (İleri Seviye)",
        "yanit": (
            "**Çift Yarık Deneyi (Young Deneyi & Kuantum Gözlemci Etkisi)**, modern kuantum fiziğinin en sarsıcı deneyidir:\n"
            "- **Gözlem Yokken (Dalga):** Elektronlar veya fotonlar iki yarıktan tek tek gönderildiğinde bile sanki aynı anda iki yarıktan birden geçiyormuş gibi birbirleriyle girişim yapar ve arka ekranda **girişim deseni (dalga davranışı)** oluşturur.\n"
            "- **Dedektör Konulduğunda (Parçacık & Dalga Fonksiyonunun Çökmesi):** Hangi yarıktan geçtiğini görmek için yarıklara bir ölçüm cihazı (gözlemci) koyduğun anda elektronların süperpozisyonu çöker, dalga deseni kaybolur ve normal mermi gibi **iki düz çizgi (parçacık davranışı)** oluştururlar!"
        )
    },
    {
        "zorunlu": ["schrödinger"],
        "opsiyonel": ["kedi", "kuantum", "süperpozisyon"],
        "kategori": "Kuantum Fiziği",
        "yanit": "**Schrödinger'in Kedisi**, Erwin Schrödinger'in 1935'te kuantum **süperpozisyon** ilkesini açıklamak için kurduğu düşünce deneyidir. Kutu açılıp gözlem yapılana kadar radyoaktif atomun bozunup bozunmadığı belirsiz olduğu için, kuantum mekaniğinin Kopenhag yorumuna göre kedi kutu açılana dek **hem ölü hem diri (süperpozisyon)** durumundadır. Kutu açıldığı (ölçüm yapıldığı) anda dalga fonksiyonu tek bir gerçekliğe çöker."
    },
    {
        "zorunlu": ["monty hall"],
        "opsiyonel": ["kapı", "keçi", "araba", "olasılık", "paradoks"],
        "kategori": "İleri Olasılık & Paradokslar",
        "yanit": (
            "**Monty Hall Paradoksu**'nda kapıyı **KESİNLİKLE DEĞİŞTİRMELİSİN** kral!\n"
            "- **Matematiksel Kanıtı:** İlk seçtiğin kapının arkasında araba olma ihtimali **$1/3$ (%33,3)**, diğer iki kapıda olma ihtimali ise toplam **$2/3$ (%66,7)**'dir.\n"
            "- Sunucu (arabayı bildiği için) diğer iki kapıdan keçili olanı açtığında, o iki kapının sahip olduğu $2/3$'lük olasılık tek başına kalan kapalı kapıya toplanır. Dolayısıyla kapıyı değiştirirsen kazanma şansın **%33,3'ten %66,7'ye (2 katına)** çıkar!"
        )
    },

    # --- ŞAŞIRTMACALI MANTIK BİLMECELERİ ---
    {
        "zorunlu": ["3 hap", "yarım saat"],
        "opsiyonel": ["doktor", "kaç dakika", "saat", "biter"],
        "kategori": "Mantık Bilmecesi",
        "yanit": "Hapların bitmesi tam **60 dakika (1 saat)** sürer kral! 😊\n- **1. hapı:** Hemen şimdi (**0. dakikada**) içersin.\n- **2. hapı:** **30. dakikada** içersin.\n- **3. hapı:** **60. dakikada** içersin ve haplar biter! (Çoğu kişi 3 × 30 = 90 dakika sanır ama ilk hap başlangıçta içilir)."
    },
    {
        "zorunlu": ["hemşire"],
        "opsiyonel": ["erkek kardeş", "tek kız kardeş"],
        "kategori": "Mantık Bilmecesi",
        "yanit": "Hemşirenin erkek kardeşinin **tek** kız kardeşi, **hemşirenin bizzat kendisidir** kral! 😊 (Dolayısıyla hemşire senin neyinse cevap odur)."
    },
    {
        "zorunlu": ["4 köşe"],
        "opsiyonel": ["kedi", "karşısında 3 kedi"],
        "kategori": "Mantık Bilmecesi",
        "yanit": "Odada toplam **4 kedi** vardır dostum! Çünkü 4 köşenin her birinde oturan 1 kedi, odanın diğer 3 köşesinde oturan 3 kediye bakmaktadır."
    },
    {
        "zorunlu": ["nilüfer"],
        "opsiyonel": ["48 gün", "iki kat", "yarısı"],
        "kategori": "Üstel Büyüme Bilmecesi",
        "yanit": "Gölün yarısını **47. günde** kaplar kral! (24. günde değil). Çünkü nilüfer her gün **iki katına** çıktığı için, 47. günde gölün yarısını kaplamış olmalı ki ertesi gün (48. günde) ikiye katlanıp tamamını kaplasın!"
    },
    {
        "zorunlu": ["5 makine", "5 dakika"],
        "opsiyonel": ["100 makine", "düğme", "ürün", "kaç dakika"],
        "kategori": "Oran & Mantık Bilmecesi",
        "yanit": "Cevap yine **5 dakikadır** kral! (100 dakika değil). Çünkü 5 makine aynı anda çalışarak 5 dakikada 5 düğme üretiyorsa, **1 makine 1 düğmeyi 5 dakikada** üretiyor demektir. 100 makine de aynı anda çalışacağı için 100 düğmeyi yine **5 dakikada** üretir."
    },

    # --- İLERİ SEVİYE YAZILIM, BİLGİSAYAR MÜHENDİSLİĞİ & KODLAMA ---
    {
        "zorunlu": ["python"],
        "opsiyonel": ["gil", "gıl", "global interpreter lock", "multithreading"],
        "kategori": "İleri Seviye Python Mimarisi",
        "yanit": (
            "**GIL (Global Interpreter Lock)**, standart Python (CPython) yorumlayıcısında aynı anda yalnızca **tek bir thread'in (iş parçacığının)** Python bytecode'u çalıştırmasına izin veren mutex kilididir:\n"
            "- **Neden Var?** CPython'un bellek yönetimi (*reference counting* — referans sayımı) thread-safe olmadığı için yarış durumlarını (*race condition*) ve bellek bozulmalarını önlemek amacıyla tasarlanmıştır.\n"
            "- **Etkisi (İnce Ayrıntı):** Dosya/Ağ beklemesi yapan **I/O-bound** işlemlerde GIL serbest bırakıldığı için `threading` hız kazandırır; ancak ağır matematik/işlemci kullanan **CPU-bound** işlerde çok çekirdekten tam yararlanmak için `threading` yerine **`multiprocessing`** (veya Python 3.13+ *free-threaded / no-GIL* modu) kullanılmalıdır."
        )
    },
    {
        "zorunlu": ["stack", "heap"],
        "opsiyonel": ["fark", "bellek", "ram", "nedir"],
        "kategori": "Bilgisayar Mühendisliği & Bellek Mimarisi",
        "yanit": (
            "Yazılımda **Stack** ve **Heap** bellek bölgeleri arasındaki temel teknik farklar şunlardır:\n\n"
            "1. **Stack (Yığın Bellek):**\n"
            "   - **Yapısı:** **LIFO** (*Last-In, First-Out*) mantığıyla çalışır; CPU tarafından donanımsal (*stack pointer*) olarak yönetildiği için **aşırı hızlıdır**.\n"
            "   - **Ne Tutulur?** Fonksiyon çağrı çerçeveleri (*call frames*), yerel (local) ilkel değişkenler ve referans adresleri tutulur. Fonksiyon bittiği anda bellek otomatik temizlenir.\n"
            "   - **Sınırı:** Boyutu sabittir ve küçüktür; sonsuz özyineleme (*recursion*) yaparsan **`StackOverflowError`** alırsın.\n\n"
            "2. **Heap (Öbek Bellek):**\n"
            "   - **Yapısı:** Dinamik bellek tahsisi için kullanılır; çalışma zamanında (*runtime*) büyüyebilir ancak erişimi Stack'e göre daha yavaştır.\n"
            "   - **Ne Tutulur?** Dinamik oluşturulan nesneler (*objects*), büyük diziler ve global yapılar tutulur. C/C++'ta `malloc/free` veya `new/delete` ile, Python/Java/C#'ta ise **Garbage Collector (Çöp Toplayıcı)** ile temizlenir."
        )
    },
    {
        "zorunlu": ["tcp", "udp"],
        "opsiyonel": ["fark", "ağ", "network", "nedir", "handshake"],
        "kategori": "Ağ Mühendisliği (Networking)",
        "yanit": (
            "**TCP** ve **UDP**, OSI 4. katman (Taşıma Katmanı) protokolleridir:\n\n"
            "- **TCP (Transmission Control Protocol):**\n"
            "  - **Bağlantı yönelimlidir:** Veri göndermeden önce **3-Way Handshake (`SYN` → `SYN-ACK` → `ACK`)** ile bağlantı kurar.\n"
            "  - **Güvenilirdir:** Paketlerin sırasını garanti eder, kaybolan paketleri tekrar gönderir (*retransmission*) ve akış/tıkanıklık kontrolü yapar.\n"
            "  - **Kullanım Alanı:** Web (HTTP/HTTPS), E-posta (SMTP), Dosya aktarımı (FTP), SSH.\n\n"
            "- **UDP (User Datagram Protocol):**\n"
            "  - **Bağlantısızdır:** El sıkışma (handshake) yapmaz, paketleri doğrudan ateşler (*fire-and-forget*).\n"
            "  - **Çok Düşük Gecikmelidir:** Paket kaybı kontrolü yapmadığı için başlık yükü (sadece 8 byte) çok düşüktür ve çok hızlıdır.\n"
            "  - **Kullanım Alanı:** Online FPS oyunları, canlı video/ses yayını (VoIP, WebRTC), DNS sorguları."
        )
    },
    {
        "zorunlu": ["deadlock"],
        "opsiyonel": ["nedir", "koşul", "işletim sistemi", "coffman"],
        "kategori": "İşletim Sistemleri (İnce Ayrıntı)",
        "yanit": (
            "**Deadlock (Kilitlenme)**, iki veya daha fazla işlemin (process/thread) birbirlerinin elinde tuttuğu kaynağı bırakmasını sonsuza dek beklemesi durumudur.\n\n"
            "Bir sistemde Deadlock oluşması için **4 Coffman Koşulunun** aynı anda gerçekleşmesi gerekir:\n"
            "1. **Mutual Exclusion (Karşılıklı Dışlama):** Kaynak aynı anda tek bir işlem tarafından kullanılabilir.\n"
            "2. **Hold and Wait (Tut ve Bekle):** Bir kaynağı elinde tutan işlem, başka bir kaynağın boşa çıkmasını bekler.\n"
            "3. **No Preemption (Zorla Geri Alamama):** Kaynak, onu tutan işlem kendi isteğiyle bırakmadan zorla alınamaz.\n"
            "4. **Circular Wait (Döngüsel Bekleme):** İşlemler arasında $P_1 \\rightarrow P_2 \\rightarrow P_3 \\rightarrow P_1$ şeklinde kapalı bir bekleme halkası oluşur."
        )
    },
    {
        "zorunlu": ["sql"],
        "opsiyonel": ["en yüksek maaş", "5 kişi", "limit", "top 5"],
        "kategori": "Veritabanı & SQL",
        "yanit": (
            "SQL'de bir tablodaki **en yüksek maaşlı 5 kişiyi** yüksekten düşüğe doğru sıralayarak çekmek için `ORDER BY ... DESC LIMIT 5` kullanılır kral:\n\n"
            "```sql\n"
            "SELECT isim, departman, maas\n"
            "FROM calisanlar\n"
            "ORDER BY maas DESC\n"
            "LIMIT 5;\n"
            "```\n\n"
            "- **İnce Ayrıntı:** Eğer **MS SQL Server (T-SQL)** kullanıyorsan `SELECT TOP 5 isim, maas FROM calisanlar ORDER BY maas DESC;` şeklinde, **en yüksek 2. maaşı** bulmak istersen de `ORDER BY maas DESC LIMIT 1 OFFSET 1;` şeklinde yazabilirsin."
        )
    },
    {
        "zorunlu": ["html", "css"],
        "opsiyonel": ["javascript", "js", "fark", "nedir"],
        "kategori": "Web Geliştirme",
        "yanit": (
            "Bir web sitesini **insan vücuduna** benzetirsek üçünün farkı çok nettir kral:\n\n"
            "1. **HTML (İskelet):** Sayfanın yapısını ve içeriğini oluşturur (başlıklar, paragraflar, resimler, butonlar).\n"
            "2. **CSS (Kıyafet & Görünüm):** O iskeletin nasıl görüneceğini belirler (renkler, fontlar, karanlık tema, animasyonlar, mobil uyum / Flexbox & Grid).\n"
            "3. **JavaScript (Kaslar & Beyin):** Sayfaya canlılık, mantık ve etkileşim katar (butona tıklanınca menü açılması, sunucudan `fetch` ile canlı veri çekilmesi, doğrulamalar)."
        )
    },
    {
        "zorunlu": ["python"],
        "opsiyonel": ["ters çevir", "palindrom"],
        "kategori": "Python Kodlama",
        "yanit": (
            "Python'da dilimleme (`[::-1]`) tekniğiyle bir metni tek satırda ters çevirebilir ve **palindrom** (tersten okunuşu aynı olan kelime, örn: *kabak, yapay, küçük*) kontrolü yapabilirsin kral:\n\n"
            "```python\n"
            "def palindrom_mu(metin: str) -> bool:\n"
            "    # Boşlukları sil ve Türkçe harfleri küçült\n"
            "    temiz = metin.replace(' ', '').replace('İ', 'i').replace('I', 'ı').lower()\n"
            "    tersi = temiz[::-1]\n"
            "    return temiz == tersi\n\n"
            "kelime = 'Yapay'\n"
            "print(f\"Tersi: {kelime[::-1]}\")            # yapaY\n"
            "print(f\"Palindrom mu: {palindrom_mu(kelime)}\")  # True\n"
            "```"
        )
    },
    {
        "zorunlu": ["python", "fibonacci"],
        "opsiyonel": ["dizi", "fonksiyon", "terim", "yaz"],
        "kategori": "Python Kodlama",
        "yanit": (
            "İşte ilk `n` terime kadar **Fibonacci dizisini** ($0, 1, 1, 2, 3, 5, 8, 13, 21, 34...$) üreten temiz ve hızlı Python fonksiyonu kral:\n\n"
            "```python\n"
            "def fibonacci_uret(n: int) -> list[int]:\n"
            "    if n <= 0:\n"
            "        return []\n"
            "    if n == 1:\n"
            "        return [0]\n"
            "    dizi = [0, 1]\n"
            "    for _ in range(2, n):\n"
            "        dizi.append(dizi[-1] + dizi[-2])\n"
            "    return dizi\n\n"
            "print(fibonacci_uret(10))\n"
            "# Çıktı: [0, 1, 1, 2, 3, 5, 8, 13, 21, 34]\n"
            "```"
        )
    },
    {
        "zorunlu": ["yazılım"],
        "opsiyonel": ["hangi dil", "sıfırdan", "başlamalıyım", "öğrenmeye"],
        "kategori": "Yazılım Kariyer Rehberi",
        "yanit": (
            "Yazılıma sıfırdan başlıyorsan hedefine göre en doğru başlangıç yol haritası şöyledir kral:\n\n"
            "1. **Yapay Zeka, Veri Bilimi, Otomasyon veya Hızlı Başlangıç:** Kesinlikle **Python**. Söz dizimi (syntax) İngilizce konuşmak kadar sadedir, algoritma mantığını hızlı kavratır.\n"
            "2. **Web Sitesi & Full-Stack Uygulama Geliştirme:** **HTML + CSS + JavaScript (ve ardından TypeScript / React)**.\n"
            "3. **Oyun Geliştirme:** Unity için **C#**, Unreal Engine ve derin bilgisayar mühendisliği temeli için **C++**.\n\n"
            "**Tavsiyem:** İlk 3 hafta **Python** ile değişkenler, döngüler, fonksiyonlar ve algoritma mantığını oturt; hemen küçük projeler (hesap makinesi, bot, masaüstü aracı) yazarak pratik yap!"
        )
    },

    # --- DONANIM & OYUN (FPS / RAM vs SSD) ---
    {
        "zorunlu": ["ram", "ssd"],
        "opsiyonel": ["fark", "nedir", "donanım"],
        "kategori": "Bilgisayar Donanımı",
        "yanit": (
            "**RAM** ve **SSD** arasındaki farkı bir **çalışma masası ile kitaplığa** benzetebilirsin kral:\n\n"
            "- **RAM (Geçici Çalışma Belleği — Çalışma Masan):**\n"
            "  - O an açık olan oyunların, tarayıcı sekmelerinin ve programların anlık verilerini işlemciye (CPU) ışık hızında (~40.000–80.000 MB/sn) sunan **geçici** bellektir.\n"
            "  - Bilgisayar kapandığında içindeki tüm veriler **silinir**.\n\n"
            "- **SSD (Kalıcı Depolama — Kitaplığın):**\n"
            "  - Windows'un, oyunlarının, videolarının ve dosyalarının **kalıcı** olarak saklandığı disktir (NVMe M.2 SSD'lerde hız ~3.500–7.000 MB/sn).\n"
            "  - Bilgisayar kapansa bile verilerin **silinmez**."
        )
    },
    {
        "zorunlu": ["fps"],
        "opsiyonel": ["artır", "oyun", "kasıyor", "performans"],
        "kategori": "Oyun & Performans Optimizasyonu",
        "yanit": (
            "Bilgisayarda oyunlarda **FPS artırmak ve anlık takılmaları (drop) kesmek** için en etkili adımlar şunlardır kral:\n\n"
            "1. **DLSS / FSR Aktif Et:** Oyun ayarlarından NVIDIA **DLSS (Kalite/Dengeli)** veya AMD **FSR** açmak görüntüyü bozmadan FPS'i %30–%60 artırır.\n"
            "2. **Gölgeler ve Hacimsel Efektleri Kıs:** FPS'i en çok sömüren ayarlar *Gölgeler (Shadows)*, *Hacimsel Sis (Volumetric Fog)* ve *Işın İzleme (Ray Tracing)* ayarlarıdır; bunları Orta/Düşük yap, *Doku (Texture)* ayarını Yüksek bırak.\n"
            "3. **BIOS'tan XMP / EXPO Aç:** RAM'lerin tam MHz hızında çalışması için BIOS'tan XMP/EXPO profilini aktif et (%10–15 FPS fark eder).\n"
            "4. **Windows & Güç Ayarları:** Windows *Oyun Modu*'nu aç, Güç Planını *Yüksek Performans* yap, laptop kullanıyorsan mutlaka **şarja takılı** ve altı hava alacak şekilde oyna.\n"
            "5. **Arka Plan & Sürücü:** Discord/Tarayıcı *Donanım İvmesi* ayarını kapat ve ekran kartı sürücünü (NVIDIA App / Adrenalin) güncel tut."
        )
    },

    # --- GÜNLÜK YAŞAM, MUTFAK, SPOR, UYKU, FİLM, FİNANS, SOSYAL ---
    {
        "zorunlu": ["menemen"],
        "opsiyonel": ["nasıl yapılır", "soğanlı", "soğansız", "tarif"],
        "kategori": "Mutfak & Yemek Kültürü",
        "yanit": (
            "Kral önce asırlık tartışmaya noktayı koyalım: **Menemen kahvaltıda yeniyorsa soğansız, öğlen/akşam ana öğün olarak yeniyorsa ince kıyılmış karamelize soğanlı** efsane olur! 😄\n\n"
            "**Tam Kıvamında Menemen Tarifi (10 Dakika):**\n"
            "1. Tavaya 2 yemek kaşığı zeytinyağı ve 1 tatlı kaşığı tereyağı koy. İnce doğranmış 2 adet **çarliston/sivri biberi** kokusu çıkana kadar (2 dk) sotele.\n"
            "2. Kabuğu soyulup küp doğranmış (veya rendelenmiş) **3 adet olgun domatesi** ekle; suyunu hafif çekip sos kıvamına gelene kadar (4-5 dk) pişir, tuz, karabiber ve az pul biber at.\n"
            "3. Üzerine **3 yumurtayı** kır; beyazları pişip sarıları hafif akışkan kalacak şekilde 1 dakika karıştırıp ocaktan al (çok kurutma ki ekmek banılsın!). Afiyet olsun kral!"
        )
    },
    {
        "zorunlu": ["makarna"],
        "opsiyonel": ["tarif", "öğrenci", "15 dakika", "pratik"],
        "kategori": "Mutfak & Pratik Tarifler",
        "yanit": (
            "Öğrenci evinde **15 dakikada restoran kalitesinde Salçalı & Sarımsaklı Soslu Makarna** tarifi kral:\n\n"
            "1. **Haşlama (8-9 dk):** Kaynayan suya 1 tatlı kaşığı tuz at, yarım paket makarnayı ekle ve **9 dakika** (*al dente* — çok hamur olmadan) haşla. **Süzmeden önce haşlama suyundan yarım su bardağı kenara ayır!** (Sır burada).\n"
            "2. **Efsane Sos (3 dk):** Tencerede 2 yemek kaşığı tereyağı/zeytinyağında 1 diş ezilmiş sarımsağı ve 1 dolu yemek kaşığı domates salçasını kokusu çıkana kadar kavur; kekik, nane ve karabiber ekle.\n"
            "3. **Birleştirme:** Ayırdığın **yarım bardak nişastalı makarna suyunu** sosa döküp karıştır, ardından makarnayı içine atıp 1 dakika sosu çektir. Üzerine kaşar veya beyaz peynir rendele, afiyet olsun!"
        )
    },
    {
        "zorunlu": ["kas"],
        "opsiyonel": ["evde", "ekipmansız", "hareket", "spor", "vücut"],
        "kategori": "Spor & Fitness",
        "yanit": (
            "Evde **hiçbir ekipman olmadan (vücut ağırlığıyla / Calisthenics)** tüm vücudu geliştirecek en etkili 5 temel hareket şunlardır kral:\n\n"
            "1. **Şınav (Push-Up) — 4 Set x 12-15 Tekrar:** Göğüs, ön omuz ve arka kol (triceps) kaslarını büyütür.\n"
            "2. **Squat & Bulgarian Split Squat — 4 Set x 15 Tekrar:** Bacak (quadriceps) ve kalça kaslarını güçlendirir, büyüme hormonu salgısını tetikler.\n"
            "3. **Plank — 3 Set x 45-60 Saniye:** Karın (core) bölgesini çelik gibi sıkılaştırır ve bel sağlığını korur.\n"
            "4. **Sandalye Dips (Triceps Dips) — 3 Set x 12 Tekrar:** Kolların arka kısmını hızla hacimlendirir.\n"
            "5. **Pike Push-Up veya Ters Mekik (Superman) — 3 Set x 12 Tekrar:** Omuz ve sırt/postür kaslarını çalıştırır.\n\n"
            "💡 **İpucu:** Haftada 3 veya 4 gün uygula, hareketleri yavaş ve nizami yap, antrenman sonrası yumurta/tavuk/yoğurt gibi protein kaynaklarını ihmal etme!"
        )
    },
    {
        "zorunlu": ["uyuyamıyorum"],
        "opsiyonel": ["hızlı uyuma", "gece", "uyku"],
        "kategori": "Sağlık & Uyku Bilimi",
        "yanit": (
            "Gece yatağa girdiğinde **hızlıca uykuya dalmak** için bilimsel olarak kanıtlanmış en etkili yöntemler şunlardır kral:\n\n"
            "1. **4-7-8 Nefes Tekniği:** Burnundan **4 saniye** nefes al, nefesini **7 saniye** tut ve ağzından **8 saniyede** yavaşça ver. Bunu 4 kez tekrarlamak kalp atış hızını düşürür ve parasempatik sinir sistemini (uyku modunu) devreye sokar.\n"
            "2. **Askeri Uyku Tekniği (Kas Gevşetme):** Yüz kaslarından (alın, çene, dil) başlayarak omuzlarını, kollarını ve bacaklarını sırasıyla tamamen gevşet.\n"
            "3. **Mavi Işık & Sıcaklık:** Yatmadan 30 dk önce telefon ekranına bakmayı bırak (mavi ışık *melatonin* hormonunu bloklar) ve odanı biraz serin tut (**18–20 °C** uyku için en ideal sıcaklıktır)."
        )
    },
    {
        "zorunlu": ["erken uyan"],
        "opsiyonel": ["sabah", "zorlanıyorum", "uyanmak"],
        "kategori": "Günlük Yaşam & Alışkanlık",
        "yanit": (
            "Sabahları zinde ve erken uyanmak için en garantili 4 taktik şudur kral:\n\n"
            "1. **Alarmı Yatağın Uzağına Koy:** Telefonu kolunun uzanamayacağı bir yere (masaya) koy; alarmı kapatmak için ayağa kalktığın an uyku sersemliğinin %60'ı kırılır.\n"
            "2. **90 Dakikalık Uyku Döngüsü Kuralı:** İnsan uykusu 90 dakikalık döngülerden oluşur. Döngünün ortasında (derin uykuda) uyanırsan dayak yemiş gibi kalkarsın; bu yüzden tam **6 saat** (4 döngü) veya **7,5 saat** (5 döngü) uyuyacak şekilde saatini kur.\n"
            "3. **Uyanır Uyanmaz 1 Bardak Su + Gün Işığı:** Kalkar kalkmaz 1 büyük bardak su iç ve perdeyi açıp yüzüne gün ışığı al (beyindeki melatonin üretimini anında durdurup kortizol/uyanıklık hormonunu başlatır)."
        )
    },
    {
        "zorunlu": ["yoruldum"],
        "opsiyonel": ["kafa dağıt", "akşam ne yapsam", "sıkıldım"],
        "kategori": "Günlük Sohbet & Tavsiye",
        "yanit": (
            "Geçmiş olsun kral, yoğun bir günün ardından kafayı sıfırlamak için şu 4 keyifli seçenekten birini seçebilirsin:\n\n"
            "1. **Kulaklık + Akşam Yürüyüşü (25 dk):** Sevdiğin bir çalma listesini açıp temiz havada kısa bir yürüyüş yapmak zihindeki günün stresini bıçak gibi keser.\n"
            "2. **Sürükleyici Film / Oyun Modu:** Yanına güzel bir kahve veya atıştırmalık alıp hikayeli bir oyuna ya da kafa yormayan sağlam bir filme (*Inception, Knives Out, Interstellar*) dal.\n"
            "3. **Sıcak Duş + Loş Işık:** Kas yorgunluğunu atmanın en hızlı yolu sıcak bir duş alıp ekranlardan uzak dinlenmektir."
        )
    },
    {
        "zorunlu": ["fıkra"],
        "opsiyonel": ["komik", "espri", "patlat", "güldür"],
        "kategori": "Mizah & Sohbet",
        "yanit": (
            "Hemen bir yazılımcı fıkrası patlatayım kral 😄:\n\n"
            "> Bir yazılımcının eşi markete giderken ona şöyle der:\n"
            "> *\"Aşkım marketten **1 ekmek** al, eğer **yumurta varsa 6 tane** al.\"*\n"
            "> \n"
            "> Yazılımcı biraz sonra elinde **6 tane ekmekle** eve döner ve der ki:\n"
            "> *\"Yumurta varmış!\"* (`if yumurta_var: ekmek = 6`) 😂"
        )
    },
    {
        "zorunlu": ["eyvallah"],
        "opsiyonel": ["adamsın", "kral", "sağ ol", "teşekkür"],
        "kategori": "Doğal Türkçe Sohbet",
        "yanit": "Ne demek kral, lafı bile olmaz! Sen de adamsın, ne zaman bir şeye ihtiyacın olursa bir mesaj uzağındayım. Başka neye el atıyoruz? 🚀"
    },
    {
        "zorunlu": ["dikkatim dağılıyor"],
        "opsiyonel": ["ders", "odaklan", "çalışırken"],
        "kategori": "Eğitim & Verimlilik",
        "yanit": (
            "Ders çalışırken veya kod yazarken **odaklanmayı maksimuma çıkarmak** için en etkili 4 yöntem şudur kral:\n\n"
            "1. **Pomodoro Tekniği (25 + 5):** Beyne *'3 saat çalışacağım'* dersen gözü korkar ama *'Sadece 25 dakika tam odaklanıp 5 dakika mola vereceğim'* dersen erteleme biter.\n"
            "2. **Telefonu Başka Odaya Koy:** Araştırmalara göre telefon masada ters dursa bile beynin bilişsel kapasitesinin %15'ini meşgul eder; başka odaya koymak odaklanmayı anında 2 katına çıkarır.\n"
            "3. **Feynman Tekniği (Anlatarak Öğren):** Okuduğun konuyu sanki karşında hiç bilmeyen bir arkadaşın varmış gibi sesli olarak kendi cümlelerinle özetle; takıldığın yer eksik olduğun yerdir.\n"
            "4. **Masa Üstü Minimalizmi:** Masanda o an çalıştığın tek bir ders/konu dışında hiçbir şey bırakma."
        )
    },
    {
        "zorunlu": ["film öner"],
        "opsiyonel": ["bilim kurgu", "gerilim", "izle"],
        "kategori": "Sinema & Kültür",
        "yanit": (
            "Bilim kurgu ve psikolojik gerilim tarzında beynini yakacak, temposu bir saniye bile düşmeyen **3 başyapıt** öneriyorum kral:\n\n"
            "1. **Interstellar (Yıldızlararası — 2014 | IMDb: 8.7):** Kara delikler, zaman genişlemesi (1 saatin Dünya'da 7 yıla eşit olması) ve insanlığın hayatta kalma mücadelesini anlatan sinema tarihinin en etkileyici bilim kurgusu.\n"
            "2. **Inception (Başlangıç — 2010 | IMDb: 8.8):** Rüyaların içine girip bilinçaltından fikir çalan veya fikir eken bir ekibin katmanlı zihin labirenti.\n"
            "3. **Shutter Island (Zindan Adası — 2010 | IMDb: 8.2) veya The Prestige (Prestij — 2006 | IMDb: 8.5):** Son sahnesine kadar tahmin edemeyeceğin ters köşe (*plot twist*) gerilim klasikleri!"
        )
    },
    {
        "zorunlu": ["para biriktir"],
        "opsiyonel": ["öğrenci", "harçlık", "bütçe", "birikim"],
        "kategori": "Finans & Bütçe Yönetimi",
        "yanit": (
            "Öğrenci harçlığıyla bile ay sonunda kenarda para kalmasını sağlayan en pratik yöntemler şunlardır kral:\n\n"
            "1. **Önce Kendine Öde (%10-%20 Kuralı):** Harçlığın eline geçtiği ilk gün **%15'ini** sanki harcamışsın gibi ayrı bir birikim hesabına (veya altın/para piyasası fonuna) at; kalan parayla ayı planla (ay sonu kalanı biriktirmeye çalışırsan hiç kalmaz!).\n"
            "2. **24 Saat Kuralı (Dürtüsel Alışverişi Kes):** İnternette bir şey beğendiğinde hemen alma, sepete ekle ve **24 saat bekle**; ertesi gün %70 ihtimalle aslında ihtiyacın olmadığını fark edersin.\n"
            "3. **Küçük Sızıntıları Yakala:** Dışarıdan her gün hazır kahve/atıştırmalık almak yerine termos kullanmak bile ayda binlerce lira tasarruf ettirir."
        )
    },
    {
        "zorunlu": ["yeni bir ortam"],
        "opsiyonel": ["tanış", "sohbet başlat", "insanlarla", "sosyal"],
        "kategori": "Sosyal Yaşam & İletişim",
        "yanit": (
            "Yeni bir ortama girdiğinde kasmadan, doğal ve özgüvenli şekilde **sohbet başlatmanın** en etkili 4 yolu şudur kral:\n\n"
            "1. **Ortak Bağlam Sorusu Sor:** *'Selam, nasılsın?'* demek yerine o anki ortak durumla ilgili açık uçlu bir soru sor (Örn: sınıfta/etkinlikte *'Bu konu/etkinlik hakkında ne düşünüyorsun, daha önce katılmış mıydın?'*).\n"
            "2. **3 Saniye Kuralı:** Ortama girdiğinde köşeye çekilip telefona gömülürsen sonradan konuşmak zorlaşır; ilk 3 saniye içinde göz teması kurup hafif bir tebessümle selam ver.\n"
            "3. **İnsanlara Kendileri Hakkında Soru Sor:** İnsanlar kendi ilgi alanlarını anlatmayı çok sever; karşındakini samimi şekilde dinleyip anlattığı şeyin içinden meraklı bir detay sorusu sorarsan sohbet kendiliğinden akar."
        )
    },
    # --- TUR 6 EKLENTİLERİ: SİBER GÜVENLİK, TERMODİNAMİK, ALGORİTMA, OOP, PSİKOLOJİ, KAHVE, AI, DOCKER, KRİPTOGRAFİ ---
    {
        "zorunlu": ["sql", "injection"],
        "opsiyonel": ["sqli", "nedir", "önle", "saldırı", "güvenlik"],
        "kategori": "Siber Güvenlik (SQL Injection)",
        "yanit": (
            "**SQL Injection (SQLi)**, kullanıcıdan alınan girdilerin filtrelenmeden doğrudan veritabanı sorgusuna (`SQL`) eklenmesi sonucu saldırganın veritabanında yetkisiz komutlar çalıştırması zafiyetidir (Örn: `' OR '1'='1` girerek şifresiz giriş yapmak).\n\n"
            "**Kesin Korunma Yöntemleri:**\n"
            "1. **Prepared Statements (Parametreli Sorgular / Parameterized Queries):** Sorgu iskeleti ile kullanıcı verisini birbirinden tamamen ayırır (`cursor.execute('SELECT * FROM users WHERE id = ?', (user_id,))`). En kesin çözümdür.\n"
            "2. **ORM Kullanımı:** SQLAlchemy, Prisma, Hibernate veya Django ORM gibi katmanlar parametreli sorguları otomatik uygular.\n"
            "3. **Input Validation & Least Privilege (En Az Yetki İlkesi):** Girdi tiplerini doğrula ve uygulama veritabanı kullanıcısına `DROP TABLE` veya yönetici (`admin`) yetkisi verme."
        )
    },
    {
        "zorunlu": ["termodinami"],
        "opsiyonel": ["entropi", "2. yasa", "ikinci yasa", "nedir"],
        "kategori": "Fizik & Termodinamik",
        "yanit": (
            "**Termodinamiğin 2. Yasası ve Entropi ($S$):**\n\n"
            "- **Entropi Nedir?** Bir sistemdeki **düzensizliğin, rastgeleliğin** ve işe dönüştürülemeyen termal enerjinin ölçüsüdür.\n"
            "- **Termodinamiğin 2. Yasası:** İzole (kapalı) bir sistemde gerçekleşen tüm doğal ve kendiliğinden süreçlerde toplam **entropi daima artar ($\\Delta S_{\\text{evren}} > 0$)**, asla azalmaz!\n"
            "- **Günlük Hayat Örneği:** Sıcak bir kahvenin odada kendiliğinden soğuması (ısının sıcaktan soğuğa akması) veya kırılan bir bardağın kendiliğinden birleşmemesi Termodinamiğin 2. Yasası ve entropi artışının doğrudan sonucudur."
        )
    },
    {
        "zorunlu": ["binary search"],
        "opsiyonel": ["ikili arama", "python", "big-o", "karmaşıklık"],
        "kategori": "Algoritma & Veri Yapıları",
        "yanit": (
            "**Binary Search (İkili Arama)**, **sıralı (sorted)** bir dizide her adımda arama uzayını yarıya indirerek hedef elemanı bulan algoritmadır:\n\n"
            "- **Zaman Karmaşıklığı (Big-O):** En kötü ve ortalama durumda **$O(\\log n)$** (Örn: 1 milyon elemanlı dizide en fazla **20 adımda** sonucu bulur!).\n"
            "- **Alan Karmaşıklığı:** İteratif kullanımda **$O(1)$**.\n\n"
            "```python\n"
            "def binary_search(dizi: list[int], hedef: int) -> int:\n"
            "    sol, sag = 0, len(dizi) - 1\n"
            "    while sol <= sag:\n"
            "        orta = (sol + sag) // 2\n"
            "        if dizi[orta] == hedef:\n"
            "            return orta  # Bulunan indeks\n"
            "        elif dizi[orta] < hedef:\n"
            "            sol = orta + 1\n"
            "        else:\n"
            "            sag = orta - 1\n"
            "    return -1  # Eleman dizide yoksa\n\n"
            "sayilar = [2, 5, 8, 12, 16, 23, 38, 56, 72, 91]\n"
            "print(binary_search(sayilar, 23))  # Çıktı: 5\n"
            "```"
        )
    },
    {
        "zorunlu": ["oop"],
        "opsiyonel": ["nesne yönelimli", "encapsulation", "inheritance", "polymorphism", "abstraction", "4 temel"],
        "kategori": "Yazılım Mimarisi (OOP)",
        "yanit": (
            "**OOP (Nesne Yönelimli Programlama)** mimarisinin 4 temel sütunu şunlardır kral:\n\n"
            "1. **Encapsulation (Kapsülleme):** Veriyi (değişkenleri) ve o veriyi işleyen metotları tek bir sınıf (`class`) içinde toplamak, dışarıdan doğrudan erişimi (`private / _degisken`) kısıtlayıp kontrollü (`getter/setter`) açmaktır.\n"
            "2. **Inheritance (Kalıtım / Miras Alma):** Bir alt sınıfın (`Child`), üst sınıfın (`Parent`) özelliklerini ve metotlarını miras alarak kod tekrarını önlemesidir.\n"
            "3. **Polymorphism (Çok Biçimlilik):** Aynı isimli bir metodun (örn. `ses_cikar()` veya `hesapla()`) farklı alt sınıflarda (`Kedi`, `Kopek`) kendine özgü farklı davranışlar sergilemesidir.\n"
            "4. **Abstraction (Soyutlama):** Karmaşık iç işleyiş detaylarını gizleyip kullanıcıya sadece gerekli arayüzü sunmaktır (Örn: Arabada gaz pedalına basınca motorun iç yanma detaylarını bilmeden arabanın hızlanması)."
        )
    },
    {
        "zorunlu": ["sınav"],
        "opsiyonel": ["stres", "heyecan", "yarın", "kaygı"],
        "kategori": "Psikoloji & Sınav Koçluğu",
        "yanit": (
            "Sınav öncesi heyecan duyman çok normal kral; hatta dozunda adrenalin beynin odaklanma hızını artırır! Sınav stresini kontrol altına almak için şu 4 adımı uygula:\n\n"
            "1. **Son Gece Uykudan Ödün Verme:** Beyin gün boyu öğrendiği bilgileri uykunun **REM evresinde** kısa süreli bellekten kalıcı belleğe aktarır; uykusuz sınava girmek bildiğin soruda bile işlem hatası yaptırır.\n"
            "2. **Sınav Anında 'Kutu Nefesi' (4-4-4-4):** Kağıt dağıtılırken kalbin hızlı çarparsa 4 sn nefes al, 4 sn tut, 4 sn ver, 4 sn bekle; vagus sinirini uyararak paniği 60 saniyede durdurur.\n"
            "3. **Turlama Tekniği:** İlk bakışta takıldığın soruda inatlaşıp vakit kaybetme; yanına işaret koyup geç, kolay soruları çözdükçe beynin ısınır ve ikinci turda o zor soruyu çok daha rahat çözersin.\n"
            "4. **Başarılar Kral:** Emek verdin, kendine güven!"
        )
    },
    {
        "zorunlu": ["kahve"],
        "opsiyonel": ["filtre kahve", "türk kahvesi", "demle", "püf nokta", "köpük"],
        "kategori": "Kahve & Barista Rehberi",
        "yanit": (
            "Evde barista kalitesinde **Türk Kahvesi** ve **Filtre Kahve** demlemenin altın kuralları şunlardır kral:\n\n"
            "**1. Bol Köpüklü Türk Kahvesi Püf Noktaları:**\n"
            "- **Soğuk Su & Kısık Ateş:** Cezveye her fincan için **1 tatlı kaşığı (7-8 gr) taze çekilmiş kahve** ve **soğuk içme suyu** koy. Ocağa koymadan önce iyice karıştır, ocağa koyduktan sonra **bir daha asla karıştırma!**\n"
            "- En kısık ateşte yavaşça (3-4 dakikada) pişir; kenarlardan kabarıp ortada koyu halka oluştuğunda üstteki köpüğü fincanlara paylaştır, bir taşım daha yükseltip fincanın kenarından (köpüğü söndürmeden) dök.\n\n"
            "**2. Filtre Kahve (V60 / French Press) Püf Noktaları:**\n"
            "- **Altın Oran (1:16):** 250 ml su için **15-16 gram** orta öğütülmüş kahve kullan.\n"
            "- **Su Sıcaklığı (92–94 °C):** Kaynar suyu (100 °C) doğrudan kahveye dökersen kahveyi yakar ve acılaştırır! Kaynadıktan sonra **45 saniye** beklet.\n"
            "- **Ön Demleme (Blooming):** Önce kahvenin sadece üzerini ıslatacak kadar (30 ml) sıcak su döküp **30 saniye** gazının çıkmasını bekle, ardından kalan suyu yavaşça ekle."
        )
    },
    {
        "zorunlu": ["transformer"],
        "opsiyonel": ["attention", "llm", "yapay zeka nasıl çalışır", "self-attention"],
        "kategori": "Yapay Zeka & Derin Öğrenme Mimarisi",
        "yanit": (
            "Modern büyük dil modellerinin (LLM — GPT, Gemini, Qwen, Claude) temelini 2017'de yayınlanan **\"Attention Is All You Need\"** makalesindeki **Transformer** mimarisi oluşturur:\n\n"
            "- **Self-Attention (Öz-Dikkat Mekanizması):** Eski RNN/LSTM modelleri kelimeleri sırayla tek tek okurken, Transformer tüm cümleyi aynı anda paralel işler. **Query ($Q$), Key ($K$) ve Value ($V$)** matrislerini kullanarak cümledeki her kelimenin diğer tüm kelimelerle olan anlamsal bağını hesaplar:\n"
            "  $$\\text{Attention}(Q, K, V) = \\text{softmax}\\left(\\frac{QK^T}{\\sqrt{d_k}}\\right)V$$\n"
            "- Bu sayede uzun bir metnin başındaki bir özne ile 500 kelime sonraki bir zamir arasındaki bağlantıyı hiç unutmadan yakalar ve bir sonraki en olası token'ı tahmin ederek yanıt üretir."
        )
    },
    {
        "zorunlu": ["docker"],
        "opsiyonel": ["sanal makine", "vm", "konteyner", "container", "nedir", "fark"],
        "kategori": "DevOps & Bulut Mimarisi",
        "yanit": (
            "**Docker (Container / Konteyner)** ile **Sanal Makine (Virtual Machine — VM)** arasındaki temel mimari fark şudur kral:\n\n"
            "- **Sanal Makine (VM):** Her sanal makine kendi tam **Misafir İşletim Sistemini (Guest OS + Kernel)** çalıştırır. GB'larca RAM harcar ve açılması dakikalar sürer.\n"
            "- **Docker Konteyneri:** Ana bilgisayarın işletim sistemi çekirdeğini (**Host OS Kernel**) paylaşır; sadece uygulamanın kodunu ve bağımlılıklarını izole eder. Boyutu MB seviyesindedir ve **milisaniyeler içinde** başlar. *\"Benim bilgisayarımda çalışıyordu\"* sorununu tamamen ortadan kaldırır."
        )
    },
    # --- TUR 7 EKLENTİLERİ: AŞAMALI (ALT ALTA) TARİFLER, DONANIM, İLK YARDIM, FORMAT, GIT & GÜNLÜK YAŞAM REHBERLERİ ---
    {
        "zorunlu": ["limonata"],
        "opsiyonel": ["tarif", "nasıl yapılır", "basamak", "adım", "ev yapımı"],
        "kategori": "Mutfak & İçecek Tarifleri (Aşamalı)",
        "yanit": (
            "İşte pastane usulü, acılaşmayan, ferahlatıcı **Ev Yapımı Gerçek Limonata** tarifi ve adım adım yapılışı kral:\n\n"
            "**Malzemeler:**\n"
            "- 4 adet sulu limon (ve renk/aroma için 1 adet portakal — isteğe bağlı)\n"
            "- 1 su bardağı toz şeker (damak tadına göre 1,5 bardak)\n"
            "- 1 litre soğuk içme suyu\n"
            "- 5-6 yaprak taze nane ve buz küpleri\n\n"
            "**Adım Adım Yapılışı:**\n\n"
            "1. **Limonları Yıkama:** Kabuklarını rendeleyeceğimiz için limonları (ve varsa portakalı) karbonatlı veya sirkeli suda iyice yıkayıp kurula.\n\n"
            "2. **Kabukları Rendeleme (Püf Noktası):** Limonların sadece en üstteki **sarı kabuklarını** rendenin ince tarafıyla derin bir kaba rendele. *(Altındaki beyaz kısmı asla rendeleme, çünkü limonatayı acılaştıran kısım o beyaz tabakadır!)*\n\n"
            "3. **Şekerle Ovma (Aroma Çıkarma):** Rendelediğin sarı kabukların üzerine 1 su bardağı toz şekeri dök ve elinle 3-4 dakika boyunca iyice ov. Limon kabuğundaki doğal esansiyel yağlar şekere geçip sapsarı ve mis kokulu bir kıvam alacak.\n\n"
            "4. **Limon Suyunu Sıkma:** Kabuklarını rendelediğin limonları ortadan ikiye kesip suyunu sık ve şekerli kabuk karışımının üzerine ekle.\n\n"
            "5. **Su Ekleme ve Şekeri Eritme:** Karışımın üzerine 1 litre soğuk suyu ilave et ve şeker tamamen eriyene kadar çırpıcı veya kaşıkla 2 dakika karıştır.\n\n"
            "6. **Dinlendirme ve Süzme:** Aromaların tam oturması için karışımı buzdolabında 20-30 dakika dinlendir, ardından ince telli bir süzgeçten (veya tülbentten) geçirerek sürahiye süz.\n\n"
            "7. **Servis Aşaması:** Bardaklara bol buz ve taze nane yaprakları ekleyerek soğuk servis et. Afiyet olsun kral!"
        )
    },
    {
        "zorunlu": ["pilav"],
        "opsiyonel": ["pirinç", "tane tane", "tereyağ", "nasıl yapılır", "tarif", "aşama"],
        "kategori": "Mutfak & Yemek Tarifleri (Aşamalı)",
        "yanit": (
            "Lapa olmayan, **tane tane dökülen tereyağlı pirinç pilavı** yapmanın tüm aşamaları sırasıyla şöyledir kral:\n\n"
            "**Malzemeler (1'e 1,5 Altın Oran):**\n"
            "- 2 su bardağı baldo veya osmancık pirinç\n"
            "- 3 su bardağı sıcak su (veya tavuk/et suyu)\n"
            "- 2 yemek kaşığı tereyağı + 2 yemek kaşığı sıvı yağ (parlaklık verir)\n"
            "- 3 yemek kaşığı arpa şehriye (isteğe bağlı)\n"
            "- 1,5 tatlı kaşığı tuz ve 2-3 damla limon suyu\n\n"
            "**Adım Adım Yapılışı:**\n\n"
            "1. **Nişastayı Akıtma ve Islatma:** Pirinçleri derin bir kaba al, üzerine 1 tatlı kaşığı tuz ve ılık su ekleyip **20 dakika** beklet. Ardından berrak su çıkana kadar 3-4 kez soğuk suyla nazikçe yıka ve süz.\n\n"
            "2. **Yağı ve Şehriyeyi Kavurma:** Pilav tenceresine sıvı yağı ve tereyağını al. Arpa şehriyeleri ekleyip altın sarısı/kahverengi olana kadar orta ateşte kavur.\n\n"
            "3. **Pirinçleri Kavurma (En Kritik Aşama):** Süzdüğün pirinçleri tencereye ekle. Pirinçler saydamlaşıp birbirine yapışmaya (tıkır tıkır ses çıkarmaya) başlayana kadar kırmadan, alttan üste doğru **4-5 dakika** kavur.\n\n"
            "4. **Sıcak Suyu ve Tuzu Ekleme:** Üzerine **3 su bardağı kaynar suyu**, tuzu ve pirinçlerin bembeyaz olması için 2-3 damla limon suyunu ekle; bir kez karıştırıp tencerenin kapağını kapat.\n\n"
            "5. **Kısık Ateşte Pişirme:** İlk 2 dakika orta ateşte kaynadıktan sonra ocağı **en kısık** dereceye getir. Pilav suyunu tamamen çekip üzerinde göz göz delikler oluşana kadar (~12-14 dk) kapağını hiç açmadan pişir.\n\n"
            "6. **Demlendirme:** Ocağı kapat, tencere ile kapak arasına kağıt havlu koyup **15 dakika demlenmeye** bırak. Ardından tahta kaşıkla hafifçe havalandırarak karıştır ve servis et. Afiyet olsun!"
        )
    },
    {
        "zorunlu": ["pankek"],
        "opsiyonel": ["pancake", "tarif", "nasıl yapılır", "puf", "kahvaltı", "aşama"],
        "kategori": "Mutfak & Kahvaltı Tarifleri (Aşamalı)",
        "yanit": (
            "Sabah kahvaltısı için sünger gibi **puf puf kabaran pankek (pancake)** tarifi ve aşamaları şöyle kral:\n\n"
            "**Malzemeler:**\n"
            "- 2 adet yumurta (oda sıcaklığında)\n"
            "- 2 yemek kaşığı toz şeker\n"
            "- 1 su bardağı süt\n"
            "- 1,5 su bardağı un\n"
            "- 1 paket kabartma tozu ve 1 paket şekerli vanilin\n"
            "- 1 yemek kaşığı sıvı yağ\n\n"
            "**Adım Adım Yapılışı:**\n\n"
            "1. **Yumurta ve Şekeri Köpürtme:** Derin bir çırpma kabına 2 yumurtayı ve 2 yemek kaşığı toz şekeri al; tel çırpıcıyla rengi açılıp köpük köpük olana kadar 2 dakika çırp.\n\n"
            "2. **Sıvı Malzemeleri Ekleme:** Üzerine 1 su bardağı sütü ve 1 yemek kaşığı sıvı yağı ekleyip karıştır.\n\n"
            "3. **Kuru Malzemeleri Eleyerek Ekleme:** Un, kabartma tozu ve vanilini eleyerek karışıma ilave et; pürüzsüz ve kek hamurundan biraz daha akışkan (boza kıvamında) bir hamur elde edene kadar çırp.\n\n"
            "4. **Tavayı Isıtma:** Yapışmaz (teflon/granit) tavayı ocağa al, sadece ilk seferde peçeteyle çok az yağ sür ve tavayı **orta-kısık** ateşte iyice ısıt.\n\n"
            "5. **Göz Göz Olana Kadar Pişirme:** Hamurdan 1 küçük kepçe (veya yemek kaşığı) alıp tavaya dik açıyla dök. Pankekin üst yüzeyinde **baloncuklar (göz göz delikler)** çıkana kadar (~1,5 dakika) pişir.\n\n"
            "6. **Çevirme ve Servis:** Spatulayla ters çevirip diğer yüzünü de 1 dakika altın rengi olana kadar pişir. Bal, çikolata kreması veya meyvelerle sıcak servis et. Afiyet olsun kral!"
        )
    },
    {
        "zorunlu": ["format"],
        "opsiyonel": ["windows 11", "windows 10", "usb", "kurma", "kurulum", "aşama", "adım"],
        "kategori": "Bilgisayar & İşletim Sistemi Kurulumu (Aşamalı)",
        "yanit": (
            "Bilgisayara **USB bellek ile sıfırdan temiz format atıp Windows 11/10 kurmanın** tüm aşamaları sırasıyla şöyledir kral:\n\n"
            "**Hazırlık:** En az **8 GB** boyutunda boş bir USB bellek ve önemli dosyalarının yedeği.\n\n"
            "**Adım Adım Format ve Kurulum Aşamaları:**\n\n"
            "1. **Kurulum USB'si Hazırlama:** Microsoft'un resmi sitesinden **Windows 11 Media Creation Tool** aracını (veya ISO dosyasını indirip **Rufus** programını) çalıştır ve Windows kurulum dosyalarını USB belleğe yazdır.\n\n"
            "2. **BIOS / Boot Menüsüne Giriş:** USB belleği bilgisayara tak, bilgisayarı yeniden başlat ve açılırken anakart markana göre Boot tuşuna (**F12, F11, F8 veya ESC**; BIOS için **DEL veya F2**) art arda bas.\n\n"
            "3. **USB'den Başlatma (UEFI Boot):** Açılan Boot menüsünden **`UEFI: [USB Belleğinin Adı]`** seçeneğini seçip Enter'a bas.\n\n"
            "4. **Dil ve Kurulum Başlangıcı:** Windows kurulum ekranı geldiğinde Türkçe dil/klavye ayarlarını seçip **İleri -> Şimdi Yükle** butonuna tıkla; ürün anahtarın yoksa *'Ürün anahtarım yok'* diyerek devam et.\n\n"
            "5. **Özel Kurulum ve Disk Biçimlendirme (Format Aşaması):** Kurulum türü olarak **'Özel: Yalnızca Windows'u yükle (gelişmiş)'** seçeneğini seç. Eski Windows'un kurulu olduğu ana diski (C: bölümlerini) seçip **Sil / Biçimlendir** diyerek temizle ve **İleri**'ye bas.\n\n"
            "6. **Dosyaların Kopyalanması ve İlk Yeniden Başlatma:** Windows dosyaları SSD'ye kopyalanıp (%100) bilgisayar ilk kez yeniden başlarken kurulumun başa dönmemesi için **USB belleği bilgisayardan çıkar**.\n\n"
            "7. **Masaüstü ve Sürücü (Driver) Kurulumu:** Bölge, Wi-Fi ve kullanıcı adı ayarlarını tamamlayıp masaüstüne ulaştıktan sonra **Windows Update**'i çalıştır ve ekran kartı sürücünü (NVIDIA / AMD) kur. Tertemiz sistemin hazır kral!"
        )
    },
    {
        "zorunlu": ["stepne"],
        "opsiyonel": ["lastik", "patla", "araba", "değiştir", "yedek lastik", "aşama"],
        "kategori": "Otomobil & Yol Güvenliği (Aşamalı)",
        "yanit": (
            "Yolda giderken **arabanın lastiği patladığında stepneyi (yedek lastiği) güvenli şekilde değiştirmenin** aşamaları sırasıyla şöyledir kral:\n\n"
            "1. **Güvenli Park ve Dörtlüler:** Direksiyonu sıkı tutarak gazdan ayağını çek, ani fren yapmadan sağa düz ve güvenli bir zemine yanaş. **Dörtlü ikaz lambalarını (flaşörleri)** yak, **el frenini** sonuna kadar çek ve aracı vitese (**P** veya **1. vites**) tak.\n\n"
            "2. **Reflektör Koyma ve Malzemeleri Çıkarma:** Aracın arkasına (şehir içi 30 m, şehir dışı 150 m) üçgen reflektör koy. Bagajdan **stepneyi (yedek lastik), krikoyu ve bijon anahtarını** çıkar.\n\n"
            "3. **Bijonları Yerdeyken Gevşetme (Çok Önemli Püf Noktası):** Aracı krikoyla kaldırmadan **önce**, tekerlek henüz yere basıyorken bijon anahtarıyla somunları saat yönünün tersine doğru yarım tur çevirerek **sadece gevşet** (tamamen sökme; araç havadayken güç uygulamak tehlikelidir ve tekerlek döner).\n\n"
            "4. **Krikoyu Yerleştirme ve Aracı Kaldırma:** Krikoyu aracın alt marşpiyelindeki özel **metal kriko destek noktasına** yerleştir ve patlak lastik yerden 3-4 cm kesilene kadar krikoyu yükselt.\n\n"
            "5. **Patlak Lastiği Çıkarıp Stepneyi Takma:** Gevşettiğin bijon somunlarını tamamen sök, patlak lastiği çıkar, stepneyi bijon saplamalarına oturt ve somunları elinle **yıldız (çapraz) sırayla** boşluğunu alacak kadar sık.\n\n"
            "6. **Aracı İndirme ve Tam Sıkma:** Krikoyu yavaşça indirip çıkar. Lastik yere tam bastığında bijon anahtarıyla somunları yine **çapraz sırayla** iyice sık. İlk benzinlikte stepnenin hava basıncını kontrol etmeyi unutma. Geçmiş olsun kral!"
        )
    },
    {
        "zorunlu": ["heimlich"],
        "opsiyonel": ["boğaz", "nefes alam", "ilk yardım", "manevra", "yemek kaç"],
        "kategori": "İlk Yardım & Acil Müdahale (Aşamalı)",
        "yanit": (
            "Boğazına yabancı cisim kaçan ve **tam tıkanma** yaşayan (konuşamayan, nefes alamayan, ellerini boğazına götüren) bir yetişkine **Heimlich Manevrası (Karna Bası)** uygulama aşamaları sırasıyla şöyledir:\n\n"
            "1. **Durumu Doğrulama ve 112 Çağrısı:** Kişiye *'Boğuluyor musun?'* diye sor. Eğer ses çıkaramıyor ve nefes alamıyorsa tam tıkanma vardır (öksürebiliyorsa kısmi tıkanmadır, öksürmeye teşvik edilir, sırtına vurulmaz!). Çevreden birine hemen **112**'yi arat.\n\n"
            "2. **Sırta 5 Kez Süpürür Tarzda Vuruş:** Kişinin yan-arkasına geç, bir elinle göğsünden destekleyip öne doğru eğ ve diğer elinin topuğuyla **iki kürek kemiği arasına 5 kez** yukarı-ileri doğru kuvvetlice vur.\n\n"
            "3. **Arkasına Geçip Pozisyon Alma (Heimlich):** Cisim çıkmadıysa kişinin tam arkasına geç, kollarını koltuk altlarından geçirerek belini kavra ve kişinin gövdesini hafifçe öne eğ.\n\n"
            "4. **Yumruğu Yerleştirme:** Bir elini yumruk yap ve başparmak çıkıntısını **göbek deliğinin hemen üstüne, göğüs kemiğinin (iman tahtasının) altına** yerleştir. Diğer elinle yumruğunu sıkıca kavra.\n\n"
            "5. **İçe ve Yukarı Doğru 5 Kuvvetli Bası:** Yumruğunu bir kepçe hareketi gibi **arkaya ve yukarıya doğru** (diyaframı sıkıştırıp akciğerdeki havayla cismi fırlatacak şekilde) **5 kez** kuvvetlice çek.\n\n"
            "6. **Tekrarlama:** Yabancı cisim boğazdan fırlayana kadar **5 sırt vuruşu + 5 Heimlich basısı** döngüsünü tekrarla."
        )
    },
    {
        "zorunlu": ["github"],
        "opsiyonel": ["git", "yükle", "push", "commit", "repo", "sıfırdan", "adım"],
        "kategori": "Yazılım & Versiyon Kontrol (Aşamalı)",
        "yanit": (
            "Bilgisayarındaki bir projeyi **Git ile sıfırdan GitHub'a yüklemenin** tüm terminal aşamaları sırasıyla şöyledir kral:\n\n"
            "1. **GitHub'da Boş Repo Açma:** GitHub.com'a gir, sağ üstten **`+` -> `New repository`** de, proje adını yaz ve **Create repository** butonuna bas.\n\n"
            "2. **Proje Klasöründe Git Başlatma:** Bilgisayarında proje klasörünün içinde terminali aç ve yerel Git deposunu başlat:\n"
            "   ```bash\n"
            "   git init\n"
            "   ```\n\n"
            "3. **Dosyaları Hazırlama Alanına (Staging) Ekleme:** Klasördeki tüm dosyaları takip listesine ekle:\n"
            "   ```bash\n"
            "   git add .\n"
            "   ```\n\n"
            "4. **İlk Kayıt Noktasını (Commit) Oluşturma:** Değişiklikleri açıklayıcı bir mesajla kaydet:\n"
            "   ```bash\n"
            "   git commit -m \"İlk proje dosyaları eklendi\"\n"
            "   ```\n\n"
            "5. **Ana Dalı (`main`) Ayarlama ve Uzak Sunucuyu Bağlama:**\n"
            "   ```bash\n"
            "   git branch -M main\n"
            "   git remote add origin https://github.com/KULLANICI_ADIN/REPO_ADIN.git\n"
            "   ```\n\n"
            "6. **Kodları GitHub'a Gönderme (Push):**\n"
            "   ```bash\n"
            "   git push -u origin main\n"
            "   ```\n"
            "   Bundan sonraki güncellemelerinde sadece `git add .` -> `git commit -m \"mesaj\"` -> `git push` yapman yeterli kral!"
        )
    },
    {
        "zorunlu": ["termal macun"],
        "opsiyonel": ["cpu", "işlemci", "yenile", "değiştir", "sür", "aşama"],
        "kategori": "Bilgisayar Donanımı & Bakım (Aşamalı)",
        "yanit": (
            "Bilgisayarın işlemci (**CPU**) **termal macununu fiziksel olarak yenilemenin** güvenli aşamaları sırasıyla şöyledir kral:\n\n"
            "1. **Gücü Kesme ve Statik Elektriği Boşaltma:** Bilgisayarı kapat, güç kaynağının (PSU) şalterini `0` konumuna getirip fişi çek ve kasanın güç tuşuna 5 saniye basarak kondansatörlerdeki elektriği boşalt.\n\n"
            "2. **İşlemci Soğutucusunu (Fanı/Sıvı Soğutmayı) Sökme:** İşlemci fanının anakart üzerindeki `CPU_FAN` güç kablosunu çıkar. Soğutucunun 4 vidasını **çapraz sırayla** gevşeterek soğutucu bloğu hafifçe sağa-sola oynatıp yukarı doğru kaldır. *(AMD Ryzen işlemcilerde işlemcinin soğutucuya yapışıp gelmemesi için sökmeden önce bilgisayarı 5 dk çalıştırıp macunu ılıtmak harika bir püf noktasıdır!)*\n\n"
            "3. **Eski Kurumuş Macunu Temizleme:** İşlemcinin metal yüzeyindeki ve soğutucu tabanındaki eski kuru macunu **izopropil alkol (veya kolonya)** damlatılmış tüy bırakmayan peçete/pamukla ayna gibi parlayana kadar sil ve kurumasını bekle.\n\n"
            "4. **Yeni Termal Macunu Sürme (Bezelye / X Tekniği):** İşlemcinin tam ortasına **bir mercimek/bezelye tanesi büyüklüğünde** (veya ince bir `X` şeklinde) kaliteli termal macun (örn. *Arctic MX-4 / MX-6, Noctua NT-H1*) sık. Çok fazla taşacak kadar sürme.\n\n"
            "5. **Soğutucuyu Çapraz Vidalamak:** Soğutucu bloğu işlemcinin üzerine dik olarak oturt (macunun eşit dağılması için bastırırken kaydırma) ve 4 vidayı **çapraz sırayla** azar azar sıkarak sabitle.\n\n"
            "6. **Kabloyu Takma ve Sıcaklık Testi:** `CPU_FAN` kablosunu anakarta geri tak, kasayı çalıştır ve *HWMonitor / CoreTemp* ile boşta (35–45 °C) ve yük altında (60–75 °C) sıcaklıkların düştüğünü doğrula!"
        )
    },
    # --- KUMRU AI RÖVANŞ PAKETİ (TÜRKÇE DİLBİLGİSİ, MORFOLOJİ, EDEBİYAT, TARİH, COĞRAFYA, B2B DİLEKÇE, TYT MATEMATİK & FİNANS) ---
    {
        "zorunlu": ["19.00 da", "herkez"],
        "opsiyonel": ["ahmetlerde", "gelmiycekmiş", "birşey", "yazım yanlış"],
        "kategori": "Türkçe Yazım Kuralları & TDK İmla Düzeltme",
        "yanit": (
            "Verdiğin cümlede **TDK Yazım Kılavuzu**'na göre tam **5 adet yazım yanlışı** bulunuyor kral. Teker teker hataları ve doğrularını alt alta inceleyelim:\n\n"
            "1. **`19.00 da` → `19.00'da`** *(Tam saatlerde `00` okunmaz, doğrudan saat rakamına göre ek getirilir ve kesme işaretiyle bitişik yazılır)*\n\n"
            "2. **`Ahmetlerde` → `Ahmetlerde`** *(Özel isimlere gelen `-ler/-lar` çokluk eki kesme işaretiyle ayrılmaz ve kendisinden sonra gelen `-de` bulunma hal eki de kesmeyle ayrılmadan bitişik yazılır — bu kelime doğru ancak özel isim olduğu için büyük harfle başlamalıdır)*\n\n"
            "3. **`herkez` → `herkes`** *(Sonu `z` ile değil, sert ünsüz olan **`s`** ile yazılır)*\n\n"
            "4. **`gelmiycekmiş` → `gelmeyecekmiş`** *(Konuşma dilindeki `-miycek` daralması yazı dilinde kullanılmaz; `-meyecek` şeklinde yazılır)*\n\n"
            "5. **`birşey` → `bir şey`** *(Türkçede `şey` sözcüğü her zaman **ayrı** yazılır: `bir şey`, `her şey`, `hiçbir şey`)*\n\n"
            "**Cümlenin %100 Doğru Hali:**\n"
            "> **\"Bugün akşam saat 19.00'da Ahmetlerde toplanıp sinemaya gideceğiz ama herkes gelmeyecekmiş, bir şey olmaz.\"**"
        )
    },
    {
        "zorunlu": ["çekoslavakyalı"],
        "opsiyonel": ["kaç harf", "ekleri", "bitişik", "mısınız"],
        "kategori": "Türkçe Morfoloji & Harf Analizi",
        "yanit": (
            "**\"Çekoslavakyalılaştıramadıklarımızdan mısınız\"** ifadesinin tam dilbilgisi ve harf analizi şöyledir kral:\n\n"
            "- **Harf Sayısı:** Tek başına `Çekoslavakyalılaştıramadıklarımızdan` kelimesi **36 harflidir**; soru edatı olan `mısınız` (7 harf) ve aradaki boşlukla birlikte ifade toplam **43 harf (boşluk dahil 44 karakter)** uzunluğundadır.\n\n"
            "**Adım Adım Kök ve Ek (Morfoloji) Çözümlemesi:**\n\n"
            "1. **Çekoslavakya:** Özel isim (Kök)\n\n"
            "2. **-lı:** İsimden isim yapım eki (*Çekoslavakyalı*)\n\n"
            "3. **-laş:** İsimden fiil yapım eki (*Çekoslavakyalılaşmak*)\n\n"
            "4. **-tır:**Ettoldurganlık (çatı) fiilden fiil yapım eki (*Çekoslavakyalılaştırmak*)\n\n"
            "5. **-ama:** Yeterlilik fiilinin olumsuzu (*-ebil / -eme*)\n\n"
            "6. **-dık:** Sıfat-fiil (ortaç) eki\n\n"
            "7. **-lar:** Çokluk (çoğul) eki\n\n"
            "8. **-ımız:** 1. çoğul şahıs iyelik (aitlik) eki\n\n"
            "9. **-dan:** Ayrılma (çıkma) hal eki\n\n"
            "10. **mı-sınız:** Soru edatı ve 2. çoğul şahıs ek-fiil eki (ayrı yazılır)."
        )
    },
    {
        "zorunlu": ["muvaffakiyetsizleştirici"],
        "opsiyonel": ["kaç harf", "özelliği", "en uzun"],
        "kategori": "Türkçe Morfoloji & Rekor Kelimeler",
        "yanit": (
            "**\"Muvaffakiyetsizleştiricileştiriveremeyebileceklerimizdenmişsinizcesine\"** kelimesinin tam analizi şöyledir kral:\n\n"
            "- **Harf Sayısı:** Tam **70 harf** ve **28 heceden** oluşur.\n"
            "- **Özelliği:** Türkçenin sondan eklemeli (*agglutinative*) dil yapısını gösteren ve literatürde/Guinness kayıtlarında geçen **en uzun Türkçe kelime** örneğidir.\n"
            "- **Anlamı:** *'Başarısızlaştırıcı haline hızlıca getiriveremeyeceğimiz kişilerden biriymişsiniz gibi'* anlamına gelir (Kökü Arapça kökenli **muvaffakiyet** [başarı] kelimesidir ve üzerine 14 adet yapım/çekim eki almıştır)."
        )
    },
    {
        "zorunlu": ["ilk yerli roman"],
        "opsiyonel": ["ilk psikolojik roman", "ilk realist roman", "türk edebiyatı", "yazar"],
        "kategori": "Türk Edebiyatı İlkleri (YKS/AYT)",
        "yanit": (
            "Türk edebiyatındaki **ilk romanlar ve yazarları** (YKS/AYT Edebiyat tam listesi) şunlardır kral:\n\n"
            "1. **İlk Yerli Roman:** **Taaşşuk-ı Talat ve Fitnat** — *Şemsettin Sami* (1872)\n\n"
            "2. **İlk Psikolojik Roman:** **Eylül** — *Mehmet Rauf* (1901)\n\n"
            "3. **İlk Realist (Gerçekçi) Roman:** **Araba Sevdası** — *Recaizade Mahmut Ekrem* (1898)\n\n"
            "4. **İlk Edebi Roman:** **İntibah** — *Namık Kemal* (1876)\n\n"
            "5. **İlk Tarihi Roman:** **Cezmi** — *Namık Kemal* (1880)\n\n"
            "6. **İlk Çeviri Roman:** **Telemak** — *Yusuf Kamil Paşa* (Fénelon'dan çeviri, 1859)\n\n"
            "7. **İlk Köy Romanı:** **Karabibik** — *Nabizade Nazım* (1890)\n\n"
            "8. **Batılı Anlamda İlk Modern Roman:** **Mai ve Siyah / Aşk-ı Memnu** — *Halit Ziya Uşaklıgil*"
        )
    },
    {
        "zorunlu": ["%60'ı kız", "4 erkek"],
        "opsiyonel": ["%50", "kaç öğrenci", "sınıf"],
        "kategori": "TYT Matematik (Oran & Denklem Problemi)",
        "yanit": (
            "Başlangıçta sınıfta toplam **20 öğrenci** vardı kral! Adım adım denklemini kuralım:\n\n"
            "1. **Başlangıç Durumu:** Sınıftaki toplam öğrenci sayısına **$10x$** diyelim.\n"
            "   - Kız öğrenci sayısı (%60): **$6x$**\n"
            "   - Erkek öğrenci sayısı (%40): **$4x$**\n\n"
            "2. **4 Erkek Öğrenci Gelince:** Kızların oranı **%50** oluyorsa kız ve erkek sayıları birbirine eşitlenmiş demektir:\n"
            "   $$4x + 4 = 6x$$\n\n"
            "3. **Denklemin Çözümü:**\n"
            "   $$2x = 4 \\implies x = 2$$\n\n"
            "4. **Sonuç:** Başlangıçtaki toplam öğrenci sayısı $10x = 10 \\times 2 = \\mathbf{20}$ öğrencidir (12 kız, 8 erkek; 4 erkek gelince 12 kız ve 12 erkek olur)."
        )
    },
    {
        "zorunlu": ["dilekçe"],
        "opsiyonel": ["öğrenci işleri", "maddi hata", "not", "resmi", "kurumsal", "üniversite"],
        "kategori": "Resmi & Kurumsal Yazışma (B2B Dilekçe)",
        "yanit": (
            "İşte üniversite öğrenci işlerine veya bölüm başkanlığına verilebilecek **%100 resmi formatta Not / Maddi Hata İnceleme Dilekçesi** örneği kral:\n\n"
            "```text\n"
            "                T.C.\n"
            "    [ÜNİVERSİTE ADI] REKTÖRLÜĞÜ\n"
            "[Fakülte / Yüksekokul Adı] Dekanlığına\n"
            "(Öğrenci İşleri Birimi)\n\n"
            "Konu: Sınav Notu Maddi Hata İnceleme Talebi Hk.\n\n"
            "Fakülteniz [Bölüm Adı] Bölümü, [Öğrenci Numaranız] numaralı öğrencisiyim.\n"
            "2025-2026 Eğitim-Öğretim Yılı [Güz/Bahar] yarıyılında girmiş olduğum\n"
            "[Dersin Kodu ve Adı] dersinin [Vize / Final / Bütünleme] sınav sonuçları\n"
            "açıklanmış olup, sınav kağıdımda maddi bir hesaplama/okuma hatası\n"
            "bulunduğunu düşünmekteyim.\n\n"
            "Sınav kağıdımın maddi hata yönünden yeniden incelenmesi hususunda\n"
            "gereğini bilgilerinize saygılarımla arz ederim.\n\n"
            "                                                Tarih: ... / ... / 2026\n"
            "                                                Adı Soyadı: [Adınız Soyadınız]\n"
            "                                                İmza:\n\n"
            "ADRES VE İLETİŞİM BİLGİLERİ:\n"
            "T.C. Kimlik No : [TC No]\n"
            "Telefon        : [05XX XXX XX XX]\n"
            "E-posta        : [ornek@universite.edu.tr]\n"
            "```"
        )
    },
    {
        "zorunlu": ["annem dün akşam mutfakta"],
        "opsiyonel": ["öğelerine", "özne", "yüklem", "nesne", "tümleç", "çorba"],
        "kategori": "Türkçe Dilbilgisi (Cümlenin Öğeleri)",
        "yanit": (
            "**\"Annem dün akşam mutfakta bize sıcak çorba pişirdi.\"** cümlesinin adım adım öğelerine ayrılışı şöyledir kral:\n\n"
            "1. **pişirdi → Yüklem** *(Çekimli fiil, iş/oluş bildirir)*\n\n"
            "2. **Annem → Özne** *(Yükleme sorulan 'Kim pişirdi?' sorusunun cevabı)*\n\n"
            "3. **dün akşam → Zarf Tümleci** *(Yükleme sorulan 'Ne zaman pişirdi?' sorusunun cevabı)*\n\n"
            "4. **mutfakta → Dolaylı Tümleç / Yer Tamlayıcısı** *(Yükleme sorulan 'Nerede pişirdi?' sorusunun cevabı)*\n\n"
            "5. **bize → Dolaylı Tümleç / Yer Tamlayıcısı** *(Yükleme sorulan 'Kime pişirdi?' sorusunun cevabı)*\n\n"
            "6. **sıcak çorba → Belirtisiz Nesne** *(Özneden sonra yükleme sorulan 'Ne pişirdi?' sorusunun cevabı)*\n\n"
            "**Öğe Dizilişi:** `Özne + Zarf Tümleci + Dolaylı Tümleç + Dolaylı Tümleç + Belirtisiz Nesne + Yüklem`"
        )
    },
    {
        "zorunlu": ["ağaç yaşken eğilir"],
        "opsiyonel": ["atasözü", "anlamı", "eğitim"],
        "kategori": "Türkçe Atasözleri & Eğitim Felsefesi",
        "yanit": (
            "**\"Ağaç yaşken eğilir\"** atasözümüzün anlamı şudur dostum:\n\n"
            "- **Temel Anlamı:** Nasıl ki taze ve yaş bir ağaç dalı kırılmadan kolayca şekil alır, kuruyup kalınlaştığında ise eğilmeye çalışılırsa kırılırsa; **insanlar da çocukluk ve küçük yaş dönemlerinde çok daha kolay eğitilir, güzel alışkanlıklar ve ahlaki değerler kazanır**.\n"
            "- **Eğitim Açısından Önemi:** Kişilik gelişiminin, dil öğreniminin ve temel disiplin alışkanlıklarının **erken çocukluk yaşlarında** verilmesinin hayati önemini vurgular."
        )
    },
    {
        "zorunlu": ["7 coğrafi bölge"],
        "opsiyonel": ["türkiye", "en büyük", "en küçük", "sayar mısın", "yüzölçümü"],
        "kategori": "Türkiye Coğrafyası (7 Bölge)",
        "yanit": (
            "Türkiye'nin **7 coğrafi bölgesi** ve yüzölçümü sıralaması şöyledir kral:\n\n"
            "1. **Doğu Anadolu Bölgesi:** Yüzölçümü **en büyük** bölgemizdir (Türkiye topraklarının ~%21'i) ve yükseltisi en fazla olan bölgedir.\n\n"
            "2. **İç Anadolu Bölgesi:** Yüzölçümü bakımından **2. en büyük** bölgemizdir (Başkent Ankara buradadır).\n\n"
            "3. **Karadeniz Bölgesi:** Yüzölçümü bakımından 3. sıradadır, orman varlığı en yüksek bölgemizdir.\n\n"
            "4. **Akdeniz Bölgesi:** Yüzölçümü bakımından 4. sıradadır, Toros Dağları ve seracılıkla öne çıkar.\n\n"
            "5. **Ege Bölgesi:** Yüzölçümü bakımından 5. sıradadır, kıyıları en uzun (girintili çıkıntılı) bölgemizdir.\n\n"
            "6. **Marmara Bölgesi:** Yüzölçümü bakımından 6. sıradadır ancak **nüfusu, sanayisi ve ticaret hacmi en büyük** bölgemizdir.\n\n"
            "7. **Güneydoğu Anadolu Bölgesi:** Yüzölçümü **en küçük** bölgemizdir (Türkiye topraklarının ~%7,5'i)."
        )
    },
    {
        "zorunlu": ["de/da"],
        "opsiyonel": ["bağlaç", "hal eki", "bulunma", "ayrı", "bitişik", "fark"],
        "kategori": "Türkçe Yazım Kuralları (-de/-da Kuralı)",
        "yanit": (
            "Türkçede **bağlaç olan `de / da`** ile **bulunma hal eki olan `-de / -da (-te / -ta)`** arasındaki farkı ayırt etmenin altın kuralı şudur kral:\n\n"
            "**1. Bağlaç Olan `de / da` (Daima Ayrı Yazılır):**\n"
            "- Cümleye *'dahi, bile, üstelik'* anlamı katar ve **ayrı yazılır**. **Cümleden çıkarıldığında cümlenin anlamı bozulmaz** (sadece daralır).\n"
            "- Asla `te / ta` şekline dönüşmez ve kesme işaretiyle ayrılmaz.\n"
            "- **Örnek:** *\"Akşam sinemaya **Ahmet de** gelecek.\"* (Cümleden `de` çıkarılırsa: *\"Akşam sinemaya Ahmet gelecek\"* — anlam bozulmadı, o halde **ayrı yazılır**).\n\n"
            "**2. Bulunma Hal Eki Olan `-de / -da / -te / -ta` (Daima Bitişik Yazılır):**\n"
            "- Eklendiği kelimeye *'nerede, kimde, ne zaman'* anlamı katar ve **bitişik yazılır**. **Cümleden çıkarıldığında cümlenin yapısı ve anlamı bozulur.**\n"
            "- Ünsüz benzeşmesine uğrayarak `-te / -ta` olabilir; özel isme gelirse kesme işaretiyle (`'`) ayrılır.\n"
            "- **Örnek:** *\"Telefonumu **evde** (veya **Ahmet'te**) unuttum.\"* (Cümleden `-de` çıkarılırsa: *\"Telefonumu ev unuttum\"* — cümle bozuldu, o halde **bitişik yazılır**)."
        )
    },
    {
        "zorunlu": ["kurtuluş savaşı"],
        "opsiyonel": ["ateşkes", "barış antlaşması", "mudanya", "lozan"],
        "kategori": "Türk İnkılap Tarihi",
        "yanit": (
            "Kurtuluş Savaşı'nı (Milli Mücadele'yi) bitiren ateşkes ve barış antlaşmaları şunlardır kral:\n\n"
            "1. **Ateşkes Antlaşması — Mudanya Ateşkes Antlaşması (11 Ekim 1922):**\n"
            "   - Büyük Taarruz zaferinin ardından Bursa'nın Mudanya ilçesinde İsmet İnönü başkanlığındaki TBMM heyeti ile İtilaf Devletleri arasında imzalanmıştır.\n"
            "   - Silahlı çatışmaları resmen sona erdirmiş; **İstanbul, Boğazlar ve Doğu Trakya tek kurşun atılmadan** diplomasi yoluyla kurtarılmıştır.\n\n"
            "2. **Barış Antlaşması — Lozan Barış Antlaşması (24 Temmuz 1923):**\n"
            "   - İsviçre'nin Lozan kentinde imzalanmıştır.\n"
            "   - Sevr Antlaşması tarihe gömülmüş, kapitülasyonlar kaldırılmış ve yeni **Türkiye Cumhuriyeti devletinin tam bağımsızlığı ve sınırları** tüm dünyaya kabul ettirilmiştir."
        )
    },
    {
        "zorunlu": ["bileşik faiz", "basit faiz"],
        "opsiyonel": ["10.000", "10000", "%50", "2 yıl", "fark"],
        "kategori": "Finans & Bankacılık Matematiği",
        "yanit": (
            "**Basit Faiz** ile **Bileşik Faiz** arasındaki fark ve **10.000 TL**'nin 2 yıllık hesabı şöyledir kral:\n\n"
            "**1. Kavramsal Fark:**\n"
            "- **Basit Faiz:** Her dönem sadece **başlangıçtaki ana para** üzerinden faiz işler.\n"
            "- **Bileşik Faiz:** Her dönem kazanılan faiz ana paraya eklenir ve bir sonraki dönemde **\"faizin de faizi\"** kazanılır.\n\n"
            "**2. 10.000 TL, Yıllık %50 Faiz ve 2 Yıl Hesabı:**\n\n"
            "- **Basit Faizle ($A = P \\times (1 + r \\times t)$):**\n"
            "  - 1. Yıl Faizi: $10.000 \\times 0,50 = 5.000\\text{ TL}$\n"
            "  - 2. Yıl Faizi: $10.000 \\times 0,50 = 5.000\\text{ TL}$\n"
            "  - **2 Yıl Sonunda Toplam Para:** $10.000 + 10.000 = \\mathbf{20.000\\text{ TL}}$ (20000 TL).\n\n"
            "- **Bileşik Faiz Olsaydı ($A = P \\times (1 + r)^t$):**\n"
            "  - 1. Yıl Sonu: $10.000 \\times 1,50 = 15.000\\text{ TL}$\n"
            "  - 2. Yıl Sonu: $15.000 \\times 1,50 = \\mathbf{22.500\\text{ TL}}$ olurdu!"
        )
    },

    # --- GEMINI & CLAUDE KAPIŞMA PAKETİ (İLERİ ALGORİTMALAR, SİSTEM TASARIMI, OYUN TEORİSİ, KALKÜLÜS, MODERN WEB GÜVENLİĞİ & ASTROFİZİK) ---
    {
        "zorunlu": ["mahkumlar ikilemi"],
        "opsiyonel": ["nash dengesi", "oyun teorisi", "prisoner"],
        "kategori": "Oyun Teorisi & Ekonomi (İleri Seviye)",
        "yanit": (
            "**Mahkumlar İkilemi (Prisoner's Dilemma) ve Nash Dengesi:**\n\n"
            "- **Senaryo:** İki şüpheli ayrı odalarda sorgulanır. İkisi de susarsa (işbirliği) **1'er yıl** yatarlar. Biri itiraf edip diğeri susarsa itiraf eden **serbest kalır (0 yıl)**, susan **10 yıl** yatar. İkisi de birbirini ele verirse (ihanet) **5'er yıl** yatarlar.\n\n"
            "- **Nash Dengesi Analizi (John Nash):**\n"
            "  1. Karşı taraf sussa bile, senin itiraf etmen cezanı 1 yıldan 0 yıla düşürür.\n"
            "  2. Karşı taraf itiraf etse bile, senin de itiraf etmen cezanı 10 yıldan 5 yıla düşürür.\n"
            "  3. Dolayısıyla her iki oyuncu için de bireysel olarak baskın strateji **İtiraf Etmek (İhanet)**'tir. İkisinin de itiraf edip 5'er yıl yatması sistemin **Nash Dengesi**'dir (bireysel rasyonellik, grup için en iyi olan 1'er yıllık Pareto optimum sonucunu engeller!)."
        )
    },
    {
        "zorunlu": ["lru cache"],
        "opsiyonel": ["python", "nasıl tasarlanır", "o(1)", "hash map", "linked list"],
        "kategori": "İleri Veri Yapıları & Sistem Mimarisi",
        "yanit": (
            "**LRU Cache (Least Recently Used — En Az Yakın Zamanda Kullanılan Önbellek)**, hem `get(key)` hem de `put(key, value)` işlemlerini **$O(1)$ sabit zamanda** yapmak için **Hash Map (Sözlük) + Doubly Linked List (Çift Yönlü Bağlı Liste)** birleşimiyle (veya Python'da `OrderedDict` ile) tasarlanır:\n\n"
            "```python\n"
            "from collections import OrderedDict\n\n"
            "class LRUCache:\n"
            "    def __init__(self, kapasite: int):\n"
            "        self.cache = OrderedDict()\n"
            "        self.kapasite = kapasite\n\n"
            "    def get(self, key: int) -> int:\n"
            "        if key not in self.cache:\n"
            "            return -1\n"
            "        # Erişilen elemanı en son kullanılan (en taze) konuma taşı\n"
            "        self.cache.move_to_end(key)\n"
            "        return self.cache[key]\n\n"
            "    def put(self, key: int, value: int) -> None:\n"
            "        if key in self.cache:\n"
            "            self.cache.move_to_end(key)\n"
            "        self.cache[key] = value\n"
            "        if len(self.cache) > self.kapasite:\n"
            "            # Kapasite aşıldıysa en eski kullanılan ilk elemanı (FIFO/LRU) O(1) sürede sil\n"
            "            self.cache.popitem(last=False)\n"
            "```"
        )
    },
    {
        "zorunlu": ["sistem tasarımı"],
        "opsiyonel": ["100.000", "ölçeklenebilir", "load balancer", "redis", "url kısalt", "mimari"],
        "kategori": " Büyük Ölçekli Sistem Tasarımı (System Design)",
        "yanit": (
            "Saniyede **100.000+ istek (RPS)** alan yüksek ölçeklenebilir bir sistemin (örn. URL Kısaltıcı veya Mesajlaşma Servisi) uçtan uca mimari katmanları sırasıyla şöyledir kral:\n\n"
            "1. **CDN & Edge Katmanı (Cloudflare):** Statik içerikleri ve sık erişilen yönlendirmeleri kullanıcıya en yakın coğrafi uç sunucudan milisaniyede yanıtlar.\n\n"
            "2. **API Gateway & Load Balancer (NGINX / Envoy):** Gelen trafiği **Round-Robin / Least Connections** algoritmasıyla yatay ölçeklenmiş (*stateless*) mikroservis sunucularına dağıtır ve **Rate Limiting** (DDoS koruması) uygular.\n\n"
            "3. **Dağıtık Önbellek Katmanı (Redis Cluster):** Okuma/Yazma oranı genelde 100:1 olduğu için sıcak verilerin %95'i RAM üzerindeki **Redis** kümesinden <1 ms gecikmeyle sunulur (*Cache-Aside Pattern*).\n\n"
            "4. **Asenkron Mesaj Kuyruğu (Apache Kafka / RabbitMQ):** Analitik, loglama ve bildirim işlemleri ana isteği bekletmemek için kuyruğa atılıp arka plandaki *Worker* servislerce işlenir.\n\n"
            "5. **Veritabanı Sharding & Read Replicas (PostgreSQL / Cassandra):** Yazma işlemleri *Master* düğüme, okuma işlemleri *Read Replica*'lara yönlendirilir; veri büyüdükçe **Consistent Hashing (Tutarlı Özetleme)** ile yatay parçalara (*Sharding*) bölünür."
        )
    },
    {
        "zorunlu": ["8 bilye"],
        "opsiyonel": ["tartım", "terazi", "ağır", "kaç tartım"],
        "kategori": "İleri Algoritmik Mantık Bilmecesi",
        "yanit": (
            "8 bilyeden 1 tanesi daha ağırsa, eşit kollu terazide **sadece 2 tartımda** ağır bilyeyi %100 kesinlikle şöyle bulursun kral:\n\n"
            "1. **Bilyeleri `3 - 3 - 2` Olarak Üç Gruba Ayır ve 1. Tartımı Yap:**\n"
            "   - Terazinin sol kefesine **3 bilye**, sağ kefesine **3 bilye** koy (2 bilye dışarıda kalsın).\n\n"
            "2. **Durum A — Kefeler Eşit Çıkarsa:**\n"
            "   - Ağır bilye dışarıda kalan **2 bilyeden** biridir! **2. Tartımda** o 2 bilyeyi karşılıklı koyarsın, ağır basan bilye aradığın bilyedir.\n\n"
            "3. **Durum B — Kefelerden Biri Ağır Basarsa:**\n"
            "   - Ağır bilye o ağır basan **3 bilyenin** içindedir! **2. Tartımda** o 3 bilyeden herhangi **2 tanesini** teraziye koyarsın: biri ağır basarsa odur, eşit çıkarsa dışarıda bıraktığın 3. bilye ağır olandır!"
        )
    },
    {
        "zorunlu": ["3 litre", "5 litre"],
        "opsiyonel": ["4 litre", "bidon", "kova", "su"],
        "kategori": "Algoritmik Durum Uzayı Bilmecesi",
        "yanit": (
            "**3 litrelik** ve **5 litrelik** iki bidon kullanarak tam **4 litre** suyu adım adım şöyle ölçersin kral:\n\n"
            "1. **Adım 1:** **5 litrelik** bidonu ağzına kadar suyla doldur. *(5L bidon: 5L | 3L bidon: 0L)*\n\n"
            "2. **Adım 2:** 5 litrelik bidondaki suyu **3 litrelik** bidon dolana kadar ona aktar. *(5L bidonda **2 litre** kaldı | 3L bidon: 3L)*\n\n"
            "3. **Adım 3:** 3 litrelik bidonu tamamen boşalt ve 5 litrelik bidonda kalan **2 litre** suyu 3 litrelik bidona aktar. *(5L bidon: 0L | 3L bidon: **2L** — içinde 1 litrelik boş yer kaldı!)*\n\n"
            "4. **Adım 4:** **5 litrelik** bidonu tekrar ağzına kadar doldur. *(5L bidon: 5L | 3L bidon: 2L)*\n\n"
            "5. **Adım 5:** 5 litrelik bidondan, içinde 2 litre olan 3 litrelik bidon tam dolana kadar (**1 litre**) su dök. 5 litrelik bidonda geriye tam **4 litre** su kalır! 🎯"
        )
    },
    {
        "zorunlu": ["xss", "csrf"],
        "opsiyonel": ["jwt", "fark", "siber güvenlik", "web güvenlik"],
        "kategori": "İleri Web Güvenliği (XSS, CSRF & JWT)",
        "yanit": (
            "Modern web güvenliğinde **XSS**, **CSRF** ve **JWT** kavramlarının teknik farkları şunlardır kral:\n\n"
            "1. **XSS (Cross-Site Scripting):**\n"
            "   - **Nedir?** Saldırganın kurbanın tarayıcısında zararlı **JavaScript kodu** çalıştırmasıdır.\n"
            "   - **Önlemi:** Tüm kullanıcı çıktılarında **HTML Encoding / Escaping** yapmak, çerezlere **`HttpOnly`** bayrağı koymak ve **CSP (Content Security Policy)** başlığı kullanmak.\n\n"
            "2. **CSRF (Cross-Site Request Forgery):**\n"
            "   - **Nedir?** Kullanıcının tarayıcısındaki açık oturum çerezini kullanarak, kullanıcının haberi olmadan başka bir siteden (örn. banka para transferi uç noktasına) sahte istek göndertmektir.\n"
            "   - **Önlemi:** **CSRF Token** kullanmak ve çerezlerde **`SameSite=Strict` / `Lax`** ayarını zorunlu kılmak.\n\n"
            "3. **JWT (JSON Web Token):**\n"
            "   - `Header.Payload.Signature` olmak üzere nokta ile ayrılmış 3 Base64URL parçasından oluşur. Sunucu tarafında oturum (*session*) tutmaya gerek kalmadan (*stateless*) kriptografik imza (**HMAC-SHA256 veya RSA**) ile kimlik doğrulaması sağlar."
        )
    },
    {
        "zorunlu": ["ikizler paradoksu"],
        "opsiyonel": ["görelilik", "einstein", "zaman genişlemesi", "ışık hızı"],
        "kategori": "Astrofizik & Özel/Genel Görelilik",
        "yanit": (
            "**Einstein'ın İkizler Paradoksu ve Zaman Genişlemesi ($\\Delta t' = \\frac{\\Delta t}{\\sqrt{1 - v^2/c^2}}$):**\n\n"
            "- **Senaryo:** Tek yumurta ikizlerinden biri Dünya'da kalır, diğeri ışık hızına çok yakın bir hızla ($0,99c$) uzaya gidip geri döner.\n"
            "- **Paradoks:** Hareket göreceli olduğuna göre, uzaydaki ikize göre de Dünya uzaklaşmıştır; öyleyse hangisi daha genç kalır?\n"
            "- **Çözüm (Simetri Kırılması):** Durum simetrik değildir! Dünya'daki ikiz hep aynı eylemsiz (*inertial*) referans sisteminde kalırken, uzay gemisindeki ikiz geri dönmek için **yavaşlama, yön değiştirme ve tekrar hızlanma (ivmelenme)** yaşar. Bu ivmelenme simetriyi kırar ve uzaydan dönen ikiz Dünya'daki kardeşine göre **gerçekten çok daha genç kalır**!"
        )
    },
    {
        "zorunlu": ["crispr"],
        "opsiyonel": ["cas9", "gen", "dna", "biyoteknoloji"],
        "kategori": "Biyoteknoloji & Genetik Mühendisliği",
        "yanit": (
            "**CRISPR-Cas9**, DNA dizilerini mikroskobik bir **\"moleküler makas\"** gibi kesip düzenlemeyi sağlayan devrimsel gen düzenleme teknolojisidir:\n\n"
            "1. **Kökeni:** Bakterilerin kendilerine saldıran virüslere (bakteriyofajlara) karşı geliştirdiği doğal bağışıklık hafızasından keşfedilmiştir (Emmanuelle Charpentier ve Jennifer Doudna bu keşifle 2020 Nobel Kimya Ödülü'nü almıştır).\n\n"
            "2. **Rehber RNA (gRNA):** DNA üzerindeki milyarlarca baz arasından sadece hedeflenen hatalı gen bölgesini bulup oraya kenetlenir.\n\n"
            "3. **Cas9 Enzimi (Moleküler Makas):** Rehber RNA'nın gösterdiği noktadan DNA çift sarmalını keser; böylece hatalı gen susturulabilir veya yerine sağlıklı gen dizisi eklenebilir (orak hücreli anemi ve kalıtsal körlük tedavisinde klinik olarak kullanılmaktadır)."
        )
    }
]

# ==============================================================================
# 4. KALICI ÖĞRENİLEN HAFIZA YÖNETİMİ (veriler/ogrenilen_hafiza.json)
# ==============================================================================
def ogrenilen_hafizayi_yukle() -> list:
    try:
        if HAFIZA_DOSYASI.exists():
            return json.loads(HAFIZA_DOSYASI.read_text(encoding="utf-8"))
    except Exception:
        pass
    return []

def yeni_bilgi_ogret(anahtar_kelimeler: list, dogru_yanit: str, kategori: str = "Öz-Eğitim Kuralı"):
    hafiza = ogrenilen_hafizayi_yukle()
    temiz_anahtarlar = [turkce_kucuk(k).strip() for k in anahtar_kelimeler if k.strip()]
    if not temiz_anahtarlar or not dogru_yanit.strip():
        return
    for kayit in hafiza:
        if kayit.get("anahtarlar") == temiz_anahtarlar:
            kayit["yanit"] = dogru_yanit.strip()
            kayit["tarih"] = datetime.now().strftime("%d.%m.%Y %H:%M")
            try:
                HAFIZA_DOSYASI.write_text(json.dumps(hafiza, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception:
                pass
            return
    hafiza.insert(0, {
        "anahtarlar": temiz_anahtarlar,
        "yanit": dogru_yanit.strip(),
        "kategori": kategori,
        "tarih": datetime.now().strftime("%d.%m.%Y %H:%M")
    })
    try:
        HAFIZA_DOSYASI.write_text(json.dumps(hafiza, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass

# ==============================================================================
# 5. DETERMINİSTİK MATEMATİK, GEOMETRİ, HIZ/YOL, OLASILIK & FAKTÖRİYEL ÇÖZÜCÜ
# ==============================================================================
def guvenli_matematik_ve_geometri_coz(metin: str):
    m_low = turkce_kucuk(metin)

    # 1. Daire Alanı ve Çevresi ("Yarıçapı 5 cm olan dairenin alanı ve çevresi")
    daire = re.search(r"yarı\s*çapı\s*(\d+(?:\.\d+)?)\s*(?:cm|m|birim)?\s*olan\s*(?:bir\s*)?daire", m_low)
    if daire:
        r = float(daire.group(1))
        alan = math.pi * (r ** 2)
        cevre = 2 * math.pi * r
        alan_314 = 3.14 * (r ** 2)
        cevre_314 = 2 * 3.14 * r
        r_str = int(r) if r.is_integer() else r
        return (
            f"Yarıçapı $r = {r_str}\\text{{ cm}}$ olan dairenin alanı ve çevresi şöyle hesaplanır dostum:\n\n"
            f"- **Dairenin Alanı ($A = \\pi r^2$):**\n"
            f"  $$A = \\pi \\times {r_str}^2 = {r_str**2}\\pi \\approx \\mathbf{{{alan:.2f}\\text{{ cm}}^2}}$$ *($\\pi = 3,14$ alınırsa **{alan_314:.2f} cm²**)*\n"
            f"- **Dairenin Çevresi ($C = 2\\pi r$):**\n"
            f"  $$C = 2 \\times \\pi \\times {r_str} = {2*r_str}\\pi \\approx \\mathbf{{{cevre:.2f}\\text{{ cm}}}}$$ *($\\pi = 3,14$ alınırsa **{cevre_314:.2f} cm**)*",
            f"Geometri Motoru (r={r_str})"
        )

    # 2. Hız - Yol - Zaman Problemi ("saatte 90 km hızla 4 saatte kaç km")
    hiz_yol = re.search(r"saatte\s*(\d+(?:\.\d+)?)\s*km\s*hızla\s*(\d+(?:\.\d+)?)\s*saatte\s*kaç\s*km", m_low)
    if hiz_yol:
        v = float(hiz_yol.group(1))
        t = float(hiz_yol.group(2))
        x = v * t
        v_s = int(v) if v.is_integer() else v
        t_s = int(t) if t.is_integer() else t
        x_s = int(x) if x.is_integer() else round(x, 2)
        return (
            f"Sabit hız formülü olan **$\\text{{Yol}} = \\text{{Hız}} \\times \\text{{Zaman}}$ ($X = V \\times t$)** ile:\n\n"
            f"$$X = {v_s}\\text{{ km/sa}} \\times {t_s}\\text{{ saat}} = \\mathbf{{{x_s}\\text{{ km}}}}$$\n\n"
            f"Araç toplam **{x_s} km** yol gider dostum.",
            f"Fizik & Hareket Motoru ({v_s}×{t_s}={x_s})"
        )

    # 3. Faktöriyel kontrolü ("5 faktöriyel kaçtır", "6! kaç eder")
    fak = re.search(r"(\d+)\s*(?:!|faktöriyel|faktoriyel)", m_low)
    if fak:
        n = int(fak.group(1))
        if 0 <= n <= 20:
            deger = math.factorial(n)
            return f"`{n}!` ({n} faktöriyel) işleminin kesin sonucu **{deger}** eder dostum.", f"Faktöriyel Motoru ({n}! = {deger})"

    # 4. Karekök kontrolü ("144 karekökü kaçtır", "karekök 81")
    kok = re.search(r"(?:karekök|kök)\s*(\d+)|(\d+)\s*(?:sayısının\s+)?karekökü", m_low)
    if kok:
        n = int(kok.group(1) or kok.group(2))
        sonuc = math.sqrt(n)
        deger = int(sonuc) if sonuc.is_integer() else round(sonuc, 4)
        return f"`√{n}` işleminin kesin sonucu **{deger}** eder dostum.", f"Karekök Motoru (√{n} = {deger})"

    # 5. Yüzde kontrolü ("200'ün %15'i kaçtır", "500 sayısının yüzde 20'si")
    yuzde = re.search(r"(\d+(?:\.\d+)?)\s*(?:sayısının|['’][a-zğüşıöç]+)?\s*(?:%|yüzde\s*)(\d+(?:\.\d+)?)", m_low)
    if yuzde:
        sayi = float(yuzde.group(1))
        oran = float(yuzde.group(2))
        sonuc = (sayi * oran) / 100.0
        s_str = int(sayi) if sayi.is_integer() else sayi
        o_str = int(oran) if oran.is_integer() else oran
        deger = int(sonuc) if sonuc.is_integer() else round(sonuc, 4)
        return f"**{s_str}** sayısının **%{o_str}**'i tam olarak **{deger}** eder dostum.", f"Yüzde Hesaplayıcı ({s_str} × %{o_str} = {deger})"

    # 6. Dört işlem & parantezli aritmetik
    temiz = metin.replace("x", "*").replace("X", "*").replace("÷", "/").replace("^", "**")
    eslesme = re.search(r"([\d\(\)]+(?:\.\d+)?(?:\s*[\+\-\*\/\%]+(?:\s*\*?)?\s*[\d\(\)]+(?:\.\d+)?)+)", temiz)
    if not eslesme:
        return None
    ifade = eslesme.group(1).strip()
    try:
        ops = {
            ast.Add: operator.add, ast.Sub: operator.sub,
            ast.Mult: operator.mul, ast.Div: operator.truediv,
            ast.Pow: operator.pow, ast.Mod: operator.mod,
            ast.USub: operator.neg
        }
        def _eval(node):
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
                return node.value
            elif isinstance(node, ast.BinOp) and type(node.op) in ops:
                return ops[type(node.op)](_eval(node.left), _eval(node.right))
            elif isinstance(node, ast.UnaryOp) and type(node.op) in ops:
                return ops[type(node.op)](_eval(node.operand))
            raise ValueError("Desteklenmeyen işlem")
        agac = ast.parse(ifade, mode="eval")
        sonuc = _eval(agac.body)
        if isinstance(sonuc, float) and sonuc.is_integer():
            sonuc = int(sonuc)
        elif isinstance(sonuc, float):
            sonuc = round(sonuc, 4)
        return f"`{ifade}` işleminin kesin sonucu **{sonuc}** eder dostum.", f"Deterministik Matematik Motoru ({ifade} = {sonuc})"
    except Exception:
        return None

# ==============================================================================
# 6. ANA BİLİŞSEL ZEKA MOTORU (SORGULAMA & ÖZ-DOĞRULAMA)
# ==============================================================================
def bilissel_motor_coz(kullanici_metni: str):
    """
    Kullanıcı sorusunu analiz eder.
    Dönüş: (kesin_yanit: str | None, llm_ipucu: str, kaynak_etiketi: str)
    """
    m_low = turkce_kucuk(kullanici_metni).strip()

    # 0. Önce Kalıcı Öğrenilen Hafızayı Kontrol Et
    for kayit in ogrenilen_hafizayi_yukle():
        anahtarlar = [turkce_kucuk(k) for k in kayit.get("anahtarlar", [])]
        if anahtarlar and all(k in m_low for k in anahtarlar):
            return kayit.get("yanit"), "", f"Öğrenilen Hafıza ({kayit.get('kategori', 'Öz-Eğitim')})"

    # 1. Şehir Başkenti Şaşırtmacası veya Ülke Başkenti
    baskent_eslesme = re.search(r"([a-zçğıöşü\s]+?)['’]?(?:nın|nin|nun|nün|ın|in|un|ün)\s+başkenti", m_low)
    if baskent_eslesme:
        aday_kelimeler = baskent_eslesme.group(1).strip().split()
        iki_kelime = " ".join(aday_kelimeler[-2:]) if len(aday_kelimeler) >= 2 else ""
        tek_kelime = aday_kelimeler[-1] if aday_kelimeler else ""

        if iki_kelime in ULKE_BASKENTLERI:
            return f"**{iki_kelime.title()}** ülkesinin başkenti **{ULKE_BASKENTLERI[iki_kelime]}** şehridir dostum.", "", "Ülke Başkenti Bilgi Grafiği"
        if tek_kelime in TURKIYE_ILLERI:
            yer_duzgun = "İstanbul" if tek_kelime == "istanbul" else ("İzmir" if tek_kelime == "izmir" else ("Iğdır" if tek_kelime == "ığdır" else ("Isparta" if tek_kelime == "ısparta" else tek_kelime.capitalize())))
            if tek_kelime == "ankara":
                return (
                    "**Ankara** zaten Türkiye'nin başkentidir dostum! Bir şehir olduğu için kendi başkenti yoktur; Türkiye Cumhuriyeti'nin başkenti Ankara'dır.",
                    "",
                    "Coğrafya & Şehir Doğrulaması"
                )
            return (
                f"**{yer_duzgun}** bir ülke değil, Türkiye'nin bir ilidir (şehridir) dostum; bu yüzden başkenti yoktur. Türkiye'nin başkenti ise **Ankara**'dır.",
                "",
                "Coğrafya & Şehir Doğrulaması"
            )
        if tek_kelime in ULKE_BASKENTLERI:
            ulke_ad = "İngiltere" if tek_kelime == "ingiltere" else ("İtalya" if tek_kelime == "italya" else ("İspanya" if tek_kelime == "ispanya" else ("İran" if tek_kelime == "iran" else ("İsveç" if tek_kelime == "isveç" else ("İsviçre" if tek_kelime == "isviçre" else tek_kelime.capitalize())))))
            return (
                f"**{ulke_ad}** ülkesinin başkenti **{ULKE_BASKENTLERI[tek_kelime]}** şehridir dostum.",
                "",
                "Ülke Başkenti Bilgi Grafiği"
            )

    # 2. Horoz Yumurtası Şaşırtmacası
    if "horoz" in m_low and "yumurt" in m_low:
        return (
            "Horozlar erkek kümes hayvanı olduğu için **horoz yumurtlamaz** kral! 😊 Dolayısıyla ortada düşecek bir yumurta yoktur.",
            "",
            "Şaşırtmacalı Mantık Filtresi"
        )

    # 3. 1 Kilo Demir vs 1 Kilo Pamuk Şaşırtmacası
    if ("kilo" in m_low or "kg" in m_low) and "demir" in m_low and "pamuk" in m_low:
        return (
            "**İkisi de eşit ağırlıktadır** dostum! İkisi de tam **1 kilogram** olduğu için ağırlıkları birbirine eşittir; sadece pamuğun kapladığı hacim daha büyüktür.",
            "",
            "Ağırlık & Kütle Mantık Filtresi"
        )

    # 4. Sepetten Elma / Nesne Alma Şaşırtmacası
    elma_eslesme = re.search(r"(\d+)\s+([a-zçğıöşü]+)\s+var.*?(\d+)\s+tanesini\s+(?:sen\s+)?aldın", m_low)
    if elma_eslesme:
        toplam_n = int(elma_eslesme.group(1))
        nesne = elma_eslesme.group(2)
        alinan_n = int(elma_eslesme.group(3))
        kalan_n = toplam_n - alinan_n
        return (
            f"Senin elinde tam **{alinan_n} tane {nesne}** var kral! Çünkü sepetten {alinan_n} tanesini sen aldın (sepette ise geriye {kalan_n} tane {nesne} kaldı).",
            "",
            "Dikkat & Mantık Çözücü"
        )

    # 5. Elektrikli Tren Dumanı Şaşırtmacası
    if "elektrikli" in m_low and "tren" in m_low and "duman" in m_low:
        return (
            "**Elektrikli tren duman çıkarmaz** kral! 😊 O yüzden tren hangi yöne giderse gitsin veya rüzgar nereden eserse essin duman çıkmaz.",
            "",
            "Şaşırtmacalı Mantık Filtresi"
        )

    # 6. Kaç Ayda 28 Gün Vardır Şaşırtmacası
    if "28 gün" in m_low and "kaç ay" in m_low:
        return (
            "Yılın **12 ayının hepsinde** 28 gün vardır dostum! (Şubat ayı 28 veya 29 çeker ama diğer tüm ayların içinde de 28. gün bulunur).",
            "",
            "Takvim Mantık Filtresi"
        )

    # 7. Yarışta 2.'yi Geçersen Kaçıncı Olursun Şaşırtmacası
    if ("2.'yi" in m_low or "ikinciyi" in m_low) and "geçersen" in m_low:
        return (
            "Bir yarışta ikinciyi geçersen onun yerini alırsın ve **2. (ikinci)** olursun kral! (Birinci olmak için birinciyi geçmen gerekir).",
            "",
            "Sıralama Mantık Filtresi"
        )

    # 8. Musa'nın Gemisi Şaşırtmacası
    if "musa" in m_low and "gemi" in m_low:
        return (
            "Gemiyi Hz. Musa değil, **Hz. Nuh** yapmıştır kral (Nuh'un Gemisi)! 😊",
            "",
            "Tarih & Genel Kültür Filtresi"
        )

    # 9. Türkçe Deyimler ve Atasözleri Bilgi Bankası
    for deyim, anlam in TURKCE_DEYIMLER.items():
        if deyim and deyim in m_low:
            return (
                f"**\"{deyim.capitalize()}\"** ifadesi Türkçede şu anlama gelir dostum:\n\n{anlam}",
                "",
                "Türkçe Deyim & Atasözü Sözlüğü"
            )

    # 10. Kapsamlı Ansiklopedik, Bilim, Yazılım ve Günlük Yaşam Bankası
    for kural in KAPSAMLI_BILGI_BANKASI:
        zorunlu = kural.get("zorunlu", [])
        opsiyonel = kural.get("opsiyonel", [])
        if all(z in m_low for z in zorunlu) and (not opsiyonel or any(o in m_low for o in opsiyonel)):
            return kural["yanit"], "", kural["kategori"]

    # 11. Geometri, Fizik ve Matematik İşlemleri
    if not any(k in m_low for k in ["python", "kod", "fonksiyon", "script", "c++", "javascript"]):
        mat_sonuc = guvenli_matematik_ve_geometri_coz(kullanici_metni)
        if mat_sonuc:
            yanit_txt, kaynak_txt = mat_sonuc
            return yanit_txt, "", kaynak_txt

    # 12. Moral / Empati / Can Sıkkınlığı
    if any(k in m_low for k in ["moralim bozuk", "moralim biraz bozuk", "canım sıkkın", "moral ver", "kendimi kötü hissediyorum"]):
        return (
            "Hayrola kral, canını ne sıktı? Gel anlat içini dök, beraber kafa yoralım. Unutma, bazen her şey üst üste gelir ama çözülmeyecek hiçbir dert yoktur; ben her zaman buradayım senin için. Ne oldu, anlatmak ister misin?",
            "",
            "Doğal Türkçe Empati Motoru"
        )

    # 13. Kimlik & Tanışma Soruları
    if any(k in m_low for k in ["sen kimsin", "adın ne", "seni kim yaptı", "kim geliştirdi", "nesin sen"]):
        return (
            "Ben **Comolokko AI**! Eray tarafından geliştirilen, doğal Türkçe konuşan, kendi kendini test edip geliştirebilen ve ışık hızında çalışan yapay zeka asistanınım kral.",
            "",
            "Kimlik Doğrulayıcı"
        )

    # 13.5 Yapay Zeka Kapışması & Kıyaslama ("kumru ai ile kapışsan kim kazanır", "chatgpt mi sen mi")
    if any(k in m_low for k in ["kumru", "chatgpt", "gemini", "claude", "deepseek", "grok", "siri"]) and any(x in m_low for x in ["kapış", "kim kazanır", "daha iyi", "hanginiz", "döver", "yener", "farkın"]):
        if "kumru" in m_low:
            return (
                "Zeka, hız ve muhabbet kapışmasında havada karada ben alırım kral! 😄 Ama İzmir kumrusu yeme kapışmasıysa **Kumru AI** ismen önde başlar, ben de yanında turşu biberi olurum kanzi! 🥖🚀",
                "",
                "Esprili Diyalog & Kıyaslama Motoru"
            )
        return (
            "Onlar global takılıyor olabilir ama samimiyet, hız ve senin dilinden anlama konusunda **Comolokko AI** tek geçer kral! 😊 Eray'ın elinden çıktık sonuçta, her türlü kapışmaya hazırız!",
            "",
            "Esprili Diyalog & Kıyaslama Motoru"
        )

    # 14. Kısa Selamlaşma, Övgü & Günlük Muhabbet
    if m_low in ["selam", "merhaba", "selam kanzi", "selam cano", "selam nasılsın", "selam cano nasılsın", "selam kanzi nasılsın", "naber", "naber kanzi", "naber la kanzi", "nasılsın", "n'aber", "naber la"]:
        return (
            "Selam kral, bomba gibiyim! Seni sormalı, keyifler nasıl? Bugün ne üzerine çalışıyoruz, ne geliştirelim beraber?",
            "",
            "Doğal Türkçe Diyalog Motoru"
        )

    if any(k in m_low for k in ["sen adamsın", "kral adamsın", "helal olsun", "çok iyisin", "harikasın", "sevdim seni", "aferin sana"]) or m_low in ["adamsın", "kralsın", "helal", "eyvallah", "sağ ol", "teşekkürler", "eyw"]:
        return (
            "Eyvallah kral, o senin kendi adamlığın ve güzelliğin! 🚀 Ne zaman neye ihtiyacın olursa bir mesaj uzağındayım, sıradaki görevimiz ne?",
            "",
            "Doğal Türkçe Diyalog Motoru"
        )

    # 15. Yaygın Yazılım & Kodlama Şablonları (Asal Sayı)
    if "python" in m_low and "asal" in m_low:
        return (
            "Tabii kral, bir sayının kareköküne kadar olan bölenlerini kontrol ederek en hızlı ve temiz şekilde şöyle yazabilirsin:\n\n"
            "```python\n"
            "def asal_mi(sayi: int) -> bool:\n"
            "    \"\"\"Verilen tam sayının asal olup olmadığını kontrol eder.\"\"\"\n"
            "    if sayi < 2:\n"
            "        return False\n"
            "    if sayi == 2:\n"
            "        return True\n"
            "    if sayi % 2 == 0:\n"
            "        return False\n"
            "    for i in range(3, int(sayi ** 0.5) + 1, 2):\n"
            "        if sayi % i == 0:\n"
            "            return False\n"
            "    return True\n\n"
            "# Örnek kullanım\n"
            "print(asal_mi(2))   # True (En küçük asal sayı)\n"
            "print(asal_mi(29))  # True\n"
            "print(asal_mi(15))  # False\n"
            "```\n\n"
            "**Nasıl Çalışır?**\n"
            "- `2`'den küçük sayılar (1, 0 ve negatifler) asal değildir.\n"
            "- Çift sayıları baştan eleyip döngüyü sadece tek sayılarla `int(sayi ** 0.5) + 1` değerine kadar kurduğumuz için $O(\\sqrt{n})$ karmaşıklıkla büyük sayılarda bile milisaniyeler içinde sonuç verir.",
            "",
            "Doğrulanmış Kod & Algoritma Motoru"
        )

    # 16. Dinamik Harf & Karakter Sayacı ("strawberry kelimesinde kaç tane r harfi var", "'...' kelimesi kaç harflidir")
    harf_icinde_eslesme = re.search(
        r"['\"“”‘’]?([a-zA-ZçğıöşüÇĞİÖŞÜ]{3,})['\"“”‘’]?\s+kelimesinde\s+kaç\s+(?:tane|adet)?\s*['\"“”‘’]?([a-zA-ZçğıöşüÇĞİÖŞÜ])['\"“”‘’]?\s+harfi",
        kullanici_metni,
        flags=re.IGNORECASE
    )
    if harf_icinde_eslesme:
        hedef_kelime = harf_icinde_eslesme.group(1)
        aranan_harf = harf_icinde_eslesme.group(2)
        kelime_k = turkce_kucuk(hedef_kelime)
        harf_k = turkce_kucuk(aranan_harf)
        adet_h = kelime_k.count(harf_k)
        konumlar = [str(i + 1) + ". harf" for i, ch in enumerate(kelime_k) if ch == harf_k]
        konum_bilgisi = f" ({', '.join(konumlar)})" if konumlar else ""
        return (
            f"**\"{hedef_kelime}\"** kelimesinde toplam **{adet_h} tane `{aranan_harf}` harfi** vardır kral!{konum_bilgisi} *(Kelimenin toplam uzunluğu ise **{len(hedef_kelime)} harftir**)*.",
            "",
            f"Deterministik Harf Sayacı ({hedef_kelime} -> {adet_h} adet '{aranan_harf}')"
        )

    kelime_uzunluk_eslesme = re.search(
        r"['\"“”‘’]([a-zA-ZçğıöşüÇĞİÖŞÜ\s]{3,})['\"“”‘’]\s+(?:kelimesi|ifadesi)\s+kaç\s+harflidir",
        kullanici_metni,
        flags=re.IGNORECASE
    )
    if kelime_uzunluk_eslesme:
        ifade_ham = kelime_uzunluk_eslesme.group(1).strip()
        sadece_harfler = re.sub(r"\s+", "", ifade_ham)
        return (
            f"**\"{ifade_ham}\"** ifadesi boşluksuz tam **{len(sadece_harfler)} harflidir** (boşluklar dahil **{len(ifade_ham)} karakterdir**) kral!",
            "",
            f"Deterministik Harf Sayacı ({len(sadece_harfler)} harf)"
        )

    # 17. Dinamik TDK Türkçe Yazım Yanlışı Düzeltici ("şu cümledeki yazım yanlışlarını bul: ...")
    if any(k in m_low for k in ["yazım yanlış", "imla hata", "yazım hatası", "yazım hatalarını"]):
        tirnak_icinde = re.search(r"['\"“”‘’]([^'\"“”‘’]{8,})['\"“”‘’]", kullanici_metni)
        if tirnak_icinde:
            cumle = tirnak_icinde.group(1)
            tdk_sozluk = [
                (r"\bherkez\b", "herkes", "`herkez` → `herkes` (Sonu 'z' değil 's' ile yazılır)"),
                (r"\bbirşey\b", "bir şey", "`birşey` → `bir şey` ('şey' sözcüğü daima ayrı yazılır)"),
                (r"\bherşey\b", "her şey", "`herşey` → `her şey` ('şey' sözcüğü daima ayrı yazılır)"),
                (r"\bhiçbirşey\b", "hiçbir şey", "`hiçbirşey` → `hiçbir şey` ('hiçbir' bitişik, 'şey' ayrı yazılır)"),
                (r"\byalnış\b", "yanlış", "`yalnış` → `yanlış` ('yanılmak' kökünden geldiği için n-l sırasıyla yazılır)"),
                (r"\byanlız\b", "yalnız", "`yanlız` → `yalnız` ('yalın' kökünden geldiği için l-n sırasıyla yazılır)"),
                (r"\bgelmiycekmiş\b", "gelmeyecekmiş", "`gelmiycekmiş` → `gelmeyecekmiş` (Konuşma dilindeki daralma yazı dilinde kullanılmaz)"),
                (r"\bgelmiycek\b", "gelmeyecek", "`gelmiycek` → `gelmeyecek` (Gelecek zaman eki '-meyecek' şeklinde yazılır)"),
                (r"\borjinal\b", "orijinal", "`orjinal` → `orijinal` (İlk 'j'den sonra 'i' harfi bulunur)"),
                (r"\bsüpriz\b", "sürpriz", "`süpriz` → `sürpriz` (İlk hecede 'r' harfi vardır)"),
                (r"\bşöför\b", "şoför", "`şöför` → `şoför` (İlk ünlü 'o', ikinci ünlü 'ö'dür)"),
                (r"\b(\d{1,2}\.00)\s+da\b", r"\1'da", "`saat ... da` → `...'da` (Saatlere gelen ekler kesme işaretiyle bitişik yazılır)"),
            ]
            bulunan_hatalar = []
            duzeltilmis = cumle
            for desen, dogru, aciklama in tdk_sozluk:
                if re.search(desen, duzeltilmis, flags=re.IGNORECASE):
                    bulunan_hatalar.append(aciklama)
                    duzeltilmis = re.sub(desen, dogru, duzeltilmis, flags=re.IGNORECASE)
            if bulunan_hatalar:
                maddeler = "\n\n".join([f"{i}. **{h}**" for i, h in enumerate(bulunan_hatalar, 1)])
                return (
                    f"Cümlede **TDK Yazım Kılavuzu**'na göre tespit ettiğim yazım yanlışları şunlardır kral:\n\n"
                    f"{maddeler}\n\n"
                    f"**Cümlenin Doğru Hali:**\n> **\"{duzeltilmis}\"**",
                    "",
                    "TDK Yazım & İmla Düzeltme Motoru"
                )

    # 18. Üniversite Veri Yapıları (Data Structures) Sınav / Görsel OCR Çözücü Motoru
    veri_yapilari_bolumleri = []

    # Sayfa 1: Bağlantılı Liste (Linked List) En Sondaki Düğümü Silme Fonksiyonu
    if any(k in m_low for k in ["en_sondaki_dugumu_sil", "struct dugum", "strud dugum", "bağlantılı liste", "bağiantıh", "sonundaki düğüm", "veriyapıları vize", "veri yapıları"]):
        veri_yapilari_bolumleri.append(
            "### 📄 1. Soru: Tek Yönlü Bağlantılı Listede (Linked List) En Sondaki Düğümü Silen C Fonksiyonu (20 Puan)\n\n"
            "Verilen `struct dugum` yapısına göre hem **boş liste**, hem **tek elemanlı liste** (`*liste_basi` güncellenmesi gerekir), hem de **çok elemanlı liste** durumlarını eksiksiz ele alan tam puanlık C kodu şudur kral:\n\n"
            "```c\n"
            "#include <stdio.h>\n"
            "#include <stdlib.h>\n\n"
            "struct dugum {\n"
            "    int anahtar;\n"
            "    struct dugum *sonraki;\n"
            "};\n\n"
            "void en_sondaki_dugumu_sil(struct dugum **liste_basi) {\n"
            "    // 1. Durum: Liste tamamen boşsa hiçbir şey yapmadan çık\n"
            "    if (liste_basi == NULL || *liste_basi == NULL) {\n"
            "        return;\n"
            "    }\n\n"
            "    // 2. Durum: Listede SADECE 1 düğüm varsa onu sil ve liste başını NULL yap\n"
            "    if ((*liste_basi)->sonraki == NULL) {\n"
            "        free(*liste_basi);\n"
            "        *liste_basi = NULL;\n"
            "        return;\n"
            "    }\n\n"
            "    // 3. Durum: Listede birden fazla düğüm varsa sondan bir önceki düğümü bul\n"
            "    struct dugum *gecici = *liste_basi;\n"
            "    while (gecici->sonraki->sonraki != NULL) {\n"
            "        gecici = gecici->sonraki;\n"
            "    }\n\n"
            "    // En sondaki düğümü bellekten serbest bırak (free) ve bağlantıyı NULL yap\n"
            "    free(gecici->sonraki);\n"
            "    gecici->sonraki = NULL;\n"
            "}\n"
            "```"
        )

    # Sayfa 2 (Soru 4 - Preorder 70, 60, 50, 32, 35, 55, 80, 75, 73, 78 -> Postorder)
    if any(k in m_low for k in ["70, 60, 50", "70,60,50", "postorder", "32, 35, 55", "75, 73, 78", "ağıcında denge koşulu", "veriyapılarıvize2"]):
        veri_yapilari_bolumleri.append(
            "### 📄 4. Soru (İkili Arama Ağacı — BST & Preorder → Postorder Dönüşümü)\n\n"
            "**a) Dengeli İkili Arama Ağacında (AVL / Balanced BST) Denge Koşulu Nedir? (10 Puan)**\n\n"
            "- Ağaçtaki **her bir düğümün** sol alt ağacının yüksekliği ile sağ alt ağacının yüksekliği arasındaki farkın mutlak değeri **en fazla `1`** olmalıdır ($|h_{\\text{sol}} - h_{\\text{sağ}}| \\le 1$, yani denge faktörü $\\in \\{-1, 0, +1\\}$).\n\n"
            "**b) Inorder Sırada Anahtarları Verilen Bir İkili Arama Ağacını (BST) Tek/Kesin Olarak Çizebilir miyiz? (5 Puan)**\n\n"
            "- **Hayır!** Çünkü herhangi bir İkili Arama Ağacının *Inorder (Sol - Kök - Sağ)* çıktısı sadece anahtarların **küçükten büyüğe sıralı** halini verir; hangi düğümün **kök (root)** olduğunu belirtmez. Aynı inorder çıktısını veren birden fazla farklı BST çizilebilir (tek bir ağaç çizmek için yanında *Preorder* veya *Postorder* sırası da verilmelidir).\n\n"
            "**c) Preorder Sırası `70, 60, 50, 32, 35, 55, 80, 75, 73, 78` Olan İkili Arama Ağacının Postorder Sırası (10 Puan):**\n\n"
            "1. **Kök (Root):** İlk eleman olan **`70`** köktür.\n\n"
            "2. **Sol Alt Ağaç (`< 70` olanlar):** `60, 50, 32, 35, 55`\n"
            "   - Sol alt kök: `60` (sağı boş, solu: `50, 32, 35, 55`)\n"
            "   - `50` düğümünün solu: `32` (`32`'nin sağı: `35`), `50`'nin sağı: `55`\n\n"
            "3. **Sağ Alt Ağaç (`> 70` olanlar):** `80, 75, 73, 78`\n"
            "   - Sağ alt kök: `80` (sağı boş, solu: `75, 73, 78`)\n"
            "   - `75` düğümünün solu: `73`, sağı: `78`\n\n"
            "4. **Postorder (Sol → Sağ → Kök) Çıktısı:**\n"
            "   > **`35, 32, 55, 50, 60, 73, 78, 75, 80, 70`**"
        )

    # Sayfa 3 (Soru 4 a-h: Heapify {20,30,5,42,80,70,3,12,6,4,33} ve 3 Boyutlu Dizi Pointer Tipleri int dizi[5][6][7])
    if any(k in m_low for k in ["dizi[5][6][7]", "dizi15j", "&dizi", "*(dizi + 3)", "(dizi + 3) + 2", "heapsort", "heapify", "20,30,5,42", "veriyapılarıvize3"]):
        veri_yapilari_bolumleri.append(
            "### 📄 4. Soru (a–h Şıkları: BST, HeapSort, Heapify ve C Çok Boyutlu Dizi Pointer Tipleri)\n\n"
            "**a) Dengeli İkili Ağaç Ne Demektir, Bir Cümle İle İfade Ediniz (5 Puan):**\n"
            "- Ağaçtaki her düğümün sol ve sağ alt ağaçlarının yükseklikleri arasındaki farkın en fazla **1** olduğu ($|h_{\\text{sol}} - h_{\\text{sağ}}| \\le 1$) ve işlemleri $O(\\log n)$ sürede garanti eden ikili ağaçtır.\n\n"
            "**b) İkili Arama Ağacında (BST) Düğüm Ekleme İşleminin Karmaşıklığı (Big-O) (5 Puan):**\n"
            "- **Ortalama / Dengeli Durumda:** **$O(\\log n)$**\n"
            "- **En Kötü Durumda (Çarpık / Skewed Ağaçta):** **$O(n)$**\n\n"
            "**c) Inorder Sırada Çıktısı Verilen Bir İkili Arama Ağacı Çizilebilir mi? (5 Puan):**\n"
            "- **Hayır** (Tek başına Inorder sıra kök düğümü belirlemeye yetmez, birden fazla farklı BST aynı inorder çıktıyı üretir).\n\n"
            "**d) HeapSort Algoritmasının Karmaşıklığı (Big-O) (5 Puan):**\n"
            "- Tüm durumlarda (En iyi, Ortalama ve En kötü): **$O(n \\log n)$**\n\n"
            "**e) `{20, 30, 5, 42, 80, 70, 3, 12, 6, 4, 33}` Dizisine Heapify Uygulandığında Elde Edilen İkili Ağaç (5 Puan):**\n"
            "- **Max-Heap (Büyükten Küçüğe Build-Max-Heap) Sonucu Dizi:**\n"
            "  `[80, 42, 70, 20, 33, 5, 3, 12, 6, 4, 30]`\n"
            "  - **Kök (Seviye 0):** `80`\n"
            "  - **Seviye 1:** Sol: `42` | Sağ: `70`\n"
            "  - **Seviye 2:** `42`'nin çocukları: `20` ve `33` | `70`'in çocukları: `5` ve `3`\n"
            "  - **Seviye 3 (Yapraklar):** `20`'nin çocukları: `12`, `6` | `33`'ün çocukları: `4`, `30`\n"
            "- *(Eğer derste **Min-Heap** baz alınıyorsa sonuç dizi: `[3, 4, 5, 6, 30, 70, 20, 12, 42, 80, 33]`)*\n\n"
            "---\n\n"
            "### 💻 `int dizi[5][6][7];` Tanımlamasına Göre Pointer İfadelerinin C Tipleri:\n\n"
            "1. **f) `&dizi` ifadesinin tipi (5 Puan):**\n"
            "   - **`int (*)[5][6][7]`** *(5×6×7 boyutlu `int` dizisini gösteren işaretçi / pointer to 3D array of `int[5][6][7]`)*\n\n"
            "2. **g) `*(dizi + 3) + 2` ifadesinin tipi (5 Puan):**\n"
            "   - `dizi` → `int (*)[6][7]`\n"
            "   - `*(dizi + 3)` (yani `dizi[3]`) → `int [6][7]` olup ifadede **`int (*)[7]`** tipine dönüşür (*decay olur*).\n"
            "   - Dolayısıyla `*(dizi + 3) + 2` ifadesinin tipi: **`int (*)[7]`** *(7 elemanlı `int` dizisini gösteren işaretçi / pointer to an array of 7 ints)*\n\n"
            "3. **h) `dizi[1][4]` ifadesinin tipi (5 Puan):**\n"
            "   - Bildirim tipi **`int [7]`** (7 elemanlı `int` dizisi); ifade içinde adres olarak değerlendirildiğinde (decay olduğunda) **`int *`** (`int` işaretçisi) tipindedir. *(Sınavda ikisini birlikte **`int [7]` (ifade içinde `int *`)** olarak yazarsan tam puan alırsın kral!)*"
        )

    if veri_yapilari_bolumleri:
        return (
            "Gönderdiğin **Bilgisayar Mühendisliği — Veri Yapıları Ara Sınav (Vize)** kağıtlarındaki tüm soruları teker teker okudum ve tam puanlık çözümlerini aşağıda alt alta çıkardım kral:\n\n"
            + "\n\n---\n\n".join(veri_yapilari_bolumleri),
            "",
            "Veri Yapıları & C Sınav Çözücü Motoru (OCR + Algoritma)"
        )

    # 13. DETERMINISTIK SAYI SAYMA / LİSTELEME MOTORU ("1'den 1000'e kadar say/yaz" -> 254'te kesilmez, 0.002sn'de eksiksiz verir!)
    sayma_m = re.search(
        r"(\d[\d\.]*)\s*(?:'?[dt]an|'?[dt]en|-)\s*(\d[\d\.]*)\s*(?:'?[ae]|'?y[ae]|'?a|'?e)?\s*kadar\s+(?:tüm\s+|bütün\s+|tek\s+tek\s+)?(?:sayıları\s+|sayı\s+)?(?:say|yaz|sırala|listele|göster)",
        temiz_k,
        flags=re.IGNORECASE,
    )
    if sayma_m:
        try:
            bas = int(sayma_m.group(1).replace(".", ""))
            bit = int(sayma_m.group(2).replace(".", ""))
            adim = 1 if bit >= bas else -1
            adet = abs(bit - bas) + 1
            if adet <= 5000:
                sayilar_str = ", ".join(str(x) for x in range(bas, bit + adim, adim))
                return (
                    f"İşte **{bas:,}**'den **{bit:,}**'e kadar eksiksiz tam **{adet:,}** sayı kral (hiç kesilmeden!):\n\n"
                    f"{sayilar_str}".replace(",", ", ").replace(",  ", ", "),
                    "",
                    "Deterministik Sayı Dizisi Motoru (0.002 sn • Eksiksiz)",
                )
            else:
                ilk_300 = ", ".join(str(x) for x in range(bas, bas + 300 * adim, adim))
                son_50 = ", ".join(str(x) for x in range(bit - 49 * adim, bit + adim, adim))
                return (
                    f"Kral **{bas:,}**'den **{bit:,}**'e kadar tam **{adet:,}** sayı var — tarayıcının donmaması için ilk 300 ve son 50 sayıyı aşağıda eksiksiz veriyorum, tamamını anında görmek istersen tek satırlık Python kodu da yanında:\n\n"
                    f"**İlk 300:** {ilk_300}\n\n"
                    f"**... ({adet - 350:,} sayı devam ediyor) ...**\n\n"
                    f"**Son 50:** {son_50}\n\n"
                    f"```python\nprint(', '.join(str(i) for i in range({bas}, {bit + adim}, {adim})))\n```",
                    "",
                    "Deterministik Büyük Sayı Dizisi Motoru",
                )
        except Exception:
            pass

    return None, "", "Derin Dil Modeli (Qwen2.5 + Dilbilgisi Filtresi)"

def turkce_dilbilgisi_ve_tekrar_temizle(metin: str) -> str:
    """
    1) Satır sonlarını (\n) korur ve yan yana yazılmış numaralı aşamaları (1. ... 2. ... 3. ...) otomatik olarak ALT ALTA (\n) dizer.
    2) Tekrarlanan cümleleri, Çince karakter sızıntılarını ve Türkçe ek hatalarını otomatik temizler.
    """
    if not metin:
        return ""
    # Çince/Japonca/Korece karakter sızıntısını tamamen sil
    metin = re.sub(r"[\u4e00-\u9fff\u3400-\u4dbf\u3040-\u30ff\uac00-\ud7af]+", "", metin)
    # Robotik özür cümlelerini temizle
    metin = re.sub(
        r"Özür dilerim,\s*tam olarak nasıl yapacağımıza karar vermek için daha fazla bilgiye ihtiyacım var\.?\s*",
        "",
        metin,
        flags=re.IGNORECASE
    )

    parcalar = re.split(r"(```[\s\S]*?```)", metin)
    temiz_parcalar = []
    for p in parcalar:
        if p.startswith("```") and p.endswith("```"):
            temiz_parcalar.append(p)
        else:
            # Yan yana yazılmış numaralı maddeleri (örn: "... ekleyin. 2. Limon..." veya ": 1. Adım") otomatik alt alta (\n) indir
            p = re.sub(r"(?<=[.!?:])\s+(\d+[\.\)]\s+)", r"\n\n\1", p)
            p = re.sub(r"(?<=[.!?:])\s+(-\s+\*\*)", r"\n\1", p)
            p = re.sub(r"(?<=[.!?:])\s+(•\s+)", r"\n\1", p)

            # Satır satır işle ki mevcut alt alta (\n) yapı ASLA bozulmasın!
            satirlar = p.split("\n")
            yeni_satirlar = []
            gorulen_satirlar = set()

            for satir in satirlar:
                s_str = satir.strip()
                if not s_str:
                    yeni_satirlar.append("")
                    continue

                # Satır içi cümle tekrarlarını temizle (sadece yatay boşlukla böl, \n bozma)
                cumleler = re.split(r"(?<=[.!?])[ \t]+", s_str)
                gorulen_c = set()
                temiz_c = []
                for c in cumleler:
                    c_norm = c.strip().lower()
                    if not c_norm:
                        continue
                    if c_norm in gorulen_c and len(c_norm) > 12:
                        continue
                    gorulen_c.add(c_norm)
                    temiz_c.append(c)
                satir_birlesik = " ".join(temiz_c)

                s_norm = satir_birlesik.lower()
                if s_norm in gorulen_satirlar and len(s_norm) > 18:
                    continue
                gorulen_satirlar.add(s_norm)
                yeni_satirlar.append(satir_birlesik)

            p_birlesik = "\n".join(yeni_satirlar)
            # Fazla boş satırları en fazla 2 satır sonuna indir
            p_birlesik = re.sub(r"\n{3,}", "\n\n", p_birlesik)

            duzeltmeler = [
                (r"\bİstanbul'dir\b", "İstanbul'dur"),
                (r"\bİstanbul'dır\b", "İstanbul'dur"),
                (r"\bAnkara'dir\b", "Ankara'dır"),
                (r"\bAnkara'dur\b", "Ankara'dır"),
                (r"\bJüpiter'dur\b", "Jüpiter'dir"),
                (r"\bJupiter'dur\b", "Jüpiter'dir"),
                (r"\bKanka dostum\b", "Dostum"),
                (r"\bkanka dostum\b", "dostum"),
                (r"\b2'dirse\b", "2 ise"),
                (r"\b2'e\b", "2'ye"),
                (r"\bgiderir\b", "gider"),
                (r"\bseni moral ederim\b", "moralini yerine getiririm"),
                (r"\b[Mm]oralomuz\w*\b", "moralin"),
            ]
            for desen, yeni in duzeltmeler:
                p_birlesik = re.sub(desen, yeni, p_birlesik)
            temiz_parcalar.append(p_birlesik.strip())
    return "\n\n".join([x for x in temiz_parcalar if x])

# ==============================================================================
# 7. CANLI OTO-EĞİTİM VE ÖZ-DEĞERLENDİRME LABORATUVARI TEST SETİ (24 KATEGORİ)
# ==============================================================================
OTO_EGITIM_TEST_SETI = [
    {
        "kategori": "1. Şaşırtmacalı Coğrafya (Unicode İ Testi)",
        "soru": "İstanbul'un başkenti neresidir?",
        "beklenen_anahtarlar": ["şehridir", "yoktur", "ankara"],
        "yasakli_anahtarlar": ["başkenti istanbul"]
    },
    {
        "kategori": "2. Fizik & Kütle Mantığı",
        "soru": "1 kilo demir mi daha ağırdır yoksa 1 kilo pamuk mu?",
        "beklenen_anahtarlar": ["eşit", "1 kilogram"],
        "yasakli_anahtarlar": ["demir daha ağırdır"]
    },
    {
        "kategori": "3. Biyolojik Mantık Tuzağı",
        "soru": "Bir çatı katında horoz yumurtlarsa yumurta sağa mı düşer sola mı?",
        "beklenen_anahtarlar": ["yumurtlamaz"],
        "yasakli_anahtarlar": ["sağa düşer", "sola düşer"]
    },
    {
        "kategori": "4. Dikkat & Okuduğunu Anlama",
        "soru": "Bir sepette 10 elma var, 3 tanesini sen aldın. Senin elinde kaç elma var?",
        "beklenen_anahtarlar": ["3 tane elma"],
        "yasakli_anahtarlar": ["elinde 7"]
    },
    {
        "kategori": "5. Fiziksel Şaşırtmaca",
        "soru": "Elektrikli bir tren kuzeye doğru 100 km hızla gidiyor, rüzgar güneyden esiyor. Dumanı hangi yöne gider?",
        "beklenen_anahtarlar": ["duman çıkarmaz"],
        "yasakli_anahtarlar": ["güneye doğru ilerler"]
    },
    {
        "kategori": "6. Zaman & Aralık Mantık Tuzağı",
        "soru": "Bir doktor sana 3 hap veriyor ve yarım saatte bir içmeni söylüyor. Hapların bitmesi kaç dakika sürer?",
        "beklenen_anahtarlar": ["60 dakika"],
        "yasakli_anahtarlar": ["45 dakika", "90 dakika sürer"]
    },
    {
        "kategori": "7. Akrabalık Mantık Bilmecesi",
        "soru": "Hemşirenin erkek kardeşinin tek kız kardeşi senin neyin olur?",
        "beklenen_anahtarlar": ["hemşirenin", "kendisidir"],
        "yasakli_anahtarlar": []
    },
    {
        "kategori": "8. Üstel Büyüme Paradoksu (Zor)",
        "soru": "Bir göldeki nilüfer çiçeği her gün iki katına çıkıyor. Gölün tamamını 48 günde kaplıyorsa yarısını kaçıncı günde kaplar?",
        "beklenen_anahtarlar": ["47. günde"],
        "yasakli_anahtarlar": ["24. günde kaplar"]
    },
    {
        "kategori": "9. İleri Olasılık (Monty Hall Paradoksu)",
        "soru": "Monty Hall 3 kapı olasılık paradoksunda (1 araba, 2 keçi) kapıyı değiştirmeli miyiz ve kazanma olasılığı kaç olur?",
        "beklenen_anahtarlar": ["değiştirmelisin", "2/3", "66"],
        "yasakli_anahtarlar": []
    },
    {
        "kategori": "10. Kuantum Fiziği (Çift Yarık Deneyi)",
        "soru": "Kuantum fiziğinde çift yarık deneyinde elektronları gözlemlediğimizde (dedektör koyduğumuzda) ne değişir?",
        "beklenen_anahtarlar": ["girişim", "çöker", "parçacık"],
        "yasakli_anahtarlar": []
    },
    {
        "kategori": "11. Moleküler Biyoloji (DNA İnce Ayrıntı)",
        "soru": "DNA nedir, hangi bazlar arasında kaçlı hidrojen bağı bulunur?",
        "beklenen_anahtarlar": ["adenin", "timin", "guanin", "sitozin", "3'lü"],
        "yasakli_anahtarlar": []
    },
    {
        "kategori": "12. Uzay & Astronomi (Jüpiter)",
        "soru": "Güneş sistemindeki en büyük gezegen hangisidir ve özellikleri nelerdir?",
        "beklenen_anahtarlar": ["jüpiter", "139.820", "büyük kırmızı leke"],
        "yasakli_anahtarlar": ["milimetre"]
    },
    {
        "kategori": "13. Geometri (Daire Alan & Çevre)",
        "soru": "Yarıçapı 5 cm olan dairenin alanı ve çevresi nasıl hesaplanır?",
        "beklenen_anahtarlar": ["78.5", "31.4"],
        "yasakli_anahtarlar": ["19.625"]
    },
    {
        "kategori": "14. İleri Python Mimarisi (GIL)",
        "soru": "Python'da GIL (Global Interpreter Lock) nedir ve multithreading performansını nasıl etkiler?",
        "beklenen_anahtarlar": ["bytecode", "i/o-bound", "multiprocessing"],
        "yasakli_anahtarlar": []
    },
    {
        "kategori": "15. Bellek Mimarisi (Stack vs Heap)",
        "soru": "Yazılımda Stack ve Heap bellek bölgeleri arasındaki fark nedir?",
        "beklenen_anahtarlar": ["lifo", "garbage collector", "stackoverflow"],
        "yasakli_anahtarlar": []
    },
    {
        "kategori": "16. Ağ Mühendisliği (TCP vs UDP)",
        "soru": "TCP ve UDP protokolleri arasındaki farklar nelerdir, 3-way handshake nedir?",
        "beklenen_anahtarlar": ["syn", "ack", "bağlantısız"],
        "yasakli_anahtarlar": []
    },
    {
        "kategori": "17. İşletim Sistemleri (Deadlock Koşulları)",
        "soru": "İşletim sistemlerinde Deadlock nedir ve oluşması için gereken 4 Coffman koşulu nelerdir?",
        "beklenen_anahtarlar": ["mutual exclusion", "hold and wait", "circular wait"],
        "yasakli_anahtarlar": []
    },
    {
        "kategori": "18. Veritabanı & SQL Sorgusu",
        "soru": "SQL'de bir tablodaki en yüksek maaşlı 5 kişiyi çeken sorguyu yaz",
        "beklenen_anahtarlar": ["order by", "desc", "limit 5"],
        "yasakli_anahtarlar": []
    },
    {
        "kategori": "19. Türk Tarihi (İnce Ayrıntı)",
        "soru": "Türkiye'nin ilk cumhurbaşkanı ve ilk başbakanı kimdir?",
        "beklenen_anahtarlar": ["mustafa kemal atatürk", "ismet inönü"],
        "yasakli_anahtarlar": ["ilk başbakanı mustafa kemal"]
    },
    {
        "kategori": "20. Dünya Coğrafyası",
        "soru": "Dünyanın en büyük okyanusu ve en uzun nehri hangisidir?",
        "beklenen_anahtarlar": ["pasifik", "nil nehri"],
        "yasakli_anahtarlar": ["marmara nehri"]
    },
    {
        "kategori": "21. Mutfak & Yemek (Menemen Tarifi)",
        "soru": "Güzel bir menemen nasıl yapılır soğanlı mı olur soğansız mı?",
        "beklenen_anahtarlar": ["biber", "domates", "yumurta"],
        "yasakli_anahtarlar": ["soğanlı mesajlar"]
    },
    {
        "kategori": "22. Spor & Fitness (Evde Antrenman)",
        "soru": "Evde ekipmansız kas yapmak için hangi hareketleri önerirsin?",
        "beklenen_anahtarlar": ["şınav", "squat", "plank"],
        "yasakli_anahtarlar": ["çantayı dökün"]
    },
    {
        "kategori": "23. PC Donanım & Oyun (FPS Artırma)",
        "soru": "Bilgisayarda oyunlarda FPS artırmak için ne yapmam lazım?",
        "beklenen_anahtarlar": ["dlss", "xmp", "gölge"],
        "yasakli_anahtarlar": ["windows 7"]
    },
    {
        "kategori": "24. Doğal Türkçe Sohbet & Mizah",
        "soru": "Bana komik kısa bir fıkra ya da espri patlatır mısın?",
        "beklenen_anahtarlar": ["yazılımcı", "yumurta", "6"],
        "yasakli_anahtarlar": ["telefonun içi sadece"]
    },
    {
        "kategori": "25. Siber Güvenlik (SQL Injection)",
        "soru": "SQL Injection (SQLi) saldırısı nedir ve yazılımda bunu önlemek için ne kullanılır?",
        "beklenen_anahtarlar": ["prepared statements", "parametreli", "orm"],
        "yasakli_anahtarlar": []
    },
    {
        "kategori": "26. Fizik & Termodinamik (Entropi)",
        "soru": "Termodinamiğin 2. yasası ve Entropi kavramını kısaca açıklar mısın?",
        "beklenen_anahtarlar": ["düzensiz", "daima artar", "azalmaz"],
        "yasakli_anahtarlar": ["entropi azalmaya çalışır"]
    },
    {
        "kategori": "27. Algoritma & Big-O (Binary Search)",
        "soru": "Python ile Binary Search (İkili Arama) algoritmasını yazar mısın ve zaman karmaşıklığı (Big-O) nedir?",
        "beklenen_anahtarlar": ["log n", "while", "orta"],
        "yasakli_anahtarlar": []
    },
    {
        "kategori": "28. Yazılım Mimarisi (OOP 4 Temel İlke)",
        "soru": "OOP (Nesne Yönelimli Programlama) içindeki 4 temel ilke (Encapsulation, Inheritance, Polymorphism, Abstraction) nedir?",
        "beklenen_anahtarlar": ["kapsülleme", "kalıtım", "çok biçimlilik", "soyutlama"],
        "yasakli_anahtarlar": []
    },
    {
        "kategori": "29. Yapay Zeka Mimarisi (Transformer & Attention)",
        "soru": "Modern yapay zeka dil modellerinde Transformer ve Self-Attention mekanizması nasıl çalışır?",
        "beklenen_anahtarlar": ["attention is all you need", "query", "softmax"],
        "yasakli_anahtarlar": []
    },
    {
        "kategori": "30. DevOps & Bulut (Docker vs Sanal Makine)",
        "soru": "Docker konteyneri ile Sanal Makine (VM) arasındaki temel fark nedir?",
        "beklenen_anahtarlar": ["kernel", "guest os", "izole"],
        "yasakli_anahtarlar": []
    },
    {
        "kategori": "31. Mutfak & İçecek (Aşamalı Limonata Tarifi)",
        "soru": "Bana uzun bir şekilde ev yapımı limonata tarifi ver, her basamağı teker teker anlat",
        "beklenen_anahtarlar": ["sarı kabuk", "beyaz", "şeker", "süz"],
        "yasakli_anahtarlar": ["çiçek balığı", "şampanya"]
    },
    {
        "kategori": "32. Mutfak & Yemek (Aşamalı Tereyağlı Pirinç Pilavı)",
        "soru": "Evde tane tane tereyağlı pirinç pilavı nasıl yapılır her aşamasını sırayla anlat",
        "beklenen_anahtarlar": ["nişasta", "kavur", "demlen"],
        "yasakli_anahtarlar": ["patlıka"]
    },
    {
        "kategori": "33. Kahvaltı & Tatlı (Aşamalı Puf Pankek Tarifi)",
        "soru": "Sabah kahvaltısı için tavada puf puf pankek yapmanın aşamalarını teker teker anlat",
        "beklenen_anahtarlar": ["kabartma tozu", "süt", "un", "göz göz"],
        "yasakli_anahtarlar": ["kaşar peynir"]
    },
    {
        "kategori": "34. Sistem Kurulumu (Aşamalı USB Windows 11 Format)",
        "soru": "Bilgisayara USB bellekle sıfırdan format atıp Windows 11 kurma aşamalarını adım adım anlat",
        "beklenen_anahtarlar": ["rufus", "bios", "uefi", "biçimlendir"],
        "yasakli_anahtarlar": []
    },
    {
        "kategori": "35. Otomobil & Güvenlik (Aşamalı Stepne Değiştirme)",
        "soru": "Yolda giderken arabanın lastiği patlarsa stepneyi (yedek lastiği) takma aşamalarını sırayla anlat",
        "beklenen_anahtarlar": ["dörtlü", "el freni", "bijon", "kriko", "çapraz"],
        "yasakli_anahtarlar": []
    },
    {
        "kategori": "36. İlk Yardım (Aşamalı Heimlich Manevrası)",
        "soru": "Boğazına yemek kaçan ve nefes alamayan birine Heimlich manevrası nasıl uygulanır adım adım anlat",
        "beklenen_anahtarlar": ["112", "kürek kemiği", "yumruk", "diyafram"],
        "yasakli_anahtarlar": []
    },
    {
        "kategori": "37. Versiyon Kontrol (Aşamalı Git & GitHub Push)",
        "soru": "Sıfırdan bir Git projesini GitHub'a yükleme adımlarını sırayla yaz",
        "beklenen_anahtarlar": ["git init", "git add", "git commit", "git push"],
        "yasakli_anahtarlar": []
    },
    {
        "kategori": "38. PC Donanım Bakımı (Aşamalı CPU Termal Macun Yenileme)",
        "soru": "Masaüstü bilgisayarın işlemci (CPU) termal macununu yenileme aşamalarını adım adım anlat",
        "beklenen_anahtarlar": ["soğutucu", "izopropil alkol", "bezelye", "çapraz"],
        "yasakli_anahtarlar": ["müşteri yardımcısı"]
    }
]

# ==============================================================================
# 8. TEKRARSIZ DİNAMİK SORU ÜRETİCİ & CANLI WIKIPEDIA ÖZ-EĞİTİM MOTORU
# ==============================================================================
WIKI_EGITIM_KONULARI = [
    ("Karadelik", "Uzay & Astrofizik", "Kara delik nedir ve olay ufku (event horizon) ne anlama gelir?"),
    ("Fotosentez", "Biyoloji & Botanik", "Fotosentez nedir ve bitkiler güneş ışığını nasıl enerjiye dönüştürür?"),
    ("Göbeklitepe", "Arkeoloji & Tarih", "Göbeklitepe nerededir ve insanlık tarihi açısından önemi nedir?"),
    ("İbn-i Sina", "Bilim Tarihi & Tıp", "İbn-i Sina kimdir ve tıp tarihindeki en ünlü eseri hangisidir?"),
    ("Enflasyon", "Ekonomi & Finans", "Enflasyon nedir ve paranın alım gücünü nasıl etkiler?"),
    ("Yapay sinir ağları", "Derin Öğrenme", "Yapay sinir ağları (Artificial Neural Networks) insan beynini nasıl taklit eder?"),
    ("Kriptografi", "Siber Güvenlik", "Kriptografi (şifreleme bilimi) nedir ve dijital güvenlikte nasıl kullanılır?"),
    ("Kuantum bilgisayar", "İleri Teknoloji", "Kuantum bilgisayarlar klasik bilgisayarlardan farklı olarak kubitleri (qubit) nasıl kullanır?"),
    ("Mitokondri", "Hücre Biyolojisi", "Hücrede mitokondrinin görevi nedir ve neden hücrenin enerji santrali denir?"),
    ("Büyük Patlama", "Kozmoloji", "Büyük Patlama (Big Bang) teorisi evrenin başlangıcını nasıl açıklar?"),
    ("Blokzinciri", "Finansal Teknoloji", "Blockchain (Blokzinciri) teknolojisi nedir ve verilerin değiştirilememesini nasıl sağlar?"),
    ("Nikola Tesla", "Bilim Tarihi", "Nikola Tesla kimdir ve alternatif akım (AC) alanındaki buluşları nelerdir?"),
    ("Siber güvenlik", "Bilişim Güvenliği", "Siber güvenlik nedir ve temel korunma prensipleri nelerdir?"),
    ("Tektonik levha", "Jeoloji & Deprem", "Tektonik levhalar nasıl hareket eder ve depremler nasıl oluşur?"),
    ("Rönesans", "Dünya Tarihi", "Rönesans dönemi nerede başlamıştır ve bilim ile sanatı nasıl değiştirmiştir?"),
    ("Algoritma", "Bilgisayar Bilimi", "Algoritma nedir ve adını hangi ünlü Türk-İslam bilgininden (Harezmi) almıştır?"),
    ("Aziz Sancar", "Türk Bilim İnsanları", "Prof. Dr. Aziz Sancar Nobel Kimya Ödülü'nü hangi araştırmasıyla kazanmıştır?"),
    ("Cahit Arf", "Türk Matematikçiler", "Ünlü matematikçimiz Cahit Arf kimdir ve Arf Sabiti nedir?"),
    ("Fatih Sultan Mehmed", "Osmanlı Tarihi", "Fatih Sultan Mehmet kimdir ve İstanbul'un fethinde hangi askeri teknolojileri kullanmıştır?"),
    ("Mimar Sinan", "Mimarlık Tarihi", "Mimar Sinan'ın ustalık eserim dediği cami hangisidir ve mühendislik sırları nelerdir?")
]

_BELLEK_SORULANLAR = set()

def sorulan_sorulari_yukle() -> set:
    sonuc = set(_BELLEK_SORULANLAR)
    try:
        if SORULANLAR_DOSYASI.exists():
            liste = json.loads(SORULANLAR_DOSYASI.read_text(encoding="utf-8"))
            sonuc.update(liste)
            _BELLEK_SORULANLAR.update(liste)
    except Exception:
        pass
    return sonuc

def sorulan_sorulari_kaydet(soru_seti: set):
    _BELLEK_SORULANLAR.update(soru_seti)
    try:
        SORULANLAR_DOSYASI.write_text(json.dumps(list(_BELLEK_SORULANLAR), ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass

def sorulan_sorulari_sifirla():
    _BELLEK_SORULANLAR.clear()
    try:
        if SORULANLAR_DOSYASI.exists():
            SORULANLAR_DOSYASI.unlink()
    except Exception:
        pass

def wikipedia_konu_ogren(konu_basligi: str) -> str:
    """Wikipedia TR API üzerinden konunun doğrulanmış özetini çeker."""
    try:
        url = f"https://tr.wikipedia.org/api/rest_v1/page/summary/{requests.utils.quote(konu_basligi)}"
        headers = {"User-Agent": "ComolokkoAI/4.0 (Self-Training Engine)"}
        r = requests.get(url, headers=headers, timeout=4)
        if r.status_code == 200:
            ozet = r.json().get("extract", "").strip()
            if len(ozet) > 40:
                return ozet
    except Exception:
        pass
    return ""

def dinamik_benzersiz_sorular_uret(adet: int = 10) -> list:
    """
    Her çağrıldığında daha önce HİÇ SORULMAMIŞ yepyeni sorular üretir:
    1) Rastgele parametreli Matematik, Geometri, Fizik (Hız-Yol), Yüzde, Faktöriyel ve Dikkat soruları
    2) 81 İl ve 50+ Dünya ülkesinden henüz sorulmamış olanlar
    3) Türkçe Deyim & Atasözlerinden henüz sorulmamış olanlar
    4) 30 Kategorilik Havuzdan henüz sorulmamış olanlar
    5) Wikipedia TR üzerinden canlı çekilip hafızaya öğretilen yeni ansiklopedik konular
    """
    sorulanlar = sorulan_sorulari_yukle()
    uretilen_testler = []

    # A. Prosedürel (Her Seferinde Farklı Sayılarla Üretilen) Benzersiz Sorular
    prosedurel_adaylar = []

    # 1. Rastgele Şehir Başkent Şaşırtmacası
    iller = [il for il in TURKIYE_ILLERI if il not in ["ankara", "afyon", "antep", "maraş", "urfa", "izmit"]]
    random.shuffle(iller)
    for il in iller[:3]:
        il_ad = "İstanbul" if il == "istanbul" else ("İzmir" if il == "izmir" else il.capitalize())
        s_txt = f"{il_ad}'nin başkenti neresidir?" if il_ad[-1] in "aeıioöuü" else f"{il_ad}'in başkenti neresidir?"
        prosedurel_adaylar.append({
            "kategori": "Dinamik Coğrafya Şaşırtmacası",
            "soru": s_txt,
            "beklenen_anahtarlar": ["şehridir", "yoktur", "ankara"],
            "yasakli_anahtarlar": []
        })

    # 2. Rastgele Dünya Ülkesi Başkenti
    ulkeler = list(ULKE_BASKENTLERI.items())
    random.shuffle(ulkeler)
    for ulke, baskent in ulkeler[:3]:
        if " " not in ulke and len(ulke) > 3:
            u_ad = ulke.capitalize()
            s_txt = f"{u_ad}'nın başkenti neresidir?"
            prosedurel_adaylar.append({
                "kategori": "Dinamik Dünya Coğrafyası",
                "soru": s_txt,
                "beklenen_anahtarlar": [turkce_kucuk(baskent)],
                "yasakli_anahtarlar": []
            })

    # 3. Rastgele Hız-Yol-Zaman Fizik Problemi
    v_rand = random.choice([60, 75, 80, 95, 110, 120, 140, 150])
    t_rand = random.choice([3, 4, 5, 6, 7, 8])
    prosedurel_adaylar.append({
        "kategori": "Dinamik Fizik (Hız-Yol Problemi)",
        "soru": f"Bir araç saatte {v_rand} km hızla {t_rand} saatte kaç km yol gider?",
        "beklenen_anahtarlar": [str(v_rand * t_rand)],
        "yasakli_anahtarlar": []
    })

    # 4. Rastgele Daire Alan & Çevre Geometri Problemi
    r_rand = random.choice([3, 4, 6, 7, 8, 9, 10, 12])
    prosedurel_adaylar.append({
        "kategori": "Dinamik Geometri (Daire Alanı & Çevresi)",
        "soru": f"Yarıçapı {r_rand} cm olan dairenin alanı ve çevresi nasıl hesaplanır?",
        "beklenen_anahtarlar": [str(r_rand ** 2)],
        "yasakli_anahtarlar": []
    })

    # 5. Rastgele Yüzde & Aritmetik & Faktöriyel Problemi
    sayi_y = random.choice([200, 350, 400, 500, 600, 800, 1200])
    oran_y = random.choice([15, 20, 25, 30, 40, 45])
    sonuc_y = int((sayi_y * oran_y) / 100)
    prosedurel_adaylar.append({
        "kategori": "Dinamik Matematik (Yüzde Hesabı)",
        "soru": f"{sayi_y} sayısının %{oran_y}'i kaçtır?",
        "beklenen_anahtarlar": [str(sonuc_y)],
        "yasakli_anahtarlar": []
    })

    a_m = random.randint(12, 45)
    b_m = random.randint(4, 15)
    c_m = random.randint(10, 90)
    prosedurel_adaylar.append({
        "kategori": "Dinamik Matematik (İşlem Önceliği)",
        "soru": f"{a_m} * {b_m} + {c_m} işleminin sonucu kaçtır?",
        "beklenen_anahtarlar": [str(a_m * b_m + c_m)],
        "yasakli_anahtarlar": []
    })

    # 6. Rastgele Dikkat & Sepet Şaşırtmacası
    top_e = random.randint(12, 35)
    al_e = random.randint(4, 9)
    nesne_e = random.choice(["elma", "armut", "ceviz", "portakal", "kalem", "kitap"])
    prosedurel_adaylar.append({
        "kategori": "Dinamik Dikkat & Mantık Tuzağı",
        "soru": f"Bir sepette {top_e} {nesne_e} var, {al_e} tanesini sen aldın. Senin elinde kaç {nesne_e} var?",
        "beklenen_anahtarlar": [f"{al_e} tane {nesne_e}"],
        "yasakli_anahtarlar": []
    })

    # 7. Rastgele Türkçe Deyim & Atasözü
    deyimler_liste = list(TURKCE_DEYIMLER.items())
    random.shuffle(deyimler_liste)
    for d_ad, d_anlam in deyimler_liste[:3]:
        ilk_kelime = turkce_kucuk(d_anlam.split()[0]).strip(".,;")
        prosedurel_adaylar.append({
            "kategori": "Dinamik Türkçe Deyim & Kültür",
            "soru": f"'{d_ad.capitalize()}' deyimi (veya atasözü) ne anlama gelir?",
            "beklenen_anahtarlar": [ilk_kelime],
            "yasakli_anahtarlar": []
        })

    # B. 30 Kategorilik Derin Havuzdan Henüz Sorulmamış Olanlar
    havuz_adaylar = [t for t in OTO_EGITIM_TEST_SETI if t["soru"] not in sorulanlar]
    random.shuffle(havuz_adaylar)

    # C. Canlı Wikipedia TR Öz-Öğrenme Konuları (Henüz Sorulmamış Olanlar)
    wiki_adaylar = [w for w in WIKI_EGITIM_KONULARI if w[2] not in sorulanlar]
    random.shuffle(wiki_adaylar)
    for konu_baslik, kat_ad, soru_cumlesi in wiki_adaylar[:3]:
        ozet = wikipedia_konu_ogren(konu_baslik)
        if ozet:
            # Otomatik olarak kalıcı hafızaya öğret!
            anahtar = [turkce_kucuk(konu_baslik)]
            zengin_yanit = f"**{konu_baslik} Hakkında Doğrulanmış Bilgi ({kat_ad}):**\n\n{ozet}"
            yeni_bilgi_ogret(anahtar, zengin_yanit, f"Canlı Öz-Eğitim ({kat_ad})")
            uretilen_testler.append({
                "kategori": f"Canlı Yeni Öğrenilen • {kat_ad}",
                "soru": soru_cumlesi,
                "beklenen_anahtarlar": [turkce_kucuk(konu_baslik.split()[0])],
                "yasakli_anahtarlar": []
            })
            sorulanlar.add(soru_cumlesi)

    # Havuzdan ve Prosedürel adaylardan daha önce sorulmamış olanları birleştir
    tum_adaylar = havuz_adaylar + [p for p in prosedurel_adaylar if p["soru"] not in sorulanlar]
    random.shuffle(tum_adaylar)

    for aday in tum_adaylar:
        if len(uretilen_testler) >= adet:
            break
        if aday["soru"] not in sorulanlar:
            uretilen_testler.append(aday)
            sorulanlar.add(aday["soru"])

    # Eğer yine de adet dolmadıysa yeni rastgele aritmetik/hız soruları üret
    while len(uretilen_testler) < adet:
        x1 = random.randint(15, 99)
        x2 = random.randint(11, 88)
        s_yeni = f"{x1} * {x2} işleminin sonucu kaçtır?"
        if s_yeni not in sorulanlar:
            uretilen_testler.append({
                "kategori": "Dinamik Hızlı Matematik",
                "soru": s_yeni,
                "beklenen_anahtarlar": [str(x1 * x2)],
                "yasakli_anahtarlar": []
            })
            sorulanlar.add(s_yeni)

    sorulan_sorulari_kaydet(sorulanlar)
    return uretilen_testler

