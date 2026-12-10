# Closes AE error dialogs (OK button) so scripts never pile up behind a modal. Logs every click. Run: powershell -File ae_dialog_guard.ps1
Add-Type -AssemblyName UIAutomationClient
$log = Join-Path $PSScriptRoot "..\bridge\ae_dialog_guard.log"
$pat = 'Unable to execute|modal dialog|Error Code|could not|cannot|failed|restart After Effects|Script Error'
$AE = [System.Windows.Automation.AutomationElement]
function Say($m){ "$(Get-Date -f HH:mm:ss) $m" | Add-Content $log }
Say "guard started"
while ($true) {
  try {
    $ids = (Get-Process AfterFX -ErrorAction SilentlyContinue).Id
    if ($ids) {
      $kids = $AE::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children, [System.Windows.Automation.Condition]::TrueCondition)
      foreach ($w in $kids) {
        if ($ids -notcontains $w.Current.ProcessId) { continue }
        $btnCond = New-Object System.Windows.Automation.PropertyCondition($AE::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)
        $btns = $w.FindAll([System.Windows.Automation.TreeScope]::Descendants, $btnCond)
        $ok = $null; foreach ($b in $btns) { if ($b.Current.Name -match '^(OK|Ok|Aceptar)$') { $ok = $b; break } }
        if (-not $ok) { continue }
        $txts = $w.FindAll([System.Windows.Automation.TreeScope]::Descendants, (New-Object System.Windows.Automation.PropertyCondition($AE::ControlTypeProperty, [System.Windows.Automation.ControlType]::Text)))
        $all = ($txts | % { $_.Current.Name }) -join ' '
        if ($all -match $pat) { $ok.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke(); Say ("OK clicked: " + $all.Substring(0,[Math]::Min(160,$all.Length))) }
        else { Say ("dialog NOT clicked (no error text): " + $all.Substring(0,[Math]::Min(160,$all.Length))) }
      }
    }
  } catch { Say ("err " + $_.Exception.Message) }
  Start-Sleep -Seconds 2
}
