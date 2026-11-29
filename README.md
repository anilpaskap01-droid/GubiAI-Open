<p align="center"><img src="app/static/icon.svg" width="96" alt="GubiAI Open"></p>

<h1 align="center">GubiAI Open</h1>

<p align="center"><b>Fully open-source, fully offline AI chat assistant that talks.</b><br>
10 languages · 3 voices per language · runs on your own PC · about 3 GB in total</p>

<p align="center"><a href="#türkçe">Türkçe</a> · <a href="#english">English</a></p>

<p align="center"><img src="docs/screenshot.png" width="820" alt="GubiAI Open screenshot"></p>

---

## Türkçe

GubiAI Open, tamamen **açık kaynaklı** ve **internetsiz** çalışan bir yapay zekâ sohbet asistanıdır.
Yazdığın her şeye seçtiğin dilde cevap verir ve cevabı **üç farklı sesten biriyle** sesli okur.
Konuşmaların hiçbir sunucuya gitmez; her şey senin bilgisayarında çalışır.

**Özellikler**

- 10 dil: Türkçe, English, Deutsch, Français, Español, Italiano, Português, Nederlands, Polski, Українська
- Her dilde 3 ses (Türkçe: Ela, Kaan, Deniz)
- Cevaplar yazılırken cümle cümle seslendirme (bütün cevabı beklemez)
- Hız ayarı, otomatik okuma, sohbet geçmişi (yalnızca tarayıcında saklanır)
- Kendi ince ayarlı modelimiz: Qwen3-4B-Instruct-2507 üzerinde **10.000 adımlık QLoRA eğitimi**
  (10 dilde Aya + OpenAssistant verisi ve kimlik örnekleri; sesli okumaya uygun kısa ve düz cevaplar)
- Toplam boyut yaklaşık 3 GB (model + sesler + çalışma ortamı)

**Kurulum (Windows)**

1. [Python 3.10+](https://www.python.org/downloads/) kur.
2. Bu repoyu indir, klasörde `start.bat`'a çift tıkla. İlk açılışta `setup.ps1` çalışır ve
   llama.cpp'yi, dil modelini ve sesleri indirir.
3. Tarayıcıda `http://127.0.0.1:8760` açılır. Dili ve sesi üstten seç, yazmaya başla.

NVIDIA, AMD ve Intel ekran kartlarında Vulkan ile hızlı çalışır; ekran kartı yoksa işlemciyle de çalışır.

## English

GubiAI Open is a fully **open-source**, fully **offline** chat assistant. It answers in the
language you pick and reads the answer aloud with **one of three voices**. Nothing leaves
your computer.

**Features**

- 10 languages: Turkish, English, German, French, Spanish, Italian, Portuguese, Dutch, Polish, Ukrainian
- 3 voices per language
- Speech starts sentence by sentence while the answer is still being written
- Speed control, auto-read, chat history (stored only in your browser)
- Our own fine-tune: **10,000-step QLoRA** on Qwen3-4B-Instruct-2507 with the Aya and OpenAssistant
  datasets in the 10 languages plus identity examples, tuned for short, plain, speakable answers
- About 3 GB on disk in total

**Install (Windows)**

1. Install [Python 3.10+](https://www.python.org/downloads/).
2. Download this repo and double-click `start.bat`. The first run executes `setup.ps1`,
   which downloads llama.cpp, the language model and the voices.
3. Your browser opens `http://127.0.0.1:8760`. Pick a language and a voice and start chatting.

Runs on NVIDIA, AMD and Intel GPUs through Vulkan, or on the CPU.

## How it works

```
browser UI  ──/api/chat (SSE)──▶  app/server.py  ──▶  llama-server (llama.cpp, GGUF model)
            ◀─── tokens ────────
            ──/api/tts──────────▶  app/tts.py ──▶  Pocket TTS ONNX (Turkish) / Piper ONNX (others)
            ◀─── WAV ───────────
```

| Part | What | Licence |
|---|---|---|
| Language model | GubiAI Open 4B (QLoRA fine-tune of Qwen3-4B-Instruct-2507), GGUF | Apache-2.0 |
| LLM runtime | llama.cpp `llama-server`, Vulkan build | MIT |
| Turkish voices | Pocket TTS Turkish, exported to ONNX int8 | CC-BY-4.0 |
| Other voices | Piper voices with open-licence data, int8 | CC0 / CC-BY / CC-BY-SA / PD |
| App | Python standard-library server + vanilla JS UI | MIT |

See [CREDITS.md](CREDITS.md) for every model, dataset and voice licence.

## Training (reproduce the fine-tune)

```powershell
pip install torch --index-url https://download.pytorch.org/whl/cu130
pip install transformers peft bitsandbytes pandas pyarrow
python training/prepare_data.py --aya aya_train.parquet --oasst oasst2_train.parquet --out data/train.jsonl --eval-out data/eval.jsonl
python training/train_lora.py --base Qwen3-4B-Instruct-2507 --data data/train.jsonl --eval data/eval.jsonl --out runs/gubiai-lora --steps 10000
python training/merge_export.py --base Qwen3-4B-Instruct-2507 --adapter runs/gubiai-lora/final --out runs/merged
```

`training/eval_chat.py` compares the base and the fine-tuned model (language accuracy,
Markdown use, answer length, identity) against a running `llama-server`.

## Tests

```powershell
.venv\Scripts\python -m unittest discover -s tests -t .
```

## Command line

```powershell
.venv\Scripts\python -m app --open            # start and open the browser
.venv\Scripts\python -m app --port 9000       # another port
.venv\Scripts\python -m app --llm-arg=-ngl --llm-arg=0   # force CPU
```

## Licence

MIT for the code in this repository. Models and voices keep their own licences (see CREDITS.md).
