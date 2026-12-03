"""Otomatik harita yakalamayı tek başına dener:  python test_harita_yakalama.py
Başarılı olursa harita_testi.png oluşur. Hata olursa nedenini yazar."""
import pydeck as pdk

from utils.capture import capture_deck_png
from utils.maps import route_deck

deck = route_deck(
    paths=[{"coords": [(37.2153, 28.3636), (37.78, 29.09)], "color": "#00C896"}],
    points=[{"lat": 37.2153, "lon": 28.3636, "label": "Muğla", "color": "#00C896", "radius": 11},
            {"lat": 37.78, "lon": 29.09, "label": "Pamukkale", "color": "#FF4B4B", "radius": 11}])
png, err = capture_deck_png(deck)
if png:
    open("harita_testi.png", "wb").write(png)
    print("BAŞARILI: harita_testi.png oluşturuldu")
else:
    print("BAŞARISIZ:", err)
