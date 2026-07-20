function out = simulate_deepc(mdl, dpc, cfg)
%SIMULATE_DEEPC  DeePC 闭环仿真 (与 simulate_closed_loop 相同的场景接口)
%
%   out = simulate_deepc(mdl, dpc, cfg)
%     dpc : deepc_build 的输出
%     cfg : 与 simulate_closed_loop 相同 (price/d/ymin/ymax/days/Ts_h/x0),
%           另加 .noise_std 在线室温测量噪声 (degC, 默认 0)
%
%   初始化窗口 (uini/wini/yini) 用真实系统在恒温小功率下的前 Tini 步填充,
%   之后每步: 求解 DeePC QP -> 实施 u*_0 -> 真实模型推进 -> 滚动窗口。

Ts_h = cfg.Ts_h;
K    = round(cfg.days * 24 / Ts_h);
nstd = 0;
if isfield(cfg, 'noise_std'), nstd = cfg.noise_std; end

[Ad, Bd, Ed] = c2d_zoh(mdl.A, mdl.B, mdl.E, Ts_h * 3600);
Tini = dpc.Tini;  Nf = dpc.Nf;

assert(size(cfg.price,1) >= K+Nf && size(cfg.d,1) >= K+Nf);

if nstd > 0
    meas_noise = nstd * prng(K + Tini, 987654, 'normal');
else
    meas_noise = zeros(K + Tini, 1);
end

% ---- 预热段: 维持初值温度的稳态功率, 填充初始化窗口 ----------------------
x = cfg.x0;
[~, u_ss] = steady_state_x(mdl, x(1), mean(cfg.d(1:Tini,1)), 0);
u_ss = min(max(u_ss, mdl.umin), mdl.umax);

uini = zeros(Tini, 1); wini = zeros(Tini, 2); yini = zeros(Tini, 1);
for k = 1:Tini
    yini(k) = mdl.C * x + meas_noise(k);
    uini(k) = u_ss / 1e3;                      % kW
    wini(k, :) = cfg.d(k, :);
    x = Ad*x + Bd*u_ss + Ed*cfg.d(k,:)';
end

% ---- 闭环 -----------------------------------------------------------------
opts.umax_kW = mdl.umax / 1e3;
opts.rho_v   = cfg.rho_v;

X = zeros(3, K+1); X(:,1) = x;
U = zeros(K, 1);  Y = zeros(K, 1);  Tsolve = zeros(K, 1);

for k = 1:K
    idx = Tini + k;                            % 场景序列中的当前位置
    fidx = idx : idx + Nf - 1;
    sol = deepc_solve(dpc, uini, wini, yini, cfg.price(fidx), ...
                      cfg.d(fidx,:), cfg.ymin(fidx), cfg.ymax(fidx), opts);
    u = min(max(sol.u(1), mdl.umin), mdl.umax);

    y_meas = mdl.C * x + meas_noise(Tini + k);
    Y(k) = mdl.C * x;                          % 记录真实室温
    x = Ad*x + Bd*u + Ed*cfg.d(idx,:)';

    X(:,k+1) = x;  U(k) = u;  Tsolve(k) = sol.t_solve;

    uini = [uini(2:end); u/1e3];
    wini = [wini(2:end,:); cfg.d(idx,:)];
    yini = [yini(2:end); y_meas];
end

viol = max(0, cfg.ymin(Tini+1:Tini+K) - Y) + max(0, Y - cfg.ymax(Tini+1:Tini+K));

out.t_h  = (0:K-1)' * Ts_h;
out.X = X;  out.U = U;  out.y = Y;
out.price = cfg.price(Tini+1:Tini+K);
out.d     = cfg.d(Tini+1:Tini+K,:);
out.ymin  = cfg.ymin(Tini+1:Tini+K);  out.ymax = cfg.ymax(Tini+1:Tini+K);
out.energy_kWh = sum(U) * Ts_h / 1e3;
out.cost_eur   = sum(out.price .* U * Ts_h) * 1e-6;
out.viol_degCh = sum(viol) * Ts_h;
out.t_solve    = Tsolve;
end
