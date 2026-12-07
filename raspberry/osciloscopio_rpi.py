# Osciloscopio - programa principal de la Raspberry Pi
# Hilo lector (Arduino por serial) + hilo servidor (TCP a la laptop) + PWM de prueba
import json
import socket
import threading
import time

import serial
import serial.tools.list_ports
from gpiozero import PWMOutputDevice

# ---------------- Configuración ----------------
N = 400              # muestras por bloque (igual que en el Arduino)
BAUDIOS = 115200
VREF = 5.0           # el ADC del Mega mide de 0 a 5 V
PUERTO_TCP = 5000    # puerto al que se conecta la laptop
PIN_PWM = 18         # GPIO18 = pin físico 12
FREC_PWM = 50        # Hz de la señal de prueba

# ---------------- Datos compartidos entre hilos ----------------
candado = threading.Lock()
nuevo_dato = threading.Condition(candado)
ultimo = None        # último bloque procesado
secuencia = 0        # aumenta cada vez que llega un bloque nuevo


def buscar_arduino():
    for p in serial.tools.list_ports.comports():
        if "ttyACM" in p.device or "ttyUSB" in p.device:
            return p.device
    raise SystemExit("No se encontró el Arduino. Revisa el cable USB.")


def leer_bloque(ser):
    linea = ser.readline().decode("ascii", errors="ignore").strip()
    partes = linea.split(",")
    if len(partes) != N + 1:
        return None, None
    try:
        dt_us = int(partes[0])
        voltajes = [int(x) * VREF / 1023 for x in partes[1:]]
    except ValueError:
        return None, None
    return dt_us, voltajes


def calcular(v, dt_us):
    """Regresa (Vpp, frecuencia). La frecuencia se saca contando cruces por el nivel medio."""
    vmin, vmax = min(v), max(v)
    vpp = vmax - vmin
    if vpp < 0.1:                      # señal plana: no hay frecuencia que medir
        return vpp, 0.0
    medio = (vmax + vmin) / 2
    cruces = [i for i in range(1, len(v)) if v[i - 1] < medio <= v[i]]
    if len(cruces) < 2:
        return vpp, 0.0
    periodo_s = (cruces[-1] - cruces[0]) / (len(cruces) - 1) * dt_us / 1e6
    return vpp, 1 / periodo_s


# ---------------- Hilo 1: lector del Arduino ----------------
def hilo_lector():
    global ultimo, secuencia
    puerto = buscar_arduino()
    print(f"[lector] Arduino en {puerto}")
    ser = serial.Serial(puerto, BAUDIOS, timeout=1)
    time.sleep(2)
    ser.reset_input_buffer()
    while True:
        dt_us, v = leer_bloque(ser)
        if v is None:
            continue
        vpp, freq = calcular(v, dt_us)
        with nuevo_dato:
            ultimo = {
                "dt_us": dt_us,
                "v": [round(x, 3) for x in v],
                "vpp": round(vpp, 3),
                "freq": round(freq, 2),
            }
            secuencia += 1
            nuevo_dato.notify_all()    # avisa a los clientes que hay dato nuevo


# ---------------- Hilo 2: servidor TCP ----------------
def atender_cliente(conn, addr):
    print(f"[servidor] Laptop conectada desde {addr[0]}")
    visto = -1
    try:
        while True:
            with nuevo_dato:
                nuevo_dato.wait_for(lambda: secuencia != visto)
                visto = secuencia
                mensaje = json.dumps(ultimo) + "\n"
            conn.sendall(mensaje.encode())
    except (BrokenPipeError, ConnectionResetError):
        pass
    finally:
        conn.close()
        print(f"[servidor] Laptop {addr[0]} desconectada")


def hilo_servidor():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", PUERTO_TCP))
    srv.listen()
    print(f"[servidor] Esperando la laptop en el puerto {PUERTO_TCP}")
    while True:
        conn, addr = srv.accept()
        threading.Thread(target=atender_cliente, args=(conn, addr), daemon=True).start()


# ---------------- Programa principal ----------------
def main():
    pwm = PWMOutputDevice(PIN_PWM, frequency=FREC_PWM, initial_value=0.5)
    print(f"[pwm] Señal de prueba de {FREC_PWM} Hz en GPIO{PIN_PWM}")

    threading.Thread(target=hilo_lector, daemon=True).start()
    threading.Thread(target=hilo_servidor, daemon=True).start()

    try:
        while True:                    # cada segundo muestra el estado
            time.sleep(1)
            with candado:
                if ultimo:
                    print(f"Vpp={ultimo['vpp']:.2f} V | f={ultimo['freq']:.1f} Hz")
    except KeyboardInterrupt:
        print("\nCerrando...")
    finally:
        pwm.close()


if __name__ == "__main__":
    main()