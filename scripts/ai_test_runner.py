# -*- coding: utf-8 -*-
"""
AI 测试运行器
自动执行 Minium 测试脚本，截图并用 Claude Vision 分析结果。

使用方式:
  python scripts/ai_test_runner.py                    # 执行所有模块
  python scripts/ai_test_runner.py --module contact   # 执行指定模块
  python scripts/ai_test_runner.py --check            # 只检查环境
"""
import os
import sys
import yaml
import time
import socket
import importlib.util
import subprocess
import argparse
from datetime import datetime
from pathlib import Path

# Windows 控制台默认 GBK 编码，无法输出 emoji 等特殊字符，强制用 UTF-8
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


# ============================================================
# 配置加载
# ============================================================

def load_config(config_path=None):
    """加载 config.yaml"""
    if config_path is None:
        config_path = Path(__file__).parent.parent / "config.yaml"
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


# ============================================================
# 前端编译
# ============================================================

def build_frontend(config):
    """编译前端代码为微信小程序（弹出独立 cmd 窗口）"""
    build_cfg = config.get("build", {})
    project_path = config["project"]["path"]
    node_version = build_cfg.get("node_version", "16.20.2")
    command = build_cfg.get("command", "pnpm dev:weapp")

    print(f"\n[编译] 启动编译（独立窗口）...")
    print(f"  目录: {project_path}")
    print(f"  命令: nvm use {node_version} && {command}")

    cmd_script = f'title AI-Test-Build && nvm use {node_version} && {command}'
    try:
        subprocess.Popen(
            ["cmd", "/c", "start", "cmd", "/k", cmd_script],
            cwd=project_path,
            shell=True,
        )
    except Exception as e:
        print(f"  FAIL 启动编译失败: {e}")
        sys.exit(1)

    print(f"  编译窗口已弹出，等待约6分钟...")
    print(f"  编译完成后请重新运行: python scripts/ai_test_runner.py")
    sys.exit(0)


# ============================================================
# 环境检查
# ============================================================

