# -*- coding: utf-8 -*-
# ==============================================================================
#  RIHAN GLORY V4 — MASTERPIECE BUILD
#  Unlimited matches · anti-ban core · 4 premium themes · full admin
# ==============================================================================

import asyncio, base64, hashlib, json, os, random, re, secrets, socket, ssl
import string, struct, sys, time, traceback, uuid, warnings
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
else:
    try:
        import resource
        _s, _h = resource.getrlimit(resource.RLIMIT_NOFILE)
        _t = min(65535, _h) if _h and _h > 0 else 65535
        if _s < _t:
            resource.setrlimit(resource.RLIMIT_NOFILE, (_t, _h))
    except Exception:
        pass
    try:
        import uvloop
        uvloop.install()
    except Exception:
        pass

warnings.filterwarnings("ignore")
try:
    import urllib3
    urllib3.disable_warnings()
except Exception:
    pass

import aiohttp, aiohttp.web, httpx
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

import JXEFF_pb2, JXETeam_pb2, thunderFF_pb2, StartMatch_pb2, reqClan_pb2, infoClan_pb2
from message_ids import MESSAGE_ID_TO_NAME
from guest_generator import AccountGenerator, build_login_and_data_payloads

# ==================== PATHS & CORE CONFIG ====================
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_HOST = "0.0.0.0"
WEB_PORT = int(os.environ.get("PORT", 20000))

ACCOUNTS_FILE = os.path.join(CURRENT_DIR, "accounts.json")
TOKEN_CACHE_FILE = os.path.join(CURRENT_DIR, "token_cache.json")
DEVICES_FILE = os.path.join(CURRENT_DIR, "devices.json")
GLORY_FILE = os.path.join(CURRENT_DIR, "glory.json")
CLAN_HISTORY_FILE = os.path.join(CURRENT_DIR, "clan_history.json")
USERS_FILE = os.path.join(CURRENT_DIR, "users.json")
COUPONS_FILE = os.path.join(CURRENT_DIR, "coupons.json")
NOTICES_FILE = os.path.join(CURRENT_DIR, "notices.json")
SETTINGS_FILE = os.path.join(CURRENT_DIR, "settings.json")
TEAMS_DIR = os.path.join(CURRENT_DIR, "teams")
TEMPLATES_DIR = os.path.join(CURRENT_DIR, "templates")
ASSETS_DIR = os.path.join(CURRENT_DIR, "assets")

for _d in (TEAMS_DIR, TEMPLATES_DIR, ASSETS_DIR):
    os.makedirs(_d, exist_ok=True)

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "RIHANX")
TOKEN_CACHE_TTL = 21600

# ---- UNLIMITED ENGINE TUNABLES ----
MAX_CONCURRENT_MATCHES = 0        # 0 = infinity (no slot cap)
MATCH_IDLE_TIMEOUT = 180.0
MATCH_SEARCH_TIMEOUT = 900.0
MAX_MATCH_DURATION = 9000
START_MATCH_INTERVAL = 0.15
MATCH_GAP_MIN = 0.60
MATCH_GAP_MAX = 2.20
LOGIN_JITTER_MIN = 0.05
LOGIN_JITTER_MAX = 0.90
SOFT_BAN_COOLDOWN = (90, 200)
HARD_BAN_COOLDOWN = 900
MAX_RELOGIN_PER_HOUR = 40
SUPERVISOR_TICK = 20.0

BR_MODE_ID, BR_MAP_ID = 1, 1
TEAM_MODE, TEAM_SIZE, TEAM_BOTS = True, 4, 4

TEAM_PEER_WAIT_TIMEOUT = 10.0
TEAM_CREATE_WAIT = 0.2
TEAM_READY_DELAY = 0.1

AES_KEY = bytes([89, 103, 38, 116, 99, 37, 68, 69, 117, 104, 54, 37, 90, 99, 94, 56])
AES_IV = bytes([54, 111, 121, 90, 68, 114, 50, 50, 69, 51, 121, 99, 104, 106, 77, 37])
KEYSTREAM = bytes([0x30]*32)
HEX_KEY = "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"
API_KEY = HEX_KEY.encode()

REGION_LANG = {"ME": "ar", "IND": "hi", "ID": "id", "VN": "vi", "TH": "th", "BD": "bn",
               "PK": "ur", "TW": "zh", "RU": "ru", "SAC": "es", "BR": "pt", "NA": "en",
               "SG": "en", "US": "en"}
REGION_CLIENT_URLS = {"IND": "https://clientbp.freefireind.in",
                      "BR": "https://client.us.freefiremobile.com",
                      "US": "https://client.us.freefiremobile.com",
                      "NA": "https://client.us.freefiremobile.com",
                      "SAC": "https://client.us.freefiremobile.com"}


def _default_client_url(region: str = "BD") -> str:
    return REGION_CLIENT_URLS.get(str(region or "BD").upper(), "https://clientbp.ppmainecoonghj.com")


def _normalize_server_url(url: Optional[str], region: str = "BD") -> str:
    reg = str(region or "BD").upper()
    u = str(url or "").strip().rstrip("/")
    if reg == "IND" and (not u or "client.ind.freefiremobile.com" in u or "ppmainecoonghj.com" in u):
        return "https://clientbp.freefireind.in"
    return u or _default_client_url(reg)


_sessions: Dict[str, dict] = {}
_team_states: Dict[str, dict] = {}
_global_match_counter: Dict[str, int] = {}
_global_match_lock = asyncio.Lock()


# ==================== LOG COLORS ====================
class C:
    G, Y, R, B, M, CY, W, X = ("\033[92m", "\033[93m", "\033[91m", "\033[94m",
                               "\033[95m", "\033[96m", "\033[97m", "\033[0m")


def _pc(t, c=C.W):
    print(f"{c}{t}{C.X}", flush=True)


# ==================== BOT STATE ====================
class BotState:
    def __init__(self):
        self.accounts: Dict[str, dict] = {}
        self.account_credentials: Dict[str, dict] = {}
        self.account_workers: Dict[str, asyncio.Task] = {}
        self.auth_to_game_id: Dict[str, str] = {}
        self.game_to_auth_id: Dict[str, str] = {}
        self.writers: Dict[str, list] = {}
        self.logs: List[dict] = []
        self.total_matches = 0
        self.matches_started = 0
        self.total_exp_gained = 0
        self.create_progress: List[str] = []
        self.creating = False
        self.create_meta: Dict[str, Any] = {"active": False, "step": 0, "done": 0, "total": 4,
                                            "region": "BD", "clan_id": "", "started_at": 0.0,
                                            "stage_text": "Idle"}
        self.start_time = time.time()
        self.paused: set = set()
        self.on_match_complete_cb = None

    def log(self, msg: str, level: str = "info"):
        try:
            t = datetime.now().strftime("%H:%M:%S")
            self.logs.append({"t": time.time(), "time": t, "message": str(msg), "level": level})
            if len(self.logs) > 800:
                self.logs = self.logs[-800:]
            lvl = (level or "info").lower()
            color = C.CY if lvl == "info" else (C.G if lvl in ("success", "ok") else (C.R if lvl == "error" else C.Y))
            _pc(f"[{t}] [RIHAN-{lvl.upper()}] {msg}", color)
        except Exception:
            pass

    def _resolve_uid(self, uid: Any) -> str:
        s = str(uid)
        if s in self.accounts:
            return s
        return self.auth_to_game_id.get(s) or self.game_to_auth_id.get(s) or s

    def get_account(self, uid: Any) -> dict:
        return self.accounts.get(self._resolve_uid(uid), {}) if uid else {}

    def register_account(self, uid, nickname, region="BD", level=1, exp=0, likes=0,
                         token=None, auth_uid=None, group_id=None, clan_id=None):
        uid = str(uid)
        auth_s = str(auth_uid) if auth_uid else None
        existing = dict(self.accounts.get(uid, {}))
        if auth_s and auth_s != uid and auth_s in self.accounts:
            old = self.accounts.pop(auth_s)
            for k, v in old.items():
                existing.setdefault(k, v)
        if auth_s:
            self.auth_to_game_id[auth_s] = uid
            self.game_to_auth_id[uid] = auth_s
            if auth_s in self.paused:
                self.paused.add(uid)
        prev = existing.get("status")
        cur = prev if prev in ("PAUSED", "IN_MATCH", "SEARCHING", "IN_TEAM") else "ONLINE"
        self.accounts[uid] = {
            "uid": uid, "account_id": uid, "nickname": nickname, "region": region,
            "level": level, "exp": exp, "likes": likes, "token": token or existing.get("token"),
            "auth_uid": auth_s or existing.get("auth_uid"),
            "group_id": group_id or existing.get("group_id"),
            "clan_id": clan_id or existing.get("clan_id"), "status": cur,
            "current_exp": exp, "initial_exp": existing.get("initial_exp", exp),
            "gained_exp": existing.get("gained_exp", 0), "matches": existing.get("matches", 0),
            "matches_played": existing.get("matches", 0),
            "active_matches": existing.get("active_matches", 0),
            "last_match_time": existing.get("last_match_time", "Ready"),
            "is_paused": cur == "PAUSED", "updated_at": time.time(),
        }

    def update_status(self, uid, status, matches=None):
        k = self._resolve_uid(uid)
        if k in self.accounts:
            self.accounts[k]["status"] = status
            if matches is not None:
                self.accounts[k]["active_matches"] = int(matches)
            self.accounts[k]["is_paused"] = status == "PAUSED"
            self.accounts[k]["updated_at"] = time.time()

    def update_exp(self, uid, exp, level=None):
        k = self._resolve_uid(uid)
        if k in self.accounts:
            a = self.accounts[k]
            old = a.get("current_exp", 0)
            if exp > old:
                d = exp - old
                a["gained_exp"] = a.get("gained_exp", 0) + d
                self.total_exp_gained += d
            a["current_exp"] = a["exp"] = exp
            if level:
                a["level"] = level
            a["updated_at"] = time.time()

    def increment_match(self, uid):
        self.total_matches += 1
        k = self._resolve_uid(uid)
        if k in self.accounts:
            m = self.accounts[k].get("matches", 0) + 1
            self.accounts[k].update({"matches": m, "matches_played": m,
                                     "last_match_time": datetime.now().strftime("%H:%M:%S"),
                                     "updated_at": time.time()})

    def increment_match_started(self):
        self.matches_started += 1

    def is_paused(self, uid: str) -> bool:
        s = str(uid)
        k = self._resolve_uid(s)
        alt = self.game_to_auth_id.get(k)
        return s in self.paused or k in self.paused or (bool(alt) and alt in self.paused)

    def toggle_pause(self, uid: str, state: Optional[bool] = None) -> bool:
        s = str(uid)
        k = self._resolve_uid(s)
        alt = self.game_to_auth_id.get(k)
        if state is None:
            state = not self.is_paused(s)
        tg = {x for x in (s, k, alt) if x}
        if state:
            self.paused.update(tg)
            self.update_status(k, "PAUSED")
        else:
            self.paused.difference_update(tg)
            self.update_status(k, "ONLINE")
        return state

    def register_writer(self, uid, w):
        self.writers.setdefault(str(uid), []).append(w)

    def close_writers_for_account(self, uid):
        for w in list(self.writers.get(str(uid), [])):
            try:
                w.close()
            except Exception:
                pass
        self.writers[str(uid)] = []


bot_state = BotState()

import br_engine
br_engine.set_bot_state(bot_state)

