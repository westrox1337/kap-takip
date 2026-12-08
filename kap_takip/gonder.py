"""Bildirimleri Telegram'a ve Discord'a gönderir; mesaj metnini hazırlar."""
from __future__ import annotations

import html
import json
import time
import urllib.error
import urllib.request

from kap_takip.filtre import Eslesme
from kap_takip.kap import KULLANICI_AJANI

TELEGRAM_SINIR = 4096
DISCORD_SINIR = 2000


class GonderimHatasi(Exception):
    pass


def _kisalt(metin: str, n: int) -> str:
    return metin if len(metin) <= n else metin[: n - 1].rstrip() + "…"


def satirlar(e: Eslesme) -> list[str]:
    b = e.bildirim
    bas = ", ".join(e.kodlar)
    if e.ilgili:
        bas += f" ile ilgili ({b.sirket})"
    else:
        bas += f" · {b.sirket}"
    s = [bas, b.konu + (" (düzeltilmiş)" if b.duzeltilmis else "")]
    if b.ozet and b.ozet != b.konu:
        s.append(b.ozet)
    s.append(f"{b.tarih:%d.%m.%Y %H:%M}")
    s.append(b.link)
    return s


def duz_metin(e: Eslesme) -> str:
    return "\n".join(satirlar(e))


def telegram_metni(e: Eslesme) -> str:
    s = satirlar(e)
    s[0] = f"<b>{html.escape(s[0])}</b>"
    s[1:-1] = [html.escape(x) for x in s[1:-1]]
    return _kisalt("\n".join(s), TELEGRAM_SINIR)


def discord_metni(e: Eslesme) -> str:
    s = satirlar(e)
    s[0] = f"**{s[0]}**"
    s[-1] = f"<{s[-1]}>"  # Discord link önizlemesini kapatır
    return _kisalt("\n".join(s), DISCORD_SINIR)


def _post(url: str, veri: bytes, tur: str, zaman_asimi: float = 20) -> tuple[int, bytes]:
    istek = urllib.request.Request(url, data=veri, method="POST", headers={
        "Content-Type": tur, "User-Agent": KULLANICI_AJANI})
    try:
        with urllib.request.urlopen(istek, timeout=zaman_asimi) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise GonderimHatasi(f"bağlantı hatası: {getattr(e, 'reason', e)}") from e


def telegram_gonder(token: str, chat_id: str, metin: str) -> None:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    veri = json.dumps({"chat_id": chat_id, "text": metin, "parse_mode": "HTML",
                       "disable_web_page_preview": True}).encode("utf-8")
    for _ in range(3):
        kod, cevap = _post(url, veri, "application/json")
        if kod == 429:  # Telegram "retry_after" saniye beklememizi ister
            try:
                bekle = int(json.loads(cevap)["parameters"]["retry_after"])
            except (ValueError, KeyError, TypeError):
                bekle = 5
            time.sleep(min(bekle, 60))
            continue
        if kod != 200:
            raise GonderimHatasi(f"Telegram HTTP {kod}: {_hata_aciklamasi(cevap)}")
        return
    raise GonderimHatasi("Telegram hız sınırı aşıldı (429)")


def discord_gonder(webhook: str, metin: str) -> None:
    veri = json.dumps({"content": metin, "allowed_mentions": {"parse": []}}).encode("utf-8")
    for _ in range(3):
        kod, cevap = _post(webhook, veri, "application/json")
        if kod == 429:
            try:
                bekle = float(json.loads(cevap).get("retry_after", 5))
            except ValueError:
                bekle = 5
            time.sleep(min(bekle, 60))
            continue
        if kod not in (200, 204):
            raise GonderimHatasi(f"Discord HTTP {kod}: {_hata_aciklamasi(cevap)}")
        return
    raise GonderimHatasi("Discord hız sınırı aşıldı (429)")


def _hata_aciklamasi(cevap: bytes) -> str:
    try:
        v = json.loads(cevap)
        return str(v.get("description") or v.get("message") or v)[:200]
    except ValueError:
        return cevap.decode("utf-8", "replace")[:200]
