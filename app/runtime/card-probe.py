"""Passive HINATA HID diagnostic. No commands or configuration writes."""
import os
import ctypes
import json
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
import tkinter as tk
import argparse

parser=argparse.ArgumentParser()
for option in ('active','confirm-only','smoke','delayed','continuous','auto-start'):
    parser.add_argument('--'+option,action='store_true')
parser.add_argument('--outfox-root',default='C:/Games/OutFox 0.5.0 Alpha Win64')
args=parser.parse_args()
outfox_root=Path(args.outfox_root).resolve()
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from games import describe,game_path
target_game=describe(outfox_root)
if not Path(target_game['save']).is_dir():raise RuntimeError('ゲームのSaveフォルダがありません。')

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT.parent))
from log_retention import CappedTextLog,prune
LOG_ROOT=ROOT.parent/'logs'
LOG_ROOT.mkdir(parents=True,exist_ok=True)
sys.path.insert(0, str(ROOT / 'vendor'))
import hid
from card_protocol import decode_card_report, response_body, Presence
import uuid
from native_confirm import deliver
ACTIVE = '--active' in sys.argv
CONFIRM_ONLY = '--confirm-only' in sys.argv

cm = ctypes.WinDLL('cfgmgr32')
cm.CM_Locate_DevNodeW.argtypes = [ctypes.POINTER(ctypes.c_ulong), ctypes.c_wchar_p, ctypes.c_ulong]
cm.CM_Get_Parent.argtypes = [ctypes.POINTER(ctypes.c_ulong), ctypes.c_ulong, ctypes.c_ulong]
cm.CM_Get_Device_IDW.argtypes = [ctypes.c_ulong, ctypes.c_wchar_p, ctypes.c_ulong, ctypes.c_ulong]

def node(instance):
    value = ctypes.c_ulong()
    if cm.CM_Locate_DevNodeW(ctypes.byref(value), instance, 0):
        raise RuntimeError('Device not present: ' + instance)
    return value.value

def parent(value):
    result = ctypes.c_ulong()
    if cm.CM_Get_Parent(ctypes.byref(result), value, 0):
        return None
    return result.value

def instance(value):
    buf = ctypes.create_unicode_buffer(4096)
    if cm.CM_Get_Device_IDW(value, buf, len(buf), 0):
        raise RuntimeError('Cannot read device ID')
    return buf.value

sys.path.insert(0,str(ROOT.parent))
from controller_config import load_anchors
anchors = load_anchors()
hubs = {parent(node(value)): side for side, value in anchors.items()}
if len(hubs) != len(anchors) or None in hubs:
    raise RuntimeError('Controller hubs are not distinct')

def side_for(path):
    parts = path.decode().split('#')
    value = node('HID\\' + parts[1] + '\\' + parts[2])
    for _ in range(12):
        value = parent(value)
        if value in hubs:
            return hubs[value]
        if value is None:
            break
    return None  # A connected but unconfigured controller is intentionally ignored.

devices = hid.enumerate(0xF822, 0)
for device in devices:
    device['side'] = side_for(device['path'])
devices = [d for d in devices if d['side'] in anchors]
readers = [d for d in devices if d['usage_page'] == 1]
if len(readers) != len(anchors) or {d['side'] for d in readers} != set(anchors):
    raise RuntimeError('Every configured controller reader must be identifiable')

