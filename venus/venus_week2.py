#!/usr/bin/env python3
"""
venus_week2.py — Pipeline Week 2: Venus Reads Replies & Proposes Meetings
Imported and called by venus.py --week 2

For each outbox email where:
  - fa_agent.py has written a response (response == "YES" or "NO")
  - pipeline_week == 1 (hasn't been advanced yet)

Venus does the following:
  - For YES: generates a realistic FA weekly calendar, picks an activity
    based on interests, selects a real venue, proposes 2-3 time slots,
    drafts a follow-up email to schedule the face-to-face meeting.
  - For NO: drafts a gracious close email, marks pipeline complete.

Updates: outbox email JSON + pipeline_state.json
"""

import json
import os
import re
import subprocess
# ollama_client provides Hermes→Ollama fallback for Mac compatibility
# ollama_client.py lives in paper_trade/ (parent of venus/)
try:
    import sys as _sys
    _sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from ollama_client import call_llm_hermes as _call_llm
    _USE_OLLAMA = True
except ImportError:
    _USE_OLLAMA = False

import random
from datetime import datetime, date, timedelta

SCRIPT_DIR     = os.path.dirname(os.path.abspath(__file__))
OUTBOX_DIR     = os.path.join(SCRIPT_DIR, "venus_outbox")
CALENDARS_DIR  = os.path.join(SCRIPT_DIR, "fa_calendars")
PIPELINE_FILE  = os.path.join(SCRIPT_DIR, "pipeline_state.json")
VENUES_FILE    = os.path.join(SCRIPT_DIR, "venues.json")
VENUS_EMAIL    = "venus@obsidiancapital.ai"

os.makedirs(CALENDARS_DIR, exist_ok=True)


# ── Venue & Activity Selection ────────────────────────────────────────────

# Team-specific keywords — matching one of these tells us exactly which
# team/stadium was discussed, not just which sport. SoFi Stadium is
# deliberately excluded here since it's shared by the Rams and Chargers
# and would be ambiguous; a bare "SoFi" mention falls through to the
# generic sport keywords below instead.
_SPORT_TEAM_KEYWORDS = [
    ("Baseball",   "mlb", "LAD", ["dodgers", "dodger stadium"]),
    ("Baseball",   "mlb", "SDP", ["padres", "petco park", "petco"]),
    ("Baseball",   "mlb", "LAA", ["angels", "angel stadium"]),
    ("Baseball",   "mlb", "SFG", ["giants", "oracle park"]),
    ("Basketball", "nba", "LAL", ["lakers", "crypto.com arena"]),
    ("Basketball", "nba", "LAC", ["clippers", "intuit dome"]),
    ("Basketball", "nba", "SAC", ["kings", "golden 1 center"]),
    ("Basketball", "nba", "GSW", ["warriors", "chase center"]),
    ("Football",   "nfl", "LAR", ["rams"]),
    ("Football",   "nfl", "LAC", ["chargers"]),
    ("Football",   "nfl", "SF",  ["49ers", "niners", "levi's stadium"]),
]

# Generic sport mentions with no team named — resolved against the FA's own
# team for that league (if they follow one).
_SPORT_GENERIC_KEYWORDS = [
    ("Baseball",   "mlb", ["baseball"]),
    ("Basketball", "nba", ["basketball", "nba game"]),
    ("Football",   "nfl", ["football", "nfl game"]),
]

_OTHER_ACTIVITY_KEYWORDS = [
    ("Golf",            ["golf", "golf course", "round of golf", "tee time"]),
    ("Surfing",         ["surfing", "surf", "waves", "board"]),
    ("Sailing",         ["sailing", "sail", "yacht", "yacht club", "st. francis"]),
    ("Fishing",         ["fishing", "fisherman", "fish", "charters", "wharf"]),
    ("Hiking",          ["hiking", "hike", "trail", "canyon", "temescal", "marin"]),
    ("Mountain Biking", ["mountain biking", "mountain bike", "mtb", "singletrack"]),
    ("Tennis",          ["tennis", "court"]),
    ("Skiing",          ["skiing", "ski", "tahoe", "mammoth", "big bear"]),
    ("Lunch",           ["lunch", "restaurant", "spago", "nobu", "dinner"]),
    ("Coffee",          ["coffee", "cafe", "quick chat"]),
]


def _kw_in(text_lower, kw):
    """Whole-word keyword match. Plain substring matching read "trailing returns" as Hiking
    ("trail"), "skills" as Skiing ("ski") and "dashboard" as Surfing ("board")."""
    return re.search(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])", text_lower) is not None


# Opponent nicknames, so "the Celtics game" can be tied to the live Lakers-vs-BOS hook even though
# the advisor named the visiting team, not the one she follows.
_OPPONENT_NAMES = {
    "BOS": ["celtics"], "BKN": ["nets"], "NYK": ["knicks"], "PHI": ["76ers", "sixers", "eagles", "phillies"],
    "TOR": ["raptors", "blue jays"], "CHI": ["bulls", "bears", "cubs", "white sox"], "CLE": ["cavaliers", "cavs", "browns", "guardians"],
    "DET": ["pistons", "lions", "tigers"], "IND": ["pacers", "colts"], "MIL": ["bucks", "brewers"],
    "ATL": ["hawks", "falcons", "braves"], "CHA": ["hornets"], "MIA": ["heat", "dolphins", "marlins"],
    "ORL": ["magic"], "WAS": ["wizards", "commanders", "nationals"], "DEN": ["nuggets", "broncos", "rockies"],
    "MIN": ["timberwolves", "wolves", "vikings", "twins"], "OKC": ["thunder"], "POR": ["trail blazers", "blazers"],
    "UTA": ["jazz"], "DAL": ["mavericks", "mavs", "cowboys"], "HOU": ["rockets", "texans", "astros"],
    "MEM": ["grizzlies"], "NOP": ["pelicans"], "SAS": ["spurs"], "PHX": ["suns", "diamondbacks"],
    "SEA": ["seahawks", "mariners"], "KC": ["chiefs", "royals"], "BUF": ["bills"], "BAL": ["ravens", "orioles"],
    "CIN": ["bengals", "reds"], "PIT": ["steelers", "pirates"], "TEN": ["titans"], "JAX": ["jaguars"],
    "LV": ["raiders"], "NYG": ["giants"], "NYJ": ["jets"], "NE": ["patriots"], "GB": ["packers"],
    "NO": ["saints"], "TB": ["buccaneers", "bucs", "lightning", "rays"], "CAR": ["panthers"], "ARI": ["cardinals", "diamondbacks"],
    "STL": ["cardinals"], "LAD": ["dodgers"], "SF": ["49ers", "niners"], "SFG": ["giants"], "SDP": ["padres"], "LAA": ["angels"],
    "LAL": ["lakers"], "LAC": ["clippers", "chargers"], "LAR": ["rams"], "GSW": ["warriors"], "SAC": ["kings"],
}
_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
_GAME_WORD_RE = re.compile(r"\b(game|games|tickets|match|matchup|tip-?off|kick-?off|stadium|arena)\b", re.I)


