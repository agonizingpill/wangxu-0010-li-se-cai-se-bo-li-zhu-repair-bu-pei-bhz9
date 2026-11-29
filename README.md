# 砾色 · 彩色玻璃珠修复补配

南桥馆装饰物修复室的五人小组为馆藏玻璃珠披饰辨认缺位，给产权许可范围内的物件整理备珠匹配和见证档案。上游是馆藏台账、备珠来源和干式模拟色值，下游是修复档案、物件保管人和出库交接员。

原来用尺卡和颜色贴纸人工查找。直径相合的备珠可能厚过孔座，肉眼接近的干珠在透明模拟介质下可能偏色，预约的珠子还会重复出现在两个工位。砾色将物理可嵌性、颜色估计、单件预留和真实见证记录成一个可回溯链条。演示基于历史光学读数与合成模拟观测。

## 一次台面工作

1. 08:40，管理员查阅业主账 `OWNER-431`，确认 `CHAIN-17` 南桥馆玻璃珠披饰记录允许补配。
2. 操作员登记右侧第七孔 `SEAT-P7`，直径 8.00 mm、深度 3.20 mm。用参考色记录目标 sRGB `[40, 128, 142]`。
3. 读取五块 `MOCK-1` 至 `MOCK-5` 的 80 条既有模拟观测，在透明模拟介质下匹配备珠。
4. 匹配显示 `BEAD-WIDE` 色差在门槛内，但直径为 8.65 mm，预留请求被拒。7.81 mm 的 `BEAD-POND` 同时通过尺寸和色差检查。
5. 操作员把 `ARCHIVE-70` 的 `BEAD-POND` 预留给第七孔。撤回预留会解锁备珠，新的预留需再通过所有条件。
6. 另一位人员核实珠号和落座色，验收入档。借展臂环 `CHAIN-18` 只有展陈授权，匹配可供估测，实际预留被拒。

## 启动

```bash
cp .env.example .env
docker compose up --build --wait
docker compose exec -T backend python -m scripts.seed_demo
curl http://localhost:18429/health
docker compose down
```

HTTP 网关端口为 `18429`，直连 API 为 `19429`，PostgreSQL 为 `17929`。`GET /openapi.json` 提供请求结构。五个服务分别为网关、API、计算进程、PostgreSQL 和 Redis。

| 账号 | 演示密码 | 权限 |
|---|---|---|
| `admin` | `admin-wangxu-demo` | 维护物件授权、备珠来源与校准观察；签另一人预留的见证 |
| `operator` | `operator-wangxu-demo` | 登记孔位，比较候选，预留或退回自己的备珠 |
| `viewer` | `viewer-wangxu-demo` | 查看物件、库存、匹配和见证档案 |

`POST /auth/login` 接收 `username`、`password`。后续认证请求携带 `Authorization: Bearer <access_token>`。

| HTTP 请求 | 操作 |
|---|---|
| `GET/POST /artifacts`、`POST /artifacts/{object_code}/sockets`、`GET /sockets/{code}` | 查和填报物件、授权、缺位和修复档 |
| `GET/POST /bead-stock`、`GET /adhesive-coupons/coverage`、`POST /adhesive-coupons` | 查备珠来源或登记既有校准观测 |
| `GET/POST /calibration-batches`、`POST /calibration-batches/{code}/readings`、`POST /calibration-batches/{code}/enable`、`GET /calibration-batches/{code}` | 建校准批、分头交两台色仪的色卡读数、验算并启用换算、查配对 |
| `POST/GET /sockets/{socket}/match`、`GET /jobs/{id}` | 排队并查看分组验算与候选色差 |
| `POST /sockets/{socket}/locks`、`POST /bead-locks/{id}/withdraw` | 预留或退回备珠 |
| `POST /bead-locks/{id}/witness`、`GET /completed-placements` | 完成独立见证并查交接档案 |

## 计算口径

先线性化 sRGB，再用 D65 参考白将 XYZ 转为 CIELAB。训练输入为干珠的 L*、a*、b* 和反光率，目标为同一模拟条件下的固定位 Lab。按介质分别训练标准化后使用距离倒数加权的五近邻回归。每个介质至少三个包含五条观测的模拟板，采用三折按板留组。记录每折平均 ΔE₇₆、总体均值和原始输入摘要。预测 ΔE₇₆ 上限 8.0，平均验证 ΔE₇₆ 上限 6.0。物理侧隙需在 0.05–0.35 mm，深度余量需在 0–0.60 mm。最后由不同账号见证珠号和实测色，实测色差门槛为 7.0。上述阈值服务于模拟台账。

新色仪量的备珠直接比色会偏，需先校准换算。两台色仪分头提交色卡读数，晚到的记录按原校准批和色卡配对。启用校准批时，用成对读数在 CIELAB 下按通道学习缩放加偏移的换算，并按整板留出验算：每折留出整板色卡，总体平均 ΔE₇₆ 不超过原验算线 6.0 才允许启用，启用后换算系数冻结，该批读数不再接收。新仪珠照收，登记时盖上当前启用批（也可显式指定既有批）；换批后旧珠仍认登记时的批，老仪珠不带批、照常直接比。比色每次运行只取一次启用批快照：同批备珠要么都用该批换算，要么整批略过（色差留空、不可预留），不会半批换算。比色结果的每个候选都带 `calibration`（仪器、校准批、是否应用换算），证据里同时记录本次启用的校准批清单。

## 本地开发和目录

Python 3.11、FastAPI 和 Uvicorn 提供 API，scikit-learn 估计颜色，PostgreSQL 存储样本和任务，Redis 管理心跳，Nginx 转发。领域文件位于 `backend/domain`，数据库表位于 `backend/migrations`，JWT 权限和审计位于 `backend/core`。介质 `clear-film`、`neutral-bed` 和预留状态 `locked`、`withdrawn`、`witnessed` 同时出现在 `domain/contracts.py`、相关业务路由与 SQL 检查约束中。

本地开发可用 Compose 启动 PostgreSQL 和 Redis，在 `backend` 的虚拟环境安装 `requirements.txt`，设置 `DATABASE_URL`、`REDIS_URL`、`PROJECT_ID`、`JWT_SECRET`，分别运行 `uvicorn main:app` 与 `python -m core.queue_worker`。完整环境说明见 `.env.example`。种子按自然键增补，不更新已有记录。`backend/tests` 下的纯换算测试可直接运行，集成测试在 PostgreSQL 可达时自动改用独立的 `<库名>_test` 数据库，不触碰演示数据。

MIT 许可，详见 `LICENSE`。
