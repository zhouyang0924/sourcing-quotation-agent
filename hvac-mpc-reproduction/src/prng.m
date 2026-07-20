function r = prng(n, seed, kind)
%PRNG  跨 MATLAB/Octave 完全一致的确定性伪随机数 (Park-Miller LCG + Box-Muller)
%
%   r = prng(n, seed)            返回 n x 1 均匀分布 U(0,1)
%   r = prng(n, seed, 'normal')  返回 n x 1 标准正态分布 N(0,1)
%
%   说明: MATLAB 与 Octave 的 rand/randn 种子机制不同, 为保证两个环境
%   复现出逐位一致的结果, 这里手写一个最小 LCG (x <- 16807*x mod 2^31-1,
%   乘积上界约 3.6e13, 在 double 精度内精确)。

if nargin < 3, kind = 'uniform'; end

m = 2147483647;           % 2^31 - 1
a = 16807;

x = mod(double(seed), m);
if x <= 0, x = x + m - 1; end

if strcmp(kind, 'normal')
    % 交错输出 (cos,sin,cos,sin,...) 保证前缀与总长度无关:
    % prng(n1,seed)(1:k) == prng(n2,seed)(1:k) 对任意 n1,n2 >= k 成立
    nu = 2 * ceil(n / 2);
    u = zeros(nu, 1);
    for k = 1:nu
        x = mod(a * x, m);
        u(k) = x / m;
    end
    u  = max(u, 1e-12);
    u1 = u(1:2:end); u2 = u(2:2:end);
    R  = sqrt(-2*log(u1));
    z  = zeros(nu, 1);
    z(1:2:end) = R .* cos(2*pi*u2);
    z(2:2:end) = R .* sin(2*pi*u2);
    r  = z(1:n);
else
    r = zeros(n, 1);
    for k = 1:n
        x = mod(a * x, m);
        r(k) = x / m;
    end
end
end
