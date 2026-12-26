#!/usr/bin/env python3
"""RFC 5545 iCalendar (`.ics`) and Mail (`.eml`/`mbox`/Thunderbird) System App.

Zero external library dependencies: uses Python standard library (`zoneinfo`,
`datetime`, `email`, `mailbox`) and AgentOS `atomic_edit` (`O_NOFOLLOW`,
`flock`, dual `fsync`, and `expected_revision` SHA-256 CAS).
"""
from __future__ import annotations

import argparse
from calendar import monthrange
from datetime import date, datetime, time, timedelta, timezone
import email
from email import policy
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
import hashlib
import json
import mailbox
import mimetypes
from pathlib import Path
import re
import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from zen.tools.capabilities.office.file_edit import commit_file
from .filters import normalize_actions, parse_rules, select_rule, serialize_rules


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


VEVENT_BLOCK_RE = re.compile(r"BEGIN:VEVENT\r?\n.*?END:VEVENT", re.DOTALL)
VTIMEZONE_BLOCK_RE = re.compile(r"BEGIN:VTIMEZONE\r?\n.*?END:VTIMEZONE", re.DOTALL)
DEFAULT_TZ = "Asia/Hong_Kong"
MAX_OCCURRENCES = 512
MAX_CONFLICTS = 200
DURATION_RE = re.compile(r"^P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")
WEEKDAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


def unfold_ical_lines(block: str) -> list[str]:
    return re.sub(r"\r?\n[ \t]", "", block).splitlines()


def parse_ical_property(line: str) -> tuple[str, dict[str, str], str] | None:
    head, sep, value = line.partition(":")
    if not sep:
        return None
    parts = head.split(";")
    name = parts[0].strip().upper()
    params: dict[str, str] = {}
    for part in parts[1:]:
        k, eq, v = part.partition("=")
        if eq:
            params[k.strip().upper()] = v.strip().strip('"')
    return name, params, value.strip()


def resolve_tz(tzid: str | None, default_tz: str = DEFAULT_TZ) -> ZoneInfo:
    candidates = []
    if tzid:
        candidates.append(tzid)
        if "/" in tzid:
            parts = tzid.split("/")
            for i in range(len(parts)):
                candidates.append("/".join(parts[i:]))
    candidates.append(default_tz)
    for cand in candidates:
        try:
            return ZoneInfo(cand)
        except (ValueError, ZoneInfoNotFoundError):
            continue
    return ZoneInfo("UTC")


def parse_ical_datetime(params: dict[str, str], value: str, default_tz: str = DEFAULT_TZ) -> dict:
    if params.get("VALUE", "").upper() == "DATE" or re.fullmatch(r"\d{8}", value):
        d = date.fromisoformat(f"{value[:4]}-{value[4:6]}-{value[6:8]}")
        tz = resolve_tz(None, default_tz)
        local = datetime.combine(d, time.min, tzinfo=tz)
        return {
            "raw": value,
            "all_day": True,
            "iso": d.isoformat(),
            "utc": f"DATE:{d.isoformat()}",
            "epoch": local.timestamp(),
            "_dt": local,
            "_date": d,
            "_tz": tz,
        }
    clean = value.rstrip("Z")
    dt = datetime.strptime(clean, "%Y%m%dT%H%M%S")
    if value.endswith("Z"):
        tz = timezone.utc
    else:
        tz = resolve_tz(params.get("TZID"), default_tz)
    dt = dt.replace(tzinfo=tz)
    utc_dt = dt.astimezone(timezone.utc)
    return {
        "raw": value,
        "tzid": params.get("TZID"),
        "all_day": False,
        "iso": dt.isoformat(),
        "utc": utc_dt.strftime("%Y%m%dT%H%M%SZ"),
        "epoch": utc_dt.timestamp(),
        "_dt": dt,
        "_tz": tz,
    }


def parse_ical_duration(value: str) -> int | None:
    """Parse an RFC 5545 DURATION (positive weeks/days/hours/minutes/seconds)."""
    match = DURATION_RE.match(value.strip().upper())
    if not match:
        return None
    weeks, days, hours, minutes, seconds = (int(g) if g else 0 for g in match.groups())
    total = (weeks * 7 + days) * 86400 + hours * 3600 + minutes * 60 + seconds
    return total or None


def parse_rrule(value: str) -> dict[str, str]:
    rule: dict[str, str] = {}
    for part in value.split(";"):
        key, sep, val = part.partition("=")
        if sep and key.strip():
            rule[key.strip().upper()] = val.strip().upper()
    return rule


