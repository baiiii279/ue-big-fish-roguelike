import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description="Run a Python script in a running Unreal Editor for this project.")
    parser.add_argument("script", help="Path to a Python file to execute in the editor")
    parser.add_argument("--ue-root", default=os.environ.get("UE_ROOT", r"D:\UE_5.8"))
    args = parser.parse_args()

    editor = Path(args.ue_root) / "Engine" / "Binaries" / "Win64" / "UnrealEditor.exe"
    if not editor.exists():
        raise SystemExit(f"UE editor not found: {editor}")
    code = Path(args.script).read_text(encoding="utf-8")

    remote_python = editor.parents[2] / "Plugins" / "Experimental" / "PythonScriptPlugin" / "Content" / "Python"
    sys.path.insert(0, str(remote_python))
    import remote_execution

    remote = remote_execution.RemoteExecution()
    remote.start()
    try:
        for _ in range(40):
            if remote.remote_nodes:
                break
            time.sleep(0.2)
        target = ROOT.resolve()
        node = None
        for item in remote.remote_nodes:
            try:
                if Path(item.get("project_root", "")).resolve() == target:
                    node = item
                    break
            except OSError:
                continue
        if node is None:
            raise SystemExit(f"No running editor registered for {target}")
        remote.open_command_connection(node["node_id"])
        result = remote.run_command(code, exec_mode=remote_execution.MODE_EXEC_FILE)
        for item in result.get("output", []):
            sys.stdout.write(item.get("output", ""))
        if not result.get("success"):
            sys.stderr.write(str(result.get("result", "remote command failed")) + "\n")
            return 1
        return 0
    finally:
        remote.stop()


if __name__ == "__main__":
    raise SystemExit(main())
