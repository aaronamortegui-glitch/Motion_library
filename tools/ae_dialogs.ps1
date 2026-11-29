# Finds the dialogs After Effects has open (they block every script, so the bridge waits) and closes the safe ones.
# AE draws its dialogs as child windows inside its main window, and their buttons are panes, not buttons: that is why
# a search for top-level windows with Button controls never saw them (LEARNINGS, After Effects 2027).
# Usage: powershell -NoProfile -File tools/ae_dialogs.ps1 [-Dismiss]
# Prints one line per dialog: "<title> | <texts> | <action>". Without -Dismiss it only lists them.
# Closed by itself (never anything that could lose work): script alerts and errors, "Can't find your project",
# Crash Repair Options (Continue: never Safe Mode or Reset Preferences), missing fonts/footage notices.
# Left for the person: save prompts, Safe Mode, preferences, licences, anything unknown.
param([switch]$Dismiss)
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

# title or text pattern -> the button to press. First match wins; save / discard prompts are never listed.
$safe = @(
  @{ match = 'Crash Repair Options';                          button = 'Continue' },
  @{ match = "Can.t find your project|couldn.t find";          button = 'OK' },
  @{ match = 'Script Alert|Script Error|Unable to execute|Error Code|After Effects error|After Effects warning'; button = 'OK' },
  @{ match = 'missing fonts|fonts are missing|missing footage|files are missing'; button = 'OK' }
)
$never = 'save|discard|don.t save|safe mode|reset preferences|licen|sign in|update'

$procs = @(Get-Process AfterFX -ErrorAction SilentlyContinue)
if (-not $procs) { "AE not running"; exit 0 }
$found = 0
foreach ($p in $procs) {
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
      $found++
      $all = "$title $texts"
      $action = "left for the person"
      $rule = $safe | Where-Object { $all -match $_.match } | Select-Object -First 1
      if ($rule -and $all -notmatch "($never).*\?") {
        $btn = $parts | Where-Object { $_.Current.Name -eq $rule.button } | Select-Object -First 1
        if (-not $btn) { $action = "no '$($rule.button)' button found" }
        elseif (-not $Dismiss) { $action = "would press '$($rule.button)'" }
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
      $short = if ($texts.Length -gt 160) { $texts.Substring(0, 160) + '…' } else { $texts }
      "$title | $short | $action"
    }
  }
}
if (-not $found) { "no dialog" }
