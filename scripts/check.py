#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
SOURCE_PIN = ROOT / "palette" / "SOURCE.json"
PALETTE_FILES = ("apollo.json", "apollo-light.json")
EXPECTED_APPS = (
    ("sonicterm", "SonicTerm", "terminal"),
    ("wezterm", "WezTerm", "terminal"),
    ("iterm2", "iTerm2", "terminal"),
    ("apple-terminal", "Apple Terminal", "terminal"),
    ("alacritty", "Alacritty", "terminal"),
    ("windows-terminal", "Windows Terminal", "terminal"),
    ("firefox", "Firefox", "browser"),
    ("vscode", "VS Code", "editor"),
    ("visual-studio", "Visual Studio", "editor"),
    ("vim", "Vim", "editor"),
    ("nvim", "Neovim", "editor"),
    ("xcode", "Xcode", "editor"),
    ("tmux", "tmux", "multiplexer"),
    ("rmux", "RMUX", "multiplexer"),
    ("powershell", "PowerShell", "shell"),
    ("bat", "bat", "utility"),
    ("eza", "eza", "utility"),
)
EXPECTED_SLUGS = tuple(slug for slug, _, _ in EXPECTED_APPS)
MONOREPO = "https://github.com/apollo-dev-tools/apollo-theme"
ALLOWED_REPOSITORIES = frozenset({"apollo-theme", "apollo-dev-tools.github.io", "apollo-palette", "apollo-app"})
ORG_REPOSITORY_PATTERN = re.compile(r"(?:github\.com|raw\.githubusercontent\.com)/apollo-dev-tools/([\w.-]+)")
OLD_ORG_PATTERN = re.compile(r"(?:github|githubusercontent)\.com/apollo-theme\b|apollo-theme\.github\.io")
STALE_COPY = ("one night palette", "Viewport pass pending", "17 previews verified", "26 previews verified")


class SiteParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: list[str] = []
        self.links: list[str] = []
        self.images: list[dict[str, str | None]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if values.get("id"):
            self.ids.append(str(values["id"]))
        if tag == "a" and values.get("href"):
            self.links.append(str(values["href"]))
        if tag == "img":
            self.images.append(values)


def fail(message: str) -> None:
    raise AssertionError(message)


def luminance(color: str) -> float:
    values = [int(color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in values]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(first: str, second: str) -> float:
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def load_palettes() -> dict[str, dict]:
    return {
        filename: json.loads((ROOT / "palette" / filename).read_text(encoding="utf-8"))
        for filename in PALETTE_FILES
    }


def expected_hashes(source: Path = SOURCE_PIN) -> dict[str, str]:
    pinned = json.loads(source.read_text(encoding="utf-8"))["sha256"]
    if sorted(pinned) != sorted(PALETTE_FILES):
        fail(f"{source.name} must pin exactly {', '.join(PALETTE_FILES)}")
    return pinned


def check_palette(source: Path = SOURCE_PIN) -> None:
    for filename, expected_hash in expected_hashes(source).items():
        raw = (ROOT / "palette" / filename).read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != expected_hash:
            fail(f"{filename} hash mismatch: {digest}")
        data = json.loads(raw)
        if len(data["terminal"]["ansi"]) != 8 or len(data["terminal"]["bright"]) != 8:
            fail(f"{filename} must contain complete ANSI and bright tables")
        colors = data["colors"]
        canvas = colors["background"]
        for role in ("foreground", "foregroundSecondary", "foregroundInactive", "accent", "danger", "success", "info", "magenta", "cyan"):
            ratio = contrast(colors[role], canvas)
            if ratio < 4.5:
                fail(f"{filename} {role} contrast is {ratio:.2f}, below 4.5:1")
        for role, surface_role in (
            ("foregroundSecondary", "surface"),
            ("foreground", "selection"),
            ("background", "accent"),
            ("background", "danger"),
            ("background", "success"),
            ("background", "info"),
        ):
            ratio = contrast(colors[role], colors[surface_role])
            if ratio < 4.5:
                fail(f"{filename} {role}/{surface_role} contrast is {ratio:.2f}, below 4.5:1")
        if colors["ansiBrightBlack"] in data["constraints"]["restrictedColors"] and contrast(colors["ansiBrightBlack"], canvas) >= 4.5:
            fail(f"{filename} restricted bright black unexpectedly qualifies as body text")
        print(f"palette: {filename} exact sha256 {digest}; checked contrast pairs >= 4.5:1")


def check_logo() -> None:
    root = ET.parse(ROOT / "assets" / "logo.svg").getroot()
    if root.tag != "{http://www.w3.org/2000/svg}svg" or root.get("viewBox") != "100 100 824 824":
        fail("logo must use an SVG root with the expected viewBox")
    print("logo: SVG root and viewBox verified")


def check_html() -> None:
    text = (ROOT / "index.html").read_text(encoding="utf-8")
    parser = SiteParser()
    parser.feed(text)
    duplicates = sorted({value for value in parser.ids if parser.ids.count(value) > 1})
    if duplicates:
        fail(f"duplicate IDs: {duplicates}")
    app_ids = [value for value in parser.ids if value.startswith("app-")]
    expected_ids = [
        app_id
        for slug in EXPECTED_SLUGS
        for app_id in (f"app-{slug}", f"app-{slug}-dark", f"app-{slug}-light")
    ]
    if app_ids != expected_ids:
        fail(f"app IDs differ: {app_ids}")
    for palette_id in ("palette-dark", "palette-light"):
        if parser.ids.count(palette_id) != 1:
            fail(f"expected one {palette_id} anchor")
    known_ids = set(parser.ids)
    for link in parser.links:
        parsed = urlparse(link)
        if parsed.scheme and parsed.scheme != "https":
            fail(f"non-HTTPS link: {link}")
        if not parsed.scheme and link.startswith("//"):
            fail(f"protocol-relative link: {link}")
        if link.startswith("#") and link[1:] not in known_ids:
            fail(f"broken fragment: {link}")
    expected_previews = [
        (f"previews/{slug}.svg", f"Simulated {name} interface using Apollo Dark colors")
        for slug, name, _ in EXPECTED_APPS
    ]
    expected_lights = [
        (f"previews/{slug}-light.svg", f"Simulated {name} interface using Apollo Light colors")
        for slug, name, _ in EXPECTED_APPS
    ]
    expected_images = [item for pair in zip(expected_previews, expected_lights, strict=True) for item in pair]
    logo, *previews = parser.images
    if logo.get("src") != "assets/logo.svg" or logo.get("alt") != "":
        fail(f"header must start with the decorative Apollo logo: {logo}")
    if len(previews) != 2 * len(EXPECTED_APPS):
        fail(f"expected {2 * len(EXPECTED_APPS)} preview images, found {len(previews)}")
    for (source, alt), image in zip(expected_images, previews, strict=True):
        if image.get("alt") != alt or image.get("width") != "1200" or image.get("height") != "630":
            fail(f"preview lacks appearance-specific alt or exact dimensions: {image}")
        found = str(image.get("src", ""))
        if found != source:
            fail(f"preview source order differs: expected {source}, got {found}")
    for slug, name, _ in EXPECTED_APPS:
        for appearance in ("Dark", "Light"):
            label = f'aria-label="Link to {name} Apollo {appearance} appearance"'
            if label not in text:
                fail(f"missing appearance-specific preview label: {label}")
    listed = len(EXPECTED_APPS)
    if text.count('<section class="app-port"') != listed:
        fail(f"expected exactly {listed} ports")
    for slug in EXPECTED_SLUGS:
        for href in (
            f"{MONOREPO}/tree/main/{slug}",
            f"{MONOREPO}/blob/main/{slug}/README.md",
            f"{MONOREPO}/releases?q={slug}",
        ):
            if href not in parser.links:
                fail(f"port lacks monorepo link: {href}")
    if text.count(">Apollo Dark</span>") != listed or text.count(">Apollo Light</span>") != listed:
        fail(f"expected exactly {listed} visible Apollo Dark and {listed} Apollo Light labels")
    if text.count("SIMULATED PREVIEW · illustrative Apollo Dark interface, not an application screenshot.") != listed:
        fail(f"expected exactly {listed} Apollo Dark descriptive captions")
    if text.count("SIMULATED PREVIEW · illustrative Apollo Light interface, not an application screenshot.") != listed:
        fail(f"expected exactly {listed} Apollo Light descriptive captions")
    required_public_copy = (
        "<title>Apollo Dark + Apollo Light</title>",
        'content="Apollo Dark and Apollo Light ',
        'href="#palette-dark">Apollo Dark</a>',
        'href="#palette-light">Apollo Light</a>',
        'href="palette/apollo.json">Apollo Dark JSON</a>',
        'href="palette/apollo-light.json">Apollo Light JSON</a>',
        'id="palette-dark-title">Apollo Dark</h3>',
        'id="palette-light-title">Apollo Light</h3>',
    )
    for value in required_public_copy:
        if value not in text:
            fail(f"missing appearance-specific public copy: {value}")
    for stale in STALE_COPY:
        if stale in text:
            fail(f"stale public copy in index.html: {stale}")
    if re.search(r"<(script|iframe)\b", text, re.I):
        fail("site must not require scripts or iframes")
    if '<link rel="icon" type="image/svg+xml" href="assets/logo.svg">' not in text:
        fail("site must use the Apollo logo as its favicon")
    print("html: semantic inventory, fragments, links, images, and favicon verified")


def check_svgs() -> None:
    files = sorted((ROOT / "previews").glob("*.svg"))
    expected_names = sorted(
        name
        for slug in EXPECTED_SLUGS
        for name in (f"{slug}.svg", f"{slug}-light.svg")
    )
    if [path.name for path in files] != expected_names:
        fail(f"preview SVG set differs from the exact {2 * len(EXPECTED_APPS)}-file app inventory")
    palettes = load_palettes()
    layouts: set[str] = set()
    for path in files:
        appearance = "light" if path.stem.endswith("-light") else "dark"
        filename = "apollo-light.json" if appearance == "light" else "apollo.json"
        colors = palettes[filename]["colors"]
        required_styles = (
            f'.canvas{{fill:{colors["background"]}}}',
            f'.raised,.toolbar{{fill:{colors["surface"]};',
            f'.body{{fill:{colors["foreground"]};',
            f'.dim{{fill:{colors["foregroundSecondary"]};',
            f'.line-number{{fill:{colors["foregroundInactive"]};',
            f'.live,.focus{{fill:{colors["accent"]}}}',
        )
        text = path.read_text(encoding="utf-8")
        if 'width="1200" height="630"' not in text:
            fail(f"wrong social dimensions: {path.name}")
        if "SIMULATED PREVIEW" not in text:
            fail(f"missing simulation label: {path.name}")
        if "<style>" not in text or re.search(r"<(script|image|foreignObject)\b", text, re.I):
            fail(f"unsafe or externally dependent SVG: {path.name}")
        for expected in required_styles:
            if expected not in text:
                fail(f"preview palette style drift in {path.name}: {expected}")
        match = re.search(r'<g class="layout layout-([a-z-]+)">', text)
        if not match:
            fail(f"missing standards-valid layout marker: {path.name}")
        layouts.add(match.group(1))
        if 'data-layout=' in text:
            fail(f"invalid SVG data-layout attribute: {path.name}")
        slug = path.stem.removesuffix("-light")
        app = next((item for item in EXPECTED_APPS if item[0] == slug), None)
        if app is None:
            fail(f"unknown preview app: {path.name}")
        _, name, family = app
        public_name = "Apollo Light" if appearance == "light" else "Apollo Dark"
        public_stamp = "APOLLO LIGHT" if appearance == "light" else "APOLLO DARK"
        if f'<title id="title">{public_name} for {name} — simulated preview</title>' not in text:
            fail(f"preview lacks appearance-specific title: {path.name}")
        if f'<desc id="desc">A clearly labeled simulated {name} interface using the {public_name} color palette.</desc>' not in text:
            fail(f"preview lacks appearance-specific description: {path.name}")
        if f'>{public_stamp} / {family.upper()}</text>' not in text:
            fail(f"preview lacks appearance-specific top stamp: {path.name}")
        for stale in STALE_COPY:
            if stale in text:
                fail(f"stale public copy in {path.name}: {stale}")
    light_text = unescape("\n".join(
        (ROOT / "previews" / f"{slug}-light.svg").read_text(encoding="utf-8")
        for slug in EXPECTED_SLUGS
    ))
    for corrupted in (
        "Get-Apollo LightPort",
        "struct Apollo LightTheme",
        "apollo-light-dev-tools.github.io",
        "apollo-light@flight-deck",
        "PS C:\\apollo-light>",
        "● apollo-light-site",
    ):
        if corrupted in light_text:
            fail(f"light previews corrupt neutral identifier: {corrupted}")
    for preserved in (
        "Get-ApolloPort",
        "struct ApolloTheme",
        "apollo-dev-tools.github.io",
        "apollo@flight-deck",
        "PS C:\\apollo>",
        "● apollo-site",
    ):
        if preserved not in light_text:
            fail(f"light previews lost neutral identifier: {preserved}")
    wezterm = (ROOT / "previews" / "wezterm.svg").read_text(encoding="utf-8")
    vim = (ROOT / "previews" / "vim.svg").read_text(encoding="utf-8")
    firefox = (ROOT / "previews" / "firefox.svg").read_text(encoding="utf-8")
    if "color_scheme = &#x27;Apollo&#x27;" not in wezterm:
        fail("dark WezTerm preview lost native Apollo identity")
    if "g:colors_name = &#x27;apollo&#x27;" not in vim:
        fail("dark Vim preview lost native apollo identity")
    if ">Apollo Theme</text>" not in firefox:
        fail("dark Firefox preview lost official Apollo Theme identity")
    if len(layouts) < 8:
        fail(f"previews need at least 8 meaningful layouts, found {len(layouts)}")
    print(f"svg: {len(files)} safe simulations across {len(layouts)} layouts with exact variant styles")


def check_readme() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    required = (
        "![Apollo Dark for SonicTerm simulated preview](https://raw.githubusercontent.com/apollo-dev-tools/apollo-dev-tools.github.io/main/previews/sonicterm.svg)",
        "![Apollo Light for SonicTerm simulated preview](https://raw.githubusercontent.com/apollo-dev-tools/apollo-dev-tools.github.io/main/previews/sonicterm-light.svg)",
        "Unsuffixed Apollo names and preview filenames remain the stable Apollo Dark compatibility surfaces",
        "https://apollo-dev-tools.github.io/#ports",
    )
    for value in required:
        if value not in text:
            fail(f"README lacks required public copy: {value}")
    for stale in STALE_COPY:
        if stale in text:
            fail(f"stale public copy in README.md: {stale}")
    print("readme: paired appearances, compatibility, and direct ports link verified")


def check_repository_link_text(text: str, name: str) -> None:
    if OLD_ORG_PATTERN.search(text):
        fail(f"link to the old apollo-theme organization in {name}")
    for repository in ORG_REPOSITORY_PATTERN.findall(text):
        if repository.rstrip(".") not in ALLOWED_REPOSITORIES:
            fail(f"link to deleted repository {repository} in {name}")


def check_repository_links() -> None:
    scanned = [
        ROOT / "index.html", ROOT / "README.md", ROOT / "CLAUDE.md", SOURCE_PIN,
        *sorted((ROOT / "previews").glob("*.svg")),
        *sorted((ROOT / "scripts").glob("*.py")),
    ]
    for path in scanned:
        check_repository_link_text(path.read_text(encoding="utf-8"), str(path.relative_to(ROOT)))
    print(f"links: {len(scanned)} files reference only {sorted(ALLOWED_REPOSITORIES)}")


def check_generated() -> None:
    result = subprocess.run([sys.executable, str(ROOT / "scripts" / "generate.py"), "--check"], cwd=ROOT)
    if result.returncode:
        fail("generated files have drifted")
    print("generated: no drift")


def run_tests() -> None:
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_*.py")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        fail("unit tests failed")


def main() -> int:
    checks = (check_palette, check_logo, check_html, check_svgs, check_readme, check_repository_links, check_generated, run_tests)
    try:
        for check in checks:
            check()
    except (AssertionError, OSError, ValueError, json.JSONDecodeError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print("PASS: Apollo site checks complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
