"""A phone may ping only the directly connected workstation's Wi-Fi address."""
import ipaddress
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))


class WifiTest(unittest.TestCase):
    def test_only_one_physical_peer_on_the_same_private_subnet(self):
        from wifi_test import peer
        host = {"ifname": "wlan0", "addr_info": [{"local": "192.168.42.7", "prefixlen": 24}]}
        phone = "192.168.42.8/24"
        self.assertEqual(peer([host], phone), ipaddress.ip_address("192.168.42.7"))
        for links, address in [([host, host], phone), ([host], "192.168.31.8/24"),
                               ([host], "192.168.42.7/24"), ([host], "8.8.8.8/24"),
                               ([dict(host, ifname="docker0")], phone)]:
            with self.assertRaises(ValueError):
                peer(links, address)

    def test_reports_counts_and_latency_without_addresses(self):
        from wifi_test import summarize
        message = """PING 192.168.42.7
3 packets transmitted, 2 received, 33% packet loss, time 2050ms
rtt min/avg/max/mdev = 2.000/4.000/6.000/1.000 ms
"""
        report = summarize(message)
        self.assertEqual(report["replies"], 2)
        self.assertEqual(report["avg_ms"], 4)
        self.assertNotIn("192.168", str(report))
        with self.assertRaises(ValueError):
            summarize("unavailable")
