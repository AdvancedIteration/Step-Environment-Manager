"""Windows font and native icon checks using the bundled runtime, no installs."""
import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]))
from launch_setup import configure_tk_runtime
configure_tk_runtime()
import desktop_presentation as desktop

@unittest.skipUnless(sys.platform=='win32','Windows presentation APIs')
class DesktopPresentation(unittest.TestCase):
    def test_bundled_fonts_and_native_icon_sizes(self):
        desktop.prepare()
        import tkinter as tk
        import setup_i18n as i18n
        import ctypes
        from ctypes import wintypes
        window=tk.Tk();previous=i18n.language()
        try:
            for lang in ('ja','ko','en'):
                i18n.set_language(lang)
                status=i18n.font_status(window)
                self.assertTrue(status['matched'],status)
            self.assertTrue(all(r['registered_faces']>0 for r in status['registrations']),status)
            window.update();desktop.apply_icon(window)
            class IconInfo(ctypes.Structure):
                _fields_=[('fIcon',wintypes.BOOL),('xHotspot',wintypes.DWORD),('yHotspot',wintypes.DWORD),('hbmMask',wintypes.HBITMAP),('hbmColor',wintypes.HBITMAP)]
            class Bitmap(ctypes.Structure):
                _fields_=[('bmType',wintypes.LONG),('bmWidth',wintypes.LONG),('bmHeight',wintypes.LONG),('bmWidthBytes',wintypes.LONG),('bmPlanes',wintypes.WORD),('bmBitsPixel',wintypes.WORD),('bmBits',ctypes.c_void_p)]
            user=ctypes.WinDLL('user32');gdi=ctypes.WinDLL('gdi32')
            user.GetIconInfo.argtypes=[wintypes.HICON,ctypes.POINTER(IconInfo)]
            gdi.GetObjectW.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p]
            gdi.DeleteObject.argtypes=[wintypes.HANDLE]
            self.assertGreaterEqual(len(desktop._icon_handles),2)
            for size,handle in desktop._icon_handles.items():
                self.assertTrue(handle)
                info=IconInfo();self.assertTrue(user.GetIconInfo(handle,ctypes.byref(info)))
                try:
                    bitmap=Bitmap();self.assertTrue(gdi.GetObjectW(info.hbmColor,ctypes.sizeof(bitmap),ctypes.byref(bitmap)))
                    self.assertEqual((bitmap.bmWidth,bitmap.bmHeight),(size,size))
                finally:
                    gdi.DeleteObject(info.hbmMask);gdi.DeleteObject(info.hbmColor)
        finally:
            i18n.set_language(previous);window.destroy()

if __name__=='__main__':unittest.main()
