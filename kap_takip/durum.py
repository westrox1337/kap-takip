"""Görülen bildirimler: çalıştırmalar arasında aynı bildirim iki kez gönderilmesin."""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path


@dataclass
class Durum:
    ilk_calisma: bool = True
    gorulen: dict[int, datetime] = field(default_factory=dict)  # bildirim no -> yayın zamanı

    def goruldu_mu(self, no: int) -> bool:
        return no in self.gorulen

    def isaretle(self, no: int, tarih: datetime) -> None:
        self.gorulen[no] = tarih

    def buda(self, gun: int = 14, simdi: datetime | None = None) -> None:
        """Eski kayıtları atar; sorgu zaten en fazla birkaç gün geriye baktığı için gerek kalmaz."""
        sinir = (simdi or datetime.now()) - timedelta(days=gun)
        self.gorulen = {n: t for n, t in self.gorulen.items() if t >= sinir}


def durum_yukle(yol: Path) -> Durum:
    if not yol.exists():
        return Durum()
    try:
        veri = json.loads(yol.read_text(encoding="utf-8"))
    except ValueError as e:
        raise ValueError(f"Durum dosyası bozuk: {yol}: {e}") from e
    gorulen = {int(n): datetime.fromisoformat(t) for n, t in (veri.get("gorulen") or {}).items()}
    return Durum(ilk_calisma=False, gorulen=gorulen)


def durum_kaydet(yol: Path, durum: Durum) -> None:
    veri = {
        "gorulen": {str(n): t.isoformat() for n, t in sorted(durum.gorulen.items())},
    }
    yol.parent.mkdir(parents=True, exist_ok=True)
    fd, gecici = tempfile.mkstemp(dir=yol.parent, prefix=yol.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(veri, f, ensure_ascii=False, indent=1)
        os.replace(gecici, yol)
    except BaseException:
        if os.path.exists(gecici):
            os.unlink(gecici)
        raise
