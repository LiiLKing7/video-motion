"""Inline the local Rust/WASM glass runtime for offline playback."""
from player_files import player_file


def template():
    page = player_file('scripts/player.html')
    glass = player_file('assets/LiiLliquid.js')
    if '</script' in glass.lower() or '___GLASS___' not in page:
        raise ValueError('Check the glass runtime and player template')
    return page.replace('___GLASS___',glass)
