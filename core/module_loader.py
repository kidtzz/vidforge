"""Automatic module discovery and loading from modules/ directory."""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from core.config import BASE_DIR


@dataclass
class LoadedModule:
    id: str
    name: str
    description: str
    input_schema: list[dict[str, Any]]
    run: Callable[[dict[str, Any], Any], dict[str, Any]]

    def to_metadata(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


def load_modules(modules_dir: Path | None = None) -> dict[str, LoadedModule]:
    """Scan modules/<name>/module.py and register all valid modules."""
    root = modules_dir or (BASE_DIR / "modules")
    registry: dict[str, LoadedModule] = {}

    if not root.exists():
        return registry

    for entry in sorted(root.iterdir()):
        if not entry.is_dir() or entry.name.startswith("_"):
            continue
        module_file = entry / "module.py"
        if not module_file.exists():
            continue

        spec = importlib.util.spec_from_file_location(
            f"vidforge_modules.{entry.name}", module_file
        )
        if spec is None or spec.loader is None:
            continue

        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        required = ("NAME", "DESCRIPTION", "INPUT_SCHEMA", "run")
        missing = [attr for attr in required if not hasattr(mod, attr)]
        if missing:
            raise RuntimeError(
                f"Modul '{entry.name}' tidak valid, kurang atribut: {', '.join(missing)}"
            )

        registry[entry.name] = LoadedModule(
            id=entry.name,
            name=str(mod.NAME),
            description=str(mod.DESCRIPTION),
            input_schema=list(mod.INPUT_SCHEMA),
            run=mod.run,
        )

    return registry
