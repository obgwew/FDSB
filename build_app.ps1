# build_app.ps1 -- Build the FDSB app for Android (APK / AAB) and Windows (exe).
#
# .\build_app.ps1 -Platforms aab -AndroidAbi all                  # AAB for Google Play (64 + 32 bit), release, LIVE ads
# .\build_app.ps1 -Platforms android -AndroidAbi all              # public APKs for GitHub (64 + 32 bit), NO ads
# .\build_app.ps1 -Platforms android -AndroidAbi 64               # arm64-v8a only, release, NO ads
# .\build_app.ps1 -Platforms android -AndroidAbi 32               # armeabi-v7a only, release, NO ads
# .\build_app.ps1 -Platforms android -MyDevice -AndroidAbi 64     # APK for my own phone, TEST ads
# .\build_app.ps1 -Platforms android -AndroidAbi 64 -DebugBuild   # DEBUG apk (debug key, no keystore password, build number NOT incremented), NO ads
# .\build_app.ps1 -Platforms aab -BuildNumber 12                  # force build number (next = 13)
# .\build_app.ps1 -Platforms aab -SkipFletBuild                   # reuse build\flutter (app code and ads mode unchanged)
# .\build_app.ps1 -Platforms windows                              # NO ads
# .\build_app.ps1 -Platforms aab -BackgroundServiceType specialUse -BackgroundServiceSubtype "Runs user-configured Discord bots locally"
#
# Ads modes:
#   android, windows      NO ads at all (ads package and code are not included)
#   android -MyDevice     Google TEST ads only; output name gets -mytest. Never upload these files.
#   aab                   LIVE ads; needs real ids in ads.local.json (never commit it)
#   aab -DebugBuild       Google TEST ads
#   Build different ads modes separately (for example android,aab together is rejected).
#
# Troubleshooting / bisecting switches:
#   -DebugBuild           flutter build ... --debug (output names get a -debug suffix; no release signing; versionCode not saved)
#   -CleanCache           wipe build\site-packages-cache and build\site-packages (do this once after upgrading this script)
#   -NoCleanupPackages    do not pass --cleanup-packages to flet (test if it causes the crash)
#   -NoCompileApp         do not pass --compile-app / --cleanup-app to flet (flet-android-background's own build uses app = false)
#   -NoLegacyPackaging    do not force useLegacyPackaging (test if it causes the crash)
#   -NoShrink             pass --no-shrink to flutter (release only; test if R8 breaks the background service)
#   -NoSeriousPythonEnv   do not export SERIOUS_PYTHON_APP / SERIOUS_PYTHON_VERSION before flutter build
#   -NoBackground         ignore flet-android-background even if it is in pyproject.toml
#   -UseGlobalWakeLock    force the permanent wake lock in MainActivity even when flet-android-background is used
#   -NoWifiLock           do not inject the Wi-Fi lock into MainActivity (default: injected, keeps Wi-Fi awake while the app process lives)
#
# Build number (versionCode): build_number.txt, incremented ONLY after a successful RELEASE aab build (Google Play).
# APK builds reuse the last saved number and never change the file.
# Licenses: main_app\load\gen_licenses.py runs before every build (not with -SkipFletBuild).
# Signing (release only): key_store / key_alias come from FLET_ANDROID_SIGNING_KEY_STORE / _KEY_ALIAS
# (or from [tool.flet.android.signing] in pyproject.toml if present).
# The keystore password comes from FLET_ANDROID_SIGNING_KEY_STORE_PASSWORD or a hidden prompt.

param(
    [string[]]$Platforms = @('android'),
    [ValidateSet('64', '32', 'all')]
    [string]$AndroidAbi = 'all',
    [string[]]$FletArgs,
    [switch]$DebugBuild,
    [switch]$SkipFletBuild,
    [int]$BuildNumber = 0,
    [switch]$CleanCache,
    [switch]$NoCleanupPackages,
    [switch]$NoCompileApp,
    [switch]$NoLegacyPackaging,
    [switch]$NoShrink,
    [switch]$NoSeriousPythonEnv,
    [switch]$NoBackground,
    [switch]$UseGlobalWakeLock,
    [switch]$NoWifiLock,
    [switch]$MyDevice,
    [ValidateSet('dataSync', 'shortService', 'specialUse')]
    [string]$BackgroundServiceType = 'dataSync',
    [string]$BackgroundServiceSubtype = ''
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $Root

$localJava = Join-Path $env:USERPROFILE 'java\17.0.13+11'
if (Test-Path -LiteralPath $localJava) { $env:JAVA_HOME = $localJava }
$env:PYTHONUTF8 = '1'

$VersionFile = Join-Path $Root 'version.txt'
$Version = if (Test-Path -LiteralPath $VersionFile) { ([IO.File]::ReadAllText($VersionFile)).Trim().TrimStart('v','V') } else { '2.5.1' }

function Sync-AppVersionMetadata {
    param([string]$Ver)
    $pyproject = Join-Path $Root 'pyproject.toml'
    if (Test-Path -LiteralPath $pyproject) {
        $pt = [IO.File]::ReadAllText($pyproject)
        $pt2 = [regex]::Replace($pt, '(?m)^version\s*=\s*"[^"]+"', "version = `"$Ver`"", 1)
        if ($pt2 -ne $pt) { [IO.File]::WriteAllText($pyproject, $pt2); Write-Host "  -> synced pyproject.toml version = $Ver" -ForegroundColor Green }
    }
    $readme = Join-Path $Root 'README.md'
    if (Test-Path -LiteralPath $readme) {
        $rd = [IO.File]::ReadAllText($readme)
        $rd2 = [regex]::Replace($rd, 'Version-\d+\.\d+\.\d+(?:[-A-Za-z0-9\.]+)?-blue\?style=for-the-badge', "Version-$Ver-blue?style=for-the-badge", 1)
        if ($rd2 -ne $rd) { [IO.File]::WriteAllText($readme, $rd2); Write-Host "  -> synced README version badge = $Ver" -ForegroundColor Green }
    }
}
Sync-AppVersionMetadata -Ver $Version
# Must match the package name registered in Google Play Console exactly (case-sensitive).
$AppId = 'com.freedesingstudiobot.FDSB'
$FlutterDir = Join-Path $Root 'build\flutter'
$ManifestPath = Join-Path $FlutterDir 'android\app\src\main\AndroidManifest.xml'
$SitePackagesRoot = Join-Path $Root 'build\site-packages'
$script:AndroidPrepared = $false

$FlutterMode = if ($DebugBuild) { 'debug' } else { 'release' }

# -- Ads mode: live (Play AAB) / test (my phone) / off ------------------------
$modes = @($Platforms | ForEach-Object {
    switch ($_.ToLower()) {
        'aab'     { if ($DebugBuild) { 'test' } else { 'live' } }
        'android' { if ($MyDevice) { 'test' } else { 'off' } }
        default   { 'off' }
    }
} | Select-Object -Unique)
if ($modes.Count -ne 1) { throw "These platforms need different ads modes ($($modes -join ', ')). Build them separately." }
$AdsMode = $modes[0]

$AdsDependency = 'flet-admob @ git+https://github.com/obgwew/flet-admob.git@v0.2.2'
$AdsDir = Join-Path $Root '_ads'
$AdsMetaLine = ''
$AdsCfg = $null
$cfgPath = Join-Path $Root 'ads.local.json'
$localCfg = if (Test-Path -LiteralPath $cfgPath) { [IO.File]::ReadAllText($cfgPath) | ConvertFrom-Json } else { $null }

if ($AdsMode -eq 'test') {
    # Google test ids only; real ids never enter this package
    $AdsCfg = [PSCustomObject]@{
        admob_app_id    = 'ca-app-pub-3940256099942544~3347511713'
        interstitial_id = 'ca-app-pub-3940256099942544/1033173712'
        rewarded_id     = 'ca-app-pub-3940256099942544/5224354917'
        test_device_ids = @($localCfg.test_device_ids)
    }
} elseif ($AdsMode -eq 'live') {
    if (-not $localCfg) { throw 'ads.local.json not found (needed for the live AAB)' }
    $AdsCfg = $localCfg
    foreach ($k in 'admob_app_id', 'interstitial_id', 'rewarded_id') {
        if ($AdsCfg.$k -notmatch '^ca-app-pub-\d{16}[~/]\d{10}$' -or $AdsCfg.$k -match '3940256099942544') {
            throw "ads.local.json: '$k' is missing, malformed or a Google test id"
        }
    }
}
if ($AdsCfg) {
    $AdsMetaLine = "        <meta-data android:name=`"com.google.android.gms.ads.APPLICATION_ID`" android:value=`"$($AdsCfg.admob_app_id)`" />"
}

function Set-AdsDependency {
    param([bool]$On)
    $p = Join-Path $Root 'pyproject.toml'
    $t = [IO.File]::ReadAllText($p)
    $t = [regex]::Replace($t, '(?m)^[ \t]*"flet-admob\b[^\r\n]*\r?\n', '')
    if ($On) {
        $t = [regex]::Replace($t, '(?m)^dependencies[ \t]*=[ \t]*\[[ \t]*\r?\n', "`$0    `"$AdsDependency`",`n")
    }
    [IO.File]::WriteAllText($p, $t)
}

function Assert-NoAds {
    $pub = Join-Path $FlutterDir 'pubspec.yaml'
    if ((Test-Path -LiteralPath $pub) -and ([IO.File]::ReadAllText($pub) -match 'flet_admob|google_mobile_ads')) {
        throw 'Ads package found in pubspec.yaml of a no-ads build'
    }
    if (Test-Path (Join-Path $SitePackagesRoot '*\flet_admob')) { throw 'flet_admob found in site-packages of a no-ads build' }
}

# A mode change must never reuse files from the previous build
$Marker = Join-Path $Root 'build\ads_mode.txt'
$LastMode = if (Test-Path -LiteralPath $Marker) { ([IO.File]::ReadAllText($Marker)).Trim() } else { '' }
if ($LastMode -ne $AdsMode) {
    if ($SkipFletBuild) { throw "Ads mode changed ($LastMode -> $AdsMode); run without -SkipFletBuild" }
    $gw = Join-Path $FlutterDir 'android\gradlew.bat'
    if (Test-Path -LiteralPath $gw) { & $gw -p (Split-Path $gw) --stop }
    foreach ($d in 'flutter', 'flutter-packages', 'site-packages', 'site-packages-cache', 'python-app', '.hash') {
        $p = Join-Path $Root "build\$d"
        if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p -Recurse -Force }
    }
    New-Item -ItemType Directory -Force -Path (Split-Path $Marker) | Out-Null
    [IO.File]::WriteAllText($Marker, $AdsMode)
}
Write-Host "==> Ads mode: $AdsMode" -ForegroundColor Magenta

# Is flet-android-background part of this app?
$PyprojectPath = Join-Path $Root 'pyproject.toml'
$PyprojectText = if (Test-Path -LiteralPath $PyprojectPath) { [IO.File]::ReadAllText($PyprojectPath) } else { '' }
$UseBackground = (-not $NoBackground) -and ($PyprojectText -match 'flet[-_.]android[-_.]background')

if ($UseBackground -and $BackgroundServiceType -eq 'specialUse' -and [string]::IsNullOrWhiteSpace($BackgroundServiceSubtype)) {
    throw 'specialUse requires -BackgroundServiceSubtype (an app-specific explanation that Google Play reviews).'
}

# shortService only needs FOREGROUND_SERVICE; the other two need a type-specific permission.
$FgsPermission = switch ($BackgroundServiceType) {
    'dataSync'   { 'android.permission.FOREGROUND_SERVICE_DATA_SYNC' }
    'specialUse' { 'android.permission.FOREGROUND_SERVICE_SPECIAL_USE' }
    default      { '' }
}

# -- Build number (versionCode): only Google Play AAB builds increment it -----
$IsAab = @($Platforms | Where-Object { $_.ToLower() -eq 'aab' }).Count -gt 0
$BuildNumberFile = Join-Path $Root 'build_number.txt'
if (-not $PSBoundParameters.ContainsKey('BuildNumber')) {
    $last = 0
    if (Test-Path -LiteralPath $BuildNumberFile) {
        [void][int]::TryParse(([IO.File]::ReadAllText($BuildNumberFile)).Trim(), [ref]$last)
    }
    $BuildNumber = if ($IsAab) { $last + 1 } else { [Math]::Max($last, 1) }
}
Write-Host "==> Mode: $FlutterMode | Build number (versionCode): $BuildNumber | Version name: $Version | background lib: $UseBackground ($BackgroundServiceType)" -ForegroundColor Magenta

function Save-BuildNumber {
    if ($DebugBuild) {
        Write-Host '  -> debug build: build number NOT saved (build_number.txt unchanged)' -ForegroundColor Yellow
        return
    }
    [IO.File]::WriteAllText($BuildNumberFile, "$BuildNumber")
    Write-Host "  -> build number $BuildNumber saved to build_number.txt (next build: $($BuildNumber + 1))" -ForegroundColor Green
}

function Invoke-LicenseGenerator {
    if ($SkipFletBuild) {
        Write-Host '  -> -SkipFletBuild: licenses not regenerated (the packaged app is reused)' -ForegroundColor Yellow
        return
    }
    $script = Join-Path $Root 'main_app\load\gen_licenses.py'
    if (-not (Test-Path -LiteralPath $script)) { throw "License generator not found: $script" }

    $genArgs = @($script, '--root', $Root)
    # no-ads builds must not list the libraries imported by ads_src
    if ($AdsMode -eq 'off') { $genArgs += @('--exclude', 'ads_src') }

    Write-Host '==> Generating licenses' -ForegroundColor Cyan
    & python @genArgs
    if ($LASTEXITCODE -ne 0) { throw 'gen_licenses.py failed; build stopped.' }
}

function Get-TextHash {
    param([string]$Text)
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($Text)))).Replace('-', '') }
    finally { $sha.Dispose() }
}

