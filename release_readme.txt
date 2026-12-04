SportRun 控制台（绿色版）

1. 解压到可写目录（如 D:\sportrun，不要放 Program Files），再双击 sportrun.exe。
2. 浏览器会自动打开控制台；以实际打开地址为准（通常 http://127.0.0.1:8765/，被占用时自动换端口）。
3. 首次使用：左侧「修复 / 重新部署」→「一键诊断」，按提示补齐配置与运行环境。
4. 迁移旧配置：把已有 config/sportrun.json、work/WMPFDebugger-main 放到解压目录对应位置。
5. config/trajectory_template.json 已随包提供；缺失时会退回合成轨迹。
6. 重建环境/重新提取 key/重新登录建议使用源码版：pip install -e ".[tools]"。

注意：本程序仅用于本人账号/授权测试环境。详见 docs/部署指南.md。
