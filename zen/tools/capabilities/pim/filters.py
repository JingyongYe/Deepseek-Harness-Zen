"""Thunderbird `msgFilterRules.dat` parsing and serialization.

The file is a sequence of `key="value"` lines, with blank lines separating
rules. Unknown keys are preserved so a round-trip does not drop settings this
module does not model.
"""
from __future__ import annotations


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value.startswith('"') and value.endswith('"'):
        value = value[1:-1]
        chars = []
        escaped = False
        for char in value:
            if escaped:
                chars.append(char)
                escaped = False
            elif char == "\\":
                escaped = True
            else:
                chars.append(char)
        if escaped:
            chars.append("\\")
        return "".join(chars)
    return value


def _quote(value: str) -> str:
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def parse_rules(text: str) -> list[dict]:
    blocks: list[list[tuple[str, str]]] = []
    current: list[tuple[str, str]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            if current:
                blocks.append(current)
                current = []
            continue
        if stripped.startswith("#"):
            continue
        key, sep, raw = stripped.partition("=")
        if not sep or not key.strip():
            continue
        current.append((key.strip(), _unquote(raw)))
    if current:
        blocks.append(current)

    rules: list[dict] = []
    for index, pairs in enumerate(blocks, 1):
        fields: dict[str, str] = {}
        actions: list[dict] = []
        for key, value in pairs:
            lowered = key.lower()
            if lowered == "action":
                actions.append({"action": value})
            elif lowered == "actionvalue":
                if actions and "value" not in actions[-1]:
                    actions[-1]["value"] = value
                else:
                    actions.append({"action": "", "value": value})
            fields[lowered] = value
        rules.append({
            "index": index,
            "name": fields.get("name", ""),
            "enabled": fields.get("enabled", "yes").strip().lower() in {"yes", "true", "1", "on"},
            "type": fields.get("type", "1"),
            "condition": fields.get("condition", ""),
            "actions": actions,
            "extra": {
                key: value for key, value in fields.items()
                if key not in {"name", "enabled", "type", "condition", "action", "actionvalue"}
            },
        })
    return rules


def serialize_rules(rules: list[dict], line_ending: str = "\r\n") -> str:
    blocks = []
    for rule in rules:
        pairs: list[tuple[str, str]] = [
            ("name", rule.get("name", "")),
            ("enabled", "yes" if rule.get("enabled", True) else "no"),
            ("type", str(rule.get("type", "1"))),
        ]
        for action in rule.get("actions", []):
            pairs.append(("action", action.get("action", "")))
            if action.get("value") is not None:
                pairs.append(("actionValue", action["value"]))
        pairs.append(("condition", rule.get("condition", "")))
        pairs.extend(rule.get("extra", {}).items())
        blocks.append(line_ending.join(f"{key}={_quote(value)}" for key, value in pairs))
    return (line_ending * 2).join(blocks) + (line_ending if blocks else "")


def select_rule(rules: list[dict], name: str | None = None, index: int | None = None) -> dict:
    if index is not None:
        position = int(index)
        if not 1 <= position <= len(rules):
            raise ValueError(f"Filter rule index {position} out of range")
        return rules[position - 1]
    if name is not None:
        matches = [rule for rule in rules if rule["name"] == name]
        if not matches:
            raise ValueError(f"No filter rule named {name!r}")
        if len(matches) > 1:
            raise ValueError(f"Filter rule name {name!r} is ambiguous; use index")
        return matches[0]
    raise ValueError("Specify a filter rule name or index")


def normalize_actions(command: dict) -> list[dict]:
    actions = command.get("actions")
    if actions:
        normalized = []
        for action in actions:
            if not isinstance(action, dict) or not str(action.get("action", "")).strip():
                raise ValueError("Each filter action needs a non-empty 'action'")
            normalized.append({
                "action": str(action["action"]),
                "value": action.get("value", action.get("actionValue")),
            })
        return normalized
    if command.get("action"):
        return [{"action": str(command["action"]), "value": command.get("actionValue")}]
    raise ValueError("A filter rule needs at least one action")
