import json
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from .config import MODEL_DIR


CB_LIVE_URL = "https://www.cricbuzz.com/cricket-match/live-scores"
CB_BASE = "https://www.cricbuzz.com"
CACHE_TTL_SECONDS = 30
MATCH_PAGE_CACHE_TTL_SECONDS = 20

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

_cache: dict[str, Any] = {"ts": 0.0, "data": None}
_match_page_cache: dict[str, dict[str, Any]] = {}
_IPL_TEAMS = {
    "CSK",
    "MI",
    "RCB",
    "KKR",
    "SRH",
    "DC",
    "PBKS",
    "RR",
    "GT",
    "LSG",
}
_MATCHUP_PATTERN = re.compile(r"\b([A-Z]{2,5})\s+vs\s+([A-Z]{2,5})\b")
_BLOCKED_STATUS_WORDS = ("preview", "open match", "start time")
_CHASE_STATUS_PATTERN = re.compile(r"\bneed\s+\d+\s+off\s+\d+b\b", re.IGNORECASE)
_MODEL_METADATA_PATH = MODEL_DIR / "model_metadata.json"
_TEAM_ALIASES = {
    "csk": "Chennai Super Kings",
    "dc": "Delhi Capitals",
    "gt": "Gujarat Titans",
    "kkr": "Kolkata Knight Riders",
    "lsg": "Lucknow Super Giants",
    "mi": "Mumbai Indians",
    "pbks": "Punjab Kings",
    "rr": "Rajasthan Royals",
    "rcb": "Royal Challengers Bengaluru",
    "srh": "Sunrisers Hyderabad",
}
_CITY_ALIASES = {
    "new chandigarh": "Chandigarh",
    "mullanpur": "Chandigarh",
    "wankhede": "Mumbai",
    "chepauk": "Chennai",
    "eden gardens": "Kolkata",
    "chinnaswamy": "Bengaluru",
}


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _load_model_metadata() -> tuple[list[str], list[str]]:
    try:
        with _MODEL_METADATA_PATH.open("r", encoding="utf-8") as f:
            data = json.load(f)
        teams_raw = data.get("teams") or data.get("batting_teams") or []
        teams = [str(x) for x in teams_raw]
        cities = [str(x) for x in data.get("cities", [])]
        return teams, cities
    except Exception:
        return [], []


_MODEL_TEAMS, _MODEL_CITIES = _load_model_metadata()
_MODEL_TEAM_LOOKUP = {_clean(t).lower(): t for t in _MODEL_TEAMS}
_MODEL_CITY_LOOKUP = {_clean(c).lower(): c for c in _MODEL_CITIES}


def _extract_status(blob: str) -> str:
    text = _clean(blob)
    patterns = [
        r"(won by[^|]+)",
        r"([^|]*\bwon\b[^|]*)",
        r"(need[s]? [^|]+)",
        r"(trail by[^|]+)",
        r"(stumps[^|]*)",
        r"(live[^|]*)",
        r"(match starts[^|]*)",
        r"(day [^|]+)",
    ]
    for p in patterns:
        m = re.search(p, text, flags=re.IGNORECASE)
        if m:
            return _clean(m.group(1))
    return "Live updates available"


def _is_ipl_match(team_a: str, team_b: str) -> bool:
    return team_a in _IPL_TEAMS and team_b in _IPL_TEAMS


def _is_blocked_status(status: str) -> bool:
    lowered = status.lower()
    return any(word in lowered for word in _BLOCKED_STATUS_WORDS)


def _is_live_chase_status(status: str) -> bool:
    return bool(_CHASE_STATUS_PATTERN.search(_clean(status)))


def _classify_innings(status: str) -> str:
    normalized = _clean(status).lower()
    if _is_live_chase_status(normalized):
        return "second_innings_chase"
    if "won" in normalized:
        return "completed"
    if "match starts" in normalized:
        return "upcoming"
    return "first_innings"


def _innings_label(innings_phase: str) -> str:
    if innings_phase == "second_innings_chase":
        return "Second Innings Chase"
    if innings_phase == "first_innings":
        return "First Innings"
    if innings_phase == "completed":
        return "Completed"
    if innings_phase == "upcoming":
        return "Upcoming"
    return "Live"


