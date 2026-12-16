"""Local configuration files. Keep the JSON-only installation dependency-free."""

import json
from pathlib import Path


def load_config(path: Path):
    raw = path.read_text(encoding="utf-8")
    if path.suffix.lower() not in {".yaml", ".yml"}:
        return json.loads(raw)
    try:
        import yaml
    except ImportError:
        raise ValueError("YAML configuration requires the work extra") from None

    class Loader(yaml.SafeLoader):
        def construct_mapping(self, node, deep=False):
            mapping = super().construct_mapping(node, deep)
            if len(mapping) != len(node.value) or not all(isinstance(key, str) for key in mapping):
                raise ValueError("Expected unique string keys in YAML")
            return mapping

    try:
        return yaml.load(raw, Loader=Loader)
    except yaml.YAMLError:
        raise ValueError(f"Invalid YAML in {path}") from None
