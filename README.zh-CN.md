# SpaceProof

[English](README.md) · [下载 Windows 桌面版](https://github.com/feiguang50-hub/spaceproof/releases/latest/download/SpaceProof.exe) · [全部版本](https://github.com/feiguang50-hub/spaceproof/releases)

**刚把几千张照片搬到新硬盘，怎么知道有没有漏拷？** 选中原文件夹和复制后的文件夹，SpaceProof 会读取两边的文件，标出缺失的项目、没拷完的文件，以及大小一样但内容不同的文件。之前用什么软件复制都可以。

核对过程在本机完成。程序不会复制、修改或删除被核对的文件。**即使内容全部一致，也请保留另一份独立备份。**

![本地生成的中文报告示例](docs/report-zh.png)

## 第一次使用

1. 等复制结束，暂停同步或编辑。在 Windows 双击 **SpaceProof.exe**。macOS 和 Linux 用户可按下文从源码运行。
2. 选择原文件夹和副本，例如 `E:\DCIM` 和 `F:\旅行\DCIM`，点击“开始核对”。默认重新读取两边对应的普通文件。
3. 查看各类差异的总数。窗口最多列出 500 项，内容差异和路径冲突排在额外文件之前。点击“另存报告”，在两个文件夹之外选择一个新的 HTML 文件名。用浏览器离线打开即可查看所有差异，无需重新核对。

如需中断后继续，开始前勾选“自动保存报告与断点续验选项”，选择新的进度文件，还可以指定报告路径。结束或停止时，窗口会列出已保存的路径并清空这两个输出框，可直接重新核对，不会覆盖已有文件。要续验，请在“读取旧进度”中选择保存的进度文件。

看到“副本较短”，说明副本现有的内容跟原件开头完全一致，但少了尾部数据，有可能是复制提前中断。看到“内容不一致”，报告会告诉你从第几个字节开始不同。先确认要保留哪个版本，再决定是否补拷。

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
- 读取时检查文件标识和时间，结束后重新扫描两边目录。两次扫描无法实现原子快照，不能保证发现并发修改、硬件故障或读取缓存带来的问题。设备编号不同也不能证明两份数据物理独立。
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
python -m PyInstaller --onefile --windowed --name SpaceProof desktop.py
(Start-Process -FilePath .\dist\SpaceProof.exe -ArgumentList '--self-test' -Wait -PassThru).ExitCode
~~~

自检会通过桌面界面核对临时目录里的两个不同文件，成功时退出码为 0。

[MIT 许可证](LICENSE)
