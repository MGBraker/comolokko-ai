"""
COMOLOKKO-V1 — RTX 4060 (8 GB VRAM) ÜZERİNDE UNSLOTH + QLORA 4-BIT FINE-TUNING SCRIPTI
=====================================================================================
Kurulum (yeni bir Python 3.11/3.12 sanal ortamında):
    pip install "unsloth[colab-new] @ git+https://github.com/unslothai/unsloth.git"
    pip install --no-deps trl peft accelerate bitsandbytes datasets

Çalıştırma:
    python lora_egit_rtx4060.py

Çıktı:
    1) Eğitilmiş LoRA ağırlıkları -> ./cikti_comolokko_v1_lora/
    2) Ollama'ya tek tıkla aktarılabilecek GGUF (Q4_K_M) -> ./cikti_comolokko_v1_gguf/
    3) İsteğe bağlı HuggingFace yüklemesi -> MGBraker/comolokko-v1
"""
import os
from pathlib import Path
from datasets import load_dataset
from unsloth import FastLanguageModel
from trl import SFTTrainer
from transformers import TrainingArguments

BASE_MODEL = "unsloth/Qwen2.5-3B-Instruct-bnb-4bit"
VERISETI_YOLU = str(Path(__file__).resolve().parent / "veriseti_comolokko.jsonl")
CIKTI_LORA = str(Path(__file__).resolve().parent / "cikti_comolokko_v1_lora")
CIKTI_GGUF = str(Path(__file__).resolve().parent / "cikti_comolokko_v1_gguf")
HF_REPO = "MGBraker/comolokko-v1"


def main():
    print(f"[1/4] Temel model RTX 4060 (4-bit) üzerine yükleniyor: {BASE_MODEL}")
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=BASE_MODEL,
        max_seq_length=2048,
        dtype=None,
        load_in_4bit=True,
    )

    model = FastLanguageModel.get_peft_model(
        model,
        r=16,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        lora_alpha=16,
        lora_dropout=0,
        bias="none",
        use_gradient_checkpointing="unsloth",
        random_state=42,
    )

    print(f"[2/4] Türkçe Comolokko veri seti yükleniyor: {VERISETI_YOLU}")
    dataset = load_dataset("json", data_files=VERISETI_YOLU, split="train")

    def format_chat(example):
        return {
            "text": tokenizer.apply_chat_template(
                example["messages"],
                tokenize=False,
                add_generation_prompt=False,
            )
        }

    dataset = dataset.map(format_chat)

    print("[3/4] QLoRA eğitimi başlıyor (RTX 4060 8GB optimize)...")
    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=dataset,
        dataset_text_field="text",
        max_seq_length=2048,
        args=TrainingArguments(
            per_device_train_batch_size=2,
            gradient_accumulation_steps=4,
            warmup_steps=5,
            num_train_epochs=5,
            learning_rate=2e-4,
            fp16=True,
            logging_steps=1,
            optim="adamw_8bit",
            output_dir=CIKTI_LORA,
            report_to="none",
        ),
    )
    trainer.train()

    print(f"[4/4] Model kaydediliyor ve Ollama için GGUF (Q4_K_M) dışa aktarılıyor -> {CIKTI_GGUF}")
    model.save_pretrained(CIKTI_LORA)
    tokenizer.save_pretrained(CIKTI_LORA)
    model.save_pretrained_gguf(CIKTI_GGUF, tokenizer, quantization_method="q4_k_m")

    hf_token = os.environ.get("HF_TOKEN")
    if hf_token:
        print(f"HuggingFace'e yükleniyor: {HF_REPO}")
        model.push_to_hub_gguf(HF_REPO, tokenizer, quantization_method="q4_k_m", token=hf_token)

    print("TAMAMLANDI! Ollama'ya eklemek için: ollama create comolokko-v1 -f Modelfile.comolokko-v1")


if __name__ == "__main__":
    main()
