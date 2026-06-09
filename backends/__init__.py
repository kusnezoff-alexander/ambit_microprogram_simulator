"""Backend registry: auto-scan backends/*.py for Backend protocol implementors."""

from __future__ import annotations

import importlib
import inspect
from pathlib import Path

from programs_src.backend import Backend

_BACKENDS: dict[str, Backend] | None = None


def _load_backends() -> dict[str, Backend]:
    backends: dict[str, Backend] = {}
    backends_dir = Path(__file__).resolve().parent

    for py_file in sorted(backends_dir.glob("*.py")):
        if py_file.name.startswith("_"):
            continue
        module_name = f"backends.{py_file.stem}"
        try:
            mod = importlib.import_module(module_name)
        except Exception as e:
            import warnings
            warnings.warn(f"Could not import {module_name}: {e}")
            continue

        for _name, obj in inspect.getmembers(mod, inspect.isclass):
            if obj.__module__ != module_name:
                continue
            if isinstance(obj, type) and _is_backend_class(obj):
                instance = obj()
                if hasattr(instance, "name"):
                    backends[instance.name] = instance

    return backends


def _is_backend_class(cls: type) -> bool:
    """Return True if cls implements the Backend protocol (has compile and simulate_one)."""
    return (
        callable(getattr(cls, "compile", None))
        and callable(getattr(cls, "simulate_one", None))
        and hasattr(cls, "name")
        and hasattr(cls, "description")
    )


def get_backend(name: str) -> Backend:
    global _BACKENDS
    if _BACKENDS is None:
        _BACKENDS = _load_backends()
    if name not in _BACKENDS:
        available = ", ".join(sorted(_BACKENDS)) or "(none found)"
        raise KeyError(f"Unknown backend {name!r}. Available: {available}")
    return _BACKENDS[name]


def list_backends() -> list[str]:
    global _BACKENDS
    if _BACKENDS is None:
        _BACKENDS = _load_backends()
    return sorted(_BACKENDS)
