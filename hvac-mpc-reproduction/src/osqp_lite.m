function F = osqp_lite(P, A, settings)
%OSQP_LITE  轻量 ADMM 二次规划求解器 (OSQP 算法的纯 M 实现, 无工具箱依赖)
%
%   问题:  min 0.5*x'Px + q'x   s.t.  l <= A x <= u
%
%   两阶段接口 (适合滚动时域: P/A 固定, 每步只换 q/l/u):
%     F = osqp_lite(P, A)                 一次性均衡缩放 + KKT 预分解
%     [x,y,info] = F.solve(q, l, u)       在线求解 (可选温启动 x0,y0)
%
%   算法: Stellato et al., "OSQP: an operator splitting solver for
%   quadratic programs", Math. Prog. Comp. 12, 2020.
%   实现要点: Ruiz 均衡缩放, sigma 正则的 ADMM 分裂, 过松弛,
%   自适应 rho (残差失衡时重分解), 无 polish 步骤。

if nargin < 3, settings = struct(); end
s.sigma    = getdef(settings, 'sigma',    1e-6);
s.alpha    = getdef(settings, 'alpha',    1.6);
s.rho      = getdef(settings, 'rho',      0.1);
s.eps_abs  = getdef(settings, 'eps_abs',  1e-7);
s.eps_rel  = getdef(settings, 'eps_rel',  1e-7);
s.max_iter = getdef(settings, 'max_iter', 20000);
s.check_every = getdef(settings, 'check_every', 25);
s.scaling_iters = getdef(settings, 'scaling_iters', 10);

P = full(P);  A = full(A);
[m, n] = size(A);

% ---- Ruiz 均衡: 缩放 [P A'; A 0] 的行列范数至 ~1 --------------------------
D = ones(n, 1);  E = ones(m, 1);  c = 1;
Ps = P;  As = A;
for it = 1:s.scaling_iters
    dP = sqrt(max(abs(Ps), [], 1))';           % n x 1
    dA = sqrt(max(abs(As), [], 1))';           % n x 1 (A 的列)
    d  = 1 ./ max(max(dP, dA), 1e-8);
    e  = 1 ./ max(sqrt(max(abs(As), [], 2)), 1e-8);   % m x 1 (A 的行)
    Ps = (d * d') .* Ps;
    As = (e * ones(1,n)) .* As .* (ones(m,1) * d');
    D  = D .* d;   E = E .* e;
    % 代价缩放 (均衡 P 与线性项的量级)
    gamma = 1 / max(mean(max(abs(Ps), [], 1)), 1e-8);
    Ps = gamma * Ps;  c = c * gamma;
end

F.n = n;  F.m = m;  F.s = s;
F.D = D;  F.E = E;  F.c = c;
F.P = Ps; F.A = As;

F.rho_vec = s.rho * ones(m, 1);
F.K = chol(Ps + s.sigma*eye(n) + As' * diag(F.rho_vec) * As);

F.solve = @(q, l, u, varargin) osqp_lite_solve(F, q, l, u, varargin{:});
end

function [x, y, info] = osqp_lite_solve(F, q, l, u, x0, y0)
%OSQP_LITE_SOLVE  用预分解的 osqp_lite 结构求解一次 QP
s = F.s;  n = F.n;  m = F.m;

% 缩放到求解空间
qs = F.c * (F.D .* q(:));
ls = F.E .* l(:);
us = F.E .* u(:);

if nargin >= 5 && ~isempty(x0), x = x0(:) ./ F.D; else, x = zeros(n,1); end
if nargin >= 6 && ~isempty(y0), y = (F.E .* y0(:)) * F.c; else, y = zeros(m,1); end
z = min(max(F.A * x, ls), us);

K = F.K;  rho_vec = F.rho_vec;
A = F.A;  P = F.P;

iter_done = 0;  status = 1;
for it = 1:s.max_iter
    rhs = s.sigma*x - qs + A' * (rho_vec .* z - y);
    xt  = K \ (K' \ rhs);
    zt  = A * xt;
    x   = s.alpha*xt + (1-s.alpha)*x;
    z_prev = z;
    z_relax = s.alpha*zt + (1-s.alpha)*z_prev;
    z   = min(max(z_relax + y ./ rho_vec, ls), us);
    y   = y + rho_vec .* (z_relax - z);

    if mod(it, s.check_every) == 0 || it == s.max_iter
        Ax   = A * x;
        r_p  = norm(Ax - z, inf);
        Px   = P * x;
        Aty  = A' * y;
        r_d  = norm(Px + qs + Aty, inf);
        eps_p = s.eps_abs + s.eps_rel * max(norm(Ax,inf), norm(z,inf));
        eps_d = s.eps_abs + s.eps_rel * max([norm(Px,inf), norm(qs,inf), norm(Aty,inf)]);
        if r_p <= eps_p && r_d <= eps_d
            iter_done = it;  status = 0;
            break;
        end
        % 自适应 rho: 残差严重失衡时缩放并重分解
        ratio = sqrt((r_p/max(eps_p,1e-12)) / max(r_d/max(eps_d,1e-12), 1e-12));
        if ratio > 5 || ratio < 1/5
            rho_vec = min(max(rho_vec * ratio, 1e-6), 1e6);
            K = chol(P + s.sigma*eye(n) + A' * diag(rho_vec) * A);
        end
    end
end
if status ~= 0, iter_done = s.max_iter; end

% 反缩放
x = F.D .* x;
y = (F.E .* y) / F.c;

info.status = status;                          % 0 = 收敛
info.iter   = iter_done;
end

function v = getdef(s, name, def)
if isfield(s, name), v = s.(name); else, v = def; end
end
