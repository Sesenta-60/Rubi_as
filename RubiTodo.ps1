param()

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$mobileRoot = Join-Path $root 'app_movil'
$launcher = Join-Path $root 'Rubi.bat'
$modelFile = Join-Path $root 'Modelfile.hermes'
$env:RUBI_DATA_DIR = Join-Path $root 'estado'
$mobileToken = $env:RUBI_MOBILE_TOKEN
Remove-Item Env:RUBI_MOBILE_TOKEN -ErrorAction SilentlyContinue

function Write-Status([string]$message) {
    Write-Host "[Rubi] $message"
}

function Test-Ollama {
    try {
        $null = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 2
        return $true
    } catch {
        return $false
    }
}

function Start-RubiConsole([string]$title, [string]$command, [string]$workingDirectory) {
    $cmdLine = 'title {0} & {1}' -f $title, $command
    Start-Process -FilePath $env:ComSpec `
        -ArgumentList @('/k', $cmdLine) `
        -WorkingDirectory $workingDirectory
}

function Stop-ExistingRubiApi([string]$listenerAddress, [int]$port) {
    $addresses = @($listenerAddress, '0.0.0.0', '::')
    $listeners = @(
        Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue |
            Where-Object { $addresses -contains $_.LocalAddress }
    )
    $entryPoint = [IO.Path]::GetFullPath((Join-Path $root 'rubi.py'))
    foreach ($listenerPid in ($listeners.OwningProcess | Sort-Object -Unique)) {
        $process = Get-CimInstance Win32_Process `
            -Filter ('ProcessId = ' + $listenerPid) `
            -ErrorAction SilentlyContinue
        $commandLine = if ($process) { [string]$process.CommandLine } else { '' }
        $sameRubiApi = (
            $commandLine.IndexOf($entryPoint, [StringComparison]::OrdinalIgnoreCase) -ge 0 -and
            $commandLine -match '(?i)(?:^|\s)--movil(?:\s|$)'
        )
        if (-not $sameRubiApi) {
            throw "El puerto $port ya está ocupado en $listenerAddress por otro proceso (PID $listenerPid); no lo detuve."
        }
        Write-Status "Reiniciando la API móvil anterior (PID $listenerPid) para cargar el código actualizado..."
        Stop-Process -Id ([int]$listenerPid) -Force -ErrorAction Stop
    }

    for ($attempt = 0; $attempt -lt 10; $attempt++) {
        $remaining = @(
            Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue |
                Where-Object { $addresses -contains $_.LocalAddress }
        )
        if ($remaining.Count -eq 0) {
            return
        }
        Start-Sleep -Seconds 1
    }
    throw "La API anterior sigue escuchando en el puerto $port; no inicié otra instancia."
}

function Find-Tailscale {
    $command = Get-Command 'tailscale.exe' -ErrorAction SilentlyContinue
    if ($command) {
        return $command.Source
    }
    $paths = @(
        'C:\Program Files\Tailscale\tailscale.exe',
        'C:\Program Files (x86)\Tailscale\tailscale.exe',
        (Join-Path $env:LOCALAPPDATA 'Programs\Tailscale\tailscale.exe')
    )
    foreach ($path in $paths) {
        if (Test-Path -LiteralPath $path) {
            return $path
        }
    }
    return $null
}

if (-not (Test-Path -LiteralPath $launcher)) {
    throw "No encuentro Rubi.bat en $root"
}

Write-Status 'Comprobando Ollama...'
$ollama = Get-Command 'ollama.exe' -ErrorAction SilentlyContinue
if (-not (Test-Ollama) -and $ollama) {
    Start-Process -FilePath $ollama.Source -ArgumentList 'serve' -WindowStyle Minimized
    for ($attempt = 0; $attempt -lt 20 -and -not (Test-Ollama); $attempt++) {
        Start-Sleep -Seconds 1
    }
}

if (Test-Ollama) {
    $ollamaTags = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 5
    $modelExists = @($ollamaTags.models | Where-Object { $_.name -match '^rubi_agente(?::|$)' }).Count -gt 0
    if (-not $modelExists -and $ollama) {
        Write-Status 'Creando el modelo rubi_agente por primera vez...'
        & $ollama.Source create rubi_agente -f $modelFile
        if ($LASTEXITCODE -ne 0) {
            Write-Status 'No se pudo crear el modelo; el chat mostrara el error en su ventana.'
        }
    }
} else {
    Write-Status 'Ollama no esta disponible; revisa su instalacion o inicia Ollama manualmente.'
}

$mobileHost = $env:RUBI_MOBILE_HOST
if ([string]::IsNullOrWhiteSpace($mobileHost)) {
    $tailscale = Find-Tailscale
    if ($tailscale) {
        $tailscaleAddress = @(& $tailscale ip -4 2>$null | Where-Object { $_ -match '^\d{1,3}(\.\d{1,3}){3}$' } | Select-Object -First 1)
        if ($tailscaleAddress.Count -gt 0) {
            $mobileHost = $tailscaleAddress[0].Trim()
        }
    }
}

