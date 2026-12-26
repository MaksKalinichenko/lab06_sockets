import argparse
import json
import random
import socket
import time
from datetime import datetime


TIMEOUT = 3.0  


def generate_reading(sensor_id: str, base_temp: float, pressure: float, trend: float) -> dict:
    """Формує показники; тиск і тенденцію передає цикл відправки."""
    return {
        "sensor_id": sensor_id,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "temperature": round(base_temp + random.uniform(-2.0, 2.0), 2),
        "humidity": round(random.uniform(50.0, 90.0), 1),
        "pressure": round(pressure, 2),
        "pressure_trend": round(trend, 2),
    }


def make_payload(data: dict, fault: str) -> str:
    """Формує пакет; fault дозволяє навмисно зіпсувати його для тестів."""
    if fault == "temp":
        data["temperature"] = 120.0
    elif fault == "trend":
        data["pressure_trend"] = 12.0
    text = json.dumps(data)
    if fault == "json":
        text = text[:-10]  
    return text + "\n"     


def run_sensor(args: argparse.Namespace) -> None:
    print(f"[*] Сенсор {args.id} запущено. Сервер: {args.host}:{args.port}")
    pressure = args.base_pressure + random.uniform(-2.0, 2.0)
    try:
        while True:  
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                    sock.settimeout(TIMEOUT)  
                    sock.connect((args.host, args.port))
                    print("[+] Підключено до центрального вузла.")
                    while True:
                        trend = random.uniform(-1.5, 1.5)          
                        pressure += trend * args.interval / 3600    
                        data = generate_reading(args.id, args.base_temp, pressure, trend)
                        payload = make_payload(data, args.fault)
                        sock.sendall(payload.encode("utf-8"))
                        print(f"[{args.id}] Надіслано: {payload.strip()}")
                        time.sleep(args.interval)
            except socket.timeout:
                print(f"[-] Таймаут {TIMEOUT:.0f} с. Повторна спроба через 3 секунди...")
                time.sleep(3)
            except OSError:
                print("[-] Сервер недоступний. Повторна спроба через 3 секунди...")
                time.sleep(3)
    except KeyboardInterrupt:
        print(f"\n[!] Сенсор {args.id} зупинено.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Погодний сенсор (варіант 8)")
    parser.add_argument("--id", default="Sensor-Alfa", help="ID сенсора")
    parser.add_argument("--host", default="127.0.0.1", help="адреса сервера")
    parser.add_argument("--port", type=int, default=9008, help="порт сервера")
    parser.add_argument("--interval", type=float, default=2.5, help="пауза між пакетами, с")
    parser.add_argument("--base-temp", type=float, default=0.0, help="середня температура, °C")
    parser.add_argument("--base-pressure", type=float, default=750.0, help="середній тиск, мм рт. ст.")
    parser.add_argument("--fault", choices=["none", "temp", "trend", "json"],
                        default="none", help="тип навмисної помилки")
    run_sensor(parser.parse_args())
