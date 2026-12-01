<p align="center">
  <img src="./assets/tiso-logo.svg" width="96" height="96" alt="TISO 时钟图标">
</p>

<h1 align="center">TISO</h1>

<p align="center"><strong>在地图上看清，多久能到达目的地。</strong></p>

<p align="center">
  <a href="#快速开始">快速开始</a> ·
  <a href="#能做什么">能做什么</a> ·
  <a href="#本地开发">本地开发</a> ·
  <a href="#数据与限制">数据与限制</a>
</p>

TISO 是面向中国大陆城市的**反向交通可达性分析工具**。在高德地图上点选或搜索目的地，就能查看从周边各处出发，驾车或乘地铁加步行，在指定时间内能到达目的地的范围。

## 快速开始

### 桌面版

从 [GitHub Releases](https://github.com/JustinWCola/TISO/releases) 下载对应平台的 x64 安装包。

- **Windows** · 运行 `*-setup.exe`，安装后从开始菜单打开 TISO。
- **Linux** · 在 Ubuntu 或 Debian 上使用软件安装器打开 `.deb`，或运行 `sudo apt install ./TISO-0.1.2-linux-x64.deb`，再从应用菜单打开 TISO。Linux 包使用 Ubuntu 22.04 构建。

桌面版随包提供计算服务。在右上角的钥匙菜单配置高德凭据后即可使用高德底图和驾车分析。托盘可用时，关闭窗口会保留后台定时任务，可从系统托盘或应用菜单重新打开。从托盘选择「退出 TISO」会停止本地服务，Linux 也可从窗口的「TISO」菜单退出。查询记录、设置和地铁缓存保存在用户数据目录，覆盖升级会继续使用同一份数据。

### Android 版

在 [GitHub Releases](https://github.com/JustinWCola/TISO/releases) 下载 Android APK。打开 App 后输入自己的 TISO HTTPS 服务地址，例如 `https://tiso.example.com`。计算、历史与定时任务由该地址上的服务处理，同一个实例内的访问者共享这些数据。

可用下面的方式准备服务。

1. 在部署 TISO 的机器上，给 `http://127.0.0.1:8080` 配置仅授权用户可访问的 HTTPS 反向代理。代理须保留原始 `Host`，并对 SSE 关闭响应缓冲。手机需要信任证书并能连到该地址。
2. 在 Compose 的 `.env` 设置 `TISO_PUBLIC_ORIGIN=https://tiso.example.com`。填写完整的 HTTPS 来源，可以包含端口，路径和末尾斜杠省略。运行 `docker compose up --build -d --wait`。
3. 在 App 里输入同一个地址。用 Android 的返回操作可以回到连接页更换地址。若高德 JS Key 启用了域名白名单，放行该域名。已保存的高德密钥只能从服务所在设备的本地 TISO 页面查看。

### Docker Compose

在装有 Docker Compose 的机器上运行以下命令。

```sh
git clone https://github.com/JustinWCola/TISO.git
cd TISO
docker compose up --build --wait
```

1. 打开 [本地 TISO](http://127.0.0.1:8080/)，点击右上角的钥匙图标。
2. 填写高德 **Web 端 JS API Key** 和对应的 **JS API 安全密钥**。使用驾车分析时，再填写独立的 **Web 服务 Key**。如启用了域名白名单，请放行实际访问的主机名，例如 `127.0.0.1`。[高德安全密钥说明](https://lbs.amap.com/api/javascript-api-v2/guide/abc/jscode)
3. 在地图上点选目的地，或展开左上角菜单搜索地点。选择「驾车」或「地铁」，设置时长后点击「生成等时圈」。

Compose 默认只监听本机回环地址。可在项目根目录的 `.env` 中设置 `TISO_PORT`，停止服务时执行 `docker compose down`。历史结果、定时日程、高德设置和已生成的地铁路网保存在 Docker 命名卷中，服务重启后仍可使用。

## 能做什么

| 功能 | 用法 |
| --- | --- |
| **驾车等时圈** | 用高德当前路况计算到达目的地的时间。设定最长耗时、等时线间隔和最小采样间距。 |
| **地铁 + 步行等时圈** | 用本地地铁路网估算乘车、换乘和接驳步行时间，可调整步行速度。 |
| **地图选点与地点识别** | 点击地图或拖动图钉后识别附近的 POI，算路使用实际选中的坐标。 |
| **查看采样过程** | 点击右下角图层图标开启「采样点」，驾车算路时会逐批显示结果。左下角图例显示耗时区间和算路时间。 |
| **历史与定时查询** | 「历史结果」可查看或删除保存的结果。驾车模式下开启定时，按北京时间每天运行，日程可暂停、恢复或删除。 |

定时查询由本地后端执行，关闭浏览器后仍会运行。定时卡片置顶显示在历史结果中。若计算服务重启，每个日程最多补跑一次。

## 本地开发

从项目根目录打开两个终端，分别启动后端和前端。后端使用 [uv](https://docs.astral.sh/uv/)，前端使用 Node.js 和 npm。

```sh
cd backend
uv sync --locked
uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```sh
cd frontend
npm ci
npm run dev
```

### 测试

从项目根目录分别执行以下命令。

```sh
cd backend
uv run --locked python -m pytest -q
```

```sh
cd frontend
npm ci
npm test
npm run build
npm run test:e2e
```

端到端测试需要先启动 TISO。测试使用模拟数据，默认连接本机 8080 端口并使用 `/usr/bin/chromium`，可通过 `TISO_TEST_URL` 和 `CHROMIUM_PATH` 覆盖。

### 构建和发布桌面版

发布文件按 `TISO-版本-平台-架构` 命名。Windows 安装器加 `-setup`，试装 APK 加 `-preview`。例如 `TISO-0.1.2-windows-x64-setup.exe`、`TISO-0.1.2-linux-x64.deb`、`TISO-0.1.2-android-arm64-x64.apk`。

在目标系统上准备 Python 3.12、uv、Node.js 22、Rust stable 和 [Tauri 系统依赖](https://v2.tauri.app/start/prerequisites/)。下面三段命令分别从仓库根目录运行。

```sh
cd frontend
npm ci
npm run build
```

```sh
cd backend
uv run --locked --group desktop python -m scripts.build_desktop
```

```sh
cd desktop
npm ci
npm run build -- --bundles nsis -- --locked
```

Linux 把最后一行的 `nsis` 改为 `deb`。产物位于 `desktop/src-tauri/target/release/bundle/`。

在 GitHub Actions 手动运行 **Desktop** 可构建两个平台的试装包。正式发布时先更新 [桌面版本号](desktop/src-tauri/Cargo.toml) 和对应的 Cargo 锁文件，再推送匹配的版本标签，例如 `v0.1.0`。两端通过安装和离线启动检查后，工作流会把安装包发布到同一个 GitHub Release。发布构建无需高德 Key。

### 构建和发布 Android 版

在 GitHub Actions 手动运行 **Android** 可在构建产物中下载试装 APK。试装包使用调试签名。正式发布前，在仓库的 Actions Secrets 配置以下四项，并备份签名密钥。后续版本使用同一把密钥签名，用户才能覆盖升级。

- `ANDROID_KEYSTORE_BASE64`，APK 签名用 JKS 或 PKCS12 文件的 Base64 内容。
- `ANDROID_KEYSTORE_PASSWORD`，密钥库密码。
- `ANDROID_KEY_ALIAS`，密钥别名。
- `ANDROID_KEY_PASSWORD`，密钥密码。密钥库和密钥使用相同密码时填写同一个值。

桌面版 Release 发布后，推送与 [Android 版本号](desktop/src-tauri/tauri.android.conf.json) 匹配的标签，例如 `android-v0.1.2`。工作流会签名并安装验证 APK，再将其添加到同版本的桌面 Release，例如 `v0.1.2`。

本地试装构建需要 Node.js 22、JDK 17、Rust stable，以及 Android SDK 36 和 NDK 28.2.13676358。设置 `JAVA_HOME`、`ANDROID_HOME` 与 `NDK_HOME`，从仓库根目录执行：

```sh
rustup target add aarch64-linux-android x86_64-linux-android
npm ci --prefix desktop
bash desktop/build-android.sh --debug
```

APK 位于 `desktop/src-tauri/gen/android/app/build/outputs/apk/`。

<details>
<summary>环境变量与部署细节</summary>

- [.env.example](./.env.example) 提供 Compose 可用的变量模板。后端可从 `AMAP_WEB_SERVICE_KEY` 读默认 Web 服务 Key，前端构建可用 `VITE_AMAP_JS_KEY` 和 `VITE_AMAP_SERVICE_HOST`。
- 驾车批大小、发请求速率和在途上限分别由 `AMAP_BATCH_SIZE`、`AMAP_QPS`、`AMAP_MAX_CONCURRENCY` 配置，默认依次为 20、1、1。裸机运行时把这些变量导入后端进程环境。参数范围、账户核验情况和离线结果见 [高德距离测量性能报告](./backend/AMAP_PERFORMANCE.md)。
- `TISO_DRIVING_DEFAULT_MAX_POINTS` 和 `TISO_DRIVING_DEFAULT_MAX_REQUESTS` 设置新建驾车任务的默认点数与 HTTP 请求预算。默认 2,000 点和 150 次，最高可设为 20,000 点和 300 次。客户端可指定预算，已保存的日程沿用保存时的值。
- 裸机后端可设置 `TISO_SETTINGS_FILE` 和 `TISO_RESULTS_FILE` 持久化高德设置与历史结果。省略时，数据保留在当前后端进程中。Compose 使用 `/var/lib/tiso` 下的配置文件、SQLite 数据库和地铁路网目录。
- Nginx 将 REST 和 SSE 同源代理到后端。对外部署时，由 HTTPS 反向代理接入回环端口，为站点和 API 配置认证及限速，并关闭 SSE 缓冲。高德设置面板和内置代理仍通过回环地址访问。
- 在使用自有代理 CA 的环境中，可通过 BuildKit secret 提供可信 CA 文件。

```sh
TISO_BUILD_CA_FILE=/etc/ssl/certs/ca-certificates.crt \
  docker compose -f compose.yaml -f deploy/compose.build-ca.yaml up --build --wait
```

</details>

<details>
<summary>高德接口验证</summary>

在 `backend` 目录运行以下脚本可检查入口，默认使用离线模式。

```sh
uv run --locked python -m scripts.verify_amap
uv run --locked python -m scripts.verify_amap_transit
```

真实验证需先获得配额授权，通过环境变量提供 `AMAP_WEB_SERVICE_KEY`，再加 `--live --max-requests 2`。驾车验证的两次请求分别覆盖单起点和批量起点。地铁验证还需要用 `--origin` 和 `--destination` 指定站点，格式为 `POI_ID,经度,纬度`，并用 `--departure` 指定出发时间，例如 `2026-12-01T08:00+08:00`。脚本输出省略密钥和请求 URL。

</details>

## 数据与限制

- **驾车** · 使用 GCJ‑02 坐标，算路方向为**采样点到目的地**。自适应六边形网格在内圈采样、沿外圈分方向探测，再对可达边缘加密。海上和大陆陆地范围外的采样点在请求前筛除，等时线和等时面按海岸线裁剪。缺测区留白，距离或配额先触及上限时会标记外缘未确认。
- **地铁** · 随附上海、北京、广州、成都、武汉、深圳和杭州的路网。首次分析其他城市时会尝试从 OpenStreetMap 构建路网并保存在本地。结果采用静态估算，实际班次、首末班和步行道路会影响行程。[OpenStreetMap 版权及许可](https://www.openstreetmap.org/copyright)

<details>
<summary>采样参数和地铁路网</summary>

- 驾车网格的最小间距可选 250、500 或 1000 米，默认 250 米。内圈以 1 或 2 公里开始采样，外圈以两倍间距探测。发现可达、接近上限或缺测时补采。等时线加密同时考虑实测中点耗时误差和等时线位移，当前阈值分别为 45 秒和 50 米。
- 地铁步行速度默认 1.2 m/s，可在 0.5–7.0 m/s 之间调节，用于直接步行与站外接驳。站间行车时间按距离和停站开销估算，换乘时间由本地路网估算。预置路网位于 [backend/app/core/data/metro/](./backend/app/core/data/metro/)。
- 在 `backend` 目录运行 `uv run --locked python -m scripts.build_metro_network --city 913067` 可从 OpenStreetMap 重建上海路网。可用 `TISO_OVERPASS_URL` 更换 Overpass 服务，或通过 `--overpass-json` 使用已下载的数据。本地开发可用 `TISO_METRO_DIR` 指定保存目录。

</details>
