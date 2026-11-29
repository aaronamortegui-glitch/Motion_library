# After Effects watchdog: finds the dialogs AE has open (they block every script, so Claude's bridge waits), closes the
# safe ones, and notices when AE stops responding.
# AE draws its dialogs as child windows inside its main window, and their buttons are panes, not buttons: that is why
# a search for top-level windows with Button controls never saw them (LEARNINGS, After Effects 2027).
# Usage:
#   powershell -NoProfile -File tools/ae_dialogs.ps1            list AE's dialogs and what would be pressed
#   powershell -NoProfile -File tools/ae_dialogs.ps1 -Dismiss   press the safe buttons once
#   powershell -NoProfile -WindowStyle Hidden -File tools/ae_dialogs.ps1 -Watch
#                                                               keep watching (one copy per user; the MCP starts it)
# Closed by itself (never anything that could lose work):
#   script alerts and errors, "Can't find your project", missing fonts/footage notices -> OK
#   Crash Repair Options -> Continue (never Safe Mode or Reset Preferences)
#   Recover Auto-Saved Project -> Cancel only when that auto-save is older than 2 hours (the file stays in the
#     Auto-Save folder; the log names it). A recent one is left for the person: it may hold their work.
# Left for the person: save prompts, Safe Mode, preferences, licences, anything unknown.
# A frozen AE (not responding for 90 s) is logged and flagged in bridge/outbox/_ae_hung.txt. It is never closed:
# closing AE loses work and its next start asks for authorizations again.
# Log: bridge/ae_watchdog.log
param([switch]$Dismiss, [switch]$Watch, [int]$HangSeconds = 90)
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
Add-Type @"
using System; using System.Runtime.InteropServices;
public static class MdnaMouse {
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern bool GetCursorPos(out POINT p);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint x, uint y, uint d, IntPtr e);
  public struct POINT { public int X; public int Y; }
  public static void Click(int x, int y) { POINT o; GetCursorPos(out o); SetCursorPos(x, y);
    mouse_event(2, 0, 0, 0, IntPtr.Zero); mouse_event(4, 0, 0, 0, IntPtr.Zero); SetCursorPos(o.X, o.Y); }
}
"@
$AE = [System.Windows.Automation.AutomationElement]
$T = [System.Windows.Automation.TreeScope]
$CT = [System.Windows.Automation.ControlType]
$root = Split-Path -Parent $PSScriptRoot
$log = Join-Path $root "bridge\ae_watchdog.log"
$hungFlag = Join-Path $root "bridge\outbox\_ae_hung.txt"
function Say($m) { try { "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $m" | Add-Content -Path $log -Encoding UTF8 } catch {} }

# title or text pattern -> the button to press. First match wins; save / discard prompts are never listed.
# trusted: matched by its exact title, so words in its body (Crash Repair names Safe Mode) do not stop it.
$safe = @(
  @{ match = 'Crash Repair Options';                          button = 'Continue'; trusted = $true },
  @{ match = 'Recover Auto-Saved Project';                    button = 'Cancel'; oldAutoSave = $true; trusted = $true },
  @{ match = "Can.t find your project|couldn.t find";          button = 'OK' },
  @{ match = 'Script Alert|Script Error|Unable to execute|Error Code|After Effects error|After Effects warning'; button = 'OK' },
  @{ match = 'missing fonts|fonts are missing|missing footage|files are missing'; button = 'OK' }
)
$never = 'save changes|discard|don.t save|safe mode|reset preferences|licen|sign in'

function AutoSaveAge($text) {
  # "(last saved 2026-Nov-24 21:40:03)" -> hours since then; $null when the date cannot be read
  if ($text -match 'last saved (\d{4})-([A-Za-z]{3})-(\d{1,2}) (\d{1,2}):(\d{2}):(\d{2})') {
    try {
      $d = [datetime]::ParseExact("$($Matches[1])-$($Matches[2])-$($Matches[3]) $($Matches[4]):$($Matches[5]):$($Matches[6])",
                                  'yyyy-MMM-d H:mm:ss', [Globalization.CultureInfo]::InvariantCulture)
      return ((Get-Date) - $d).TotalHours
    } catch {}
  }
  return $null
}

