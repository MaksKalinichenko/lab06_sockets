import json
import queue
import socket
import threading
import time
import tkinter as tk
from tkinter import ttk
from typing import Optional

import requests

from models import TelemetryStorage, WeatherReading

HOST, PORT = "0.0.0.0", 9008
CITY_LAT, CITY_LON = 49.59, 34.55
API_URL = "https://api.open-meteo.com/v1/forecast"
API_PERIOD = 15  # секунд між запитами

storage = TelemetryStorage("telemetry_log_v8.csv")
events: "queue.Queue[tuple]" = queue.Queue()


def fetch_open_meteo_pressure() -> Optional[float]:
    """GET-запит до Open-Meteo: поточний тиск у Полтаві, мм рт. ст."""
    params = {
        "latitude": CITY_LAT,
        "longitude": CITY_LON,
        "current": "surface_pressure",
        "timezone": "auto",
    }
    try:
        response = requests.get(API_URL, params=params, timeout=5)
        response.raise_for_status()
        hpa = response.json()["current"]["surface_pressure"]
        return round(hpa * 0.750062, 1)  # гПа -> мм рт. ст.
    except (requests.RequestException, KeyError, TypeError, ValueError) as err:
        print(f"[API ERROR] Не вдалося отримати дані Open-Meteo: {err}")
        return None


def process_line(line: bytes, address: tuple) -> None:
    """Розбирає один JSON-пакет, перевіряє та зберігає його."""
    try:
        raw = json.loads(line.decode("utf-8"))
        reading = WeatherReading(
            sensor_id=str(raw["sensor_id"]),
            timestamp=str(raw["timestamp"]),
            temperature=float(raw["temperature"]),
            humidity=float(raw["humidity"]),
            pressure=float(raw["pressure"]),
            pressure_trend=float(raw["pressure_trend"]),
        )
    except (ValueError, KeyError, TypeError) as err:
        print(f"[WARN] Пошкоджений пакет від {address}: {err}")
        events.put(("message", "Отримано пошкоджений пакет"))
        return

    error = reading.validation_error()
    if error:
        print(f"[REJECTED] {reading.sensor_id}: {error}")
        events.put(("message", f"Відхилено {reading.sensor_id}: {error}"))
    else:
        storage.save_reading(reading)
        print(f"[STORED] {reading.sensor_id}: P={reading.pressure} мм, "
              f"тенденція {reading.pressure_trend:+.2f} мм/год")
        events.put(("reading", reading))


def handle_client(client_socket: socket.socket, address: tuple) -> None:
    """Обслуговує одного клієнта в окремому потоці."""
    print(f"[+] Нове підключення з {address}")
    buffer = b""
    with client_socket:
        try:
            while True:
                data = client_socket.recv(1024)
                if not data:
                    break
                buffer += data
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    if line.strip():
                        process_line(line, address)
        except OSError as err:
            print(f"[!] Обрив з'єднання з {address}: {err}")
    print(f"[-] Відключено клієнта {address}")


def accept_clients(server: socket.socket) -> None:
    """Приймає підключення та створює потік для кожного клієнта."""
    while True:
        client, address = server.accept()
        threading.Thread(target=handle_client, args=(client, address), daemon=True).start()


def comparison_task() -> None:
    """Кожні API_PERIOD секунд порівнює тиск сенсорів із сервісом."""
    while True:
        time.sleep(API_PERIOD)
        records = storage.get_latest_readings(5)
        if not records:
            continue
        api = fetch_open_meteo_pressure()
        if api is None:
            events.put(("api", "Open-Meteo: немає даних"))
            continue
        local = sum(r.pressure for r in records) / len(records)
        text = (f"Open-Meteo (Полтава): {api} мм   Сенсори: {local:.1f} мм   "
                f"Різниця: {local - api:+.1f} мм")
        print(f"--- {text} ---")
        events.put(("api", text))


class Dashboard:
    """Вікно з живими значеннями сенсорів."""

    COLUMNS = ("Сенсор", "Час", "T, °C", "Вологість, %", "Тиск, мм", "Тенденція, мм/год")

    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Моніторинг тиску (варіант 8)")
        self.table = ttk.Treeview(root, columns=self.COLUMNS, show="headings", height=8)
        for name in self.COLUMNS:
            self.table.heading(name, text=name)
            self.table.column(name, width=130, anchor="center")
        self.table.pack(fill="both", expand=True, padx=10, pady=10)
        self.api_label = tk.Label(root, text="Очікування даних Open-Meteo...", font=("Arial", 12))
        self.api_label.pack(pady=5)
        self.message_label = tk.Label(root, text="", fg="red")
        self.message_label.pack(pady=5)
        self.update()

    def update(self) -> None:
        """Забирає події з черги (виконується в головному потоці)."""
        while not events.empty():
            kind, value = events.get()
            if kind == "reading":
                time_part = value.timestamp.split("T")[-1]
                row = (value.sensor_id, time_part, value.temperature, value.humidity,
                       value.pressure, f"{value.pressure_trend:+.2f}")
                if self.table.exists(value.sensor_id):
                    self.table.item(value.sensor_id, values=row)
                else:
                    self.table.insert("", "end", iid=value.sensor_id, values=row)
            elif kind == "api":
                self.api_label.config(text=value)
            else:
                self.message_label.config(text=value)
        self.root.after(200, self.update)


def main() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind((HOST, PORT))
        server.listen(5)
        print(f"[*] Сервер слухає {HOST}:{PORT}. Щоб зупинити, закрийте вікно.")
        root = tk.Tk()
        Dashboard(root)
        threading.Thread(target=accept_clients, args=(server,), daemon=True).start()
        threading.Thread(target=comparison_task, daemon=True).start()
        root.mainloop()


if __name__ == "__main__":
    main()
