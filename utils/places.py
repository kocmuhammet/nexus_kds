"""Hazır yer veritabanı: 81 il merkezi, seçili ilçeler ve hastaneler.

Koordinatlar YAKLAŞIKTIR (kuş uçuşu birkaç yüz metre-1,5 km sapabilir); ders projesi için yeterlidir.
Listede olmayan yerler arayüzden eklenir ve Nominatim ile çözülür.
"""
from __future__ import annotations

PROVINCES = {
    "Adana": (37.0000, 35.3213), "Adıyaman": (37.7648, 38.2786), "Afyonkarahisar": (38.7507, 30.5567),
    "Ağrı": (39.7191, 43.0503), "Aksaray": (38.3687, 34.0370), "Amasya": (40.6499, 35.8353),
    "Ankara": (39.9334, 32.8597), "Antalya": (36.8969, 30.7133), "Ardahan": (41.1105, 42.7022),
    "Artvin": (41.1828, 41.8183), "Aydın": (37.8560, 27.8416), "Balıkesir": (39.6484, 27.8826),
    "Bartın": (41.6358, 32.3375), "Batman": (37.8812, 41.1351), "Bayburt": (40.2552, 40.2249),
    "Bilecik": (40.1451, 29.9799), "Bingöl": (38.8854, 40.4984), "Bitlis": (38.4006, 42.1095),
    "Bolu": (40.7350, 31.6061), "Burdur": (37.7203, 30.2908), "Bursa": (40.1885, 29.0610),
    "Çanakkale": (40.1553, 26.4142), "Çankırı": (40.6013, 33.6134), "Çorum": (40.5506, 34.9556),
    "Denizli": (37.7765, 29.0864), "Diyarbakır": (37.9144, 40.2306), "Düzce": (40.8438, 31.1565),
    "Edirne": (41.6771, 26.5557), "Elazığ": (38.6810, 39.2264), "Erzincan": (39.7500, 39.5000),
    "Erzurum": (39.9043, 41.2679), "Eskişehir": (39.7767, 30.5206), "Gaziantep": (37.0662, 37.3833),
    "Giresun": (40.9128, 38.3895), "Gümüşhane": (40.4603, 39.4814), "Hakkari": (37.5744, 43.7408),
    "Hatay": (36.2021, 36.1600), "Iğdır": (39.9237, 44.0450), "Isparta": (37.7648, 30.5566),
    "İstanbul": (41.0082, 28.9784), "İzmir": (38.4237, 27.1428), "Kahramanmaraş": (37.5858, 36.9371),
    "Karabük": (41.2061, 32.6204), "Karaman": (37.1759, 33.2287), "Kars": (40.6013, 43.0975),
    "Kastamonu": (41.3887, 33.7827), "Kayseri": (38.7312, 35.4787), "Kırıkkale": (39.8468, 33.5153),
    "Kırklareli": (41.7333, 27.2167), "Kırşehir": (39.1425, 34.1709), "Kilis": (36.7184, 37.1212),
    "Kocaeli": (40.7654, 29.9408), "Konya": (37.8746, 32.4932), "Kütahya": (39.4167, 29.9833),
    "Malatya": (38.3552, 38.3095), "Manisa": (38.6191, 27.4289), "Mardin": (37.3212, 40.7245),
    "Mersin": (36.8121, 34.6415), "Muğla": (37.2153, 28.3636), "Muş": (38.7432, 41.5064),
    "Nevşehir": (38.6244, 34.7236), "Niğde": (37.9667, 34.6833), "Ordu": (40.9839, 37.8764),
    "Osmaniye": (37.0746, 36.2464), "Rize": (41.0201, 40.5234), "Sakarya": (40.7569, 30.3781),
    "Samsun": (41.2867, 36.3300), "Siirt": (37.9333, 41.9500), "Sinop": (42.0231, 35.1531),
    "Sivas": (39.7477, 37.0179), "Şanlıurfa": (37.1591, 38.7969), "Şırnak": (37.5164, 42.4611),
    "Tekirdağ": (40.9833, 27.5167), "Tokat": (40.3167, 36.5500), "Trabzon": (41.0027, 39.7168),
    "Tunceli": (39.1079, 39.5401), "Uşak": (38.6823, 29.4082), "Van": (38.4891, 43.4089),
    "Yalova": (40.6500, 29.2667), "Yozgat": (39.8181, 34.8147), "Zonguldak": (41.4564, 31.7987),
}
assert len(PROVINCES) == 81

