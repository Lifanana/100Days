import sys

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QApplication, QDateEdit, QFrame, QGridLayout, QLabel,
    QMainWindow, QScrollArea, QVBoxLayout, QWidget,
)


class MainWindow(QMainWindow):
    """Initial view for the 100DaysProject calendar."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle('100DaysProject')
        self.resize(1000, 780)
        self.setMinimumSize(380, 500)
        self.today = QDate.currentDate()
        self.tiles = []
        self.columns = 0

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        title = QLabel('100DaysProject', alignment=Qt.AlignmentFlag.AlignCenter)
        title.setObjectName('title')
        layout.addWidget(title)
        subtitle = QLabel('Every day brings you closer.', alignment=Qt.AlignmentFlag.AlignCenter)
        subtitle.setObjectName('muted')
        layout.addWidget(subtitle)

        panel = QFrame()
        panel.setObjectName('panel')
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(20, 18, 20, 18)
        panel_layout.addWidget(QLabel('Select your release date'))
        self.release_date = QDateEdit(self.today.addDays(100))
        self.release_date.setCalendarPopup(True)
        self.release_date.setDisplayFormat('dd/MM/yyyy')
        self.release_date.setMinimumDate(self.today)
        panel_layout.addWidget(self.release_date)
        self.count_label = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.count_label.setObjectName('count')
        panel_layout.addWidget(self.count_label)
        caption = QLabel('Days until release', alignment=Qt.AlignmentFlag.AlignCenter)
        caption.setObjectName('muted')
        panel_layout.addWidget(caption)
        layout.addWidget(panel)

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
        self.release_date.dateChanged.connect(self.update_calendar)
        self.update_calendar()

    def update_calendar(self, *_):
        """Build one tile per remaining day, including release day."""
        days = max(0, self.today.daysTo(self.release_date.date()))
        self.count_label.setText(str(days))
        while self.grid.count():
            self.grid.takeAt(0)
        for tile in self.tiles:
            tile.deleteLater()
        self.tiles.clear()
        for day in range(1, days + 1):
            tile = QLabel(str(day), self.grid_widget)
            tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
            tile.setFixedSize(70, 70)
            tile.setObjectName('firstTile' if day == 1 else 'tile')
            tile.setToolTip(self.today.addDays(day).toString('dd/MM/yyyy'))
            self.tiles.append(tile)
        self.columns = 0
        self.reflow_grid()

    def reflow_grid(self):
        """Adapt the grid to the available window width."""
        columns = max(1, min(10, (self.scroll.viewport().width() + 8) // 78))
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


STYLE = '''
QWidget { background: #10131d; color: #f4f0ff; font-family: "Segoe UI"; font-size: 14px; }
QLabel#title { font-size: 34px; font-weight: 700; }
QLabel#muted { color: #a5a4b5; }
QFrame#panel { background: #191d2b; border: 1px solid #303344; border-radius: 16px; }
QFrame#panel QLabel { background: transparent; }
QLabel#count { color: #b6a1ff; font-size: 48px; font-weight: 700; }
QDateEdit { background: #202432; border: 1px solid #41465c; border-radius: 8px; padding: 10px; }
QLabel#tile { background: #202432; color: #a5a4b5; border-radius: 10px; }
QLabel#firstTile { background: #51447c; color: white; border-radius: 10px; font-weight: 700; }
QScrollArea { border: none; }
'''


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
