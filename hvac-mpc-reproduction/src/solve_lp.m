function [z, fval, ok] = solve_lp(c, Aineq, bineq, lb, ub)
%SOLVE_LP  线性规划兼容层: Octave 用 glpk, MATLAB 用 linprog
%
%   min c'z  s.t.  Aineq*z <= bineq,  lb <= z <= ub

is_octave = exist('OCTAVE_VERSION', 'builtin') ~= 0;

if is_octave
    m = size(Aineq, 1);
    ctype   = repmat('U', m, 1);            % 全部为 <= 约束
    vartype = repmat('C', numel(c), 1);
    param.msglev = 0;
    [z, fval, errnum] = glpk(c, Aineq, bineq, lb, ub, ctype, vartype, 1, param);
    ok = (errnum == 0);
else
    opts = optimoptions('linprog', 'Display', 'off');
    [z, fval, exitflag] = linprog(c, Aineq, bineq, [], [], lb, ub, opts);
    ok = (exitflag == 1);
end
end
