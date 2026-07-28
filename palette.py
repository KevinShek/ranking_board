"""Extract a color palette from top-ranked game covers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtGui import QColor, QImage

from cover_cache import CoverCache
from models import RankedGame


@dataclass(frozen=True)
class BoardPalette:
    primary: QColor
    secondary: QColor
    tertiary: QColor
    accent: QColor
    text: QColor
    muted: QColor
    surface: QColor

    @classmethod
    def default(cls) -> BoardPalette:
        return cls(
            primary=QColor("#14181f"),
            secondary=QColor("#0b0d11"),
            tertiary=QColor("#1c2230"),
            accent=QColor("#e8a54b"),
            text=QColor("#f2f4f8"),
            muted=QColor("#8b93a7"),
            surface=QColor(255, 255, 255, 14),
        )


def _avg_color(image: QImage, step: int = 8) -> QColor:
    if image.isNull():
        return QColor("#1c2230")
    img = image.convertToFormat(QImage.Format.Format_RGB32)
    r = g = b = count = 0
    for y in range(0, img.height(), step):
        for x in range(0, img.width(), step):
            c = QColor(img.pixel(x, y))
            # Skip near-black / near-white samples so art colors dominate.
            if c.lightness() < 18 or c.lightness() > 240:
                continue
            r += c.red()
            g += c.green()
            b += c.blue()
            count += 1
    if count == 0:
        return QColor("#1c2230")
    return QColor(r // count, g // count, b // count)


def _shade(color: QColor, factor: float) -> QColor:
    return QColor(
        max(0, min(255, int(color.red() * factor))),
        max(0, min(255, int(color.green() * factor))),
        max(0, min(255, int(color.blue() * factor))),
    )


def _mix(a: QColor, b: QColor, t: float) -> QColor:
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
    )


def _readable_text(bg: QColor) -> QColor:
    return QColor("#f7f4ef") if bg.lightness() < 140 else QColor("#12141a")


def _accent_from(colors: list[QColor]) -> QColor:
    if not colors:
        return QColor("#e8a54b")
    # Prefer the most saturated sample for accent chips / rank highlights.
    best = max(colors, key=lambda c: c.saturation())
    if best.saturation() < 40:
        return QColor("#e8a54b")
    return best.lighter(115) if best.lightness() < 90 else best


def palette_from_games(games: list[RankedGame], covers: CoverCache) -> BoardPalette:
    samples: list[QColor] = []
    for game in games[:3]:
        if not game.image_id:
            continue
        path: Path | None = covers.get(game.image_id, size="cover_big")
        if path is None:
            continue
        image = QImage(str(path))
        if image.isNull():
            continue
        samples.append(_avg_color(image))

    if not samples:
        return BoardPalette.default()

    while len(samples) < 3:
        samples.append(samples[-1])

    primary = _shade(samples[0], 0.35)
    secondary = _shade(samples[1], 0.22)
    tertiary = _shade(samples[2], 0.45)
    # Keep backgrounds dark enough for the ranking aesthetic.
    primary = _mix(primary, QColor("#0b0d11"), 0.45)
    secondary = _mix(secondary, QColor("#07080b"), 0.55)
    tertiary = _mix(tertiary, QColor("#12161f"), 0.35)
    accent = _accent_from(samples)
    text = _readable_text(primary)
    muted = _mix(text, primary, 0.45)
    surface = QColor(text.red(), text.green(), text.blue(), 18)
    return BoardPalette(
        primary=primary,
        secondary=secondary,
        tertiary=tertiary,
        accent=accent,
        text=text,
        muted=muted,
        surface=surface,
    )