function Scan([bool]$press) {
  $lines = @()
  foreach ($p in @(Get-Process AfterFX -ErrorAction SilentlyContinue)) {
    $cond = New-Object System.Windows.Automation.PropertyCondition($AE::ProcessIdProperty, [int]$p.Id)
    foreach ($top in $AE::RootElement.FindAll($T::Children, $cond)) {
      # the dialogs: Window elements inside AE's main window, or extra top-level windows of the process
      $wins = @($top.FindAll($T::Descendants, (New-Object System.Windows.Automation.PropertyCondition($AE::ControlTypeProperty, $CT::Window))))
      if ($top.Current.ClassName -notmatch '^AE_CApplication') { $wins = @($top) + $wins }
      foreach ($w in $wins) {
        $title = $w.Current.Name
        $parts = @($w.FindAll($T::Descendants, [System.Windows.Automation.Condition]::TrueCondition) | Where-Object { $_.Current.Name })
        $texts = ($parts | ForEach-Object { $_.Current.Name } | Select-Object -Unique) -join ' / '
        if (-not $title -and -not $texts) { continue }
        if (-not $title -and $texts -match '^DroverLord') { continue }   # a floating panel, not a dialog
        $all = "$title $texts"
        $action = "left for the person"
        $rule = $safe | Where-Object { $all -match $_.match } | Select-Object -First 1
        if ($rule -and $rule.oldAutoSave) {
          $age = AutoSaveAge $all
          if ($null -eq $age -or $age -lt 2) { $rule = $null; $action = "left for the person (recent auto-save: it may hold work)" }
        }
        if ($rule -and ($rule.trusted -or $all -notmatch $never)) {
          $btn = $parts | Where-Object { $_.Current.Name -eq $rule.button } | Select-Object -First 1
          if (-not $btn) { $action = "no '$($rule.button)' button found" }
          elseif (-not $press) { $action = "would press '$($rule.button)'" }
          else {
            $done = $false
            try { $btn.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke(); $done = $true } catch {}
            if (-not $done) {
              $r = $btn.Current.BoundingRectangle
              if ($r.Width -gt 0) { [MdnaMouse]::Click([int]($r.X + $r.Width / 2), [int]($r.Y + $r.Height / 2)); $done = $true }
            }
            $action = if ($done) { "pressed '$($rule.button)'" } else { "could not press '$($rule.button)'" }
          }
        }
        $short = if ($texts.Length -gt 200) { $texts.Substring(0, 200) + '...' } else { $texts }
        $lines += "$title | $short | $action"
      }
    }
  }
  return $lines
}

if (-not $Watch) {
  if (-not (Get-Process AfterFX -ErrorAction SilentlyContinue)) { "AE not running"; exit 0 }
  $out = @(Scan $Dismiss.IsPresent)
  foreach ($l in $out) { if ($Dismiss -and $l -match 'pressed') { Say "dismiss: $l" } }
  if ($out.Count) { $out } else { "no dialog" }
  exit 0
}

# -Watch: one copy per user
$created = $false
$mutex = New-Object System.Threading.Mutex($true, "Local\MotionDNA_AE_Watchdog", [ref]$created)
if (-not $created) { exit 0 }
Say "watchdog started (pid $PID)"
$seen = @{}; $since = $null
while ($true) {
  try {
    $p = Get-Process AfterFX -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $p) {
      if ($since) { Remove-Item $hungFlag -ErrorAction SilentlyContinue; $since = $null }
      Start-Sleep -Seconds 5; continue
    }
    if (-not $p.Responding) {
      if (-not $since) { $since = Get-Date }
      $secs = [int]((Get-Date) - $since).TotalSeconds
      if ($secs -ge $HangSeconds -and -not (Test-Path $hungFlag)) {
        "After Effects not responding since $($since.ToString('HH:mm:ss')) (pid $($p.Id)). Not closed: wait for it, or close it yourself." |
          Set-Content -Path $hungFlag -Encoding UTF8
        Say "AE not responding for $secs s (pid $($p.Id)); flagged, not closed"
      }
    } else {
      if ($since) {
        $secs = [int]((Get-Date) - $since).TotalSeconds
        if (Test-Path $hungFlag) { Remove-Item $hungFlag -ErrorAction SilentlyContinue; Say "AE responding again after $secs s" }
        $since = $null
      }
      foreach ($l in @(Scan $true)) {
        if ($l -match 'pressed') { Say "dismissed: $l" }
        elseif (-not $seen.ContainsKey($l)) { Say "dialog: $l" }   # each unknown dialog logged once
        $seen[$l] = $true
      }
    }
  } catch { Say ("error: " + $_.Exception.Message) }
  Start-Sleep -Seconds 3
}
