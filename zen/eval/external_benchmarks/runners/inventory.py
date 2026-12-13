#!/usr/bin/env python3
"""Inventory every official task from locked archives, without executing tasks.

This is static source coverage across OSWorld (369), OfficeWorld (180), and
WebArena (812) — 1,361 tasks in total. Execution and evaluation status remain
explicitly ``not_tested`` until verified in the distribution.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import re
import tarfile
import uuid
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[2]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def source_files(directory: Path, entry: dict) -> dict[str, bytes]:
    archive = directory / entry["archive"]
    hasher = hashlib.sha256()
    with archive.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    if archive.stat().st_size != entry["bytes"] or hasher.hexdigest() != entry["sha256"]:
        raise ValueError(f"Archive differs from lock: {archive}")
    with tarfile.open(archive) as bundle:
        return {
            member.name.split("/", 1)[1]: bundle.extractfile(member).read()
            for member in bundle
            if member.isfile() and "/" in member.name
        }


def flatten(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from flatten(child)
    elif isinstance(value, list):
        for child in value:
            yield from flatten(child)


def functions(value):
    return value if isinstance(value, list) else [value]


def visual_candidates(task: dict) -> list[str]:
    instruction = task.get("instruction", task.get("intent", ""))
    patterns = {
        "appearance_or_layout": r"\b(colou?r|font|align|appearance|layout|portrait|picture|image|photo|background|shape|chart|slide|screenshot|visual|crop|rotate)\b",
        "deictic_or_open_state": r"\b(this|current|currently|shown|above|below|attached)\b",
    }
    return [name for name, pattern in patterns.items() if re.search(pattern, instruction, re.I)]


def desktop_record(domain: str, task_id: str, path: str, raw: bytes, task: dict):
    evaluator = task["evaluator"]
    configs = task.get("config", [])
    urls = sorted({
        str(node[key])
        for node in flatten(task)
        for key in ("url", "path")
        if isinstance(node.get(key), str) and node[key].startswith(("http://", "https://"))
    })
    prompt = task["instruction"]
    return {
        "id": task_id,
        "domain": domain,
        "source_path": path,
        "source_sha256": sha(raw),
        "instruction_sha256": sha(prompt.encode()),
        "evaluator_functions": functions(evaluator["func"]),
        "setup_types": sorted({node["type"] for node in configs}),
        "postconfig_types": sorted({node["type"] for node in evaluator.get("postconfig", [])}),
        "getter_types": sorted({
            node["type"]
            for key in ("result", "expected")
            for node in functions(evaluator.get(key, {}))
            if isinstance(node, dict) and isinstance(node.get("type"), str)
        }),
        "resource_urls": urls,
        "related_apps": task.get("related_apps", []),
        "visual_review_candidates": visual_candidates(task),
        "has_infeasible_judgment": "infeasible" in functions(evaluator["func"]),
        "source_inventory_status": "present_and_hashed",
        "execution_status": "not_tested",
        "evaluation_status": "not_tested",
    }


def office_assets(task: dict, task_id: str, bundle: zipfile.ZipFile):
    names = set(bundle.namelist())
    result = {"inputs": [], "expected": []}
    prefix = "officeworld/" + task_id + "/"
    for config in task.get("config", []):
        if config["type"] != "download":
            continue
        for asset in config["parameters"]["files"]:
            base = Path(asset["path"]).name
            cache = str(uuid.uuid5(uuid.NAMESPACE_URL, asset["url"])) + "_" + base
            result["inputs"].append(asset_fact(prefix + cache, names, bundle))
    for node in flatten(task["evaluator"].get("expected", {})):
        if node.get("type") == "cloud_file":
            dests = node["dest"] if isinstance(node["dest"], list) else [node["dest"]]
            for dest in dests:
                result["expected"].append(asset_fact(prefix + dest, names, bundle))
    return result


def asset_fact(name: str, names: set[str], bundle: zipfile.ZipFile):
    fact = {"archive_path": name, "present": name in names}
    if name not in names:
        return fact
    data = bundle.read(name)
    fact.update(bytes=len(data), sha256=sha(data))
    detected = None
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        detected = "png"
    elif data.startswith(b"\xff\xd8\xff"):
        detected = "jpg"
    elif data.startswith(b"%PDF-"):
        detected = "pdf"
    elif zipfile.is_zipfile(io.BytesIO(data)):
        with zipfile.ZipFile(io.BytesIO(data)) as document:
            members = set(document.namelist())
            for core, kind in [
                ("word/document.xml", "docx"),
                ("xl/workbook.xml", "xlsx"),
                ("ppt/presentation.xml", "pptx"),
            ]:
                if core in members:
                    detected = kind
                    break
    fact["detected_format"] = detected
    declared = Path(name).suffix.lstrip(".").lower()
    if detected:
        fact["declared_format_matches"] = declared in ("jpg", "jpeg") if detected == "jpg" else declared == detected
    if detected in ("docx", "xlsx", "pptx"):
        errors = []
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as document:
                for member in document.namelist():
                    if member.endswith(".xml") or member.endswith(".rels"):
                        try:
                            ET.fromstring(document.read(member))
                        except ET.ParseError as error:
                            errors.append({"member": member, "error": str(error)})
        except zipfile.BadZipFile as error:
            errors.append({"member": "<package>", "error": str(error)})
        fact["xml_well_formed"] = not errors
        if errors:
            fact["xml_errors"] = errors
    return fact


def summary(name, entry, records, extra=None):
    if len(records) != entry["expected_tasks"]:
        raise ValueError(f"Wrong task count for {name}: {len(records)}")
    if len({r["id"] for r in records}) != len(records):
        raise ValueError(f"Duplicate IDs in {name}")
    result = {
        "schema_version": 1,
        "benchmark": name,
        "source_commit": entry["commit"],
        "source_archive_sha256": entry["sha256"],
        "task_count": len(records),
        "subset_selected": False,
        "scope": "static_inventory_not_execution_or_evaluation_coverage",
        "domains": dict(sorted(Counter(r["domain"] for r in records).items())),
        "evaluator_functions": dict(sorted(Counter(f for r in records for f in r["evaluator_functions"]).items())),
        "setup_types": dict(sorted(Counter(f for r in records for f in r.get("setup_types", [])).items())),
        "getter_types": dict(sorted(Counter(f for r in records for f in r.get("getter_types", [])).items())),
        "visual_candidate_count": sum(bool(r["visual_review_candidates"]) for r in records),
        "execution_tested_count": 0,
        "evaluation_tested_count": 0,
        "tasks": records,
    }
    if extra:
        result.update(extra)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, default=ROOT / "data/upstream")
    parser.add_argument("--output", type=Path, default=ROOT / "inventory")
    args = parser.parse_args()
    lock = json.loads((ROOT / "locks/upstream.json").read_text())["sources"]
    args.output.mkdir(parents=True, exist_ok=True)
    outputs = []
    for name, key in [("osworld", "osworld"), ("officeworld", "computerrl")]:
        entry = lock[key]
        files = source_files(args.upstream, entry)
        meta = json.loads(files[entry["task_manifest"]])
        folder = "examples_office" if name == "officeworld" else "examples"
        records = []
        assets_entry = lock["officeworld-assets"]
        assets_path = args.upstream / assets_entry["archive"]
        office_zip = None
        if name == "officeworld":
            hasher = hashlib.sha256()
            with assets_path.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    hasher.update(block)
            if assets_path.stat().st_size != assets_entry["bytes"] or hasher.hexdigest() != assets_entry["sha256"]:
                raise ValueError("OfficeWorld raw asset archive differs from lock")
            office_zip = zipfile.ZipFile(assets_path)
        try:
            for domain, ids in meta.items():
                for task_id in ids:
                    path = f"evaluation_examples/{folder}/{domain}/{task_id}.json"
                    raw = files[path]
                    task = json.loads(raw)
                    if task["id"] != task_id:
                        raise ValueError(f"Task ID mismatch: {path}")
                    record = desktop_record(domain, task_id, path, raw, task)
                    if office_zip:
                        record["assets"] = office_assets(task, task_id, office_zip)
                    records.append(record)
        finally:
            if office_zip:
                office_zip.close()
        extra = None
        if name == "officeworld":
            extra = {
                "asset_archive_sha256": assets_entry["sha256"],
                "tasks_with_missing_inputs": [r["id"] for r in records if any(not a["present"] for a in r["assets"]["inputs"])],
                "tasks_with_missing_expected": [r["id"] for r in records if any(not a["present"] for a in r["assets"]["expected"])],
                "tasks_with_malformed_input_xml": [r["id"] for r in records if any(a.get("xml_well_formed") is False for a in r["assets"]["inputs"])],
                "tasks_with_malformed_expected_xml": [r["id"] for r in records if any(a.get("xml_well_formed") is False for a in r["assets"]["expected"])],
                "tasks_with_input_format_mismatch": [r["id"] for r in records if any(a.get("declared_format_matches") is False for a in r["assets"]["inputs"])],
            }
        outputs.append((name, summary(name, entry, records, extra)))

    entry = lock["webarena"]
    files = source_files(args.upstream, entry)
    raw = files[entry["task_manifest"]]
    records = []
    for index, task in enumerate(json.loads(raw)):
        domain = "+".join(sorted(task["sites"]))
        records.append({
            "id": str(task["task_id"]),
            "domain": domain,
            "source_path": entry["task_manifest"],
            "source_index": index,
            "source_sha256": sha(raw),
            "task_canonical_sha256": sha(json.dumps(task, sort_keys=True, separators=(",", ":")).encode()),
            "instruction_sha256": sha(task["intent"].encode()),
            "evaluator_functions": task["eval"]["eval_types"],
            "sites": task["sites"],
            "require_login": task["require_login"],
            "require_reset": task.get("require_reset", False),
            "start_url": task["start_url"],
            "storage_state": task.get("storage_state"),
            "visual_review_candidates": visual_candidates(task),
            "source_inventory_status": "present_and_hashed",
            "execution_status": "not_tested",
            "evaluation_status": "not_tested",
        })
    outputs.append(("webarena", summary("webarena", entry, records)))

    for name, document in outputs:
        (args.output / f"{name}.json").write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps({key: value for key, value in document.items() if key != "tasks"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