# ==================== UNLIMITED ENGINE + ANTI-BAN ====================
_SOFT_WORDS = ("too many", "rate limit", "try again", "busy", "queue", "kick", "kicked",
               "disconnect", "timeout", "reconnect", "login failed", "retrying", "cooldown")
_HARD_WORDS = ("banned", "suspend", "frozen", "terminated", "protection bypass")


class AntiBan:
    """Unlimited slots + self-healing workers + soft-ban cool-down."""

    def __init__(self):
        self.cooldown_until: Dict[str, float] = {}
        self.strikes: Dict[str, int] = {}
        self.recent_relogin: Dict[str, list] = {}
        self.installed = False
        self._orig_log = None

    # ---- helpers ----
    @staticmethod
    def jitter(a: float, b: float) -> float:
        return random.uniform(a, b)

    def in_cooldown(self, uid: str) -> bool:
        return self.cooldown_until.get(uid, 0) > time.time()

    def cooldown_left(self, uid: str) -> int:
        return int(max(0, self.cooldown_until.get(uid, 0) - time.time()))

    def register_relogin(self, uid: str) -> bool:
        now = time.time()
        lst = [t for t in self.recent_relogin.get(uid, []) if now - t < 3600]
        if len(lst) >= MAX_RELOGIN_PER_HOUR:
            return False
        lst.append(now)
        self.recent_relogin[uid] = lst
        return True

    def pin_device(self, uid: str) -> None:
        try:
            if not os.path.exists(DEVICES_FILE):
                return
            with open(DEVICES_FILE, "r", encoding="utf-8") as f:
                devs = json.load(f)
            rec = devs.get(str(uid))
            if isinstance(rec, dict) and rec.get("unique_device_id"):
                rec["pinned"] = True
                rec.setdefault("first_seen", time.time())
                with open(DEVICES_FILE, "w", encoding="utf-8") as f:
                    json.dump(devs, f, indent=2)
        except Exception:
            pass

    def rotate_ip(self, uid: str) -> None:
        try:
            if not os.path.exists(DEVICES_FILE):
                return
            with open(DEVICES_FILE, "r", encoding="utf-8") as f:
                devs = json.load(f)
            rec = devs.get(str(uid))
            if isinstance(rec, dict):
                rec["client_ip"] = random.choice([
                    f"103.{random.randint(4,15)}.{random.randint(0,255)}.{random.randint(1,254)}",
                    f"27.{random.randint(123,147)}.{random.randint(0,255)}.{random.randint(1,254)}",
                    f"202.{random.randint(134,140)}.{random.randint(0,255)}.{random.randint(1,254)}",
                    f"110.{random.randint(232,235)}.{random.randint(0,255)}.{random.randint(1,254)}",
                ])
                rec["ip_rotated_at"] = time.time()
                with open(DEVICES_FILE, "w", encoding="utf-8") as f:
                    json.dump(devs, f, indent=2)
        except Exception:
            pass

    @staticmethod
    def classify(msg: str) -> Optional[str]:
        low = str(msg).lower()
        if any(w in low for w in _HARD_WORDS):
            return "hard"
        if any(w in low for w in _SOFT_WORDS):
            return "soft"
        return None

    def set_cooldown(self, uid: str, hard: bool = False) -> None:
        n = self.strikes.get(uid, 0) + 1
        self.strikes[uid] = n
        wait = HARD_BAN_COOLDOWN * min(n, 4) if hard else random.uniform(*SOFT_BAN_COOLDOWN) * min(n, 3)
        self.cooldown_until[uid] = time.time() + wait
        self.rotate_ip(uid)
        bot_state.log(f"[ANTIBAN] {uid} cool-down {int(wait)}s (strike {n}, {'hard' if hard else 'soft'})", "warning")

    def note_success(self, uid: str) -> None:
        if self.strikes.get(uid, 0) > 0 and not self.in_cooldown(uid):
            self.strikes[uid] = max(0, self.strikes[uid] - 1)

    # ---- install ----
    def install(self) -> None:
        if self.installed:
            return
        self.installed = True

        br_engine.MAX_CONCURRENT_MATCHES = MAX_CONCURRENT_MATCHES
        br_engine.MATCH_IDLE_TIMEOUT = MATCH_IDLE_TIMEOUT
        br_engine.MATCH_SEARCH_TIMEOUT = MATCH_SEARCH_TIMEOUT
        br_engine.TOKEN_CACHE_TTL = TOKEN_CACHE_TTL
        if hasattr(br_engine, "START_MATCH_INTERVAL"):
            br_engine.START_MATCH_INTERVAL = random.uniform(MATCH_GAP_MIN, MATCH_GAP_MAX)

        # hook log → detect ban signals
        self._orig_log = bot_state.log

        def hooked(msg, level="info"):
            self._orig_log(msg, level)
            try:
                txt = str(msg)
                uid = next((t for t in txt.replace("[", " ").replace("]", " ").split()
                            if t.isdigit() and len(t) >= 6), None)
                if not uid or self.in_cooldown(uid):
                    return
                kind = self.classify(txt)
                if kind:
                    self.set_cooldown(uid, hard=(kind == "hard"))
            except Exception:
                pass

        bot_state.log = hooked

        # wrap br_engine.play_game with pacing jitter
        orig_pg = getattr(br_engine, "play_game", None)
        if orig_pg:
            async def paced(*a, **kw):
                uid = str(kw.get("account_id") or (a[5] if len(a) > 5 else ""))
                await asyncio.sleep(self.jitter(MATCH_GAP_MIN, MATCH_GAP_MAX))
                try:
                    r = await orig_pg(*a, **kw)
                    self.note_success(uid)
                    return r
                except Exception:
                    self.note_success(uid)
                    raise
                finally:
                    await asyncio.sleep(self.jitter(MATCH_GAP_MIN, MATCH_GAP_MAX))
            br_engine.play_game = paced

        try:
            asyncio.get_event_loop().create_task(self.supervisor())
        except RuntimeError:
            pass

        bot_state.log("[ENGINE] UNLIMITED mode ON · supervisor armed · anti-ban armed", "success")

    async def supervisor(self) -> None:
        """Revive dead workers forever, respecting cool-downs."""
        while True:
            await asyncio.sleep(SUPERVISOR_TICK)
            try:
                for team in load_all_team_files():
                    reg = str(team.get("region") or "BD")
                    clan = str(team.get("clan_id") or "")
                    gid = str(team.get("group_id") or clan or "default")
                    for acc in team.get("accounts", []):
                        uid, pwd = str(acc.get("uid") or ""), str(acc.get("password") or "")
                        if not uid or not pwd or self.in_cooldown(uid):
                            continue
                        task = bot_state.account_workers.get(uid)
                        if task and not task.done():
                            continue
                        if not self.register_relogin(uid):
                            continue
                        self.pin_device(uid)
                        bot_state.account_workers[uid] = asyncio.create_task(
                            br_engine.account_loop_guest(uid, pwd, region_override=reg,
                                                         clan_override=clan, group_id=gid))
                        bot_state.log(f"[SUPERVISOR] revived worker {uid}", "info")
            except asyncio.CancelledError:
                return
            except Exception:
                pass

    def stats(self) -> dict:
        return {
            "mode": "UNLIMITED",
            "cooldowns": {k: self.cooldown_left(k) for k in self.cooldown_until if self.in_cooldown(k)},
            "strikes": dict(self.strikes),
        }


antiban = AntiBan()
antiban.install()

# ==================== GLORY ====================
_glory_memo: Optional[int] = None


def _load_glory() -> int:
    global _glory_memo
    if _glory_memo is not None:
        return _glory_memo
    try:
        if os.path.exists(GLORY_FILE):
            with open(GLORY_FILE, "r", encoding="utf-8") as f:
                _glory_memo = int(json.load(f).get("glory", 0))
                return _glory_memo
    except Exception:
        pass
    return 0


def _save_glory(n: int) -> None:
    global _glory_memo
    _glory_memo = int(n)
    try:
        with open(GLORY_FILE, "w", encoding="utf-8") as f:
            json.dump({"glory": n, "updated_at": datetime.now().isoformat()}, f)
    except Exception:
        pass


async def add_glory(n: int = 1) -> int:
    cur = _load_glory()
    _save_glory(cur + n)
    return cur + n


# ==================== MATCH COUNTERS ====================
async def _inc_match(uid: str) -> int:
    async with _global_match_lock:
        v = _global_match_counter.get(str(uid), 0) + 1
        _global_match_counter[str(uid)] = v
        return v


async def _dec_match(uid: str) -> int:
    async with _global_match_lock:
        v = max(0, _global_match_counter.get(str(uid), 0) - 1)
        _global_match_counter[str(uid)] = v
        return v


async def _get_match_count(uid: str) -> int:
    async with _global_match_lock:
        return _global_match_counter.get(str(uid), 0)


# ==================== JSON STORES ====================
def _read_json(path: str, default):
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                d = json.load(f)
            return d
    except Exception:
        pass
    return default


def _write_json(path: str, data) -> None:
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, default=str)
        os.replace(tmp, path)
    except Exception:
        pass


