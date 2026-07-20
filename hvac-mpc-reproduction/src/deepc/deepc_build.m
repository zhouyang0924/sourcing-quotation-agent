function dpc = deepc_build(data, Tini, Nf, opts)
%DEEPC_BUILD  由离线数据构造 DeePC 的 Hankel 矩阵划分
%
%   dpc = deepc_build(data, Tini, Nf, opts)
%     Tini : 初始化窗口步数 (用于隐式估计当前状态, 需 >= 系统阶 3)
%     Nf   : 预测时域步数
%     opts.lambda_g : ||g||_1 正则权重 (抑制噪声引起的过拟合;
%                     无噪声数据取 ~0 即可)
%     opts.lambda_y : 初值一致性松弛 ||sigma||_1 权重
%                     (吸收 yini 测量噪声; 取 Inf 时为硬等式约束)
%
%   Hankel 分块 (Coulson et al. 2019, 记号一致):
%     [Up; Uf] = Hankel(u, Tini+Nf),  [Wp; Wf], [Yp; Yf] 同理
%
%   Willems 基本引理: 输入 (u,w) 对阶 L+n 持续激励时,
%   col([Up;Wp;Yp;Uf;Wf;Yf]) = 系统全部长度 L 的轨迹, 因此约束
%   H g = (轨迹) 精确刻画动力学, 无需辨识 A,B,C 矩阵。
%
%   注: 1-范数正则化 (而非 2-范数) 使在线问题保持为线性规划,
%   与 Halvgaard EMPC 的 LP 在同一求解器 (glpk/linprog) 下可比;
%   这也是 Coulson et al. ECC 2019 原文采用的正则化形式。

L = Tini + Nf;

Hu = hankel_matrix(data.u / 1e3, L);          % 输入以 kW 缩放
Hw = hankel_matrix(data.w, L);                % [Ta; phi] 每步 2 行
Hy = hankel_matrix(data.y, L);

dpc.Up = Hu(1:Tini, :);            dpc.Uf = Hu(Tini+1:end, :);
dpc.Wp = Hw(1:2*Tini, :);          dpc.Wf = Hw(2*Tini+1:end, :);
dpc.Yp = Hy(1:Tini, :);            dpc.Yf = Hy(Tini+1:end, :);

dpc.Tini = Tini;  dpc.Nf = Nf;
dpc.M    = size(Hu, 2);                        % g 的维数
dpc.Ts_h = data.Ts_h;

% 持续激励检查 (输入通道 Hankel 满行秩)
A_g = [dpc.Up; dpc.Wp; dpc.Wf];
r = rank(A_g);
assert(r == size(A_g,1), ...
    'deepc_build: [Up;Wp;Wf] 行秩亏 (%d/%d), 数据未持续激励, 请加长数据或增强激励', ...
    r, size(A_g,1));

dpc.lambda_g = getfield_def(opts, 'lambda_g', 1e-3);
dpc.lambda_y = getfield_def(opts, 'lambda_y', 1e3);
end

function v = getfield_def(s, name, def)
if isfield(s, name), v = s.(name); else, v = def; end
end
