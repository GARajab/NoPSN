# GraphicUserInterface/widgets/wallpaper_tab.py
import os
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QListWidget, QLabel, QPushButton, QFileDialog, QMessageBox, QHBoxLayout
from PyQt5.QtGui import QPixmap
from PyQt5.QtCore import Qt

class WallpaperTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.pkg = None
        layout = QVBoxLayout(self)
        self.list = QListWidget()
        self.preview = QLabel()
        self.preview.setFixedSize(256, 256)  # square preview
        self.preview.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.list)
        h = QHBoxLayout()
        h.addWidget(self.preview)
        btncol = QVBoxLayout()
        self.extract_btn = QPushButton("Extract")
        self.replace_btn = QPushButton("Replace")
        self.extract_btn.clicked.connect(self.extract_selected)
        self.replace_btn.clicked.connect(self.replace_selected)
        btncol.addWidget(self.extract_btn)
        btncol.addWidget(self.replace_btn)
        h.addLayout(btncol)
        layout.addLayout(h)
        self.list.currentTextChanged.connect(self.show_preview)

    def set_package(self, pkg):
        self.pkg = pkg
        self.populate()

    def populate(self):
        self.list.clear()
        if not self.pkg:
            return
        # basic heuristic: list files with image extensions or 'wallpaper' in path
        try:
            candidates = []
            if hasattr(self.pkg, "list_files"):
                for p in self.pkg.list_files():
                    if any(ext in p.lower() for ext in [".png", ".jpg", ".jpeg", ".bmp"]) or "wallpaper" in p.lower():
                        candidates.append(p)
            for c in candidates:
                self.list.addItem(c)
        except Exception:
            pass

    def show_preview(self, path):
        if not path or not self.pkg:
            self.preview.clear()
            return
        try:
            info = self.pkg.get_file_info(path)
            from file_operations import extract_file
            import tempfile
            tmpd = tempfile.mkdtemp()
            extract_file(self.pkg.original_file, info, tmpd, lambda msg: None)
            # find extracted file
            fpath = os.path.join(tmpd, os.path.basename(path))
            if os.path.exists(fpath):
                pix = QPixmap(fpath)
                pix = pix.scaled(256,256, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
                self.preview.setPixmap(pix)
        except Exception as e:
            self.preview.setText("Preview error")

    def extract_selected(self):
        path = self.list.currentItem().text() if self.list.currentItem() else None
        if not path:
            QMessageBox.information(self, "Info", "No wallpaper selected.")
            return
        outdir = QFileDialog.getExistingDirectory(self, "Select output folder")
        if not outdir: return
        try:
            info = self.pkg.get_file_info(path)
            from file_operations import extract_file
            extract_file(self.pkg.original_file, info, outdir, lambda msg: None)
            QMessageBox.information(self, "Done", "Wallpaper extracted.")
        except Exception as e:
            QMessageBox.warning(self, "Error", str(e))

    def replace_selected(self):
        path = self.list.currentItem().text() if self.list.currentItem() else None
        if not path:
            QMessageBox.information(self, "Info", "No wallpaper selected.")
            return
        newfile, _ = QFileDialog.getOpenFileName(self, "Select new image", "", "Images (*.png *.jpg *.jpeg)")
        if not newfile: return
        try:
            info = self.pkg.get_file_info(path)
            from file_operations import inject_file
            bytes_written = inject_file(self.pkg.original_file, info, newfile)
            QMessageBox.information(self, "Done", f"Replaced {bytes_written} bytes.")
        except Exception as e:
            QMessageBox.warning(self, "Error", str(e))
