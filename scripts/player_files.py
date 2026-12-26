"""Resolve the pinned player from a verified local copy or public GitHub."""
import hashlib
import json
from pathlib import Path
import tempfile
import urllib.request
import urllib.error

ROOT = Path(__file__).resolve().parent.parent
LOCK = json.loads((ROOT/'scripts/player-lock.json').read_text(encoding='utf8'))
BASE = "https://raw.githubusercontent.com/LiiLKing7/video-motion/" + LOCK['revision'] + "/"


def player_file(name):
    digest = LOCK['files'][name]
    local = ROOT/name
    if local.is_file():
        data = local.read_bytes()
        if hashlib.sha256(data).hexdigest() == digest:
            return data.decode('utf8')
    try:
        with urllib.request.urlopen(BASE+name, timeout=30) as stream:
            data = stream.read(8*1024*1024)
    except OSError as error:
        raise RuntimeError(f'Cannot download {name}. Use the full offline ZIP or restore network access.') from error
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f'Unexpected GitHub content for {name}')
    if not local.exists():
        try:
            local.parent.mkdir(exist_ok=True, parents=True)
            with tempfile.NamedTemporaryFile(dir=local.parent, delete=False) as temp:
                temp.write(data)
            Path(temp.name).replace(local)
        except OSError:
            pass  # A read-only skill can still package the verified bytes from memory.
    print('Verified GitHub player asset:', name)
    return data.decode('utf8')


if __name__ == '__main__':
    for item in ('scripts/player.html','assets/LiiLliquid.js'):
        player_file(item)
    print('Player ready at', LOCK['revision'])