def _game_named_in_text(text_lower, live_hooks):
    """
    The advisor accepted a specific live game without naming a team they follow, e.g. "I'd love to join Jay for
    the Celtics game on January 7th". Match it to a live hook by the game's date or the opponent's nickname
    (and require a game word, so "coffee on January 7th" is not read as the game).
    Returns {"activity", "league", "team_code"} or None.
    """
    if not live_hooks or not _GAME_WORD_RE.search(text_lower):
        return None
    for h in live_hooks:
        nh = (h.get("upcoming") or {}).get("next_home")
        game_date, _, _ = _parse_game_date_time(nh)
        hit = False
        if game_date:
            mon, day = _MONTHS[game_date.month - 1], game_date.day
            pats = [r"\b%s %d(?:st|nd|rd|th)?\b" % (mon, day),
                    r"\b%s\.? %d(?:st|nd|rd|th)?\b" % (mon[:3], day),
                    r"\b%d/%d\b" % (game_date.month, day)]
            hit = any(re.search(p, text_lower) for p in pats)
        if not hit and isinstance(nh, dict):
            opp = str(nh.get("opponent") or "").upper()
            hit = any(_kw_in(text_lower, n) for n in _OPPONENT_NAMES.get(opp, []))
        if hit:
            return {"activity": h["interest_tag"], "league": h["league"], "team_code": h["team_code"]}
    return None


def _detect_activity_in_text(text, fa=None, live_team_codes=None, live_hooks=None):
    """
    Scan email text for a specific activity already discussed.
    Returns {"activity": ..., "league": ... or None, "team_code": ... or None}
    if found, None otherwise. Used to preserve continuity when Venus already
    pitched a specific activity in Week 1.

    A team name (e.g. "Lakers") resolves to that exact team. A bare sport
    word with no team named (e.g. "basketball") resolves to the FA's own
    team for that league, if `fa` is given and they follow one.

    live_team_codes (optional): a set of (league, team_code) pairs that
    currently have an upcoming game. A team mention outside this set is
    skipped rather than matched — an FA saying "I'm a Padres fan" while
    asking for coffee shouldn't get read as confirming a Padres game that
    doesn't exist; the scan falls through to check for other activities
    (like the coffee they actually asked for) instead. Pass None to skip
    this check (matches any team mentioned, regardless of schedule).
    """
    if not text:
        return None
    text_lower = text.lower()

    for activity, league, team_code, keywords in _SPORT_TEAM_KEYWORDS:
        if any(_kw_in(text_lower, kw) for kw in keywords):
            if live_team_codes is not None and (league, team_code) not in live_team_codes:
                continue  # mentioned, but no live game — not a real hook to confirm
            return {"activity": activity, "league": league, "team_code": team_code}

    for activity, league, keywords in _SPORT_GENERIC_KEYWORDS:
        if any(_kw_in(text_lower, kw) for kw in keywords):
            team_code = (fa or {}).get(f"{league}_team")
            if team_code:
                if live_team_codes is not None and (league, team_code) not in live_team_codes:
                    continue
                return {"activity": activity, "league": league, "team_code": team_code}

    # An accepted game named by date or opponent beats a passing "coffee as well".
    named = _game_named_in_text(text_lower, live_hooks)
    if named:
        return named

    for activity, keywords in _OTHER_ACTIVITY_KEYWORDS:
        if any(_kw_in(text_lower, kw) for kw in keywords):
            return {"activity": activity, "league": None, "team_code": None}

    return None


def _stadium_for(venues, league, team_code):
    """League-namespaced stadium lookup (stadiums.mlb/nba/nfl.*) — flat
    lookups broke once venues.json was restructured to disambiguate the
    NBA/NFL 'LAC' collision (Clippers vs Chargers)."""
    return venues.get("stadiums", {}).get(league or "", {}).get(team_code or "")


def _live_sport_hooks(sports_hooks):
    """
    Hooks with an actual upcoming home game on file — these are the ones
    worth offering as a meeting activity right now. A team an FA follows
    with no game coming up (off-season, or just nothing in the next 30
    days) isn't a live hook and falls through to other activities instead.
    """
    return [h for h in (sports_hooks or []) if h.get("upcoming", {}).get("next_home")]


# ── Event-pinned meeting slots ────────────────────────────────────────────
# A meeting at a game MUST be at the game's date and time — not on whatever
# Monday/Tuesday the FA's calendar happened to have open. Each live sport hook
# gets its own slot, built from the hook's upcoming.next_home.

_DAYPART_TIMES = {          # used only when the hook gives a part of the day, not a start time
    "morning": "10:00 AM", "day": "1:00 PM", "afternoon": "1:00 PM",
    "evening": "6:00 PM", "night": "7:00 PM",
}
_DAYPART_DURATION = {"Football": "4 hrs", "Baseball": "3 hrs", "Basketball": "3 hrs"}
_DATE_KEYS = ("date", "game_date", "start_date", "datetime", "start", "start_time", "kickoff", "tipoff", "first_pitch", "when")
_TIME_KEYS = ("time", "start_time", "local_time", "game_time", "tipoff", "kickoff", "first_pitch")
_DAYPART_KEYS = ("time_of_day", "daypart", "day_part", "tod", "slot", "period")


def _fmt_clock(hour, minute):
    suffix = "AM" if hour < 12 else "PM"
    return f"{hour % 12 or 12}:{minute:02d} {suffix}"