window = tk.Tk()
window.title('B2L controller confirmation test' if CONFIRM_ONLY else ('B2L card reader active diagnostic' if ACTIVE else 'B2L card reader passive diagnostic'))
window.geometry('670x270')
instructions=('Click Start, then return to OutFox.\nUse the controller to choose YES on new profile consent.\nOnly a fresh request from OutFox can send Enter.\nCard reading is disabled in this test.' if CONFIRM_ONLY else 'Close HINATA Go / other reader software.\nClick Start. Hold ONE card over a configured reader for 2 seconds, remove it,\nthen test the other configured reader if present.\nNo reader settings or card data are written.')
tk.Label(window, text=instructions, justify='left').pack(padx=15, pady=15)
status = tk.StringVar(value='Ready. Not recording.')
tk.Label(window, textvariable=status).pack(pady=8)
stop_event = threading.Event()
lock = threading.Lock()
counts = {'P1': 0, 'P2': 0}
errors = []
failed_sides = set()
reader_states = {side:'initializing' for side in anchors}
presence_by_side = {side:Presence() for side in anchors}
threads = []
writer = None
started = False
deadline = 0
session=uuid.uuid4().hex
pulse=0
sequence=0
events=[]
bridge_path=Path(target_game['save'])/'B2L-card-probe.txt'
publish_lock=threading.Lock()
last_publish=0

def publish(active):
    global pulse,last_publish
    with publish_lock:
        if active and time.monotonic()-last_publish<0.15:
            return
        last_publish=time.monotonic()
        pulse+=1
        with lock:
            active=active and (CONFIRM_ONLY or any(v=='ready' for v in reader_states.values()))
            states='\n'.join('reader,'+side+','+value for side,value in reader_states.items())
            raw=session+'\nstate,'+str(int(active))+','+str(pulse)+'\nreaders,'+str(len(anchors))+'\n'+states+'\nclock,'+str(int(time.time()))+'\n'+'\n'.join(events[-128:])+'\n'
        temp=bridge_path.with_suffix('.tmp')
        temp.write_text(raw,encoding='utf-8',newline='\n')
        try:
            temp.replace(bridge_path)
        except PermissionError:
            # OutFox may briefly hold the destination without delete sharing.
            # Keep queued events and retry on the next heartbeat, never stop HID I/O.
            return

def emit(side,kind,card):
    global sequence
    with lock:
        sequence+=1
        events.append(','.join((str(sequence),side,kind,card['technology'],card['id'])))
    log({'type':'presence','side':side,'kind':kind,**card})

def confirmations():
    path=bridge_path.with_name('B2L-confirm-request.txt')
    seen=None
    while not stop_event.wait(0.03):
        try:
            publish(True)
            raw=path.read_text(encoding='utf-8')
            if raw==seen:
                continue
            seen=raw
            if not raw.startswith(session+','):
                continue
            token=deliver(raw,session,target_game['exe'])
            log({'type':'native-confirm','token':token,'sent':True})
        except FileNotFoundError:
            pass
        except Exception as error:
            log({'type':'native-confirm','sent':False,'error':str(error)})

def scan_once(handle,output,side,technology,command=None):
    payload=bytes([0xD4,0x4A,1,0]) if technology==0 else bytes([0xD4,0x4A,1,1,0,0xFF,0xFF,1,0])
    if command is not None:
        payload=bytes([0xD4])+command
    command_id=payload[1]
    log({'type':'request','side':side,'command':hex(command_id)})
    frame=bytes([0,0,0xFF,len(payload),(-len(payload))&255])+payload+bytes([(-sum(payload))&255,0])
    packet=bytes([1,0xE2])+frame
    output.write(packet+bytes(64-len(packet)))
    until=time.monotonic()+2
    while time.monotonic()<until and not stop_event.is_set():
        data=handle.read(64,50)
        if not data:
            continue
        with lock:
            counts[side]+=1
        log({'type':'report','side':side,'data':bytes(data).hex()})
        publish(not stop_event.is_set())
        body=response_body(data)
        if command is not None and body is not None and body[:2]==bytes([0xD5,command[0]+1]):
            return body.hex()
        if command is None and body is not None and body[:2]==b'\xd5\x4b':
            if len(body)<3 or body[2] not in (0,1):
                raise RuntimeError('Invalid card count')
            card=decode_card_report(data)
            if body[2]==1 and card is None:
                raise RuntimeError('Unsupported card response')
            return card
    if stop_event.is_set():
        return None
    raise RuntimeError('PN532 command '+hex(command_id)+' timed out; stopped to avoid mixing replies')

