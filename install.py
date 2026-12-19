"""
Run by 'Install deej Studio.bat'. Installs the needed packages, then puts
a 'deej Studio' icon on your Desktop and in the Start menu, and opens the app.
"""
import os, sys, subprocess
from pathlib import Path

HERE   = Path(__file__).resolve().parent
APP    = HERE / "deej Studio.pyw"
ICON   = HERE / "icon.ico"
PY     = Path(sys.executable)
PYW    = PY.with_name("pythonw.exe") if PY.with_name("pythonw.exe").exists() else PY


def step(msg): print(f"  > {msg}")


def install_packages():
    step("Installing packages (first time can take a minute)...")
    subprocess.call([str(PY), "-m", "pip", "install", "--upgrade", "pip", "-q"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    r = subprocess.call([str(PY), "-m", "pip", "install", "-q", "-r", str(HERE / "requirements.txt")])
    if r != 0:
        print("\n  [!] Package install failed. Check your internet connection and try again.")
        sys.exit(1)


def make_shortcuts():
    step("Adding deej Studio to your Desktop and Start menu...")
    ps = r"""
$s = New-Object -ComObject WScript.Shell
$dirs = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))
foreach ($d in $dirs) {
  $l = $s.CreateShortcut((Join-Path $d 'deej Studio.lnk'))
  $l.TargetPath = $env:DS_TARGET
  $l.Arguments = $env:DS_ARGS
  $l.WorkingDirectory = $env:DS_WD
  $l.IconLocation = $env:DS_ICON
  $l.Description = 'deej Studio - hardware volume mixer'
  $l.Save()
}
"""
    env = dict(os.environ, DS_TARGET=str(PYW), DS_ARGS=f'"{APP}"', DS_WD=str(HERE), DS_ICON=f"{ICON},0")
    r = subprocess.call(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], env=env)
    if r != 0:
        print("  [!] Couldn't create the shortcut. You can still double-click 'deej Studio.pyw'.")


def launch():
    step("Opening deej Studio...")
    flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([str(PYW), str(APP)], cwd=str(HERE), creationflags=flags, close_fds=True)


if __name__ == "__main__":
    if sys.platform != "win32":
        print("deej Studio's installer is for Windows."); sys.exit(1)
    install_packages()
    make_shortcuts()
    launch()
    print("\n  All done! From now on just open 'deej Studio' from your Desktop or Start menu.\n")