def _build_demo_match_second_innings() -> dict[str, Any]:
    default_team_a = _MODEL_TEAM_LOOKUP.get("mumbai indians", "Mumbai Indians")
    default_team_b = _MODEL_TEAM_LOOKUP.get("chennai super kings", "Chennai Super Kings")
    default_city = _MODEL_CITY_LOOKUP.get("mumbai", "Mumbai")
    title = f"{default_team_a} vs {default_team_b}"
    status = "Need 48 off 30b"
    return {
        "title": title,
        "team_a": default_team_a,
        "team_b": default_team_b,
        "city": default_city,
        "status": status,
        "runs_scored": 132,
        "wickets_fallen": 4,
        "balls_bowled": 90,
        "target": 180,
        "current_batting_team": default_team_a,
        "current_bowling_team": default_team_b,
        "innings_phase": "second_innings_chase",
        "innings_label": "Demo Chase",
        "details": f"{title} | {default_city} | {status}",
        "link": "",
        "is_demo": True,
    }


def _build_demo_match_first_innings() -> dict[str, Any]:
    default_team_a = _MODEL_TEAM_LOOKUP.get("Royal Challengers Bengaluru", "Royal Challengers Bengaluru")
    default_team_b = _MODEL_TEAM_LOOKUP.get("Kolkata Knight Riders", "Kolkata Knight Riders")
    default_city = _MODEL_CITY_LOOKUP.get("Bengaluru", "Bengaluru")
    title = f"{default_team_a} vs {default_team_b}"
    status = "1st innings in progress"
    return {
        "title": title,
        "team_a": default_team_a,
        "team_b": default_team_b,
        "city": default_city,
        "status": status,
        "runs_scored": 78,
        "wickets_fallen": 2,
        "balls_bowled": 60,
        "target": None,
        "current_batting_team": default_team_a,
        "current_bowling_team": default_team_b,
        "innings_phase": "first_innings",
        "innings_label": "Demo First Innings",
        "details": f"{title} | {default_city} | {status}",
        "link": "",
        "is_demo": True,
    }


def _demo_matches() -> list[dict[str, Any]]:
    return [_build_demo_match_first_innings(), _build_demo_match_second_innings()]


def _resolve_team_name(raw_team: str) -> str:
    key = _clean(raw_team).lower()
    if not key:
        return raw_team

    alias_target = _TEAM_ALIASES.get(key, raw_team)
    alias_key = _clean(alias_target).lower()

    if alias_key in _MODEL_TEAM_LOOKUP:
        return _MODEL_TEAM_LOOKUP[alias_key]

    if key in _MODEL_TEAM_LOOKUP:
        return _MODEL_TEAM_LOOKUP[key]

    return alias_target


def _extract_venue_blob(page_text: str) -> str:
    text = _clean(page_text)
    venue_patterns = [
        r"Venue:\s*(.+?)\s*Date\s*&\s*Time:",
        r"Venue:\s*(.+?)\s*Info\s+Live\s+Scorecard",
        r"Venue:\s*(.+?)\s*(?:Match|Series)\s+Facts",
    ]
    for pattern in venue_patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return _clean(match.group(1))
    return ""


def _resolve_city_from_venue(venue_blob: str) -> str | None:
    venue_key = _clean(venue_blob).lower()
    if not venue_key:
        return None

    for alias, city in _CITY_ALIASES.items():
        if alias in venue_key:
            city_key = _clean(city).lower()
            return _MODEL_CITY_LOOKUP.get(city_key, city)

    # Prefer exact city names from model metadata, longest first.
    for city in sorted(_MODEL_CITIES, key=len, reverse=True):
        city_key = _clean(city).lower()
        if city_key and city_key in venue_key:
            return city

    return None


def _extract_json_object_after_marker(raw_html: str, marker: str) -> dict[str, Any] | None:
    marker_index = raw_html.find(marker)
    if marker_index < 0:
        return None

    start = raw_html.find("{", marker_index)
    if start < 0:
        return None

    depth = 0
    in_string = False
    escaped = False

    for i in range(start, len(raw_html)):
        ch = raw_html[i]

        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue

        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                blob = raw_html[start : i + 1]
                try:
                    return json.loads(blob)
                except Exception:
                    return None

    return None


