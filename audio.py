"""Ses çıkış cihazları: listele, varsayılanı değiştir (çalan akışlar da taşınır).

Bir ses kartının yalnızca etkin profilindeki çıkışlar sink olarak görünür; örn.
dahili kart "Analog" profilindeyken HDMI/DisplayPort monitör listede yoktur. Bu
yüzden kartların bağlı ama etkin olmayan çıkış portları da "port:" girdisi olarak
listelenir; seçilince kart o porta uygun profile geçirilir.
"""
import json
import os
import subprocess
import time

ENV = {**os.environ, "LC_ALL": "C"}
PORT_PREFIX = "port:"


def _pactl(*args, timeout=3):
    try:
        return subprocess.run(["pactl", *args], capture_output=True, text=True,
                              timeout=timeout, env=ENV).stdout
    except Exception:
        return ""


def _json(*args):
    try:
        return json.loads(_pactl("-f", "json", *args) or "[]")
    except ValueError:
        return []


def _kind(sink):
    name = sink.get("name", "").lower()
    props = sink.get("properties", {})
    form = str(props.get("device.form_factor", "")).lower()
    if "bluez" in name or props.get("device.bus") == "bluetooth":
        return "bluetooth"
    if "hdmi" in name or "displayport" in name:
        return "display"
    if form in ("headphone", "headset", "hands-free", "handset"):
        return "headphones"
    if "headphone" in str(sink.get("active_port", "")).lower():
        return "headphones"
    return "speaker"


def _port_kind(port):
    t = str(port.get("properties", {}).get("port.type", "")).lower()
    if t in ("hdmi", "displayport", "spdif") or "hdmi" in t:
        return "display"
    if t in ("headphones", "headset"):
        return "headphones"
    return "speaker"


def _port_label(port):
    """Monitör adı (EDID) varsa onu, yoksa portun açıklamasını kullanır."""
    props = port.get("properties", {})
    return str(props.get("device.product.name") or port.get("description") or "").strip()


def _usable(port):
    return port.get("availability") != "not available"


def _input_part(profile):
    return profile.split("+", 1)[1] if "+" in profile else ""


def _best_profile(card, port):
    """Bu portu açan, mevcut girişi (mikrofon) koruyan, en yüksek öncelikli profil."""
    profiles = card.get("profiles", {})
    keep_input = _input_part(card.get("active_profile", ""))
    best, best_key = None, None
    for name in port.get("profiles", []):
        p = profiles.get(name) or {}
        if not name.startswith("output:") or not p.get("available") or not p.get("sinks"):
            continue
        key = (_input_part(name) == keep_input, p.get("priority", 0))
        if best_key is None or key > best_key:
            best, best_key = name, key
    return best


def _card_ports(cards, sinks):
    """Kartların, şu an hiçbir sink'te bulunmayan ama kullanılabilir çıkış portları."""
    covered = set()
    for s in sinks:
        card = s.get("properties", {}).get("device.name", "")
        for p in s.get("ports", []):
            covered.add((card, p.get("name")))
    out = []
    for card in cards:
        cname = card.get("name", "")
        if not cname.startswith("alsa_card."):
            continue
        for pname, port in card.get("ports", {}).items():
            if (cname, pname) in covered or not _usable(port):
                continue
            # Giriş portları salt "input:…" profillerinde de yer alır; onları atla
            if any(pr.startswith("input:") for pr in port.get("profiles", [])):
                continue
            prof = _best_profile(card, port)
            if not prof:
                continue
            out.append({
                "name": f"{PORT_PREFIX}{cname}:{pname}",
                "desc": _port_label(port),
                "kind": _port_kind(port),
                "card": cname,
                "port": pname,
                "profile": prof,
            })
    return out


def _sink_desc(sink, cards_by_name):
    """ALSA sink'lerinde kart adı yerine etkin portun adını gösterir (Hoparlörler, Y27-30…)."""
    desc = sink.get("description", sink.get("name", ""))
    card = cards_by_name.get(sink.get("properties", {}).get("device.name", ""))
    if card and sink.get("active_port"):
        port = card.get("ports", {}).get(sink["active_port"])
        if port and _port_label(port):
            return _port_label(port)
    return desc


def snapshot():
    sinks = _json("list", "sinks")
    cards = _json("list", "cards")
    by_name = {c.get("name", ""): c for c in cards}
    return {
        "default": _pactl("get-default-sink").strip(),
        "sinks": [{"name": s["name"], "desc": _sink_desc(s, by_name), "kind": _kind(s)}
                  for s in sinks] + _card_ports(cards, sinks),
    }


def _sink_for_port(card, port):
    for s in _json("list", "sinks"):
        if s.get("properties", {}).get("device.name") == card and \
                any(p.get("name") == port for p in s.get("ports", [])):
            return s["name"]
    return ""


def set_default(name, known):
    """Yalnızca listedeki bir cihaza geçilir; çalan akışlar da yeni cihaza taşınır."""
    entry = next((s for s in known if s.get("name") == name), None)
    if not entry:
        return
    if name.startswith(PORT_PREFIX):
        _pactl("set-card-profile", entry["card"], entry["profile"])
        name = ""
        for _ in range(20):          # yeni sink'in oluşmasını bekle (~2 sn)
            name = _sink_for_port(entry["card"], entry["port"])
            if name:
                break
            time.sleep(0.1)
        if not name:
            return
        _pactl("set-sink-port", name, entry["port"])
    _pactl("set-default-sink", name)
    for line in _pactl("list", "short", "sink-inputs").splitlines():
        parts = line.split("\t")
        if parts and parts[0].isdigit():
            _pactl("move-sink-input", parts[0], name)
