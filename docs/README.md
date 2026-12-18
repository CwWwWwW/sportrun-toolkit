# SportRun 文档索引

> 主页只保留介绍与核心命令；完整文档从这里进入。

## 入门

- [使用手册](USAGE.md)：交互式 CLI、完整命令、日常流程、排障
- [CLI 参考](CLI.md)：命令模板、子命令/旧写法对照、退出码、版本对齐与参考来源
- [部署指南](部署指南.md)：环境要求、绿色版/源码安装、首次使用
- [Tor 严格转发](TOR_INTEGRATION.md)：项目自有 Expert Bundle、WebTunnel/Snowflake/obfs4、Control 协议与 fail-closed 校验
- [数据库](数据库.md)：canonical 单库、账号/分组、导入导出、迁移
- [设备目录来源](../src/sportrun/device_catalog/SOURCES.md)：有限设备目录、数据归属、哈希、覆盖与不可选边界

## 参考

- [架构说明](ARCHITECTURE.md)：模块职责、目录结构、数据流
- [接口清单](接口清单.md)：`/f/api` 接口注册表、签名与风险标记
- [服务端可见信息](SERVER_VISIBLE.md)：出站 header、字段与校验
- [隐私与痕迹](PRIVACY_AND_TRACES.md)：本机痕迹、日志脱敏、清理
- [OPSEC 矩阵](OPSEC_MATRIX.md)：设备指纹/审计/风险对照

## 测试与安全

- [安全测试报告](安全测试报告.md)：SR 系列测试与结论
- [已知剩余风险与待办](已知剩余风险与待办.md)
- [程序依赖与已知问题清单](程序依赖与已知问题清单.md)
- [健康跑实测结论](../健康跑实测结论.md) / [晨跑实测结论](../晨跑实测结论.md)