def _extract_innings_snapshot_from_raw_html(raw_html: str) -> dict[str, int | None]:
    result: dict[str, int | None] = {
        "runs_scored": None,
        "wickets_fallen": None,
        "balls_bowled": None,
        "target": None,
        "current_batting_team": None,
    }

    block_match = re.search(
        r'\\"inningsScoreList\\":\[(.*?)\],\\"isMatchNotCovered\\":',
        raw_html,
        flags=re.DOTALL,
    )
    if not block_match:
        return result

    block = block_match.group(1)
    innings: list[dict[str, Any]] = []
    for m in re.finditer(
        r'\\"inningsId\\":(\d+).*?\\"batTeamName\\":\\"([^\\"]+)\\".*?\\"score\\":(\d+).*?\\"wickets\\":(\d+).*?\\"ballNbr\\":(\d+)',
        block,
        flags=re.DOTALL,
    ):
        innings.append(
            {
                "innings_id": int(m.group(1)),
                "bat_team_name": _clean(m.group(2)),
                "score": int(m.group(3)),
                "wickets": int(m.group(4)),
                "ball_nbr": int(m.group(5)),
            }
        )

    if not innings:
        return result

    innings.sort(key=lambda x: x["innings_id"])
    current = innings[-1]
    result["runs_scored"] = current["score"]
    result["wickets_fallen"] = current["wickets"]
    result["balls_bowled"] = current["ball_nbr"]
    result["current_batting_team"] = current.get("bat_team_name")

    if len(innings) >= 2:
        result["target"] = innings[0]["score"] + 1

    return result


def _extract_match_snapshot(match_link: str) -> dict[str, Any]:
    now = time.time()
    cached = _match_page_cache.get(match_link)
    if cached and (now - float(cached.get("ts", 0.0))) < MATCH_PAGE_CACHE_TTL_SECONDS:
        return dict(cached.get("snapshot", {}))

    snapshot: dict[str, Any] = {
        "city": None,
        "runs_scored": None,
        "wickets_fallen": None,
        "balls_bowled": None,
        "target": None,
        "current_batting_team": None,
    }
    try:
        resp = requests.get(match_link, headers=_HEADERS, timeout=12)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        page_text = soup.get_text(" ", strip=True)
        venue_blob = _extract_venue_blob(page_text)
        snapshot["city"] = _resolve_city_from_venue(venue_blob)

        parsed_scores = _extract_innings_snapshot_from_raw_html(resp.text)
        snapshot.update(parsed_scores)

        custom_status_team = re.search(
            r'\\"customStatus\\":\\"([^\\"]+?)\s+need\s+\d+\s+runs',
            resp.text,
            flags=re.IGNORECASE,
        )
        if custom_status_team:
            snapshot["current_batting_team"] = _clean(custom_status_team.group(1))

        # Fallback for non-escaped pages where direct JSON object is present.
        if snapshot["runs_scored"] is None:
            score_details = _extract_json_object_after_marker(resp.text, '"matchScoreDetails":')
            innings_list = (score_details or {}).get("inningsScoreList") or []
            if isinstance(innings_list, list) and innings_list:
                current = innings_list[-1]
                if isinstance(current, dict):
                    snapshot["runs_scored"] = int(current.get("score", 0)) if str(current.get("score", "")).isdigit() else None
                    snapshot["wickets_fallen"] = int(current.get("wickets", 0)) if str(current.get("wickets", "")).isdigit() else None
                    snapshot["balls_bowled"] = int(current.get("ballNbr", 0)) if str(current.get("ballNbr", "")).isdigit() else None
                    snapshot["current_batting_team"] = _clean(str(current.get("batTeamName", ""))) or snapshot["current_batting_team"]

                first_innings = innings_list[0] if isinstance(innings_list[0], dict) else None
                if first_innings and str(first_innings.get("score", "")).isdigit() and len(innings_list) >= 2:
                    snapshot["target"] = int(first_innings["score"]) + 1
    except Exception:
        pass

    _match_page_cache[match_link] = {
        "ts": now,
        "snapshot": snapshot,
    }
    return snapshot


def _parse_ipl_match(text: str) -> dict[str, str] | None:
    cleaned = _clean(text)
    if not cleaned:
        return None

    lowered_cleaned = cleaned.lower()
    if any(word in lowered_cleaned for word in _BLOCKED_STATUS_WORDS):
        return None

    for match in _MATCHUP_PATTERN.finditer(cleaned):
        team_a = match.group(1)
        team_b = match.group(2)
        if not _is_ipl_match(team_a, team_b):
            continue

        title = f"{team_a} vs {team_b}"
        remainder = _clean(cleaned[match.end() :]).lstrip("-:| ")

        # Keep only the current card's status and drop spillover from nearby cards.
        next_match = _MATCHUP_PATTERN.search(remainder)
        if next_match:
            remainder = _clean(remainder[: next_match.start()])

        status = remainder if remainder else "Live updates available"
        status = _extract_status(status)

        if _is_blocked_status(status):
            return None

        return {"title": title, "team_a": team_a, "team_b": team_b, "status": status}

    return None


