"""Restore the report workspace from the Git submission using only Python."""

import json
from pathlib import Path
import shutil


def main():
    package = Path(__file__).resolve().parent / "finalized files and output"
    workspace = package.parent / "report-workspace"
    if workspace.exists():
        raise SystemExit("Rename the existing report-workspace folder before restoring again.")
    layout = json.loads((package / "layout.json").read_text(encoding="utf-8"))
    for name, location in layout.items():
        source = (package / location).resolve()
        target = (workspace / name).resolve()
        if not source.is_relative_to(package) or not target.is_relative_to(workspace):
            raise ValueError("Invalid path in layout.json")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    shutil.copy2(package.parent / "README.md", workspace / "submission/README.md")
    print("Restored report project in", workspace)


if __name__ == "__main__":
    main()
