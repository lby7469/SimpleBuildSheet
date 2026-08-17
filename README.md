# 简配单

一个简洁的 Windows 装机配置单桌面应用。

## 功能

- 标题、表头、配件分类、名称、价格、备注和合计说明均可编辑
- 当前配置自动保存，关闭后再次打开可继续编辑
- 配件名称与最近一次价格自动记忆；再次输入名称前缀时显示下拉建议
- 上下键选择建议，按 Enter 或 Tab 填充完整名称和历史价格
- 同名配件的新价格自动覆盖旧价格
- 右键任意单元格可设置字体颜色，颜色会随配置自动保存
- 右键配件名称或联想列表中的项目可人工删除历史预设
- 自动扫描 EXE 同目录下的 `预设导入` 文件夹，支持 CSV/TXT 批量导入预设
- 自动计算总价
- 界面仅保留配置表格，没有工具栏和其他组件

数据保存在 `%LOCALAPPDATA%\SimpleBuildSheet\data.json`。

## 批量导入预设

把 CSV 或 TXT 文件放进 EXE 旁边的 `预设导入` 文件夹。CSV 使用 `名称,价格` 两列；TXT 使用 Tab 分隔名称和价格。软件启动时和运行过程中都会自动扫描，相同名称的新价格会覆盖旧价格。

## 复制到其他电脑

无需安装 Python。把 EXE 和旁边的 `预设导入` 文件夹一起复制到其他 Windows 电脑即可运行。如果还要迁移当前配置、字体颜色和手工记录的历史预设，请在关闭软件后把 `%LOCALAPPDATA%\SimpleBuildSheet\data.json` 复制到新电脑的相同位置。

## 本地运行

```powershell
python -m pip install -r requirements.txt
python app.py
```

## 打包 EXE

在 PowerShell 中运行：

```powershell
.\build.ps1
```

生成文件位于 `dist\简配单.exe`。