def _parse_game_date_time(nh):
    """
    Pull (date, "H:MM AM/PM" or None, daypart or None) out of a next_home value.
    Defensive on purpose — fetch_prospects.py's exact shape isn't pinned down here, so this
    accepts a dict (several possible key names), an ISO datetime string, or free text like
    "Fri, Oct 23 vs MEM (home, night)". Returns (None, None, None) if no date can be found.
    """
    import re
    from datetime import datetime as _dt
    texts, tz_aware_dt = [], None
    if isinstance(nh, dict):
        for k in _DATE_KEYS + _TIME_KEYS + _DAYPART_KEYS:
            if nh.get(k) not in (None, ""):
                texts.append((k, str(nh[k])))
        blob = " ".join(v for _, v in texts) + " " + " ".join(str(v) for v in nh.values() if isinstance(v, str))
    else:
        blob = str(nh or "")
        texts.append(("raw", blob))

    game_date, clock, daypart = None, None, None
    # 1. ISO date (optionally with a time); convert tz-aware stamps to Pacific
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::\d{2})?(Z|[+-]\d{2}:?\d{2})?)?", blob)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        game_date = date(y, mo, d)
        if m.group(4) is not None:
            hh, mm, tz = int(m.group(4)), int(m.group(5)), m.group(6)
            if tz:
                try:
                    from zoneinfo import ZoneInfo
                    iso = m.group(0).replace("Z", "+00:00")
                    local = _dt.fromisoformat(iso).astimezone(ZoneInfo("America/Los_Angeles"))
                    game_date, hh, mm = local.date(), local.hour, local.minute
                except Exception:
                    pass
            if not (hh == 0 and mm == 0):           # 00:00 = "time unknown" in many feeds
                clock = _fmt_clock(hh, mm)
    # 2. "Oct 23" style
    if game_date is None:
        m = re.search(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2})\b", blob)
        if m:
            mon = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"].index(m.group(1)) + 1
            today = date.today()
            try:
                game_date = date(today.year, mon, int(m.group(2)))
                if game_date < today - timedelta(days=30):
                    game_date = date(today.year + 1, mon, int(m.group(2)))
            except ValueError:
                game_date = None
    # 3. explicit clock time
    if clock is None:
        m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*([AaPp])\.?[Mm]\b", blob)
        if m:
            hh, mm = int(m.group(1)) % 12, int(m.group(2) or 0)
            if m.group(3).lower() == "p":
                hh += 12
            clock = _fmt_clock(hh, mm)
    # 4. part of day
    m = re.search(r"\b(morning|afternoon|evening|night|day)\b", blob, re.I)
    if m:
        daypart = m.group(1).lower()
    if daypart is None:
        # the schedule files (nba_schedules.json etc.) store the time as a code: "N" = night, "D" = day
        codes = []
        if isinstance(nh, dict):
            codes = [str(nh[k]).strip().upper() for k in _TIME_KEYS + _DAYPART_KEYS if nh.get(k) not in (None, "")]
        m = re.search(r"[,(]\s*([ND])\s*[,)]", blob)
        if m:
            codes.append(m.group(1))
        for c in codes:
            if c in ("N", "D"):
                daypart = "night" if c == "N" else "day"
                break
    return game_date, clock, daypart


def _game_slot(hook):
    """Meeting slot for a sport hook: the game's own date and start time. None if the date is unknown."""
    nh = (hook.get("upcoming") or {}).get("next_home")
    game_date, clock, daypart = _parse_game_date_time(nh)
    if not game_date:
        return None
    estimated = clock is None
    if estimated:
        clock = _DAYPART_TIMES.get(daypart or "night", "7:00 PM")
    return {
        "day":        game_date.strftime("%A"),
        "date":       game_date.isoformat(),
        "time":       clock,
        "duration":   _DAYPART_DURATION.get(hook.get("interest_tag"), "3 hrs"),
        "pinned":     True,                       # tied to the event — never moved to an "open" slot
        "time_estimated": estimated,              # True when the feed gave only "night"/"afternoon"
        "opponent":   (nh.get("opponent") if isinstance(nh, dict) else None),
        "team":       hook.get("team_name") or hook.get("team") or hook.get("team_code"),
    }


# ── Conflict-free open slots (non-game meetings) ──────────────────────────

def _clock_to_min(t):
    import re
    m = re.match(r"\s*(\d{1,2}):(\d{2})\s*([AaPp])", t or "")
    if not m:
        return None
    return (int(m.group(1)) % 12 + (12 if m.group(3).lower() == "p" else 0)) * 60 + int(m.group(2))


def _dur_to_min(d):
    import re
    m = re.search(r"(\d+(?:\.\d+)?)\s*(hr|hour|min)", str(d or ""), re.I)
    if not m:
        return 60
    return int(float(m.group(1)) * (60 if m.group(2).lower().startswith("h") else 1))


_SLOT_CANDIDATES = ["8:30 AM", "10:30 AM", "12:00 PM", "1:00 PM", "3:00 PM", "4:30 PM"]


_WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
_CALL_RE = re.compile(r"\b(call|calls|phone|zoom|video chat|video call|teams call|virtual)\b", re.I)
_IN_PERSON_RE = re.compile(
    r"\b(in[- ]person|face[- ]to[- ]face|coffee|lunch|dinner|drinks|breakfast|games?|tickets|"
    r"golf|hike|hiking|surf|surfing|sail|sailing|fishing|tennis|skiing)\b", re.I)


def _detect_meeting_preferences(reply_text):
    """
    Read what the advisor actually asked for in their reply.
      format: "call"  if they asked for a call / phone / video chat and did NOT name
                      an in-person plan or activity (so "happy to grab coffee or hop on
                      a call" is left to the normal activity logic);
              None    otherwise.
      days:   weekday names they pointed at ("late next week" -> Thu/Fri, "early next
              week" -> Mon/Tue, "midweek" -> Wed/Thu, or explicit day names), else None.
      timing_phrase: the words they used, for Venus to echo back.
    """
    prefs = {"format": None, "days": None, "timing_phrase": None}
    if not reply_text:
        return prefs
    low = reply_text.lower()

    wants_call = bool(_CALL_RE.search(reply_text))
    # A team name alone ("good eye on the Giants connection") is not an in-person plan;
    # only an explicit in-person word or activity is.
    in_person = bool(_IN_PERSON_RE.search(reply_text))
    if wants_call and not in_person:
        prefs["format"] = "call"

    m = re.search(r"\b(late|end of|early|mid|middle of)[ -]?(?:next )?(?:week|the week)\b|\bmidweek\b", low)
    if m:
        word = m.group(1) or "mid"
        prefs["days"] = {"late": ["Thursday", "Friday"], "end of": ["Thursday", "Friday"],
                         "early": ["Monday", "Tuesday"],
                         "mid": ["Wednesday", "Thursday"], "middle of": ["Wednesday", "Thursday"]}[word]
        prefs["timing_phrase"] = m.group(0).strip() + (" next week" if "next" not in m.group(0) and "week" in m.group(0) and "midweek" not in m.group(0) else "")
    else:
        named = [d for d in _WEEKDAYS if re.search(r"\b" + d.lower() + r"s?\b", low)]
        if named:
            prefs["days"] = named
            prefs["timing_phrase"] = " / ".join(named)
    return prefs


