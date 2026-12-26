# ngspice电路仿真实例

[bemf-step.cir](models/bemf-step.cir) · [bjt-ce.cir](models/bjt-ce.cir) · [diode-clip.cir](models/diode-clip.cir) · [gate-rc.cir](models/gate-rc.cir) · [i2c-rise.cir](models/i2c-rise.cir) · [op-feedback.cir](models/op-feedback.cir) · [pdn-step.cir](models/pdn-step.cir) · [source-series.cir](models/source-series.cir)

## 跑自己的参数

八个 `.cir` 文件都能独立运行。在预览根目录打开 PowerShell，以下命令将网表复制到新建的临时目录并运行，在副本调整参数或元件值即可重试。若 Obsidian 隐藏了 `.cir` 附件，在文件管理器中打开 `models`。

```powershell
$simExe = Join-Path $env:USERPROFILE '.local/opt/ngspice/bin/ngspice_con.exe'
if (!(Test-Path -LiteralPath $simExe)) { $simExe = (Get-Command ngspice_con -ErrorAction Stop).Source }
$simWork = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
Copy-Item -Path 'models/*.cir' -Destination $simWork.FullName
Set-Location -LiteralPath $simWork.FullName
& $simExe -n -b -o i2c.log i2c-rise.cir
& $simExe -n -b -o pdn.log pdn-step.cir
& $simExe -n -b -o series.log source-series.cir
Select-String -Path i2c.log,pdn.log,series.log -Pattern 'tr3070|vbefore|vmin|vlate|vpeak|vfirst|vsecond|t70|error|failed|warning'
```

修改参数后只重跑对应的 `& $simExe` 命令并查看新日志。若出现 `Error opening code model`，将 `$simExe` 指向完整安装目录下的 `bin/ngspice_con.exe`，确认同一安装目录有 `lib/ngspice`。其他平台可在网表目录用 `ngspice -n -b -o i2c.log i2c-rise.cir`。

`m` 表示毫，兆写 `Meg`。先确认日志里的电路标题、测量名、单位和时间窗，若找不到阈值交点，检查激励幅度、起始条件和仿真时长。下面的图是参数对照，单次运行输出对应一组读数。

## 从钳位到积分器

在上一节创建的临时目录继续运行。下面是 2026-12-25 本机 ngspice 批处理的测量值。重新跑时，先读网表的激励与测量时刻，再看每行等号右侧的 SI 单位值。

~~~powershell
foreach ($experiment in 'diode-clip','bjt-ce','gate-rc','bemf-step','op-feedback') {
    & $simExe -n -b -o "$experiment.log" "$experiment.cir"
    Select-String -Path "$experiment.log" -Pattern '^\w+\s+=|error|failed|warning'
}
~~~

| 文件与读图入口 | 改变什么，观察哪里 | 运行结果和手算对照 |
| --- | --- | --- |
| diode-clip.cir · [钳位](模电-01-半导体与二极管.md) | 0～5 V 斜坡经 1 kΩ 到 pin，二极管接固定 3.3 V | 输入 2 V 时跟随，5 V 时脚上 3.898 V，注入 1.102 mA。理想电源吸走电流，换浮动轨才有抬升 |
| bjt-ce.cir · [共射](模电-02-BJT的放大与饱和.md) | 基流从 10 到 15 µA 再回落，第二次冲到 30 µA，量 c、b | 3 V → 2 V → 3 V，第二次 c 仅 0.1568 V，b 为 0.6781 V，BC 正偏。BF=100、BR=1 的结模型自行求解饱和压降，手算 0.2 V 为近似 |
| gate-rc.cir · [栅极](模电-03-MOSFET驱动与损耗.md) | 5 V 阶跃经 10 或 30 Ω 给 2 nF 充电，量 10% 到 90% | 43.94 和 131.83 ns，吻合 $RC\ln9$。固定电容没有栅漏耦合，观察米勒平台需换完整开关模型 |
| bemf-step.cir · [过零](项目-无感电调的启动抖动.md) | 输入跳到 11 V，10 kΩ / 1 kΩ 分压，100 nF 与 1 nF 各量半幅 | 63.0134 和 0.630132 µs，对应 $R_{th}C\ln2$。真实电机过零还包含斜坡与换相残余 |
| op-feedback.cir · [反馈](模电-05-运放与反馈.md)、[积分](模电-07-反相求和与积分器.md) | 两个独立受控源增益均为十万，同相支路输入 0.4 V，积分支路在 1 ms 跳至 1 V | 前者 1.99990 V、差约 20 µV。后者在 2、3 ms 分别为 −0.999985、−1.99996 V。受控源无电源轨限制，可复现斜率，饱和另按实际摆幅判断 |