def _shift_months(start: datetime, months: int) -> datetime | None:
    index = start.month - 1 + months
    year = start.year + index // 12
    month = index % 12 + 1
    if start.day > monthrange(year, month)[1]:
        return None
    return start.replace(year=year, month=month)


def _occurrence_starts(start: datetime, rule: dict[str, str], step: int) -> list[datetime]:
    """Candidate start instants for recurrence step N, in local wall-clock time."""
    freq = rule.get("FREQ", "")
    interval = max(1, int(rule.get("INTERVAL", "1") or 1))
    if freq == "DAILY":
        return [start + timedelta(days=interval * step)]
    if freq == "WEEKLY":
        week_base = start - timedelta(days=start.weekday()) + timedelta(weeks=interval * step)
        byday = [token[-2:] for token in rule.get("BYDAY", "").split(",") if token.strip()]
        offsets = sorted({WEEKDAYS[token] for token in byday if token in WEEKDAYS})
        if not offsets:
            return [start + timedelta(weeks=interval * step)]
        return [week_base + timedelta(days=offset) for offset in offsets]
    if freq == "MONTHLY":
        shifted = _shift_months(start, interval * step)
        return [shifted] if shifted else []
    if freq == "YEARLY":
        try:
            return [start.replace(year=start.year + interval * step)]
        except ValueError:
            return []
    return []


def expand_occurrences(event: dict, limit: int = MAX_OCCURRENCES) -> list[tuple[datetime, datetime]]:
    """Expand a VEVENT into occurrence intervals; unsupported rules yield DTSTART only."""
    start = event.get("_start_dt")
    end = event.get("_end_dt") or start
    if start is None:
        return []
    duration = end - start
    rule = parse_rrule(event["rrule"]) if event.get("rrule") else {}
    if not rule.get("FREQ"):
        return [(start, end)]

    count = int(rule["COUNT"]) if rule.get("COUNT", "").isdigit() else None
    until: datetime | None = None
    if rule.get("UNTIL"):
        raw_until = rule["UNTIL"]
        if re.fullmatch(r"\d{8}", raw_until):
            until = datetime.combine(
                date.fromisoformat(f"{raw_until[:4]}-{raw_until[4:6]}-{raw_until[6:8]}"),
                time.max,
                tzinfo=start.tzinfo,
            )
        else:
            until = parse_ical_datetime({}, raw_until, "UTC")["_dt"]

    occurrences: list[tuple[datetime, datetime]] = []
    step = 0
    while len(occurrences) < limit and step < limit * 8:
        candidates = _occurrence_starts(start, rule, step)
        if not candidates:
            step += 1
            continue
        for candidate in candidates:
            if until is not None and candidate > until:
                return occurrences
            if candidate < start:
                continue
            if count is not None and len(occurrences) >= count:
                return occurrences
            occurrences.append((candidate, candidate + duration))
            if len(occurrences) >= limit:
                break
        step += 1
    return occurrences


def _event_brief(event: dict) -> dict:
    return {
        "ref": event["ref"],
        "uid": event["uid"],
        "summary": event["summary"],
        "dtstart": event["dtstart"],
        "dtend": event["dtend"],
    }


def _iso_utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def analyze_calendar_events(events: list[dict]) -> tuple[list[dict], list[dict]]:
    """Return (time-slot conflicts, duplicate UIDs) for parsed VEVENT records."""
    conflicts: list[dict] = []
    busy = [e for e in events if e.get("_start_dt") is not None and e.get("status") != "CANCELLED"]
    expanded = [(event, expand_occurrences(event)) for event in busy]
    for i in range(len(expanded)):
        for j in range(i + 1, len(expanded)):
            first, first_occurrences = expanded[i]
            second, second_occurrences = expanded[j]
            for start_a, end_a in first_occurrences:
                for start_b, end_b in second_occurrences:
                    overlap_start = max(start_a, start_b)
                    overlap_end = min(end_a, end_b)
                    seconds = (overlap_end - overlap_start).total_seconds()
                    if seconds <= 0:
                        continue
                    conflicts.append({
                        "event_a": _event_brief(first),
                        "event_b": _event_brief(second),
                        "overlap_start": _iso_utc(overlap_start),
                        "overlap_end": _iso_utc(overlap_end),
                        "overlap_seconds": int(seconds),
                    })
                    if len(conflicts) >= MAX_CONFLICTS:
                        return conflicts, _duplicate_uids(events)

    return conflicts, _duplicate_uids(events)


def _duplicate_uids(events: list[dict]) -> list[dict]:
    grouped: dict[str, list[dict]] = {}
    for event in events:
        grouped.setdefault(event["uid"], []).append(event)
    return [
        {
            "uid": uid,
            "count": len(items),
            "refs": [item["ref"] for item in items],
            "summaries": [item["summary"] for item in items],
        }
        for uid, items in grouped.items()
        if len(items) > 1
    ]


