# -*- coding: utf-8 -*-
"""
AI 全自动探索测试脚本
自主探索小程序页面、发现测试场景、生成测试脚本并执行。

使用方式:
  python scripts/ai_explorer.py --entry "/packageAiContact/pages/callList/index"
  python scripts/ai_explorer.py --entry "/packageNewModule/pages/index" --explore-only
  python scripts/ai_explorer.py --from-plan outputs/explore_xxx/test-plan.md
"""
import os
import sys
import json
import time
import yaml
import argparse
import subprocess
import importlib.util
from datetime import datetime
from pathlib import Path
from collections import deque

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


# ============================================================
# 配置
# ============================================================

def load_config(config_path=None):
    if config_path is None:
        config_path = Path(__file__).parent.parent / "config.yaml"
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_explorer_config(config):
    return config.get("explorer", {
        "max_pages": 10,
        "max_depth": 3,
        "click_wait": 2,
    })


# ============================================================
# Minium 连接（复用 ai_test_runner 的模式）
# ============================================================

def connect_minium(config):
    """连接 Minium，返回 mini 实例"""
    import minium
    minium_cfg = config["minium"]
    conf = {
        "platform": minium_cfg.get("platform", "ide"),
        "app": minium_cfg.get("app", "wx"),
        "test_port": minium_cfg.get("test_port", 9420),
        "auto_authorize": minium_cfg.get("auto_authorize", True),
        "remote_connect_timeout": minium_cfg.get("remote_connect_timeout", 600),
        "request_timeout": minium_cfg.get("request_timeout", 300),
        "wait_timeout": minium_cfg.get("wait_timeout", 60),
    }
    print("[连接] 创建 Minium 实例...")
    mini = minium.Minium(conf=conf)
    print("  OK 连接成功!")
    return mini


# ============================================================
# 截图（复用 ai_test_runner 的前台切换逻辑）
# ============================================================

def _find_devtools_hwnd():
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
            prev_hwnd = user32.GetForegroundWindow()
            hwnd = _find_devtools_hwnd()
            if hwnd:
                user32.ShowWindow(hwnd, SW_RESTORE)
                user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
                user32.SetForegroundWindow(hwnd)
                user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
                time.sleep(0.3)
                try:
                    mini.app.screen_shot(save_path)
                except Exception:
                    pass
                if prev_hwnd:
                    user32.SetForegroundWindow(prev_hwnd)
                if os.path.exists(save_path) and os.path.getsize(save_path) > 0:
                    return True
        except Exception:
            pass
    try:
        mini.app.screen_shot(save_path)
        if os.path.exists(save_path) and os.path.getsize(save_path) > 0:
            return True
    except Exception:
        pass
    return False


# ============================================================
# JS 注入：页面 DOM 提取
# ============================================================

def extract_page_info(mini):
    """通过 Minium API 提取当前页面的元素和数据信息"""
    try:
        page_path = mini.page.path
        elements = []

        # 用 Minium API 遍历常见选择器提取元素
        selectors = ["view", "text", "button", "image", "navigator", "input", "textarea"]
        seen = set()
        for sel in selectors:
            try:
                els = mini.page.get_elements(sel)
                if not els:
                    continue
                for el in els:
                    try:
                        text = ""
                        try:
                            text = (el.text or "").strip()[:50]
                        except Exception:
                            pass
                        class_name = ""
                        try:
                            cls_val = el.attribute("class") or ""
                            class_name = " ".join(cls_val) if isinstance(cls_val, list) else str(cls_val)
                        except Exception:
                            pass

                        dedup_key = f"{sel}:{class_name}:{text}"
                        if dedup_key in seen:
                            continue
                        seen.add(dedup_key)

                        clickable = sel in ("button", "navigator")
                        try:
                            bindtap = el.attribute("bindtap")
                            if bindtap is not None:
                                clickable = True
                        except Exception:
                            pass

                        is_input = sel in ("input", "textarea")

                        rect = {}
                        try:
                            r = el.rect
                            rect = {"x": int(r.get("left", 0)), "y": int(r.get("top", 0)),
                                    "w": int(r.get("width", 0)), "h": int(r.get("height", 0))}
                        except Exception:
                            pass

                        if text or class_name:
                            elements.append({
                                "tag": sel,
                                "class": class_name[:80],
                                "text": text,
                                "clickable": clickable,
                                "input": is_input,
                                "rect": rect,
                            })
                    except Exception:
                        continue
            except Exception:
                continue

        # 提取页面 data keys
        data_keys = []
        try:
            js = """function() {
                var pages = getCurrentPages();
                if (pages.length === 0) return [];
                return Object.keys(pages[pages.length - 1].data || {});
            }"""
            result = mini.connection.send("App.callFunction", {"functionDeclaration": js, "args": []})
            if result and isinstance(result, dict):
                inner = result.get("result", {})
                if isinstance(inner, dict):
                    inner = inner.get("result", [])
                if isinstance(inner, list):
                    data_keys = inner
        except Exception:
            pass

        return {
            "path": page_path,
            "elements": elements,
            "data_keys": data_keys,
        }
    except Exception as e:
        print(f"  [WARN] 页面信息提取失败: {e}")
        return None