def log(item):
    if args.continuous and item.get('type') in ('report','request'):
        return
    with lock:
        writer.write(json.dumps({'time': datetime.now().isoformat(), **item}) + '\n')
        writer.flush()

def read_once(device,endpoints):
    handle = hid.device()
    output = None
    try:
        handle.open_path(device['path'])
        if ACTIVE:
            candidates=[d for d in endpoints if d['side']==device['side'] and d['usage_page']==6]
            if len(candidates)!=1:
                raise RuntimeError('Ambiguous write interface')
            output=hid.device()
            output.open_path(candidates[0]['path'])
        log({'type': 'opened', 'side': device['side'], 'usage_page': device['usage_page']})
        if output:
            # Let Windows arm HID input before sending the first request.
            handle.read(64,100)
            if '--transport-smoke' in sys.argv:
                answer=scan_once(handle,output,device['side'],0,bytes([2]))
                log({'type':'pn532-version','side':device['side'],'response':answer})
                return
            # A different PN532 command also terminates an earlier outstanding detection.
            for attempt in range(3):
                try:
                    version=scan_once(handle,output,device['side'],0,bytes([2]))
                    break
                except RuntimeError:
                    log({'type':'init-retry','side':device['side'],'attempt':attempt+1})
                    if attempt==2:
                        raise
                    stop_event.wait(0.2)
            if stop_event.is_set():return
            log({'type':'pn532-version','side':device['side'],'response':version})
            # Volatile PN532 RF retries: avoid infinite InListPassiveTarget when no card.
            scan_once(handle,output,device['side'],0,bytes([0x32,5,0xFF,1,1]))
            if stop_event.is_set():return
            with lock:reader_states[device['side']]='ready'
            publish(True)
            presence=presence_by_side[device['side']]
            recoveries=0
            while not stop_event.is_set():
                cards=[]
                try:
                    for technology in (0,1):
                        if stop_event.is_set():
                            break
                        card=scan_once(handle,output,device['side'],technology)
                        if card:
                            cards.append(card)
                except RuntimeError as error:
                    if stop_event.is_set():
                        break
                    recoveries+=1
                    log({'type':'recovery','side':device['side'],'attempt':recoveries,'reason':str(error)})
                    if recoveries>3:
                        raise
                    # A different PN532 command terminates an outstanding detection;
                    # discard this incomplete round instead of declaring removal.
                    for retry in range(3):
                        try:
                            scan_once(handle,output,device['side'],0,bytes([2]))
                            scan_once(handle,output,device['side'],0,bytes([0x32,5,0xFF,1,1]))
                            break
                        except RuntimeError:
                            log({'type':'recovery-retry','side':device['side'],'attempt':retry+1})
                            if retry==2:
                                raise
                            stop_event.wait(0.2)
                    continue
                recoveries=0
                if not stop_event.is_set():
                    for kind,card in presence.update(cards):
                        emit(device['side'],kind,card)
                stop_event.wait(0.15)
            return
        next_poll=0
        technology=0
        if output:
            output.write(bytes([1,1])+bytes(62))
        while not stop_event.is_set():
            if output and time.monotonic()>=next_poll:
                # PN532 InListPassiveTarget: alternate ISO14443A and FeliCa.
                payload=bytes([0xD4,0x4A,1,0]) if technology==0 else bytes([0xD4,0x4A,1,1,0,0xFF,0xFF,1,0])
                frame=bytes([0,0,0xFF,len(payload),(-len(payload))&255])+payload+bytes([(-sum(payload))&255,0])
                packet=bytes([1,0xE2])+frame
                output.write(packet+bytes(64-len(packet)))
                log({'type':'poll','side':device['side'],'technology':'ISO14443A' if technology==0 else 'FeliCa'})
                technology=1-technology
                next_poll=time.monotonic()+1.5
            data = handle.read(64, 50)
            if data:
                with lock:
                    counts[device['side']] += 1
                log({'type': 'report', 'side': device['side'], 'usage_page': device['usage_page'], 'data': bytes(data).hex()})
                card=decode_card_report(data)
                if card:
                    log({'type':'card','side':device['side'],**card})
    except Exception as error:
        with lock:
            if len(errors)<32:errors.append(str(error))
        log({'type': 'error', 'side': device['side'], 'error': str(error)})
        raise
    finally:
        with lock:reader_states[device['side']]='stopped' if stop_event.is_set() else 'reconnecting'
        if output:
            output.close()
        handle.close()