function Get-LocalDependencyFingerprint {
    param([string]$ProjectText)

    $parts = @()
    foreach ($match in [regex]::Matches($ProjectText, 'file:///[^"\s,]+')) {
        $reference = $match.Value
        try { $localPath = ([Uri]::new($reference)).LocalPath } catch {
            $parts += "$reference|invalid-uri"
            continue
        }
        if (-not (Test-Path -LiteralPath $localPath)) {
            $parts += "$reference|missing"
            continue
        }
        if (Test-Path -LiteralPath $localPath -PathType Leaf) {
            $hash = (Get-FileHash -LiteralPath $localPath -Algorithm SHA256).Hash
            $parts += "$reference|$hash"
            continue
        }

        $basePath = (Resolve-Path -LiteralPath $localPath).Path.TrimEnd([char[]]"\/")
        $files = Get-ChildItem -LiteralPath $basePath -Recurse -File -Force -ErrorAction SilentlyContinue |
            Where-Object {
                $_.Extension -ne '.pyc' -and
                $_.FullName -notmatch '[\\/](?:\.git|build|dist|\.venv|__pycache__|\.dart_tool)(?:[\\/]|$)'
            } | Sort-Object FullName
        foreach ($file in $files) {
            $relative = $file.FullName.Substring($basePath.Length).TrimStart([char[]]"\/")
            $hash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash
            $parts += "$reference|$relative|$hash"
        }
    }
    return (Get-TextHash ($parts -join "`n"))
}

# SourceBase: flutter output name without the "-<mode>.apk" suffix. DestBase: our output name without suffix.
$AllAbiTargets = @(
    [PSCustomObject]@{
        Abi            = 'arm64-v8a'
        TargetPlatform = 'android-arm64'
        SourceBase     = 'app-arm64-v8a'
        DestBase       = 'FDSB-arm64'
    },
    [PSCustomObject]@{
        Abi            = 'armeabi-v7a'
        TargetPlatform = 'android-arm'
        SourceBase     = 'app-armeabi-v7a'
        DestBase       = 'FDSB-arm32'
    }
)

$AbiTargets = switch ($AndroidAbi) {
    '64'  { $AllAbiTargets | Where-Object { $_.Abi -eq 'arm64-v8a' } }
    '32'  { $AllAbiTargets | Where-Object { $_.Abi -eq 'armeabi-v7a' } }
    'all' { $AllAbiTargets }
}

if (-not $AbiTargets -or @($AbiTargets).Count -eq 0) {
    throw "No ABI targets resolved for -AndroidAbi '$AndroidAbi'"
}

$FlutterTargetPlatforms = ($AbiTargets | ForEach-Object { $_.TargetPlatform }) -join ','
$ArchListForFlet = $AbiTargets | ForEach-Object { $_.Abi }
$DestDir = Join-Path $Root 'build\apk'

# Extra flags for "flutter build" (release only).
$FlutterExtra = @()
if ($NoShrink -and -not $DebugBuild) { $FlutterExtra += '--no-shrink' }

function Get-FletApkArgs {
    param([string[]]$Archs)
    $cleanup = @()
    if (-not $NoCompileApp) { $cleanup += '--compile-app'; $cleanup += '--cleanup-app' }
    if (-not $NoCleanupPackages) { $cleanup += '--cleanup-packages' }
    return @(
        'build', 'apk',
        '.',
        '--module-name', 'FDSB',
        '--project', 'FDSB',
        '--product', 'FDSB',
        '--artifact', 'FDSB',
        '--org', 'com.fdsb',
        '--description', 'Free Design Studio Bot - Create and run Discord bots locally',
        '--arch'
    ) + $Archs + $cleanup + @(
        '--split-per-abi',
        '--android-adaptive-icon-background', '#1B1F2E',
        '--exclude', 'ads_src', 'ads.local.json', 'app_data', '.git', '.hash', 'build', '__pycache__', '*.spec',
        '--android-permissions', 'android.permission.WAKE_LOCK=True',
        '--android-permissions', 'android.permission.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS=True',
        '--android-permissions', 'android.permission.POST_NOTIFICATIONS=True',
        '--android-permissions', 'android.permission.ACCESS_NETWORK_STATE=True',
        '--android-permissions', 'android.permission.ACCESS_WIFI_STATE=True',
        '--android-permissions', 'android.permission.INTERNET=True',
        '--yes',
        '-o', 'build/apk'
    )
}

