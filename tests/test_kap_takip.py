import io
import json
import urllib.error
from datetime import date, datetime
from pathlib import Path

import pytest

from kap_takip import kap
from kap_takip.__main__ import kontrol, main
from kap_takip.ayar import Ayar, AyarHatasi, ayar_yukle
from kap_takip.durum import durum_yukle
from kap_takip.filtre import filtrele, tr_kucuk
from kap_takip.gonder import discord_metni, telegram_metni

FIXTURE = Path(__file__).parent / "fixtures" / "bildirimler.json"
HAM = FIXTURE.read_bytes()
BUGUN = date(2026, 12, 8)


@pytest.fixture
def sahte_kap(monkeypatch):
    cagrilar = []

    def al(baslangic, bitis, zaman_asimi=30):
        cagrilar.append((baslangic, bitis))
        return kap.ayristir(HAM)
    monkeypatch.setattr(kap, "bildirimleri_al", al)
    return cagrilar


@pytest.fixture
def gonderimler(monkeypatch):
    giden = []
    monkeypatch.setattr("kap_takip.__main__.telegram_gonder",
                        lambda t, c, m: giden.append(("telegram", m)))
    monkeypatch.setattr("kap_takip.__main__.discord_gonder",
                        lambda w, m: giden.append(("discord", m)))
    monkeypatch.setattr("kap_takip.__main__.GONDERIM_ARASI", 0)
    return giden


def ayar(tmp_path, **kw):
    a = Ayar(sirketler=["ULUUN", "KGYO"], durum_dosyasi=tmp_path / "durum.json", **kw)
    return a


def test_ayristir():
    b = kap.ayristir(HAM)
    assert len(b) == 11
    assert b[0].no == 1708965 and b[0].kodlar == ("ULUUN",)
    assert b[0].link == "https://www.kap.org.tr/tr/Bildirim/1708965"
    tarihler = [x.tarih for x in b]
    assert tarihler == sorted(tarihler, reverse=True)
    garan = next(x for x in b if x.no == 1708925)
    assert garan.kodlar == ("GARAN", "TGB")
    duzeltilmis = next(x for x in b if x.no == 1708924)
    assert duzeltilmis.duzeltilmis


def test_ayristir_hata():
    with pytest.raises(kap.KapHatasi):
        kap.ayristir(b'{"success":false,"errorMessage":"HTTP 400 - "}')
    with pytest.raises(kap.KapHatasi):
        kap.ayristir(b"<html>hata</html>")


def test_istek_govdesi(monkeypatch):
    yakalanan = {}

    def sahte_urlopen(istek, timeout):
        yakalanan["url"] = istek.full_url
        yakalanan["govde"] = json.loads(istek.data)
        yakalanan["ua"] = istek.get_header("User-agent")
        return io.BytesIO(HAM)
    monkeypatch.setattr(kap.urllib.request, "urlopen", sahte_urlopen)
    b = kap.bildirimleri_al(date(2026, 12, 7), BUGUN)
    assert len(b) == 11
    assert yakalanan["url"] == "https://www.kap.org.tr/tr/api/disclosure/members/byCriteria"
    assert yakalanan["govde"]["fromDate"] == "2026-12-07" and yakalanan["govde"]["toDate"] == "2026-12-08"
    assert "memberType" not in yakalanan["govde"]
    assert yakalanan["ua"].startswith("kap-takip/")


def test_ag_hatasi(monkeypatch):
    def patla(istek, timeout):
        raise urllib.error.URLError("kapalı")
    monkeypatch.setattr(kap.urllib.request, "urlopen", patla)
    with pytest.raises(kap.KapHatasi):
        kap.bildirimleri_al(BUGUN, BUGUN)


def test_filtre_sirket_ve_iliskili():
    b = kap.ayristir(HAM)
    hepsi = filtrele(b, {"KGYO"}, [], iliskili=True)
    nolar = {e.bildirim.no for e in hepsi}
    assert 1708873 in nolar          # Borsa İstanbul duyurusu, relatedStocks = KGYO
    assert 1708848 in nolar          # MKK duyurusu, relatedStocks içinde KGYO
    sadece_kendi = filtrele(b, {"KGYO"}, [], iliskili=False)
    assert 1708873 not in {e.bildirim.no for e in sadece_kendi}
    assert all(not e.ilgili for e in sadece_kendi)


def test_filtre_ikinci_kod():
    b = kap.ayristir(HAM)
    e = filtrele(b, {"TGB"}, [])
    assert [x.bildirim.no for x in e] == [1708925] and e[0].kodlar == ("TGB",)


def test_anahtar_kelime_turkce():
    assert tr_kucuk("İŞLEM") == "işlem" and tr_kucuk("IŞIK") == "ışık"
    b = kap.ayristir(HAM)
    e = filtrele(b, {"ULUUN"}, ["GERİ ALIM"])
    assert [x.bildirim.no for x in e] == [1708932]


