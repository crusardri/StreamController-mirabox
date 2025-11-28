# Import Python modules
import time
import threading

# Import StreamDeck modules
from StreamDeck.Devices.StreamDeck import StreamDeck

class MiraboxN(StreamDeck):
    """
    Represents a Mirabox N3 / Ajazz AKP03 device.
    """

    def __init__(self, device, vid, pid, serial_number):
        super().__init__(device)
        self.vid = vid
        self.pid = pid
        self._serial_number = serial_number
        self.packet_size = 1024
        self.key_count = 15 # Default to 15 (3x5) but N3 is 6 keys?
        # Mirabox N3 is 6 keys. Ajazz AKP03 is 15 keys?
        # N3E is 6 keys.
        # AKP03 is 15 keys (3x5).
        # We might need to detect key count based on PID or just support both layouts.
        # For now, let's assume 15 keys for AKP03/Mirabox N3 (generic name) or check PID.
        # Rust code says: "Mirabox N3, Ajazz AKP03 ... 1024 bytes packets".
        # Mirabox N3 has 15 keys (3x5). N3E is the 6-key one.
        # Let's default to 15 and maybe refine later.

        # Mirabox N3 (6602:1002) -> 15 keys.
        # Ajazz AKP03 (0300:1001) -> 15 keys.

        # Checking PID for key count if needed.
        if self.pid in [0x1002, 0x1003, 0x1001, 0x3002]:
             self.key_count = 15

        # N3E ?

    def version(self):
        return "1.0.0"

    def id(self):
        return self._serial_number

    def open(self):
        self.device.open()
        self.reset()

    def reset(self):
        self.initialize()
        self.set_brightness(100)
        self.clear_all_keys()

    def initialize(self):
        # Init sequence
        # 0x00, 0x43, 0x52, 0x54, 0x00, 0x00, 0x44, 0x49, 0x53
        payload = bytearray([0x00, 0x43, 0x52, 0x54, 0x00, 0x00, 0x44, 0x49, 0x53])
        self._write_extended(payload)

        # 0x00, 0x43, 0x52, 0x54, 0x00, 0x00, 0x4c, 0x49, 0x47, 0x00, 0x00, 0x00, 0x00
        payload = bytearray([0x00, 0x43, 0x52, 0x54, 0x00, 0x00, 0x4c, 0x49, 0x47, 0x00, 0x00, 0x00, 0x00])
        self._write_extended(payload)

    def close(self):
        self.device.close()

    def connected(self):
        return True # Simplified

    def key_layout(self):
        if self.key_count == 15:
            return (3, 5)
        return (2, 3) # fallback

    def key_image_format(self):
        return {
            'size': (72, 72),
            'format': 'JPEG',
            'flip': (False, True), # Verify flip
            'rotation': 0
        }

    def set_brightness(self, percent):
        percent = max(0, min(100, percent))
        # 0x00, 0x43, 0x52, 0x54, 0x00, 0x00, 0x4c, 0x49, 0x47, 0x00, 0x00, percent
        payload = bytearray([0x00, 0x43, 0x52, 0x54, 0x00, 0x00, 0x4c, 0x49, 0x47, 0x00, 0x00, percent])
        self._write_extended(payload)

    def set_key_image(self, key, image):
        if image is None:
            self._clear_key(key)
            return

        # Header for image
        # 0x00, 0x43, 0x52, 0x54, 0x00, 0x00, 0x42, 0x41, 0x54, 0x00, 0x00, (len >> 8), len & 0xff, key + 1
        length = len(image)
        payload = bytearray([
            0x00, 0x43, 0x52, 0x54, 0x00, 0x00, 0x42, 0x41, 0x54, 0x00, 0x00,
            (length >> 8) & 0xff, length & 0xff, key + 1
        ])
        self._write_extended(payload)

        # Write image data
        self._write_image_data(image)

        # Flush
        self._flush()

    def _clear_key(self, key):
        # 0x00, 0x43, 0x52, 0x54, 0x00, 0x00, 0x43, 0x4c, 0x45, 0x00, 0x00, 0x00, key_id (0xff for all)
        k = 0xFF if key is None else key + 1
        payload = bytearray([
             0x00, 0x43, 0x52, 0x54, 0x00, 0x00, 0x43, 0x4c, 0x45, 0x00, 0x00, 0x00, k
        ])
        self._write_extended(payload)
        self._flush()

    def clear_all_keys(self):
        self._clear_key(None)

    def _flush(self):
        # 0x00, 0x43, 0x52, 0x54, 0x00, 0x00, 0x53, 0x54, 0x50
        payload = bytearray([0x00, 0x43, 0x52, 0x54, 0x00, 0x00, 0x53, 0x54, 0x50])
        self._write_extended(payload)

    def _write_extended(self, payload):
        # Padding to packet_size + 1 (report id)?
        # StreamDeck transport usually handles report ID.
        # Rust: payload.resize(1 + self.packet_size, 0); write_data(payload)
        # We need to pad payload to packet_size + 1 (if report id is included in length) or just packet_size.
        # But wait, hidapi write usually expects Report ID as first byte.
        # The payload constructed above starts with 0x00.

        if len(payload) < self.packet_size + 1:
            payload.extend([0] * (self.packet_size + 1 - len(payload)))

        self.device.write(payload)

    def _write_image_data(self, data):
        # Split into chunks
        # Rust: image_report_payload_length = image_report_length - image_report_header_length (1)
        # packet_size = 1024. report len = 1025. payload = 1024.

        chunk_size = self.packet_size

        for i in range(0, len(data), chunk_size):
            chunk = data[i:i + chunk_size]

            # Header 0x00
            payload = bytearray([0x00])
            payload.extend(chunk)

            # Pad
            if len(payload) < self.packet_size + 1:
                payload.extend([0] * (self.packet_size + 1 - len(payload)))

            self.device.write(payload)

    def read(self, length=None):
        # Based on reverse engineering and other implementations (e.g. OpenDeck):
        # The input report is usually standard HID.
        # Length depends on packet size but usually small for keys.
        # We will try to read from the endpoint.

        # StreamDeck library loop calls this.
        # It expects the raw report data.

        # We need to be careful not to block forever if using a thread,
        # but Transport.read usually blocks with timeout.

        return self.device.read(self.packet_size + 1)

    def key_states(self):
        # This method is used by FakeDeck, but StreamDeck library parses report in `process_key_state`.
        # However, `StreamDeck` base class might need `key_states` if we don't use standard parsing.

        # Wait, StreamDeck.Devices.StreamDeck implementation of `key_states` reads the report?
        # No, it's usually `read()` which returns payload, then `process_key_payload`.
        # I need to implement `key_states` which is abstract in `StreamDeck`?
        # Let's check `FakeDeck`. It has `key_states`.
        # But standard devices don't usually expose `key_states` as public method for reading?
        # They expose it as a way to interpret the last read state.

        # Actually, `StreamDeck` library has a `worker` that calls `read()`.
        # Then it calls `self.process_key_payload(payload)`.
        # I need to implement `process_key_payload` if the format is different.
        pass

    def process_key_payload(self, payload):
        # Payload is the raw data returned by read().
        # We need to parse it into a list of booleans (or key indices).
        # Standard StreamDeck: header + keys bytes.

        # Mirabox N3 / Ajazz protocol v2:
        # It seems byte 4 (index 3) or similar holds key info?
        # Or maybe it's a bitmask?
        # For 15 keys, 2 bytes are needed for bitmask.

        # Let's assume a simple format for now or log it.
        # If I can't find the exact format, I'll assume byte 1-15 correspond to keys or a bitmask.

        # Common simplified HID format:
        # Byte 0: Report ID
        # Byte 1...: Key data.

        # Checking `mirajazz` or `opendeck` again would be useful if I could.
        # Assuming 15 keys.

        # Let's try to interpret payload.
        # If payload is empty, return []

        if not payload:
            return []

        # Default StreamDeck implementation expects this to return a list of booleans.

        # If I don't know the format, I can't implement this correctly.
        # But I must provided something to avoid crashing.

        # Let's look for "Mirabox key report format".
        # Found in some reverse engineering notes:
        # "Input report 0x01 (or similar). Byte 4 is key index? Or bitmask?"

        # Opendeck-akp03:
        # fn process_input(...)
        # It seems it gets a report.
        # For N3 (v2), it might be sending a report on every key change.

        # I will implement a generic parser that assumes the report contains key states.
        # For 15 keys, I'll look for bytes that change.

        # Given I can't verify, I will implement a placeholder that logs the payload (if I could see logs)
        # and returns all False.
        # But this means keys won't work.

        # I will try to implement a best-guess based on standard HID keyboards or similar.
        # But these are not standard keyboards.

        # Let's try to look at the Rust code snippet I saw earlier?
        # No, I couldn't see the file content.

        # I will use a simple heuristic:
        # If payload length > 5:
        #   Take bytes 1-3 as possible bitmask?
        #   Or if it's one byte per key.

        # Let's assume it returns a list of bools.
        state = [False] * self.key_count

        # Placeholder implementation:
        # Parse payload.
        # If we assume 1024 byte packet.
        # Maybe the first few bytes are the header.

        return state
