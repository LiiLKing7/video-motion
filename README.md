# Video Motion

Reconstruct a supplied video as a timed JSON document and a standalone HTML animation. The host AI reads the source frames, authors the scenes and compares the results. Local tools extract timing, motion, visual samples and optional OCR.

## One-line prompt

Attach the video to a vision-capable coding assistant with GitHub access and paste this line.

```text
https://raw.githubusercontent.com/LiiLKing7/video-motion/main/SKILL.md dagi skillni yuklab, biriktirilgan videoga qo‘lla va tekshirilgan timeline.html, timeline.json hamda renderer.js fayllarini ber.
```

[Skill instructions](SKILL.md) · [Source package](https://github.com/LiiLKing7/video-motion/archive/refs/tags/v5.2.1.zip) · [Player demo and skill downloads](https://github.com/LiiLKing7/video-motion/releases/tag/v5.2.1)

## Liquid Glass player

<img src="examples/player.jpg" alt="A compact translucent control bar on a moving blue and coral background" width="270">

The 44 px control capsule adapts to the brightness of the video. Open the three-dot menu for frame stepping, playback speed and looping. The bundled LiiLliquid Rust/WASM runtime uses WebGPU when supported. A per-pixel lens map refracts the live animation, including when WebGPU is unavailable. The overlay samples a narrow strip of the rendered canvas and stays outside the exported artwork.

Build the sample locally with Node 18 or later.

```sh
node scripts/pack.mjs examples/tides.json examples/tides.js demo.html
```

Both Python and Node exporters verify the pinned player files against [player-lock.json](scripts/player-lock.json) and download missing components from this repository. The generated HTML runs offline. The player download sends no source video or timeline to GitHub.

## Using the skill

For hosts without GitHub access, attach the offline package and a clip. Python 3.10+, NumPy and OpenCV support the analysis path. Optional tools include ffprobe for presentation timestamps, RapidOCR or Tesseract for reading text, and Playwright with Chromium for paired review. Inspect generated and source frames together before claiming a match.

The LiiLliquid library includes the rust-glass MIT license and Inter font license in its source. Preserve those notices in exported files.
