# 📬 Mail Monitor — 邮件预审核系统

定时拉取邮件 → LLM 分类预审核 → 浏览器深读链接 → 中文摘要推送。

## 功能

- 🗑️ 自动识别垃圾邮件，建议拉黑发件域
- 📢 广告邮件一句话摘要 + 价值判断
- 📋 宽泛期刊快速扫读，列出本期方向
- 📝 深度文章浏览器深读链接，综合摘要
- 🔔 通知/账单/告警，一句话说明 + 是否需要行动
- 🌐 多邮箱支持（163/QQ/Gmail/企业邮箱）
- 🔕 夜间静默，无新邮件不推送

## 快速开始

### 1. 安装 Hermes Agent

```bash
curl -fsSL https://raw.githubusercontent.com/NousResearch/hermes-agent/main/scripts/install.sh | bash
```

### 2. 安装本 Skill

```bash
hermes skills install mail-monitor
```

### 3. 配置邮箱

```bash
# 复制模板
cp accounts.example.json ~/.hermes/mail-monitor/accounts.json

# 编辑配置（填入你的邮箱）
nano ~/.hermes/mail-monitor/accounts.json

# 放置授权码（chmod 600 保护）
echo "你的授权码" > ~/.hermes/mail-monitor/.passwords
chmod 600 ~/.hermes/mail-monitor/.passwords
```

### 4. 在 Hermes 对话中说

> 创建邮件预审核定时任务，每30分钟检查一次，8:00-21:00运行，无新邮件不推送

## 云服务器额外配置

```bash
echo '{"args": "--no-sandbox"}' > ~/.agent-browser/config.json
```

## 架构

```
cron 定时触发
  → fetch.py（纯 Python imaplib，0 token）
    → 存为 JSON
  → LLM 分类（按 system.md 规则）
    → 垃圾/广告/通知 → 1轮 LLM
    → 深度文章 → 浏览器深读 → 2轮 LLM
  → 中文推送
```

## 自定义

编辑 `prompts/system.md` 调整分类策略、输出格式和用户偏好。

## 安全

- 授权码存 `~/.hermes/mail-monitor/.passwords`（chmod 600），不提交到仓库
- 收件纯 IMAP 只读，无发件/删除权限
- LLM 分析在独立 session 中，注入不跨邮件污染
