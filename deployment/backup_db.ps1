<#
.SYNOPSIS
    Back up the Language Helper PostgreSQL database from the remote Docker host
    to this Windows machine. Intended for Windows Task Scheduler.

.DESCRIPTION
    1. Over SSH, runs pg_dump inside the database container (custom format) and
       validates the archive with pg_restore --list.
    2. Downloads the dump with scp into the local backup directory.
    3. Verifies local size and SHA-256 against the remote values.
    4. Writes a .sha256 sidecar next to the dump and prunes old backups.

    Exit codes:
      0  success
      1  unexpected error / missing prerequisites
      2  SSH or remote dump failure
      3  local verification failure
      4  download (scp) failure

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File deployment\backup_db.ps1

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File deployment\backup_db.ps1 `
        -BackupDir 'D:\Backups\LanguageHelper' -RetentionDays 30
#>
[CmdletBinding()]
param(
    [string]$SshKey       = 'C:\Users\Acidos\.ssh\key',
    [string]$SshHost      = 'acidos@192.168.0.19',
    [string]$Container    = 'lang-helper-db',
    [string]$DbUser       = 'postgres',
    [string]$DbName       = 'language',
    [string]$BackupDir    = 'C:\Users\Acidos\Backups\LanguageHelper',
    [int]   $RetentionDays = 14,
    [int]   $MinKeep      = 3,
    [string]$LogFile      = ''
)

# Native tools write to stderr; keep going and check exit codes explicitly.
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'

# --- Backup directory and log --------------------------------------------
if (-not (Test-Path -LiteralPath $BackupDir)) {
    New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null
}
if (-not (Test-Path -LiteralPath $BackupDir)) {
    Write-Host "ERROR: cannot create backup directory: $BackupDir"
    exit 1
}
if ([string]::IsNullOrWhiteSpace($LogFile)) {
    $LogFile = Join-Path $BackupDir 'backup.log'
}

# Rotate the log once it grows past 5 MB.
if ((Test-Path -LiteralPath $LogFile) -and ((Get-Item -LiteralPath $LogFile).Length -gt 5MB)) {
    Move-Item -LiteralPath $LogFile -Destination "$LogFile.1" -Force
}

function Write-Log {
    param(
        [Parameter(Mandatory = $true)][string]$Message,
        [ValidateSet('INFO', 'WARN', 'ERROR')][string]$Level = 'INFO'
    )
    $line = '{0} [{1}] {2}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Level, $Message
    Write-Host $line
    Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8 -ErrorAction SilentlyContinue
}

# --- Prerequisites -------------------------------------------------------
foreach ($tool in @('ssh', 'scp')) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        Write-Log "Required tool not found in PATH: $tool" 'ERROR'
        exit 1
    }
}
if (-not (Test-Path -LiteralPath $SshKey)) {
    Write-Log "SSH key not found: $SshKey" 'ERROR'
    exit 1
}

$sshOpts = @(
    '-i', $SshKey,
    '-o', 'BatchMode=yes',
    '-o', 'IdentitiesOnly=yes',
    '-o', 'StrictHostKeyChecking=accept-new',
    '-o', 'ConnectTimeout=15',
    '-o', 'ServerAliveInterval=15',
    '-o', 'ServerAliveCountMax=4',
    '-o', 'LogLevel=ERROR'
)

$stamp      = Get-Date -Format 'yyyyMMdd_HHmmss'
$remoteTmp  = "/tmp/lang_helper_backup_$stamp.dump"
$localName  = "language_$stamp.dump"
$localPath  = Join-Path $BackupDir $localName

# Remote script. Single-quoted here-string: no PowerShell expansion.
$remoteScript = @'
set -u
CONTAINER="__CONTAINER__"
DBUSER="__DBUSER__"
DBNAME="__DBNAME__"
TMP="__TMP__"

# Drop stale dumps left behind by interrupted runs.
find /tmp -maxdepth 1 -type f -name 'lang_helper_backup_*.dump' -mtime +1 -delete 2>/dev/null || true

RUNNING=$(docker inspect -f '{{.State.Running}}' "$CONTAINER" 2>/dev/null || echo false)
if [ "$RUNNING" != "true" ]; then
  echo "ERROR: container $CONTAINER is not running" >&2
  exit 3
fi

if ! docker exec "$CONTAINER" pg_dump -U "$DBUSER" -d "$DBNAME" \
        --format=custom --no-owner --no-privileges > "$TMP"; then
  echo "ERROR: pg_dump failed" >&2
  rm -f "$TMP"
  exit 4
fi

if ! docker exec -i "$CONTAINER" pg_restore --list < "$TMP" > /dev/null 2>&1; then
  echo "ERROR: archive validation failed" >&2
  rm -f "$TMP"
  exit 5
fi

SZ=$(stat -c %s "$TMP")
SHA=$(sha256sum "$TMP" | awk '{print $1}')
echo "LH_SIZE=$SZ"
echo "LH_SHA=$SHA"
echo "LH_PATH=$TMP"
'@

$remoteScript = $remoteScript.
    Replace('__CONTAINER__', $Container).
    Replace('__DBUSER__', $DbUser).
    Replace('__DBNAME__', $DbName).
    Replace('__TMP__', $remoteTmp)

# The remote shell needs LF endings; CRLF would break the script.
$remoteScript = $remoteScript -replace "`r`n", "`n" -replace "`r", "`n"
Write-Log "Starting backup of '$DbName' from container '$Container' on $SshHost"

