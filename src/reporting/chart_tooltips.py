"""Grafik ipucu (tooltip) içerikleri — Qt'den bağımsız saf fonksiyonlar (birim testlenebilir).

İpucu her zaman GERÇEK gözlem değerini gösterir; görsel yumuşatma değerleri etkilemez.
"""
from __future__ import annotations

from src.analysis.sales import mascot_mood, period_point_details
from src.reporting.charts import HoverInfo, metric_value_text, period_title
from src.utils.formatting import format_int, format_percent, format_tl


def _change_text(details: dict) -> str:
    if details["degisim"] is None:
        return details["degisim_notu"]
    sign = "+" if details["degisim"] > 0 else ""
    return f"{sign}{format_percent(details['degisim'])} önceki aya göre" if details["donem"].freqstr.startswith(
        "M") else f"{sign}{format_percent(details['degisim'])} önceki yıla göre"


def tooltip_content(info: HoverInfo, index: int) -> dict:
    """{'title', 'rows': [(etiket, değer)], 'note', 'mood'} döndürür."""
    match info.kind:
        case "trend":
            d = period_point_details(info.data, index, info.metric)
            title = period_title(d["donem"])
            rows = [("Ciro", format_tl(d["ciro_kurus"])), ("Adet", format_int(d["adet"])),
                    ("İşlem", format_int(d["islem"]))]
            note = _change_text(d)
            if d["kismi"]:
                note = f"Kısmi dönem: {d['kapsanan_gun']}/{d['donem_gun']} gün · " + note
            return {"title": title, "rows": rows, "note": note,
                    "mood": mascot_mood(info.data, index, info.metric)}
        case "bar":
            row = info.data.iloc[index]
            column = "adet" if info.metric == "siparis" else info.metric
            value = int(row[column])
            total = int(info.data[column].sum())
            share = value / total if total else 0.0
            label = {"ciro_kurus": "Ciro", "adet": "Satılan adet", "islem": "İşlem", "siparis": "Önerilen sipariş"}
            text = f"{format_int(value)} adet" if info.metric == "siparis" else metric_value_text(info.metric, value)
            return {"title": str(row["ad"]), "rows": [(label.get(info.metric, "Değer"), text),
                                                       ("Pay", format_percent(share))],
                    "note": "", "mood": "calm"}
        case "donut":
            name = info.labels[index]
            value = int(info.data[name])
            total = sum(info.data.values())
            return {"title": name, "rows": [("Stok noktası", format_int(value)),
                                            ("Pay", format_percent(value / total if total else 0.0))],
                    "note": "Sentetik stok senaryosu", "mood": "calm"}
        case _:
            raise ValueError(f"İpucu desteklenmiyor: {info.kind}")