def compute_open_slots(calendar, open_days, duration="90 min", n=2, rng=None, prefer_days=None):
    """
    Choose n meeting times that do NOT overlap anything on the FA's calendar, on different days
    (earliest days first). Replaces the hardcoded Monday 10:30 / Tuesday 1:00, which overlapped
    a Monday 11:30 block on at least one calendar.
    """
    import random as _r
    rng = rng or _r
    need = _dur_to_min(duration)
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]

    def _pick(only_days):
        found = []
        for i, day in enumerate(days):
            if len(found) >= n or i >= len(open_days):
                break
            if only_days and day not in only_days:
                continue
            busy_ = _busy_for(day)
            free_ = [c for c in _SLOT_CANDIDATES
                     if all(_clock_to_min(c) + need <= b0 or _clock_to_min(c) >= b1 for b0, b1 in busy_)]
            if free_:
                found.append({"day": day, "date": open_days[i].isoformat(),
                              "time": rng.choice(free_), "duration": duration})
        return found

    def _busy_for(day):
        return [(_clock_to_min(e["time"]), _clock_to_min(e["time"]) + _dur_to_min(e.get("duration")))
                for e in calendar.get("calendar", {}).get(day, []) if _clock_to_min(e.get("time")) is not None]

    # honor the days the advisor asked for; if none of them is free, fall back to any day
    if prefer_days:
        preferred = _pick(set(prefer_days))
        if preferred:
            return preferred
    return _pick(None)


def select_activity_and_venue(fa, venues, sports_hooks=None, email_record=None, prefs=None):
    """
    Pick the best activity for this FA, plus any other options that are
    equally live right now.
    Priority for the PRIMARY pick:
      0. Honor activity already discussed in Week 1 email/FA reply (continuity)
      1. Live sport hooks (an upcoming home game on file, any of MLB/NBA/NFL) —
         if the FA follows multiple teams that all have games coming up,
         every one of them comes back as an option so Venus's email can
         offer all of them and let the FA choose, instead of the pipeline
         silently picking one by fixed priority.
      2. Specific non-sport interest match
      3. Lunch
      4. Coffee
    Returns (activity_type, venue_dict, close_modifier, alt_options) where
    alt_options is a list of (activity_type, venue_dict, close_modifier)
    for any additional live sport hooks beyond the primary pick.
    """
    interests    = fa.get("interests", [])
    territory    = fa.get("territory", "Los Angeles")
    modifiers    = venues.get("activity_close_modifiers", {})
    interest_map = venues.get("activity_to_interest_map", {})
    live_hooks   = _live_sport_hooks(sports_hooks)
    live_team_codes = {(h["league"], h["team_code"]) for h in live_hooks}

    # 00. The advisor asked for a call (and named no in-person plan): honor it.
    if prefs and prefs.get("format") == "call":
        return ("Call",
                {"name": "a video call", "address": "video/phone call — Jay sends the link"},
                modifiers.get("Call", -0.05), [])

    # 0. Check if a specific activity was already discussed in Week 1
    if email_record:
        week1_body  = email_record.get("body", "")
        fa_reply    = email_record.get("response_body", "")
        # Check FA reply first (stronger signal — they responded to it)
        discussed = (_detect_activity_in_text(fa_reply, fa, live_team_codes, live_hooks)
                     or _detect_activity_in_text(week1_body, fa, live_team_codes, live_hooks))
        if discussed:
            act = discussed["activity"]
            outdoor_venues = venues.get("outdoor_activities", {})
            if discussed["league"]:
                stadium = _stadium_for(venues, discussed["league"], discussed["team_code"])
                if stadium:
                    stadium = dict(stadium)
                    for h in live_hooks:
                        if (h["league"], h["team_code"]) == (discussed["league"], discussed["team_code"]):
                            stadium["game"] = _game_slot(h)
                            break
                    return act, stadium, modifiers.get(act, 0.20), []
            elif act in outdoor_venues:
                locs = outdoor_venues.get(act, {}).get(territory, [])
                if locs:
                    return act, random.choice(locs), modifiers.get(act, 0.08), []
            elif act == "Lunch":
                restaurants = venues.get("restaurants", {}).get(territory, {})
                upscale = restaurants.get("upscale", [])
                if upscale:
                    return "Lunch", random.choice(upscale[:3]), modifiers.get("Lunch", 0.05), []
            elif act == "Coffee":
                restaurants = venues.get("restaurants", {}).get(territory, {})
                coffees = restaurants.get("coffee", [])
                if coffees:
                    return "Coffee", random.choice(coffees), modifiers.get("Coffee", 0.00), []
            # If we couldn't resolve a venue for the discussed activity
            # (e.g. missing stadium data), fall through to normal priority.

    # 1. Live sport hooks — offer ALL of them when more than one is live
    hook_options = []
    for hook in live_hooks:
        stadium = _stadium_for(venues, hook["league"], hook["team_code"])
        if stadium:
            act = hook["interest_tag"]
            stadium = dict(stadium, game=_game_slot(hook))   # the game's own date/time travels with the venue
            hook_options.append((act, stadium, modifiers.get(act, 0.20)))
    if hook_options:
        primary, *alternates = hook_options
        return primary[0], primary[1], primary[2], alternates

    # 2. Match specific outdoor/sport interests in priority order
    outdoor_priority = ["Golf", "Surfing", "Sailing", "Fishing", "Tennis", "Skiing", "Hiking"]
    outdoor_venues   = venues.get("outdoor_activities", {})

    for activity in outdoor_priority:
        trigger_interests = interest_map.get(activity, [activity])
        if any(i in interests for i in trigger_interests):
            locs = outdoor_venues.get(activity, {}).get(territory, [])
            if locs:
                venue = random.choice(locs)
                return activity, venue, modifiers.get(activity, 0.08), []

    # 3. Lunch if food/social interests
    lunch_triggers = interest_map.get("Lunch", [])
    if any(i in interests for i in lunch_triggers):
        restaurants = venues.get("restaurants", {}).get(territory, {})
        upscale = restaurants.get("upscale", [])
        if upscale:
            venue = random.choice(upscale[:3])  # pick from top 3
            return "Lunch", venue, modifiers.get("Lunch", 0.05), []

    # 4. Coffee as final fallback
    restaurants = venues.get("restaurants", {}).get(territory, {})
    coffees = restaurants.get("coffee", [])
    if coffees:
        venue = random.choice(coffees)
        return "Coffee", venue, modifiers.get("Coffee", 0.00), []

    # Last resort
    return "Coffee", {"name": "a local coffee shop", "address": territory}, 0.00, []


