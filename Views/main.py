import sys
from pathlib import Path
from PySide6.QtWidgets import QApplication, QMainWindow, QStackedWidget
from welcome_view import WelcomeView
from calendar_view import CalendarView


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('100DaysProject')
        self.resize(1000, 780)
        self.setMinimumSize(380, 500)
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        self.welcome = WelcomeView()
        self.calendar = CalendarView()
        self.stack.addWidget(self.welcome)
        self.stack.addWidget(self.calendar)
        self.welcome.start_requested.connect(self.open_calendar)
        self.calendar.back_requested.connect(self.open_setup)

    def open_calendar(self, start, release, category):
        self.calendar.configure(start, release, category)
        self.stack.setCurrentWidget(self.calendar)
        self.calendar.reflow_grid()

    def open_setup(self):
        self.welcome.update_preview()
        self.stack.setCurrentWidget(self.welcome)


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(Path(__file__).with_name('styles.qss').read_text(encoding='utf-8'))
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
