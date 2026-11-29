# Funciones comunes de lanzar.ps1, parar.ps1 y estado.ps1. Se cargan con:  . (Join-Path $PSScriptRoot 'comun.ps1')
#
# En Windows, matar a un padre no mata a sus hijos (así corrieron dos cadenas a la vez el 26 oct). Por eso todo se
# identifica y se mata por su CommandLine (función Procesos), nunca "matando al padre".

$Raiz = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
# Python del entorno conda NLP (CLAUDE.md, sección 4), sin ruta fija. Se toma, en este orden:
#   1. la variable de entorno VIGILANCIA_PYTHON (ruta completa a python.exe), si está definida;
#   2. el entorno activo: conda ($env:CONDA_PREFIX, salvo base, cuyo pyarrow no lee los parquet) o un venv;
#   3. el respaldo: %USERPROFILE%\anaconda3\envs\NLP\python.exe, donde lo deja Anaconda por defecto (así está en el PC
#      del proyecto).
# La cadena de lanzar.ps1 corre en un proceso aparte (Win32_Process Create) que NO hereda las variables de la consola
# (probado el 25 nov): allí solo valen VIGILANCIA_PYTHON definida como variable de usuario de Windows (setx) y el respaldo.
$Python = if ($env:VIGILANCIA_PYTHON) { $env:VIGILANCIA_PYTHON }
elseif ($env:CONDA_PREFIX -and $env:CONDA_DEFAULT_ENV -ne 'base') { "$env:CONDA_PREFIX\python.exe" }
elseif ($env:VIRTUAL_ENV) { "$env:VIRTUAL_ENV\Scripts\python.exe" }
else { "$env:USERPROFILE\anaconda3\envs\NLP\python.exe" }
$Parada = Join-Path $Raiz 'predicciones\.parar'             # el mismo archivo de vigilancia/prediccion.py (PARADA)
$Logs = Join-Path $Raiz 'predicciones\logs_corrida'         # predicciones/ no se versiona
$LogCadena = Join-Path $Logs 'cadena.log'
$ColaPorDefecto = Join-Path $PSScriptRoot 'cola.txt'
$SalidaParada = 3                                           # prediccion.SALIDA_PARADA: la corrida paró por el archivo
$UrlLlm = 'http://127.0.0.1:8080'                           # config/llm.yaml
$UrlInstantanea = 'http://127.0.0.1:8090/index.html'        # vigilancia/herramientas.py (BASE)
$OrdenMatar = 'cadena', 'trabajo', 'envoltura', 'servidor_llm', 'llama-server', 'instantanea'
[System.Net.WebRequest]::DefaultWebProxy = $null            # 127.0.0.1 nunca pasa por un proxy del sistema


function PrepararEntorno {
    # Lo mismo que "conda activate NLP", con la salida de Python en UTF-8 aunque vaya a un archivo. El modelo de los
    # pasajes de ATT&CK (e5, en CPU) sale de la caché local: sin red, porque el PC puede estar sin conexión.
    $d = Split-Path $Python
    $env:PATH = "$d;$d\Library\mingw-w64\bin;$d\Library\usr\bin;$d\Library\bin;$d\Scripts;$env:PATH"
    $env:PYTHONUTF8 = '1'
    $env:PYTHONIOENCODING = 'utf-8'
    $env:HF_HUB_OFFLINE = '1'
    Set-Location -LiteralPath $Raiz
    New-Item -ItemType Directory -Force -Path $Logs | Out-Null
}


function Anotar([string]$Texto) {
    $linea = '{0:yyyy-MM-dd HH:mm:ss}  {1}' -f (Get-Date), $Texto
    try { Add-Content -LiteralPath $LogCadena -Value $linea -Encoding UTF8 } catch { }   # el log no debe tumbar la cadena
}


