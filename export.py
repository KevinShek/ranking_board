"""Render ranking boards in multiple aesthetic layouts."""

from __future__ import annotations

from enum import Enum
from pathlib import Path

from PyQt6.QtCore import QByteArray, QBuffer, QIODevice, QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtCore import QMimeData

from cover_cache import CoverCache
from models import RankedGame, RankingBoard
from palette import BoardPalette, palette_from_games


class ExportLayout(str, Enum):
    PYRAMID = "pyramid"
    LIST = "list"
    PODIUM = "podium"
    PODIUM_COMPACT = "podium_compact"
    COVER_BANNER = "cover_banner"
    SPOTLIGHT = "spotlight"
    GRID = "grid"

    @classmethod
    def labels(cls) -> dict[str, str]:
        return {
            cls.PYRAMID.value: "Pyramid",
            cls.LIST.value: "Classic List",
            cls.PODIUM.value: "Podium",
            cls.PODIUM_COMPACT.value: "Podium Compact",
            cls.COVER_BANNER.value: "Cover Banners",
            cls.SPOTLIGHT.value: "Spotlight",
            cls.GRID.value: "Cover Grid",
        }


def copy_image_to_clipboard(image: QImage) -> bool:
    """Copy an image using PNG mime data (more reliable than setImage alone)."""
    if image.isNull():
        return False

    png = QByteArray()
    buffer = QBuffer(png)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        return False
    buffer.close()

    mime = QMimeData()
    mime.setData("image/png", png)
    mime.setImageData(image)
    # Also expose as a pixmap payload inside the same mime object where supported.
    mime.setData("application/x-qt-image", png)

    QGuiApplication.clipboard().setMimeData(mime)
    return True