# ============================================================
# 阶段 1：页面探索（BFS）
# ============================================================

def explore_pages(mini, entry_path, explorer_cfg, output_dir):
    """BFS 探索页面，返回页面图谱"""
    max_pages = explorer_cfg.get("max_pages", 10)
    max_depth = explorer_cfg.get("max_depth", 3)
    click_wait = explorer_cfg.get("click_wait", 2)

    pages_graph = {}  # path -> {elements, screenshot, depth}
    visited = set()
    queue = deque()

    screenshots_dir = output_dir / "screenshots"
    screenshots_dir.mkdir(parents=True, exist_ok=True)

    # 导航到入口页（确保路径以 / 开头）
    if not entry_path.startswith("/"):
        entry_path = "/" + entry_path
    print(f"\n[探索] 导航到入口页: {entry_path}")
    mini.app.relaunch(entry_path)
    time.sleep(3)

    # 提取入口页信息
    info = extract_page_info(mini)
    page_path = info.get("path", entry_path.lstrip("/")) if info else entry_path.lstrip("/")
    visited.add(page_path)

    screenshot_path = screenshots_dir / f"{page_path.replace('/', '_')}.png"
    take_screenshot(mini, str(screenshot_path))

    pages_graph[page_path] = {
        "path": page_path,
        "entry": entry_path,
        "elements": info.get("elements", []) if info else [],
        "data_keys": info.get("data_keys", []) if info else [],
        "screenshot": str(screenshot_path),
        "depth": 0,
        "discovered_from": None,
        "click_target": None,
    }
    print(f"  发现页面: {page_path} ({len(pages_graph[page_path]['elements'])} 个元素)")

    # 找到可点击元素，加入队列（只选有 class 的真正可交互元素）
    clickable = [e for e in pages_graph[page_path]["elements"]
                 if e.get("clickable") and e.get("class", "").strip()]
    # 去重：同一 class 只取一个
    seen_classes = set()
    for elem in clickable:
        cls = elem.get("class", "").split()[0]
        if cls in seen_classes:
            continue
        seen_classes.add(cls)
        queue.append((page_path, elem, 1))

    # BFS
    while queue and len(pages_graph) < max_pages:
        parent_path, elem, depth = queue.popleft()
        if depth > max_depth:
            continue

        elem_text = elem.get("text", "")[:30]
        elem_class = elem.get("class", "")[:30]
        print(f"\n  [点击] depth={depth} '{elem_text}' ({elem_class})")

        # 导航回父页面
        current_path = _get_current_page_path(mini)
        if current_path != parent_path:
            parent_entry = pages_graph[parent_path].get("entry", "")
            if not parent_entry:
                parent_entry = entry_path
            try:
                mini.app.relaunch(parent_entry)
                time.sleep(3)
            except Exception as e:
                print(f"    导航回父页面失败: {e}")
                # 尝试用初始入口页
                try:
                    mini.app.relaunch(entry_path)
                    time.sleep(3)
                except Exception:
                    continue

        # 点击元素
        clicked = _click_element(mini, elem)
        if not clicked:
            print(f"    跳过（点击失败）")
            continue

        time.sleep(click_wait)

        # 检查页面是否变化
        new_info = extract_page_info(mini)
        new_path = new_info.get("path", "") if new_info else ""
        if not new_path:
            print(f"    跳过（无法获取页面路径）")
            continue

        if new_path not in visited and new_path != parent_path:
            visited.add(new_path)
            screenshot_path = screenshots_dir / f"{new_path.replace('/', '_')}.png"
            take_screenshot(mini, str(screenshot_path))

            pages_graph[new_path] = {
                "path": new_path,
                "entry": "/" + new_path,
                "elements": new_info.get("elements", []) if new_info else [],
                "data_keys": new_info.get("data_keys", []) if new_info else [],
                "screenshot": str(screenshot_path),
                "depth": depth,
                "discovered_from": parent_path,
                "click_target": elem_text,
            }
            print(f"    新页面: {new_path} ({len(pages_graph[new_path]['elements'])} 个元素)")

            # 新页面的可点击元素加入队列（去重，只选有 class 的）
            new_clickable = [e for e in pages_graph[new_path]["elements"]
                             if e.get("clickable") and e.get("class", "").strip()]
            seen_new = set()
            for nc in new_clickable:
                nc_cls = nc.get("class", "").split()[0]
                if nc_cls in seen_new:
                    continue
                seen_new.add(nc_cls)
                queue.append((new_path, nc, depth + 1))

        elif new_path == parent_path:
            # 点击未导致页面跳转，跳过
            pass
        else:
            print(f"    已访问: {new_path}")

    # 保存页面图谱
    graph_path = output_dir / "pages.json"
    with open(graph_path, "w", encoding="utf-8") as f:
        json.dump(pages_graph, f, ensure_ascii=False, indent=2)
    print(f"\n[探索] 完成! 发现 {len(pages_graph)} 个页面/弹窗")
    print(f"  图谱: {graph_path}")

    return pages_graph


