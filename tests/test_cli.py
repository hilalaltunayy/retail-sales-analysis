"""Konsol menüsü: aynı iş mantığıyla doğru değerleri yazdırır, hatalı girdide çökmez."""
from src import cli


def run_cli(monkeypatch, capsys, answers):
    feed = iter(answers)
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(feed))
    code = cli.main()
    return code, capsys.readouterr().out


def test_menu_shows_regression_values(monkeypatch, capsys):
    code, out = run_cli(monkeypatch, capsys, ["1", "4", "0"])
    assert code == 0
    assert "68.551.365,91 ₺" in out and "298.712" in out and "99.457" in out
    assert "Normal 48 · Kritik 24 · Tükendi 8 · Müdahale gerektiren 32 / 80" in out
    assert "Cevahir AVM" in out and "sentetik" in out


def test_invalid_choices_and_date_range(monkeypatch, capsys):
    answers = ["x", "6", "31.12.2022", "01.01.2022", "6", "2022-01-01", "01.01.2022", "31.12.2022", "1", "0"]
    code, out = run_cli(monkeypatch, capsys, answers)
    assert code == 0
    assert "Geçersiz seçim" in out
    assert "Başlangıç tarihi bitişten sonra olamaz" in out
    assert "GG.AA.YYYY" in out                     # hatalı biçim uyarısı
    assert "Satış dönemi: 01.01.2022 – 31.12.2022" in out


def test_report_creation_respects_existing_files(monkeypatch, capsys, tmp_path):
    code, out = run_cli(monkeypatch, capsys, ["5", str(tmp_path), "3", "0"])      # CSV + Excel + PNG
    assert "12 dosya oluşturuldu" in out
    code, out = run_cli(monkeypatch, capsys, ["5", str(tmp_path), "3", "", "0"])  # varsayılan: İptal
    assert "hiçbir dosya değiştirilmedi" in out
    code, out = run_cli(monkeypatch, capsys, ["5", str(tmp_path), "1", "y", "0"]) # yeni kopya
    assert "11 dosya oluşturuldu" in out and "_20" in out   # 5 CSV + bilgi + 5 PNG
    code, out = run_cli(monkeypatch, capsys, ["5", str(tmp_path), "9", "0"])
    assert "Geçersiz biçim" in out