def parse_vevent(block: str, index: int, default_tz: str = DEFAULT_TZ) -> dict:
    props: dict[str, tuple[dict[str, str], str]] = {}
    attendees: list[str] = []
    for line in unfold_ical_lines(block):
        parsed = parse_ical_property(line)
        if not parsed:
            continue
        name, params, val = parsed
        if name in {" BEGIN", "BEGIN", "END"}:
            continue
        if name == "ATTENDEE":
            attendees.append(val)
        else:
            props[name] = (params, val)

    dtstart = parse_ical_datetime(*props["DTSTART"], default_tz) if "DTSTART" in props else None
    dtend = parse_ical_datetime(*props["DTEND"], default_tz) if "DTEND" in props else None
    duration_seconds = parse_ical_duration(props["DURATION"][1]) if "DURATION" in props else None
    uid = props.get("UID", ({}, f"event-{index}"))[1]
    summary = props.get("SUMMARY", ({}, ""))[1]
    location = props.get("LOCATION", ({}, ""))[1]
    description = props.get("DESCRIPTION", ({}, ""))[1]
    rrule = props.get("RRULE", ({}, ""))[1] or None
    status = props.get("STATUS", ({}, ""))[1] or None

    start_dt = dtstart["_dt"] if dtstart else None
    end_dt = dtend["_dt"] if dtend else None
    if start_dt is not None and end_dt is None and duration_seconds:
        end_dt = start_dt + timedelta(seconds=duration_seconds)
    all_day = bool(dtstart and dtstart["all_day"])
    if all_day and (end_dt is None or end_dt <= start_dt):
        end_dt = datetime.combine(dtstart["_date"] + timedelta(days=1), time.min, tzinfo=dtstart["_tz"])
    elif start_dt is not None and end_dt is None:
        end_dt = start_dt

    return {
        "ref": f"event:{index}",
        "index": index,
        "uid": uid,
        "summary": summary,
        "location": location,
        "description": description,
        "dtstart": dtstart["iso"] if dtstart else None,
        "dtend": dtend["iso"] if dtend else None,
        "dtstart_utc": dtstart["utc"] if dtstart else None,
        "dtend_utc": dtend["utc"] if dtend else None,
        "_start_epoch": start_dt.timestamp() if start_dt else None,
        "_end_epoch": end_dt.timestamp() if end_dt else None,
        "_start_dt": start_dt,
        "_end_dt": end_dt,
        "all_day": all_day,
        "rrule": rrule,
        "status": status,
        "attendees": attendees,
    }


def observe_calendar(path: str | Path, default_tz: str = DEFAULT_TZ) -> dict:
    ics_path = Path(path)
    if not ics_path.is_file():
        raise FileNotFoundError(str(ics_path))
    revision = sha256_file(ics_path)
    text = ics_path.read_text(encoding="utf-8", errors="replace")
    blocks = VEVENT_BLOCK_RE.findall(text)
    events = [parse_vevent(b, idx + 1, default_tz) for idx, b in enumerate(blocks)]
    conflicts, duplicate_uids = analyze_calendar_events(events)

    clean_events = [
        {k: v for k, v in e.items() if not k.startswith("_")}
        for e in events
    ]
    return {
        "path": str(ics_path),
        "format": "ics",
        "revision": revision,
        "total_events": len(clean_events),
        "events": clean_events,
        "conflicts": conflicts,
        "duplicate_uids": duplicate_uids,
    }


def _format_ical_dt(value: str, tzid: str | None = None) -> tuple[str, str]:
    """Return (property_suffix, formatted_value) for DTSTART/DTEND."""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return ";VALUE=DATE", value.replace("-", "")
    if re.fullmatch(r"\d{8}T\d{6}Z?", value):
        if value.endswith("Z") or not tzid:
            return "", value
        return f";TZID={tzid}", value
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is not None:
        if tzid:
            local_dt = dt.astimezone(resolve_tz(tzid))
            return f";TZID={tzid}", local_dt.strftime("%Y%m%dT%H%M%S")
        utc_dt = dt.astimezone(timezone.utc)
        return "", utc_dt.strftime("%Y%m%dT%H%M%SZ")
    if tzid:
        return f";TZID={tzid}", dt.strftime("%Y%m%dT%H%M%S")
    return "", dt.strftime("%Y%m%dT%H%M%S")


