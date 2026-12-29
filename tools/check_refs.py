# -*- coding: utf-8 -*-
"""项目脚本只读查找与 F003 峰值预算。Python 3.9+。不执行工程脚本。"""
import os
import argparse
import stat
import sys
from pathlib import Path
from collections import Counter
import re
import shutil
import math

SKIP = {'.git', '.venv', 'node_modules', '__pycache__', '$recycle.bin',
        'system volume information', '.svn', 'venv'}
EXT = set('.py .jou .scm .c .h .cpp .m .ps1 .bat .cmd .sh .ini .txt .json .jsonl .toml .cfg .xml .yaml .yml .wbjn .wbpj .rpl'.split())
NEEDLE = re.compile(r'(pressure27|fast5|water47)',re.I)
MIB=2**20

def bad(s):
    return stat.S_ISLNK(s.st_mode) or bool(getattr(s,'st_file_attributes',0) & 0x441400)

def checked(p):
    if not p.is_absolute() or '..' in p.parts or p.anchor.startswith(('\\\\','//')) or p==Path(p.anchor):
        raise ValueError('仅接受本地工程目录的绝对路径')
    for d in (*reversed(p.parents),p):
        if d.name.casefold() in SKIP:
            raise ValueError('跳过非项目目录')
        s=os.lstat(d)
        if bad(s) or not stat.S_ISDIR(s.st_mode):
            raise ValueError('链接、重解析点、脱机项或非目录')
    return p

def sig(s):
    return s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_nlink

def check_text(p,s):
    checked(p.parent)
    flags=os.O_RDONLY | getattr(os,'O_BINARY',0) | getattr(os,'O_NOFOLLOW',0)
    with os.fdopen(os.open(p,flags),'rb',buffering=0) as f:
        for now in [os.fstat(f.fileno()),os.lstat(p)]:
            if bad(now) or not stat.S_ISREG(now.st_mode) or sig(now)!=sig(s):
                raise ValueError('文件属性已变化')
        data=f.read(s.st_size)
        if len(data)!=s.st_size or sig(os.fstat(f.fileno()))!=sig(s) or sig(os.lstat(p))!=sig(s):
            raise ValueError('文件在读期间改变')
    if data.startswith((b'\xff\xfe',b'\xfe\xff')):
        return data.decode('utf-16','replace')
    return data.replace(b'\x00',b'').decode('ascii','replace')

def scan(root):
    q=[root]
    stats=Counter()
    hits=Counter()
    limited=128*MIB
    own=Path(__file__).absolute().parent
    while q:
        d=q.pop()
        try:
            with os.scandir(checked(d)) as entries:
                for e in entries:
                    p=d/e.name
                    if e.name.casefold() in SKIP or (d==own and e.name in ('check_refs.py','fluent_space_audit.py')):
                        continue
                    try:
                        s=os.lstat(p)
                        if bad(s):
                            stats['链接或离线']+=1
                            continue
                        if stat.S_ISDIR(s.st_mode):
                            q.append(p)
                            continue
                        if not stat.S_ISREG(s.st_mode) or p.suffix.lower() not in EXT:
                            continue
                        if s.st_nlink!=1 or s.st_size>min(4*MIB,limited):
                            stats['多链接、超限或预算不足']+=1
                            continue
                        limited-=s.st_size
                        txt=check_text(p,s)
                        stats['已查文本文件']+=1
                        for i,line in enumerate(txt.splitlines(),1):
                            for key in sorted(set(x.lower() for x in NEEDLE.findall(line))):
                                hits[key]+=1
                                if hits[key]<=30:
                                    print(key,p.relative_to(root),'行',i)
                    except (ValueError,OSError) as exc:
                        stats['异常']+=1
                        if stats['异常']<=5: print('未查',p,exc)
        except (OSError,ValueError) as exc:
            stats['异常']+=1
            if stats['异常']<=5: print('未查目录',d,exc)
    print('三目录名的文本命中行数',dict(hits),'扫描情况',dict(stats))
    print('每个目录最多显示 30 条命中。单文件不超过 4 MiB，总读取预算 128 MiB。')
    print('命中项逐条区分读取、输出和注释。动态拼接、工程外引用和大文件仍须核实。零命中不证明可删。')
    return 2 if stats['异常'] else 0

def budget(v,h,other,free):
    sets=2*(v+h)+max(v,h)
    total=sets+other
    print('两侧各两代加单侧新写一代 %.3f GiB，含其余新增占用共 %.3f GiB。'%(sets,total))
    print('按当前可用量作为启动前基线，预计最低剩余 %.3f GiB。'%(free-total))
    print('预算内，仍须复核现场实际峰值。' if total<=12 and free-total>=20 else '超预算，暂不安排该规模求解。')
    return total<=12 and free-total>=20

def main():
    if hasattr(sys.stdout,'reconfigure'): sys.stdout.reconfigure(errors='backslashreplace')
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--project',type=Path,required=True,help='工程根目录，需包含脚本和 output')
    for name in ['v','h','other']:
        ap.add_argument('--'+name+'-gib',type=float,help='立/卧单套完整重启状态、其余全部新增峰值，单位 GiB，三项一并提供')
    a=ap.parse_args()
    try:
        root=checked(a.project)
        free=shutil.disk_usage(root).free/2**30
        print('工程所在卷当前余量 %.2f GiB。以新增 12 GiB 计，剩余 %.2f GiB。'%(free,free-12))
        sizes=(a.v_gib,a.h_gib,a.other_gib)
        if any(n is not None for n in sizes):
            if any(n is None or not math.isfinite(n) or n<0 for n in sizes) or min(sizes[:2])<=0:
                ap.error('请同时提供三个有效容量，单套容量必须大于零')
            budget(*sizes,free)
        return scan(root)
    except (ValueError,OSError) as e:
        print('无法检查',e,file=sys.stderr)
        return 2

if __name__=='__main__': sys.exit(main())