if (-not $PSBoundParameters.ContainsKey('FletArgs')) { $FletArgs = Get-FletApkArgs $ArchListForFlet }

function Ensure-BackgroundPackageVersion {
    param([string]$SitePackagesRoot)

    if (-not $UseBackground) { return }

    Write-Host '==> Forcing flet-android-background==0.0.4 into site-packages' -ForegroundColor Cyan

    foreach ($target in $AbiTargets) {
        $abiDir = Join-Path $SitePackagesRoot $target.Abi
        if (-not (Test-Path -LiteralPath $abiDir)) { continue }

        $pkgDir = Join-Path $abiDir 'flet_android_background'
        $distInfo = Get-ChildItem -LiteralPath $abiDir -Directory -Filter 'flet_android_background-*.dist-info' -ErrorAction SilentlyContinue |
                    Select-Object -First 1

        $currentVersion = $null
        if ($distInfo) {
            $meta = Join-Path $distInfo.FullName 'METADATA'
            if (Test-Path $meta) {
                $content = Get-Content $meta -Raw
                if ($content -match '(?m)^Version:\s*([^\s]+)') {
                    $currentVersion = $Matches[1]
                }
            }
        }

        if ($currentVersion -eq '0.0.4') {
            Write-Host "  -> $($target.Abi): already 0.0.4" -ForegroundColor Green
            continue
        }

        Write-Host "  -> $($target.Abi): found $currentVersion → forcing 0.0.4" -ForegroundColor Yellow

        # احذف النسخة القديمة
        if (Test-Path $pkgDir) { Remove-Item -Recurse -Force $pkgDir }
        Get-ChildItem -LiteralPath $abiDir -Directory -Filter 'flet_android_background-*.dist-info' |
            Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

        # ثبّت النسخة الصحيحة مباشرة في مجلد الـ ABI
        $env:PIP_USER = '0'
        try {
            & python -m pip install "flet-android-background==0.0.4" --target $abiDir --no-deps --force-reinstall --no-cache-dir
            if ($LASTEXITCODE -ne 0) {
                Write-Host "  !! Failed to install 0.0.4 into $($target.Abi)" -ForegroundColor Red
            } else {
                Write-Host "  -> $($target.Abi): successfully forced 0.0.4" -ForegroundColor Green
            }
        } finally {
            Remove-Item Env:\PIP_USER -ErrorAction SilentlyContinue
        }
    }
}

function Ensure-CertifiForAllAbis {
    param([string]$SitePackagesRoot)

    $sourceCertifi = $null
    $found = Get-ChildItem -LiteralPath $SitePackagesRoot -Directory -ErrorAction SilentlyContinue |
        ForEach-Object { Join-Path $_.FullName 'certifi' } |
        Where-Object { Test-Path (Join-Path $_ 'cacert.pem') } |
        Select-Object -First 1
    if ($found) {
        $sourceCertifi = $found
    } elseif (Test-Path (Join-Path $SitePackagesRoot 'certifi\cacert.pem')) {
        $sourceCertifi = Join-Path $SitePackagesRoot 'certifi'
    }

    if (-not $sourceCertifi) {
        Write-Host '  -> certifi not found in build cache, installing via pip...' -ForegroundColor Yellow
        $env:PIP_USER = '0'
        try { & python -m pip install --upgrade certifi --target (Join-Path $SitePackagesRoot 'certifi') }
        finally { Remove-Item Env:\PIP_USER -ErrorAction SilentlyContinue }
        if (Test-Path (Join-Path $SitePackagesRoot 'certifi\cacert.pem')) {
            $sourceCertifi = Join-Path $SitePackagesRoot 'certifi'
        }
    }

    foreach ($target in $AbiTargets) {
        $abiCertifiDir = Join-Path $SitePackagesRoot "$($target.Abi)\certifi"
        $abiCacertFile = Join-Path $abiCertifiDir 'cacert.pem'

        if (-not (Test-Path $abiCacertFile) -and $sourceCertifi) {
            Write-Host "  -> Copying certifi CA bundle to $($target.Abi)..." -ForegroundColor Cyan
            New-Item -ItemType Directory -Force -Path $abiCertifiDir | Out-Null
            Copy-Item -Path "$sourceCertifi\*" -Destination $abiCertifiDir -Recurse -Force
        }
    }
}

function Test-SitePackagesHasModule {
    param(
        [string]$SitePackagesRoot,
        [string]$Abi,
        [string]$ModuleName
    )
    $pkgDir  = Join-Path $SitePackagesRoot "$Abi\$ModuleName"
    $pkgFile = Join-Path $SitePackagesRoot "$Abi\$ModuleName.py"

    if (Test-Path -LiteralPath $pkgDir) {
        $hasContent = Get-ChildItem -LiteralPath $pkgDir -Recurse -File -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if ($hasContent) { return $true }
    }
    if (Test-Path -LiteralPath $pkgFile) { return $true }
    return $false
}

function Assert-AbiSitePackagesComplete {
    param(
        [string]$SitePackagesRoot,
        [array]$Targets,
        [string[]]$RequiredModules = @('flet')
    )

    Write-Host '==> Verifying site-packages actually contain required modules for every targeted ABI' -ForegroundColor Cyan

    $missing = @()
    foreach ($target in $Targets) {
        $abiDir = Join-Path $SitePackagesRoot $target.Abi
        if (-not (Test-Path -LiteralPath $abiDir)) {
            $missing += "$($target.Abi): site-packages folder does not exist at all ($abiDir)"
            continue
        }
        foreach ($mod in $RequiredModules) {
            if (-not (Test-SitePackagesHasModule -SitePackagesRoot $SitePackagesRoot -Abi $target.Abi -ModuleName $mod)) {
                $missing += "$($target.Abi): missing module '$mod'"
            }
        }
    }

    if ($missing.Count -gt 0) {
        Write-Host '==> Site-packages verification FAILED:' -ForegroundColor Red
        foreach ($m in $missing) { Write-Host "   - $m" -ForegroundColor Red }
        throw @"
flet build produced INCOMPLETE site-packages for one or more ABIs (listed above).
This is the root cause of runtime errors like "ModuleNotFoundError: No module named 'flet'".
Try: .\build_app.ps1 -CleanCache
"@
    }

    Write-Host "  -> OK: required module(s) [$($RequiredModules -join ', ')] present for: $(($Targets | ForEach-Object { $_.Abi }) -join ', ')" -ForegroundColor Green
}

function Assert-EditorAutocompleteTriggerSupport {
    param([string]$SitePackagesRoot, [array]$Targets)

    foreach ($target in $Targets) {
        $controlFile = Join-Path $SitePackagesRoot "$($target.Abi)\flet_code_editor_dsl\flet_code_editor_dsl.py"
        if (-not (Test-Path -LiteralPath $controlFile -PathType Leaf)) {
            throw "Missing flet_code_editor_dsl Python control for $($target.Abi) at $controlFile. Aborting before the long Android build."
        }
        $source = [IO.File]::ReadAllText($controlFile)
        if ($source -notmatch '(?m)^\s*autocomplete_trigger\s*:\s*str\b') {
            throw "Old flet_code_editor_dsl is staged for $($target.Abi): autocomplete_trigger is absent from $controlFile. The APK would crash at EditorRegex(...). Check the local file:// dependency and clear build\site-packages-cache. Aborting before the long Android build."
        }
        Write-Host "  -> $($target.Abi): flet-code-editor-dsl supports autocomplete_trigger" -ForegroundColor Green
    }
}

# Strict checks (as in the original working script): the Python site-packages archive MUST be inside the package.
function Test-ZipHasEntry {
    param([string]$ZipPath, [string]$EntryName)
    try {
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $zip = [System.IO.Compression.ZipFile]::OpenRead($ZipPath)
        try {
            $entry = $zip.Entries | Where-Object { $_.FullName -eq $EntryName }
            return $null -ne $entry
        } finally { $zip.Dispose() }
    } catch { return $false }
}

# serious_python 5.x ships site-packages as assets/sitepackages.zip; older versions used lib/<abi>/libpythonsitepackages.so.
function Test-PackageHasSitePackages {
    param([string]$Path, [string]$Abi, [string]$Prefix)
    return ((Test-ZipHasEntry $Path "${Prefix}assets/sitepackages.zip") -or
            (Test-ZipHasEntry $Path "${Prefix}lib/$Abi/libpythonsitepackages.so"))
}
function Test-ApkHasSitePackages { param([string]$ApkPath, [string]$Abi) return (Test-PackageHasSitePackages $ApkPath $Abi '') }
function Test-AabHasSitePackages { param([string]$AabPath, [string]$Abi) return (Test-PackageHasSitePackages $AabPath $Abi 'base/') }