def _get_current_page_path(mini):
    try:
        info = extract_page_info(mini)
        return info.get("path", "") if info else ""
    except Exception:
        return ""


def _click_element(mini, elem):
    """点击页面元素（优先用选择器，回退用坐标）"""
    class_name = elem.get("class", "")
    tag = elem.get("tag", "view")

    # 优先：用 class 选择器 tap
    if class_name and isinstance(class_name, str) and class_name.strip():
        first_class = class_name.split()[0]
        selector = f".{first_class}"
        try:
            els = mini.page.get_elements(selector)
            if els and len(els) > 0:
                els[0].tap()
                return True
        except Exception:
            pass

    # 回退：用坐标点击
    rect = elem.get("rect", {})
    x = rect.get("x", 0) + rect.get("w", 0) // 2
    y = rect.get("y", 0) + rect.get("h", 0) // 2
    if x <= 0 or y <= 0:
        return False
    try:
        mini.app.click(x, y)
        return True
    except Exception:
        return False


def _dismiss_popup(mini):
    """尝试关闭弹窗（点取消或返回）"""
    # 尝试点击取消按钮
    try:
        cancel_js = """function() {
            var els = document.querySelectorAll('[class*="cancel"], [class*="Cancel"]');
            for (var i = 0; i < els.length; i++) {
                var rect = els[i].getBoundingClientRect();
                if (rect.width > 0 && rect.height > 0) {
                    return {x: rect.x + rect.width/2, y: rect.y + rect.height/2};
                }
            }
            return null;
        }"""
        result = mini.connection.send("App.callFunction", {
            "functionDeclaration": cancel_js,
            "args": []
        })
        if result and isinstance(result, dict):
            inner = result.get("result", {})
            if isinstance(inner, dict):
                inner = inner.get("result", {})
            if inner and isinstance(inner, dict) and "x" in inner:
                mini.app.click(inner["x"], inner["y"])
                time.sleep(0.5)
                return
    except Exception:
        pass
    # 回退：点击屏幕中央偏上（通常是弹窗外部区域）
    try:
        mini.app.click(10, 10)
        time.sleep(0.5)
    except Exception:
        pass


# ============================================================
# 阶段 2：场景分析
# ============================================================

