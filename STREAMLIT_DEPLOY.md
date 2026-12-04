# Streamlit 部署说明

本仓库新增了 `streamlit_app.py`。它读取 Supabase `public.flower_records` 表，页面打开后每 24 小时按自增 `id` 查询新记录；测试或演示时也可以点击“立即同步”手动检查。没有新记录时，查询只返回一个空结果，不会重新下载旧记录或照片。当前页面展示类别、拍摄时间、花名、置信度、设备编号和图片路径；照片文件的 Storage 接入留待下一阶段。

## 本地运行

```powershell
python -m pip install -r requirements.txt
streamlit run streamlit_app.py
```

启动前，在项目根目录创建 `.streamlit/secrets.toml`：

```toml
SUPABASE_URL = "https://你的项目ID.supabase.co"
SUPABASE_PUBLISHABLE_KEY = "你的 publishable key"
```

也可以把 key 命名为 `SUPABASE_ANON_KEY`。真实密钥不要提交到 GitHub。当前只读页面只使用 publishable/anon key，并依赖 `flower_records` 表的 RLS SELECT policy；不要填写 `service_role` 或 `secret` key。

## Streamlit Community Cloud

1. 将代码推送到 GitHub 仓库（需要仓库所有者操作）。
2. 在 Streamlit Community Cloud 新建 App，选择仓库、分支和 `streamlit_app.py`。
3. 在 App 的 **Settings → Secrets** 中粘贴本地 `secrets.toml` 的两行配置。
4. 部署后检查页面是否显示 Supabase 中的测试记录。

Supabase 中需要存在 `public.flower_records` 表，并允许 `anon` 角色执行 SELECT。不要为了显示记录而向匿名角色开放写入权限。

## 自动刷新说明

每个网页会话首次载入最近 100 条记录，之后每 24 小时只查询比上次最大 `id` 更新的行；用户也可点击“立即同步”主动检查，无需等自动轮询。页面还支持加载更早记录。轮询查询不包含照片文件，因此目前只产生小型数据库响应流量。
