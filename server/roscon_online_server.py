import base64
import io
import json
import os
import random
import re
import string
import tempfile
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
import wave
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

try:
    import speech_recognition as sr  # type: ignore
except Exception:
    sr = None

BASE_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = BASE_DIR / "app" / "src" / "main" / "assets" / "web"
DATA_DIR = BASE_DIR / "app" / "src" / "main" / "assets" / "data"
DATA_FILE = DATA_DIR / "base_pack_es.json"
MANIFEST_FILE = DATA_DIR / "themes_manifest.json"
VOICE_DIR = BASE_DIR / "app" / "src" / "main" / "assets" / "voice"
VOICE_PACK_ZIP = BASE_DIR / "voice_pack.zip"

ROSCO_LETTERS = [
    "A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "L", "M",
    "N", "Ñ", "O", "P", "Q", "R", "S", "T", "U", "V", "X", "Z",
]
ROSCO_LETTERS_EN = [
    "A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L",
    "M", "N", "O", "P", "Q", "R", "S", "T", "U", "V", "W", "Y",
]

PACK_FILES = {
    "es": "base_pack_es.json",
    "en": "en_pack.json",
    "fr": "fr_pack.json",
    "de": "de_pack.json",
    "pt": "pt_pack.json",
    "it": "it_pack.json",
}

DIFF_CONFIG = {
    "facil": {"turnTime": 0, "hints": 6},
    "dificil": {"turnTime": 25, "hints": 2},
    "subita": {"turnTime": 10, "hints": 0},
}


def verify_spoken_match(spoken_raw: str, q: dict, locale: str = "es-ES") -> bool:
    return _is_smart_answer_match(spoken_raw, q, locale)


def _safe_int(val, default: int = 0) -> int:
    try:
        return int(val)
    except Exception:
        return default


def _sanitize_played_keys(raw) -> set:
    if not isinstance(raw, list):
        return set()
    out = set()
    for item in raw[:10000]:
        if isinstance(item, str) and item:
            out.add(item[:120])
    return out

DEFAULT_THEME = "general"
CONTAINS_OK = {"Ñ", "Q", "X", "Z", "U"}
WIKI_WORD_RE = re.compile(r"^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{3,14}$")

WIKI_THEME_CATS = {
    "navidad": ["Categoría:Navidad", "Categoría:Gastronomía_navideña", "Categoría:Villancicos", "Categoría:Tradiciones_navideñas"],
    "futbol": ["Categoría:Fútbol", "Categoría:Equipos_de_fútbol_de_España", "Categoría:Futbolistas_de_España", "Categoría:Estadios_de_fútbol_de_España", "Categoría:Terminología_futbolística"],
    "entretenimiento": ["Categoría:Cine", "Categoría:Películas_de_animación", "Categoría:Géneros_musicales", "Categoría:Instrumentos_musicales", "Categoría:Series_de_televisión"],
    "historia": ["Categoría:Historia_de_España", "Categoría:Antiguo_Egipto", "Categoría:Imperio_romano", "Categoría:Países_de_Europa", "Categoría:Capitales_de_Europa", "Categoría:Ríos_de_España"],
    "ciencia": ["Categoría:Astronomía", "Categoría:Elementos_químicos", "Categoría:Mamíferos", "Categoría:Aves", "Categoría:Anatomía_humana", "Categoría:Inventos"],
    "infantil": ["Categoría:Frutas", "Categoría:Animales_domésticos", "Categoría:Cuentos_de_hadas", "Categoría:Colores", "Categoría:Juguetes"],
}

CODE_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def norm_es(s: str) -> str:
    if not s:
        return ""
    s = s.lower().strip().replace("ñ", "\x01")
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    s = s.replace("\x01", "ñ")
    return re.sub(r"\s+", " ", re.sub(r"[^a-zñ0-9\s]", " ", s)).strip()


def sanitize_key(raw_id: str) -> str:
    out = []
    for ch in str(raw_id or ""):
        if ch in ("Ñ", "ñ"):
            out.append("ENYE")
        elif ch.isalnum() or ch in ("_", "-"):
            out.append(ch)
    return "".join(out)


def question_key(q: dict) -> str:
    return f"{q['Letter']}|{norm_es(q['Answer'])}"


def load_themes_manifest() -> dict:
    if not MANIFEST_FILE.exists():
        return {"general": {"id": "general", "title": "Cultura General", "dataFile": "base_pack_es.json"}}
    rows = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
    return {r["id"]: r for r in rows if r.get("id")}


THEMES_MAP = load_themes_manifest()
THEME_CACHE = {}
LANG_PACK_CACHE = {}


def _short_lang(raw_lang: str) -> str:
    s = str(raw_lang or "es").strip().lower()[:2]
    if s in PACK_FILES and (DATA_DIR / PACK_FILES[s]).exists():
        return s
    return "es"


def load_lang_pool_by_letter(lang_code: str) -> dict:
    code = _short_lang(lang_code)
    fname = PACK_FILES.get(code, "base_pack_es.json")
    fpath = DATA_DIR / fname
    if not fpath.exists() and code != "es" and DATA_FILE.exists():
        code = "es"
        fpath = DATA_FILE
    letters = ROSCO_LETTERS if code == "es" else ROSCO_LETTERS_EN
    mtime = fpath.stat().st_mtime if fpath.exists() else 0
    cached = LANG_PACK_CACHE.get(code)
    if cached and cached["mtime"] == mtime:
        return cached["by_letter"]

    by_l = {l: [] for l in letters}
    seen = set()

    def _ingest_rows(rows_list):
        for q in (rows_list or []):
            l = str(q.get("Letter") or "").upper()
            if l in by_l and q.get("Answer") and q.get("Clue"):
                k = f"{l}|{norm_es(q['Answer'])}"
                if k not in seen:
                    seen.add(k)
                    by_l[l].append(q)

    if fpath.exists():
        try:
            _ingest_rows(json.loads(fpath.read_text(encoding="utf-8")))
        except Exception:
            pass
    if code == "es":
        for meta in THEMES_MAP.values():
            tf = DATA_DIR / meta.get("dataFile", "base_pack_es.json")
            if tf.exists() and tf != fpath:
                try:
                    _ingest_rows(json.loads(tf.read_text(encoding="utf-8")))
                except Exception:
                    pass
    LANG_PACK_CACHE[code] = {"mtime": mtime, "by_letter": by_l}
    return by_l


def load_theme_by_letter(theme_id: str) -> dict:
    return load_lang_pool_by_letter("es")


def ensure_voice_pack():
    global VOICE_DIR
    existing = sum(1 for p in VOICE_DIR.glob("*.ogg")) if VOICE_DIR.exists() else 0
    zips = [p for p in (VOICE_PACK_ZIP, BASE_DIR / "voice_navidad.zip") if p.exists()]
    if existing >= 950 or not zips:
        return
    for target_dir in (VOICE_DIR, Path(tempfile.gettempdir()) / "roscon_voice"):
        try:
            target_dir.mkdir(parents=True, exist_ok=True)
            for zpath in zips:
                with zipfile.ZipFile(zpath, "r") as zf:
                    for info in zf.infolist():
                        if not info.is_dir():
                            fname = Path(info.filename).name
                            if fname.lower().endswith((".ogg", ".mp3")):
                                (target_dir / fname).write_bytes(zf.read(info))
            VOICE_DIR = target_dir
            print(f"Extracted Fenrir voice pack to {VOICE_DIR}", flush=True)
            return
        except Exception as exc:
            print(f"Voice pack extract fallback ({target_dir}): {exc}", flush=True)


ensure_voice_pack()


def _load_all_questions() -> list:
    seen = set()
    merged = []
    for tid in THEMES_MAP:
        for pool in load_theme_by_letter(tid).values():
            for q in pool:
                k = question_key(q)
                if k not in seen:
                    seen.add(k)
                    merged.append(q)
    if DATA_FILE.exists():
        for q in json.loads(DATA_FILE.read_text(encoding="utf-8")):
            if q.get("Letter") in ROSCO_LETTERS and q.get("Answer") and q.get("Clue"):
                k = question_key(q)
                if k not in seen:
                    seen.add(k)
                    merged.append(q)
    return merged


ALL_QUESTIONS = _load_all_questions()
GLOBAL_BY_LETTER = {l: [] for l in ROSCO_LETTERS}
for _q in ALL_QUESTIONS:
    if _q.get("Letter") in GLOBAL_BY_LETTER:
        GLOBAL_BY_LETTER[_q["Letter"]].append(_q)

DAILY_SCORES_FILE = Path(tempfile.gettempdir()) / "roscon_daily_scores_v2.json"
DAILY_BOARDS = {}
try:
    if DAILY_SCORES_FILE.exists():
        DAILY_BOARDS = json.loads(DAILY_SCORES_FILE.read_text(encoding="utf-8"))
except Exception:
    DAILY_BOARDS = {}


def get_today_es() -> str:
    # Europe/Madrid UTC+1 winter date
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() + 3600))