$certificate = $env:RUBI_MOBILE_TLS_CERT
$privateKey = $env:RUBI_MOBILE_TLS_KEY
$certificateDirectory = Join-Path $env:LOCALAPPDATA 'Rubi\certificados'
if ([string]::IsNullOrWhiteSpace($certificate) -and [string]::IsNullOrWhiteSpace($privateKey)) {
    $certificatePairs = @(
        Get-ChildItem -LiteralPath $certificateDirectory -Filter '*.crt' -File -ErrorAction SilentlyContinue |
            Where-Object { Test-Path -LiteralPath ([IO.Path]::ChangeExtension($_.FullName, '.key')) }
    )
    if ($certificatePairs.Count -eq 1) {
        $certificate = $certificatePairs[0].FullName
        $privateKey = [IO.Path]::ChangeExtension($certificate, '.key')
    } elseif ($certificatePairs.Count -gt 1) {
        Write-Status "Hay varios certificados en $certificateDirectory; configura RUBI_MOBILE_TLS_CERT y RUBI_MOBILE_TLS_KEY."
    }
}
if ([string]::IsNullOrWhiteSpace($certificate) -and -not [string]::IsNullOrWhiteSpace($privateKey)) {
    $certificate = [IO.Path]::ChangeExtension($privateKey, '.crt')
}
if ([string]::IsNullOrWhiteSpace($privateKey) -and -not [string]::IsNullOrWhiteSpace($certificate)) {
    $privateKey = [IO.Path]::ChangeExtension($certificate, '.key')
}

$apiReady = (
    -not [string]::IsNullOrWhiteSpace($mobileHost) -and
    -not [string]::IsNullOrWhiteSpace($certificate) -and
    -not [string]::IsNullOrWhiteSpace($privateKey) -and
    (Test-Path -LiteralPath $certificate) -and
    (Test-Path -LiteralPath $privateKey)
)

Start-RubiConsole 'Rubi chat' ('call "{0}"' -f $launcher) $root
Start-RubiConsole 'Rubi servicio local' ('call "{0}" --servicio' -f $launcher) $root

$expoCommand = 'npm.cmd start -- --lan'
if ($env:RUBI_EXPO_MODE -eq 'dev-client') {
    $expoCommand = 'npm.cmd start -- --dev-client --lan'
}
if (Test-Path -LiteralPath $mobileRoot) {
    Start-RubiConsole 'Rubi app movil' $expoCommand $mobileRoot
} else {
    Write-Status 'No encuentro app_movil; no inicie Expo.'
}

if ($apiReady) {
    $env:RUBI_MOBILE_HOST = $mobileHost
    $env:RUBI_MOBILE_TLS_CERT = (Resolve-Path -LiteralPath $certificate).Path
    $env:RUBI_MOBILE_TLS_KEY = (Resolve-Path -LiteralPath $privateKey).Path
    if ([string]::IsNullOrWhiteSpace($env:RUBI_MOBILE_PORT)) {
        $env:RUBI_MOBILE_PORT = '8765'
    }

    $tokenCreated = $false
    if ([string]::IsNullOrWhiteSpace($mobileToken)) {
        $tokenDirectory = Join-Path $env:LOCALAPPDATA 'Rubi'
        $tokenFile = Join-Path $tokenDirectory 'mobile-token.dpapi'
        New-Item -ItemType Directory -Path $tokenDirectory -Force | Out-Null
        if (Test-Path -LiteralPath $tokenFile) {
            try {
                $encryptedToken = (Get-Content -LiteralPath $tokenFile -Raw).Trim()
                $secureToken = ConvertTo-SecureString $encryptedToken
                $tokenPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureToken)
                try {
                    $mobileToken = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($tokenPointer)
                } finally {
                    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($tokenPointer)
                }
            } catch {
                throw "No pude descifrar $tokenFile con esta cuenta de Windows. No borre ese archivo; revise que inicio Rubi con el mismo usuario."
            }
        } else {
            $randomBytes = New-Object byte[] 32
            $generator = [Security.Cryptography.RandomNumberGenerator]::Create()
            try {
                $generator.GetBytes($randomBytes)
            } finally {
                $generator.Dispose()
            }
            $mobileToken = [Convert]::ToBase64String($randomBytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')
            $secureToken = ConvertTo-SecureString $mobileToken -AsPlainText -Force
            ConvertFrom-SecureString $secureToken | Set-Content -LiteralPath $tokenFile -Encoding ASCII
            $tokenCreated = $true
        }
    }

    if ($mobileToken.Length -lt 32) {
        Write-Status 'El token movil debe tener al menos 32 caracteres; no se iniciara la API.'
        $apiReady = $false
    }
    if ($apiReady) {
        $env:RUBI_MOBILE_TOKEN = $mobileToken
        $serverName = [IO.Path]::GetFileNameWithoutExtension($env:RUBI_MOBILE_TLS_CERT)
        Write-Status "API movil: https://${serverName}:$($env:RUBI_MOBILE_PORT)"
        if ($tokenCreated) {
            Write-Host ''
            Write-Host 'Token privado nuevo (copialo ahora y pegalo en Configuracion de la app):'
            Write-Host $env:RUBI_MOBILE_TOKEN -ForegroundColor Yellow
        }
    }
} else {
    Write-Status 'No inicie la API movil: necesito Tailscale activo y un certificado .crt/.key en LocalAppData\Rubi\certificados.'
}

if ($apiReady) {
    try {
        Stop-ExistingRubiApi $mobileHost ([int]$env:RUBI_MOBILE_PORT)
    } catch {
        Write-Status $_.Exception.Message
        $apiReady = $false
    }
}

if ($apiReady) {
    Start-RubiConsole 'Rubi API movil' ('call "{0}" --movil' -f $launcher) $root
}

Write-Host ''
Write-Status 'Se abrieron las ventanas disponibles. Dejalas abiertas mientras uses Rubi.'
Write-Host 'La API del telefono debe mostrar el mismo servidor y token guardados en la app.'
Read-Host 'Pulsa Enter para cerrar esta ventana de inicio'