## I²C 上拉能否保留 10 kΩ

原理图记录里，DPS310 的 SDA、SCL 各有 10 kΩ 上拉。另一条接 H2 的总线要单独确认模块带的上拉。每根线分别计算，只有接到同一电压、同一根线的上拉才并联。

**快速模式下，10 kΩ 对应约 35.4 pF 的上升时间预算。** 对 3.3 V 被动上拉，从 0.99 V 到 2.31 V 计时。令 `RP` 为等效上拉、`CB` 为该线的引脚、走线、连接器、线缆和测量探头总电容。电容从零开始充电，文件仅模拟释放后的上升沿。[i2c-rise.cir](models/i2c-rise.cir)

- 上升时间取 `t(70%) − t(30%) = ln(7/3) × RP × CB ≈ 0.8473 × RP × CB`。标准模式和快速模式上限分别为 1000 ns、300 ns。由此算得 10 kΩ 的两种上限约 118 pF、35.4 pF。
- 下限按 `RP ≥ (VDD,max − VOL,max) / IOL` 复核每个可能拉低总线的器件，取约束最严者。举例取 3.3 V、0.4 V、3 mA 得 967 Ω。实际选值还要计入电阻与供电公差、漏电和功耗。[TI SLVA689A，2026-10，p.3 式 1、5、6 及表 2-1](https://www.ti.com/lit/an/slva689a/slva689a.pdf#page=3)

| RP | CB | tr3070 | 与快速模式 300 ns 比较 |
| --- | --- | ---: | --- |
| 10 kΩ | 30 pF | 254.2 ns | 余 45.8 ns |
| 10 kΩ | 40 pF | 338.9 ns | 超 38.9 ns |
| 10 kΩ | 100 pF | 847.3 ns | 超 547.3 ns |
| 4.7 kΩ | 100 pF | 398.2 ns | 超 98.2 ns |
| 3.3 kΩ | 100 pF | 279.6 ns | 余 20.4 ns |
| 2.2 kΩ | 100 pF | 186.4 ns | 余 113.6 ns |
| 2.2 kΩ | 200 pF | 372.8 ns | 超 72.8 ns |

![i2c-rise](images/i2c-rise.png)

**板上怎么选。** 先在最远接收脚测 30% 到 70% 时间和低电平。已知上拉时可用 `CB ≈ tr/(0.8473 × RP)` 估计带探头的总电容。例如测得 500 ns、10 kΩ，可倒推出约 59 pF，快速模式要求等效上拉至多约 6 kΩ。换候选值后重测低电平和边沿。主动上拉、总线缓冲器或电平转换器会改变充电过程，分段看波形。项目实际电容和速率仍待测。

## 负载一开电压就掉

**先看掉下去以后能不能恢复。** 理想 3.3 V 电源经过往返总电阻 `RPATH`、总电感 `LPATH` 到负载，负载端有 `CEFF` 和串联 20 mΩ ESR。2 µs 时负载在 100 ns 内从 0.1 A 上升到 0.6 A。记录 1 µs 电压、2–10 µs 最低值和 19 µs 电压。[pdn-step.cir](models/pdn-step.cir)

| RPATH | LPATH | CEFF | 阶跃前 V | 窗内最低 V | 19 µs 时 V |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 80 mΩ | 20 nH | 4.7 µF | 3.292 | 3.2500 | 3.2520 |
| 20 mΩ | 20 nH | 4.7 µF | 3.298 | 3.2684 | 3.2880 |
| 80 mΩ | 20 nH | 22 µF | 3.292 | 3.2526 | 3.2520 |
| 20 mΩ | 20 nH | 22 µF | 3.298 | 3.2840 | 3.2880 |
| 80 mΩ | 80 nH | 4.7 µF | 3.292 | 3.2224 | 3.2520 |
| 80 mΩ | 5 nH | 4.7 µF | 3.292 | 3.2520 | 3.2520 |

![pdn-step](images/pdn-step.png)

- **持续偏低**。0.6 A 流过 80 mΩ 损失 48 mV。改到 20 mΩ，负载端恢复 36 mV。只增大电容会拖慢下跌，第三行 10 µs 后仍在下降。对照电源出口和负载脚的稳态差值，沿正负两路找连接器、过孔和铜颈。[按路径算电阻](PCB-05-平面、过孔与去耦.md)
- **仅边沿有深谷**。比较第一、五行，两者后期电压相同。看局部电容到电源脚及返回脚的路径、有效电容和电流边沿。同步测源端和负载端，若源端也下跌，再核对稳压器动态响应。本模型省略控制环、电容 ESL 和分布网络。[动态预算](PI-04-PDN预算与反谐振.md)

## 点对点时钟要串多大电阻

假定驱动电阻 20 Ω，3.3 V 阶跃在 1 ns 开始，上升时间 200 ps。无损线 50 Ω，单程延时 1 ns，接收端 3 pF 并联 1 MΩ。改变源端 `RS`，在接收端读峰值和两次反射间的电平。[source-series.cir](models/source-series.cir)

| RS | 峰值 V | 3.5 ns 时 V | 5.5 ns 时 V | 首次到 2.31 V 的时刻 |
| ---: | ---: | ---: | ---: | ---: |
| 0.01 Ω（近似直连） | 4.977 | 4.713 | 2.698 | 2.212 ns |
| 22 Ω | 3.628 | 3.586 | 3.275 | 2.266 ns |
| 30 Ω | 3.300 | 3.300 | 3.300 | 2.292 ns |
| 47 Ω | 3.300 | 2.820 | 3.229 | 2.367 ns |

![source-series](images/source-series.png)

本例先试 **30 Ω**，由 `50 − 20 = 30 Ω` 估算。47 Ω 的峰值相近，第一次平台却只有 2.82 V，选值还要对照采样时刻的门限余量。把串阻靠近实际驱动脚，量接收端的过冲、回摆、门限重复穿越和建立时间。实际驱动强度、钳位、封装及支路会改变波形。模型省略钳位，4.977 V 是理想模型结果。开漏 I²C 用上面的上拉实验。[按驱动方向选端接](SI-03-源端串联与负载端接.md)

## 把谷底和新稳态分开量

回到负载阶跃的第一组。负载从 0.1 A 变到 0.6 A，往返电阻为 80 mΩ，电感 20 nH，有效电容 4.7 µF，ESR 20 mΩ。还没打开仿真前就能预测两个水平线：轻载电压是 3.3 − 0.1 × 0.08 = 3.292 V，重载是 3.3 − 0.6 × 0.08 = 3.252 V。两者相差 40 mV。这是电流长期变大后留在铜线上的压降。

2026-12-23 对库内 pdn-step.cir 副本做了两次瞬态计算。只把结束时间延到 34 µs，增加 31 µs 的读数，并把第二次的输出步长和最大步长一起减半。电流从 2 µs 开始上升，原来的最低值搜索区间仍为 2～10 µs。

| 最大步长 | 1 µs | 谷底及发生时刻 | 19 µs | 31 µs |
| --- | ---: | --- | ---: | ---: |
| 1 ns | 3.292 V | 3.250 V，2.97850 µs | 3.252 V | 3.252 V |
| 0.5 ns | 3.292 V | 3.250 V，2.97825 µs | 3.252 V | 3.252 V |

**同一个谷底有三种读法。** 从 3.3 V 标称值看低了 50 mV；从变载前看跌了 42 mV；从新稳态看只额外下探约 2 mV。如果产品要求负载脚不低于 3.26 V，即使完全压平这 2 mV 的下探，3.252 V 也不达标。应先算稳态路径允许的最大电阻 (3.30 − 3.26) / 0.60 ≈ 66.7 mΩ，给瞬态和电源容差留量后还要更小。

要复现第二行，在副本中把瞬态指令改成下列第一行，第二行放在 .end 前，保留原测量指令：

~~~spice
.tran 0.5n 34u 0 0.5n
.meas tran vhold FIND v(rail) AT=31u
~~~

步长改变后读数相近，支持这组数值在这个模型下稳定。实板若稳压器输出本身也跌落，或负载脉宽不同，就应改变激励和源模型；不能把这里的 2 mV 当成实板允许值。

## 资料与依据

ngspice 47 批处理教学网表与测量记录，参见 ngspice 47 手册 §4.1.1、6.1、11.3.10、11.4、12.4.1。

[返回目录](README.md)
