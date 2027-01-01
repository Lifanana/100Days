from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QFrame, QDateEdit, QComboBox, QPushButton)


def centered(text, name):
    label = QLabel(text)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setObjectName(name)
    return label


class WelcomeView(QWidget):
    """Collect calendar settings before opening the countdown."""
    start_requested = Signal(QDate, QDate, str)

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.addStretch()
        layout.addWidget(centered('100DaysProject', 'title'))
        layout.addWidget(centered('Every day brings you closer.', 'muted'))
        layout.addSpacing(18)
        row = QHBoxLayout()
        panel = QFrame()
        panel.setObjectName('panel')
        panel.setMaximumWidth(540)
        form = QVBoxLayout(panel)
        form.setContentsMargins(24, 22, 24, 22)
        form.setSpacing(12)
        form.addWidget(centered('Create your countdown', 'heading'))
        form.addWidget(QLabel('Release Date'))
        today = QDate.currentDate()
        self.release_date = QDateEdit(today.addDays(100))
        self.release_date.setCalendarPopup(True)
        self.release_date.setDisplayFormat('dd/MM/yyyy')
        self.release_date.setMinimumDate(today.addDays(1))
        form.addWidget(self.release_date)
        form.addWidget(QLabel('Calendar Type'))
        self.category = QComboBox()
        self.category.addItem('Cats')
        form.addWidget(self.category)
        self.count = centered('', 'count')
        form.addWidget(self.count)
        form.addWidget(centered('Days until release', 'muted'))
        self.start = QPushButton('Start My Journey  →')
        self.start.setObjectName('primary')
        form.addWidget(self.start)
        row.addStretch()
        row.addWidget(panel, 10)
        row.addStretch()
        layout.addLayout(row)
        layout.addStretch()
        self.release_date.dateChanged.connect(self.update_preview)
        self.start.clicked.connect(self.submit)
        self.update_preview()

    def update_preview(self, *_):
        today = QDate.currentDate()
        days = today.daysTo(self.release_date.date())
        self.count.setText(str(max(0, days)))
        self.start.setEnabled(days > 0)

    def submit(self):
        self.update_preview()
        if self.start.isEnabled():
            self.start_requested.emit(QDate.currentDate(), self.release_date.date(), self.category.currentText())
