function [z, fval, ok] = solve_lp_mixed(c, Aeq, beq, Aineq, bineq, lb, ub)
%SOLVE_LP_MIXED  含等式+不等式的线性规划兼容层 (Octave glpk / MATLAB linprog)
%
%   min c'z  s.t.  Aeq*z = beq,  Aineq*z <= bineq,  lb <= z <= ub

is_octave = exist('OCTAVE_VERSION', 'builtin') ~= 0;

if is_octave
    A = [Aeq; Aineq];
    b = [beq; bineq];
    ctype = [repmat('S', size(Aeq,1), 1); repmat('U', size(Aineq,1), 1)];
    vartype = repmat('C', numel(c), 1);
    param.msglev = 0;
    [z, fval, errnum] = glpk(c, A, b, lb, ub, ctype, vartype, 1, param);
    ok = (errnum == 0);
    if ~ok
        fprintf('solve_lp_mixed: glpk errnum=%d\n', errnum);
    end
else
    opts = optimoptions('linprog', 'Display', 'off');
    [z, fval, exitflag] = linprog(c, Aineq, bineq, Aeq, beq, lb, ub, opts);
    ok = (exitflag == 1);
end
end
