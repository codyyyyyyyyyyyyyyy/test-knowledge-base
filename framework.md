# 测试框架

## 当前选型

### UI 自动化

- **框架**: Minium（微信官方小程序自动化框架）
- **语言**: Python
- **适用平台**: 微信小程序（IDE 模式）
- **选型理由**: 微信官方支持，可直接操作小程序页面和 JS 运行时

### 截图分析

- **工具**: Claude Vision API
- **模型**: claude-sonnet-4-20250514
- **用途**: 分析截图判断页面状态和测试结果

## 项目结构

```
aisouls-care-apps/tests/ui_automation/
├── script/
│   └── contact/
│       ├── test_contact.py      # 通讯录测试脚本（11个用例）
│       ├── conftest.py          # pytest 配置（暂未使用）
│       ├── config.json          # Minium 配置
│       ├── TEST_CASES.md        # 用例文档
│       ├── test_report_*.md     # 测试报告
│       └── outputs/             # 输出目录
└── README.md
```

## Minium 连接配置

```python
config = {
    "platform": "ide",           # IDE 模式（非真机）
    "app": "wx",                 # 微信小程序
    "test_port": 9420,           # 微信开发者工具自动化端口
    "auto_authorize": True,      # 自动授权
    "remote_connect_timeout": 600,
    "request_timeout": 300,
    "wait_timeout": 60,
}
mini = minium.Minium(conf=config)
```

## 编码规范

1. 测试文件以 `test_` 开头
2. 测试方法以 `test_` 开头，命名描述行为：`test_contact_list_page`
3. 每个测试独立，不依赖其他测试的执行顺序
4. 使用 JS 注入验证数据层逻辑（IDE 模式下绕过 UI 限制）
5. 无法自动化的步骤标注 `@skip_ide("原因")` 并附手动测试要点
