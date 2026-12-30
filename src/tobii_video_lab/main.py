import sys
from PySide6.QtWidgets import QApplication
from .ui.common import STYLE
from .ui.main_window import MainWindow


def main():
    if sys.platform == "win32":
        from ctypes import windll
        windll.shell32.SetCurrentProcessExplicitAppUserModelID("TobiiVideoLab.Desktop")
    app=QApplication(sys.argv)
    app.setOrganizationName("TobiiVideoLab")
    app.setApplicationName("TobiiVideoLab")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    window=MainWindow()
    window.show()
    return app.exec()


if __name__=="__main__":
    sys.exit(main())
