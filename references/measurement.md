## Obtain temporal evidence

Use the supplied local file directly. Keep processing local for local files. If only a remote attachment is available, use an authorized attachment reader to access the original when possible. If only sampled video inspection is possible, examine adjacent windows at the highest useful cadence, label times as estimates with the sample spacing, and disclose gaps. Never invent frame indices or claim full decoding in that mode. If no video is accessible ask for it.

Use Python 3.10+ with numpy, OpenCV (opencv-python or headless), ffmpeg and ffprobe on PATH. Resolve motion.py relative to this SKILL.md. Replace VIDEO, paths, frame numbers and boxes with real values. Use a fresh work directory per source.

```text
python scripts/motion.py scan VIDEO work/scan
python scripts/motion.py sheet VIDEO work/pages --start 0 --stop 32 --size 320
python scripts/motion.py track VIDEO work/title.json --start 5 --stop 21 --box 120 80 240 90
python scripts/motion.py blend VIDEO work/fade.json --start 20 --stop 35
```

- Scan decodes every frame in presentation order. Read meta.json, candidates.json and frames.jsonl. Clock starts at the first displayed video frame. Use the timestamps even for variable frame rates. Report estimated last duration if flagged. Each row describes change from the preceding frame. A one-frame event at i spans [i,i+1). The end of an interval is exclusive. The time between two keyframes is the difference of their timestamps.
- Review sheet PNGs in chronological batches with an image viewer. Sheet emits consecutive frames, omitting both range flags covers the whole clip. Inspect all changes, overlaps, short pulses and boundaries with leading/trailing context. Check quiet intervals for subtle motion too. For long clips process contiguous chunks with overlapping context and merge by absolute frame IDs. Increase --size up to native long side when small text, fine details, weak contrast or motion blur obscure evidence. Keep track of actual review coverage.
- Use dominant as a candidate screen transform around the image center, in display pixels per frame pair. Check background anchors and parallax before calling it camera motion. local contains residual flow by zero-based grid cell after removing a supported dominant transform, otherwise raw flow. Thresholds, texture, compression and downscaling can hide or mimic motion. Never treat missing vectors as proof of stillness. Abrupt changes, detail drops and brightness ramps are cues to inspect, not final effect labels.

## Measure and interpret

- Identify independent subjects, background, text, particles, masks and overlays. Keep stable IDs. Separate simultaneous tracks. For each visible change capture entry, trajectory, turning points, acceleration, overshoot, settling, hold and exit where applicable. For people describe visible body parts, pose, gaze, gestures, contact and occlusion. Distinguish screen displacement from movement relative to the scene.
- Run track per textured subject and uninterrupted interval. Pick a tight initial x y width height box in display_px. Check the center and transformed box against the frames periodically and at both ends. The tracker fits a similarity transform to features, so a background can take over. Split at cuts, drift and lost_at_frame. Re-anchor after occlusion. For textureless shapes use contour measurements or explicit visual estimates. Do not extrapolate across missing evidence.
- Inspect first and last affected frames of each transition. A flash can create two false cuts. Check whether the original scene returns. Distinguish crossfade, fade through a solid color, directional wipe, push, mask reveal, match cut and moving camera using edge movement, persistence and overlap. For blur, glow, shake, color shifts, glitch or speed ramps describe affected area, direction, frequency, intensity envelope and peak frames as supported.
- For plausible static endpoint blends run blend from the last clean A through the first clean B inclusive (stop = B+1), optionally with --box. mix estimates progress from A to B in decoded color space. Large mae_255 or wide spatial_p10_p90 calls a uniform fade into question. A moving wipe can also have a linear mean. Inspect spatial evidence. Neither mix nor brightness establishes original layer opacity.
- Track fit uses projected center progress. Blend fit uses mix. Time u runs from 0 to 1 between the first and last samples. in_p means u^p, out_p means 1-(1-u)^p, in_out_p uses symmetric half curves, smoothstep means 3u²−2u³. Choose the interval carefully. Check normalized_rmse, lateral error and individual samples. Retain the samples when no simple curve explains the path. Original keyframes, plugin settings, subframe timing and hidden layers cannot be verified from rendered frames alone.

## Assemble and check

Write draft.json with a scene description, subjects, events, optional tracks keyed by subject or event ID (embed track/blend output), and limitations. Include meaningful scene appearance, typography, layout, layering and colors for interpretation. For each event use this structure, adding relevant properties and units.

```json
{
  "subject": "title",
  "kind": "slide_in",
  "start_frame": 5,
  "end_frame": 21,
  "description": "Title moves right and slows to a stop.",
  "keyframes": [
    {"frame": 5, "center_px": [100, 90]},
    {"frame": 13, "center_px": [220, 90]},
    {"frame": 20, "center_px": [250, 90]}
  ],
  "easing_estimate": "ease_out",
  "evidence": "Tracked center checked against visible letter edges.",
  "confidence": "medium"
}
```

Use high, medium or low confidence. Describe measured values separately from interpretations and plausible alternatives. Include all observed concurrent actions, event-specific keyframes, and links to matching embedded tracks. Use explicit hold or unknown intervals for gaps. Represent a cut as a boundary at the first incoming frame with a one-frame evidence window. Avoid claiming a one-frame dissolve. Preserve transitions across scene boundaries.
