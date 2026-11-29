# Para la cola de corridas sin perder nada:
#
#   powershell -ExecutionPolicy Bypass -File scripts/corrida/parar.ps1 [-Tope 600] [-Cola otra_cola.txt]
#
#   1. Crea el archivo de parada (predicciones\.parar): la corrida termina después de la evaluación en curso.
#   2. Espera a que termine, hasta -Tope segundos. Una evaluación con ReAct puede tardar 5 min; con prisa, -Tope 30 es
#      seguro: lo que se corte se repite al reanudar.
#   3. Mata por CommandLine lo que quede: cadena, corridas, servidor_llm, llama-server de tools\llama.cpp (nunca
#      com.docker.llama-server.exe) e instantánea. En Windows matar al padre no mata a los hijos.
#   4. Confirma que no queda nada vivo e informa el avance.
# El archivo de parada se queda hasta el siguiente lanzar.ps1, que lo borra. Para correr a mano antes, hay que borrarlo.
param(
    [int]$Tope = 600,
    [string]$Cola = ''
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'comun.ps1')
if (-not $Cola) { $Cola = $ColaPorDefecto }
$Cola = (Resolve-Path -LiteralPath $Cola).Path
PrepararEntorno

$codigo = 0
if (-not @(Procesos | Where-Object { $_.Rol -ne 'envoltura' }).Count) {
    'No hay nada corriendo.'
}
else {
    New-Item -ItemType File -Force -Path $Parada | Out-Null
    "Parada pedida. Esperando a que termine la evaluación en curso (tope: $Tope s)..."
    $t0 = Get-Date
    $aviso = 0
    while (@(Procesos | Where-Object { $_.Rol -in 'cadena', 'trabajo' }).Count) {
        $s = ((Get-Date) - $t0).TotalSeconds
        if ($s -ge $Tope) {
            "Se alcanzó el tope de $Tope s: se mata lo que queda. La evaluación en curso se repite al reanudar."
            break
        }
        if ($s - $aviso -ge 30) { $aviso = $s; "  sigue en curso ({0:N0} s)..." -f $s }
        Start-Sleep -Seconds 2
    }
    Matar
    $vivos = @(Procesos | Where-Object { $_.Rol -ne 'envoltura' })
    if ($vivos.Count) {
        $codigo = 1
        'ATENCIÓN: siguen vivos:'
        $vivos | ForEach-Object { '  {0,-12} PID {1,-7} {2}' -f $_.Rol, $_.Id, (Corto $_.Comando) }
    }
    else {
        'Confirmado: no queda nada vivo (cadena, corridas, LLM, instantánea).'
    }
}
''
'Avance:'
Avance $Cola
exit $codigo
