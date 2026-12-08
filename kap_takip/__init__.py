"""KAP (kap.org.tr) bildirimlerini seçtiğin BIST şirketleri için izler. Bağımlılık yok."""
from kap_takip.kap import Bildirim, KapHatasi, bildirimleri_al, kodlari_ayir

__all__ = ["Bildirim", "KapHatasi", "bildirimleri_al", "kodlari_ayir"]
__version__ = "0.1.0"
