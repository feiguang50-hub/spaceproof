# SpaceProof

逐字节核对两个文件夹，列出缺失、多出或内容不同的文件。只读，不改动原件和副本。

[下载 Windows 版](https://github.com/feiguang50-hub/spaceproof/releases/latest/download/SpaceProof.exe) · [所有版本](https://github.com/feiguang50-hub/spaceproof/releases) · [English](README.md)

![文件核对结果，选中的两份文件大小相同，内容不同](docs/desktop-zh.png)

截图来自一次测试。两份 `DSC_0084.NEF` 都是 1,445,984 字节，第一处差异在第 65,537 字节。[查看这次核对的报告](docs/report-zh.png)

## Windows

1. 复制完成后暂停同步，打开 `SpaceProof.exe`。
2. 选择原件目录和副本目录，例如 `E:\DCIM` 和 `F:\旅行\DCIM`，也可以粘贴带引号的路径。选反了就点“交换目录”。点“开始核对”或按 **Ctrl+Enter**。
3. 点一行看详情，点列名按结果、相对路径或文件大小排序。按 **Ctrl+F** 搜索路径。
4. 要列出漏拷的文件，先选“副本缺失”，再点“全选”和复制按钮。在表格里按 **Ctrl+A**、**Ctrl+C** 也能复制所有页的筛选结果，每行一个相对路径。
5. 点“另存报告”保存 HTML。报告包含全部结果，不受当前筛选条件影响。

两个盘符可能共用一块磁盘。SpaceProof 会查询 [Windows 卷信息](https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ni-winioctl-ioctl_volume_get_volume_disk_extents)。即使文件完全一致，只要两份数据共用磁盘，程序也会提示磁盘编号。核对不同卷时，JSON 中的 `shared_disks` 列出共用的磁盘编号，查不到信息时为 `null`。空列表也不能保证两份数据物理独立。

屏幕高度有限时，核对后会自动收起目录栏。点“目录与设置”查看完整路径，再点“返回结果”继续查看原有的筛选结果。

需要中途停止时，先在“报告和进度”里指定一个新的进度文件。下次用“读取进度”打开它即可继续。要让程序重新读取所有文件，请清空“读取进度”。

## 用 Python 运行

下载并解压[源码](https://github.com/feiguang50-hub/spaceproof/archive/refs/heads/main.zip)，在项目目录使用 Python 3.12 或更高版本。运行时无需第三方库。图形界面需要 Tkinter，部分 Linux 发行版需另装 `python3-tk`。

~~~sh
python -m spaceproof.gui
python -m spaceproof "原件" "副本" --lang zh --report 结果.html
~~~

也可以在虚拟环境里运行 `python -m pip install .`，安装 `spaceproof` 和 `spaceproof-gui` 两个命令。

~~~sh
spaceproof "原件" "副本" --lang zh --checkpoint 第一次.jsonl
spaceproof "原件" "副本" --lang zh --resume 第一次.jsonl --checkpoint 第二次.jsonl
spaceproof "原件" "副本" --lang zh --json --report 全量结果.json
~~~

进度文件只记录核对一致的文件。按 Ctrl+C 中断后，未读完的文件下次从头读取。`--resume` 根据文件标识、大小和时间复用结果，可能漏掉内容变化。要完整核对，请去掉这个参数。

报告和进度文件中会保留路径。请使用两个核对目录以外的新文件名，程序不会覆盖已有文件。

## 退出码

| 退出码 | JSON 状态 | 含义 |
| --- | --- | --- |
| 0 | `verified` | 至少有一个常规源文件，两边路径完全对应，本次重新读取后内容均一致，期间未检测到变化。 |
| 1 | `different` | 缺少文件或目录、内容不同、文件与目录冲突，或者副本和原件实际指向同一个文件。 |
| 2 | `incomplete` | 中断、读取失败、跳过项目、检测到核对期间的变化或运行出错。报告中也可能同时列出已发现的差异。 |
| 3 | `review` | 目标多出项目、复用了旧记录或没有常规源文件，同时未发现更严重的问题。 |

## 核对范围与限制

- 按相对路径精确比较，包含空目录。大小写或 Unicode 写法不同只会给出候选提示，不能直接确认改名后的文件一致。能识别的跨目录原件硬链接会标为冲突。
- 文件按 1 MiB 分块读取，完整核对需要读完两边的数据。目录清单和差异记录占用的内存随路径数增加。
- 跳过链接、特殊文件、Windows 重解析点和脱机项目，以及能识别的其他设备挂载点。请使用互不嵌套、可信且稳定的目录。读取云端文件可能触发下载。
- Windows 遇到保留名称或末尾带点、空格的文件名时，可能会打开另一个文件。SpaceProof 会跳过这类路径，并将本次核对标为未完成。请在能保留完整文件名的系统上另行核对。
- 读取时检查文件标识和时间，结束后重新扫描两边目录。在 Windows 上还会比对系统可提供的元数据变更时间。使用 0.1 版的 Windows 进度文件时，部分或全部文件可能需要重读。两次扫描无法实现原子快照，不能保证发现并发修改、硬件故障或读取缓存带来的问题。设备编号不同也不能证明两份数据物理独立。
- 仅核对常规文件的主要内容。不会验证文件能否正常打开，也不核对权限、两边的时间戳、扩展属性、资源分支和备用数据流。请勿仅凭本次结果清空原盘。

## 开发与打包

~~~sh
python -m unittest discover -s tests -v
python -m pip install build
python -m build
~~~

在带有 Tkinter 的 Windows 环境下，从仓库根目录打包桌面版并运行静默自检。

~~~powershell
python -m pip install pyinstaller
python -m PyInstaller --onefile --windowed --name SpaceProof --collect-data spaceproof --icon docs/spaceproof.ico desktop.py
(Start-Process -FilePath .\dist\SpaceProof.exe -ArgumentList '--self-test' -Wait -PassThru).ExitCode
~~~

自检会通过桌面界面核对临时目录里的两个不同文件，成功时退出码为 0。

[MIT 许可证](LICENSE)
