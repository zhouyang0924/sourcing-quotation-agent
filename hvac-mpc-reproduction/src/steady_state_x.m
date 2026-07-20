function [x_ss, u_ss] = steady_state_x(mdl, Tr_ss, Ta, phi_s)
%STEADY_STATE_X  求维持室温 Tr_ss 所需的热平衡状态与压缩机功率
%
%   [x_ss,u_ss] = steady_state_x(mdl, Tr_ss, Ta, phi_s)
%     Tr_ss : 目标室温 (degC)
%     Ta    : 室外温度 (degC), 默认 1.5 (仿真序列均值附近)
%     phi_s : 太阳辐射 (W), 默认 0
%
%   由稳态能量平衡 0 = A x + B u + E d 逐级解出地板温度 Tf、
%   水温 Tw 与压缩机功率 u_ss。硬约束仿真需用此初值保证 LP 可行。

if nargin < 3, Ta = 1.5; end
if nargin < 4, phi_s = 0; end

p = mdl.params;
UAra = p.UAra * 1e3 / 3600;   % W/degC
UAfr = p.UAfr * 1e3 / 3600;
UAwf = p.UAwf * 1e3 / 3600;

% 房间平衡: UAfr(Tf-Tr) = UAra(Tr-Ta) - (1-p)phi
Qra = UAra * (Tr_ss - Ta);
Tf  = Tr_ss + (Qra - (1 - p.p) * phi_s) / UAfr;

% 地板平衡: UAwf(Tw-Tf) = UAfr(Tf-Tr) - p*phi
Qfr = UAfr * (Tf - Tr_ss);
Tw  = Tf + (Qfr - p.p * phi_s) / UAwf;

% 水箱平衡: eta*u = UAwf(Tw-Tf)
u_ss = UAwf * (Tw - Tf) / p.eta;

x_ss = [Tr_ss; Tf; Tw];
end
