# Demo de vigilancia en vivo (plan vigente, paso 6b): página local para subir documentos + agente que vigila.
# Desde la raíz del repo, en PowerShell:
#   powershell -ExecutionPolicy Bypass -File scripts/demo/demo_vivo.ps1 iniciar   # LLM, página y agente (cada 60 s)
#   powershell -ExecutionPolicy Bypass -File scripts/demo/demo_vivo.ps1 reiniciar # igual, pero archiva la corrida anterior
#   powershell -ExecutionPolicy Bypass -File scripts/demo/demo_vivo.ps1 subir     # sube los 6 del kit que no vienen precargados
#   powershell -ExecutionPolicy Bypass -File scripts/demo/demo_vivo.ps1 estado    # qué decidió frente a lo esperado
#   powershell -ExecutionPolicy Bypass -File scripts/demo/demo_vivo.ps1 parar     # apaga todo
# La página queda en http://127.0.0.1:8091/ (solo en este PC). Los documentos del kit y lo esperado están en
# data/vivo_demo/; los correos .eml quedan en data/vivo/buzon/. No se corre junto con la cola de scripts/corrida.
# Precarga (30 nov): si la página arranca vacía, iniciar publica 6 documentos del kit ($Precarga: dos solo A o A y B,
# dos solo B y dos trampas) para que el agente tenga qué analizar apenas arranca; los otros 6 quedan para subirlos en
# vivo (subir, o desde la página o el front). Con -Todos, subir publica los 12.
param([Parameter(Mandatory = $true)][ValidateSet('iniciar', 'reiniciar', 'subir', 'estado', 'parar')][string]$Accion,
      [int]$Intervalo = 60, [switch]$Todos)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\corrida\comun.ps1')
$UrlVivo = 'http://127.0.0.1:8091/'
$Kit = Join-Path $Raiz 'data\vivo_demo'
$DirVivo = Join-Path $Raiz 'data\vivo'
# Los 6 que se publican solos al iniciar con la página vacía (prefijo del archivo en data/vivo_demo/documentos)
$Precarga = @('01', '04', '05', '07', '08', '11')

function ProcesosDemo {
    # Los python de vigilancia.vivo (página y agente), por su CommandLine
    Get-CimInstance Win32_Process | Where-Object {
        $_.Name -eq 'python.exe' -and ([string]$_.CommandLine) -match '-m\s+vigilancia\.vivo\s+(servidor|vigilar)' }
}

function Responde([string]$Url) {
    try { Invoke-WebRequest $Url -UseBasicParsing -TimeoutSec 3 | Out-Null; return $true } catch { return $false }
}

function SubirKit([string[]]$Prefijos) {
    # Publica en la página local los documentos del kit cuyo archivo empieza por uno de $Prefijos (todos si es $null)
    $clases = @{ creg = 'creg'; cno = 'cno'; cisa = 'cisa' }
    foreach ($f in Import-Csv (Join-Path $Kit 'esperado.csv') -Encoding UTF8) {
        if ($Prefijos -and ($f.archivo.Substring(0, 2) -notin $Prefijos)) { continue }
        $tipo = if ($clases.ContainsKey($f.fuente)) { $clases[$f.fuente] } else { 'externo' }
        $ruta = Join-Path $Kit "documentos\$($f.archivo)"
        # El título va desde un archivo en UTF-8: como argumento, PowerShell 5.1 lo pasaría con otra codificación
        # y las tildes llegarían dañadas
        $tit = Join-Path $env:TEMP "demo_titulo.txt"
        [System.IO.File]::WriteAllText($tit, $f.titulo, (New-Object System.Text.UTF8Encoding $false))
        # curl.exe de Windows arma el formulario multipart igual que el navegador
        # Sin fecha conocida se omite el campo (la página usa la fecha de subida)
        $fecha = if ($f.fecha) { @('-F', "fecha=$($f.fecha)") } else { @() }
        & curl.exe -s -o NUL -w "%{http_code}  $($f.archivo)  (esperado: $($f.esperado))`n" -F "archivo=@$ruta;type=text/plain" `
            -F "titulo=<$tit" @fecha -F "tipo=$tipo" "${UrlVivo}subir"
    }
}

function PaginaVacia {
    # La página no tiene nada publicado ni visto: es una demo que empieza de cero
    $sitio = Join-Path $DirVivo 'sitio'
    -not (Test-Path (Join-Path $DirVivo 'vistos.jsonl')) -and
        -not ((Test-Path $sitio) -and @(Get-ChildItem $sitio -Recurse -File -ErrorAction SilentlyContinue).Count)
}

if ($Accion -eq 'reiniciar') {
    # Apaga la página y el agente (no el LLM), archiva la corrida anterior y sigue como iniciar, con la precarga
    foreach ($p in @(ProcesosDemo)) { try { Stop-Process -Id $p.ProcessId -Force } catch { } }
    Start-Sleep 2
    if (Test-Path $DirVivo) {
        $destino = "$DirVivo`_$(Get-Date -Format 'yyyyMMdd_HHmm')"
        Move-Item $DirVivo $destino
        Write-Host "Corrida anterior archivada en $destino"
    }
    $Accion = 'iniciar'
}