function Procesos {
    # Los procesos de la corrida, por su CommandLine. Roles:
    #   cadena        el powershell oculto de lanzar.ps1
    #   trabajo       python de una línea de la cola (agente, react, simulacion o lo que lance una envoltura)
    #   envoltura     el cmd.exe que manda la salida de un python a predicciones\logs_corrida
    #   servidor_llm  python -m vigilancia.servidor_llm
    #   llama-server  el de este proyecto (tools\llama.cpp), nunca com.docker.llama-server.exe (otro nombre de proceso)
    #   instantanea   python -m http.server 8090
    # Los conteos con --pendientes no cuentan: no escriben nada y terminan en segundos.
    $todos = @(Get-CimInstance Win32_Process)
    $envolturas = @{}
    foreach ($p in $todos) {
        if ($p.Name -eq 'cmd.exe' -and ([string]$p.CommandLine) -match 'logs_corrida') {
            $envolturas[[int]$p.ProcessId] = $true
        }
    }
    foreach ($p in $todos) {
        if ([int]$p.ProcessId -eq $PID) { continue }
        $c = [string]$p.CommandLine
        $rol = $null
        if ($p.Name -match '^(powershell|pwsh)\.exe$') {
            if ($c -match 'lanzar\.ps1"?\s+-Cadena') { $rol = 'cadena' }
        }
        elseif ($p.Name -eq 'llama-server.exe') {
            if ("$($p.ExecutablePath) $c" -match 'tools[\\/]llama\.cpp') { $rol = 'llama-server' }
        }
        elseif ($p.Name -eq 'cmd.exe') {
            if ($envolturas.ContainsKey([int]$p.ProcessId)) { $rol = 'envoltura' }
        }
        elseif ($p.Name -eq 'python.exe' -and $c -notmatch '--pendientes') {
            if ($c -match '-m\s+vigilancia\.servidor_llm') { $rol = 'servidor_llm' }
            elseif ($c -match '-m\s+http\.server\s+8090') { $rol = 'instantanea' }
            elseif ($c -match '-m\s+vigilancia\.(agente|react|simulacion)\b') { $rol = 'trabajo' }
            elseif ($envolturas.ContainsKey([int]$p.ParentProcessId)) { $rol = 'trabajo' }
        }
        if ($rol) { [pscustomobject]@{ Rol = $rol; Id = [int]$p.ProcessId; Comando = $c } }
    }
}


function Matar([string[]]$Roles = $OrdenMatar) {
    # Mata por rol y en orden (primero la cadena, para que no vuelva a lanzar nada) y espera a que de verdad no estén.
    foreach ($rol in $Roles) {
        foreach ($p in @(Procesos | Where-Object { $_.Rol -eq $rol })) {
            try { Stop-Process -Id $p.Id -Force -ErrorAction Stop } catch { }
        }
    }
    foreach ($i in 1..20) {
        if (-not @(Procesos | Where-Object { $_.Rol -in $Roles }).Count) { return }
        Start-Sleep -Milliseconds 500
    }
}


function Corto([string]$Texto, [int]$Max = 110) {
    $t = ($Texto -replace '\s+', ' ').Trim()
    if ($t.Length -gt $Max) { return $t.Substring(0, $Max) + '...' }
    return $t
}


function NombreTarea([string]$Comando) {
    # Nombre de la tarea y de su log: módulo, versión y lista de documentos. Si no los hay, el comando sin símbolos.
    $partes = @()
    $m = [regex]::Match($Comando, '-m\s+vigilancia\.(\w+)')
    if ($m.Success) { $partes += $m.Groups[1].Value }
    $m = [regex]::Match($Comando, '--version\s+(\S+)')
    if ($m.Success) { $partes += $m.Groups[1].Value }
    $m = [regex]::Match($Comando, '--ids\s+(?:\S*[/\\])?([^/\\\s]+?)(?:\.txt)?(?:\s|$)')
    if ($m.Success) { $partes += $m.Groups[1].Value }
    if ($Comando -match '--solo-cisa-t4') { $partes += 'cisa_t4' }
    if ($partes.Count -ge 2) { return ($partes -join '_') }
    $s = ($Comando -replace '[^\w.-]+', '_')
    if ($s.Length -gt 60) { $s = $s.Substring($s.Length - 60) }
    return $s
}