def _hash_password(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()


def load_users() -> dict:
    users = _read_json(USERS_FILE, None)
    if not isinstance(users, dict):
        users = {"rihan": {"password": _hash_password("RIHANX"), "is_admin": True,
                           "credits": 999999, "guilds": [], "created": time.time()}}
        _write_json(USERS_FILE, users)
        return users
    old = users.pop("rai", {}) or users.pop("admin", {}) or {}
    owner = users.get("rihan", {})
    users["rihan"] = {
        "password": owner.get("password") or _hash_password("RIHANX"),
        "is_admin": True,
        "credits": max(999999, int(owner.get("credits", 0) or 0)),
        "guilds": owner.get("guilds", old.get("guilds", [])),
        "created": owner.get("created", time.time()),
    }
    _write_json(USERS_FILE, users)
    return users


def save_users(u: dict):
    _write_json(USERS_FILE, u)


def load_coupons() -> dict:
    c = _read_json(COUPONS_FILE, None)
    if not isinstance(c, dict):
        c = {"RIHAN-PRO-GLORY": {"credits": 500, "created": time.time(), "used_by": None},
             "RIHAN-WELCOME": {"credits": 50, "created": time.time(), "used_by": None}}
        _write_json(COUPONS_FILE, c)
    return c


def save_coupons(c: dict):
    _write_json(COUPONS_FILE, c)


def load_notices() -> list:
    n = _read_json(NOTICES_FILE, [])
    return n if isinstance(n, list) else []


def save_notices(n: list):
    _write_json(NOTICES_FILE, n)


def load_settings() -> dict:
    s = _read_json(SETTINGS_FILE, {})
    return s if isinstance(s, dict) else {}


def save_settings(s: dict):
    _write_json(SETTINGS_FILE, s)


def _make_session_token() -> str:
    return secrets.token_urlsafe(32)


def _current_user(request):
    t = request.cookies.get("session")
    return _sessions.get(t) if t else None


# ==================== TEAMS ====================
_teams_memo: Optional[list] = None
_teams_memo_time = 0.0
_TEAMS_MEMO_TTL = 2.5


def _invalidate_teams_memo():
    global _teams_memo, _teams_memo_time
    _teams_memo, _teams_memo_time = None, 0.0


def _next_unique_group_id(clan_id: str) -> str:
    base = str(clan_id).strip()
    if not os.path.exists(os.path.join(TEAMS_DIR, f"group_{base}.json")):
        return base
    idx = 2
    while os.path.exists(os.path.join(TEAMS_DIR, f"group_{base}_{idx}.json")):
        idx += 1
    return f"{base}_{idx}"


def save_team_file(clan_id: str, region: str, accounts: list, group_id: Optional[str] = None) -> str:
    gid = str(group_id).strip() if group_id else _next_unique_group_id(str(clan_id))
    _write_json(os.path.join(TEAMS_DIR, f"group_{gid}.json"),
                {"clan_id": str(clan_id), "region": str(region).upper(), "group_id": gid,
                 "created_at": time.time(), "accounts": accounts})
    _invalidate_teams_memo()
    return gid


def load_all_team_files() -> list:
    global _teams_memo, _teams_memo_time
    now = time.time()
    if _teams_memo is not None and (now - _teams_memo_time) < _TEAMS_MEMO_TTL:
        return [dict(t) for t in _teams_memo]
    teams = []
    if os.path.exists(TEAMS_DIR):
        for f in os.listdir(TEAMS_DIR):
            if f.startswith("group_") and f.endswith(".json"):
                d = _read_json(os.path.join(TEAMS_DIR, f), None)
                if isinstance(d, dict) and d.get("accounts"):
                    d["count"] = len(d["accounts"])
                    teams.append(d)
    _teams_memo, _teams_memo_time = teams, now
    return [dict(t) for t in teams]


# ==================== TOKEN CACHE / DEVICES ====================
_tc_memo: Dict[str, Any] = {}
_tc_time = 0.0
_TC_TTL = 60.0


def _ser(o):
    if isinstance(o, (bytes, bytearray)):
        return {"__b__": bytes(o).hex()}
    raise TypeError


def _deser(o):
    if isinstance(o, dict):
        if "__b__" in o and len(o) == 1:
            try:
                return bytes.fromhex(o["__b__"])
            except Exception:
                return b""
        return {k: _deser(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_deser(x) for x in o]
    return o


def _load_token_cache() -> dict:
    global _tc_memo, _tc_time
    if _tc_memo and (time.time() - _tc_time) < _TC_TTL:
        return _tc_memo
    raw = _read_json(TOKEN_CACHE_FILE, None)
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            raw = None
    if isinstance(raw, dict):
        _tc_memo, _tc_time = _deser(raw), time.time()
        return _tc_memo
    return {}


def _save_token_cache(c: dict) -> None:
    global _tc_memo, _tc_time
    try:
        tmp = TOKEN_CACHE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(c, f, separators=(",", ":"), default=_ser)
        os.replace(tmp, TOKEN_CACHE_FILE)
        _tc_memo, _tc_time = c, time.time()
    except Exception:
        pass


def cache_get(uid: str) -> Optional[dict]:
    c = _load_token_cache()
    e = c.get(str(uid))
    if not e:
        return None
    ts = e.get("cached_at") or e.get("timestamp") or 0
    if time.time() - ts > TOKEN_CACHE_TTL:
        c.pop(str(uid), None)
        _save_token_cache(c)
        return None
    for f, dflt in (("aes_ak", AES_KEY), ("iv_i", AES_IV)):
        v = e.get(f)
        if isinstance(v, str) and v:
            try:
                e[f] = bytes.fromhex(v)
            except Exception:
                e[f] = dflt
    return e


def cache_set(uid: str, data: dict) -> None:
    c = _load_token_cache()
    e = dict(data)
    t = time.time() + random.uniform(-TOKEN_CACHE_TTL * 0.2, TOKEN_CACHE_TTL * 0.2)
    e["timestamp"] = e["cached_at"] = t
    c[str(uid)] = e
    _save_token_cache(c)


def cache_invalidate(uid: str) -> None:
    c = _load_token_cache()
    if str(uid) in c:
        c.pop(str(uid), None)
        _save_token_cache(c)


def _get_device_for_uid(uid: str) -> dict:
    devs = _read_json(DEVICES_FILE, {})
    if not isinstance(devs, dict):
        devs = {}
    k = str(uid)
    if isinstance(devs.get(k), dict) and devs[k].get("unique_device_id"):
        if not devs[k].get("client_ip"):
            devs[k]["client_ip"] = f"103.{random.randint(4,15)}.{random.randint(0,255)}.{random.randint(1,254)}"
        return devs[k]
    nd = {"unique_device_id": f"Google|{uuid.uuid4()}",
          "client_ip": random.choice([f"103.{random.randint(4,15)}.{random.randint(0,255)}.{random.randint(1,254)}",
                                      f"27.{random.randint(123,147)}.{random.randint(0,255)}.{random.randint(1,254)}"]),
          "brand": "Xiaomi", "model": "Xiaomi POCO X3", "gpu_renderer": "Adreno (TM) 618",
          "system_software": "Android OS 10 / API-29 (QQ3A.200805.001/135998ea76)"}
    devs[k] = nd
    _write_json(DEVICES_FILE, devs)
    return nd


# ==================== NETWORK ====================
_DNS_CACHE: Dict[str, Tuple[str, float]] = {}
_HTTP: Optional[httpx.AsyncClient] = None


def _client() -> httpx.AsyncClient:
    global _HTTP
    if _HTTP is None:
        lim = httpx.Limits(max_connections=80, max_keepalive_connections=30)
        _HTTP = httpx.AsyncClient(timeout=8.0, verify=False, limits=lim)
    return _HTTP


async def resolve_host(host: str) -> str:
    try:
        socket.inet_aton(host)
        return host
    except Exception:
        pass
    c = _DNS_CACHE.get(host)
    if c and time.time() < c[1]:
        return c[0]
    try:
        info = await asyncio.wait_for(asyncio.get_running_loop().getaddrinfo(
            host, None, family=socket.AF_INET), timeout=2.0)
        if info:
            ip = info[0][4][0]
            _DNS_CACHE[host] = (ip, time.time() + 300)
            return ip
    except Exception:
        pass
    for url, h in ((f"https://1.1.1.1/dns-query?name={host}&type=A",
                    {"accept": "application/dns-json", "Host": "cloudflare-dns.com"}),):
        try:
            r = await _client().get(url, headers=h, timeout=2.5)
            if r.status_code == 200:
                ips = [a["data"] for a in r.json().get("Answer", []) if a.get("type") == 1]
                if ips:
                    _DNS_CACHE[host] = (ips[0], time.time() + 300)
                    return ips[0]
        except Exception:
            pass
    return host


def _tune(sock: socket.socket):
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    except Exception:
        pass


def _tune_udp(sock: socket.socket):
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 262144)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 262144)
    except Exception:
        pass


# ==================== PROTOBUF / CRYPTO ====================
def encode_varint(n: int) -> bytes:
    if n < 0:
        return b""
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | 0x80 if n else b)
        if not n:
            return bytes(out)


def decode_varint(data: bytes, off: int):
    r = s = 0
    while off < len(data):
        b = data[off]
        off += 1
        r |= (b & 0x7F) << s
        if not b & 0x80:
            return r, off
        s += 7
        if s > 64:
            return None, off
    return None, off


def decode_protobuf_dict(data: bytes) -> dict:
    res, off = {}, 0
    while off < len(data):
        tag, off = decode_varint(data, off)
        if tag is None:
            break
        wt, fn = tag & 7, str(tag >> 3)
        if wt == 0:
            v, off = decode_varint(data, off)
            res[fn] = {"type": "int", "data": v}
        elif wt == 2:
            ln, off = decode_varint(data, off)
            if ln is None or off + ln > len(data):
                break
            vb = data[off:off + ln]
            off += ln
            try:
                res[fn] = {"type": "str", "data": vb.decode("utf-8")}
            except Exception:
                res[fn] = {"type": "bytes", "data": vb}
        else:
            break
    return res


def _raw_fields_multi(buf: bytes) -> dict:
    out, pos, n = {}, 0, len(buf)
    while pos < n:
        tag = shift = 0
        while pos < n:
            b = buf[pos]
            pos += 1
            tag |= (b & 0x7F) << shift
            if not b & 0x80:
                break
            shift += 7
            if shift > 63:
                return out
        fn, wt = tag >> 3, tag & 7
        if fn <= 0:
            return out
        if wt == 0:
            val = shift = 0
            while pos < n:
                b = buf[pos]
                pos += 1
                val |= (b & 0x7F) << shift
                if not b & 0x80:
                    break
                shift += 7
            out.setdefault(fn, []).append(("varint", val))
        elif wt == 2:
            ln = shift = 0
            while pos < n:
                b = buf[pos]
                pos += 1
                ln |= (b & 0x7F) << shift
                if not b & 0x80:
                    break
                shift += 7
            if ln < 0 or pos + ln > n:
                return out
            out.setdefault(fn, []).append(("bytes", buf[pos:pos + ln]))
            pos += ln
        elif wt == 1:
            pos += 8
        elif wt == 5:
            pos += 4
        else:
            return out
    return out


def _extract_member_glory(raw: bytes) -> Dict[str, int]:
    res = {}
    if not raw or len(raw) < 6:
        return res
    for off in (0, 64, 48, 32, 16):
        if len(raw) <= off + 4:
            continue
        try:
            pb = infoClan_pb2.GuildInfoResponse()
            pb.ParseFromString(raw[off:])
            if pb.members:
                for m in pb.members:
                    muid = str(getattr(m.basicInfo, "uid", 0) or 0)
                    if muid and muid != "0":
                        res[muid] = int(getattr(m, "weeklyActivity", 0) or getattr(m, "contribution", 0) or 0)
                if res:
                    return res
        except Exception:
            pass
    return res


def create_proto(fields: Dict[Any, Any]) -> bytes:
    buf = bytearray()
    for fn, value in fields.items():
        fn = int(fn)
        if isinstance(value, bool) or isinstance(value, int):
            buf += encode_varint((fn << 3) | 0) + encode_varint(int(value))
        elif isinstance(value, str):
            e = value.encode()
            buf += encode_varint((fn << 3) | 2) + encode_varint(len(e)) + e
        elif isinstance(value, (bytes, bytearray)):
            buf += encode_varint((fn << 3) | 2) + encode_varint(len(value)) + bytes(value)
        elif isinstance(value, dict):
            sub = create_proto(value)
            buf += encode_varint((fn << 3) | 2) + encode_varint(len(sub)) + sub
        elif isinstance(value, list):
            for it in value:
                if isinstance(it, dict):
                    sub = create_proto(it)
                    buf += encode_varint((fn << 3) | 2) + encode_varint(len(sub)) + sub
    return bytes(buf)


async def aes_encrypt(payload: bytes, key: Any, iv: Any) -> bytes:
    k = key if isinstance(key, (bytes, bytearray)) and len(key) == 16 else AES_KEY
    i = iv if isinstance(iv, (bytes, bytearray)) and len(iv) == 16 else AES_IV
    return AES.new(bytes(k), AES.MODE_CBC, bytes(i)).encrypt(pad(payload, 16))


def encrypt_aes(hex_data: str) -> str:
    return AES.new(AES_KEY, AES.MODE_CBC, AES_IV).encrypt(pad(bytes.fromhex(hex_data), 16)).hex()


def create_packet(pk: str, n: str, k: bytes, v: bytes) -> bytes:
    a = encrypt_aes(pk)
    o = len(a) // 2
    h = hex(o)[2:]
    h = h if len(h) > 1 else "0" + h
    return bytes.fromhex(n + "0" * (8 - len(h)) + h + a)


