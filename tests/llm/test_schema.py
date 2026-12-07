"""Pruebas del esquema estructurado estricto para AgentAnswer (T4.1)."""

from typing import Any

from campaignpilot.contracts import AgentAnswer
from campaignpilot.llm.schema import strict_schema

_FORBIDDEN = {"minLength", "minItems", "maxItems", "pattern", "const", "$ref", "$defs"}


def _walk(schema: Any):
    if isinstance(schema, dict):
        yield schema
        for value in schema.values():
            yield from _walk(value)
    elif isinstance(schema, list):
        for value in schema:
            yield from _walk(value)


def _validate_minimal(schema: dict[str, Any], value: Any, path: str = "$:") -> None:
    """Valida los tipos, enums, propiedades y elementos usados por AgentAnswer."""
    expected_type = schema.get("type")
    if expected_type == "object":
        assert isinstance(value, dict), path
        properties = schema.get("properties", {})
        assert set(schema.get("required", [])) <= value.keys(), path
        if schema.get("additionalProperties") is False:
            assert value.keys() <= properties.keys(), path
        for name, child in properties.items():
            if name in value:
                _validate_minimal(child, value[name], f"{path}.{name}")
    elif expected_type == "array":
        assert isinstance(value, list), path
        for index, item in enumerate(value):
            _validate_minimal(schema["items"], item, f"{path}[{index}]")
    elif expected_type == "string":
        assert isinstance(value, str), path
    elif expected_type == "boolean":
        assert isinstance(value, bool), path
    elif expected_type == "integer":
        assert isinstance(value, int) and not isinstance(value, bool), path
    elif expected_type == "number":
        assert isinstance(value, int | float) and not isinstance(value, bool), path
    if "enum" in schema:
        assert value in schema["enum"], path


def test_strict_schema_inlines_refs_removes_unsupported_keywords_and_is_closed():
    """El esquema no contiene extensiones incompatibles y todos los objetos son cerrados."""
    schema = strict_schema(AgentAnswer)
    nodes = list(_walk(schema))

    assert schema.get("type") == "object"
    assert all(not (_FORBIDDEN & node.keys()) for node in nodes)
    object_nodes = [node for node in nodes if node.get("type") == "object"]
    assert object_nodes
    for node in object_nodes:
        assert node.get("additionalProperties") is False
        assert set(node.get("required", [])) == set(node.get("properties", {}))


def test_requires_human_becomes_single_true_enum_and_valid_answer_is_accepted():
    """El esquema conserva el invariante humano y acepta un AgentAnswer válido."""
    schema = strict_schema(AgentAnswer)
    requires_human = [
        node["properties"]["requires_human"]
        for node in _walk(schema)
        if node.get("type") == "object" and "requires_human" in node.get("properties", {})
    ]
    assert requires_human
    assert all(node.get("enum") == [True] for node in requires_human)

    answer = AgentAnswer(
        status="answered",
        root_causes=["cpc_increase"],
        claims=[
            {
                "text_template": "Subió el CPC: {ev_1}",
                "refs": [
                    {
                        "evidence_id": "ev_1",
                        "metric": "cpc",
                        "entity": "meta",
                        "period": "2026-W48",
                    }
                ],
            }
        ],
        actions=[
            {
                "lever": "adjust_bid",
                "target_entity": "meta",
                "evidence_ids": ["ev_1"],
                "requires_human": True,
            }
        ],
    )
    _validate_minimal(schema, answer.model_dump(mode="json"))
