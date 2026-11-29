# Lanza la cola de corridas (cola.txt) separada de quien la lanza: sobrevive al cierre de la app de Claude o de la consola.
#
#   powershell -ExecutionPolicy Bypass -File scripts/corrida/lanzar.ps1 [-Cola otra_cola.txt]
#
# Qué hace:
#   1. Si ya hay una cadena o una corrida viva, no lanza nada. Si no, borra el archivo de parada (predicciones\.parar).
#   2. Crea la cadena con Win32_Process Create, oculta. Sus procesos no quedan como hijos de esta consola.
#   3. La cadena recorre la cola en orden: salta lo terminado, levanta el modelo y la instantánea que pida cada línea
#      y apaga lo que no pida. Lo que quede pendiente se reintenta hasta 3 veces, con el servidor del LLM recién
#      levantado; si sigue pendiente, lo anota y pasa a la siguiente línea.
#   4. Si aparece el archivo de parada (parar.ps1), termina después de la evaluación en curso. Al terminar, por lo
#      que sea, apaga el LLM y la instantánea.
# Logs en predicciones\logs_corrida\ (no se versiona): cadena.log, uno por tarea, llm.log e instantanea.log.
param(
    [string]$Cola = '',
    [switch]$Cadena    # uso interno: esta es la cadena, ya separada de quien la lanzó
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'comun.ps1')
if (-not $Cola) { $Cola = $ColaPorDefecto }
$Cola = (Resolve-Path -LiteralPath $Cola).Path
$Intentos = 3
$TopeCargaLlm = 600     # segundos para que el modelo termine de cargar
$TopeInstantanea = 60


function LlmSirve([string]$Modelo) {
    # /health responde 200 solo con el modelo cargado; /v1/models responde también mientras carga
    try {
        if ((Invoke-RestMethod -Uri "$UrlLlm/health" -TimeoutSec 5).status -ne 'ok') { return $false }
        return (@((Invoke-RestMethod -Uri "$UrlLlm/v1/models" -TimeoutSec 5).data | ForEach-Object { $_.id }) -contains $Modelo)
    }
    catch { return $false }
}


function InstantaneaSirve {
    try { $null = Invoke-RestMethod -Uri $UrlInstantanea -TimeoutSec 5; return $true } catch { return $false }
}


function AsegurarLlm([string]$Modelo) {
    if ($Modelo -eq 'ninguno') { Matar 'servidor_llm', 'llama-server'; return $true }
    if (LlmSirve $Modelo) { return $true }
    Matar 'servidor_llm', 'llama-server'
    Anotar "Levantando el LLM: $Modelo"
    $null = Arrancar "-m vigilancia.servidor_llm --modelo $Modelo" 'llm'
    $limite = (Get-Date).AddSeconds($TopeCargaLlm)
    while ((Get-Date) -lt $limite) {
        if (Test-Path -LiteralPath $Parada) { return $false }
        if (LlmSirve $Modelo) { Anotar "LLM listo: $Modelo"; return $true }
        Start-Sleep -Seconds 3
        if (-not @(Procesos | Where-Object { $_.Rol -in 'servidor_llm', 'llama-server' }).Count) {
            Anotar 'El LLM se cayó al cargar (ver llm.log)'
            return $false
        }
    }
    Anotar "El LLM no respondió en $TopeCargaLlm s (ver llm.log)"
    return $false
}


function AsegurarInstantanea([bool]$HaceFalta) {
    if (-not $HaceFalta) { Matar 'instantanea'; return $true }
    if (InstantaneaSirve) { return $true }
    Matar 'instantanea'
    Anotar 'Levantando la instantánea en 127.0.0.1:8090'
    $null = Arrancar '-m http.server 8090 --directory data/instantanea --bind 127.0.0.1' 'instantanea'
    $limite = (Get-Date).AddSeconds($TopeInstantanea)
    while ((Get-Date) -lt $limite) {
        if (InstantaneaSirve) { return $true }
        Start-Sleep -Seconds 1
    }
    Anotar 'La instantánea no respondió (ver instantanea.log)'
    return $false
}


