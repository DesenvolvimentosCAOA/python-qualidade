OFFLINE DEPENDENCY INSTALL FOR QAPP

Goal
- Download requirements on a machine with internet access.
- Install the exact dependencies in this machine local venv without internet.

Local environment target
- Python version: 3.14.2
- Architecture: 64bit

1) Machine with internet
- Copy requirements.txt from this project.
- Run:
  powershell -ExecutionPolicy Bypass -File scripts\offline_deps\prepare_wheelhouse.ps1 -RequirementsPath C:\QAPP\requirements.txt -OutputDir C:\QAPP\wheelhouse -PythonExe python -TargetPythonVersion 3.14 -TargetPlatform win_amd64 -TargetAbi cp314

- Zip or copy C:\QAPP\wheelhouse to this machine.

2) This machine (offline)
- Place wheelhouse in C:\QAPP\wheelhouse
- Run:
  powershell -ExecutionPolicy Bypass -File scripts\offline_deps\install_wheelhouse_local.ps1 -RequirementsPath C:\QAPP\requirements.txt -WheelhouseDir C:\QAPP\wheelhouse -PythonExe C:\QAPP\.venv\Scripts\python.exe

3) Optional quick check
- Run:
  C:\QAPP\.venv\Scripts\python.exe -c "import importlib.util; print('imageio_ffmpeg', bool(importlib.util.find_spec('imageio_ffmpeg')))"

Important
- Internet machine must use Python 3.14.x 64bit, same as local target.
- If internet machine is not Python 3.14, keep the target flags above to force downloading cp314 wheels.
- If install fails for missing wheel, regenerate wheelhouse with the same Python version and architecture.
