%EXP2_EMPC_5DAYS  复现论文第 IV 节: 5 天闭环 EMPC 仿真 (Fig.4) 与节电率
%
%   情形 A: EMPC + 时变电价 (负荷转移)          -> 论文 Fig.4
%   情形 B: EMPC + 恒定电价 (基线, 无负荷转移)  -> 论文 "constant prices"
%   情形 C/D: 硬约束下的同样对比                -> 论文报告节省 25%
%   节电率按论文式(10)以真实时变电价结算。
%
%   电价默认使用真实 Nordpool DK1 日前现货价, 起始 2011-01-20
%   (与论文 Fig.4 完全相同的时段), 见 dataset/ 目录;
%   exp2_empc_5days(false) 则改用合成电价 (make_price)。

function exp2_empc_5days(use_real_price)
if nargin < 1, use_real_price = true; end
here = fileparts(mfilename('fullpath'));
addpath(fullfile(here, '..', 'src'));
resdir = fullfile(here, '..', 'results');
if ~exist(resdir, 'dir'), mkdir(resdir); end

mdl  = building_model();
Ts_h = 0.5;  days = 5;  N = 96;
K    = round(days * 24 / Ts_h);

t_all = (0:K+N-1)' * Ts_h;
d     = make_disturbances(t_all);
if use_real_price
    csvp  = fullfile(here, '..', 'dataset', 'elspot_dk1_2011-01-20_7days.csv');
    price = load_price_csv(csvp, t_all);
    fprintf('使用真实 Nordpool DK1 电价 (2011-01-20 起, 论文原时段)\n');
else
    price = make_price(t_all);
    fprintf('使用合成电价\n');
end
[ymin, ymax] = comfort_bounds(t_all);

base = struct('Ts_h',Ts_h, 'days',days, 'N',N, 'x0',[20;20;20], ...
              'price',price, 'd',d, 'ymin',ymin, 'ymax',ymax, ...
              'rho_v', 5);       % 等价于论文的 rho_v=1e4 (量纲换算见 empc_solve)

% ---- 情形 A: 时变电价 + 软约束 (论文 Fig.4) ------------------------------
cfgA = base;
outA = simulate_closed_loop(mdl, cfgA);

% ---- 情形 B: 恒定电价基线 ------------------------------------------------
cfgB = base;  cfgB.const_price = true;
outB = simulate_closed_loop(mdl, cfgB);

% ---- 情形 C/D: 硬约束 -----------------------------------------------------
% 硬约束要求初值即可行: 采用维持 Tr=21 degC 的热平衡初值
% (稳态下地暖水温约 41 degC), 否则清晨下限跳变时 LP 不可行。
x0_hard = steady_state_x(mdl, 21, 0);
cfgC = base;  cfgC.hard = true;  cfgC.x0 = x0_hard;
outC = simulate_closed_loop(mdl, cfgC);
cfgD = base;  cfgD.const_price = true;  cfgD.hard = true;  cfgD.x0 = x0_hard;
outD = simulate_closed_loop(mdl, cfgD);

% ---- 附加基线: 传统滞环恒温器 (不看电价, 无夜间回退) ----------------------
cfgT = base;
outT = thermostat_baseline(mdl, cfgT);

% ---- 节电率: 论文式(10), 均按真实时变电价结算 -----------------------------
% 直接对比 (与论文口径一致)
S_soft = (outB.cost_eur - outA.cost_eur) / outB.cost_eur;
S_hard = (outD.cost_eur - outC.cost_eur) / outD.cost_eur;
S_thermo = (outT.cost_eur - outA.cost_eur) / outT.cost_eur;

% 终态储热修正 (公平能量核算: 期末多储的热按均价折算成电费扣除)
pbar = mean(price(1:K));
cA = storage_correction(mdl, outA, base.x0, pbar);
cB = storage_correction(mdl, outB, base.x0, pbar);
cC = storage_correction(mdl, outC, x0_hard, pbar);
cD = storage_correction(mdl, outD, x0_hard, pbar);
S_soft_adj = (cB - cA) / cB;
S_hard_adj = (cD - cC) / cD;

fprintf('\n===== EMPC 5 天闭环结果 (电费均按真实时变电价结算) =====\n');
fprintf('A EMPC 时变电价+软约束 : 能耗 %6.2f kWh, 电费 %.4f EUR, 舒适违约 %.3f degC·h\n', ...
        outA.energy_kWh, outA.cost_eur, outA.viol_degCh);
fprintf('B EMPC 恒定电价 (基线) : 能耗 %6.2f kWh, 电费 %.4f EUR, 舒适违约 %.3f degC·h\n', ...
        outB.energy_kWh, outB.cost_eur, outB.viol_degCh);
fprintf('C EMPC 时变电价+硬约束 : 能耗 %6.2f kWh, 电费 %.4f EUR\n', outC.energy_kWh, outC.cost_eur);
fprintf('D EMPC 恒定电价+硬约束 : 能耗 %6.2f kWh, 电费 %.4f EUR\n', outD.energy_kWh, outD.cost_eur);
fprintf('T 传统恒温器 (不看电价): 能耗 %6.2f kWh, 电费 %.4f EUR\n', outT.energy_kWh, outT.cost_eur);
fprintf('节电率 软约束: 直接 %.1f %%, 储热修正后 %.1f %%  (论文: ~35 %%)\n', ...
        100*S_soft, 100*S_soft_adj);
fprintf('节电率 硬约束: 直接 %.1f %%, 储热修正后 %.1f %%  (论文: ~25 %%)\n', ...
        100*S_hard, 100*S_hard_adj);
fprintf('相对传统恒温器节省 : %.1f %%\n', 100*S_thermo);
fprintf('平均单步 LP 求解时间: %.1f ms (论文: ~8 ms)\n', 1e3*mean(outA.t_solve));

