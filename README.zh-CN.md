# SpaceProof

[English](README.md) · [下载 Windows 桌面版](https://github.com/feiguang50-hub/spaceproof/releases/latest/download/SpaceProof.exe) · [全部版本](https://github.com/feiguang50-hub/spaceproof/releases)

把相机卡里的照片拷到硬盘后，哪个文件漏了，哪个只拷了一半，哪个大小相同、内容却变了？SpaceProof 会在本机逐字节比对两个文件夹，不会改动、复制或删除里面的文件。

![SpaceProof 桌面版选中一张大小相同、内容不同的照片](docs/desktop-zh.png)

看第一行的 `DSC_0084.NEF`。原件和副本都是 **1,445,984 字节**，但从第 **65,537** 个字节开始就不同。下一张 `DSC_0085.JPG` 则是前半段一致，后面没拷完。截图使用生成的测试文件，[离线报告](docs/report-zh.png)里有全部六项差异。

## 核对一份副本

1. 等复制完成，暂停同步。Windows 用户可直接打开 [SpaceProof.exe](https://github.com/feiguang50-hub/spaceproof/releases/latest/download/SpaceProof.exe)。macOS 和 Linux 用户可按下文用 Python 运行。
2. 选中对应的两个文件夹，例如 `E:\DCIM` 和 `F:\旅行\DCIM`，点击“开始核对”。从 Windows 资源管理器“复制文件地址”得到的路径可以带引号粘贴。
3. 按差异类型筛选，或按 **Ctrl+F** 搜索所有路径。选中一行看差异详情，多选后按 **Ctrl+C** 可复制相对路径，每行一条。
4. 点击“另存报告”，在两个文件夹之外保存新的 HTML 文件。即使当前只筛选了部分路径，报告也会包含全部结果，可以离线查看、搜索和打印。

如果文件很多，可以在开始前点“报告与续验”，指定一个新的进度文件。中途点“停止”后，下次在“读取进度”里选中这份记录，就能沿用已完成的匹配。最终确认时请关闭续验，完整重读一次。

出现差异时，请先判断要保留哪个版本。**即使核对一致，也请保留另一份独立备份。**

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

- **中断后继续**。在窗口中停止或在终端按 Ctrl+C。进度文件只记录已核对一致的文件。中断时还在读取的大文件会从头核对。每次保存请用新文件名。
- **需要完整结论时重新核对**。续验会根据文件标识、大小和时间等属性复用旧结果。这些属性有时无法反映内容变化。只要复用过旧记录，就不会显示全部核对通过。最后去掉 `--resume` 或清空“读取旧进度”，再完整跑一次。
- **保护隐私**。报告和进度文件含有路径，分享前请检查文件名等信息。两者都要放在核对目录之外，程序拒绝覆盖已有文件。

## 怎么看结果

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
- Windows 遇到末尾带点、空格或名称保留的文件时，可能会打开另一个文件。SpaceProof 会跳过这类路径，并将本次核对标为未完成。请在能保留完整文件名的系统上另行核对。
- 读取时检查文件标识和时间，结束后重新扫描两边目录。在 Windows 上还会比对系统可提供的元数据变更时间。使用 0.1 版的 Windows 进度文件时，部分或全部文件可能需要重读。两次扫描无法实现原子快照，不能保证发现并发修改、硬件故障或读取缓存带来的问题。设备编号不同也不能证明两份数据物理独立。
- 仅核对常规文件的主要内容。不会验证原照片能否正常打开，也不核对权限、两边的时间戳、扩展属性、资源分支和备用数据流。请勿仅凭本次结果清空原盘。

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
