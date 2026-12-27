# 锁相测量实验

[English](README.md) · [离线演示](demo.html) · [验证口径与来源](VALIDATION.md) · [项目主页](https://speakershaha.github.io/lockin/zh/) · [演示视频](https://speakershaha.github.io/assets/lockin/demo.mp4)

**为什么一个看起来合理的 0° 可能是错的？** 窗 3 与窗 5 的投影相同，I = 16776704、Q = 0。窗 3 少一拍，窗 5 完整。只要传输中清掉窗 3 的一个缺口位，仅检查数值合理性的接收器就会把两个窗都显示成 0°。

![合成输入、定点锁相、总线和接收校验](figures/chain.svg)

> **仅软件实验与设计复核。** FPGA 测试壳、Pico H 载板和主机接收程序分属不同实验。没有集成实机。禁止据此制板、装配或通电。

## 快速复跑

需要 Python 3.10 以上版本（含 3.10）及其标准库，PATH 中有支持 C11 原子操作的 GCC、iverilog 和 vvp。在仓库根目录执行，输出到一个尚不存在的同级目录。

```sh
python run.py "../new run"
```

看到 PASS 后打开新目录的 `demo.html`。仓库中的同名文件来自一次完整运行，单独打开只看存档。输出目录另有原始握手、总线、C 出队、标量参考、受保护的 `guarded.csv` 和故意展示错误的 `UNPROTECTED.csv`。

## 从模型一直复跑到主机

扩展入口先跑上面的原实验，再把行为模型生成的 16 窗送进 RTL 和两种主机 C 编码。使用 Python 3.12，保留上述编译工具。第二条可单独运行，仅需标准库。每次使用未占用的新目录。

~~~sh
python -ISB -X utf8 run.py --extended ../extended
python -ISB -X utf8 run.py --review ../review
~~~

第一条须看到 **EXTENDED PASS** 且退出 0。查看 `analog.slots`、`analog.bus` 和 `analog.csv`，与[预期表](figures/bridge.csv)逐行比对。第二条重算 1,007 窗，核 15 个无源件的数值和 30 个端点，并检查图、布局布线和载板存档。它不调用 RTL、原生 KiCad 或布局布线工具。

![同一投影下的两种原始波形](figures/adc.svg)

前两窗都是 4 kHz，输入峰值仅差 20 nV，一级连续余量一正一负。量化后全部 1,024 槽逐字节相同。第三窗明显越界，原码能提示非单音，三窗在 1 kHz 的投影却都是零。第 3 号窗可给出未校准相位，4、5 号窗分别因缺样和标志拒显。窗号从 0 开始。**所有窗的模拟状态都保持未知。**

[前端独立试验](overload/README.md)保留原始范围和锁定记录。这里新增的桥只传样本、缺口和标志，内部余量只用于评分。4 kHz 是刻意超出应用假设的合成压力。未做 SPICE 或实测。详见[核查口径](VALIDATION.md#model-to-slot-bridge)。

## 同一读数，三种情况

![保留标志、传输清除和源端补零的逐项对照](figures/failure.svg)

| 窗 3 的数据来源 | 旧显示 | 受保护显示 |
|---|---|---|
| 缺口标志完整 | 留空 | 留空，窗 5 可显示 0° |
| 采集后清掉缺口位 | 误显 0° | 16 窗全部拒显，包括窗 5 |
| 采集前已将缺口补成有效零 | 误显 0° | 仍显示 0° |

后两种情况的总线和接收数据逐字节一致。关键差异在于源端实际记录了什么。分别执行以下三条命令，第二条预期退出 2，只打印 `SUPPRESSED MISMATCH`。末参数为文件桥实际退出码，这三次桥接都成功。

```sh
python display.py EXTRA001 13 "../new run/extra.proof" "../new run/extra_13.rx" 0
python display.py EXTRA001 13 "../new run/extra.proof" "../new run/erase_gap_13.rx" 0
python display.py EXTRA001 13 "../new run/upstream.proof" "../new run/upstream_13.rx" 0
```

## 能验证什么

合成槽位进入定点锁相核与存储器映射外设。测试台记录握手和实际读写事务，主机 C 从文件桥接收并出队。独立标量 C 与整数分桶参考事后逐帧核对。主测试 4 次 RTL、每次 16 窗、2 种编码，总计 128 次比较，含重复输入。第 5 次 RTL 单列验证源端静默补零。另有 3,072 个出队后单比特反例，未逐次重跑 RTL。

可信的预期批号和源摘要是前提。同机文件只模拟该通道。每批 192 B 载荷外加 32 B 无签名摘要，若另传标识再加 8 B。需等待整批结束。相同载荷互换、整套记录重放、源端漏标和模拟过载都可能通过。数学相位未经仪器校准。

## 可选的核级检查

如果 Q 累加器只错一拍，下一拍恢复，最终帧还能完全正确。把 Yosys、Icarus 和 Python 加入 PATH 后可重现这个例子。

```sh
python -ISB -u formal/check.py "../new formal run"
```

[检查入口](formal/README.md)用 SAT 核验十组单步性质和一个跨四拍的槽级计算，再从复位出发用仿真走到全部十个覆盖点。第 69 沿和第 8196 沿分别注入 Q 短错，进入错误和恢复各触发一次保持检查。[整窗论证](VALIDATION.md#checking-the-shared-rom-core)结合槽级结果和整数范围，跨槽归纳由文档给出。验证范围止于锁相核接口。

## 可选的 FPGA 布局布线对照

运行 `python -ISB pnr/audit.py` 可离线核验 UP5K SG48 存档和四组负控。[重建说明](pnr/README.md)列出另行提供的工具、器件库和完整命令。主入口不运行布局布线。

共享系数表让裸核 LUT4 从 338 降至 286。加入相同的十引脚串行测试壳后，布局布线用到的逻辑单元分别为 593 和 534。两版在已建模路径上都通过 12 MHz 检查，均未通过 60 MHz 压力测试。**工具没有覆盖组合 DSP 乘法路径**，据此无法确认整核最高频率或板上安全时钟。

### 不用硬 DSP 的代价

[无 DSP 对照](pnr/soft/README.md)在同一器件、测试壳与种子下重建。共享 ROM 用 1,286 个逻辑单元，多 752 个。工具现在能追到乘法器的 38.567 ns 路径，其中布线占 23.140 ns。两版仍未通过 60 MHz。该结果仅适用于新实现，无法补证旧 DSP 时序。

![逻辑单元与路径代价](figures/timing.svg)
![实际布局文件中每块的占用量和关键路径端点](figures/placement.svg)

热图来自实际路由文件，橙线连接时序报告端点，同块步骤重合。按对照说明重建后执行 `python -ISB placement.py NEW_DIR/exact`，可对 1,286 个单元位置汇总和 55 条时序记录复核。

## 载板为何还要检查装配

[载板检查与原生复跑](carrier/README.md)覆盖填铜重开、网表、钻孔和故障注入。背面图按底视镜像，省略地铜。供电图只画供电关系。R91 缺装时 ERC 仍可能无报错，独立装配检查会拒绝该版本。没有功耗测量或制造包。

![KiCad 双面布局](figures/layout.svg)
![供电声明及错接与缺装对照](figures/power.svg)

## 来源与边界

输入均为合成样本，未做实机、处理器固件、实时性或物理测量验证。工具独立提供，本项目未授予开源许可。

AI 辅助编写硬件描述和软件、生成合成样本、设计与执行测试、实现和复跑新增功能，并参与复核与文档编写。项目作者已独立复检。此声明不代表第三方审查。

## 相关项目

[robust-psd-bench](https://github.com/speakershaha/robust-psd-bench) + [robust-psd-c](https://github.com/speakershaha/robust-psd-c) · [ofdm-receiver-lab](https://github.com/speakershaha/ofdm-receiver-lab) · [streaming-dsp-rtl](https://github.com/speakershaha/streaming-dsp-rtl) · [silverbox-system-identification](https://github.com/speakershaha/silverbox-system-identification) · [digital-trace-analysis](https://github.com/speakershaha/digital-trace-analysis)
