import csv 
import os

SCHEMA = {
    "subscriber_id": {"type": "str", "required": True},
    "plan_id": {
        "type": "str",
        "required": True,
        "allowed": ["P01", "P02", "P03", "P04", "P05", "P06", "P07", "P08"],
    },
    "contract": {
        "type": "str",
        "required": True,
        "allowed": ["month-to-month", "one-year", "two-year"],
    },
    "tenure_months": {"type": "int", "required": True, "min": 1, "max": 72},
    "monthly_charges_inr": {
        "type": "float",
        "required": True,
        "min": 1,
        "max": 3000,
    },
    "support_calls_30d": {"type": "int", "required": True, "min": 0, "max": 20},
    "autopay": {"type": "str", "required": True, "allowed": ["Yes", "No"]},
}


def safe_int(val):
    try:
        return int(val)
    except (ValueError, TypeError):
        return None


def safe_float(val):
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def validate_record(record, schema=SCHEMA):
    violations = []
    for field, rules in schema.items():
        val = record.get(field, "")
        val_str = str(val).strip() if val is not None else ""

        if rules.get("required") and val_str in ("", "NA", "null", "None"):
            violations.append((field, "required"))
            continue

        expected_type = rules.get("type")
        typed_val = None
        if expected_type == "int":
            typed_val = safe_int(val_str)
            if typed_val is None:
                violations.append((field, "type"))
                continue
        elif expected_type == "float":
            typed_val = safe_float(val_str)
            if typed_val is None:
                violations.append((field, "type"))
                continue
        elif expected_type == "str":
            typed_val = val_str

        if "min" in rules and typed_val is not None:
            if typed_val < rules["min"]:
                violations.append((field, "min"))
        if "max" in rules and typed_val is not None:
            if typed_val > rules["max"]:
                violations.append((field, "max"))

        if "allowed" in rules:
            if typed_val not in rules["allowed"]:
                violations.append((field, "allowed"))

    return violations
