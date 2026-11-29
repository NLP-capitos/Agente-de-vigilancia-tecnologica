# Estado de la cola de corridas. No cambia nada ni usa el LLM:
#
#   powershell -ExecutionPolicy Bypass -File scripts/corrida/estado.ps1 [-Cola otra_cola.txt]
#
# Muestra una línea por tarea con hecho o pendiente (hechas/total), los procesos vivos y si hay duplicados: dos cadenas o
# dos corridas a la vez, o la misma evaluación dos veces en un archivo de salida.
param(
    [string]$Cola = ''
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'comun.ps1')
if (-not $Cola) { $Cola = $ColaPorDefecto }
$Cola = (Resolve-Path -LiteralPath $Cola).Path
PrepararEntorno

"Tareas ($Cola):"
Avance $Cola

''
'Procesos vivos:'
$vivos = @(Procesos | Where-Object { $_.Rol -ne 'envoltura' })
if ($vivos.Count) {
    $vivos | ForEach-Object { '  {0,-12} PID {1,-7} {2}' -f $_.Rol, $_.Id, (Corto $_.Comando) }
}
else {
    '  ninguno'
}

''
$dup = @($vivos | Group-Object Rol | Where-Object { $_.Count -gt 1 })
if ($dup.Count) {
    'Duplicados: SÍ. ' + (($dup | ForEach-Object { "$($_.Count) de $($_.Name)" }) -join ', ') + '. Use parar.ps1 y revise los archivos de salida.'
}
else {
    'Duplicados: no.'
}
if (Test-Path -LiteralPath $Parada) { 'Archivo de parada: existe (lanzar.ps1 lo borra).' }
if (Test-Path -LiteralPath $LogCadena) {
    ''
    "Últimas líneas de $LogCadena"
    Get-Content -LiteralPath $LogCadena -Encoding UTF8 -Tail 3 | ForEach-Object { "  $_" }
}