def _build_vevent_block(spec: dict) -> str:
    uid = str(spec.get("uid") or uuid.uuid4())
    summary = str(spec["summary"])
    tzid = spec.get("tzid")
    start_param, start_val = _format_ical_dt(str(spec["dtstart"]), tzid)
    end_param, end_val = _format_ical_dt(str(spec["dtend"]), tzid)
    now_utc = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{now_utc}",
        f"DTSTART{start_param}:{start_val}",
        f"DTEND{end_param}:{end_val}",
        f"SUMMARY:{summary}",
    ]
    if spec.get("location"):
        lines.append(f"LOCATION:{spec['location']}")
    if spec.get("description"):
        lines.append(f"DESCRIPTION:{spec['description']}")
    if spec.get("rrule"):
        lines.append(f"RRULE:{spec['rrule']}")
    lines.append("END:VEVENT")
    return "\r\n".join(lines)


def _timezone_id(block: str) -> str | None:
    for line in unfold_ical_lines(block):
        parsed = parse_ical_property(line)
        if parsed and parsed[0] == "TZID":
            return parsed[2]
    return None


UID_POLICIES = {"error", "skip", "replace", "keep_both"}


def execute_calendar(
    path: str | Path,
    expected_revision: str,
    commands: list[dict],
    default_tz: str = DEFAULT_TZ,
) -> dict:
    ics_path = Path(path)
    if not ics_path.is_file():
        raise FileNotFoundError(str(ics_path))
    if not isinstance(commands, list) or not commands:
        raise ValueError("commands must be a non-empty list")

    def writer(raw: bytes, working_copy: Path):
        text = raw.decode("utf-8", errors="replace")
        line_ending = "\r\n" if "\r\n" in text else "\n"
        blocks = list(VEVENT_BLOCK_RE.findall(text))
        known_tzids = {
            tzid for tzid in (_timezone_id(b) for b in VTIMEZONE_BLOCK_RE.findall(text)) if tzid
        }
        added_timezones: list[str] = []
        imported = replaced = skipped = 0
        has_import = False

        for cmd in commands:
            op = cmd.get("op")
            if op == "delete_event":
                target_uid = cmd.get("uid") or cmd.get("id") or cmd.get("event_uid")
                target_summary = cmd.get("summary") or cmd.get("match_summary")
                target_ref = cmd.get("ref") or cmd.get("object_ref")
                kept = []
                removed = 0
                for idx, b in enumerate(blocks):
                    ev = parse_vevent(b, idx + 1, default_tz)
                    match = (
                        (target_uid is not None and ev["uid"] == target_uid)
                        or (target_summary is not None and ev["summary"] == target_summary)
                        or (target_ref is not None and ev["ref"] == target_ref)
                    )
                    if match:
                        removed += 1
                    else:
                        kept.append(b)
                if removed == 0:
                    raise ValueError(f"delete_event matched no event: {cmd}")
                blocks = kept
            elif op == "add_event":
                blocks.append(_build_vevent_block(cmd))
            elif op == "update_event":
                nested = cmd.get("changes") or cmd.get("fields") or cmd.get("patch") or {}
                eff = {**nested, **cmd} if isinstance(nested, dict) else dict(cmd)
                target_uid = eff.get("uid") or eff.get("id") or eff.get("event_uid")
                target_ref = eff.get("ref") or eff.get("object_ref")
                target_summary = eff.get("match_summary")
                updated = False
                for idx, b in enumerate(blocks):
                    ev = parse_vevent(b, idx + 1, default_tz)
                    match = (
                        (target_uid is not None and ev["uid"] == target_uid)
                        or (target_ref is not None and ev["ref"] == target_ref)
                        or (target_summary is not None and ev["summary"] == target_summary)
                    )
                    if match:
                        merged = {
                            "uid": eff.get("new_uid", ev["uid"]),
                            "summary": eff.get("summary", ev["summary"]),
                            "dtstart": eff.get("dtstart", ev["dtstart"]),
                            "dtend": eff.get("dtend", ev["dtend"]),
                            "location": eff.get("location", ev["location"]),
                            "description": eff.get("description", ev["description"]),
                            "rrule": eff.get("rrule", ev["rrule"]),
                            "tzid": eff.get("tzid"),
                        }
                        blocks[idx] = _build_vevent_block(merged)
                        updated = True
                        break
                if not updated:
                    raise ValueError(f"update_event matched no event: {cmd}")
            elif op == "import_ics":
                has_import = True
                source = Path(cmd["source_path"])
                if not source.is_file():
                    raise FileNotFoundError(str(source))
                if source.resolve() == ics_path.resolve():
                    raise ValueError("import_ics source_path must differ from the target calendar")
                source_text = source.read_text(encoding="utf-8", errors="replace")
                upper_source = source_text.upper()
                if "BEGIN:VCALENDAR" not in upper_source or "END:VCALENDAR" not in upper_source:
                    raise ValueError(f"import_ics source is not an iCalendar file: {source}")
                source_blocks = list(VEVENT_BLOCK_RE.findall(source_text))
                if not source_blocks:
                    raise ValueError(f"import_ics source contains no VEVENT: {source}")
                for tz_block in VTIMEZONE_BLOCK_RE.findall(source_text):
                    tzid = _timezone_id(tz_block)
                    if tzid and tzid not in known_tzids:
                        known_tzids.add(tzid)
                        added_timezones.append(tz_block)
                if cmd.get("replace", False):
                    blocks = []
                policy = str(cmd.get("uid_policy", "replace")).lower()
                if policy not in UID_POLICIES:
                    raise ValueError(f"uid_policy must be one of {sorted(UID_POLICIES)}")
                wanted = {str(uid) for uid in cmd["uids"]} if cmd.get("uids") else None
                existing: dict[str, list[int]] = {}
                for idx, b in enumerate(blocks):
                    existing.setdefault(parse_vevent(b, idx + 1, default_tz)["uid"], []).append(idx)
                remove: set[int] = set()
                appended: list[str] = []
                appended_index: dict[str, int] = {}
                for src_idx, source_block in enumerate(source_blocks):
                    source_event = parse_vevent(source_block, src_idx + 1, default_tz)
                    uid = source_event["uid"]
                    if wanted is not None and uid not in wanted:
                        continue
                    if uid in existing or uid in appended_index:
                        if policy == "error":
                            raise ValueError(f"import_ics UID already exists: {uid}")
                        if policy == "skip":
                            skipped += 1
                            continue
                        if policy == "replace":
                            remove.update(existing.get(uid, []))
                            if uid in appended_index:
                                appended[appended_index[uid]] = source_block
                            else:
                                appended_index[uid] = len(appended)
                                appended.append(source_block)
                            replaced += 1
                            continue
                    appended_index.setdefault(uid, len(appended))
                    appended.append(source_block)
                    imported += 1
                if remove:
                    blocks = [b for idx, b in enumerate(blocks) if idx not in remove]
                blocks.extend(appended)
            else:
                raise ValueError(f"Unsupported calendar op: {op}")

        # Rebuild calendar preserving header/timezone blocks outside VEVENT
        stripped = VEVENT_BLOCK_RE.sub("", text)
        end_tag = "END:VCALENDAR"
        pos = stripped.upper().rfind(end_tag)
        if pos == -1:
            raise ValueError("Malformed iCalendar file: missing END:VCALENDAR")
        sections = [stripped[:pos].strip("\r\n")]
        sections.extend(tz_block.replace("\r\n", line_ending) for tz_block in added_timezones)
        sections.extend(b.replace("\r\n", line_ending) for b in blocks)
        sections = [section for section in sections if section.strip()]
        rebuilt = line_ending.join(sections) + (line_ending if sections else "") + end_tag + line_ending
        working_copy.write_text(rebuilt, encoding="utf-8")

        events_after = [parse_vevent(b, idx + 1, default_tz) for idx, b in enumerate(blocks)]
        conflicts, duplicate_uids = analyze_calendar_events(events_after)
        details = {"events_after": len(blocks), "conflicts": conflicts, "duplicate_uids": duplicate_uids}
        if has_import:
            details.update({"imported": imported, "replaced": replaced, "skipped": skipped})
        return details

    commit = commit_file(
        ics_path,
        expected_revision=expected_revision,
        suffix=ics_path.suffix.lower(),
        writer=writer,
    )
    return {
        "path": str(ics_path),
        **commit,
    }