def analyze_scenarios(pages_graph, config, output_dir):
    """用 AI 分析页面图谱，生成测试计划"""
    ai_cfg = config.get("ai_analysis", {})
    if not ai_cfg.get("enabled", False):
        print("\n[场景分析] AI 分析已禁用，跳过")
        return None

    try:
        from openai import OpenAI
    except ImportError:
        print("\n[场景分析] 未安装 openai 库，跳过")
        return None

    print(f"\n[场景分析] 使用 {ai_cfg.get('model', 'mimo-v2.5')} 分析页面...")

    # 读取知识库上下文
    kb_dir = Path(__file__).parent.parent
    page_map = ""
    try:
        page_map = (kb_dir / "page-map.md").read_text(encoding="utf-8")
    except Exception:
        page_map = "(无)"

    # 构建元素摘要
    pages_summary = []
    for path, info in pages_graph.items():
        clickable = [e for e in info.get("elements", []) if e.get("clickable")]
        inputs = [e for e in info.get("elements", []) if e.get("input")]
        texts = [e for e in info.get("elements", []) if not e.get("clickable") and not e.get("input")]
        pages_summary.append({
            "path": path,
            "clickable": [f"{e.get('text', '')[:30]} ({e.get('class', '')[:20]})" for e in clickable[:15]],
            "inputs": [f"{e.get('text', '')[:30]} ({e.get('class', '')[:20]})" for e in inputs[:5]],
            "texts": [e.get("text", "")[:40] for e in texts[:10]],
            "depth": info.get("depth", 0),
            "from": info.get("discovered_from", ""),
            "via": info.get("click_target", ""),
        })

    prompt = (
        "你是微信小程序自动化测试专家。\n\n"
        "## 任务\n"
        "根据页面探索结果，分析每个页面的功能，设计测试场景，生成测试计划。\n\n"
        "## 已知页面地图\n"
        f"{page_map}\n\n"
        "## 本次探索发现的页面\n"
        + json.dumps(pages_summary, ensure_ascii=False, indent=2) + "\n\n"
        "## 分析要求\n"
        "1. 每个页面的核心功能是什么？\n"
        "2. 页面间的导航关系\n"
        "3. 需要测试的场景（按优先级 P0/P1/P2）\n"
        "4. 每个测试场景的具体步骤和预期结果\n\n"
        "## 输出格式\n"
        "请用以下 JSON 格式输出（不要包含其他内容）：\n"
        '```json\n'
        '{\n'
        '  "module_name": "模块名（英文，如 contact）",\n'
        '  "pages": [\n'
        '    {"path": "页面路径", "name": "页面中文名", "function": "功能描述"}\n'
        '  ],\n'
        '  "test_cases": [\n'
        '    {\n'
        '      "id": "TC-MODULE-001",\n'
        '      "name": "test_method_name",\n'
        '      "title": "用例标题（中文）",\n'
        '      "description": "详细描述",\n'
        '      "priority": "P0/P1/P2",\n'
        '      "page": "页面路径",\n'
        '      "steps": ["步骤1", "步骤2"],\n'
        '      "expected": "预期结果"\n'
        '    }\n'
        '  ],\n'
        '  "navigation": [{"from": "页面A", "to": "页面B", "trigger": "触发方式"}],\n'
        '  "summary": "一句话总结"\n'
        '}\n'
        '```'
    )

    # 收集截图
    import base64
    image_content = []
    max_images = ai_cfg.get("coverage_analysis", {}).get("max_images", 11)
    count = 0
    for path, info in pages_graph.items():
        screenshot = info.get("screenshot")
        if screenshot and os.path.exists(screenshot):
            with open(screenshot, "rb") as f:
                img_data = base64.standard_b64encode(f.read()).decode("utf-8")
            image_content.append({
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{img_data}"},
            })
            count += 1
            if count >= max_images:
                break

    client = OpenAI(
        base_url=ai_cfg["base_url"],
        api_key=ai_cfg["api_key"],
        timeout=float(ai_cfg.get("timeout", 120)),
    )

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
                print(f"  [RETRY] {attempt+1}/3: {e}")
                time.sleep(3)
            else:
                print(f"  [FAIL] 场景分析失败: {e}")
                return None

    if not result_text:
        print("[场景分析] AI 返回为空")
        return None

    # 解析 JSON
    try:
        if "```json" in result_text:
            json_str = result_text.split("```json")[1].split("```")[0].strip()
        elif "```" in result_text:
            json_str = result_text.split("```")[1].split("```")[0].strip()
        else:
            json_str = result_text.strip()
        test_plan = json.loads(json_str)
    except (json.JSONDecodeError, IndexError):
        test_plan = {
            "raw_text": result_text,
            "module_name": "unknown",
            "pages": [],
            "test_cases": [],
            "summary": "JSON 解析失败",
        }

    # 写入测试计划
    plan_path = output_dir / "test-plan.md"
    lines = [
        f"# 测试计划 - {test_plan.get('module_name', 'unknown')}",
        "",
        f"## 摘要",
        f"{test_plan.get('summary', '')}",
        "",
        "## 页面清单",
        "",
        "| 页面路径 | 名称 | 功能 |",
        "|----------|------|------|",
    ]
    for p in test_plan.get("pages", []):
        lines.append(f"| {p.get('path', '')} | {p.get('name', '')} | {p.get('function', '')} |")

    lines.extend(["", "## 测试用例", ""])
    lines.append("| ID | 方法名 | 标题 | 优先级 | 页面 |")
    lines.append("|-----|--------|------|--------|------|")
    for tc in test_plan.get("test_cases", []):
        lines.append(f"| {tc.get('id', '')} | {tc.get('name', '')} | {tc.get('title', '')} | {tc.get('priority', '')} | {tc.get('page', '')} |")

    lines.extend(["", "## 详细用例", ""])
    for tc in test_plan.get("test_cases", []):
        lines.append(f"### {tc.get('id', '')} - {tc.get('title', '')}")
        lines.append(f"")
        lines.append(f"- **方法名**: `{tc.get('name', '')}`")
        lines.append(f"- **优先级**: {tc.get('priority', '')}")
        lines.append(f"- **页面**: {tc.get('page', '')}")
        lines.append(f"- **描述**: {tc.get('description', '')}")
        lines.append(f"- **步骤**:")
        for i, step in enumerate(tc.get("steps", []), 1):
            lines.append(f"  {i}. {step}")
        lines.append(f"- **预期**: {tc.get('expected', '')}")
        lines.append("")

    if test_plan.get("navigation"):
        lines.extend(["## 导航关系", ""])
        lines.append("| 从 | 到 | 触发方式 |")
        lines.append("|-----|-----|----------|")
        for nav in test_plan["navigation"]:
            lines.append(f"| {nav.get('from', '')} | {nav.get('to', '')} | {nav.get('trigger', '')} |")
        lines.append("")

    if test_plan.get("raw_text"):
        lines.extend(["## 原始输出", "", test_plan["raw_text"], ""])

    plan_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[场景分析] 测试计划已生成: {plan_path}")

    # 同时保存 JSON
    json_path = output_dir / "test-plan.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(test_plan, f, ensure_ascii=False, indent=2)

    return test_plan


