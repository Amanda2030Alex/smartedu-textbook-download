# 智慧教育平台教材下载 · API 与踩坑参考

## 1. 公开接口（无需登录）

| 用途 | URL |
|---|---|
| 标签树 | `https://s-file-1.ykt.cbern.com.cn/zxx/ndrs/tags/tch_material_tag.json` |
| 目录索引 | `https://s-file-1.ykt.cbern.com.cn/zxx/ndrs/resources/tch_material/version/data_version.json` |
| 教材元数据 | `https://s-file-1.ykt.cbern.com.cn/zxx/ndrv2/resources/tch_material/details/{contentId}.json` |
| 关联音频 | `https://s-file-1.ykt.cbern.com.cn/zxx/ndrs/resources/{contentId}/relation_audios.json` |

- `version.json` 的 `urls` 字段是逗号分隔的多个分片地址，全部下载合并后约 3500+ 本教材（约 33MB，数量随平台更新变化）。
- 标签树用于把链接里的 tag UUID 解成中文名：`hierarchies[].children[]` 递归映射 `tag_id → tag_name`。

## 2. 标签维度 ID（tag_list 里的 tag_dimension_id）

| 维度 | ID |
|---|---|
| 学段 | `zxxxd` |
| 学科 | `zxxxk` |
| 版本 | `zxxbb` |
| 年级 | `zxxnj` |
| 册次 | `zxxcc` |

**学科标签的坑：**
- 生物在平台叫「**生物学**」，不叫「生物」。
- 历史有多个标签：「历史」（统编版 6 本，中国历史七~八 + 世界历史九）、「中国历史」（8 本）、「世界历史」（4 本）。按统编版筛「历史」即可覆盖初中全部。
- 英语标签有「英语」与「英语（三年级起点）」两种，人教版（主编：吴欣）把 PEP / 新起点混在一起，平台未细分。

## 3. PDF 直链解析

在教材元数据 `ti_items` 里找 `ti_file_flag == "source"` 且 `ti_format == "pdf"` 的项，取 `ti_storage`，把前缀 `cs_path:${ref-path}` 替换成 `https://r1-ndr-private.ykt.cbern.com.cn`。

**直链必须带账号鉴权**，匿名请求返回 `401 Unauthorized`。无法绕过——必须用用户本人登录凭据。

## 4. 登录凭据（token）

### 存放位置
`tchMaterial-parser` 工具登录后会存在：
`~/Library/Application Support/tchMaterial-parser/data.json`
包含三个字段：`access_token`、`mac_key`、`token_diff`。

**有效期约 7 天**，过期后 PDF 下载报 400/401，需重新取。token 属于用户隐私，不要外传、不要写进日志或文档。

### 取 token 的浏览器控制台脚本
1. Chrome 登录 `https://basic.smartedu.cn`
2. F12 → Console
3. 若提示禁止粘贴，先手动输入 `allow pasting` 回车解除（**英文**，不是中文）
4. 粘贴执行以下任一条：

取凭据三元组（存进 data.json 用）：
```js
copy(JSON.stringify(JSON.parse(Object.keys(localStorage)
  .filter(x=>/^ND_UC_AUTH-/.test(x)&&x.endsWith('&token'))
  .map(x=>JSON.parse(localStorage.getItem(x)).value)[0])))
```
执行后控制台显示 `undefined` 属正常，剪贴板里已是含 `access_token`/`mac_key`/`diff` 的 JSON。注意工具字段名是 `token_diff`，浏览器里叫 `diff`，存文件时改名。

排查登录态键是否存在：
```js
console.log(JSON.stringify(Object.keys(localStorage).filter(k=>k.startsWith('ND_UC_AUTH'))))
```
应能看到 `ND_UC_AUTH-...&cnet=eduToken&token` 这一项。

## 5. MAC 签名算法（X-ND-AUTH）

下载请求头：
```
Authorization: Bearer 0
Origin: https://basic.smartedu.cn
Referer: https://basic.smartedu.cn/
User-Agent: <Chrome UA>
X-ND-AUTH: MAC id="<access_token>",nonce="<nonce>",mac="<base64 hmac>"
```
- `nonce = f"{int(time.time()*1000) + token_diff}:{8位随机[A-Z0-9]}"`
- 签名文本 `text = f"{nonce}\nGET\n{path}?{query}\n{hostname}\n"`（path 需 URL decode，末尾换行不能少）
- `mac = base64(hmac_sha256(mac_key, text))`
- URL 里的中文用 `quote(url, safe=':/?=&%#')` 编码后再请求

脚本 `scripts/smartedu.py` 的 `Signer` 类已实现，直接复用。

## 6. 下载命名与目录结构

工具与脚本统一按三级目录归档：
```
输出根目录/{学段}/{学科}/{版本}/书名.pdf
```
文件名来自教材 `title`，去掉 `/`、把 `:` 换成全角 `：`，并做 NFC 归一化（macOS 文件系统兼容性）。

**统计文件数用 Python `os.walk`**，不要用 shell `find`——路径含 emoji 或非 ASCII 字符时 `find` 可能漏遍历，导致计数偏少。

## 7. 断点续传与失败处理

- 已存在且 >10KB 且文件头是 `%PDF-` 的文件直接跳过，可反复重跑补漏。
- 常见失败：
  - `400`：签名 nonce 时间戳偏移偶发失效 → 重试即可
  - `IncompleteRead`：网络中断 → 重试
  - `401`：token 过期 → 回第 4 节重新取
- 大批量下载建议后台运行，避免前台超时被系统终止。

## 8. 地区教材版本如何确定

平台教材频道**没有"地区"筛选项**，只有学段/学科/版本/年级/册次。地区版本需另行核对，可用：
- 电子课本网按省市/区县查询：`http://m.dzkbw.com/city/{省市拼音}/{区县拼音}/`
- 或直接以使用者手里的课本封面为准（最可靠）

**易错点**：
- 网上流传的 `defaultTag=...` 演示链接往往只是某个视频作者的筛选状态，不代表当地实际使用版本，不要照抄。
- 同一学科各地区版本差异很大（如初中物理有人教、北师大、苏科等多种版本），下载前务必确认。
- 九年级部分学科（如英语新目标）是「全一册」，平台标为上册、没有下册，属正常现象。

## 9. 合规

下载的教材仅限个人学习备课使用，不得传播。平台 PDF 受账号鉴权保护，批量下载请控制频率。