def _parse_email_message(msg: email.message.Message, index: int) -> dict:
    body_text = ""
    body_html = ""
    attachments = []
    if msg.is_multipart():
        for part in msg.walk():
            disp = str(part.get("Content-Disposition", ""))
            ctype = part.get_content_type()
            fname = part.get_filename()
            if fname or "attachment" in disp.lower():
                payload = part.get_payload(decode=True) or b""
                attachments.append({
                    "filename": fname or "unnamed",
                    "content_type": ctype,
                    "bytes": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                })
            elif ctype == "text/plain" and not body_text:
                payload = part.get_payload(decode=True) or b""
                charset = part.get_content_charset() or "utf-8"
                body_text = payload.decode(charset, errors="replace")
            elif ctype == "text/html" and not body_html:
                payload = part.get_payload(decode=True) or b""
                charset = part.get_content_charset() or "utf-8"
                body_html = payload.decode(charset, errors="replace")
    else:
        payload = msg.get_payload(decode=True) or b""
        charset = msg.get_content_charset() or "utf-8"
        if msg.get_content_type() == "text/html":
            body_html = payload.decode(charset, errors="replace")
        else:
            body_text = payload.decode(charset, errors="replace")

    return {
        "ref": f"mail:{index}",
        "index": index,
        "message_id": str(msg.get("Message-ID", "")),
        "from": str(msg.get("From", "")),
        "to": str(msg.get("To", "")),
        "cc": str(msg.get("Cc", "")),
        "subject": str(msg.get("Subject", "")),
        "date": str(msg.get("Date", "")),
        "body_text": body_text,
        "body_html": body_html if not body_text else "",
        "attachments": attachments,
    }