def get_next_business_week_dates():
    """Return Mon-Fri dates for the next full business week from today."""
    today = date.today()
    days_until_monday = (7 - today.weekday()) % 7
    if days_until_monday == 0:
        days_until_monday = 7
    monday = today + timedelta(days=days_until_monday)
    return [monday + timedelta(days=i) for i in range(5)]


# ── FA Calendar Generation ────────────────────────────────────────────────

def _build_calendar_from_titles(fa, open_days, titles):
    """
    Build a structured calendar dict from a flat list of meeting title strings.
    We assign times ourselves — the LLM only provides the titles.
    Open slots are always Monday 10:30 AM and Tuesday 1:00 PM (randomized order
    in the meeting proposal separately).
    """
    import random as _random
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]

    # Time slots per day — open slots are pre-reserved on Mon/Tue
    day_slots = {
        "Monday":    ["9:00 AM", "11:30 AM", "2:00 PM", "3:30 PM"],
        "Tuesday":   ["9:00 AM", "10:30 AM", "3:00 PM", "4:00 PM"],
        "Wednesday": ["9:00 AM", "10:00 AM", "1:00 PM", "2:30 PM", "4:00 PM"],
        "Thursday":  ["9:30 AM", "11:00 AM", "1:00 PM", "3:00 PM"],
        "Friday":    ["9:00 AM", "10:30 AM", "2:00 PM"],
    }
    durations = ["60 min", "60 min", "90 min", "30 min", "60 min"]

    # Shuffle titles and distribute across days
    titles = list(titles)
    _random.shuffle(titles)
    title_idx = 0

    calendar = {}
    for day in days:
        slots = day_slots[day]
        events = []
        for slot in slots:
            if title_idx < len(titles):
                events.append({
                    "time":     slot,
                    "duration": _random.choice(durations),
                    "title":    titles[title_idx],
                    "type":     "blocked"
                })
                title_idx += 1
        calendar[day] = events

    open_slots = [
        {"day": "Monday",  "date": open_days[0].isoformat(), "time": "10:30 AM", "duration": "90 min"},
        {"day": "Tuesday", "date": open_days[1].isoformat(), "time": "1:00 PM",  "duration": "90 min"},
    ]

    return {
        "week_of":      open_days[0].isoformat(),
        "fa_name":      fa["name"],
        "fa_id":        fa["fa_id"],
        "generated_at": datetime.now().isoformat(),
        "calendar":     calendar,
        "open_slots":   open_slots,
    }


def generate_fa_calendar(fa, open_days, venues_data):
    """
    Generate a realistic weekly calendar for the FA.
    LLM provides meeting titles only (plain text list) — we build the JSON.
    This avoids the complex nested JSON schema that causes LLM parse failures.
    Calendar is persisted to fa_calendars/FA-XXXX_calendar.json.
    """
    cal_file = os.path.join(CALENDARS_DIR, f"{fa['fa_id']}_calendar.json")

    # Return cached calendar if generated this week
    if os.path.exists(cal_file):
        with open(cal_file) as f:
            cached = json.load(f)
        if cached.get("week_of") == open_days[0].isoformat():
            return cached

    busy_level = "very busy" if fa["book_size"] > 100 else \
                 "moderately busy" if fa["book_size"] > 40 else "building their book"

    # Ask for ONLY meeting titles — plain text, one per line, no JSON
    prompt = f"""List 8 realistic calendar meeting titles for {fa['name']}, a financial advisor 
at {fa['firm']} in {fa['territory']}, CA. They manage {fa['book_size']} clients ({busy_level}).

Include a mix of: client portfolio reviews, analyst calls, internal team meetings, 
compliance tasks, and lunch with existing clients. Use specific client names and 
firm-appropriate language.

Respond with ONLY 8 meeting titles, one per line, no numbers, no bullets, no extra text.
Example format:
Q2 Portfolio Review — The Henderson Family
{fa['firm']} weekly team call
Compliance training — product updates
Lunch with existing client — La Jolla"""

    titles = []
    try:
        if _USE_OLLAMA:
            raw = _call_llm("venus", prompt)
        else:
            result = subprocess.run(
                ["venus", "-z", prompt, "--ignore-rules"],
                capture_output=True, text=True, timeout=120
            )
            raw = result.stdout.strip()

        # Parse: one title per non-empty line, strip bullets/numbers
        import re as _re
        for line in raw.strip().splitlines():
            line = _re.sub(r'^[\d\.\-\*\•\s]+', '', line).strip()
            if len(line) > 5:
                titles.append(line)
        titles = titles[:10]  # cap at 10

    except Exception as e:
        print(f"   ⚠️  Calendar title generation failed ({e}), using defaults")

    # Fall back to generic titles if LLM returned nothing useful
    if len(titles) < 4:
        titles = [
            f"Q2 Portfolio Review — existing client",
            f"{fa['firm']} weekly team call",
            "Compliance training — product updates",
            "Analyst call — equity outlook",
            "Lunch with existing client",
            "New client onboarding call",
            "Internal strategy meeting",
            "End-of-week recap",
        ]

    calendar = _build_calendar_from_titles(fa, open_days, titles)

    # Persist
    with open(cal_file, "w") as f:
        json.dump(calendar, f, indent=2)

    return calendar


def _template_calendar(fa, open_days):
    """Fallback template calendar if LLM call fails."""
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    blocked = {
        "Monday":    [{"time": "9:00 AM",  "duration": "60 min", "title": "Weekly team meeting", "type": "blocked"},
                      {"time": "2:00 PM",  "duration": "60 min", "title": "Client portfolio review", "type": "blocked"}],
        "Tuesday":   [{"time": "9:00 AM",  "duration": "60 min", "title": "Analyst call — equity outlook", "type": "blocked"},
                      {"time": "3:00 PM",  "duration": "60 min", "title": "Compliance training", "type": "blocked"}],
        "Wednesday": [{"time": "9:30 AM",  "duration": "90 min", "title": "Q2 review — Henderson account", "type": "blocked"},
                      {"time": "2:30 PM",  "duration": "60 min", "title": "New client onboarding call", "type": "blocked"}],
        "Thursday":  [{"time": "10:00 AM", "duration": "60 min", "title": "Internal product update", "type": "blocked"},
                      {"time": "1:00 PM",  "duration": "60 min", "title": "Lunch — existing client", "type": "blocked"}],
        "Friday":    [{"time": "9:00 AM",  "duration": "30 min", "title": "EOW recap — branch manager", "type": "blocked"}],
    }
    return {
        "week_of":      open_days[0].isoformat(),
        "fa_name":      fa["name"],
        "fa_id":        fa["fa_id"],
        "generated_at": datetime.now().isoformat(),
        "calendar":     blocked,
        "open_slots": [
            {"day": days[0], "date": open_days[0].isoformat(), "time": "10:30 AM", "duration": "90 min"},
            {"day": days[1], "date": open_days[1].isoformat(), "time": "1:00 PM",  "duration": "90 min"},
        ]
    }


