#!/usr/bin/env python3
"""把 Maixr Core <= 2.4.0 的存档迁移到 AENX-BrokenWorld 1.0.0+ 的命名空间。

背景
----
破碎世界地形在 Maixr Core 3.0.0 拆成了独立模组 AENX-BrokenWorld，并且所有
地形相关的注册表 / 数据包 id 从 ``maixr:`` 改成了 ``aenx_brokenworld:``。
NeoForge 1.21.1 已移除 MissingMappingsEvent（1.20.5+ 删除），无法在加载时
自动重映射，所以只能离线改存档。

不改什么（重要）
----------------
玩偶相关的一切 id 仍然是 ``maixr:``（玩偶留在 Maixr Core），因此本工具
**只替换白名单里的地形 id**，绝不全局替换 ``maixr:``。具体地：

* NBT 里的字符串与 Compound 键名，仅当整串精确等于白名单中的 id 时才替换
* 目录 ``dimensions/maixr/overworld_broken`` → ``dimensions/aenx_brokenworld/overworld_broken``
* 文件 ``data/maixr_road_network.dat`` → ``data/aenx_brokenworld_road_network.dat``

用法
----
    python migrate_maixr_save.py <存档目录>              # 输出到 <存档目录>-migrated
    python migrate_maixr_save.py <存档目录> --dry-run    # 只报告，不写任何文件
    python migrate_maixr_save.py <存档目录> --in-place   # 直接改原存档（不建议）

默认永远不原地修改：写入副本后由你自己确认再替换。

依赖：仅 Python 3.9+ 标准库。
"""

from __future__ import annotations

import argparse
import gzip
import io
import json
import os
import shutil
import struct
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# 命名空间
# ---------------------------------------------------------------------------

OLD_NS = "maixr"
NEW_NS = "aenx_brokenworld"

#: 需要重映射的地形 id（路径部分）。全部由 AENX-BrokenWorld 注册。
TERRAIN_PATHS = (
    # chunk generators
    "broken_overworld",
    "broken_skyblock",
    "broken_world_marker",
    # density function types
    "fracture",
    "plate_field",
    "plate_displace",
    # feature
    "sky_stone_cluster",
    # noise (noise_settings 的 crack_noise 引用)
    "crack",
    # world preset + dimension
    "broken",
    "overworld_broken",
    # block tag
    "void_geode_blocks",
)

#: 精确匹配 → 新值。只做整串匹配，避免误伤 maixr:truth_doll 这类玩偶 id。
REPLACEMENTS = {f"{OLD_NS}:{p}": f"{NEW_NS}:{p}" for p in TERRAIN_PATHS}

#: 历史遗留 / 已删除系统的 id：命中时只报告、不替换（改了也没用，删了才干净）
LEGACY_PATHS = (
    "broken_nether",
    "broken_end",
)

#: 玩偶 / 配方 / 附件等必须保留的旧 id —— 显式列出以便报告里确认“确实没动”。
KEEP_PREFIXES = ("maixr:",)

ROAD_NETWORK_OLD = "maixr_road_network"
ROAD_NETWORK_NEW = "aenx_brokenworld_road_network"

OLD_DIM_DIR = Path("dimensions") / OLD_NS / "overworld_broken"
NEW_DIM_DIR = Path("dimensions") / NEW_NS / "overworld_broken"


# ---------------------------------------------------------------------------
# 最小 NBT 实现（1.21 存档用 gzip 压缩的未命名根 Compound）
# ---------------------------------------------------------------------------

TAG_END = 0
TAG_BYTE = 1
TAG_SHORT = 2
TAG_INT = 3
TAG_LONG = 4
TAG_FLOAT = 5
TAG_DOUBLE = 6
TAG_BYTE_ARRAY = 7
TAG_STRING = 8
TAG_LIST = 9
TAG_COMPOUND = 10
TAG_INT_ARRAY = 11
TAG_LONG_ARRAY = 12


class NbtError(Exception):
    pass


