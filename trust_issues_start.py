"""Start the Windows release from its extracted folder."""
import runpy
import sys
from pathlib import Path

ENTRY_POINTS = {"demo": "tools.launch", "setup": "tools.board"}


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ENTRY_POINTS:
        raise SystemExit("Start Trust Issues with START-DEMO.cmd or USB-SETUP.cmd.")

    module = ENTRY_POINTS[sys.argv.pop(1)]
    root = Path(__file__).resolve().parent
    required = (root / "tools" / "__init__.py", root / (module.replace(".", "/") + ".py"),
                root / "gateway" / "__init__.py")
    if any(not path.is_file() for path in required):
        raise SystemExit("Project files are missing. Extract the complete Trust Issues ZIP into a new folder.")

    # Embedded Python uses isolated imports. Anchor the project to this file.
    sys.path.insert(0, str(root))
    runpy.run_module(module, run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main()
