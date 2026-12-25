# Qt ARM64 交叉编译工具

Windows 绿色 GUI + WSL `Ubuntu-20.04`：选 Qt 工程目录，**一键交叉编译并打包**出 aarch64 运行包（glibc ≤ 2.31，适配麒麟等 focal 系客户机）。

| 组件 | WSL 路径 |
|------|----------|
| 交叉编译器 | `aarch64-linux-gnu-g++` |
| sysroot | `/opt/arm64-rootfs`（Ubuntu focal） |
| Qt 目标库 | `/opt/Qt5.14.2-arm64` |
| Qt 主机工具 | `/opt/Qt5.14.2-host` |

## 交付物（换机 / 发给同事）

两样即可（GitHub Release，不进 git）：

1. [`QtArm64Cross.exe`](https://github.com/miaotaogou-create/qt-arm64-cross/releases/tag/app-v1.3.0)（约 55 MB，双击即用）
2. 环境包 [`Ubuntu-20.04-cross-env.tar.gz`](https://github.com/miaotaogou-create/qt-arm64-cross/releases/tag/env-ubuntu-20.04)（约 1.8 GB）

本机开发也可 `.\build_exe.ps1` 自己打 exe。

## 日常用法（傻瓜主路径）

1. 双击 `QtArm64Cross.exe`
2. **选源码目录**（含 `.pro` 或 `CMakeLists.txt`）
3. 点 **交叉编译并打包**
4. 看日志；成功后 **打开产物文件夹**

默认：Release、生成运行包、产物在工程下 `dist/arm64-kylin/`。  
多个构建文件时才会弹出选择；FFmpeg / 全量清理等在「高级选项」。

## 新电脑首次（可接受的依赖向导）

类似 Wireshark 首次要装抓包驱动：本工具首次需要交叉环境。

1. 打开软件 → 点顶部 **准备环境**
2. **一键导入环境包** → 选上述 `.tar.gz`
3. 若尚未启用 WSL，按 UAC 提示操作；需重启则重启后再开本工具会接着导入
4. 显示「环境就绪」后回到交叉编译页即可日常使用

发行版名一般保持 `Ubuntu-20.04`。  
`tools/` 会镜像到 `%LOCALAPPDATA%\QtArm64Cross\toolkit\`。  
设置在 `%USERPROFILE%\.qt-arm64-cross\settings.json`。

## 可选：共享产物

编完后可到 **共享产物** 页，把产物目录用 HTTP 发给客户机（浏览器 / `wget`）。访问不通时检查防火墙是否放行端口。

## 从零搭建（无环境包时）

有 Release 环境包时**不必**走这条。仅在无包或要本机重编工具链/Qt 时：

1. 已装好 WSL，发行版名 `Ubuntu-20.04`
2. 「准备环境」→ **从零搭建**：安装工具链 → 再编译 Qt 5.14.2（约一小时）
3. 脚本默认代理 `http://127.0.0.1:7897`，可按本机改 `PROXY_URL`

## 开发与重新打包

```powershell
pip install -r requirements.txt pyinstaller
.\build_exe.ps1
```

开发调试：`python run.py`  
冒烟：`python run.py --smoke`  
最小自检：`python selfcheck.py`

### 命令行编译（无 GUI）

```powershell
$tk = "/mnt/c/path/to/qt-arm64-cross"
$proj = "$tk/examples/hello_qmake"
wsl -d Ubuntu-20.04 bash -lc "export TOOLKIT='$tk' PROJECT='$proj' BUILD_SYSTEM=qmake PRO_FILE=hello_qmake.pro DO_BUNDLE=1 && bash '$tk/tools/cross_build.sh'"
```

CMake：设 `BUILD_SYSTEM=cmake`、`CMAKE_FILE=CMakeLists.txt`。

### 编译 app_mast 类工程

- 构建文件：`app_mast.pro`
- 高级选项勾选 **附加 FFmpeg**
- 本工具不跑 mediamtx 等工程专属步骤

## 目录结构

```
qt-arm64-cross/
  QtArm64Cross.exe
  build_exe.ps1
  run.py
  crosskit/          # WSL 编排、检测、设置、HTTP 共享
  gui/               # PySide6 界面
  tools/             # 交叉编译脚本（打进 exe）
  examples/hello_qmake/
  examples/hello_cmake/
```

## 约束

- 产物须通过 `GLIBC_2.32+` 检查（脚本内保留）
- 不重做 Qt、不换 sysroot 发行版
- 不做完整 IDE；远程部署仅提供可选 HTTP 共享
