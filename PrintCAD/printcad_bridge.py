"""Codex CLI adapter. Pass questions via stdin, never through a shell."""
import os
import json
import shutil

def find_cli():
    paths = os.pathsep.join(p for p in os.environ.get("PATH","").split(os.pathsep) if os.path.isabs(p))
    exe = shutil.which("codex.exe" if os.name=="nt" else "codex",path=paths)
    if exe:
        return exe
    if os.name=="nt":
        import subprocess
        shell = os.path.join(os.environ.get("SystemRoot",r"C:\Windows"),"System32","WindowsPowerShell","v1.0","powershell.exe")
        try:
            root = subprocess.check_output([shell,"-NoProfile","-NonInteractive","-Command",
                "(Get-AppxPackage -Name OpenAI.Codex | Select-Object -First 1).InstallLocation"],
                creationflags=subprocess.CREATE_NO_WINDOW,timeout=5).decode().strip()
            exe = os.path.join(root,"app","resources","codex.exe")
            if os.path.isabs(exe) and os.path.isfile(exe):
                return exe
        except (OSError,ValueError,subprocess.SubprocessError):
            pass
    return ""

def arguments(python, output):
    server = os.path.join(os.path.dirname(os.path.abspath(__file__)),"printcad_mcp.py")
    config = "mcp_servers.printcad={command="+json.dumps(python,ensure_ascii=False)+",args="+json.dumps(["-I","-B",server],ensure_ascii=False)+"}"
    return ["exec","--ignore-user-config","--ephemeral","--skip-git-repo-check",
            "--sandbox","read-only","-c","features.shell_tool=false","-c",config,
            "-o",output,"-"]
