#!/usr/bin/env python3
"""Build a portable Windows x64 directory with a bundled Python runtime."""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import venv
import zipfile
from studio import __version__

ROOT=Path(__file__).resolve().parent


def run(cmd, *, cwd=ROOT, env=None, logfile=None, timeout=None):
    cmd=list(map(str,cmd))
    print('+ '+subprocess.list2cmdline(cmd),flush=True)
    if logfile is None:
        subprocess.run(cmd,cwd=cwd,env=env,check=True,timeout=timeout)
        return
    with Path(logfile).open('w',encoding='utf-8') as log:
        # Keep full logs while avoiding locale-specific decoding errors.
        with subprocess.Popen(cmd,cwd=cwd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                              text=True,encoding='utf-8',errors='replace') as proc:
            for line in proc.stdout:
                log.write(line); log.flush()
                try:
                    print(line,end='',flush=True)
                except UnicodeEncodeError:
                    print(line.encode('ascii','backslashreplace').decode('ascii'),end='',flush=True)
            rc=proc.wait()
            if rc:
                raise subprocess.CalledProcessError(rc,cmd)


def check_host():
    if os.name!='nt' or platform.machine().lower() not in ('amd64','x86_64') or struct.calcsize('P')!=8:
        raise RuntimeError('Windows x64 CPython is required to produce the Windows executable. PyInstaller is not a cross-compiler.')
    if platform.python_implementation()!='CPython' or not (3,10)<=sys.version_info[:2]<=(3,14):
        raise RuntimeError('Use 64-bit CPython 3.10-3.14; 3.12 is recommended.')


def clean_env():
    env=os.environ.copy()
    for key in list(env):
        if key.upper().startswith('PYTHON') or key.upper() in ('VIRTUAL_ENV','CONDA_PREFIX','MPLCONFIGDIR','MPLBACKEND'):
            env.pop(key,None)
    env['PYTHONUTF8']='1'
    return env


def sha256(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):
            h.update(block)
    return h.hexdigest()


def write_manifest(folder):
    manifest=folder/'SHA256SUMS.txt'
    paths=sorted(p for p in folder.rglob('*') if p.is_file() and p!=manifest)
    manifest.write_text(''.join(f'{sha256(p)}  {p.relative_to(folder).as_posix()}\n' for p in paths),encoding='utf-8')


def verify_pe(p):
    with p.open('rb') as f:
        if f.read(2)!=b'MZ': raise RuntimeError('Missing PE signature')
        f.seek(0x3c); offset=struct.unpack('<I',f.read(4))[0]; f.seek(offset)
        if f.read(4)!=b'PE\0\0' or struct.unpack('<H',f.read(2))[0]!=0x8664:
            raise RuntimeError('Output executable is not Windows x64')


