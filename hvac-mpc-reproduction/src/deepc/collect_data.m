function data = collect_data(mdl, cfg)
%COLLECT_DATA  离线激励实验: 生成 DeePC 所需的持续激励输入输出数据
%
%   data = collect_data(mdl, cfg)
%   cfg 字段:
%     .Ts_h      采样时间 (h), 默认 0.5
%     .days      数据天数, 默认 6
%     .noise_std 室温测量噪声标准差 (degC), 默认 0
%     .seed      随机种子, 默认 42
%
%   输入采用多电平随机保持信号 (0..u_exc 均匀取值, 每 2 步切换一次,
%   u_exc 默认 250 W ~ 稳态供暖功率的 5 倍), 保证持续激励的同时
%   将室温维持在正常运行范围 (~18-45 degC) 内;
%   扰动为与闭环仿真同分布但不同种子的天气序列。
%   返回 data.u (W), data.w = [Ta, phi_s], data.y = 测得室温 (degC)。

Ts_h  = getfield_def(cfg, 'Ts_h', 0.5);
days  = getfield_def(cfg, 'days', 6);
nstd  = getfield_def(cfg, 'noise_std', 0);
seed  = getfield_def(cfg, 'seed', 42);
u_exc = getfield_def(cfg, 'u_exc', 250);       % 激励上限 (W)

T = round(days * 24 / Ts_h);
[Ad, Bd, Ed] = c2d_zoh(mdl.A, mdl.B, mdl.E, Ts_h * 3600);

t_h = (0:T-1)' * Ts_h;
w   = make_disturbances(t_h, seed + 1000);

% 多电平随机保持输入 (hold 2 步 = 1 小时)
hold_steps = 2;
nlev = ceil(T / hold_steps);
lev  = u_exc * prng(nlev, seed);
u    = zeros(T, 1);
for k = 1:T
    u(k) = lev(ceil(k / hold_steps));
end

% 仿真真实系统
x = [20; 20; 20];
y = zeros(T, 1);
for k = 1:T
    y(k) = mdl.C * x;
    x = Ad*x + Bd*u(k) + Ed*w(k,:)';
end

% 测量噪声
if nstd > 0
    y = y + nstd * prng(T, seed + 2000, 'normal');
end

data.u = u;  data.w = w;  data.y = y;
data.Ts_h = Ts_h;  data.T = T;
end

function v = getfield_def(s, name, def)
if isfield(s, name), v = s.(name); else, v = def; end
end
