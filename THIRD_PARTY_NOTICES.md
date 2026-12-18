# THIRD PARTY NOTICES

本程序运行时使用以下第三方组件（由 PyInstaller 打包进 sportrun.exe）：

- Python (PSF License) - https://www.python.org/
- requests (Apache-2.0) - https://github.com/psf/requests
- pycryptodome (BSD-2-Clause / Public Domain) - https://www.pycryptodome.org/
- PyInstaller (GPL-2.0-or-later with bootloader exception) - https://pyinstaller.org/

设备目录包含从以下外部数据生成的派生数据：

- **MobileModels** — https://github.com/KHwang9883/MobileModels —
  Attribution-NonCommercial-ShareAlike 4.0 International (CC BY-NC-SA 4.0)。
  作者/维护者为 KHwang9883 与 MobileModels contributors；本仓库做了机型/非手机过滤、厂商归属归一、
  精确型号合并、候选 ID 生成和 Google 清单连接。MobileModels 派生部分继续受 CC BY-NC-SA 4.0 约束，
  完整条款随发布包放在 `LICENSES/MobileModels-CC-BY-NC-SA-4.0.txt`。
- **Google Play Supported Devices** — https://storage.googleapis.com/play_public/supported_devices.csv。
  来源 URL 未单独声明 SPDX 许可证；目录只把其 retail branding、marketing name、device 和 model 作为数据源字段，
  并为 Google-only 行明确标注“地区未在来源中区分”，不补写销售地区。

具体版本提交、SHA-256、过滤规则与已知边界见 [设备目录来源](src/sportrun/device_catalog/SOURCES.md) 和
`src/sportrun/device_catalog/catalog_metadata.json`。代码的 MIT 许可证不改变第三方数据本身的许可条件。

`data/device_catalog/form_factor_overrides.json` 是本项目人工维护的设备形态校正表，不来自第三方清单；
审核日期、SHA-256 和删除样本随 `catalog_metadata.json` 记录，发布包副本为
`data/DEVICE_CATALOG_FORM_FACTOR_OVERRIDES.json`。

以下组件不随发布包分发，仅由用户/源码方式安装：
- WMPFDebugger (MIT) - https://github.com/evi0s/WMPFDebugger，版本固定见 tools/WMPFDEBUGGER_PIN.json
- Node.js (MIT) - https://nodejs.org/
- Frida (wxWindows Library Licence) - https://frida.re/
- pefile (MIT) / capstone (BSD-3-Clause) - 仅源码版重建偏移时使用