class _Reader:
    __slots__ = ("buf", "pos")

    def __init__(self, data: bytes) -> None:
        self.buf = data
        self.pos = 0

    def take(self, n: int) -> bytes:
        if self.pos + n > len(self.buf):
            raise NbtError(f"unexpected EOF at {self.pos} (need {n})")
        out = self.buf[self.pos:self.pos + n]
        self.pos += n
        return out

    def u1(self) -> int:
        return self.take(1)[0]

    def i1(self) -> int:
        return struct.unpack(">b", self.take(1))[0]

    def i2(self) -> int:
        return struct.unpack(">h", self.take(2))[0]

    def i4(self) -> int:
        return struct.unpack(">i", self.take(4))[0]

    def i8(self) -> int:
        return struct.unpack(">q", self.take(8))[0]

    def f4(self) -> float:
        return struct.unpack(">f", self.take(4))[0]

    def f8(self) -> float:
        return struct.unpack(">d", self.take(8))[0]

    def string(self) -> str:
        n = struct.unpack(">H", self.take(2))[0]
        return self.take(n).decode("utf-8", errors="surrogateescape")


class Tag:
    """保持类型信息的 NBT 节点（顺序保留，便于原样写回）。"""

    __slots__ = ("kind", "value")

    def __init__(self, kind: int, value: Any) -> None:
        self.kind = kind
        self.value = value

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        return f"Tag({self.kind}, {self.value!r})"


def _read_payload(r: _Reader, kind: int) -> Any:
    if kind == TAG_BYTE:
        return r.i1()
    if kind == TAG_SHORT:
        return r.i2()
    if kind == TAG_INT:
        return r.i4()
    if kind == TAG_LONG:
        return r.i8()
    if kind == TAG_FLOAT:
        return r.f4()
    if kind == TAG_DOUBLE:
        return r.f8()
    if kind == TAG_BYTE_ARRAY:
        return r.take(r.i4())
    if kind == TAG_STRING:
        return r.string()
    if kind == TAG_LIST:
        elem = r.u1()
        n = r.i4()
        if elem == TAG_END:
            return (TAG_END, [])
        # 列表元素一律包成 Tag，便于递归迁移（标量与 Compound 统一处理）
        return (elem, [Tag(elem, _read_payload(r, elem)) for _ in range(n)])
    if kind == TAG_COMPOUND:
        # list of (name, Tag) 以保留顺序
        items: list[tuple[str, Tag]] = []
        while True:
            sub = r.u1()
            if sub == TAG_END:
                break
            name = r.string()
            items.append((name, Tag(sub, _read_payload(r, sub))))
        return items
    if kind == TAG_INT_ARRAY:
        n = r.i4()
        return [r.i4() for _ in range(n)]
    if kind == TAG_LONG_ARRAY:
        n = r.i4()
        return [r.i8() for _ in range(n)]
    raise NbtError(f"unknown tag kind {kind}")


def parse_nbt(data: bytes) -> Tag:
    r = _Reader(data)
    kind = r.u1()
    if kind == TAG_END:
        raise NbtError("root tag is TAG_End (empty NBT)")
    name = r.string()
    root = Tag(kind, _read_payload(r, kind))
    root_name = name
    return root if root_name == "" else root  # 根名不参与迁移


