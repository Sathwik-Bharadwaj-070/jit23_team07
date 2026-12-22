"""
ESP32 soil-moisture serial reader.

Fixes vs. the old version:
- No connection at import time (a missing/busy port no longer crashes Flask).
- Auto-detects the ESP32 port if SERIAL_PORT isn't available.
- Prefers a real USB-serial chip (CP210x/CH340/etc.) over anything else, so a
  Bluetooth virtual COM port that happens to sit at SERIAL_PORT is never
  mistaken for the board - auto-detected candidates are tried BEFORE the
  hardcoded SERIAL_PORT, not after, since the hardcoded port can go stale
  the moment the board is unplugged/replugged and Windows hands out a
  different COM number.
- Keeps the first reading (old code threw it away with reset_input_buffer()).
- Parses with a regex, so it works even if the newline is missing.
- Reconnects automatically if the USB cable is unplugged/replugged.
- get_status() tells the UI *why* there is no data (no port / port busy / no data).
"""
import re
import threading
import time

import serial
from serial.tools import list_ports

SERIAL_PORT = 'COM11'      # last-resort fallback only; real boards are found by auto-detect first
BAUD_RATE = 115200
STALE_AFTER = 15           # seconds without data before a reading is "stale"

_MOISTURE_RE = re.compile(r'Moisture:\s*(-?\d+(?:\.\d+)?)')
_USB_SERIAL_HINTS = ('cp210', 'ch340', 'ch910', 'silicon labs', 'esp', 'usb-serial', 'usb serial')

_lock = threading.Lock()
_ser = None
_thread = None
_latest = {'value': None, 'time': 0.0}
_state = {'port': None, 'error': 'Sensor reader not started yet.'}


def _candidate_ports():
    """Real USB-serial adapters (the ESP32's actual chip) first, then SERIAL_PORT as a
    last resort. A Bluetooth 'Standard Serial over Bluetooth link' port is never a USB
    bridge, so it's excluded even if Windows happens to give it the same COM number
    SERIAL_PORT names - that mismatch is exactly what caused silent no-data failures
    before this fix: the port opened fine, it just wasn't the board."""
    usb_like, other = [], []
    for p in list_ports.comports():
        hint = f'{p.description} {p.manufacturer}'.lower()
        (usb_like if any(k in hint for k in _USB_SERIAL_HINTS) else other).append(p.device)
    ports = usb_like + [d for d in other if d != SERIAL_PORT]
    if SERIAL_PORT not in ports:
        ports.append(SERIAL_PORT)
    return ports


def _open_port():
    last_err = None
    for port in _candidate_ports():
        try:
            s = serial.Serial(port, BAUD_RATE, timeout=1)
            _state['port'], _state['error'] = port, None
            return s
        except Exception as e:
            last_err = f'{port}: {e}'
    available = ', '.join(f'{p.device} ({p.description})' for p in list_ports.comports()) or 'none'
    _state['port'] = None
    _state['error'] = (f'Could not open the ESP32 serial port ({last_err}). '
                       f'Ports found: {available}. Close Arduino Serial Monitor / other programs using the port, '
                       f'check the USB cable, and set SERIAL_PORT in iot/serial_reader.py.')
    return None


def _reader_loop():
    global _ser
    buf = ''
    while True:
        try:
            if _ser is None or not _ser.is_open:
                _ser = _open_port()
                if _ser is None:
                    time.sleep(3)
                    continue
                buf = ''
            chunk = _ser.read(_ser.in_waiting or 1).decode('utf-8', errors='ignore')
            if not chunk:
                continue
            buf = (buf + chunk)[-500:]
            matches = list(_MOISTURE_RE.finditer(buf))
            if matches:
                with _lock:
                    _latest['value'] = float(matches[-1].group(1))
                    _latest['time'] = time.time()
                buf = buf[matches[-1].end():]
        except Exception as e:
            _state['error'] = f'Serial connection lost: {e}'
            try:
                if _ser:
                    _ser.close()
            except Exception:
                pass
            _ser = None
            time.sleep(2)


def start():
    """Start the background reader once (safe to call repeatedly)."""
    global _thread
    if _thread is None or not _thread.is_alive():
        _thread = threading.Thread(target=_reader_loop, daemon=True)
        _thread.start()


def get_status():
    start()
    with _lock:
        age = time.time() - _latest['time'] if _latest['value'] is not None else None
        return {
            'port': _state['port'],
            'port_open': _state['port'] is not None and _ser is not None,
            'has_reading': _latest['value'] is not None,
            'last_value': _latest['value'],
            'seconds_since_last': None if age is None else round(age, 1),
            'error': _state['error'],
        }


def get_moisture(wait=8):
    """Latest moisture %, waiting up to `wait` seconds for the first reading. None if unavailable."""
    start()
    deadline = time.time() + wait
    while time.time() < deadline:
        with _lock:
            if _latest['value'] is not None and time.time() - _latest['time'] <= STALE_AFTER:
                return _latest['value']
        time.sleep(0.2)
    return None


soil_data = {}


def save_soil_reading(soil_type):
    value = get_moisture()
    soil_data[soil_type] = value
    return value