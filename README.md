# kap-takip

KAP'ta (Kamuyu Aydınlatma Platformu, [kap.org.tr](https://www.kap.org.tr)) seçtiğin BIST şirketlerinin
**yeni bildirimlerini** izler ve her yenisini **Telegram**'a ve/veya **Discord**'a gönderir. Bağımlılık yok.

```
$ kap-takip --dry-run --ilk-gonder
[08.12.2026 20:15:06] ...

GARAN · TÜRKİYE GARANTİ BANKASI A.Ş.
Payların Geri Alınmasına İlişkin Bildirim
Günlük Pay Geri Alım İşlemleri
08.12.2026 18:59
https://www.kap.org.tr/tr/Bildirim/1708925

KGYO ile ilgili (BORSA İSTANBUL BISTECH DEVRE KESİCİ UYGULAMASI)
Pay Bazında Devre Kesici Bildirimi
KGYO.E işlem sırasında Pay Bazında Devre Kesici Uygulaması devreye girmiştir
08.12.2026 16:21
https://www.kap.org.tr/tr/Bildirim/1708688
```

## Kurulum

```
pip install git+https://github.com/westrox1337/kap-takip
kap-takip --ornek-ayar > kap-takip.json
```

`kap-takip.json` dosyasını aç, izlemek istediğin şirket kodlarını yaz:

| Ayar | Açıklama |
|---|---|
| `sirketler` | İzlenecek BIST kodları, ör. `["THYAO", "ASELS"]` |
| `anahtar_kelimeler` | Boşsa hepsi gelir. Doluysa konu, özet ya da şirket adında bu kelimelerden biri geçenler gelir (büyük/küçük harf ve ı/İ fark etmez) |
| `iliskili_bildirimler` | `true`: Borsa İstanbul, MKK gibi başka üyelerin bu payla ilgili duyuruları da gelir (devre kesici, işlem yasağı vb.) |
| `kontrol_araligi_saniye` | Sürekli modda iki kontrol arası. 300'den küçük yazılsa da 300 saniye uygulanır |
| `geriye_bakis_gun` | Kaç gün geriye bakılsın. `1` = dün + bugün |
| `telegram` | `bot_token`, `chat_id` |
| `discord` | `webhook_url` |
| `durum_dosyasi` | Görülen bildirimlerin kaydı (ayar dosyasının yanına yazılır) |

Gizli bilgileri dosyaya yazmak istemezsen ortam değişkeni kullanabilirsin; ortam değişkeni dosyadakinin yerine geçer:
`KAP_TAKIP_TELEGRAM_TOKEN`, `KAP_TAKIP_TELEGRAM_CHAT_ID`, `KAP_TAKIP_DISCORD_WEBHOOK`.

## Telegram botu kurmak

1. Telegram'da [@BotFather](https://t.me/BotFather)'a `/newbot` yaz, bir isim ver. Sana bir **bot token** verir (`123456:ABC...`).
2. Oluşturduğun bota bir mesaj yaz (bot sana ilk mesajı atamaz).
3. Tarayıcıda `https://api.telegram.org/bot<TOKEN>/getUpdates` adresini aç. Cevaptaki `"chat":{"id":123456789}` senin **chat id**'in.
4. İkisini `kap-takip.json` içindeki `telegram` bölümüne yaz.

Gruba göndermek için botu gruba ekle, grupta bir mesaj yaz ve aynı adresten grubun chat id'sini al (eksiyle başlar).

## Discord webhook kurmak

1. Discord'da kanalın yanındaki dişliye tıkla: **Kanalı Düzenle → Entegrasyonlar → Webhook'lar → Yeni Webhook**.
2. **Webhook URL'sini Kopyala** de ve `discord.webhook_url` alanına yapıştır.

## Kullanım