def read(device):
    side=device['side'];attempt=0
    while not stop_event.is_set():
        try:
            fresh_hubs={parent(node(anchors[side])):side}
            if None in fresh_hubs:raise RuntimeError('Controller hub unavailable')
            endpoints=[]
            for item in hid.enumerate(0xF822,0):
                parts=item['path'].decode().split('#');value=node('HID\\'+parts[1]+'\\'+parts[2])
                for _ in range(12):
                    value=parent(value)
                    if value in fresh_hubs:
                        item['side']=fresh_hubs[value]
                        if item['side']==side:endpoints.append(item)
                        break
                    if value is None:break
            inputs=[item for item in endpoints if item['usage_page']==1]
            if len(inputs)!=1:raise RuntimeError('Reader input is missing or ambiguous')
            read_once(inputs[0],endpoints)
            return
        except Exception as error:
            if stop_event.is_set():return
            attempt+=1
            with lock:reader_states[side]='reconnecting'
            log({'type':'reopen','side':side,'attempt':attempt,'reason':str(error)})
            publish(True)
            if not args.continuous:return
            stop_event.wait(min(5,attempt))

def start():
    global writer, started, deadline
    if started:
        return
    started = True
    start_button.config(state='disabled')
    log_path=LOG_ROOT / (datetime.now().strftime('%Y%m%d-%H%M%S-%f') + '-card-passive.jsonl')
    writer=CappedTextLog(log_path)
    prune(LOG_ROOT,'*-card-passive.jsonl',protected=(log_path,))
    log({'type': 'start', 'devices': [{**d, 'path': d['path'].decode()} for d in devices]})
    deadline = time.monotonic() + 600
    if args.continuous:
        deadline=float('inf')
    if '--smoke' in sys.argv:
        deadline=time.monotonic()+8
    publish(True)
    thread=threading.Thread(target=confirmations,daemon=True)
    threads.append(thread)
    thread.start()
    for device in devices:
        if CONFIRM_ONLY:
            continue
        if device['usage_page']==6 or (ACTIVE and device['usage_page']!=1):
            continue
        thread = threading.Thread(target=read, args=(device,), daemon=True)
        threads.append(thread)
        thread.start()

def close():
    stop_event.set()
    for thread in threads:
        thread.join(timeout=3)
    if writer:
        publish(False)
        log({'type': 'stop', 'counts': counts, 'errors': errors})
        writer.close()
    window.destroy()

def tick():
    token=os.environ.get('B2L_SESSION_TOKEN')
    stop_path=Path(target_game['save'])/'B2L-session-stop.txt'
    if token and stop_path.exists():
        try:
            if stop_path.read_text(encoding='utf-8').strip()==token:close();return
        except OSError:pass
    if started:
        publish(not stop_event.is_set())
        status.set('Recording: P1 reports %d / P2 reports %d / errors %d' % (counts['P1'], counts['P2'], len(errors)))
        if time.monotonic() >= deadline:
            close()
            return
    window.after(200, tick)

start_button = tk.Button(window, text='Start (10 min)', command=start)
start_button.pack(pady=5)
tk.Button(window, text='Stop / Close', command=close).pack(pady=5)
window.protocol('WM_DELETE_WINDOW', close)
tick()
if '--smoke' in sys.argv:
    window.after(15000 if '--delayed' in sys.argv else 100,start)
elif args.auto_start:
    window.after(100,start)
if os.environ.get('B2L_HEADLESS')=='1':window.withdraw()
window.mainloop()