async def build_tcp_startup_packet(account_id, token, server_time, key, iv, region="BD", typ="OnLine") -> str:
    uid_hex = f"{int(account_id):016x}"
    ts_hex = f"{int(server_time):08x}"
    enc = (await aes_encrypt(token.encode(), key, iv)).hex()
    enc_len = f"{len(enc)//2:08x}"
    reg = str(region or "BD").upper()
    if typ == "OnLine":
        pfx = "7219" if reg in ("BD", "ID") else ("7214" if reg == "IND" else "7215")
        return f"{pfx}{uid_hex}{ts_hex}00000000{enc_len}{enc}"
    pfx = "9219" if reg in ("BD", "ID") else ("9214" if reg == "IND" else "9215")
    return f"{pfx}{uid_hex}{ts_hex}{enc_len}{enc}"


async def send_keep_alive(region="BD") -> bytes:
    reg = str(region or "BD").upper()
    return bytes.fromhex("0219" if reg in ("BD", "ID") else ("0214" if reg == "IND" else "0215"))


# ==================== BR PACKETS ====================
_BRR_14_1 = ("08FBA33B0522052002041B0222220007000C00010004000547E265AE1080779546762514110104"
             "076fa2e8770e748c3f6a68ed75000000ff08080500cacfa16d")
_BRR_14_3 = "0107090a0b120f19202729"
_BRR_14_7 = "1002"
_BRR_14_11 = "0362625351"


def _pfx(region="BD") -> str:
    r = str(region or "BD").upper()
    return "0514" if r == "IND" else ("0519" if r == "BD" else "0515")


def JXE_create_team(key, iv, game_version="1.132.21", region="BD") -> bytes:
    reg = str(region or "BD").upper()
    fields = {1: 1, 2: {2: bytes.fromhex("01"), 3: 1, 4: 3, 5: "en",
                        8: [{1: "IDC2", 3: reg}, {1: "IDC3", 3: reg}, {1: "IDC1", 3: reg}],
                        9: 2, 10: bytes.fromhex("01090a0b1219202729"), 11: 1, 13: 1,
                        14: {1: _BRR_14_1, 2: 181, 3: bytes.fromhex(_BRR_14_3), 4: "vYY]", 6: 12,
                             7: bytes.fromhex(_BRR_14_7), 8: str(game_version), 9: 6, 10: 1,
                             11: b"\x03" + _BRR_14_11.encode()},
                        19: 329, 21: bytes.fromhex("374f521955"),
                        24: [{1: 3, 2: 394}, {1: 4, 2: 391}, {1: 5, 2: 192},
                             {1: 29, 2: 204}, {1: 22, 2: 120}, {1: 14, 2: 175}, {1: 21}]}}
    return create_packet(create_proto(fields).hex(), _pfx(reg), key, iv)


def JXE_start_match(account_id, key, iv, region="BD") -> bytes:
    reg = str(region or "BD").upper()
    return create_packet(create_proto({1: 9, 2: {1: int(account_id), 7: {1: "IDC3", 2: 410, 3: reg}}}).hex(),
                         _pfx(reg), key, iv)


def invite_player_in_team(target_uid, key, iv, region="BD") -> bytes:
    reg = str(region or "BD").upper()
    return create_packet(create_proto({1: 2, 2: {1: int(target_uid), 3: {1: "IDC1", 2: 500, 3: reg}}}).hex(),
                         _pfx(reg), key, iv)


def accept_team_invite(target_uid, group_id, key, iv, region="BD") -> bytes:
    reg = str(region or "BD").upper()
    return create_packet(create_proto({1: 3, 2: {1: int(target_uid), 2: str(group_id),
                                                 3: {1: "IDC1", 2: 500, 3: reg}}}).hex(), _pfx(reg), key, iv)


def ready_for_game(uid, key, iv, region="BD") -> bytes:
    reg = str(region or "BD").upper()
    return create_packet(create_proto({1: 5, 2: {1: int(uid), 2: 1, 3: {1: "IDC1", 2: 500, 3: reg}}}).hex(),
                         _pfx(reg), key, iv)


BR_HEX = ("080112ac0d0a0101100f3a0a0a04494443311a0242443a0a0a04494443321a0242443a0a0a04494443331a024244"
          "40064a0901090a0b1219202729580162bd0c0a800130384642413333423433323244433232303230333230303132"
          "32323130303031303038453030303330303841303032344235383634394234313330324437423434363736323531"
          "34303030313034303765306130643834383065373438633366366161303439643430303030303066663038306130"
          "353031636163666131366410c6011ab9037e585c541303054d51000b5c545102560057050309525a085207085303"
          "0057550101545600000b051204014f7d5c4045491a051d04191009034c01567c77025a6842627e7a63494477675b"
          "79770e7708647b007c7c081302447b5d635174567c4f7f677f76565074744c5a7b515c5a5b515063450812535f5d"
          "4c1e63791d754541044c646a6640014346504b594564134b7849470b6c7e7d5b466a1e46090d1104024908595078"
          "5761007e7e45067e410f5e0066567e427f520502734b000c130a494502601c5362621e6a0b71426f5a405343795a"
          "49197b1a5a4840790c13034c197349517642174051597f5c6f4342435e5a030008644a05435c790e1b084c606973"
          "791e40646217505d687b484c7f707a185269057943400005081302004d0700640a007370405d714943584261057a"
          "6655016c70797c6a7f7c0c16034f701a015563610475431b015e0558670553401a5a037413771b66000f16054956"
          "4a7f50477b697304606c0541696876046346561e464a047f74750c1300054d447705135059437e5579435e65674a"
          "434500074a7b0240597c4f700d12054e5a4746597b5e5f5b704250405c1e64745041537b61451a08616a44052204"
          "7b5f5d5d300c3a1a1101404b4202020201041511647b7163746e7c5b57725d5550534207312e3133322e39480650"
          "015ab1050362625351")


async def start_game_battle_royale(region, client_version, writer, key, iv):
    packet = bytes.fromhex(BR_HEX)
    try:
        p = JXEFF_pb2.StartMatch()
        p.ParseFromString(packet)
        if hasattr(p.main, "region_list") and len(p.main.region_list):
            p.main.region_list[0].region = region
            if len(p.main.region_list) > 1:
                p.main.region_list[1].region = region
        p.main.client_version.remote_version = client_version
        packet = p.SerializeToString()
    except Exception:
        pass
    enc = (await aes_encrypt(packet, key, iv)).hex()
    hl = hex(len(enc) // 2)[2:]
    hl = hl if len(hl) > 1 else "0" + hl
    reg = str(region or "BD").upper()
    pfx = "0319" if reg == "BD" else ("0314" if reg == "IND" else "0315")
    writer.write(bytes.fromhex(pfx + "0" * (8 - len(hl)) + hl + enc))
    await writer.drain()


async def join_clan(jwt: str, clan_id: str, region="BD", server_url=None) -> Tuple[bool, str]:
    try:
        payload = AES.new(AES_KEY, AES.MODE_CBC, AES_IV).encrypt(
            pad(encode_varint(0x08) + encode_varint(int(clan_id)), 16))
        base = _normalize_server_url(server_url, region)
        hdrs = {"Authorization": f"Bearer {jwt}", "Content-Type": "application/octet-stream",
                "User-Agent": "Dalvik/2.1.0 (Linux; U; Android 11; SM-A305F)", "ReleaseVersion": "OB55",
                "Host": base.split("//")[-1].split("/")[0]}
        async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(family=socket.AF_INET),
                                         timeout=aiohttp.ClientTimeout(total=12)) as s:
            async with s.post(f"{base}/RequestJoinClan", headers=hdrs, data=payload) as r:
                if r.status == 200:
                    bot_state.log(f"[CLAN] join request → {clan_id}", "success")
                    return True, ""
                return False, (await r.text())[:100]
    except Exception as e:
        return False, str(e)


# ==================== UDP MATCH ====================
async def uleb(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | 0x80 if n else b)
        if not n:
            return bytes(out)


async def tea_enc(v0, v1, k0, k1, k2, k3):
    delta, s, M = 0x9E3779B9, 0, 0xFFFFFFFF
    for _ in range(32):
        s = (s + delta) & M
        v0 = (v0 + ((((v1 << 4) & M) + k0) ^ ((v1 + s) & M) ^ (((v1 >> 5) & M) + k1))) & M
        v1 = (v1 + ((((v0 << 4) & M) + k2) ^ ((v0 + s) & M) ^ (((v0 >> 5) & M) + k3))) & M
    return v0, v1


async def tea_cbc(padded: bytes, key: bytes) -> bytes:
    k = struct.unpack(">4I", key[:16])
    out = bytearray()
    iv0 = iv1 = 0
    for i in range(0, len(padded), 8):
        v0, v1 = struct.unpack(">2I", padded[i:i + 8])
        v0 ^= iv0
        v1 ^= iv1
        e0, e1 = await tea_enc(v0, v1, *k)
        out += struct.pack(">2I", e0, e1)
        iv0, iv1 = e0, e1
    return bytes(out)


async def crc7(crc: int, buf: bytes) -> int:
    for b in buf:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8C if crc & 1 else crc >> 1
    return crc & 0x7F


async def sv_frame(mk, layout, so, cmd, oid, flags, content, key, enc=True) -> bytes:
    hdr = bytearray([mk, 0, cmd & 0xFF, (cmd >> 8) & 0xFF])
    if oid is not None:
        hdr.append(oid & 0xFF)
    hdr.append(flags & 0xFF)
    t = len(content)
    hdr += bytes([t & 0xFF, (t >> 8) & 0xFF])
    raw = bytes(hdr) + content
    padl = (8 - len(raw) % 8) % 8
    padded = raw + bytes([padl] * padl) if padl else raw
    body = await tea_cbc(padded, key) if enc else padded
    pkt = bytearray([0x5A, 0, len(body) & 0xFF, (len(body) >> 8) & 0xFF]) + body
    pkt[1] = await crc7(0, bytes(pkt[2:]))
    return bytes(pkt)


async def build_hello(text: str, key: bytes, match_code) -> str:
    return (await sv_frame(0x5B, [1, 2], 0, 1, 0, 0, text.encode(), key)).hex()


async def build_match_startup_packets(token, udp_key, match_code, account_id, block_val,
                                      server_ip="", region="BD", client_version="1.132.21", access_token=""):
    token = token.strip()
    kb = bytes.fromhex(udp_key)
    code = [int(c) for c in str(match_code) if c.isdigit()] or [3, 0, 1, 4, 2]
    tj = token[:660]
    sh = token[660:] if len(token) > 660 else ""
    eth, esh = tj.encode(), sh.encode()
    g420 = await uleb(len(eth)) + eth
    reg = str(region or "BD").upper()
    csov = bytes.fromhex(
        "ca0163736f7665727365612e7374726f6e67686f6c642e66726565666972656d6f62696c652e636f6d"
        "3b302e302e302e303b33342e3132362e37362e34353b33342e38372e3137372e31343b33342e38372e"
        "3137302e3233303b33352e3138352e3138332e35370000000000000100000000000000000000000001"
        "0000ae0600000100000000030200e4fbd3e4b0bea5df110200")
    mid = bytes.fromhex("0000000001000102030101") + await uleb(len(reg)) + reg.encode()
    mid += bytes.fromhex("0001030001000004")
    mid += await uleb(len(client_version)) + client_version.encode()
    mid += await uleb(len("2019121229")) + b"2019121229" + csov
    ip = server_ip.split(":")[0] if server_ip else "0.0.0.0"
    mid += await uleb(len(ip)) + ip.encode()
    if access_token:
        ca = access_token.strip()
        mid += await uleb(len(ca)) + ca.encode()
    mid += await uleb(len(esh)) + esh
    ai = int(account_id) if str(account_id).isdigit() else 0
    bi = int(block_val) if str(block_val).isdigit() else 0
    tg = (await uleb(ai) + await uleb(bi) + await uleb(1) + await uleb(BR_MODE_ID) +
          await uleb(bi) + await uleb(BR_MAP_ID) + mid)
    p = await sv_frame(0x5E, code, 2, 447, 0, 1, g420, kb)
    l = await sv_frame(0x5A, code, 2, 448, 1, 1, tg, kb)
    return p.hex(), l.hex()


