# GraphicUserInterface/widgets/extract_tab.py
import os
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QPushButton, QListWidget, QFileDialog, QLabel, QHBoxLayout, QMessageBox
from PyQt5.QtCore import Qt

class ExtractTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.pkg = None
        layout = QVBoxLayout(self)
        self.hint = QLabel("Select files from Explorer tab first or drag file path here.")
        layout.addWidget(self.hint)
        self.list_files = QListWidget()
        layout.addWidget(self.list_files)

        row = QHBoxLayout()
        self.add_btn = QPushButton("Add file...")
        self.add_btn.clicked.connect(self.add_file)
        self.extract_btn = QPushButton("Extract Selected")
        self.extract_btn.clicked.connect(self.extract_selected)
        row.addWidget(self.add_btn)
        row.addWidget(self.extract_btn)
        layout.addLayout(row)

    def set_package(self, pkg):
        self.pkg = pkg
        # fill with known top-level files as a convenience
        self.list_files.clear()
        try:
            # assume package.files() returns iterable of file paths
            files = getattr(pkg, "list_files", None)
            if files:
                for p in files():
                    self.list_files.addItem(p)
        except Exception:
            pass

    def add_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select file to inject/extract", "")
        if path:
            self.list_files.addItem(path)

    def extract_selected(self):
        if not self.pkg:
            QMessageBox.warning(self, "Warning", "No package loaded.")
            return
        items = [self.list_files.item(i).text() for i in range(self.list_files.count()) if self.list_files.item(i).isSelected()]
        if not items:
            QMessageBox.information(self, "Info", "No files selected.")
            return
        outdir = QFileDialog.getExistingDirectory(self, "Select output folder")
        if not outdir:
            return
        # use your existing extract_file function if available
        from file_operations import extract_file
        errors = []
        for p in items:
            try:
                info = self.pkg.get_file_info(p)
                extract_file(self.pkg.original_file, info, outdir, lambda msg: None)
            except Exception as e:
                errors.append(f"{p}: {e}")
        if errors:
            QMessageBox.warning(self, "Partial success", "\n".join(errors))
        else:
            QMessageBox.information(self, "Done", "Files extracted.")