function LeerCola([string]$Ruta) {
    # Una tarea por cada línea activa de la cola:  modelo | instantanea | comando   (ver cola.txt)
    foreach ($linea in (Get-Content -LiteralPath $Ruta -Encoding UTF8)) {
        $l = $linea.Trim()
        if (-not $l -or $l.StartsWith('#')) { continue }
        $c = $l -split '\|', 3
        if ($c.Count -ne 3 -or $c[1].Trim() -notin 'si', 'no' -or $c[2].Trim() -notmatch '^python\s') {
            throw "Línea mal formada en ${Ruta}: $l"
        }
        [pscustomobject]@{
            Modelo      = $c[0].Trim()
            Instantanea = ($c[1].Trim() -eq 'si')
            Comando     = $c[2].Trim()
            Argumentos  = ($c[2].Trim() -replace '^python\s+', '')
            Nombre      = (NombreTarea $c[2].Trim())
        }
    }
}


function Contar($Tarea) {
    # Cuánto falta de una tarea: el mismo comando con --pendientes, que no escribe nada ni llama al LLM.
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $Python
    $psi.Arguments = "$($Tarea.Argumentos) --pendientes"
    $psi.WorkingDirectory = $Raiz
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $p = [System.Diagnostics.Process]::Start($psi)
    $err = $p.StandardError.ReadToEndAsync()
    $sal = $p.StandardOutput.ReadToEnd()
    $p.WaitForExit()
    $m = [regex]::Match($sal, 'PENDIENTES (\d+) HECHAS (\d+) DUPLICADAS (\d+)')
    if ($m.Success) {
        return [pscustomobject]@{ Pendientes = [int]$m.Groups[1].Value; Hechas = [int]$m.Groups[2].Value
            Duplicadas = [int]$m.Groups[3].Value; Error = '' }
    }
    $ultima = @(("$($err.Result)`n$sal").Trim() -split "`n")[-1].Trim()
    return [pscustomobject]@{ Pendientes = -1; Hechas = 0; Duplicadas = 0; Error = $ultima }
}


function Arrancar([string]$Argumentos, [string]$NombreLog) {
    # Lanza python sin esperar, con la salida agregada a predicciones\logs_corrida\<NombreLog>.log (por eso va por
    # cmd.exe: Start-Process no agrega, sobrescribe). Devuelve el proceso de cmd.exe, que termina con el código de python.
    $log = Join-Path $Logs "$NombreLog.log"
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = Join-Path $env:SystemRoot 'System32\cmd.exe'
    $psi.Arguments = "/d /c `"`"$Python`" $Argumentos >> `"$log`" 2>&1`""
    $psi.WorkingDirectory = $Raiz
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    return [System.Diagnostics.Process]::Start($psi)
}


function Avance([string]$Cola) {
    # Una línea por tarea de la cola, con hecho o pendiente.
    foreach ($t in @(LeerCola $Cola)) {
        $c = Contar $t
        if ($c.Pendientes -lt 0) { $e = 'error'; $d = '?'; $x = "  no se pudo contar: $(Corto $c.Error 90)" }
        elseif ($c.Pendientes -eq 0) { $e = 'hecho'; $d = "$($c.Hechas)/$($c.Hechas)"; $x = '' }
        else { $e = 'pendiente'; $d = "$($c.Hechas)/$($c.Hechas + $c.Pendientes)"; $x = '' }
        if ($c.Duplicadas) { $x += "  DUPLICADAS EN EL ARCHIVO: $($c.Duplicadas)" }
        '{0,-10} {1,-9} {2}{3}' -f $e, $d, $t.Nombre, $x
    }
}