async def play_game(server_ip_port, thunder, sharma, udp_key, match_code, account_id,
                    player_region, client_version, key, iv, match_index, on_match_complete=None):
    t0 = time.time()
    sock = None
    uid = str(account_id)
    done = False
    stop = asyncio.Event()
    try:
        if ":" not in server_ip_port:
            return
        ip, ps = server_ip_port.split(":", 1)
        port = int(ps)
        rip = await resolve_host(ip)
        loop = asyncio.get_event_loop()
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.bind(("0.0.0.0", 0))
        except Exception:
            pass
        _tune_udp(sock)
        sock.setblocking(False)
        kb = bytes.fromhex(udp_key)
        await loop.sock_sendto(sock, bytes.fromhex(await build_hello(f"{account_id}_2585", kb, match_code)), (rip, port))
        await asyncio.sleep(0.3)
        await loop.sock_sendto(sock, bytes.fromhex(thunder), (rip, port))
        await asyncio.sleep(0.2)
        await loop.sock_sendto(sock, bytes.fromhex(sharma), (rip, port))
        bot_state.log(f"[MATCH #{match_index}] handshake → {server_ip_port}", "info")

        async def ka():
            while not stop.is_set():
                try:
                    await loop.sock_sendto(sock, await sv_frame(0x6D, [1, 2], 0, 1, 0, 0, b"\x01", kb), (rip, port))
                except Exception:
                    pass
                await asyncio.sleep(3.0)

        async def afk():
            while not stop.is_set():
                try:
                    await asyncio.sleep(random.uniform(2.0, 4.0))
                    await loop.sock_sendto(sock, await sv_frame(0x68, [1, 2], 0, 104, 0, 0, b"\x01\x00", kb), (rip, port))
                except Exception:
                    pass

        t1, t2 = asyncio.create_task(ka()), asyncio.create_task(afk())
        last = time.time()
        while time.time() - t0 < MAX_MATCH_DURATION:
            if bot_state.is_paused(uid):
                break
            try:
                resp, _ = await asyncio.wait_for(loop.sock_recvfrom(sock, 65535), timeout=2.0)
                if resp:
                    last = time.time()
                    cmd = resp[2] | (resp[3] << 8) if len(resp) >= 4 else 0
                    if cmd in (103, 107):
                        done = True
                        await add_glory(1)
                        break
            except asyncio.TimeoutError:
                if time.time() - last > MATCH_IDLE_TIMEOUT:
                    done = True
                    await add_glory(1)
                    break
            except Exception:
                await asyncio.sleep(0.5)
        stop.set()
        t1.cancel()
        t2.cancel()
    except Exception as e:
        bot_state.log(f"[MATCH #{match_index}] error: {e}", "error")
    finally:
        stop.set()
        if sock:
            try:
                sock.close()
            except Exception:
                pass
        await _dec_match(uid)
        if done:
            bot_state.increment_match(uid)
            if on_match_complete:
                try:
                    asyncio.create_task(on_match_complete())
                except Exception:
                    pass
        rem = await _get_match_count(uid)
        bot_state.update_status(uid, "IN_MATCH" if rem else "ONLINE", rem)


# ==================== AUTH ====================
_VCACHE = None
_VTIME = 0.0


async def _ver_cfg():
    global _VCACHE, _VTIME
    if _VCACHE and time.time() - _VTIME < 7200:
        return _VCACHE
    try:
        r = await _client().get("https://version.ggwhitehawk.com/live/ver.php?version=1.132.21&lang=hi"
                                "&device=android&channel=android&appstore=googleplay&region=BD"
                                "&whitelist_version=1.3.0&whitelist_sp_version=1.0.0")
        if r.status_code == 200:
            d = r.json()
            _VCACHE = (d.get("latest_release_version") or "OB55", d.get("remote_version") or "1.132.21",
                       d.get("server_url") or "https://loginbp.ppmainecoonghj.com/")
            _VTIME = time.time()
            return _VCACHE
    except Exception:
        pass
    return ("OB55", "1.132.21", "https://loginbp.ppmainecoonghj.com/")


async def gl_major_login(payload, login_url, release):
    url = f"{login_url.rstrip('/')}/MajorLogin"
    h = {"Host": "loginbp.ppmainecoonghj.com", "Content-Type": "application/x-www-form-urlencoded",
         "Authorization": "Bearer ", "ReleaseVersion": release, "X-GA": "v1 1",
         "X-GA-SV": str(int(time.time())), "X-Unity-Version": "2018.4.12f1",
         "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)"}
    try:
        async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(family=socket.AF_INET),
                                         timeout=aiohttp.ClientTimeout(total=12)) as s:
            async with s.post(url, headers=h, data=payload) as r:
                if r.status != 200:
                    return None
                b = await r.read()
                if any(w in b.decode("latin1", "ignore").lower() for w in ("protection bypass", "suspended", "banned")):
                    return "BANNED"
                best, score_best, off_best = None, -1, 0
                for off in (0, 64, 48, 32, 80, 16, 128):
                    if off >= len(b):
                        continue
                    cand = decode_protobuf_dict(b[off:])
                    if not cand:
                        continue
                    sc = len(cand) + (100 if "8" in cand else 0) + (50 if "10" in cand else 0)
                    if sc > score_best:
                        best, score_best, off_best = cand, sc, off
                    if "8" in cand and "10" in cand:
                        break
                if best:
                    best["__OFF__"] = off_best
                    best["__RAW__"] = b.hex()
                return best
    except Exception:
        return None


async def gl_login_data(payload, jwt, server_url, release):
    base = (server_url or "https://clientbp.ppmainecoonghj.com").rstrip("/")
    h = {"Authorization": f"Bearer {jwt}", "Content-Type": "application/x-www-form-urlencoded",
         "ReleaseVersion": release, "X-GA": "v1 1", "X-GA-SV": str(int(time.time())),
         "X-Unity-Version": "2018.4.12f1",
         "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
         "Host": base.split("//")[-1].split("/")[0]}
    try:
        async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(family=socket.AF_INET),
                                         timeout=aiohttp.ClientTimeout(total=10)) as s:
            async with s.post(f"{base}/GetLoginData", headers=h, data=payload) as r:
                if r.status != 200:
                    return None
                c = await r.read()
                for off in (0, 64, 48, 32, 16, 8):
                    if off >= len(c):
                        continue
                    cand = decode_protobuf_dict(c[off:])
                    if cand and len(cand) >= 3:
                        return cand
    except Exception:
        pass
    return None


async def login_account(uid: str, password: str, region_override=None):
    if cache_get(str(uid)):
        return cache_get(str(uid))
    region = (region_override or "BD").upper()
    release, app_v, login_url = await _ver_cfg()

    accs = _read_json(ACCOUNTS_FILE, [])
    if isinstance(accs, list):
        for a in accs:
            if str(a.get("uid")) == str(uid) and a.get("jwt_token"):
                ak = a.get("aes_ak") or AES_KEY.hex()
                iv = a.get("iv_i") or AES_IV.hex()
                try:
                    ak = bytes.fromhex(ak)
                except Exception:
                    ak = AES_KEY
                try:
                    iv = bytes.fromhex(iv)
                except Exception:
                    iv = AES_IV
                d = {"uid": str(uid), "password": password, "account_id": str(a.get("account_id") or uid),
                     "nickname": a.get("name") or f"RIHAN_{str(uid)[-4:]}",
                     "region": (region_override or a.get("region") or region).upper(),
                     "level": int(a.get("level", 2) or 2), "exp": int(a.get("exp", 48) or 48),
                     "likes": 0, "token": a["jwt_token"],
                     "server_url": _normalize_server_url(a.get("server_url"), region),
                     "functional_addrs": a.get("functional_addrs") or "202.81.106.94:39699",
                     "informational_addrs": a.get("informational_addrs") or "202.81.106.13:39801",
                     "access_token": a.get("access_token", ""), "aes_ak": ak, "iv_i": iv,
                     "server_time": int(a.get("server_time") or time.time())}
                cache_set(str(uid), d)
                return d

    try:
        await asyncio.sleep(antiban.jitter(LOGIN_JITTER_MIN, LOGIN_JITTER_MAX))
        gh = {"Host": "100067.connect.garena.com",
              "User-Agent": "Dalvik/2.1.0 (Linux; U; Android 12; SM-G998B)",
              "Content-Type": "application/x-www-form-urlencoded"}
        gd = {"uid": str(uid), "password": password, "response_type": "token", "client_type": "2",
              "client_secret": HEX_KEY, "client_id": "100067"}
        open_id = access_token = None
        for att in range(4):
            r = await _client().post("https://100067.connect.garena.com/oauth/guest/token/grant",
                                     headers=gh, data=gd)
            if r.status_code == 403:
                return "BANNED"
            if r.status_code == 200:
                j = r.json()
                open_id, access_token = j.get("open_id"), j.get("access_token")
                if open_id and access_token:
                    break
            if r.status_code == 429:
                await asyncio.sleep(1.5 * (att + 1))
        if not (open_id and access_token):
            return None

        dev = _get_device_for_uid(str(uid))
        mp, lp = build_login_and_data_payloads(access_token, open_id, 4, app_v, region=region,
                                               client_ip=dev.get("client_ip"),
                                               device_id=dev.get("unique_device_id"))
        rj = await gl_major_login(mp, login_url, release)
        if rj == "BANNED":
            return "BANNED"
        if not rj:
            return None

        def g(k):
            v = rj.get(str(k))
            return v["data"] if isinstance(v, dict) and "data" in v else None

        jwt, srv, acc_id = g(8), _normalize_server_url(g(10), region), g(1)
        st = g(21)
        if not jwt:
            return None
        ld = await gl_login_data(lp, jwt, srv, release)

        def gf(k, d=None):
            if not ld:
                return d
            v = ld.get(str(k))
            return v["data"] if isinstance(v, dict) and "data" in v else d

        d = {"uid": str(uid), "password": password, "account_id": str(acc_id or uid),
             "nickname": gf(4) or f"RIHAN_{str(uid)[-4:]}", "region": region,
             "level": int(gf(6, 1) or 1), "exp": int(gf(7, 0) or 0), "likes": int(gf(8, 0) or 0),
             "token": jwt, "server_url": srv,
             "functional_addrs": gf(14) or "202.81.106.94:39699",
             "informational_addrs": gf(32) or "202.81.106.13:39801",
             "access_token": access_token, "aes_ak": AES_KEY, "iv_i": AES_IV,
             "server_time": int(st) if st and str(st).isdigit() else int(time.time())}
        cache_set(str(uid), d)
        return d
    except Exception as e:
        bot_state.log(f"login error {uid}: {e}", "error")
        return None


async def refresh_account_profile(x):
    try:
        uid = x.get("uid") if isinstance(x, dict) else str(x)
        cache_invalidate(uid)
        bot_state.log(f"profile refresh {uid}", "info")
    except Exception:
        pass


