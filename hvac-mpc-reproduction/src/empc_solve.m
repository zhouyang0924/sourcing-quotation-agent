function sol = empc_solve(pred, x0, u_prev, price, d_seq, ymin, ymax, opts)
%EMPC_SOLVE  求解论文式(9)的经济 MPC 线性规划 (单步开环问题)
%
%   sol = empc_solve(pred, x0, u_prev, price, d_seq, ymin, ymax, opts)
%     pred   : empc_prediction_matrices 的输出 (含离散模型和预测矩阵)
%     x0     : 3x1 当前状态 [Tr;Tf;Tw] (degC)
%     u_prev : 上一步输入 (W), 用于速率约束 Delta u
%     price  : Nx1 电价预报 (EUR/MWh)
%     d_seq  : Nx2 扰动预报 [Ta, phi_s]
%     ymin/ymax : Nx1 舒适区间 (degC)
%     opts.hard  : true 时输出约束取硬约束 (无松弛变量)
%     opts.rho_v : 松弛惩罚 (EUR / (degC * 步))
%
%   量纲说明: 论文目标函数直接用电价数值 (EUR/MWh) 乘功率数值 (kW),
%   并取 rho_v = 1e4。本实现把电费项换算为真实 EUR
%   (乘以 Ts_h*1e-3 = 5e-4), 因此与论文等价的松弛惩罚为
%   rho_v = 1e4 * 5e-4 = 5 (EUR/(degC*步)) —— LP 最优解与论文一致。
%
%   决策变量 z = [u_0..u_{N-1} (kW) ; v_1..v_N (degC)]
%   min  sum_k c_{u,k} u_k + rho_v v_k
%   s.t. 动力学 / 输入上下限 / 速率约束 / 软(硬)舒适约束     (论文式 9b-9h)

N = numel(price);
if nargin < 8, opts = struct(); end
if ~isfield(opts, 'hard'),  opts.hard  = false; end
if ~isfield(opts, 'rho_v'), opts.rho_v = 5;    end   % 与论文 1e4 等价, 见上文

% ---- 输出预测: y = Phi*x0 + Gu*u + Gd*dvec (u 单位 kW) -------------------
dvec   = reshape(d_seq', [], 1);                 % [Ta1;phi1;Ta2;phi2;...]
y_free = pred.Phi * x0 + pred.Gd * dvec;         % u=0 时的自由响应

% ---- 目标函数 -----------------------------------------------------------
% 电费: price(EUR/MWh) * u(kW) * Ts(h) * 1e-3(MWh/kWh) -> EUR
c_u  = price(:) * pred.Ts_h * 1e-3;
c_lp = [c_u; opts.rho_v * ones(N, 1)];

% ---- 不等式约束 Aineq*z <= bineq ---------------------------------------
I  = speye(N);
Z  = sparse(N, N);
Gu = pred.Gu;

% 软约束:  ymin - v <= y  ->  -Gu*u - v <= y_free - ymin
%          y <= ymax + v  ->   Gu*u - v <= ymax - y_free
A_soft = [ -Gu, -I ;
            Gu, -I ];
b_soft = [ y_free - ymin(:) ;
           ymax(:) - y_free ];

% 速率约束: dumin <= u_k - u_{k-1} <= dumax  (u_{-1} = u_prev)
D = spdiags([-ones(N,1), ones(N,1)], [-1, 0], N, N);
e1 = sparse(1, 1, 1, N, 1);
up_kW = u_prev / 1e3;
A_rate = [  D, Z ;
           -D, Z ];
b_rate = [  pred.dumax_kW * ones(N,1) + e1 * up_kW ;
           -pred.dumin_kW * ones(N,1) - e1 * up_kW ];

Aineq = [A_soft; A_rate];
bineq = [b_soft; b_rate];

% ---- 上下界 -------------------------------------------------------------
lb = [pred.umin_kW * ones(N,1); zeros(N,1)];
ub = [pred.umax_kW * ones(N,1); inf(N,1)];
if opts.hard
    ub(N+1:end) = 0;                             % v = 0 即硬约束
end

t0 = tic;
[z, fval, ok] = solve_lp(c_lp, Aineq, bineq, lb, ub);
sol.t_solve = toc(t0);

if ~ok
    error('empc_solve: LP infeasible or solver failure');
end

sol.u    = z(1:N) * 1e3;                         % W
sol.v    = z(N+1:end);                           % degC
sol.y    = y_free + Gu * z(1:N);                 % 预测室温
sol.cost = fval;
end
