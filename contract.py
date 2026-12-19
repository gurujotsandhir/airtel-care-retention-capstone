import json

CONTRACT_SCHEMA = {
    "reasoning": {"type": "str", "required": True},
    "customer_name": {"type": "str", "required": False, "nullable": True},
    "product": {"type": "str", "required": False, "nullable": True},
    "issue_type": {"type": "str", "required": True, "allowed": ["billing", "technical", "cancellation", "other"]},
    "urgency": {"type": "str", "required": True, "allowed": ["urgent", "normal", "low"]},
    "refund_requested": {"type": "bool", "required": True},
    "amount_inr": {"type": "num", "required": False, "nullable": True}
}

def clean_for_prompt(text):
    return " ".join(text.replace("!", "").split())

def build_prompt(text, feedback=""):
    schema_str = json.dumps(CONTRACT_SCHEMA, indent=2)
    instructions = f"Write only valid JSON following this contract:\n{schema_str}"
    if feedback:
        fb_text = f"Your previous response was invalid: {feedback}\n"
    else:
        fb_text = ""
    return f"{instructions}\n{fb_text}MESSAGE: {text}"

def parse(raw):
    raw_str = raw.strip()
    if raw_str.startswith("```"):
        raise ValueError("Code fences not allowed")
    obj = json.loads(raw_str)
    if not isinstance(obj, dict):
        raise ValueError("Must be a JSON object")
    return obj

def check(result):
    problems = []
    for key, spec in CONTRACT_SCHEMA.items():
        if key not in result:
            problems.append(f"missing key '{key}'")
            continue
        val = result[key]
        if val is None:
            if not spec.get("nullable", False):
                problems.append(f"key '{key}' cannot be null")
            continue
        
        expected_type = spec["type"]
        if expected_type == "str":
            if not isinstance(val, str):
                problems.append(f"key '{key}' must be string")
            elif "allowed" in spec and val not in spec["allowed"]:
                problems.append(f"key '{key}' value '{val}' not in allowed list")
        elif expected_type == "bool":
            if not isinstance(val, bool):
                problems.append(f"key '{key}' must be boolean")
        elif expected_type == "num":
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                problems.append(f"key '{key}' must be number")
    return problems
