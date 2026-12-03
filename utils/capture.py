"""Pydeck ve Folium haritalarını başsız (headless) tarayıcı ile PNG olarak yakalar."""
from __future__ import annotations

import os
import shutil
import tempfile
import time
from pathlib import Path


def deck_html(deck) -> str:
    """Pydeck nesnesini tek dosyalık HTML metnine çevirir."""
    return deck.to_html(as_string=True, notebook_display=False)


def folium_html(m) -> str:
    """Folium harita nesnesini HTML metnine çevirir."""
    return m.get_root().render()


def _create_driver():
    """Windows'ta Chrome/Edge, Linux sunucuda (Streamlit Cloud) Chromium sürücüsünü başlatır."""
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options as ChromeOptions
    from selenium.webdriver.chrome.service import Service as ChromeService

    opts = ChromeOptions()
    opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--window-size=1280,760")
    opts.add_argument("--hide-scrollbars")

    # Linux / Streamlit Cloud ortamı kontrolü
    chromium_bin = shutil.which("chromium") or shutil.which("chromium-browser")
    chromedriver_bin = shutil.which("chromedriver")
    if not chromium_bin and Path("/usr/bin/chromium").exists():
        chromium_bin = "/usr/bin/chromium"
    if not chromedriver_bin and Path("/usr/bin/chromedriver").exists():
        chromedriver_bin = "/usr/bin/chromedriver"

    errors = []

    # 1. Linux Chromium veya sistemdeki Chrome ile dene
    try:
        if chromium_bin:
            opts.binary_location = chromium_bin
        if chromedriver_bin:
            service = ChromeService(executable_path=chromedriver_bin)
            return webdriver.Chrome(service=service, options=opts)
        return webdriver.Chrome(options=opts)
    except Exception as e:
        errors.append(f"chrome: {e}")

    # 2. Windows yerel ortamı için Edge yedeği
    try:
        from selenium.webdriver.edge.options import Options as EdgeOptions
        edge_opts = EdgeOptions()
        edge_opts.add_argument("--headless=new")
        edge_opts.add_argument("--window-size=1280,760")
        return webdriver.Edge(options=edge_opts)
    except Exception as e:
        errors.append(f"edge: {e}")

    raise RuntimeError("Tarayıcı başlatılamadı (" + "; ".join(errors) + ")")


def capture_htmls(htmls: list[str | None], wait_sec: float = 4.5) -> list[tuple[bytes | None, str | None]]:
    """Verilen HTML listesini tek bir tarayıcı oturumunda sırayla açıp PNG baytları döndürür."""
    results: list[tuple[bytes | None, str | None]] = [(None, None) for _ in htmls]
    if not any(htmls):
        return results

    driver = None
    tmp_files = []
    try:
        driver = _create_driver()
        for idx, html in enumerate(htmls):
            if not html:
                continue
            try:
                tf = tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8")
                tf.write(html)
                tf.close()
                tmp_files.append(tf.name)

                driver.get(Path(tf.name).as_uri())
                time.sleep(wait_sec)
                png = driver.get_screenshot_as_png()
                results[idx] = (png, None)
            except Exception as e:
                results[idx] = (None, str(e))
    except Exception as e:
        err_msg = str(e)
        for idx, html in enumerate(htmls):
            if html:
                results[idx] = (None, err_msg)
    finally:
        if driver is not None:
            try:
                driver.quit()
            except Exception:
                pass
        for path in tmp_files:
            try:
                os.remove(path)
            except OSError:
                pass
    return results