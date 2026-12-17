# Registers KIT-Navi-Sync (logon, unlock, network connected), KIT-Navi-Evening (21:00 daily check)
# and KIT-Navi-Remind (every 5 minutes, tells Discord 1 hour before each deadline).
# Use -Uninstall to remove them all. Runs as the logged-on user without admin rights.
param([switch]$Uninstall)
$name = 'KIT-Navi-Sync'
$evening = 'KIT-Navi-Evening'
$remind = 'KIT-Navi-Remind'
if ($Uninstall) {
    foreach ($n in @($name, $evening, $remind)) {
        if (Get-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue) {
            Unregister-ScheduledTask -TaskName $n -Confirm:$false
            Write-Output "removed $n"
        }
    }
    return
}
$user = "$env:USERDOMAIN\$env:USERNAME"
$dir = $PSScriptRoot  # this folder
$py = "$dir\.venv\Scripts\pythonw.exe"
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited

# --- main task: logon 1 min, unlock 30 s, network connected 15 s
$action = New-ScheduledTaskAction -Execute $py -Argument "`"$dir\kitnavi_sync.py`"" -WorkingDirectory $dir
$logon = New-ScheduledTaskTrigger -AtLogOn -User $user
$logon.Delay = 'PT1M'
$cls = Get-CimClass -Namespace Root/Microsoft/Windows/TaskScheduler -ClassName MSFT_TaskSessionStateChangeTrigger
$unlock = New-CimInstance -CimClass $cls -ClientOnly
$unlock.StateChange = 8
$unlock.UserId = $user
$unlock.Delay = 'PT30S'
$unlock.Enabled = $true
# Network connected: NetworkProfile/Operational EventID 10000. Also fires when the VPN comes up.
$ecls = Get-CimClass -Namespace Root/Microsoft/Windows/TaskScheduler -ClassName MSFT_TaskEventTrigger
$net = New-CimInstance -CimClass $ecls -ClientOnly
$net.Subscription = '<QueryList><Query Id="0" Path="Microsoft-Windows-NetworkProfile/Operational"><Select Path="Microsoft-Windows-NetworkProfile/Operational">*[System[(EventID=10000)]]</Select></Query></QueryList>'
$net.Delay = 'PT15S'
$net.Enabled = $true
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances Parallel -ExecutionTimeLimit (New-TimeSpan -Hours 13)
Register-ScheduledTask -TaskName $name -Action $action -Trigger @($logon, $unlock, $net) -Settings $settings -Principal $principal -Description "KIT Navi tasks and timetable to Discord. See $dir" -Force | Out-Null

# --- evening task: 21:00 daily, runs late after sleep; the script ignores runs before 21:00
$eaction = New-ScheduledTaskAction -Execute $py -Argument "`"$dir\kitnavi_sync.py`" --evening" -WorkingDirectory $dir
$daily = New-ScheduledTaskTrigger -Daily -At '21:00'
$esettings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
Register-ScheduledTask -TaskName $evening -Action $eaction -Trigger $daily -Settings $esettings -Principal $principal -Description "KIT Navi: tell Discord if nothing was fetched today. See $dir" -Force | Out-Null

# --- remind task: every 5 minutes; reads result.json only, never opens KIT Navi
$raction = New-ScheduledTaskAction -Execute $py -Argument "`"$dir\kitnavi_remind.py`"" -WorkingDirectory $dir
$every = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes 5)
$rsettings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 2)
Register-ScheduledTask -TaskName $remind -Action $raction -Trigger $every -Settings $rsettings -Principal $principal -Description "KIT Navi: tell Discord 1 hour before each deadline, submitted or not. See $dir" -Force | Out-Null

Get-ScheduledTask -TaskName $name, $evening, $remind | Select-Object TaskName, State
