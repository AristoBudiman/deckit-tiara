# Izinkan HP tersambung ke DecKit. Dijalankan pemasang dengan izin admin, sekali saja.
param([int]$Port = 5577, [Parameter(Mandatory)][string]$Program)
$ErrorActionPreference = 'Stop'
Get-NetFirewallRule -Group 'DecKit' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
$rule = @{ Group = 'DecKit'; Program = $Program; Direction = 'Inbound'; Action = 'Allow'; Protocol = 'TCP'; LocalPort = $Port }
New-NetFirewallRule @rule -DisplayName 'DecKit (Wi-Fi)' -Profile Private -RemoteAddress LocalSubnet | Out-Null
New-NetFirewallRule @rule -DisplayName 'DecKit (Tailscale)' -RemoteAddress '100.64.0.0/10' | Out-Null
