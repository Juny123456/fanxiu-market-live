# 凡修市场自动扫描

Steam 社区市场《凡修》（appid `3301840`）全量在售最低挂单抓取，自动生成 `data.json` 与自包含的 `index.html`。

## 现在的行为

- 挂单每 30 分钟运行一次（GitHub Actions，`.github/workflows/scan.yml`）。
- 历史成交每天北京时间 03:23 刷新一次（`.github/workflows/history.yml`）；先覆盖全部功法、本命法宝与妖丹，旧的箱子/道具缓存保留。`history.py` 按每日 `purchases` 计算 7/14/30 日成交量加权均价；`scan.py` 会把 7 日均价和 7 日成交量并入 `data.json`，页面显示“7日成交”列与“低7日 X%”标签。
- 按物品名排序列出全市场挂单，并记录挂单数量、美元原价与按 `USD_CNY_RATE` 折算的人民币价格。
- 对 HTTP 429 / 5xx / 网络断开做指数退避重试。
- **先抓取完再原子写入**；如果中途失败，`data.json` 和 `index.html` 保留上一次成功快照，不被空文件覆盖。
- `scan_status.json` 记录最近一次检查是否成功、错误原因和最近成功时间。
- 市场日志、调试脚本、探测 HTML 和登录 Cookie 不再入库。

## 文件

| 文件 | 用途 |
|---|---|
| `scan.py` | 抓取并生成行情数据/页面 |
| `template.html` | 页面模板（含打开页面自动拉取 GitHub 最新数据） |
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

汇率默认 6.71，可用环境变量 `USD_CNY_RATE` 调整；重试次数和初始退避秒数可用 `STEAM_RETRIES`、`STEAM_RETRY_BASE` 调整。历史刷新可单独运行 `python3 history.py --summarize-only`（只重建摘要）或 `python3 history.py --limit 20`（小批量调试）。

> 历史成交摘要的刷新时间看 `history_summary.json` 的 `generated_at`（页面右上角也会显示）；挂单新鲜度看 `data.json` 的 `generated_at`。没有近期成交或 7 日成交量少于 3 笔的条目，不显示折价标签。
