#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
批量 AI 探索测试 - 自动发现所有模块入口并逐一执行探索测试
用法:
    python scripts/batch_explorer.py                      # 全量跑
    python scripts/batch_explorer.py --packages packageAiContact packageAiChat  # 指定模块
    python scripts/batch_explorer.py --explore-only        # 只探索不生成脚本
    python scripts/batch_explorer.py --skip "packageA,packageD"  # 跳过某些模块
"""

import json
import subprocess
import sys
import time
import argparse
from pathlib import Path
from datetime import datetime


def get_all_packages(app_json_path: str) -> dict:
    """从 app.json 解析所有模块及其入口页面"""
    with open(app_json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    packages = {}

    # 主包
    main_pages = data.get("pages", [])
    if main_pages:
        packages["main"] = {
            "root": "",
            "entry": "/" + main_pages[0],
            "pages": main_pages,
            "count": len(main_pages),
        }

    # 分包
    for sp in data.get("subpackages", []):
        root = sp["root"]
        pages = sp["pages"]
        if pages:
            packages[root] = {
                "root": root,
                "entry": "/" + root + "/" + pages[0],
                "pages": pages,
                "count": len(pages),
            }

    return packages


def run_explorer(entry: str, config_path: str, explore_only: bool = False, timeout: int = 600) -> dict:
    """对单个入口页面执行探索测试"""
    script = Path(__file__).parent / "ai_explorer.py"
    cmd = [
        sys.executable, str(script),
        "--config", config_path,
        "--entry", entry,
    ]
    if explore_only:
        cmd.append("--explore-only")

    print(f"\n{'='*60}")
    print(f"  探索: {entry}")
    print(f"  命令: {' '.join(cmd)}")
    print(f"{'='*60}\n")

    start = time.time()
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
        elapsed = time.time() - start
        success = result.returncode == 0
        return {
            "entry": entry,
            "success": success,
            "elapsed": round(elapsed, 1),
            "stdout": result.stdout[-2000:] if result.stdout else "",
            "stderr": result.stderr[-1000:] if result.stderr else "",
        }
    except subprocess.TimeoutExpired:
        return {
            "entry": entry,
            "success": False,
            "elapsed": timeout,
            "stdout": "",
            "stderr": f"超时 ({timeout}s)",
        }
    except Exception as e:
        return {
            "entry": entry,
            "success": False,
            "elapsed": 0,
            "stdout": "",
            "stderr": str(e),
        }


def main():
    parser = argparse.ArgumentParser(description="批量 AI 探索测试")
    parser.add_argument("--config", help="配置文件路径", default=None)
    parser.add_argument("--packages", nargs="*", help="指定要探索的模块名（空格分隔）")
    parser.add_argument("--skip", help="跳过的模块名（逗号分隔）", default="")
    parser.add_argument("--explore-only", action="store_true", help="只探索页面，不生成脚本和执行")
    parser.add_argument("--timeout", type=int, default=600, help="单个模块超时秒数")
    parser.add_argument("--app-json", help="app.json 路径", default=None)
    args = parser.parse_args()

    # 定位 app.json
    if args.app_json:
        app_json_path = args.app_json
    else:
        # 默认从 dist 目录读取
        app_json_path = str(
            Path(__file__).parent.parent.parent
            / "aisouls-care-apps"
            / "dist"
            / "app.json"
        )

    # 定位 config.yaml
    if args.config:
        config_path = args.config
    else:
        config_path = str(Path(__file__).parent.parent / "config.yaml")

    print(f"app.json: {app_json_path}")
    print(f"config:   {config_path}")

    # 解析所有模块
    packages = get_all_packages(app_json_path)
    print(f"\n发现 {len(packages)} 个模块:")
    for name, info in packages.items():
        print(f"  {name:20s} ({info['count']:2d} pages) -> {info['entry']}")

    # 过滤模块
    skip_set = set(args.skip.split(",")) if args.skip else set()
    if args.packages:
        selected = {p: packages[p] for p in args.packages if p in packages}
    else:
        selected = {n: i for n, i in packages.items() if n not in skip_set}

    # 跳过已跑过的（检查 outputs 目录）
    output_base = Path(__file__).parent.parent / "outputs"
    already_done = set()
    for d in output_base.glob("explore_*"):
        pages_json = d / "pages.json"
        if pages_json.exists():
            # 从 pages.json 里提取 entry
            try:
                with open(pages_json, "r", encoding="utf-8") as f:
                    pdata = json.load(f)
                for path_key in pdata:
                    for pkg_name, pkg_info in packages.items():
                        if pkg_info["entry"] == path_key or pkg_info["entry"].lstrip("/") == path_key:
                            already_done.add(pkg_name)
            except Exception:
                pass

    if already_done:
        print(f"\n已跑过的模块: {', '.join(sorted(already_done))}")
        new_selected = {n: i for n, i in selected.items() if n not in already_done}
        if len(new_selected) < len(selected):
            print(f"跳过 {len(selected) - len(new_selected)} 个已跑模块，剩余 {len(new_selected)} 个")
            selected = new_selected

    if not selected:
        print("\n所有模块都已跑过，没有新模块需要探索。")
        return

    print(f"\n准备探索 {len(selected)} 个模块:")
    for name, info in selected.items():
        print(f"  {name:20s} -> {info['entry']}")

    # 开始执行
    results = []
    start_all = time.time()

    for i, (name, info) in enumerate(selected.items(), 1):
        print(f"\n[{i}/{len(selected)}] 模块: {name}")
        result = run_explorer(
            entry=info["entry"],
            config_path=config_path,
            explore_only=args.explore_only,
            timeout=args.timeout,
        )
        result["package"] = name
        results.append(result)

        status = "PASS" if result["success"] else "FAIL"
        print(f"\n  结果: {status} ({result['elapsed']}s)")

    # 汇总报告
    total_time = time.time() - start_all
    passed = sum(1 for r in results if r["success"])
    failed = len(results) - passed

    report = [
        "# 批量探索测试报告",
        f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"总模块数: {len(results)}",
        f"通过: {passed}  失败: {failed}",
        f"总耗时: {round(total_time, 1)}s",
        "",
        "## 详细结果",
        "",
        "| 模块 | 入口页面 | 结果 | 耗时 |",
        "|------|---------|------|------|",
    ]
    for r in results:
        status = "PASS" if r["success"] else "FAIL"
        report.append(f"| {r['package']} | {r['entry']} | {status} | {r['elapsed']}s |")

    if failed > 0:
        report.append("")
        report.append("## 失败详情")
        for r in results:
            if not r["success"]:
                report.append(f"\n### {r['package']} ({r['entry']})")
                report.append(f"错误: {r['stderr'][:500]}")

    report_path = output_base / f"batch_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(report))

    print(f"\n{'='*60}")
    print(f"批量探索完成!")
    print(f"通过: {passed}/{len(results)}")
    print(f"报告: {report_path}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
