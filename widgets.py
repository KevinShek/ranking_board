"""Search, bench, and ranking widgets with reliable drag-and-drop."""

from __future__ import annotations

from PyQt6.QtCore import (
    QByteArray,
    QEvent,
    QMimeData,
    QPoint,
    QSize,
    Qt,
    QThread,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QDrag, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from cover_cache import CoverCache
from igdb_client import GameResult, IgdbClient, IgdbError
from models import RankedGame

MIME_GAME = "application/x-ranking-game"
MIME_SOURCE = "application/x-ranking-source"


class SearchWorker(QThread):
    finished_ok = pyqtSignal(list)
    finished_err = pyqtSignal(str)

    def __init__(self, client: IgdbClient, query: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._client = client
        self._query = query

    def run(self) -> None:
        try:
            self.finished_ok.emit(self._client.search_games(self._query, limit=10))
        except IgdbError as exc:
            self.finished_err.emit(str(exc))
        except Exception as exc:  # noqa: BLE001
            self.finished_err.emit(str(exc))


class CoverLoader(QThread):
    loaded = pyqtSignal(str, str)

    def __init__(
        self,
        cache: CoverCache,
        image_id: str,
        size: str = "cover_big",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._cache = cache
        self._image_id = image_id
        self._size = size

    def run(self) -> None:
        path = self._cache.get(self._image_id, size=self._size)
        if path is not None:
            self.loaded.emit(self._image_id, str(path))


class GameSearchBar(QWidget):
    game_chosen = pyqtSignal(object)
    status = pyqtSignal(str)

    def __init__(
        self,
        client: IgdbClient | None,
        covers: CoverCache,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._client = client
        self._covers = covers
        self._worker: SearchWorker | None = None
        self._results: list[GameResult] = []

        self._input = QLineEdit()
        self._input.setPlaceholderText("Search IGDB games…")
        self._input.setClearButtonEnabled(True)

        self._add_btn = QPushButton("Add to bench")
        self._add_btn.setEnabled(False)
        self._add_btn.clicked.connect(self._add_selected)

        self._suggestions = QListWidget()
        self._suggestions.setMaximumHeight(200)
        self._suggestions.hide()
        self._suggestions.itemClicked.connect(lambda _i: self._add_btn.setEnabled(True))
        self._suggestions.itemDoubleClicked.connect(lambda _i: self._add_selected())

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self._input, stretch=1)
        row.addWidget(self._add_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addLayout(row)
        layout.addWidget(self._suggestions)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(300)
        self._debounce.timeout.connect(self._run_search)
        self._input.textChanged.connect(self._on_text_changed)
        self._input.returnPressed.connect(self._add_selected)

        if client is None:
            self.setEnabled(False)
            self._input.setPlaceholderText("Add IGDB credentials to .env to enable search")

    def _on_text_changed(self, _text: str) -> None:
        self._add_btn.setEnabled(False)
        self._debounce.start()

    def _run_search(self) -> None:
        if self._client is None:
            return
        query = self._input.text().strip()
        if len(query) < 2:
            self._suggestions.clear()
            self._suggestions.hide()
            return
        if self._worker and self._worker.isRunning():
            self._worker.wait(50)
        self.status.emit(f'Searching “{query}”…')
        self._worker = SearchWorker(self._client, query, self)
        self._worker.finished_ok.connect(self._on_results)
        self._worker.finished_err.connect(self._on_error)
        self._worker.start()

    def _on_results(self, results: list) -> None:
        self._results = list(results)
        self._suggestions.clear()
        if not results:
            self._suggestions.hide()
            self.status.emit("No games found")
            return
        for game in results:
            item = QListWidgetItem(game.name)
            item.setData(Qt.ItemDataRole.UserRole, game)
            self._suggestions.addItem(item)
        self._suggestions.show()
        self._suggestions.setCurrentRow(0)
        self._add_btn.setEnabled(True)
        self.status.emit(f"{len(results)} result" + ("" if len(results) == 1 else "s"))

    def _on_error(self, message: str) -> None:
        self._suggestions.clear()
        self._suggestions.hide()
        self.status.emit(f"Search failed: {message}")

    def _selected_game(self) -> GameResult | None:
        item = self._suggestions.currentItem()
        if item is not None:
            return item.data(Qt.ItemDataRole.UserRole)
        return self._results[0] if self._results else None

    def _add_selected(self) -> None:
        game = self._selected_game()
        if game is None:
            return
        self.game_chosen.emit(game)
        self._input.clear()
        self._suggestions.clear()
        self._suggestions.hide()
        self._add_btn.setEnabled(False)


def _make_drag_shadow(widget: QWidget) -> QPixmap:
    """Grab the card and paint a soft drop shadow behind it."""
    src = widget.grab()
    pad = 14
    out = QPixmap(src.width() + pad * 2, src.height() + pad * 2)
    out.fill(Qt.GlobalColor.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    for i, alpha in ((10, 25), (7, 45), (4, 70)):
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, alpha))
        painter.drawRoundedRect(
            pad - i // 2,
            pad - i // 2 + 3,
            src.width() + i,
            src.height() + i,
            12,
            12,
        )
    painter.setOpacity(0.92)
    painter.drawPixmap(pad, pad, src)
    painter.end()
    return out


class GameCard(QFrame):
    """Draggable game card used in bench and ranking lanes."""

    remove_clicked = pyqtSignal(int)  # igdb_id
    promote_clicked = pyqtSignal(int)
    demote_clicked = pyqtSignal(int)

    def __init__(
        self,
        game: RankedGame,
        covers: CoverCache,
        *,
        source: str,
        rank: int | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.game = game
        self.source = source
        self._rank = rank
        self._covers = covers
        self._press_pos: QPoint | None = None
        self._loader: CoverLoader | None = None

        self.setObjectName("gameCard")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setAcceptDrops(False)

        self._rank_label = QLabel("")
        self._rank_label.setObjectName("rankNumber")
        self._rank_label.setFixedWidth(40)
        self._rank_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._cover = QLabel()
        self._cover.setFixedSize(48, 64)
        self._cover.setObjectName("coverThumb")
        self._cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pix = QPixmap(48, 64)
        pix.fill(QColor("#1c2230"))
        self._cover.setPixmap(pix)

        self._title = QLabel(game.name)
        self._title.setObjectName("gameTitle")
        self._title.setWordWrap(True)

        self._action = QPushButton("↑" if source == "bench" else "↓")
        self._action.setObjectName("chipBtn")
        self._action.setFixedSize(28, 28)
        self._action.setToolTip("Move to ranking" if source == "bench" else "Move to bench")
        self._action.clicked.connect(self._on_action)

        self._remove = QPushButton("✕")
        self._remove.setObjectName("removeBtn")
        self._remove.setFixedSize(28, 28)
        self._remove.clicked.connect(lambda: self.remove_clicked.emit(self.game.igdb_id))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 8, 8)
        layout.setSpacing(10)
        layout.addWidget(self._rank_label)
        layout.addWidget(self._cover)
        layout.addWidget(self._title, stretch=1)
        layout.addWidget(self._action)
        layout.addWidget(self._remove)

        self.set_rank(rank)
        if game.image_id:
            self._loader = CoverLoader(covers, game.image_id, parent=self)
            self._loader.loaded.connect(self._on_cover)
            self._loader.start()

    def set_rank(self, rank: int | None) -> None:
        self._rank = rank
        if rank is None:
            self._rank_label.setText("·")
            self._rank_label.setProperty("top", False)
        else:
            self._rank_label.setText(f"{rank:02d}")
            self._rank_label.setProperty("top", rank <= 3)
        self._rank_label.style().unpolish(self._rank_label)
        self._rank_label.style().polish(self._rank_label)

    def _on_action(self) -> None:
        if self.source == "bench":
            self.promote_clicked.emit(self.game.igdb_id)
        else:
            self.demote_clicked.emit(self.game.igdb_id)

    def _on_cover(self, image_id: str, path: str) -> None:
        if self.game.image_id != image_id:
            return
        pix = QPixmap(path)
        if pix.isNull():
            return
        scaled = pix.scaled(
            QSize(48, 64),
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._cover.setPixmap(scaled.copy(0, 0, 48, 64))

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._press_pos = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._press_pos is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        if (event.position().toPoint() - self._press_pos).manhattanLength() < 8:
            return

        mime = QMimeData()
        mime.setData(MIME_GAME, QByteArray(str(self.game.igdb_id).encode("utf-8")))
        mime.setData(MIME_SOURCE, QByteArray(self.source.encode("utf-8")))
        mime.setText(self.game.name)

        drag = QDrag(self)
        drag.setMimeData(mime)
        shadow = _make_drag_shadow(self)
        drag.setPixmap(shadow)
        drag.setHotSpot(QPoint(shadow.width() // 3, shadow.height() // 3))
        self.setProperty("dragging", True)
        self.style().unpolish(self)
        self.style().polish(self)
        drag.exec(Qt.DropAction.MoveAction)
        self.setProperty("dragging", False)
        self.style().unpolish(self)
        self.style().polish(self)
        self._press_pos = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)


class CardLane(QScrollArea):
    """Vertical lane of GameCards that accepts drops and reorders reliably."""

    changed = pyqtSignal()
    drop_game = pyqtSignal(int, str, int)  # igdb_id, source_source, target_index
    remove_game = pyqtSignal(int)
    promote_game = pyqtSignal(int)
    demote_game = pyqtSignal(int)

    def __init__(self, covers: CoverCache, lane_id: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.lane_id = lane_id
        self._covers = covers
        self._cards: list[GameCard] = []
        self._insert_index = -1

        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setAcceptDrops(True)
        self.setObjectName("cardLane")

        self._host = QWidget()
        self._host.setObjectName("laneHost")
        self._host.setAcceptDrops(True)
        self._host.installEventFilter(self)
        self._layout = QVBoxLayout(self._host)
        self._layout.setContentsMargins(4, 4, 4, 4)
        self._layout.setSpacing(8)
        self._layout.addStretch(1)
        self.setWidget(self._host)
        self.viewport().setAcceptDrops(True)
        self.viewport().installEventFilter(self)

        self._placeholder = QLabel(
            "Drop games here to rank them" if lane_id == "rank" else "Imported & searched games land here"
        )
        self._placeholder.setObjectName("lanePlaceholder")
        self._placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._placeholder.setWordWrap(True)
        self._layout.insertWidget(0, self._placeholder)

        self._indicator = QFrame(self._host)
        self._indicator.setObjectName("dropIndicator")
        self._indicator.setFixedHeight(3)
        self._indicator.hide()

    def games(self) -> list[RankedGame]:
        return [card.game for card in self._cards]

    def set_games(self, games: list[RankedGame]) -> None:
        while self._cards:
            card = self._cards.pop()
            self._layout.removeWidget(card)
            card.deleteLater()
        for index, game in enumerate(games):
            self._insert_card(game, index)
        self._refresh_ranks()
        self._update_placeholder()

    def _insert_card(self, game: RankedGame, index: int) -> GameCard:
        rank = index + 1 if self.lane_id == "rank" else None
        card = GameCard(game, self._covers, source=self.lane_id, rank=rank, parent=self._host)
        card.remove_clicked.connect(self.remove_game.emit)
        card.promote_clicked.connect(self.promote_game.emit)
        card.demote_clicked.connect(self.demote_game.emit)
        self._cards.insert(index, card)
        self._layout.insertWidget(index, card)
        return card

    def _refresh_ranks(self) -> None:
        for i, card in enumerate(self._cards):
            card.set_rank(i + 1 if self.lane_id == "rank" else None)

    def _update_placeholder(self) -> None:
        self._placeholder.setVisible(not self._cards)

    def _host_pos(self, widget: QWidget, pos: QPoint) -> QPoint:
        return self._host.mapFrom(widget, pos)

    def _index_at_host_y(self, y: float) -> int:
        for i, card in enumerate(self._cards):
            mid = card.y() + card.height() / 2
            if y < mid:
                return i
        return len(self._cards)

    def _show_indicator(self, index: int) -> None:
        self._insert_index = index
        if not self._cards:
            self._indicator.setGeometry(8, 12, max(40, self._host.width() - 16), 3)
            self._indicator.show()
            self._indicator.raise_()
            return
        if index >= len(self._cards):
            last = self._cards[-1]
            y = last.y() + last.height() + 2
        else:
            y = max(0, self._cards[index].y() - 4)
        self._indicator.setGeometry(8, y, max(40, self._host.width() - 16), 3)
        self._indicator.show()
        self._indicator.raise_()

    def _handle_drag_move(self, widget: QWidget, event) -> bool:
        if not event.mimeData().hasFormat(MIME_GAME):
            event.ignore()
            return True
        host_pos = self._host_pos(widget, event.position().toPoint())
        self._show_indicator(self._index_at_host_y(host_pos.y()))
        event.acceptProposedAction()
        return True

    def _handle_drop(self, widget: QWidget, event) -> bool:
        self._indicator.hide()
        mime = event.mimeData()
        if not mime.hasFormat(MIME_GAME):
            event.ignore()
            return True
        igdb_id = int(bytes(mime.data(MIME_GAME)).decode("utf-8"))
        source = bytes(mime.data(MIME_SOURCE)).decode("utf-8") if mime.hasFormat(MIME_SOURCE) else ""
        host_pos = self._host_pos(widget, event.position().toPoint())
        index = (
            self._insert_index
            if self._insert_index >= 0
            else self._index_at_host_y(host_pos.y())
        )
        self._insert_index = -1
        self.drop_game.emit(igdb_id, source, index)
        event.acceptProposedAction()
        return True

    def eventFilter(self, watched, event):  # noqa: N802
        et = event.type()
        if watched in (self._host, self.viewport()):
            if et == QEvent.Type.DragEnter:
                if event.mimeData().hasFormat(MIME_GAME):
                    event.acceptProposedAction()
                    return True
            if et == QEvent.Type.DragMove:
                return self._handle_drag_move(watched, event)
            if et == QEvent.Type.Drop:
                return self._handle_drop(watched, event)
            if et == QEvent.Type.DragLeave:
                self._indicator.hide()
                self._insert_index = -1
        return super().eventFilter(watched, event)

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasFormat(MIME_GAME):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        self._handle_drag_move(self, event)

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        self._indicator.hide()
        self._insert_index = -1
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:  # noqa: N802
        self._handle_drop(self, event)
