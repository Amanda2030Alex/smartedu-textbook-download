---
name: smartedu-textbook-download
description: 从国家中小学智慧教育平台（basic.smartedu.cn）批量检索并下载电子教材 PDF 和配套音频。当用户要求下载/获取该平台的课本、教材、电子教材、课文听力音频，或指定学段学科版本（如"初中的地理历史物理课本""小学语文教材 PDF"）时使用。能用用户本机已保存的登录凭据直接签名下载，无需浏览器手动操作；凭据过期时引导用户重新登录取 token。
agent_created: true
---

# 智慧教育平台教材下载

## 概述

国家中小学智慧教育平台的教材 PDF 受账号鉴权保护，匿名请求返回 401。本 skill 通过公开目录接口检索教材，再用用户本机保存的登录凭据做 MAC 签名下载 PDF / 配套音频，自动按「学段/学科/版本」归档。

核心判断：**先查本机凭据是否存在且有效**。存在就直接下载，不要让用户手动开浏览器操作；只有凭据缺失或报 401 时才引导取 token。

## 工作流程

### 第 1 步：确认下载范围

用户往往只说学科和地区。平台教材频道**没有地区筛选项**，只有学段/学科/版本/年级/册次，因此地区必须换算成版本：

- 版本不确定时：提示用户以课本封面为准，或用电子课本网 `http://m.dzkbw.com/city/beijing_beijingshi/{拼音}/` 核对当地教材版本。
- 用户给的 `basic.smartedu.cn/tchMaterial?defaultTag=...` 链接只是筛选状态，可能是他人的演示筛选，不等于用户要的版本，务必核对后再用。

**易错点**：生物平台标签是「生物学」；同一学科不同地区的版本差异很大（如物理有人教/北师大/苏科等多种），务必先确认版本再下载；九年级部分学科是全一册无下册。

### 第 2 步：检查凭据

```bash
ls -l ~/Library/Application\ Support/tchMaterial-parser/data.json
```
应包含 `access_token`、`mac_key`、`token_diff` 三个字段。缺失或下载报 401 → 按 `references/api_reference.md` 第 4 节引导用户重新登录取 token（含 `allow pasting`、控制台脚本、字段名 `diff`→`token_diff` 的转换）。**token 不要外传，也不要写进文档。**

### 第 3 步：用脚本筛选并下载

统一入口：`scripts/smartedu.py`（纯标准库，无需 pip install）。脚本缓存全量目录到 `~/.cache/smartedu_books`，可反复运行补漏。

```bash
# 查看某维度有哪些取值（不确定版本名时先跑这个）
python3 scripts/smartedu.py list --show-dims edition --stage 初中

# 只列书单，确认范围
python3 scripts/smartedu.py list --stage 初中 --subject 地理 历史 --edition 人教版 统编版

# 下载（地理人教版 + 物理北师大版等多组合时，分开跑更稳妥）
python3 scripts/smartedu.py download --stage 初中 --subject 地理 --edition 人教版 --out ~/Desktop/教材

# 下载英语配套音频
python3 scripts/smartedu.py audio --stage 初中 --subject 英语 --edition 人教版 --out ~/Desktop/教材
```

参数说明：
- `--stage / --subject / --edition / --grade` 均为「任一匹配」（OR）；跨组合精确匹配时分别调用脚本。
- `--out` 输出根目录，默认 `~/Desktop/教材`。实际归档为 `{out}/{学段}/{学科}/{版本}/书名.pdf`。
- `--refresh` 强制刷新目录缓存（平台目录更新时用）。
- `--token` 指定自定义凭据 JSON 路径。

**大批量下载用后台运行**，避免前台超时被系统杀掉。

### 第 4 步：核验结果

- 用 Python `os.walk` 统计 PDF 数量与大小，不要用 shell `find`——路径含 emoji 时 `find` 会漏遍历。
- 校验每份 PDF 文件头为 `%PDF-`、大小合理（通常 >5MB），失败项脚本会自动重试 6 次并在最后列出。
- 已存在且完整的 PDF 会跳过，可安全重跑补漏。

## 成功经验要点

1. **直接签名下载比引导用户操作图形工具快得多**——本机凭据在就能全自动完成，用户零操作。
2. PDF 直链解析：元数据 `ti_items` 里 `ti_file_flag=source` 的 pdf 项，`ti_storage` 替换 `cs_path:${ref-path}` 为 CDN 前缀。
3. 音频来自 `relation_audios.json` 关联资源，不在教材元数据 `ti_items` 里；一本英语书可关联几十个课时听力。
4. 下载失败 `400` 多为 nonce 偶发失效、`IncompleteRead` 是网络中断，重试即可；`401` 才是 token 过期。
5. 生成书单存档（md + 链接 txt）放到用户指定的清单目录，方便后续只重下某一部分。

## 资源

- `scripts/smartedu.py` —— 主脚本：目录抓取/筛选/下载/音频/签名，全部功能在这一个文件。
- `references/api_reference.md` —— API 地址、标签维度 ID、签名算法、token 获取、地区版本对照表、踩坑记录。详细技术细节查这里，不要凭记忆猜。
