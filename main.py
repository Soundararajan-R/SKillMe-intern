from pathlib import Path
import subprocess
import sys


project_dir = Path(__file__).parent / "gemini-order-tool"
script = project_dir / "main.py"
python = project_dir / ".venv" / "Scripts" / "python.exe"

if not script.is_file():
    raise SystemExit(f"Project script not found: {script}")
if not python.is_file():
    raise SystemExit(f"Project virtual environment not found: {python}")

raise SystemExit(subprocess.call([str(python), str(script), *sys.argv[1:]]))