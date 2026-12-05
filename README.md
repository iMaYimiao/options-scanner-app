# 卖期权机会扫描器

<img src="./assets/banner.svg" width="100%" alt="banner" />

![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white) ![License](https://img.shields.io/badge/license-MIT-2EA44F?style=flat-square)

> 把「卖 Put」翻译成「卖保险」：一眼看到 **接货价 / 出险概率 / 年化收益 / 占用资金** 四个数。

![界面预览](docs-preview.png)

---

## 这是什么

卖期权最反直觉的地方是：**你在收一笔保险费，代价是承诺在某个价格接货**。

传统期权链满屏都是 strike / delta / IV / OI，看得懂的人不用看，看不懂的人看了也白看。这个工具把它们翻译成四个客户和交易员都能理解数字，并按策略分类、按风险过滤。

### 支持的策略

| 策略 | 一句话 |
|---|---|
| **现金担保卖看跌（CSP）** | 收保费，跌到接货价就按折扣价买股票 |
| **备兑卖看涨（Covered Call）** | 持股期间收保费，涨过行权价就按约定价卖出 |
| **牛市看跌价差（Bull Put Spread）** | 卖高 Put + 买低 Put，最大亏损有限 |
| **熊市看涨价差（Bear Call Spread）** | 卖低 Call + 买高 Call，押不涨 |

## 功能

- **四维核心指标**：接货价、出险概率（|Delta| 近似）、年化收益、占用资金
- **风险过滤**：出险概率上限、最低年化、最低持仓量 OI
- **到期情景测算**：上涨 / 等于触发价 / 等于接货成本 / 股价腰斩，各档盈亏金额
- **风险评级**：本金风险、流动性、事件风险（财报 / 宏观日历）
- **自选股**：管理员账号服务端持久化，访客存浏览器
- **免登录演示模式**：没有后端时自动读 `public/data/` 样本，纯静态就能跑

## 技术栈

| 层 | 选型 | 为什么 |
|---|---|---|
| 数据 | 老虎 OpenAPI（主）/ yfinance（降级） | 老虎自带 Greeks 与 IV，延迟低 |
| 后端 | Python + FastAPI（Vercel Serverless） | 与数据层同语言，免运维 |
| 前端 | 原生 JS + CSS，无框架无构建 | 单页足够，加载快 |
| 本地原型 | Streamlit（`app.py`） | 改策略时迭代最快 |
| 部署 | Vercel Functions + 静态托管 | 免服务器 |

```
├── api/                 # Vercel Serverless 路由（snapshot / symbols / watchlist / auth）
├── lib/
│   ├── api_handlers.py  # 业务编排
│   ├── auth.py          # 共享密码 + HMAC Cookie（admin / guest 双角色）
│   └── strategies/      # 四种策略的筛选与指标计算
├── public/              # 前端（纯静态，含样本数据）
├── data_layer/          # 数据抓取（老虎 / yfinance）、Greeks、快照落盘
├── scraper.py           # 每日扫描入口
├── app.py               # Streamlit 本地原型
└── dev_server.py        # 本地 FastAPI 服务
```

## 快速预览（不用装任何东西）

```bash
cd public && python3 -m http.server 8899
# 打开 http://127.0.0.1:8899
```

前端会自动检测没有后端，进入**本地演示模式**，读取 `public/data/snapshot_*.json` 里的样本数据（真实扫描结果抽样）。

## 完整运行

```bash
# 1. 依赖
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. 配置（复制模板，填自己的老虎 OpenAPI 凭据）
cp .env.example .env

# 3. 抓一次数据
python scraper.py --strategy csp

# 4. 起本地服务
python dev_server.py          # → http://localhost:3030
```

> 老虎 OpenAPI 需要开发者资质与私钥文件。没有老虎也可以把 `DATA_SOURCE` 设为 `yfinance` 跑降级模式（无 Greeks，指标精度下降）。

## 数据长什么样

每天扫描结果落一个快照（`data/snapshot_<date>.json`），前端只读快照，不实时打行情接口——这样页面打开就是毫秒级，也避免触发接口配额。

```jsonc
{
  "generated_at": "2026-07-15T05:24:03",
  "strategy": "csp",
  "rows": [
    {
      "ticker": "MRVL", "spot": 230.70, "expiry": "2026-07-24", "dte": 16,
      "strike": 210, "bid": 10.95, "ask": 12.15,
      "prob_assign": 0.295,          // 出险概率（|Delta| 近似）
      "annualized": 1.19,            // 年化收益
      "breakeven": 199.05,           // 接货成本 = 行权价 − 权利金
      "cash_required": 21000,        // 占用资金
      "oi": 347
    }
  ]
}
```

## 设计取舍

**1. 只读快照，不实时打接口。**
行情接口有配额，页面每次刷新都打接口既慢又会限流。每天扫描一次落盘，前端读文件。

**2. 概率用 |Delta| 近似，不用复杂模型。**
卖方真正关心的是"到期被指派的概率"，|Delta| 在这个场景下足够好，且所有券商都提供。过度建模反而不可解释。

**3. 认证分两级。**
管理员可以在服务端存自选股、跨设备同步；访客（客户/朋友圈）只能存在浏览器本地。一个 `APP_PASSWORD` 控制访问，不需要注册体系。

**4. 最坏情景必须露出来。**
到期情景表最后一档写"股价腰斩 −50%"，不是"跌 10%"。跌 10% 只亏几百美元，会让人误以为最惨就这么多。

## 免责声明

本工具仅用于数据展示与研究参考，**不构成任何投资建议**。期权交易存在重大亏损风险，卖出期权理论最大亏损可能远超所收权利金。任何实际交易决策请咨询持牌投资顾问。

## License

MIT
