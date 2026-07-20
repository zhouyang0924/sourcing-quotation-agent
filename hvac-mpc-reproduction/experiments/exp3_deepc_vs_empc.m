%EXP3_DEEPC_VS_EMPC  新方向扩展: 数据驱动预测控制 (DeePC) vs 模型基 EMPC
%
%   把 Halvgaard 2012 的经济 MPC 场景升级为 "无模型" 控制:
%   DeePC 直接用一段离线输入输出数据 (Willems 基本引理) 张成系统轨迹空间,
%   跳过物理建模/系统辨识, 在线解一个 QP 完成同样的电价驱动负荷转移。
%
%   参考: Coulson, Lygeros, Dorfler, "Data-Enabled Predictive Control:
%         In the Shallows of the DeePC", ECC 2019;
%         Chinde, Lin, Ellis, "Data-Enabled Predictive Control for
%         Building HVAC Systems", ASME JDSMC 2022.
%
%   对比 (同一场景, 同一预测时域 36 h):
%     1) EMPC  (完美模型, LP)          —— 性能上界
%     2) DeePC (无噪声数据, LP)        —— 理论上应与 EMPC 一致 (线性系统)
%     3) DeePC (含测量噪声数据, LP)    —— 检验正则化的鲁棒性
%
%   时域说明: 地板时间常数 186 h, 预测时域过短会导致"时域外过冲"
%   (在便宜时段过量储热, 时域内看不到之后的过热)。论文用 48 h;
%   这里取 36 h 兼顾 DeePC 的 Hankel 规模 (L=Tini+Nf 决定列数)。

function exp3_deepc_vs_empc()
here = fileparts(mfilename('fullpath'));
addpath(fullfile(here, '..', 'src'));
addpath(fullfile(here, '..', 'src', 'deepc'));
resdir = fullfile(here, '..', 'results');
if ~exist(resdir, 'dir'), mkdir(resdir); end

mdl  = building_model();
Ts_h = 0.5;  days = 5;
Tini = 6;                                     % 3 h 初始化窗口 (> 系统阶 3)
Nf   = 72;                                    % 36 h 预测时域
K    = round(days * 24 / Ts_h);

% ---- 场景 (预留 Tini 预热段 + Nf 收尾) ------------------------------------
t_all = (0:Tini+K+Nf-1)' * Ts_h;
d     = make_disturbances(t_all);
price = load_price_csv(fullfile(here, '..', 'dataset', ...
                       'elspot_dk1_2011-01-20_7days.csv'), t_all);
[ymin, ymax] = comfort_bounds(t_all);

x0 = steady_state_x(mdl, 21, 1.5, 0);
scen = struct('Ts_h',Ts_h, 'days',days, 'x0',x0, 'price',price, ...
              'd',d, 'ymin',ymin, 'ymax',ymax, 'rho_v', 5);

% ---- 1) 模型基 EMPC (基准, 用同样的 36h 时域) ------------------------------
cfgE = scen;  cfgE.N = Nf;
cfgE.price = price(Tini+1:end);  cfgE.d = d(Tini+1:end,:);
cfgE.ymin  = ymin(Tini+1:end);   cfgE.ymax = ymax(Tini+1:end);
% EMPC 从与 DeePC 预热结束时相同的状态出发
x = x0; [Ad,Bd,Ed] = c2d_zoh(mdl.A, mdl.B, mdl.E, Ts_h*3600);
[~, u_ss] = steady_state_x(mdl, x0(1), mean(d(1:Tini,1)), 0);
for k = 1:Tini, x = Ad*x + Bd*u_ss + Ed*d(k,:)'; end
cfgE.x0 = x;
outE = simulate_closed_loop(mdl, cfgE);

% ---- 2) DeePC, 无噪声数据 --------------------------------------------------
% 持续激励条件: (u,w) 需持续激励阶 L+n, 即 T >= (nu+nw+1)(L+n)-1
%   = 4*(78+3)-1 = 323 步; 取 7 天数据 T=336 满足, Hankel 列数 M=259。
% 无噪声时不需 g 正则化 (lambda_g=0); 初值一致性用大权重软约束
% (lambda_y=1e3, sigma 仅吸收 1e-13 级浮点残差; 纯硬等式会触发
%  glpk 预求解的数值敏感性)。
dcfg = struct('Ts_h',Ts_h, 'days',7, 'noise_std',0, 'seed',42);
data0 = collect_data(mdl, dcfg);
dpc0  = deepc_build(data0, Tini, Nf, struct('lambda_g',0, 'lambda_y',1e3));
out0  = simulate_deepc(mdl, dpc0, scen);

