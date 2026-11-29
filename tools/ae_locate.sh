#!/usr/bin/env bash
# Sourced by the bash tools: finds After Effects without a fixed version, so a machine with only AE 2027 (or 2025,
# or several side by side) works. Windows: the running AfterFX.exe first, else the newest one installed.
# Overrides stay: SS_AFTERFX, SS_AERENDER (Windows paths), SS_AE_APP (macOS app name).
ae_win_dir() {
  local run
  run="$(powershell -NoProfile -Command "(Get-Process AfterFX -ErrorAction SilentlyContinue | Select-Object -First 1).Path" 2>/dev/null | tr -d '\r')"
  if [ -n "$run" ]; then dirname "$(cygpath -u "$run")"; return; fi
  ls -d /c/Program\ Files/Adobe/Adobe\ After\ Effects\ 20[0-9][0-9]/Support\ Files 2>/dev/null | sort | tail -1
}
ae_mac_app() {   # the running version, else the newest installed
  local run
  run="$(pgrep -fl "Adobe After Effects 20[0-9]+.app/Contents/MacOS/" 2>/dev/null | grep -oE "Adobe After Effects 20[0-9]{2}" | head -1)"
  [ -n "$run" ] && { echo "$run"; return; }
  ls -d /Applications/Adobe\ After\ Effects\ 20[0-9][0-9]/ 2>/dev/null | sort | tail -1 | xargs -I{} basename {}
}