% ---- 保存数据 ------------------------------------------------------------
hdr = 't_h,Tr_A,u_W_A,Tr_B,u_W_B,price,Ta,phi_s,ymin,ymax';
M = [outA.t_h, outA.y, outA.U, outB.y, outB.U, outA.price, outA.d, outA.ymin, outA.ymax];
f = fopen(fullfile(resdir, 'exp2_empc_5days.csv'), 'w');
fprintf(f, '%s\n', hdr); fclose(f);
dlmwrite(fullfile(resdir, 'exp2_empc_5days.csv'), M, '-append');

f = fopen(fullfile(resdir, 'exp2_summary.txt'), 'w');
fprintf(f, 'EMPC reproduction of Halvgaard et al. ISGT 2012\n');
fprintf(f, 'A EMPC varying price + soft: energy %.2f kWh, cost %.4f EUR, viol %.3f degC.h\n', ...
        outA.energy_kWh, outA.cost_eur, outA.viol_degCh);
fprintf(f, 'B EMPC constant price:       energy %.2f kWh, cost %.4f EUR\n', ...
        outB.energy_kWh, outB.cost_eur);
fprintf(f, 'C EMPC varying price + hard: energy %.2f kWh, cost %.4f EUR\n', ...
        outC.energy_kWh, outC.cost_eur);
fprintf(f, 'D EMPC constant price+ hard: energy %.2f kWh, cost %.4f EUR\n', ...
        outD.energy_kWh, outD.cost_eur);
fprintf(f, 'T thermostat baseline:       energy %.2f kWh, cost %.4f EUR\n', ...
        outT.energy_kWh, outT.cost_eur);
fprintf(f, 'Savings soft = %.1f %% direct, %.1f %% storage-adjusted (paper ~35 %%)\n', ...
        100*S_soft, 100*S_soft_adj);
fprintf(f, 'Savings hard = %.1f %% direct, %.1f %% storage-adjusted (paper ~25 %%)\n', ...
        100*S_hard, 100*S_hard_adj);
fprintf(f, 'Savings vs thermostat = %.1f %%\n', 100*S_thermo);
fprintf(f, 'Mean LP solve time %.1f ms\n', 1e3*mean(outA.t_solve));
fclose(f);

% ---- 复现 Fig.4 三联图 ----------------------------------------------------
fig = figure('visible', 'off', 'position', [0 0 1000 800]);

subplot(3,1,1);
stairs(outA.t_h/24, outA.y, 'b-', 'linewidth', 1.4); hold on;
stairs(outA.t_h/24, outA.ymin, 'r--', 'linewidth', 1.0);
stairs(outA.t_h/24, outA.ymax, 'r--', 'linewidth', 1.0);
ylabel('Indoor temp. (degC)'); grid on; ylim([18 25]);
legend('T_r', 'Constraints', 'location', 'northeast');
title('EMPC closed loop, 5 days (reproduction of Fig. 4)');

subplot(3,1,2);
[ax, h1, h2] = plotyy(outA.t_h/24, outA.U/1e3, outA.t_h/24, outA.price, ...
                      @stairs, @stairs);
set(h1, 'linewidth', 1.4); set(h2, 'linewidth', 1.2);
ylabel(ax(1), 'Heat pump u (kW)'); ylabel(ax(2), 'Elspot price (EUR/MWh)');
set(ax(1), 'ylim', [0 1.05]); grid(ax(1), 'on');
legend([h1 h2], {'W_c', 'c_u'}, 'location', 'northeast');

subplot(3,1,3);
[ax2, h3, h4] = plotyy(outA.t_h/24, outA.d(:,1), outA.t_h/24, outA.d(:,2), ...
                       @stairs, @stairs);
set(h3, 'linewidth', 1.4); set(h4, 'linewidth', 1.2);
ylabel(ax2(1), 'Outdoor temp. (degC)'); ylabel(ax2(2), 'Solar rad. (W)');
xlabel('Time (days)'); grid(ax2(1), 'on');
legend([h3 h4], {'T_a', '\phi_s'}, 'location', 'northeast');

print(fig, fullfile(resdir, 'fig4_empc_closed_loop.png'), '-dpng', '-r140');
close(fig);

% ---- 附加: 基线 vs EMPC 对比图 -------------------------------------------
fig = figure('visible', 'off', 'position', [0 0 1000 550]);
subplot(2,1,1);
stairs(outA.t_h/24, outA.y, 'b-', 'linewidth', 1.4); hold on;
stairs(outB.t_h/24, outB.y, 'm-', 'linewidth', 1.2);
stairs(outA.t_h/24, outA.ymin, 'r--'); stairs(outA.t_h/24, outA.ymax, 'r--');
ylabel('T_r (degC)'); grid on;
legend('EMPC (varying price)', 'Baseline (constant price)', 'location', 'northeast');
title(sprintf('Load shifting: cost savings = %.1f %% (soft), %.1f %% (hard)', ...
      100*S_soft, 100*S_hard));
subplot(2,1,2);
stairs(outA.t_h/24, outA.U/1e3, 'b-', 'linewidth', 1.4); hold on;
stairs(outB.t_h/24, outB.U/1e3, 'm-', 'linewidth', 1.2);
stairs(outA.t_h/24, outA.price/max(outA.price), 'k:', 'linewidth', 1.0);
ylabel('u (kW) / norm. price'); xlabel('Time (days)'); grid on;
legend('EMPC', 'Baseline', 'price (scaled)', 'location', 'northeast');
print(fig, fullfile(resdir, 'fig_savings_comparison.png'), '-dpng', '-r140');
close(fig);

fprintf('已保存 results/fig4_empc_closed_loop.png 等\n');
end
