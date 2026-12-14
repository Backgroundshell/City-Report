param(
    [ValidateRange(1, 10)][int]$CleanRuns = 2,
    [ValidateRange(0, 100)][int]$BrowserRuns = 10,
    [switch]$SnapshotOnly
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$id = (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
$output = Join-Path $root ('.artifacts\local-ci\' + $id)
$snapshot = Join-Path $output 'snapshot'
New-Item -ItemType Directory -Path $snapshot -Force | Out-Null

function Invoke-DockerNative {
    param([string[]]$Arguments, [switch]$Quiet, [string]$LogPath)
    $quoted = foreach ($argument in $Arguments) {
        if ($argument -notmatch '[\s"]' -and $argument.Length -gt 0) { $argument }
        else {
            $escaped = [regex]::Replace($argument, '(\\*)"', '$1$1\"')
            '"' + [regex]::Replace($escaped, '(\\+)$', '$1$1') + '"'
        }
    }
    $process = New-Object System.Diagnostics.Process
    $process.StartInfo.FileName = (Get-Command docker.exe -ErrorAction Stop).Source
    $process.StartInfo.Arguments = $quoted -join ' '
    $process.StartInfo.UseShellExecute = $false
    $process.StartInfo.CreateNoWindow = $true
    $process.StartInfo.RedirectStandardOutput = $true
    $process.StartInfo.RedirectStandardError = $true
    $process.StartInfo.EnvironmentVariables['BUILDX_GIT_INFO'] = 'false'
    $process.StartInfo.EnvironmentVariables['BUILDX_GIT_LABELS'] = 'false'
    $process.StartInfo.EnvironmentVariables['BUILDX_GIT_CHECK_DIRTY'] = 'false'
    [void]$process.Start()
    $stderr = $process.StandardError.ReadToEndAsync()
    $stdout = New-Object Text.StringBuilder
    while ($null -ne ($line = $process.StandardOutput.ReadLine())) {
        [void]$stdout.AppendLine($line)
        if (-not $Quiet) { [Console]::WriteLine($line) }
    }
    $process.WaitForExit()
    $errorText = $stderr.Result
    if (-not $Quiet -and $errorText) { [Console]::WriteLine($errorText) }
    if ($LogPath) { [IO.File]::WriteAllText($LogPath, $stdout.ToString() + $errorText) }
    $code = $process.ExitCode
    $process.Dispose()
    return $code
}
function Invoke-Docker {
    param([string[]]$Arguments)
    $code = Invoke-DockerNative -Arguments $Arguments
    if ($code -ne 0) { throw "Docker command failed: $($Arguments[0]) (exit $code)" }
}
function Copy-SourceFile {
    param([System.IO.FileInfo]$File)
    if ($File.Name -ieq 'codex.md') { return }
    $relative = $File.FullName.Substring($root.Length + 1)
    $parts = $relative -split '[\\/]'
    if ($parts | Where-Object { $_ -in @('.git', '.aws', '__pycache__', '.venv', 'node_modules', '.artifacts', '.private', 'private-reviews', 'backups') }) { return }
    if (($File.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw "Source symlinks are not allowed: $relative" }
    if ($File.Name -match '^\.env' -and $File.Name -ne '.env.production.example') { return }
    if ($File.Name -match '\.(db|sqlite|sqlite3|dump|backup|bak)([-.].*)?$|\.(sql\.(gz|bz2|xz|zip)|pem|key|pyc)$') { return }
    if ($File.Extension -in @('.py','.js','.html','.yaml','.yml','.sh','.ps1','.example','.md','.txt','.json','.css')) {
        $content = [IO.File]::ReadAllText($File.FullName)
        if ($content -match 'AIza[0-9A-Za-z_-]{35}|\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|\b(?:ghp_|github_pat_)[A-Za-z0-9_]{30,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----') {
            throw "Potential credential in source file: $relative"
        }
        if ($File.Name -eq '.env.production.example' -and $content -match '(?m)^[ \t]*(GEMINI_API_KEY|POSTGRES_PASSWORD|CITYREPORT_(ADMIN|RESIDENT)_PASSWORD)[ \t]*=[ \t]*[^ \t\r\n#]') { throw 'Production environment template contains a credential value.' }
    }
    $target = Join-Path $snapshot $relative
    New-Item -ItemType Directory -Path ([IO.Path]::GetDirectoryName($target)) -Force | Out-Null
    [IO.File]::Copy($File.FullName, $target, $false)
}
function Copy-SourceDirectory {
    param([string]$Directory)
    foreach ($item in Get-ChildItem -LiteralPath $Directory -Force) {
        if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw "Source symlink is not allowed: $($item.Name)" }
        if ($item.PSIsContainer) {
            if ($item.Name -notin @('.git','.aws','__pycache__','.venv','node_modules','.artifacts','.private','private-reviews','backups')) { Copy-SourceDirectory $item.FullName }
        } else { Copy-SourceFile $item }
    }
}
foreach ($file in Get-ChildItem -LiteralPath $root -File -Force) {
    if ($file.Extension -in @('.py','.yaml','.yml','.txt','.md') -or $file.Name -in @('.dockerignore','.gitignore','.gitattributes','.python-version','.node-version','.env.production.example','Dockerfile.backend','Dockerfile.frontend','Dockerfile.database')) { Copy-SourceFile $file }
}
foreach ($directory in @('static','tests','docker','deploy','scripts','.github','.githooks')) { Copy-SourceDirectory (Join-Path $root $directory) }
$manifest = @(Get-ChildItem -LiteralPath $snapshot -File -Recurse | Sort-Object FullName | ForEach-Object {
    [ordered]@{ path = $_.FullName.Substring($snapshot.Length + 1).Replace([char]92,[char]47); sha256 = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant() }
})
$manifest | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $output 'snapshot-manifest.json') -Encoding UTF8
$fixtureSha = (Get-FileHash -LiteralPath (Join-Path $output 'snapshot-manifest.json') -Algorithm SHA256).Hash.Substring(0,40).ToLowerInvariant()
if ($SnapshotOnly) { Write-Output $output; return }
$protected = @{}
foreach ($name in @('cityreport.db','projektflow.db')) { if (Test-Path -LiteralPath (Join-Path $root $name)) { $protected[$name] = (Get-FileHash -LiteralPath (Join-Path $root $name) -Algorithm SHA256).Hash } }
$tools = 'cityreport-ci-tools:local'
Invoke-Docker -Arguments @('build','--platform','linux/amd64','--file',(Join-Path $snapshot 'docker\ci\Dockerfile'),'--build-arg',('PYTHON_VERSION=' + [IO.File]::ReadAllText((Join-Path $snapshot '.python-version')).Trim()),'--build-arg',('NODE_VERSION=' + [IO.File]::ReadAllText((Join-Path $snapshot '.node-version')).Trim()),'--tag',$tools,$snapshot)
try {
    for ($run = 1; $run -le $CleanRuns; $run++) {
        $network = 'cityreport-lci-' + $id + '-' + $run
        $engine = $network + '-engine'
        $runOutput = Join-Path $output ('clean-' + $run)
        New-Item -ItemType Directory -Path $runOutput | Out-Null
        try {
            Invoke-Docker -Arguments @('network','create',$network)
            Invoke-Docker -Arguments @('run','--detach','--rm','--privileged','--name',$engine,'--network',$network,'--env','DOCKER_TLS_CERTDIR=','docker:29.8.2-dind')
            $ready = $false
            for ($attempt=0; $attempt -lt 60; $attempt++) {
                $code = Invoke-DockerNative -Arguments @('exec',$engine,'docker','info') -Quiet
                if ($code -eq 0) { $ready=$true; break }
                Start-Sleep -Seconds 1
            }
            if (-not $ready) { throw 'Isolated Docker engine did not become ready.' }
            $stressRuns = if ($run -eq 1) { $BrowserRuns } else { 0 }
            Invoke-Docker -Arguments @('run','--rm','--network',$network,'--shm-size','1g','--env',('DOCKER_HOST=tcp://' + $engine + ':2375'),'--env',('BROWSER_RUNS=' + $stressRuns),'--env',('VALIDATION_SHA=' + $fixtureSha),'--mount',('type=bind,source=' + $snapshot + ',target=/snapshot,readonly'),'--mount',('type=bind,source=' + $runOutput + ',target=/artifacts'),$tools,'bash','/snapshot/docker/ci/run.sh')
        } finally {
            [void](Invoke-DockerNative -Arguments @('logs',$engine) -Quiet -LogPath (Join-Path $runOutput 'engine.log'))
            $removed = Invoke-DockerNative -Arguments @('rm','--force','--volumes',$engine) -Quiet
            $networkRemoved = Invoke-DockerNative -Arguments @('network','rm',$network) -Quiet
            if ($removed -ne 0 -or $networkRemoved -ne 0) { throw 'Isolated validation resources could not be cleaned up.' }
        }
    }
} finally {
    foreach ($name in $protected.Keys) {
        if ((Get-FileHash -LiteralPath (Join-Path $root $name) -Algorithm SHA256).Hash -ne $protected[$name]) { throw "Existing database changed unexpectedly: $name" }
    }
    Write-Output "Validation artifacts: $output"
}
'PASS' | Set-Content -LiteralPath (Join-Path $output 'result.txt')
