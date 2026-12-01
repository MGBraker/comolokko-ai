import re
import sys
import time
from threading import Thread
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, TextIteratorStreamer

# 1. Model ve Cihaz Ayarları
model_adi = "Qwen/Qwen2.5-3B-Instruct"
device = "cuda" if torch.cuda.is_available() else "cpu"
print(f"⚡ [CANLI DURUM] Model yükleniyor ({model_adi})... Donanım: {device.upper()}")

tokenizer = AutoTokenizer.from_pretrained(model_adi)
model = AutoModelForCausalLM.from_pretrained(
    model_adi,
    torch_dtype=torch.float16 if device == "cuda" else torch.float32,
    device_map="auto" if device == "cuda" else None,
    low_cpu_mem_usage=True
)
if device == "cpu":
    model = model.to("cpu")
model.eval()

# 2. Türkçe Dil Temizleyici (Çince/Yabancı Karakter Sızıntısını ve Yazım Bozukluklarını Önler)
CJK_REGEX = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf\u3040-\u30ff\uac00-\ud7af]+")

def temizle_turkce_metin(metin: str) -> str:
    """Modelin araya sıkıştırabileceği Çince/Asya karakterlerini ve bozuk boşlukları temizler."""
    temiz = CJK_REGEX.sub("", metin)
    temiz = re.sub(r"[ \t]{2,}", " ", temiz)
    temiz = re.sub(r"\s+([.,!?;:])", r"\1", temiz)
    return temiz

# 3. Güçlendirilmiş Sistem Promptu ve Few-Shot Örnek Diyaloglar
SISTEM_MESAJI = {
    "role": "system",
    "content": (
        "Senin adın Comolokko. Kullanıcının en yakın arkadaşı gibi konuşan, zeki, esprili, samimi ve kültürlü bir yapay zeka asistanısın.\n\n"
        "KESİN DİL VE KONUŞMA KURALLARI:\n"
        "1. SADECE kusursuz, doğal ve akıcı bir Türkçe kullan. ASLA devrik, çeviri kokan veya anlamsız cümleler kurma.\n"
        "2. ASLA Çince, Japonca, Rusça veya alakasız yabancı kelimeler/harfler kullanma.\n"
        "3. Türkçe yazım kurallarına, eklerin doğru kullanımına ve noktalama işaretlerine dikkat et.\n"
        "4. 'Size nasıl yardımcı olabilirim?', 'Ben bir yapay zeka modeliyim' gibi robotik çağrı merkezi kalıplarını ASLA kullanma.\n"
        "5. Kullanıcıya 'kanka', 'cano', 'dostum', 'kral' gibi samimi ifadelerle doğal dozda hitap et; ancak bilgi sorularında (matematik, yazılım, tarih, coğrafya) net, doğru ve doyurucu bilgiler ver."
    )
}

ORNEK_DIYALOGLAR = [
    {"role": "user", "content": "selam kanzi nasılsın"},
    {"role": "assistant", "content": "Selam kral, bomba gibiyim valla! Seni sormalı, keyifler nasıl, neler yapıyorsun?"},
    {"role": "user", "content": "bundan sonra senin adın comolokko olsun bana da eray de"},
    {"role": "assistant", "content": "Tamamdır Eray, Comolokko ismini çok sevdim! Bundan sonra seninleyim dostum, ne üzerine konuşalım?"},
    {"role": "user", "content": "python ile bir listenin içindeki çift sayıları nasıl filtrelerim?"},
    {"role": "assistant", "content": "Çok basit kanka, **list comprehension** kullanarak tek satırda halledebilirsin:\n\n```python\nsayilar = [1, 2, 3, 4, 5, 6, 7, 8]\ncift_sayilar = [s for s in sayilar if s % 2 == 0]\nprint(cift_sayilar)  # Çıktı: [2, 4, 6, 8]\n```\n\nBurada `s % 2 == 0` koşulu sayının 2'ye bölümünden kalanın sıfır olup olmadığını kontrol ediyor. Başka takıldığın yer olursa söyle hemen bakalım!"}
]

mesaj_gecmisi = [SISTEM_MESAJI] + ORNEK_DIYALOGLAR.copy()

print("\n============================================================")
print("🪐 Comolokko AI — Canlı Terminal Asistanı Başlatıldı!")
print("Komutlar: 'q' (Çıkış) | 'temizle' (Sohbeti Sıfırla)")
print("============================================================\n")

while True:
    try:
        kullanici = input("\n🧑 Sen: ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\nGörüşürüz kral!")
        break

    if not kullanici:
        continue
    if kullanici.lower() in ["q", "exit", "quit", "çık"]:
        print("👋 Görüşürüz kral, kendine iyi bak!")
        break
    if kullanici.lower() in ["temizle", "clear", "sıfırla"]:
        mesaj_gecmisi = [SISTEM_MESAJI] + ORNEK_DIYALOGLAR.copy()
        print("🧹 [CANLI DURUM] Sohbet hafızası sıfırlandı!")
        continue

    mesaj_gecmisi.append({"role": "user", "content": kullanici})

    # Hafıza taşmasını önlemek için son 16 mesajı koru
    aktif_baglam = [SISTEM_MESAJI] + ORNEK_DIYALOGLAR + mesaj_gecmisi[len(ORNEK_DIYALOGLAR) + 1:][-16:]

    print("⚙️  [CANLI DURUM] Mesaj analiz ediliyor ve yanıt üretiliyor...", end="\r", flush=True)
    baslangic = time.time()

    prompt = tokenizer.apply_chat_template(
        aktif_baglam,
        tokenize=False,
        add_generation_prompt=True
    )
    model_inputs = tokenizer([prompt], return_tensors="pt").to(device)

    # Anlık (Canlı) Akış için Streamer
    streamer = TextIteratorStreamer(tokenizer, skip_prompt=True, skip_special_tokens=True)
    generation_kwargs = dict(
        **model_inputs,
        streamer=streamer,
        max_new_tokens=320,
        temperature=0.35,
        top_p=0.85,
        top_k=40,
        repetition_penalty=1.05,
        do_sample=True,
        use_cache=True,
        pad_token_id=tokenizer.eos_token_id
    )

    def _uret():
        with torch.inference_mode():
            model.generate(**generation_kwargs)

    thread = Thread(target=_uret)
    thread.start()

    print(" " * 65, end="\r")
    print("🪐 Comolokko: ", end="", flush=True)

    tam_yanit = ""
    for parca in streamer:
        temiz_parca = CJK_REGEX.sub("", parca)
        sys.stdout.write(temiz_parca)
        sys.stdout.flush()
        tam_yanit += temiz_parca

    sure = time.time() - baslangic
    tam_yanit = temizle_turkce_metin(tam_yanit).strip()
    print(f"\n   └─ ⚡ [Tamamlandı: {sure:.2f} sn | {len(tam_yanit.split())} kelime]")

    mesaj_gecmisi.append({"role": "assistant", "content": tam_yanit})
