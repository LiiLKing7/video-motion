# Video Motion

Reconstruct a supplied video as a timed JSON document and a standalone HTML animation. The host AI reads the source frames, authors the scenes and compares the results. Local tools extract timing, motion, visual samples and optional OCR.

[Skill instructions](SKILL.md) · [Download v5.1](https://github.com/LiiLKing7/video-motion/archive/refs/tags/v5.1.0.zip)

## Liquid Glass player

<img src="examples/player.jpg" alt="A compact translucent control bar on a moving blue and coral background" width="270">

The 44 px control capsule adapts to the brightness of the video. Open the three-dot menu for frame stepping, playback speed and looping. The bundled LiiLliquid Rust/WASM runtime uses WebGPU when supported. The fallback works with CSS backdrop filters.

Build the sample locally with Node 18 or later.

```sh
node scripts/pack.mjs examples/tides.json examples/tides.js demo.html
```

Both Python and Node exporters verify the pinned player files against [player-lock.json](scripts/player-lock.json) and download missing components from this repository. The generated HTML runs offline. The player download sends no source video or timeline to GitHub.

## Using the skill

Attach the package and a clip to a vision-capable coding assistant and ask it to follow SKILL.md. Python 3.10+, NumPy and OpenCV support the analysis path. Optional tools include ffprobe for presentation timestamps, RapidOCR or Tesseract for reading text, and Playwright with Chromium for paired review. Inspect generated and source frames together before claiming a match.

The LiiLliquid library includes the rust-glass MIT license and Inter font license in its source. Preserve those notices in exported files.