def check_port(port, host="127.0.0.1"):
    """检查端口是否可用"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(2)
            return s.connect_ex((host, port)) == 0
    except Exception:
        return False


def check_environment(config):
    """检查测试环境是否就绪"""
    port = config["minium"]["test_port"]
    print(f"[环境检查] 检测端口 {port}...")

    if check_port(port):
        print(f"  OK 端口 {port} 已就绪（微信开发者工具已运行）")
        return True

    # 尝试自动启动
    if config["wechat_devtools"].get("auto_start"):
        cli = config["wechat_devtools"]["cli"]
        project = config["project"]["path"]
        auto_port = config["wechat_devtools"]["auto_port"]

        if not os.path.exists(cli):
            print(f"  FAIL 微信开发者工具 CLI 不存在: {cli}")
            return False

        print(f"  启动微信开发者工具...")
        print(f"  命令: {cli} auto --project {project} --auto-port {auto_port}")
        try:
            subprocess.Popen(
                [cli, "auto", "--project", project, "--auto-port", str(auto_port)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception as e:
            print(f"  FAIL 启动失败: {e}")
            return False

        # 等待端口就绪
        print(f"  等待端口 {port} 就绪（最多60秒）...")
        for i in range(60):
            if check_port(port):
                print(f"  OK 端口 {port} 已就绪")
                return True
            time.sleep(1)

        print(f"  FAIL 等待超时，端口 {port} 未就绪")
        return False

    print(f"  FAIL 端口 {port} 不可用，请手动启动微信开发者工具")
    return False


# ============================================================
# 测试发现与执行
# ============================================================

def discover_test_modules(script_dir):
    """发现所有测试模块"""
    modules = []
    script_path = Path(script_dir)
    for item in script_path.iterdir():
        if item.is_dir() and (item / "test_*.py" or any(item.glob("test_*.py"))):
            test_files = list(item.glob("test_*.py"))
            if test_files:
                modules.append({
                    "name": item.name,
                    "path": item,
                    "test_file": test_files[0],
                })
    return modules


def load_test_module(test_file):
    """动态加载测试模块"""
    spec = importlib.util.spec_from_file_location("test_module", test_file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def find_tester_class(module):
    """在模块中找到 Tester 类（包含 connect 方法的类）"""
    for name in dir(module):
        obj = getattr(module, name)
        if isinstance(obj, type) and hasattr(obj, "connect") and name.endswith("Tester"):
            return obj
    return None


def find_test_methods(tester):
    """找到所有 test_ 开头的方法"""
    methods = []
    for name in dir(tester):
        if name.startswith("test_") and callable(getattr(tester, name)):
            methods.append(name)
    return sorted(methods)


def _find_devtools_hwnd():
    """查找微信开发者工具窗口句柄"""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        import ctypes.wintypes

        user32 = ctypes.windll.user32
        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
        result = []

        def enum_callback(hwnd, _):
            if user32.IsWindowVisible(hwnd):
                length = user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buf = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buf, length + 1)
                    title = buf.value
                    if "微信开发者工具" in title or "devtools" in title.lower():
                        result.append(hwnd)
            return True

        user32.EnumWindows(WNDENUMPROC(enum_callback), 0)
        return result[0] if result else None
    except Exception:
        return None


def take_screenshot(mini, save_path):
    """截图并保存。短暂切前台截图后立刻恢复，对用户干扰最小。"""
    os.makedirs(os.path.dirname(save_path), exist_ok=True)

    if sys.platform == "win32":
        try:
            import ctypes
            user32 = ctypes.windll.user32

            SW_RESTORE = 9
            HWND_TOPMOST = -1
            HWND_NOTOPMOST = -2
            SWP_NOMOVE = 0x0002
            SWP_NOSIZE = 0x0001
            SWP_SHOWWINDOW = 0x0040

            # 记录当前前台窗口（用户的窗口）
            prev_hwnd = user32.GetForegroundWindow()

            hwnd = _find_devtools_hwnd()
            if hwnd:
                # 切到开发者工具前台
                user32.ShowWindow(hwnd, SW_RESTORE)
                user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
                user32.SetForegroundWindow(hwnd)
                user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
                time.sleep(0.3)

                # Minium 截图
                try:
                    mini.app.screen_shot(save_path)
                except Exception:
                    pass

                # 立刻恢复用户的前台窗口
                if prev_hwnd:
                    user32.SetForegroundWindow(prev_hwnd)

                if os.path.exists(save_path) and os.path.getsize(save_path) > 0:
                    return True
        except Exception:
            pass

    # 非 Windows 或上述方法失败，直接尝试 Minium
    try:
        mini.app.screen_shot(save_path)
        if os.path.exists(save_path) and os.path.getsize(save_path) > 0:
            return True
    except Exception:
        pass

    return False


def _need_pre_screenshot(method_name):
    """判断测试方法是否需要 pre+post 截图。
    导航类和操作类需要 pre+post（记录状态变化），展示类和校验类只需 post。"""
    # 展示类/校验类：只需要 post
    post_only_keywords = [
        "display", "show", "view", "list_page", "empty_",
        "format", "validation", "sort", "saved_contact",
    ]
    for kw in post_only_keywords:
        if kw in method_name:
            return False
    # 其他（导航类、操作类）：需要 pre+post
    return True


def run_module_tests(module_info, config, run_dir):
    """执行单个模块的所有测试，返回结果"""
    module_name = module_info["name"]
    test_file = module_info["test_file"]
    screenshot_dir = run_dir / "screenshots" / module_name
    screenshot_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n{'='*60}")
    print(f"模块: {module_name}")
    print(f"脚本: {test_file}")
    print(f"{'='*60}")

    # 加载模块并找到 Tester 类
    try:
        test_module = load_test_module(test_file)
    except Exception as e:
        print(f"  FAIL 加载模块失败: {e}")
        return {"module": module_name, "error": str(e), "results": []}

    TesterClass = find_tester_class(test_module)
    if TesterClass is None:
        print(f"  FAIL 未找到 Tester 类")
        return {"module": module_name, "error": "未找到 Tester 类", "results": []}

    # 创建 Tester 实例
    tester = TesterClass(port=config["minium"]["test_port"])
    try:
        tester.connect()
    except Exception as e:
        print(f"  FAIL 连接失败: {e}")
        return {"module": module_name, "error": f"连接失败: {e}", "results": []}

    # 执行每个测试方法
    test_methods = find_test_methods(tester)
    results = []

    for method_name in test_methods:
        test_id = method_name.upper().replace("TEST_", "TC-")
        print(f"\n  [{test_id}] {method_name}")

        # 判断截图策略：导航类/操作类需要 pre+post，展示类/校验类只需 post
        need_pre = _need_pre_screenshot(method_name)

        # 测试前截图（仅导航类和操作类）
        pre_screenshot = None
        if need_pre:
            pre_screenshot = screenshot_dir / f"{method_name}_pre.png"
            take_screenshot(tester.mini, str(pre_screenshot))

        # 执行测试
        start_time = time.time()
        status = "UNKNOWN"
        error_msg = ""
        try:
            result = getattr(tester, method_name)()
            elapsed = time.time() - start_time
            if result == "SKIP":
                status = "SKIP"
            elif method_name in tester.failed_steps:
                status = "FAIL"
            else:
                status = "PASS"
        except Exception as e:
            elapsed = time.time() - start_time
            status = "ERROR"
            error_msg = str(e)

        # 测试后截图
        post_screenshot = screenshot_dir / f"{method_name}_post.png"
        take_screenshot(tester.mini, str(post_screenshot))

        result_entry = {
            "test_id": test_id,
            "method": method_name,
            "status": status,
            "elapsed": round(elapsed, 2),
            "error": error_msg,
            "screenshot_post": str(post_screenshot) if post_screenshot.exists() else None,
        }
        if pre_screenshot and pre_screenshot.exists():
            result_entry["screenshot_pre"] = str(pre_screenshot)
        results.append(result_entry)

        status_icon = {"PASS": "OK", "FAIL": "FAIL", "SKIP": "SKIP", "ERROR": "ERR"}.get(status, "?")
        print(f"    {status_icon} {status} ({elapsed:.1f}s)")

    return {
        "module": module_name,
        "error": None,
        "results": results,
        "passed": tester.passed_steps,
        "failed": tester.failed_steps,
    }


# ============================================================
# AI 截图分析
# ============================================================

def analyze_screenshots_with_ai(module_results, config, run_dir):
    """用 MiMo Vision 分析截图。有 pre+post 时一起发送，AI 能看到状态变化。"""
    if not config.get("ai_analysis", {}).get("enabled", False):
        print("\n[AI 分析] 已禁用，跳过")
        return []

    try:
        from openai import OpenAI
    except ImportError:
        print("\n[AI 分析] 未安装 openai 库，跳过（pip install openai）")
        return []

    ai_cfg = config["ai_analysis"]
    print(f"\n[AI 分析] 使用 {ai_cfg.get('model', 'mimo-v2.5')} 分析截图...")
    client = OpenAI(
        base_url=ai_cfg["base_url"],
        api_key=ai_cfg["api_key"],
        timeout=float(ai_cfg.get("timeout", 120)),
    )
    analyses = []

    for result in module_results.get("results", []):
        if result["status"] == "SKIP":
            continue

        post_path = result.get("screenshot_post")
        pre_path = result.get("screenshot_pre")
        if not post_path or not os.path.exists(post_path):
            continue

        try:
            import base64

            # 构建图片内容：有 pre 时发两张，AI 看到前后对比
            image_content = []
            if pre_path and os.path.exists(pre_path):
                with open(pre_path, "rb") as f:
                    pre_data = base64.standard_b64encode(f.read()).decode("utf-8")
                image_content.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{pre_data}"},
                })
                prompt_prefix = (
                    f"这是微信小程序自动化测试的两张截图。\n"
                    f"第一张是**操作前**，第二张是**操作后**。\n"
                    f"测试用例: {result['test_id']} - {result['method']}\n"
                    f"测试结果: {result['status']}\n\n"
                    f"请分析：\n"
                    f"1. 操作前后的页面分别是什么？发生了什么变化？\n"
                    f"2. 页面状态是否正常？\n"
                    f"3. 是否有异常（报错、空白、卡死）？\n"
                    f"请用简短的中文回答。"
                )
            else:
                prompt_prefix = (
                    f"这是微信小程序自动化测试的截图。\n"
                    f"测试用例: {result['test_id']} - {result['method']}\n"
                    f"测试结果: {result['status']}\n\n"
                    f"请分析这张截图：\n"
                    f"1. 当前在哪个页面？\n"
                    f"2. 页面状态是否正常？\n"
                    f"3. 是否有异常（报错、空白、卡死）？\n"
                    f"请用简短的中文回答。"
                )

            with open(post_path, "rb") as f:
                post_data = base64.standard_b64encode(f.read()).decode("utf-8")
            image_content.append({
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{post_data}"},
            })

            # 重试逻辑（网络可能不稳定）
            analysis_text = None
            for attempt in range(3):
                try:
                    response = client.chat.completions.create(
                        model=ai_cfg.get("model", "mimo-v2.5"),
                        max_tokens=ai_cfg.get("max_tokens", 4096),
                        messages=[{
                            "role": "user",
                            "content": image_content + [{"type": "text", "text": prompt_prefix}],
                        }],
                    )
                    analysis_text = response.choices[0].message.content
                    break
                except Exception as retry_e:
                    if attempt < 2:
                        print(f"    [RETRY] {attempt+1}/3: {retry_e}")
                        time.sleep(3)
                    else:
                        raise retry_e

            if analysis_text:
                analyses.append({
                    "test_id": result["test_id"],
                    "analysis": analysis_text,
                    "screenshot": post_path,
                })
                print(f"  {result['test_id']}: {analysis_text[:80]}...")

        except Exception as e:
            print(f"  {result['test_id']}: 分析失败 - {e}")

    return analyses


# ============================================================
# 报告生成
# ============================================================

def generate_report(all_module_results, analyses, config, run_dir):
    """生成 markdown 测试报告"""
    report_path = run_dir / "report.md"
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    total = sum(len(m["results"]) for m in all_module_results)
    passed = sum(1 for m in all_module_results for r in m["results"] if r["status"] == "PASS")
    failed = sum(1 for m in all_module_results for r in m["results"] if r["status"] == "FAIL")
    errors = sum(1 for m in all_module_results for r in m["results"] if r["status"] == "ERROR")
    skipped = sum(1 for m in all_module_results for r in m["results"] if r["status"] == "SKIP")

    lines = [
        f"# AI 测试报告",
        f"",
        f"## 基本信息",
        f"",
        f"| 项目 | 内容 |",
        f"|------|------|",
        f"| **项目** | {config['project']['name']} |",
        f"| **执行时间** | {now} |",
        f"| **测试环境** | 微信开发者工具（IDE 模式），端口 {config['minium']['test_port']} |",
        f"",
        f"## 执行摘要",
        f"",
        f"| 指标 | 数量 |",
        f"|------|------|",
        f"| 用例总数 | {total} |",
        f"| 通过 | {passed} |",
        f"| 失败 | {failed} |",
        f"| 错误 | {errors} |",
        f"| 跳过 | {skipped} |",
        f"| 通过率 | {passed}/{total} ({passed*100//total if total else 0}%) |",
        f"",
    ]

    # 各模块详情
    for module_result in all_module_results:
        module_name = module_result["module"]
        lines.append(f"## 模块: {module_name}")
        lines.append(f"")
        lines.append(f"| 用例ID | 方法 | 状态 | 耗时 | 截图 |")
        lines.append(f"|--------|------|------|------|------|")

        for r in module_result["results"]:
            status_icon = {"PASS": "PASS", "FAIL": "FAIL", "SKIP": "SKIP", "ERROR": "ERROR"}.get(r["status"], "?")
            screenshot_link = ""
            if r.get("screenshot_pre") and r.get("screenshot_post"):
                pre_rel = os.path.relpath(r["screenshot_pre"], run_dir)
                post_rel = os.path.relpath(r["screenshot_post"], run_dir)
                screenshot_link = f"[前]({pre_rel}) [后]({post_rel})"
            elif r.get("screenshot_post"):
                post_rel = os.path.relpath(r["screenshot_post"], run_dir)
                screenshot_link = f"[截图]({post_rel})"
            lines.append(f"| {r['test_id']} | {r['method']} | {status_icon} | {r['elapsed']}s | {screenshot_link} |")

        lines.append(f"")

        # 失败详情
        failures = [r for r in module_result["results"] if r["status"] in ("FAIL", "ERROR")]
        if failures:
            lines.append(f"### 失败详情")
            lines.append(f"")
            for r in failures:
                lines.append(f"- **{r['test_id']}**: {r.get('error', '断言失败')}")
            lines.append(f"")

    # AI 分析结果
    if analyses:
        lines.append(f"## AI 截图分析")
        lines.append(f"")
        for a in analyses:
            lines.append(f"### {a['test_id']}")
            lines.append(f"")
            lines.append(f"{a['analysis']}")
            lines.append(f"")

    # 写入报告
    report_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n[报告] 已生成: {report_path}")
    return report_path


def update_coverage_matrix(all_module_results, config):
    """更新 coverage-matrix.md"""
    matrix_path = Path(__file__).parent.parent / "coverage-matrix.md"
    if not matrix_path.exists():
        return

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    content = matrix_path.read_text(encoding="utf-8")

    # 简单追加更新日志
    update_entry = f"| {now} | 执行测试 | "
    for m in all_module_results:
        total = len(m["results"])
        passed = sum(1 for r in m["results"] if r["status"] == "PASS")
        update_entry += f"{m['module']}: {passed}/{total} 通过; "
    update_entry += " |\n"

    if "## 更新日志" in content:
        content = content.replace(
            "## 更新日志\n",
            f"## 更新日志\n{update_entry}",
        )
    else:
        content += f"\n## 更新日志\n{update_entry}"

    matrix_path.write_text(content, encoding="utf-8")
    print(f"[覆盖矩阵] 已更新: {matrix_path}")


# ============================================================
# AI 覆盖率分析
# ============================================================

def analyze_coverage_gaps(all_module_results, config, run_dir):
    """AI 覆盖率分析：对比知识库，找出未覆盖的页面和场景。"""
    if not config.get("ai_analysis", {}).get("enabled", False):
        print("\n[覆盖率分析] AI 分析已禁用，跳过")
        return None

    try:
        from openai import OpenAI
    except ImportError:
        print("\n[覆盖率分析] 未安装 openai 库，跳过")
        return None

    ai_cfg = config["ai_analysis"]
    coverage_cfg = ai_cfg.get("coverage_analysis", {})
    if not coverage_cfg.get("enabled", True):
        print("\n[覆盖率分析] 已禁用，跳过")
        return None

    print(f"\n[覆盖率分析] 使用 {ai_cfg.get('model', 'mimo-v2.5')} 分析覆盖率...")

    # 读取知识库上下文
    kb_dir = Path(__file__).parent.parent
    page_map = ""
    coverage_matrix = ""
    try:
        page_map = (kb_dir / "page-map.md").read_text(encoding="utf-8")
    except Exception:
        page_map = "（page-map.md 不存在）"
    try:
        coverage_matrix = (kb_dir / "coverage-matrix.md").read_text(encoding="utf-8")
    except Exception:
        coverage_matrix = "（coverage-matrix.md 不存在）"

    # 收集本次执行的用例清单
    executed_cases = []
    for module_result in all_module_results:
        for r in module_result["results"]:
            executed_cases.append(f"- {r['test_id']} {r['method']} → {r['status']}")

    # 收集截图路径（限制数量避免 token 爆炸）
    max_images = coverage_cfg.get("max_images", 11)
    screenshot_paths = []
    for module_result in all_module_results:
        for r in module_result["results"]:
            if r["status"] == "SKIP":
                continue
            post = r.get("screenshot_post")
            if post and os.path.exists(post):
                screenshot_paths.append(post)
            if len(screenshot_paths) >= max_images:
                break
        if len(screenshot_paths) >= max_images:
            break

    if not screenshot_paths:
        print("[覆盖率分析] 无可用截图，跳过")
        return None

    # 构建 prompt
    prompt = (
        "你是微信小程序自动化测试的覆盖率分析专家。\n\n"
        "## 任务\n"
        "分析测试截图，对比已知页面地图和已执行用例，找出未覆盖的测试场景。\n\n"
        "## 已知页面地图\n"
        f"{page_map}\n\n"
        "## 已执行的测试用例\n"
        + "\n".join(executed_cases) + "\n\n"
        "## 分析要求\n"
        "1. 每张截图对应哪个页面？页面上有哪些可交互元素？\n"
        "2. 已执行的用例覆盖了哪些场景？\n"
        "3. 还有哪些场景没有被覆盖？（边界条件、异常流程、交互细节）\n"
        "4. 建议补充哪些测试用例？\n\n"
        "## 输出格式\n"
        "请用以下 JSON 格式输出（不要包含其他内容）：\n"
        '```json\n'
        '{\n'
        '  "pages_analyzed": [\n'
        '    {"page": "页面名", "elements": ["元素1", "元素2"], "covered_scenarios": ["场景1"], "gaps": ["未覆盖场景1"]}\n'
        '  ],\n'
        '  "suggested_cases": [\n'
        '    {"name": "用例名", "description": "描述", "priority": "P0/P1/P2", "page": "所属页面"}\n'
        '  ],\n'
        '  "summary": "一句话总结覆盖率情况"\n'
        '}\n'
        '```'
    )

    # 构建图片内容
    import base64
    image_content = []
    for path in screenshot_paths:
        with open(path, "rb") as f:
            img_data = base64.standard_b64encode(f.read()).decode("utf-8")
        image_content.append({
            "type": "image_url",
            "image_url": {"url": f"data:image/png;base64,{img_data}"},
        })

    client = OpenAI(
        base_url=ai_cfg["base_url"],
        api_key=ai_cfg["api_key"],
        timeout=float(ai_cfg.get("timeout", 120)),
    )

    # 重试逻辑
    result_text = None
    for attempt in range(3):
        try:
            response = client.chat.completions.create(
                model=ai_cfg.get("model", "mimo-v2.5"),
                max_tokens=ai_cfg.get("max_tokens", 4096),
                messages=[{
                    "role": "user",
                    "content": image_content + [{"type": "text", "text": prompt}],
                }],
            )
            result_text = response.choices[0].message.content
            break
        except Exception as e:
            if attempt < 2:
                print(f"    [RETRY] {attempt+1}/3: {e}")
                time.sleep(3)
            else:
                print(f"[覆盖率分析] 失败: {e}")
                return None

    if not result_text:
        print("[覆盖率分析] AI 返回为空")
        return None

    # 解析 JSON 结果
    import json
    try:
        # 提取 JSON 块
        if "```json" in result_text:
            json_str = result_text.split("```json")[1].split("```")[0].strip()
        elif "```" in result_text:
            json_str = result_text.split("```")[1].split("```")[0].strip()
        else:
            json_str = result_text.strip()
        analysis = json.loads(json_str)
    except (json.JSONDecodeError, IndexError):
        # JSON 解析失败，保存原始文本
        analysis = {"raw_text": result_text, "pages_analyzed": [], "suggested_cases": [], "summary": "JSON 解析失败，请查看原始输出"}

    # 写入覆盖率分析报告
    analysis_path = run_dir / "coverage-analysis.md"
    lines = [
        "# AI 覆盖率分析报告",
        "",
        f"## 摘要",
        "",
        f"{analysis.get('summary', '无')}",
        "",
        "## 页面分析",
        "",
    ]
    for p in analysis.get("pages_analyzed", []):
        lines.append(f"### {p.get('page', '未知页面')}")
        lines.append(f"")
        if p.get("elements"):
            lines.append(f"- **可交互元素**: {', '.join(p['elements'])}")
        if p.get("covered_scenarios"):
            lines.append(f"- **已覆盖**: {', '.join(p['covered_scenarios'])}")
        if p.get("gaps"):
            lines.append(f"- **未覆盖**: {', '.join(p['gaps'])}")
        lines.append(f"")

    if analysis.get("suggested_cases"):
        lines.append("## 建议补充的测试用例")
        lines.append("")
        lines.append("| 用例名 | 描述 | 优先级 | 所属页面 |")
        lines.append("|--------|------|--------|----------|")
        for c in analysis["suggested_cases"]:
            lines.append(f"| {c.get('name', '')} | {c.get('description', '')} | {c.get('priority', '')} | {c.get('page', '')} |")
        lines.append("")

    if analysis.get("raw_text"):
        lines.append("## 原始输出")
        lines.append("")
        lines.append(analysis["raw_text"])
        lines.append("")

    analysis_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[覆盖率分析] 已生成: {analysis_path}")

    return analysis


def update_knowledge_base(analysis, config):
    """将覆盖率分析结果写回知识库（coverage-matrix.md 和 page-map.md）。"""
    if not analysis:
        return

    kb_dir = Path(__file__).parent.parent

    # 更新 coverage-matrix.md 的"未覆盖页面"表格
    matrix_path = kb_dir / "coverage-matrix.md"
    if matrix_path.exists() and analysis.get("suggested_cases"):
        content = matrix_path.read_text(encoding="utf-8")
        # 构建未覆盖场景条目
        gap_entries = ""
        for case in analysis.get("suggested_cases", []):
            page = case.get("page", "未知")
            name = case.get("name", "")
            desc = case.get("description", "")
            priority = case.get("priority", "P2")
            gap_entries += f"| {name} | {desc} | - | {priority} |\n"

        if gap_entries and "## 未覆盖场景（AI 发现）" not in content:
            gap_section = (
                f"\n## 未覆盖场景（AI 发现）\n\n"
                f"| 用例名 | 描述 | 已有脚本 | 优先级 |\n"
                f"|--------|------|----------|--------|\n"
                f"{gap_entries}"
            )
            # 在"更新日志"之前插入
            if "## 更新日志" in content:
                content = content.replace("## 更新日志", gap_section + "\n## 更新日志")
            else:
                content += gap_section
            matrix_path.write_text(content, encoding="utf-8")
            print(f"[知识库] 已更新 coverage-matrix.md（{len(analysis.get('suggested_cases', []))} 条未覆盖场景）")

    # 更新 page-map.md 的"待发现页面"
    page_map_path = kb_dir / "page-map.md"
    if page_map_path.exists() and analysis.get("pages_analyzed"):
        content = page_map_path.read_text(encoding="utf-8")
        known_pages = content  # 用于判断是否已存在
        new_pages = ""
        for p in analysis["pages_analyzed"]:
            page_name = p.get("page", "")
            if page_name and page_name not in known_pages:
                elements = ", ".join(p.get("elements", []))
                new_pages += f"- **{page_name}** — 元素: {elements}\n"

        if new_pages and "## 待发现页面" in content:
            # 在"待发现页面"标记后追加
            content = content.replace(
                "<!-- AI 在测试过程中发现的新页面会自动记录在这里 -->",
                "<!-- AI 在测试过程中发现的新页面会自动记录在这里 -->\n" + new_pages,
            )
            page_map_path.write_text(content, encoding="utf-8")
            print(f"[知识库] 已更新 page-map.md（发现新页面）")


# ============================================================
# 主流程
# ============================================================

def main():
    parser = argparse.ArgumentParser(description="AI 测试运行器")
    parser.add_argument("--config", help="配置文件路径", default=None)
    parser.add_argument("--module", help="指定模块名", default=None)
    parser.add_argument("--check", action="store_true", help="只检查环境")
    parser.add_argument("--build", action="store_true", help="编译前端代码（弹出独立窗口，编译完后需重新运行）")
    args = parser.parse_args()

    # 加载配置
    config = load_config(args.config)
    project_path = Path(config["project"]["path"])
    test_dir = project_path / config["project"]["test_dir"]

    print(f"{'='*60}")
    print(f"AI 测试运行器")
    print(f"项目: {config['project']['name']}")
    print(f"{'='*60}")

    # --build: 只编译，编译完退出
    if args.build:
        build_frontend(config)

    # 检查端口是否就绪
    port = config["minium"]["test_port"]
    if check_port(port):
        print(f"\n[环境] 端口 {port} 已就绪")
    else:
        if not check_environment(config):
            sys.exit(1)

    if args.check:
        print("\n环境检查通过!")
        sys.exit(0)

    # 创建本次运行目录
    run_time = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = Path(__file__).parent.parent / "outputs" / f"run_{run_time}"
    run_dir.mkdir(parents=True, exist_ok=True)

    # 发现测试模块
    modules = discover_test_modules(test_dir)
    if args.module:
        modules = [m for m in modules if m["name"] == args.module]

    if not modules:
        print(f"\nFAIL 未发现测试模块（搜索目录: {test_dir}）")
        sys.exit(1)

    print(f"\n发现 {len(modules)} 个测试模块: {[m['name'] for m in modules]}")

    # 执行测试
    all_results = []
    for module_info in modules:
        result = run_module_tests(module_info, config, run_dir)
        all_results.append(result)

    # AI 截图分析
    analyses = []
    for module_result in all_results:
        if module_result.get("error"):
            continue
        module_analyses = analyze_screenshots_with_ai(module_result, config, run_dir)
        analyses.extend(module_analyses)

    # AI 覆盖率分析
    coverage_analysis = analyze_coverage_gaps(all_results, config, run_dir)

    # 更新知识库
    update_knowledge_base(coverage_analysis, config)

    # 生成报告
    report_path = generate_report(all_results, analyses, config, run_dir)

    # 更新覆盖矩阵
    update_coverage_matrix(all_results, config)

    # 汇总
    total = sum(len(m["results"]) for m in all_results)
    passed = sum(1 for m in all_results for r in m["results"] if r["status"] == "PASS")
    failed = sum(1 for m in all_results for r in m["results"] if r["status"] in ("FAIL", "ERROR"))

    print(f"\n{'='*60}")
    print(f"执行完成: {passed}/{total} 通过, {failed} 失败")
    print(f"报告: {report_path}")
    if coverage_analysis:
        print(f"覆盖率分析: {run_dir / 'coverage-analysis.md'}")
    print(f"截图: {run_dir / 'screenshots'}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
