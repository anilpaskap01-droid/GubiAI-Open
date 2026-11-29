<p align="center"><img src="app/static/icon.svg" width="96" alt="GubiAI Open"></p>

<h1 align="center">GubiAI Open</h1>

<p align="center"><b>Fully open-source, fully offline text-to-speech studio and AI chat assistant.</b><br>
Type text, it reads it aloud · 10 languages · 3 voices per language · runs on your own PC · about 3 GB in total</p>

<p align="center"><a href="#türkçe">Türkçe</a> · <a href="#english">English</a></p>

<p align="center"><img src="docs/screenshot.png" width="820" alt="GubiAI Open screenshot"></p>

---

## Türkçe

GubiAI Open, tamamen **açık kaynaklı** ve **internetsiz** çalışan bir seslendirme stüdyosu ve yapay zekâ
sohbet asistanıdır. **Metni yazarsın, seçtiğin dilde üç farklı sesten biriyle okur.** İstersen sohbet
sekmesinde soru da sorabilirsin; cevabı yine sesli okur. Metinlerin hiçbir sunucuya gitmez; her şey senin
bilgisayarında çalışır.

**Özellikler**

- **Seslendir** ekranı: metni yaz veya yapıştır, ▶ Seslendir'e bas. Okunan cümle vurgulanır, bir cümleye
  tıklarsan oradan devam eder. **WAV indir** ile metnin tamamı tek ses dosyası olarak kaydedilir.
  Uzun metinler cümlelere bölünür; son 30 metin kenar çubuğunda durur.
- 10 dil: Türkçe, English, Deutsch, Français, Español, Italiano, Português, Nederlands, Polski, Українська
- Her dilde 3 ses (Türkçe: Ela, Kaan, Deniz)
- **Sohbet** sekmesi: cevaplar yazılırken cümle cümle seslendirme (bütün cevabı beklemez)
- Hız ayarı, otomatik okuma, Türkçe seslerde duygu seçimi (mutlu, sakin, üzgün…), sohbet geçmişi
  (yalnızca tarayıcında saklanır)
- Kendi ince ayarlı modelimiz: Qwen3-4B-Instruct-2507 üzerinde **10.000 adımlık QLoRA eğitimi**
  (10 dilde gerçek kullanıcı sorularına sesli okumaya uygun, kısa ve düz cevaplar + kimlik örnekleri)
- Toplam boyut yaklaşık 3 GB (model + sesler + çalışma ortamı)

**Kurulum (Windows)**

1. Bu repoyu indir (Code → Download ZIP) ve bir klasöre çıkar.
2. `start.bat`'a çift tıkla. İlk açılışta `setup.ps1` çalışır ve llama.cpp'yi, dil modelini ve
   sesleri indirir (yaklaşık 2,7 GB). Bilgisayarında Python yoksa resmi gömülü Python'u kendisi kullanır;
   hiçbir şeyi sisteme kurmaz.
3. Tarayıcıda `http://127.0.0.1:8760` açılır. Dili ve sesi üstten seç, metni yaz ve ▶ Seslendir'e bas
   (Ctrl+Enter da olur, Esc durdurur).

NVIDIA, AMD ve Intel ekran kartlarında Vulkan ile hızlı çalışır; ekran kartı yoksa işlemciyle de çalışır.

## English

GubiAI Open is a fully **open-source**, fully **offline** text-to-speech studio and chat assistant.
**Type any text and it reads it aloud with one of three voices** in the language you pick. A chat tab
answers questions and reads the answers aloud too. Nothing leaves your computer.

**Features**

- **Speak** screen: type or paste text and press ▶ Read aloud. The sentence being read is highlighted,
  clicking a sentence continues from there, and **Download WAV** saves the whole text as one audio file.
  Long texts are split into sentences; the last 30 texts stay in the sidebar.
- 10 languages: Turkish, English, German, French, Spanish, Italian, Portuguese, Dutch, Polish, Ukrainian
- 3 voices per language
- **Chat** tab: speech starts sentence by sentence while the answer is still being written
- Speed control, auto-read, emotion for the Turkish voices, chat history (stored only in your browser)
- Our own fine-tune: **10,000-step QLoRA** on Qwen3-4B-Instruct-2507, trained to answer real user
  questions in the 10 languages with short, plain, speakable answers, plus identity examples
