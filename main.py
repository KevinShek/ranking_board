"""PyQt6 IGDB ranking board application entry point."""

from __future__ import annotations

import sys

from PyQt6.QtGui import QFont
from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from export import BoardExporter, ExportLayout
from igdb_client import IgdbClient, IgdbError
from models import RankedGame, RankingBoard
from preview import ExportPreviewDialog
from ranking_io import parse_ranking_file
from widgets import GameSearchBar, CardLane
from config import EXPORTS_DIR, ROOT_DIR, ensure_runtime_dirs, load_settings
from cover_cache import CoverCache

STYLESHEET = """
QMainWindow, QWidget#central {
    background-color: #0b0d11;
    color: #f2f4f8;
    font-family: "Segoe UI", "DejaVu Sans", sans-serif;
}
QLabel#appBrand {
    color: #e8a54b;
    font-size: 26px;
    font-weight: 700;
    letter-spacing: 0.5px;
}
QLabel#appTagline, QLabel#sectionLabel, QLabel#lanePlaceholder {
    color: #8b93a7;
    font-size: 12px;
}
QLabel#sectionLabel {
    font-size: 13px;
    font-weight: 700;
    color: #d7dde8;
    letter-spacing: 0.4px;
}
QLineEdit, QLineEdit#titleEdit, QComboBox {
    background: #14181f;
    border: 1px solid #2a3140;
    border-radius: 8px;
    padding: 9px 12px;
    color: #f2f4f8;
    selection-background-color: #e8a54b;
}
QComboBox::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView {
    background: #14181f;
    color: #f2f4f8;
    selection-background-color: #2a3140;
}
QLineEdit:focus, QComboBox:focus { border-color: #e8a54b; }
QPushButton {
    background: #1c2230;
    border: 1px solid #2a3140;
    border-radius: 8px;
    padding: 8px 14px;
    color: #f2f4f8;
}
QPushButton:hover { background: #242b3a; border-color: #3a4356; }
QPushButton:disabled { color: #5c6578; }
QPushButton#primaryBtn {
    background: #e8a54b;
    color: #14181f;
    border: none;
    font-weight: 600;
}
QPushButton#primaryBtn:hover { background: #f0b55f; }
QScrollArea#cardLane, QWidget#laneHost {
    background: #10141b;
    border: 1px solid #1f2633;
    border-radius: 12px;
}
QFrame#gameCard {
    background: rgba(255, 255, 255, 0.04);
    border: 1px solid #1f2633;
    border-radius: 10px;
}
QFrame#gameCard[dragging="true"] {
    opacity: 0.35;
    border: 1px dashed #e8a54b;
}
QFrame#dropIndicator {
    background: #e8a54b;
    border: none;
    border-radius: 2px;
}
QLabel#rankNumber {
    color: #8b93a7;
    font-size: 18px;
    font-weight: 700;
}
QLabel#rankNumber[top="true"] { color: #e8a54b; }
QLabel#gameTitle {
    color: #f2f4f8;
    font-size: 14px;
    font-weight: 600;
}
QLabel#coverThumb {
    background: #1c2230;
    border-radius: 4px;
}
QPushButton#removeBtn, QPushButton#chipBtn {
    background: transparent;
    border: none;
    color: #8b93a7;
    padding: 0;
    font-size: 13px;
}
QPushButton#removeBtn:hover { color: #ff6b6b; }
QPushButton#chipBtn:hover { color: #e8a54b; }
QStatusBar {
    background: #0b0d11;
    color: #8b93a7;
    border-top: 1px solid #1f2633;
}
QListWidget {
    background: #14181f;
    border: 1px solid #2a3140;
    border-radius: 8px;
    color: #f2f4f8;
}
QSplitter::handle { background: #1f2633; width: 2px; }
"""


