#!/usr/bin/env python3
"""Check the first aid corpus. Usage: python3 scripts/validate.py (needs PyYAML)."""

import json
import re
import sys
from pathlib import Path

import yaml

CORPUS = Path(__file__).resolve().parent.parent / "corpus"
MIN_SCENARIOS = 3
TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "integer": int,
    "null": type(None),
}


def load_yaml(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def check_schema(value, schema, where, errors):
    """Check the subset of JSON Schema that protocol.schema.json uses."""
    if "const" in schema and value != schema["const"]:
        errors.append(f"{where}: must be {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{where}: {value!r} is not one of {schema['enum']}")
    if "type" in schema:
        names = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(isinstance(value, TYPES[n]) for n in names):
            errors.append(f"{where}: expected {' or '.join(names)}, got {value!r}")
            return
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            errors.append(f"{where}: too short")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{where}: {value!r} does not match {schema['pattern']}")
    if isinstance(value, int) and value < schema.get("minimum", value):
        errors.append(f"{where}: below minimum {schema['minimum']}")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{where}: needs at least {schema['minItems']} items")
        for i, item in enumerate(value):
            check_schema(item, schema.get("items", {}), f"{where}[{i}]", errors)
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{where}: missing '{key}'")
        for key, item in value.items():
            if key in props:
                check_schema(item, props[key], f"{where}.{key}", errors)
            elif schema.get("additionalProperties") is False:
                errors.append(f"{where}: unexpected key {key!r}")


def targets(node):
    """Node ids that can follow this node."""
    if node["type"] == "question":
        return list(node["answers"].values())
    if node["type"] == "choice":
        return [o["next"] for o in node["options"]]
    if node["type"] == "procedure":
        return [node["next"]]
    return []


def check_graph(protocol, where, errors):
    nodes = protocol["nodes"]
    if protocol["start"] not in nodes:
        errors.append(f"{where}: start node '{protocol['start']}' does not exist")
        return
    broken = False
    for name, node in nodes.items():
        for target in targets(node):
            if target not in nodes:
                errors.append(f"{where}.{name}: points to missing node '{target}'")
                broken = True
    if broken:
        return

    reached, todo = set(), [protocol["start"]]
    while todo:
        name = todo.pop()
        if name not in reached:
            reached.add(name)
            todo.extend(targets(nodes[name]))
    for name in sorted(set(nodes) - reached):
        errors.append(f"{where}.{name}: can never be reached")

    # Every node must have some route to an end or a handoff.
    can_finish = {n for n, node in nodes.items() if node["type"] in ("end", "handoff")}
    changed = True
    while changed:
        changed = False
        for name, node in nodes.items():
            if name not in can_finish and any(t in can_finish for t in targets(node)):
                can_finish.add(name)
                changed = True
    for name in sorted(set(nodes) - can_finish):
        errors.append(f"{where}.{name}: stuck in a loop with no way out")


def walk(protocol, answers):
    """Follow the answers through the tree. Returns (path, problem)."""
    nodes, name, path = protocol["nodes"], protocol["start"], []
    remaining = list(answers)
    while len(path) < 100:
        path.append(name)
        node = nodes[name]
        if node["type"] in ("end", "handoff"):
            return path, f"unused answers {remaining}" if remaining else None
        if node["type"] == "procedure":
            name = node["next"]
            continue
        if not remaining:
            return path, f"ran out of answers at '{name}'"
        answer = remaining.pop(0)
        if node["type"] == "question":
            choices = node["answers"]
        else:
            choices = {o["key"]: o["next"] for o in node["options"]}
        if answer not in choices:
            return path, f"'{answer}' is not an answer to '{name}'"
        name = choices[answer]
    return path, "path is longer than 100 nodes"


def main():
    errors, warnings = [], []
    schema = json.loads((CORPUS / "schema" / "protocol.schema.json").read_text())
    source_ids = {s["id"] for s in load_yaml(CORPUS / "sources.yaml")["sources"]}
    planned = set(load_yaml(CORPUS / "planned.yaml")["planned"])

    protocols = {}
    for path in sorted((CORPUS / "protocols").glob("*.yaml")):
        data = load_yaml(path)
        before = len(errors)
        check_schema(data, schema, path.stem, errors)
        if len(errors) == before:
            for name, node in data["nodes"].items():
                kind = node.get("type") if isinstance(node, dict) else None
                if kind not in schema["$defs"]:
                    errors.append(f"{path.stem}.{name}: unknown node type {kind!r}")
                else:
                    check_schema(node, schema["$defs"][kind], f"{path.stem}.{name}", errors)
        if len(errors) > before:
            continue
        if data["id"] != path.stem:
            errors.append(f"{path.stem}: id '{data['id']}' must match the file name")
        protocols[data["id"]] = data

    used_planned = set()
    for pid, protocol in protocols.items():
        check_graph(protocol, pid, errors)
        for source in protocol["sources"]:
            if source["id"] not in source_ids:
                errors.append(f"{pid}: unknown source '{source['id']}'")
        links = [f["protocol"] for f in protocol["red_flags"]]
        links += [n["protocol"] for n in protocol["nodes"].values() if n["type"] == "handoff"]
        for link in links:
            if link in protocols:
                continue
            if link in planned:
                used_planned.add(link)
            else:
                errors.append(f"{pid}: hands off to unknown protocol '{link}'")
    for pid in sorted(planned & set(protocols)):
        errors.append(f"planned.yaml: '{pid}' is written now, remove it from the list")
    if used_planned:
        warnings.append("not written yet: " + ", ".join(sorted(used_planned)))

    counts = {pid: 0 for pid in protocols}
    scenarios = load_yaml(CORPUS / "tests" / "scenarios.yaml")["scenarios"]
    if not errors:
        for s in scenarios:
            label = f"scenario \"{s['input']}\""
            if s["protocol"] not in protocols:
                errors.append(f"{label}: unknown protocol '{s['protocol']}'")
                continue
            counts[s["protocol"]] += 1
            path, problem = walk(protocols[s["protocol"]], s["answers"])
            if problem:
                errors.append(f"{label}: {problem}")
            if path[-1] != s["ends_at"]:
                errors.append(f"{label}: ended at '{path[-1]}', expected '{s['ends_at']}'")
            for name in s.get("visits", []):
                if name not in path:
                    errors.append(f"{label}: never visited '{name}'")
        for pid, n in counts.items():
            if n < MIN_SCENARIOS:
                errors.append(f"{pid}: has {n} scenarios, needs {MIN_SCENARIOS}")

    unreviewed = [p for p, d in protocols.items() if d["review"]["status"] != "reviewed"]
    if unreviewed:
        warnings.append("not medically reviewed: " + ", ".join(unreviewed))

    for w in warnings:
        print("WARNING", w)
    for e in errors:
        print("ERROR  ", e)
    print(f"{len(protocols)} protocols, {len(scenarios)} scenarios, {len(errors)} errors")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
