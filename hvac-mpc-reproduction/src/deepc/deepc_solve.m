function sol = deepc_solve(dpc, uini, wini, yini, price, wf, ymin, ymax, opts)
%DEEPC_SOLVE  求解 1-范数正则化的经济型 DeePC (线性规划形式)
%
%   sol = deepc_solve(dpc, uini, wini, yini, price, wf, ymin, ymax, opts)
%     uini : Tini x 1 最近输入 (kW)      wini : Tini x 2 最近扰动
%     yini : Tini x 1 最近室温测量       wf   : Nf x 2 扰动预报
%     price: Nf x 1 电价 (EUR/MWh)       ymin/ymax : Nf x 1 舒适区间
%     opts.umax_kW / opts.rho_v : 输入上限与舒适松弛惩罚
%
%   模型不显式出现 —— 未来轨迹由数据 Hankel 矩阵张成 (Willems 引理):
%
%   min_{g,sigma,v}  price'*(Uf g)*Ts*1e-3 + rho_v*sum(v)
%                    + lambda_g*||g||_1 + lambda_y*||sigma||_1
%   s.t.  Up g = uini,  Wp g = wini,  Wf g = wf     (轨迹一致性)
%         Yp g = yini + sigma                       (初值一致性, sigma 吸噪)
%         ymin - v <= Yf g <= ymax + v,  v >= 0     (舒适软约束)
%         0 <= Uf g <= umax                         (输入约束)
%
%   1-范数用标准辅助变量线性化 (|g| <= t, |sigma| <= s), 整个问题是 LP,
%   由 glpk / linprog 求解 —— 与 Halvgaard EMPC 的 LP 同级复杂度,
%   且无 Hessian 条件数问题。lambda_y = Inf 时 sigma 固定为 0。
%
%   参考: Coulson, Lygeros, Dorfler, "Data-Enabled Predictive Control:
%   In the Shallows of the DeePC", ECC 2019, 式(24) (1-范数正则化)。

Tini = dpc.Tini;  Nf = dpc.Nf;  M = dpc.M;
hard_ini = isinf(dpc.lambda_y);
ns = Tini * (~hard_ini);                       % sigma / s 维数

% 决策变量 z = [g (M); t (M); sigma (ns); s (ns); v (Nf)]
nz = 2*M + 2*ns + Nf;

c_u = price(:) * dpc.Ts_h * 1e-3;              % EUR / kW / 步
lam_y = dpc.lambda_y * ones(ns, 1);
c = [ dpc.Uf' * c_u ;                          % g
      dpc.lambda_g * ones(M, 1) ;              % t
      zeros(ns, 1) ;                           % sigma
      lam_y(1:ns) ;                            % s
      opts.rho_v * ones(Nf, 1) ];              % v

% ---- 稀疏块工具 ------------------------------------------------------------
ZM  = @(r, c2) sparse(r, c2);
I_M = speye(M);  I_s = speye(ns);  I_N = speye(Nf);

% ---- 等式约束 [g, t, sigma, s, v] ------------------------------------------
if ns > 0
    Aeq = [ dpc.Up, ZM(Tini,M),   ZM(Tini,ns),   ZM(Tini,ns),   ZM(Tini,Nf)   ;
            dpc.Wp, ZM(2*Tini,M), ZM(2*Tini,ns), ZM(2*Tini,ns), ZM(2*Tini,Nf) ;
            dpc.Wf, ZM(2*Nf,M),   ZM(2*Nf,ns),   ZM(2*Nf,ns),   ZM(2*Nf,Nf)   ;
            dpc.Yp, ZM(Tini,M),   -I_s,          ZM(Tini,ns),   ZM(Tini,Nf)   ];
else
    Aeq = [ dpc.Up, ZM(Tini,M),   ZM(Tini,Nf)   ;
            dpc.Wp, ZM(2*Tini,M), ZM(2*Tini,Nf) ;
            dpc.Wf, ZM(2*Nf,M),   ZM(2*Nf,Nf)   ;
            dpc.Yp, ZM(Tini,M),   ZM(Tini,Nf)   ];
end
beq = [uini(:); reshape(wini',[],1); reshape(wf',[],1); yini(:)];

% ---- 不等式约束 A z <= b ---------------------------------------------------
if ns > 0
    Aineq = [ ...
      I_M,  -I_M, ZM(M,ns),  ZM(M,ns), ZM(M,Nf) ;      %  g - t <= 0
     -I_M,  -I_M, ZM(M,ns),  ZM(M,ns), ZM(M,Nf) ;      % -g - t <= 0
      ZM(ns,M), ZM(ns,M),  I_s, -I_s,  ZM(ns,Nf) ;     %  sigma - s <= 0
      ZM(ns,M), ZM(ns,M), -I_s, -I_s,  ZM(ns,Nf) ;     % -sigma - s <= 0
      dpc.Yf,  ZM(Nf,M), ZM(Nf,ns), ZM(Nf,ns), -I_N ;  %  y - v <= ymax
     -dpc.Yf,  ZM(Nf,M), ZM(Nf,ns), ZM(Nf,ns), -I_N ;  % -y - v <= -ymin
      dpc.Uf,  ZM(Nf,M), ZM(Nf,ns), ZM(Nf,ns), ZM(Nf,Nf) ;   % u <= umax
     -dpc.Uf,  ZM(Nf,M), ZM(Nf,ns), ZM(Nf,ns), ZM(Nf,Nf) ];  % -u <= 0
else
    Aineq = [ ...
      I_M,  -I_M, ZM(M,Nf) ;
     -I_M,  -I_M, ZM(M,Nf) ;
      dpc.Yf,  ZM(Nf,M), -I_N ;
     -dpc.Yf,  ZM(Nf,M), -I_N ;
      dpc.Uf,  ZM(Nf,M), ZM(Nf,Nf) ;
     -dpc.Uf,  ZM(Nf,M), ZM(Nf,Nf) ];
end
bineq = [ zeros(2*M + 2*ns, 1) ;
          ymax(:) ; -ymin(:) ;
          opts.umax_kW * ones(Nf,1) ; zeros(Nf,1) ];

% ---- 变量界 ----------------------------------------------------------------
lb = -inf(nz, 1);
lb(M+1 : 2*M) = 0;                             % t >= 0
lb(2*M+ns+1 : 2*M+2*ns) = 0;                   % s >= 0
lb(2*M+2*ns+1 : end) = 0;                      % v >= 0
ub = inf(nz, 1);

t0 = tic;
[z, ~, ok] = solve_lp_mixed(c, Aeq, beq, Aineq, bineq, lb, ub);
sol.t_solve = toc(t0);

if ~ok
    error('deepc_solve: LP failed');
end

g = z(1:M);
sol.g = g;
sol.u = dpc.Uf * g * 1e3;                      % W
sol.y = dpc.Yf * g;                            % 预测室温
sol.v = z(2*M+2*ns+1 : end);
if ns > 0
    sol.sigma = z(2*M+1 : 2*M+ns);
else
    sol.sigma = zeros(Tini, 1);
end
end
