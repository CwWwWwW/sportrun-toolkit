SportRun 控制台（绿色版）

1. 解压到可写目录（如 D:\sportrun，不要放 Program Files）。
2. 双击 sportrun.exe / sportrun.cmd 进入交互界面；输入 -help 查看分级菜单，flows 查看跨阶段流程。
3. 首次使用：输入 detect；有失败项输入 repair --yes；auto 可按时间自动执行。
4. 账号数据库：db info/check；账号默认完整显示，db list/db show/account list/show/creds/status/run --check 均可加 --mask 打码；多账号：multi。
5. 迁移旧配置：把已有 config/sportrun.json、work/WMPFDebugger-main 放到解压目录对应位置。
6. config/trajectory_template.json 已随包提供；缺失时会退回合成轨迹。
7. 重建环境/重新提取 key/重新登录建议使用源码版：pip install -e ".[tools]"。

注意：本程序仅用于本人账号/授权测试环境。详见 docs/部署指南.md。