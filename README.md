# Micro Intelligence — Research Explained

Three original narrated explainers, published at https://srdjan-ethernal.github.io/micro-intelligence-research/.

The [Micro Reasoner v0.1 prototype](prototype/README.md) now contains the versioned knowledge store, bounded retrieval/controller, proof checker and disabled-by-default local model adapter for 0.5B and 1.5B profiles. Its CI runs software checks with fixed fixtures and mock responses only. No language-model experiment or training is executed. Prototype-only changes do not re-render the videos; changes to the media workflow itself require an explicit workflow dispatch unless a media source also changed.

1. **Inside a frontier model:** components, roles, configurable application parts, quantization, pruning and distillation.
2. **Beyond the standard recipe:** Mamba / Mamba-3, diffusion language models, Coconut, tiny recursion, Titans and V-JEPA.
3. **How models are made:** data, pretraining, post-training, infrastructure, evaluations and an explicitly labelled 2027 outlook.

English narration uses the user-requested **Kokoro `af_heart`** voice. Each video includes separate Serbian and English WebVTT subtitles, downloadable scripts, chapter navigation, original diagrams and primary paper references. No music is included.

This repository performs **no model training**. GitHub Actions runs inference with an existing Kokoro speech model and renders H.264/AAC videos with FFmpeg. It does not run the proposed 0.5B / 1.5B language-model experiment. No new benchmark results are claimed.

## Editorial scope

Research snapshot: **1 January 2027**. Public architectures illustrate components; proprietary frontier internals are not assumed known. General knowledge is not a removable drawer independent of reasoning. Retrieval adds external evidence without erasing pretrained knowledge. Tiny puzzle models are not demonstrated general reasoning assistants. Forecasts and our design proposals are labelled separately from established methods and research results.

`lessons.py` contains the complete English narration, Serbian translations, scene-level source references and evidence labels. The site contains the bibliography and a proposed controlled evaluation with invented facts.

## Rebuild

Use Python 3.11, FFmpeg, espeak-ng, libsndfile and DejaVu fonts. Install the dependencies from `.github/workflows/publish.yml`, then run:

```sh
python render.py --validate
python render.py
```

The first run downloads official pretrained Kokoro assets; subsequent local runs reuse the speech cache in `build/`. `dist/manifest.json` records video durations, chapter times, file sizes and SHA-256 hashes. The workflow checks video dimensions, audio/video codecs and duration against generated narration, then publishes `dist/` to GitHub Pages. Dependency versions and FFmpeg version are retained with the published site. Exact waveforms can vary with upstream model assets and runtime versions.

## Attribution and rights

Narration scripts and diagrams are original explanatory material. Papers are linked and summarized, not reproduced. Kokoro code and model are distributed by their authors under Apache 2.0; see https://github.com/hexgrad/kokoro and https://huggingface.co/hexgrad/Kokoro-82M. Voice catalogue: https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md. Third-party components retain their own licenses. No third-party paper illustrations, recordings or music are embedded.
