# Credits and licences

GubiAI Open's own code is MIT licensed (see `LICENSE`). It builds on these open projects
and openly licensed models/data. Model files are downloaded by `setup.ps1`; they are not
stored in this git repository.

## Software

| Project | Use | Licence |
|---|---|---|
| [llama.cpp](https://github.com/ggml-org/llama.cpp) | runs the language model (`llama-server`, Vulkan build) | MIT |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) | runs the speech models | MIT |
| [Piper](https://github.com/OHF-Voice/piper1-gpl) (`piper-tts`) | Piper voice inference, eSpeak NG phonemes | GPL-3.0 |
| [SentencePiece](https://github.com/google/sentencepiece) | Pocket TTS tokenizer | Apache-2.0 |
| [pocket-tts-turkish](https://github.com/witetech/pocket-tts-turkish) | Turkish text normalizer/frontend, vendored in `app/vendor/pocket_tts_turkish` | Apache-2.0 |
| [pocket-tts-onnx](https://huggingface.co/KevinAHM/pocket-tts-onnx) | reference ONNX generation loop that `app/tts_pocket.py` follows | CC-BY-4.0 |
| [pocket-tts-onnx-export](https://github.com/lomotron/pocket-tts-onnx-export) | exporter used to convert the Turkish model to ONNX | MIT |
| [Transformers](https://github.com/huggingface/transformers), [PEFT](https://github.com/huggingface/peft), [bitsandbytes](https://github.com/bitsandbytes-foundation/bitsandbytes), [PyTorch](https://pytorch.org) | fine-tuning (training only) | Apache-2.0 / MIT / BSD |

## Language model

* Base: [Qwen/Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507), Apache-2.0.
* Fine-tuning data: [CohereForAI/aya_dataset](https://huggingface.co/datasets/CohereForAI/aya_dataset)
  (Apache-2.0) for the 10 languages, [OpenAssistant/oasst2](https://huggingface.co/datasets/OpenAssistant/oasst2)
  (Apache-2.0) first-turn pairs to top up German, French, Italian, Polish, Dutch and Ukrainian, plus
  identity examples written for this project (`training/identity.py`).
* Training answers were self-distilled: the base model answered the prompts under strict style rules
  (`training/distill.py`); the data and the LoRA adapter are published as release assets.
* The released fine-tuned weights (`gubiai-open-4b-*.gguf`, the LoRA adapter) are a derivative of Qwen3
  and are distributed under Apache-2.0.

## Voices

### Turkish: Pocket TTS Turkish

[wite-tech/pocket-tts-turkish](https://huggingface.co/wite-tech/pocket-tts-turkish), CC-BY-4.0,
based on [Kyutai Pocket TTS](https://huggingface.co/kyutai/pocket-tts) (CC-BY-4.0). The built-in
voices are synthetic (designed from text descriptions, not recordings of real people). We
converted the model to ONNX (int8) and precomputed the voice embeddings of `female_2` (Ela),
`male_1` (Kaan) and `male_2` (Deniz).

### Other languages: Piper voices

From [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices). Only voices whose
training data is under an open licence were chosen; voices marked non-commercial, unknown or
removed at their contributors' request were left out. We store their weights as int8
(`tools/quantize_onnx.py`).

| Voice | Dataset licence |
|---|---|
| en_US kristin, norman | Public domain (LibriVox) |
| en_US joe | CC0 |
| de_DE kerstin, thorsten | CC0 |
| de_DE karlsson, it_IT riccardo | M-AILABS speech dataset (BSD-style) |
| fr_FR siwis | CC-BY 4.0 |
| fr_FR upmc (Pierre, Jessica) | CC-BY-SA 4.0 |
| es_ES davefx | CC0 |
| es_ES sharvard (M, F) | CC-BY 3.0 |
| it_IT paola | CC0 |
| it_IT serena | CC-BY 4.0 |
| pt_BR faber, cadu, jeff | CC0 |
| nl_BE nathalie, nl_NL pim, ronnie | CC0 |
| pl_PL gosia, darkman, mc_speech | CC0 |
| uk_UA ukrainian_tts (Lada, Mykyta, Tetiana) | CC0 |

### Why these 10 languages

Arabic, Chinese, Hindi, Russian and Japanese were considered, but each had fewer than three
Piper voices with an open (non "NC"/non-unknown) licence, and every language here must have
three voices.
