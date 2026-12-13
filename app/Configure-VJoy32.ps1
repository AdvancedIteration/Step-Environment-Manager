param([ValidateSet(24,32,64)][int]$ButtonCount=32,[ValidateRange(1,2)][int]$DeviceId=1)
$ErrorActionPreference='Stop'
if(!([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {throw 'Run this script as administrator'}
if(Get-Process -Name OutFox,ProjectOutFox,StepMania -ErrorAction SilentlyContinue) {throw 'Close OutFox first'}
$device=Get-PnpDevice -InstanceId 'ROOT\HIDCLASS\0000' -ErrorAction Stop
if($device.FriendlyName -ne 'vJoy Device') {throw 'Target is not the expected vJoy device'}
# Same no-FFB descriptor format as official vJoyConfig CreateHidReportDesc:
# report ID 1; 16 axes, four unused POV slots, 32 buttons + 96 reserved button bits.
$descriptor=[Collections.Generic.List[byte]]::new()
$descriptor.AddRange([byte[]](0x05,1,0x15,0,0x09,4,0xA1,1,0x05,1,0x85,1,0x09,1,0x15,0,0x26,0xFF,0x7F,0x75,0x20,0x95,1,0xA1,0))
$descriptor[11]=[byte]$DeviceId
foreach($usage in @(0x30,0x31,0x32,0x33,0x34,0x35,0x36,0x37,0x38,0xC4,0xC5,0xC6,0xC8,0xB0,0xBA,0xBB)) {
    $descriptor.AddRange([byte[]](0x09,$usage,0x81,2))
}
$descriptor.AddRange([byte[]](0xC0,0x75,0x20,0x95,4,0x81,1,0x05,9,0x15,0,0x25,1,0x55,0,0x65,0,0x19,1,0x29,$ButtonCount,0x75,1,0x95,$ButtonCount,0x81,2,0x75,(128-$ButtonCount),0x95,1,0x81,1,0xC0))
$bytes=$descriptor.ToArray()
$key='HKLM:\SYSTEM\CurrentControlSet\Services\vjoy\Parameters\Device'+$DeviceId.ToString('00')
$backup=Join-Path $PSScriptRoot ('vjoy-device'+$DeviceId.ToString('00')+'-before-'+(Get-Date -Format 'yyyyMMdd-HHmmss')+'.clixml')
if(Test-Path $key){Get-ItemProperty $key | Export-Clixml -LiteralPath $backup}
else{[pscustomobject]@{KeyExisted=$false;Path=$key} | Export-Clixml -LiteralPath $backup}
New-Item -Path $key -Force | Out-Null
New-ItemProperty -Path $key -Name HidReportDescriptor -PropertyType Binary -Value $bytes -Force | Out-Null
New-ItemProperty -Path $key -Name HidReportDescriptorSize -PropertyType DWord -Value $bytes.Length -Force | Out-Null
$readback=Get-ItemProperty $key
if([Convert]::ToBase64String($readback.HidReportDescriptor) -ne [Convert]::ToBase64String($bytes)){throw 'Descriptor verification failed'}
& pnputil.exe /restart-device $device.InstanceId | Set-Content (Join-Path $PSScriptRoot 'vjoy-restart.log') -Encoding UTF8
if($LASTEXITCODE -ne 0){throw ('Device restart failed: '+$LASTEXITCODE)}
('Configured vJoy device '+$DeviceId+': '+$ButtonCount+' buttons. Backup: '+$backup) | Set-Content (Join-Path $PSScriptRoot 'vjoy-config-result.txt') -Encoding UTF8
