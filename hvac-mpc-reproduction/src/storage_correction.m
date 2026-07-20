function cost_adj = storage_correction(mdl, out, x0, mean_price)
%STORAGE_CORRECTION  终态储热修正后的电费 (公平对比用)
%
%   cost_adj = storage_correction(mdl, out, x0, mean_price)
%
%   不同控制器在仿真末端留下的建筑储热不同 (地板/水箱温度不同),
%   直接比较电费会把 "期末多储的热" 当作基线的额外开销。
%   修正: 把期末相对期初的储热增量按平均电价折算成等效电费扣除:
%     cost_adj = cost - (E_end - E_0)/eta * p_mean
%   其中 E 为热储能 (kWh_th), eta 为热泵 COP。

p  = mdl.params;
Cx = [p.Cpr; p.Cpf; p.Cpw] * 1e3;              % J/degC

E_kWh_th = @(x) sum(Cx .* x) / 3.6e6;
dE_el    = (E_kWh_th(out.X(:,end)) - E_kWh_th(x0)) / p.eta;   % kWh 等效电

cost_adj = out.cost_eur - dE_el * mean_price * 1e-3;
end
