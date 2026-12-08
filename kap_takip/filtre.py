"""Şirket kodu ve anahtar kelime filtreleri."""
from __future__ import annotations

from dataclasses import dataclass

from kap_takip.kap import Bildirim

_TR = str.maketrans({"I": "ı", "İ": "i", "Ş": "ş", "Ğ": "ğ", "Ü": "ü", "Ö": "ö", "Ç": "ç"})


def tr_kucuk(metin: str) -> str:
    """Türkçeye uygun küçük harf: "İŞLEM" -> "işlem", "IŞIK" -> "ışık"."""
    return metin.translate(_TR).lower()


@dataclass(frozen=True)
class Eslesme:
    bildirim: Bildirim
    kodlar: tuple[str, ...]    # izlenen kodlardan bu bildirimle eşleşenler
    ilgili: bool               # eşleşme sadece relatedStocks üzerinden mi


def sirket_eslesmesi(b: Bildirim, izlenen: set[str], iliskili: bool = True) -> tuple[tuple[str, ...], bool]:
    """(eşleşen izlenen kodlar, sadece ilgili pay üzerinden mi)."""
    kendi = tuple(k for k in b.kodlar if k in izlenen)
    if kendi:
        return kendi, False
    if iliskili:
        ilgili = tuple(k for k in b.ilgili_kodlar if k in izlenen)
        if ilgili:
            return ilgili, True
    return (), False


def kelime_eslesmesi(b: Bildirim, kelimeler: list[str]) -> bool:
    """Kelime listesi boşsa her bildirim geçer. Konu, özet ve şirket unvanında aranır."""
    if not kelimeler:
        return True
    metin = tr_kucuk(" ".join((b.konu, b.ozet, b.sirket)))
    return any(tr_kucuk(k) in metin for k in kelimeler)


def filtrele(bildirimler: list[Bildirim], izlenen: set[str], kelimeler: list[str],
             iliskili: bool = True) -> list[Eslesme]:
    sonuc = []
    for b in bildirimler:
        kodlar, ilgili = sirket_eslesmesi(b, izlenen, iliskili)
        if kodlar and kelime_eslesmesi(b, kelimeler):
            sonuc.append(Eslesme(b, kodlar, ilgili))
    return sonuc