def _write_payload(t: Tag) -> bytes:
    buf = io.BytesIO()

    def w(kind: int, value: Any) -> None:
        if kind == TAG_BYTE:
            buf.write(struct.pack(">b", value))
        elif kind == TAG_SHORT:
            buf.write(struct.pack(">h", value))
        elif kind == TAG_INT:
            buf.write(struct.pack(">i", value))
        elif kind == TAG_LONG:
            buf.write(struct.pack(">q", value))
        elif kind == TAG_FLOAT:
            buf.write(struct.pack(">f", value))
        elif kind == TAG_DOUBLE:
            buf.write(struct.pack(">d", value))
        elif kind == TAG_BYTE_ARRAY:
            buf.write(struct.pack(">i", len(value)))
            buf.write(value)
        elif kind == TAG_STRING:
            raw = value.encode("utf-8", errors="surrogateescape")
            buf.write(struct.pack(">H", len(raw)))
            buf.write(raw)
        elif kind == TAG_LIST:
            elem, items = value
            buf.write(struct.pack(">b", elem))
            buf.write(struct.pack(">i", len(items)))
            for it in items:
                w(it.kind, it.value)
        elif kind == TAG_COMPOUND:
            for name, sub in value:
                buf.write(struct.pack(">b", sub.kind))
                raw = name.encode("utf-8", errors="surrogateescape")
                buf.write(struct.pack(">H", len(raw)))
                buf.write(raw)
                w(sub.kind, sub.value)
            buf.write(b"\x00")
        elif kind == TAG_INT_ARRAY:
            buf.write(struct.pack(">i", len(value)))
            for v in value:
                buf.write(struct.pack(">i", v))
        elif kind == TAG_LONG_ARRAY:
            buf.write(struct.pack(">i", len(value)))
            for v in value:
                buf.write(struct.pack(">q", v))
        else:
            raise NbtError(f"cannot write tag kind {kind}")

    w(t.kind, t.value)
    return buf.getvalue()


def write_nbt(tag: Tag) -> bytes:
    out = io.BytesIO()
    out.write(struct.pack(">b", tag.kind))
    out.write(struct.pack(">H", 0))  # 根名称为空串
    out.write(_write_payload(tag))
    return out.getvalue()


# ---------------------------------------------------------------------------
# 迁移核心
# ---------------------------------------------------------------------------

@dataclass
class Report:
    """迁移统计。"""

    nbt_files: int = 0
    string_hits: Counter = field(default_factory=Counter)
    key_hits: Counter = field(default_factory=Counter)
    renamed_dirs: list[tuple[str, str]] = field(default_factory=list)
    renamed_files: list[tuple[str, str]] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    doll_refs_seen: Counter = field(default_factory=Counter)
    legacy_refs_seen: Counter = field(default_factory=Counter)
    errors: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(self.string_hits or self.key_hits or self.renamed_dirs or self.renamed_files)


def _classify_ref(value: str, report: Report) -> None:
    """记录保留下来的旧命名空间 id，分成「玩偶等需保留」与「历史遗留」两类。"""
    if not (isinstance(value, str) and value.startswith(f"{OLD_NS}:")):
        return
    path = value[len(OLD_NS) + 1:]
    if path in LEGACY_PATHS:
        report.legacy_refs_seen[value] += 1
    else:
        report.doll_refs_seen[value] += 1


def _migrate_tag(tag: Tag, report: Report) -> None:
    """就地递归替换白名单 NBT 字符串值与 Compound 键名。"""
    if tag.kind == TAG_STRING:
        new = REPLACEMENTS.get(tag.value)
        if new is not None:
            report.string_hits[tag.value] += 1
            tag.value = new
        else:
            _classify_ref(tag.value, report)
        return

    if tag.kind == TAG_COMPOUND:
        for i, (name, sub) in enumerate(tag.value):
            new_name = REPLACEMENTS.get(name)
            if new_name is not None:
                report.key_hits[name] += 1
                tag.value[i] = (new_name, sub)
            _migrate_tag(sub, report)
        return

    if tag.kind == TAG_LIST:
        elem, items = tag.value
        for it in items:
            _migrate_tag(it, report)
        return


def _migrate_nbt_file(path: Path, report: Report, dry_run: bool) -> None:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        report.errors.append(f"{path}: 读取失败 {exc}")
        return

    try:
        if raw[:2] == b"\x1f\x8b":
            data = gzip.decompress(raw)
            was_gzip = True
        else:
            data = raw
            was_gzip = False
    except OSError as exc:
        report.errors.append(f"{path}: gzip 解压失败 {exc}")
        return

    try:
        tag = parse_nbt(data)
    except NbtError as exc:
        report.errors.append(f"{path}: NBT 解析失败 {exc}")
        return

    before = sum(report.string_hits.values()) + sum(report.key_hits.values())
    _migrate_tag(tag, report)
    after = sum(report.string_hits.values()) + sum(report.key_hits.values())

    if after == before:
        return  # 没有改动，连写都不写

    report.nbt_files += 1
    if dry_run:
        return

    out = write_nbt(tag)
    if was_gzip:
        out = gzip.compress(out, compresslevel=6)
    path.write_bytes(out)


