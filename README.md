# 数据同步系统

面向数学建模竞赛的“数据一致性与实验证据链系统”。

它用于把数据版本、文件 hash、实验结果、图表、权限记录和论文素材串成一条可追溯证据链。系统不是 AutoML 平台，不负责训练调度，也不依赖 Docker、MLflow、DVC 或云服务。

## 核心功能

- 数据版本登记：支持上传或按路径登记 CSV / Excel。
- 数据 hash 校验：使用 SHA256 识别重复数据和数据变更。
- 实验导入：校验实验目录并绑定到指定数据版本。
- 实验指标登记：读取 `metrics.json`，用于多实验结果对比。
- 多实验对比：比较多个实验的指标，并提示数据版本是否一致。
- 图表生成：从数据版本或实验结果表生成 PNG 图表。
- 证据链导出：导出论文素材 Markdown，支持可选嵌入图表证据。
- 登录与权限：支持 JWT 登录、bcrypt 密码哈希、项目角色权限。
- Tailscale 访问：支持队友通过 Tailscale IP 访问本机前后端服务。

## 目录结构

```text
backend/          FastAPI 后端
frontend/         Vue 3 + Vite 前端
src/              旧 CLI 业务模块
storage/          SQLite、上传文件、生成图表
experiments/      导入后的实验包
reports/          导出的证据链报告
scripts/          启动、停止、环境辅助脚本
```

## 快速启动

推荐使用一键脚本：

```powershell
.\start_app.bat
```

如果依赖已经安装过，可跳过安装：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_app.ps1 -SkipInstall
```

只启动、不自动打开浏览器：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_app.ps1 -SkipInstall -NoOpen
```

默认地址：

```text
前端：http://127.0.0.1:5173
后端：http://127.0.0.1:8000
接口文档：http://127.0.0.1:8000/docs
```

## 分别启动

后端：

```powershell
cd backend
..\ .venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

如果上面的命令因空格不可用，请使用：

```powershell
cd backend
& "..\.venv\Scripts\python.exe" -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

前端：

```powershell
cd frontend
npm install
npm run dev
```

## Tailscale 访问

当前示例 Tailscale IPv4：

```text
100.121.5.9
```

本机测试：

```text
http://localhost:5173
http://100.121.5.9:5173
http://100.121.5.9:8000/docs
```

队友访问：

```text
http://100.121.5.9:5173
```

前端 API 地址配置在：

```text
frontend/.env.development
frontend/.env.production
```

示例：

```text
VITE_API_BASE_URL=http://100.121.5.9:8000
```

如果 `localhost:5173` 可用但 `100.121.5.9:5173` 访问失败，请检查：

- Vite 是否监听 `0.0.0.0`。
- FastAPI 是否使用 `--host 0.0.0.0 --port 8000`。
- Windows 防火墙是否放行 `node.exe` / `python.exe`。
- 或直接放行 TCP 端口 `5173` 和 `8000`。

## 登录与权限

系统支持 JWT 登录和 bcrypt 密码哈希。

首次启动时，如果 `users` 表为空，可用环境变量初始化第一个系统管理员：

```powershell
$env:MCM_INITIAL_ADMIN_USERNAME = "admin"
$env:MCM_INITIAL_ADMIN_EMAIL = "admin@example.com"
$env:MCM_INITIAL_ADMIN_PASSWORD = "请换成强密码"
$env:JWT_SECRET_KEY = "请换成至少 32 字节的随机密钥"
```

开启后端权限校验：

```powershell
$env:AUTH_REQUIRED = "true"
```

前端显示登录页：

```text
VITE_AUTH_REQUIRED=true
```

默认项目角色：

- `viewer`：只读，可查看和下载数据、实验、报告、图表。
- `editor`：可上传数据、导入实验、生成图表、导出报告，可删除自己创建的图表。
- `owner`：项目内最高权限，可管理成员，删除项目内所有图表。
- `admin`：系统管理员，可进入 `/api/admin/*` 和系统级管理接口。

开发回滚：

```powershell
$env:AUTH_REQUIRED = "false"
```

```text
VITE_AUTH_REQUIRED=false
```

关闭后旧接口可临时免登录访问。

## 数据版本登记

前端页面提供两种方式：

- 上传 CSV / Excel 文件。
- 填写后端机器上的本地文件路径。

登记后系统会保存：