try {
    # --- 1. Dump and validate on the remote host -------------------------
    $remoteOut = & ssh @sshOpts $SshHost $remoteScript 2>&1
    $sshRc = $LASTEXITCODE
    $lines = @($remoteOut | ForEach-Object { "$_" })

    if ($sshRc -ne 0) {
        Write-Log ("Remote dump failed (ssh exit $sshRc): " + ($lines -join ' | ')) 'ERROR'
        exit 2
    }

    $sizeLine = $lines | Where-Object { $_ -like 'LH_SIZE=*' } | Select-Object -Last 1
    $shaLine  = $lines | Where-Object { $_ -like 'LH_SHA=*' }  | Select-Object -Last 1
    $pathLine = $lines | Where-Object { $_ -like 'LH_PATH=*' } | Select-Object -Last 1

    if (-not $sizeLine -or -not $shaLine -or -not $pathLine) {
        Write-Log ("Unexpected remote output: " + ($lines -join ' | ')) 'ERROR'
        exit 2
    }

    $remoteSize = [int64]($sizeLine -replace '^LH_SIZE=', '')
    $remoteSha  = ($shaLine -replace '^LH_SHA=', '').ToLowerInvariant()
    $remotePath = $pathLine -replace '^LH_PATH=', ''

    if ($remoteSize -le 0) {
        Write-Log "Remote dump is empty" 'ERROR'
        exit 2
    }

    Write-Log "Remote dump ready: $remoteSize bytes, sha256 $remoteSha"

    # --- 2. Download -----------------------------------------------------
    if (Test-Path -LiteralPath $localPath) {
        Remove-Item -LiteralPath $localPath -Force
    }
    $scpOut = & scp @sshOpts "${SshHost}:$remotePath" $localPath 2>&1
    $scpRc = $LASTEXITCODE
    if ($scpRc -ne 0 -or -not (Test-Path -LiteralPath $localPath)) {
        Write-Log ("Download failed (scp exit $scpRc): " + (@($scpOut | ForEach-Object { "$_" }) -join ' | ')) 'ERROR'
        exit 4
    }

    # --- 3. Verify -------------------------------------------------------
    $localSize = (Get-Item -LiteralPath $localPath).Length
    $localSha  = (Get-FileHash -LiteralPath $localPath -Algorithm SHA256).Hash.ToLowerInvariant()

    if ($localSize -ne $remoteSize -or $localSha -ne $remoteSha) {
        Write-Log "Verification failed: local $localSize/$localSha vs remote $remoteSize/$remoteSha" 'ERROR'
        Remove-Item -LiteralPath $localPath -Force -ErrorAction SilentlyContinue
        exit 3
    }

    # --- 4. Sidecar checksum ---------------------------------------------
    "$localSha  $localName" | Set-Content -LiteralPath "$localPath.sha256" -Encoding ASCII
    Write-Log "Backup saved: $localPath ($localSize bytes)"

    # --- 5. Remove the remote temp file ----------------------------------
    & ssh @sshOpts $SshHost "rm -f '$remotePath'" 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Log "Could not remove remote temp file: $remotePath" 'WARN'
    }

    # --- 6. Retention ----------------------------------------------------
    $dumps = @(Get-ChildItem -LiteralPath $BackupDir -Filter '*.dump' -File |
        Sort-Object LastWriteTime -Descending)
    $cutoff = (Get-Date).AddDays(-$RetentionDays)
    $index = 0
    foreach ($dump in $dumps) {
        $index++
        if ($index -le $MinKeep) { continue }
        if ($dump.LastWriteTime -lt $cutoff) {
            Remove-Item -LiteralPath $dump.FullName -Force -ErrorAction SilentlyContinue
            Remove-Item -LiteralPath "$($dump.FullName).sha256" -Force -ErrorAction SilentlyContinue
            Write-Log "Pruned old backup: $($dump.Name)"
        }
    }

    Write-Log "Backup completed successfully"
    exit 0
}
catch {
    Write-Log "Unexpected error: $($_.Exception.Message)" 'ERROR'
    exit 1
}
