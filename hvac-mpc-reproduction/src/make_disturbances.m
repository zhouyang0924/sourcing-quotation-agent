function d = make_disturbances(t_hours, seed)
%MAKE_DISTURBANCES  生成室外温度与太阳辐射扰动序列 (论文第 IV 节)
%
%   d = make_disturbances(t_hours, seed)
%     t_hours : K x 1 仿真时刻 (小时, 从 0 开始)
%     d       : K x 2, d(:,1)=Ta (degC), d(:,2)=phi_s (W)
%
%   论文描述: "Both the outdoor temperature Ta and solar radiation phi_s are
%   modeled as diurnal cycles with added noise" (寒冷气候, Ta 约 -5..10 degC,
%   太阳辐射正午峰值约 150 W, 对应 Fig.4 下图), 噪声采用 AR(1) 平滑随机项。

if nargin < 2, seed = 20120116; end

t = t_hours(:);
K = numel(t);
h = mod(t, 24);                          % 一天内小时

% ---- 室外温度: 昼夜周期 + AR(1) 噪声 ------------------------------------
Ta_clean = 1.5 + 5.5 * sin(2*pi*(t - 9) / 24);   % 午后 15:00 最高
w  = prng(K, seed, 'normal');
ar = zeros(K, 1);
for k = 2:K
    ar(k) = 0.95 * ar(k-1) + 0.8 * w(k);
end
Ta = Ta_clean + 0.5 * ar;
Ta = min(max(Ta, -6), 11);

% ---- 太阳辐射: 6:00-18:00 半正弦, 峰值 ~150 W + 云层扰动 ----------------
phi_clean = 150 * max(0, sin(pi * (h - 6) / 12));
c  = prng(K, seed + 7, 'normal');
cl = zeros(K, 1);
for k = 2:K
    cl(k) = 0.9 * cl(k-1) + 0.1 * c(k);
end
phi = phi_clean .* max(0, 1 - 0.6 * abs(cl));
phi = max(phi, 0);

d = [Ta, phi];
end
