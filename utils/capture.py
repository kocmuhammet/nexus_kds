"""Pydeck haritasını otomatik görüntüye çevirir (başsız Chrome/Edge + Selenium).

Gereksinim: pip install selenium  ve  bilgisayarda Chrome veya Edge kurulu olmalı.
Harita altlığı ve deck.gl betiği internetten yüklendiği için bağlantı gerekir.
"""
from __future__ import annotations

import io
import os
import tempfile
import time

import numpy as np


def _html(deck) -> str:
    try:
        return deck.to_html(as_string=True, notebook_display=False, css_background_color="#0E1117")
    except TypeError:  # eski pydeck sürümleri
        return deck.to_html(as_string=True, notebook_display=False)


def _driver(width, height, scale):
    from selenium import webdriver

    args = [f"--window-size={width},{height}", "--hide-scrollbars", f"--force-device-scale-factor={scale}",
            "--ignore-gpu-blocklist", "--enable-webgl", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
            "--disable-gpu-sandbox", "--mute-audio", "--log-level=3"]
    errors = []
    for name in ("chrome", "edge"):
        try:
            if name == "chrome":
                from selenium.webdriver.chrome.options import Options
                opts = Options()
                opts.add_argument("--headless=new")
                for a in args:
                    opts.add_argument(a)
                return webdriver.Chrome(options=opts)
            from selenium.webdriver.edge.options import Options as EOptions
            opts = EOptions()
            opts.add_argument("--headless=new")
            for a in args:
                opts.add_argument(a)
            return webdriver.Edge(options=opts)
        except Exception as e:  # tarayıcı ya da sürücü bulunamadı
            errors.append(f"{name}: {str(e).splitlines()[0][:120]}")
    raise RuntimeError("Chrome/Edge başlatılamadı (" + "; ".join(errors) + ")")


def _shoot(driver, html: str, wait: float):
    """Tek bir HTML sayfasını açıp ekran görüntüsü alır. (png | None, hata | None)"""
    from PIL import Image
    fd, path = tempfile.mkstemp(suffix=".html")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(html)
        driver.get("file:///" + path.replace("\\", "/").lstrip("/"))
        time.sleep(wait)  # karoların ve katmanların çizilmesi için bekle
        png = driver.get_screenshot_as_png()
        arr = np.asarray(Image.open(io.BytesIO(png)).convert("L"), dtype=float)
        if arr.std() < 6:
            return None, "Harita boş çıktı (WebGL veya internet bağlantısı sorunu olabilir)"
        return png, None
    except Exception as e:
        return None, (str(e).splitlines()[0][:200] if str(e) else e.__class__.__name__)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def capture_htmls(htmls, width=1280, height=720, wait=9.0, scale=1.5):
    """Birden çok HTML'i tek tarayıcı oturumunda yakalar. Dönüş: [(png | None, hata | None), ...].
    Hiçbir durumda istisna fırlatmaz."""
    try:
        import selenium  # noqa: F401
    except ImportError:
        return [(None, "selenium kurulu değil (pip install selenium)")] * len(htmls)
    driver = None
    try:
        driver = _driver(width, height, scale)
        driver.set_page_load_timeout(45)
    except Exception as e:
        msg = str(e).splitlines()[0][:200] if str(e) else e.__class__.__name__
        return [(None, msg)] * len(htmls)
    try:
        return [_shoot(driver, h, wait) if h else (None, "HTML üretilemedi") for h in htmls]
    finally:
        try:
            driver.quit()
        except Exception:
            pass


def deck_html(deck):
    try:
        return _html(deck)
    except Exception:
        return None


def folium_html(m):
    try:
        return m.get_root().render()
    except Exception:
        return None


def capture_deck_png(deck, **kw):
    """Tek Pydeck haritası için kısayol: (png | None, hata | None)."""
    return capture_htmls([deck_html(deck)], **kw)[0]
