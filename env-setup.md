# 环境搭建指南

## 前置条件

- Python 3.x
- minium 库：`pip install minium`
- anthropic 库（AI 截图分析）：`pip install anthropic`
- pyyaml 库：`pip install pyyaml`
- Node.js 16.20.2（通过 nvm 管理）
- pnpm
- 微信开发者工具（已安装在 `D:\微信web开发者工具\`）

## 一键运行（推荐）

```bash
cd C:\Users\Administrator\PycharmProjects\test-knowledge-base
python scripts/ai_test_runner.py
```

runner 会自动完成以下所有步骤。

## 手动步骤（了解原理用）

### 1. 安装依赖

```bash
pip install minium anthropic pyyaml
```

### 2. 编译前端代码

```bash
cd C:\Users\Administrator\PycharmProjects\aisouls-care-apps
nvm use 16.20.2
pnpm dev:weapp
# 等待出现"监听文件修改中"表示编译完成
```

### 3. 启动微信开发者工具自动化环境

```bash
"D:\微信web开发者工具\cli.bat" auto --project "C:\Users\Administrator\PycharmProjects\aisouls-care-apps" --auto-port 9420
```

**关键参数**：
- `--project`: 小程序项目路径
- `--auto-port`: 自动化测试端口号（固定为 9420）

### 4. 验证环境

```bash
python -c "import minium; m = minium.Minium(conf={'platform':'ide','app':'wx','test_port':9420}); print('连接成功'); m.close()"
```

### 5. 运行测试

```bash
cd C:\Users\Administrator\PycharmProjects\aisouls-care-apps\tests\ui_automation\script\contact
python test_contact.py
```

## 踩坑记录

### 问题模板

```
**问题**: 简述问题现象
**原因**: 根因分析
**解决**: 具体解决步骤
**日期**: YYYY-MM-DD
```

---

### 问题: React/Taro 组件方法不可直接调用

**问题**: IDE 模式下通过 Minium 调用组件方法失败
**原因**: 微信开发者工具 IDE 模式不支持直接调用 React/Taro 组件的自定义方法
**解决**: 改用 JS 注入（`App.callFunction`）直接操作 page.data 数据层
**日期**: 2026-05-28

### 问题: clickCoverView 不可用

**问题**: Taro.showModal 弹窗中的按钮无法点击
**原因**: IDE 模式下 `clickCoverView` 接口不可用
**解决**: 改用 JS 直接操作数据层验证逻辑，或使用 CSS 选择器映射点击
**日期**: 2026-05-28
