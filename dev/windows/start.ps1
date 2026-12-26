# Installs Fakturama 2.2.1 and opens it in English with an empty workspace.
$ErrorActionPreference = "Stop"; $ProgressPreference = "SilentlyContinue"
$root = "C:\fakturama"; $workspace = "C:\fakturama-data"
if (-not (Test-Path $root)) {
    $zip = "$env:USERPROFILE\fakturama-2.2.1.zip"
    if (-not (Test-Path $zip)) {
        curl.exe -fsSL --retry 8 --retry-delay 15 --retry-all-errors --connect-timeout 30 -o $zip `
            "https://files.fakturama.info/release/v2.2.1/Fakturama-2.2.1-windows-x64_with_jre.zip"
        if ($LASTEXITCODE) { Remove-Item $zip -ErrorAction SilentlyContinue; throw "Download failed" }
    }
    Expand-Archive $zip "$env:TEMP\fakturama-setup" -Force
    $setup = Get-ChildItem "$env:TEMP\fakturama-setup" -Filter *.exe | Select-Object -First 1
    # install4j: -q installs without questions
    $run = Start-Process $setup.FullName -ArgumentList "-q", "-dir", $root -PassThru -Wait
    Write-Host "Installer exit code $($run.ExitCode)"
}
# Pre-select the workspace, which is all the first-run dialog asks for.
$prefs = "$env:USERPROFILE\.fakturama2\.metadata\.plugins\org.eclipse.core.runtime\.settings"
New-Item -ItemType Directory -Force $prefs, $workspace | Out-Null
"GENERAL_WORKSPACE=C\:\\fakturama-data`neclipse.preferences.version=1`n" |
    Set-Content -NoNewline -Encoding ascii "$prefs\com.sebulli.fakturama.rcp.prefs"
Get-ChildItem $root | Select-Object -ExpandProperty Name | Write-Host
$exe = Get-ChildItem $root -Recurse -Filter "Fakturama.exe" | Select-Object -First 1
Write-Host "Starting $($exe.FullName)"
Start-Process $exe.FullName -ArgumentList "-nl", "en_US" -WorkingDirectory $exe.DirectoryName
