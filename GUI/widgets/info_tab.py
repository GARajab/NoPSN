# GraphicUserInterface/widgets/info_tab.py
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QTextEdit, QPushButton, QLabel, QHBoxLayout

class InfoTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.pkg = None
        layout = QVBoxLayout(self)
        self.info_view = QTextEdit()
        self.info_view.setReadOnly(True)
        layout.addWidget(self.info_view)
        btns = QHBoxLayout()
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self.refresh)
        btns.addWidget(self.refresh_btn)
        layout.addLayout(btns)

    def set_package(self, pkg):
        self.pkg = pkg
        self.refresh()

    def refresh(self):
        if not self.pkg:
            self.info_view.setPlainText("No package opened.")
            return
        try:
            # many package.info() implementations print to stdout; capture if necessary
            from io import StringIO
            from contextlib import redirect_stdout
            buf = StringIO()
            with redirect_stdout(buf):
                try:
                    self.pkg.info()
                except Exception:
                    # some packages return a dict or string
                    pass
            out = buf.getvalue()
            if not out:
                try:
                    out = str(self.pkg.info())
                except Exception:
                    out = "No info available."
            self.info_view.setPlainText(out)
        except Exception as e:
            self.info_view.setPlainText(f"Error reading info: {e}")