switch ($Accion) {
    'iniciar' {
        if (@(Procesos | Where-Object { $_.Rol -in 'cadena', 'trabajo' }).Count) {
            throw 'Hay una corrida de scripts/corrida activa: pararla antes con parar.ps1.'
        }
        PrepararEntorno
        New-Item -ItemType Directory -Force $Logs | Out-Null
        if (-not (Responde "$UrlLlm/health")) {
            Write-Host 'Levantando el LLM (qwen3-8b)...'
            Arrancar '-X utf8 -m vigilancia.servidor_llm --modelo qwen3-8b' 'demo_llm' | Out-Null
            foreach ($i in 1..90) { if (Responde "$UrlLlm/health") { break }; Start-Sleep 2 }
            if (-not (Responde "$UrlLlm/health")) { throw 'El LLM no respondió en 3 minutos (ver predicciones\logs_corrida\demo_llm.log).' }
        }
        if (-not (Responde $UrlVivo)) {
            Arrancar '-X utf8 -m vigilancia.vivo servidor' 'demo_pagina' | Out-Null
            foreach ($i in 1..20) { if (Responde $UrlVivo) { break }; Start-Sleep 1 }
        }
        # Antes de arrancar el agente, para que su primer ciclo ya encuentre los 6 de la precarga
        if (PaginaVacia) {
            Write-Host 'Página vacía: se publican 6 documentos del kit para que el agente los analice'
            SubirKit $Precarga
        }
        if (-not @(ProcesosDemo | Where-Object { $_.CommandLine -match 'vigilar' }).Count) {
            Arrancar "-X utf8 -m vigilancia.vivo vigilar --version v3_qwen3 --intervalo $Intervalo --veces 0 --perfiles A,B" 'demo_agente' | Out-Null
        }
        Write-Host "Listo. Página: $UrlVivo  (el agente revisa lo nuevo cada $Intervalo s)"
        Write-Host 'Para agregar más: demo_vivo.ps1 subir (los otros 6 del kit), o a mano desde la página o el front'
    }
    'subir' {
        if (-not (Responde $UrlVivo)) { throw 'La página no está arriba: correr primero demo_vivo.ps1 iniciar.' }
        if ($Todos) { SubirKit $null }
        else { SubirKit (@('01', '02', '03', '04', '05', '06', '07', '08', '09', '10', '11', '12') | Where-Object { $_ -notin $Precarga }) }
        Write-Host "Subidos. El agente los toma en el próximo ciclo (cada $Intervalo s); ver avance con: demo_vivo.ps1 estado"
    }
    'estado' {
        $vivos = @(ProcesosDemo) + @(Procesos | Where-Object { $_.Rol -in 'servidor_llm', 'llama-server' })
        Write-Host "Procesos de la demo vivos: $($vivos.Count) (LLM: $(Responde "$UrlLlm/health"), página: $(Responde $UrlVivo))"
        PrepararEntorno
        & $Python -X utf8 (Join-Path $PSScriptRoot 'comparar.py')
    }
    'parar' {
        foreach ($p in @(ProcesosDemo)) { try { Stop-Process -Id $p.ProcessId -Force } catch { } }
        Matar 'servidor_llm', 'llama-server'
        $quedan = @(ProcesosDemo).Count + @(Procesos | Where-Object { $_.Rol -in 'servidor_llm', 'llama-server' }).Count
        if ($quedan) { Write-Host "Quedan $quedan procesos vivos: revisar." } else { Write-Host 'Demo apagada: no queda nada vivo.' }
    }
}
