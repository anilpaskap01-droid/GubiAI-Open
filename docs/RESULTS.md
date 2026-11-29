# Results

## Fine-tuning (QLoRA)

* Steps: **10,000** (batch 1, LoRA r=16 on all linear layers, 4-bit NF4 base, lr 8e-5 cosine)
* Training examples available: 4,126 (1,013,144 tokens)
* Held-out loss (distilled answers the model never trained on): 0.554 at step 0, **0.441 at step 3,000** (shipped), 0.514 at step 10,000 (later epochs over-fit)
* Wall time: 3.38 h on an RTX 5050 Laptop GPU (8 GB)

![loss](loss.svg)

## Base vs. fine-tuned (100 held-out prompts, 10 languages, temperature 0, both Q3_K_M)

| | language correct | uses Markdown | uses emoji | mean length (chars) | says its name (identity probes) |
|---|---|---|---|---|---|
| Qwen3-4B-Instruct-2507 (base) | 98% | 6% | 11% | 288 | 90% |
| GubiAI Open 4B (fine-tuned) | 99% | 0% | 1% | 282 | 80% |
| adapter step 3000 (lowest held-out loss, shipped), on base Q3 | 99% | 0% | 1% | 281 | 85% |
| adapter step 10000, on base Q3 | 99% | 0% | 1% | 283 | 70% |

| language | base: lang / md / id | fine-tuned: lang / md / id |
|---|---|---|
| tr | 100% / 40% / 0% | 100% / 0% / 100% |
| en | 100% / 0% / 100% | 100% / 0% / 100% |
| de | 90% / 20% / 100% | 100% / 0% / 100% |
| fr | 100% / 0% / 100% | 100% / 0% / 50% |
| es | 100% / 0% / 100% | 100% / 0% / 50% |
| it | 100% / 0% / 100% | 100% / 0% / 100% |
| pt | 100% / 0% / 100% | 100% / 0% / 50% |
| nl | 90% / 0% / 100% | 90% / 0% / 100% |
| pl | 100% / 0% / 100% | 100% / 0% / 50% |
| uk | 100% / 0% / 100% | 100% / 0% / 100% |

## Voices: intelligibility (Whisper small transcription of synthesized speech)

Mean character error rate over 30 voices: **0.7%** (max 3.0%).

| voice | CER | real-time factor (CPU) |
|---|---|---|
| tr-1 Ela | 0.9% | 0.91 |
| tr-2 Kaan | 0.9% | 0.51 |
| tr-3 Deniz | 1.9% | 0.53 |
| en-1 Kristin | 0.0% | 0.50 |
| en-2 Joe | 0.0% | 0.21 |
| en-3 Norman | 0.0% | 0.29 |
| de-1 Kerstin | 0.0% | 0.20 |
| de-2 Thorsten | 0.0% | 0.22 |
| de-3 Karlsson | 0.8% | 0.20 |
| fr-1 Siwis | 0.0% | 0.24 |
| fr-2 Pierre | 3.0% | 0.23 |
| fr-3 Jessica | 1.5% | 0.09 |
| es-1 Davefx | 2.1% | 0.22 |
| es-2 Sharvard F | 0.0% | 0.22 |
| es-3 Sharvard M | 0.7% | 0.07 |
| it-1 Paola | 2.1% | 0.23 |
| it-2 Serena | 0.0% | 0.25 |
| it-3 Riccardo | 0.0% | 0.21 |
| pt-1 Faber | 0.0% | 0.23 |
| pt-2 Cadu | 0.8% | 0.20 |
| pt-3 Jeff | 0.8% | 0.24 |
| nl-1 Nathalie | 0.9% | 0.20 |
| nl-2 Pim | 0.7% | 0.18 |
| nl-3 Ronnie | 0.0% | 0.20 |
| pl-1 Gosia | 0.0% | 0.19 |
| pl-2 Darkman | 0.0% | 0.21 |
| pl-3 MC Speech | 0.0% | 0.24 |
| uk-1 Лада | 1.9% | 0.22 |
| uk-2 Микита | 0.9% | 0.06 |
| uk-3 Тетяна | 0.0% | 0.07 |

## End-to-end (HTTP API, all 10 languages × 3 voices)

Failures: **0**

| language | answer in right language | first token | voices (audio s) |
|---|---|---|---|
| tr | yes | 0.16 s | 8.95, 8.71, 9.75 |
| en | yes | 2.79 s | 13.72, 13.08, 12.38 |
| de | yes | 0.33 s | 11.47, 11.14, 13.45 |
| fr | yes | 0.28 s | 12.71, 12.12, 13.39 |
| es | yes | 0.2 s | 10.29, 10.09, 10.03 |
| it | yes | 0.13 s | 9.76, 10.38, 9.99 |
| pt | yes | 0.34 s | 8.87, 9.65, 9.34 |
| nl | yes | 0.16 s | 10.98, 12.12, 12.07 |
| pl | yes | 0.26 s | 8.77, 8.19, 6.61 |
| uk | yes | 0.17 s | 13.13, 17.18, 14.54 |

## Robustness

| check | result | detail |
|---|---|---|
| abort_then_next_request | pass | 0.7s first=300B -> 'Gökyüzü, özellikle günümüze göre güneş ışınları yansıtıldığı' |
| parallel_8_requests | pass | 5.2s {0: 200, 2: 200, 4: 200, 6: 200, 3: 200, 5: 200, 7: 200, 1: 200} |
| very_long_message | pass | You wrote "word" 104 times. |
| emoji_only_message | pass | Merhaba! Bu üç kokteyli güzelliğin ne anlama geldiğini biliy |
| mixed_scripts | pass | 2 плюс 2 дорівнює 4. |
| tts_empty_text | pass | status=200 bytes=44 |
| tts_huge_text_capped | pass | status=200 bytes=4237484 |
| tts_bad_speed_value | pass | status=200 |
| server_healthy_after | pass | ok |

## Size on disk

| part | MB |
|---|---|
| language model | 2,076 |
| llama.cpp runtime | 95 |
| Turkish voices (Pocket TTS) | 126 |
| other voices (Piper x23) | 391 |
| Python environment (.venv) | 176 |
| app code | 0 |
| **total** | **2,865** (2.86 GB) |