class BoardExporter:
    def __init__(self, cover_cache: CoverCache) -> None:
        self._covers = cover_cache

    def render(
        self,
        board: RankingBoard,
        layout: ExportLayout | str = ExportLayout.PYRAMID,
        width: int = 1000,
    ) -> QImage:
        layout_id = ExportLayout(layout)
        palette = palette_from_games(board.games, self._covers)
        renderers = {
            ExportLayout.LIST: self._render_list,
            ExportLayout.PODIUM: self._render_podium,
            ExportLayout.PODIUM_COMPACT: self._render_podium_compact,
            ExportLayout.COVER_BANNER: self._render_cover_banners,
            ExportLayout.SPOTLIGHT: self._render_spotlight,
            ExportLayout.GRID: self._render_grid,
            ExportLayout.PYRAMID: self._render_pyramid,
        }
        return renderers[layout_id](board, palette, width)

    def save_png(
        self,
        board: RankingBoard,
        path: Path | str,
        layout: ExportLayout | str = ExportLayout.PYRAMID,
        width: int = 1000,
    ) -> Path:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        image = self.render(board, layout=layout, width=width)
        if not image.save(str(out), "PNG"):
            raise OSError(f"Failed to save ranking image to {out}")
        return out

    def _fonts(self) -> tuple[QFont, QFont, QFont, QFont]:
        title = QFont("Segoe UI", 28, QFont.Weight.Bold)
        if not title.exactMatch():
            title = QFont("DejaVu Sans", 28, QFont.Weight.Bold)
        return (
            title,
            QFont(title.family(), 11),
            QFont(title.family(), 18, QFont.Weight.Bold),
            QFont(title.family(), 13, QFont.Weight.DemiBold),
        )

    def _begin(self, width: int, height: int, palette: BoardPalette) -> tuple[QImage, QPainter]:
        image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        self._paint_background(painter, width, height, palette)
        return image, painter

    def _paint_background(
        self,
        painter: QPainter,
        width: int,
        height: int,
        palette: BoardPalette,
    ) -> None:
        base = QLinearGradient(0, 0, width * 0.2, height)
        base.setColorAt(0.0, palette.primary)
        base.setColorAt(0.55, palette.tertiary)
        base.setColorAt(1.0, palette.secondary)
        painter.fillRect(0, 0, width, height, base)

        glow = QRadialGradient(QPointF(width * 0.5, height * 0.12), width * 0.55)
        accent = QColor(palette.accent)
        accent.setAlpha(70)
        glow.setColorAt(0.0, accent)
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(0, 0, width, height, glow)

        side = QRadialGradient(QPointF(width * 0.08, height * 0.7), width * 0.45)
        sec = QColor(palette.secondary)
        sec.setAlpha(120)
        side.setColorAt(0.0, sec)
        side.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(0, 0, width, height, side)

    def _draw_header(
        self,
        painter: QPainter,
        board: RankingBoard,
        palette: BoardPalette,
        width: int,
        margin: int,
        title_font: QFont,
        subtitle_font: QFont,
    ) -> int:
        painter.setPen(palette.accent)
        painter.setFont(title_font)
        painter.drawText(
            QRectF(margin, margin, width - margin * 2, 48),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            board.title or "My Ranking",
        )
        painter.setPen(palette.muted)
        painter.setFont(subtitle_font)
        count_label = f"{len(board.games)} game" + ("" if len(board.games) == 1 else "s")
        painter.drawText(
            QRectF(margin, margin + 44, width - margin * 2, 22),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            count_label,
        )
        return margin + 84

    def _draw_footer(
        self,
        painter: QPainter,
        palette: BoardPalette,
        width: int,
        height: int,
        margin: int,
        subtitle_font: QFont,
    ) -> None:
        painter.setPen(palette.muted)
        painter.setFont(subtitle_font)
        painter.drawText(
            QRectF(margin, height - margin - 18, width - margin * 2, 18),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            "Powered by IGDB",
        )

    def _cover_pixmap(self, game: RankedGame, size: QSize) -> QPixmap:
        placeholder = QPixmap(size)
        placeholder.fill(QColor("#1c2230"))
        if not game.image_id:
            return placeholder
        path = self._covers.get(game.image_id, size="cover_big_2x")
        if path is None:
            path = self._covers.get(game.image_id, size="cover_big")
        if path is None:
            return placeholder
        pix = QPixmap(str(path))
        if pix.isNull():
            return placeholder
        scaled = pix.scaled(
            size,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        x = max(0, (scaled.width() - size.width()) // 2)
        y = max(0, (scaled.height() - size.height()) // 2)
        return scaled.copy(x, y, size.width(), size.height())

    def _rounded_cover(
        self,
        painter: QPainter,
        game: RankedGame,
        rect: QRectF,
        radius: float = 10.0,
        ring: QColor | None = None,
    ) -> None:
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        painter.save()
        painter.setClipPath(path)
        pix = self._cover_pixmap(game, QSize(max(1, int(rect.width())), max(1, int(rect.height()))))
        painter.drawPixmap(rect.toRect(), pix)
        painter.restore()
        if ring is not None:
            painter.setPen(ring)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), radius, radius)

    def _cover_backdrop(
        self,
        painter: QPainter,
        game: RankedGame,
        rect: QRectF,
        radius: float = 12.0,
        darken: float = 0.55,
    ) -> None:
        """Paint a cover crop as a row/card background with a dark scrim for text."""
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        painter.save()
        painter.setClipPath(path)
        pix = self._cover_pixmap(game, QSize(max(1, int(rect.width())), max(1, int(rect.height()))))
        painter.drawPixmap(rect.toRect(), pix)
        scrim = QLinearGradient(rect.topLeft(), rect.topRight())
        scrim.setColorAt(0.0, QColor(0, 0, 0, int(230 * darken)))
        scrim.setColorAt(0.45, QColor(0, 0, 0, int(180 * darken)))
        scrim.setColorAt(1.0, QColor(0, 0, 0, int(120 * darken)))
        painter.fillRect(rect, scrim)
        painter.restore()
        painter.setPen(QColor(255, 255, 255, 28))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)

    def _wrapped_name(
        self,
        painter: QPainter,
        text: str,
        rect: QRectF,
        font: QFont,
        color: QColor,
        align: Qt.AlignmentFlag,
    ) -> None:
        painter.setPen(color)
        painter.setFont(font)
        painter.drawText(rect, int(align) | int(Qt.TextFlag.TextWordWrap), text)

    def _rank_badge(
        self,
        painter: QPainter,
        rect: QRectF,
        rank: int,
        palette: BoardPalette,
        rank_font: QFont,
        *,
        filled: bool = True,
    ) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        if filled:
            painter.setBrush(palette.accent if rank <= 3 else QColor(0, 0, 0, 160))
        else:
            painter.setBrush(QColor(0, 0, 0, 150))
        painter.drawRoundedRect(rect, 6, 6)
        painter.setPen(QColor("#12141a") if rank <= 3 and filled else palette.text)
        painter.setFont(rank_font)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, str(rank))

    def _draw_rest_rows(
        self,
        painter: QPainter,
        games: list[RankedGame],
        start_rank: int,
        y: float,
        width: int,
        margin: int,
        palette: BoardPalette,
        rank_font: QFont,
        name_font: QFont,
        row_h: int = 88,
        *,
        cover_backed: bool = False,
    ) -> float:
        for offset, game in enumerate(games):
            rank = start_rank + offset
            row_top = y + offset * row_h
            row = QRectF(margin, row_top, width - margin * 2, row_h - 10)
            if cover_backed:
                self._cover_backdrop(painter, game, row, radius=10, darken=0.62)
            else:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(palette.surface)
                painter.drawRoundedRect(row, 10, 10)

            self._rank_badge(
                painter,
                QRectF(row.x() + 12, row.y() + (row.height() - 28) / 2, 36, 28),
                rank,
                palette,
                rank_font,
            )
            cover = QRectF(row.x() + 60, row.y() + 8, 48, 64)
            self._rounded_cover(painter, game, cover, radius=8)
            self._wrapped_name(
                painter,
                game.name,
                QRectF(cover.right() + 16, row.y(), row.right() - cover.right() - 24, row.height()),
                name_font,
                palette.text,
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            )
        return y + len(games) * row_h

    def _pyramid_rows(self, count: int) -> list[int]:
        """Build a pyramid capped at 3 per row so covers stay large and names readable."""
        if count <= 0:
            return []
        rows: list[int] = []
        remaining = count
        width = 1
        while remaining > 0:
            take = min(width, remaining, 3)
            rows.append(take)
            remaining -= take
            if width < 3:
                width += 1
        return rows

    def _elide_wrapped(
        self,
        painter: QPainter,
        text: str,
        font: QFont,
        max_width: float,
        max_height: float,
    ) -> str:
        """Fit text into a box; elide the last visible line if needed."""
        fm = QFontMetrics(font)
        lines: list[str] = []
        words = text.split()
        if not words:
            return text
        current = words[0]
        for word in words[1:]:
            trial = f"{current} {word}"
            if fm.horizontalAdvance(trial) <= max_width:
                current = trial
            else:
                lines.append(current)
                current = word
        lines.append(current)

        line_h = fm.height()
        max_lines = max(1, int(max_height // max(line_h, 1)))
        if len(lines) <= max_lines:
            return "\n".join(lines)
        kept = lines[:max_lines]
        kept[-1] = fm.elidedText(kept[-1], Qt.TextElideMode.ElideRight, int(max_width))
        return "\n".join(kept)

    def _render_pyramid(
        self,
        board: RankingBoard,
        palette: BoardPalette,
        width: int,
    ) -> QImage:
        margin = 32
        title_font, subtitle_font, rank_font, name_font = self._fonts()
        name_font = QFont(name_font.family(), 13, QFont.Weight.DemiBold)
        rows = self._pyramid_rows(len(board.games))
        if not rows:
            image, painter = self._begin(width, 360, palette)
            self._draw_header(painter, board, palette, width, margin, title_font, subtitle_font)
            self._draw_footer(painter, palette, width, 360, margin, subtitle_font)
            painter.end()
            return image

        max_cols = max(rows)
        gap = 22
        usable = width - margin * 2
        # Fill the widest row almost edge-to-edge (matches podium/list visual weight).
        base_cw = (usable - gap * (max_cols - 1)) / max_cols
        name_band = 72

        row_sizes: list[tuple[float, float]] = []
        for row_count in rows:
            boost = 1.0 + max(0, (max_cols - row_count)) * 0.18
            cw = min(base_cw * boost, usable * 0.50)
            max_fit = (usable - gap * (row_count - 1)) / row_count
            cw = min(cw, max_fit)
            ch = cw * 1.35
            row_sizes.append((cw, ch))

        content_h = sum(ch + name_band + 18 for _cw, ch in row_sizes)
        height = int(max(margin * 2 + 84 + 36 + content_h, 480))
        image, painter = self._begin(width, height, palette)
        y = float(self._draw_header(painter, board, palette, width, margin, title_font, subtitle_font))

        index = 0
        for row_i, row_count in enumerate(rows):
            cw, ch = row_sizes[row_i]
            total_w = row_count * cw + (row_count - 1) * gap
            start_x = (width - total_w) / 2
            label_w = min(cw + gap * 0.9, cw * 1.35)

            for col in range(row_count):
                game = board.games[index]
                rank = index + 1
                x = start_x + col * (cw + gap)
                cover_rect = QRectF(x, y, cw, ch)
                ring = palette.accent if rank <= 3 else QColor(255, 255, 255, 40)
                self._rounded_cover(painter, game, cover_rect, radius=14, ring=ring)
                self._rank_badge(
                    painter,
                    QRectF(x + 10, y + 10, 40, 28),
                    rank,
                    palette,
                    rank_font,
                )

                label_x = x + cw / 2 - label_w / 2
                label_rect = QRectF(label_x, y + ch + 10, label_w, name_band - 12)
                fitted = self._elide_wrapped(
                    painter, game.name, name_font, label_rect.width() - 6, label_rect.height()
                )
                painter.setPen(palette.text)
                painter.setFont(name_font)
                painter.drawText(
                    label_rect,
                    int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
                    | int(Qt.TextFlag.TextWordWrap),
                    fitted,
                )
                index += 1
            y += ch + name_band + 18

        self._draw_footer(painter, palette, width, height, margin, subtitle_font)
        painter.end()
        return image

    def _render_list(
        self,
        board: RankingBoard,
        palette: BoardPalette,
        width: int,
    ) -> QImage:
        margin = 48
        row_h = 112
        height = max(84 + len(board.games) * row_h + 40 + margin * 2, 320)
        title_font, subtitle_font, rank_font, name_font = self._fonts()
        image, painter = self._begin(width, height, palette)
        y = self._draw_header(painter, board, palette, width, margin, title_font, subtitle_font)
        self._draw_rest_rows(
            painter,
            board.games,
            1,
            y,
            width,
            margin,
            palette,
            rank_font,
            name_font,
            row_h=row_h,
        )
        self._draw_footer(painter, palette, width, height, margin, subtitle_font)
        painter.end()
        return image

    def _podium_slots(
        self,
        *,
        compact: bool,
    ) -> list[tuple[int, float, int, int, int]]:
        """(rank, x_frac, cover_w, cover_h, pedestal_h) with bottoms aligned."""
        if compact:
            return [
                (2, 0.28, 110, 146, 48),
                (1, 0.50, 132, 176, 72),
                (3, 0.72, 110, 146, 36),
            ]
        return [
            (2, 0.30, 150, 200, 64),
            (1, 0.50, 180, 240, 96),
            (3, 0.70, 150, 200, 48),
        ]

    def _render_podium_section(
        self,
        painter: QPainter,
        top: list[RankedGame],
        y: float,
        width: int,
        palette: BoardPalette,
        rank_font: QFont,
        name_font: QFont,
        *,
        compact: bool,
    ) -> float:
        """Draw top-3 podium with aligned pedestals. Returns y below the section."""
        if not top:
            return y

        slots = self._podium_slots(compact=compact)
        name_h = 40 if compact else 46
        gap_cover_to_name = 8
        gap_name_to_pedestal = 8
        max_cover_h = max(s[3] for s in slots)
        max_pedestal = max(s[4] for s in slots)

        # Shared baseline: bottom of all pedestals.
        section_top = y + 8
        cover_band = max_cover_h
        pedestal_bottom = (
            section_top + cover_band + gap_cover_to_name + name_h + gap_name_to_pedestal + max_pedestal
        )

        for rank, x_frac, cw, ch, pedestal_h in slots:
            if rank > len(top):
                continue
            game = top[rank - 1]
            x = width * x_frac - cw / 2
            pedestal_top = pedestal_bottom - pedestal_h
            name_top = pedestal_top - gap_name_to_pedestal - name_h
            cover_y = name_top - gap_cover_to_name - ch

            # Pedestal block — short stand under the cover, bottoms aligned.
            pedestal = QRectF(x + 4, pedestal_top, cw - 8, pedestal_h)
            grad = QLinearGradient(pedestal.topLeft(), pedestal.bottomLeft())
            if rank == 1:
                top_c = QColor(palette.accent)
                top_c.setAlpha(210)
                bot_c = QColor(palette.accent.darker(160))
                bot_c.setAlpha(200)
            else:
                top_c = QColor(palette.tertiary)
                top_c.setAlpha(200)
                bot_c = QColor(0, 0, 0, 120)
            grad.setColorAt(0.0, top_c)
            grad.setColorAt(1.0, bot_c)
            painter.setPen(QColor(255, 255, 255, 35))
            painter.setBrush(grad)
            painter.drawRoundedRect(pedestal, 8, 8)

            painter.setPen(QColor("#12141a") if rank == 1 else palette.text)
            painter.setFont(rank_font)
            painter.drawText(pedestal, Qt.AlignmentFlag.AlignCenter, str(rank))

            self._rounded_cover(
                painter,
                game,
                QRectF(x, cover_y, cw, ch),
                radius=14,
                ring=palette.accent,
            )
            self._wrapped_name(
                painter,
                game.name,
                QRectF(x - 8, name_top, cw + 16, name_h),
                name_font,
                palette.text,
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            )

        return pedestal_bottom + (18 if compact else 28)

    def _render_podium(
        self,
        board: RankingBoard,
        palette: BoardPalette,
        width: int,
    ) -> QImage:
        return self._render_podium_family(board, palette, width, compact=False)

    def _render_podium_compact(
        self,
        board: RankingBoard,
        palette: BoardPalette,
        width: int,
    ) -> QImage:
        return self._render_podium_family(board, palette, width, compact=True)

    def _render_podium_family(
        self,
        board: RankingBoard,
        palette: BoardPalette,
        width: int,
        *,
        compact: bool,
    ) -> QImage:
        margin = 36 if compact else 40
        title_font, subtitle_font, rank_font, name_font = self._fonts()
        top = board.games[:3]
        rest = board.games[3:]
        row_h = 76 if compact else 88

        # Pre-measure podium section height using the same math as the renderer.
        slots = self._podium_slots(compact=compact)
        max_cover_h = max((s[3] for s in slots), default=0)
        max_pedestal = max((s[4] for s in slots), default=0)
        name_h = 40 if compact else 46
        podium_h = (
            8 + max_cover_h + 8 + name_h + 8 + max_pedestal + (18 if compact else 28)
            if top
            else 0
        )
        height = max(
            margin * 2 + 84 + podium_h + len(rest) * row_h + 36,
            420,
        )

        image, painter = self._begin(width, height, palette)
        y = self._draw_header(painter, board, palette, width, margin, title_font, subtitle_font)
        y = self._render_podium_section(
            painter,
            top,
            y,
            width,
            palette,
            rank_font,
            name_font,
            compact=compact,
        )
        self._draw_rest_rows(
            painter,
            rest,
            4,
            y,
            width,
            margin,
            palette,
            rank_font,
            name_font,
            row_h=row_h,
            cover_backed=compact,
        )
        self._draw_footer(painter, palette, width, height, margin, subtitle_font)
        painter.end()
        return image

    def _render_cover_banners(
        self,
        board: RankingBoard,
        palette: BoardPalette,
        width: int,
    ) -> QImage:
        margin = 40
        row_h = 100
        title_font, subtitle_font, rank_font, name_font = self._fonts()
        height = max(margin * 2 + 84 + len(board.games) * row_h + 36, 360)
        image, painter = self._begin(width, height, palette)
        y = self._draw_header(painter, board, palette, width, margin, title_font, subtitle_font)

        for index, game in enumerate(board.games, start=1):
            row = QRectF(margin, y + (index - 1) * row_h, width - margin * 2, row_h - 12)
            self._cover_backdrop(painter, game, row, radius=14, darken=0.58)

            # Rank pill
            self._rank_badge(
                painter,
                QRectF(row.x() + 16, row.y() + (row.height() - 32) / 2, 44, 32),
                index,
                palette,
                rank_font,
            )
            # Small sharp cover thumb on the right edge for clarity
            thumb = QRectF(row.right() - 70, row.y() + 10, 54, 72)
            self._rounded_cover(painter, game, thumb, radius=8, ring=QColor(255, 255, 255, 50))

            self._wrapped_name(
                painter,
                game.name,
                QRectF(row.x() + 76, row.y(), row.width() - 160, row.height()),
                name_font,
                QColor("#f7f4ef"),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            )

        self._draw_footer(painter, palette, width, height, margin, subtitle_font)
        painter.end()
        return image

    def _render_spotlight(
        self,
        board: RankingBoard,
        palette: BoardPalette,
        width: int,
    ) -> QImage:
        margin = 40
        title_font, subtitle_font, rank_font, name_font = self._fonts()
        if not board.games:
            image, painter = self._begin(width, 360, palette)
            self._draw_header(painter, board, palette, width, margin, title_font, subtitle_font)
            self._draw_footer(painter, palette, width, 360, margin, subtitle_font)
            painter.end()
            return image

        hero = board.games[0]
        rest = board.games[1:]
        row_h = 78
        hero_h = 420
        height = max(margin * 2 + 84 + max(hero_h, len(rest) * row_h) + 36, 520)
        image, painter = self._begin(width, height, palette)
        y = self._draw_header(painter, board, palette, width, margin, title_font, subtitle_font)

        left_w = width * 0.42
        hero_rect = QRectF(margin, y, left_w - margin, hero_h)
        self._rounded_cover(painter, hero, hero_rect, radius=18, ring=palette.accent)
        self._rank_badge(
            painter,
            QRectF(hero_rect.x() + 16, hero_rect.y() + 16, 48, 34),
            1,
            palette,
            rank_font,
        )
        # Name plate using cover strip
        plate = QRectF(hero_rect.x() + 12, hero_rect.bottom() - 78, hero_rect.width() - 24, 58)
        self._cover_backdrop(painter, hero, plate, radius=10, darken=0.7)
        self._wrapped_name(
            painter,
            hero.name,
            plate.adjusted(12, 4, -12, -4),
            name_font,
            QColor("#f7f4ef"),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
        )

        list_x = left_w + 12
        for offset, game in enumerate(rest):
            rank = offset + 2
            row = QRectF(list_x, y + offset * row_h, width - list_x - margin, row_h - 10)
            self._cover_backdrop(painter, game, row, radius=10, darken=0.65)
            self._rank_badge(
                painter,
                QRectF(row.x() + 10, row.y() + (row.height() - 26) / 2, 34, 26),
                rank,
                palette,
                rank_font,
            )
            thumb = QRectF(row.x() + 54, row.y() + 7, 42, 56)
            self._rounded_cover(painter, game, thumb, radius=6)
            self._wrapped_name(
                painter,
                game.name,
                QRectF(thumb.right() + 12, row.y(), row.right() - thumb.right() - 16, row.height()),
                name_font,
                QColor("#f7f4ef"),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            )

        self._draw_footer(painter, palette, width, height, margin, subtitle_font)
        painter.end()
        return image

    def _render_grid(
        self,
        board: RankingBoard,
        palette: BoardPalette,
        width: int,
    ) -> QImage:
        margin = 40
        title_font, subtitle_font, rank_font, name_font = self._fonts()
        count = max(1, len(board.games))
        cols = 4 if count > 6 else 3 if count > 3 else max(1, count)
        rows = (count + cols - 1) // cols
        gap = 16
        cell_w = (width - margin * 2 - gap * (cols - 1)) / cols
        cover_h = cell_w * 1.33
        name_h = 42
        cell_h = cover_h + name_h
        height = int(max(margin * 2 + 84 + rows * (cell_h + gap) + 24, 400))

        image, painter = self._begin(width, height, palette)
        y = self._draw_header(painter, board, palette, width, margin, title_font, subtitle_font)

        for index, game in enumerate(board.games):
            rank = index + 1
            r, c = divmod(index, cols)
            x = margin + c * (cell_w + gap)
            top = y + r * (cell_h + gap)
            cover = QRectF(x, top, cell_w, cover_h)
            self._rounded_cover(
                painter,
                game,
                cover,
                radius=12,
                ring=palette.accent if rank <= 3 else QColor(255, 255, 255, 35),
            )
            self._rank_badge(
                painter,
                QRectF(x + 8, top + 8, 34, 24),
                rank,
                palette,
                rank_font,
            )
            # Name on a cover-derived strip under the art
            band = QRectF(x, top + cover_h - 4, cell_w, name_h)
            self._cover_backdrop(painter, game, band, radius=8, darken=0.72)
            self._wrapped_name(
                painter,
                game.name,
                band.adjusted(8, 4, -8, -4),
                QFont(name_font.family(), 11, QFont.Weight.DemiBold),
                QColor("#f7f4ef"),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            )

        self._draw_footer(painter, palette, width, height, margin, subtitle_font)
        painter.end()
        return image
