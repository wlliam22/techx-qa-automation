param(
    [string]$UnresolvedFrom,
    [string[]]$PytestArgs = @()
)

$ErrorActionPreference = "Stop"
$repositoryRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $repositoryRoot "venv\Scripts\python.exe"
$reportsDirectory = Join-Path $repositoryRoot "reports"

if (-not (Test-Path $python)) {
    throw "Python virtual environment not found: $python"
}

New-Item -ItemType Directory -Path $reportsDirectory -Force | Out-Null
$runId = Get-Date -Format "yyyyMMdd_HHmmss_fff"
$htmlReport = Join-Path $reportsDirectory "reporte_qa_$runId.html"
$junitReport = Join-Path $reportsDirectory "resultados_qa_$runId.xml"
$consoleLog = Join-Path $reportsDirectory "ejecucion_qa_$runId.log"
$arguments = @("-m", "pytest", "-vv", "-s", "-ra") + $PytestArgs
$arguments += @("--html=$htmlReport", "--self-contained-html", "--junitxml=$junitReport")

if ($UnresolvedFrom) {
    if (-not (Test-Path -LiteralPath $UnresolvedFrom)) {
        throw "JUnit report not found: $UnresolvedFrom"
    }

    [xml]$previousRun = Get-Content -LiteralPath $UnresolvedFrom -Raw
    $unresolved = @(
        $previousRun.SelectNodes("//testcase[*[self::failure or self::error or self::skipped]]")
    )
    $testNodeIds = @(
        foreach ($testCase in $unresolved) {
            $module = $testCase.GetAttribute("classname")
            $testName = $testCase.GetAttribute("name")
            $className = $null

            if ($module -match "^(.*)\.((?:Test|Describe|When)[A-Z][A-Za-z0-9_]*)$") {
                $module = $matches[1]
                $className = $matches[2]
            }

            $testPath = ($module -replace "\.", "\") + ".py"
            if ($className) {
                "$testPath::$className::$testName"
            }
            else {
                "$testPath::$testName"
            }
        }
    ) | Select-Object -Unique

    if ($testNodeIds.Count -eq 0) {
        Write-Host "No failed, errored, or skipped tests in: $UnresolvedFrom"
        Write-Host "Run the script without -UnresolvedFrom for the final full-suite pass."
        exit 0
    }

    Write-Host "Re-running $($testNodeIds.Count) unresolved test(s) from: $UnresolvedFrom"
    $arguments += $testNodeIds
}

$pytestExitCode = 1

Push-Location $repositoryRoot
try {
    & $python @arguments 2>&1 | Tee-Object -FilePath $consoleLog
    $pytestExitCode = $LASTEXITCODE
    $logContent = Get-Content -LiteralPath $consoleLog -Raw
    [System.IO.File]::WriteAllText(
        $consoleLog,
        $logContent,
        (New-Object System.Text.UTF8Encoding($false))
    )
}
finally {
    Pop-Location
}

Write-Host "HTML report: $htmlReport"
Write-Host "JUnit report: $junitReport"
Write-Host "Console log: $consoleLog"
exit $pytestExitCode
