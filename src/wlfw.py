#!/usr/bin/python3
"""The second WLFW client requested by the SM-G780G CVJ1 device tree.

Subscribe only to status indications. The kernel retains ownership of memory
allocation, calibration, board data, regulatory data and configuration.
"""
from pathlib import Path
import socket
import struct
import sys
import time

CONTROL = 0xfffffffe
SERVICE = 0x45
INSTANCE = (1 << 8) | 1  # QRTR instance 1, service version 1
LOOKUP = struct.pack("<5I", 10, SERVICE, INSTANCE, 0, 0)
HEADER = struct.Struct("<BHHH")
TLV = struct.Struct("<BH")


def subscribe():
    # QMI_WLFW_IND_REGISTER_REQ_V01, transaction 1. This local client ID
    # ("R8QD") must be distinct from the kernel client ("KNEL").
    fields = ((0x10, b"\x01"), (0x15, struct.pack("<I", 0x52385144)),
              (0x17, b"\x01"), (0x18, b"\x01"))
    payload = b"".join(TLV.pack(tag, len(value)) + value for tag, value in fields)
    return HEADER.pack(0, 1, 0x20, len(payload)) + payload


REGISTER = subscribe()


def check_response(payload):
    result = None
    while payload:
        if len(payload) < TLV.size:
            raise ValueError
        tag, size = TLV.unpack_from(payload)
        payload = payload[TLV.size:]
        if size > len(payload):
            raise ValueError
        if tag == 2:
            if size != 4 or result is not None:
                raise ValueError
            result = struct.unpack_from("<HH", payload)
        payload = payload[size:]
    if result != (0, 0):
        raise ValueError


class Listener:
    def __init__(self, node):
        self.control = node, CONTROL
        self.peer = None
        self.registered = False

    def receive(self, data, src):
        if src == self.control and len(data) == 20:
            cmd, service, instance, node, port = struct.unpack("<5I", data)
            if (service, instance) != (SERVICE, INSTANCE) or node != 7 or not 0 < port < CONTROL:
                return None
            if cmd == 4 and self.peer is None:
                self.peer = node, port
                return REGISTER, self.peer
            if cmd == 5 and self.peer == (node, port):
                self.peer = None
                self.registered = False
        elif src == self.peer and len(data) >= HEADER.size:
            kind, transaction, message, size = HEADER.unpack_from(data)
            if (kind, transaction, message) == (2, 1, 0x20):
                if size != len(data) - HEADER.size:
                    raise ValueError
                check_response(data[HEADER.size:])
                self.registered = True
        return None


def main():
    prop = Path("/sys/firmware/devicetree/base/soc/qcom,cnss-qca6490@b0000000/cnss-daemon-support")
    if (not prop.is_file() or "r8q.target=G780GXXS3CVJ1" not in Path("/proc/cmdline").read_text().split()
            or not hasattr(socket, "AF_QIPCRTR")):
        sys.exit("Unexpected platform or missing QRTR support")
    with socket.socket(socket.AF_QIPCRTR, socket.SOCK_DGRAM) as channel:
        state = Listener(channel.getsockname()[0])
        channel.sendto(LOOKUP, state.control)
        deadline = None
        while True:
            if deadline is None:
                channel.settimeout(None)
            else:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise TimeoutError
                channel.settimeout(left)
            data, src = channel.recvfrom(4096)
            before = state.registered
            response = state.receive(data, src)
            if response:
                channel.sendto(*response)
                deadline = time.monotonic() + 5
            elif state.peer is None or state.registered:
                deadline = None
            if not before and state.registered:
                print("WLAN status subscription accepted", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError):
        sys.exit("WLAN status subscription failed")
