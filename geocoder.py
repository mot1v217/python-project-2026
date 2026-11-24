import requests
import os

try:
    from secret import YANDEX_API_KEY as API_KEY
except ImportError:
    API_KEY = os.environ.get("YANDEX_API_KEY", "")

def get_coordinates(address):
    """ Принимает адрес (например, "Ленина, 22"). Возвращает (lat, lon) или (None, None), если не найдено."""
    full_address = f"Иркутск, {address}"
    
    url = "https://geocode-maps.yandex.ru/v1/"
    params = {
        "apikey": API_KEY,
        "geocode": full_address,
        "format": "json",
    }

    try:
        response = requests.get(url, params=params, timeout=5)
        if response.status_code != 200:
            return None, None
            
        data = response.json()
        
        pos = data["response"]["GeoObjectCollection"]["featureMember"][0]["GeoObject"]["Point"]["pos"]
        lon, lat = pos.split()
        
        return float(lat), float(lon)
    except (IndexError, KeyError, requests.RequestException):
        return None, None