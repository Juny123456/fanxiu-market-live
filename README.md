# 凡修市场自动扫描

Steam 社区市场《凡修》（appid `3301840`）全量在售最低挂单抓取，自动生成 `data.json` 与自包含的 `index.html`。

## 现在的行为

- 挂单每 30 分钟运行一次（GitHub Actions，`.github/workflows/scan.yml`）。
- 历史成交每天分 4 批刷新（北京时间 03:23 / 05:23 / 08:23 / 12:23，`.github/workflows/history.yml`）：Steam 历史接口连续请求约 10～30 次后容易 429，因此每批抓 12 项、间隔约 4.5 秒，且历史任务不附带全市场扫描（页面由随后的 `scan.yml` 自动并入新摘要）。前两批优先刷新主号在练的功法/被动（会心、凝神、长春、寒锋、破妄、焚金、沸海、赤傀、归元、护体），后两批按“最久未刷新优先”轮换其他功法、本命法宝与妖丹；旧的箱子/道具缓存保留。`history.py` 按每日 `purchases` 计算 7/14/30 日成交量加权均价；`scan.py` 会把 7 日均价和 7 日成交量并入 `data.json`，页面显示“7日成交”列与“低7日 X%”标签。
- 历史摘要里每条的 `fetched_at` 是该条最近一次成功刷新时间；页面右上角显示摘要生成时间，数据旧时会明确标出样本时间，不把旧成交伪装成实时价。
- 按物品名排序列出全市场挂单，并记录挂单数量、美元原价与按 `USD_CNY_RATE` 折算的人民币价格。
- 对 HTTP 429 / 5xx / 网络断开做指数退避重试。
- **先抓取完再原子写入**；如果中途失败，`data.json` 和 `index.html` 保留上一次成功快照，不被空文件覆盖。
- `scan_status.json` 记录最近一次尝试是否成功、错误原因和最近成功时间。
- 市场日志、调试脚本、探测 HTML 和登录 Cookie 不再入库。

## 文件

| 文件 | 用途 |
|---|---|
| `scan.py` | 抓取并生成行情数据/页面 |
| `template.html` | 页面模板 |
| `data.json` | 最近一次成功快照；看 `generated_at` 判断新鲜度 |
| `index.html` | 可打开的行情页面 |
| `scan_status.json` | 最近一次检查状态 |
| `history.py` | 增量刷新历史成交并生成加权摘要 |
| `history_data.json` | 统一历史成交缓存（逐日价格与成交量） |
| `history_summary.json` | 页面用的 7/14/30 日加权均价与成交量摘要 |
| `history_status.json` | 最近一次历史刷新状态 |
| `history_select.json` / `history_passive.json` | 早期样本，仍会被 `history.py` 合并进统一缓存 |

## 本地运行

```bash
python3 scan.py --out data.json --html index.html --status scan_status.json
```

汇率默认 6.71，可用环境变量 `USD_CNY_RATE` 调整；重试次数和初始退避秒数可用 `STEAM_RETRIES`、`STEAM_RETRY_BASE` 调整。

> 历史成交摘要的刷新时间看 `history_summary.json` 的 `generated_at`（页面右上角也会显示）；挂单新鲜度看 `data.json` 的 `generated_at`。没有近期成交或 7 日成交量少于 3 笔的条目，不显示折价标签。
