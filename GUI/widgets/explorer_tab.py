# GraphicUserInterface/widgets/explorer_tab.py
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QTreeWidget, QTreeWidgetItem, QMenu, QAction
from PyQt5.QtCore import Qt

class ExplorerTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.pkg = None
        layout = QVBoxLayout(self)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Path", "Size"])
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.menu)
        layout.addWidget(self.tree)

    def set_package(self, pkg):
        self.pkg = pkg
        self.populate_tree()

    def populate_tree(self):
        self.tree.clear()
        if not self.pkg:
            return
        # assume pkg.get_file_list() returns list of (path, size) or pkg.files attribute
        try:
            files = []
            if hasattr(self.pkg, "get_file_list"):
                files = self.pkg.get_file_list()
            elif hasattr(self.pkg, "files"):
                files = getattr(self.pkg, "files")()
            else:
                # try reading index structure
                files = self.pkg.list_files() if hasattr(self.pkg, "list_files") else []
            for item in files:
                # item may be just a path string or tuple
                if isinstance(item, tuple):
                    path, size = item
                else:
                    path, size = item, ""
                node = QTreeWidgetItem([path, str(size)])
                self.tree.addTopLevelItem(node)
        except Exception as e:
            self.tree.addTopLevelItem(QTreeWidgetItem([f"Error listing files: {e}",""]))

    def menu(self, pos):
        node = self.tree.itemAt(pos)
        if not node:
            return
        m = QMenu()
        extract_action = QAction("Extract", self)
        extract_action.triggered.connect(lambda: self.extract_node(node))
        m.addAction(extract_action)
        m.exec_(self.tree.viewport().mapToGlobal(pos))

    def extract_node(self, node):
        path = node.text(0)
        # delegate to parent extract tab for extraction UI
        parent = self.parent().parent()  # MainWindow
        if parent:
            # add to extract list for easy access
            parent.extract_tab.list_files.addItem(path)
