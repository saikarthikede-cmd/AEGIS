# Indian-name lexicon provenance

## Source and license

The current lexicon is derived from the **NVIDIA Nemotron-Personas-India** dataset,
CC BY 4.0:

- Dataset: <https://huggingface.co/datasets/nvidia/Nemotron-Personas-India>
- Dataset card: <https://huggingface.co/datasets/nvidia/Nemotron-Personas-India/blob/main/README.md>
- License: <https://creativecommons.org/licenses/by/4.0/>
- Dataset card repository revision: `adefeefcc0fc3f85726d20bed0e4ed8d66372a54` (metadata revision)
- Sample access date: 2026-12-23 via the Hugging Face Dataset Viewer API (`rows` endpoint); that API response did not expose immutable shard commit metadata, so this derivative is not claimed to be reproducible from a fixed parquet revision.
- Split: `en_IN`
- Data service: Hugging Face Dataset Viewer `rows` API
- Source shard files: `data/en_IN-00000-of-00011.parquet`, `data/en_IN-00001-of-00011.parquet`, and `data/en_IN-00002-of-00011.parquet`
- Sampled rows: 272,728 (three of eleven shards)
- States/UTs represented in sampled rows: all 36

The dataset card says personas are synthetic and aligned to India's 2011 census and other demographic distributions. It reports about 560,000 unique names overall, but does not provide dedicated first-/last-name fields. For this derivative, the extractor takes only the leading name phrase before the first comma in each `professional_persona` field, validates a narrow capitalised 2–6-token phrase, then counts individual tokens. It retains tokens occurring at least twice in the sampled source. This avoids importing prose mentions or any AEGIS benchmark name.

The resulting file contains **17,644 unique tokens**, above the requested 2,000. It is a sampled derivative, not the dataset's full name inventory. Source shards are not included in this repository; extraction scripts and audit output were kept in the approved temp folder during this build.

## Attribution

This derivative is distributed under CC BY 4.0. Attribution: **NVIDIA, Nemotron-Personas-India, version 1.0 (2025-10-13), CC BY 4.0**, with modifications (name-lead-in extraction, tokenization, case-folding, frequency threshold >=2, and filtering to capitalised Latin-letter tokens). This source is a synthetic persona dataset grounded in demographic distributions; the derived lexicon is not a registry of real persons and must only be used as one signal for privacy detection.

## Coverage and limitation

On the current AEGIS visible made-up-name benchmark (68 person samples), **55/55 (100%)** names with at least one word in the lexicon were detected and **7/13 (53.8%)** names without any lexicon word were detected; total **62/68 (91.2%)**. This is a narrow, partly overlapping synthetic benchmark, not an independent or held-out estimate. The reviewer's held-out set remains the meaningful generalization check. Rare, novel, non-Latin and transliterated names may still be missed.
