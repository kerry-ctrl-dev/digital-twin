from pathlib import Path
import subprocess


def run_checks(repo: str, language: str):
    root = Path(repo).resolve()
    if not root.is_dir():
        raise ValueError("Repository path must be an existing directory")
    if language == "python":
        commands = [["python", "-m", "pytest"], ["python", "-m", "compileall", "-q", "."]]
    elif language == "c":
        commands = [["make", "test"]]
    else:
        raise ValueError("language must be python or c")
    results = []
    for command in commands:
        try:
            result = subprocess.run(command, cwd=root, capture_output=True, text=True, check=False, timeout=300)
            results.append({"command": command, "returncode": result.returncode, "stdout": result.stdout, "stderr": result.stderr})
        except FileNotFoundError as exc:
            results.append({"command": command, "returncode": 127, "stdout": "", "stderr": str(exc)})
    return {"passed": all(r["returncode"] == 0 for r in results), "results": results}