def test_ilk_calisma_gondermez(tmp_path, sahte_kap, gonderimler):
    a = ayar(tmp_path, telegram_token="t", telegram_chat_id="1")
    kontrol(a, bugun=BUGUN)
    assert giden_yok(gonderimler)
    d = durum_yukle(tmp_path / "durum.json")
    assert len(d.gorulen) == 11 and not d.ilk_calisma
    assert sahte_kap == [(date(2026, 12, 7), BUGUN)]


def giden_yok(g):
    return g == []


def test_yeni_bildirim_bir_kez_gonderilir(tmp_path, sahte_kap, gonderimler):
    a = ayar(tmp_path, telegram_token="t", telegram_chat_id="1", discord_webhook="https://discord/x")
    kontrol(a, bugun=BUGUN)  # ilk çalıştırma
    # durumdan ULUUN'un son bildirimini sil -> yeni gelmiş gibi
    d = json.loads((tmp_path / "durum.json").read_text())
    del d["gorulen"]["1708965"]
    (tmp_path / "durum.json").write_text(json.dumps(d))

    yeni, hatali = kontrol(a, bugun=BUGUN)
    assert (yeni, hatali) == (1, 0)
    assert [g[0] for g in gonderimler] == ["telegram", "discord"]
    assert "https://www.kap.org.tr/tr/Bildirim/1708965" in gonderimler[0][1]

    gonderimler.clear()
    yeni, _ = kontrol(a, bugun=BUGUN)  # tekrar: aynı bildirim yeniden gitmez
    assert yeni == 0 and gonderimler == []


def test_dry_run_gondermez_durum_yazmaz(tmp_path, sahte_kap, gonderimler, capsys):
    a = ayar(tmp_path, telegram_token="t", telegram_chat_id="1")
    kontrol(a, dry_run=True, ilk_gonder=True, bugun=BUGUN)
    cikti = capsys.readouterr().out
    assert "ULUUN · ULUSOY UN" in cikti
    assert gonderimler == []
    assert not (tmp_path / "durum.json").exists()


def test_gonderim_hatasi_tekrar_denenir(tmp_path, sahte_kap, monkeypatch):
    a = ayar(tmp_path, telegram_token="t", telegram_chat_id="1")
    kontrol(a, bugun=BUGUN)
    d = json.loads((tmp_path / "durum.json").read_text())
    del d["gorulen"]["1708965"]
    (tmp_path / "durum.json").write_text(json.dumps(d))

    from kap_takip.gonder import GonderimHatasi

    def patla(*_):
        raise GonderimHatasi("Telegram HTTP 401")
    monkeypatch.setattr("kap_takip.__main__.telegram_gonder", patla)
    monkeypatch.setattr("kap_takip.__main__.GONDERIM_ARASI", 0)
    _, hatali = kontrol(a, bugun=BUGUN)
    assert hatali == 1
    assert not durum_yukle(tmp_path / "durum.json").goruldu_mu(1708965)

    giden = []
    monkeypatch.setattr("kap_takip.__main__.telegram_gonder", lambda *x: giden.append(x))
    _, hatali = kontrol(a, bugun=BUGUN)
    assert hatali == 0 and len(giden) == 1


def test_mesaj_bicimi():
    b = kap.ayristir(HAM)
    e = filtrele(b, {"KGYO"}, [])[0]
    assert "ile ilgili" in discord_metni(e) or "KGYO ·" in discord_metni(e)
    t = telegram_metni(filtrele(b, {"ULUUN"}, [])[0])
    assert t.startswith("<b>ULUUN · ULUSOY UN SANAYİ VE TİCARET A.Ş.</b>")


def test_ayar(tmp_path):
    yol = tmp_path / "kap-takip.json"
    yol.write_text(json.dumps({"sirketler": ["thyao", "ASELS"], "kontrol_araligi_saniye": 10,
                               "telegram": {"bot_token": "dosya", "chat_id": "5"}}), encoding="utf-8")
    a = ayar_yukle(yol, ortam={})
    assert a.sirketler == ["THYAO", "ASELS"]
    assert a.kontrol_araligi_saniye == 300  # en kısa aralık
    assert a.telegram_token == "dosya"
    a = ayar_yukle(yol, ortam={"KAP_TAKIP_TELEGRAM_TOKEN": "ortam"})
    assert a.telegram_token == "ortam"
    assert a.durum_dosyasi == tmp_path / "kap-takip-durum.json"

    yol.write_text("{}", encoding="utf-8")
    with pytest.raises(AyarHatasi):
        ayar_yukle(yol, ortam={})


def test_cli_ornek_ayar(capsys):
    assert main(["--ornek-ayar"]) == 0
    assert "sirketler" in json.loads(capsys.readouterr().out)


def test_cli_ayar_yok(tmp_path, capsys):
    assert main(["--ayar", str(tmp_path / "yok.json"), "--once"]) == 2
