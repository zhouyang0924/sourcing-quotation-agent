%EXP4_REGULARIZATION_SWEEP  DeePC 正则化权重 lambda_g 敏感性分析
%
%   动机: DeePC 用于含噪数据时性能对 ||g||_1 正则权重高度敏感
%   (Coulson 2019; O'Dwyer 2023, arXiv:2305.00807 对建筑场景的分析)。
%   本实验在 2 天闭环、0.05 degC 测量噪声下扫描 lambda_g:
%     - 过小: g 过拟合噪声, 预测失真, 控制器欠供热, 舒适性崩坏
%     - 过大: 可行轨迹空间被过度收缩, 供热保守, 电费上升
%   输出 U 形性能曲线 (电费 + 舒适违约惩罚 vs lambda_g)。

function exp4_regularization_sweep()
here = fileparts(mfilename('fullpath'));
addpath(fullfile(here, '..', 'src'));
addpath(fullfile(here, '..', 'src', 'deepc'));
resdir = fullfile(here, '..', 'results');
if ~exist(resdir, 'dir'), mkdir(resdir); end

mdl  = building_model();
Ts_h = 0.5;  days = 2;
Tini = 6;  Nf = 48;
K    = round(days * 24 / Ts_h);
noise = 0.05;

t_all = (0:Tini+K+Nf-1)' * Ts_h;
d     = make_disturbances(t_all);
price = load_price_csv(fullfile(here, '..', 'dataset', ...
                       'elspot_dk1_2011-01-20_7days.csv'), t_all);
[ymin, ymax] = comfort_bounds(t_all);
x0 = steady_state_x(mdl, 21, 1.5, 0);

scen = struct('Ts_h',Ts_h, 'days',days, 'x0',x0, 'price',price, ...
              'd',d, 'ymin',ymin, 'ymax',ymax, 'rho_v',5, 'noise_std',noise);

% EMPC 参考 (完美模型, 同噪声场景下的性能上界)
cfgE = scen;  cfgE.N = Nf;
cfgE.price = price(Tini+1:end);  cfgE.d = d(Tini+1:end,:);
cfgE.ymin  = ymin(Tini+1:end);   cfgE.ymax = ymax(Tini+1:end);
x = x0;  [Ad,Bd,Ed] = c2d_zoh(mdl.A, mdl.B, mdl.E, Ts_h*3600);
[~, u_ss] = steady_state_x(mdl, x0(1), mean(d(1:Tini,1)), 0);
for k = 1:Tini, x = Ad*x + Bd*u_ss + Ed*d(k,:)'; end
cfgE.x0 = x;
outE = simulate_closed_loop(mdl, cfgE);

dataN = collect_data(mdl, struct('Ts_h',Ts_h, 'days',8, ...
                                 'noise_std',noise, 'seed',42));

lambdas = [0.001 0.003 0.01 0.03 0.1 0.3 1];
n = numel(lambdas);
cost = nan(n,1);  viol = nan(n,1);

fprintf('\n===== lambda_g 敏感性 (2 天闭环, 噪声 %.2f degC) =====\n', noise);
fprintf('EMPC 参考: 电费 %.4f EUR, 违约 %.2f degC·h\n', outE.cost_eur, outE.viol_degCh);
for i = 1:n
    dpcN = deepc_build(dataN, Tini, Nf, ...
                       struct('lambda_g',lambdas(i), 'lambda_y',30));
    try
        outN = simulate_deepc(mdl, dpcN, scen);
        cost(i) = outN.cost_eur;
        viol(i) = outN.viol_degCh;
        fprintf('lambda_g=%.3f: 电费 %.4f EUR, 违约 %6.2f degC·h\n', ...
                lambdas(i), cost(i), viol(i));
    catch
        fprintf('lambda_g=%.3f: 求解失败\n', lambdas(i));
    end
end

% ---- 保存 + 绘图 -----------------------------------------------------------
Mv = [lambdas(:), cost, viol];
f = fopen(fullfile(resdir, 'exp4_lambda_sweep.csv'), 'w');
fprintf(f, 'lambda_g,cost_eur,viol_degCh\n'); fclose(f);
dlmwrite(fullfile(resdir, 'exp4_lambda_sweep.csv'), Mv, '-append');

fig = figure('visible', 'off', 'position', [0 0 900 420]);
subplot(1,2,1);
loglog(lambdas, cost, 'bo-', 'linewidth', 1.5, 'markersize', 6); hold on;
loglog(lambdas([1 end]), outE.cost_eur*[1 1], 'k--');
grid on; xlabel('\lambda_g'); ylabel('Electricity cost (EUR)');
legend('DeePC (noisy)', 'EMPC ref', 'location', 'northwest');
title('Cost vs regularization');
subplot(1,2,2);
semilogx(lambdas, viol, 'rs-', 'linewidth', 1.5, 'markersize', 6); hold on;
semilogx(lambdas([1 end]), outE.viol_degCh*[1 1], 'k--');
grid on; xlabel('\lambda_g'); ylabel('Comfort violation (degC h)');
legend('DeePC (noisy)', 'EMPC ref', 'location', 'northeast');
title('Comfort vs regularization');
print(fig, fullfile(resdir, 'fig_lambda_sweep.png'), '-dpng', '-r140');
close(fig);

fprintf('已保存 results/fig_lambda_sweep.png\n');
end
