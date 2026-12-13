from pathlib import Path
import sqlite3

def decode(src,expected):
 out=bytearray();i=0
 while i<len(src):
  token=src[i];i+=1;length=token>>4
  if length==15:
   while True:
    n=src[i];i+=1;length+=n
    if n!=255:break
  out.extend(src[i:i+length]);i+=length
  if i==len(src):break
  offset=int.from_bytes(src[i:i+2],'little');i+=2;assert 0<offset<=len(out)
  length=(token&15)+4
  if token&15==15:
   while True:
    n=src[i];i+=1;length+=n
    if n!=255:break
  for _ in range(length):out.append(out[-offset])
 assert len(out)==expected,(len(out),expected)
 return bytes(out)
