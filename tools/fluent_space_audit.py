# -*- coding: utf-8 -*-
"""Fluent 旧目录只读盘点。Python 3.9+。默认只查元数据，结果只写到标准输出。"""
import argparse
from collections import Counter, defaultdict
import hashlib
import heapq
import math
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import time

GIB = 1024 ** 3
MIB = 1024 ** 2
TARGETS = ('pressure27', 'fast5')
PROTECT = ('p48', 'dpm48', 'review48', 'f001', 'f002', 'water47')
SKIP = {'.git', '$recycle.bin', 'system volume information'}
BLOCKED = 0x400 | 0x1000 | 0x40000 | 0x400000  # reparse, offline, recall on open/data
OUTPUT_TYPES = ('.dat.h5', '.cas.h5', '.dat.gz', '.cas.gz', '.dat', '.cas',
                '.trn', '.out', '.csv', '.log', '.h5', '.vtk', '.vtu', '.cgns')
SERIES = re.compile(r'(?<!\d)(\d+)(?:\.\d+)?$')


def protected(name):
    v = name.casefold()
    return v in SKIP or v.startswith(PROTECT) or bool(
        re.search(r'[^a-z0-9](p48|dpm48|review48|f001|f002|water47)', v))


def unsafe(s):
    return stat.S_ISLNK(s.st_mode) or bool(getattr(s, 'st_file_attributes', 0) & BLOCKED)


def checked_dir(p):
    if not p.is_absolute() or '..' in p.parts or p.anchor.startswith(('\\\\', '//')):
        raise ValueError('请传本地绝对路径，不接受网络路径、设备路径或 ..')
    for d in [*reversed(p.parents), p]:
        if d != Path(p.anchor) and protected(d.name):
            raise ValueError('路径包含保护目录')
        s = os.lstat(d)
        if unsafe(s) or not stat.S_ISDIR(s.st_mode):
            raise ValueError('路径经过链接、重解析点、脱机对象或非目录')
    return p


def file_kind(name):
    n = name.casefold()
    return next((k for k in OUTPUT_TYPES if n.endswith(k)), Path(n).suffix or '(无扩展名)')


def signature(s):
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_nlink


def digest(p, expected, budget):
    checked_dir(p.parent)
    def verify(s):
        if unsafe(s) or not stat.S_ISREG(s.st_mode) or signature(s) != expected:
            raise ValueError('身份或属性变化')
    verify(os.lstat(p))
    h = hashlib.sha256()
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    with os.fdopen(os.open(p, flags), 'rb', buffering=0) as f:
        verify(os.fstat(f.fileno()))
        left = expected[2]
        while left:
            data = f.read(min(2 * MIB, left, budget[0]))
            if not data:
                raise ValueError('长度改变或超出预算')
            h.update(data)
            left -= len(data)
            budget[0] -= len(data)
        verify(os.fstat(f.fileno()))
    verify(os.lstat(p))
    return h.hexdigest()


