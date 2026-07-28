"""Export preview dialog shown before saving a ranking image."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from config import EXPORTS_DIR
from export import BoardExporter, ExportLayout, copy_image_to_clipboard
from models import RankingBoard


class ExportPreviewDialog(QDialog):
    """Preview the rendered ranking, switch layouts, then save or copy."""

    def __init__(
        self,
        board: RankingBoard,
        exporter: BoardExporter,
        layout: ExportLayout,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.board = board
        self.exporter = exporter
        self._image = None
        self._saved_path: Path | None = None

        self.setWindowTitle("Export preview")
        self.resize(980, 820)
        self.setMinimumSize(720, 560)

        self.layout_combo = QComboBox()
        for value, label in ExportLayout.labels().items():
            self.layout_combo.addItem(label, value)
        index = self.layout_combo.findData(layout.value)
        if index >= 0:
            self.layout_combo.setCurrentIndex(index)
        self.layout_combo.currentIndexChanged.connect(self._refresh)

        self.meta = QLabel()
        self.meta.setObjectName("appTagline")

        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        scroll.setWidget(self.image_label)
        scroll.setObjectName("cardLane")

        top = QHBoxLayout()
        top.addWidget(QLabel("Layout"))
        top.addWidget(self.layout_combo)
        top.addStretch(1)
        top.addWidget(self.meta)

        buttons = QDialogButtonBox()
        self.save_btn = buttons.addButton("Save image…", QDialogButtonBox.ButtonRole.AcceptRole)
        self.copy_btn = buttons.addButton("Copy", QDialogButtonBox.ButtonRole.ActionRole)
        self.close_btn = buttons.addButton("Close", QDialogButtonBox.ButtonRole.RejectRole)
        self.save_btn.clicked.connect(self._save)
        self.copy_btn.clicked.connect(self._copy)
        self.close_btn.clicked.connect(self.reject)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)
        root.addLayout(top)
        root.addWidget(scroll, stretch=1)
        root.addWidget(buttons)

        self._refresh()

    def selected_layout(self) -> ExportLayout:
        return ExportLayout(self.layout_combo.currentData())

    @property
    def saved_path(self) -> Path | None:
        return self._saved_path

    def _refresh(self) -> None:
        layout = self.selected_layout()
        self._image = self.exporter.render(self.board, layout=layout)
        pix = QPixmap.fromImage(self._image)
        # Fit preview to dialog width while keeping a crisp look when scrolled.
        max_w = max(640, self.width() - 64)
        if pix.width() > max_w:
            pix = pix.scaledToWidth(max_w, Qt.TransformationMode.SmoothTransformation)
        self.image_label.setPixmap(pix)
        self.image_label.adjustSize()
        self.meta.setText(
            f"{self._image.width()}×{self._image.height()}px · {len(self.board.games)} games · {layout.value}"
        )

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._image is not None:
            # Re-fit on resize without re-rendering the full export.
            pix = QPixmap.fromImage(self._image)
            max_w = max(640, self.width() - 64)
            if pix.width() > max_w:
                pix = pix.scaledToWidth(max_w, Qt.TransformationMode.SmoothTransformation)
            self.image_label.setPixmap(pix)
            self.image_label.adjustSize()

    def _save(self) -> None:
        layout = self.selected_layout()
        default = EXPORTS_DIR / f"ranking_{layout.value}.png"
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save ranking image",
            str(default),
            "PNG image (*.png)",
        )
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        try:
            out = self.exporter.save_png(self.board, path, layout=layout)
        except OSError as exc:
            QMessageBox.critical(self, "Save failed", str(exc))
            return
        self._saved_path = out
        QMessageBox.information(self, "Saved", f"Saved ranking image to:\n{out}")
        self.accept()

    def _copy(self) -> None:
        layout = self.selected_layout()
        if self._image is None:
            self._image = self.exporter.render(self.board, layout=layout)
        fallback = EXPORTS_DIR / f"clipboard_{layout.value}.png"
        try:
            self.exporter.save_png(self.board, fallback, layout=layout)
        except OSError:
            fallback = None
        if copy_image_to_clipboard(self._image):
            msg = "Copied ranking image to clipboard"
            if fallback is not None:
                msg += f"\n\nAlso saved:\n{fallback}"
            QMessageBox.information(self, "Copied", msg)
            return
        if fallback is not None:
            QMessageBox.information(
                self,
                "Clipboard unavailable",
                f"Could not write to the system clipboard.\n\nSaved instead to:\n{fallback}",
            )
            return
        QMessageBox.warning(self, "Copy failed", "Could not copy or save the ranking image.")
