"""Read-only DirectInput enumeration and HID report identities."""
import ctypes as c
from ctypes import wintypes as w
import json
import uuid

GUID = c.c_ubyte * 16
def guid(value): return GUID.from_buffer_copy(uuid.UUID(value).bytes_le)
class Instance(c.Structure):
    _fields_=[('size',w.DWORD),('instance',GUID),('product',GUID),('type',w.DWORD),
              ('name',w.WCHAR*260),('product_name',w.WCHAR*260),('ff',GUID),('usage_page',w.WORD),('usage',w.WORD)]
class PathProperty(c.Structure):
    _fields_=[('size',w.DWORD),('header_size',w.DWORD),('obj',w.DWORD),('how',w.DWORD),('cls',GUID),('path',w.WCHAR*260)]

class HidCaps(c.Structure):
    _fields_=[('usage',w.USHORT),('page',w.USHORT),('input_bytes',w.USHORT),('output_bytes',w.USHORT),('feature_bytes',w.USHORT),('reserved',w.USHORT*17),
              ('links',w.USHORT),('input_buttons',w.USHORT),('input_values',w.USHORT),('input_indices',w.USHORT),('output_buttons',w.USHORT),('output_values',w.USHORT),('output_indices',w.USHORT),('feature_buttons',w.USHORT),('feature_values',w.USHORT),('feature_indices',w.USHORT)]
def method(obj,index,result,*args):
    table=c.cast(obj,c.POINTER(c.POINTER(c.c_void_p))).contents
    return c.WINFUNCTYPE(result,c.c_void_p,*args)(table[index])
def reports(path):
    kernel=c.WinDLL('kernel32',use_last_error=True); hid=c.WinDLL('hid')
    kernel.CreateFileW.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,c.c_void_p,w.DWORD,w.DWORD,w.HANDLE]
    kernel.CreateFileW.restype=w.HANDLE
    kernel.CloseHandle.argtypes=[w.HANDLE]
    hid.HidD_GetPreparsedData.argtypes=[w.HANDLE,c.POINTER(c.c_void_p)]
    hid.HidD_FreePreparsedData.argtypes=[c.c_void_p]
    hid.HidP_GetCaps.argtypes=[c.c_void_p,c.POINTER(HidCaps)]
    hid.HidP_GetCaps.restype=c.c_long
    hid.HidP_GetButtonCaps.argtypes=[c.c_int,c.c_void_p,c.POINTER(w.USHORT),c.c_void_p]
    handle=kernel.CreateFileW(path,0,3,None,3,0,None)
    if handle in (None,c.c_void_p(-1).value): return []
    prep=c.c_void_p()
    try:
        if not hid.HidD_GetPreparsedData(handle,c.byref(prep)): return []
        caps=HidCaps();status=hid.HidP_GetCaps(prep,c.byref(caps))
        if status!=0x110000:raise RuntimeError('HidP_GetCaps: '+hex(status & 0xffffffff))
        # Axis-only collections have no button capabilities. They must still
        # retain their DirectInput position; they are not B2L/vJoy button roles.
        if caps.input_buttons==0:return []
        # HIDP_BUTTON_CAPS is 72 bytes; ReportID is its third byte.
        buf=c.create_string_buffer(72*caps.input_buttons); count=w.USHORT(caps.input_buttons)
        status=hid.HidP_GetButtonCaps(0,buf,c.byref(count),prep)
        if status!=0x110000: raise RuntimeError('HidP_GetButtonCaps: '+hex(status & 0xffffffff))
        return sorted({buf.raw[i*72+2] for i in range(count.value)})
    finally:
        if prep: hid.HidD_FreePreparsedData(prep)
        kernel.CloseHandle(handle)
def inventory():
    kernel=c.WinDLL('kernel32'); kernel.GetModuleHandleW.restype=w.HMODULE
    dll=c.WinDLL('dinput8'); root=c.c_void_p()
    dll.DirectInput8Create.argtypes=[w.HINSTANCE,w.DWORD,c.POINTER(GUID),c.POINTER(c.c_void_p),c.c_void_p]
    hr=dll.DirectInput8Create(kernel.GetModuleHandleW(None),0x800,c.byref(guid('BF798031-483A-4DA2-AA99-5D64ED369700')),c.byref(root),None)
    if hr<0: raise RuntimeError('DirectInput8Create failed')
    result=[]; failures=[]
    callback_type=c.WINFUNCTYPE(w.BOOL,c.POINTER(Instance),c.c_void_p)
    @callback_type
    def callback(ptr,context):
        dev=c.c_void_p()
        try:
            inst=ptr.contents
            hr=method(root,3,c.c_long,c.POINTER(GUID),c.POINTER(c.c_void_p),c.c_void_p)(root,c.byref(inst.instance),c.byref(dev),None)
            if hr<0: raise RuntimeError('CreateDevice failed')
            prop=PathProperty(c.sizeof(PathProperty),16,0,0)
            hr=method(dev,5,c.c_long,c.c_void_p,c.POINTER(PathProperty))(dev,c.c_void_p(12),c.byref(prop))
            if hr<0: raise RuntimeError('GetProperty failed')
            caps=(w.DWORD*11)();caps[0]=c.sizeof(caps)
            hr=method(dev,3,c.c_long,c.c_void_p)(dev,c.byref(caps))
            if hr<0:raise RuntimeError('GetCapabilities failed')
            result.append({'joy':len(result)+1,'name':inst.name,'path':prop.path,
                           'report_ids':reports(prop.path),'instance_guid':str(uuid.UUID(bytes_le=bytes(inst.instance))),
                           'buttons':int(caps[4])})
        except Exception as exc: failures.append(str(exc)); return 0
        finally:
            if dev: method(dev,2,w.ULONG)(dev)
        return 1
    try:
        hr=method(root,4,c.c_long,w.DWORD,callback_type,c.c_void_p,w.DWORD)(root,4,callback,None,1)
        if hr<0 or failures: raise RuntimeError(str(failures) or 'EnumDevices failed')
    finally: method(root,2,w.ULONG)(root)
    return result
if __name__=='__main__': print(json.dumps(inventory(),ensure_ascii=False))
