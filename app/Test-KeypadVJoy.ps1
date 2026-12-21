param([switch]$CompileOnly,[switch]$Continuous,[switch]$AutoStart,[string]$OutFoxRoot='C:\Games\OutFox 0.5.0 Alpha Win64')
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
$probeRoot=Join-Path $PSScriptRoot 'logs'
[void][IO.Directory]::CreateDirectory($probeRoot)
$original=Get-Content (Join-Path $PSScriptRoot 'runtime/keypad-rawinput-base.ps1') -Raw
$match=[regex]::Match($original,'(?s)\$source = @''\r?\n(.*?)\r?\n''@')
if(!$match.Success){throw 'Raw Input source missing'}
$source=$match.Groups[1].Value
$extra=@'
 public static System.Collections.Generic.Dictionary<string,string> Sides=new System.Collections.Generic.Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
 public static System.Collections.Generic.HashSet<string> DoubleZeroDevices=new System.Collections.Generic.HashSet<string>(StringComparer.OrdinalIgnoreCase);
 System.Collections.Generic.Dictionary<string,int> doubleZeroPhase=new System.Collections.Generic.Dictionary<string,int>(StringComparer.OrdinalIgnoreCase);
 System.Collections.Generic.Dictionary<string,long> doubleZeroTime=new System.Collections.Generic.Dictionary<string,long>(StringComparer.OrdinalIgnoreCase);
 [DllImport(@"C:\Program Files\vJoy\x64\vJoyInterface.dll",CallingConvention=CallingConvention.Cdecl)] static extern bool vJoyEnabled();
 [DllImport(@"C:\Program Files\vJoy\x64\vJoyInterface.dll",CallingConvention=CallingConvention.Cdecl)] static extern int GetVJDStatus(uint id);
 [DllImport(@"C:\Program Files\vJoy\x64\vJoyInterface.dll",CallingConvention=CallingConvention.Cdecl)] static extern int GetVJDButtonNumber(uint id);
 [DllImport(@"C:\Program Files\vJoy\x64\vJoyInterface.dll",CallingConvention=CallingConvention.Cdecl)] static extern bool AcquireVJD(uint id);
 [DllImport(@"C:\Program Files\vJoy\x64\vJoyInterface.dll",CallingConvention=CallingConvention.Cdecl)] static extern void RelinquishVJD(uint id);
 [DllImport(@"C:\Program Files\vJoy\x64\vJoyInterface.dll",CallingConvention=CallingConvention.Cdecl)] static extern bool SetBtn(bool down,uint id,byte button);
 bool acquired;
 public static string ExpectedExecutable;
 public static string ActivePath;
 public static string StopPath;
 string activeSession=Guid.NewGuid().ToString("N"); int activePulse; Timer aliveTimer;
 int actionSequence;
 System.Collections.Generic.Queue<string> actions=new System.Collections.Generic.Queue<string>();
 System.Collections.Generic.HashSet<string> extraHeld=new System.Collections.Generic.HashSet<string>();
 System.Collections.Generic.HashSet<byte> secondHeld=new System.Collections.Generic.HashSet<byte>();
 bool acquiredSecond;
 public static bool ContinuousMode,StartAutomatically;
 public static System.Collections.Generic.Dictionary<string,System.Collections.Generic.List<Tuple<uint,byte>>> Routes=new System.Collections.Generic.Dictionary<string,System.Collections.Generic.List<Tuple<uint,byte>>>();
 System.Collections.Generic.HashSet<string> mappedHeld=new System.Collections.Generic.HashSet<string>();
 public static void AddRoute(string side,int key,uint device,byte button) {
  string id=side+":"+key;
  if(!Routes.ContainsKey(id))Routes[id]=new System.Collections.Generic.List<Tuple<uint,byte>>();
  Routes[id].Add(Tuple.Create(device,button));
 }

 public static System.Collections.Generic.Dictionary<string,Tuple<ushort,bool>> Shortcuts=new System.Collections.Generic.Dictionary<string,Tuple<ushort,bool>>();
 public static void AddShortcut(string side,int key,int vk,bool shift){Shortcuts.Add(side+":"+key,Tuple.Create((ushort)vk,shift));}
 [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window,out uint pid);
 [DllImport("user32.dll")] static extern short GetAsyncKeyState(int key);
 [StructLayout(LayoutKind.Sequential)] struct KeyboardInput {public ushort vk,scan; public uint flags,time;public UIntPtr extra;}
 [StructLayout(LayoutKind.Explicit,Size=32)] struct InputUnion {[FieldOffset(0)]public KeyboardInput keyboard;}
 [StructLayout(LayoutKind.Sequential)] struct Input {public uint type;public InputUnion data;}
 [DllImport("user32.dll",SetLastError=true)] static extern uint SendInput(uint count,Input[] inputs,int size);
 Timer shortcutTimer;ushort shortcutKey;bool shortcutShift,shortcutCtrl,shortcutNeedsShift;
 System.Collections.Generic.HashSet<string> shiftKeys=new System.Collections.Generic.HashSet<string>();bool heldShiftOwned;
 bool OutFoxForeground(){
  uint pid;GetWindowThreadProcessId(GetForegroundWindow(),out pid);bool foreground=false;
  try{foreground=String.Equals(System.Diagnostics.Process.GetProcessById((int)pid).MainModule.FileName,ExpectedExecutable,StringComparison.OrdinalIgnoreCase);}catch{}
  return foreground;
 }
 void ReleaseHeldShift(){shiftKeys.Clear();if(heldShiftOwned)NativeKey(0x10,false);heldShiftOwned=false;}
 void HoldShift(string id,bool down){
  if(down){
   if(!OutFoxForeground() || !shiftKeys.Add(id))return;
   if(shiftKeys.Count==1){
    if(shortcutShift){heldShiftOwned=true;shortcutShift=false;}
    else if((GetAsyncKeyState(0x10)&0x8000)==0){heldShiftOwned=NativeKey(0x10,true);if(!heldShiftOwned)errors++;}
   }
  }else if(shiftKeys.Remove(id) && shiftKeys.Count==0 && heldShiftOwned){
   if(shortcutKey!=0 && shortcutNeedsShift)shortcutShift=true;else NativeKey(0x10,false);
   heldShiftOwned=false;
  }
  Write("{\"type\":\"shift-hold\",\"key\":"+Q(id)+",\"down\":"+(down?"true":"false")+"}");
 }
 bool NativeKey(ushort vk,bool down){
  // DirectInput games need hardware scan codes rather than VK-only injection.
  ushort scan=vk==0x10?(ushort)0x2A:vk==0x11?(ushort)0x1D:vk==8?(ushort)0x0E:(ushort)(vk>=112 && vk<=121 ? 0x3B+vk-112 : vk==122 ? 0x57 : vk==123 ? 0x58 : vk>=124 && vk<=134 ? 0x64+vk-124 : vk==135 ? 0x76 : 0);
  if(scan==0)return false;
  var input=new Input {type=1,data=new InputUnion {keyboard=new KeyboardInput {vk=0,scan=scan,flags=8u|(down?0u:2u)}}};
  bool sent=SendInput(1,new Input[]{input},Marshal.SizeOf(typeof(Input)))==1;
  if(!sent && errors<20)Write("{\"type\":\"shortcut-send-error\",\"vk\":"+vk+",\"down\":"+(down?"true":"false")+",\"win32\":"+Marshal.GetLastWin32Error()+"}");
  return sent;
 }
 void LogShortcutConfiguration(){
  Write("{\"type\":\"shortcut-config\",\"count\":"+Shortcuts.Count+",\"method\":\"scan-code\"}");
  foreach(var item in Shortcuts)Write("{\"type\":\"shortcut-binding\",\"key\":"+Q(item.Key)+",\"vk\":"+item.Value.Item1+",\"shift\":"+(item.Value.Item2?"true":"false")+"}");
 }
 void ReleaseShortcut(){
  if(shortcutTimer!=null){shortcutTimer.Stop();shortcutTimer.Dispose();shortcutTimer=null;}
  if(shortcutKey!=0)NativeKey(shortcutKey,false);
  if(shortcutShift){if(shiftKeys.Count>0)heldShiftOwned=true;else NativeKey(0x10,false);}
  if(shortcutCtrl)NativeKey(0x11,false);
  shortcutKey=0;shortcutShift=false;shortcutCtrl=false;shortcutNeedsShift=false;
 }
 void SendShortcut(string id,Tuple<ushort,bool> shortcut){
  uint pid;GetWindowThreadProcessId(GetForegroundWindow(),out pid);
  bool foreground=false;
  try{foreground=String.Equals(System.Diagnostics.Process.GetProcessById((int)pid).MainModule.FileName,ExpectedExecutable,StringComparison.OrdinalIgnoreCase);}catch{}
  if(!foreground || shortcutKey!=0){Write("{\"type\":\"shortcut-skipped\",\"key\":"+Q(id)+",\"reason\":\"foreground-or-busy\"}");return;}
  shortcutNeedsShift=shortcut.Item2;
  shortcutShift=shortcut.Item2 && shiftKeys.Count==0 && (GetAsyncKeyState(0x10)&0x8000)==0;
  if(shortcutShift && !NativeKey(0x10,true)){shortcutShift=false;errors++;return;}
  shortcutKey=shortcut.Item1;
  shortcutCtrl=shortcutKey==8 && (GetAsyncKeyState(0x11)&0x8000)==0;
  if(shortcutCtrl && !NativeKey(0x11,true)){errors++;ReleaseShortcut();return;}
  if(!NativeKey(shortcutKey,true)){errors++;ReleaseShortcut();return;}
  Write("{\"type\":\"shortcut\",\"key\":"+Q(id)+",\"vk\":"+shortcut.Item1+",\"shift\":"+(shortcut.Item2?"true":"false")+"}");
  shortcutTimer=new Timer {Interval=80};shortcutTimer.Tick+=(sender,eventArgs)=>ReleaseShortcut();shortcutTimer.Start();
 }

 void SetMapped(string side,int key,bool down) {
  if(key==253)key=765;
  string id=side+":"+key;
  if(Shortcuts.ContainsKey(id)){
   if(mappedHeld.Contains(id)==down)return;
   if(down)mappedHeld.Add(id);else mappedHeld.Remove(id);
   if(Shortcuts[id].Item1==0x10)HoldShift(id,down);else if(down)SendShortcut(id,Shortcuts[id]);
   return;
  }
  if(!Routes.ContainsKey(id) || mappedHeld.Contains(id)==down)return;
  foreach(var output in Routes[id]) {
   uint device=output.Item1;byte button=output.Item2;
   if(!SetBtn(down,device,button)){
    errors++;
    if(errors<=20)Write("{\"type\":\"vjoy-write-error\",\"side\":"+Q(side)+",\"key\":"+key+",\"device\":"+device+",\"button\":"+button+",\"down\":"+(down?"true":"false")+"}");
    continue;
   }
   var buttons=device==1?held:secondHeld;
   if(down)buttons.Add(button);else buttons.Remove(button);
   Write("{\"type\":\"vjoy\",\"side\":"+Q(side)+",\"key\":"+key+",\"device\":"+device+",\"button\":"+button+",\"down\":"+(down?"true":"false")+"}");
  }
  if(down)mappedHeld.Add(id);else mappedHeld.Remove(id);
 }
 void ForwardExtra(string id,string side,ushort scan,ushort flags) {
  int key=200+scan+((flags&2)!=0?512:0);string identity=id+":"+key;bool down=(flags&1)==0;
  if(extraHeld.Contains(identity)==down)return;
  SetMapped(side,key,down);
  if(down){extraHeld.Add(identity);if(!Shortcuts.ContainsKey(side+":"+(key==253?765:key)))SendAction(side,key);}else extraHeld.Remove(identity);
 }
 void SendAction(string side,int key) {
  actions.Enqueue("action,"+(++actionSequence)+","+side+","+key);
  while(actions.Count>32)actions.Dequeue();
  PublishActive(true);
 }
 void PublishActive(bool enabled) {
  string temp=ActivePath+".tmp";
  try {
   string bindings="bindings,1\n";
   foreach(string id in Shortcuts.Keys)bindings+="bind,"+id.Split(':')[1]+"\n";
   File.WriteAllText(temp,activeSession+"\nstate,"+(enabled?"1":"0")+","+(++activePulse)+"\n"+bindings+String.Join("\n",actions.ToArray())+"\n",new UTF8Encoding(false));
   if(File.Exists(ActivePath))File.Replace(temp,ActivePath,null);else File.Move(temp,ActivePath);
  } catch(IOException) { /* Retry a transient reader sharing conflict at the next tick. */ }
 }
 System.Collections.Generic.HashSet<byte> held=new System.Collections.Generic.HashSet<byte>();
 bool BeginVJoy() {
  try {
   if(!vJoyEnabled() || GetVJDStatus(1)!=1 || GetVJDButtonNumber(1)<64)throw new Exception("vJoy device 1 must be free and configured for 64 buttons.");
   if(!AcquireVJD(1))throw new Exception("Cannot acquire vJoy device 1");
   acquired=true;
   if(GetVJDStatus(2)!=1 || GetVJDButtonNumber(2)<24 || !AcquireVJD(2))throw new Exception("vJoy device 2 must be free with 24 buttons.");
   acquiredSecond=true;PublishActive(true);
   aliveTimer=new Timer {Interval=300};aliveTimer.Tick+=(s,e)=>{
    if(!OutFoxForeground()){ReleaseShortcut();ReleaseHeldShift();}
    try {if(File.Exists(StopPath) && File.ReadAllText(StopPath).Trim()==activeSession){Close();return;}}catch(IOException){}
    PublishActive(true);
   };aliveTimer.Start();return true;
  } catch(Exception error) {EndVJoy();if(Environment.GetEnvironmentVariable("B2L_HEADLESS")=="1"){Console.Error.WriteLine(error.ToString());}else{MessageBox.Show(error.Message);}return false;}
 }
 void EndVJoy() {
  ReleaseShortcut();
  ReleaseHeldShift();
  if(!acquired)return;
  if(aliveTimer!=null){aliveTimer.Stop();aliveTimer.Dispose();aliveTimer=null;}
  PublishActive(false);
  if(acquiredSecond){foreach(byte button in secondHeld)SetBtn(false,2,button);secondHeld.Clear();RelinquishVJD(2);acquiredSecond=false;}
  foreach(byte button in held)SetBtn(false,1,button);
  held.Clear();mappedHeld.Clear();extraHeld.Clear();RelinquishVJD(1);acquired=false;
 }
 void Forward(string device,ushort scan,ushort flags) {
  string[] parts=device.Split('#');if(parts.Length<3)return;
  string side,id="HID\\"+parts[1]+"\\"+parts[2];
  if(!Sides.TryGetValue(id,out side))return;
  if(DoubleZeroDevices.Contains(id)) {
   if(scan!=82 || (flags&~1)!=0){doubleZeroPhase[id]=0;ForwardExtra(id,side,scan,flags);return;}
   int phase;long previous;long now=System.Diagnostics.Stopwatch.GetTimestamp();
   doubleZeroPhase.TryGetValue(id,out phase);doubleZeroTime.TryGetValue(id,out previous);
   if((now-previous)/(double)System.Diagnostics.Stopwatch.Frequency>0.2)phase=0;
   bool macroDown=(flags&1)==0;
   if(macroDown!=(phase%2==0))phase=0;
   if(macroDown==(phase%2==0))phase++;
   if(phase==4){
    if(!Shortcuts.ContainsKey(side+":100"))SendAction(side,100);SetMapped(side,100,true);
    Timer release=new Timer {Interval=80};release.Tick+=(s,e)=>{release.Stop();release.Dispose();if(acquired)SetMapped(side,100,false);};release.Start();
    phase=0;Write("{\"type\":\"double-zero\",\"side\":"+Q(side)+"}");
   }
   doubleZeroPhase[id]=phase;doubleZeroTime[id]=now;return;
  }
  int index=-1;
  int[] scans={82,79,80,81,75,76,77,71,72,73,83,28};
  for(int i=0;i<scans.Length;i++)if(scan==scans[i]){index=i;break;}
  if(index<0 || (scan==28 ? (flags&2)==0 : (flags&2)!=0)){ForwardExtra(id,side,scan,flags);return;}
  bool down=(flags&1)==0;
  string identity=side+":"+index;
  if(mappedHeld.Contains(identity)==down)return;
  SetMapped(side,index,down);
  if(down && !Shortcuts.ContainsKey(side+":"+index))SendAction(side,index);
 }