```
kap-takip --dry-run        göndermez, terminale yazar, kayıt dosyasını değiştirmez (denemek için)
kap-takip --once           bir kez kontrol eder ve çıkar (cron için)
kap-takip                  sürekli çalışır, ayardaki aralıkla kontrol eder (Ctrl+C ile durur)
kap-takip --ilk-gonder     ilk çalıştırmada mevcut bildirimleri de gönderir
kap-takip -a baska.json    başka bir ayar dosyası
```

**İlk çalıştırma:** o andaki mevcut bildirimler "görüldü" olarak kaydedilir, sana gönderilmez; sadece
sonradan gelenler bildirilir. Mevcutları da görmek istersen `--ilk-gonder` ekle.

Görülen bildirimler `kap-takip-durum.json` dosyasında tutulur, bu yüzden program yeniden başlasa da aynı
bildirim iki kez gelmez. Telegram/Discord'a gönderim başarısız olursa o bildirim kaydedilmez ve bir sonraki
kontrolde tekrar denenir.

### cron ile (Linux)

Her 5 dakikada bir:

```
*/5 * * * * cd /home/kullanici/kap-takip && /usr/bin/kap-takip --once >> kap-takip.log 2>&1
```

### Windows Görev Zamanlayıcı

Eylem olarak `kap-takip --once -a C:\yol\kap-takip.json` çalıştır, tetikleyiciyi 5 dakikada bir tekrarla.

## Veri kaynağı ve sınırlar

- KAP'ın **resmi, herkese açık bir API'si yok.** Resmi "KAP Veri Yayın Servisi" REST API'si sadece Borsa İstanbul
  ile veri dağıtım sözleşmesi imzalayan ve MKK'dan API anahtarı alan abonelere açık.
- Bu araç, KAP'ın kendi **bildirim sorgu sayfasının** ([/tr/bildirim-sorgu](https://www.kap.org.tr/tr/bildirim-sorgu))
  kullandığı, giriş gerektirmeyen JSON ucunu kullanır:
  `POST https://www.kap.org.tr/tr/api/disclosure/members/byCriteria` (tarih aralığı ile). Her kayıtta bildirimi
  yapan şirketin kodu (`stockCodes`) ve bildirimin ilgili olduğu paylar (`relatedStocks`) bulunur.
  Bu uç belgelenmemiş; KAP siteyi değiştirdiğinde çalışmayı bırakabilir.
- **Kayıt sınırı:** bu uç tek sorguda en fazla 2000 kayıt döndürüyor, geniş aralıkta en eski kayıtlar kesiliyor.
  Araç bu yüzden sadece son birkaç güne bakar. Program birkaç günden uzun kapalı kalırsa aradaki bildirimler kaçabilir.
- **Fon bildirimleri** (portföy dağılım raporları vb.) bu sorguda yok. BIST şirketleri için sorun değil.
- KAP'ın [Telif Hakkı ve Sorumluluk Reddi](https://www.kap.org.tr/en/icerik/Diger/copyright-and-disclaimer-notice)
  metnine göre sitedeki bilgiler MKK'nın yazılı izni olmadan kopyalanamaz, saklanamaz, dağıtılamaz; yüksek yoğunluklu
  erişim için resmi API kullanılması isteniyor. Bu araç **kişisel kullanım** için, seyrek aralıkla (en az 5 dakika)
  sorgular ve sadece bildirim başlığını, özetini ve KAP linkini iletir. Ticari ya da yoğun kullanım için MKK'ya başvur.
- KAP yatırım tavsiyesi vermez; bu araç da vermez.

## Python'dan

```python
from datetime import date
from kap_takip import bildirimleri_al

for b in bildirimleri_al(date(2026, 12, 7), date(2026, 12, 8)):
    print(b.tarih, b.kodlar, b.konu, b.link)
```

## Test

```
pip install pytest
python -m pytest      # internete çıkmaz, kayıtlı örnek cevapla çalışır
```

Lisans: MIT. KAP verisi MKK'ya aittir.
