SportRun 控制台（绿色版）

1. 解压到可写目录（如 D:\sportrun，不要放 Program Files）。
2. 双击 sportrun.exe 打开命令行；运行 sportrun --help 查看命令。
3. 首次使用：sportrun detect 检测全部，sportrun repair 修复全部。
4. 账号数据库：sportrun db info/check；多账号：sportrun multi。
5. 迁移旧配置：把已有 config/sportrun.json、work/WMPFDebugger-main 放到解压目录对应位置。
6. config/trajectory_template.json 已随包提供；缺失时会退回合成轨迹。
7. 重建环境/重新提取 key/重新登录建议使用源码版：pip install -e ".[tools]"。

注意：本程序仅用于本人账号/授权测试环境。详见 docs/部署指南.md。