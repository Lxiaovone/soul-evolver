# -*- coding: utf-8 -*-
"""annotate_mem.py —— 把「判词」追加到对应记忆条目里（**只追加，绝不覆盖原句**）

方案 A（2026-11-21 定）：
  · Mem_Data 里的原句一个字不动（记忆是"当时发生了什么"的证据）
  · 在**同一条下面**追加一行「修正参考·别照说，只学口气」
  · 这样模型召回这条时，既能看见自己当时怎么说的，也看见"更好的说法"

安全设计：
  1. 只追加（open 'a'），永不重写正文
  2. 幂等：文件里已有「［修正参考」就不再追加
  3. 每条记忆最多 1 条批注（防膨胀）
  4. 改之前先把原文件复制到 <SE_HOME>/annotate_bak/<日期>/
  5. --dry 只报告"会改哪几条"，不动文件

用法：
  python annotate_mem.py           # 真改（带备份）
  python annotate_mem.py --dry     # 只看
  python annotate_mem.py --max 5   # 这次最多改几条（默认 10）

环境变量（与 evolve.py 同一套约定；evolve.py 也认 FEISHU_BOT_HOME / SE_MEM_DIR）：
  SE_HOME         SE 数据目录（judges.json 所在），默认本文件旁边的 ./SE
  SE_JUDGES_PATH  判词库路径，默认 <SE_HOME>/judges.json
  FEISHU_BOT_HOME 机器人主目录（Mem_Data 所在），默认 SE_HOME 的上一级
  BOT_HOME        同上，兼容别名
  SE_MEM_DIR      记忆目录名，默认 Mem_Data
  MEM_DIR         同上，兼容别名
"""
import argparse
import datetime
import json
import os
import re
import shutil
import sys
from pathlib import Path

SE = Path(os.getenv("SE_HOME") or Path(__file__).resolve().parent / "SE")
BOT = Path(os.getenv("FEISHU_BOT_HOME") or os.getenv("BOT_HOME") or SE.parent)
MEM = Path(os.getenv("SE_MEM_DIR") or os.getenv("MEM_DIR") or (BOT / "Mem_Data"))
JUDGES = Path(os.getenv("SE_JUDGES_PATH") or (SE / "judges.json"))
BAK = SE / "annotate_bak"
MARK = "［修正参考·别照说，只学口气］"
JUDGE_KEY = "本助手"        # judges.json 里"病句"字段名（与本仓库 se_filter / evolve 一致）


def norm(s: str) -> str:
    """粗归一：去空白，用来做包含匹配"""
    return re.sub(r"[\s\u3000]+", "", str(s or ""))


def load_items():
    if not JUDGES.exists():
        return []
    try:
        d = json.loads(JUDGES.read_text(encoding="utf-8"))
    except Exception:
        return []
    out = []
    for x in (d.get("判词") or []):
        if not isinstance(x, dict):
            continue
        if x.get("status", "启用") != "启用":     # 弃用/已撤销的判词不再往记忆里写
            continue
        if x.get(JUDGE_KEY) and x.get("参考"):
            out.append(x)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--max", type=int, default=10, help="本次最多批注几条")
    a = ap.parse_args()

    items = load_items()
    if not items:
        print("判词库为空或读不了")
        return 0

    mems = []
    for p in sorted(MEM.glob("mem_*.txt")):
        try:
            mems.append((p, p.read_text(encoding="utf-8", errors="ignore")))
        except OSError:
            continue

    today = datetime.date.today().isoformat()
    bak_dir = BAK / today
    done, skipped = 0, 0

    for it in reversed(items):                      # 新的优先
        if done >= a.max:
            break
        bad = norm(it.get(JUDGE_KEY))
        if len(bad) < 6:
            continue
        for p, txt in mems:
            if MARK in txt:                         # 这条已经有批注了
                skipped += 1
                continue
            if bad and bad in norm(txt):
                line = ("\n%s参考说法：%s（判词：%s）\n"
                        % (MARK, str(it.get("参考", "")).strip(), str(it.get("判词", "")).strip()))
                if a.dry:
                    print("[dry] 会批注 %s（%s）" % (p.name, it.get("类型", "")))
                else:
                    bak_dir.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(p, bak_dir / p.name)
                    with p.open("a", encoding="utf-8") as f:
                        f.write(line)
                    print("[已批注] %s（%s）" % (p.name, it.get("类型", "")))
                done += 1
                break

    print("\n本次批注 %d 条（跳过已批注 %d 次匹配）%s" % (
        done, skipped, "｜dry-run 没动文件" if a.dry else "｜原文件已备份到 " + str(bak_dir)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
