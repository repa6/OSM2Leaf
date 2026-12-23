# leafmod: uruchamia nagraj.ps1 z uprawnieniami administratora (okno UAC) i czeka na koniec.
param([int]$Disk, [string]$Image, [string]$Log, [switch]$Verify)
$w = Join-Path $PSScriptRoot 'nagraj.ps1'
$a = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$w`"", '-Disk', $Disk, '-Image', "`"$Image`"", '-Log', "`"$Log`"")
if ($Verify) { $a += '-Verify' }
Start-Process -FilePath 'powershell.exe' -Verb RunAs -Wait -ArgumentList $a
