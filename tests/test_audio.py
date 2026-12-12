import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import audio  # noqa: E402

CARD = "alsa_card.pci-0000_00_1f.3"
PROFILES = {
    "off": {"sinks": 0, "sources": 0, "priority": 0, "available": True},
    "output:analog-stereo+input:analog-stereo": {"sinks": 1, "sources": 1, "priority": 6565, "available": True},
    "output:analog-stereo": {"sinks": 1, "sources": 0, "priority": 6500, "available": True},
    "output:hdmi-stereo+input:analog-stereo": {"sinks": 1, "sources": 1, "priority": 5965, "available": True},
    "output:hdmi-stereo": {"sinks": 1, "sources": 0, "priority": 5900, "available": True},
    "output:hdmi-surround+input:analog-stereo": {"sinks": 1, "sources": 1, "priority": 865, "available": True},
    "output:hdmi-stereo-extra1": {"sinks": 1, "sources": 0, "priority": 5700, "available": False},
    "input:analog-stereo": {"sinks": 0, "sources": 1, "priority": 65, "available": True},
}


def card(active="output:analog-stereo+input:analog-stereo", hdmi_avail="available"):
    return {
        "name": CARD,
        "active_profile": active,
        "profiles": PROFILES,
        "ports": {
            "analog-input-internal-mic": {
                "description": "Dahili Mikrofon", "availability": "availability unknown",
                "properties": {"port.type": "mic"},
                "profiles": ["input:analog-stereo", "output:analog-stereo+input:analog-stereo"]},
            "analog-output-speaker": {
                "description": "Hoparlörler", "availability": "availability unknown",
                "properties": {"port.type": "speaker"},
                "profiles": ["output:analog-stereo", "output:analog-stereo+input:analog-stereo"]},
            "hdmi-output-0": {
                "description": "HDMI / DisplayPort", "availability": hdmi_avail,
                "properties": {"port.type": "hdmi", "device.product.name": "Y27-30"},
                "profiles": ["output:hdmi-stereo", "output:hdmi-stereo+input:analog-stereo",
                             "output:hdmi-surround+input:analog-stereo"]},
            "hdmi-output-1": {
                "description": "HDMI / DisplayPort 2", "availability": "not available",
                "properties": {"port.type": "hdmi"},
                "profiles": ["output:hdmi-stereo-extra1"]},
        },
    }


ANALOG_SINK = {
    "name": "alsa_output.pci-0000_00_1f.3.analog-stereo",
    "description": "Yerleşik Ses Analog Stereo",
    "active_port": "analog-output-speaker",
    "properties": {"device.name": CARD},
    "ports": [{"name": "analog-output-speaker"}, {"name": "analog-output-headphones"}],
}
HDMI_SINK = {
    "name": "alsa_output.pci-0000_00_1f.3.hdmi-stereo",
    "description": "Yerleşik Ses Sayısal Stereo (HDMI)",
    "active_port": "hdmi-output-0",
    "properties": {"device.name": CARD},
    "ports": [{"name": "hdmi-output-0"}],
}


def fake_pactl(sinks, cards, calls):
    def run(*args, timeout=3):
        calls.append(args)
        if args[:3] == ("-f", "json", "list"):
            return json.dumps(sinks() if args[3] == "sinks" else cards)
        if args == ("get-default-sink",):
            return sinks()[0]["name"] + "\n"
        if args == ("list", "short", "sink-inputs"):
            return "154\t52\tPipeWire\n"
        return ""
    return run


class SnapshotTest(unittest.TestCase):
    def test_lists_monitor_from_inactive_profile(self):
        calls = []
        with mock.patch.object(audio, "_pactl", fake_pactl(lambda: [ANALOG_SINK], [card()], calls)):
            snap = audio.snapshot()
        names = [s["name"] for s in snap["sinks"]]
        self.assertEqual(names, [ANALOG_SINK["name"], f"port:{CARD}:hdmi-output-0"])
        self.assertEqual(snap["sinks"][0]["desc"], "Hoparlörler")
        mon = snap["sinks"][1]
        self.assertEqual(mon["desc"], "Y27-30")
        self.assertEqual(mon["kind"], "display")
        # Mikrofonu koruyan stereo profil seçilir (surround değil)
        self.assertEqual(mon["profile"], "output:hdmi-stereo+input:analog-stereo")

    def test_unplugged_monitor_hidden(self):
        with mock.patch.object(audio, "_pactl",
                               fake_pactl(lambda: [ANALOG_SINK], [card(hdmi_avail="not available")], [])):
            snap = audio.snapshot()
        self.assertEqual([s["name"] for s in snap["sinks"]], [ANALOG_SINK["name"]])

    def test_speakers_listed_when_on_hdmi(self):
        c = card(active="output:hdmi-stereo+input:analog-stereo")
        with mock.patch.object(audio, "_pactl", fake_pactl(lambda: [HDMI_SINK], [c], [])):
            snap = audio.snapshot()
        self.assertEqual(snap["sinks"][0]["desc"], "Y27-30")
        self.assertEqual(snap["sinks"][1]["name"], f"port:{CARD}:analog-output-speaker")
        self.assertEqual(snap["sinks"][1]["profile"], "output:analog-stereo+input:analog-stereo")


class SetDefaultTest(unittest.TestCase):
    def test_port_entry_switches_profile_then_sink(self):
        state = {"sinks": [ANALOG_SINK]}
        calls = []
        base = fake_pactl(lambda: state["sinks"], [card()], calls)

        def run(*args, timeout=3):
            if args[0] == "set-card-profile":
                state["sinks"] = [HDMI_SINK]
            return base(*args, timeout=timeout)

        with mock.patch.object(audio, "_pactl", run):
            known = audio.snapshot()["sinks"]
            audio.set_default(f"port:{CARD}:hdmi-output-0", known)
        self.assertIn(("set-card-profile", CARD, "output:hdmi-stereo+input:analog-stereo"), calls)
        self.assertIn(("set-default-sink", HDMI_SINK["name"]), calls)
        self.assertIn(("move-sink-input", "154", HDMI_SINK["name"]), calls)

    def test_unknown_name_ignored(self):
        calls = []
        with mock.patch.object(audio, "_pactl", fake_pactl(lambda: [ANALOG_SINK], [card()], calls)):
            audio.set_default("port:evil:x", [])
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