# ── Venus Follow-Up Email Drafting ────────────────────────────────────────

def _detect_materials_request(reply_text):
    """
    Return True if the FA reply is asking for materials (deck, one-pager, etc.)
    before committing to a meeting. Venus should acknowledge this in her follow-up.
    """
    if not reply_text:
        return False
    signals = [
        "one-pager", "one pager", "deck", "pitch deck", "materials",
        "send over", "send me", "more information", "more info",
        "take a look", "review", "before we", "first", "learn more",
    ]
    lower = reply_text.lower()
    return any(s in lower for s in signals)


_SPORT_ACTIVITIES = ("Baseball", "Basketball", "Football")
_OUTDOOR_ACTIVITIES = ("Surfing", "Golf", "Hiking", "Mountain Biking", "Sailing", "Fishing", "Tennis", "Skiing")


def _venue_desc(activity, venue):
    """One-line venue description for the meeting prompt. Shared between
    the primary pick and any alternate live sport hooks."""
    if activity in _SPORT_ACTIVITIES:
        return (
            f"{venue.get('name')} — {venue.get('club_level', 'great seats')}. "
            f"Obsidian Capital has tickets and Jay would love to take you to the game."
        )
    elif activity in _OUTDOOR_ACTIVITIES:
        return f"{venue.get('name')} — {venue.get('notes', '')}."
    elif activity == "Call":
        return "a short video or phone call; Jay will send the link once they pick a time."
    else:
        return f"{venue.get('name')} — {venue.get('address', '')}."


def draft_meeting_proposal(email_record, fa, calendar, activity, venue, venues_data, alt_options=None, prefs=None):
    """Draft Venus follow-up email proposing the meeting with Jay.
    alt_options (optional): list of (activity, venue, close_modifier) for
    other live sport hooks the FA also follows — when present, Venus's
    email offers all of them and lets the FA pick, rather than defaulting
    to just the primary one."""
    import random as _random

    open_slots = calendar.get("open_slots", [])
    # Randomize slot order so FA Agent doesn't always default to the last option
    slots_shuffled = open_slots[:]
    _random.shuffle(slots_shuffled)

    def _slot_text(s):
        return f"{s['day']}, {s['date']} at {s['time']}"

    primary_game = (venue or {}).get("game")
    if alt_options and any((v or {}).get("game") for v in [venue] + [a[1] for a in alt_options]):
        # several live games: list each one's own date/time (no shared "open slot" choice)
        lines = []
        for a_act, a_venue in [(activity, venue)] + [(a[0], a[1]) for a in alt_options]:
            g = (a_venue or {}).get("game")
            when = (_slot_text(g) + (" (approx. start)" if g.get("time_estimated") else "")) if g else \
                   "; ".join(_slot_text(o) for o in slots_shuffled)
            lines.append(f"  - {a_act} at {a_venue.get('name')}: {when}")
        slot_lines = "\n".join(lines)
    elif primary_game:
        # Game meeting: the time IS the game. No "open slot" choice is offered.
        approx = " (approx. start)" if primary_game.get("time_estimated") else ""
        slot_lines = f"  - {_slot_text(primary_game)}{approx} — the game itself; the date and time are fixed by the schedule"
    else:
        slot_lines = "\n".join(
            f"  - {s['day']}, {s['date']} at {s['time']} ({s['duration']})"
            for s in slots_shuffled
        )

    # Build venue description — Jay is attending, not Venus
    venue_desc = _venue_desc(activity, venue)
    if activity in _SPORT_ACTIVITIES:
        activity_pitch = f"catch a {activity.lower()} game at {venue.get('name')} with Jay"
    elif activity in _OUTDOOR_ACTIVITIES:
        activity_pitch = f"get out for some {activity.lower()} at {venue.get('name')} with Jay"
    elif activity == "Call":
        activity_pitch = "set up a short call with Jay"
    else:
        activity_pitch = f"have Jay meet you at {venue.get('name')}"

    multi_hook_instruction = ""
    if alt_options:
        fa_first_name = fa["first_name"]
        def _when(v):
            g = (v or {}).get("game")
            return f" ({_slot_text(g)})" if g else ""
        alt_lines = [f"  - {activity} at {venue.get('name')}{_when(venue)} — {venue_desc}"]
        for alt_activity, alt_venue, _alt_mod in alt_options:
            alt_lines.append(f"  - {alt_activity} at {alt_venue.get('name')}{_when(alt_venue)} — {_venue_desc(alt_activity, alt_venue)}")
        multi_hook_instruction = f"""
MULTIPLE LIVE HOOKS:
{fa_first_name} follows more than one team with a game coming up right now:
{chr(10).join(alt_lines)}
Briefly mention that Jay has a couple of options (with each game's date) and ask which one sounds best —
don't just pick one for them. Use the game dates/times exactly as listed; never suggest a different time for a game. Keep it light, not a bulleted list in the email itself.
"""

    is_assistant = fa.get("contact_via_assistant") and fa.get("assistant_name")
    contact_name = fa.get("assistant_name") if is_assistant else fa["first_name"]
    fa_first     = fa["first_name"]

    if is_assistant:
        scheduling_context = (
            f"You are writing to {contact_name}, assistant to {fa_first}. "
            f"You are trying to get time on {fa_first}'s calendar for a meeting with Jay. "
            f"Ask {contact_name} to check {fa_first}'s availability. "
            f"Do NOT say 'I have openings' or 'I have slots' — you don't own their calendar."
        )
    else:
        scheduling_context = (
            f"You are writing directly to {fa_first}. "
            f"You are scheduling a meeting between {fa_first} and Jay. "
            f"Ask which of these times works for {fa_first}."
        )

    # Detect if FA asked for materials before meeting
    fa_reply         = email_record.get('response_body', '')
    wants_materials  = _detect_materials_request(fa_reply)

    materials_instruction = ""
    if wants_materials:
        materials_instruction = """
MATERIALS REQUEST:
They asked for a deck or one-pager before committing. Address this directly:
- Confirm you're sending (or have sent) the materials they requested
- Then pivot naturally to proposing the meeting as the follow-up step
- Keep it light — don't make it feel like two separate asks
- Example flow: "I'll get that one-pager over to you today. In the meantime, 
  Jay would love to walk you through it in person — would either of these times work?"
"""

    prefs = prefs or {}
    meeting_kind = "call" if activity == "Call" else "face-to-face meeting"
    stated_block = ""
    if activity == "Call":
        stated_block += (
            "\nTHEY ASKED FOR A CALL:\n"
            "- Propose a short call (about 30 minutes, video or phone) with Jay. Do NOT suggest "
            "coffee, a game, a hike or any in-person meeting; they asked for a call, so give them one.\n"
            "- Say Jay will send the dial-in/video link once they pick a time.\n")
    if prefs.get("timing_phrase"):
        stated_block += (
            f"\nTHEY SAID WHEN THEY WANT TO TALK: \"{prefs['timing_phrase']}\". The times below were "
            f"chosen to fit that; acknowledge it briefly (e.g. \"later in the week, as you suggested\").\n")

    prompt = f"""You are Venus, AI sales assistant for Obsidian Capital.

You received a positive reply to your outreach. Follow up to lock in a {meeting_kind}
between the FA and Jay (Obsidian Capital's portfolio manager). You will NOT be at this meeting.

THE ORIGINAL EMAIL THEY REPLIED TO:
{email_record.get('body', '')}

THEIR REPLY:
{fa_reply}

YOUR TASK:
Draft a short, warm follow-up email proposing the meeting with specific time options.
{materials_instruction}{stated_block}
MEETING DETAILS:
- Activity: {activity}{'' if activity == 'Call' else ' at ' + venue.get('name', 'TBD')}
- Venue: {venue_desc}
- When (use EXACTLY these dates/times; for a game, the schedule fixes it — do not invent other times):
{slot_lines}
{multi_hook_instruction}
SCHEDULING CONTEXT:
{scheduling_context}

WRITING RULES:
- Reference something specific from their reply — show you read it carefully.
- Jay attends the meeting, not you. Never write "I'll see you there" or "I'd love to meet."
- Never claim to own their calendar. Ask what works for THEM.
- Keep it to 4-5 sentences. One clear ask (or a quick either/or if multiple hooks are live).
- Baseball/Basketball/Football: Obsidian Capital has the tickets and Jay would love to take them to the game.
- Sign off as: — Venus | Obsidian Capital

RESPOND WITH ONLY:
SUBJECT: [subject line]
BODY:
[email body]"""

    try:
        if _USE_OLLAMA:
            raw = _call_llm("venus", prompt)
        else:
            result = subprocess.run(
                ["venus", "-z", prompt, "--ignore-rules"],
                capture_output=True, text=True, timeout=300
            )
            raw = result.stdout.strip()
    except Exception:
        raw = (f"SUBJECT: Let's find a time\nBODY:\nHi {contact_name}, great to hear from you! "
               f"Jay would love to {activity_pitch}. Which of these times works for you?\n"
               f"{slot_lines}\n\n— Venus | Obsidian Capital")

    # Parse subject/body
    lines_out = raw.strip().split('\n')
    subject   = ""
    body_lines = []
    in_body   = False
    for line in lines_out:
        if line.startswith("SUBJECT:"):
            subject = line.replace("SUBJECT:", "").strip()
        elif line.startswith("BODY:"):
            in_body = True
        elif in_body:
            body_lines.append(line)

    subject = subject or "Let's find a time to connect"
    body    = "\n".join(body_lines).strip() or raw

    return subject, body


