# 智慧教育平台教材下载（smartedu-textbook-download）

从[国家中小学智慧教育平台](https://basic.smartedu.cn)批量检索并下载电子教材 PDF、配套课文音频的小工具。

平台的教材 PDF 受账号鉴权保护，匿名请求返回 `401 Unauthorized`。本工具用**用户本人的登录凭据**做 MAC 签名下载，凭据只存在本机、不上传、不外传。

> ⚠️ 本项目依赖平台私有接口，**不保证长期可用**。平台改版后可能需要更新接口地址或签名算法。
>
> ⚠️ 下载的教材**仅限个人及家庭学习备课使用，请勿传播、销售或用于任何商业用途**。教材版权归原出版方所有。

## 功能

- 抓取平台全量教材目录（约 3500+ 本），本地缓存
- 按学段 / 学科 / 版本 / 年级筛选，支持先列书单确认再下载
- 批量下载 PDF，自动按 `学段/学科/版本/书名.pdf` 归档
- 下载英语等学科的配套音频（课文听力）
- 断点续传：已完整下载的文件自动跳过，可反复运行补漏
- 纯 Python 标准库实现，无需 `pip install`

## 快速开始

### 1. 准备登录凭据

登录平台后，在浏览器控制台执行脚本取出 `access_token`、`mac_key`、`diff`，保存为 JSON：

```json
{"access_token": "...", "mac_key": "...", "token_diff": 0}
```

默认读取 `~/Library/Application Support/tchMaterial-parser/data.json`（使用 tchMaterial-parser 登录过就有）。也可用 `--token` 指定路径。凭据约 7 天过期，过期后重新获取。

取 token 的完整步骤见 [`references/api_reference.md`](references/api_reference.md) 第 4 节。

### 2. 筛选并下载

```bash
# 查看某维度有哪些取值
python3 scripts/smartedu.py list --show-dims edition --stage 初中

# 先列书单确认
python3 scripts/smartedu.py list --stage 初中 --subject 地理 历史 --edition 人教版

# 下载 PDF
python3 scripts/smartedu.py download --stage 初中 --subject 地理 --edition 人教版 --out ~/Desktop/教材

# 下载配套音频
python3 scripts/smartedu.py audio --stage 初中 --subject 英语 --edition 人教版 --out ~/Desktop/教材
```

`--stage / --subject / --edition / --grade` 之间是「任一匹配」，多组合精确匹配请分开调用。`--refresh` 可强制刷新目录缓存。

大批量下载建议后台运行，避免终端超时中断。

## 作为 WorkBuddy Skill 使用

本目录本身就是一个符合 WorkBuddy 规范的 skill（`SKILL.md` + `scripts/` + `references/`），可直接放到 `~/.workbuddy/skills/` 或项目 `.workbuddy/skills/` 下使用。之后说"下载智慧教育平台的课本"即可自动触发。

## 目录结构

```
.
├── SKILL.md                       # skill 主说明与工作流程
├── README.md                      # 本文件
├── LICENSE                        # MIT 许可证
├── scripts/
│   └── smartedu.py                # 全部功能：目录/筛选/下载/音频/签名
└── references/
    └── api_reference.md           # API、标签维度、签名算法、版本对照、踩坑
```

## 许可

[MIT](LICENSE)
