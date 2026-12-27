"""Schreibt update.json für ein Release.

Aufruf: python tools/make_update_json.py ADRESSE NOTIZEN SETUP.exe APP.apk ZIEL.json
ADRESSE ist der Ordner im Internet, in dem die beiden Programme liegen werden.
"""

import hashlib
import json
import re
import sys
from pathlib import Path


def describe(base_url: str, path: Path) -> dict[str, str | int]:
    data = path.read_bytes()
    return {
        "url": f"{base_url.rstrip('/')}/{path.name}",
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
    }


def main() -> None:
    base_url, notes, setup, apk, target = sys.argv[1:]
    source = (Path(__file__).parent.parent / "pultapp" / "__init__.py").read_text("utf-8")
    match = re.search(r'__version__ = "(\d+\.\d+\.\d+)"', source)
    if match is None:
        sys.exit("Keine Versionsnummer in pultapp/__init__.py")
    info = {
        "version": match[1],
        "notes": notes,
        "windows": describe(base_url, Path(setup)),
        "android": describe(base_url, Path(apk)),
    }
    Path(target).write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", "utf-8")


if __name__ == "__main__":
    main()
