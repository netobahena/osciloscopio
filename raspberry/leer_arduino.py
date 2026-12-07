# Lee los bloques que manda el Arduino Mega y muestra Vmin, Vmax y Vpp.
import serial
import time

PUERTO = "/dev/ttyUSB0"
BAUDIOS = 115200
N = 400          # debe coincidir con el N del Arduino.
VREF = 5.0       # el ADC del Mega mide de 0 a 5 V


def leer_bloque(ser):
    """Regresa (dt_us, lista_de_voltajes) o (None, None) si la línea viene mal."""
    linea = ser.readline().decode("ascii", errors="ignore").strip()
    partes = linea.split(",")
    if len(partes) != N + 1:          # dt + N muestras
        return None, None
    try:
        dt_us = int(partes[0])
        voltajes = [int(x) * VREF / 1023 for x in partes[1:]]
    except ValueError:
        return None, None
    return dt_us, voltajes


def main():
    ser = serial.Serial(PUERTO, BAUDIOS, timeout=1)
    time.sleep(2)                 # el Mega se reinicia al abrir el puerto
    ser.reset_input_buffer()      # tira lo que llegó a medias
    print("Leyendo... (Ctrl+C para salir)")

    try:
        while True:
            dt_us, v = leer_bloque(ser)
            if v is None:
                continue
            vmin, vmax = min(v), max(v)
            print(f"dt={dt_us} us | Vmin={vmin:.2f} V | Vmax={vmax:.2f} V | Vpp={vmax - vmin:.2f} V")
    except KeyboardInterrupt:
        print("\nFin.")
    finally:
        ser.close()


if __name__ == "__main__":
    main()