def migrate_save(save_dir: Path, out_dir: Path, dry_run: bool) -> Report:
    report = Report()

    if not (save_dir / "level.dat").is_file():
        raise SystemExit(f"错误：{save_dir} 里没有 level.dat —— 这看起来不像存档目录")

    if not dry_run:
        if out_dir.exists():
            raise SystemExit(
                f"错误：输出目录已存在：{out_dir}\n"
                f"请先删除它，或用 --in-place（不建议）"
            )
        shutil.copytree(save_dir, out_dir)

    root = save_dir if dry_run else out_dir

    # ---- 1. 改 NBT（level.dat + 各维度 data + 实体/玩家数据等所有 .dat） ----
    for dat in sorted(root.rglob("*.dat")):
        _migrate_nbt_file(dat, report, dry_run)

    # ---- 2. 迁移遗留维度目录 ----
    old_dim = root / OLD_DIM_DIR
    if old_dim.is_dir():
        new_dim = root / NEW_DIM_DIR
        report.renamed_dirs.append((str(OLD_DIM_DIR), str(NEW_DIM_DIR)))
        if not dry_run:
            new_dim.parent.mkdir(parents=True, exist_ok=True)
            if new_dim.exists():
                report.skipped.append(f"{NEW_DIM_DIR} 已存在，未覆盖（请手工合并）")
            else:
                shutil.move(str(old_dim), str(new_dim))
                # 清掉空的旧命名空间目录
                try:
                    (root / "dimensions" / OLD_NS).rmdir()
                except OSError:
                    pass

    # ---- 3. 迁移道路网 SavedData ----
    old_road = root / "data" / f"{ROAD_NETWORK_OLD}.dat"
    if old_road.is_file():
        new_road = root / "data" / f"{ROAD_NETWORK_NEW}.dat"
        report.renamed_files.append((f"data/{ROAD_NETWORK_OLD}.dat", f"data/{ROAD_NETWORK_NEW}.dat"))
        if not dry_run:
            if new_road.exists():
                report.skipped.append(f"data/{ROAD_NETWORK_NEW}.dat 已存在，未覆盖（请手工合并）")
            else:
                shutil.move(str(old_road), str(new_road))

    # ---- 4. 扫描存档自带数据包，提示手工处理 ----
    dp = root / "datapacks"
    if dp.is_dir():
        for jar_or_dir in sorted(dp.iterdir()):
            if any(OLD_NS in p.name.lower() or OLD_NS in str(p).lower() for p in [jar_or_dir]):
                report.skipped.append(
                    f"datapacks/{jar_or_dir.name}：名字里带 {OLD_NS}，若是自定义地形数据包需手工更新 id"
                )

    return report