# ============================================================
# 阶段 3：脚本生成
# ============================================================

def generate_test_script(test_plan, config, output_dir):
    """用 AI 生成测试脚本"""
    ai_cfg = config.get("ai_analysis", {})
    if not ai_cfg.get("enabled", False):
        print("\n[脚本生成] AI 分析已禁用，跳过")
        return None

    try:
        from openai import OpenAI
    except ImportError:
        print("\n[脚本生成] 未安装 openai 库，跳过")
        return None

    print(f"\n[脚本生成] 使用 {ai_cfg.get('model', 'mimo-v2.5')} 生成脚本...")

    # 读取现有测试脚本作为代码风格参考
    project_path = Path(config["project"]["path"])
    test_dir = project_path / config["project"]["test_dir"]
    reference_code = ""
    for test_file in test_dir.rglob("test_*.py"):
        try:
            reference_code = test_file.read_text(encoding="utf-8")
            break
        except Exception:
            continue

    module_name = test_plan.get("module_name", "new_module")
    entry_pages = []
    for p in test_plan.get("pages", []):
        entry_pages.append(p.get("path", ""))

    prompt = (
        "你是微信小程序自动化测试脚本生成专家。\n\n"
        "## 任务\n"
        "根据测试计划，生成完整的 Python 测试脚本。\n\n"
        "## 代码风格参考\n"
        "请严格遵循以下现有脚本的代码风格：\n"
        "```python\n"
        f"{reference_code[:8000]}\n"
        "```\n\n"
        "## 测试计划\n"
        + json.dumps(test_plan, ensure_ascii=False, indent=2) + "\n\n"
        "## 页面路径\n"
        + json.dumps(entry_pages, ensure_ascii=False) + "\n\n"
        "## 生成要求\n"
        "1. 生成一个完整的 Python 测试文件\n"
        "2. 类名格式: {ModuleName}Tester（如 ContactTester）\n"
        "3. 每个测试用例对应一个 test_xxx 方法\n"
        "4. 使用 JS 注入操作数据层（call_page_function、get_page_data、set_page_data）\n"
        "5. 使用 assert_true 断言\n"
        "6. 导航用 goto_page + wait_page\n"
        "7. 包含 connect()、print_report()、main() 方法\n"
        "8. 对于无法自动化验证的用例，用 skip_ide 装饰器标注\n"
        "9. 设备参数使用 test_mac 前缀\n\n"
        "## 输出格式\n"
        "只输出 Python 代码，不要包含其他内容。代码以 # -*- coding: utf-8 -*- 开头。"
    )

    client = OpenAI(
        base_url=ai_cfg["base_url"],
        api_key=ai_cfg["api_key"],
        timeout=float(ai_cfg.get("timeout", 120)),
    )

    result_text = None
    for attempt in range(3):
        try:
            response = client.chat.completions.create(
                model=ai_cfg.get("model", "mimo-v2.5"),
                max_tokens=ai_cfg.get("max_tokens", 4096),
                messages=[{"role": "user", "content": prompt}],
            )
            result_text = response.choices[0].message.content
            break
        except Exception as e:
            if attempt < 2:
                print(f"  [RETRY] {attempt+1}/3: {e}")
                time.sleep(3)
            else:
                print(f"  [FAIL] 脚本生成失败: {e}")
                return None

    if not result_text:
        print("[脚本生成] AI 返回为空")
        return None

    # 提取 Python 代码
    if "```python" in result_text:
        code = result_text.split("```python")[1].split("```")[0].strip()
    elif "```py" in result_text:
        code = result_text.split("```py")[1].split("```")[0].strip()
    elif "```" in result_text:
        code = result_text.split("```")[1].split("```")[0].strip()
    else:
        code = result_text.strip()

    # 保存脚本到输出目录
    script_path = output_dir / f"test_{module_name}.py"
    script_path.write_text(code, encoding="utf-8")
    print(f"[脚本生成] 已生成: {script_path}")

    # 语法检查
    syntax_ok = False
    try:
        compile(code, str(script_path), "exec")
        print("  OK 语法检查通过")
        syntax_ok = True
    except SyntaxError as e:
        print(f"  [WARN] 语法错误: {e}")
        # 尝试让 AI 修复
        code = _fix_syntax_error(client, ai_cfg, code, e)
        if code:
            script_path.write_text(code, encoding="utf-8")
            try:
                compile(code, str(script_path), "exec")
                print("  OK 已修复语法错误")
                syntax_ok = True
            except SyntaxError as e2:
                print(f"  [WARN] 修复后仍有语法错误: {e2}")

    # 复制到项目测试目录（不覆盖已有文件，仅语法正确时部署）
    if syntax_ok:
        target_dir = project_path / config["project"]["test_dir"] / module_name
        target_dir.mkdir(parents=True, exist_ok=True)
        target_path = target_dir / f"test_{module_name}_explorer.py"
        if target_path.exists():
            target_path = target_dir / f"test_{module_name}_{datetime.now().strftime('%Y%m%d%H%M%S')}.py"
        target_path.write_text(code, encoding="utf-8")
        print(f"  已部署到: {target_path}")
    else:
        target_path = script_path
        print(f"  [WARN] 语法检查未通过，仅保存到输出目录")

    return {
        "script_path": str(script_path),
        "deploy_path": str(target_path) if syntax_ok else None,
        "module_name": module_name,
        "code": code,
        "syntax_ok": syntax_ok,
    }


