function out = thermostat_baseline(mdl, cfg)
%THERMOSTAT_BASELINE  传统热泵滞环恒温器基线 (论文 "traditional operation")
%
%   out = thermostat_baseline(mdl, cfg)   cfg 字段同 simulate_closed_loop
%
%   传统住宅热泵不看电价、不做夜间回退: 全天定值 setpoint = 白天舒适下限,
%   室温低于 setpoint 开机 (额定功率), 高于 setpoint + 死区关机。
%   这是节能文献中标准的 "price-unaware" 基线, 其电费按真实时变电价结算,
%   与 EMPC 的差即为负荷转移 + 夜间温度回退带来的经济收益。

Ts_h = cfg.Ts_h;
K    = round(cfg.days * 24 / Ts_h);
[Ad, Bd, Ed] = c2d_zoh(mdl.A, mdl.B, mdl.E, Ts_h * 3600);

setpoint = max(cfg.ymin(1:K));     % 全天恒定 21 degC (白天下限)
deadband = 0.5;

x = cfg.x0;  on = true;
X = zeros(3, K+1); X(:,1) = x;
U = zeros(K, 1);

for k = 1:K
    Tr = x(1);
    if Tr < setpoint
        on = true;
    elseif Tr > setpoint + deadband
        on = false;
    end
    u = mdl.umax * on;
    x = Ad*x + Bd*u + Ed*cfg.d(k,:)';
    X(:,k+1) = x;
    U(k) = u;
end

y = X(1, 1:K)';
viol = max(0, cfg.ymin(1:K) - y) + max(0, y - cfg.ymax(1:K));

out.t_h  = (0:K-1)' * Ts_h;
out.X = X;  out.U = U;  out.y = y;
out.price = cfg.price(1:K);
out.d     = cfg.d(1:K,:);
out.ymin  = cfg.ymin(1:K);  out.ymax = cfg.ymax(1:K);
out.energy_kWh = sum(U) * Ts_h / 1e3;
out.cost_eur   = sum(cfg.price(1:K) .* U * Ts_h) * 1e-6;
out.viol_degCh = sum(viol) * Ts_h;
end
