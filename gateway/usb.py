"""USB framing and a reconnecting serial bridge for the ESP32-S3."""
import logging
from threading import Event

import serial

BAUD = 115200
MAX_FRAME = 2200
log = logging.getLogger(__name__)


class Frames:
    def __init__(self):
        self.line = bytearray()
        self.discard = False

    def feed(self, chunk):
        for byte in chunk:
            if byte == 10:
                frame = None if self.discard else bytes(self.line).removesuffix(b"\r")
                self.line.clear()
                self.discard = False
                if frame is not None:
                    yield frame
            elif not self.discard:
                if len(self.line) == MAX_FRAME:
                    self.line.clear()
                    self.discard = True
                else:
                    self.line.append(byte)


def telemetry_frame(line):
    fields = line.split(b" ", 3)
    if len(fields) != 4 or fields[0] != b"T1":
        return None
    try:
        device = fields[1].decode("ascii")
        mac = fields[2].decode("ascii")
    except UnicodeDecodeError:
        return None
    return device, mac, fields[3]


def response_frame(signature, body):
    return b"R1 " + signature.encode("ascii") + b" " + body + b"\n"


class UsbLink:
    def __init__(self, port, ingest):
        self.port = port
        self.ingest = ingest
        self.stop = Event()
        self.status = "connecting"
        self.device = None

    def run(self):
        while not self.stop.is_set():
            try:
                with serial.Serial(self.port, BAUD, timeout=0.25, write_timeout=1) as connection:
                    self.device = None
                    self.status = "connected"
                    frames = Frames()
                    while not self.stop.is_set():
                        chunk = connection.read(min(max(connection.in_waiting, 1), 512))
                        for line in frames.feed(chunk):
                            fields = telemetry_frame(line)
                            if fields is None:
                                continue
                            result = self.ingest(*fields)
                            if result.status_code == 200:
                                self.device = fields[0]
                                connection.write(response_frame(result.headers["X-Trust-Signature"], result.body))
            except (OSError, serial.SerialException) as error:
                if self.status == "connected":
                    log.info("USB port %s disconnected (%s)", self.port, error.__class__.__name__)
                self.status = "waiting"
                self.device = None
                self.stop.wait(2)
        self.status = "stopped"
        self.device = None
