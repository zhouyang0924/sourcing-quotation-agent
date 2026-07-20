%EXP1_STEP_RESPONSE  复现论文 Fig.3: 输入/扰动到室温 Tr 的阶跃响应
%
%   压缩机功率阶跃 100 W、室外温度阶跃 1 degC、太阳辐射阶跃 200 W,
%   仿真 14 天, 展示模型的慢热动态 (时间常数 1 / 24 / 186 h)。

function exp1_step_response()
here = fileparts(mfilename('fullpath'));
addpath(fullfile(here, '..', 'src'));
resdir = fullfile(here, '..', 'results');
if ~exist(resdir, 'dir'), mkdir(resdir); end

mdl = building_model();
fprintf('模型时间常数 (h): %.1f  %.1f  %.1f  (论文: 1, 24, 186)\n', mdl.tau_hours);

Ts_h = 0.5;
[Ad, Bd, Ed] = c2d_zoh(mdl.A, mdl.B, mdl.E, Ts_h * 3600);

Kd = round(14 * 24 / Ts_h);
t  = (0:Kd)' * Ts_h / 24;                        % 天

steps = { struct('u',100,'d',[0 0],  'name','Compressor input power 100 W'), ...
          struct('u',0,  'd',[1 0],  'name','Ambient temperature 1 degC'), ...
          struct('u',0,  'd',[0 200],'name','Sun radiation 200 W') };

Y = zeros(Kd+1, numel(steps));
for s = 1:numel(steps)
    x = zeros(3, 1);                             % 偏差坐标, 初值 0
    for k = 1:Kd
        x = Ad*x + Bd*steps{s}.u + Ed*steps{s}.d';
        Y(k+1, s) = mdl.C * x;
    end
end

% 保存数据
M = [t, Y];
csvwrite(fullfile(resdir, 'exp1_step_response.csv'), M);

% 绘图
fig = figure('visible', 'off');
plot(t, Y(:,1), 'b-', 'linewidth', 1.6); hold on;
plot(t, Y(:,2), 'g-', 'linewidth', 1.6);
plot(t, Y(:,3), 'r-', 'linewidth', 1.6);
grid on;
xlabel('Time (days)'); ylabel('\Delta T_r (degC)');
legend(cellfun(@(s) s.name, steps, 'uniformoutput', false), ...
       'location', 'southeast');
title('Step responses to indoor temperature T_r  (reproduction of Fig. 3)');
print(fig, fullfile(resdir, 'fig3_step_response.png'), '-dpng', '-r140');
close(fig);

fprintf('稳态增益: u->Tr = %.3f degC/100W, Ta->Tr = %.3f, phi->Tr = %.4f degC/200W\n', ...
        Y(end,1), Y(end,2), Y(end,3));
fprintf('已保存 results/fig3_step_response.png\n');
end
