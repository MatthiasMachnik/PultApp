# Installiert das Setup, startet die App in der Simulation und spielt ein Update darüber.
# Nur für den Bau auf GitHub gedacht: Dort gibt es kein Mischpult.
$ErrorActionPreference = "Stop"
$setup = "dist\PultApp-Setup.exe"
$app = "$env:LOCALAPPDATA\Programs\PultApp\PultApp.exe"

function Wait-Simulation {
    foreach ($i in 1..60) {
        $found = Get-CimInstance Win32_Process -Filter "Name = 'PultApp.exe'"
        if ($found -and $found.CommandLine -like "*--simulation*") { return $found }
        Start-Sleep 1
    }
    throw "Die Simulation läuft nicht"
}

# Start-Process -Wait würde auch auf die App warten, die das Setup am Ende startet.
function Invoke-Setup($Arguments) {
    $process = Start-Process $setup $Arguments -PassThru
    if (-not $process.WaitForExit(120000)) { throw "Das Setup wird nicht fertig" }
}

Invoke-Setup "/VERYSILENT", "/NORESTART"
if (-not (Test-Path $app)) { throw "PultApp.exe wurde nicht installiert" }
if (Get-Process PultApp -ErrorAction SilentlyContinue) {
    throw "Nach der ersten Installation darf die App nicht von selbst starten"
}

Start-Process $app "--simulation"
$before = Wait-Simulation
Start-Sleep 5
if (-not (Get-Process -Id $before.ProcessId -ErrorAction SilentlyContinue)) { throw "Abgestürzt" }

# Update bei laufender App: Sie wird beendet und startet wieder als Simulation.
Invoke-Setup "/SILENT", "/NORESTART", "/SIMULATION=1"
$after = Wait-Simulation
if ($after.ProcessId -eq $before.ProcessId) { throw "Die alte Fassung läuft noch" }
Stop-Process -Id $after.ProcessId
Write-Output "Installation, Start und Update in Ordnung"
