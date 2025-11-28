
import usb.core
import usb.util
from .MiraboxN import MiraboxN

class UsbWrapper:
    def __init__(self, dev):
        self.dev = dev
        self.cfg = None
        self.intf = None
        self.ep_out = None
        self.ep_in = None
        self.connected = True

    def open(self):
        try:
            if self.dev.is_kernel_driver_active(0):
                self.dev.detach_kernel_driver(0)
        except NotImplementedError:
             pass # OS usually handles this

        try:
            self.dev.set_configuration()
            self.cfg = self.dev.get_active_configuration()
            self.intf = self.cfg[(0,0)]

            self.ep_out = usb.util.find_descriptor(
                self.intf,
                custom_match = \
                lambda e: \
                    usb.util.endpoint_direction(e.bEndpointAddress) == \
                    usb.util.ENDPOINT_OUT)

            self.ep_in = usb.util.find_descriptor(
                self.intf,
                custom_match = \
                lambda e: \
                    usb.util.endpoint_direction(e.bEndpointAddress) == \
                    usb.util.ENDPOINT_IN)
        except Exception as e:
            print(f"Error opening device: {e}")
            self.connected = False
            raise

    def close(self):
        try:
            usb.util.dispose_resources(self.dev)
        except:
            pass
        self.connected = False

    def write(self, data):
        if self.ep_out:
            return self.ep_out.write(data)
        return 0

    def read(self, length, timeout=None):
        if self.ep_in:
            try:
                return self.ep_in.read(length, timeout)
            except usb.core.USBError as e:
                if e.errno == 110: # Timeout
                    return []
                raise
        return []

    def get_serial_number(self):
            try:
                return usb.util.get_string(self.dev, self.dev.iSerialNumber)
            except:
                return "UNKNOWN"

class MiraboxDeviceManager:
    SUPPORTED_VIDS = [0x6602, 0x6603, 0x0300]
    SUPPORTED_PIDS = [0x1001, 0x1002, 0x1003, 0x3002]

    @staticmethod
    def enumerate():
        decks = []
        devices = usb.core.find(find_all=True)

        for device in devices:
            if device.idVendor in MiraboxDeviceManager.SUPPORTED_VIDS and device.idProduct in MiraboxDeviceManager.SUPPORTED_PIDS:
                try:
                    wrapper = UsbWrapper(device)
                    # We need serial before creating MiraboxN?
                    # MiraboxN constructor takes serial.
                    # But wrapper.get_serial_number() requires device to be open?
                    # Usually iSerialNumber is available without opening if we have permissions.
                    # But usb.util.get_string might need open.

                    # We can try to get it from device object if already parsed.
                    serial = None
                    try:
                         # This might fail if permissions are issue and we haven't opened it.
                         # But standard DeviceManager.enumerate also scans.
                         serial = usb.util.get_string(device, device.iSerialNumber)
                    except:
                        pass

                    if not serial:
                        serial = "UNKNOWN_SERIAL"

                    deck = MiraboxN(wrapper, device.idVendor, device.idProduct, serial)
                    decks.append(deck)
                except Exception as e:
                    print(f"Failed to add Mirabox device: {e}")
                    continue

        return decks