def _extract_matches_from_html(html: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    anchors = soup.find_all("a", href=re.compile(r"/live-cricket-scores/"))

    seen: set[str] = set()
    seen_titles: set[str] = set()
    matches: list[dict[str, str]] = []

    for a in anchors:
        href = a.get("href", "")
        if not href:
            continue

        full_link = urljoin(CB_BASE, href)
        if full_link in seen:
            continue
        seen.add(full_link)

        container = a.find_parent(["div", "li", "article"]) or a
        context = _clean(container.get_text(" ", strip=True))
        title_text = _clean(a.get_text(" ", strip=True)) or _clean(a.get("title", ""))

        parsed = _parse_ipl_match(title_text)
        if not parsed:
            parsed = _parse_ipl_match(context)
        if not parsed:
            continue

        title_key = parsed["title"].lower()
        if title_key in seen_titles:
            continue
        seen_titles.add(title_key)

        matches.append(
            {
                "team_a": _resolve_team_name(parsed["team_a"]),
                "team_b": _resolve_team_name(parsed["team_b"]),
                "status": parsed["status"],
                "link": full_link,
                "is_demo": False,
            }
        )

        if len(matches) >= 12:
            break

    for match in matches:
        snapshot = _extract_match_snapshot(match["link"])
        city = snapshot.get("city")
        match["city"] = city
        match["runs_scored"] = snapshot.get("runs_scored")
        match["wickets_fallen"] = snapshot.get("wickets_fallen")
        match["balls_bowled"] = snapshot.get("balls_bowled")
        match["target"] = snapshot.get("target")

        current_batting_raw = str(snapshot.get("current_batting_team") or "").strip()
        current_batting = _resolve_team_name(current_batting_raw) if current_batting_raw else None
        if current_batting and current_batting in {match["team_a"], match["team_b"]}:
            match["current_batting_team"] = current_batting
            match["current_bowling_team"] = match["team_b"] if current_batting == match["team_a"] else match["team_a"]
        else:
            match["current_batting_team"] = match["team_a"]
            match["current_bowling_team"] = match["team_b"]

        match["title"] = f"{match['team_a']} vs {match['team_b']}"
        city_text = city if city else "City unavailable"
        phase = _classify_innings(match["status"])
        match["innings_phase"] = phase
        match["innings_label"] = _innings_label(phase)
        match["details"] = f"{match['title']} | {city_text} | {match['status']}"

    chase_only = [m for m in matches if m.get("innings_phase") == "second_innings_chase"]
    if chase_only:
        return chase_only

    first_innings = [m for m in matches if m.get("innings_phase") == "first_innings"]
    if first_innings:
        return first_innings

    if matches:
        return matches

    return [_build_demo_match_second_innings()]


def get_live_matches(force_refresh: bool = False) -> dict[str, Any]:
    now = time.time()
    if force_refresh:
        _match_page_cache.clear()

    if not force_refresh and _cache["data"] and (now - float(_cache["ts"])) < CACHE_TTL_SECONDS:
        return _cache["data"]

    try:
        resp = requests.get(CB_LIVE_URL, headers=_HEADERS, timeout=15)
        resp.raise_for_status()
        matches = _extract_matches_from_html(resp.text)

        payload = {
            "source": "Cricbuzz",
            "fetched_at_unix": int(now),
            "count": len(matches),
            "matches": matches,
            "demo_matches": _demo_matches(),
            "error": None,
        }

        if not matches:
            payload["matches"] = [_build_demo_match_second_innings()]
            payload["count"] = 1
            payload["source"] = "Demo"
    except Exception as exc:
        demo_matches = _demo_matches()
        payload = {
            "source": "Demo",
            "fetched_at_unix": int(now),
            "count": 1,
            "matches": [demo_matches[1]],
            "demo_matches": demo_matches,
            "error": f"Could not fetch live matches: {exc}",
        }

    _cache["ts"] = now
    _cache["data"] = payload
    return payload