def audit(root, args):
    free = shutil.disk_usage(root).free / GIB
    print('路径', root, '| 当前可用 %.2f GiB' % free)
    print('只读盘点 / 仅统计可见普通文件的逻辑长度 / 不代表可回收空间')
    print('只分析 pressure27、fast5。仅在这两个目录内统计文件，其他目录仅用于定位。')
    errors, found, eligible = Counter(), [], defaultdict(list)
    targets = set()
    by_type, by_child, series = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    largest = []
    when = time.time() - 24*3600
    def issue(k, p, err=''):
        errors[k] += 1
        if errors[k] <= 3 and k in ('访问错误', '校验失败'):
            print(k, str(p), str(err))
    stack = [(root, root if root.name.casefold() in TARGETS else None)]
    while stack:
        folder, base = stack.pop()
        try:
            checked_dir(folder)
            if folder == base:
                found.append(base)
                targets.add(base.name.casefold())
            with os.scandir(folder) as it:
                for entry in it:
                    path = folder / entry.name
                    if protected(entry.name):
                        issue('保护项', path)
                        continue
                    try:
                        # Windows 的 DirEntry 缓存可能没有文件标识和硬链接计数。
                        s = os.lstat(path)
                    except OSError as e:
                        issue('访问错误', path, e)
                        continue
                    if unsafe(s):
                        issue('链接或脱机项', path)
                        continue
                    if stat.S_ISDIR(s.st_mode):
                        newbase = base or (path if entry.name.casefold() in TARGETS else None)
                        stack.append((path, newbase))
                        continue
                    if not base or not stat.S_ISREG(s.st_mode):
                        continue
                    if s.st_nlink != 1:
                        issue('硬链接或链接数未知', path)
                        continue
                    rel = path.relative_to(base)
                    child = rel.parts[0] if len(rel.parts) > 1 else '(本层文件)'
                    kind = file_kind(entry.name)
                    size = s.st_size
                    for c in (by_type[(base, kind)], by_child[(base, child)]):
                        c.update(files=1, size=size)
                    if kind in OUTPUT_TYPES:
                        stem = entry.name[:-len(kind)]
                        m = SERIES.search(stem)
                        if m:
                            key = (base, str(rel.parent / (stem[:m.start()]+'#'+kind)))
                            series[key].update(files=1, size=size)
                    heapq.heappush(largest, (size, str(path)))
                    if len(largest) > args.top:
                        heapq.heappop(largest)
                    if (args.hash_gib and size >= 64*MIB and s.st_mtime < when
                            and s.st_ino and kind in OUTPUT_TYPES):
                        eligible[size].append((path, signature(s)))
        except (OSError, ValueError) as e:
            issue('访问错误', folder, e)
    for base in sorted(found):
        kinds = [(k, v) for (b,k),v in by_type.items() if b == base]
        total = sum(v['size'] for k,v in kinds)
        print('\n[%s] %d 个普通文件 / %.3f GiB' % (base, sum(v['files'] for k,v in kinds), total/GIB))
        for label, rows in [('按子目录', by_child), ('按类型', by_type), ('按编号序列（仅按文件名识别）', series)]:
            items = [(k,v) for (b,k),v in rows.items() if b == base and (rows is not series or v['files']>=2)]
            if items:
                print(label)
                for key, c in sorted(items, key=lambda kv: -kv[1]['size'])[:args.top]:
                    print('  %9.3f GiB  %6d  %s' % (c['size']/GIB, c['files'], key))
    if largest:
        print('\n最大单文件')
        for n,p in sorted(largest, reverse=True):
            print('  %9.3f GiB  %s' % (n/GIB, p))
    missing = set(TARGETS)-targets
    if missing:
        print('范围内未定位', ', '.join(sorted(missing)))
    if args.hash_gib:
        limit = int(args.hash_gib * GIB)
        budget, compared, matches, omitted = [limit], 0, 0, 0
        print('\n可选同长度文件 SHA-256 比对，限普通输出文件 ≥64 MiB、修改已超过 24 小时。')
        for size, members in sorted(eligible.items(), reverse=True):
            if len(members)<2:
                continue
            groups = defaultdict(list)
            slots = min(len(members),budget[0]//size)
            if slots < 2:
                omitted += len(members)
                continue
            omitted += len(members)-slots
            for path,sig in sorted(members)[:slots]:
                try:
                    groups[digest(path, sig, budget)].append((path, sig))
                    compared += 1
                except (OSError, ValueError) as e:
                    issue('校验失败',path,e)
            for sha, rows in groups.items():
                good = []
                for path,sig in rows:
                    try:
                        checked_dir(path.parent)
                        s = os.lstat(path)
                        if unsafe(s) or signature(s)!=sig:
                            raise ValueError('复查时已变化')
                        good.append(path)
                    except (OSError,ValueError) as e:
                        issue('校验失败',path,e)
                if len(good)>1:
                    matches += 1
                    print('内容相同（不判定可删）', sha, '单份 %.3f GiB' % (size/GIB))
                    for p in good:
                        print(' ',p)
        print('读取 %.3f GiB，成功校验 %d 文件，同内容 %d 组，预算跳过 %d 文件' %
              ((limit-budget[0])/GIB, compared, matches, omitted))
    else:
        print('\n仅元数据，未读取任何文件正文。')
    print('跳过或异常', dict(errors))
    print('任何条目均未授权删除。另查运行中任务、复现脚本、依赖文件、最终结果与可重启检查点。')
    return 2 if not found or errors['访问错误'] or errors['校验失败'] else 0


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='backslashreplace')
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', required=True, type=Path, help='本地 output 目录的绝对路径或其下的 pressure27 / fast5')
    ap.add_argument('--hash-gib', type=float, default=0, help='可选哈希读取上限 GiB，默认 0')
    ap.add_argument('--top', type=int, default=12, choices=range(1,101), metavar='1..100')
    a=ap.parse_args()
    if not math.isfinite(a.hash_gib) or not 0 <= a.hash_gib <= 4096:
        ap.error('校验预算应在 0 至 4096 GiB 之间')
    if a.root == Path(a.root.anchor):
        ap.error('请指定项目目录，不能指定整块磁盘')
    try:
        return audit(checked_dir(a.root), a)
    except (ValueError, OSError) as e:
        print('拒绝或无法读取目录', e, file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
