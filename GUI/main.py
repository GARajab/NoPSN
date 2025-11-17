import sys
from PyQt5.QtWidgets import QApplication
from GraphicUserInterface.main_window import MainWindow
import tempfile  # <-- Add this

def main():
    # Create a temporary directory for the app
    temp_dir = tempfile.mkdtemp(prefix="yarab_")

    # Initialize the QApplication
    app = QApplication(sys.argv)
    app.setStyle('Fusion')

    # Create and show the main window, passing temp_dir
    window = MainWindow(temp_dir)
    window.show()

    # Start the application event loop
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
