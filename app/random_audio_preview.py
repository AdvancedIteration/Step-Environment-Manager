"""Render a standalone PCM preview from the SSC sample interval (Windows)."""
import ctypes as c
from pathlib import Path
import math

LIBRARY=Path(__file__).parent/'runtime/random-audio/decoder/libsndfile_x64.dll'
class Info(c.Structure):
 _fields_=[('frames',c.c_int64),('samplerate',c.c_int),('channels',c.c_int),('format',c.c_int),('sections',c.c_int),('seekable',c.c_int)]

def decoder():
 lib=c.CDLL(str(LIBRARY.resolve()))
 lib.sf_wchar_open.argtypes=[c.c_wchar_p,c.c_int,c.POINTER(Info)];lib.sf_wchar_open.restype=c.c_void_p
 lib.sf_seek.argtypes=[c.c_void_p,c.c_int64,c.c_int];lib.sf_seek.restype=c.c_int64
 for name in ('sf_readf_short','sf_writef_short'):
  fn=getattr(lib,name);fn.argtypes=[c.c_void_p,c.POINTER(c.c_short),c.c_int64];fn.restype=c.c_int64
 lib.sf_readf_float.argtypes=[c.c_void_p,c.POINTER(c.c_float),c.c_int64];lib.sf_readf_float.restype=c.c_int64
 lib.sf_close.argtypes=[c.c_void_p];lib.sf_close.restype=c.c_int
 lib.sf_strerror.argtypes=[c.c_void_p];lib.sf_strerror.restype=c.c_char_p
 return lib

def render(source,destination,start,length):
 if not math.isfinite(start)or not math.isfinite(length)or start<0 or length<=0:raise ValueError('試聴の開始位置・長さが不正です。')
 lib=decoder();info=Info();source_handle=lib.sf_wchar_open(str(Path(source).resolve()),0x10,c.byref(info));target_handle=None
 if not source_handle:raise ValueError('試聴用音源を読み込めません：'+str(source))
 try:
  offset=round(start*info.samplerate);frames=min(round(length*info.samplerate),info.frames-offset)
  if not 0<frames or not 0<info.channels<=32 or info.samplerate<=0:raise ValueError('試聴区間が音源の範囲外です。')
  if lib.sf_seek(source_handle,offset,0)!=offset:raise ValueError('試聴開始位置へ移動できません。')
  floats=(c.c_float*(16384*info.channels))();read=0;peak=0.0
  while read<frames:
   got=lib.sf_readf_float(source_handle,floats,min(16384,frames-read))
   if got<=0:raise ValueError('試聴用音源の読み込みが途中で終了しました。')
   for i in range(got*info.channels):
    value=float(floats[i])
    if not math.isfinite(value):raise ValueError('試聴用音源に不正な値があります。')
    peak=max(peak,abs(value))
   read+=got
  gain=0.98/peak if peak>1.0 else 1.0
  if lib.sf_seek(source_handle,offset,0)!=offset:raise ValueError('試聴開始位置へ移動できません。')
  out=Info(0,info.samplerate,info.channels,0x010002,0,0)
  target_handle=lib.sf_wchar_open(str(Path(destination).resolve()),0x20,c.byref(out))
  if not target_handle:raise ValueError('試聴用ファイルを作成できません。')
  buffer=(c.c_short*(16384*info.channels))();written=0
  while written<frames:
   got=lib.sf_readf_float(source_handle,floats,min(16384,frames-written))
   if got<=0:raise ValueError('試聴用音源の読み込みが途中で終了しました。')
   for i in range(got*info.channels):buffer[i]=max(-32768,min(32767,round(float(floats[i])*gain*32768)))
   if lib.sf_writef_short(target_handle,buffer,got)!=got:raise ValueError('試聴用音源を書き込めません。')
   written+=got
  return dict(start=start,frames=written,samplerate=info.samplerate,channels=info.channels,peak=peak,gain=gain)
 finally:
  if target_handle:lib.sf_close(target_handle)
  lib.sf_close(source_handle)