def build(args):
    check_host()
    base=ROOT/'.standalone-build'
    base.mkdir(exist_ok=True)
    stamp=dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d-%H%M%S')
    # A separate build directory on every attempt; no existing installation or
    # user outputs are modified. Failed runs retain their logs for diagnosis.
    job=Path(tempfile.mkdtemp(prefix=stamp+'-',dir=base))
    logdir=job/'logs'; logdir.mkdir()
    release_root=ROOT/'release'; release_root.mkdir(exist_ok=True)
    target=release_root/f'MechanicalCurveStudio-{__version__}-win-x64-{job.name}.zip'
    env=clean_env()
    env['MPLCONFIGDIR']=str(job/'mpl-cache')
    print(f'Build directory: {job}',flush=True)
    try:
        venv_path=job/'venv'
        venv.EnvBuilder(with_pip=True).create(venv_path)
        python=venv_path/'Scripts'/'python.exe'
        run([python,'-m','pip','install','--disable-pip-version-check','--only-binary=:all:',
             '-r',ROOT/'requirements.txt','-r',ROOT/'requirements-build.txt'],env=env,logfile=logdir/'01-dependencies.txt')
        run([python,'-m','pip','check'],env=env,logfile=logdir/'02-pip-check.txt')
        lock=subprocess.check_output([str(python),'-m','pip','freeze','--all'],cwd=ROOT,env=env,text=True,encoding='utf-8',errors='replace')
        (logdir/'resolved-dependencies.txt').write_text(lock,encoding='utf-8')
        run([python,'-m','unittest','discover','-s','tests','-v'],env=env,logfile=logdir/'03-regression.txt')
        run([python,ROOT/'standalone.py','--self-test'],env=env,logfile=logdir/'04-source-selftest.txt')
        run([python,'-m','PyInstaller','--noconfirm','--clean','--distpath',job/'dist','--workpath',job/'work',
             ROOT/'MechanicalCurveStudio.spec'],env=env,logfile=logdir/'05-pyinstaller.txt')
        dist=job/'dist'/'MechanicalCurveStudio'; exe=dist/'MechanicalCurveStudio.exe'
        if not exe.is_file() or not (dist/'_internal').is_dir(): raise RuntimeError('Expected onedir files not produced')
        verify_pe(exe)
        shutil.copytree(ROOT/'examples',dist/'examples')
        shutil.copytree(ROOT/'tools',dist/'tools')
        (dist/'output').mkdir()
        shutil.copy2(ROOT/'docs'/'STANDALONE_USER.txt',dist/'README.txt')
        shutil.copy2(ROOT/'README.md',dist/'USER_GUIDE.md')
        shutil.copy2(ROOT/'verify_standalone.bat',dist/'Verify.bat')
        shutil.copy2(ROOT/'docs'/'CLI.md',dist/'CLI_REFERENCE.md')
        shutil.copytree(ROOT/'docs',dist/'docs')
        shutil.copy2(ROOT/'BUILD_WINDOWS.md',dist/'BUILD_WINDOWS.md')
        # Collect third-party license files from the actual resolved distributions.
        run([python,ROOT/'collect_licenses.py',dist/'licenses'],env=env,logfile=logdir/'06-licenses.txt')
        # Launch from a directory unrelated to the app; remove Python/venv from
        # PATH. This validates packaging, not a clean-machine acceptance test.
        test_env=clean_env()
        win=Path(os.environ.get('SystemRoot',r'C:\Windows'))
        test_env['PATH']=os.pathsep.join(map(str,(win/'System32',win,win/'System32'/'Wbem')))
        test_env['MPLCONFIGDIR']=str(job/'frozen-mpl-cache')
        test_cwd=job/'unrelated-working-directory'; test_cwd.mkdir()
        run([exe,'--self-test','--require-frozen','--report',job/'frozen-selftest.json'],cwd=test_cwd,env=test_env,logfile=logdir/'07-frozen-selftest.txt')
        run([exe,'--cli','--help'],cwd=test_cwd,env=test_env,logfile=logdir/'08-frozen-cli.txt')
        # Exercise the EXE CLI through an actual export (not just --help).
        run([exe,'--cli','generate','--template',dist/'examples'/'result_1'/'points.csv',
             '--reference-config',dist/'examples'/'curve_1.json','--peak-load','165','--out',job/'cli-smoke'],
            cwd=test_cwd,env=test_env,logfile=logdir/'09-frozen-cli-export.txt')
        if not (job/'cli-smoke'/'curve.svg').is_file(): raise RuntimeError('CLI export missing')
        # Raw dependency/build logs may expose local paths or private package
        # index details. Keep them on the build PC, not in the shared release.
        qa=dist/'validation'; qa.mkdir()
        shutil.copy2(logdir/'resolved-dependencies.txt',qa/'resolved-dependencies.txt')
        regression=(logdir/'03-regression.txt').read_text(encoding='utf-8')
        match=re.search(r'Ran (\d+) tests?',regression)
        (qa/'regression.txt').write_text(f'Source regression suite: PASS\nTests run: {match.group(1) if match else "see local build log"}\n',encoding='utf-8')
        report=json.loads((job/'frozen-selftest.json').read_text(encoding='utf-8'))
        report.pop('app_root',None)
        (qa/'frozen-selftest.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        (dist/'BUILD_INFO.json').write_text(json.dumps({
            'version':__version__,'platform':'Windows x64','format':'PyInstaller onedir',
            'built_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'python_build_version':sys.version,
            'source_regression':'passed','frozen_selftest_without_python_on_PATH':'passed',
            'frozen_cli_export':'passed','clean_machine_acceptance':'not run by builder',
            'python_required_on_target':False,'internet_required_on_target':False,
            'signing':'unsigned','notes':'Distribute the complete folder; check on a clean target.'
        },indent=2),encoding='utf-8')
        write_manifest(dist)
        # ZIP only the complete portable distribution. Publish only after CRC verification.
        partial=target.with_suffix('.zip.partial')
        try:
            with zipfile.ZipFile(partial,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=5,allowZip64=True) as z:
                for p in sorted(dist.rglob('*')):
                    z.write(p,arcname=(Path(dist.name)/p.relative_to(dist)).as_posix())
            with zipfile.ZipFile(partial) as z:
                bad=z.testzip()
                if bad: raise RuntimeError('ZIP CRC failure: '+bad)
            partial.rename(target)
        finally:
            if partial.exists(): partial.unlink()
        target.with_suffix('.zip.sha256').write_text(f'{sha256(target)}  {target.name}\n',encoding='ascii')
        print(f'\nSUCCESS\nDistribute this ZIP: {target}\nSize: {target.stat().st_size/1024**2:.1f} MiB\nKeep the entire extracted folder on the target PC. Run Verify.bat, then MechanicalCurveStudio.exe.',flush=True)
        if not args.keep_build:
            # Remove only this run's disposable build environment/work; retain logs.
            for name in ('venv','work','dist','mpl-cache','frozen-mpl-cache','cli-smoke','unrelated-working-directory'):
                p=job/name
                if p.exists():
                    shutil.rmtree(p,ignore_errors=True)
        return 0
    except Exception:
        print(f'Build did not publish a validated distribution. Logs: {logdir}',file=sys.stderr,flush=True)
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--keep-build',action='store_true',help='Keep full build environment and uncompressed distribution for debugging.')
    args=parser.parse_args()
    try: return build(args)
    except (RuntimeError,OSError,subprocess.SubprocessError) as e:
        print(f'ERROR: {e}',file=sys.stderr); return 1
    except KeyboardInterrupt:
        print('Cancelled.',file=sys.stderr); return 130


if __name__=='__main__': sys.exit(main())
