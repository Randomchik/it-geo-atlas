"""The small JSON Schema subset used for the two Codex structured outputs."""
import json
from pathlib import Path


def record(**fields):
    return dict(type="object", properties=fields, required=list(fields), additionalProperties=False)


def array(item):
    return {"type": "array", "items": item}


text = {"type": "string"}
strings = array(text)
legacy_lesson = record(source=text, through=text, unavailable=strings,
    mechanisms=array(record(question=text, observation=text, path=text, variation=text, prediction=text,
        alternatives=strings, next_questions=strings, evidence=array(record(
            fragment=text, distinction=text, ids=strings, decision=dict(type="string",
            enum=["existing", "changed", "linked", "deferred", "removed"]), reason=text)))),
    scenarios=array(record(entry=text, via=strings, targets=strings, lod=dict(type="integer"))))
lesson = record(**legacy_lesson["properties"], inventory=array(record(fragment=text, outcome=text)))
review = record(fingerprint=text, answers=array(record(question=text, answer=text, ids=strings)),
                problems=strings, observations=text, verdict=dict(type="string", enum=["pass", "revise", "blocked"]))


def validate(value, spec, at="$"):
    kind = spec["type"]
    expected = {"object": dict, "array": list, "string": str, "integer": int}[kind]
    if type(value) is not expected or ("enum" in spec and value not in spec["enum"]):
        raise ValueError(f"{at} ожидается {spec.get('enum',kind)}")
    if kind == "string" and not value.strip():
        raise ValueError(f"{at} пустая строка")
    if kind == "object":
        diff = set(value) ^ set(spec["properties"])
        if diff:
            raise ValueError(f"{at} проверь поля {sorted(diff)}")
        for key, child in spec["properties"].items():
            validate(value[key], child, f"{at}.{key}")
    if kind == "array":
        for index, item in enumerate(value):
            validate(item, spec["items"], f"{at}[{index}]")


if __name__ == "__main__":
    for name, schema in (("lesson", lesson), ("review", review)):
        Path(__file__).with_name(name + ".schema.json").write_text(json.dumps(schema, indent=2) + "\n")
