import firebase_admin
from firebase_admin import credentials, firestore
import serial
import serial.tools.list_ports
import sys


def init_firebase():
    cred = credentials.Certificate(
        "loradashboard-1b634-firebase-adminsdk-fbsvc-ffba709644.json"
    )
    firebase_admin.initialize_app(cred)
    return firestore.client()


def update_sensors(db, ph_value, temperature_value):
    sensors_ref = db.collection("sensores")
    reading = {
        "valor_ph": ph_value,
        "valor_temperatura": temperature_value,
        "timestamp": firestore.SERVER_TIMESTAMP,
    }

    # Adiciona uma nova leitura ao histórico (documento com ID automático)
    sensors_ref.document("sensorPH").collection("leituras").add({
        "valor": ph_value,
        "timestamp": firestore.SERVER_TIMESTAMP,
    })

    sensors_ref.document("sensorTemperatura").collection("leituras").add({
        "valor": temperature_value,
        "timestamp": firestore.SERVER_TIMESTAMP,
    })

    # Atualiza também o documento principal com a última leitura
    sensors_ref.document("sensorPH").set({
        "valor": ph_value,
        "timestamp": firestore.SERVER_TIMESTAMP,
    })

    sensors_ref.document("sensorTemperatura").set({
        "valor": temperature_value,
        "timestamp": firestore.SERVER_TIMESTAMP,
    })

    print(f"[Firebase] pH: {ph_value}, Temperatura: {temperature_value}")


def find_pico_port():
    """Tenta encontrar a porta serial do Pico automaticamente."""
    ports = serial.tools.list_ports.comports()
    for port in ports:
        if "usbmodem" in port.device.lower() or "acm" in port.device.lower() or "com" in port.device.lower():
            return port.device
    return None


def parse_sensor_line(line):
    """Parseia linha no formato SENSOR_DATA:PH=6.73,TEMP=25.4"""
    if not line.startswith("SENSOR_DATA:"):
        return None
    data = line[len("SENSOR_DATA:"):]
    parts = dict(p.split("=") for p in data.split(","))
    return float(parts["PH"]), float(parts["TEMP"])


def main():
    # Porta serial — passe como argumento ou detecta automaticamente
    if len(sys.argv) > 1:
        port = sys.argv[1]
    else:
        port = find_pico_port()
        if port is None:
            print("Erro: Nenhuma porta serial encontrada. Passe a porta como argumento.")
            print("Uso: python firebase_updater.py COM3")
            sys.exit(1)

    print(f"[Serial] Conectando em {port}...")
    db = init_firebase()
    print("[Firebase] Inicializado com sucesso!")

    ser = serial.Serial(port, 115200, timeout=1)
    print(f"[Serial] Escutando {port} — aguardando dados do receptor LoRa...\n")

    try:
        while True:
            raw = ser.readline()
            if not raw:
                continue

            line = raw.decode("utf-8", errors="ignore").strip()
            if not line:
                continue

            # Mostra tudo que chega da serial
            print(f"[RX] {line}")

            result = parse_sensor_line(line)
            if result:
                ph, temp = result
                update_sensors(db, ph, temp)
    except KeyboardInterrupt:
        print("\nEncerrado pelo usuario.")
    finally:
        ser.close()


if __name__ == "__main__":
    main()