# ==================== WORKER ====================
async def run_account_worker(ad: dict, auth_uid: str, region_override=None, clan_override=None, group_id="default"):
    uid = str(ad["uid"])
    acc_id = str(ad.get("account_id") or uid)
    region = (region_override or ad.get("region") or "BD").upper()
    bot_state.register_account(uid, ad.get("nickname", f"RIHAN_{uid[-4:]}"), region,
                               ad.get("level", 1), ad.get("exp", 0), 0, ad.get("token"), auth_uid)
    clan = clan_override or os.environ.get("AUTO_JOIN_CLAN_ID", "")
    if clan and ad.get("token"):
        asyncio.create_task(join_clan(ad["token"], clan, region))
    ts = _team_states.setdefault(group_id, {"lock": asyncio.Lock(), "peers": {}, "leader_uid": None})
    key, iv = ad.get("aes_ak", AES_KEY), ad.get("iv_i", AES_IV)
    writer = None
    tasks = []
    try:
        addrs = str(ad.get("functional_addrs") or "202.81.106.94:39699")
        host, ps = (addrs.split(":", 1) + ["39699"])[:2] if ":" in addrs else (addrs, "39699")
        rip = await resolve_host(host)
        reader, writer = await asyncio.wait_for(asyncio.open_connection(rip, int(ps), family=socket.AF_INET), 8)
        bot_state.register_writer(uid, writer)
        _tune(writer.get_extra_info("socket"))
        writer.write(bytes.fromhex(await build_tcp_startup_packet(
            acc_id, ad.get("token") or "", ad.get("server_time") or int(time.time()), key, iv, region)))
        await writer.drain()
        writer.write(await send_keep_alive(region))
        await writer.drain()
        bot_state.update_status(uid, "ONLINE")
        bot_state.log(f"[GATEWAY] {uid} connected {rip}:{ps}", "success")

        async def ka():
            while not bot_state.is_paused(uid):
                await asyncio.sleep(3.0)
                try:
                    if writer and not writer.is_closing():
                        writer.write(await send_keep_alive(region))
                        await writer.drain()
                except Exception:
                    break

        tasks.append(asyncio.create_task(ka()))
        async with ts["lock"]:
            ts["peers"][uid] = {"writer": writer, "account_id": acc_id}
            if ts["leader_uid"] is None or uid < str(ts["leader_uid"]):
                ts["leader_uid"] = uid

        async def coord():
            await asyncio.sleep(TEAM_PEER_WAIT_TIMEOUT)
            if ts["leader_uid"] != uid:
                return
            peers = dict(ts["peers"])
            writer.write(JXE_create_team(key, iv, region=region))
            await writer.drain()
            await asyncio.sleep(TEAM_CREATE_WAIT)
            for u, p in peers.items():
                if u != uid and str(p.get("account_id")).isdigit():
                    writer.write(invite_player_in_team(int(p["account_id"]), key, iv, region))
                    await writer.drain()
                    await asyncio.sleep(0.02)
            last = 0.0
            while not bot_state.is_paused(uid):
                if time.time() - last >= 12.0:
                    try:
                        writer.write(ready_for_game(int(acc_id), key, iv, region))
                        await writer.drain()
                        await asyncio.sleep(0.15)
                        writer.write(JXE_start_match(int(acc_id), key, iv, region))
                        await writer.drain()
                        last = time.time()
                    except Exception:
                        pass
                await asyncio.sleep(0.5)

        tasks.append(asyncio.create_task(coord()))
        buf = bytearray()
        while not bot_state.is_paused(uid):
            try:
                chunk = await asyncio.wait_for(reader.read(8192), timeout=2.0)
            except asyncio.TimeoutError:
                continue
            if not chunk:
                break
            buf += chunk
            hx = bytes(buf).hex()
            if hx.startswith("05") and len(buf) > 10:
                try:
                    if ts["leader_uid"] != uid:
                        writer.write(accept_team_invite(int(ts["leader_uid"] or 0), group_id, key, iv, region))
                        await writer.drain()
                        writer.write(ready_for_game(int(acc_id), key, iv, region))
                        await writer.drain()
                except Exception:
                    pass
                buf.clear()
                continue
            if hx.startswith("0300") and len(buf) >= 150:
                try:
                    dec = decode_protobuf_dict(bytes(buf)[5:])
                    r5 = dec.get("5", {}).get("data", {}) if isinstance(dec.get("5"), dict) else {}
                    sip = r5.get("2", {}).get("data")
                    ukey = r5.get("3", {}).get("data")
                    tok = r5.get("4", {}).get("data")
                    code = dec.get("42", {}).get("data") or "30142"
                    blk = r5.get("1", {}).get("data") or 0
                    if sip and ukey and tok:
                        th, sh = await build_match_startup_packets(tok, ukey, code, acc_id, blk, sip, region)
                        idx = await _inc_match(uid)
                        bot_state.increment_match_started()
                        bot_state.update_status(uid, "IN_MATCH", await _get_match_count(uid))
                        tasks.append(asyncio.create_task(play_game(
                            sip, th, sh, ukey, code, acc_id, region, "1.132.21", key, iv, idx,
                            lambda: refresh_account_profile(ad))))
                except Exception as e:
                    bot_state.log(f"match parse: {e}", "error")
                buf.clear()
    except Exception as e:
        bot_state.log(f"worker {uid}: {e}", "error")
    finally:
        for t in tasks:
            t.cancel()
        if writer and not writer.is_closing():
            writer.close()
        bot_state.update_status(uid, "OFFLINE")
        async with ts["lock"]:
            ts["peers"].pop(uid, None)


async def account_loop_guest(uid, password, region_override=None, clan_override=None, group_id="default"):
    """Never dies: cools down instead of stopping."""
    uid = str(uid)
    bot_state.account_workers[uid] = asyncio.current_task()
    while True:
        try:
            if antiban.in_cooldown(uid):
                await asyncio.sleep(min(30, antiban.cooldown_left(uid) or 5))
                continue
            bot_state.update_status(uid, "CONNECTING")
            ad = await login_account(uid, password, region_override)
            if ad == "BANNED":
                antiban.set_cooldown(uid, hard=True)
                bot_state.log(f"[BANNED] {uid} — cooling {HARD_BAN_COOLDOWN}s then retry", "warning")
                continue
            if not ad:
                await asyncio.sleep(random.uniform(2, 5))
                continue
            antiban.pin_device(uid)
            bot_state.log(f"[AUTH] {uid} ({ad.get('nickname')}) group={group_id}", "success")
            await run_account_worker(ad, uid, region_override, clan_override, group_id)
            await asyncio.sleep(1.0)
        except asyncio.CancelledError:
            bot_state.update_status(uid, "OFFLINE")
            return
        except Exception as e:
            bot_state.log(f"loop {uid}: {e}", "error")
            await asyncio.sleep(2.0)


# ==================== SQUAD CREATE ====================
async def create_four_accounts(region, clan_id, count=4, password_prefix="RIHAN", owner_username=None):
    bot_state.creating = True
    bot_state.create_progress = []
    bot_state.create_meta = {"active": True, "step": 1, "done": 0, "total": count, "region": region,
                             "clan_id": str(clan_id), "started_at": time.time(),
                             "stage_text": f"Generating {count} accounts on {region}..."}

    def prog(s):
        bot_state.create_progress.append(s)
        bot_state.create_meta["stage_text"] = str(s)
        m = re.search(r"(\d+)\s*/\s*(\d+)", str(s))
        if m:
            bot_state.create_meta["done"] = min(count, int(m.group(1)))
            bot_state.create_meta["step"] = 2
        bot_state.log(s, "info")

    try:
        loop = asyncio.get_running_loop()
        accounts = await loop.run_in_executor(None, lambda: AccountGenerator.generate_batch(
            count=count, region=region, prefix=password_prefix, active_mode=True, callback=prog))
        if not accounts:
            prog("[ERR] generation failed")
            return []
        team = [{"uid": str(a["uid"]), "password": str(a["password"]),
                 "account_id": str(a.get("account_id", "")), "nickname": str(a.get("name", "")),
                 "jwt_token": str(a.get("jwt_token") or ""),
                 "server_url": _normalize_server_url(a.get("server_url"), region),
                 "functional_addrs": str(a.get("functional_addrs") or ""),
                 "informational_addrs": str(a.get("informational_addrs") or ""),
                 "server_time": int(a.get("server_time") or time.time()),
                 "aes_ak": a.get("aes_ak", ""), "iv_i": a.get("iv_i", "")} for a in accounts]
        gid = save_team_file(clan_id, region, team)
        prog(f"[TEAM] group {gid} saved ({len(accounts)} bots)")
        for i, a in enumerate(accounts):
            u = str(a["uid"])
            bot_state.register_account(str(a.get("account_id") or u), str(a.get("name") or f"RIHAN_{u[-4:]}"),
                                       region, int(a.get("level", 2) or 2), int(a.get("exp", 48) or 48), 0,
                                       a.get("jwt_token"), u, gid, str(clan_id))
            bot_state.account_workers[u] = asyncio.create_task(account_loop_guest(
                u, a["password"], region, clan_id, gid))
            prog(f"   [OK] bot {i+1}/{len(accounts)} live")
        prog(f"[READY] {len(accounts)} bots matchmaking")
        return accounts
    except Exception as e:
        prog(f"[ERR] {e}")
        return []
    finally:
        bot_state.creating = False
        bot_state.create_meta["active"] = False


# ==================== THEMES ====================
THEMES = {
    "aurora":  {"label": "Aurora",  "a1": "#22e3b3", "a2": "#8b5cf6", "bg": "#070a13"},
    "crimson": {"label": "Crimson", "a1": "#ff4d6d", "a2": "#ffa24d", "bg": "#0b0507"},
    "obsidian":{"label": "Obsidian","a1": "#7dd3fc", "a2": "#a3e635", "bg": "#05070b"},
    "sakura":  {"label": "Sakura",  "a1": "#f472b6", "a2": "#c084fc", "bg": "#0d0810"},
}
DEFAULT_THEME = load_settings().get("theme", "aurora")


def _theme_head() -> str:
    opts = "".join(f'<option value="{k}">{v["label"]}</option>' for k, v in THEMES.items())
    return f"""<script>
(function(){{var t=localStorage.getItem('rihan_theme')||'{DEFAULT_THEME}';
document.documentElement.dataset.theme=t;}})();
</script>"""


def _theme_switch_html() -> str:
    chips = "".join(
        f'<button class="th-chip" data-th="{k}" title="{v["label"]}" '
        f'style="--c1:{v["a1"]};--c2:{v["a2"]}"></button>' for k, v in THEMES.items())
    return f'<div class="th-bar">{chips}</div>'


@aiohttp.web.middleware
async def theme_middleware(request, handler):
    resp = await handler(request)
    if resp.content_type == "text/html" and getattr(resp, "text", None):
        if "__THEME_HEAD__" in resp.text:
            resp.text = resp.text.replace("__THEME_HEAD__", _theme_head())
        if "__THEME_BAR__" in resp.text:
            resp.text = resp.text.replace("__THEME_BAR__", _theme_switch_html())
    return resp


async def api_theme(request):
    if request.method == "POST":
        body = await request.json()
        t = str(body.get("theme", "aurora"))
        if t in THEMES:
            s = load_settings()
            s["theme"] = t
            save_settings(s)
            globals()["DEFAULT_THEME"] = t
            return aiohttp.web.json_response({"ok": True, "theme": t})
        return aiohttp.web.json_response({"ok": False})
    return aiohttp.web.json_response({"ok": True, "theme": DEFAULT_THEME, "themes": list(THEMES)})