- About 3 GB on disk in total

**Install (Windows)**

1. Download this repo (Code → Download ZIP) and unpack it.
2. Double-click `start.bat`. The first run executes `setup.ps1`, which downloads llama.cpp, the
   language model and the voices (about 2.7 GB). Without an installed Python it uses the official
   embeddable Python; nothing is installed system-wide.
3. Your browser opens `http://127.0.0.1:8760`. Pick a language and a voice, type your text and press
   ▶ Read aloud (or Ctrl+Enter; Esc stops).

Runs on NVIDIA, AMD and Intel GPUs through Vulkan, or on the CPU.

## Results

Measured on this project's own machine (RTX 5050 Laptop GPU, i5-13500HX); full tables in
[docs/RESULTS.md](docs/RESULTS.md).

| | base Qwen3-4B-Instruct-2507 | **GubiAI Open 4B** (10,000-step QLoRA) |
|---|---|---|
| answers in the selected language (100 held-out prompts, 10 languages) | 98% | **99%** |
| answers with Markdown (bad for speech) | 6% | **0%** |
| answers with emoji | 11% | **1%** |
| Turkish: Markdown / says its name | 40% / 0% | **0% / 100%** |

* 30 voices, Whisper transcription of synthesized test sentences: **0.7%** mean character error rate.
* End-to-end through the HTTP API (10 languages × 3 voices): **0 failures**; robustness checks
  (aborted streams, 8 parallel requests, odd inputs): **9/9 pass**; unit tests: **55 pass**.
* Size on disk: **2.87 GB** (model 2.08 GB, voices 0.52 GB, Python env 0.18 GB, llama.cpp 0.09 GB).

Honest limits: this is a small 4B model. It is fluent and follows the language and style well,
but it can state wrong facts with confidence. Check important information elsewhere.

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

## Training (how the model was made)

1. **Prompts**: real user questions in the 10 languages from the Aya dataset and OpenAssistant
   (both Apache-2.0); text-continuation and exam-style items are filtered out.
2. **Self-distillation** (`training/distill.py`): the base model itself answers each prompt under the
   app's system prompt plus strict style rules (only the selected language, 2-4 spoken sentences, no
   Markdown/emoji). Answers in the wrong language, with Markdown, repeated sentences or cut off are
   dropped (`lingua` language check).
3. **Identity** examples (`training/identity.py`): name, open source, offline, languages, voices, limits.
4. **QLoRA**, 10,000 optimizer steps (`training/train_lora.py`): 4-bit NF4 base, LoRA r=16 on all
   linear layers, loss only on the answer, trained with the plain app system prompt, so the
   behaviour moves into the weights without teaching new (possibly wrong) facts.
5. **Merge → GGUF → Q3_K_M** (`training/merge_export.py`) and compare with the base model
   (`training/eval_chat.py`). Numbers are in [docs/RESULTS.md](docs/RESULTS.md).

A first attempt that trained directly on the raw human answers of Aya was stopped after 1,000
steps: those answers are mostly web snippets and text continuations, and the model's Turkish got
worse (repetitions). Distilling the base model's own answers fixed that.

```powershell
pip install torch --index-url https://download.pytorch.org/whl/cu130
pip install transformers peft bitsandbytes pandas pyarrow lingua-language-detector
python training/distill.py --url http://127.0.0.1:8282 --aya aya_train.parquet --oasst oasst2_train.parquet --out data/distill.jsonl
python training/prepare_data.py --distill data/distill.jsonl --out data/train_v2.jsonl --eval-out data/eval.jsonl --identity-repeat 4
python training/train_lora.py --base Qwen3-4B-Instruct-2507 --data data/train_v2.jsonl --eval data/eval_loss.jsonl --out runs/gubiai-lora-v2 --steps 10000 --max-len 768
python training/merge_export.py --base Qwen3-4B-Instruct-2507 --adapter runs/gubiai-lora-v2/final --out runs/merged --llama-src <llama.cpp> --llama-bin <llama.cpp bin>
```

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
