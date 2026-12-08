# -*- coding: utf-8 -*-
"""annotate_mem 的最小验收：只批注命中的记忆、幂等、--dry 不动文件、改前备份。

运行：
  python tests/test_annotate_mem.py
（不依赖第三方库，直接跑子进程，和线上调用方式一致。）
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "annotate_mem.py"

BAD = "无聊的话我们聊点别的，比如你最近有啥兴趣爱好或者想干的事儿？"
GOOD = "那就别聊考试，本鱼陪你瞎扯。"
MARK = "［修正参考·别照说，只学口气］"


class AnnotateMemTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="oss_annotate_"))
        self.se = self.tmp / "SE"
        self.mem = self.tmp / "Mem_Data"
        self.se.mkdir()
        self.mem.mkdir()
        (self.mem / "mem_a.txt").write_text(
            "用户：考试好无聊的，没啥好聊的\n助手：" + BAD + "\n", encoding="utf-8")
        (self.mem / "mem_b.txt").write_text(
            "用户：今天下雨了\n助手：记得带伞。\n", encoding="utf-8")
        judges = {"判词": [
            {"用户": "考试好无聊的", "本助手": BAD, "参考": GOOD,
             "判词": "又把话头抛回去问他", "类型": "追问", "status": "启用"},
            {"用户": "不存在的对话", "本助手": "这句根本没在任何记忆里出现过",
             "参考": "不该批注", "判词": "测试", "类型": "其他", "status": "启用"},
            {"用户": "考试好无聊的", "本助手": BAD, "参考": "弃用的不该写",
             "判词": "测试弃用", "类型": "追问", "status": "弃用"},
        ]}
        (self.se / "judges.json").write_text(
            json.dumps(judges, ensure_ascii=False), encoding="utf-8")

    def _run(self, *args):
        env = dict(os.environ)
        env.update(SE_HOME=str(self.se), FEISHU_BOT_HOME=str(self.tmp))
        return subprocess.run([sys.executable, str(SCRIPT), *args],
                              env=env, capture_output=True, text=True, encoding="utf-8")

    def test_01_dry_run_does_not_touch_files(self):
        before = (self.mem / "mem_a.txt").read_text(encoding="utf-8")
        r = self._run("--dry")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("mem_a.txt", r.stdout)
        self.assertIn("本次批注 1 条", r.stdout)
        self.assertEqual((self.mem / "mem_a.txt").read_text(encoding="utf-8"), before)

    def test_02_only_matched_and_idempotent(self):
        r = self._run()
        self.assertEqual(r.returncode, 0, r.stderr)
        a = (self.mem / "mem_a.txt").read_text(encoding="utf-8")
        b = (self.mem / "mem_b.txt").read_text(encoding="utf-8")
        self.assertIn(MARK, a)
        self.assertIn(GOOD, a)
        self.assertNotIn(MARK, b)
        self.assertEqual(b, "用户：今天下雨了\n助手：记得带伞。\n")
        # 原文一个字没丢
        self.assertIn(BAD, a)
        # 备份在 annotate_bak/<日期>/
        baks = list((self.se / "annotate_bak").glob("*/mem_a.txt"))
        self.assertEqual(len(baks), 1, "改前必须备份原文件")
        self.assertNotIn(MARK, baks[0].read_text(encoding="utf-8"))
        # 第二次运行：幂等
        r2 = self._run()
        self.assertEqual(r2.returncode, 0, r2.stderr)
        a2 = (self.mem / "mem_a.txt").read_text(encoding="utf-8")
        self.assertEqual(a.count(MARK), 1)
        self.assertEqual(a2.count(MARK), 1)
        self.assertIn("本次批注 0 条", r2.stdout)

    def test_03_max_limits_count(self):
        for i in range(2):
            (self.mem / ("mem_c%d.txt" % i)).write_text(
                "助手：" + BAD + "\n", encoding="utf-8")
        r = self._run("--max", "1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("本次批注 1 条", r.stdout)


if __name__ == "__main__":
    unittest.main()
