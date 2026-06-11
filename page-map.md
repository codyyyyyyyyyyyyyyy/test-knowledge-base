# 页面地图

小程序页面路径和导航关系，供 AI 截图分析时参考。

## 通讯录模块 (packageAiContact)

### 联系人列表页

- **路径**: `/packageAiContact/pages/callList/index`
- **参数**: `?device={"deviceMac":"xxx"}`
- **功能**: 展示已有联系人、排序、删除、添加入口
- **关键元素**:
  - `.call-list__content` — 联系人列表容器
  - `.call-list__label-text` — 联系人标签
  - `.call-list__label-add` — 添加按钮
  - `.call-list__item-delete` — 删除按钮（有数据时显示）
  - `.call-list__label-action-btn` — 排序/完成按钮
- **可导航到**:
  - → 添加联系人页（点击添加按钮）

### 添加联系人页

- **路径**: `/packageAiContact/pages/contact/index`
- **参数**: `?device={"deviceMac":"xxx"}`
- **功能**: 手动输入/从通讯录添加联系人
- **关键元素**:
  - `.contact__add-btn--primary` — 从通讯录添加按钮
  - `.contact__add-btn--secondary` — 手动输入按钮
  - `.contact__temp-header-clear-text` — 清空按钮
  - `.contact__temp-item-delete` — 待提交项删除按钮
  - `.contact__modal-btn--submit` — 弹窗确认按钮
  - `.contact__modal-btn--cancel` — 弹窗取消按钮
- **可导航到**:
  - → 返回联系人列表页

## 导航流程图

```
联系人列表页 (callList)
  │
  ├─ [点击添加] → 添加联系人页 (contact)
  │                  ├─ [手动输入] → 弹窗 → 填写 → 添加到待提交列表
  │                  └─ [从通讯录添加] → 通讯录选择
  │
  ├─ [点击排序] → 排序模式 (MovableArea)
  │                  └─ [拖动] → [完成] → 保存新顺序
  │
  ├─ [点击删除] → 确认弹窗 → 删除联系人
  │
  └─ [点击清空] → 确认弹窗 → 清空待提交列表
```

## 待发现页面

<!-- AI 在测试过程中发现的新页面会自动记录在这里 -->
- **联系人设置页** — 路径: unknown (可能为 packageAiContact/pages/callList/index 的子视图或独立页面)

- **联系人设置页** — 路径: unknown (可能为 packageAiContact/pages/callList/index 的一个子视图或独立页面，需结合实际路径定义)

- **添加联系人页 (contact/index)** — 元素: 从通讯录添加按钮 (contact__add-btn--primary), 手动输入按钮 (contact__add-btn--secondary), 短信验证提示信息
- **联系人设置页 (待发现页面)** — 元素: 联系人+管理入口 (顶部), 注意事项列表 (1-6条), 查看SIM卡安装教程链接, 同步云联系人按钮

- **联系人设置页** — 元素: 联系人管理入口（顶部）, 注意事项列表（1-6条）, 查看SIM卡安装教程链接, 同步云联系人按钮

