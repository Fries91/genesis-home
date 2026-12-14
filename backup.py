import sqlite3, os, time
from pathlib import Path
src=Path(os.environ.get('GENESIS_DB','/var/lib/genesis/memory.sqlite3'))
folder=src.parent/'backups'; folder.mkdir(exist_ok=True)
if not src.is_file(): raise SystemExit('Missing database')
name=folder/(time.strftime('%Y%m%d-%H%M%S',time.gmtime())+'.sqlite3')
tmp=name.with_suffix('.tmp')
with sqlite3.connect(str(src)) as a, sqlite3.connect(str(tmp)) as b:
 a.backup(b)
 if b.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise RuntimeError('Backup integrity failure')
os.replace(tmp,name); name.chmod(0o600)
for p in sorted(folder.glob('*.sqlite3'))[:-14]: p.unlink()
print(name)

# Optional encrypted second copy, using a separately provisioned key.
key=os.environ.get('GENESIS_BACKUP_KEY_FILE')
if key:
 from recovery import export
 export(src,name.with_suffix('.fernet'),Path(key).read_bytes())
 for p in sorted(folder.glob('*.fernet'))[:-14]: p.unlink()
