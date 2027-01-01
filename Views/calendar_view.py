from PySide6.QtCore import QDate, Qt, Signal, QTimer
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QGridLayout, QScrollArea, QFrame, QPushButton, QProgressBar)
from welcome_view import centered


class CalendarView(QWidget):
    """Display the selected countdown; no image or persistence logic yet."""
    back_requested = Signal()

    def __init__(self):
        super().__init__()
        self.tiles = []
        self.columns = 0
        self.start_date = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(10)
        header = QHBoxLayout()
        back = QPushButton('← Setup')
        back.clicked.connect(self.back_requested.emit)
        header.addWidget(back)
        header.addStretch()
        header.addWidget(centered('100DaysProject', 'title'))
        header.addStretch()
        layout.addLayout(header)
        self.edition = centered('', 'muted')
        self.count = centered('', 'count')
        self.release_label = centered('', 'muted')
        for widget in (self.edition, self.count, self.release_label):
            layout.addWidget(widget)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        layout.addWidget(self.progress)
        self.progress_label = centered('', 'muted')
        layout.addWidget(self.progress_label)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.grid_widget = QWidget()
        self.grid = QGridLayout(self.grid_widget)
        self.grid.setContentsMargins(0, 4, 0, 4)
        self.grid.setSpacing(8)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self.scroll.setWidget(self.grid_widget)
        layout.addWidget(self.scroll, 1)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_count)
        self.timer.start(30000)

    def configure(self, start, release, category):
        self.start_date, self.release_date = start, release
        self.total = max(0, start.daysTo(release))
        self.edition.setText(f'{category} Edition')
        self.release_label.setText(f'Release Date: {release.toString("dd/MM/yyyy")}')
        while self.grid.count():
            self.grid.takeAt(0)
        for tile in self.tiles:
            tile.hide()
            tile.deleteLater()
        self.tiles.clear()
        for index in range(self.total):
            tile = QLabel(str(index + 1), self.grid_widget)
            tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
            tile.setFixedSize(64, 64)
            tile.setToolTip(start.addDays(index).toString('dd/MM/yyyy'))
            self.tiles.append(tile)
        self.columns = 0
        self.refresh_count()
        self.reflow_grid()

    def refresh_count(self):
        if self.start_date is None:
            return
        today = QDate.currentDate()
        elapsed = min(self.total, max(0, self.start_date.daysTo(today)))
        remaining = max(0, today.daysTo(self.release_date))
        self.count.setText(f'{remaining} Days Left' if remaining else 'Release Day!')
        self.progress.setRange(0, max(1, self.total))
        self.progress.setValue(elapsed)
        self.progress_label.setText(f'{elapsed} of {self.total} days completed')
        for index, tile in enumerate(self.tiles):
            name = 'pastTile' if index < elapsed else 'firstTile' if index == elapsed else 'tile'
            if tile.objectName() != name:
                tile.setObjectName(name)
                tile.style().unpolish(tile)
                tile.style().polish(tile)

    def reflow_grid(self):
        columns = max(1, min(10, (self.scroll.viewport().width() + 8) // 72))
        if columns == self.columns:
            return
        self.columns = columns
        while self.grid.count():
            self.grid.takeAt(0)
        for index, tile in enumerate(self.tiles):
            self.grid.addWidget(tile, index // columns, index % columns)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'scroll'):
            self.reflow_grid()
