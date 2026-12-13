param([switch]$CompileOnly, [switch]$InventoryOnly)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
$source = @'
using System;
using System.IO;
using System.Text;
using System.Runtime.InteropServices;
using System.Windows.Forms;
public class B2LKeypadProbe : Form {
 [StructLayout(LayoutKind.Sequential)] struct RID { public ushort page, usage; public uint flags; public IntPtr target; }
 [StructLayout(LayoutKind.Sequential)] struct Header { public uint type,size; public IntPtr device,param; }
 [StructLayout(LayoutKind.Sequential)] struct DeviceList { public IntPtr device; public uint type; }
 [DllImport("user32.dll")] static extern uint GetRawInputDeviceList([In,Out] DeviceList[] devices,ref uint count,uint size);
 [DllImport("user32.dll", SetLastError=true)] static extern bool RegisterRawInputDevices(RID[] r,uint n,uint size);
 [DllImport("user32.dll")] static extern uint GetRawInputData(IntPtr h,uint cmd,IntPtr data,ref uint size,uint header);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern uint GetRawInputDeviceInfo(IntPtr h,uint cmd,StringBuilder data,ref uint size);
 StreamWriter writer; Label status; Button start; Timer timer; bool active; int events,notifications,keyboards,errors; string path;
 public static uint[] InventoryCounts() {
  uint count=0,size=(uint)Marshal.SizeOf(typeof(DeviceList));GetRawInputDeviceList(null,ref count,size);
  var devices=new DeviceList[count];uint result=GetRawInputDeviceList(devices,ref count,size);
  if(result==uint.MaxValue)throw new InvalidOperationException("Raw Input inventory failed");
  uint[] counts=new uint[3];foreach(var device in devices)if(device.type<3)counts[device.type]++;
  return counts;
 }
 public B2LKeypadProbe(string file) {
  path=file; Text="B2L keypad input diagnostic"; Width=650; Height=260;
  var info=new Label {Left=20,Top=15,Width=600,Height=80,Text="Close OutFox. Connect BOTH controllers.\nClick Start, press P1 keypad 1 once, then P2 keypad 1 once.\nOnly VID_30FA / PID_2350 keypad events are recorded.\nStops automatically after 60 seconds, or when this window closes."};
  start=new Button {Left=20,Top=110,Width=140,Text="Start (60 sec)"};
  var stop=new Button {Left=180,Top=110,Width=140,Text="Stop / Close"};
  status=new Label {Left=20,Top=155,Width=600,Height=50,Text="Ready. Recording has NOT started."};
  Controls.AddRange(new Control[]{info,start,stop,status}); start.Click+=(s,e)=>Begin(); stop.Click+=(s,e)=>Close();
  timer=new Timer {Interval=60000}; timer.Tick+=(s,e)=>Finish();
 }
 void Write(string json) { if(writer.BaseStream.Position+Encoding.UTF8.GetByteCount(json)+2>4194304){writer.Flush();writer.BaseStream.SetLength(0);writer.BaseStream.Position=0;} writer.WriteLine(json); writer.Flush(); }
 static string Q(string s) {return "\""+s.Replace("\\","\\\\").Replace("\"","\\\"")+"\"";}
 void Begin() {
  writer=new StreamWriter(path,false,new UTF8Encoding(false));
  RID[] r={new RID {page=1,usage=6,flags=0x100,target=Handle}};
  if(!RegisterRawInputDevices(r,1,(uint)Marshal.SizeOf(typeof(RID)))) {writer.Dispose();writer=null;MessageBox.Show("Raw Input registration failed: "+Marshal.GetLastWin32Error());return;}
  active=true;start.Enabled=false;events=0;Write("{\"type\":\"start\",\"time\":"+Q(DateTimeOffset.Now.ToString("o"))+"}");
  uint dc=0, ds=(uint)Marshal.SizeOf(typeof(DeviceList));
  GetRawInputDeviceList(null,ref dc,ds);
  DeviceList[] devices=new DeviceList[dc];
  uint found=GetRawInputDeviceList(devices,ref dc,ds);
  Write("{\"type\":\"inventory\",\"deviceCount\":"+dc+",\"result\":"+found+"}");
  if(found!=uint.MaxValue)foreach(DeviceList item in devices) {
   uint nc=0;GetRawInputDeviceInfo(item.device,0x20000007,null,ref nc);
   if(nc>0 && nc<32768) {
    var nb=new StringBuilder((int)nc+1);GetRawInputDeviceInfo(item.device,0x20000007,nb,ref nc);
    string np=nb.ToString().ToUpperInvariant();
    if(np.Contains("VID_30FA&PID_2350"))Write("{\"type\":\"keypadDevice\",\"device\":"+Q(np)+",\"rawType\":"+item.type+"}");
   }
  }
  timer.Start();status.Text="Recording. P1 keypad 1, then P2 keypad 1. Events: 0";
 }
 void Finish() {
  if(!active)return; active=false;timer.Stop();
  RID[] r={new RID {page=1,usage=6,flags=1,target=IntPtr.Zero}};
  RegisterRawInputDevices(r,1,(uint)Marshal.SizeOf(typeof(RID)));
  Write("{\"type\":\"stop\",\"events\":"+events+",\"notifications\":"+notifications+",\"keyboardNotifications\":"+keyboards+",\"errors\":"+errors+",\"time\":"+Q(DateTimeOffset.Now.ToString("o"))+"}");writer.Dispose();writer=null;
  status.Text="Stopped. Events: "+events+". Close this window and report done.";
 }
 protected override void OnFormClosed(FormClosedEventArgs e) {Finish();timer.Dispose();base.OnFormClosed(e);}
 protected override bool ProcessCmdKey(ref Message msg, Keys keyData) {
  if((keyData & Keys.KeyCode)==Keys.Enter || (keyData & Keys.KeyCode)==Keys.Space)return true;
  return base.ProcessCmdKey(ref msg,keyData);
 }
 protected override void WndProc(ref Message m) {
  if(active && m.Msg==0xFF) {
   notifications++;
   uint size=0,hs=(uint)Marshal.SizeOf(typeof(Header));
   GetRawInputData(m.LParam,0x10000003,IntPtr.Zero,ref size,hs);
   if(size>=hs+16 && size<65536) {
    IntPtr data=Marshal.AllocHGlobal((int)size);
    try {
     if(GetRawInputData(m.LParam,0x10000003,data,ref size,hs)==size) {
      Header h=(Header)Marshal.PtrToStructure(data,typeof(Header));
      if(h.type==1)keyboards++;
      uint count=0;GetRawInputDeviceInfo(h.device,0x20000007,null,ref count);
      if(h.type==1 && count>0 && count<32768) {
       var name=new StringBuilder((int)count+1);GetRawInputDeviceInfo(h.device,0x20000007,name,ref count);
       string device=name.ToString().ToUpperInvariant();
       if(device.Contains("VID_30FA&PID_2350")) {
        int at=(int)hs;ushort scan=(ushort)Marshal.ReadInt16(data,at),flags=(ushort)Marshal.ReadInt16(data,at+2),vk=(ushort)Marshal.ReadInt16(data,at+6);
        events++;Write("{\"type\":\"key\",\"time\":"+Q(DateTimeOffset.Now.ToString("o"))+",\"device\":"+Q(device)+",\"scan\":"+scan+",\"flags\":"+flags+",\"vk\":"+vk+",\"down\":"+((flags&1)==0?"true":"false")+"}");
        status.Text="Recording. Events: "+events+". Last: "+((flags&1)==0?"DOWN":"UP")+" VK "+vk;
       }
      }
     } else {errors++;}
    } finally {Marshal.FreeHGlobal(data);}
   }
  }
  base.WndProc(ref m);
 }
 public static void Run(string path) {Application.EnableVisualStyles();Application.Run(new B2LKeypadProbe(path));}
}
'@
Add-Type -TypeDefinition $source -ReferencedAssemblies System.Windows.Forms,System.Drawing
if ($InventoryOnly) {
    $probeCounts = [B2LKeypadProbe]::InventoryCounts()
    [pscustomobject]@{Mouse=$probeCounts[0];Keyboard=$probeCounts[1];OtherHid=$probeCounts[2]} | ConvertTo-Json
    exit
}
if ($CompileOnly) { Write-Output 'Compiled successfully. Input registration was NOT started.'; exit }
$probeLog = Join-Path $PSScriptRoot ((Get-Date -Format 'yyyyMMdd-HHmmss') + '-keypad-rawinput.jsonl')
[B2LKeypadProbe]::Run($probeLog)
