# Cria a tarefa "radar-leiloes email" no Agendador de Tarefas do Windows.
# Roda 1 vez por dia, no horario escolhido (padrao 07:00). Quem roda este script e o usuario.
# Uso: powershell -ExecutionPolicy Bypass -File backend\scripts\agendar-email.ps1 [-Horario '07:00']

param(
    [string]$Horario = '07:00'
)

$ErrorActionPreference = 'Stop'

$nomeTarefa = 'radar-leiloes email'
$backend = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$raiz = (Resolve-Path (Join-Path $backend '..')).Path
$uv = (Get-Command uv -ErrorAction Stop).Source

$pastaLogs = Join-Path $raiz 'dados\logs'
New-Item -ItemType Directory -Force -Path $pastaLogs | Out-Null
$log = Join-Path $pastaLogs 'email.log'

# cmd.exe anexa os bytes UTF-8 do Python direto no log (o redirecionamento do PowerShell 5.1 gravaria UTF-16).
$comando = "`$env:PYTHONUTF8='1'; Set-Location '$backend'; cmd.exe /c '`"$uv`" run python -m radar email diario >> `"$log`" 2>&1'"
$aspas = [string][char]34
$argumento = '-NoProfile -WindowStyle Hidden -Command ' + $aspas + $comando.Replace($aspas, '\' + $aspas) + $aspas
$acao = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $argumento

$gatilho = New-ScheduledTaskTrigger -Daily -At $Horario

# Se o PC estava desligado no horario, manda quando ligar (o resumo cobre desde o ultimo envio que deu certo).
# Roda tambem na bateria (o padrao do Windows pularia o envio) e para se passar de 10 minutos.
$config = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 10)

Register-ScheduledTask -TaskName $nomeTarefa -Action $acao -Trigger $gatilho -Settings $config -Force | Out-Null

Write-Host "Tarefa '$nomeTarefa' criada: todo dia as $Horario."
Write-Host "Log: $log"
Write-Host "Para ver:    Get-ScheduledTask -TaskName '$nomeTarefa' | Get-ScheduledTaskInfo"
Write-Host "Para remover: Unregister-ScheduledTask -TaskName '$nomeTarefa' -Confirm:`$false"