class ImportWorker(QThread):
    progress = pyqtSignal(str)
    game_ready = pyqtSignal(object)
    finished_ok = pyqtSignal(int, int)
    finished_err = pyqtSignal(str)

    def __init__(self, client: IgdbClient, names: list[str], parent=None) -> None:
        super().__init__(parent)
        self._client = client
        self._names = names

    def run(self) -> None:
        found = missing = 0
        try:
            for name in self._names:
                if self.isInterruptionRequested():
                    break
                self.progress.emit(f"Resolving “{name}”…")
                match = self._client.find_best_match(name)
                if match is None:
                    missing += 1
                    continue
                found += 1
                self.game_ready.emit(
                    RankedGame(igdb_id=match.id, name=match.name, image_id=match.image_id)
                )
            self.finished_ok.emit(found, missing)
        except IgdbError as exc:
            self.finished_err.emit(str(exc))
        except Exception as exc:  # noqa: BLE001
            self.finished_err.emit(str(exc))


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        ensure_runtime_dirs()
        self.settings = load_settings()
        self.board = RankingBoard()
        self.covers = CoverCache()
        self.exporter = BoardExporter(self.covers)
        self.client: IgdbClient | None = None
        self._import_worker: ImportWorker | None = None

        if self.settings.has_credentials:
            self.client = IgdbClient(self.settings.client_id, self.settings.client_secret)

        self.setWindowTitle("IGDB Ranking Board")
        self.resize(1100, 820)
        self.setMinimumSize(900, 680)

        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)

        brand = QLabel("RANKING BOARD")
        brand.setObjectName("appBrand")
        tagline = QLabel("Bench holds imports · drag onto the ranking · export as pyramid / list / podium")
        tagline.setObjectName("appTagline")

        self.title_edit = QLineEdit(self.board.title)
        self.title_edit.setObjectName("titleEdit")
        self.title_edit.setPlaceholderText("Board title")
        self.title_edit.textChanged.connect(self._on_title_changed)

        self.layout_combo = QComboBox()
        for value, label in ExportLayout.labels().items():
            self.layout_combo.addItem(label, value)
        self.layout_combo.setToolTip("Export / screenshot layout")

        self.search = GameSearchBar(self.client, self.covers)
        self.search.game_chosen.connect(self._on_game_chosen)
        self.search.status.connect(self._set_status)

        import_btn = QPushButton("Import to bench")
        import_btn.clicked.connect(self._import_ranking)
        clear_rank_btn = QPushButton("Clear ranking")
        clear_rank_btn.clicked.connect(self._clear_ranking)
        clear_all_btn = QPushButton("Clear all")
        clear_all_btn.clicked.connect(self._clear_all)
        save_btn = QPushButton("Preview / Save")
        save_btn.setObjectName("primaryBtn")
        save_btn.clicked.connect(self._save_image)
        copy_btn = QPushButton("Preview / Copy")
        copy_btn.clicked.connect(self._copy_screenshot)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        toolbar.addWidget(import_btn)
        toolbar.addWidget(clear_rank_btn)
        toolbar.addWidget(clear_all_btn)
        toolbar.addStretch(1)
        toolbar.addWidget(QLabel("Layout"))
        toolbar.addWidget(self.layout_combo)
        toolbar.addWidget(copy_btn)
        toolbar.addWidget(save_btn)

        bench_label = QLabel("BENCH")
        bench_label.setObjectName("sectionLabel")
        rank_label = QLabel("RANKING")
        rank_label.setObjectName("sectionLabel")

        self.bench_lane = CardLane(self.covers, "bench")
        self.rank_lane = CardLane(self.covers, "rank")
        for lane in (self.bench_lane, self.rank_lane):
            lane.drop_game.connect(self._on_drop_game)
            lane.remove_game.connect(self._on_remove_game)
            lane.promote_game.connect(self._on_promote)
            lane.demote_game.connect(self._on_demote)

        left = QWidget()
        left_l = QVBoxLayout(left)
        left_l.setContentsMargins(0, 0, 0, 0)
        left_l.addWidget(bench_label)
        left_l.addWidget(self.bench_lane, stretch=1)

        right = QWidget()
        right_l = QVBoxLayout(right)
        right_l.setContentsMargins(0, 0, 0, 0)
        right_l.addWidget(rank_label)
        right_l.addWidget(self.rank_lane, stretch=1)

        splitter = QSplitter()
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)
        splitter.setSizes([380, 620])

        layout = QVBoxLayout(central)
        layout.setContentsMargins(24, 20, 24, 12)
        layout.setSpacing(12)
        layout.addWidget(brand)
        layout.addWidget(tagline)
        layout.addWidget(self.title_edit)
        layout.addWidget(self.search)
        layout.addLayout(toolbar)
        layout.addWidget(splitter, stretch=1)

        self.setStatusBar(QStatusBar())
        if self.settings.has_credentials:
            self._set_status("Ready — search or import to the bench, then drag games into the ranking")
        else:
            self._set_status(
                "Missing credentials — copy .env.example to .env and add your Twitch Client ID/Secret"
            )

    def _selected_layout(self) -> ExportLayout:
        return ExportLayout(self.layout_combo.currentData())

    def _set_status(self, message: str) -> None:
        self.statusBar().showMessage(message)

    def _on_title_changed(self, text: str) -> None:
        self.board.title = text.strip() or "My Ranking"

    def _refresh_lanes(self) -> None:
        self.bench_lane.set_games(self.board.bench)
        self.rank_lane.set_games(self.board.games)

    def _on_game_chosen(self, result) -> None:
        game = RankedGame(igdb_id=result.id, name=result.name, image_id=result.image_id)
        if not self.board.add_to_bench(game):
            self._set_status(f"Already on the board or bench: {game.name}")
            return
        self._refresh_lanes()
        self._set_status(f"Added to bench: {game.name}")

    def _game_by_id(self, igdb_id: int) -> RankedGame | None:
        for game in self.board.games + self.board.bench:
            if game.igdb_id == igdb_id:
                return game
        return None

    def _on_drop_game(self, igdb_id: int, source: str, target_index: int) -> None:
        game = self._game_by_id(igdb_id)
        if game is None:
            return

        target = self.sender()
        if not isinstance(target, CardLane):
            return

        if target.lane_id == "rank":
            # Adjust index when moving within the same ranking list.
            if source == "rank":
                from_index = self.board.find_rank_index(igdb_id)
                if from_index < 0:
                    return
                insert_at = target_index
                if from_index < insert_at:
                    insert_at -= 1
                self.board.move_rank(from_index, insert_at)
            else:
                self.board.add_to_ranking(game, index=target_index)
            self._refresh_lanes()
            self._set_status(f"Ranked: {game.name}")
            return

        # Drop onto bench
        if source == "rank":
            idx = self.board.find_rank_index(igdb_id)
            if idx >= 0:
                self.board.remove_from_ranking(idx, to_bench=True)
                # Place at requested bench index
                self.board.bench = [g for g in self.board.bench if g.igdb_id != igdb_id]
                target_index = max(0, min(target_index, len(self.board.bench)))
                self.board.bench.insert(target_index, game)
        elif source == "bench":
            from_index = self.board.find_bench_index(igdb_id)
            if from_index < 0:
                return
            item = self.board.bench.pop(from_index)
            insert_at = target_index
            if from_index < insert_at:
                insert_at -= 1
            insert_at = max(0, min(insert_at, len(self.board.bench)))
            self.board.bench.insert(insert_at, item)
        self._refresh_lanes()
        self._set_status(f"On bench: {game.name}")

    def _on_remove_game(self, igdb_id: int) -> None:
        b = self.board.find_bench_index(igdb_id)
        if b >= 0:
            self.board.remove_from_bench(b)
            self._refresh_lanes()
            self._set_status("Removed from bench")
            return
        r = self.board.find_rank_index(igdb_id)
        if r >= 0:
            self.board.remove_from_ranking(r, to_bench=False)
            self._refresh_lanes()
            self._set_status("Removed from ranking")

    def _on_promote(self, igdb_id: int) -> None:
        game = self._game_by_id(igdb_id)
        if game is None:
            return
        if self.board.add_to_ranking(game):
            self._refresh_lanes()
            self._set_status(f"Moved to ranking #{len(self.board)}: {game.name}")

    def _on_demote(self, igdb_id: int) -> None:
        idx = self.board.find_rank_index(igdb_id)
        if idx < 0:
            return
        game = self.board.remove_from_ranking(idx, to_bench=True)
        self._refresh_lanes()
        if game:
            self._set_status(f"Moved to bench: {game.name}")

    def _clear_ranking(self) -> None:
        if not self.board.games:
            return
        answer = QMessageBox.question(
            self,
            "Clear ranking",
            "Move all ranked games back to the bench?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.board.clear_ranking(to_bench=True)
        self._refresh_lanes()
        self._set_status("Ranking cleared — games returned to bench")

    def _clear_all(self) -> None:
        if not self.board.games and not self.board.bench:
            return
        answer = QMessageBox.question(
            self,
            "Clear all",
            "Remove every game from the bench and ranking?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.board.clear_all()
        self._refresh_lanes()
        self._set_status("Board cleared")

    def _import_ranking(self) -> None:
        if self.client is None:
            QMessageBox.warning(
                self,
                "Credentials required",
                "Import needs IGDB credentials.\n\n"
                "Copy .env.example to .env and add your Twitch Client ID and Secret.",
            )
            return

        default = ROOT_DIR / "ranking.txt"
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Import ranking list",
            str(default if default.exists() else ROOT_DIR),
            "Text files (*.txt);;All files (*)",
        )
        if not path:
            return

        names = parse_ranking_file(path)
        if not names:
            QMessageBox.information(self, "Import", "No game names found in that file.")
            return
        if self._import_worker and self._import_worker.isRunning():
            self._set_status("Import already in progress")
            return

        self.search.setEnabled(False)
        self._import_worker = ImportWorker(self.client, names, self)
        self._import_worker.progress.connect(self._set_status)
        self._import_worker.game_ready.connect(self._on_import_game)
        self._import_worker.finished_ok.connect(self._on_import_done)
        self._import_worker.finished_err.connect(self._on_import_error)
        self._import_worker.start()

    def _on_import_game(self, game: RankedGame) -> None:
        if self.board.add_to_bench(game):
            self._refresh_lanes()

    def _on_import_done(self, found: int, missing: int) -> None:
        self.search.setEnabled(self.client is not None)
        msg = f"Imported {found} game" + ("" if found == 1 else "s") + " to bench"
        if missing:
            msg += f" ({missing} not found)"
        self._set_status(msg)

    def _on_import_error(self, message: str) -> None:
        self.search.setEnabled(self.client is not None)
        self._set_status(f"Import failed: {message}")
        QMessageBox.critical(self, "Import failed", message)

    def _open_preview(self) -> None:
        if not self.board.games:
            QMessageBox.information(self, "Export", "Rank at least one game before exporting.")
            return
        dialog = ExportPreviewDialog(
            self.board,
            self.exporter,
            self._selected_layout(),
            parent=self,
        )
        # Keep the main combo in sync if the user switched layout in preview.
        if dialog.exec():
            layout = dialog.selected_layout()
            index = self.layout_combo.findData(layout.value)
            if index >= 0:
                self.layout_combo.setCurrentIndex(index)
            if dialog.saved_path is not None:
                self._set_status(f"Saved {dialog.saved_path}")
            else:
                self._set_status(f"Preview closed · layout {layout.value}")
        else:
            layout = dialog.selected_layout()
            index = self.layout_combo.findData(layout.value)
            if index >= 0:
                self.layout_combo.setCurrentIndex(index)

    def _save_image(self) -> None:
        self._open_preview()

    def _copy_screenshot(self) -> None:
        # Copy also opens preview so the user can confirm layout first.
        self._open_preview()


def main() -> int:
    ensure_runtime_dirs()
    app = QApplication(sys.argv)
    app.setApplicationName("IGDB Ranking Board")
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(STYLESHEET)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
