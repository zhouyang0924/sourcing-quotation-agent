function [Ad, Bd, Ed] = c2d_zoh(A, B, E, Ts)
%C2D_ZOH  零阶保持精确离散化 (论文式(8)), 不依赖控制系统工具箱
%
%   [Ad,Bd,Ed] = c2d_zoh(A,B,E,Ts)  Ts 单位: 秒
%
%   利用增广矩阵指数:
%     expm([A, [B E]; 0, 0] * Ts) = [Ad, [Bd Ed]; 0, I]

n  = size(A, 1);
BE = [B, E];
m  = size(BE, 2);

M  = [A, BE; zeros(m, n + m)];
Md = expm(M * Ts);

Ad = Md(1:n, 1:n);
Bd = Md(1:n, n+1 : n+size(B,2));
Ed = Md(1:n, n+size(B,2)+1 : end);
end
