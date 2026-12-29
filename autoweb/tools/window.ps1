# Optional adapter. Never load saved browser data.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$request = [Console]::ReadLine() | ConvertFrom-Json
$element = [System.Windows.Automation.AutomationElement]
$scope = [System.Windows.Automation.TreeScope]
$condition = [System.Windows.Automation.Condition]::TrueCondition
if ($request.action -eq 'probe') {
    @{ available = $true } | ConvertTo-Json -Compress
    exit 0
}
$targets = @($element::RootElement.FindAll($scope::Children, $condition) | Where-Object {
    $_.Current.Name -ceq $request.title -and
    (Get-Process -Id $_.Current.ProcessId -ErrorAction SilentlyContinue).ProcessName -in @('chrome','msedge')
})
if ($targets.Count -ne 1) { throw 'Expected one matching Chrome or Edge window' }
$docType = [System.Windows.Automation.ControlType]::Document
$docCondition = [System.Windows.Automation.PropertyCondition]::new($element::ControlTypeProperty, $docType)
$docs = @($targets[0].FindAll($scope::Descendants, $docCondition) | Where-Object { !$_.Current.IsOffscreen })
if ($docs.Count -ne 1) { throw 'Expected one visible web document' }
$byName = [System.Windows.Automation.PropertyCondition]::new($element::NameProperty, $request.name)
$controls = @($docs[0].FindAll($scope::Descendants, $byName) | Where-Object {
    !$_.Current.IsPassword -and !$_.Current.IsOffscreen -and $_.Current.IsEnabled
})
if ($controls.Count -ne 1) { throw 'Expected one visible, enabled, non-password control' }
if ($request.action -eq 'invoke') {
    if ($request.approved -ne $true) { throw 'Explicit approval required' }
    $controls[0].GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
}
@{ found = $true } | ConvertTo-Json -Compress