def _fix_syntax_error(client, ai_cfg, code, error):
    """用 AI 修复语法错误"""
    try:
        prompt = (
            f"以下 Python 代码有语法错误，请修复后只返回修复后的完整代码：\n\n"
            f"错误信息: {error}\n\n"
            f"```python\n{code}\n```"
        )
        response = client.chat.completions.create(
            model=ai_cfg.get("model", "mimo-v2.5"),
            max_tokens=ai_cfg.get("max_tokens", 4096),
            messages=[{"role": "user", "content": prompt}],
        )
        result = response.choices[0].message.content
        if "```python" in result:
            return result.split("```python")[1].split("```")[0].strip()
        elif "```" in result:
            return result.split("```")[1].split("```")[0].strip()
        return result.strip()
    except Exception:
        return None


# ============================================================
# 阶段 4：执行验证
# ============================================================

def execute_and_validate(script_info, config, output_dir):
    """执行生成的测试脚本，调用 ai_test_runner 的逻辑"""
    if not script_info:
        print("\n[执行验证] 无脚本可执行")
        return None

    module_name = script_info["module_name"]
    print(f"\n[执行验证] 执行测试模块: {module_name}")

    # 动态导入脚本
    script_path = Path(script_info["script_path"])
    try:
        spec = importlib.util.spec_from_file_location("test_module", script_path)
        test_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(test_module)
    except Exception as e:
        print(f"  [FAIL] 加载脚本失败: {e}")
        return None

    # 找到 Tester 类
    TesterClass = None
    for name in dir(test_module):
        obj = getattr(test_module, name)
        if isinstance(obj, type) and hasattr(obj, "connect") and name.endswith("Tester"):
            TesterClass = obj
            break

    if not TesterClass:
        print("  [FAIL] 未找到 Tester 类")
        return None

    # 创建实例并连接
    tester = TesterClass(port=config["minium"]["test_port"])
    try:
        tester.connect()
    except Exception as e:
        print(f"  [FAIL] 连接失败: {e}")
        return None

    # 执行测试方法
    test_methods = sorted([m for m in dir(tester) if m.startswith("test_") and callable(getattr(tester, m))])
    results = []

    screenshots_dir = output_dir / "screenshots" / module_name
    screenshots_dir.mkdir(parents=True, exist_ok=True)

    for method_name in test_methods:
        test_id = method_name.upper().replace("TEST_", "TC-")
        print(f"\n  [{test_id}] {method_name}")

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

        # 截图
        screenshot_path = screenshots_dir / f"{method_name}_post.png"
        take_screenshot(tester.mini, str(screenshot_path))

        results.append({
            "test_id": test_id,
            "method": method_name,
            "status": status,
            "elapsed": round(elapsed, 2),
            "error": error_msg,
            "screenshot_post": str(screenshot_path) if screenshot_path.exists() else None,
        })

        icon = {"PASS": "OK", "FAIL": "FAIL", "SKIP": "SKIP", "ERROR": "ERR"}.get(status, "?")
        print(f"    {icon} {status} ({elapsed:.1f}s)")

    # 汇总
    total = len(results)
    passed = sum(1 for r in results if r["status"] == "PASS")
    print(f"\n[执行验证] 完成: {passed}/{total} 通过")

    return {
        "module": module_name,
        "results": results,
        "passed": tester.passed_steps,
        "failed": tester.failed_steps,
    }


