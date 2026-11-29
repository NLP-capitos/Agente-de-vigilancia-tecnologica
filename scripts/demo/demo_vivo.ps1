# Demo de vigilancia en vivo (plan vigente, paso 6b): página local para subir documentos + agente que vigila.
# Desde la raíz del repo, en PowerShell:
#   powershell -ExecutionPolicy Bypass -File scripts/demo/demo_vivo.ps1 iniciar   # LLM, página y agente (cada 60 s)
#   powershell -ExecutionPolicy Bypass -File scripts/demo/demo_vivo.ps1 subir     # sube los 12 documentos del kit
#   powershell -ExecutionPolicy Bypass -File scripts/demo/demo_vivo.ps1 estado    # qué decidió frente a lo esperado
#   powershell -ExecutionPolicy Bypass -File scripts/demo/demo_vivo.ps1 parar     # apaga todo
# La página queda en http://127.0.0.1:8091/ (solo en este PC). Los documentos del kit y lo esperado están en
# data/vivo_demo/; los correos .eml quedan en data/vivo/buzon/. No se corre junto con la cola de scripts/corrida.
param([Parameter(Mandatory = $true)][ValidateSet('iniciar', 'subir', 'estado', 'parar')][string]$Accion,
      [int]$Intervalo = 60)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\corrida\comun.ps1')
$UrlVivo = 'http://127.0.0.1:8091/'
$Kit = Join-Path $Raiz 'data\vivo_demo'

function ProcesosDemo {
    # Los python de vigilancia.vivo (página y agente), por su CommandLine
    Get-CimInstance Win32_Process | Where-Object {
        $_.Name -eq 'python.exe' -and ([string]$_.CommandLine) -match '-m\s+vigilancia\.vivo\s+(servidor|vigilar)' }
}

function Responde([string]$Url) {
    try { Invoke-WebRequest $Url -UseBasicParsing -TimeoutSec 3 | Out-Null; return $true } catch { return $false }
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
        if (-not @(ProcesosDemo | Where-Object { $_.CommandLine -match 'vigilar' }).Count) {
            Arrancar "-X utf8 -m vigilancia.vivo vigilar --version v3_qwen3 --intervalo $Intervalo --veces 0 --perfiles A,B" 'demo_agente' | Out-Null
        }
        Write-Host "Listo. Página: $UrlVivo  (el agente revisa lo nuevo cada $Intervalo s)"
        Write-Host 'Subir los documentos del kit: demo_vivo.ps1 subir, o a mano desde la página con los archivos de data\vivo_demo\documentos'
    }
    'subir' {
        if (-not (Responde $UrlVivo)) { throw 'La página no está arriba: correr primero demo_vivo.ps1 iniciar.' }
        $clases = @{ creg = 'creg'; cno = 'cno'; cisa = 'cisa' }
        foreach ($f in Import-Csv (Join-Path $Kit 'esperado.csv') -Encoding UTF8) {
            $tipo = if ($clases.ContainsKey($f.fuente)) { $clases[$f.fuente] } else { 'externo' }
            $ruta = Join-Path $Kit "documentos\$($f.archivo)"
            # El título va desde un archivo en UTF-8: como argumento, PowerShell 5.1 lo pasaría con otra codificación
            # y las tildes llegarían dañadas
            $tit = Join-Path $env:TEMP "demo_titulo.txt"
            [System.IO.File]::WriteAllText($tit, $f.titulo, (New-Object System.Text.UTF8Encoding $false))
            # curl.exe de Windows arma el formulario multipart igual que el navegador
            # Sin fecha conocida se omite el campo (la página usa la fecha de subida)
            $fecha = if ($f.fecha) { @('-F', "fecha=$($f.fecha)") } else { @() }
            & curl.exe -s -o NUL -w "%{http_code}  $($f.archivo)`n" -F "archivo=@$ruta;type=text/plain" `
                -F "titulo=<$tit" @fecha -F "tipo=$tipo" "${UrlVivo}subir"
        }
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
