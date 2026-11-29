"""Ortak test ayarları: gerçek veri bir kez yüklenir; GUI testleri ekransız (offscreen) çalışır."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="session")
def app_data():
    from src.data.loader import load_app_data

    return load_app_data()
