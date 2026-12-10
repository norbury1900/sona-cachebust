#!/usr/bin/env python3
"""
apply-shell-disable-patch.py — 禁用 Sona 热更新壳，强制只运行内置核心（含全部本地补丁）。

背景：
  Sona 的壳（shell）每次启动会优先执行 DataStore（CEF localStorage，键
  sona-shell:core）里保存的远程 core.js（从 cdn.jsdelivr.net/gh/WJZ-P/sona
  下载）。远程核心是上游原版代码，不含本目录任何补丁，导致 6 个补丁全部
  不生效（日志证据：每次启动都是「已启动热更新版本」而非「内置版本」）。

改法（三处，均可逆）：
  1. isDynamicUpdateEnabled() 强制 return false —— 关闭热更新总开关：
     selectSavedCore() 第一行即返回 null，不再 eval 远程核心；
  2. checkForCoreUpdate() 强制 return "disabled" —— 不再从 jsdelivr 下载
     新核心（否则下次启动又会被远程版覆盖）；
  3. （保险）checkForCoreUpdate 里 DataStore.set(SAVED_CORE_KEY, ...) 保留
     不动，已保存的远程核心成为死数据，无害。

用法：
  python apply-shell-disable-patch.py            # 应用
  python apply-shell-disable-patch.py --revert   # 回滚
  python apply-shell-disable-patch.py --status   # 查看状态
"""
import sys
from pathlib import Path

TARGET = Path(__file__).resolve().parent / "index.js"

OLD_FLAG = (
    "function isDynamicUpdateEnabled() {\n"
    "  return DataStore.get(DYNAMIC_UPDATE_STORE_KEY) !== false;"
)
NEW_FLAG = (
    "function isDynamicUpdateEnabled() {\n"
    "  if (true) return false; /* AZ: disable hot-update, run bundled core with local patches */\n"
    "  return DataStore.get(DYNAMIC_UPDATE_STORE_KEY) !== false;"
)

OLD_CHECK = (
    "async function checkForCoreUpdate() {\n"
    "  if (!isDynamicUpdateEnabled()) return \"disabled\";"
)
NEW_CHECK = (
    "async function checkForCoreUpdate() {\n"
    "  if (true) return \"disabled\"; /* AZ: never download remote core */\n"
    "  if (!isDynamicUpdateEnabled()) return \"disabled\";"
)

PAIRS = [
    ("flag", OLD_FLAG, NEW_FLAG),
    ("check", OLD_CHECK, NEW_CHECK),
]


def apply(s: str) -> str:
    for name, old, new in PAIRS:
        c = s.count(old)
        if c == 0 and s.count(new) == 1:
            print(f"  [skip] {name} 已应用")
            continue
        if c != 1:
            raise SystemExit(f"[FAIL] {name} 锚点数量={c}，期望 1")
        s = s.replace(old, new)
        print(f"  [ok]   {name}")
    return s


def revert(s: str) -> str:
    for name, old, new in PAIRS:
        c = s.count(new)
        if c == 0 and s.count(old) == 1:
            print(f"  [skip] {name} 未应用")
            continue
        if c != 1:
            raise SystemExit(f"[FAIL] {name} 反向锚点数量={c}，期望 1")
        s = s.replace(new, old)
        print(f"  [ok]   {name} 已回滚")
    return s


def status(s: str) -> None:
    for name, old, new in PAIRS:
        o, n = s.count(old), s.count(new)
        if n == 1 and o == 0:
            st = "已应用"
        elif o == 1 and n == 0:
            st = "未应用"
        else:
            st = f"异常 (old={o}, new={n})"
        print(f"  {name:8s} {st}")


def main():
    argv = sys.argv[1:]
    s = TARGET.read_text(encoding="utf-8")
    if "--status" in argv:
        status(s)
    elif "--revert" in argv:
        TARGET.write_text(revert(s), encoding="utf-8", newline="")
        print("REVERTED")
    else:
        TARGET.write_text(apply(s), encoding="utf-8", newline="")
        print("PATCHED")


if __name__ == "__main__":
    main()