# ==================== PAGE HANDLERS ====================
async def _page(name: str):
    p = os.path.join(TEMPLATES_DIR, name)
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as f:
            return aiohttp.web.Response(text=f.read(), content_type="text/html")
    return aiohttp.web.Response(text=f"<h1>{name} missing</h1>", content_type="text/html")


async def serve_login(request): return await _page("login.html")
async def serve_dashboard(request): return await _page("dashboard.html")
async def serve_index(request): return await _page("index.html")
async def serve_admin(request): return await _page("admin.html")


async def api_ping(request):
    return aiohttp.web.json_response({"pong": True, "app": "RIHAN GLORY", "mode": "UNLIMITED"})


async def api_engine(request):
    return aiohttp.web.json_response({"ok": True, "engine": antiban.stats(),
                                      "max_concurrent_matches": br_engine.MAX_CONCURRENT_MATCHES})


async def api_stats(request):
    accs = list(bot_state.accounts.values())
    online = sum(1 for a in accs if not a.get("is_paused") and any(
        k in str(a.get("status", "")).upper() for k in ("ONLINE", "IN_MATCH", "SEARCHING", "IN_TEAM", "CONNECTING")))
    up = max(1, int(time.time() - bot_state.start_time))
    return aiohttp.web.Response(
        text=json.dumps({
            "accounts": accs, "logs": bot_state.logs[-160:], "total_accounts": len(accs),
            "total_online": online,
            "total_matches": bot_state.total_matches,
            "total_matches_started": bot_state.matches_started,
            "total_active_matches": sum(int(a.get("active_matches", 0) or 0) for a in accs),
            "total_gained_exp": bot_state.total_exp_gained,
            "total_glory": _load_glory(), "uptime": up,
            "matches_per_hour": int(bot_state.matches_started / max(0.016, up / 3600)),
            "creating": bot_state.creating, "create_meta": bot_state.create_meta,
            "create_progress": bot_state.create_progress[-30:],
            "max_concurrent_matches": br_engine.MAX_CONCURRENT_MATCHES,
            "cooldowns": antiban.stats()["cooldowns"],
        }, default=str, ensure_ascii=False),
        content_type="application/json", charset="utf-8")


async def api_progress(request):
    return aiohttp.web.json_response({"creating": bot_state.creating,
                                      "create_meta": bot_state.create_meta,
                                      "create_progress": bot_state.create_progress[-50:]})


async def api_logs_clear(request):
    bot_state.logs = []
    return aiohttp.web.json_response({"ok": True})


async def api_create_team(request):
    body = await request.json()
    region = str(body.get("region", "BD")).upper()
    clan = str(body.get("clan_id", "")).strip() or "3101807266"
    count = max(1, int(body.get("count", 4)))
    if bot_state.creating:
        return aiohttp.web.json_response({"ok": False, "error": "creation in progress"})
    asyncio.create_task(create_four_accounts(region, clan, count))
    return aiohttp.web.json_response({"ok": True, "msg": f"creating {count} bots on {region}"})


async def api_account_add(request):
    b = await request.json()
    uid, pwd = str(b.get("uid", "")).strip(), str(b.get("password", "")).strip()
    if not uid or not pwd:
        return aiohttp.web.json_response({"ok": False, "error": "uid+password required"})
    bot_state.account_workers[uid] = asyncio.create_task(account_loop_guest(uid, pwd))
    return aiohttp.web.json_response({"ok": True})


async def api_account_delete(request):
    b = await request.json()
    uid = str(b.get("uid", "")).strip()
    for k in {uid, bot_state.game_to_auth_id.get(uid), bot_state.auth_to_game_id.get(uid)}:
        if not k:
            continue
        t = bot_state.account_workers.pop(k, None)
        if t:
            t.cancel()
        bot_state.accounts.pop(k, None)
        cache_invalidate(k)
    return aiohttp.web.json_response({"ok": True})


async def api_account_pause(request):
    b = await request.json()
    return aiohttp.web.json_response({"ok": True, "is_paused": bot_state.toggle_pause(str(b.get("uid", "")))})


async def api_account_pause_all(request):
    accs = list(bot_state.accounts.keys())
    new = not (all(bot_state.is_paused(u) for u in accs) if accs else False)
    for u in accs:
        bot_state.toggle_pause(u, new)
    return aiohttp.web.json_response({"ok": True, "all_paused": new})


async def api_account_restart(request):
    b = await request.json()
    uid = str(b.get("uid", "")).strip()
    k = bot_state._resolve_uid(uid)
    t = bot_state.account_workers.pop(k, None)
    if t:
        t.cancel()
    for team in load_all_team_files():
        for a in team.get("accounts", []):
            if str(a.get("uid")) in (uid, k):
                bot_state.account_workers[str(a["uid"])] = asyncio.create_task(account_loop_guest(
                    str(a["uid"]), str(a["password"]), team.get("region"), team.get("clan_id"),
                    str(team.get("group_id") or "default")))
                return aiohttp.web.json_response({"ok": True})
    return aiohttp.web.json_response({"ok": False, "error": "not found"})


async def api_teams(request):
    teams = load_all_team_files()
    out = []
    for t in teams:
        live = []
        for a in t.get("accounts", []):
            au = str(a.get("uid"))
            l = bot_state.get_account(au) or {}
            live.append({"uid": au, "nickname": l.get("nickname") or a.get("nickname"),
                         "status": l.get("status", "CONNECTING"), "is_paused": bot_state.is_paused(au),
                         "active_matches": int(l.get("active_matches", 0) or 0),
                         "matches_played": int(l.get("matches_played", 0) or 0),
                         "gained_exp": int(l.get("gained_exp", 0) or 0),
                         "cooldown": antiban.cooldown_left(au)})
        t["bots_live"] = live
        t["alive_bots"] = sum(1 for b in live if b["status"] in ("ONLINE", "IN_MATCH", "SEARCHING", "IN_TEAM"))
        out.append(t)
    return aiohttp.web.json_response({"ok": True, "teams": out})


async def api_team_action(request):
    b = await request.json()
    gid = str(b.get("group_id") or "")
    act = str(b.get("action") or "")
    n = 0
    for t in load_all_team_files():
        if str(t.get("group_id")) != gid:
            continue
        for a in t.get("accounts", []):
            u = str(a.get("uid"))
            if act == "pause":
                bot_state.toggle_pause(u, True)
                n += 1
            elif act == "resume":
                bot_state.toggle_pause(u, False)
                n += 1
            elif act == "restart":
                bot_state.account_workers[u] = asyncio.create_task(account_loop_guest(
                    u, str(a.get("password")), t.get("region"), t.get("clan_id"), gid))
                n += 1
    return aiohttp.web.json_response({"ok": True, "affected": n})


async def api_team_delete(request):
    b = await request.json()
    gid = str(b.get("group_id") or "")
    p = os.path.join(TEAMS_DIR, f"group_{gid}.json")
    if os.path.exists(p):
        d = _read_json(p, {})
        for a in d.get("accounts", []):
            u = str(a.get("uid"))
            t = bot_state.account_workers.pop(u, None)
            if t:
                t.cancel()
            bot_state.accounts.pop(u, None)
        os.remove(p)
        _invalidate_teams_memo()
        return aiohttp.web.json_response({"ok": True})
    return aiohttp.web.json_response({"ok": False, "error": "not found"})


async def api_clan_info(request):
    cid = str(request.rel_url.query.get("clan_id", "")).strip()
    hist = _read_json(CLAN_HISTORY_FILE, {})
    ch = hist.get(cid, {}) if isinstance(hist, dict) else {}
    return aiohttp.web.json_response({"ok": True, "clan_id": cid,
                                      "info": ch.get("last_info", {}),
                                      "history": ch.get("history", [])[-40:]})


# ---- auth ----
async def api_register(request):
    b = await request.json()
    u, p = str(b.get("username", "")).strip().lower(), str(b.get("password", "")).strip()
    if not u or len(p) < 4:
        return aiohttp.web.json_response({"ok": False, "error": "invalid"})
    users = load_users()
    if u in users:
        return aiohttp.web.json_response({"ok": False, "error": "exists"})
    users[u] = {"password": _hash_password(p), "is_admin": False, "credits": 20,
                "guilds": [], "created": time.time()}
    save_users(users)
    return aiohttp.web.json_response({"ok": True})


async def api_login(request):
    b = await request.json()
    u, p = str(b.get("username", "")).strip().lower(), str(b.get("password", "")).strip()
    users = load_users()
    rec = users.get(u)
    if not rec or rec.get("password") != _hash_password(p):
        return aiohttp.web.json_response({"ok": False, "error": "bad credentials"})
    tok = _make_session_token()
    _sessions[tok] = {"username": u, "is_admin": rec.get("is_admin", False)}
    r = aiohttp.web.json_response({"ok": True, "is_admin": rec.get("is_admin", False)})
    r.set_cookie("session", tok, max_age=604800, httponly=True)
    return r


async def api_logout(request):
    t = request.cookies.get("session")
    if t:
        _sessions.pop(t, None)
    r = aiohttp.web.json_response({"ok": True})
    r.del_cookie("session")
    return r


async def api_me(request):
    s = _current_user(request)
    if not s:
        return aiohttp.web.json_response({"ok": False})
    u = load_users().get(s["username"], {})
    return aiohttp.web.json_response({"ok": True, "username": s["username"],
                                      "is_admin": s.get("is_admin"), "credits": u.get("credits", 0),
                                      "guilds": u.get("guilds", [])})


async def api_redeem(request):
    s = _current_user(request)
    if not s:
        return aiohttp.web.json_response({"ok": False, "error": "login first"})
    code = str((await request.json()).get("code", "")).strip().upper()
    c = load_coupons()
    if code not in c or c[code].get("used_by"):
        return aiohttp.web.json_response({"ok": False, "error": "invalid coupon"})
    cr = int(c[code].get("credits", 0))
    c[code]["used_by"] = s["username"]
    save_coupons(c)
    users = load_users()
    users[s["username"]]["credits"] = users[s["username"]].get("credits", 0) + cr
    save_users(users)
    return aiohttp.web.json_response({"ok": True, "credits_added": cr})


async def api_start_guild(request):
    s = _current_user(request)
    if not s:
        return aiohttp.web.json_response({"ok": False, "error": "login first"})
    b = await request.json()
    cid = str(b.get("clan_id", "")).strip()
    cnt = max(1, int(b.get("count", 4)))
    reg = str(b.get("region", "BD")).upper()
    if not cid:
        return aiohttp.web.json_response({"ok": False, "error": "guild id required"})
    if bot_state.creating:
        return aiohttp.web.json_response({"ok": False, "error": "busy"})
    users = load_users()
    u = users.get(s["username"])
    if not u or u.get("credits", 0) < cnt:
        return aiohttp.web.json_response({"ok": False, "error": "insufficient credits"})
    u["credits"] -= cnt
    u.setdefault("guilds", []).append({"clan_id": cid, "count": cnt, "region": reg, "at": time.time()})
    save_users(users)
    asyncio.create_task(create_four_accounts(reg, cid, cnt, "RIHAN", s["username"]))
    return aiohttp.web.json_response({"ok": True, "credits_left": u["credits"]})


async def api_change_password(request):
    s = _current_user(request)
    if not s:
        return aiohttp.web.json_response({"ok": False})
    b = await request.json()
    users = load_users()
    u = users.get(s["username"])
    if not u or u.get("password") != _hash_password(str(b.get("old_password", ""))):
        return aiohttp.web.json_response({"ok": False, "error": "wrong password"})
    u["password"] = _hash_password(str(b.get("new_password", "")))
    save_users(users)
    return aiohttp.web.json_response({"ok": True})


