# 测试覆盖矩阵

每次 ai_test_runner 执行后自动更新。

## 通讯录模块 (contact)

| 用例ID | 用例名称 | 脚本 | 最近执行 | 结果 | 截图 | AI判断 |
|--------|----------|------|----------|------|------|--------|
| TC-CONTACT-001 | 进入联系人列表页 | test_contact.py | - | - | - | - |
| TC-CONTACT-002 | 空联系人列表状态 | test_contact.py | - | - | - | - |
| TC-CONTACT-003 | 手动输入添加联系人 | test_contact.py | - | - | - | - |
| TC-CONTACT-004 | 手机号格式验证 | test_contact.py | - | - | - | - |
| TC-CONTACT-005 | 添加联系人数量上限 | test_contact.py | - | - | - | - |
| TC-CONTACT-006 | 重复手机号检测 | test_contact.py | - | - | - | - |
| TC-CONTACT-007 | 删除待提交联系人 | test_contact.py | - | - | - | - |
| TC-CONTACT-008 | 清空待提交列表 | test_contact.py | - | - | - | - |
| TC-CONTACT-009 | 联系人列表显示 | test_contact.py | - | - | - | - |
| TC-CONTACT-010 | 删除已保存联系人 | test_contact.py | - | - | - | - |
| TC-CONTACT-011 | 排序功能 | test_contact.py | - | - | - | - |


## contact 模块 (contact)

| 用例ID | 用例名称 | 脚本 | 最近执行 | 结果 | 截图 | AI判断 |
|--------|----------|------|----------|------|------|--------|
| TC-CONTACT-001 | 联系人列表页初始加载显示 | test_contact.py | - | - | - | - |
| TC-CONTACT-002 | 通过手动输入方式添加联系人 | test_contact.py | - | - | - | - |
| TC-CONTACT-003 | 从手机通讯录选择添加联系人 | test_contact.py | - | - | - | - |
| TC-CONTACT-004 | 删除联系人列表中的联系人 | test_contact.py | - | - | - | - |
| TC-CONTACT-005 | 拖动排序联系人 | test_contact.py | - | - | - | - |
| TC-CONTACT-006 | 联系人设置页内容展示 | test_contact.py | - | - | - | - |
| TC-CONTACT-007 | 执行同步云联系人操作 | test_contact.py | - | - | - | - |
| TC-CONTACT-008 | 清空添加联系人页的待提交列表 | test_contact.py | - | - | - | - |
| TC-CONTACT-009 | 提交待添加的联系人 | test_contact.py | - | - | - | - |
| TC-CONTACT-010 | 从待提交列表中删除单个联系人 | test_contact.py | - | - | - | - |


## packageAiContact 模块 (packageAiContact)

| 用例ID | 用例名称 | 脚本 | 最近执行 | 结果 | 截图 | AI判断 |
|--------|----------|------|----------|------|------|--------|
| TC-CONTACT-001 | 从通讯录成功添加联系人 | test_packageAiContact.py | - | - | - | - |
| TC-CONTACT-002 | 手动输入并成功添加联系人 | test_packageAiContact.py | - | - | - | - |
| TC-CONTACT-003 | 成功删除列表中的联系人 | test_packageAiContact.py | - | - | - | - |
| TC-CONTACT-004 | 取消删除联系人 | test_packageAiContact.py | - | - | - | - |
| TC-CONTACT-005 | 点击添加按钮正确跳转至添加页 | test_packageAiContact.py | - | - | - | - |
| TC-CONTACT-006 | 添加联系人页返回列表页 | test_packageAiContact.py | - | - | - | - |
| TC-CONTACT-007 | 清空待提交列表 | test_packageAiContact.py | - | - | - | - |
| TC-CONTACT-008 | 删除待提交列表中的单个联系人 | test_packageAiContact.py | - | - | - | - |
| TC-CONTACT-009 | 联系人列表为空时点击添加按钮 | test_packageAiContact.py | - | - | - | - |
| TC-CONTACT-010 | 取消手动输入弹窗 | test_packageAiContact.py | - | - | - | - |

## 未覆盖页面

<!-- AI 发现的已知但未覆盖的页面路径 -->

| 页面路径 | 所属模块 | 已有脚本 | 优先级 |
|----------|----------|----------|--------|
| - | - | - | - |


## 未覆盖场景（AI 发现）

| 用例名 | 描述 | 已有脚本 | 优先级 |
|--------|------|----------|--------|
| TC-SYNC_CLOUD_CONTACTS test_sync_cloud_contacts | 验证点击“同步云联系人”按钮后，能否成功从云端获取并更新本地联系人列表，包含成功、失败、网络异常等场景 | - | P0 |
| TC-NOTICE_CONTENT_VERIFICATION test_notice_content_verification | 验证“联系人设置页”中注意事项列表（1-6条）的文本内容是否与预期文案完全一致 | - | P1 |
| TC-CONTACT_FROM_ADDRESS_BOOK test_contact_from_address_book | 完整测试从“添加联系人页”点击“从通讯录添加”，选择联系人，到成功添加到待提交列表的流程 | - | P0 |
| TC-INPUT_EDGE_CASES test_input_edge_cases | 测试手动输入时的边界情况，如超长号码、特殊字符、空格、已存在号码的再次输入等 | - | P1 |
| TC-CANCEL_ADD_FLOW test_cancel_add_flow | 验证在手动输入或从通讯录添加流程中，用户取消操作后，页面状态恢复正确，不产生待提交项 | - | P1 |
| TC-NAVIGATION_TO_CONTACT_MANAGE test_navigation_to_contact_manage | 验证从“联系人设置页”顶部“联系人”入口点击后，能否正确跳转至“联系人列表页” | - | P1 |
| TC-QUICK_CONSECUTIVE_CLICKS test_quick_consecutive_clicks | 测试快速、连续点击“从通讯录添加”、“手动输入”或“同步云联系人”等按钮，验证系统防抖与稳定性 | - | P2 |
| TC-LONG_PRESS_CONTACT_ITEM test_long_press_contact_item | 探索在联系人列表项或待提交列表项上进行长按操作，是否有如删除、编辑等预期或非预期的交互 | - | P2 |

## 更新日志
| 2026-06-10 11:43 | 执行测试 | contact: 11/11 通过;  |
| 2026-06-10 11:32 | 执行测试 | contact: 11/11 通过;  |
| 2026-06-09 16:55 | 执行测试 | contact: 11/11 通过;  |
| 2026-06-09 16:48 | 执行测试 | contact: 11/11 通过;  |
| 2026-06-09 15:00 | 执行测试 | contact: 11/11 通过;  |
| 2026-06-09 14:49 | 执行测试 | contact: 11/11 通过;  |
| 2026-06-09 14:39 | 执行测试 | contact: 11/11 通过;  |
| 2026-06-09 14:12 | 执行测试 | contact: 0/0 通过;  |
| 2026-06-09 13:50 | 执行测试 | contact: 0/0 通过;  |
| 2026-06-09 10:33 | 执行测试 | contact: 11/11 通过;  |
| 2026-06-09 10:30 | 执行测试 | contact: 11/11 通过;  |
| 2026-06-09 10:24 | 执行测试 | contact: 11/11 通过;  |

| 日期 | 操作 | 说明 |
|------|------|------|
| 2026-06-09 | 初始化 | 从现有测试脚本提取用例清单 |
