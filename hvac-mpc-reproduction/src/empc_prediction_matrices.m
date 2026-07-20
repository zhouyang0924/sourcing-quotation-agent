function pred = empc_prediction_matrices(mdl, Ts_h, N)
%EMPC_PREDICTION_MATRICES  预先计算 EMPC 的离散模型与输出预测矩阵
%
%   pred = empc_prediction_matrices(mdl, Ts_h, N)
%     Ts_h : 采样时间 (小时), 论文取 0.5
%     N    : 预测时域步数, 论文取 96 (48 小时)
%
%   输出预测:  y(1..N) = Phi*x0 + Gu*u(0..N-1) + Gd*d(0..N-1)
%   其中 u 的单位取 kW (LP 数值尺度更好), d = [Ta; phi_s]。

Ts = Ts_h * 3600;
[Ad, Bd, Ed] = c2d_zoh(mdl.A, mdl.B, mdl.E, Ts);

nx = mdl.nx; nd = mdl.nd;
C  = mdl.C;
Bd_kW = Bd * 1e3;                                % 输入以 kW 计

% 脉冲响应系数 h_u(i) = C*Ad^{i-1}*Bd_kW, h_d(i) = C*Ad^{i-1}*Ed
hu = zeros(N, 1);
hd = zeros(N, nd);
vu = Bd_kW; vd = Ed;
for i = 1:N
    hu(i)   = C * vu;
    hd(i,:) = C * vd;
    vu = Ad * vu;
    vd = Ad * vd;
end

% 自由响应矩阵 Phi(k,:) = C*Ad^k
Phi = zeros(N, nx);
P = C;
for k = 1:N
    P = P * Ad;
    Phi(k,:) = P;
end

% 卷积(下三角 Toeplitz)矩阵
Gu = zeros(N, N);
Gd = zeros(N, N*nd);
for k = 1:N
    for j = 1:k
        Gu(k, j) = hu(k-j+1);
        Gd(k, (j-1)*nd+1 : j*nd) = hd(k-j+1, :);
    end
end

pred.Ad = Ad;  pred.Bd = Bd;  pred.Ed = Ed;
pred.Phi = Phi;  pred.Gu = Gu;  pred.Gd = Gd;
pred.Ts_h = Ts_h;  pred.N = N;
pred.umin_kW  = mdl.umin  / 1e3;
pred.umax_kW  = mdl.umax  / 1e3;
pred.dumin_kW = mdl.dumin / 1e3;
pred.dumax_kW = mdl.dumax / 1e3;
end
