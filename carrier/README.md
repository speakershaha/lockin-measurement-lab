# Carrier review · 载板复核

**Engineering review only. Do not order, fabricate, assemble or energize.** No manufacturing bundle is provided. [Main experiment](../README.md) · [中文主线](../README.zh-CN.md)

![KiCad front and underside with the unfilled ground zone omitted](../figures/layout.svg)

Rev A is a separate Pico H / TLV9062 acquisition design. A90.36 sources PICO_3V3. The fitted 0 Ω R91 links it to +3V3 at U31.8. The fitted R92 links ADC_IN to ADC0. A supply flag records the **default** population assumption. It models no current, isolation or fault protection. With R91 absent and R92 fitted, the ADC path survives loss of front-end power. ERC can still report zero violations. The independent check enforces population, pin roles and reachability.

![Supply assertion and two failing controls](../figures/power.svg)

## Reproduce from the repository root

Use fresh directories outside the checkout. Python 3.12 standard library suffices for the first two checks. The first reads stored reports and parses the editable design. The second tries five deliberately corrupted copies.

~~~sh
python -ISB -X utf8 carrier/replay.py
python -ISB -X utf8 carrier/negative.py ../carrier-negative
~~~

KiCad CLI 10.0.8 was used for the next checks. Supply a trusted executable on PATH or append `--cli PATH_TO_CLI` to native.py, fault.py and population.py. Native exports are local, diagnostic only. Keep the entire output private. Do not upload plots, drill files, job files or saved project copies.

~~~sh
python -ISB -X utf8 carrier/native.py ../carrier-native --diagnostic-only
python -ISB -X utf8 carrier/negative.py ../carrier-all --run ../carrier-native
python -ISB -X utf8 carrier/fault.py ../carrier-fault
python -ISB -X utf8 carrier/population.py ../carrier-population
~~~

| Check | Recorded outcome | Limit |
|---|---|---|
| ERC, DRC after fill, DRC on reopened copy | Zero violations, unconnected items and parity errors where applicable. No ignored checks. | Default assembly only |
| XML and independent topology | 71 connected pins and 27 intentional no-connects | This flat design and orientation only |
| Diagnostic CAM comparison | 7 layer roles, 61 plated and 4 non-plated holes by position and diameter, both trace sets and ground contour | No factory DFM or optical inspection |
| R91 pad 2 redirected | 4 violations, 1 open, 1 parity error | Deliberate mutation on a copy |
| R91 marked DNP | ERC clean, independent test rejects | A schematic flag cannot observe assembly |

The native test checks return codes and JSON, then compares exported data with the saved, refilled copy. The offline package retains selected reports and a nets-only XML extract. A complete native rerun also checks seven CAM corruptions. On the recorded Windows run, the sandbox denied optional preference access. KiCad still wrote the required reports. See [native log](evidence/native.log) and [failure log](evidence/negative.log).

## 中文复验说明

**仅供工程审查，禁止据此采购、制板、装配或通电。** 本载板与 FPGA 测试壳分开。上图从可编辑 PCB 读取板框、焊盘、过孔和分层走线，背面左右镜像，省略地铜填充。供电图只表达网络关系，没有功耗测量。

原版经 R91 后 U31.8 缺驱动声明。修订版依照默认装配增加供电声明，统一 98 个引脚的网络命名，把 25 个过小标注调至 0.8 mm，并补齐四个非金属化安装孔的装配边界。孔周 3.5 mm 半径仍是设计假设。独立检查验证电源与采样链的四种装配组合，拒绝把缺装 R91 的版本当作默认配置。R91 缺装而 R92 保留时，信号与失电前端仍相连。ERC 无报错不能证明安全。

第一组命令检查报告和五个反例。第二组在新目录填铜、保存、重开复检，独立核七层和钻孔，再对十二个破坏样本、错接和缺装分别验收。仅本机生成诊断中间件，禁止将整个输出目录加入发布。未核机械干涉、启动瞬态、反向供电、输入保护、热、电磁兼容、ADC 采样回踢、器件实差或实装可靠性。

## Reference basis · 依据

Pin and package references are the [Pico datasheet RP-008307-DS-3](https://pip-assets.raspberrypi.com/categories/610-raspberry-pi-pico/documents/RP-008307-DS-3-pico-datasheet.pdf), Fig. 2 and §2.1, and [TI SBOS839N](https://www.ti.com/lit/ds/symlink/tlv9062.pdf), Fig. 5-6. See also the [KiCad 10 CLI manual](https://docs.kicad.org/10.0/en/cli/cli.html). The local symbols and footprints are project drawings. External manuals, vendor libraries and tools are excluded. No license is granted here.

AI assisted with carrier design, testing and documentation. Independently reviewed and verified by the project author. This statement does not imply hardware validation or third-party review.

AI 辅助载板设计、测试与文档编写。项目作者已独立复检。此声明不代表实物验证或第三方审查。
