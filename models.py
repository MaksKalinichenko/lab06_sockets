import csv
import threading
from dataclasses import dataclass, astuple, fields
from typing import List, Optional


@dataclass
class WeatherReading:
    """Один пакет показників від сенсора."""
    sensor_id: str
    timestamp: str
    temperature: float    # °C
    humidity: float       # %
    pressure: float       # мм рт. ст.
    pressure_trend: float # швидкість зміни тиску, мм/год

    def validation_error(self) -> Optional[str]:
        """Повертає причину відхилення або None, якщо дані коректні."""
        if not -60.0 <= self.temperature <= 60.0:
            return "температура поза межами [-60; 60] °C"
        if not 0.0 <= self.humidity <= 100.0:
            return "вологість поза межами [0; 100] %"
        if not 600.0 <= self.pressure <= 850.0:
            return "тиск поза межами [600; 850] мм рт. ст."
        #  тиск не може змінюватися швидше ніж на 5 мм/год
        if not abs(self.pressure_trend) <= 5.0:
            return "стрибок тиску понад 5 мм/год"
        return None

    def is_valid(self) -> bool:
        return self.validation_error() is None


class TelemetryStorage:
    """Потокобезпечне сховище показників у CSV-файлі."""

    def __init__(self, filename: str = "telemetry_log_v8.csv"):
        self.filename = filename
        self.lock = threading.Lock()
        self._init_file()

    def _init_file(self) -> None:
        """Створює файл із заголовками, якщо його ще немає."""
        with self.lock:
            try:
                with open(self.filename, "x", newline="", encoding="utf-8") as f:
                    csv.writer(f).writerow([field.name for field in fields(WeatherReading)])
            except FileExistsError:
                pass

    def save_reading(self, reading: WeatherReading) -> bool:
        """Записує лише валідні показники."""
        if not reading.is_valid():
            return False
        with self.lock:
            with open(self.filename, "a", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(astuple(reading))
        return True

    def get_latest_readings(self, count: int = 5) -> List[WeatherReading]:
        """Повертає останні count записів."""
        with self.lock:
            with open(self.filename, "r", newline="", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))[-count:]
        return [
            WeatherReading(
                row["sensor_id"], row["timestamp"], float(row["temperature"]),
                float(row["humidity"]), float(row["pressure"]),
                float(row["pressure_trend"]),
            )
            for row in rows
        ]