def draft_gracious_close(email_record, fa):
    """Draft Venus's close email for a NO response."""
    contact_name = fa.get("assistant_name") if fa.get("contact_via_assistant") else fa["first_name"]

    prompt = f"""You are Venus, AI sales assistant for Obsidian Capital.

{contact_name} replied to your outreach and declined (or wasn't interested).

THEIR REPLY:
{email_record.get('response_body', 'Thanks but not interested at this time.')}

Draft a short, gracious 2-3 sentence close email. 
- No hard feelings, no pushing.
- Leave the door open for the future.
- Offer to send a one-page fund summary if they ever want to revisit.
- Sign off as: — Venus | Obsidian Capital

RESPOND WITH ONLY:
SUBJECT: [subject line]
BODY:
[email body]"""

    try:
        if _USE_OLLAMA:
            raw = _call_llm("venus", prompt)
        else:
            result = subprocess.run(
                ["venus", "-z", prompt, "--ignore-rules"],
                capture_output=True, text=True, timeout=120
            )
            raw = result.stdout.strip()
    except Exception:
        raw = f"SUBJECT: Thanks for your time\nBODY:\nHi {contact_name}, completely understood — appreciate you getting back to me. I'll keep you in mind for future updates from Obsidian Capital, and feel free to reach out anytime. Best of luck this quarter.\n\n— Venus | Obsidian Capital"

    lines = raw.strip().split('\n')
    subject = ""
    body_lines = []
    in_body = False
    for line in lines:
        if line.startswith("SUBJECT:"):
            subject = line.replace("SUBJECT:", "").strip()
        elif line.startswith("BODY:"):
            in_body = True
        elif in_body:
            body_lines.append(line)

    return subject or "Thanks for your time", "\n".join(body_lines).strip() or raw


# ── Pipeline State ────────────────────────────────────────────────────────

def load_pipeline_state():
    if os.path.exists(PIPELINE_FILE):
        with open(PIPELINE_FILE) as f:
            return json.load(f)
    return {"cycles": [], "last_updated": None}


def save_pipeline_state(state):
    state["last_updated"] = datetime.now().isoformat()
    with open(PIPELINE_FILE, "w") as f:
        json.dump(state, f, indent=2)


def upsert_pipeline_record(state, fa_id, email_id, updates):
    """Update or insert a pipeline record for this FA/email."""
    for record in state["cycles"]:
        if record["email_id"] == email_id:
            record.update(updates)
            return
    state["cycles"].append({
        "email_id": email_id,
        "fa_id":    fa_id,
        **updates
    })


# ── Main Week 2 Runner ────────────────────────────────────────────────────

