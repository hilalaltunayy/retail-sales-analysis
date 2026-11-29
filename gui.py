"""Masaüstü uygulaması giriş noktası:  python gui.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.ui.app import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