def _is_filter_file(path: Path) -> bool:
    return path.name.lower() == "msgfilterrules.dat" or path.suffix.lower() == ".dat"


def _message_matches(message: dict, query: str) -> bool:
    needle = query.casefold()
    haystack = " ".join([
        message.get("subject", ""),
        message.get("from", ""),
        message.get("to", ""),
        message.get("cc", ""),
        message.get("body_text", ""),
    ])
    return needle in haystack.casefold()


def observe_mail(path: str | Path, cursor: int = 0, limit: int = 50, query: str | None = None) -> dict:
    mail_path = Path(path)
    if not mail_path.is_file():
        raise FileNotFoundError(str(mail_path))
    revision = sha256_file(mail_path)
    if _is_filter_file(mail_path):
        rules = parse_rules(mail_path.read_text(encoding="utf-8", errors="replace"))
        sliced = rules[cursor:cursor + limit]
        next_cursor = cursor + limit if cursor + limit < len(rules) else None
        return {
            "path": str(mail_path),
            "format": "thunderbird_filters",
            "revision": revision,
            "total_rules": len(rules),
            "rules": sliced,
            "next_cursor": next_cursor,
        }

    suffix = mail_path.suffix.lower()

    messages = []
    if suffix == ".eml":
        fmt = "eml"
        msg = email.message_from_bytes(mail_path.read_bytes(), policy=policy.default)
        messages.append(_parse_email_message(msg, 1))
    else:
        fmt = "mbox"
        box = mailbox.mbox(str(mail_path), create=False)
        try:
            for idx, msg in enumerate(box):
                messages.append(_parse_email_message(msg, idx + 1))
        finally:
            box.close()

    total_messages = len(messages)
    if query:
        messages = [message for message in messages if _message_matches(message, query)]
    sliced = messages[cursor:cursor + limit]
    next_cursor = cursor + limit if cursor + limit < len(messages) else None
    return {
        "path": str(mail_path),
        "format": fmt,
        "revision": revision,
        "total_messages": total_messages,
        "matched_messages": len(messages),
        "messages": sliced,
        "next_cursor": next_cursor,
        **({"query": query} if query else {}),
    }


