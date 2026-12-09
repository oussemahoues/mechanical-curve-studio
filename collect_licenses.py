"""Copy redistribution notices from installed package metadata and CPython."""
from importlib import metadata
from pathlib import Path
import re
import shutil
import sys


def main(dest):
    dest=Path(dest); dest.mkdir(parents=True,exist_ok=True)
    index=[]
    for d in metadata.distributions():
        name=d.metadata.get('Name','unknown')
        safe=re.sub(r'[^A-Za-z0-9_.-]','_',name)
        if safe in ('','.','..'): continue
        folder=dest/safe
        count=0
        for entry in d.files or ():
            parts=tuple(entry.parts)
            basename=entry.name.lower()
            if not (any(x.lower()=='licenses' for x in parts) or basename.startswith(('license','licence','copying','notice','copyright'))): continue
            if any(x in ('..','.') for x in parts) or entry.is_absolute(): continue
            src=Path(d.locate_file(entry))
            if not src.is_file(): continue
            target=folder.joinpath(*parts)
            target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(src,target); count+=1
        if not count:
            folder.mkdir(parents=True,exist_ok=True)
            (folder/'METADATA-LICENSE.txt').write_text(str(d.metadata.get('License-Expression') or d.metadata.get('License') or 'No license text found in wheel metadata; inspect upstream terms before redistribution.'),encoding='utf-8')
        index.append(f'{name} {d.version}: {count} license/notice files copied')
    for name in ('LICENSE.txt','LICENSE','LICENCE.txt'):
        src=Path(sys.base_prefix)/name
        if src.is_file():
            shutil.copy2(src,dest/('CPython-'+name)); break
    else:
        index.append('CPython license file not found in base installation; review redistribution terms.')
    (dest/'INDEX.txt').write_text('\n'.join(sorted(index))+'\n',encoding='utf-8')
    print(f'License index: {dest/"INDEX.txt"}')


if __name__=='__main__': main(sys.argv[1])
