"""Small transport-schema validator; domain-specific validation stays in capabilities."""
import math


def validate(value, contract, path="params"):
    kinds = {"object": isinstance(value, dict), "array": isinstance(value, list),
             "string": isinstance(value, str), "integer": type(value) is int,
             "number": type(value) in (int, float) and math.isfinite(value), "boolean": type(value) is bool}
    if "type" in contract and not kinds.get(contract["type"], False):
        raise ValueError(path + ": expected " + contract["type"])
    if "enum" in contract and value not in contract["enum"]:
        raise ValueError(path + ": invalid choice")
    if isinstance(value, dict):
        for name in contract.get("required", []):
            if name not in value:
                raise ValueError(path + ": missing " + name)
        properties = contract.get("properties", {})
        for name, child in value.items():
            if name in properties:
                validate(child, properties[name], path + "." + name)
            elif contract.get("additionalProperties") is False:
                raise ValueError(path + ": unknown field " + name)
            elif isinstance(contract.get("additionalProperties"), dict):
                validate(child, contract["additionalProperties"], path + "." + name)
    if isinstance(value, list):
        if len(value) < contract.get("minItems", 0):
            raise ValueError(path + ": too few items")
        for index, child in enumerate(value):
            validate(child, contract.get("items", {}), path + f"[{index}]")