def execute_mail(
    path: str | Path,
    commands: list[dict],
    expected_revision: str | None = None,
) -> dict:
    mail_path = Path(path)
    if not isinstance(commands, list) or not commands:
        raise ValueError("commands must be a non-empty list")
    if _is_filter_file(mail_path):
        return execute_filter_rules(mail_path, commands, expected_revision)

    effects = []
    for cmd in commands:
        op = cmd.get("op")
        if op == "extract_attachment":
            if not mail_path.is_file():
                raise FileNotFoundError(str(mail_path))
            if expected_revision and sha256_file(mail_path) != expected_revision:
                raise ValueError("Revision conflict")
            target_idx = int(cmd.get("message_index", 1))
            target_filename = cmd.get("filename")
            output_path = Path(cmd["output_path"])
            output_path.parent.mkdir(parents=True, exist_ok=True)

            if mail_path.suffix.lower() == ".eml":
                raw_msgs = [email.message_from_bytes(mail_path.read_bytes(), policy=policy.default)]
            else:
                box = mailbox.mbox(str(mail_path), create=False)
                try:
                    raw_msgs = list(box)
                finally:
                    box.close()
            if not 1 <= target_idx <= len(raw_msgs):
                raise ValueError(f"message_index {target_idx} out of range")
            msg = raw_msgs[target_idx - 1]
            saved = False
            for part in msg.walk():
                fname = part.get_filename()
                if fname and (target_filename is None or fname == target_filename):
                    payload = part.get_payload(decode=True) or b""
                    output_path.write_bytes(payload)
                    effects.append({
                        "op": op,
                        "filename": fname,
                        "output_path": str(output_path),
                        "bytes": len(payload),
                        "sha256": hashlib.sha256(payload).hexdigest(),
                    })
                    saved = True
                    break
            if not saved:
                raise ValueError(f"Attachment {target_filename!r} not found in message {target_idx}")
        elif op == "create_eml":
            msg = EmailMessage()
            msg["From"] = str(cmd.get("from", "user@localhost"))
            msg["To"] = ", ".join(cmd["to"]) if isinstance(cmd["to"], list) else str(cmd["to"])
            if cmd.get("cc"):
                msg["Cc"] = ", ".join(cmd["cc"]) if isinstance(cmd["cc"], list) else str(cmd["cc"])
            msg["Subject"] = str(cmd.get("subject", ""))
            msg["Date"] = str(cmd.get("date") or formatdate(localtime=True))
            msg["Message-ID"] = str(cmd.get("message_id") or make_msgid())
            if cmd.get("in_reply_to"):
                msg["In-Reply-To"] = str(cmd["in_reply_to"])
            msg.set_content(str(cmd.get("body", "")))
            for att_path in cmd.get("attachments", []):
                ap = Path(att_path)
                data = ap.read_bytes()
                content_type = mimetypes.guess_type(ap.name)[0] or "application/octet-stream"
                maintype, _, subtype = content_type.partition("/")
                msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=ap.name)
            mail_path.parent.mkdir(parents=True, exist_ok=True)
            mail_path.write_bytes(msg.as_bytes())
            effects.append({"op": op, "path": str(mail_path), "sha256": sha256_file(mail_path)})
        elif op == "delete_messages":
            if mail_path.suffix.lower() == ".eml":
                raise ValueError("delete_messages needs an mbox file, not a single .eml")
            if not mail_path.is_file():
                raise FileNotFoundError(str(mail_path))
            indices = cmd.get("indices")
            query = cmd.get("query")
            if not indices and not query:
                raise ValueError("delete_messages needs indices or a query")
            if expected_revision and sha256_file(mail_path) != expected_revision:
                raise ValueError("Revision conflict")

            def delete_writer(raw: bytes, working_copy: Path):
                working_copy.write_bytes(raw)
                box = mailbox.mbox(str(working_copy), create=False)
                try:
                    keys = list(box.keys())
                    if indices:
                        positions = sorted({int(position) for position in indices})
                        for position in positions:
                            if not 1 <= position <= len(keys):
                                raise ValueError(f"message index {position} out of range")
                        targets = [keys[position - 1] for position in positions]
                    else:
                        targets = [
                            key for key, message in box.items()
                            if _message_matches(_parse_email_message(message, 1), str(query))
                        ]
                    for key in targets:
                        box.remove(key)
                    box.flush()
                    return {"removed": len(targets), "messages_after": len(box)}
                finally:
                    box.close()

            commit = commit_file(
                mail_path,
                expected_revision=expected_revision or sha256_file(mail_path),
                suffix=mail_path.suffix.lower(),
                writer=delete_writer,
            )
            effects.append({"op": op, "path": str(mail_path), **commit})
        elif op == "append_mbox":
            mail_path.parent.mkdir(parents=True, exist_ok=True)
            if not mail_path.exists():
                mail_path.write_bytes(b"")
            rev_before = sha256_file(mail_path)
            if expected_revision and rev_before != expected_revision:
                raise ValueError("Revision conflict")

            def writer(raw: bytes, working_copy: Path):
                working_copy.write_bytes(raw)
                box = mailbox.mbox(str(working_copy), create=True)
                try:
                    if cmd.get("source_eml"):
                        with open(cmd["source_eml"], "rb") as handle:
                            msg = email.message_from_binary_file(handle, policy=policy.default)
                    else:
                        msg = EmailMessage()
                        msg["From"] = str(cmd.get("from", "user@localhost"))
                        msg["To"] = ", ".join(cmd["to"]) if isinstance(cmd["to"], list) else str(cmd["to"])
                        msg["Subject"] = str(cmd.get("subject", ""))
                        msg["Date"] = str(cmd.get("date") or formatdate(localtime=True))
                        msg["Message-ID"] = str(cmd.get("message_id") or make_msgid())
                        msg.set_content(str(cmd.get("body", "")))
                    box.add(msg)
                    box.flush()
                    return {"messages_after": len(box)}
                finally:
                    box.close()

            commit = commit_file(
                mail_path,
                expected_revision=expected_revision or rev_before,
                suffix=mail_path.suffix.lower(),
                writer=writer,
            )
            effects.append({
                "op": op,
                "path": str(mail_path),
                **commit,
            })
        else:
            raise ValueError(f"Unsupported mail op: {op}")

    return {
        "path": str(mail_path),
        "operations": len(effects),
        "effects": effects,
    }