def save_daily_boards():
    try:
        # Keep recent 14 days in RAM and on disk so memory & file stay tiny
        keep = set(sorted(DAILY_BOARDS.keys())[-14:])
        for k in list(DAILY_BOARDS.keys()):
            if k not in keep:
                del DAILY_BOARDS[k]
        trimmed = {k: DAILY_BOARDS[k] for k in sorted(keep)}
        DAILY_SCORES_FILE.write_text(json.dumps(trimmed, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def get_daily_leaderboard(date_str: str) -> list:
    entries = list((DAILY_BOARDS.get(date_str) or {}).values())
    entries.sort(key=lambda e: (-int(e.get("correct", 0)), -int(e.get("score", 0)), int(e.get("elapsedSec", 9999))))
    out = []
    for idx, item in enumerate(entries[:25], 1):
        row = dict(item)
        row["rank"] = idx
        out.append(row)
    return out


def build_daily_challenge(date_str: str) -> dict:
    try:
        yr, mo, dy = [int(x) for x in date_str.split("-")]
        day_ordinal = yr * 372 + mo * 31 + dy
    except Exception:
        day_ordinal = int(time.time() // 86400)

    rng_day = random.Random(f"ROSCON_DAILY_V2_{date_str}")
    voiced = get_voiced_keys()
    theme_order = [t for t in ("navidad", "futbol", "entretenimiento", "historia", "ciencia") if t in THEMES_MAP]
    if not theme_order:
        theme_order = list(THEMES_MAP.keys())

    by_letter = {l: [] for l in ROSCO_LETTERS}
    seen = set()
    for tid in theme_order:
        tmap = load_theme_by_letter(tid)
        for l in ROSCO_LETTERS:
            for q in tmap.get(l, []):
                na = norm_es(q.get("Answer", ""))
                if not na or f"{l}|{na}" in seen:
                    continue
                seen.add(f"{l}|{na}")
                by_letter[l].append(q)

    # Also include voiced questions from GLOBAL_BY_LETTER (base_pack_es) so daily Rosco has 75+ unique voiced days
    if voiced:
        for l in ROSCO_LETTERS:
            for q in GLOBAL_BY_LETTER.get(l, []):
                if sanitize_key(q.get("Id", "")) not in voiced:
                    continue
                na = norm_es(q.get("Answer", ""))
                if not na or f"{l}|{na}" in seen:
                    continue
                seen.add(f"{l}|{na}")
                by_letter[l].append(q)

    items = []
    used_answers = set()
    for l in ROSCO_LETTERS:
        pool = by_letter[l] or GLOBAL_BY_LETTER.get(l, [])
        if not pool:
            continue
        vpool = [q for q in pool if sanitize_key(q.get("Id", "")) in voiced] if voiced else []
        cands = vpool if vpool else pool
        cands_sorted = sorted(cands, key=lambda q: str(q.get("Id", "")))
        # Deterministic shuffle per letter + rotational index by day_ordinal -> ZERO repeats across consecutive days!
        letter_rng = random.Random(f"ROSCON_DAILY_CYCLE_V2_{l}")
        letter_rng.shuffle(cands_sorted)
        n = len(cands_sorted)
        pick = cands_sorted[day_ordinal % n]
        for offset in range(n):
            cand = cands_sorted[(day_ordinal + offset) % n]
            if norm_es(cand.get("Answer", "")) not in used_answers:
                pick = cand
                break
        used_answers.add(norm_es(pick.get("Answer", "")))
        items.append(pick)

    prize_idx = rng_day.randrange(len(items)) if items else 0
    haba_idx = rng_day.randrange(len(items)) if len(items) <= 1 else (prize_idx + 1 + rng_day.randrange(len(items) - 1)) % len(items)
    return {
        "date": date_str,
        "timeLimit": 240,
        "hints": 3,
        "prizeIndex": prize_idx,
        "habaIndex": haba_idx,
        "questions": items,
    }


_VOICED_KEYS_CACHE = None


def get_voiced_keys() -> set:
    global _VOICED_KEYS_CACHE
    if _VOICED_KEYS_CACHE is not None:
        return _VOICED_KEYS_CACHE
    keys = set()
    if VOICE_DIR.exists():
        for p in VOICE_DIR.iterdir():
            if p.suffix.lower() in (".ogg", ".mp3") and p.stat().st_size > 1500:
                keys.add(p.stem)
    if not keys:
        vk_file = DATA_DIR / "voiced_keys.json"
        if vk_file.exists():
            try:
                keys.update(json.loads(vk_file.read_text(encoding="utf-8")))
            except Exception:
                pass
    _VOICED_KEYS_CACHE = keys
    return keys


def fetch_unlimited_wiki_questions(theme_id: str, diff: str, exclude_keys: set, count: int = 36) -> list:
    cats = WIKI_THEME_CATS.get(theme_id, WIKI_THEME_CATS["historia"])
    chosen_cats = random.sample(cats, min(2, len(cats)))
    found = []
    seen = set(exclude_keys)

    for cat in chosen_cats:
        if len(found) >= count:
            break
        try:
            q_url = (
                "https://es.wikipedia.org/w/api.php?action=query&generator=categorymembers"
                f"&gcmtitle={urllib.parse.quote(cat)}&gcmnamespace=0&gcmlimit=50"
                "&prop=extracts&exintro=1&explaintext=1&exsentences=1&format=json"
            )
            req = urllib.request.Request(q_url, headers={"User-Agent": "RosconDeReyesOnline/1.0"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            pages = list((data.get("query") or {}).get("pages", {}).values())
            random.shuffle(pages)
            for p in pages:
                title = (p.get("title") or "").strip()
                if not WIKI_WORD_RE.match(title):
                    continue
                ans_n = norm_es(title)
                first_l = ans_n[0].upper()
                letter = None
                mode = "StartsWith"
                if first_l in ROSCO_LETTERS:
                    letter = first_l
                else:
                    for cl in CONTAINS_OK:
                        if cl.lower() in ans_n:
                            letter = cl
                            mode = "Contains"
                            break
                if not letter:
                    continue
                key = f"{letter}|{ans_n}"
                if key in seen:
                    continue
                clue = re.sub(r"\([^)]*\)", "", p.get("extract") or "")
                clue = re.sub(r"\s+", " ", clue).strip()
                dot = clue.find(".")
                if dot >= 22:
                    clue = clue[: dot + 1].strip()
                # Strip leading subject "<Title> es/fue ..." so clue doesn't leak answer
                clue = re.sub(
                    r"^[^.,;:]{0,36}" + re.escape(title) + r"[^.,;:]{0,20}\b(es|fue|son|era|se refiere a)\b\s*",
                    "",
                    clue,
                    flags=re.IGNORECASE,
                ).strip()
                if not clue or len(clue) < 22 or len(clue) > 94:
                    continue
                clue_n = norm_es(clue)
                if ans_n in clue_n or (len(ans_n) >= 5 and ans_n[:5] in clue_n):
                    continue
                clue = clue[0].upper() + clue[1:]
                if not clue.endswith("."):
                    clue += "."
                if len(clue) > 95:
                    continue
                seen.add(key)
                found.append({
                    "Id": f"UNLIM_{theme_id.upper()}_{letter}_{int(time.time())}_{len(found)}",
                    "Letter": letter,
                    "Mode": mode,
                    "Category": theme_id,
                    "Clue": clue,
                    "Answer": title,
                    "AcceptedVariants": [],
                    "Difficulty": diff,
                    "PackId": f"unlimited_{theme_id}",
                })
                if len(found) >= count:
                    break
        except Exception:
            continue
    return found


def build_shared_rosco(excluded_keys: set, theme_id: str = DEFAULT_THEME, diff: str = "facil", lang: str = "es") -> list:
    lang_code = _short_lang(lang)
    by_letter = load_lang_pool_by_letter(lang_code)
    letters = list(by_letter.keys())
    voiced = get_voiced_keys()
    chosen = []
    chosen_answers = set()
    target_diff = "dificil" if diff == "dificil" else "facil"

    banned_answers = set()
    banned_ids = set()
    for k in (excluded_keys or set()):
        ks = str(k)
        if ks.startswith("ans:"):
            banned_answers.add(ks[4:])
        elif ks.startswith("id:"):
            banned_ids.add(ks[3:])
        elif "|" in ks:
            banned_answers.add(ks.split("|", 1)[1])

    def can_use(q: dict) -> bool:
        na = norm_es(q.get("Answer", ""))
        if not na or na in banned_answers:
            return False
        if question_key(q) in excluded_keys:
            return False
        if q.get("Id") and str(q["Id"]) in banned_ids:
            return False
        for v in (q.get("AcceptedVariants") or []):
            nv = norm_es(v)
            if nv and nv in banned_answers:
                return False
        return True

    for l in letters:
        pool = list(by_letter.get(l, []))
        random.shuffle(pool)
        fresh = [q for q in pool if can_use(q)]
        if not fresh and lang_code == "es":
            gpool = list(GLOBAL_BY_LETTER.get(l, []))
            random.shuffle(gpool)
            gvoiced = [q for q in gpool if sanitize_key(q.get("Id", "")) in voiced and can_use(q)]
            fresh = gvoiced if gvoiced else [q for q in gpool if can_use(q)]
        if not fresh:
            fresh = [q for q in pool if norm_es(q.get("Answer", "")) not in chosen_answers] or pool
        if not fresh:
            continue

        fresh_diff = [
            q for q in fresh
            if (
                (q.get("Difficulty", "facil").lower() in ("dificil", "normal"))
                if target_diff == "dificil"
                else (q.get("Difficulty", "facil").lower() == "facil")
            )
        ]
        diff_pool = fresh_diff if fresh_diff else fresh
        fresh_voiced = [q for q in diff_pool if sanitize_key(q.get("Id", "")) in voiced] if lang_code == "es" else []
        candidates = fresh_voiced if fresh_voiced else diff_pool
        pick = random.choice(candidates)
        pick_ans = norm_es(pick.get("Answer", ""))
        if pick_ans:
            banned_answers.add(pick_ans)
            chosen_answers.add(pick_ans)
        if pick.get("Id"):
            banned_ids.add(str(pick["Id"]))
        for v in (pick.get("AcceptedVariants") or []):
            nv = norm_es(v)
            if nv:
                banned_answers.add(nv)
        chosen.append(pick)
    return chosen


LOCK = threading.RLock()
ROOMS = {}
QUEUE = {}  # playerId -> {playerId, name, diff, playedKeys, joinedAt, lastSeen, matchedRoomCode}


def make_room_code() -> str:
    for _ in range(50):
        code = "".join(random.choice(CODE_CHARS) for _ in range(4))
        if code not in ROOMS:
            return code
    return "".join(random.choice(CODE_CHARS) for _ in range(5))


def make_player_obj(pid: str, name: str, hints: int, seat: int, avatar: str = "melchor") -> dict:
    clean_name = (name or f"Jugador {seat + 1}").strip()[:18] or f"Jugador {seat + 1}"
    clean_avatar = (avatar or "melchor").strip()[:24] or "melchor"
    return {
        "playerId": pid,
        "id": seat,
        "name": clean_name,
        "avatar": clean_avatar,
        "score": 0,
        "correct": 0,
        "wrong": 0,
        "streak": 0,
        "bestStreak": 0,
        "timeUsedMs": 0,
        "hintsLeft": hints,
        "foundKing": False,
        "foundHaba": False,
    }


def start_match_in_room(room: dict):
    cfg = DIFF_CONFIG.get(room["diff"], DIFF_CONFIG["facil"])
    excluded = set(room.get("excludedKeys", set()))
    rosco = build_shared_rosco(excluded, room.get("theme", DEFAULT_THEME), room.get("diff", "facil"), room.get("lang", "es"))
    for q in rosco:
        excluded.add(question_key(q))
    room["excludedKeys"] = excluded

    room["items"] = [
        {
            "q": q,
            "status": "pending",
            "revealed": [0] if q.get("Mode") == "StartsWith" else [],
        }
        for q in rosco
    ]
    n = len(room["items"])
    prize_idx = random.randrange(n) if n > 0 else -1
    haba_idx = prize_idx
    while n > 1 and haba_idx == prize_idx:
        haba_idx = random.randrange(n)

    room["prizeIndex"] = prize_idx
    room["habaIndex"] = haba_idx
    room["prizeFound"] = False
    room["habaFound"] = False
    room["currentIndex"] = 0
    room["currentPlayerIndex"] = 0
    room["timeLimit"] = cfg["turnTime"]
    room["turnStartedAt"] = time.time()
    room["lap"] = 1
    room["consecutivePassTurns"] = 0
    room["winnerSeat"] = -1
    room["seed"] = f"{int(time.time() * 1000)}_{random.randrange(100000, 999999)}"
    room["status"] = "playing"
    room["readyPlayers"] = set()
    room["firstReadyAt"] = 0.0
    room["countdownStartAt"] = 0.0
    room.setdefault("rtcSignals", [])
    room.setdefault("rtcSeq", 0)
    room["legacyVoiceQueue"] = []
    room["legacyVoiceSeq"] = 0
    room["tiebreakerActive"] = False
    room["tiebreakerRound"] = 0
    room["tiebreakerLevel"] = 1
    room["tiebreakerLevelLabel"] = "Nivel 1"
    room["tiebreakerQueue"] = []
    room["tiebreakerResults"] = [None, None]
    room["tiebreakerWinnerSeat"] = -1
    room["finishReason"] = ""
    for seat, p in enumerate(room["players"]):
        p["score"] = 0
        p["correct"] = 0
        p["wrong"] = 0
        p["streak"] = 0
        p["bestStreak"] = 0
        p["timeUsedMs"] = 0
        p["hintsLeft"] = cfg["hints"]
        p["foundKing"] = False
        p["foundHaba"] = False

    room["eventSeq"] += 1
    room["lastEvent"] = {
        "seq": room["eventSeq"],
        "type": "start",
        "actorIndex": 0,
        "actorName": room["players"][0]["name"],
        "letter": room["items"][0]["q"]["Letter"] if room["items"] else "A",
        "surprise": "none",
        "pts": 0,
    }
    room["version"] += 1
    room["updatedAt"] = time.time()


READY_TIMEOUT_SEC = 30.0
COUNTDOWN_TOTAL_SEC = 3.6


def check_room_lifecycle(room: dict) -> bool:
    """Advances countdown->playing or ready/rematch->cancelled(timeout) under LOCK. Returns True if mutated."""
    now = time.time()
    status = room.get("status")
    if status in ("ready", "finished"):
        ready_set = room.get("readyPlayers") or set()
        first_at = float(room.get("firstReadyAt") or 0.0)
        if len(ready_set) == 1 and first_at > 0.0 and (now - first_at) >= READY_TIMEOUT_SEC:
            room["status"] = "rematch_cancelled" if status == "finished" else "cancelled"
            room["finishReason"] = "rematch_timeout" if status == "finished" else "ready_timeout"
            room["readyPlayers"] = set()
            room["firstReadyAt"] = 0.0
            room["countdownStartAt"] = 0.0
            room["version"] += 1
            room["updatedAt"] = now
            room["cond"].notify_all()
            return True
    elif status == "countdown":
        cd_at = float(room.get("countdownStartAt") or 0.0)
        if cd_at > 0.0 and (now - cd_at) >= COUNTDOWN_TOTAL_SEC:
            start_match_in_room(room)
            room["cond"].notify_all()
            return True
    return False


def _schedule_room_lifecycle_check(code: str, delay_sec: float):
    def _cb():
        with LOCK:
            room = ROOMS.get(code)
            if room:
                check_room_lifecycle(room)
    t = threading.Timer(delay_sec, _cb)
    t.daemon = True
    t.start()


def serialize_room(room: dict, viewer_pid: str = "") -> dict:
    my_seat = -1
    for i, p in enumerate(room["players"]):
        if p["playerId"] == viewer_pid:
            my_seat = i
            break

    now = time.time()
    time_rem = 0
    if room["status"] == "playing" and room["timeLimit"] > 0:
        elapsed = max(0, int(now - room["turnStartedAt"]))
        time_rem = max(0, room["timeLimit"] - elapsed)

    ready_list = sorted(list(room.get("readyPlayers") or set()))
    first_at = float(room.get("firstReadyAt") or 0.0)
    ready_rem = 0
    if room["status"] == "ready" and len(ready_list) == 1 and first_at > 0.0:
        ready_rem = max(0, int(READY_TIMEOUT_SEC - (now - first_at)))

    cd_at = float(room.get("countdownStartAt") or 0.0)
    cd_elapsed = max(0.0, now - cd_at) if (room["status"] == "countdown" and cd_at > 0.0) else 0.0

    return {
        "roomCode": room["code"],
        "status": room["status"],
        "diff": room["diff"],
        "version": room["version"],
        "mySeat": my_seat,
        "readyPlayers": ready_list,
        "readyRemaining": ready_rem,
        "countdownStartAt": cd_at,
        "countdownElapsed": round(cd_elapsed, 3),
        "tiebreakerActive": bool(room.get("tiebreakerActive", False)),
        "tiebreakerRound": int(room.get("tiebreakerRound", 0)),
        "tiebreakerLevel": int(room.get("tiebreakerLevel", 1)),
        "tiebreakerLevelLabel": str(room.get("tiebreakerLevelLabel") or "Nivel 1"),
        "tiebreakerResults": list(room.get("tiebreakerResults") or [None, None]),
        "tiebreakerWinnerSeat": int(room.get("tiebreakerWinnerSeat", -1)),
        "winnerSeat": int(room.get("winnerSeat", -1)),
        "seed": str(room.get("seed") or ""),
        "players": [
            {k: v for k, v in p.items() if k != "playerId"}
            for p in room["players"]
        ],
        "items": [
            {**it, "revealed": list(it.get("revealed") or [])}
            for it in room["items"]
        ],
        "currentIndex": room["currentIndex"],
        "currentPlayerIndex": room["currentPlayerIndex"],
        "timeLimit": room["timeLimit"],
        "timeRemaining": time_rem,
        "lap": room["lap"],
        "prizeIndex": room["prizeIndex"] if (room["prizeFound"] or room["status"] == "finished") else -1,
        "habaIndex": room["habaIndex"] if (room["habaFound"] or room["status"] == "finished") else -1,
        "prizeFound": room["prizeFound"],
        "habaFound": room["habaFound"],
        "finishReason": room["finishReason"],
        "lastEvent": dict(room["lastEvent"]) if isinstance(room.get("lastEvent"), dict) else None,
    }


def _pick_tiebreaker_questions(room: dict, round_num: int) -> tuple[list, int, str]:
    """Picks 2 fresh unused questions (1 for P1, 1 for P2) with progressive difficulty."""
    if round_num == 1:
        level_num = 2
        level_label = "Nivel 2"
        pref_diffs = ("normal", "dificil", "facil")
    elif round_num == 2:
        level_num = 3
        level_label = "Nivel 3"
        pref_diffs = ("dificil", "normal", "facil")
    else:
        level_num = 4
        level_label = "Nivel Máximo"
        pref_diffs = ("dificil", "normal", "facil")

    excluded = set(room.get("excludedKeys") or set())
    banned_answers = set()
    banned_ids = set()
    for k in excluded:
        ks = str(k)
        if ks.startswith("ans:"):
            banned_answers.add(ks[4:])
        elif ks.startswith("id:"):
            banned_ids.add(ks[3:])
        elif "|" in ks:
            banned_answers.add(ks.split("|", 1)[1])
    for it in (room.get("items") or []):
        q = it.get("q") or {}
        na = norm_es(q.get("Answer", ""))
        if na:
            banned_answers.add(na)
        if q.get("Id"):
            banned_ids.add(str(q["Id"]))

    voiced = get_voiced_keys()
    lang_code = _short_lang(room.get("lang", "es"))
    lang_by_l = load_lang_pool_by_letter(lang_code)
    tb_letters = list(lang_by_l.keys())
    all_candidates = []
    seen_ids = set()
    sources = (lang_by_l, GLOBAL_BY_LETTER) if lang_code == "es" else (lang_by_l,)
    for source in sources:
        for l in tb_letters:
            for q in source.get(l, []):
                qid = str(q.get("Id") or "")
                na = norm_es(q.get("Answer", ""))
                if not na or na in banned_answers:
                    continue
                if question_key(q) in excluded:
                    continue
                if qid and (qid in banned_ids or qid in seen_ids):
                    continue
                if qid:
                    seen_ids.add(qid)
                all_candidates.append(q)

    picked = []
    picked_letters = set()
    cur_letter = ""
    cur_items = room.get("items") or []
    cur_idx = int(room.get("currentIndex", -1))
    if 0 <= cur_idx < len(cur_items):
        cur_letter = str((cur_items[cur_idx].get("q") or {}).get("Letter") or "")
    for diff_name in pref_diffs:
        if len(picked) >= 2:
            break
        tier = [q for q in all_candidates if str(q.get("Difficulty", "facil")).lower() == diff_name]
        if round_num >= 3 and diff_name == "dificil":
            # Prefer longer/harder words on max level rounds
            tier.sort(key=lambda x: len(str(x.get("Answer", ""))), reverse=True)
            tier = tier[: max(12, len(tier) // 2)]
        random.shuffle(tier)
        # Prefer voiced questions first
        tier.sort(key=lambda x: 0 if sanitize_key(x.get("Id", "")) in voiced else 1)
        for q in tier:
            na = norm_es(q.get("Answer", ""))
            if na in banned_answers:
                continue
            if len(picked) == 0 and cur_letter and q.get("Letter") == cur_letter and len(tier) > 4:
                continue
            if len(picked) == 1 and q.get("Letter") in picked_letters and len(tier) > 4:
                continue
            picked.append(q)
            picked_letters.add(q.get("Letter"))
            banned_answers.add(na)
            excluded.add(question_key(q))
            if q.get("Id"):
                banned_ids.add(str(q["Id"]))
            if len(picked) >= 2:
                break

    if len(picked) < 2:
        # Ultra-safe fallback if bank is nearly exhausted
        fallback_pool = [q for l in tb_letters for q in lang_by_l.get(l, [])]
        random.shuffle(fallback_pool)
        for q in fallback_pool:
            if len(picked) >= 2:
                break
            if q not in picked:
                picked.append(q)

    room["excludedKeys"] = excluded
    return picked, level_num, level_label


def _load_tiebreaker_slot(room: dict, seat: int) -> int:
    """Places seat's tiebreaker question into its matching letter slot on room['items'] and focuses it."""
    q_list = room.get("tiebreakerQueue") or []
    if seat < 0 or seat >= len(q_list):
        return room.get("currentIndex", 0)
    tb_item = q_list[seat]
    letter = (tb_item.get("q") or {}).get("Letter", "A")
    target_idx = 0
    for i, it in enumerate(room.get("items") or []):
        if (it.get("q") or {}).get("Letter") == letter:
            target_idx = i
            break
    if 0 <= target_idx < len(room["items"]):
        room["items"][target_idx] = tb_item
    room["currentIndex"] = target_idx
    room["currentPlayerIndex"] = seat
    room["turnStartedAt"] = time.time()
    return target_idx


def start_tiebreaker_round(room: dict, round_num: int):
    qs, level_num, level_label = _pick_tiebreaker_questions(room, round_num)
    tb_items = [
        {
            "q": q,
            "status": "pending",
            "revealed": [0] if q.get("Mode") == "StartsWith" else [],
            "isTiebreaker": True,
        }
        for q in qs
    ]
    room["tiebreakerActive"] = True
    room["tiebreakerRound"] = round_num
    room["tiebreakerLevel"] = level_num
    room["tiebreakerLevelLabel"] = level_label
    room["tiebreakerQueue"] = tb_items
    room["tiebreakerResults"] = [None, None]
    room["timeLimit"] = 15
    _load_tiebreaker_slot(room, 0)


def compute_match_winner_seat(players: list, has_clock: bool = True) -> int:
    """Evaluates 1v1 winner by: 1) most score, 2) most correct, 3) fewest wrong, 4) least timeUsedMs (if timed)."""
    if len(players) < 2:
        return 0 if players else -1
    p0, p1 = players[0], players[1]
    if has_clock:
        k0 = (int(p0.get("score", 0)), int(p0.get("correct", 0)), -int(p0.get("wrong", 0)), -int(p0.get("timeUsedMs", 0)))
        k1 = (int(p1.get("score", 0)), int(p1.get("correct", 0)), -int(p1.get("wrong", 0)), -int(p1.get("timeUsedMs", 0)))
    else:
        k0 = (int(p0.get("score", 0)), int(p0.get("correct", 0)), -int(p0.get("wrong", 0)))
        k1 = (int(p1.get("score", 0)), int(p1.get("correct", 0)), -int(p1.get("wrong", 0)))
    if k0 > k1:
        return 0
    if k1 > k0:
        return 1
    return -1


def advance_turn_in_room(room: dict, pass_player: bool) -> dict:
    """Advances normal rosco turn. Returns metadata dict (e.g. tiebreakerStarted)."""
    items = room["items"]
    total = len(items)
    remaining_count = sum(1 for it in items if it.get("status") in ("pending", "passed"))
    has_pending = any(it.get("status") == "pending" for it in items)
    next_idx = -1
    wrapped = False
    for step in range(1, total + 1):
        idx = (room["currentIndex"] + step) % total
        if items[idx]["status"] in ("pending", "passed"):
            next_idx = idx
            wrapped = (room["currentIndex"] + step) >= total
            break
    stalled_all_passed = (
        remaining_count > 0
        and not has_pending
        and int(room.get("consecutivePassTurns", 0)) >= max(2, remaining_count * 2)
    )
    if next_idx == -1 or stalled_all_passed:
        if len(room["players"]) >= 2 and int(room["players"][0].get("score", 0)) == int(room["players"][1].get("score", 0)):
            start_tiebreaker_round(room, 1)
            return {
                "tiebreakerStarted": True,
                "tiebreakerRound": 1,
                "tiebreakerLevelLabel": room["tiebreakerLevelLabel"],
            }
        room["winnerSeat"] = compute_match_winner_seat(room.get("players") or [], has_clock=int(room.get("timeLimit", 0)) > 0)
        room["status"] = "finished"
        room["finishReason"] = "completed" if next_idx == -1 else "turns_exhausted"
        room["legacyVoiceQueue"] = []
        room["rtcSignals"] = []
        return {}
    if wrapped:
        room["lap"] += 1
    room["currentIndex"] = next_idx
    if len(room["players"]) > 1 and pass_player:
        room["currentPlayerIndex"] = (room["currentPlayerIndex"] + 1) % len(room["players"])
    room["turnStartedAt"] = time.time()
    return {}


def apply_room_action(room: dict, player_id: str, action: str, payload: dict) -> tuple[bool, str]:
    seat = -1
    for i, p in enumerate(room["players"]):
        if p["playerId"] == player_id:
            seat = i
            break
    if seat < 0:
        return False, "No perteneces a esta sala."

    check_room_lifecycle(room)

    if action == "start":
        if len(room["players"]) < 2:
            return False, "Falta el segundo jugador."
        if room["status"] == "cancelled":
            return False, "La sala expiró."
        if room["status"] == "ready":
            ready_set = room.setdefault("readyPlayers", set())
            if seat not in ready_set:
                ready_set.add(seat)
                now = time.time()
                if len(ready_set) == 1:
                    room["firstReadyAt"] = now
                    room["version"] += 1
                    room["updatedAt"] = now
                    _schedule_room_lifecycle_check(room["code"], READY_TIMEOUT_SEC + 0.2)
                elif len(ready_set) >= 2:
                    room["status"] = "countdown"
                    room["countdownStartAt"] = now
                    room["version"] += 1
                    room["updatedAt"] = now
                    _schedule_room_lifecycle_check(room["code"], COUNTDOWN_TOTAL_SEC + 0.05)
        return True, "ok"

    if action == "rematch":
        if len(room["players"]) < 2:
            return False, "Falta el segundo jugador."
        if room["status"] in ("cancelled", "rematch_cancelled"):
            return False, "La revancha fue cancelada."
        if room.get("finishReason") == "abandoned_left":
            return False, "El rival abandonó la sala."
        if room["status"] in ("finished", "ready"):
            ready_set = room.setdefault("readyPlayers", set())
            if seat not in ready_set:
                ready_set.add(seat)
                now = time.time()
                if len(ready_set) == 1:
                    room["firstReadyAt"] = now
                    room["version"] += 1
                    room["updatedAt"] = now
                    _schedule_room_lifecycle_check(room["code"], READY_TIMEOUT_SEC + 0.2)
                elif len(ready_set) >= 2:
                    room["status"] = "countdown"
                    room["countdownStartAt"] = now
                    room["version"] += 1
                    room["updatedAt"] = now
                    _schedule_room_lifecycle_check(room["code"], COUNTDOWN_TOTAL_SEC + 0.05)
        return True, "ok"

    if action == "leave":
        if room["status"] in ("waiting", "finished", "ready", "countdown"):
            was_waiting = room["status"] == "waiting"
            was_finished = room["status"] == "finished"
            room["status"] = "rematch_cancelled" if was_finished else "cancelled"
            room["finishReason"] = "host_left" if was_waiting else ("rematch_declined" if was_finished else "rival_left")
            room["readyPlayers"] = set()
            room["firstReadyAt"] = 0.0
            room["countdownStartAt"] = 0.0
            room["legacyVoiceQueue"] = []
            room["rtcSignals"] = []
            room["version"] += 1
            room["updatedAt"] = time.time()
            room["cond"].notify_all()
            if was_waiting:
                ROOMS.pop(room["code"], None)
        return True, "ok"

    if room["status"] != "playing":
        return False, "La partida no está activa."

    if action == "finish":
        room["status"] = "finished"
        room["finishReason"] = "abandoned_left" if payload.get("leftRoom") else "abandoned"
        if len(room["players"]) == 2:
            room["winnerSeat"] = 1 - seat
        room["legacyVoiceQueue"] = []
        room["rtcSignals"] = []
        room["eventSeq"] += 1
        room["lastEvent"] = {
            "seq": room["eventSeq"],
            "type": "finish",
            "actorIndex": seat,
            "actorName": room["players"][seat]["name"],
            "letter": "",
            "surprise": "none",
            "pts": 0,
        }
        room["version"] += 1
        room["updatedAt"] = time.time()
        return True, "ok"

    if not room.get("items") or not (0 <= int(room.get("currentIndex", -1)) < len(room["items"])):
        return False, "Rosco no inicializado."

    # Turn-protected actions
    if seat != room["currentPlayerIndex"]:
        # Allow timeout claim only if turn clock genuinely expired
        if action == "timeout" and room["timeLimit"] > 0:
            if (time.time() - room["turnStartedAt"]) < room["timeLimit"] - 1:
                return False, "No es tu turno."
        else:
            return False, "No es tu turno."

    actor = room["players"][room["currentPlayerIndex"]]
    item = room["items"][room["currentIndex"]]
    letter = item["q"]["Letter"]
    room_locale = resolve_speech_locale(room.get("lang") or "es")

    if action == "select":
        if room.get("tiebreakerActive"):
            return False, "En desempate no se puede cambiar de letra."
        idx = _safe_int(payload.get("index"), -1)
        if 0 <= idx < len(room["items"]) and room["items"][idx]["status"] in ("pending", "passed"):
            room["currentIndex"] = idx
            room["version"] += 1
            room["updatedAt"] = time.time()
            return True, "ok"
        return False, "Letra no disponible."

    if action == "hint":
        if actor["hintsLeft"] <= 0:
            return False, "Sin pistas."
        ans_len = len(item["q"]["Answer"])
        hidden = [i for i in range(ans_len) if i not in item["revealed"]]
        if len(hidden) <= 1:
            return False, "No quedan letras por revelar."
        pick = random.choice(hidden)
        item["revealed"].append(pick)
        actor["hintsLeft"] -= 1
        room["eventSeq"] += 1
        room["lastEvent"] = {
            "seq": room["eventSeq"],
            "type": "hint",
            "actorIndex": room["currentPlayerIndex"],
            "actorName": actor["name"],
            "letter": letter,
            "surprise": "none",
            "pts": 0,
        }
        room["version"] += 1
        room["updatedAt"] = time.time()
        return True, "ok"

    # ---- MODO DESEMPATE (PENALTIS: 1 PREGUNTA CADA UNO POR RONDA) ----
    if room.get("tiebreakerActive"):
        if action in ("pass", "timeout", "answer"):
            is_correct = bool(payload.get("correct", False)) if action == "answer" else False
            spoken_text = str(payload.get("spokenText") or "").strip()[:80]
            if action == "answer" and is_correct and not verify_spoken_match(spoken_text, item["q"], room_locale):
                is_correct = False
            actor_idx = room["currentPlayerIndex"]
            prev_idx = room["currentIndex"]
            pts = 0
            if is_correct:
                item["status"] = "correct"
                item["playerIndex"] = actor_idx
                actor["correct"] += 1
                actor["streak"] += 1
                actor["bestStreak"] = max(actor["bestStreak"], actor["streak"])
                pts = 1
                actor["score"] += pts
                ev_type = "correct"
            else:
                item["status"] = "wrong"
                item["playerIndex"] = actor_idx
                actor["wrong"] += 1
                actor["streak"] = 0
                ev_type = "wrong"

            tb_res = room.setdefault("tiebreakerResults", [None, None])
            if 0 <= actor_idx < len(tb_res):
                tb_res[actor_idx] = is_correct

            cur_round = int(room.get("tiebreakerRound", 1))
            tb_next_round = 0
            tb_next_label = ""
            if actor_idx == 0:
                # Siempre darle turno al Jugador 2 en la misma ronda (regla justa de penaltis)
                _load_tiebreaker_slot(room, 1)
            else:
                # Ambos jugadores ya respondieron su pregunta de esta ronda
                r0 = bool(tb_res[0])
                r1 = bool(tb_res[1])
                if r0 != r1:
                    room["tiebreakerWinnerSeat"] = 0 if r0 else 1
                    room["winnerSeat"] = room["tiebreakerWinnerSeat"]
                    room["status"] = "finished"
                    room["finishReason"] = "tiebreaker_win"
                    room["legacyVoiceQueue"] = []
                    room["rtcSignals"] = []
                else:
                    # Siguen empatados -> siguiente ronda subiendo nivel
                    start_tiebreaker_round(room, cur_round + 1)
                    tb_next_round = cur_round + 1
                    tb_next_label = room["tiebreakerLevelLabel"]

            room["eventSeq"] += 1
            room["lastEvent"] = {
                "seq": room["eventSeq"],
                "type": ev_type,
                "index": prev_idx,
                "actorIndex": actor_idx,
                "actorName": actor["name"],
                "letter": letter,
                "surprise": "none",
                "pts": pts,
                "streak": actor["streak"],
                "spokenText": spoken_text,
                "tiebreaker": True,
                "tiebreakerRound": cur_round,
                "tiebreakerNextRound": tb_next_round,
                "tiebreakerNextLabel": tb_next_label,
            }
            room["version"] += 1
            room["updatedAt"] = time.time()
            return True, "ok"
        return False, f"Acción desconocida: {action}"

    # ---- MODO ROSCO NORMAL (1 PREGUNTA POR TURNO: CAMBIA SIEMPRE AL RIVAL) ----
    turn_elapsed_ms = max(0, int((time.time() - float(room.get("turnStartedAt") or time.time())) * 1000))
    if action in ("pass", "timeout"):
        if item["status"] in ("pending", "passed"):
            item["status"] = "passed"
        actor["streak"] = 0
        actor["timeUsedMs"] = int(actor.get("timeUsedMs", 0)) + turn_elapsed_ms
        room["consecutivePassTurns"] = int(room.get("consecutivePassTurns", 0)) + 1
        actor_idx = room["currentPlayerIndex"]
        prev_idx = room["currentIndex"]
        adv_meta = advance_turn_in_room(room, pass_player=True)
        room["eventSeq"] += 1
        room["lastEvent"] = {
            "seq": room["eventSeq"],
            "type": action,
            "index": prev_idx,
            "actorIndex": actor_idx,
            "actorName": actor["name"],
            "letter": letter,
            "surprise": "none",
            "pts": 0,
            "tiebreakerStarted": bool(adv_meta.get("tiebreakerStarted")),
            "tiebreakerRound": int(adv_meta.get("tiebreakerRound", 0)),
            "tiebreakerLevelLabel": str(adv_meta.get("tiebreakerLevelLabel") or ""),
        }
        room["version"] += 1
        room["updatedAt"] = time.time()
        return True, "ok"

    if action == "answer":
        is_correct = bool(payload.get("correct", False))
        spoken_text = str(payload.get("spokenText") or "").strip()[:80]
        if is_correct and not verify_spoken_match(spoken_text, item["q"], room_locale):
            is_correct = False
        surprise = "none"
        pts = 0
        actor_idx = room["currentPlayerIndex"]
        prev_idx = room["currentIndex"]
        actor["timeUsedMs"] = int(actor.get("timeUsedMs", 0)) + turn_elapsed_ms
        room["consecutivePassTurns"] = 0

        if is_correct:
            item["status"] = "correct"
            item["playerIndex"] = actor_idx
            actor["correct"] += 1
            actor["streak"] += 1
            actor["bestStreak"] = max(actor["bestStreak"], actor["streak"])
            streak_mult = 5 if actor["streak"] >= 10 else (3 if actor["streak"] >= 5 else (2 if actor["streak"] >= 3 else 1))
            pts = 1 * streak_mult
            if room["currentIndex"] == room["prizeIndex"] and not room["prizeFound"]:
                room["prizeFound"] = True
                actor["foundKing"] = True
                if room.get("diff") != "subita":
                    actor["hintsLeft"] = int(actor.get("hintsLeft", 0)) + 1
                pts += 3
                surprise = "king"
            elif room["currentIndex"] == room["habaIndex"] and not room["habaFound"]:
                room["habaFound"] = True
                actor["foundHaba"] = True
                actor["score"] = max(0, actor["score"] + pts - 3)
                pts = max(0, pts - 3)
                surprise = "haba"
            if surprise != "haba":
                actor["score"] += pts
            # Regla 1 pregunta por turno: cambia siempre al rival aunque acierte
            adv_meta = advance_turn_in_room(room, pass_player=True)
            ev_type = "correct"
        else:
            item["status"] = "wrong"
            item["playerIndex"] = actor_idx
            actor["wrong"] += 1
            actor["streak"] = 0
            if room["currentIndex"] == room["habaIndex"] and not room["habaFound"]:
                room["habaFound"] = True
                actor["foundHaba"] = True
                actor["score"] = max(0, actor["score"] - 3)
                surprise = "haba"
            adv_meta = advance_turn_in_room(room, pass_player=True)
            ev_type = "wrong"

        room["eventSeq"] += 1
        room["lastEvent"] = {
            "seq": room["eventSeq"],
            "type": ev_type,
            "index": prev_idx,
            "actorIndex": actor_idx,
            "actorName": actor["name"],
            "letter": letter,
            "surprise": surprise,
            "pts": pts,
            "streak": actor["streak"],
            "spokenText": spoken_text,
            "tiebreakerStarted": bool(adv_meta.get("tiebreakerStarted")),
            "tiebreakerRound": int(adv_meta.get("tiebreakerRound", 0)),
            "tiebreakerLevelLabel": str(adv_meta.get("tiebreakerLevelLabel") or ""),
        }
        room["version"] += 1
        room["updatedAt"] = time.time()
        return True, "ok"

    return False, f"Acción desconocida: {action}"


def purge_stale():
    now = time.time()
    for pid in list(QUEUE.keys()):
        if now - QUEUE[pid]["lastSeen"] > 45:
            del QUEUE[pid]
    for code in list(ROOMS.keys()):
        if now - ROOMS[code]["updatedAt"] > 1800:
            del ROOMS[code]


MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".webp": "image/webp",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".ogg": "audio/ogg",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
}


class RosconHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def setup(self):
        super().setup()
        try:
            self.connection.settimeout(20.0)
        except Exception:
            pass

    def log_message(self, fmt, *args):
        # Compact access log for API routes only
        if args and "/api/" in str(args[0]) and "/state?" not in str(args[0]) and "/status?" not in str(args[0]):
            print(f"[{time.strftime('%H:%M:%S')}] {self.address_string()} {fmt % args}", flush=True)

    def send_cors_headers(self, cache_control: str = "no-store"):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Range")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Cache-Control", cache_control)

    def send_json(self, obj: dict, status: int = 200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_cors_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self, max_bytes: int = 262144) -> dict:
        length = _safe_int(self.headers.get("Content-Length", "0"), 0)
        if length <= 0:
            return {}
        if length > max_bytes:
            self.close_connection = True
            return {}
        raw = self.rfile.read(length)
        if len(raw) < length:
            self.close_connection = True
            return {}
        try:
            parsed = json.loads(raw.decode("utf-8"))
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_cors_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def serve_file(self, path: Path):
        if not path.exists() or not path.is_file():
            self.send_json({"ok": False, "error": "Not found"}, 404)
            return
        data = path.read_bytes()
        total = len(data)
        ext = path.suffix.lower()
        mime = MIME_TYPES.get(ext, "application/octet-stream")
        cc = "public, max-age=86400" if ext in (".ogg", ".mp3", ".wav", ".webp", ".png", ".jpg") else "no-store"

        range_hdr = self.headers.get("Range")
        if range_hdr and range_hdr.startswith("bytes="):
            try:
                spec = range_hdr.split("=", 1)[1].split(",")[0].strip()
                s_str, e_str = spec.split("-", 1)
                start = int(s_str) if s_str else 0
                end = int(e_str) if e_str else total - 1
                start = max(0, min(start, total - 1))
                end = max(start, min(end, total - 1))
                chunk = data[start : end + 1]
                self.send_response(206)
                self.send_cors_headers(cc)
                self.send_header("Content-Type", mime)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
                self.send_header("Content-Length", str(len(chunk)))
                self.end_headers()
                self.wfile.write(chunk)
                return
            except Exception:
                pass

        self.send_response(200)
        self.send_cors_headers(cc)
        self.send_header("Content-Type", mime)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(total))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/api/health":
            with LOCK:
                purge_stale()
                payload_out = {
                    "ok": True,
                    "questions": len(ALL_QUESTIONS),
                    "voiced": len(get_voiced_keys()),
                    "rooms": len(ROOMS),
                    "queued": sum(1 for q in QUEUE.values() if not q.get("matchedRoomCode")),
                }
            self.send_json(payload_out)
            return

        if path == "/api/daily":
            d_str = ((qs.get("date") or [""])[0] or get_today_es()).strip()[:10]
            if not re.match(r"^\d{4}-\d{2}-\d{2}$", d_str):
                d_str = get_today_es()
            with LOCK:
                challenge = build_daily_challenge(d_str)
                board = get_daily_leaderboard(d_str)
            self.send_json({"ok": True, "daily": challenge, "leaderboard": board})
            return

        if path == "/api/daily/leaderboard":
            d_str = ((qs.get("date") or [""])[0] or get_today_es()).strip()[:10]
            if not re.match(r"^\d{4}-\d{2}-\d{2}$", d_str):
                d_str = get_today_es()
            with LOCK:
                board = get_daily_leaderboard(d_str)
            self.send_json({"ok": True, "date": d_str, "leaderboard": board})
            return

        if path == "/api/matchmake/status":
            pid = (qs.get("playerId") or [""])[0]
            with LOCK:
                entry = QUEUE.get(pid)
                if not entry:
                    resp_obj = {"ok": True, "status": "idle"}
                else:
                    entry["lastSeen"] = time.time()
                    code = entry.get("matchedRoomCode")
                    if code and code in ROOMS:
                        room = ROOMS[code]
                        del QUEUE[pid]
                        resp_obj = {"ok": True, "status": "matched", "room": serialize_room(room, pid)}
                    else:
                        waiting_count = sum(1 for q in QUEUE.values() if not q.get("matchedRoomCode"))
                        resp_obj = {"ok": True, "status": "waiting", "waitingCount": waiting_count}
            self.send_json(resp_obj)
            return

        if path == "/api/room/legacy_voice":
            code = (qs.get("code") or [""])[0].upper().strip()
            pid = (qs.get("playerId") or [""])[0]
            since_seq = _safe_int((qs.get("since") or ["0"])[0], 0)
            resp_status = 200
            with LOCK:
                room = ROOMS.get(code)
                if not room:
                    resp_obj, resp_status = {"ok": False, "error": "Sala no encontrada."}, 404
                else:
                    my_seat = -1
                    for i, p in enumerate(room["players"]):
                        if p["playerId"] == pid:
                            my_seat = i
                            break
                    if my_seat < 0:
                        resp_obj, resp_status = {"ok": False, "error": "No perteneces a esta sala."}, 403
                    else:
                        lq = room.get("legacyVoiceQueue") or []
                        chunks = [c for c in lq if c["seq"] > since_seq and c["seat"] != my_seat]
                        if not chunks:
                            room["cond"].wait(timeout=0.25)
                            lq = room.get("legacyVoiceQueue") or []
                            chunks = [c for c in lq if c["seq"] > since_seq and c["seat"] != my_seat]
                        last_seq = max((c["seq"] for c in lq), default=since_seq)
                        resp_obj = {"ok": True, "chunks": chunks, "lastSeq": last_seq}
            self.send_json(resp_obj, resp_status)
            return

        if path == "/api/room/rtc":
            code = (qs.get("code") or [""])[0].upper().strip()
            pid = (qs.get("playerId") or [""])[0]
            since_seq = _safe_int((qs.get("since") or ["0"])[0], 0)
            resp_status = 200
            with LOCK:
                room = ROOMS.get(code)
                if not room:
                    resp_obj, resp_status = {"ok": False, "error": "Sala no encontrada."}, 404
                else:
                    my_seat = -1
                    for i, p in enumerate(room["players"]):
                        if p["playerId"] == pid:
                            my_seat = i
                            break
                    if my_seat < 0:
                        resp_obj, resp_status = {"ok": False, "error": "No perteneces a esta sala."}, 403
                    else:
                        sigs = room.get("rtcSignals") or []
                        pending = [s for s in sigs if s["seq"] > since_seq and s["seat"] != my_seat]
                        if not pending:
                            room["cond"].wait(timeout=0.25)
                            sigs = room.get("rtcSignals") or []
                            pending = [s for s in sigs if s["seq"] > since_seq and s["seat"] != my_seat]
                        last_seq = max((s["seq"] for s in sigs), default=since_seq)
                        resp_obj = {"ok": True, "signals": pending, "lastSeq": last_seq}
            self.send_json(resp_obj, resp_status)
            return

        if path == "/api/room/state":
            code = (qs.get("code") or [""])[0].upper().strip()
            pid = (qs.get("playerId") or [""])[0]
            since_v = _safe_int((qs.get("v") or ["-1"])[0], -1)
            resp_status = 200
            with LOCK:
                room = ROOMS.get(code)
                if not room:
                    resp_obj, resp_status = {"ok": False, "error": "Sala no encontrada."}, 404
                else:
                    check_room_lifecycle(room)
                    cond = room["cond"]
                    wait_sec = 0.25 if room.get("status") in ("playing", "countdown", "ready", "finished") else 1.5
                    if room["version"] <= since_v:
                        cond.wait(timeout=wait_sec)
                        check_room_lifecycle(room)
                    if room["version"] <= since_v:
                        resp_obj = {"ok": True, "changed": False, "version": room["version"]}
                    else:
                        resp_obj = {"ok": True, "changed": True, "room": serialize_room(room, pid)}
            self.send_json(resp_obj, resp_status)
            return

        if path in ("/privacidad", "/privacidad/", "/privacy", "/privacy-policy", "/privacy_policy.html"):
            priv_file = BASE_DIR / "store_kit" / "privacy_policy.html"
            if priv_file.exists():
                data = priv_file.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "public, max-age=300")
                self.end_headers()
                self.wfile.write(data)
                return

        # API-only mode: never serve the legacy web game or static assets
        if path == "/" or path == "/health":
            self.send_json({
                "status": "ok",
                "service": "Roscon de Reyes API",
                "message": "El juego solo está disponible en la app oficial de Android."
            })
            return

        self.send_json({
            "ok": False,
            "service": "Roscon de Reyes API",
            "error": "Acceso web deshabilitado. Usa la app oficial de Android."
        }, 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        max_len = 2097152 if path == "/api/room/legacy_turn_audio" else 262144
        body = self.read_json(max_bytes=max_len)

        if path == "/api/questions/more":
            theme = str(body.get("theme") or DEFAULT_THEME).strip()
            if theme not in THEMES_MAP:
                theme = DEFAULT_THEME
            diff = body.get("diff") if body.get("diff") in DIFF_CONFIG else "facil"
            exclude = _sanitize_played_keys(body.get("excludeKeys"))
            count = min(60, max(12, _safe_int(body.get("count"), 36)))
            qs = fetch_unlimited_wiki_questions(theme, diff, exclude, count)
            self.send_json({"ok": True, "theme": theme, "diff": diff, "questions": qs})
            return

        if path == "/api/room/create":
            pid = str(body.get("playerId") or "").strip()
            name = str(body.get("name") or "Jugador 1").strip()
            avatar = str(body.get("avatar") or "melchor").strip()
            diff = body.get("diff") if body.get("diff") in DIFF_CONFIG else "facil"
            theme = DEFAULT_THEME
            lang = _short_lang(body.get("lang") or body.get("langCode") or "es")
            played = _sanitize_played_keys(body.get("playedKeys"))
            if not pid:
                self.send_json({"ok": False, "error": "playerId requerido"}, 400)
                return
            with LOCK:
                purge_stale()
                code = make_room_code()
                cfg = DIFF_CONFIG[diff]
                room = {
                    "code": code,
                    "status": "waiting",
                    "diff": diff,
                    "theme": theme,
                    "lang": lang,
                    "players": [make_player_obj(pid, name, cfg["hints"], 0, avatar)],
                    "excludedKeys": played,
                    "items": [],
                    "prizeIndex": -1,
                    "habaIndex": -1,
                    "prizeFound": False,
                    "habaFound": False,
                    "currentIndex": 0,
                    "currentPlayerIndex": 0,
                    "timeLimit": cfg["turnTime"],
                    "turnStartedAt": time.time(),
                    "lap": 1,
                    "finishReason": "",
                    "eventSeq": 0,
                    "lastEvent": None,
                    "version": 1,
                    "updatedAt": time.time(),
                    "cond": threading.Condition(LOCK),
                }
                ROOMS[code] = room
                room_snap = serialize_room(room, pid)
            self.send_json({"ok": True, "room": room_snap})
            return

        if path == "/api/room/join":
            code = str(body.get("roomCode") or "").upper().strip()
            pid = str(body.get("playerId") or "").strip()
            name = str(body.get("name") or "Jugador 2").strip()
            played = _sanitize_played_keys(body.get("playedKeys"))
            if not pid:
                self.send_json({"ok": False, "error": "playerId requerido"}, 400)
                return
            resp_status = 200
            with LOCK:
                room = ROOMS.get(code)
                if not room:
                    resp_obj, resp_status = {"ok": False, "error": "Código de sala no encontrado."}, 404
                else:
                    already_in = any(p["playerId"] == pid for p in room["players"])
                    if already_in:
                        resp_obj = {"ok": True, "room": serialize_room(room, pid)}
                    elif room.get("status") != "waiting" or len(room["players"]) >= 2:
                        resp_obj, resp_status = {"ok": False, "error": "Esta sala ya está llena o cerrada."}, 409
                    else:
                        cfg = DIFF_CONFIG.get(room["diff"], DIFF_CONFIG["facil"])
                        room["players"].append(make_player_obj(pid, name, cfg["hints"], 1, str(body.get("avatar") or "melchor").strip()))
                        room["excludedKeys"].update(played)
                        room["status"] = "ready"
                        room["readyPlayers"] = set()
                        room["firstReadyAt"] = 0.0
                        room["countdownStartAt"] = 0.0
                        room["version"] += 1
                        room["updatedAt"] = time.time()
                        room["cond"].notify_all()
                        resp_obj = {"ok": True, "room": serialize_room(room, pid)}
            self.send_json(resp_obj, resp_status)
            return

        if path == "/api/matchmake":
            pid = str(body.get("playerId") or "").strip()
            name = str(body.get("name") or "Jugador").strip()
            avatar = str(body.get("avatar") or "melchor").strip()
            diff = body.get("diff") if body.get("diff") in DIFF_CONFIG else "facil"
            theme = DEFAULT_THEME
            lang = _short_lang(body.get("lang") or body.get("langCode") or "es")
            played = _sanitize_played_keys(body.get("playedKeys"))
            if not pid:
                self.send_json({"ok": False, "error": "playerId requerido"}, 400)
                return
            with LOCK:
                purge_stale()
                # Look for another waiting player with same difficulty & language
                partner_id = None
                for other_pid, entry in QUEUE.items():
                    if (
                        other_pid != pid
                        and not entry.get("matchedRoomCode")
                        and entry["diff"] == diff
                        and entry.get("lang", "es") == lang
                    ):
                        partner_id = other_pid
                        break

                if partner_id:
                    partner = QUEUE[partner_id]
                    code = make_room_code()
                    cfg = DIFF_CONFIG[diff]
                    room = {
                        "code": code,
                        "status": "ready",
                        "readyPlayers": set(),
                        "firstReadyAt": 0.0,
                        "countdownStartAt": 0.0,
                        "diff": diff,
                        "theme": theme,
                        "lang": lang,
                        "players": [
                            make_player_obj(partner["playerId"], partner["name"], cfg["hints"], 0, partner.get("avatar", "melchor")),
                            make_player_obj(pid, name, cfg["hints"], 1, avatar),
                        ],
                        "excludedKeys": set(partner["playedKeys"]) | played,
                        "items": [],
                        "prizeIndex": -1,
                        "habaIndex": -1,
                        "prizeFound": False,
                        "habaFound": False,
                        "currentIndex": 0,
                        "currentPlayerIndex": 0,
                        "timeLimit": cfg["turnTime"],
                        "turnStartedAt": time.time(),
                        "lap": 1,
                        "finishReason": "",
                        "eventSeq": 0,
                        "lastEvent": None,
                        "version": 1,
                        "updatedAt": time.time(),
                        "cond": threading.Condition(LOCK),
                    }
                    ROOMS[code] = room
                    partner["matchedRoomCode"] = code
                    if pid in QUEUE:
                        del QUEUE[pid]
                    resp_obj = {"ok": True, "status": "matched", "room": serialize_room(room, pid)}
                else:
                    QUEUE[pid] = {
                        "playerId": pid,
                        "name": name,
                        "avatar": avatar,
                        "diff": diff,
                        "theme": theme,
                        "lang": lang,
                        "playedKeys": played,
                        "joinedAt": time.time(),
                        "lastSeen": time.time(),
                        "matchedRoomCode": None,
                    }
                    resp_obj = {"ok": True, "status": "waiting"}
            self.send_json(resp_obj)
            return

        if path == "/api/matchmake/cancel":
            pid = str(body.get("playerId") or "").strip()
            with LOCK:
                entry = QUEUE.pop(pid, None)
                code = entry.get("matchedRoomCode") if isinstance(entry, dict) else None
                if code and code in ROOMS and ROOMS[code].get("status") in ("waiting", "ready", "countdown"):
                    room_ref = ROOMS[code]
                    apply_room_action(room_ref, pid, "leave", {})
                    room_ref["cond"].notify_all()
            self.send_json({"ok": True})
            return

        if path == "/api/room/legacy_turn_audio":
            code = str(body.get("roomCode") or "").upper().strip()
            pid = str(body.get("playerId") or "").strip()
            b64 = str(body.get("b64") or "")
            raw_lang = str(body.get("lang") or body.get("langCode") or "es-ES").strip()
            locale = resolve_speech_locale(raw_lang)
            if not code or not pid or not b64:
                self.send_json({"ok": False, "error": "Audio incompleto."}, 400)
                return
            try:
                wav_bytes = base64.b64decode(b64)
            except Exception:
                self.send_json({"ok": False, "error": "Base64 inválido."}, 400)
                return

            pre_err = None
            expected_idx = -1
            expected_seq = -1
            with LOCK:
                room = ROOMS.get(code)
                if not room or room.get("status") != "playing":
                    pre_err = ({"ok": False, "error": "Sala no activa."}, 404)
                else:
                    seat = -1
                    for i, p in enumerate(room["players"]):
                        if p["playerId"] == pid:
                            seat = i
                            break
                    if seat < 0 or seat != room["currentPlayerIndex"]:
                        pre_err = ({"ok": False, "error": "No es tu turno."}, 403)
                    else:
                        expected_idx = int(room.get("currentIndex", -1))
                        expected_seq = int(room.get("eventSeq", 0))
                        # 1) Entregar el WAV al rival inmediatamente para reproducirlo en su altavoz
                        lq = room.setdefault("legacyVoiceQueue", [])
                        lseq = int(room.get("legacyVoiceSeq", 0)) + 1
                        room["legacyVoiceSeq"] = lseq
                        lq.append({"seq": lseq, "seat": seat, "b64": b64, "fmt": "wav"})
                        if len(lq) > 20:
                            del lq[:-20]
                        room["cond"].notify_all()
            if pre_err is not None:
                self.send_json(pre_err[0], pre_err[1])
                return

            # 2) Transcribir en el idioma activo de la partida (es-ES, en-US, fr-FR, de-DE, pt-PT, it-IT)
            candidates = transcribe_wav_bytes(wav_bytes, lang=locale)
            if not candidates:
                self.send_json({"ok": True, "transcript": "", "lang": locale, "outcome": "empty"})
                return

            resp_status = 200
            with LOCK:
                room = ROOMS.get(code)
                items_list = room.get("items") or [] if room else []
                if not room or room.get("status") != "playing":
                    resp_obj, resp_status = {"ok": False, "error": "Sala no activa."}, 404
                elif (
                    seat != room["currentPlayerIndex"]
                    or int(room.get("currentIndex", -1)) != expected_idx
                    or int(room.get("eventSeq", 0)) != expected_seq
                    or not (0 <= expected_idx < len(items_list))
                ):
                    resp_obj = {"ok": True, "transcript": candidates[0], "lang": locale, "outcome": "stale", "room": serialize_room(room, pid)}
                else:
                    cur_item = items_list[expected_idx]
                    action_kind, is_correct, primary_text = evaluate_legacy_transcripts(candidates, cur_item["q"], locale)
                    if action_kind == "pass":
                        ok, msg = apply_room_action(room, pid, "pass", {})
                        outcome = "pass"
                    elif action_kind == "hint":
                        ok, msg = apply_room_action(room, pid, "hint", {})
                        outcome = "hint"
                    else:
                        ok, msg = apply_room_action(room, pid, "answer", {"correct": is_correct, "spokenText": primary_text})
                        outcome = "correct" if is_correct else "wrong"
                    room["cond"].notify_all()
                    resp_obj = {
                        "ok": ok,
                        "transcript": primary_text,
                        "outcome": outcome,
                        "room": serialize_room(room, pid),
                    }
            self.send_json(resp_obj, resp_status)
            return

        if path == "/api/room/rtc":
            code = str(body.get("roomCode") or "").upper().strip()
            pid = str(body.get("playerId") or "").strip()
            sig_type = str(body.get("type") or "").strip().lower()
            payload = body.get("payload")
            if not code or not pid or sig_type not in ("offer", "answer", "ice") or payload is None:
                self.send_json({"ok": False, "error": "Señal WebRTC incompleta."}, 400)
                return
            resp_status = 200
            with LOCK:
                room = ROOMS.get(code)
                if not room or room.get("status") not in ("ready", "countdown", "playing"):
                    resp_obj, resp_status = {"ok": False, "error": "Sala no activa."}, 404
                else:
                    seat = -1
                    for i, p in enumerate(room["players"]):
                        if p["playerId"] == pid:
                            seat = i
                            break
                    if seat < 0:
                        resp_obj, resp_status = {"ok": False, "error": "No perteneces a esta sala."}, 403
                    else:
                        sigs = room.setdefault("rtcSignals", [])
                        sseq = int(room.get("rtcSeq", 0)) + 1
                        room["rtcSeq"] = sseq
                        sigs.append({"seq": sseq, "seat": seat, "type": sig_type, "payload": payload})
                        if len(sigs) > 120:
                            del sigs[:-120]
                        room["cond"].notify_all()
                        resp_obj = {"ok": True, "seq": sseq}
            self.send_json(resp_obj, resp_status)
            return

        if path == "/api/room/action":
            code = str(body.get("roomCode") or "").upper().strip()
            pid = str(body.get("playerId") or "").strip()
            action = str(body.get("action") or "").strip()
            raw_payload = body.get("payload")
            payload = raw_payload if isinstance(raw_payload, dict) else {}
            resp_status = 200
            with LOCK:
                room = ROOMS.get(code)
                if not room:
                    resp_obj, resp_status = {"ok": False, "error": "Sala no encontrada."}, 404
                else:
                    ok, msg = apply_room_action(room, pid, action, payload)
                    if not ok:
                        resp_obj, resp_status = {"ok": False, "error": msg}, 400
                    else:
                        room["cond"].notify_all()
                        resp_obj = {"ok": True, "room": serialize_room(room, pid)}
            self.send_json(resp_obj, resp_status)
            return

        if path == "/api/daily/submit":
            pid = str(body.get("playerId") or "").strip()[:40]
            raw_name = str(body.get("name") or "Jugador").strip()[:16] or "Jugador"
            is_vip = bool(body.get("isVip"))
            d_str = str(body.get("date") or get_today_es()).strip()[:10]
            if not re.match(r"^\d{4}-\d{2}-\d{2}$", d_str):
                d_str = get_today_es()
            if not pid:
                self.send_json({"ok": False, "error": "playerId requerido"}, 400)
                return
            correct = max(0, min(24, _safe_int(body.get("correct"), 0)))
            score = max(0, min(15000, _safe_int(body.get("score"), 0)))
            elapsed = max(1, min(3600, _safe_int(body.get("elapsedSec"), 180)))
            found_king = bool(body.get("foundKing"))

            with LOCK:
                day_map = DAILY_BOARDS.setdefault(d_str, {})
                prev = day_map.get(pid)
                candidate = {
                    "playerId": pid,
                    "name": raw_name,
                    "isVip": is_vip,
                    "correct": correct,
                    "score": score,
                    "elapsedSec": elapsed,
                    "foundKing": found_king,
                    "ts": int(time.time()),
                }
                if prev is None or (
                    (correct, score, -elapsed) > (int(prev.get("correct", 0)), int(prev.get("score", 0)), -int(prev.get("elapsedSec", 9999)))
                ):
                    day_map[pid] = candidate
                    save_daily_boards()
                board = get_daily_leaderboard(d_str)
                all_sorted = sorted(
                    day_map.values(),
                    key=lambda e: (-int(e.get("correct", 0)), -int(e.get("score", 0)), int(e.get("elapsedSec", 9999))),
                )
                my_rank = next((i + 1 for i, e in enumerate(all_sorted) if e["playerId"] == pid), len(all_sorted))
            self.send_json({"ok": True, "date": d_str, "myRank": my_rank, "leaderboard": board})
            return

        self.send_json({"ok": False, "error": "Not found"}, 404)


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if len(a) < len(b):
        a, b = b, a
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr.append(min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


LANG_TO_LOCALE = {
    "es": "es-ES",
    "en": "en-US",
    "fr": "fr-FR",
    "de": "de-DE",
    "pt": "pt-PT",
    "it": "it-IT",
}


def resolve_speech_locale(raw_lang: str) -> str:
    s = str(raw_lang or "").strip()
    if not s:
        return "es-ES"
    short = s.split("-", 1)[0].split("_", 1)[0].lower()
    if "-" in s or "_" in s:
        return s.replace("_", "-")
    return LANG_TO_LOCALE.get(short, "es-ES")


def _strip_articles(s: str, locale: str = "es-ES") -> str:
    short = locale.split("-", 1)[0].lower()
    if short == "en":
        return re.sub(r"^(the|a|an)\s+", "", s).strip()
    if short == "fr":
        return re.sub(r"^(le|la|les|un|une|des|l)\s+", "", s).strip()
    if short == "de":
        return re.sub(r"^(der|die|das|ein|eine|einen|einem|einer)\s+", "", s).strip()
    if short == "pt":
        return re.sub(r"^(o|a|os|as|um|uma|uns|umas)\s+", "", s).strip()
    if short == "it":
        return re.sub(r"^(il|lo|la|i|gli|le|un|uno|una)\s+", "", s).strip()
    return re.sub(r"^(el|la|los|las|un|una|unos|unas|lo|al|del)\s+", "", s).strip()


def _loose_enye(s: str) -> str:
    return norm_es(s).replace("ñ", "n")


def _phonetic_es(raw: str) -> str:
    s = _loose_enye(raw)
    if not s:
        return ""
    s = re.sub(r"^cz", "s", s)
    s = re.sub(r"^ts", "s", s)
    s = re.sub(r"(^|[^c])h", r"\1", s)
    s = re.sub(r"g([ei])", r"j\1", s)
    s = s.replace("ll", "y")
    s = re.sub(r"iy([aeo])", r"i\1", s)
    s = s.replace("v", "b").replace("qu", "k")
    s = re.sub(r"c([ei])", r"s\1", s)
    s = s.replace("z", "s").replace("c", "k")
    s = re.sub(r"(.)\1+", r"\1", s)
    return s


def _clean_spoken_phrases(raw: str, locale: str = "es-ES") -> str:
    w = norm_es(raw)
    prefixes = (
        "la respuesta es ", "la palabra es ", "creo que es ", "creo que ",
        "yo digo ", "digo ", "respuesta ", "seria ",
        "es el ", "es la ", "es un ", "es una ", "es ",
        "the answer is ", "i think it is ", "it is ", "its ",
    )
    changed = True
    while changed:
        changed = False
        for p in prefixes:
            if w.startswith(p):
                w = w[len(p):].strip()
                changed = True
                break
        stripped = _strip_articles(w, locale)
        if stripped != w:
            w = stripped
            changed = True
    return w


def _is_acoustic_initial_pair(a: str, b: str) -> bool:
    if not a or not b:
        return False
    if a == b:
        return True
    return any(a in g and b in g for g in ("bpv", "cgkq", "dt", "fzs", "mn"))


def _is_smart_answer_match(spoken_raw: str, q: dict, locale: str = "es-ES") -> bool:
    cleaned = _clean_spoken_phrases(spoken_raw, locale)
    if not cleaned:
        return False
    parts = cleaned.split()
    compact = "".join(parts)
    last_word = parts[-1] if parts else ""
    candidates = []
    for c in [cleaned, compact, last_word, *(w for w in parts if len(w) >= 3)]:
        if c and c not in candidates:
            candidates.append(c)

    raw_variants = q.get("AcceptedVariants")
    if isinstance(raw_variants, list):
        variants = [str(v) for v in raw_variants if v]
    elif isinstance(raw_variants, str) and raw_variants.strip():
        variants = [raw_variants.strip()]
    else:
        variants = []
    targets = [str(q.get("Answer", ""))] + variants
    req_letter = norm_es(q.get("Letter", ""))
    q_mode = str(q.get("Mode") or "StartsWith")

    for t in targets:
        tn = norm_es(t)
        if not tn:
            continue
        if tn == "haba" and any(c in ("aba", "ava", "hava", "haba") for c in candidates):
            return True
        tn_stripped = _strip_articles(tn, locale)
        for tgt in (tn, tn_stripped) if tn_stripped and tn_stripped != tn else (tn,):
            tl = _loose_enye(tgt)
            tp = _phonetic_es(tgt)
            for c in candidates:
                if c == tgt or _loose_enye(c) == tl:
                    return True
                if len(tgt) >= 4 and (
                    c == tgt + "s" or c + "s" == tgt or c == tgt + "es" or c + "es" == tgt
                    or (tgt.endswith("z") and c == tgt[:-1] + "ces")
                    or (c.endswith("z") and tgt == c[:-1] + "ces")
                ):
                    return True
                cp = _phonetic_es(c)
                if len(cp) >= 3 and cp == tp:
                    if q_mode == "StartsWith" and req_letter != "ñ" and c[0] != tgt[0]:
                        allow_bv = tgt[0] in ("b", "v") and c[0] in ("b", "v")
                        allow_h = (tgt[0] == "h" and len(tgt) > 1 and c[0] == tgt[1]) or (c[0] == "h" and len(c) > 1 and tgt[0] == c[1])
                        allow_czs = tgt[0] in ("c", "z", "s") and c[0] in ("c", "z", "s")
                        allow_lly = (tgt.startswith("ll") and c[0] == "y") or (c.startswith("ll") and tgt[0] == "y")
                        allow_qkc = tgt[0] in ("q", "k", "c") and c[0] in ("q", "k", "c")
                        allow_gj = (tgt[0] == "g" and c[0] == "j" and len(tgt) > 1 and tgt[1] in "ei") or (c[0] == "g" and tgt[0] == "j" and len(c) > 1 and c[1] in "ei")
                        if not (allow_bv or allow_h or allow_czs or allow_lly or allow_qkc or allow_gj):
                            continue
                    return True
                if len(tgt) >= 8 and len(c) >= 7 and _levenshtein(c, tgt) <= 1:
                    if q_mode == "StartsWith":
                        if c[0] == tgt[0] or (len(tgt) >= 9 and _is_acoustic_initial_pair(c[0], tgt[0])):
                            return True
                    elif not req_letter or req_letter in c:
                        return True
                if len(tgt) >= 10 and len(c) >= 9 and _levenshtein(c, tgt) <= 2:
                    if q_mode != "StartsWith" or c[0] == tgt[0]:
                        return True
    return False


def evaluate_legacy_transcripts(candidates: list[str], q: dict, locale: str = "es-ES") -> tuple[str, bool, str]:
    primary = str(candidates[0] or "").strip() if candidates else ""
    for raw in candidates:
        if _is_smart_answer_match(raw, q, locale):
            return "answer", True, raw.strip()

    short_lang = locale.split("-", 1)[0].lower()
    pass_by_lang = {
        "es": {"paso", "pasar", "siguiente", "pasa", "paso palabra", "pasapalabra"},
        "en": {"pass", "pas", "paz", "past", "path", "passed", "skip", "next", "i pass", "pass word"},
        "fr": {"passe", "passer", "suivant", "je passe", "mot suivant"},
        "de": {"weiter", "passe", "uberspringen", "nachstes", "ich passe"},
        "pt": {"passo", "passar", "proximo", "pular", "passo palavra"},
        "it": {"passo", "passa", "avanti", "salta", "prossimo", "passo parola"},
    }
    hint_by_lang = {
        "es": {"pista", "ayuda", "dame una pista", "comodin"},
        "en": {"hint", "clue", "help", "give me a hint"},
        "fr": {"indice", "aide", "donne moi un indice"},
        "de": {"tipp", "hinweis", "hilfe", "gib mir einen tipp"},
        "pt": {"dica", "ajuda", "da me uma dica"},
        "it": {"indizio", "aiuto", "dammi un indizio", "suggerimento"},
    }
    pass_cmds = pass_by_lang.get(short_lang, pass_by_lang["es"])
    hint_cmds = hint_by_lang.get(short_lang, hint_by_lang["es"])
    n0 = norm_es(primary)
    if n0 in pass_cmds or (short_lang == "es" and (n0.startswith("paso ") or "paso palabra" in n0)):
        return "pass", False, primary
    if n0 in hint_cmds:
        return "hint", False, primary

    return "answer", False, primary


def transcribe_wav_bytes(wav_bytes: bytes, lang: str = "es-ES") -> list[str]:
    if not wav_bytes or len(wav_bytes) < 512:
        return []
    pcm_data = b""
    sample_rate = 16000
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            sample_rate = wf.getframerate() or 16000
            pcm_data = wf.readframes(wf.getnframes())
    except Exception:
        if len(wav_bytes) > 44 and wav_bytes[:4] == b"RIFF":
            pcm_data = wav_bytes[44:]
        else:
            pcm_data = wav_bytes

    if len(pcm_data) >= 1000:
        try:
            # Google Web Speech API v2 acepta PCM L16 directo sin necesidad de binario FLAC
            gkey = base64.b64decode("QUl6YVN5QldOS196RE5hSm1wN0N2bXdfWTM4bG9XSE1xQmU5TFRj").decode("ascii")
            qs = urllib.parse.urlencode({"output": "json", "lang": lang, "key": gkey})
            url = f"https://www.google.com/speech-api/v2/recognize?{qs}"
            req = urllib.request.Request(
                url,
                data=pcm_data,
                headers={"Content-Type": f"audio/l16; rate={sample_rate}"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                raw_text = resp.read().decode("utf-8", errors="ignore")
            out = []
            for line in raw_text.splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                for res in obj.get("result") or []:
                    for alt in res.get("alternative") or []:
                        t = str(alt.get("transcript") or "").strip()
                        if t and t not in out:
                            out.append(t)
            if out:
                return out
        except Exception:
            pass

    if sr is not None:
        try:
            rec = sr.Recognizer()
            with sr.AudioFile(io.BytesIO(wav_bytes)) as source:
                audio = rec.record(source)
            res = rec.recognize_google(audio, language=lang, show_all=True)
            if isinstance(res, dict):
                out = []
                for alt in res.get("alternative") or []:
                    t = str(alt.get("transcript") or "").strip()
                    if t and t not in out:
                        out.append(t)
                if out:
                    return out
            elif isinstance(res, str) and res.strip():
                return [res.strip()]
        except Exception:
            pass

    return []


class RosconServer(ThreadingHTTPServer):
    request_queue_size = 128
    daemon_threads = True
    allow_reuse_address = True


def main():
    port = int(os.environ.get("PORT", "8765"))
    host = os.environ.get("HOST", "0.0.0.0")
    server = RosconServer((host, port), RosconHandler)
    print(f"Roscon de Reyes Online 1v1 Server listening on http://{host}:{port}", flush=True)
    print(f"Loaded {len(ALL_QUESTIONS)} unique questions | {len(get_voiced_keys())} Fenrir voice clips", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
