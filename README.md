# 凡修市场自动扫描

Steam 社区市场《凡修》（appid `3301840`）全量在售最低挂单抓取，自动生成 `data.json` 与自包含的 `index.html`。

## 现在的行为

- 每 30 分钟运行一次（GitHub Actions，`.github/workflows/scan.yml`）。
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
| `history_*.json` | 早先保存的历史成交样本（只作历史参考，不是实时） |

## 本地运行

```bash
python3 scan.py --out data.json --html index.html --status scan_status.json
```

汇率默认 6.71，可用环境变量 `USD_CNY_RATE` 调整；重试次数和初始退避秒数可用 `STEAM_RETRIES`、`STEAM_RETRY_BASE` 调整。

> 历史成交文件抓取于 2026-12-24，之后没有持续更新；当前挂单以下载到的 `data.json` 的 `generated_at` 为准。