async def api_history(request):
    s = _current_user(request)
    if not s:
        return aiohttp.web.json_response({"ok": False})
    g = load_users().get(s["username"], {}).get("guilds", [])
    g.sort(key=lambda x: x.get("at", 0), reverse=True)
    return aiohttp.web.json_response({"ok": True, "history": g})


async def api_notices(request):
    return aiohttp.web.json_response({"ok": True, "notices": [n for n in load_notices() if n.get("active", True)]})


# ---- admin ----
async def api_admin_login(request):
    if str((await request.json()).get("password", "")) != ADMIN_PASSWORD:
        return aiohttp.web.json_response({"ok": False, "error": "wrong admin password"})
    t = _make_session_token()
    _sessions[t] = {"username": "__admin__", "is_admin": True}
    r = aiohttp.web.json_response({"ok": True})
    r.set_cookie("session", t, max_age=86400, httponly=True)
    return r


def _admin_ok(request):
    s = _current_user(request)
    return bool(s and s.get("is_admin"))


async def api_admin_users(request):
    if not _admin_ok(request):
        return aiohttp.web.json_response({"ok": False})
    return aiohttp.web.json_response({"ok": True, "users": [
        {"username": k, "credits": v.get("credits", 0), "guilds": len(v.get("guilds", [])),
         "created": v.get("created", 0)} for k, v in load_users().items()]})


async def api_admin_user_action(request):
    if not _admin_ok(request):
        return aiohttp.web.json_response({"ok": False})
    b = await request.json()
    u, act = str(b.get("username", "")).lower(), str(b.get("action", ""))
    users = load_users()
    if act == "create_user":
        users[u] = {"password": _hash_password(str(b.get("password", "1234"))), "is_admin": False,
                    "credits": int(b.get("credits", 0)), "guilds": [], "created": time.time()}
    elif u in users:
        if act == "set_credits":
            users[u]["credits"] = int(b.get("credits", 0))
        elif act == "reset_password":
            users[u]["password"] = _hash_password(str(b.get("password", "1234")))
        elif act == "delete_user" and not users[u].get("is_admin"):
            users.pop(u)
    save_users(users)
    return aiohttp.web.json_response({"ok": True})


async def api_admin_coupons(request):
    if not _admin_ok(request):
        return aiohttp.web.json_response({"ok": False})
    return aiohttp.web.json_response({"ok": True, "coupons": [{"code": k, **v} for k, v in load_coupons().items()]})


async def api_admin_coupon_create(request):
    if not _admin_ok(request):
        return aiohttp.web.json_response({"ok": False})
    b = await request.json()
    cr, cnt = max(1, int(b.get("credits", 1))), max(1, min(20, int(b.get("count", 1))))
    c = load_coupons()
    codes = []
    for _ in range(cnt):
        code = "RIHAN-" + secrets.token_hex(4).upper()
        c[code] = {"credits": cr, "created": time.time(), "used_by": None}
        codes.append(code)
    save_coupons(c)
    return aiohttp.web.json_response({"ok": True, "codes": codes})


async def api_admin_coupon_delete(request):
    if not _admin_ok(request):
        return aiohttp.web.json_response({"ok": False})
    b = await request.json()
    c = load_coupons()
    if b.get("mode") == "used":
        for k in [k for k, v in c.items() if v.get("used_by")]:
            c.pop(k, None)
    elif b.get("code") in c:
        c.pop(b["code"])
    save_coupons(c)
    return aiohttp.web.json_response({"ok": True})


async def api_admin_notices(request):
    if not _admin_ok(request):
        return aiohttp.web.json_response({"ok": False})
    return aiohttp.web.json_response({"ok": True, "notices": load_notices()})


async def api_admin_notice_create(request):
    if not _admin_ok(request):
        return aiohttp.web.json_response({"ok": False})
    b = await request.json()
    n = load_notices()
    n.append({"id": secrets.token_hex(6), "title": b.get("title", ""), "message": b.get("message", ""),
              "active": True, "created": time.time()})
    save_notices(n)
    return aiohttp.web.json_response({"ok": True})


async def api_admin_notice_dismiss(request):
    if not _admin_ok(request):
        return aiohttp.web.json_response({"ok": False})
    i = str((await request.json()).get("id", ""))
    save_notices([n for n in load_notices() if n.get("id") != i])
    return aiohttp.web.json_response({"ok": True})


async def api_admin_stats(request):
    if not _admin_ok(request):
        return aiohttp.web.json_response({"ok": False})
    users = load_users()
    accs = list(bot_state.accounts.values())
    return aiohttp.web.json_response({
        "ok": True, "total_users": len(users),
        "total_credits": sum(int(u.get("credits", 0)) for u in users.values()),
        "total_coupons": len(load_coupons()),
        "total_glory": _load_glory(), "total_matches": bot_state.total_matches,
        "online_bots": sum(1 for a in accs if a.get("status") in ("ONLINE", "IN_MATCH", "SEARCHING")),
        "total_bots": len(accs),
        "active_matches": sum(int(a.get("active_matches", 0) or 0) for a in accs),
        "cooldowns": len(antiban.stats()["cooldowns"])})


async def api_admin_settings(request):
    if not _admin_ok(request):
        return aiohttp.web.json_response({"ok": False})
    if request.method == "POST":
        b = await request.json()
        for k, attr, cast, lo in (("max_concurrent_matches", "MAX_CONCURRENT_MATCHES", int, 0),
                                  ("match_idle_timeout", "MATCH_IDLE_TIMEOUT", float, 8.0),
                                  ("match_search_timeout", "MATCH_SEARCH_TIMEOUT", float, 15.0),
                                  ("token_cache_ttl", "TOKEN_CACHE_TTL", int, 300)):
            if k in b:
                setattr(br_engine, attr, max(lo, cast(b[k])))
    return aiohttp.web.json_response({"ok": True,
                                      "max_concurrent_matches": br_engine.MAX_CONCURRENT_MATCHES,
                                      "match_idle_timeout": br_engine.MATCH_IDLE_TIMEOUT,
                                      "match_search_timeout": br_engine.MATCH_SEARCH_TIMEOUT,
                                      "token_cache_ttl": br_engine.TOKEN_CACHE_TTL})


async def api_admin_bulk(request):
    if not _admin_ok(request):
        return aiohttp.web.json_response({"ok": False})
    a = str((await request.json()).get("action", ""))
    if a == "clear_logs":
        bot_state.logs = []
    elif a in ("pause_all", "resume_all"):
        for u in list(bot_state.accounts.keys()):
            bot_state.toggle_pause(u, a == "pause_all")
    elif a == "restart_all":
        for t in load_all_team_files():
            for acc in t.get("accounts", []):
                u = str(acc.get("uid"))
                bot_state.account_workers[u] = asyncio.create_task(account_loop_guest(
                    u, str(acc.get("password")), t.get("region"), t.get("clan_id"), str(t.get("group_id"))))
    return aiohttp.web.json_response({"ok": True})


async def api_admin_logs(request):
    if not _admin_ok(request):
        return aiohttp.web.json_response({"ok": False})
    return aiohttp.web.json_response({"ok": True, "logs": bot_state.logs[-200:]})


# ==================== APP ====================
def create_web_app() -> aiohttp.web.Application:
    app = aiohttp.web.Application(middlewares=[theme_middleware])
    app.router.add_get("/", serve_login)
    app.router.add_get("/login", serve_login)
    app.router.add_get("/dashboard", serve_dashboard)
    app.router.add_get("/index", serve_index)
    app.router.add_get("/admin-panel", serve_admin)
    app.router.add_static("/assets/", ASSETS_DIR, name="assets")

    app.router.add_get("/api/ping", api_ping)
    app.router.add_get("/api/engine", api_engine)
    app.router.add_get("/api/stats", api_stats)
    app.router.add_get("/api/progress", api_progress)
    app.router.add_post("/api/logs/clear", api_logs_clear)
    app.router.add_get("/api/theme", api_theme)
    app.router.add_post("/api/theme", api_theme)

    app.router.add_post("/api/create_team", api_create_team)
    app.router.add_post("/api/account/add", api_account_add)
    app.router.add_post("/api/account/delete", api_account_delete)
    app.router.add_post("/api/account/pause", api_account_pause)
    app.router.add_post("/api/account/pause_all", api_account_pause_all)
    app.router.add_post("/api/account/restart", api_account_restart)
    app.router.add_get("/api/teams", api_teams)
    app.router.add_post("/api/team/action", api_team_action)
    app.router.add_post("/api/team/delete", api_team_delete)
    app.router.add_get("/api/clan/info", api_clan_info)

    app.router.add_post("/api/auth/register", api_register)
    app.router.add_post("/api/auth/login", api_login)
    app.router.add_post("/api/auth/logout", api_logout)
    app.router.add_get("/api/auth/me", api_me)
    app.router.add_post("/api/user/redeem", api_redeem)
    app.router.add_post("/api/user/start_guild", api_start_guild)
    app.router.add_post("/api/user/change_password", api_change_password)
    app.router.add_get("/api/user/history", api_history)
    app.router.add_get("/api/notices", api_notices)

    app.router.add_post("/api/admin/login", api_admin_login)
    app.router.add_get("/api/admin/users", api_admin_users)
    app.router.add_post("/api/admin/user/action", api_admin_user_action)
    app.router.add_get("/api/admin/coupons", api_admin_coupons)
    app.router.add_post("/api/admin/coupon/create", api_admin_coupon_create)
    app.router.add_post("/api/admin/coupon/delete", api_admin_coupon_delete)
    app.router.add_get("/api/admin/notices", api_admin_notices)
    app.router.add_post("/api/admin/notice/create", api_admin_notice_create)
    app.router.add_post("/api/admin/notice/dismiss", api_admin_notice_dismiss)
    app.router.add_get("/api/admin/stats", api_admin_stats)
    app.router.add_get("/api/admin/settings", api_admin_settings)
    app.router.add_post("/api/admin/settings", api_admin_settings)
    app.router.add_post("/api/admin/bulk", api_admin_bulk)
    app.router.add_get("/api/admin/logs", api_admin_logs)
    return app


async def main():
    _pc("=" * 56, C.M)
    _pc("   R I H A N   G L O R Y   V 4   ·   U N L I M I T E D", C.M)
    _pc("=" * 56, C.M)
    app = create_web_app()
    runner = aiohttp.web.AppRunner(app)
    await runner.setup()
    await aiohttp.web.TCPSite(runner, WEB_HOST, WEB_PORT).start()
    _pc(f"[OK] server → http://localhost:{WEB_PORT}", C.G)

    for team in load_all_team_files():
        gid, reg, clan = team.get("group_id", "default"), team.get("region", "BD"), team.get("clan_id", "")
        for a in team.get("accounts", []):
            u, p = str(a.get("uid")), str(a.get("password"))
            if u and p and u not in bot_state.account_workers:
                bot_state.register_account(str(a.get("account_id") or u), a.get("nickname", f"RIHAN_{u[-4:]}"),
                                           reg, 2, 48, 0, a.get("jwt_token"), u, gid, str(clan))
                bot_state.account_workers[u] = asyncio.create_task(
                    account_loop_guest(u, p, reg, clan, gid))
    while True:
        await asyncio.sleep(3600)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        _pc("stopped", C.Y)