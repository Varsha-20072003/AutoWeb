param([ValidateSet("set","read","delete")] [string]$Action,
      [ValidatePattern("^[a-zA-Z][a-zA-Z0-9_-]{0,47}$")] [string]$Name)
$ErrorActionPreference = "Stop"
$folder = Join-Path $env:LOCALAPPDATA "AutoWeb\protected"
$path = Join-Path $folder ("input-" + $Name + ".dpapi")
if ($Action -eq "set") {
    [void][System.IO.Directory]::CreateDirectory($folder)
    $value = Read-Host "Enter protected AutoWeb input" -AsSecureString
    try {
        $cipher = ConvertFrom-SecureString -SecureString $value
        $file = [System.IO.File]::Open($path, "CreateNew", "Write", "None")
        try {
            $bytes = [System.Text.Encoding]::ASCII.GetBytes($cipher)
            $file.Write($bytes, 0, $bytes.Length)
        } finally { $file.Dispose() }
    } finally { $value.Dispose() }
} elseif ($Action -eq "delete") {
    Remove-Item -LiteralPath $path
} else {
    $value = ConvertTo-SecureString -String ([System.IO.File]::ReadAllText($path))
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($value)
    try {
        [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
        [Console]::Write([Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr))
    } finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
        $value.Dispose()
    }
}
