function H = hankel_matrix(w, L)
%HANKEL_MATRIX  由信号序列构造块 Hankel 矩阵 (DeePC 基础构件)
%
%   H = hankel_matrix(w, L)
%     w : T x q 信号 (每行一个时刻, q 个通道)
%     L : 窗口长度 (行块数)
%     H : (q*L) x (T-L+1), 第 j 列为 [w(j); w(j+1); ...; w(j+L-1)] 的堆叠
%
%   Willems 基本引理: 若 w 是 LTI 系统阶 n 的轨迹且输入持续激励阶
%   L+n, 则该系统所有长度 L 的轨迹都在 colspan(H) 中。
%   参考: J. Coulson, J. Lygeros, F. Dorfler, "Data-Enabled Predictive
%   Control: In the Shallows of the DeePC", ECC 2019.

[T, q] = size(w);
M = T - L + 1;
assert(M >= 1, 'hankel_matrix: signal too short (T=%d, L=%d)', T, L);

H = zeros(q * L, M);
for i = 1:L
    H((i-1)*q+1 : i*q, :) = w(i : i+M-1, :)';
end
end
