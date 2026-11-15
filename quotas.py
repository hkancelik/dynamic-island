"""Yapay zekâ kullanım hakları: Claude Code (OAuth / yerel) ve Antigravity (yerel konuşma kayıtları).

Claude Code:
  ~/.claude/.credentials.json içindeki claudeAiOauth belirteciyle
  https://api.anthropic.com/api/oauth/usage adresinden 5 saatlik oturum ve 7 günlük
  haftalık kullanım yüzdeleri ile sıfırlanma zamanlarını okur.

Antigravity:
  ~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl kayıtlarından
  son 5 saatlik ve 7 günlük istek/adım sayılarını ve seçili modeli hesaplar.
"""
import json
import os
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime

REFRESH = 5 * 60
CLAUDE_CREDS = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR", os.path.expanduser("~/.claude")),
                            ".credentials.json")
CLAUDE_USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
AGY_BRAIN = os.path.expanduser("~/.gemini/antigravity/brain")
AGY_OVERRIDE = os.path.expanduser("~/.cache/dynamic-island/antigravity-quota.json")
_CACHE = os.path.expanduser("~/.cache/dynamic-island/quotas.json")

DEFAULT_AGY_5H = 50
DEFAULT_AGY_7D = 500


def _iso_ms(s):
    if not s or not isinstance(s, str):
        return 0
    try:
        return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return 0


def _plan_label(sub_type, tier=""):
    s = str(sub_type or "").lower()
    t = str(tier or "").lower()
    if "max" in s or "max" in t:
        return "Max · 20x" if "20x" in t else ("Max · 5x" if "5x" in t else "Max")
    if "pro" in s:
        return "Pro"
    if "team" in s:
        return "Team"
    return "Claude"


def parse_claude_oauth(d, sub_type="pro", tier=""):
    """Anthropic /api/oauth/usage yanıtını arayüz sözlüğüne çevirir (ağsız, test edilebilir)."""
    fh = d.get("five_hour") or {}
    sd = d.get("seven_day") or {}
    sonnet = d.get("seven_day_sonnet") or {}
    opus = d.get("seven_day_opus") or {}
    s_pct = round(float(fh.get("utilization") or 0))
    w_pct = round(float(sd.get("utilization") or 0))
    return {
        "ok": True,
        "plan": _plan_label(sub_type, tier),
        "sessionPct": max(0, min(100, s_pct)),
        "sessionReset": _iso_ms(fh.get("resets_at")),
        "weeklyPct": max(0, min(100, w_pct)),
        "weeklyReset": _iso_ms(sd.get("resets_at")),
        "sonnetPct": round(float(sonnet["utilization"])) if sonnet.get("utilization") is not None else -1,
        "opusPct": round(float(opus["utilization"])) if opus.get("utilization") is not None else -1,
    }


def _refresh_claude_token():
    """Belirteç süresi dolduğunda Claude CLI yardımıyla yeniler."""
    try:
        subprocess.run(["claude", "auth", "status"], capture_output=True, timeout=6)
        return True
    except Exception:
        return False


