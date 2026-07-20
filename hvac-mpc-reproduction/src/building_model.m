function mdl = building_model()
%BUILDING_MODEL  Halvgaard et al. (ISGT 2012) 三阶建筑热力学模型 (论文式(6)/(7), 参数取自 Table II)
%
%   状态  x = [Tr; Tf; Tw]   房间空气温度 / 地板温度 / 地暖水温 (degC)
%   输入  u = Wc             热泵压缩机电功率 (W)
%   扰动  d = [Ta; phi_s]    室外温度 (degC) / 太阳辐射 (W)
%   输出  y = Tr             室内温度 (degC)
%
%   连续时间状态空间:  x_dot = A x + B u + E d,   y = C x
%   内部统一采用 SI 单位 (J, W, s, degC)。
%
%   参考: R. Halvgaard, N. K. Poulsen, H. Madsen, J. B. Jorgensen,
%   "Economic Model Predictive Control for Building Climate Control in a
%   Smart Grid", IEEE PES ISGT 2012, doi:10.1109/ISGT.2012.6175631

% ---- 论文 Table II 原始参数 --------------------------------------------
p.Cpr   = 810;    % kJ/degC        房间空气热容
p.Cpf   = 3315;   % kJ/degC        地板热容
p.Cpw   = 836;    % kJ/degC        地暖管道水热容 (= mw*cw = 200*4.181)
p.UAra  = 28;     % kJ/(degC h)    房间空气 <-> 室外 传热系数
p.UAfr  = 624;    % kJ/(degC h)    地板 <-> 房间空气 传热系数
p.UAwf  = 28;     % kJ/(degC h)    水 <-> 地板 传热系数
p.cw    = 4.181;  % kJ/(degC kg)   水比热容
p.mw    = 200;    % kg             地暖系统水质量
p.p     = 0.1;    % -              入射太阳辐射直接落在地板上的比例
p.eta   = 3;      % -              热泵性能系数 COP
p.rho_v = 10^4;   % -              软约束松弛惩罚 (论文取值, 见 empc_solve 的缩放说明)

% ---- 换算到 SI (J, W, s) ------------------------------------------------
Cpr  = p.Cpr * 1e3;            % J/degC
Cpf  = p.Cpf * 1e3;            % J/degC
Cpw  = p.Cpw * 1e3;            % J/degC
UAra = p.UAra * 1e3 / 3600;    % W/degC
UAfr = p.UAfr * 1e3 / 3600;    % W/degC
UAwf = p.UAwf * 1e3 / 3600;    % W/degC

% ---- 状态空间矩阵 (论文第 II-C 节) --------------------------------------
A = [ -(UAfr+UAra)/Cpr ,   UAfr/Cpr        ,  0        ;
       UAfr/Cpf        , -(UAwf+UAfr)/Cpf ,  UAwf/Cpf ;
       0               ,   UAwf/Cpw       , -UAwf/Cpw ];

B = [ 0; 0; p.eta/Cpw ];                 % 输入: 压缩机电功率 Wc (W)

E = [ UAra/Cpr , (1-p.p)/Cpr ;           % 扰动: [Ta (degC), phi_s (W)]
      0        ,  p.p /Cpf   ;
      0        ,  0          ];

C = [1 0 0];

mdl.A = A;  mdl.B = B;  mdl.E = E;  mdl.C = C;
mdl.params = p;
mdl.nx = 3; mdl.nu = 1; mdl.nd = 2; mdl.ny = 1;

% ---- 输入约束 (论文式(9d)/(9e); Fig.4 中压缩机功率量程约 0-1 kW) ---------
mdl.umin = 0;      % W
mdl.umax = 1000;   % W
mdl.dumin = -1000; % W / 步 (默认不起约束作用, 论文称其用于增强数值鲁棒性)
mdl.dumax =  1000; % W / 步

% ---- 模型时间常数 (论文报告约 1 / 24 / 186 小时) -------------------------
tau_s = -1 ./ real(eig(A));
mdl.tau_hours = sort(tau_s) / 3600;
end
