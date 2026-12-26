// Uses the bundled player's frame-aware layer painter and interpolation functions.
function render(ctx, frame, ms, animation, width, height) {
  for (const scene of animation.scenes) {
    if (frame >= scene.start && frame < scene.end) {
      scene.layers.forEach(layer);
    }
  }
}