def execute_filter_rules(
    path: str | Path,
    commands: list[dict],
    expected_revision: str | None = None,
) -> dict:
    dat_path = Path(path)
    if not dat_path.is_file():
        raise FileNotFoundError(str(dat_path))

    def writer(raw: bytes, working_copy: Path):
        text = raw.decode("utf-8", errors="replace")
        line_ending = "\r\n" if "\r\n" in text else "\n"
        rules = parse_rules(text)
        touched = []
        for cmd in commands:
            op = cmd.get("op")
            if op == "add_filter_rule":
                name = str(cmd.get("name") or "").strip()
                condition = str(cmd.get("condition") or "").strip()
                if not name:
                    raise ValueError("add_filter_rule needs a non-empty name")
                if not condition:
                    raise ValueError("add_filter_rule needs a non-empty condition")
                if any(rule["name"] == name for rule in rules):
                    raise ValueError(f"Filter rule named {name!r} already exists")
                rule = {
                    "name": name,
                    "enabled": bool(cmd.get("enabled", True)),
                    "type": str(cmd.get("type", "1")),
                    "condition": condition,
                    "actions": normalize_actions(cmd),
                    "extra": {},
                }
                rules.append(rule)
                touched.append(rule)
            elif op == "update_filter_rule":
                rule = select_rule(rules, cmd.get("name"), cmd.get("index"))
                if "new_name" in cmd:
                    new_name = str(cmd["new_name"]).strip()
                    if not new_name:
                        raise ValueError("new_name must be non-empty")
                    if any(other is not rule and other["name"] == new_name for other in rules):
                        raise ValueError(f"Filter rule named {new_name!r} already exists")
                    rule["name"] = new_name
                if "enabled" in cmd:
                    rule["enabled"] = bool(cmd["enabled"])
                if "type" in cmd:
                    rule["type"] = str(cmd["type"])
                if "condition" in cmd:
                    condition = str(cmd["condition"]).strip()
                    if not condition:
                        raise ValueError("condition must be non-empty")
                    rule["condition"] = condition
                if "actions" in cmd or "action" in cmd:
                    rule["actions"] = normalize_actions(cmd)
                touched.append(rule)
            elif op == "delete_filter_rule":
                rule = select_rule(rules, cmd.get("name"), cmd.get("index"))
                rules.remove(rule)
                touched.append({**rule, "deleted": True})
            else:
                raise ValueError(f"Unsupported filter op: {op}")
        working_copy.write_text(serialize_rules(rules, line_ending), encoding="utf-8")
        return {"rules_after": len(rules), "rules": touched}

    commit = commit_file(
        dat_path,
        expected_revision=expected_revision,
        suffix=dat_path.suffix.lower(),
        writer=writer,
    )
    return {"path": str(dat_path), **commit}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="agentos-pim")
    sub = parser.add_subparsers(dest="domain", required=True)

    cal = sub.add_parser("calendar")
    cal_sub = cal.add_subparsers(dest="action", required=True)
    c_obs = cal_sub.add_parser("observe")
    c_obs.add_argument("path")
    c_obs.add_argument("--tz", default=DEFAULT_TZ)
    c_exe = cal_sub.add_parser("execute")
    c_exe.add_argument("path")
    c_exe.add_argument("--expected-revision", required=True)
    c_exe.add_argument("--commands", required=True)
    c_exe.add_argument("--tz", default=DEFAULT_TZ)

    mail = sub.add_parser("mail")
    mail_sub = mail.add_subparsers(dest="action", required=True)
    m_obs = mail_sub.add_parser("observe")
    m_obs.add_argument("path")
    m_obs.add_argument("--cursor", type=int, default=0)
    m_obs.add_argument("--limit", type=int, default=50)
    m_obs.add_argument("--query")
    m_exe = mail_sub.add_parser("execute")
    m_exe.add_argument("path")
    m_exe.add_argument("--expected-revision", default=None)
    m_exe.add_argument("--commands", required=True)

    args = parser.parse_args(argv)
    if args.domain == "calendar":
        if args.action == "observe":
            out = observe_calendar(args.path, default_tz=args.tz)
        else:
            out = execute_calendar(args.path, expected_revision=args.expected_revision, commands=json.loads(args.commands), default_tz=args.tz)
    else:
        if args.action == "observe":
            out = observe_mail(args.path, cursor=args.cursor, limit=args.limit, query=args.query)
        else:
            out = execute_mail(args.path, commands=json.loads(args.commands), expected_revision=args.expected_revision)
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
