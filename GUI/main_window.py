# GraphicUserInterface/main_window.py
import os, json
from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QFileDialog, QTabWidget, QAction, QToolBar, QComboBox, QMessageBox
)
from PyQt5.QtCore import Qt, QMimeData
from PyQt5.QtGui import QPixmap, QIcon

# import our tabs (we'll provide them below)
from .widgets.info_tab import InfoTab
from .widgets.extract_tab import ExtractTab
from .widgets.explorer_tab import ExplorerTab
from .widgets.wallpaper_tab import WallpaperTab

LOCALES_DIR = os.path.join(os.path.dirname(__file__), "..", "locales")
DEFAULT_LOCALE = "en"

def load_locale(locale_code):
    path = os.path.join(LOCALES_DIR, f"{locale_code}.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PKG Toolbox")
        self.resize(1100, 700)

        # Localization
        self.locale_code = DEFAULT_LOCALE
        self.strings = load_locale(self.locale_code)

        # Central layout
        central = QWidget()
        self.setCentralWidget(central)
        v = QVBoxLayout(central)

        # Toolbar
        toolbar = QToolBar("Main")
        self.addToolBar(toolbar)

        open_btn = QAction("Open PKG", self)
        open_btn.triggered.connect(self.open_pkg_dialog)
        toolbar.addAction(open_btn)

        toolbar.addSeparator()
        theme_combo = QComboBox()
        theme_combo.addItems([self.get_str("theme_light","Light"), self.get_str("theme_dark","Dark")])
        theme_combo.currentIndexChanged.connect(self.switch_theme)
        toolbar.addWidget(QLabel(self.get_str("language","Language")+":"))
        lang_combo = QComboBox()
        lang_combo.addItems(["en","ar"])
        lang_combo.setCurrentText(self.locale_code)
        lang_combo.currentTextChanged.connect(self.change_language)
        toolbar.addWidget(lang_combo)
        toolbar.addWidget(theme_combo)

        # Tabs
        self.tabs = QTabWidget()
        v.addWidget(self.tabs)

        self.info_tab = InfoTab(self)
        self.extract_tab = ExtractTab(self)
        self.explorer_tab = ExplorerTab(self)
        self.wallpaper_tab = WallpaperTab(self)

        self.tabs.addTab(self.info_tab, self.get_str("tab_info","Information"))
        self.tabs.addTab(self.extract_tab, self.get_str("tab_extract","Extract"))
        self.tabs.addTab(self.explorer_tab, self.get_str("tab_explorer","Explorer"))
        self.tabs.addTab(self.wallpaper_tab, self.get_str("tab_wallpaper","Wallpapers"))

        # Drag & drop support
        self.setAcceptDrops(True)
        self.current_package = None

    def get_str(self, key, fallback=""):
        return self.strings.get(key, fallback)

    def open_pkg_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open PKG", "", "PKG Files (*.pkg *.PKG);;All Files (*)")
        if path:
            self.open_package(path)

    def open_package(self, path):
        # try to instantiate the package using project package classes
        try:
            # dynamic import to allow running independently if packages missing
            from packages import PackagePS4, PackagePS5, PackagePS3
            with open(path, "rb") as fp:
                import struct
                magic = struct.unpack(">I", fp.read(4))[0]
                if magic == PackagePS4.MAGIC_PS4:
                    pkg = PackagePS4(path)
                elif magic == PackagePS5.MAGIC_PS5:
                    pkg = PackagePS5(path)
                elif magic == PackagePS3.MAGIC_PS3:
                    pkg = PackagePS3(path)
                else:
                    raise Exception("Unknown PKG format")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to open package: {e}")
            return

        self.current_package = pkg
        # notify tabs
        self.info_tab.set_package(pkg)
        self.extract_tab.set_package(pkg)
        self.explorer_tab.set_package(pkg)
        self.wallpaper_tab.set_package(pkg)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if urls:
            path = urls[0].toLocalFile()
            self.open_package(path)

    def switch_theme(self, index):
        # simple palette switch; index 0 = light, 1 = dark
        from PyQt5.QtGui import QPalette, QColor
        app = QApplication.instance()
        palette = QPalette()
        if index == 1:  # dark
            palette.setColor(QPalette.Window, QColor(53,53,53))
            palette.setColor(QPalette.WindowText, Qt.white)
            palette.setColor(QPalette.Base, QColor(35,35,35))
            palette.setColor(QPalette.AlternateBase, QColor(53,53,53))
            palette.setColor(QPalette.ToolTipBase, Qt.white)
            palette.setColor(QPalette.ToolTipText, Qt.white)
            palette.setColor(QPalette.Text, Qt.white)
            palette.setColor(QPalette.Button, QColor(53,53,53))
            palette.setColor(QPalette.ButtonText, Qt.white)
        app.setPalette(palette)

    def change_language(self, code):
        self.locale_code = code
        self.strings = load_locale(code)
        # refresh tab texts
        self.tabs.setTabText(0, self.get_str("tab_info","Information"))
        self.tabs.setTabText(1, self.get_str("tab_extract","Extract"))
        self.tabs.setTabText(2, self.get_str("tab_explorer","Explorer"))
        self.tabs.setTabText(3, self.get_str("tab_wallpaper","Wallpapers"))

