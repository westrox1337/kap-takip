"""Komut satırı:
  kap-takip                 sürekli çalışır, ayardaki aralıkla kontrol eder
  kap-takip --once          bir kez kontrol eder (cron için)
  kap-takip --dry-run       göndermez, terminale yazar, durumu değiştirmez
  kap-takip --ornek-ayar    örnek ayar dosyasını yazar
"""
from __future__ import annotations

import argparse
import json
import signal
import sys
import time
from datetime import date, datetime, timedelta, timezone

from kap_takip import __version__
from kap_takip import kap
from kap_takip.ayar import ORNEK_AYAR, Ayar, AyarHatasi, ayar_yukle
from kap_takip.durum import Durum, durum_kaydet, durum_yukle
from kap_takip.filtre import Eslesme, filtrele
from kap_takip.gonder import GonderimHatasi, discord_gonder, discord_metni, duz_metin, telegram_gonder, telegram_metni

GONDERIM_ARASI = 1.0  # saniye; Telegram/Discord hız sınırlarına takılmamak için


def turkiye_bugun() -> date:
    """KAP tarihleri Türkiye saatine göredir; sunucu başka saat dilimindeyse kaymasın."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("Europe/Istanbul")).date()
    except Exception:  # tzdata yoksa (bazı Windows kurulumları) UTC+3 sabit
        return datetime.now(timezone(timedelta(hours=3))).date()


def _log(mesaj: str) -> None:
    print(f"[{datetime.now():%d.%m.%Y %H:%M:%S}] {mesaj}", flush=True)


def kontrol(ayar: Ayar, dry_run: bool = False, ilk_gonder: bool = False,
            bugun: date | None = None) -> tuple[int, int]:
    """Bir kez kontrol eder. (yeni eşleşme sayısı, gönderilemeyen sayısı) döner."""
    bugun = bugun or turkiye_bugun()
    baslangic = bugun - timedelta(days=ayar.geriye_bakis_gun)
    bildirimler = kap.bildirimleri_al(baslangic, bugun)
    if len(bildirimler) >= kap.KAYIT_SINIRI:
        _log(f"uyarı: KAP {kap.KAYIT_SINIRI} kayıt sınırına ulaştı, en eski bildirimler eksik olabilir. "
             "geriye_bakis_gun değerini küçült.")

    durum = durum_yukle(ayar.durum_dosyasi)
    eslesmeler = filtrele(bildirimler, set(ayar.sirketler), ayar.anahtar_kelimeler,
                          ayar.iliskili_bildirimler)
    yeniler = [e for e in eslesmeler if not durum.goruldu_mu(e.bildirim.no)]
    yeniler.sort(key=lambda e: (e.bildirim.tarih, e.bildirim.no))  # eskiden yeniye gönder

    ilk = durum.ilk_calisma and not ilk_gonder
    if ilk:
        kayit = "kaydedilmedi (dry-run)" if dry_run else "'görüldü' olarak kaydedildi"
        _log(f"ilk çalıştırma: mevcut {len(bildirimler)} bildirim {kayit}, "
             f"bundan sonrakiler bildirilecek (--ilk-gonder ile mevcutlar da gönderilir).")
        if dry_run and eslesmeler:
            for e in sorted(eslesmeler, key=lambda e: (e.bildirim.tarih, e.bildirim.no)):
                print("\n" + duz_metin(e), flush=True)
            print(f"\n(dry-run: ilk çalıştırma olduğu için bu {len(eslesmeler)} mevcut bildirim normalde gönderilmez)")
    elif not yeniler:
        _log(f"yeni bildirim yok ({len(bildirimler)} bildirim tarandı, {baslangic:%d.%m} - {bugun:%d.%m}).")

    hatali = 0
    gonderilen: set[int] = set()
    if not ilk:
        for e in yeniler:
            if dry_run:
                print("\n" + duz_metin(e), flush=True)
                continue
            if _gonder(ayar, e):
                gonderilen.add(e.bildirim.no)
            else:
                hatali += 1

    if dry_run:
        if yeniler and not ilk:
            print(f"\n(dry-run: {len(yeniler)} bildirim gönderilmedi, durum dosyası değişmedi)")
        return len(yeniler), 0

    # Görülenler: ilk çalıştırmada hepsi. Sonraki turlarda filtreye takılmayanlar ve
    # başarıyla gönderilenler işaretlenir; gönderilemeyenler sonraki kontrolde tekrar denenir.
    eslesen_nolar = {e.bildirim.no for e in eslesmeler}
    for b in bildirimler:
        if ilk or b.no not in eslesen_nolar or b.no in gonderilen:
            durum.isaretle(b.no, b.tarih)
    durum.buda()
    durum_kaydet(ayar.durum_dosyasi, durum)
    return len(yeniler), hatali


def _gonder(ayar: Ayar, e: Eslesme) -> bool:
    hedefler = []
    if ayar.telegram_var:
        hedefler.append(("Telegram", lambda: telegram_gonder(
            ayar.telegram_token, ayar.telegram_chat_id, telegram_metni(e))))
    if ayar.discord_var:
        hedefler.append(("Discord", lambda: discord_gonder(ayar.discord_webhook, discord_metni(e))))
    if not hedefler:
        print("\n" + duz_metin(e), flush=True)
        return True
    basari = False
    for ad, fn in hedefler:
        try:
            fn()
            basari = True
        except GonderimHatasi as h:
            _log(f"hata: {ad} gönderimi başarısız (bildirim {e.bildirim.no}): {h}")
        time.sleep(GONDERIM_ARASI)
    if basari:
        _log(f"gönderildi: {', '.join(e.kodlar)} · {e.bildirim.konu} ({e.bildirim.no})")
    return basari


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="kap-takip",
                                description="KAP'ta seçtiğin BIST şirketlerinin yeni bildirimlerini Telegram/Discord'a gönderir.")
    p.add_argument("-a", "--ayar", help="ayar dosyası (varsayılan: ./kap-takip.json)")
    p.add_argument("--once", action="store_true", help="bir kez kontrol et ve çık (cron için)")
    p.add_argument("--dry-run", action="store_true", help="gönderme, terminale yaz, durumu değiştirme")
    p.add_argument("--ilk-gonder", action="store_true",
                   help="ilk çalıştırmada aralıktaki mevcut bildirimleri de gönder")
    p.add_argument("--ornek-ayar", action="store_true", help="örnek ayar dosyasını ekrana yaz")
    p.add_argument("--version", action="version", version=f"kap-takip {__version__}")
    a = p.parse_args(argv)

    if a.ornek_ayar:
        print(json.dumps(ORNEK_AYAR, ensure_ascii=False, indent=2))
        return 0

    try:
        ayar = ayar_yukle(a.ayar)
    except AyarHatasi as e:
        print(f"hata: {e}", file=sys.stderr)
        return 2

    if not (ayar.telegram_var or ayar.discord_var) and not a.dry_run:
        _log("uyarı: Telegram ya da Discord ayarlı değil, yeni bildirimler terminale yazılacak.")

    if a.once or a.dry_run:
        try:
            _, hatali = kontrol(ayar, dry_run=a.dry_run, ilk_gonder=a.ilk_gonder)
        except kap.KapHatasi as e:
            _log(f"hata: {e}")
            return 1
        except (OSError, ValueError) as e:
            _log(f"hata: {e}")
            return 1
        return 1 if hatali else 0

    dur = {"evet": False}

    def _dur(*_):
        dur["evet"] = True
    signal.signal(signal.SIGINT, _dur)
    signal.signal(signal.SIGTERM, _dur)

    _log(f"izleniyor: {', '.join(ayar.sirketler)} · her {ayar.kontrol_araligi_saniye} sn (çıkmak için Ctrl+C)")
    while not dur["evet"]:
        try:
            kontrol(ayar, ilk_gonder=a.ilk_gonder)
        except (kap.KapHatasi, OSError, ValueError) as e:
            _log(f"hata: {e} · sonraki kontrolde tekrar denenecek")
        a.ilk_gonder = False  # sadece ilk turda geçerli
        for _ in range(ayar.kontrol_araligi_saniye):
            if dur["evet"]:
                break
            time.sleep(1)
    _log("durduruldu.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
