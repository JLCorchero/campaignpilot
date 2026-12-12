"""Adaptación de esquemas Pydantic al subconjunto JSON Schema estricto."""

from copy import deepcopy

from pydantic import BaseModel


def strict_schema(model_cls: type[BaseModel]) -> dict:
    """Genera el esquema estricto para una respuesta del agente."""
    schema = deepcopy(model_cls.model_json_schema())
    definitions = schema.get("$defs", {})

    def resolve(node: object, active_refs: frozenset[str] = frozenset()) -> object:
        if isinstance(node, list):
            return [resolve(item, active_refs) for item in node]
        if not isinstance(node, dict):
            return node

        result = dict(node)
        reference = result.pop("$ref", None)
        if reference is not None:
            if reference in active_refs:
                raise ValueError(
                    f"Referencia recursiva no compatible con esquema estricto: {reference}"
                )
            prefix = "#/$defs/"
            if not isinstance(reference, str) or not reference.startswith(prefix):
                raise ValueError(f"Referencia JSON Schema no compatible: {reference}")
            definition_name = reference[len(prefix) :].replace("~1", "/").replace("~0", "~")
            if definition_name not in definitions:
                raise ValueError(f"Definición JSON Schema inexistente: {definition_name}")
            resolved_definition = resolve(definitions[definition_name], active_refs | {reference})
            if not isinstance(resolved_definition, dict):
                raise ValueError(f"Definición JSON Schema inválida: {definition_name}")
            result = {**resolved_definition, **result}

        for key in ("minLength", "minItems", "maxItems", "pattern"):
            result.pop(key, None)
        if "const" in result:
            result["enum"] = [result.pop("const")]

        for key, value in list(result.items()):
            result[key] = resolve(value, active_refs)

        if result.get("type") == "object":
            properties = result.get("properties", {})
            result["required"] = list(properties)
            result["additionalProperties"] = False
        return result

    strict = resolve(schema)
    if not isinstance(strict, dict):
        raise TypeError("El esquema raíz de Pydantic debe ser un objeto")
    strict.pop("$defs", None)
    return strict
