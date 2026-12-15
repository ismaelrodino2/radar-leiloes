<#
Agenda o ciclo diario do Radar no Agendador de Tarefas do Windows.

  .\scripts\agendar_ciclo.ps1 -SoMostrar   mostra o que seria criado, sem criar nada
  .\scripts\agendar_ciclo.ps1              cria (ou troca) a tarefa "Radar - ciclo diario"
  .\scripts\agendar_ciclo.ps1 -Remover     apaga a tarefa

A tarefa roda `python -m radar ciclo` de 2 em 2 horas, das 00:00 as 10:00 (horario de Sao
Paulo): cada rodada baixa um estado, e o e-mail sai quando os estados fecham (ou depois das
10h, dizendo quem ficou de fora). As rodadas extras das 12:00 e 14:00 so servem para tentar de
novo o que foi bloqueado ou um e-mail que falhou. Os horarios sao convertidos do horario de
Sao Paulo para o fuso deste computador, porque a regra do ciclo conta o dia em Sao Paulo.
O computador e o Docker com o banco precisam estar ligados nesses horarios; se uma rodada
for perdida, o Windows a executa assim que possivel.
#>
param(
    [switch]$SoMostrar,
    [switch]$Remover
)

$ErrorActionPreference = "Stop"
$nome = "Radar - ciclo diario"
$raiz = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $raiz "backend"
$python = Join-Path $backend ".venv\Scripts\python.exe"
# Horarios de Sao Paulo (Brasilia): o ultimo da madrugada e as duas rodadas extras de repeticao.
$horasSp = "00:00", "02:00", "04:00", "06:00", "08:00", "10:00", "12:00", "14:00"
$fusoSp = [TimeZoneInfo]::FindSystemTimeZoneById("E. South America Standard Time")
$hoje = [DateTime]::SpecifyKind((Get-Date).Date, [DateTimeKind]::Unspecified)
$horas = $horasSp | ForEach-Object {
    $partes = $_.Split(":")
    $emSp = $hoje.AddHours([int]$partes[0]).AddMinutes([int]$partes[1])
    $utc = [TimeZoneInfo]::ConvertTimeToUtc($emSp, $fusoSp)
    [TimeZoneInfo]::ConvertTimeFromUtc($utc, [TimeZoneInfo]::Local).ToString("HH:mm")
}

if ($Remover) {
    if (Get-ScheduledTask -TaskName $nome -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $nome -Confirm:$false
        Write-Output "Tarefa '$nome' removida."
    }
    else {
        Write-Output "A tarefa '$nome' nao existe."
    }
    return
}

Write-Output "Tarefa:    $nome"
Write-Output "Horarios:  $($horasSp -join ', ') de Sao Paulo = $($horas -join ', ') neste computador (todo dia)"
Write-Output "Comando:   $python -m radar ciclo"
Write-Output "Pasta:     $backend"
Write-Output "Extras:    iniciar assim que possivel se perdeu a execucao; rodar com bateria; limite de 1 hora"
if ($SoMostrar) {
    Write-Output "(so mostrei: nada foi criado)"
    return
}

if (-not (Test-Path $python)) {
    throw "Nao achei $python. Rode 'uv sync' em backend/ antes."
}
$acao = New-ScheduledTaskAction -Execute $python -Argument "-m radar ciclo" -WorkingDirectory $backend
$gatilhos = $horas | ForEach-Object { New-ScheduledTaskTrigger -Daily -At $_ }
$config = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1)
Register-ScheduledTask -TaskName $nome -Action $acao -Trigger $gatilhos -Settings $config `
    -Description "Radar de leiloes: uma rodada do ciclo diario de coleta." -Force | Out-Null
Write-Output "Tarefa '$nome' criada."