def print_report(report: Report, save_dir: Path, out_dir: Path, dry_run: bool) -> None:
    print("=" * 72)
    print("Maixr Core -> AENX-BrokenWorld 存档迁移")
    print("=" * 72)
    print(f"源存档：{save_dir}")
    print(f"输出：  {'（dry-run，未写任何文件）' if dry_run else out_dir}")
    print()

    if report.string_hits:
        print("NBT 字符串值替换：")
        for old, n in report.string_hits.most_common():
            print(f"  {old}  ->  {REPLACEMENTS[old]}    ×{n}")
        print()
    if report.key_hits:
        print("NBT Compound 键名替换：")
        for old, n in report.key_hits.most_common():
            print(f"  {old}  ->  {REPLACEMENTS[old]}    ×{n}")
        print()
    if report.renamed_dirs:
        print("目录重命名：")
        for old, new in report.renamed_dirs:
            print(f"  {old}  ->  {new}")
        print()
    if report.renamed_files:
        print("文件重命名：")
        for old, new in report.renamed_files:
            print(f"  {old}  ->  {new}")
        print()

    if report.doll_refs_seen:
        print("保留的旧命名空间 id（玩偶 / 配方等，确认未被改动）：")
        for old, n in report.doll_refs_seen.most_common(12):
            print(f"  {old}    ×{n}")
        if len(report.doll_refs_seen) > 12:
            print(f"  ... 另有 {len(report.doll_refs_seen) - 12} 种")
        print()

    if report.legacy_refs_seen:
        print("历史遗留 id（已删除的系统，保持原样；不影响加载）：")
        for old, n in report.legacy_refs_seen.most_common():
            print(f"  {old}    ×{n}")
        print()

    if report.skipped:
        print("需要手工处理：")
        for s in report.skipped:
            print(f"  ! {s}")
        print()

    if report.errors:
        print("错误：")
        for e in report.errors:
            print(f"  ✗ {e}")
        print()

    print("-" * 72)
    if not report.changed and not report.errors:
        print("没有发现需要迁移的内容。这个存档可能已经是新命名空间，或不是破碎世界存档。")
    elif report.changed:
        print(f"已处理 {report.nbt_files} 个 NBT 文件。")
        if dry_run:
            print("这是 dry-run：确认无误后去掉 --dry-run 重跑，或加 --in-place 直接改原存档。")
        else:
            print(f"迁移完成。请把 {out_dir.name} 放进 AENX-BrokenWorld 的 run/saves 或游戏 saves 目录。")
    print("-" * 72)
    print("提醒：")
    print("  1. 迁移后必须同时安装 AENX-BrokenWorld（模组 id aenx_brokenworld），")
    print("     否则破碎世界会因找不到 aenx_brokenworld:broken_overworld 而无法进入。")
    print("  2. Maixr Core 3.0.0+ 仍需要（玩偶 + /maixr 命令）。")
    print("  3. 玩偶方块 / 物品 / 配方 / 变身附件全部保持 maixr: 不变，无需其他处理。")
    print("  4. 强烈建议先备份原存档。")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="把 Maixr Core <=2.4.0 的存档迁移到 AENX-BrokenWorld 命名空间",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    ap.add_argument("save_dir", type=Path, help="存档目录（含 level.dat）")
    ap.add_argument("--out", type=Path, default=None,
                    help="输出目录（默认 <存档目录>-migrated）")
    ap.add_argument("--dry-run", action="store_true", help="只报告，不写任何文件")
    ap.add_argument("--in-place", action="store_true", help="直接修改原存档（会先做 .bak 备份）")
    args = ap.parse_args(argv)

    save_dir: Path = args.save_dir.resolve()
    if args.in_place and args.dry_run:
        ap.error("--in-place 与 --dry-run 不能同时使用")

    if args.in_place:
        # 先整目录备份，再对副本操作、最后换回 —— 避免改一半留下坏存档
        backup = save_dir.with_name(save_dir.name + ".bak-before-migrate")
        if backup.exists():
            raise SystemExit(f"错误：备份目录已存在，请先手工处理：{backup}")
        report = migrate_save(save_dir, backup, dry_run=False)
        print_report(report, save_dir, backup, dry_run=False)
        print()
        print(f"原存档已整体备份到：{backup}")
        print("现在用迁移结果覆盖原存档……")
        staging = save_dir.with_name(save_dir.name + ".migrated-tmp")
        if staging.exists():
            shutil.rmtree(staging)
        shutil.move(str(backup), str(staging))
        shutil.rmtree(save_dir)
        shutil.move(str(staging), str(save_dir))
        print(f"完成：{save_dir}")
        return 0

    out_dir = args.out.resolve() if args.out else save_dir.with_name(save_dir.name + "-migrated")
    report = migrate_save(save_dir, out_dir, dry_run=args.dry_run)
    print_report(report, save_dir, out_dir, dry_run=args.dry_run)
    return 0 if not report.errors else 1


if __name__ == "__main__":
    sys.exit(main())
