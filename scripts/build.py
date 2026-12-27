"""Build the static site into out/: the tour, the tapes, and the dashboard from the installed vramstoker wheel.

The dashboard's files are copied unchanged except index.html, which gains one stylesheet, one script tag,
and a header chip that marks the replay as a recording with simulated cards.

Browsers keep scripts and styles for hours (the zone's Browser Cache TTL overrides _headers) but fetch the HTML each time,
so after a deploy a returning visitor would run old scripts on a new page. The dashboard's directory is therefore named
after its contents, and the page's own scripts and styles carry ?v=<hash>.
"""

from __future__ import annotations

import hashlib
import re
import shutil
from importlib.resources import files
from pathlib import Path

ROOT = Path(__file__).parent.parent
OUT = ROOT / "out"
# data: images: the dashboard draws its card background as an inline SVG.
# Cloudflare Web Analytics is on for the zone, as on dragonhound.dev: its edge adds the beacon script to HTML.
CSP = "; ".join(
    [
        "default-src 'self'", "script-src 'self' https://static.cloudflareinsights.com", "style-src 'self'", "img-src 'self' data:", "connect-src 'self' https://cloudflareinsights.com",
        "frame-src 'self'", "frame-ancestors 'self'", "object-src 'none'", "base-uri 'none'", "form-action 'none'",
    ]
)  # fmt: skip


def once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise SystemExit(f"expected exactly one {old!r}")
    return text.replace(old, new)


def digest(*paths: Path) -> str:
    h = hashlib.sha256()
    for p in paths:
        h.update(p.name.encode() + b"\0" + p.read_bytes())
    return h.hexdigest()[:10]


def versioned(html: str) -> str:
    """The page's own scripts and styles, each with its content's hash."""

    def add(m: re.Match) -> str:
        return f'{m[1]}{m[2]}?v={digest(OUT / m[2].lstrip("/"))}"'

    return re.sub(r'(<(?:script|link)\b[^>]*?(?:src|href)=")(/?(?:vendor/[^"?]+|demo)\.(?:js|css))"', add, html)


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(ROOT / "web", OUT)
    shutil.copytree(ROOT / "tape", OUT / "tape")
    ui = OUT / "dash" / "ui"
    shutil.copytree(str(files("vramstoker") / "ui"), ui)

    index = ui / "index.html"
    html = once(
        index.read_text(),
        '<script type="module" src="app.js"></script>',
        '<link rel="stylesheet" href="../demo.css">\n  <script src="../shim.js"></script>\n'
        '  <script type="module" src="app.js"></script>',
    )
    html = once(
        html,
        '<span class="chip" id="mode" title="admission mode">…</span>',
        '<span class="chip" id="mode" title="admission mode">…</span>\n'
        '      <span class="chip warn" id="demo-recorded" title="This dashboard is replaying recorded output on simulated cards">'
        "Recorded demo · simulated cards</span>",
    )
    index.write_text(html)

    strip = (ROOT / "web/vendor/dh/dh-strip.html").read_text()
    dash = OUT / "dash"
    name = f"dash-{digest(*sorted(p for p in dash.rglob('*') if p.is_file()))}"
    dash.rename(OUT / name)
    page, player = OUT / "index.html", OUT / "demo.js"
    player.write_text(once(player.read_text(), '"dash/ui/index.html"', f'"{name}/ui/index.html"'))
    page.write_text(
        versioned(
            once(page.read_text(), "<!-- dh-strip -->", strip[strip.index("<nav") :]).replace(
                '"dash/ui/', f'"{name}/ui/'
            )
        )
    )
    missing = OUT / "404.html"
    missing.write_text(versioned(missing.read_text()))
    (OUT / "_headers").write_text(
        f"/*\n  Content-Security-Policy: {CSP}\n  X-Frame-Options: SAMEORIGIN\n  X-Content-Type-Options: nosniff\n"
        "  Referrer-Policy: strict-origin-when-cross-origin\n  Permissions-Policy: camera=(), geolocation=(), microphone=()\n"
        "  Cross-Origin-Opener-Policy: same-origin\n  Strict-Transport-Security: max-age=31536000\n"
        # The framed dashboard is part of the same visit: no-transform keeps the edge from adding a second beacon to it.
        f"/{name}/ui/*\n  Cache-Control: public, max-age=0, must-revalidate, no-transform\n"
    )
    print(f"built {sum(1 for f in OUT.rglob('*') if f.is_file())} files into {OUT.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
