# 分析流程

fetch.py 只负责从 IMAP 拉取邮件并保存为 JSON。**LLM 分析和浏览器深读由 Hermes cron job 驱动**，不在 Python 代码中。

## 完整流程

```
cron 定时触发
  │
  ├─ Step 0: 运行 fetch.py
  │     └─ 无新邮件 → 直接结束，不推送
  │
  ├─ Step 1: LLM 第一轮（分类 + 链接筛选）
  │     ├─ 读取邮件 JSON
  │     ├─ 读入 prompts/system.md（预审核员规则）
  │     ├─ 判断邮件类型：垃圾/广告/通知/宽泛期刊/深度文章
  │     ├─ 对深度文章：从所有链接中筛选值得深读的
  │     │    例：80个链接 → 排除导航/页脚/图片/评论 → 剩8个 → 选3个深读
  │     └─ 其他类型：跳过链接，直接出摘要
  │
  ├─ Step 2: 无头浏览器深读（仅深度文章）
  │     ├─ browser_navigate(url) → Playwright 渲染页面
  │     └─ browser_snapshot() → 提取可读文本
  │
  └─ Step 3: LLM 第二轮（综合摘要）
        ├─ 整合：邮件正文 + 链接浏览器提取内容
        ├─ 按 system.md 格式输出摘要
        └─ 推送到微信
```

## Cron Job 完整 Prompt

以下是创建 cron job 时使用的 prompt（复制到 Hermes 对话中）：

```
创建邮件预审核定时任务，schedule: */30 8-21 * * *，deliver: origin

Prompt:
---
你是一封邮件预审核员。首先运行 `python3 ~/.hermes/mail-monitor/fetch.py` 获取新邮件。

如果没有新邮件（输出以 "0|" 开头）：不要输出任何内容，直接结束。

如果有新邮件，从 fetch.py 输出中获取文件路径，然后：
1. 读取这些 JSON 邮件文件
2. 读入预审核员系统提示词：`cat ~/.hermes/mail-monitor/prompts/system.md`
3. 严格按照该提示词对每一封邮件进行分类和处理
4. 如果有深度文章类型，用 browser_navigate + browser_snapshot 深读链接后综合输出
5. 全部用中文交付

重要：你只是审核员，不要删除邮件、不要回信、不做写操作。只分析+推送。
---

工具限制：terminal, file, browser（不开放写权限）
```

## 关键设计

### 为什么两轮 LLM

不是一次全做完，因为：

- 不先读邮件，无法判断哪些链接值得深读（一封周刊可能有 80+ 链接，90% 是导航/图片/页脚）
- 浏览器是成本大头（每个链接 3-5 秒渲染），先筛选后深读能省大量时间和 token

### 为什么不是纯 Python

- 预审核逻辑（判断垃圾/广告/期刊/深度）需要理解邮件语义 → LLM
- 链接内容提取需要渲染 JS 页面 → 无头浏览器（agent-browser/Playwright）
- 这些 Python 代码写不出来（或代价极高），LLM + 浏览器是最优解