def fetch_claude(retry=True):
    """Claude Code OAuth kullanım bilgisini getirir."""
    try:
        with open(CLAUDE_CREDS, encoding="utf-8") as f:
            oauth = (json.load(f).get("claudeAiOauth") or {})
    except (OSError, ValueError):
        return {"ok": False, "error": "missing"}
    token = oauth.get("accessToken") or ""
    if not token:
        return {"ok": False, "error": "missing"}

    expires_at = int(oauth.get("expiresAt") or 0)
    if retry and expires_at and expires_at <= int(time.time() * 1000):
        if _refresh_claude_token():
            return fetch_claude(retry=False)

    req = urllib.request.Request(
        CLAUDE_USAGE_URL,
        headers={
            "Authorization": "Bearer " + token,
            "anthropic-beta": "oauth-2025-04-20",
            "User-Agent": "claude-code/2.0.0",
            "Accept": "application/json",
            "Cache-Control": "no-cache",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if retry and e.code == 401:
            if _refresh_claude_token():
                return fetch_claude(retry=False)
        raise
    return parse_claude_oauth(data, oauth.get("subscriptionType", "pro"), oauth.get("rateLimitTier", ""))


def _clean_model(raw):
    s = re.sub(r"\s*\([^)]*\)", "", str(raw or "")).strip()
    s = re.sub(r"^Gemini\s+\d+(?:\.\d+)?\s+", "", s).strip()
    return s[:22] if s else "Pro"


def scan_antigravity(base_dir=AGY_BRAIN, now=None, limit_5h=DEFAULT_AGY_5H, limit_7d=DEFAULT_AGY_7D):
    """Antigravity konuşma kayıtlarından son 5 saat ve 7 günlük kullanımı hesaplar."""
    now = float(now if now is not None else time.time())
    limit_5h = max(1, int(limit_5h or DEFAULT_AGY_5H))
    limit_7d = max(1, int(limit_7d or DEFAULT_AGY_7D))

    prompts_5h = steps_5h = out_5h = 0
    prompts_7d = steps_7d = out_7d = 0
    first_5h = None
    model = "Pro"

    if not os.path.isdir(base_dir):
        return {
            "ok": False,
            "error": "missing",
            "plan": model,
            "sessionPct": 0,
            "sessionReset": 0,
            "sessionUsed": 0,
            "sessionLimit": limit_5h,
            "weeklyPct": 0,
            "weeklyUsed": 0,
            "weeklyLimit": limit_7d,
        }

    files = []
    try:
        for d in os.listdir(base_dir):
            t = os.path.join(base_dir, d, ".system_generated", "logs", "transcript.jsonl")
            try:
                m = os.path.getmtime(t)
                if now - m <= 7 * 86400:
                    files.append((m, t))
            except OSError:
                continue
    except OSError:
        pass

    files.sort()
    for mtime, path in files:
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    ca = row.get("created_at") or ""
                    ts = _iso_ms(ca) / 1000.0 if ca else mtime
                    age = now - ts
                    tp = row.get("type")
                    if tp == "USER_INPUT":
                        c = row.get("content") or ""
                        if "Model Selection" in c:
                            m = re.search(r"changed setting `Model Selection` from \S+ to ([^.\n]+)\.", c)
                            if m:
                                model = _clean_model(m.group(1))
                    if 0 <= age <= 7 * 86400:
                        if tp == "USER_INPUT":
                            prompts_7d += 1
                        elif tp == "PLANNER_RESPONSE":
                            steps_7d += 1
                            out_7d += int(row.get("output_tokens") or 0)
                    if 0 <= age <= 5 * 3600:
                        if tp == "USER_INPUT":
                            prompts_5h += 1
                            if first_5h is None or ts < first_5h:
                                first_5h = ts
                        elif tp == "PLANNER_RESPONSE":
                            steps_5h += 1
                            out_5h += int(row.get("output_tokens") or 0)
        except OSError:
            continue

    reset_ms = int((first_5h + 5 * 3600) * 1000) if first_5h is not None else 0
    s_pct = max(0, min(100, round(prompts_5h * 100 / limit_5h)))
    w_pct = max(0, min(100, round(prompts_7d * 100 / limit_7d)))
    return {
        "ok": True,
        "plan": model,
        "sessionPct": s_pct,
        "sessionReset": reset_ms,
        "sessionUsed": prompts_5h,
        "sessionLimit": limit_5h,
        "weeklyPct": w_pct,
        "weeklyUsed": prompts_7d,
        "weeklyLimit": limit_7d,
        "steps5h": steps_5h,
        "tokens5h": out_5h,
    }


def _save_cache(data):
    try:
        os.makedirs(os.path.dirname(_CACHE), exist_ok=True)
        with open(_CACHE, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except OSError:
        pass


def _load_cache():
    try:
        with open(_CACHE, encoding="utf-8") as f:
            d = json.load(f)
        return d if d.get("ok") else None
    except (OSError, ValueError):
        return None


class Quotas:
    def __init__(self, publish, get_cfg, on_alert=None):
        self._publish = publish
        self._get_cfg = get_cfg
        self._on_alert = on_alert
        self._wake = threading.Event()
        self._alerted = set()   # (provider, kind, reset_ms)
        self._last_claude_ts = 0.0
        cached = _load_cache()
        if cached:
            self._last_claude = cached.get("claude")
            self._publish(cached)
        else:
            self._last_claude = None
        threading.Thread(target=self._loop, daemon=True).start()

    def refresh(self):
        self._wake.set()

    def _check_alerts(self, claude, agy):
        if not self._on_alert:
            return
        for prov, d in (("claude", claude), ("antigravity", agy)):
            if not d or not d.get("ok"):
                continue
            for kind, pct_key, rst_key in (("session", "sessionPct", "sessionReset"),
                                           ("weekly", "weeklyPct", "weeklyReset")):
                pct = int(d.get(pct_key) or 0)
                rst = int(d.get(rst_key) or 0)
                level = 90 if pct >= 90 else (80 if pct >= 80 else 0)
                if level:
                    key = (prov, kind, rst, level)
                    if key not in self._alerted:
                        self._alerted.add(key)
                        self._on_alert({
                            "kind": "quota",
                            "provider": prov,
                            "window": kind,
                            "pct": pct,
                            "reset": rst,
                        })

    def _step(self):
        qc = self._get_cfg() or {}
        if not qc.get("enabled", True):
            self._publish({"ok": False, "off": True})
            return

        now_t = time.time()
        if self._last_claude and (now_t - self._last_claude_ts) < 60:
            claude = self._last_claude
        else:
            self._last_claude_ts = now_t
            try:
                claude = fetch_claude()
                self._last_claude = claude
            except Exception as e:
                print("claude kota hatası:", e, flush=True)
                claude = self._last_claude or {"ok": False, "error": "network"}

        limit_5h = qc.get("antigravity_5h", DEFAULT_AGY_5H)
        limit_7d = qc.get("antigravity_7d", DEFAULT_AGY_7D)
        agy = scan_antigravity(AGY_BRAIN, limit_5h=limit_5h, limit_7d=limit_7d)
        try:
            if os.path.exists(AGY_OVERRIDE):
                with open(AGY_OVERRIDE, encoding="utf-8") as f:
                    ov = json.load(f)
                if isinstance(ov, dict):
                    agy.update(ov)
                    agy["ok"] = True
        except (OSError, ValueError):
            pass

        out = {
            "ok": bool(claude.get("ok") or agy.get("ok")),
            "claude": claude,
            "antigravity": agy,
            "ts": int(time.time() * 1000),
        }
        if out["ok"]:
            _save_cache(out)
        self._publish(out)
        self._check_alerts(claude, agy)

    def _loop(self):
        # İlk okumada açılış bildirimleriyle çakışmasın diye uyarıları sessiz kaydet
        first = True
        orig_alert = self._on_alert
        while True:
            if first:
                self._on_alert = lambda d: None
            try:
                self._step()
            finally:
                if first:
                    self._on_alert = orig_alert
                    first = False
            self._wake.wait(REFRESH)
            self._wake.clear()