'@
$source=$source.Replace(' StreamWriter writer;',$extra+"`n StreamWriter writer;")
$source=$source.Replace('events=0;Write(', 'events=0;LogShortcutConfiguration();Write(')
$source=$source.Replace('C:\Program Files\vJoy\x64\vJoyInterface.dll',(Join-Path $env:ProgramFiles 'vJoy\x64\vJoyInterface.dll'))
$source=$source.Replace('active=true;start.Enabled=false;', 'active=true;if(!BeginVJoy()){Finish();return;}start.Enabled=false;')
$source=$source.Replace('active=false;timer.Stop();','active=false;timer.Stop();EndVJoy();')
$source=$source.Replace('events++;Write(', 'Forward(device,scan,flags);events++;Write(')
$source=$source.Replace('B2L keypad input diagnostic','B2L keypad dual vJoy test v6')
$source=$source.Replace('start.Click+=(s,e)=>Begin();','start.Click+=(s,e)=>Begin();Shown+=(s,e)=>{if(Environment.GetEnvironmentVariable("B2L_HEADLESS")=="1"){ShowInTaskbar=false;Opacity=0;Hide();}if(StartAutomatically)Begin();};')
$source=$source.Replace('timer.Tick+=(s,e)=>Finish();','timer.Tick+=(s,e)=>{if(!ContinuousMode)Finish();};')
$source=$source.Replace('60000','3600000').Replace('60 seconds','60 minutes').Replace('Start (60 sec)','Start (60 min)')
$source=$source.Replace('Close OutFox. Connect BOTH controllers.','Connect configured controller(s). In music selection: 1=Scores, 3=SP/DP, 9=Options.')
$source=$source.Replace('Click Start, press P1 keypad 1 once, then P2 keypad 1 once.','Click Start, then test the keypad on each configured controller.')
$source=$source.Replace('Recording. P1 keypad 1, then P2 keypad 1. Events: 0','Recording configured keypad(s). Events: 0')
Add-Type -TypeDefinition $source -ReferencedAssemblies System.Windows.Forms,System.Drawing
if($CompileOnly){'Compiled; no input capture or vJoy acquisition started.';exit}
$routeRaw=& python (Join-Path $PSScriptRoot 'keypad_output.py') --export
if($LASTEXITCODE -ne 0){throw 'Invalid keypad output configuration'}
$routes=($routeRaw -join "`n") | ConvertFrom-Json
foreach($route in $routes){
 if($null -ne $route.shortcut){
  $vk=@{Shift=16;'Ctrl+Backspace'=8}[[string]$route.shortcut.key]
  if([string]$route.shortcut.key -cmatch '^F([1-9]|1[0-9]|2[0-4])$'){ $vk=111+[int]$Matches[1] }
  if($null -eq $vk){throw 'Unsupported shortcut key'}
  [B2LKeypadProbe]::AddShortcut([string]$route.side,[int]$route.key,[int]$vk,[bool]$route.shortcut.shift)
 }
 foreach($output in $route.outputs){
 [B2LKeypadProbe]::AddRoute([string]$route.side,[int]$route.key,[uint32]$output.device,[byte]$output.button)
}}
[B2LKeypadProbe]::ContinuousMode=$Continuous.IsPresent
[B2LKeypadProbe]::StartAutomatically=$AutoStart.IsPresent
$runtimeRoot=(Resolve-Path -LiteralPath $OutFoxRoot).Path
$saveRoot=if($env:B2L_SAVE_ROOT){$env:B2L_SAVE_ROOT}else{Join-Path $runtimeRoot 'Save'}
if(!(Test-Path -LiteralPath $saveRoot)){throw 'OutFox Save directory missing'}
[B2LKeypadProbe]::ExpectedExecutable=if($env:B2L_GAME_EXE){$env:B2L_GAME_EXE}else{(& python -X utf8 (Join-Path $PSScriptRoot 'games.py') --describe $runtimeRoot | ConvertFrom-Json).exe}
[B2LKeypadProbe]::ActivePath=Join-Path $saveRoot 'B2L-keypad-active.txt'
[B2LKeypadProbe]::StopPath=Join-Path $saveRoot 'B2L-keypad-stop.txt'
$mapRaw=& python (Join-Path $PSScriptRoot 'keypad_device_map.py')
if($LASTEXITCODE -ne 0){throw 'Keypad identification failed'}
$map=($mapRaw -join "`n") | ConvertFrom-Json
foreach($item in $map){
 [B2LKeypadProbe]::Sides.Add($item.instance,$item.side)
 if($item.kind -eq 'double-zero'){[void][B2LKeypadProbe]::DoubleZeroDevices.Add($item.instance)}
}
$mapRaw | Set-Content (Join-Path $probeRoot 'keypad-vjoy-device-map.json') -Encoding UTF8
& python (Join-Path $PSScriptRoot 'log_retention.py') --before-keypad
[B2LKeypadProbe]::Run((Join-Path $probeRoot ((Get-Date -Format 'yyyyMMdd-HHmmss-fffffff')+'-keypad-vjoy.jsonl')))
