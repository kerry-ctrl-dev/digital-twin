from pathlib import Path
import subprocess


def run_checks(repo: str, language: str, image: str = "digital-twin:local"):
    root = Path(repo).resolve()
    if not root.is_dir():
        raise ValueError("Repository path must be an existing directory")
    if language == "python":
        commands = [["python", "-m", "compileall", "-q", "."]]
    elif language == "c":
        raise ValueError("C sandbox checks need a compiler image; this starter currently enables the Python sandbox profile only")
    else:
        raise ValueError("language must be python or c")
    results = []
    for command in commands:
        try:
            docker_command = ["docker", "run", "--rm", "--network", "none", "--read-only", "--cap-drop", "ALL",
                              "--security-opt", "no-new-privileges", "--pids-limit", "128", "--memory", "1g",
                              "--cpus", "1", "--user", "10001:10001", "--tmpfs", "/tmp:rw,noexec,nosuid,size=256m",
                              "--env", "PYTHONPYCACHEPREFIX=/tmp/pycache",
                              "--mount", f"type=bind,src={root},dst=/workspace,readonly", "--workdir", "/workspace", image, *command]
            result = subprocess.run(docker_command, capture_output=True, text=True, check=False, timeout=300)
            results.append({"command": command, "returncode": result.returncode, "stdout": result.stdout, "stderr": result.stderr})
        except FileNotFoundError as exc:
            results.append({"command": command, "returncode": 127, "stdout": "", "stderr": str(exc)})
    return {"passed": all(r["returncode"] == 0 for r in results), "results": results}
