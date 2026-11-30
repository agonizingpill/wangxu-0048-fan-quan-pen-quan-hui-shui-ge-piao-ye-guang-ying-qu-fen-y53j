# 藩泉 · 喷泉回水格漂叶光影区分

北埠花池由一名园务主管与四名巡视员照管。原用 `北埠回水巡簿.csv` 汇总格位告警。阴影和漂叶误报混在一起，告警错格容易扩大打捞，逆光时缺少可验证的无水画面对照。藩泉接收合成偏振和光谱指标、实物格位、无水对照及局部清理回执，向主管提供两条不同关闭路径。

## 启动与角色

```bash
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
curl -fsS http://localhost:18627/health
```

网关 18627、API 19627、数据库 18127，开放 `/openapi.json` 接口说明。Nginx、Python FastAPI、worker、PostgreSQL、Redis 五服务。域代码在 `backend/domain/`，数据库约束在 `backend/migrations/`。本机安装后端 requirements，配置 `PROJECT_ID`、`DATABASE_URL`、`REDIS_URL` 与 `JWT_SECRET`，执行 `uvicorn main:app` 与 `python -m core.queue_worker`。种子含花池两格和 72 条参考光谱。MIT License。

主管 `admin / admin-wangxu-demo` 开格位和对照库并签闭环，巡检员 `operator / operator-wangxu-demo` 登记观测、无水照片和打捞，观察者 `viewer / viewer-wangxu-demo` 核对结果。先登录 `/auth/login` 取得 JWT Bearer。

## 日常剧本

1. 07:50 查 `FOUNT-NORTH` 的 `CELL-1` 和 `CELL-2`，核对实物标记及每格回收质量上限。
2. 08:00 在一号格登记偏振竖、横分量 0.23、0.12 与 0.92 眩光，送 worker 评估。
3. 08:10 查看模型为阴影候选；强光时必须留同一格无水照片。错误标志或格上仍有水被拒。
4. 08:25 巡检员录入 `NO-FLOW-NW1` 见证与无叶画面，主管签阴影误报。
5. 08:40 二号格录高近红外和纹理样本，预测为漂叶。
6. 08:50 局部打捞申报若超 160 g 或借另一格填写被拒。
7. 09:00 提交 120 g 与清理后回执，主管签叶子清理完成，留两种处理证据供核看。

## 同批回水格与偏振仪接法

同批回水格共用一台偏振仪，竖、横通道可能整体接反。开批时以 `POST /circuits/{code}/batches/{batch}` 冻结参考样本（`batch_reference_examples` 与 `reference_digest`），该批所有格位的初判与重判都只用这份冻结参考。之后登记在同一花池的告警自动归属当前开批。

- 初判：`POST /alerts/{code}/diagnosis` 按正常、反转两种接法各判一次，两路结论同类且都过原门槛（置信不低于 0.79、眩光低于 0.80）才采信为 `dual`；否则 `needs_dry_view`，强眩光或双判未过都凭原格无水照片裁定。
- 核准：`POST /circuits/{code}/batch/orientation` 由主管提交 `orientation`（`normal`/`reversed`），可同时带 `closures` 一并签结。核准即对该批所有未结格按确认接法重判，方法记为 `confirmed`，并保留 `orientation_scores`。核准先入账时，晚到的双判记录写入 `diagnosis_voids` 作废。
- 重判若与已有打捞回执冲突（由叶转阴影且已有 `local_recoveries`），保留回执并写入 `signing_suspensions`，暂停该格签结，直到人工核对。
- 签结（`POST /alerts/{code}/closure`）留存当时接法 `orientation`、判分 `scores`、方法 `proof.method` 与停水凭据 `dry_view_ref` 及批次 `batch_code`；停水照片签结前已存在，签结不可回写。

特征为偏振差比、近红外与红光差比、纹理及双偏振总亮度。标准化后使用 RBF SVM，每类至少 12 个审核样本，固定概率拟合随机状态。置信低于 0.79 或眩光不低于 0.80 强制无水证据，物理核确认可覆盖模型候选，清理记录后不能回写干预前无水画面。光谱标签和结论在 `signatures.py`、`closures.py` 与迁移约束定义。
