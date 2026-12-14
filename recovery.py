"""Offline encrypted database exports and restoration. Keep keys separate from exports."""
import argparse, os, sqlite3, tempfile
from pathlib import Path
from cryptography.fernet import Fernet

def snapshot(src,dest):
 with sqlite3.connect(str(src)) as a, sqlite3.connect(str(dest)) as b:
  a.backup(b)
  if b.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise ValueError('Integrity failure')
def write_new(path,data):
 with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f: f.write(data)
def export(src,dest,key):
 if not src.is_file(): raise ValueError('Missing source database')
 with tempfile.TemporaryDirectory(dir=src.parent) as d:
  p=Path(d)/'snapshot'; snapshot(src,p); write_new(dest,Fernet(key).encrypt(p.read_bytes()))
def restore(src,dest,key):
 data=Fernet(key).decrypt(src.read_bytes())
 with tempfile.TemporaryDirectory(dir=dest.parent) as d:
  p=Path(d)/'snapshot'; write_new(p,data)
  with sqlite3.connect(p) as c:
   if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise ValueError('Integrity failure')
  write_new(dest,data)
def main():
 p=argparse.ArgumentParser(); p.add_argument('action',choices=['key','export','restore']); p.add_argument('key',type=Path); p.add_argument('source',type=Path,nargs='?'); p.add_argument('destination',type=Path,nargs='?'); a=p.parse_args()
 if a.action=='key': write_new(a.key,Fernet.generate_key()); return
 if not a.source or not a.destination: p.error('Source and destination required')
 (export if a.action=='export' else restore)(a.source,a.destination,a.key.read_bytes())
if __name__=='__main__': main()
