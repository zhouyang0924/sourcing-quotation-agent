function out = simulate_closed_loop(mdl, cfg)
%SIMULATE_CLOSED_LOOP  EMPC 闭环仿真 (论文第 IV 节的滚动时域仿真)
%
%   out = simulate_closed_loop(mdl, cfg)
%   cfg 字段:
%     .Ts_h        采样时间 (h), 默认 0.5
%     .days        仿真天数, 默认 5
%     .N           预测时域步数, 默认 96
%     .x0          初始状态, 默认 [20;20;20]
%     .price       (K+N)x1 电价序列 (EUR/MWh)
%     .d           (K+N)x2 扰动序列 [Ta, phi_s]
%     .ymin,.ymax  (K+N)x1 舒适区间
%     .const_price true 时控制器用恒定电价(基线情形), 但结算仍用真实电价
%     .hard        true 时用硬舒适约束
%     .rho_v       松弛惩罚
%
%   每个采样时刻求解 LP 得开环最优序列, 实施第一个控制量 u*_0,
%   然后按真实模型推进一步 (完美模型 + 完美预报, 与论文一致)。
%
%   注: 恒定电价基线下 LP 费用只取决于总能耗, 时间分布近乎简并
%   (提前/推迟加热的热损差异很小), 求解器可能返回任意最优顶点。
%   论文描述的基线行为是 "the heat pump is turned on to just keep the
%   indoor temperature at its lower limit"。为唯一化到这一行为, 恒定
%   电价上叠加 1e-3 量级的时间递减 tie-break 斜率 (加热尽量推迟,
%   温度贴着下限), 对电费结算无影响 (结算始终用真实电价)。

Ts_h = getfield_def(cfg, 'Ts_h', 0.5);
days = getfield_def(cfg, 'days', 5);
N    = getfield_def(cfg, 'N', 96);
x0   = getfield_def(cfg, 'x0', [20; 20; 20]);
constp = getfield_def(cfg, 'const_price', false);
opts.hard  = getfield_def(cfg, 'hard', false);
opts.rho_v = getfield_def(cfg, 'rho_v', 1e4);

K = round(days * 24 / Ts_h);
assert(size(cfg.price,1) >= K+N && size(cfg.d,1) >= K+N, ...
       'price/d 序列长度须 >= K+N');

pred = empc_prediction_matrices(mdl, Ts_h, N);

% 控制器所见电价: 基线情形用全程平均电价 (论文 "constant electricity prices")
price_ctrl = cfg.price;
if constp
    pbar = mean(cfg.price(1:K));
    Kp = numel(cfg.price);
    price_ctrl = pbar * (1 - 1e-3 * (0:Kp-1)' / Kp);   % 简并 tie-break
end

x = x0;  u_prev = 0;
X = zeros(3, K+1); X(:,1) = x0;
U = zeros(K, 1); V = zeros(K, 1); Tsolve = zeros(K, 1);

for k = 1:K
    idx = k : k+N-1;
    sol = empc_solve(pred, x, u_prev, price_ctrl(idx), cfg.d(idx,:), ...
                     cfg.ymin(idx), cfg.ymax(idx), opts);
    u = sol.u(1);
    x = pred.Ad * x + pred.Bd * u + pred.Ed * cfg.d(k,:)';
    X(:,k+1) = x;
    U(k) = u;  V(k) = sol.v(1);  Tsolve(k) = sol.t_solve;
    u_prev = u;
end

y = X(1, 1:K)';                                  % 每步开始时的室温
energy_kWh = sum(U) * Ts_h / 1e3;
cost_true  = sum(cfg.price(1:K) .* U * Ts_h) * 1e-6;   % EUR (按真实电价结算)

viol = max(0, cfg.ymin(1:K) - y) + max(0, y - cfg.ymax(1:K));

out.t_h   = (0:K-1)' * Ts_h;
out.X = X;  out.U = U;  out.y = y;  out.V = V;
out.price = cfg.price(1:K);
out.d     = cfg.d(1:K,:);
out.ymin  = cfg.ymin(1:K);  out.ymax = cfg.ymax(1:K);
out.energy_kWh   = energy_kWh;
out.cost_eur     = cost_true;
out.viol_degCh   = sum(viol) * Ts_h;
out.t_solve      = Tsolve;
end

function v = getfield_def(s, name, def)
if isfield(s, name), v = s.(name); else, v = def; end
end