- 数据版本 ID
- 文件路径
- 文件类型
- SHA256 hash
- 行数、列数、字段列表
- 登记时间和备注

注意：按路径登记会读取后端机器上的文件，权限开启后建议只允许 `owner/admin` 使用。

## 实验包要求

一个实验目录至少包含：

```text
config.yaml
metrics.json
```

可选文件：

```text
result_table.csv
results.csv
predictions.csv
figures/
summary.md
notes.md
README.md
```

导入实验时需要选择绑定的数据版本。系统会校验：

- 实验目录结构是否完整。
- `config.yaml` 中的数据版本或 hash 是否与选择的数据版本一致。
- 结果表是否误用了原始数据文件。
- 是否包含图表目录和实验说明。

## 图表生成

图表系统第一版只支持：

- PNG 导出
- 折线图
- 柱状图
- 散点图
- 热力图

数据来源：

- `dataset`：已登记的数据版本。
- `experiment_result`：已导入实验的结果表。

前端图表页支持：

- 选择数据源
- 选择 x 列、y 列
- 热力图额外选择数值列
- 选择图表类型
- 输入标题、x 轴名、y 轴名
- 生成图表
- 查看图表列表
- 下载 PNG
- 删除图表

图表记录会保存：

- 图表 ID
- 项目 ID
- 数据来源
- 创建人
- 图表类型
- 标题
- 生成配置 JSON
- PNG 路径
- 图片尺寸、DPI
- 创建时间

图表回滚开关：

```powershell
$env:CHARTS_ENABLED = "false"
```

```text
VITE_CHARTS_ENABLED=false
```

关闭后不加载 charts router，也隐藏前端图表导航。

## 报告导出

报告导出为 Markdown 文件，默认保存到：

```text
reports/
```

报告内容包括：

- 数据版本信息
- SHA256 hash
- 实验目录和配置路径
- 实验指标
- 多实验对比
- 可选图表证据链
- 论文引用提醒

如果选择图表，报告会通过 `chart_ids` 查询 charts 表，并写入：

- 图表标题
- 图片
- 数据来源
- 关联实验
- 来源文件路径和 hash

如果图表 PNG 文件缺失，报告不会崩溃，会写入提示并跳过图片嵌入。

## 常用接口

认证：

```text
POST /api/auth/login
GET  /api/auth/me
POST /api/auth/logout
```

数据：

```text
GET  /api/datasets
POST /api/datasets/upload
POST /api/datasets/register
GET  /api/datasets/{dataset_id}/download
```

实验：

```text
GET  /api/experiments
POST /api/experiments/upload
POST /api/experiments/import
GET  /api/experiments/{experiment_id}/download/{file_kind}
```

图表：

```text
GET    /api/charts
GET    /api/charts/source-columns
POST   /api/charts
GET    /api/charts/{chart_id}/download
DELETE /api/charts/{chart_id}
```

报告：

```text
POST /api/report/export
GET  /api/report/exports/{export_id}/download
```

管理：

```text
GET  /api/admin/managed-runs
GET  /api/admin/managed-datasets
POST /api/admin/reset-preview
POST /api/admin/reset
GET  /api/members
POST /api/members
```

## 验证建议

启动后建议依次检查：

```text
http://127.0.0.1:8000/health
http://127.0.0.1:8000/docs
http://127.0.0.1:5173
```

权限开启后验证：

- 未登录访问数据接口应返回 401。
- viewer 能查看和下载，不能上传、生成、删除。
- editor 能上传、导入、生成图表、删除自己创建的图表。
- owner 能管理成员和删除项目内图表。
- admin 能访问管理接口。

图表验证：

- 从 dataset 生成 PNG。
- 从 experiment result 生成 PNG。
- 图表能在列表显示。
- 图表能下载。

报告验证：

- 不选择图表时，旧报告导出正常。
- 选择图表时，报告包含图表证据链。
- 删除某个 PNG 后再导出，报告应提示缺失但不崩溃。

## 第一版边界

当前系统坚持轻量闭环：

- 使用 SQLite。
- 使用 pandas 读取 CSV / Excel。
- 使用 matplotlib 生成 PNG 图表。
- 热力图使用 x/y/value 三列透视为矩阵，重复 x-y 组合默认取均值。
- 不引入 Docker。
- 不接云服务。
- 不做训练调度。
- 不做复杂多项目平台。
- 不做重型前端框架迁移。