# ============================================================
# 知识库更新
# ============================================================

def update_knowledge_base(test_plan, exec_result, config):
    """将探索结果写回知识库"""
    kb_dir = Path(__file__).parent.parent

    # 更新 page-map.md
    if test_plan and test_plan.get("pages"):
        page_map_path = kb_dir / "page-map.md"
        if page_map_path.exists():
            content = page_map_path.read_text(encoding="utf-8")
            new_pages = ""
            for p in test_plan["pages"]:
                page_path = p.get("path", "")
                page_name = p.get("name", "")
                if page_path and page_path not in content:
                    new_pages += f"- **{page_name}** — 路径: {page_path}\n"
            if new_pages and "## 待发现页面" in content:
                content = content.replace(
                    "<!-- AI 在测试过程中发现的新页面会自动记录在这里 -->",
                    "<!-- AI 在测试过程中发现的新页面会自动记录在这里 -->\n" + new_pages,
                )
                page_map_path.write_text(content, encoding="utf-8")
                print("[知识库] 已更新 page-map.md")

    # 更新 coverage-matrix.md
    if test_plan and test_plan.get("test_cases"):
        matrix_path = kb_dir / "coverage-matrix.md"
        if matrix_path.exists():
            content = matrix_path.read_text(encoding="utf-8")
            module_name = test_plan.get("module_name", "unknown")

            # 添加新模块表格
            if f"## {module_name} 模块" not in content:
                new_section = f"\n## {module_name} 模块 ({module_name})\n\n"
                new_section += "| 用例ID | 用例名称 | 脚本 | 最近执行 | 结果 | 截图 | AI判断 |\n"
                new_section += "|--------|----------|------|----------|------|------|--------|\n"
                for tc in test_plan["test_cases"]:
                    new_section += f"| {tc.get('id', '')} | {tc.get('title', '')} | test_{module_name}.py | - | - | - | - |\n"

                if "## 未覆盖页面" in content:
                    content = content.replace("## 未覆盖页面", new_section + "\n## 未覆盖页面")
                else:
                    content += new_section

                matrix_path.write_text(content, encoding="utf-8")
                print(f"[知识库] 已更新 coverage-matrix.md（{module_name} 模块）")


# ============================================================
# 报告生成
# ============================================================