function Show-SitePackagesContent {
    # Opens assets/sitepackages.zip inside the package and warns if required modules are missing.
    param([string]$Path, [string]$Prefix)
    try {
        Add-Type -AssemblyName System.IO.Compression
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $zip = [System.IO.Compression.ZipFile]::OpenRead($Path)
        try {
            $entry = $zip.Entries | Where-Object { $_.FullName -eq "${Prefix}assets/sitepackages.zip" } | Select-Object -First 1
            if (-not $entry) { return }
            $ms = New-Object System.IO.MemoryStream
            $s = $entry.Open(); $s.CopyTo($ms); $s.Dispose()
            $ms.Position = 0
            $inner = New-Object System.IO.Compression.ZipArchive($ms)
            $names = @($inner.Entries | ForEach-Object { $_.FullName })
            $inner.Dispose()
            $wanted = @('flet')
            if ($UseBackground) { $wanted += 'flet_android_background' }
            foreach ($m in $wanted) {
                if ($names | Where-Object { $_ -match "^(\./)?$m/" }) {
                    Write-Host "  -> sitepackages.zip contains $m" -ForegroundColor Green
                } else {
                    Write-Host "  !! sitepackages.zip does NOT contain $m (runtime ModuleNotFoundError expected)" -ForegroundColor Red
                }
            }
        } finally { $zip.Dispose() }
    } catch {
        Write-Host "  -> could not inspect sitepackages.zip: $($_.Exception.Message)" -ForegroundColor Yellow
    }
}

function Show-PackageReport {
    # Prints the biggest entries (real size vs. stored size) so you can see WHY a package is big.
    param([string]$Path)
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $sizeMb = [math]::Round((Get-Item -LiteralPath $Path).Length / 1MB, 1)
    Write-Host "==> Size report for $(Split-Path -Leaf $Path): $sizeMb MB on disk" -ForegroundColor Cyan
    $zip = [System.IO.Compression.ZipFile]::OpenRead($Path)
    try {
        $top = $zip.Entries | Sort-Object Length -Descending | Select-Object -First 8
        foreach ($e in $top) {
            Write-Host ("   {0,7:N1} MB (stored {1,7:N1} MB)  {2}" -f ($e.Length / 1MB), ($e.CompressedLength / 1MB), $e.FullName)
        }
        # libflutter.so / libapp.so normally compress ~50%. If they are stored 1:1, legacy packaging did not apply.
        $stored = @($zip.Entries | Where-Object {
            $_.FullName -match '/(libflutter|libapp)\.so$' -and $_.Length -gt 1MB -and $_.CompressedLength -ge ($_.Length * 0.95)
        })
        if ($stored.Count -gt 0) {
            Write-Host '  !! Native libraries are stored UNCOMPRESSED: useLegacyPackaging did not take effect in build.gradle.kts.' -ForegroundColor Yellow
            Write-Host '     Check build\flutter\android\app\build.gradle.kts for the packaging { jniLibs { ... } } block.' -ForegroundColor Yellow
        } else {
            Write-Host '  -> native libraries are compressed inside the package' -ForegroundColor Green
        }
    } finally { $zip.Dispose() }
}

function Invoke-FletBuild {
    param([string[]]$FletCmdArgs)
    Write-Host "==> flet $($FletCmdArgs -join ' ')" -ForegroundColor Cyan
    & flet @FletCmdArgs
    if ($LASTEXITCODE -ne 0) {
        if (-not (Test-Path -LiteralPath (Join-Path $FlutterDir 'android\app\build.gradle.kts'))) {
            throw 'flet build apk failed: Flutter project was not generated'
        }
        Write-Host '  -> flet build returned a non-zero exit code; Flutter project exists, but verifying explicitly next...' -ForegroundColor Yellow
    }
}

function Restore-DartFiles {
    Write-Host '==> Cleaning and restoring Dart files to original state' -ForegroundColor Cyan
    $pkgDir = Join-Path $Root 'build\flutter-packages\flet_android_notifications'
    if (Test-Path -LiteralPath $pkgDir) {
        $dartFiles = Get-ChildItem -Path $pkgDir -Filter '*.dart' -Recurse
        foreach ($file in $dartFiles) {
            $content = [IO.File]::ReadAllText($file.FullName)
            if ($content -match 'usesChronometer' -or $content -match 'showWhen') {
                $content = $content -replace ',\s*usesChronometer:\s*true', ''
                $content = $content -replace 'usesChronometer:\s*true\s*,?', ''
                $content = $content -replace ',\s*showWhen:\s*true', ''
                $content = $content -replace 'showWhen:\s*true\s*,?', ''
                [IO.File]::WriteAllText($file.FullName, $content, [Text.Encoding]::UTF8)
                Write-Host "  -> restored Dart syntax in: $($file.Name)" -ForegroundColor Green
            }
        }
    }
}

