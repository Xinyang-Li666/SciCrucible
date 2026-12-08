"""Resolve output destinations against the project root before any writes."""
from pathlib import Path


def validate_output_target(output_dir, project_root, input_paths=()):
    root = Path(project_root).resolve()
    out = Path(output_dir).resolve()
    if out == root:
        raise ValueError("output cannot be the project root")
    protected = [root / "database", root / "wiki"]
    for target in protected:
        target = target.resolve()
        if out == target or target in out.parents or out in target.parents:
            raise ValueError("output cannot overlap database/wiki or their ancestors")
    for item in input_paths:
        source = Path(item).resolve()
        if out == source or out in source.parents or source in out.parents:
            raise ValueError("output cannot overlap an input/source path")
    if out.exists():
        raise ValueError("output directory already exists")
    return out