def run(dry_run=False, verbose=False):
    import glob

    print("\n📬 Week 2: Reading FA replies and proposing meetings...")

    venues_data = {}
    if os.path.exists(VENUES_FILE):
        with open(VENUES_FILE) as f:
            venues_data = json.load(f)
    else:
        print(f"   ⚠️  venues.json not found at {VENUES_FILE}")

    crm_file = os.path.join(SCRIPT_DIR, "crm_advisors.json")
    with open(crm_file) as f:
        crm = json.load(f)
    advisors = {a["fa_id"]: a for a in crm["advisors"]}

    state = load_pipeline_state()

    # Find all Week 1 emails that have a response but haven't been advanced
    email_files = sorted(glob.glob(os.path.join(OUTBOX_DIR, "email_*.json")))
    eligible    = []
    for ef in email_files:
        try:
            with open(ef) as f:
                rec = json.load(f)
            if (rec.get("pipeline_week", 1) == 1
                    and rec.get("response") is not None
                    and rec.get("source") != "orbit_alert"):
                eligible.append((ef, rec))
        except Exception:
            pass

    if not eligible:
        print("   ℹ️  No Week 1 emails with FA responses found.")
        print("      Run: python3 fa_agent.py --all   then re-run venus.py --week 2")
        return 0

    print(f"   Found {len(eligible)} email(s) ready for Week 2\n")

    open_days = get_next_business_week_dates()
    processed = 0

    for email_file, rec in eligible:
        fa_id    = rec["fa_id"]
        fa       = advisors.get(fa_id)
        if not fa:
            print(f"   ❌ FA {fa_id} not found in CRM — skipping")
            continue

        decision = rec.get("response", "NO")
        print(f"   {'─'*55}")
        print(f"   {fa['name']} | {fa['firm']} | Decision: {'✅ YES' if decision == 'YES' else '❌ NO'}")

        if decision == "YES":
            # Generate/load FA calendar
            print(f"   📅 Generating calendar for {fa['first_name']}...")
            calendar = generate_fa_calendar(fa, open_days, venues_data)

            # What did the advisor actually ask for? (a call? "late next week"?)
            prefs = _detect_meeting_preferences(rec.get("response_body", ""))
            if prefs["format"] or prefs["days"]:
                print(f"   👂 They asked for: "
                      + ", ".join(x for x in [("a call" if prefs["format"] == "call" else ""),
                                              (prefs["timing_phrase"] or "")] if x))

            # Non-game meetings (coffee/lunch/outdoor/call) use slots that don't collide with the FA's blocked time
            calendar["open_slots"] = compute_open_slots(
                calendar, open_days,
                duration="30 min" if prefs["format"] == "call" else "90 min",
                prefer_days=prefs["days"])
            open_slots = calendar.get("open_slots", [])
            print(f"      Open slots (non-game): {[s['day'] + ' ' + s['time'] for s in open_slots]}")

            # Select activity and venue — sports_hooks (persisted at Week 1
            # from fetch_prospects.py) carries the real upcoming-game data,
            # so this can tell whether a hook is actually live right now.
            sports_hooks = rec.get("sports_hooks", [])
            activity, venue, close_mod, alt_options = select_activity_and_venue(
                fa, venues_data, sports_hooks=sports_hooks, email_record=rec, prefs=prefs
            )
            print(f"   🎯 Activity: {activity} @ {venue.get('name', 'TBD')}"
                  + (f"  (+{len(alt_options)} more live hook{'s' if len(alt_options) > 1 else ''})" if alt_options else ""))
            print(f"      Close modifier: {close_mod*100:+.0f}%")
            for _a, _v in [(activity, venue)] + [(a, v) for a, v, _c in alt_options]:
                g = (_v or {}).get("game")
                if g:
                    print(f"      🗓  {_a}: {g['day']} {g['date']} at {g['time']}" + (" (approx.)" if g.get("time_estimated") else ""))
                elif _a in _SPORT_ACTIVITIES:
                    print(f"      ⚠️  {_a}: game date not readable from next_home — falling back to open slots")

            # Draft meeting proposal email
            subject, body = draft_meeting_proposal(rec, fa, calendar, activity, venue, venues_data, alt_options=alt_options, prefs=prefs)
            print(f"   📧 Proposal subject: {subject}")
            if verbose:
                print(f"\n{body}\n")

            meeting_proposal = {
                "activity":      activity,
                "venue_name":    venue.get("name", ""),
                "venue_address": venue.get("address", ""),
                "venue_details": venue,
                "slot":          venue.get("game"),      # None → not a game; use open_slots
                "alt_options": [
                    {"activity": a, "venue_name": v.get("name", ""), "venue_address": v.get("address", ""),
                     "slot": v.get("game")}
                    for a, v, _cm in alt_options
                ],
                "open_slots":    open_slots,
                "advisor_preferences": prefs,
                "proposed_at":   datetime.now().isoformat(),
                "follow_up_subject": subject,
                "follow_up_body":    body,
            }

            if not dry_run:
                rec["pipeline_week"]     = 2
                rec["meeting_proposal"]  = meeting_proposal
                rec["follow_up_subject"] = subject
                rec["follow_up_body"]    = body
                rec["week2_at"]          = datetime.now().isoformat()
                with open(email_file, "w") as f:
                    json.dump(rec, f, indent=2)

                upsert_pipeline_record(state, fa_id, rec["email_id"], {
                    "fa_name":       fa["name"],
                    "firm":          fa["firm"],
                    "pipeline_week": 2,
                    "fa_decision":   "YES",
                    "activity":      activity,
                    "venue":         venue.get("name", ""),
                    "close_modifier": close_mod,
                    "week2_at":      datetime.now().isoformat(),
                })

        else:  # NO
            subject, body = draft_gracious_close(rec, fa)
            print(f"   📧 Close email subject: {subject}")

            if not dry_run:
                rec["pipeline_week"]    = 5  # skip to done
                rec["pipeline_status"]  = "closed_no"
                rec["close_email_subject"] = subject
                rec["close_email_body"]    = body
                rec["week2_at"]            = datetime.now().isoformat()
                with open(email_file, "w") as f:
                    json.dump(rec, f, indent=2)

                upsert_pipeline_record(state, fa_id, rec["email_id"], {
                    "fa_name":       fa["name"],
                    "firm":          fa["firm"],
                    "pipeline_week": 5,
                    "pipeline_status": "closed_no",
                    "fa_decision":   "NO",
                    "week2_at":      datetime.now().isoformat(),
                })

        processed += 1

    if not dry_run:
        save_pipeline_state(state)

    print(f"\n   ✅ Week 2 complete — {processed} email(s) processed")
    print(f"   ▶️  Next: python3 venus.py --week 3")
    return processed
