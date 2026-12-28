"""Check the inline links and images used by the extracted Linux guides."""

from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit

root = Path(sys.argv[1]).resolve(strict=True)
for guide in sorted(root.glob("*.md")):
    for href in re.findall(r"\]\(([^)]+)\)", guide.read_text(encoding="utf-8")):
        link = urlsplit(href)
        if link.scheme or link.netloc or not link.path:
            continue
        path = Path(unquote(link.path))
        target = (root / path).resolve()
        if path.is_absolute() or root not in target.parents or not target.is_file():
            raise SystemExit(f"{guide.name} links outside the offline files: {href}")
