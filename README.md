# NL2FOFA

本地命令行答卷工具。导入题包、逐题录入、断点续填、检查格式并导出 JSON。工具离线运行，不生成或执行查询，不自动上传。

## Windows 快速使用

从项目目录打开 PowerShell。首次安装需要 Python 3.11 或更高版本。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\run.cmd init "$HOME\Downloads"
```

已初始化的目录直接双击 run.cmd 或执行下列命令。

```powershell
.\run.cmd review
.\run.cmd review --id M001-S009
.\run.cmd review --all
.\run.cmd check
.\run.cmd export --name "选手名称"
```

默认跳过已填题。输入单行答案后按回车保存。空回车保留原值，/no 写入比赛规定的不可转换文本，/clear 清空本题，/quit 结束。每次仅打开一个录入窗口。把示例姓名替换为实际参赛名称。

## 文件与校验

- 导入目录应包含题目.json、答案模板.json、参赛包.txt，或同名 DOCX。两者共存时优先读取 JSON 和 TXT。编号取自参赛包首行。
- data 保存题包副本。outputs/progress.json 保存进度，outputs/validation.json 列出未填题与格式问题。上述目录由 Git 忽略。
- 检查题号集合、重复项、包编号、姓名、空答案、换行、Markdown 围栏、固定文本和大小。按 8,000,000 字节保守限制，UTF-8 输出。check 未通过时返回 1。
- 仅成功导出时更新 outputs/答案.json。修改进度后需要重新导出。提交前人工核对语义、敏感信息及文件版本。
- 换包请为每条命令增加同一工作目录参数，例如 `.\run.cmd --workspace .\data\second init D:\newpack`。请勿将私人数据加入版本控制。
- 运行测试可使用 `.\.venv\Scripts\python.exe -m pytest -q`。测试仅使用合成样本。

## 答卷示例

[答案草稿](examples/答案草稿.json) 展示 100 条记录中已填 5 条的进度。参赛包编号已替换为 `pkg-example`，姓名留空。示例仅供查看格式，不能直接提交。
