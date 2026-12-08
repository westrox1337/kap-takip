"""Ayar dosyası (JSON). Gizli bilgiler ortam değişkeninden de verilebilir."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

VARSAYILAN_DOSYA = "kap-takip.json"
EN_KISA_ARALIK = 300  # saniye; KAP'ı yormamak için daha sık sorgulamaya izin verilmez


class AyarHatasi(Exception):
    pass


@dataclass
class Ayar:
    sirketler: list[str]
    anahtar_kelimeler: list[str] = field(default_factory=list)
    iliskili_bildirimler: bool = True
    kontrol_araligi_saniye: int = EN_KISA_ARALIK
    geriye_bakis_gun: int = 1
    telegram_token: str = ""
    telegram_chat_id: str = ""
    discord_webhook: str = ""
    durum_dosyasi: Path = Path("kap-takip-durum.json")

    @property
    def telegram_var(self) -> bool:
        return bool(self.telegram_token and self.telegram_chat_id)

    @property
    def discord_var(self) -> bool:
        return bool(self.discord_webhook)


def _liste(deger, ad: str) -> list[str]:
    if deger is None:
        return []
    if isinstance(deger, str):
        deger = [p for p in deger.replace(";", ",").split(",")]
    if not isinstance(deger, list):
        raise AyarHatasi(f"'{ad}' bir liste olmalı")
    return [str(x).strip() for x in deger if str(x).strip()]


def ayar_yukle(yol: str | os.PathLike | None = None, ortam: dict | None = None) -> Ayar:
    ortam = os.environ if ortam is None else ortam
    yol = Path(yol or ortam.get("KAP_TAKIP_AYAR") or VARSAYILAN_DOSYA)
    if not yol.exists():
        raise AyarHatasi(f"Ayar dosyası bulunamadı: {yol}  (örnek: kap-takip --ornek-ayar > {yol})")
    try:
        veri = json.loads(yol.read_text(encoding="utf-8"))
    except ValueError as e:
        raise AyarHatasi(f"Ayar dosyası geçerli JSON değil: {yol}: {e}") from e
    if not isinstance(veri, dict):
        raise AyarHatasi("Ayar dosyasının kökü bir JSON nesnesi olmalı")

    sirketler = [s.upper() for s in _liste(veri.get("sirketler"), "sirketler")]
    if not sirketler:
        raise AyarHatasi("Ayar dosyasında en az bir şirket kodu olmalı: \"sirketler\": [\"THYAO\"]")

    tg = veri.get("telegram") or {}
    dc = veri.get("discord") or {}
    durum = Path(veri.get("durum_dosyasi") or "kap-takip-durum.json")
    if not durum.is_absolute():
        durum = yol.resolve().parent / durum

    try:
        aralik = int(veri.get("kontrol_araligi_saniye", EN_KISA_ARALIK))
        geriye = int(veri.get("geriye_bakis_gun", 1))
    except (TypeError, ValueError) as e:
        raise AyarHatasi("kontrol_araligi_saniye ve geriye_bakis_gun sayı olmalı") from e

    return Ayar(
        sirketler=list(dict.fromkeys(sirketler)),
        anahtar_kelimeler=_liste(veri.get("anahtar_kelimeler"), "anahtar_kelimeler"),
        iliskili_bildirimler=bool(veri.get("iliskili_bildirimler", True)),
        kontrol_araligi_saniye=max(EN_KISA_ARALIK, aralik),
        geriye_bakis_gun=min(max(0, geriye), 5),
        telegram_token=ortam.get("KAP_TAKIP_TELEGRAM_TOKEN") or str(tg.get("bot_token") or "").strip(),
        telegram_chat_id=ortam.get("KAP_TAKIP_TELEGRAM_CHAT_ID") or str(tg.get("chat_id") or "").strip(),
        discord_webhook=ortam.get("KAP_TAKIP_DISCORD_WEBHOOK") or str(dc.get("webhook_url") or "").strip(),
        durum_dosyasi=durum,
    )


ORNEK_AYAR = {
    "sirketler": ["THYAO", "ASELS", "GARAN"],
    "anahtar_kelimeler": [],
    "iliskili_bildirimler": True,
    "kontrol_araligi_saniye": 300,
    "geriye_bakis_gun": 1,
    "telegram": {"bot_token": "", "chat_id": ""},
    "discord": {"webhook_url": ""},
    "durum_dosyasi": "kap-takip-durum.json",
}