% ---- 3) DeePC, 数据含测量噪声 0.05 degC ------------------------------------
% 1-范数正则化抑制 g 对噪声的过拟合, sigma 松弛吸收 yini 噪声。
% lambda_g 取 exp4 敏感性扫描得到的最优量级 0.03 (过小 -> 过拟合噪声,
% 舒适违约激增; 过大 -> 轨迹表达受限, 电费上升)。数据加长到 8 天。
dcfgN = dcfg;  dcfgN.noise_std = 0.05;  dcfgN.days = 8;
dataN = collect_data(mdl, dcfgN);
dpcN  = deepc_build(dataN, Tini, Nf, struct('lambda_g',0.03, 'lambda_y',30));
scenN = scen;  scenN.noise_std = 0.05;
outN  = simulate_deepc(mdl, dpcN, scenN);

% ---- 汇总 ------------------------------------------------------------------
fprintf('\n===== DeePC vs EMPC (5 天, 36h 时域, 真实 DK1 电价) =====\n');
row = @(name,o) fprintf('%-28s 能耗 %6.2f kWh, 电费 %.4f EUR, 违约 %.3f degC·h, 均步 %5.1f ms\n', ...
                        name, o.energy_kWh, o.cost_eur, o.viol_degCh, 1e3*mean(o.t_solve));
row('EMPC (完美模型)', outE);
row('DeePC (无噪声数据)', out0);
row('DeePC (噪声数据+正则化)', outN);
gap0 = (out0.cost_eur - outE.cost_eur) / outE.cost_eur;
gapN = (outN.cost_eur - outE.cost_eur) / outE.cost_eur;
fprintf('成本差: DeePC(无噪) vs EMPC = %+.2f %%, DeePC(噪声) vs EMPC = %+.2f %%\n', ...
        100*gap0, 100*gapN);

f = fopen(fullfile(resdir, 'exp3_summary.txt'), 'w');
fprintf(f, 'DeePC vs EMPC, 5 days closed loop, horizon 36 h, real DK1 prices\n');
fprintf(f, 'EMPC  (model-based):   %.2f kWh, %.4f EUR, viol %.3f degC.h\n', ...
        outE.energy_kWh, outE.cost_eur, outE.viol_degCh);
fprintf(f, 'DeePC (noiseless):     %.2f kWh, %.4f EUR, viol %.3f degC.h (gap %+.2f %%)\n', ...
        out0.energy_kWh, out0.cost_eur, out0.viol_degCh, 100*gap0);
fprintf(f, 'DeePC (noisy, reg.):   %.2f kWh, %.4f EUR, viol %.3f degC.h (gap %+.2f %%)\n', ...
        outN.energy_kWh, outN.cost_eur, outN.viol_degCh, 100*gapN);
fclose(f);

% ---- 保存轨迹 --------------------------------------------------------------
hdr = 't_h,Tr_empc,u_empc,Tr_deepc0,u_deepc0,Tr_deepcN,u_deepcN,price,ymin,ymax';
Mv = [outE.t_h, outE.y, outE.U, out0.y, out0.U, outN.y, outN.U, ...
      outE.price, outE.ymin, outE.ymax];
f = fopen(fullfile(resdir, 'exp3_deepc_vs_empc.csv'), 'w');
fprintf(f, '%s\n', hdr); fclose(f);
dlmwrite(fullfile(resdir, 'exp3_deepc_vs_empc.csv'), Mv, '-append');

% ---- 绘图 ------------------------------------------------------------------
fig = figure('visible', 'off', 'position', [0 0 1000 700]);
subplot(2,1,1);
stairs(outE.t_h/24, outE.y, 'b-', 'linewidth', 1.5); hold on;
stairs(out0.t_h/24, out0.y, 'g--', 'linewidth', 1.3);
stairs(outN.t_h/24, outN.y, 'm-.', 'linewidth', 1.1);
stairs(outE.t_h/24, outE.ymin, 'r:', 'linewidth', 1.0);
stairs(outE.t_h/24, outE.ymax, 'r:', 'linewidth', 1.0);
ylabel('T_r (degC)'); grid on; ylim([18.5 25]);
legend('EMPC (model)', 'DeePC (noiseless)', 'DeePC (noisy+reg)', ...
       'comfort bounds', 'location', 'southeast');
title('Data-enabled predictive control of the heat pump floor heating system');

subplot(2,1,2);
stairs(outE.t_h/24, outE.U/1e3, 'b-', 'linewidth', 1.5); hold on;
stairs(out0.t_h/24, out0.U/1e3, 'g--', 'linewidth', 1.3);
stairs(outN.t_h/24, outN.U/1e3, 'm-.', 'linewidth', 1.1);
stairs(outE.t_h/24, outE.price/max(outE.price), 'k:', 'linewidth', 1.0);
ylabel('u (kW) / norm. price'); xlabel('Time (days)'); grid on;
legend('EMPC', 'DeePC (noiseless)', 'DeePC (noisy)', 'price (scaled)', ...
       'location', 'northeast');
print(fig, fullfile(resdir, 'fig_deepc_vs_empc.png'), '-dpng', '-r140');
close(fig);

fprintf('已保存 results/fig_deepc_vs_empc.png\n');
end