function Write-ManifestAndBackground {
    Write-Host '==> Writing Android 15 AndroidManifest.xml' -ForegroundColor Cyan

    # Permission that matches the flet-android-background service type (empty for shortService).
    $fgsPermLine = if ($FgsPermission) { "    <uses-permission android:name=`"$FgsPermission`" />" } else { '' }

    $cleanManifestXml = @"
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <uses-permission android:name="android.permission.INTERNET" />
    <uses-permission android:name="android.permission.POST_NOTIFICATIONS" />
    <uses-permission android:name="android.permission.FOREGROUND_SERVICE" />
$fgsPermLine
    <uses-permission android:name="android.permission.WAKE_LOCK" />
    <uses-permission android:name="android.permission.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS" />
    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />
    <uses-permission android:name="android.permission.ACCESS_WIFI_STATE" />

    <uses-feature android:name="android.software.leanback" android:required="false" />
    <uses-feature android:name="android.hardware.touchscreen" android:required="false" />

    <application
        android:label="FDSB"
        android:name="`${applicationName}"
        android:allowBackup="false"
        android:fullBackupContent="false"
        android:enableOnBackInvokedCallback="true"
        android:icon="@mipmap/ic_launcher">
        <activity
            android:name=".MainActivity"
            android:exported="true"
            android:launchMode="singleTop"
            android:taskAffinity=""
            android:theme="@style/LaunchTheme"
            android:configChanges="orientation|keyboardHidden|keyboard|screenSize|smallestScreenSize|locale|layoutDirection|fontScale|screenLayout|density|uiMode"
            android:hardwareAccelerated="true"
            android:windowSoftInputMode="adjustResize">
            <meta-data
                android:name="io.flutter.embedding.android.NormalTheme"
                android:resource="@style/NormalTheme" />
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
                <category android:name="android.intent.category.LEANBACK_LAUNCHER" />
            </intent-filter>
        </activity>
        <provider
            android:name="androidx.core.content.FileProvider"
            android:authorities="`${applicationId}.provider"
            android:exported="false"
            android:grantUriPermissions="true">
            <meta-data
                android:name="android.support.FILE_PROVIDER_PATHS"
                android:resource="@xml/provider_paths" />
        </provider>
$AdsMetaLine
        <meta-data
            android:name="flutterEmbedding"
            android:value="2" />
        <receiver android:exported="false"
            android:name="com.dexterous.flutterlocalnotifications.ScheduledNotificationReceiver" />
        <receiver android:exported="false"
            android:name="com.dexterous.flutterlocalnotifications.ScheduledNotificationBootReceiver">
            <intent-filter>
                <action android:name="android.intent.action.BOOT_COMPLETED" />
                <action android:name="android.intent.action.MY_PACKAGE_REPLACED" />
                <action android:name="android.intent.action.QUICKBOOT_POWERON" />
                <action android:name="com.htc.intent.action.QUICKBOOT_POWERON" />
            </intent-filter>
        </receiver>
        <receiver android:exported="false"
            android:name="com.dexterous.flutterlocalnotifications.ActionBroadcastReceiver" />

        <service
            android:name="com.dexterous.flutterlocalnotifications.ForegroundService"
            android:exported="false"
            android:foregroundServiceType="dataSync">
        </service>
    </application>
    <queries>
        <intent>
            <action android:name="android.intent.action.PROCESS_TEXT" />
            <data android:mimeType="text/plain" />
        </intent>
    </queries>
</manifest>
"@
    [IO.File]::WriteAllText($ManifestPath, $cleanManifestXml, [Text.Encoding]::UTF8)
    $null = [xml](Get-Content -LiteralPath $ManifestPath)
    Write-Host '  -> base AndroidManifest.xml verified: valid XML' -ForegroundColor Green

    # flet-android-background MUST run after the manifest is rewritten (it adds its own <service>),
    # and BEFORE the gradle clean-up below (it may touch build.gradle.kts as well).
    if ($UseBackground) {
        Write-Host "==> Configuring flet-android-background (service type: $BackgroundServiceType)" -ForegroundColor Cyan

        & python -c "import flet_android_background" 2>$null
        if ($LASTEXITCODE -ne 0) {
            throw "The Python that runs this script cannot import flet_android_background. Install the wheel from the GitHub release (pip install <wheel>) in THIS python, or run with -NoBackground."
        }

        $env:FDSB_FLUTTER_DIR = $FlutterDir
        $env:FDSB_BG_TYPE = $BackgroundServiceType
        $env:FDSB_BG_SUBTYPE = $BackgroundServiceSubtype
        & python -c "import os; from flet_android_background.android import configure_android_project as c; c(os.environ['FDSB_FLUTTER_DIR'], service_type=os.environ['FDSB_BG_TYPE'], subtype=os.environ.get('FDSB_BG_SUBTYPE', ''))"
        $bgExit = $LASTEXITCODE
        Remove-Item Env:\FDSB_FLUTTER_DIR, Env:\FDSB_BG_TYPE, Env:\FDSB_BG_SUBTYPE -ErrorAction SilentlyContinue
        if ($bgExit -ne 0) { throw 'configure_android_project failed (see the Python error above).' }

        $manifestXml = [xml](Get-Content -LiteralPath $ManifestPath)
        $androidNs = 'http://schemas.android.com/apk/res/android'
        $bgServices = @($manifestXml.manifest.application.service)
        foreach ($svc in $bgServices) {
            Write-Host ("  -> service {0} (foregroundServiceType={1})" -f $svc.GetAttribute('name', $androidNs), $svc.GetAttribute('foregroundServiceType', $androidNs)) -ForegroundColor Green
        }
        # The notifications plugin already declares its own service; the library must add ANOTHER one.
        $own = @($bgServices | Where-Object {
            $_.GetAttribute('name', $androidNs) -notlike '*flutterlocalnotifications*' -and
            $_.GetAttribute('foregroundServiceType', $androidNs) -eq $BackgroundServiceType
        })
        if ($own.Count -eq 0) {
            throw "configure_android_project did not add its own service with foregroundServiceType=$BackgroundServiceType to the manifest."
        }

        # Android 14+ crashes the service start (SecurityException) if the type-specific permission is missing.
        if ($FgsPermission) {
            $hasPerm = @($manifestXml.manifest.'uses-permission' | Where-Object { $_.GetAttribute('name', $androidNs) -eq $FgsPermission })
            if ($hasPerm.Count -eq 0) {
                throw "Manifest is missing $FgsPermission required by service type $BackgroundServiceType."
            }
        }
        Write-Host '  -> NOTE: the library owns its own foreground service; avoid starting a second one from flet-android-notifications at runtime.' -ForegroundColor Yellow
    }
}

function Write-GradleAndKotlinPatches {
    Write-Host '==> Patching build.gradle.kts (appId, desugaring, JNI packaging, lint)' -ForegroundColor Cyan
    $GradleFile = Join-Path $FlutterDir 'android\app\build.gradle.kts'
    $gradle = [IO.File]::ReadAllText($GradleFile)

    # Remove the incompatible kotlin { compilerOptions { ... } } block (added by a patch). Done AFTER the
    # background library configuration so that nothing re-adds it later.
    if ($gradle -match '(?s)\bkotlin\s*\{\s*compilerOptions') {
        $gradle = [regex]::Replace($gradle, '(?s)\bkotlin\s*\{\s*compilerOptions\s*\{.*?\}\s*\}', '')
        $gradle = [regex]::Replace($gradle, '(?m)^\s*import\s+org\.jetbrains\.kotlin\.gradle\.dsl\.JvmTarget.*$', '')
        Write-Host '  -> removed incompatible kotlin compilerOptions block' -ForegroundColor Green
    }

    # The generated template assumes "built-in Kotlin", but this project uses AGP 8.x where nothing
    # compiles src/main/kotlin -> MainActivity missing from the dex (ClassNotFoundException at launch).
    # Confirmed on this project: ':app:compileDebugKotlin' did not exist. settings.gradle.kts already declares
    # org.jetbrains.kotlin.android (apply false), so no version is needed here.
    if ($gradle -notmatch 'org\.jetbrains\.kotlin\.android|kotlin-android') {
        $gradle = [regex]::Replace(
            $gradle,
            '(id\("com\.android\.application"\))',
            "`$1`r`n    id(`"org.jetbrains.kotlin.android`")",
            1
        )
        Write-Host '  -> applied org.jetbrains.kotlin.android plugin (Kotlin was not being compiled)' -ForegroundColor Green
    }

    $appIdPattern = 'applicationId\s*=\s*"[^"]*"'
    if ($gradle -notmatch $appIdPattern) {
        throw "applicationId not found in $GradleFile; cannot set package name to $AppId"
    }
    $gradle = [regex]::Replace($gradle, $appIdPattern, "applicationId = `"$AppId`"")
    Write-Host "  -> applicationId set to $AppId" -ForegroundColor Green

    # Compress native libs inside the APK (serious_python needs them extracted anyway).
    # If the template already has a useLegacyPackaging line (even "= false"), force it to true instead of skipping.
    if (-not $NoLegacyPackaging) {
        if ($gradle -match 'useLegacyPackaging\s*=\s*(true|false)') {
            $gradle = [regex]::Replace($gradle, 'useLegacyPackaging\s*=\s*(true|false)', 'useLegacyPackaging = true')
            Write-Host '  -> useLegacyPackaging forced to true (existing line)' -ForegroundColor Green
        } else {
            $block = "android {`r`n    packaging {`r`n        jniLibs {`r`n            useLegacyPackaging = true`r`n        }`r`n    }"
            $rx = New-Object System.Text.RegularExpressions.Regex('(?m)^android\s*\{')
            if (-not $rx.IsMatch($gradle)) { $rx = New-Object System.Text.RegularExpressions.Regex('android\s*\{') }
            if ($rx.IsMatch($gradle)) {
                $gradle = $rx.Replace($gradle, $block, 1)
                Write-Host '  -> enabled JNI legacy packaging (compressed .so files)' -ForegroundColor Green
            } else {
                Write-Host '  !! could not find the android { } block; legacy packaging NOT applied' -ForegroundColor Yellow
            }
        }
    }

    if ($gradle -notmatch 'isCoreLibraryDesugaringEnabled') {
        $gradle = $gradle.Replace(
            '    compileOptions {',
            "    compileOptions {`r`n        isCoreLibraryDesugaringEnabled = true"
        )
        $gradle = $gradle.Replace(
            'dependencies {}',
            "dependencies {`r`n    coreLibraryDesugaring(`"com.android.tools:desugar_jdk_libs:2.1.4`")`r`n}"
        )
    }

    if ($gradle -notmatch 'lintVital') {
        $gradle += @"
`r`ntasks.configureEach {
    if (name.contains("lintVital", ignoreCase = true)) {
        enabled = false
    }
}
"@
        Write-Host '  -> disabled lintVital tasks to prevent Windows file locking' -ForegroundColor Green
    }

    [IO.File]::WriteAllText($GradleFile, $gradle, [Text.Encoding]::UTF8)
}

function Write-MainActivityPatch {
    # Two optional native locks are injected into MainActivity (both are static, so they live as long as the
    # app process lives, i.e. also while the foreground service keeps running after the Activity is gone):
    #   - permanent CPU wake lock: only when flet-android-background is NOT used (or -UseGlobalWakeLock)
    #   - Wi-Fi lock: unless -NoWifiLock (flet-android-background has no Wi-Fi lock API)
    $useWake = (-not $UseBackground) -or $UseGlobalWakeLock
    $useWifi = -not $NoWifiLock
    if (-not $useWake -and -not $useWifi) {
        Write-Host '  -> MainActivity.kt left as generated' -ForegroundColor Green
        return
    }
    $candidates = Get-ChildItem -Path (Join-Path $FlutterDir 'android\app\src\main') -Filter 'MainActivity.kt' -Recurse -ErrorAction SilentlyContinue
    if (-not $candidates) {
        if ($useWifi) { throw 'MainActivity.kt not found; cannot inject the Wi-Fi lock (use -NoWifiLock to skip).' }
        return
    }
    $MainActivityKt = $candidates[0].FullName

    # Keep the package line that was generated; a hard-coded package that differs from the namespace breaks launch.
    $orig = [IO.File]::ReadAllText($MainActivityKt)
    $pkg = if ($orig -match '(?m)^\s*package\s+([\w\.]+)') { $Matches[1] } else { 'com.fdsb.fdsb' }

    $fields = @()
    $calls = @()
    $funcs = @()
    $extra = @()

    if ($useWake) {
        $fields += '        private var wakeLock: PowerManager.WakeLock? = null'
        $calls  += '        acquireWakeLock()'
        $funcs  += @'

    private fun acquireWakeLock() {
        try {
            if (wakeLock == null) {
                val powerManager = applicationContext.getSystemService(Context.POWER_SERVICE) as PowerManager
                wakeLock = powerManager.newWakeLock(
                    PowerManager.PARTIAL_WAKE_LOCK,
                    "FDSB::AppGlobalWakeLock"
                )
            }
            if (wakeLock?.isHeld == false) wakeLock?.acquire()
        } catch (e: Exception) {
            e.printStackTrace()
        }
    }
'@
        $extra  += @'

    override fun onBackPressed() {
        moveTaskToBack(true)
    }
'@
    }

    if ($useWifi) {
        $fields += '        private var wifiLock: WifiManager.WifiLock? = null'
        $calls  += '        acquireWifiLock()'
        $funcs  += @'

    // FULL_HIGH_PERF works in the background up to Android 13; from Android 14 it is deprecated and
    // FULL_LOW_LATENCY (Android 10+) is the supported mode. Needs only the WAKE_LOCK permission.
    private fun acquireWifiLock() {
        try {
            if (wifiLock == null) {
                val wifiManager = applicationContext.getSystemService(Context.WIFI_SERVICE) as WifiManager
                @Suppress("DEPRECATION")
                val mode = if (Build.VERSION.SDK_INT >= 34)
                    WifiManager.WIFI_MODE_FULL_LOW_LATENCY
                else
                    WifiManager.WIFI_MODE_FULL_HIGH_PERF
                wifiLock = wifiManager.createWifiLock(mode, "FDSB::WifiLock").apply {
                    setReferenceCounted(false)
                }
            }
            if (wifiLock?.isHeld == false) wifiLock?.acquire()
        } catch (e: Exception) {
            e.printStackTrace()
        }
    }
'@
    }

    $template = @'
package __PKG__

import android.content.Context
import android.net.wifi.WifiManager
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import io.flutter.embedding.android.FlutterActivity

class MainActivity: FlutterActivity() {
    companion object {
__FIELDS__
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
__CALLS__
    }
__FUNCS____EXTRA__}
'@
    $kt = $template.Replace('__PKG__', $pkg)
    $kt = $kt.Replace('__FIELDS__', ($fields -join "`n"))
    $kt = $kt.Replace('__CALLS__', ($calls -join "`n"))
    $kt = $kt.Replace('__FUNCS__', ($funcs -join "`n"))
    $kt = $kt.Replace('__EXTRA__', (($extra -join "`n") + "`n"))
    [IO.File]::WriteAllText($MainActivityKt, $kt, (New-Object Text.UTF8Encoding($false)))
    Write-Host "  -> patched MainActivity.kt (package $pkg, wakeLock=$useWake, wifiLock=$useWifi) at: $MainActivityKt" -ForegroundColor Green
}

function Write-AndroidPatches {
    Write-Host '==> Patching build\flutter (flet-android-notifications)' -ForegroundColor Cyan
    & flet-android-notifications-patch --project-root $FlutterDir
    if ($LASTEXITCODE -ne 0) { throw 'patch failed' }

    Restore-DartFiles
    Write-ManifestAndBackground
    Write-GradleAndKotlinPatches
    Write-MainActivityPatch

    $MainDart = Join-Path $FlutterDir 'lib\main.dart'
    $mainDartText = [IO.File]::ReadAllText($MainDart)
    $changed = $false
    if ($mainDartText -match 'showAppBootScreen = bool\.tryParse\("False"') {
        $mainDartText = $mainDartText -replace 'showAppBootScreen = bool\.tryParse\("False"', 'showAppBootScreen = bool.tryParse("True"'
        $changed = $true
    }
    if ($mainDartText -match 'showAppStartupScreen = bool\.tryParse\("False"') {
        $mainDartText = $mainDartText -replace 'showAppStartupScreen = bool\.tryParse\("False"', 'showAppStartupScreen = bool.tryParse("True"'
        $changed = $true
    }
    if ($changed) {
        [IO.File]::WriteAllText($MainDart, $mainDartText, [Text.Encoding]::UTF8)
        Write-Host '  -> boot/startup screens enabled'
    }
}

function Read-SharedText {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { return '' }
    try {
        $fs = [IO.File]::Open($Path, 'Open', 'Read', 'ReadWrite')
        try { return (New-Object IO.StreamReader($fs)).ReadToEnd() } finally { $fs.Dispose() }
    } catch { return '' }
}

function Invoke-FletBuildFast {
    # Runs "flet build" but stops it when it reaches the Gradle step (python app, site-packages, icons and
    # splash are ready by then; that Gradle step always fails before the patches are applied).
    param([string[]]$FletCmdArgs)

    $fletCmd = Get-Command flet -ErrorAction SilentlyContinue
    if (-not $fletCmd -or $fletCmd.CommandType -ne 'Application') {
        Invoke-FletBuild $FletCmdArgs
        return
    }

    $logOut = Join-Path $Root 'build\flet-build.out.log'
    $logErr = Join-Path $Root 'build\flet-build.err.log'
    New-Item -ItemType Directory -Force -Path (Split-Path $logOut) | Out-Null
    Remove-Item -LiteralPath $logOut, $logErr -Force -ErrorAction SilentlyContinue

    $argLine = ($FletCmdArgs | ForEach-Object {
        if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ }
    }) -join ' '
    Write-Host "==> flet $argLine" -ForegroundColor Cyan

    try {
        $proc = Start-Process -FilePath $fletCmd.Source -ArgumentList $argLine -NoNewWindow -PassThru `
            -RedirectStandardOutput $logOut -RedirectStandardError $logErr
    } catch {
        Write-Host "  -> could not start flet in monitored mode ($($_.Exception.Message)); running normally" -ForegroundColor Yellow
        Invoke-FletBuild $FletCmdArgs
        return
    }

    $shown = 0
    $stopped = $false
    while ($true) {
        $text = Read-SharedText $logOut
        if ($text.Length -gt $shown) {
            Write-Host $text.Substring($shown) -NoNewline
            $shown = $text.Length
        }
        if ($text -match 'Running Gradle task') {
            Write-Host "`n  -> flet reached the Gradle step: app, packages, icons and splash are ready. Stopping flet here." -ForegroundColor Yellow
            try {
                if (-not $proc.HasExited) {
                    & cmd.exe /c "taskkill /PID $($proc.Id) /T /F >nul 2>&1"
                }
            } catch {}
            $stopped = $true
            break
        }
        if ($proc.HasExited) { break }
        Start-Sleep -Seconds 2
    }

    if (-not $stopped) {
        $proc.WaitForExit()
        $text = Read-SharedText $logOut
        if ($text.Length -gt $shown) { Write-Host $text.Substring($shown) -NoNewline }
        $errText = Read-SharedText $logErr
        if ($errText) { Write-Host $errText }
        if ($proc.ExitCode -ne 0 -and -not (Test-Path -LiteralPath (Join-Path $FlutterDir 'android\app\build.gradle.kts'))) {
            throw 'flet build apk failed: Flutter project was not generated'
        }
    }
    Start-Sleep -Seconds 2
}

function Restore-AbiSitePackages {
    param([array]$Targets)
    $SpCache = Join-Path $Root 'build\site-packages-cache'
    foreach ($t in $Targets) {
        if (Test-SitePackagesHasModule -SitePackagesRoot $SitePackagesRoot -Abi $t.Abi -ModuleName 'flet') { continue }
        if (-not (Test-SitePackagesHasModule -SitePackagesRoot $SpCache -Abi $t.Abi -ModuleName 'flet')) { continue }
        $dst = Join-Path $SitePackagesRoot $t.Abi
        Remove-Item -Recurse -Force -LiteralPath $dst -ErrorAction SilentlyContinue
        New-Item -ItemType Directory -Force -Path $SitePackagesRoot | Out-Null
        Copy-Item -LiteralPath (Join-Path $SpCache $t.Abi) -Destination $dst -Recurse -Force
        Write-Host "  -> restored site-packages for $($t.Abi) from cache" -ForegroundColor Green
    }
}

function Test-FletVersion {
    # flet-android-background 0.0.2 supports Flet 0.82 and newer.
    if (-not $UseBackground) { return }
    try {
        $v = (& flet --version 2>&1 | Out-String)
        if ($v -match '(\d+)\.(\d+)') {
            $maj = [int]$Matches[1]; $min = [int]$Matches[2]
            if ($maj -eq 0 -and $min -lt 82) {
                Write-Host "  !! flet $maj.$min detected, but flet-android-background 0.0.2 needs Flet 0.82+" -ForegroundColor Yellow
            }
        }
    } catch {}
}

function Initialize-AndroidProject {
    if ($script:AndroidPrepared) { return }

    Set-AndroidSigningEnv
    Test-FletVersion

    Write-Host "==> Preparing Android project for ABI selection '$AndroidAbi' -> $(($AbiTargets | ForEach-Object { $_.Abi }) -join ', ')" -ForegroundColor Magenta

    if (-not $SkipFletBuild) {
        if (-not (Test-Path -LiteralPath $FlutterDir)) {
            Remove-Item -Recurse -Force -LiteralPath (Join-Path $Root 'build\.hash') -ErrorAction SilentlyContinue
        }

        $gradlew = Join-Path $FlutterDir 'android\gradlew.bat'
        if (Test-Path -LiteralPath $gradlew) {
            Write-Host '==> Stopping Gradle daemons before flet regenerates the project' -ForegroundColor Cyan
            Push-Location -LiteralPath (Split-Path $gradlew)
            try { & .\gradlew.bat --stop } catch {}
            Pop-Location
        }

        $SpCache = Join-Path $Root 'build\site-packages-cache'
        New-Item -ItemType Directory -Force -Path $SpCache | Out-Null

        # The cache key covers pyproject.toml AND the flags that change site-packages content.
        # (Before, only pyproject.toml was hashed, so adding --cleanup-packages kept reusing the old BIG cache.)
        $pyHash = if (Test-Path -LiteralPath $PyprojectPath) { (Get-FileHash -LiteralPath $PyprojectPath -Algorithm SHA256).Hash } else { 'none' }
        $localDepsHash = Get-LocalDependencyFingerprint -ProjectText $PyprojectText
        $curHash = Get-TextHash "$pyHash|localDeps=$localDepsHash|cleanupPackages=$(-not $NoCleanupPackages)|compileApp=$(-not $NoCompileApp)|background=$UseBackground"
        $hashFile = Join-Path $SpCache '.pyproject.hash'
        $oldHash = if (Test-Path -LiteralPath $hashFile) { ([IO.File]::ReadAllText($hashFile)).Trim() } else { '' }
        if ($CleanCache -or ($oldHash -and $oldHash -ne $curHash)) {
            Write-Host '  -> clearing the site-packages cache (-CleanCache, or pyproject/flags changed)' -ForegroundColor Yellow
            Get-ChildItem -LiteralPath $SpCache -Directory | Remove-Item -Recurse -Force
            Remove-Item -Recurse -Force -LiteralPath $SitePackagesRoot -ErrorAction SilentlyContinue
            Remove-Item -Recurse -Force -LiteralPath (Join-Path $Root 'build\.hash') -ErrorAction SilentlyContinue
        }
        [IO.File]::WriteAllText($hashFile, $curHash)

        foreach ($t in $AbiTargets) {
            if (-not (Test-SitePackagesHasModule -SitePackagesRoot $SpCache -Abi $t.Abi -ModuleName 'flet') -and
                (Test-SitePackagesHasModule -SitePackagesRoot $SitePackagesRoot -Abi $t.Abi -ModuleName 'flet')) {
                Remove-Item -Recurse -Force -LiteralPath (Join-Path $SpCache $t.Abi) -ErrorAction SilentlyContinue
                Copy-Item -LiteralPath (Join-Path $SitePackagesRoot $t.Abi) -Destination (Join-Path $SpCache $t.Abi) -Recurse -Force
                Write-Host "  -> cached existing site-packages for $($t.Abi)" -ForegroundColor Green
            }
        }

        if ($PSBoundParameters.ContainsKey('FletArgs')) {
            Invoke-FletBuild $FletArgs
        } else {
            $missing = @($AbiTargets | Where-Object {
                -not (Test-SitePackagesHasModule -SitePackagesRoot $SpCache -Abi $_.Abi -ModuleName 'flet')
            })
            $toBuild = if ($missing.Count -gt 0) { $missing } else { @($AbiTargets[0]) }
            Write-Host "==> flet will run $(@($toBuild).Count) time(s): $(($toBuild | ForEach-Object { $_.Abi }) -join ', ')" -ForegroundColor Magenta

            foreach ($t in $toBuild) {
                Write-Host "==> flet build for ABI $($t.Abi)" -ForegroundColor Magenta
                if (Test-Path -LiteralPath $gradlew) {
                    Push-Location -LiteralPath (Split-Path $gradlew)
                    try { & .\gradlew.bat --stop } catch {}
                    Pop-Location
                }
                Remove-Item -Recurse -Force -LiteralPath (Join-Path $Root 'build\.hash') -ErrorAction SilentlyContinue
                Invoke-FletBuildFast (Get-FletApkArgs @($t.Abi))

                if (-not (Test-SitePackagesHasModule -SitePackagesRoot $SitePackagesRoot -Abi $t.Abi -ModuleName 'flet')) {
                    throw "flet did not create site-packages for $($t.Abi) even when built alone. See build\flet-build.out.log"
                }
                Remove-Item -Recurse -Force -LiteralPath (Join-Path $SpCache $t.Abi) -ErrorAction SilentlyContinue
                Copy-Item -LiteralPath (Join-Path $SitePackagesRoot $t.Abi) -Destination (Join-Path $SpCache $t.Abi) -Recurse -Force
                Write-Host "  -> cached site-packages for $($t.Abi)" -ForegroundColor Green
            }
        }

        Restore-AbiSitePackages $AbiTargets

        # The Python app archive must really exist (no "confirmed from log" fallback: it hid real failures).
        $appZip = @(
            (Join-Path $FlutterDir 'assets\app.zip'),
            (Join-Path $FlutterDir 'app\app.zip')
        ) | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
        if (-not $appZip) {
            $appZip = (Get-ChildItem -LiteralPath $FlutterDir -Filter 'app.zip' -Recurse -File -ErrorAction SilentlyContinue | Select-Object -First 1).FullName
        }
        if (-not $appZip) {
            throw "Python app package (app.zip) was not found under $FlutterDir. Run the flet build command manually with -v to see the real error."
        }
        Write-Host "  -> Python app package verified at: $appZip" -ForegroundColor Green

        $required = @('flet', 'flet_code_editor_dsl')
        if ($UseBackground) { $required += 'flet_android_background' }
        Assert-AbiSitePackagesComplete -SitePackagesRoot $SitePackagesRoot -Targets $AbiTargets -RequiredModules $required

        # ← هنا الفرض الإجباري للنسخة 0.0.4
        Ensure-BackgroundPackageVersion $SitePackagesRoot

        Ensure-CertifiForAllAbis $SitePackagesRoot
        Write-Host '  -> certifi/cacert.pem verified for all targeted ABIs' -ForegroundColor Green
    } else {
        Restore-AbiSitePackages $AbiTargets
    }

    Assert-EditorAutocompleteTriggerSupport -SitePackagesRoot $SitePackagesRoot -Targets $AbiTargets
    Write-AndroidPatches

    Write-Host '==> Stopping background Gradle daemons to release file locks' -ForegroundColor Cyan
    Push-Location -LiteralPath (Join-Path $FlutterDir 'android')
    try {
        & .\gradlew.bat --stop
    } catch {}
    Pop-Location

    $env:SERIOUS_PYTHON_SITE_PACKAGES = $SitePackagesRoot

    # flet-android-background's own build.py also exports these before "flutter build".
    if (-not $NoSeriousPythonEnv) {
        $pyApp = Join-Path $Root 'build\python-app'
        if (Test-Path -LiteralPath $pyApp) {
            $env:SERIOUS_PYTHON_APP = $pyApp
            Write-Host "  -> SERIOUS_PYTHON_APP = $pyApp" -ForegroundColor Green
        }
        $pyVer = Join-Path $Root 'build\.python-version'
        if (Test-Path -LiteralPath $pyVer) {
            $env:SERIOUS_PYTHON_VERSION = ([IO.File]::ReadAllText($pyVer)).Trim()
            Write-Host "  -> SERIOUS_PYTHON_VERSION = $($env:SERIOUS_PYTHON_VERSION)" -ForegroundColor Green
        }
    }

    $script:AndroidPrepared = $true
}

function Set-AndroidSigningEnv {
    # Debug builds are signed by Flutter with the debug key: no keystore and no password prompt needed.
    if ($DebugBuild -and -not $env:FLET_ANDROID_SIGNING_KEY_STORE_PASSWORD) {
        Write-Host '  -> debug build: skipping release signing setup (debug key will be used)' -ForegroundColor Yellow
        return
    }

    $toml = $PyprojectText

    # read values saved with setx even if this terminal was started before they were saved
    foreach ($name in 'FLET_ANDROID_SIGNING_KEY_STORE', 'FLET_ANDROID_SIGNING_KEY_ALIAS') {
        if (-not (Get-Item -LiteralPath "env:$name" -ErrorAction SilentlyContinue)) {
            $saved = [Environment]::GetEnvironmentVariable($name, 'User')
            if ($saved) { Set-Item -LiteralPath "env:$name" -Value $saved }
        }
    }

    if (-not $env:FLET_ANDROID_SIGNING_KEY_STORE -and $toml -match '(?m)^\s*key_store\s*=\s*"([^"]+)"') {
        $env:FLET_ANDROID_SIGNING_KEY_STORE = $Matches[1]
    }
    if (-not $env:FLET_ANDROID_SIGNING_KEY_ALIAS -and $toml -match '(?m)^\s*key_alias\s*=\s*"([^"]+)"') {
        $env:FLET_ANDROID_SIGNING_KEY_ALIAS = $Matches[1]
    }

    if (-not $env:FLET_ANDROID_SIGNING_KEY_STORE_PASSWORD) {
        $sec = Read-Host 'Keystore password' -AsSecureString
        $env:FLET_ANDROID_SIGNING_KEY_STORE_PASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
    }
    if (-not $env:FLET_ANDROID_SIGNING_KEY_PASSWORD) {
        $env:FLET_ANDROID_SIGNING_KEY_PASSWORD = $env:FLET_ANDROID_SIGNING_KEY_STORE_PASSWORD
    }

    foreach ($name in 'FLET_ANDROID_SIGNING_KEY_STORE', 'FLET_ANDROID_SIGNING_KEY_ALIAS',
                      'FLET_ANDROID_SIGNING_KEY_STORE_PASSWORD', 'FLET_ANDROID_SIGNING_KEY_PASSWORD') {
        if (-not (Get-Item -LiteralPath "env:$name" -ErrorAction SilentlyContinue)) {
            throw "Missing signing setting: $name (set key_store/key_alias in the FLET_ANDROID_SIGNING_* env vars; passwords too, or type them when asked)"
        }
    }

    if (-not [IO.Path]::IsPathRooted($env:FLET_ANDROID_SIGNING_KEY_STORE)) {
        $env:FLET_ANDROID_SIGNING_KEY_STORE = Join-Path $Root $env:FLET_ANDROID_SIGNING_KEY_STORE
    }
    if (-not (Test-Path -LiteralPath $env:FLET_ANDROID_SIGNING_KEY_STORE)) {
        throw "Keystore file not found: $($env:FLET_ANDROID_SIGNING_KEY_STORE)"
    }
    Write-Host "  -> signing with keystore: $($env:FLET_ANDROID_SIGNING_KEY_STORE) (alias: $($env:FLET_ANDROID_SIGNING_KEY_ALIAS))" -ForegroundColor Green
}

function Build-Android {
    Initialize-AndroidProject
    Set-AndroidSigningEnv

    Write-Host "==> flutter build apk --$FlutterMode (reusing patched project, targets: $FlutterTargetPlatforms)" -ForegroundColor Cyan

    Push-Location -LiteralPath $FlutterDir
    try {
        & flutter build apk "--$FlutterMode" --build-name $Version --build-number $BuildNumber --target-platform $FlutterTargetPlatforms --split-per-abi @FlutterExtra
        if ($LASTEXITCODE -ne 0) { throw "flutter build apk --$FlutterMode failed" }
    } finally {
        Pop-Location
    }

    New-Item -ItemType Directory -Force -Path $DestDir | Out-Null

    foreach ($target in $AbiTargets) {
        $sourceApk = Join-Path $FlutterDir "build\app\outputs\flutter-apk\$($target.SourceBase)-$FlutterMode.apk"
        if (-not (Test-Path -LiteralPath $sourceApk)) {
            throw "APK not found for $($target.Abi): $sourceApk"
        }
        $tag = if ($AdsMode -eq 'test') { '-mytest' } else { '' }
        $destName = if ($DebugBuild) { "$($target.DestBase)$tag-debug.apk" } else { "$($target.DestBase)$tag.apk" }
        $destApk = Join-Path $DestDir $destName
        Copy-Item -LiteralPath $sourceApk -Destination $destApk -Force

        if (-not (Test-ApkHasSitePackages $destApk $target.Abi)) {
            Show-PackageReport $destApk
            throw "APK $destName is missing the Python site-packages (assets/sitepackages.zip)! (the app would crash with ModuleNotFoundError)"
        }
        Write-Host "==> Done ($($target.Abi), $FlutterMode): $destApk" -ForegroundColor Green
        Show-PackageReport $destApk
        Show-SitePackagesContent $destApk ''
    }
}

function Build-Aab {
    Initialize-AndroidProject
    Set-AndroidSigningEnv

    Write-Host "==> flutter build appbundle --$FlutterMode (targets: $FlutterTargetPlatforms)" -ForegroundColor Cyan

    Push-Location -LiteralPath $FlutterDir
    try {
        & flutter build appbundle "--$FlutterMode" --build-name $Version --build-number $BuildNumber --target-platform $FlutterTargetPlatforms @FlutterExtra
        if ($LASTEXITCODE -ne 0) { throw "flutter build appbundle --$FlutterMode failed" }
    } finally {
        Pop-Location
    }

    $sourceAab = Join-Path $FlutterDir "build\app\outputs\bundle\$FlutterMode\app-$FlutterMode.aab"
    if (-not (Test-Path -LiteralPath $sourceAab)) {
        throw "AAB not found: $sourceAab"
    }

    $AabDestDir = Join-Path $Root 'build\aab'
    New-Item -ItemType Directory -Force -Path $AabDestDir | Out-Null
    $aabSuffix = if ($DebugBuild) { '-debug' } else { '' }
    $destAab = Join-Path $AabDestDir "FDSB-$Version-b$BuildNumber$aabSuffix.aab"
    Copy-Item -LiteralPath $sourceAab -Destination $destAab -Force

    foreach ($target in $AbiTargets) {
        if (-not (Test-AabHasSitePackages $destAab $target.Abi)) {
            Show-PackageReport $destAab
            throw "AAB is missing base/assets/sitepackages.zip!"
        }
    }

    if ($DebugBuild) {
        Write-Host '  -> debug AAB: signature check skipped (debug key; Google Play will reject it)' -ForegroundColor Yellow
    } else {
        Write-Host '==> Verifying AAB signature (must be a release key, not debug)' -ForegroundColor Cyan
        $keytool = Join-Path $env:JAVA_HOME 'bin\keytool.exe'
        $sigInfo = & $keytool -printcert -jarfile $destAab 2>&1 | Out-String
        if ($LASTEXITCODE -ne 0) {
            throw "AAB is NOT signed. Check the FLET_ANDROID_SIGNING_* env vars.`n$sigInfo"
        }
        if ($sigInfo -match 'Android Debug') {
            throw "AAB is signed with the DEBUG key; Google Play will reject it. Check the signing config.`n$sigInfo"
        }
        $sigInfo -split "`r?`n" | Where-Object { $_ -match 'Owner:|SHA256:' } | ForEach-Object { Write-Host "  -> $_" -ForegroundColor Green }
    }

    Write-Host "==> Done (aab, $FlutterMode): $destAab" -ForegroundColor Green
    Show-PackageReport $destAab
    Show-SitePackagesContent $destAab 'base/'
    Write-Host '  NOTE: the AAB file is bigger than what users download; Google Play splits it per device (ABI/density).' -ForegroundColor Yellow
}

function Build-Windows {
    $ExeOutDir = Join-Path $Root 'build\exe'

    if (-not $SkipFletBuild) {
        $env:PYTHONUTF8 = "1"
        $WinArgs = @(
            'build', 'windows',
            '.',
            '--module-name', 'FDSB',
            '--project', 'FDSB',
            '--product', 'FDSB',
            '--description', 'Free Design Studio Bot - Create and run Discord bots locally',
            '--compile-app', '--cleanup-app', '--cleanup-packages',
            '--exclude', 'ads_src', 'ads.local.json', 'app_data', '.git', '.hash', 'build', '__pycache__', '*.spec',
            '--yes',
            '-o', 'build/exe'
        )
        Write-Host "==> flet $($WinArgs -join ' ')" -ForegroundColor Cyan
        & flet @WinArgs
        if ($LASTEXITCODE -ne 0) { throw 'flet build windows failed' }
    }

    $exePath = Join-Path $ExeOutDir 'FDSB.exe'
    if (-not (Test-Path -LiteralPath $exePath)) {
        throw "Windows build output not found: $exePath"
    }
    Write-Host "==> Done (windows): $exePath" -ForegroundColor Green
}

try {
    Set-AdsDependency ($AdsMode -ne 'off')
    if (Test-Path -LiteralPath $AdsDir) { Remove-Item -LiteralPath $AdsDir -Recurse -Force }
    if ($AdsCfg) {
        New-Item -ItemType Directory -Path $AdsDir | Out-Null
        Copy-Item -LiteralPath (Join-Path $Root 'ads_src\ad_impl.py') -Destination $AdsDir
        $ids = @($AdsCfg.test_device_ids | Where-Object { $_ } | ForEach-Object { "'$_'" }) -join ', '
        [IO.File]::WriteAllText((Join-Path $AdsDir '__init__.py'), '')
        [IO.File]::WriteAllText((Join-Path $AdsDir 'config.py'),
            "INTERSTITIAL_ID = '$($AdsCfg.interstitial_id)'`nREWARDED_ID = '$($AdsCfg.rewarded_id)'`nTEST_DEVICE_IDS = [$ids]`n")
    }

    # after pyproject.toml and _ads are ready, before any build step
    Invoke-LicenseGenerator

    foreach ($platform in $Platforms) {
        switch ($platform.ToLower()) {
            'android' { Build-Android }
            'aab'     { Build-Aab }
            'windows' { Build-Windows }
            default { throw "Unknown platform: $platform (supported: android, aab, windows)" }
        }
        if ($AdsMode -eq 'off') { Assert-NoAds }
    }
} finally {
    if (Test-Path -LiteralPath $AdsDir) { Remove-Item -LiteralPath $AdsDir -Recurse -Force }
    Set-AdsDependency $false
}

if ($IsAab) {
    Save-BuildNumber
}