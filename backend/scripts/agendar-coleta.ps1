# Cria a tarefa "radar-leiloes coletar" no Agendador de Tarefas do Windows.
# Roda 4 vezes por dia (00:00, 06:00, 12:00 e 18:00). Quem roda este script e o usuario.
# Uso: powershell -ExecutionPolicy Bypass -File backend\scripts\agendar-coleta.ps1

$ErrorActionPreference = 'Stop'

$nomeTarefa = 'radar-leiloes coletar'
$backend = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$raiz = (Resolve-Path (Join-Path $backend '..')).Path
$uv = (Get-Command uv -ErrorAction Stop).Source

$pastaLogs = Join-Path $raiz 'dados\logs'
New-Item -ItemType Directory -Force -Path $pastaLogs | Out-Null
$log = Join-Path $pastaLogs 'coleta.log'

# cmd.exe anexa os bytes UTF-8 do Python direto no log (o redirecionamento do PowerShell 5.1 gravaria UTF-16).
$comando = "`$env:PYTHONUTF8='1'; Set-Location '$backend'; cmd.exe /c '`"$uv`" run python -m radar coletar >> `"$log`" 2>&1'"
$aspas = [string][char]34
$argumento = '-NoProfile -WindowStyle Hidden -Command ' + $aspas + $comando.Replace($aspas, '\' + $aspas) + $aspas
$acao = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $argumento

$gatilhos = foreach ($hora in '00:00', '06:00', '12:00', '18:00') {
    New-ScheduledTaskTrigger -Daily -At $hora
}

# Se o PC estava desligado no horario, roda quando ligar (o intervalo de 60 min evita rodadas em sequencia).
# Roda tambem na bateria (o padrao do Windows pularia a coleta) e para se passar de 30 minutos.
$config = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 30)

Register-ScheduledTask -TaskName $nomeTarefa -Action $acao -Trigger $gatilhos -Settings $config -Force | Out-Null

Write-Host "Tarefa '$nomeTarefa' criada: 00:00, 06:00, 12:00 e 18:00."
Write-Host "Log: $log"
Write-Host "Para ver:    Get-ScheduledTask -TaskName '$nomeTarefa' | Get-ScheduledTaskInfo"
Write-Host "Para remover: Unregister-ScheduledTask -TaskName '$nomeTarefa' -Confirm:`$false"
