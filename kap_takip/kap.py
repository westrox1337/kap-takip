"""KAP'ın bildirim sorgu sayfasının kullandığı herkese açık JSON ucu.

POST https://www.kap.org.tr/tr/api/disclosure/members/byCriteria
Gövde: {"fromDate": "YYYY-AA-GG", "toDate": "YYYY-AA-GG", "mkkMemberOidList": [],
        "disclosureClass": "", "subjectList": []}
memberType verilmezse fonlar dışındaki tüm KAP üyelerinin (BIST şirketleri, yatırım
kuruluşları, Borsa İstanbul, MKK ...) bildirimleri döner ve her kayıtta stockCodes
(bildirimi yapan şirketin kodu) ile relatedStocks (bildirimin ilgili olduğu paylar) bulunur.

Bilinen sınır: tek istekte en fazla 2000 kayıt döner; geniş tarih aralığında en eski
kayıtlar kesilir. Bu yüzden sorgu birkaç günle sınırlı tutulur.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime

__version__ = "0.1.0"

KAP = "https://www.kap.org.tr"
SORGU_URL = KAP + "/tr/api/disclosure/members/byCriteria"
BILDIRIM_URL = KAP + "/tr/Bildirim/{no}"
KULLANICI_AJANI = f"kap-takip/{__version__} (+https://github.com/westrox1337/kap-takip)"
KAYIT_SINIRI = 2000  # KAP tek sorguda en fazla bu kadar kayıt döndürüyor (canlı denendi)


class KapHatasi(Exception):
    """KAP'a ulaşılamadı ya da beklenmeyen cevap geldi."""


@dataclass(frozen=True)
class Bildirim:
    no: int                          # disclosureIndex
    tarih: datetime                  # yayın zamanı (KAP saati, Türkiye)
    sirket: str                      # bildirimi yapan üyenin unvanı
    konu: str                        # subject
    ozet: str                        # summary
    kodlar: tuple[str, ...]          # stockCodes: bildirimi yapan şirketin kodları
    ilgili_kodlar: tuple[str, ...]   # relatedStocks: bildirimin ilgili olduğu paylar
    tur: str                         # disclosureClass: ODA, FR, DG, DKB ...
    duzeltilmis: bool                # modifyStatus == "DUZENLENEN"

    @property
    def link(self) -> str:
        return BILDIRIM_URL.format(no=self.no)


def kodlari_ayir(metin: str | None) -> tuple[str, ...]:
    """"GARAN, TGB" -> ("GARAN", "TGB"); None/"" -> ()."""
    if not metin:
        return ()
    return tuple(k.strip().upper() for k in metin.split(",") if k.strip())


def kayittan_bildirim(k: dict) -> Bildirim:
    return Bildirim(
        no=int(k["disclosureIndex"]),
        tarih=datetime.strptime(k["publishDate"], "%d.%m.%Y %H:%M:%S"),
        sirket=(k.get("kapTitle") or "").strip(),
        konu=(k.get("subject") or "").strip(),
        ozet=(k.get("summary") or "").strip(),
        kodlar=kodlari_ayir(k.get("stockCodes")),
        ilgili_kodlar=kodlari_ayir(k.get("relatedStocks")),
        tur=(k.get("disclosureClass") or "").strip(),
        duzeltilmis=k.get("modifyStatus") == "DUZENLENEN",
    )


def ayristir(ham: bytes) -> list[Bildirim]:
    """JSON cevabını Bildirim listesine çevirir (yeniden eskiye)."""
    try:
        veri = json.loads(ham)
    except ValueError as e:
        raise KapHatasi(f"KAP JSON döndürmedi: {e}") from e
    if isinstance(veri, dict):  # hata cevabı: {"success": false, "errorMessage": "..."}
        raise KapHatasi(f"KAP hata döndürdü: {veri.get('errorMessage') or veri}")
    if not isinstance(veri, list):
        raise KapHatasi("KAP beklenmeyen bir cevap döndürdü.")
    bildirimler = [kayittan_bildirim(k) for k in veri if k.get("disclosureIndex") is not None]
    bildirimler.sort(key=lambda b: (b.tarih, b.no), reverse=True)
    return bildirimler


def _istek(govde: dict, zaman_asimi: float) -> bytes:
    istek = urllib.request.Request(
        SORGU_URL,
        data=json.dumps(govde).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Accept-Language": "tr",
            "User-Agent": KULLANICI_AJANI,
        },
    )
    try:
        with urllib.request.urlopen(istek, timeout=zaman_asimi) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        raise KapHatasi(f"KAP HTTP {e.code} döndürdü") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise KapHatasi(f"KAP'a ulaşılamadı: {getattr(e, 'reason', e)}") from e


def bildirimleri_al(baslangic: date, bitis: date, zaman_asimi: float = 30) -> list[Bildirim]:
    """Verilen tarih aralığındaki (iki uç dahil) bildirimleri KAP'tan çeker."""
    govde = {
        "fromDate": baslangic.isoformat(),
        "toDate": bitis.isoformat(),
        "mkkMemberOidList": [],
        "disclosureClass": "",
        "subjectList": [],
    }
    return ayristir(_istek(govde, zaman_asimi))