DISTRICTS = {
    "Konak, İzmir": (38.4189, 27.1287), "Bornova, İzmir": (38.4690, 27.2220), "Karşıyaka, İzmir": (38.4592, 27.1100),
    "Buca, İzmir": (38.3880, 27.1750), "Bayraklı, İzmir": (38.4620, 27.1700), "Çiğli, İzmir": (38.4950, 27.0600),
    "Karabağlar, İzmir": (38.3900, 27.1100), "Gaziemir, İzmir": (38.3170, 27.1330),
    "Balçova, İzmir": (38.3890, 27.0450), "Narlıdere, İzmir": (38.3930, 27.0050),
    "Menteşe, Muğla": (37.2153, 28.3636), "Bodrum, Muğla": (37.0344, 27.4305), "Marmaris, Muğla": (36.8550, 28.2740),
    "Fethiye, Muğla": (36.6220, 29.1160), "Milas, Muğla": (37.3160, 27.7830), "Dalaman, Muğla": (36.7650, 28.8030),
    "Datça, Muğla": (36.7500, 27.6850), "Ortaca, Muğla": (36.8390, 28.7650), "Köyceğiz, Muğla": (36.9700, 28.6880),
    "Kadıköy, İstanbul": (40.9910, 29.0270), "Beşiktaş, İstanbul": (41.0420, 29.0080),
    "Şişli, İstanbul": (41.0600, 28.9870), "Üsküdar, İstanbul": (41.0230, 29.0150), "Fatih, İstanbul": (41.0190, 28.9490),
    "Bakırköy, İstanbul": (40.9800, 28.8720), "Ataşehir, İstanbul": (40.9920, 29.1240),
    "Maltepe, İstanbul": (40.9350, 29.1310),
    "Çankaya, Ankara": (39.9200, 32.8540), "Keçiören, Ankara": (39.9850, 32.8650),
    "Yenimahalle, Ankara": (39.9660, 32.8100), "Mamak, Ankara": (39.9250, 32.9150),
    "Muratpaşa, Antalya": (36.8850, 30.7050), "Konyaaltı, Antalya": (36.8730, 30.6400), "Kepez, Antalya": (36.9400, 30.7100),
    "Osmangazi, Bursa": (40.1950, 29.0600), "Nilüfer, Bursa": (40.2130, 28.9350), "Yıldırım, Bursa": (40.1900, 29.1050),
}

# ad -> (il, enlem, boylam)
HOSPITALS = {
    "İzmir Şehir Hastanesi": ("İzmir", 38.4619, 27.1740),
    "Ege Üniversitesi Hastanesi": ("İzmir", 38.4553, 27.2296),
    "Dokuz Eylül Üniversitesi Hastanesi": ("İzmir", 38.3953, 27.0485),
    "Tepecik Eğitim ve Araştırma Hastanesi": ("İzmir", 38.4107, 27.1531),
    "Katip Çelebi Üniversitesi Atatürk EAH": ("İzmir", 38.4545, 27.0855),
    "Ankara Bilkent Şehir Hastanesi": ("Ankara", 39.8990, 32.7140),
    "Hacettepe Üniversitesi Hastaneleri": ("Ankara", 39.9330, 32.8630),
    "Gazi Üniversitesi Hastanesi": ("Ankara", 39.9420, 32.8230),
    "İÜ Çapa Tıp Fakültesi Hastanesi": ("İstanbul", 41.0180, 28.9370),
    "Cerrahpaşa Tıp Fakültesi Hastanesi": ("İstanbul", 41.0070, 28.9380),
    "Başakşehir Çam ve Sakura Şehir Hastanesi": ("İstanbul", 41.0985, 28.8060),
    "Marmara Üniversitesi Pendik EAH": ("İstanbul", 40.9060, 29.2300),
}


def norm(name: str) -> str:
    return " ".join(name.replace("İ", "i").replace("I", "ı").lower().replace("türkiye", "").strip(" ,").split())


_TR = {c: i for i, c in enumerate("abcçdefgğhıijklmnoöprsştuüvwxyz")}


def tr_key(s: str):
    """Türkçe alfabe sırası (Ağrı, Afyonkarahisar'dan sonra gelir)."""
    return [_TR.get(c, 100 + ord(c)) for c in norm(s)]


_DB: dict[str, tuple[float, float]] = {}
for _n, _c in PROVINCES.items():
    _DB[norm(_n)] = _c
for _n, _c in DISTRICTS.items():
    _DB[norm(_n)] = _c
for _n, (_il, _la, _lo) in HOSPITALS.items():
    _DB[norm(_n)] = (_la, _lo)

PROVINCE_OPTIONS = sorted(PROVINCES, key=tr_key)
DISTRICT_OPTIONS = sorted(DISTRICTS, key=tr_key)
PLACE_OPTIONS = PROVINCE_OPTIONS + DISTRICT_OPTIONS
LOCAL_OPTIONS = DISTRICT_OPTIONS + PROVINCE_OPTIONS
HOSPITAL_OPTIONS = sorted(HOSPITALS, key=lambda s: (tr_key(HOSPITALS[s][0]), tr_key(s)))


def hospital_label(name: str) -> str:
    return f"{name} · {HOSPITALS[name][0]}" if name in HOSPITALS else name


def lookup(name: str):
    """Tam ad eşleşmesi (il, ilçe veya hastane). Yoksa None."""
    return _DB.get(norm(name or ""))


def lookup_partial(name: str):
    """'Menteşe, Muğla' gibi girişlerde parçalardan biri il adıysa onu kullanır (yaklaşık yedek)."""
    for part in [p.strip() for p in norm(name or "").split(",") if p.strip()]:
        if part in _DB:
            return _DB[part]
    return None
