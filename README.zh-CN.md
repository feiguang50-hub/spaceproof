# SpaceProof

逐字节核对两个文件夹，列出缺失、多出或内容不同的文件。只读，不改动原件和副本。

[下载 Windows 版](https://github.com/feiguang50-hub/spaceproof/releases/latest/download/SpaceProof.exe) · [所有版本](https://github.com/feiguang50-hub/spaceproof/releases) · [English](README.md)

![文件核对结果，选中的两份文件大小相同，内容不同](docs/desktop-zh.png)

这次核对有 7 条路径差异，其中 4 个文件列入了补拷清单，另有一对路径不同但内容相同。两份 `DSC_0084.NEF` 都是 1,445,984 字节，第一处差异在第 65,537 字节。[查看这次核对的报告](docs/report-zh.png)

## Windows

1. 等复制结束，暂停同步，打开 `SpaceProof.exe`。从资源管理器拖入两个文件夹，或分别粘贴原件和副本路径。顺序反了可以点“交换目录”。
2. 点“开始核对”或按 **Ctrl+Enter**。选中一行看差异，点“定位原件”或“定位副本”在资源管理器里找到文件。按 **Ctrl+F** 搜索，点列名排序。
3. **补拷清单**列出漏拷、内容不同和长度不一致的文件。保存的 TXT 是所有页筛选结果中的原件相对路径，按当前顺序排列。覆盖已有文件前，请先确认保留哪个版本。
4. **异名同内容**把内容完全相同的原件路径和副本路径并排列出。可以复制两列到表格。改名或移动过的文件仍算路径差异，确认过的配对不再列入补拷清单。
5. 手动处理后，点**从头核对**重新读取两边的文件。这个按钮不沿用进度，也不写入设置中的报告或进度文件。

点“另存报告”保存所有差异，收件人可以在浏览器里切换到补拷清单再打印。表格中按 **Ctrl+A**、**Ctrl+C** 可复制所有页的筛选结果。点“目录与设置”查看完整路径，点“返回结果”保留之前的筛选。

有中断、跳过或读取失败时不提供补拷清单。空目录、额外文件、路径冲突和名称不明确的项目需要单独检查。SpaceProof 不会替你复制、改名或删除文件。

两个盘符可能共用一块磁盘。SpaceProof 会查询 [Windows 卷信息](https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ni-winioctl-ioctl_volume_get_volume_disk_extents)。即使文件完全一致，只要两份数据共用磁盘，程序也会提示磁盘编号。核对不同卷时，JSON 中的 `shared_disks` 列出共用的磁盘编号，查不到信息时为 `null`。空列表也不能保证两份数据物理独立。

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
spaceproof "原件" "副本" --lang zh --recopy-list 待检查.txt
~~~

进度文件只记录核对一致的文件。按 Ctrl+C 中断后，未读完的文件下次从头读取。`--resume` 根据文件标识、大小和时间复用结果，可能漏掉内容变化。要完整核对，请去掉这个参数。

`--recopy-list` 输出 UTF-8 文本，每行一个相对路径。没有可列出的文件时不写入，JSON 里的 `recopy_list` 为 `null`。

报告、清单和进度文件中会保留路径。请使用两个核对目录以外的新文件名，程序不会覆盖已有文件。

## 退出码

| 退出码 | JSON 状态 | 含义 |
| --- | --- | --- |
| 0 | `verified` | 至少有一个常规源文件，两边路径完全对应，本次重新读取后内容均一致，期间未检测到变化。 |
| 1 | `different` | 缺少文件或目录、内容不同、文件与目录冲突，或者副本和原件实际指向同一个文件。 |
| 2 | `incomplete` | 中断、读取失败、跳过项目、检测到核对期间的变化或运行出错。报告中也可能同时列出已发现的差异。 |
| 3 | `review` | 目标多出项目、复用了旧记录或没有常规源文件，同时未发现更严重的问题。 |

## 核对范围与限制

- 按相对路径精确比较，包含空目录。如果某个非零大小在缺失和多出的文件中各只出现一次，程序会逐字节核对这对文件。确认一致时，JSON 的 `same_content_at` 记录另一边的路径。大小相同的候选不唯一时不会猜测配对。仅凭大小写或 Unicode 写法给出的候选提示未经内容验证。能识别的跨目录原件硬链接会标为冲突。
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
