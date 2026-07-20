function [z, fval, ok] = solve_qp(H, q, Aeq, beq, lb, ub, Ain, ain_lb, ain_ub, z0)
%SOLVE_QP  二次规划兼容层: Octave 用内置 qp, MATLAB 用 quadprog
%
%   min 0.5*z'Hz + q'z
%   s.t. Aeq*z = beq,  lb <= z <= ub,  ain_lb <= Ain*z <= ain_ub
%   z0 为可选温启动初值 (加速有效集迭代)。

if nargin < 10, z0 = []; end
is_octave = exist('OCTAVE_VERSION', 'builtin') ~= 0;

if is_octave
    opt = struct('MaxIter', 5000);
    [z, fval, info] = qp(z0, H, q, Aeq, beq, lb, ub, ain_lb, Ain, ain_ub, opt);
    ok = (info.info == 0);
    if ~ok
        fprintf('solve_qp: qp info=%d iter=%d\n', info.info, info.solveiter);
    end
else
    A = [Ain; -Ain];
    b = [ain_ub; -ain_lb];
    keep = ~isinf(b);                       % 去掉无界的一侧
    opts = optimoptions('quadprog', 'Display', 'off');
    [z, fval, exitflag] = quadprog(H, q, A(keep,:), b(keep), ...
                                   Aeq, beq, lb, ub, z0, opts);
    ok = (exitflag == 1);
end
end