def generate_report(test_plan, exec_result, output_dir):
    """生成探索测试报告"""
    report_path = output_dir / "report.md"
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    lines = [
        "# AI 探索测试报告",
        "",
        f"## 基本信息",
        "",
        f"| 项目 | 内容 |",
        f"|------|------|",
        f"| **执行时间** | {now} |",
        f"| **模块** | {test_plan.get('module_name', 'unknown') if test_plan else 'unknown'} |",
        "",
    ]

    if test_plan:
        lines.extend([
            "## 探索摘要",
            "",
            f"- 发现页面: {len(test_plan.get('pages', []))}",
            f"- 测试用例: {len(test_plan.get('test_cases', []))}",
            f"- {test_plan.get('summary', '')}",
            "",
        ])

    if exec_result:
        results = exec_result.get("results", [])
        total = len(results)
        passed = sum(1 for r in results if r["status"] == "PASS")
        failed = sum(1 for r in results if r["status"] in ("FAIL", "ERROR"))
        skipped = sum(1 for r in results if r["status"] == "SKIP")

        lines.extend([
            "## 执行摘要",
            "",
            "| 指标 | 数量 |",
            "|------|------|",
            f"| 用例总数 | {total} |",
            f"| 通过 | {passed} |",
            f"| 失败 | {failed} |",
            f"| 跳过 | {skipped} |",
            f"| 通过率 | {passed}/{total} ({passed*100//total if total else 0}%) |",
            "",
            "## 执行详情",
            "",
            "| 用例ID | 方法 | 状态 | 耗时 | 截图 |",
            "|--------|------|------|------|------|",
        ])
        for r in results:
            screenshot_link = ""
            if r.get("screenshot_post"):
                screenshot_link = f"[截图]({os.path.relpath(r['screenshot_post'], output_dir)})"
            lines.append(f"| {r['test_id']} | {r['method']} | {r['status']} | {r['elapsed']}s | {screenshot_link} |")
        lines.append("")

        if exec_result.get("failed"):
            lines.extend(["## 失败详情", ""])
            for step in exec_result["failed"]:
                lines.append(f"- {step}")
            lines.append("")

    report_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[报告] 已生成: {report_path}")
    return report_path


# ============================================================
# 主流程
# ============================================================

def main():
    parser = argparse.ArgumentParser(description="AI 全自动探索测试")
    parser.add_argument("--config", help="配置文件路径", default=None)
    parser.add_argument("--entry", help="入口页面路径，如 /packageNewModule/pages/index")
    parser.add_argument("--explore-only", action="store_true", help="只探索页面，不生成脚本")
    parser.add_argument("--from-plan", help="从已有的测试计划生成脚本（跳过探索）")
    args = parser.parse_args()

    config = load_config(args.config)
    explorer_cfg = get_explorer_config(config)

    print(f"{'='*60}")
    print(f"AI 全自动探索测试")
    print(f"项目: {config['project']['name']}")
    print(f"{'='*60}")

    # 创建输出目录
    run_time = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = Path(__file__).parent.parent / "outputs" / f"explore_{run_time}"
    output_dir.mkdir(parents=True, exist_ok=True)

    test_plan = None
    pages_graph = None

    if args.from_plan:
        # 从已有计划生成脚本
        plan_path = Path(args.from_plan)
        if not plan_path.exists():
            print(f"FAIL 测试计划不存在: {plan_path}")
            sys.exit(1)
        json_path = plan_path.with_suffix(".json")
        if json_path.exists():
            with open(json_path, "r", encoding="utf-8") as f:
                test_plan = json.load(f)
        else:
            print(f"FAIL 测试计划 JSON 不存在: {json_path}")
            sys.exit(1)
    else:
        if not args.entry:
            print("FAIL 请指定 --entry 参数（入口页面路径）")
            sys.exit(1)

        # 检查端口
        from ai_test_runner import check_port, check_environment
        port = config["minium"]["test_port"]
        if not check_port(port):
            if not check_environment(config):
                sys.exit(1)

        # 连接 Minium
        mini = connect_minium(config)

        # 阶段 1：页面探索
        pages_graph = explore_pages(mini, args.entry, explorer_cfg, output_dir)

        if args.explore_only:
            print(f"\n探索完成! 结果: {output_dir}")
            return

        # 阶段 2：场景分析
        test_plan = analyze_scenarios(pages_graph, config, output_dir)

    if not test_plan:
        print("FAIL 无法生成测试计划")
        sys.exit(1)

    # 阶段 3：脚本生成
    script_info = generate_test_script(test_plan, config, output_dir)

    # 阶段 4：执行验证
    exec_result = None
    if script_info and not args.explore_only:
        exec_result = execute_and_validate(script_info, config, output_dir)

    # 更新知识库
    update_knowledge_base(test_plan, exec_result, config)

    # 生成报告
    generate_report(test_plan, exec_result, output_dir)

    print(f"\n{'='*60}")
    print(f"探索测试完成!")
    print(f"输出目录: {output_dir}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
