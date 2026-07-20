# 暖通空调经济模型预测控制 (EMPC) 论文复现 + 数据驱动预测控制 (DeePC) 新方向扩展

MATLAB / GNU Octave 实现,无需任何工具箱(优化使用 Octave 自带 `glpk`,MATLAB 下自动切换 `linprog`/`quadprog`)。

## 一、复现的论文

**主论文(复现对象)**

> R. Halvgaard, N. K. Poulsen, H. Madsen, J. B. Jørgensen,
> **"Economic Model Predictive Control for Building Climate Control in a Smart Grid"**,
> *IEEE PES Innovative Smart Grid Technologies (ISGT)*, 2012.
> DOI: [10.1109/ISGT.2012.6175631](https://doi.org/10.1109/ISGT.2012.6175631)
> ([作者公开 PDF](http://henrikmadsen.org/wp-content/uploads/2017/03/DTUMPC-2012-ISGT-Halvgaard.pdf))

这是建筑"电价驱动负荷转移"方向被引用最多的经典论文之一:地源热泵 + 水地暖住宅,
用经济型 MPC(线性规划)在日前电价下调度压缩机功率,利用地板大热容把用电移到低价时段,
论文报告相比恒定电价运行**节省电费 25–35%**。

**新方向扩展(在复现基础上叠加)**

> J. Coulson, J. Lygeros, F. Dörfler,
> **"Data-Enabled Predictive Control: In the Shallows of the DeePC"**,
> *European Control Conference (ECC)*, 2019. DOI: [10.23919/ECC.2019.8795639](https://doi.org/10.23919/ECC.2019.8795639)
>
> V. Chinde, Y. Lin, M. Ellis,
> **"Data-Enabled Predictive Control for Building HVAC Systems"**,
> *ASME J. Dynamic Systems, Measurement, and Control*, 144(8), 2022.
> DOI: [10.1115/1.4054314](https://doi.org/10.1115/1.4054314)

DeePC 是近几年预测控制领域最热的"新方向"之一:**完全跳过物理建模和系统辨识**,
直接用一段离线采集的输入输出数据(通过 Willems 基本引理构造 Hankel 矩阵)张成系统轨迹空间,
在线求解与 MPC 同样结构的优化问题。本仓库把 Halvgaard 场景升级为 DeePC 版本,
并与模型基 EMPC 定量对比(无噪声下应精确等价,含噪声下研究正则化的作用)。

## 二、目录结构

```
hvac-mpc-reproduction/
├── src/                        核心库 (MATLAB/Octave 兼容)
│   ├── building_model.m        三阶建筑热力学模型 (论文式(6)(7), Table II 参数)
│   ├── c2d_zoh.m               零阶保持精确离散化 (不依赖控制工具箱)
│   ├── empc_prediction_matrices.m  输出预测矩阵 (自由响应 + 卷积矩阵)
│   ├── empc_solve.m            经济 MPC 线性规划 (论文式(9))
│   ├── simulate_closed_loop.m  滚动时域闭环仿真
│   ├── thermostat_baseline.m   传统滞环恒温器基线
│   ├── steady_state_x.m        热平衡稳态初值计算
│   ├── storage_correction.m    终态储热修正 (公平能量核算)
│   ├── make_disturbances.m     室外温度/太阳辐射合成序列 (昼夜周期+AR(1)噪声)
│   ├── make_price.m            合成 Nordpool 风格电价 (备用)
│   ├── load_price_csv.m        读取真实电价 CSV
│   ├── comfort_bounds.m        时变舒适区间 (夜间回退)
│   ├── prng.m                  跨 MATLAB/Octave 一致的确定性随机数
│   ├── solve_lp.m / solve_lp_mixed.m / solve_qp.m   求解器兼容层
│   ├── osqp_lite.m             轻量 ADMM QP 求解器 (OSQP 算法, 备用)
│   └── deepc/
│       ├── hankel_matrix.m     块 Hankel 矩阵构造
│       ├── collect_data.m      离线持续激励实验 (多电平随机保持输入)
│       ├── deepc_build.m       Hankel 分块 + 持续激励检查
│       ├── deepc_solve.m       1-范数正则化经济型 DeePC (LP 形式)
│       └── simulate_deepc.m    DeePC 闭环仿真
├── experiments/
│   ├── exp1_step_response.m    复现论文 Fig.3 (阶跃响应, 验证模型)
│   ├── exp2_empc_5days.m       复现论文 Fig.4 + 节电率 (核心实验)
│   ├── exp3_deepc_vs_empc.m    新方向: DeePC vs EMPC 闭环对比
│   ├── exp4_regularization_sweep.m  DeePC 正则化敏感性分析
│   └── run_all.m               一键跑全部实验
├── dataset/
│   └── elspot_dk1_2011-01-20_7days.csv   真实 Nordpool DK1 日前电价
│                                          (2011-01-20 起 7 天, 论文原时段,
│                                           来源 api.energidataservice.dk)
└── results/                    运行生成的图表与数据 (已提交示例结果)
```

## 三、模型与算法(与论文的对应关系)

### 3.1 建筑热力学模型(论文第 II 节)

三个热容(房间空气 / 地板 / 地暖水)的能量平衡:

$$C_{p,r}\dot T_r = (UA)_{fr}(T_f-T_r) - (UA)_{ra}(T_r-T_a) + (1-p)\phi_s$$
$$C_{p,f}\dot T_f = (UA)_{wf}(T_w-T_f) - (UA)_{fr}(T_f-T_r) + p\,\phi_s$$
$$C_{p,w}\dot T_w = \eta W_c - (UA)_{wf}(T_w-T_f)$$

参数全部取自论文 Table II(`building_model.m`)。
模型时间常数 **1.0 / 24.0 / 188.6 h**,与论文报告的 **1 / 24 / 186 h** 一致
(`exp1_step_response.m` 同时复现了 Fig.3 的三条阶跃响应曲线)。

### 3.2 经济 MPC(论文第 III 节,式(9))

以 30 min 采样、48 h 预测时域(N=96)滚动求解线性规划:

$$\min_{u,v}\ \sum_k c_{u,k}u_k + \rho_v v_k \quad
\text{s.t.}\ \begin{cases} x_{k+1}=A_dx_k+B_du_k+E_dd_k \\ 0\le u_k\le 1\,\mathrm{kW},\ \Delta u_{\min}\le\Delta u_k\le\Delta u_{\max} \\ y_{k,\min}-v_k\le y_k\le y_{k,\max}+v_k,\ v_k\ge 0 \end{cases}$$

- 电价 `c_u`:**真实 Nordpool 西丹麦 DK1 日前现货电价,起始 2011-01-20(与论文 Fig.4 完全相同的时段)**,已存为 `dataset/*.csv`;
- 舒适区间时变:白天下限 21°C,夜间放宽到 19°C(论文 Fig.4 的红色虚线);
- 扰动(室外温度、太阳辐射):按论文描述"昼夜周期 + 噪声"合成,完美预报假设与论文一致;
- 松弛惩罚:论文取 ρᵥ=10⁴(电价数值直接乘功率数值的量纲);本实现把电费换算成真实 EUR,等价惩罚为 ρᵥ=5,LP 最优解不变(推导见 `empc_solve.m` 注释)。

### 3.3 DeePC(新方向,ECC 2019 式(24) 的经济型变体)

用 5 天持续激励数据构造 Hankel 矩阵 $[U_p;U_f]$, $[W_p;W_f]$, $[Y_p;Y_f]$,在线求解:

$$\min_{g,\sigma,v}\ c_u^\top (U_f g)\,T_s + \rho_v\|v\|_1 + \lambda_g\|g\|_1 + \lambda_y\|\sigma\|_1$$
$$\text{s.t.}\ U_p g = u_{ini},\ W_p g = w_{ini},\ W_f g = w_f,\ Y_p g = y_{ini}+\sigma,$$
$$\qquad y_{\min}-v \le Y_f g \le y_{\max}+v,\ 0\le U_f g\le u_{\max}$$

1-范数正则化使问题保持为 LP(与 EMPC 同级复杂度、同一求解器),也是 Coulson 原文采用的形式。

## 四、复现结果(GNU Octave 8.4 实测)

### exp1 — 模型验证(论文 Fig.3)

| 指标 | 论文 | 本复现 |
|---|---|---|
| 时间常数 (h) | 1, 24, 186 | 1.0, 24.0, 188.6 |
| 阶跃响应形态 | Fig.3 | `results/fig3_step_response.png`,一致 |

### exp2 — 5 天闭环 EMPC(论文 Fig.4 与节电率)

电费一律按真实时变电价结算,节电率按论文式(10) \(S=(c^\top u^*_{cst}-c^\top u^*)/c^\top u^*_{cst}\):

| 情形 | 能耗 | 电费 | 节电率 |
|---|---|---|---|
| A. EMPC + 时变电价(软约束) | 6.74 kWh | 0.276 EUR | — |
| B. EMPC + 恒定电价(基线) | 7.98 kWh | 0.366 EUR | **S_soft = 24.5%**(直接)/ 12.8%(储热修正) |
| C/D. 硬约束下同样对比 | 4.21 / 5.54 kWh | 0.174 / 0.293 EUR | **S_hard = 40.7%**(直接)/ 21.0%(储热修正) |
| T. 传统滞环恒温器 | 10.00 kWh | 0.507 EUR | 相对恒温器节省 **45.5%** |

结论:**负荷转移行为(压缩机集中在低价时段开机、Fig.4 的三联图形态)与论文一致;
节电率直接口径 24.5–40.7%,覆盖论文报告的 25–35% 区间**。
论文未说明期末储热差的处理方式,本实现额外给出储热修正后的保守口径(13–21%),
并解释了差异来源(5 天窗口内基线在期末留下更多储热)。
单步 LP 平均求解 ~2 ms,与论文的 ~8 ms(2010 年硬件)同量级。

### exp3 — DeePC vs EMPC(新方向)

同一场景(5 天闭环、36 h 时域、真实 DK1 电价):

| 控制器 | 能耗 | 电费 | 舒适违约 | 相对 EMPC 成本差 |
|---|---|---|---|---|
| EMPC(完美模型) | 4.44 kWh | 0.1780 EUR | 0.13 °C·h | — |
| DeePC(无噪声数据,7 天激励数据) | 4.44 kWh | 0.1769 EUR | 0.13 °C·h | **-0.6%** |
| DeePC(0.05°C 噪声 + 正则化) | 5.43 kWh | 0.3073 EUR | 0.89 °C·h | +72.6% |

- **无噪声下 DeePC 与 EMPC 闭环轨迹逐点重合**(图中绿虚线与蓝线完全重叠;
  ±0.6% 的微小差异来自二者对简并最优解的不同选择),
  数值验证了 Willems 引理:7 天激励数据完全等价于精确的物理模型;
- 含噪数据下 DeePC 电费上升,但舒适违约保持在 1 °C·h 以内
  (正则化使控制趋于保守、不敢贴着约束下限运行),
  "电费换鲁棒性"的权衡与文献(arXiv:2305.00807)报告的行为一致;
- 单步求解:EMPC ~1 ms,DeePC ~370 ms(Hankel LP 有 259 列 g 变量,
  这是 DeePC 的已知代价,文献中亦然)。

### exp4 — 正则化敏感性(U 形曲线)

λ_g 过小 → g 过拟合噪声,欠供热、舒适崩坏(违约暴涨,电费"假低");
λ_g 过大 → 轨迹空间被压缩,供热保守、电费上升。
`results/fig_lambda_sweep.png` 给出完整曲线,最优量级 λ_g ≈ 0.03。

## 五、运行方法

### Octave(免费,本仓库结果即由 Octave 生成)

```bash
sudo apt install octave gnuplot   # Ubuntu/Debian
cd hvac-mpc-reproduction/experiments
octave --no-gui --eval run_all            # 全部实验 (约 15-20 分钟)
octave --no-gui --eval exp1_step_response # 单个实验 (秒级)
octave --no-gui --eval exp2_empc_5days    # 核心复现 (约 10 秒)
```

### MATLAB(R2016b+,需 Optimization Toolbox)

```matlab
cd hvac-mpc-reproduction/experiments
run_all          % 或单独运行 exp1_step_response 等
```

求解器兼容层(`solve_lp*.m`, `solve_qp.m`)会自动检测环境:
Octave 用 `glpk`,MATLAB 用 `linprog`/`quadprog`。

### 使用其它时段的真实电价

```bash
curl "https://api.energidataservice.dk/dataset/Elspotprices?start=2024-01-01T00:00&end=2024-01-08T00:00&filter=%7B%22PriceArea%22:%5B%22DK1%22%5D%7D&sort=HourDK%20asc" 
# 整理成两列 CSV: hour_dk,spot_price_eur_mwh (格式见 dataset/ 示例)
```

`exp2_empc_5days(false)` 可切换到内置合成电价。

## 六、在此基础上可以做的修改方向(硕士课题/论文素材)

按"改动量从小到大":

1. **预报不确定性**(论文结论明确提出的 future work):
   给 `simulate_closed_loop` 的控制器输入加预报误差(温度 AR 误差、电价随机偏移),
   研究节电率对预报质量的敏感性;进一步做场景树随机 MPC。
2. **热泵 COP 非线性**:`building_model.m` 中 η=3 恒定;
   改为 η(T_a, T_w) 查表(如 Carnot 效率 × 0.4),EMPC 变为逐次线性化 LP 或小型 NLP。
3. **占用/内热扰动与需求响应事件**:在 `make_disturbances.m` 加入人员发热档,
   在 `comfort_bounds.m` 加入 DR 事件时段(强制降载),观察调度重排。
4. **多住宅聚合调度**:复制 N 户参数扰动的 `building_model`,
   上层加变压器容量耦合约束,做分布式 EMPC(可参考 `osqp_lite.m` 的 ADMM 骨架)。
5. **DeePC 深化**(直接对接当前热点):
   - 用 `exp4` 框架对比 1-范数 vs 2-范数正则化、投影正则化(γ-DDPC);
   - 在线更新 Hankel 数据(自适应 DeePC);
   - 实测数据(EnergyPlus 联合仿真或实验室数据)替换 `collect_data`。
6. **对接实际测控系统**:模型的 (A,B,E) 可由 `c2d_zoh` 直接离散,
   接 Modbus/BACnet 网关后 `empc_solve` 即可作为实时调度核心
   (单步 LP 2 ms,树莓派级硬件亦可运行)。

## 七、与论文的已知差异(诚实声明)

- 论文未公布扰动序列与舒适区间的精确数值,本复现按论文文字描述
  (昼夜周期+噪声、夜间温度下限放宽)合成,故 Fig.4 逐点数值不可能完全一致,
  但定性形态与节电率量级一致;
- 论文基线"恒定电价 EMPC"存在期末储热不对称问题(论文未说明处理方式),
  本实现同时报告直接口径与储热修正口径;
- 论文用 dantzig 型原始有效集求解器,本实现用 GLPK 单纯形(结果等价,LP 全局最优)。
