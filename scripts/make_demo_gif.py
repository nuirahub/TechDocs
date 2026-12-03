"""Build docs/demo.gif from real CLI output.

    python scripts/make_demo_gif.py

Runs the actual commands in `recorded` mode (offline, no API key), captures their output
and renders it as terminal frames, plus a frame with the cited page region. The commands
run against a temporary copy of config/pipeline.yaml whose database lives in a temp
folder, so local data is not touched; the frames show the commands as a user types them.
Output is trimmed only by dropping lines, never edited.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

import yaml
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "demo.gif"

WIDTH, HEIGHT = 1100, 560
PAD = 24
BG, FG, DIM, PROMPT, ACCENT = "#0f1419", "#e6e1cf", "#7f8c98", "#7fd962", "#ffb454"
FONT_SIZE = 17
QUESTION = "Which pump models are compatible with seal kit SK-40?"


def _font(size: int) -> ImageFont.FreeTypeFont:
    for name in ("CascadiaMono.ttf", "consola.ttf", "DejaVuSansMono.ttf"):
        for folder in (Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu")):
            if (folder / name).exists():
                return ImageFont.truetype(str(folder / name), size)
    return ImageFont.load_default(size)


FONT = _font(FONT_SIZE)
LINE = FONT_SIZE + 7
COLS = (WIDTH - 2 * PAD) // int(FONT.getlength("M"))


def run(args: list[str], config: Path) -> list[str]:
    result = subprocess.run(
        [sys.executable, "-m", "techdocs", *args, "--config", str(config)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return result.stdout.strip("\n").splitlines()


def frame(lines: list[tuple[str, str]], title: str) -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, 0, WIDTH, 34], fill="#1a2028")
    for i, color in enumerate(("#ff5f56", "#ffbd2e", "#27c93f")):
        draw.ellipse([16 + i * 22, 11, 28 + i * 22, 23], fill=color)
    draw.text((WIDTH // 2, 17), title, fill=DIM, font=_font(14), anchor="mm")
    y = 34 + PAD // 2
    for text, color in lines[-((HEIGHT - y - PAD) // LINE) :]:
        draw.text((PAD, y), text, fill=color, font=FONT)
        y += LINE
    return image


def wrap(text: str, color: str, indent: str = "") -> list[tuple[str, str]]:
    return [(line, color) for line in textwrap.wrap(text, COLS, subsequent_indent=indent)] or [
        ("", color)
    ]


class Scene:
    def __init__(self, title: str) -> None:
        self.title = title
        self.lines: list[tuple[str, str]] = []
        self.frames: list[tuple[Image.Image, int]] = []

    def type(self, command: str, steps: int = 8) -> None:
        for n in range(1, steps + 1):
            typed = command[: round(len(command) * n / steps)]
            cursor = "▌" if n < steps else ""
            shown = wrap(f"$ {typed}{cursor}", PROMPT, "    ")
            self.frames.append((frame(self.lines + shown, self.title), 60))
        self.lines += wrap(f"$ {command}", PROMPT, "    ")

    def show(self, output: list[str], hold: int = 2600, color=FG) -> None:
        for line in output:
            style = ACCENT if line.lstrip().startswith("[") else DIM if "mock" in line else color
            self.lines += wrap(line, style, "      ")
        self.frames.append((frame(self.lines, self.title), hold))

    def clear(self) -> None:
        self.lines = []


def citation_frame(png: Path, caption: str) -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(image)
    draw.text((PAD, PAD), caption, fill=ACCENT, font=FONT)
    crop = Image.open(png).convert("RGB")
    scale = min((WIDTH - 2 * PAD) / crop.width, (HEIGHT - 3 * PAD - LINE) / crop.height)
    crop = crop.resize((int(crop.width * scale), int(crop.height * scale)))
    image.paste(crop, ((WIDTH - crop.width) // 2, 2 * PAD + LINE))
    return image


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        raw = yaml.safe_load((ROOT / "config" / "pipeline.yaml").read_text(encoding="utf-8"))
        raw["storage"]["path"] = str(tmp_path / "techdocs.db")
        config = tmp_path / "pipeline.yaml"
        config.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")

        scene = Scene("TechDocs — recorded mode, offline")

        ingest = run(["ingest", "samples/"], config)
        scan_block, in_scan = [], False
        for line in ingest:
            if line.startswith("drive_d7_scan.pdf"):
                in_scan = True
            elif in_scan and not line.startswith("  "):
                in_scan = False
            if in_scan:
                scan_block.append(line)
        summaries = [line for line in ingest if line.endswith("ungrounded") and line[0] != " "]
        scene.type("python -m techdocs ingest samples/")
        others = [s for s in summaries if not s.startswith("drive_d7_scan")]
        scene.show(scan_block + others, hold=4200)
        scene.show([line for line in ingest if line.startswith("Graph:")], hold=1800)

        scene.clear()
        previews = tmp_path / "out"
        ask = run(["ask", QUESTION, "--preview", str(previews)], config)
        scene.type(f'python -m techdocs ask "{QUESTION}" --preview out/', steps=10)
        scene.show([line for line in ask if "preview:" not in line], hold=4200)

        first = next(line for line in ask if line.lstrip().startswith("[1]"))
        cite = citation_frame(previews / "citation_1.png", f"citation {first.strip()}")
        scene.frames.append((cite, 3200))

        scene.clear()
        candidate = "config/candidates/type_definitions.yaml"
        evaluate = run(
            ["evaluate", "--candidate", candidate, "--out", str(tmp_path / "eval")], config
        )
        scene.type(f"python -m techdocs evaluate --candidate {candidate}", steps=10)
        scene.show([line for line in evaluate if line.strip()], hold=5000)

    OUT.parent.mkdir(exist_ok=True)
    images = [image for image, _ in scene.frames]
    durations = [duration for _, duration in scene.frames]
    images[0].save(
        OUT,
        save_all=True,
        append_images=images[1:],
        duration=durations,
        loop=0,
        optimize=True,
    )
    print(f"{OUT.relative_to(ROOT)}: {len(images)} frames, {OUT.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