function CorrerTarea($t) {
    # Devuelve 'hecho', 'sin_terminar' o 'parada'.
    $c = Contar $t
    if ($c.Pendientes -eq 0) { Anotar "[hecho] $($t.Nombre): $($c.Hechas) evaluaciones"; return 'hecho' }
    if ($c.Pendientes -lt 0) { Anotar "[$($t.Nombre)] no se pudo contar lo pendiente: $($c.Error)" }
    foreach ($intento in 1..$Intentos) {
        if (Test-Path -LiteralPath $Parada) { return 'parada' }
        $otros = @(Procesos | Where-Object { $_.Rol -eq 'trabajo' })
        if ($otros.Count) { throw "Ya corre otro trabajo (PID $($otros[0].Id)); no se lanza este para no duplicar: $(Corto $otros[0].Comando)" }
        Anotar "[$($t.Nombre)] intento $intento de $Intentos, pendientes: $($c.Pendientes). $($t.Comando)"
        if (-not (AsegurarLlm $t.Modelo) -or -not (AsegurarInstantanea $t.Instantanea)) {
            if (Test-Path -LiteralPath $Parada) { return 'parada' }
            Matar 'servidor_llm', 'llama-server'
            continue
        }
        $p = Arrancar $t.Argumentos $t.Nombre
        $p.WaitForExit()
        $rc = $p.ExitCode
        $c = Contar $t
        Anotar "[$($t.Nombre)] terminó con código $rc, pendientes: $($c.Pendientes)"
        if ($rc -eq $SalidaParada -or (Test-Path -LiteralPath $Parada)) { return 'parada' }
        if ($c.Pendientes -eq 0) { return 'hecho' }
        Matar 'servidor_llm', 'llama-server'   # algo falló: el siguiente intento empieza con el servidor recién levantado
    }
    Anotar "[$($t.Nombre)] SIN TERMINAR tras $Intentos intentos, pendientes: $($c.Pendientes) (ver su log)"
    return 'sin_terminar'
}


# ---------- Primera parte: lanzar la cadena, separada de esta consola ----------
if (-not $Cadena) {
    if (-not (Test-Path -LiteralPath $Python)) { throw "No está el entorno NLP: $Python" }
    $tareas = @(LeerCola $Cola)     # si la cola está mal formada, que falle aquí, a la vista
    $vivos = @(Procesos | Where-Object { $_.Rol -in 'cadena', 'trabajo' })
    if ($vivos.Count) {
        'Ya hay algo corriendo; no se lanza otra cadena:'
        $vivos | ForEach-Object { '  {0,-8} PID {1,-7} {2}' -f $_.Rol, $_.Id, (Corto $_.Comando) }
        'Espere a que termine o use parar.ps1.'
        exit 1
    }
    Remove-Item -LiteralPath $Parada -Force -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Force -Path $Logs | Out-Null
    $ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $linea = "`"$ps`" -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$PSCommandPath`" -Cadena -Cola `"$Cola`""
    $inicio = New-CimInstance -ClassName Win32_ProcessStartup -ClientOnly -Property @{ ShowWindow = [uint16]0 }
    $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
        CommandLine = $linea; CurrentDirectory = $Raiz; ProcessStartupInformation = $inicio }
    if ($r.ReturnValue -ne 0) { throw "Win32_Process Create devolvió $($r.ReturnValue)" }
    Start-Sleep -Seconds 2
    if (-not (Get-Process -Id $r.ProcessId -ErrorAction SilentlyContinue)) {
        throw "La cadena (PID $($r.ProcessId)) no sigue viva: ver $LogCadena"
    }
    "Cadena lanzada: PID $($r.ProcessId), $($tareas.Count) líneas activas en $Cola"
    "Log: $LogCadena"
    'Ver avance:  powershell -ExecutionPolicy Bypass -File scripts/corrida/estado.ps1'
    'Parar:       powershell -ExecutionPolicy Bypass -File scripts/corrida/parar.ps1'
    exit 0
}

# ---------- Segunda parte: la cadena ----------
PrepararEntorno
# Nunca dos cadenas a la vez, ni lanzándolas casi al mismo tiempo. Si la cadena anterior murió de golpe, Windows suelta
# su mutex y WaitOne avisa con una excepción (AbandonedMutexException), pero igual queda en manos de esta.
$mutex = New-Object System.Threading.Mutex($false, 'Global\AgenteVigilanciaCadena')
try { $tengo = $mutex.WaitOne(0) } catch { $tengo = $true }
if (-not $tengo) {
    Anotar "Ya hay otra cadena viva (PID de esta: $PID); esta no hace nada."
    exit 1
}
$sinTerminar = @()
$fin = 'fin de la cola'
try {
    Anotar "Cadena iniciada (PID $PID), cola: $Cola"
    foreach ($t in @(LeerCola $Cola)) {
        $resultado = CorrerTarea $t
        if ($resultado -eq 'parada') { $fin = 'parada pedida'; break }
        if ($resultado -ne 'hecho') { $sinTerminar += $t.Nombre }
    }
}
catch {
    $fin = "error: $($_.Exception.Message)"
}
finally {
    Matar 'servidor_llm', 'llama-server', 'instantanea'
    Anotar ("Cadena terminada ($fin). Sin terminar: " + $(if ($sinTerminar.Count) { $sinTerminar -join ', ' } else { 'ninguna' }))
    $mutex.ReleaseMutex()
}
